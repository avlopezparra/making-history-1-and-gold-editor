"""Converts a Making History scenario between MH1 (The Calm and The Storm) and Gold, into a copy.

Follows janito's guide (https://steamcommunity.com/sharedfiles/filedetails/?id=2134617379) and extends it:

1. Shared data (sharedData*.xml) and sprite tables (DisplayLibraries\\MKD*.xml) of the scenario: three-way
   merge (xmlmerge) between the source game's default file, the scenario's copy and the target's.
   Result: the target's content (new Gold units, their research, production and sprites, Gold values)
   + what the author changed in the scenario (own units, costs, removed events...).
   With «solo_unidades» only sharedDataUnitTemplates.xml and sharedDataUnitTemplateSprites.xml are merged
   (what the guide says) plus the sprite tables.
2. Initial research of each player: if a country has completed a project that in the target requires another
   new project (LightBombers -> EarlyBombers), the new one is marked too; optionally, the new ones whose
   prerequisites are already complete (MotorizedInfantry2/3, MechanizedInfantry2/3). Projects the
   target lacks are removed.
3. Units of templates that do not exist in the target (Gold to MH1): replaced by the equivalent.
4. Partisans: Gold has them built in; the MH1 event (sharedDataPartisans.xml) is unregistered when moving to Gold.
5. Colors (optional): Gold's are less saturated. The target game's colour of the same nation in its official scenarios;
   otherwise a color-to-color table from the scenarios in both games, otherwise a linear fit to those pairs.
6. Infrastructure (optional, «auto»): TransportationLevel nCost and nMaintenanceCost / 10 in sharedData.xml if the
   scenario has much more population than the game's and the costs are not already lowered.
7. Regionpack: ported if the target lacks it, or under «<pack> <juego>» if the target's has other regions.
8. Load fixes (fix_load_issues) and a final self_check() against every way a conversion failed in the game; its
   problems end the summary. The copy gets the output folder's name in scenario.xml/scenarioInfo.xml, and shared
   data registered outside the folder that the target lacks is copied in. The scenario's own ui/UnitTemplateIconTable.xml and
   ui/MediaPack.xml get the target's missing entries (Gold's new units' icons and research pictures).

Usage: python convert_scenario.py "<scenario folder>" --a gold [--salida <folder>] [--colores] [--infra auto|si|no]
"""
import argparse
import json
import os
import re
import shutil
import sys
import time
import xml.etree.ElementTree as ET
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gamepaths  # noqa: E402
import xmlmerge  # noqa: E402

UNITS_ONLY = ('sharedDataUnitTemplates.xml', 'sharedDataUnitTemplateSprites.xml')
# template without equivalent in the target -> the most similar one (Gold to MH1)
FALLBACK = {'MotorizedInfantry2': 'MotorizedInfantry', 'MotorizedInfantry3': 'MotorizedInfantry',
            'MechanizedInfantry2': 'MechanizedInfantry', 'MechanizedInfantry3': 'MechanizedInfantry',
            'EarlyBombers': 'LightBombers', 'EarlyCruiser': 'BattleCruiser', 'EarlySubmarine': 'ElectricDieselSubmarine',
            'Partisans': 'Militia'}
# official scenarios: reference for colors (those in both games) and population (those of the target game);
# the user's are not used, as they may be conversions made with this same tool
OFFICIAL_BOTH = ('Conclusion of the War', 'Steps to a Global War', 'The End of Diplomacy', 'The Limits of Peace',
                 'The Politics of Appeasement', 'The World at War', 'Tutorial')
OFFICIAL = {'mh1': OFFICIAL_BOTH, 'gold': OFFICIAL_BOTH + ('Blitzkrieg', 'Clash of Continents', 'Rise of the Reich', 'Southern Star')}
IMAGE_EXT = {'.tga', '.bmp', '.png', '.dds', '.jpg', '.jpeg', '.pdn', '.db'}
POP_FACTOR = 1.5      # «a lot of population»: more than 1.5 times that of the most populated scenario of the target game


def sys_dir(game):
    return os.path.join(gamepaths.path(game), 'Modern Europe', 'system')


def default_for(rel, game):
    """Game default file matching a scenario file (or None)."""
    parts = rel.replace('\\', '/').split('/')
    if len(parts) == 1 and parts[0].lower().startswith('shareddata'):
        return os.path.join(sys_dir(game), 'ScenarioDefaults', parts[0])
    if len(parts) == 2 and parts[0] == 'DisplayLibraries' and parts[1].startswith('MKD'):
        return os.path.join(sys_dir(game), 'DisplayLibraries', 'SpriteMaps', parts[1])
    if len(parts) == 2 and parts[0] == 'game' and parts[1] == 'scenarioDefs.xml':
        return os.path.join(sys_dir(game), 'ScenarioDefaults', 'game', parts[1])
    return None


def read(p):
    return open(p, encoding='utf-8', errors='replace', newline='').read()


def write_text(p, t):
    with open(p, 'w', encoding='utf-8', newline='') as f:
        f.write(t)


# ------------------------------------------------------------------------------------------ tipos del motor
_ENGINE = {}
_WORDS = {}
_NON_WORD_TO_SPACE = bytes(b if re.fullmatch(rb'\w', bytes([b])) else 32 for b in range(256))
ENGINE_NAME_RE = re.compile(r'<object type="(\w+)"|name="ot\w+" value="(\w+)"|\{Object:Single:(\w+)\}')


THIRD_PARTY = ('xerces', 'xalan', 'mfc', 'msvc', 'ni', 'python', 'boost', 'chartdir', 'shw32', 'dinput8', 'apatch')


def engine_only(game):
    """Test: a type name (object type, ot* value, {Object:Single:X}) that the other game's engine (bin\\*.dll|exe) defines and
    this one does not, e.g. Gold's ActEstablishCountry or PlayEventUnitCompleted in MH1: the game stops at InitSharedData."""
    other = next(g for g in gamepaths.GAMES if g != game)
    for g in (game, other):
        if g not in _ENGINE:
            b = os.path.join(gamepaths.path(g), 'bin')
            # only the game's own binaries: third-party ones hold the type names as substrings (xerces' 'processQuestion'
            # made MH1's Question look known to Gold)
            _ENGINE[g] = b''.join(open(os.path.join(b, f), 'rb').read() for f in sorted(os.listdir(b))
                                  if f.lower().endswith(('.dll', '.exe')) and not f.lower().startswith(THIRD_PARTY)) if os.path.isdir(b) else b''
        if g not in _WORDS:
            # each distinct ASCII word run once: a word-only name occurs in the binaries iff it occurs in one of their runs,
            # and this is ~30x smaller than the binaries to search
            _WORDS[g] = b'\n'.join(set(_ENGINE[g].translate(_NON_WORD_TO_SPACE).split()))
    memo = {}

    def bad(n):
        if n not in memo:
            b = n.encode()
            mine, theirs = (_WORDS[game], _WORDS[other]) if re.fullmatch(rb'\w+', b) else (_ENGINE[game], _ENGINE[other])
            memo[n] = bool(n and _ENGINE[other]) and b in theirs and b not in mine
        return memo[n]
    return bad


def strip_unknown_props(path, base, theirs):
    """Removes properties the source game's default gives a type and the target's never does (Gold's nLandDefenseHitPercent
    in an MH1 UnitTemplate: «is not defined in type»). Run after fix_unit_upgrades, which converts the ones that have an
    equivalent. Returns Counter('type.property')."""
    known = lambda f: {(x.get('type'), p.get('name')) for x in xmlmerge.parse(f).getroot().iter('object') for p in x if p.tag == 'property'}
    if not (base and os.path.exists(base)):
        return Counter()
    drop = known(base) - known(theirs)
    tree, gone = xmlmerge.parse(path), Counter()
    for x in tree.getroot().iter('object'):
        for p in [p for p in x if p.tag == 'property' and (x.get('type'), p.get('name')) in drop]:
            x.remove(p)
            gone['%s.%s' % (x.get('type'), p.get('name'))] += 1
    if gone:
        xmlmerge.write(tree, path, like=path)
    return gone


def strip_engine_only(scen_dir, game):
    """Removes from the scenario's XML the objects that use types the target engine lacks (with their children).
    Returns ['file: type (label)'] of the objects removed."""
    bad, out = engine_only(game), []
    for rel in sorted(scenario_files(scen_dir)):
        p = os.path.join(scen_dir, rel)
        if not rel.lower().endswith('.xml'):
            continue
        if not any(bad(n) for m in ENGINE_NAME_RE.finditer(read(p)) for n in m.groups() if n):
            continue
        tree = xmlmerge.parse(p)
        removed = []

        def walk(el, label):
            for c in list(el):
                if c.tag != 'object':
                    continue
                lab = next((q.get('value') for q in c if q.tag == 'property' and q.get('name') in xmlmerge.KEYS), None) or label
                if any(bad(n) for n in xmlmerge.type_names(c)):
                    el.remove(c)
                    removed.append('%s: %s%s' % (rel, c.get('type'), ' (%s)' % lab if lab else ''))
                else:
                    walk(c, lab)
        walk(tree.getroot(), None)
        if removed:
            xmlmerge.write(tree, p, like=p)
            out += removed
    return out


# ------------------------------------------------------------------------------------------ investigacion
def research_graph(path):
    """{proyecto: [requisitos]}"""
    g = {}
    for o in ET.parse(path).getroot().iter('object'):
        t = o.get('type', '')
        if t.startswith('ResearchProj') and t != 'ResearchProjectPreReq':
            nm = next((c.get('value') for c in o if c.tag == 'property' and c.get('name') == 'strName'), None)
            if nm:
                g[nm] = [c.get('value') for q in o if q.get('type') == 'ResearchProjectPreReq'
                         for c in q if c.get('name') == 'strProjectName']
    return g


def completed_by_default(path):
    return {c.get('value') for o in ET.parse(path).getroot().iter('object')
            if o.get('type', '').startswith('ResearchProj') and o.get('type') != 'ResearchProjectPreReq'
            and any(c.get('name') == 'bCompletedByDefault' and (c.get('value') or '').lower() == 'true' for c in o)
            for c in o if c.tag == 'property' and c.get('name') == 'strName'}


def ancestors(g, names):
    out, stack = set(), list(names)
    while stack:
        for p in g.get(stack.pop(), []):
            if p not in out:
                out.add(p)
                stack.append(p)
    return out


UPGRADE_RE = re.compile(r'([ \t]*)<property name="nLandHitBonusPct" value="([^"]*)"\s*/>')
UPGRADE_GOLD_RE = re.compile(r'([ \t]*)<property name="nLandAttackHitBonusPct" value="([^"]*)"\s*/>(\r?\n)'
                             r'(?:[ \t]*<property name="nLandDefenseHitBonusPct" value="[^"]*"\s*/>\r?\n)?')


def fix_unit_upgrades(path, dst_game):
    """Gold splits nLandHitBonusPct (MH1 UnitUpgrade) into nLandAttackHitBonusPct + nLandDefenseHitBonusPct with the same
    value; with the other game's property it does not load ("is not defined in type UnitUpgrade"). Returns how many it changed."""
    t = read(path)
    nl = '\r\n' if '\r\n' in t[:4000] else '\n'
    if dst_game == 'gold':
        t, n = UPGRADE_RE.subn(lambda m: '%s<property name="nLandAttackHitBonusPct" value="%s"/>%s%s<property name='
                               '"nLandDefenseHitBonusPct" value="%s"/>' % (m.group(1), m.group(2), nl, m.group(1), m.group(2)), t)
    else:
        t, n = UPGRADE_GOLD_RE.subn(lambda m: '%s<property name="nLandHitBonusPct" value="%s"/>%s' % m.groups(), t)
    if n:
        write_text(path, t)
    return n


PROJ_RE = re.compile(r'([ \t]*)<object type="ResearchProj(?!ectPreReq)\w*"[^>]*>')
NAME_RE = re.compile(r'<property name="strName" value="([^"]*)"|<object\b|</object>')


def projects(t):
    """[(start of its line, end of the opening tag, indent, strName)] of the research projects in the text, wherever strName
    sits among the project's own properties (the old pattern required it first and skipped the others silently)."""
    out = []
    for m in PROJ_RE.finditer(t):
        n = NAME_RE.search(t, m.end())
        if n and n.group(1) is not None:
            out.append((m.start(), m.end(), m.group(1), n.group(1)))
    return out


def restore_removed_research(scen_dir, src_game, dst_game):
    """Puts back the research projects the scenario deleted from its game's default tree, taken from the target's default.
    That is what the official Gold port of «Deadlock - The Great War» did: MH1's version deletes 17 projects (FissionBomb,
    JetEngines, AdvancedRadar...) and Gold's has them all again. Returns the restored names."""
    rf = os.path.join(scen_dir, 'sharedDataResearch.xml')
    if not os.path.exists(rf):
        return []
    blk = r'[ \t]*<object type="ResearchProj\w*" name="objResearchProjects">\s*<property name="strName" value="([^"]+)"/>.*?\n\t\t\t</object>\r?\n'
    default = lambda g: os.path.join(sys_dir(g), 'ScenarioDefaults', 'sharedDataResearch.xml')
    src = {m.group(1) for m in re.finditer(blk, read(default(src_game)), re.S)}
    dst = list(re.finditer(blk, read(default(dst_game)), re.S))
    t = read(rf)
    have = {m.group(1): m for m in re.finditer(blk, t, re.S)}
    if not have:
        return []
    restored, prev, ins = [], None, {}
    for m in dst:
        n = m.group(1)
        if n in have:
            prev = n
        elif n in src:      # deleted by the author (projects new in the target were already merged in)
            ins.setdefault(prev, []).append(m.group(0))
            restored.append(n)
    if not restored:
        return []
    first = min(x.start() for x in have.values())
    cuts = sorted(((have[k].end() if k else first), ''.join(v)) for k, v in ins.items())
    for pos, txt in reversed(cuts):
        t = t[:pos] + txt + t[pos:]
    write_text(rf, t)
    return restored


def fix_default_prereqs(path):
    """If a project is bCompletedByDefault, its prerequisites must be too: otherwise the game does not start
    ("didn't ever have their pre-reqs met"). Happens when merging an MH1 scenario with new Gold prerequisites
    (LightBombers -> EarlyBombers). Returns the projects marked."""
    t = read(path)
    g, default = research_graph(path), completed_by_default(path)
    need = sorted(p for p in ancestors(g, default) if p not in default and p in g)
    if not need:
        return []
    nl = '\r\n' if '\r\n' in t[:4000] else '\n'
    for start, end, ind, nm in reversed(projects(t)):
        if nm in need:      # after strName, as in the official files (other tools expect strName first)
            k = t.index('>', t.index('name="strName" value="%s"' % nm, end)) + 1
            t = t[:k] + '%s%s\t<property name="bCompletedByDefault" value="true"/>' % (nl, ind) + t[k:]
    write_text(path, t)
    return need


def _obj_end(t, start):
    """End of the <object> that opens at t[start] (nested objects included)."""
    depth = 0
    for m in re.finditer(r'<object\b[^>]*?(/?)>|</object>', t[start:]):
        if m.group(0) == '</object>':
            depth -= 1
        elif not m.group(1):
            depth += 1
        if depth == 0:
            return start + m.end()
    return len(t)


def prune_research(path, g_src_dflt, g_scen, g_dst_dflt, restored=()):
    """Projects the target game adds (EarlyBombers, MotorizedInfantry2...) that only make sense next to research the scenario
    deleted (EU1444 has no aircraft or motorized branch) or whose prerequisites are gone: removed, so the scenario does not get
    them back nor nations start with them. 'restored' (restore_removed_research) count as the scenario's, but go too if a
    prerequisite is missing. Returns the removed projects."""
    g = research_graph(path)
    g_scen = {**g_scen, **{p: [] for p in restored}}
    deleted = {p for p in g_src_dflt if p not in g_scen}
    new = {p for p in g if p not in g_src_dflt and p not in g_scen}
    dependents = {}
    for p, qs in g_dst_dflt.items():
        for q in qs:
            dependents.setdefault(q, set()).add(p)
    drop = set()
    changed = True
    while changed:
        changed = False
        for p in sorted((new | {p for p in restored if p in g}) - drop):
            near = set(g_dst_dflt.get(p, [])) | dependents.get(p, set())
            gone = deleted | drop | {q for q in near if q not in g}
            # restored ones: only the missing-prerequisite rule (they are not new in the target)
            if any(q not in g or q in drop for q in g[p]) or (p in new and near and near <= gone):
                drop.add(p)
                changed = True
    if not drop:
        return []
    t = read(path)
    for start, end, ind, nm in reversed(projects(t)):
        if nm in drop:
            s = start - len(re.search(r'\r?\n?$', t[:start]).group(0))
            t = t[:s] + t[_obj_end(t, start + len(ind)):]
    write_text(path, t)
    return sorted(drop)


REF_RE = re.compile(r'([ \t]*)<object type="ResearchProjectInitRef"[^>]*>\s*?(?:(?!</object>).)*?</object>[ \t]*\r?\n?', re.S)


def fix_player_research(path, g_dst, g_src, complete_new):
    """Adds the implied new projects and removes those that do not exist. Returns (added, removed)."""
    t = read(path)
    blocks = list(REF_RE.finditer(t))
    if not blocks and not complete_new:
        return [], []
    state = {}
    for m in blocks:
        nm = re.search(r'name="strProjectName" value="([^"]*)"', m.group(0))
        st = re.search(r'name="eResearchState" value="([^"]*)"', m.group(0))
        if nm:
            state[nm.group(1)] = st.group(1) if st else ''
    done = {k for k, v in state.items() if v == 'RESEARCH_COMPLETED'}
    removed = [k for k in state if k not in g_dst]
    new_projects = [p for p in g_dst if p not in g_src]
    implied = ancestors(g_dst, done) | done
    add = [p for p in new_projects if p in implied and p not in state]
    if complete_new:
        changed = True
        while changed:
            changed = False
            for p in new_projects:
                if p not in implied and g_dst[p] and all(q in implied for q in g_dst[p]):
                    implied.add(p)
                    add.append(p)
                    changed = True
    add = [p for p in dict.fromkeys(add) if p not in state]
    if not add and not removed:
        return [], []
    nl = '\r\n' if '\r\n' in t[:4000] else '\n'
    for m in reversed(blocks):
        nm = re.search(r'name="strProjectName" value="([^"]*)"', m.group(0))
        if nm and nm.group(1) in removed:
            t = t[:m.start()] + t[m.end():]
    if add:
        blocks = list(REF_RE.finditer(t))
        if blocks:
            ind = blocks[-1].group(1)
            pos = blocks[-1].end()
        else:   # no research: after the opening of the player's root object
            m = re.search(r'<object type="MEPlayerData"[^>]*>\r?\n', t) or re.search(r'<object [^>]*>\r?\n', t)
            ind, pos = '\t\t', m.end()
        ins = ''.join('%s<object type="ResearchProjectInitRef" name="objInitResearchRefs">%s%s\t<property name="strProjectName" '
                      'value="%s"/>%s%s\t<property name="eResearchState" value="RESEARCH_COMPLETED"/>%s%s</object>%s'
                      % (ind, nl, ind, p, nl, ind, nl, ind, nl) for p in add)
        t = t[:pos] + ins + t[pos:]
    write_text(path, t)
    return add, removed


# ------------------------------------------------------------------------------------------ colores
def gamestate_colors(scen_dir):
    f = os.path.join(scen_dir, 'gamestate.xml')
    out = {}
    if not os.path.exists(f):
        return out
    for blk in re.split(r'<object type="Player"', read(f))[1:]:
        h = blk.split('</object>')[0]
        n = re.search(r'name="strName" value="([^"]*)"', h)
        c = re.search(r'name="colCountryColor" value="([^"]*)"', h)
        if n and c:
            out[n.group(1)] = c.group(1).upper()
    return out


def color_model(src, dst, exclude=()):
    """(color->color table, linear RGB 4x3 matrix) from the scenarios that exist in both games."""
    import numpy as np
    pairs = Counter()
    rs, rd = gamepaths.scen_root(src), gamepaths.scen_root(dst)
    for s in OFFICIAL_BOTH:
        if os.path.isdir(os.path.join(rs, s)) and s not in exclude:
            a, b = gamestate_colors(os.path.join(rs, s)), gamestate_colors(os.path.join(rd, s))
            for k in a:
                if k in b:
                    pairs[(a[k], b[k])] += 1
    table = {}
    for (a, b), n in pairs.most_common():
        table.setdefault(a, b)
    rgb = lambda h: [int(h.lstrip('#')[i:i + 2], 16) for i in (0, 2, 4)]
    X = np.array([rgb(a) + [1] for a in table], float)
    Y = np.array([rgb(b) for b in table.values()], float)
    W = np.linalg.lstsq(X, Y, rcond=None)[0] if len(X) >= 4 else None
    return table, W


def map_color(c, table, W):
    c = c.upper()
    if c in table:
        return table[c], 'tabla'
    if W is None:
        return c, None
    h = c.lstrip('#')
    v = [int(h[i:i + 2], 16) for i in (0, 2, 4)] + [1]
    out = [max(0, min(255, int(round(sum(v[j] * W[j][i] for j in range(4)))))) for i in range(3)]
    return '#%02X%02X%02X%s' % (out[0], out[1], out[2], h[6:8] or 'FF'), 'aprox'


def palette_map(colors, src, dst, exclude=()):
    """{nation: colour} -> {nation: (new colour, how)}: the target game's colour for the same nation in its official
    scenarios ('nacion'), else the colour-to-colour table ('tabla'), else the linear fit ('aprox')."""
    table, W = color_model(src, dst, exclude)
    names = {}
    rd = gamepaths.scen_root(dst)
    for s in OFFICIAL[dst]:
        if s not in exclude:
            for k, v in gamestate_colors(os.path.join(rd, s)).items():
                names.setdefault(k, v)
    out = {}
    for n, c in colors.items():
        c = c.upper()
        out[n] = (names[n][:7] + (c[7:9] or 'FF'), 'nacion') if n in names else map_color(c, table, W)
    return out


def convert_colors(scen_dir, src, dst, exclude=()):
    f = os.path.join(scen_dir, 'gamestate.xml')
    new = palette_map(gamestate_colors(scen_dir), src, dst, exclude)
    how = Counter(k for _, k in new.values())
    parts = re.split(r'(<object type="Player")', read(f))
    for i in range(2, len(parts), 2):
        h, sep, rest = parts[i].partition('</object>')
        n = re.search(r'name="strName" value="([^"]*)"', h)
        if n and n.group(1) in new:
            h = re.sub(r'(name="colCountryColor" value=")#[0-9A-Fa-f]{6,8}(")', lambda m: m.group(1) + new[n.group(1)][0] + m.group(2), h, count=1)
        parts[i] = h + sep + rest
    write_text(f, ''.join(parts))
    return dict(how)


# ------------------------------------------------------------------------------------------ poblacion / infraestructura
def total_population(scen_dir):
    tot = 0
    for f in os.listdir(scen_dir):
        if f.startswith('country') and f.endswith('.xml'):
            tot += sum(int(x) for x in re.findall(r'name="nPopulation" value="(\d+)"', read(os.path.join(scen_dir, f))))
    return tot


def transport_levels(path):
    t = read(path)
    out = {}
    for blk in re.split(r'<object type="TransportationLevel"', t)[1:]:
        h = blk.split('</object>')[0]
        lv = re.search(r'name="nLevel" value="(\d+)"', h)
        if lv:
            out[int(lv.group(1))] = {k: int(v) for k, v in re.findall(r'name="(nCost|nMaintenanceCost)" value="(\d+)"', h)}
    return out


def reduce_infra(path, factor=10):
    t = read(path)

    def blk(m):
        return re.sub(r'(name="(?:nCost|nMaintenanceCost)" value=")(\d+)(")',
                      lambda x: x.group(1) + str(int(x.group(2)) // factor) + x.group(3), m.group(0))
    t = re.sub(r'<object type="TransportationLevel".*?</object>', blk, t, flags=re.S)
    write_text(path, t)


# ------------------------------------------------------------------------------------------ conversion
def scenario_files(scen_dir):
    for root, _, files in os.walk(scen_dir):
        for f in files:
            yield os.path.relpath(os.path.join(root, f), scen_dir)


def in_game(game, rel):
    """A scenario path such as ../../ScenarioDefaults/x.xml as the game resolves it once installed in its scenarios folder."""
    return os.path.normpath(os.path.join(gamepaths.scen_root(game), '_', rel))


def registered_files(scen_dir):
    sx = os.path.join(scen_dir, 'scenario.xml')
    return re.findall(r'name="fileSharedData" value="([^"]*)"', read(sx)) if os.path.exists(sx) else []


def convert(src_dir, dst_game, out_dir=None, *args, **kw):
    """regionpack: 'auto' converts it if missing in the target or if the target's has other regions; 'nuevo' always converts
    it under another name («<pack> <juego>») and the scenario switches to it; 'no' leaves it alone.
    A conversion that fails halfway removes its half-made folder (it blocked the next try: «ya existe»)."""
    out = os.path.abspath(out_dir or os.path.join(gamepaths.scen_root(dst_game), os.path.basename(os.path.abspath(src_dir).rstrip('\\/'))))
    existed = os.path.exists(out)
    try:
        return _convert(src_dir, dst_game, out_dir, *args, **kw)
    except BaseException:
        if not existed:
            shutil.rmtree(out, ignore_errors=True)
        raise


def _convert(src_dir, dst_game, out_dir=None, src_game=None, colors=False, infra='auto', units_only=False,
             complete_new=True, remove_partisan_event=True, skip_images=False, regionpack='auto', log=print, step=None,
            restore_research=False):
    st = step or (lambda pct, label: None)     # progress for the editor's loading bar
    src_dir = os.path.abspath(src_dir)
    src_game = src_game or gamepaths.detect(src_dir)
    if src_game is None:
        raise ValueError('no sé de qué juego es el escenario: indica el origen (mh1 o gold)')
    if src_game == dst_game:
        raise ValueError('el escenario ya es de %s' % gamepaths.GAMES[dst_game]['short'])
    for g in (src_game, dst_game):
        if not gamepaths.installed(g):
            raise ValueError('no está instalado %s (%s)' % (gamepaths.GAMES[g]['label'], gamepaths.path(g)))
    name = os.path.basename(src_dir.rstrip('\\/'))
    out_dir = os.path.abspath(out_dir or os.path.join(gamepaths.scen_root(dst_game), name))
    if os.path.exists(out_dir):
        raise ValueError('ya existe %s: elige otra carpeta de salida (no se sobrescribe nada)' % out_dir)
    rep = {'origen': src_dir, 'salida': out_dir, 'de': src_game, 'a': dst_game, 'fecha': time.strftime('%Y-%m-%d %H:%M:%S'),
           'archivos': [], 'notas': [], 'investigacion': {}, 'unidades_cambiadas': {}, 'colores': None, 'infraestructura': None}
    skipped = Counter()
    # images the scenario's own ui tables (MediaPack.xml...) point to: they override the game's, so they are always copied
    keep = {os.path.normcase(f) for f in (os.path.normpath(ui_file(src_dir, p, src_game) or '') for p, _ in ui_files(src_dir))
            if f.startswith(os.path.join(src_dir, ''))} if skip_images else set()

    def ignore(d, names):
        # without images: those in subfolders (ui/: flags, portraits...) are not copied, only the root ones
        # (Title.tga, Button.tga... used by the scenario menu)
        # ui/art/3D: textures of the scenario's own models (the .nif files reference them next to them): always copied
        if not skip_images or os.path.abspath(d) == src_dir or os.path.join('art', '3d') in os.path.abspath(d).lower():
            return []
        out = [n for n in names if os.path.splitext(n)[1].lower() in IMAGE_EXT and os.path.isfile(os.path.join(d, n))
               and os.path.normcase(os.path.normpath(os.path.join(d, n))) not in keep]
        for n in out:
            skipped['n'] += 1
            skipped['bytes'] += os.path.getsize(os.path.join(d, n))
        return out
    pack0 = map_of(src_dir)
    if pack0 and regionpack != 'no' and not any(os.path.isdir(os.path.join(gamepaths.maps_dir(g), pack0)) for g in (src_game, dst_game)):
        raise ValueError('el regionpack %s del escenario no está instalado ni en %s ni en %s: el escenario no cargaría en ninguno'
                         % (pack0, gamepaths.GAMES[src_game]['short'], gamepaths.GAMES[dst_game]['short']))
    st(2, 'Copiando el escenario')
    shutil.copytree(src_dir, out_dir, ignore=ignore)
    if skip_images:
        rep['notas'].append('sin imágenes: se omitieron %d imágenes de las subcarpetas (%.0f MB); se copiaron igualmente las %d que '
                            'citan las tablas ui propias del escenario' % (skipped['n'], skipped['bytes'] / 1e6, len(keep)))
    log('copiado a %s' % out_dir)
    if os.path.basename(out_dir).lower() != name.lower():
        # with the base's name the game menu shows both as one (the user started the old one, TMW 2026-10-28)
        from scenario_layers import rename_copy
        rename_copy(out_dir, os.path.basename(out_dir))
        rep['notas'].append('nombre en scenario.xml y scenarioInfo.xml: %s' % os.path.basename(out_dir))
    local = []
    for f in registered_files(out_dir):     # shared data outside the folder (Gold's ../../ScenarioDefaults/sharedDataROTR.xml)
        sf = in_game(src_game, f)
        if f.startswith('..') and not os.path.exists(in_game(dst_game, f)) and os.path.exists(sf):
            shutil.copy2(sf, os.path.join(out_dir, os.path.basename(f)))
            t = read(os.path.join(out_dir, 'scenario.xml'))
            write_text(os.path.join(out_dir, 'scenario.xml'), t.replace('value="%s"' % f, 'value="%s"' % os.path.basename(f)))
            local.append(os.path.basename(f))
    if local:
        rep['notas'].append('datos compartidos que %s no tiene, copiados dentro del escenario: %s'
                            % (gamepaths.GAMES[dst_game]['short'], ', '.join(local)))

    # 1. datos compartidos y sprites
    rels = sorted(scenario_files(out_dir))
    merged = []
    for i, rel in enumerate(rels):
        st(15 + 45 * i / max(1, len(rels)), 'Fusionando los datos compartidos y los sprites')
        base, theirs = default_for(rel, src_game), default_for(rel, dst_game)
        if not theirs or not os.path.exists(theirs):
            continue
        if os.path.basename(rel).lower() == 'shareddatahistoriccountries.xml':
            continue       # region names of the scenario's own map: Gold's default names its World regions (Deadlock on WorldTGW got 136)
        if units_only and rel.replace('\\', '/').split('/')[0] != 'DisplayLibraries' and os.path.basename(rel) not in UNITS_ONLY:
            continue
        ours = os.path.join(out_dir, rel)
        cb = xmlmerge.canon(xmlmerge.parse(base).getroot()) if base and os.path.exists(base) else None
        ct = xmlmerge.canon(xmlmerge.parse(theirs).getroot())
        if cb == ct:
            continue       # the default file is the same in both games
        co = xmlmerge.canon(xmlmerge.parse(ours).getroot())
        if co == ct:
            continue       # the scenario already has the target's content
        if co == cb:
            shutil.copy2(theirs, ours)
            rep['archivos'].append({'archivo': rel, 'accion': 'copiado del destino (el escenario no lo había cambiado)'})
            continue
        tree, notes, stats = xmlmerge.merge_files(base, ours, theirs, engine_only(dst_game))
        xmlmerge.write(tree, ours, like=ours)
        merged.append((ours, base, theirs))
        rep['archivos'].append({'archivo': rel, 'accion': 'fusionado', 'estadisticas': dict(stats), 'notas': notes})
        log('fusionado %s %s' % (rel, dict(stats)))

    xmls = [f for f in sorted(scenario_files(out_dir)) if f.endswith('.xml') and os.path.exists(os.path.join(out_dir, f))]
    # in threads: the first open of each freshly copied file waits on the antivirus scan (~30 ms each, 741 files in TMW)
    with ThreadPoolExecutor(16) as ex:
        counts = list(ex.map(lambda f: fix_unit_upgrades(os.path.join(out_dir, f), dst_game), xmls))
    for f, n in zip(xmls, counts):
        if n:
            rep['notas'].append('mejoras de unidad (UnitUpgrade): %d nLandHitBonusPct adaptados a %s en %s' % (n, gamepaths.GAMES[dst_game]['short'], f))
    for p, base, theirs in merged:
        gone = strip_unknown_props(p, base, theirs)
        if gone:
            rep['notas'].append('propiedades que %s no tiene, quitadas de %s: %s'
                                % (gamepaths.GAMES[dst_game]['short'], os.path.relpath(p, out_dir), dict(gone)))
    gone = strip_engine_only(out_dir, dst_game)
    if gone:
        rep['notas'].append('objetos con tipos que %s no tiene, quitados (sin eso la partida no se crea): %s'
                            % (gamepaths.GAMES[dst_game]['short'], '; '.join(gone)))

    # 2. player research
    st(62, 'Adaptando la investigación de cada país')
    def research_file(game_or_dir):
        p = os.path.join(game_or_dir, 'sharedDataResearch.xml')
        return p if os.path.exists(p) else None
    dflt_research = lambda g: os.path.join(sys_dir(g), 'ScenarioDefaults', 'sharedDataResearch.xml')
    g_src_dflt = research_graph(dflt_research(src_game))
    # restore first, then prune knowing what came back: pruning first dropped EarlyBombers/EarlySubmarines and the restored
    # LightBombers/ElectricDieselSubmarines were left requiring them (the game does not load that)
    back = restore_removed_research(out_dir, src_game, dst_game) if restore_research and research_file(out_dir) else []
    if back:
        rep['notas'].append('investigación: %d proyectos que el escenario había borrado vuelven desde el árbol de %s '
                            '(como hizo el port oficial de Deadlock a Gold): %s' % (len(back), gamepaths.GAMES[dst_game]['short'], ', '.join(back)))
    if research_file(out_dir) and research_file(src_dir):
        dropped = prune_research(research_file(out_dir), g_src_dflt, research_graph(research_file(src_dir)),
                                 research_graph(dflt_research(dst_game)), back)
        if dropped:
            rep['notas'].append('investigación nueva de %s que depende de proyectos que el escenario quitó (o sin requisitos), '
                                'no añadida: %s' % (gamepaths.GAMES[dst_game]['short'], ', '.join(dropped)))
    if research_file(out_dir):
        fixed = fix_default_prereqs(research_file(out_dir))
        if fixed:
            rep['notas'].append('investigación completada por defecto también en sus requisitos nuevos: %s' % ', '.join(fixed))
            log('bCompletedByDefault en requisitos: %s' % ', '.join(fixed))
    r_dst = research_file(out_dir) or dflt_research(dst_game)
    r_src = research_file(src_dir) or dflt_research(src_game)
    # «new» = new in the target game: a project the scenario deleted is not new (EU1444 got «Dragoons» back otherwise)
    g_dst, g_src = research_graph(r_dst), {**g_src_dflt, **research_graph(r_src)}
    tot_add, tot_rem = Counter(), Counter()
    for f in sorted(os.listdir(out_dir)):
        if f.startswith('player') and f.endswith('.xml'):
            add, rem = fix_player_research(os.path.join(out_dir, f), g_dst, g_src, complete_new)
            tot_add.update(add)
            tot_rem.update(rem)
    rep['investigacion'] = {'anadidos': dict(tot_add), 'quitados': dict(tot_rem)}

    # 3. unit templates that do not exist in the target
    st(72, 'Sustituyendo unidades que no existen en el destino')
    tf = os.path.join(out_dir, 'sharedDataUnitTemplates.xml')
    if not os.path.exists(tf):
        tf = os.path.join(sys_dir(dst_game), 'ScenarioDefaults', 'sharedDataUnitTemplates.xml')
    templates = {c.get('value') for o in ET.parse(tf).getroot().iter('object') if o.get('type') == 'UnitTemplate'
                 for c in o if c.get('name') == 'strName'}
    changed = Counter()
    for f in os.listdir(out_dir):
        if f.startswith('country') and f.endswith('.xml'):
            p = os.path.join(out_dir, f)
            t = read(p)

            def sub(m):
                blk = m.group(0)
                nm = re.search(r'name="strName" value="([^"]*)"', blk)
                if nm and nm.group(1) not in templates and FALLBACK.get(nm.group(1)) in templates:
                    changed['%s -> %s' % (nm.group(1), FALLBACK[nm.group(1)])] += 1
                    return blk.replace(nm.group(0), 'name="strName" value="%s"' % FALLBACK[nm.group(1)])
                return blk
            t2 = re.sub(r'<object type="UnitSummary".*?</object>', sub, t, flags=re.S)
            if t2 != t:
                write_text(p, t2)
            missing = {x for x in re.findall(r'<object type="UnitSummary"[^>]*>\s*<property name="strName" value="([^"]*)"', t2)
                       if x not in templates}
            for x in missing:
                rep['notas'].append('%s usa la plantilla %s, que no existe en el destino' % (f, x))
    rep['unidades_cambiadas'] = dict(changed)

    # 4. partisans
    sx = os.path.join(out_dir, 'scenario.xml')
    if dst_game == 'gold' and remove_partisan_event and 'sharedDataPartisans.xml' in registered_files(out_dir):
        t = read(sx)
        t2 = re.sub(r'[ \t]*<object type="SharedDataFileRef"[^>]*>(?:(?!</object>).)*?value="sharedDataPartisans\.xml"'
                    r'(?:(?!</object>).)*?</object>[ \t]*\r?\n', '', t, flags=re.S)
        if t2 != t:
            write_text(sx, t2)
            rep['notas'].append('Partisans: Gold los trae de serie (CombatSystemParams); se quitó del scenario.xml el evento de '
                                'MH1 sharedDataPartisans.xml (el archivo se conserva)')
    if dst_game == 'mh1' and not os.path.exists(os.path.join(out_dir, 'sharedDataPartisans.xml')):
        rep['notas'].append('MH1 no tiene partisanos de serie: se pueden activar con el interruptor «Partisans» del editor')

    # 5. colores
    if colors:
        st(78, 'Convirtiendo los colores de las naciones')
        rep['colores'] = convert_colors(out_dir, src_game, dst_game, exclude={name, os.path.basename(out_dir)})

    # 6. infraestructura
    st(82, 'Revisando la infraestructura')
    sd = os.path.join(out_dir, 'sharedData.xml')
    pop = total_population(out_dir)
    ref = max([total_population(os.path.join(gamepaths.scen_root(dst_game), s)) for s in OFFICIAL[dst_game]
               if os.path.isdir(os.path.join(gamepaths.scen_root(dst_game), s)) and s != name] or [0])
    info = {'poblacion': pop, 'poblacion_max_juego': ref, 'aplicada': False}
    if os.path.exists(sd):
        cur = transport_levels(sd)
        dflt = transport_levels(os.path.join(sys_dir(dst_game), 'ScenarioDefaults', 'sharedData.xml'))
        already = any(cur.get(lv, {}).get('nMaintenanceCost', 0) * 2 <= d.get('nMaintenanceCost', 0)
                      for lv, d in dflt.items() if d.get('nMaintenanceCost'))
        info.update(antes=cur, ya_rebajados=already)
        do = infra == 'si' or (infra == 'auto' and ref and pop > POP_FACTOR * ref and not already)
        if do:
            reduce_infra(sd)
            info['aplicada'] = True
            info['despues'] = transport_levels(sd)
        elif infra == 'auto':
            info['motivo'] = ('los costes ya están rebajados respecto a %s' % gamepaths.GAMES[dst_game]['short']) if already else \
                             'la población no es mucho mayor que la de los escenarios del juego'
    rep['infraestructura'] = info

    # regionpack
    st(86, 'Revisando el regionpack')
    m = re.search(r'name="strMapName" value="([^"]*)"', read(sx)) if os.path.exists(sx) else None
    pack = m.group(1) if m else None
    missing = pack and not os.path.isdir(os.path.join(gamepaths.maps_dir(dst_game), pack))
    has_src = pack and os.path.isdir(os.path.join(gamepaths.maps_dir(src_game), pack))
    stale = False
    if pack and not missing and regionpack == 'auto':
        # a pack of that name in the target is not enough: Gold's WorldModern was an old hand copy with other regions
        bad = region_mismatch(out_dir, os.path.join(gamepaths.maps_dir(dst_game), pack))
        if any(bad):
            stale = has_src and not any(region_mismatch(out_dir, os.path.join(gamepaths.maps_dir(src_game), pack)))
            alt = None if stale else closest_pack(out_dir, (dst_game, src_game))
            if alt and alt[0] == 0 and alt[1] == dst_game:
                retarget_map(out_dir, pack, alt[2])
                how = ': el escenario pasa a usar %s, que sí coincide' % alt[2]
            elif stale:
                how = ': se convierte el de %s con otro nombre' % gamepaths.GAMES[src_game]['short']
            else:
                how = ' y no hay otro que sí coincida: el juego no creará la partida' + (
                    ' (el más parecido es %s de %s: %d diferencias)' % (alt[2], gamepaths.GAMES[alt[1]]['short'], alt[0]) if alt else '')
            rep['notas'].append('el regionpack %s de %s no coincide con las regiones del escenario (%d sin datos, %d que el mapa no '
                                'tiene)%s' % (pack, gamepaths.GAMES[dst_game]['short'], len(bad[0]), len(bad[1]), how))
    if pack and has_src and (regionpack == 'nuevo' or (regionpack == 'auto' and (missing or stale))):
        new_name = pack if missing and regionpack == 'auto' else '%s %s' % (pack, gamepaths.GAMES[dst_game]['short'])
        if os.path.isdir(os.path.join(gamepaths.maps_dir(dst_game), new_name)):
            rep['notas'].append('regionpack: ya existe %s en %s; el escenario lo usa tal cual' % (new_name, gamepaths.GAMES[dst_game]['short']))
        else:
            import port_regionpack
            rep['regionpack'] = port_regionpack.port_pack(pack, src_game, dst_game, new_name, log=log,
                                                              step=lambda pct, label=None: st(86 + pct / 10, label))
            rep['notas'].append('regionpack convertido: %s' % new_name)
        if new_name != pack:
            retarget_map(out_dir, pack, new_name)
    elif missing:
        rep['notas'].append('el regionpack %s no existe en %s: hay que copiarlo (con las texturas de ese juego)'
                            % (pack, gamepaths.GAMES[dst_game]['short']))

    # 7. what the game needs to load it
    st(96, 'Comprobando que el juego pueda cargarlo')
    rep['notas'] += fix_load_issues(out_dir, dst_game)
    st(98, 'Comprobando el resultado')
    rep['comprobacion'] = self_check(out_dir, dst_game, src_dir, src_game)

    # report (outside the scenario folder)
    d = os.path.join(gamepaths.ROOT, 'backup', 'conversiones')
    os.makedirs(d, exist_ok=True)
    rp = os.path.join(d, '%s - %s a %s - %s.json' % (name, src_game, dst_game, time.strftime('%Y%m%d-%H%M%S')))
    json.dump(rep, open(rp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    rep['informe'] = rp
    return rep


def fix_load_issues(scen_dir, dst_game):
    """Fixes what made a converted scenario fail in the game (found by hand in the 1121 port, PORT_1121_GOLD.md); returns notes.
    a) two research branches retiring the same production (MotorizedInfantry by the scenario's and by Gold's project):
       the second retirement aborts research setup unless bMayAlreadyBeUnavailable (a property in both games' game.dll).
    b) fileMapProperties pointing to another Maps/ folder than strMapName.
    c) empty strMapViewsName: no political fill or icons on the map (the official scenarios use UnifiedMapViews).
    d) sprite names used by the scenario's MKD tables but missing from its own SpriteLib*Units.xml: the game rejects the table."""
    notes = []
    rf = os.path.join(scen_dir, 'sharedDataResearch.xml')
    if os.path.exists(rf):
        t = read(rf)
        blk = r'<object type="ResearchFactoryOutputUnavailableData"[^>]*>(?:(?!</object>).)*</object>'
        name_re = r'name="strFactoryOutputName" value="([^"]*)"'
        names = Counter(m.group(1) for m in (re.search(name_re, b) for b in re.findall(blk, t, re.S)) if m)
        twice = {n for n, k in names.items() if k > 1}

        def sub(m):
            b = m.group(0)
            n = re.search(name_re, b)
            if not n or n.group(1) not in twice or 'bMayAlreadyBeUnavailable' in b:
                return b
            ind = re.search(r'\n([ \t]*)<property name="strFactoryOutputName"', b).group(1)
            nl = '\r\n' if '\r\n' in b else '\n'
            return b[:b.rindex('</object>')].rstrip(' \t') + ind + '<property name="bMayAlreadyBeUnavailable" value="true"/>' + nl + ind[:-1] + '</object>'
        t2 = re.sub(blk, sub, t, flags=re.S)
        if t2 != t:
            write_text(rf, t2)
            notes.append('investigación: producciones retiradas por dos proyectos (%s) marcadas bMayAlreadyBeUnavailable; '
                         'sin eso la partida no arranca' % ', '.join(sorted(twice)))
    sx = os.path.join(scen_dir, 'scenario.xml')
    if os.path.exists(sx):
        t = read(sx)
        pack = map_of(scen_dir)
        t2 = re.sub(r'(name="fileMapProperties" value="[^"]*[/\\]Maps[/\\])([^/\\"]+)([/\\])', lambda m: m.group(1) + pack + m.group(3), t,
                    flags=re.I) if pack else t
        if t2 != t:
            notes.append('scenario.xml: fileMapProperties apunta ahora a Maps/%s, como strMapName' % pack)
        t3 = t2.replace('name="strMapViewsName" value=""', 'name="strMapViewsName" value="UnifiedMapViews"')
        if t3 != t2:
            notes.append('scenario.xml: strMapViewsName vacío → UnifiedMapViews (sin eso el mapa no muestra el relleno político ni los iconos)')
        if t3 != t:
            write_text(sx, t3)
    dl = os.path.join(scen_dir, 'DisplayLibraries')
    libs = [f for f in os.listdir(dl) if f.startswith('SpriteLib') and f.endswith('Units.xml')] if os.path.isdir(dl) else []
    if libs:    # the scenario's own libraries replace the game's
        spr = r'<object type="Sprite"[^>]*>\s*<property name="strName" value="([^"]+)"'
        used = set()
        for f in os.listdir(dl):
            if f.startswith('MKD') and f.endswith('.xml'):
                used |= set(re.findall(r'name="strSpriteName" value="([^"]+)"', read(os.path.join(dl, f))))
        defined = set()
        for f in libs:
            defined |= set(re.findall(spr, read(os.path.join(dl, f))))
        added = []
        for f in libs:
            gf = os.path.join(sys_dir(dst_game), 'DisplayLibraries', 'SpriteLibraries', f)
            if not os.path.exists(gf):
                continue
            new = [m for m in re.finditer(r'[ \t]*' + spr + r'/>.*?\n\t</object>\r?\n', read(gf), re.S)
                   if m.group(1) in used and m.group(1) not in defined]
            if new:
                p = os.path.join(dl, f)
                t = read(p)
                k = t.rindex('</objects>')
                write_text(p, t[:k] + ''.join(m.group(0) for m in new) + t[k:])
                added += ['%s (%s)' % (m.group(1), f) for m in new]
                defined |= {m.group(1) for m in new}
        if added:
            notes.append('sprites que usan las tablas MKD y faltaban en el escenario, copiados de %s: %s'
                         % (gamepaths.GAMES[dst_game]['short'], ', '.join(added)))
        gd = os.path.join(sys_dir(dst_game), 'DisplayLibraries', 'SpriteLibraries')
        for f in os.listdir(gd) if os.path.isdir(gd) else []:
            if f not in libs and f.endswith('.xml'):
                defined |= set(re.findall(spr, read(os.path.join(gd, f))))
        left = sorted(used - defined)
        if left:
            notes.append('sprites usados por las tablas MKD sin definición en ningún sitio (el juego puede rechazar la tabla): %s'
                         % ', '.join(left[:20]))
    # tables MKDTable.xml names (fromFile) that the scenario lacks, e.g. Gold's MKDTablePartisansUnitOrder.xml: a missing one makes
    # the whole sprite map fail to validate, and the game then draws no units or cities
    gm = os.path.join(sys_dir(dst_game), 'DisplayLibraries', 'SpriteMaps')
    copied = []
    for d in (dl, os.path.join(dl, 'SpriteMaps')):
        mt = os.path.join(d, 'MKDTable.xml')
        if not os.path.exists(mt):
            continue
        for f in re.findall(r'fromFile="([^"]+)"', read(mt)):
            if not os.path.exists(os.path.join(d, f)) and os.path.exists(os.path.join(gm, f)):
                shutil.copy2(os.path.join(gm, f), os.path.join(d, f))
                copied.append(os.path.relpath(os.path.join(d, f), scen_dir))
    if copied:
        notes.append('tablas MKD que MKDTable.xml cita y faltaban, copiadas de %s: %s' % (gamepaths.GAMES[dst_game]['short'], ', '.join(copied)))
    added = add_ui_entries(scen_dir, dst_game)
    if added:
        notes.append('ui: iconos e imágenes de %s que faltaban en las tablas propias del escenario, añadidos: %s'
                     % (gamepaths.GAMES[dst_game]['short'], ', '.join(dict.fromkeys(added))))
    return notes


UI_TABLES = (('UnitTemplateIconTable.xml', 'UnitTemplateIconTable', None, 'UnitTemplateIcon', 'strTemplate'),
             ('MediaPack.xml', 'MediaLibrary', 'strName', 'MediaFile', 'strName'))


def _mask(t):
    """Comments blanked out (same length, so positions still match the original text)."""
    return re.sub(r'<!--.*?-->', lambda m: re.sub(r'[^\n]', ' ', m.group(0)), t, flags=re.S)


def _objects(t, typ, key, lo=0, hi=None):
    """[(start of its line, end, key value)] of the <object type=typ> in t[lo:hi]."""
    out = []
    for m in re.finditer(r'([ \t]*)<object type="%s"[^>]*>' % typ, t[:hi]):
        if m.start() >= lo:
            k = re.compile(r'<property name="%s" value="([^"]*)"' % key).search(t, m.end()) if key else None
            out.append((m.start(), _obj_end(t, m.start() + len(m.group(1))), k and k.group(1)))
    return out


def ui_missing(scen_dir, game):
    """{file: [entries of the game's own ui table the scenario's copy lacks]} (unit icons, research pictures)."""
    out = {}
    for fn, outer, okey_, inner, ikey in UI_TABLES:
        p, gf = os.path.join(scen_dir, 'ui', fn), os.path.join(sys_dir(game), 'ui', fn)
        if not (os.path.exists(p) and os.path.exists(gf)):
            continue
        t, g = _mask(read(p)), _mask(read(gf))
        mine = {}     # library names can repeat (Gold has two ResourceIcons)
        for s, e, k in _objects(t, outer, okey_):
            mine.setdefault(k, set()).update(x[2] for x in _objects(t, inner, ikey, s, e))
        out[fn] = [(k, x) for gs, ge, k in _objects(g, outer, okey_) if k in mine
                   for x in _objects(g, inner, ikey, gs, ge) if x[2] not in mine[k]]
    return out


def ui_files(scen_dir):
    """[(file path, table)] the scenario's own ui tables give (file* properties): relative to <scenario>/ui, or
    /../Modern Europe/... from the game's bin folder."""
    out = []
    for fn in (x[0] for x in UI_TABLES):
        p = os.path.join(scen_dir, 'ui', fn)
        if os.path.exists(p):
            out += [(v, fn) for v in re.findall(r'name="file\w*" value="([^"]+)"', _mask(read(p)))]
    return out


def ui_file(scen_dir, p, game):
    """Existing file a ui table's path points to in game (None if missing). .../ui/art/... paths (the editor writes
    ../../../ui/art/...) as image_tools resolves them: the scenario's ui/art overrides the game's; other relative ones in
    <scenario>/ui then <system>/ui; /../ ones from the game's bin folder."""
    from image_tools import ui_art_file
    ui = os.path.join(sys_dir(game), 'ui')
    f = ui_art_file(scen_dir, p, ui)
    if f or re.search(r'ui[\\/]art[\\/]', p, re.I):
        return f
    cand = ([os.path.join(gamepaths.path(game), 'bin', p.lstrip('/\\'))] if p.startswith(('/', '\\'))
            else [os.path.join(scen_dir, 'ui', p), os.path.join(ui, p)])
    return next((c for c in cand if os.path.exists(c)), None)


def add_ui_entries(scen_dir, dst_game):
    """A scenario's own ui/UnitTemplateIconTable.xml or MediaPack.xml replaces the game's: Gold's new units (EarlyBombers,
    Partisans, MotorizedInfantry2...) then have no icon or research picture. Adds the target's missing entries, with their
    paths made absolute to the game's ui folder (as the scenarios write them). Returns the names added."""
    added = []
    for fn, miss in ui_missing(scen_dir, dst_game).items():
        if not miss:
            continue
        p = os.path.join(scen_dir, 'ui', fn)
        t, g = read(p), read(os.path.join(sys_dir(dst_game), 'ui', fn))
        nl = '\r\n' if '\r\n' in t[:4000] else '\n'
        mt = _mask(t)
        spec = {x[0]: x for x in UI_TABLES}[fn]
        cont = {}
        for s, e, k in _objects(mt, spec[1], spec[2]):
            cont.setdefault(k, (s, e))
        text = {}
        for k, (xs, xe, name) in miss:
            blk = re.sub(r'(name="file\w*" value=")(?=art[\\/])', r'\1/../Modern Europe/system/ui/', g[xs:xe])
            text.setdefault(k, []).append(re.sub(r'\r?\n', nl, blk) + nl)
            added.append(name)
        for k in sorted(text, key=lambda k: -cont[k][0]):
            s, e = cont[k]
            pos = t.rindex('\n', 0, mt.rindex('</object>', s, e)) + 1
            t = t[:pos] + ''.join(text[k]) + t[pos:]
        write_text(p, t)
    return added


def country_files(scen_dir):
    """country<Nation>.xml of the nations gamestate.xml lists (the game ignores the others: Deadlock RELOADED keeps a
    countryGansu.xml with regions the map does not have)."""
    gs = os.path.join(scen_dir, 'gamestate.xml')
    names = re.findall(r'<object type="Player"[^>]*>\s*<property name="strName" value="([^"]*)"', read(gs)) if os.path.exists(gs) else []
    from html import unescape
    have = {f.lower(): f for f in os.listdir(scen_dir)}
    return [have[k] for k in ('country%s.xml' % unescape(n).lower() for n in names) if k in have] or \
        [f for f in os.listdir(scen_dir) if f.startswith('country') and f.endswith('.xml')]


def region_mismatch(scen_dir, pack_dir):
    """(map regions the scenario has no data for, scenario regions the map lacks), by name: what makes the game stop at
    CGame::InitGameValidateRegions. regions.bin names pass through map.xml's RegionRename."""
    import mhmap
    from html import unescape      # names in the XML are escaped (&apos;), regions.bin's are not
    mx = os.path.join(pack_dir, 'xml', 'map.xml')
    ren = {unescape(a): unescape(b) for a, b in re.findall(
        r'name="strOldRegionName" value="([^"]*)"\s*/>\s*<property name="strNewRegionName" value="([^"]*)"', read(mx))} \
        if os.path.exists(mx) else {}
    pr = {ren.get(g.name, g.name): g.u_type == 0
          for g in mhmap.read_regions_bin(open(os.path.join(pack_dir, 'xml', 'regions.bin'), 'rb').read())}
    land = {unescape(x) for f in country_files(scen_dir) for x in re.findall(
        r'<object type="Region" name="objGOs">\s*<property name="strName" value="([^"]*)"', read(os.path.join(scen_dir, f)))}
    w = os.path.join(scen_dir, 'waterWorld.xml')
    sea = set(map(unescape, re.findall(r'<object type="Region"[^>]*>\s*<property name="strName" value="([^"]*)"', read(w)))) if os.path.exists(w) else set()
    missing = sorted(n for n, s in pr.items() if n not in ('BasicRegionLists', 'Historic') and n not in (sea if s else land))
    return missing, sorted(n for n in land | sea if n not in pr)


def closest_pack(scen_dir, games):
    """(differences, game, pack) of the installed regionpack whose regions best match the scenario's (0 = exact), or None."""
    cands = [(g, p) for g in games for p in sorted(os.listdir(gamepaths.maps_dir(g)))
             if os.path.exists(os.path.join(gamepaths.maps_dir(g), p, 'xml', 'regions.bin'))]
    return min(((sum(map(len, region_mismatch(scen_dir, os.path.join(gamepaths.maps_dir(g), p)))), g, p) for g, p in cands),
               key=lambda x: (x[0], games.index(x[1])), default=None)


REQUIRED = ('scenario.xml', 'scenarioInfo.xml', 'game.xml', 'gamestate.xml', 'treaties.xml', 'waterWorld.xml',
            'game/namespace.xml', 'game/scenarioDefs.xml', 'ui/namespace.xml', 'ui/UICommandFile.xml', 'ui/UIPreLoopCommandFile.xml')
SPRITE_RE = r'<object type="Sprite"[^>]*>\s*<property name="strName" value="([^"]+)"'


def self_check(d, game, src_dir=None, src_game=None):
    """Checks a converted scenario against every way a conversion failed in the game. [(check, 'error'|'aviso'|'ok', detail)].
    Run at the end of convert(); also «python convert_scenario.py <carpeta> --a gold --comprobar»."""
    try:
        return _self_check(d, game, src_dir, src_game)
    except Exception as e:      # a bug in a check must not fail (and delete) a finished conversion
        return [('comprobacion', 'aviso', 'la comprobación no pudo terminar: %r' % e)]


def _self_check(d, game, src_dir=None, src_game=None):
    from html import unescape
    out = []
    add = lambda k, bad, msg, level='error': out.append((k, level if bad else 'ok', msg if bad else ''))
    sysd = sys_dir(game)
    reg = registered_files(d)
    low = lambda p: os.path.normcase(os.path.normpath(p))
    files = list(scenario_files(d))
    # XML the game loads must parse; text must not have lost characters (read() replaces undecodable bytes)
    bad, lost, up = [], [], []
    wrong = 'nLandHitBonusPct' if game == 'gold' else 'nLandAttackHitBonusPct'     # UnitUpgrade property of the other game
    for rel in files:
        if not rel.lower().endswith('.xml'):
            continue
        try:
            t = read(os.path.join(d, rel))
            ET.fromstring(t.encode('utf-8'))
        except ET.ParseError as e:
            bad.append((rel, str(e)))
        if wrong in t:
            up.append(rel)
        if src_dir and os.path.exists(os.path.join(src_dir, rel)):
            n = lambda p: open(p, 'rb').read().decode('utf-8', 'replace').count('�')
            if n(os.path.join(d, rel)) > n(os.path.join(src_dir, rel)):
                lost.append(rel)
    used = {low(os.path.join(d, f)) for f in reg} | {low(os.path.join(d, f)) for f in REQUIRED}
    add('xml', [r for r, _ in bad if low(os.path.join(d, r)) in used or r.startswith('DisplayLibraries')],
        '; '.join('%s: %s' % x for x in bad[:4]))
    add('xml_sueltos', [r for r, _ in bad if low(os.path.join(d, r)) not in used], ', '.join(r for r, _ in bad[:4]), 'aviso')
    add('codificacion', lost, 'caracteres perdidos en: %s' % ', '.join(lost[:5]))
    bad_t = engine_only(game)
    unk = sorted({'%s (%s)' % (n, rel) for rel in files if rel.lower().endswith('.xml')
                  for m in ENGINE_NAME_RE.finditer(read(os.path.join(d, rel))) for n in m.groups() if n and bad_t(n)})
    add('tipos_motor', unk, 'tipos que %s no define («is not defined» / «not valid for a property of type ObjectType»): %s'
        % (gamepaths.GAMES[game]['short'], ', '.join(unk[:6])))
    have = {os.path.normcase(f.replace('\\', '/')) for f in files}
    ext = [f for f in reg if not os.path.exists(in_game(game, f) if f.startswith('..') else os.path.join(d, f))]
    add('archivos', ext, 'datos compartidos registrados que no existen en %s: %s' % (gamepaths.GAMES[game]['short'], ', '.join(ext)))
    miss = [f for f in REQUIRED if os.path.normcase(f) not in have]
    add('archivos_juego', miss, 'faltan: %s' % ', '.join(miss))
    # scenario menu name
    info = next((os.path.join(d, f) for f in os.listdir(d) if f.lower() == 'scenarioinfo.xml'), None)
    m = re.search(r'name="strName" value="([^"]*)"', read(info)) if info else None
    clash = []
    root = gamepaths.scen_root(game)
    for o in os.listdir(root) if m else []:
        oi = os.path.join(root, o, 'scenarioInfo.xml')
        if o.lower() != os.path.basename(d).lower() and os.path.exists(oi) and \
                re.search(r'name="(?:strName|strDisplayName)" value="%s"' % re.escape(m.group(1)), read(oi)):
            clash.append(o)
    add('nombre', clash, 'scenarioInfo.xml se llama «%s», igual que %s: el menú solo muestra uno' % (m and m.group(1), ', '.join(clash)))
    # map display settings and regionpack
    st = read(os.path.join(d, 'scenario.xml'))
    P = dict(re.findall(r'name="(strMapName|strMapViewsName|fileMapProperties)" value="([^"]*)"', st))
    pack = P.get('strMapName')
    pd = os.path.join(gamepaths.maps_dir(game), pack or '-')
    probs = ['strMapViewsName vacío (sin relleno político ni iconos)'] if not P.get('strMapViewsName') else []
    if pack and '/maps/%s/' % pack.lower() not in P.get('fileMapProperties', '').lower().replace('\\', '/'):
        probs.append('fileMapProperties no apunta a Maps/%s' % pack)
    add('mapa', probs, '; '.join(probs))
    if pack and os.path.exists(os.path.join(pd, 'xml', 'regions.bin')):
        a, b = region_mismatch(d, pd)
        add('regiones', a or b, '%s: %d regiones del mapa sin datos en el escenario (%s), %d del escenario que el mapa no tiene (%s)'
            % (pack, len(a), ', '.join(a[:4]), len(b), ', '.join(b[:4])))
        art = os.path.join(gamepaths.maps_dir(game), 'World', 'art')
        lack = sorted(set(os.listdir(art)) - set(os.listdir(os.path.join(pd, 'art')))) if os.path.isdir(os.path.join(pd, 'art')) else ['art']
        add('arte_mapa', lack, 'faltan en Maps/%s/art: %s' % (pack, ', '.join(lack[:6])))
        import port_regionpack
        mm = os.path.join(pd, 'art', 'MiniMap.tga')
        add('minimapa', os.path.exists(mm) and port_regionpack.blank(mm), 'Maps/%s/art/MiniMap.tga es transparente: el minimapa '
            'sale vacío (se arregla copiando el de World)' % pack, 'aviso')
    else:
        add('regiones', pack, 'el regionpack %s no está en %s' % (pack, gamepaths.GAMES[game]['short']))
    # research
    rf = os.path.join(d, 'sharedDataResearch.xml')
    rfile = rf if os.path.exists(rf) else os.path.join(sysd, 'ScenarioDefaults', 'sharedDataResearch.xml')
    g = research_graph(rfile)
    default = completed_by_default(rfile)
    orphan = sorted({'%s (de %s)' % (q, p) for p, qs in g.items() for q in qs if q not in g})
    add('investigacion_requisitos', orphan, 'requisitos que no existen: %s' % ', '.join(orphan[:8]))
    nodflt = sorted(p for p in ancestors(g, default) if p not in default)
    add('investigacion_por_defecto', nodflt, 'requisitos de proyectos completados por defecto que no lo están: %s' % ', '.join(nodflt[:8]))
    blk =re.findall(r'<object type="ResearchFactoryOutputUnavailableData"[^>]*>(?:(?!</object>).)*</object>', read(rfile), re.S)
    unflagged = Counter(m.group(1) for b in blk if 'bMayAlreadyBeUnavailable' not in b
                        for m in [re.search(r'name="strFactoryOutputName" value="([^"]*)"', b)] if m)
    twice = sorted(n for n, k in unflagged.items() if k > 1)     # the first retirement applied needs no flag
    add('retirada_doble', twice, 'producciones retiradas por dos proyectos sin bMayAlreadyBeUnavailable: %s' % ', '.join(twice))
    refs, ai = Counter(), Counter()
    for f in os.listdir(d):
        if f.endswith('.xml') and (f.startswith('player') or f.startswith('sharedDataAI')):
            for x in re.findall(r'name="strProjectName" value="([^"]*)"', read(os.path.join(d, f))):
                if x not in g:
                    (refs if f.startswith('player') else ai)[x] += 1
    add('investigacion_paises', refs, 'investigación inicial con proyectos que no existen («Couldn\'t find project»): %s' % dict(refs.most_common(6)))
    add('investigacion_ia', ai, 'reglas de IA con proyectos que no existen: %s' % ', '.join(sorted(ai)[:6]), 'aviso')
    if src_dir and src_game and os.path.exists(os.path.join(src_dir, 'sharedDataResearch.xml')):
        g_sd = research_graph(os.path.join(sys_dir(src_game), 'ScenarioDefaults', 'sharedDataResearch.xml'))
        g_s = research_graph(os.path.join(src_dir, 'sharedDataResearch.xml'))
        back = sorted(p for p in g if p in g_sd and p not in g_s)
        # not a load problem: Gold's official Deadlock has them back and loads (restore_removed_research)
        add('investigacion_quitada', back, 'proyectos que el escenario había quitado y han vuelto (lo hace a propósito la opción «devolverlos», como el Deadlock oficial de Gold): %s' % ', '.join(back[:8]), 'aviso')
    # units
    add('mejoras_unidad', up, '%s no existe en UnitUpgrade de %s: %s' % (wrong, gamepaths.GAMES[game]['short'], ', '.join(up)))
    tf = os.path.join(d, 'sharedDataUnitTemplates.xml')
    tf = tf if os.path.exists(tf) else os.path.join(sysd, 'ScenarioDefaults', 'sharedDataUnitTemplates.xml')
    templates = set(re.findall(r'<object type="UnitTemplate"[^>]*>\s*<property name="strName" value="([^"]*)"', read(tf)))
    nounit = Counter(x for f in country_files(d)
                     for x in re.findall(r'<object type="UnitSummary"[^>]*>\s*<property name="strName" value="([^"]*)"',
                                         read(os.path.join(d, f))) if x not in templates)
    add('plantillas', nounit, 'unidades de plantillas que no existen: %s' % dict(nounit))
    uim = ['%s %s' % (f, x[1][2]) for f, v in ui_missing(d, game).items() for x in v]
    add('ui_iconos', uim, 'entradas de %s que faltan en las tablas ui propias (sin icono o imagen): %s'
        % (gamepaths.GAMES[game]['short'], ', '.join(uim[:8])), 'aviso')
    nofile = sorted({'%s (%s)' % (p, fn) for p, fn in ui_files(d) if not ui_file(d, p, game)})
    add('ui_archivos', nofile, '%d imágenes que citan las tablas ui propias y no existen (sin imagen en el juego): %s'
        % (len(nofile), ', '.join(nofile[:6])), 'aviso')
    # sprite tables: every fromFile resolves, every sprite they use is defined where the game looks
    dl = os.path.join(d, 'DisplayLibraries')
    if os.path.isdir(dl):
        nores = ['%s -> %s' % (rel, f) for rel in scenario_files(dl) if rel.endswith('.xml')
                 for f in re.findall(r'fromFile="([^"]+)"', read(os.path.join(dl, rel)))
                 if not os.path.exists(os.path.join(os.path.dirname(os.path.join(dl, rel)), f))]
        add('mkd_fromfile', nores, 'tablas citadas que no existen (no se dibujan unidades ni ciudades): %s' % '; '.join(nores[:6]))
        gl = os.path.join(sysd, 'DisplayLibraries', 'SpriteLibraries')
        for sub, cat in (('', 'SpriteLibraries.xml'), ('SpriteMaps', 'World.xml')):
            md = os.path.join(dl, sub)
            if not os.path.exists(os.path.join(md, 'MKDTable.xml')):
                continue
            used = {unescape(u) for f in os.listdir(md) if f.startswith('MKDTable') and f.endswith('.xml')
                    for u in re.findall(r'name="strSpriteName" value="([^"]+)"', read(os.path.join(md, f)))}
            ld = os.path.join(dl, 'SpriteLibraries') if sub else dl     # the scenario's catalog replaces the game's
            if not os.path.exists(os.path.join(ld, cat)):
                ld, cat = gl, 'World.xml'
            ct = read(os.path.join(ld, cat))
            defined = set(re.findall(SPRITE_RE, ct))
            for f in re.findall(r'fromFile="([^"]+)"', ct):
                p = os.path.join(ld, f) if os.path.exists(os.path.join(ld, f)) else os.path.join(gl, f)
                defined |= set(re.findall(SPRITE_RE, read(p))) if os.path.exists(p) else set()
            left = sorted(used - {unescape(x) for x in defined})
            add('sprites' + (sub and '_' + sub), left, 'sprites de las tablas MKD sin definición (el juego rechaza la tabla): %s'
                % ', '.join(left[:8]))
    if game == 'gold':
        add('partisanos', 'sharedDataPartisans.xml' in reg, 'sigue registrado el evento de partisanos de MH1', 'aviso')
    return out


def map_of(scen_dir):
    sx = os.path.join(scen_dir, 'scenario.xml')
    m = re.search(r'name="strMapName" value="([^"]*)"', read(sx)) if os.path.exists(sx) else None
    return m.group(1) if m else None


def retarget_map(scen_dir, old, new):
    """The scenario switches to regionpack «new» instead of «old» (strMapName and Maps/ paths in scenario.xml)."""
    sx = os.path.join(scen_dir, 'scenario.xml')
    t = read(sx)
    t = t.replace('name="strMapName" value="%s"' % old, 'name="strMapName" value="%s"' % new)
    t = t.replace('/Maps/%s/' % old, '/Maps/%s/' % new)
    write_text(sx, t)


def summary(rep):
    lines = ['%s -> %s' % (rep['origen'], rep['salida'])]
    for a in rep['archivos']:
        lines.append('  %s: %s %s' % (a['archivo'], a['accion'], a.get('estadisticas', '')))
    lines.append('  investigación añadida: %s' % rep['investigacion'].get('anadidos'))
    if rep['investigacion'].get('quitados'):
        lines.append('  investigación quitada: %s' % rep['investigacion']['quitados'])
    if rep['unidades_cambiadas']:
        lines.append('  unidades cambiadas: %s' % rep['unidades_cambiadas'])
    if rep['colores']:
        lines.append('  colores: %s' % rep['colores'])
    i = rep['infraestructura']
    lines.append('  infraestructura: %s (población %s, máx. del juego %s%s)' % (
        'rebajada /10' if i.get('aplicada') else 'sin cambios', i.get('poblacion'), i.get('poblacion_max_juego'),
        ', ' + i['motivo'] if i.get('motivo') else ''))
    for n in rep['notas']:
        lines.append('  nota: ' + n)
    chk = rep.get('comprobacion', [])
    if chk:
        lines.append('  comprobación: %d de %d bien' % (sum(s == 'ok' for _, s, _ in chk), len(chk)))
    lines += ['  PROBLEMA (el juego puede no cargarlo): %s: %s' % (k, m) for k, s, m in chk if s == 'error']
    lines += ['  aviso: %s: %s' % (k, m) for k, s, m in chk if s == 'aviso']
    lines.append('  informe: %s' % rep.get('informe'))
    return '\n'.join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('escenario')
    ap.add_argument('--a', dest='dst', required=True, choices=sorted(gamepaths.GAMES))
    ap.add_argument('--de', dest='src', choices=sorted(gamepaths.GAMES))
    ap.add_argument('--salida')
    ap.add_argument('--colores', action='store_true')
    ap.add_argument('--infra', default='auto', choices=('auto', 'si', 'no'))
    ap.add_argument('--solo-unidades', action='store_true')
    ap.add_argument('--no-completar-nuevas', action='store_true')
    ap.add_argument('--restaurar-investigacion', action='store_true', help='put back the research projects the scenario deleted, '
                    'from the target game\'s tree (as the official Gold Deadlock did); by default they stay deleted')
    ap.add_argument('--no-restaurar-investigacion', action='store_true', help=argparse.SUPPRESS)     # the default now; kept for old scripts
    ap.add_argument('--mantener-evento-partisanos', action='store_true')
    ap.add_argument('--sin-imagenes', action='store_true', help='do not copy images in subfolders (ui/...), except those the scenario\'s own ui tables use')
    ap.add_argument('--regionpack', default='auto', choices=('auto', 'nuevo', 'no'))
    ap.add_argument('--comprobar', action='store_true', help='only check a scenario already converted for the --a game')
    a = ap.parse_args()
    if a.comprobar:
        for k, s, m in self_check(a.escenario, a.dst):
            print('%-6s %-26s %s' % (s, k, m))
        return
    rep = convert(a.escenario, a.dst, a.salida, a.src, a.colores, a.infra, a.solo_unidades, not a.no_completar_nuevas,
                  not a.mantener_evento_partisanos, a.sin_imagenes, a.regionpack,
                  restore_research=a.restaurar_investigacion and not a.no_restaurar_investigacion)
    print(summary(rep))


if __name__ == '__main__':
    main()
