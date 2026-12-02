"""TGW unit models as NEW unit types in an MH1 scenario (made for «Deadlock RELOADED»): every existing unit type, sprite
and model stays; each new type is a copy of the closest MH1 type (stats, factory output, research, icon) drawn with
TGW models, per country for land and air (the TGW nation's own set), one model for ships.

    python tools/tgw_new_units.py <scenario folder>

Edits the folder in place; types already in the scenario are skipped.
"""
import os
import re
import sys
import xml.dom.minidom

import tgw_units as U

# (new template, MH1 template it copies, display name, domain, TGW template (sd.X), sprite alias to copy if not deducible)
NEW = [('GreatWarInfantry', 'PreWarInfantry', 'Great War Infantry', 'Land', 'Infantry1', 'ALIAS_LAND_INFANTRY'),
       ('Landship', 'EarlyTank', 'Landship', 'Land', 'Tanks1', None),
       ('SiegeGuns', 'FieldArtillery', 'Siege Guns', 'Land', 'HeavySiegeGuns', None),
       ('Biplanes', 'PreWarFighters', 'Biplane Fighters', 'Air', 'Fighters1', None),
       ('GreatWarBombers', 'LightBombers', 'Great War Bombers', 'Air', 'Bombers1', None),
       ('RigidAirship', 'HeavyBombers', 'Zeppelin', 'Air', 'RidgidAirship', None),
       ('Dreadnought', 'PreWarBattleship', 'Dreadnought', 'Sea', 'Dreadnought', None),
       ('PreDreadnought', 'PreWarBattleship', 'Pre-Dreadnought', 'Sea', 'PreDreadnoughtBattleship', None),
       ('ArmoredCruiser', 'HeavyCruiser', 'Armored Cruiser', 'Sea', 'ArmoredCruiser', None),
       ('TorpedoBoatDestroyer', 'Destroyer', 'Torpedo Boat Destroyer', 'Sea', 'TorpedoBoatDestroyer', None),
       ('CoastalSubmarine', 'ElectricDieselSubmarine', 'Coastal Submarine', 'Sea', 'CoastalSubmarine', None)]
DESC = {'GreatWarInfantry': 'Rifle infantry of the Great War.', 'Landship': 'The first tanks: slow, armored trench crossers.',
        'SiegeGuns': 'Heavy siege howitzers that smash fortresses.', 'Biplanes': 'Biplane fighters of the Great War.',
        'GreatWarBombers': 'Great War bombers.', 'RigidAirship': 'Rigid airships for long-range bombing.',
        'Dreadnought': 'All-big-gun battleship.', 'PreDreadnought': 'Older mixed-battery battleship.',
        'ArmoredCruiser': 'Large armored cruiser.', 'TorpedoBoatDestroyer': 'Fast torpedo boat destroyer.',
        'CoastalSubmarine': 'Small coastal submarine.'}
FILES = {'Land': (('MKDTableUnitTemplatesLand.xml', 'MKDTableUnitTemplatesLandCombat.xml', 'MKDTableUnitTemplatesLandDecals.xml'),
                  'MKDTableTemplateAliasesLand.xml', 'MKDTableCountryAliasesLand.xml', 'CountryAliasLand', 'SpriteLibLandUnits.xml'),
         'Air': (('MKDTableUnitTemplatesAir.xml', 'MKDTableUnitTemplatesPlanes.xml'),
                 'MKDTableTemplateAliasesAir.xml', 'MKDTableCountryAliasesAir.xml', 'CountryAliasAir', 'SpriteLibAirUnits.xml'),
         'Sea': (('MKDTableUnitTemplatesSea.xml', 'MKDTableUnitTemplatesSeaCombat.xml', 'MKDTableUnitTemplatesSeaWakes.xml'),
                 'MKDTableTemplateAliasesSea.xml', None, None, 'SpriteLibSeaUnits.xml')}
MODULES = U.TGW_MODULES     # or U.SWW_MODULES: SWW models (set before run)
NATIONS = os.path.join('mh2 data', 'shared_wwi', 'defs', 'NationTemplates.xml')     # relative to MODULES
SPRITE_BASE = '/../Modern Europe/system/ui/art/3D/TGW/'

S = None
CRLF = {}


def rd(n):
    raw = open(os.path.join(S, n), 'rb').read()
    CRLF[n] = b'\r\n' in raw
    return raw.decode('utf-8-sig' if raw.startswith(b'\xef\xbb\xbf') else 'utf-8', errors='replace').replace('\r\n', '\n')


def wr(n, t):
    with open(os.path.join(S, n), 'w', encoding='utf-8', newline='\r\n' if CRLF.get(n, True) else '\n') as f:
        f.write(t)


def obj_end(text, a):
    """End (after its line) of the <object> that opens at or after a."""
    depth = 0
    for m in re.finditer(r'<object\b[^>]*?(/?)>|</object>', text[a:]):
        if m.group(0).startswith('</'):
            depth -= 1
        elif not m.group(1):
            depth += 1
        if depth == 0:
            j = text.find('\n', a + m.end())
            return j + 1 if j >= 0 else len(text)
    raise ValueError('unclosed object')


def block(text, pat, start=0):
    """(start, end) of the <object> directly holding the first match of regex pat from 'start', or None."""
    m = re.compile(pat).search(text, start)
    if not m:
        return None
    a = text.rfind('\n', 0, text.rfind('<object ', 0, m.start())) + 1
    return a, obj_end(text, a)


def projects(text, kind, name):
    """(start, end) of every <object type="<kind>..." name="<name>"> block."""
    for m in re.finditer(r'\n[ \t]*<object type="%s\w*" name="%s">' % (kind, name), text):
        yield m.start() + 1, obj_end(text, m.start() + 1)


def sid_set(body, prop, value):
    return re.sub(r'(<property name="%s" value=")[^"]*' % prop, lambda m: m.group(1) + value, body, count=1)


# ------------------------------------------------------------------ game data
def add_data(t, a, label, strings):
    """Unit template, factory output, research project, ordered lists and icon of new type t copied from MH1 type a."""
    ut = rd('sharedDataUnitTemplates.xml')
    if 'strName" value="%s"/>' % t in ut:
        return False
    b = block(ut, r'<property name="strName" value="%s"/>' % re.escape(a))
    body = sid_set(sid_set(ut[b[0]:b[1]], 'strName', t), 'sidDisplayName', 'SID.Game.UnitTemplate.Name.' + t)
    wr('sharedDataUnitTemplates.xml', ut[:b[1]] + body + ut[b[1]:])
    strings['SID.Game.UnitTemplate.Name.' + t] = label

    fa = rd('sharedDataFactories.xml')
    b = block(fa, r'<property name="strUnitType" value="%s"/>' % re.escape(a))
    body = fa[b[0]:b[1]]
    fo_a = re.search(r'<property name="strName" value="([^"]+)"', body).group(1)
    body = sid_set(sid_set(body, 'strName', t), 'strUnitType', t)
    body = sid_set(sid_set(body, 'sidDisplayName', 'SID.Game.FactoryOutput.Name.' + t), 'sidDescription', 'SID.Game.FactoryOutput.Desc.' + t)
    wr('sharedDataFactories.xml', fa[:b[1]] + body + fa[b[1]:])
    strings['SID.Game.FactoryOutput.Name.' + t] = label
    strings['SID.Game.FactoryOutput.Desc.' + t] = DESC[t]

    rs = rd('sharedDataResearch.xml')
    unlock = (r'<object type="ResearchFactoryOutputAvailableData" name="objAvailableFactoryOutputs">\s*'
              r'<property name="strFactoryOutputName" value="%s"/>' % re.escape(fo_a))
    src = next(((x, y) for x, y in projects(rs, 'ResearchProj', 'objResearchProjects') if re.search(unlock, rs[x:y])), None)
    research = None
    if src:     # same branch, prerequisites and default state as the MH1 type's research; unlocks only the new type
        x, y = src
        body = rs[x:y]
        research = (re.search(r'strName" value="([^"]+)"', body).group(1), t if 'strName" value="%s"/>' % t not in rs else 'TGW' + t)
        body = sid_set(body, 'strName', research[1])
        for p, prop in (('Name', 'sidDisplayName'), ('Desc', 'sidDescription'), ('Effect', 'sidEffect')):
            body = sid_set(body, prop, 'SID.Game.ResearchProject.%s.%s' % (p, t))
        ind = re.search(r'\n([ \t]*)<object type="ResearchFactoryOutput', body).group(1)
        body = re.sub(r'[ \t]*<object type="ResearchFactoryOutput(?:Un)?[aA]vailableData".*?</object>\n', '', body, flags=re.S)
        body = re.sub(r'([ \t]*)</object>\n$', lambda m: (
            '%s<object type="ResearchFactoryOutputAvailableData" name="objAvailableFactoryOutputs">\n%s\t<property name="strFactoryOutputName" value="%s"/>\n%s</object>\n%s</object>\n'
            % (ind, ind, t, ind, m.group(1))), body)
        wr('sharedDataResearch.xml', rs[:y] + body + rs[y:])
        strings['SID.Game.ResearchProject.Name.' + t] = label
        strings['SID.Game.ResearchProject.Desc.' + t] = DESC[t]
        strings['SID.Game.ResearchProject.Effect.' + t] = 'Can build %s.' % label

    us = rd('sharedDataUnitTemplateSprites.xml')
    wr('sharedDataUnitTemplateSprites.xml', re.sub(r'([ \t]*)<property name="strTemplateNames" value="%s"/>\n' % re.escape(a),
                                                   lambda m: m.group(0) + '%s<property name="strTemplateNames" value="%s"/>\n' % (m.group(1), t), us))
    ic = rd('ui/UnitTemplateIconTable.xml')
    b = block(ic, r'<property name="strTemplate" value="%s"/>' % re.escape(a))
    if b:
        wr('ui/UnitTemplateIconTable.xml', ic[:b[1]] + sid_set(ic[b[0]:b[1]], 'strTemplate', t) + ic[b[1]:])
    return research or True


def add_player_research(old, new):
    """Every player who starts with research 'old' done also starts with 'new' done."""
    n = 0
    for f in sorted(os.listdir(S)):
        if not (f.startswith('player') and f.endswith('.xml')):
            continue
        x = rd(f)
        b = block(x, r'<property name="strProjectName" value="%s"/>' % re.escape(old))
        if b and 'RESEARCH_COMPLETED' in x[b[0]:b[1]] and 'strProjectName" value="%s"/>' % new not in x:
            wr(f, x[:b[1]] + sid_set(x[b[0]:b[1]], 'strProjectName', new) + x[b[1]:])
            n += 1
    return n


def add_strings(strings):
    st = rd('game/stringTable.xml')
    esc = lambda v: v.replace('&', '&amp;').replace('"', '&quot;').replace('<', '&lt;')
    add = ''.join('\t<string id="%s" value="%s"/>\n' % (k, esc(v)) for k, v in strings.items() if 'id="%s"' % k not in st)
    wr('game/stringTable.xml', st.replace('</stringTable>', add + '</stringTable>'))


# ------------------------------------------------------------------ graphics
def norm(n):
    return re.sub(r'[^a-z]', '', n.lower())


def nation_sets():
    """{normalized TGW / MH1 nation name: TGW country set} from TGW's NationTemplates (eHighResCountrySet)."""
    import mh2_import
    t = open(os.path.join(MODULES, NATIONS), encoding='utf-8', errors='replace').read()
    out = {}
    for m in re.finditer(r'<template type="gs_tbg\.NationTemplate" name="([^"]+)">(.*?)</template>', t, re.S):
        s = re.search(r'eHighResCountrySet" value="([^"]+)"', m.group(2))
        if s:
            for n in (m.group(1), mh2_import.MH1_NAMES.get(m.group(1), '')):
                if n:
                    out.setdefault(norm(n), s.group(1))
    return out


def first_model(tgw_tmpl):
    m = re.search(r'tmplUnit="sd\.%s" eCountrySet="[^"]+" base="([^"]+)"' % re.escape(tgw_tmpl), U._mappings(MODULES))
    return m and m.group(1)


def add_country_aliases(path, ckey, av, label, tgw_tmpl, nsets):
    """Adds country alias «label» to the default and every country of the table: the TGW model of the nation's set (by
    name, else by the prefix of its MH1 sprite), else the default's. Returns (default's MH1 sprite for av, models used)."""
    x = rd(path)
    head = (r'\n([ \t]*)<object type="MKDNode" name="(objNodes|objDefault)">\s*(?:<property name="strKey" value="([^"]+)"/>\s*)?'
            r'<property name="strSubNodeKeyName" value="%s"/>\n' % ckey)
    heads = list(re.finditer(head, x))

    def pick(name, node):
        s = re.search(r'strKey" value="%s"/>\s*<object type="SpriteRefName" name="objDefault">\s*<property name="strSpriteName" value="([^"]+)"'
                      % re.escape(av), node)
        mh1 = s and s.group(1)
        cset = name and nsets.get(norm(name))
        if not cset and mh1:
            cset = next((c for p, c in sorted(U.COUNTRY_SETS.items(), key=lambda pc: -len(pc[0])) if mh1.startswith(p + ' ')), None)
        return mh1, cset and U.model_for(MODULES, tgw_tmpl, cset)

    default = next(h for h in heads if h.group(2) == 'objDefault')
    donor, dmodel = pick(None, x[default.end():obj_end(x, default.start() + 1)])
    dmodel = dmodel or U.model_for(MODULES, tgw_tmpl, 'Generic') or first_model(tgw_tmpl)
    used = set()
    for h in reversed(heads):     # from the end, so earlier offsets stay valid
        model = dmodel if h.group(2) == 'objDefault' else (pick(h.group(3), x[h.end():obj_end(x, h.start() + 1)])[1] or dmodel)
        used.add(model)
        i = h.group(1) + '\t'
        x = x[:h.end()] + ('%s<object type="MKDNode" name="objNodes">\n%s\t<property name="strKey" value="%s"/>\n'
                           '%s\t<object type="SpriteRefName" name="objDefault">\n%s\t\t<property name="strSpriteName" value="TGW %s"/>\n'
                           '%s\t</object>\n%s</object>\n' % (i, i, label, i, i, model, i, i)) + x[h.end():]
    wr(path, x)
    return donor, used


def build_model(model, donor_nif, skinned, turn, notes):
    out = os.path.join(S, 'ui', 'art', '3D', 'TGW')
    nst = os.path.join(MODULES, U.MODELS, model + '.nst')
    try:
        if skinned:
            U.convert_skinned(nst, U.INFANTRY_TEMPLATE, os.path.join(out, model + '.nif'), MODULES, out_kf=os.path.join(out, model + '.kf'))
        else:
            U.convert(nst, donor_nif, os.path.join(out, model + '.nif'), turn=turn)
        print('modelo', model, flush=True)
        return True
    except Exception as e:      # one bad model must not stop the rest
        notes.append('%s: no convertido (%r)' % (model, e))
        return False


def add_graphics(t, a, label, dom, tgw_tmpl, alias_src, nsets, models, notes):
    units, alias_f, country_f, ckey, lib_f = FILES[dom]
    dl = 'DisplayLibraries/'
    na = 'ALIAS_TGW_' + t.upper()
    # 1. template -> new alias, in every per-template table
    for f in units:
        x = rd(dl + f)
        if 'strKey" value="%s"/>' % t in x:
            continue
        b = block(x, r'<property name="strKey" value="%s"/>' % re.escape(a))
        if not b:       # e.g. tanks have no decal
            continue
        body = x[b[0]:b[1]]
        if 'Decals' not in f:
            if 'value="ALIAS_' not in body:     # infantry goes through the unit-order table: copy a node that uses an alias
                a0 = x.rfind('\n', 0, x.rfind('<object type="MKDNode"', 0, x.find('value="ALIAS_'))) + 1
                body = x[a0:obj_end(x, a0)]
            alias_src = alias_src or re.search(r'value="(ALIAS_[A-Z0-9_]+)"', body).group(1)
            body = re.sub(r'value="ALIAS_[A-Z0-9_]+"', 'value="%s"' % na, body)
        body = sid_set(body, 'strKey', t)
        wr(dl + f, x[:b[1]] + body + x[b[1]:])
    # 2. new alias = copy of the MH1 type's alias pointing at the new country alias (land, air) or the new sprite (sea)
    x = rd(dl + alias_f)
    b = block(x, r'<property name="strKey" value="%s"/>' % alias_src)
    body = sid_set(x[b[0]:b[1]], 'strKey', na)
    if dom == 'Sea':
        donor = next(n for n in re.findall(r'strSpriteName" value="([^"]+)"', body) if not n.endswith('Wake'))
        model = U.model_for(MODULES, tgw_tmpl, 'Generic') or first_model(tgw_tmpl)
        body = re.sub(r'(strSpriteName" value=")([^"]+)', lambda m: m.group(0) if m.group(2).endswith('Wake') else m.group(1) + 'TGW ' + model, body)
        picks = {model}
    else:
        av = re.search(r'strKeyName" value="%s"/>\s*<property name="strKeyValue" value="([^"]+)"' % ckey, body).group(1)
        body = re.sub(r'(strKeyName" value="%s"/>\s*<property name="strKeyValue" value=")[^"]+' % ckey, lambda m: m.group(1) + label, body)
        donor, picks = add_country_aliases(dl + country_f, ckey, av, label, tgw_tmpl, nsets)
    wr(dl + alias_f, x[:b[1]] + body + x[b[1]:])
    # 3. one sprite per TGW model, copied from the MH1 type's sprite, and the model itself (converted on that sprite's .nif)
    for model in sorted(picks):
        ensure_sprite(lib_f, donor, model, tgw_tmpl in U.SKINNED, dom == 'Land' and 'Artillery' in (donor or ''), models, notes)


def ensure_sprite(lib_f, donor, model, skinned, turn, models, notes):
    """Sprite «TGW <model>» in DisplayLibraries/<lib_f>: a copy of sprite 'donor' with the TGW model (converted on the
    donor's .nif the first time; infantry gets the three sequences of its own .kf). False if it cannot be made."""
    dl = 'DisplayLibraries/'
    lib = rd(dl + lib_f)
    if 'value="TGW %s"' % model in lib:
        return True
    m = re.search(U._SPRITE % re.escape(donor or ''), lib)
    if not m:
        notes.append('%s: sprite %s no encontrado' % (model, donor))
        return False
    d0 = lib.rfind('\n', 0, m.start()) + 1
    proto, donor_file = lib[d0:obj_end(lib, d0)], m.group(1)
    if model not in models:
        models[model] = build_model(model, nif_path(donor_file), skinned, turn, notes)
    if not models[model]:
        return False
    sp = sid_set(proto, 'strName', 'TGW ' + model).replace(donor_file, SPRITE_BASE + model + '.nif', 1)
    if skinned:     # the three sequences of the TGW .kf
        sp = re.sub(r'\n[ \t]*<object type="AnimationData".*?</object>', '', sp, flags=re.S)
        ind = re.match(r'[ \t]*', sp).group(0) + '\t'
        end = sp.rstrip().rfind('\n') + 1
        sp = sp[:end] + ''.join(
            '%s<object type="AnimationData" name="objAnimations">\n%s\t<property name="strName" value="%s"/>\n'
            '%s\t<property name="fileName" value="%s%s.kf"/>\n%s\t<property name="strSequenceName" value="%s"/>\n%s</object>\n'
            % (ind, ind, an, ind, SPRITE_BASE, model, ind, sq, ind) for an, sq in (('Attack', 'Shoot'), ('Move', 'Move'), ('Idle', 'Idle'))
        ) + sp[end:]
    a3 = lib.rfind('\n', 0, min(i for i in (lib.find('<!-- TGW '), lib.index('<object type="Sprite"')) if i >= 0)) + 1
    wr(dl + lib_f, lib[:a3] + '<!-- TGW %s -->\n' % model + sp + lib[a3:])
    return True


def nif_path(file_name):
    """Disk path of a sprite's .nif: the scenario's own copy first, else the game's."""
    rel = file_name.replace('\\', '/').split('/system/', 1)[1]
    return os.path.join(S, rel) if os.path.isfile(os.path.join(S, rel)) else os.path.join(U.GAME_SYS, rel)


# ------------------------------------------------------------------ out-of-period models of existing units
# (country alias, table, TGW template, replace even the scenario's own model): MH1's infantry is WW2 (Deadlock only
# retextures it); the rest only where the scenario shows MH1's stock model (its own WWI models stay)
PERIOD = [('Infantry', 'Land', 'Infantry1', True), ('Idle Infantry', 'Land', 'Infantry1', True),
          ('Marching Infantry', 'Land', 'Infantry1', True), ('Field Artillery', 'Land', 'FieldArtillery', False),
          ('Heavy Artillery', 'Land', 'HeavySiegeGuns', False), ('Advanced Tanks', 'Land', 'Tanks3', False),
          ('Basic Carrier Fighters', 'Air', 'Fighters1', False), ('Improved Fighters', 'Air', 'Fighters3', False),
          ('Improved Carrier Fighters', 'Air', 'Fighters3', False), ('Advanced Carrier Fighters', 'Air', 'Fighters5', False)]


def _textures(p):
    return sorted(set(re.findall(rb'[\w\- ./\\]+\.(?:tga|dds|bmp)', open(p, 'rb').read().lower())))


def is_stock(file_name):
    """True if the sprite's .nif is MH1's own: not in the scenario, or a copy of the game's (same textures)."""
    rel = file_name.replace('\\', '/').split('/system/', 1)[1]
    p, g = os.path.join(S, rel), os.path.join(U.GAME_SYS, rel)
    return not os.path.isfile(p) or (os.path.isfile(g) and _textures(p) == _textures(g))


def replace_period(scen_dir, models=None):
    """Points the country aliases of PERIOD at TGW models. Returns ([(country, alias, old sprite, TGW model)], notes)."""
    global S
    S = scen_dir
    os.makedirs(os.path.join(S, 'ui', 'art', '3D', 'TGW'), exist_ok=True)
    nsets, notes, done = nation_sets(), [], []
    models = {} if models is None else models
    for dom in ('Land', 'Air'):
        _, _, country_f, ckey, lib_f = FILES[dom]
        files = {m.group(1): m.group(2) for m in re.finditer(U._SPRITE % '([^"]+)', rd('DisplayLibraries/' + lib_f))}
        x = rd('DisplayLibraries/' + country_f)
        head = (r'\n([ \t]*)<object type="MKDNode" name="(objNodes|objDefault)">\s*(?:<property name="strKey" value="([^"]+)"/>\s*)?'
                r'<property name="strSubNodeKeyName" value="%s"/>\n' % ckey)
        for h in reversed(list(re.finditer(head, x))):      # from the end, so earlier offsets stay valid
            a, b = h.end(), obj_end(x, h.start() + 1)
            node, name = x[a:b], h.group(3) or 'Default'
            for alias, d, tgw, always in PERIOD:
                if d != dom:
                    continue
                m = re.search(r'strKey" value="%s"/>\s*<object type="SpriteRefName" name="objDefault">\s*<property name="strSpriteName" value="([^"]+)"'
                              % re.escape(alias), node)
                if not m or m.group(1).startswith('TGW ') or m.group(1) not in files or not (always or is_stock(files[m.group(1)])):
                    continue
                cset = nsets.get(norm(name)) or next((c for p, c in sorted(U.COUNTRY_SETS.items(), key=lambda pc: -len(pc[0]))
                                                      if m.group(1).startswith(p + ' ')), None)
                model = cset and U.model_for(MODULES, tgw, cset)
                if not model or not ensure_sprite(lib_f, m.group(1), model, tgw in U.SKINNED, 'Artillery' in alias, models, notes):
                    continue
                node = node[:m.start(1)] + 'TGW ' + model + node[m.end(1):]
                done.append((name, alias, m.group(1), model))
            x = x[:a] + node + x[b:]
        wr('DisplayLibraries/' + country_f, x)
    sync_keyset()
    for f in os.listdir(os.path.join(S, 'DisplayLibraries')):
        if f.endswith('.xml'):
            xml.dom.minidom.parse(os.path.join(S, 'DisplayLibraries', f))
    return done, notes


def _mkd_keys_used(dl):
    """{key name: [values]} that the scenario's MKD tables use (node keys under strSubNodeKeyName, strKeyName/strKeyValue)."""
    import xml.etree.ElementTree as ET
    out = {}
    prop = lambda e, n: next((p.get('value') for p in e.findall('property') if p.get('name') == n), None)

    def walk(e, sub):
        for c in e.findall('object'):
            k = prop(c, 'strKey')
            if sub and k is not None and c.get('type') == 'MKDNode' and c.get('name') == 'objNodes':
                out.setdefault(sub, []).append(k)
            kn, kv = prop(c, 'strKeyName'), prop(c, 'strKeyValue')
            if kn and kv:
                out.setdefault(kn, []).append(kv)
            walk(c, prop(c, 'strSubNodeKeyName'))
    for f in sorted(os.listdir(dl)):
        if f.startswith('MKD') and f.endswith('.xml') and f != 'MKDKeySet.xml':
            walk(ET.parse(os.path.join(dl, f)).getroot(), None)
    return out


def sync_keyset():
    """MH1 checks every MKD key value against the MKDVList validators of DisplayLibraries/MKDKeySet.xml and, on an unknown one
    (ALIAS_TGW_*, «Landship»...), drops the whole sprite map: no cities, units or political fill (Gold tolerates it).
    Adds the values the tables use and the validators lack. Returns {key: [added]}."""
    n = 'DisplayLibraries/MKDKeySet.xml'
    t, used, added = rd(n), _mkd_keys_used(os.path.join(S, 'DisplayLibraries')), {}
    for key in re.findall(r'name="strKeyName" value="([^"]+)"', t):
        m = re.search(r'(<property name="strKeyName" value="%s"/>(?:(?!</object>\s*</object>).)*?<object type="MKDVList" name="objValidator">)'
                      r'(.*?)(\n(\t*)</object>)' % re.escape(key), t, re.S)
        if not m:
            continue        # key without a value list: any value is valid
        have = set(re.findall(r'value="([^"]+)"', m.group(2)))
        want = [v for v in dict.fromkeys(used.get(key, [])) if v not in have and v != 'None']
        if want:
            t = t[:m.end(2)] + ''.join('\n%s\t<property name="strValidKeys" value="%s"/>' % (m.group(4), v) for v in want) + t[m.end(2):]
            added[key] = want
    if added:
        wr(n, t)
    return added


def run(scen_dir):
    global S
    S = scen_dir
    os.makedirs(os.path.join(S, 'ui', 'art', '3D', 'TGW'), exist_ok=True)
    nsets, models, notes, strings = nation_sets(), {}, [], {}
    for t, a, label, dom, tgw, alias in NEW:
        research = add_data(t, a, label, strings)
        if not research:
            notes.append('%s ya existe: no se toca' % t)
            continue
        if research is not True:
            notes.append('%s: investigación hecha al empezar en %d jugadores' % (t, add_player_research(*research)))
        add_graphics(t, a, label, dom, tgw, alias, nsets, models, notes)
        notes.append('%s (copia de %s)' % (t, a))
    add_strings(strings)
    keys = sync_keyset()
    if keys:
        notes.append('MKDKeySet: %d valores nuevos (%s)' % (sum(map(len, keys.values())), ', '.join(keys)))
    for f in ['sharedDataUnitTemplates.xml', 'sharedDataFactories.xml', 'sharedDataResearch.xml', 'sharedDataUnitTemplateSprites.xml',
              'ui/UnitTemplateIconTable.xml', 'game/stringTable.xml'] + \
             ['DisplayLibraries/' + f for f in os.listdir(os.path.join(S, 'DisplayLibraries')) if f.endswith('.xml')]:
        xml.dom.minidom.parse(os.path.join(S, f))
    notes.append('%d modelos TGW convertidos' % sum(models.values()))
    return notes


if __name__ == '__main__':
    if sys.argv[1:2] == ['--period']:     # out-of-period models of the existing units -> TGW
        done, notes = replace_period(sys.argv[2])
        print('\n'.join(notes + ['%s | %s | %s -> TGW %s' % r for r in done]))
    else:
        print('\n'.join(run(sys.argv[1])))
