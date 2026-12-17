"""Scenario editor functions that work on the map and on shared files.

- mapdata: what the map layers need (owners, culture, terrain, ideology, historic regions,
  alliances, wars and surrendered countries that can be liberated).
- toggle_historic / toggle_alliance: add or remove with one click.
- set_string: visible text of a SID (e.g. renaming a country) in the scenario game/stringTable.xml.
- set_pack: regionpack (map) of the scenario.
- ScenarioDefaults files: game scenarios load their shared data from there; on save you choose
  between replacing the defaults (affects everyone using them) or saving as a new independent scenario.
- ai_summary: how a country's AI reacts (diplomacy, treaties and events with their probability).
"""
import copy
import json
import math
import os
import re
import shutil
import stat
import threading
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

import scenario_core as sc
from scenario_core import prop, objs

DEFAULT_SCENARIOS = {
    'mh1': ['Conclusion of the War', 'Steps to a Global War', 'The End of Diplomacy', 'The Limits of Peace',
            'The Politics of Appeasement', 'The World at War', 'Tutorial'],
}
DEFAULT_SCENARIOS['gold'] = DEFAULT_SCENARIOS['mh1'] + ['Blitzkrieg', 'Clash of Continents', 'Rise of the Reich', 'Southern Star']


# ---------------------------------------------------------------------------------------- archivos externos
def shared_refs(scen_dir):
    """[(value, absolute path)] of the fileSharedData in scenario.xml."""
    f = os.path.join(scen_dir, 'scenario.xml')
    if not os.path.exists(f):
        return []
    txt = open(f, encoding='utf-8', errors='replace').read()
    out = []
    for v in re.findall(r'name="fileSharedData" value="([^"]*)"', txt):
        out.append((v, os.path.abspath(os.path.normpath(os.path.join(scen_dir, v.replace('/', os.sep))))))
    return out


def attach_external(s):
    """Adds to the scenario the shared data living outside its folder (ScenarioDefaults)."""
    s.external = []
    for v, path in shared_refs(s.dir):
        if os.path.exists(path) and path not in s.paths and not path.startswith(os.path.abspath(s.dir) + os.sep):
            s.paths.append(path)
            s.s.open(path)
            s.external.append(path)
    return s.external


def users_of(path):
    """Escenarios cuyo scenario.xml referencia el archivo 'path'."""
    out = []
    for name in sc.scenarios():
        if any(os.path.normcase(p) == os.path.normcase(path) for _, p in shared_refs(os.path.join(sc.SCEN_ROOT, name))):
            out.append(name)
    return out


def external_dirty(s):
    st = s.s
    return [p for p in getattr(s, 'external', []) if p in st.dirty]


def producer_template(s, producer_id):
    producer = s.s.get(producer_id)
    if producer.get('type') != 'Producer' or s.s.doc_of.get(producer) not in s.paths:
        raise ValueError('el productor no pertenece a este escenario')
    resource = prop(producer, 'strResource')
    matches = s.all('ProducerTemplate', pred=lambda el: prop(el, 'strResource') == resource)
    if len(matches) != 1:
        raise ValueError('no se ha encontrado una plantilla única para el recurso %s' % resource)
    return producer, matches[0]


def set_producer_template(s, producer_id, values):
    _, template = producer_template(s, producer_id)
    try:
        multiplier = float(values['multiplier'])
        workers_text, maintenance_text = str(values['workers']), str(values['maintenance'])
        if not re.fullmatch(r'\d+', workers_text) or not re.fullmatch(r'\d+', maintenance_text):
            raise ValueError
        workers = int(workers_text)
        maintenance = int(maintenance_text)
    except (KeyError, TypeError, ValueError, OverflowError):
        raise ValueError('introduce un multiplicador y costes válidos no negativos')
    if not math.isfinite(multiplier) or not 0 <= multiplier <= 3.4028234e38 or workers > 2147483647 or maintenance > 2147483647:
        raise ValueError('introduce un multiplicador y costes válidos no negativos')
    for key, value in (('fMaxMaximizedOutputMultiplier', format(multiplier, '.9g')),
                       ('nMPUsPerBaseOutput', str(workers)), ('nMaintCostPerBaseOutput', str(maintenance))):
        s.s.set_prop(template, key, value)


def _rekey(st, old, new):
    st.docs[new] = st.docs.pop(old)
    for el in st.docs[new].getroot().iter():
        if st.doc_of.get(el) == old:
            st.doc_of[el] = new
    for coll in (st.dirty, st.restructured):
        if old in coll:
            coll.discard(old)
            coll.add(new)


def rename_copy(dst, new_name, local_shared=False):
    """Gives a copied scenario folder its own name in scenario.xml and scenarioInfo.xml (the game menu reads the latter;
    with the base's name the copy does not show up). local_shared: shared data paths point inside the folder."""
    _pin_country_descriptions(dst)
    for fn in ('scenario.xml', 'scenarioInfo.xml'):
        f = os.path.join(dst, fn)
        if not os.path.exists(f):
            continue
        raw = open(f, 'rb').read().decode('utf-8')
        if local_shared and fn == 'scenario.xml':
            # only files that were copied in: a ref to a file the editor could not find keeps its path (else the game
            # stops on "Failed to open file .../sharedData.xml")
            raw = re.sub(r'(name="fileSharedData" value=")[^"]*[\\/]([^"\\/]+)(")',
                         lambda m: m.group(1) + m.group(2) + m.group(3) if os.path.exists(os.path.join(dst, m.group(2))) else m.group(0), raw)
        for k in ('strName', 'strDisplayName'):
            raw = re.sub(r'(name="%s" value=")[^"]*(")' % k, lambda m: m.group(1) + xml_attr(new_name) + m.group(2), raw, count=1)
        open(f, 'wb').write(raw.encode('utf-8'))


def xml_attr(v):
    """Text for a value="..." attribute: a raw '&' (e.g. «Rock & Roll») makes scenario.xml invalid XML."""
    return escape(v, {'"': '&quot;'})


def _rmtree(d):
    """Deletes a folder even with read-only files (copied from a CD or archive): ignore_errors skipped them and left it."""
    def onexc(fn, p, e):
        os.chmod(p, stat.S_IWRITE)
        fn(p)
    shutil.rmtree(d, onexc=onexc)


def _pin_country_descriptions(dst):
    """A Player without sidShortDescription gets SID.Game.Country.Description.<scenario strName>.<country> from the engine:
    once renamed, the stock texts of an official scenario (system/locale/en/stringTableScenarios.xml) no longer match and
    every description is lost. Pins the stock SID on those Players, only when it exists (a SID without text stops the game)."""
    from html import unescape
    sx, gs = os.path.join(dst, 'scenario.xml'), os.path.join(dst, 'gamestate.xml')
    loc = os.path.join(dst, '..', '..', '..', '..', 'system', 'locale', 'en', 'stringTableScenarios.xml')
    m = re.search(r'name="strName" value="([^"]*)"', open(sx, 'rb').read().decode('utf-8')) if os.path.exists(sx) else None
    if not (m and os.path.exists(gs) and os.path.exists(loc)):
        return
    slug = lambda x: re.sub(r'[^a-z0-9]', '', unescape(x).lower())
    pre = 'SID.Game.Country.Description.'
    stock = {slug(c): sid for sid, sc_, c in re.findall(r'id="(%s([^".]*)\.([^"]*))"' % re.escape(pre),
                                                         open(loc, 'rb').read().decode('utf-8', 'replace'))
             if slug(sc_) == slug(m.group(1))}
    if not stock:
        return
    raw = open(gs, 'rb').read().decode('utf-8')

    def pin(b):
        blk = b.group(0)
        n = re.search(r'([ \t]*)<property name="strName" value="([^"]*)"\s*/>(\r?\n)', blk)
        if 'sidShortDescription' in blk or not n or slug(n.group(2)) not in stock:
            return blk
        return blk[:n.end()] + '%s<property name="sidShortDescription" value="%s"/>%s' % (
            n.group(1), stock[slug(n.group(2))], n.group(3)) + blk[n.end():]
    new = re.sub(r'<object type="Player"[^>]*>(?:(?!</object>).)*</object>', pin, raw, flags=re.S)
    if new != raw:
        open(gs, 'wb').write(new.encode('utf-8'))


def save_as_new(s, new_name):
    """Copies the scenario to scenarios/<new_name> with its shared data inside (like a mod) and writes there
    the unsaved changes. The original scenario stays as it was on disk."""
    import scenario_new
    new_name = scenario_new.check_name(new_name)     # same rules as a new scenario: no trailing dot, no NUL/CON…, not taken
    dst = os.path.join(sc.SCEN_ROOT, new_name)
    st = s.s
    moved = []      # (original path, path in the copy)
    state = (set(st.dirty), set(st.restructured))
    try:
        shutil.copytree(s.dir, dst)
        for p in list(s.paths):
            if p in st.docs and p.startswith(os.path.abspath(s.dir) + os.sep):
                q = os.path.join(dst, os.path.relpath(p, s.dir))
            elif p in getattr(s, 'external', []):
                q = os.path.join(dst, os.path.basename(p))
                shutil.copy2(p, q)
            else:
                continue
            if p in st.dirty:
                _rekey(st, p, q)
                moved.append((p, q))
        for r, _, fs in os.walk(dst):       # copy2 keeps read-only (game copied from a CD/archive): saving over it failed
            for f in fs:
                os.chmod(os.path.join(r, f), os.stat(os.path.join(r, f)).st_mode | stat.S_IWRITE)
        written = st.save([q for _, q in moved]) if moved else {'written': [], 'history': None}
        rename_copy(dst, new_name, local_shared=True)
        import scenario_extra
        scenario_extra.ensure_dirs(dst)      # game/ and ui/ with namespace.xml and UICommand*.xml, like ed.exe
    except BaseException:
        # all or nothing: documents back under their original paths with their pending changes, no half-made folder
        for p, q in moved:
            if q in st.docs:
                _rekey(st, q, p)
        st.dirty.clear(); st.dirty.update(state[0])
        st.restructured.clear(); st.restructured.update(state[1])
        if os.path.isdir(dst):
            try:
                _rmtree(dst)
            except OSError:
                pass
        raise
    # the copy's documents leave the store: element ids another open page still holds (a scenario sharing the same
    # ScenarioDefaults file) must not resolve into the new scenario's files; it reopens them from disk
    st.revert([q for _, q in moved])
    for p, _ in moved:
        if os.path.exists(p):       # a document made this session (e.g. new sharedDataEvents.xml) has no original on disk
            st.open(p)      # the original (unchanged, from disk) remains available for other scenarios
    return {'scenario': new_name, 'written': written['written'], 'history': written['history']}


# ---------------------------------------------------------------------------------------- map layers
def _city_region(s):
    out = {}
    for c in s.all('City'):
        out[prop(c, 'strName')] = prop(s.s.parent.get(c), 'strName')
    return out


def mapdata(s):
    st = s.s
    regions = {}
    for r in s.regions(sea=False):
        regions[prop(r, 'strName')] = {'id': st.eid(r), 'owner': prop(r, 'strOwner'), 'controller': prop(r, 'strController'),
                                       'terrain': prop(r, 'strTerrain'), 'culture': prop(r, 'strCulture'),
                                       'colony': prop(r, 'bColony') == 'true'}
    colors = {prop(p, 'strName'): '#' + (prop(p, 'colCountryColor') or '888888').lstrip('#')[:6] for p in s.all('Player')}
    nreg = {}
    for v in regions.values():
        nreg[v['owner']] = nreg.get(v['owner'], 0) + 1
    countries = {}
    for name, c in s.countries().items():
        countries[name] = {'id': st.eid(c), 'gov': prop(c, 'strGovType'), 'capital': prop(c, 'strCapital'),
                           'orig_capital': prop(c, 'strOriginalCapital'), 'regions': nreg.get(name, 0),
                           'color': colors.get(name), 'flag': prop(c, 'strFlagName')}
    historic = {}
    for h in s.all('HistoricCountry'):
        historic.setdefault(prop(h, 'strCountry'), []).extend(prop(k, 'strRegion') for k in objs(h) if prop(k, 'strRegion'))
    alliances = [{'id': st.eid(a), 'name': prop(a, 'strDisplayName') or prop(a, 'strINITAllianceName'),
                  'members': [prop(m, 'strINITCountryName') for m in objs(a) if m.get('type') == 'AllianceMember'],
                  'leader': next((prop(m, 'strINITCountryName') for m in objs(a) if prop(m, 'bOwner') == 'true'), None)}
                 for a in s.all('Alliance')]
    amembers = {a['name']: a['members'] for a in alliances}
    wars = []
    for w in s.all('War'):
        att = [prop(w, 'strINITAttackerCountryName')] + amembers.get(prop(w, 'strINITOffenseAllianceName') or '', [])
        dfn = [prop(w, 'strINITDefenderCountryName')] + amembers.get(prop(w, 'strINITDefenseAllianceName') or '', [])
        wars.append({'id': st.eid(w), 'name': prop(w, 'strDisplayName'), 'attackers': sorted({x for x in att if x}),
                     'defenders': sorted({x for x in dfn if x})})
    opts = s.options()
    cultures = sorted({prop(c, 'strCultureName') for c in s.all('CultureTemplate') if prop(c, 'strCultureName')}
                      | {v['culture'] for v in regions.values() if v['culture']})
    terrains = sorted({v['terrain'] for v in regions.values() if v['terrain']}
                      | {'Plains', 'Hills', 'Mountains', 'Forest', 'Jungle', 'Desert', 'Tundra'})
    govs = sorted(set(opts.get('strGovType', [])) | {c['gov'] for c in countries.values() if c['gov']})
    return {'regions': regions, 'countries': countries, 'historic': historic, 'alliances': alliances, 'wars': wars,
            'cultures': cultures, 'terrains': terrains, 'govs': govs, 'surrendered': surrendered(s, countries, historic)}


def surrendered(s, countries=None, historic=None):
    """Countries without regions on the map and whether they can be liberated in game: they need strCapital and
    strOriginalCapital, and their historic regions must include the region of that city."""
    if countries is None:
        d = mapdata(s)
        return d['surrendered']
    city_reg = _city_region(s)
    out = []
    for name, c in sorted(countries.items()):
        if c['regions']:
            continue
        hist = historic.get(name, [])
        cap = c['capital'] or ''
        reasons = []
        if not cap:
            reasons.append('sin capital (strCapital)')
        if not c['orig_capital']:
            reasons.append('sin capital original (strOriginalCapital)')
        if not hist:
            reasons.append('sin regiones históricas')
        creg = city_reg.get(cap or c['orig_capital'] or '')
        if (cap or c['orig_capital']) and creg is None:
            reasons.append('la ciudad %s no existe' % (cap or c['orig_capital']))
        elif creg and hist and creg not in hist:
            reasons.append('la región de la capital (%s) no está entre sus regiones históricas' % creg)
        out.append({'country': name, 'id': c['id'], 'capital': cap, 'orig_capital': c['orig_capital'],
                    'capital_region': creg, 'historic': hist, 'liberable': not reasons, 'reasons': reasons})
    return out


def toggle_historic(s, country, region, shared=True):
    """Adds or removes a region from a country's historic ones (creates the HistoricCountry if missing).
    shared=False (automatic region flows, saved without asking): a list in a shared ScenarioDefaults file is not changed."""
    st = s.s
    ext = () if shared else set(getattr(s, 'external', []))
    skip = {'added': None, 'note': 'AVISO: %s no cambia como región histórica de %s: esa lista está en un archivo compartido de '
            'ScenarioDefaults (la usan otros escenarios); guarda como escenario nuevo y cámbialo allí' % (region, country)}
    hs = [h for h in s.all('HistoricCountry') if prop(h, 'strCountry') == country]
    for h in hs:
        for k in objs(h):
            if prop(k, 'strRegion') == region:
                if st.doc_of.get(k) in ext:
                    return skip
                st.remove(k)
                return {'added': False, 'note': '%s ya no es región histórica de %s' % (region, country)}
    if hs:
        h = hs[0]
        if st.doc_of.get(h) in ext:
            return skip
    else:
        lists = list(s.all('HistoricCountry'))
        if not lists:
            raise ValueError('el escenario no tiene lista de países históricos (sharedDataHistoricCountries.xml)')
        if st.doc_of.get(lists[0]) in ext:      # the list's parent may be the file root, which has no doc_of
            return skip
        par = st.parent[lists[0]]
        h = ET.Element('object', {'type': 'HistoricCountry', 'name': 'objHistoricCountryList'})
        ET.SubElement(h, 'property', {'name': 'strCountry', 'value': country})
        # alphabetical order as in the original file
        sibs = [c for c in par if c.get('type') == 'HistoricCountry']
        after = [c for c in sibs if (prop(c, 'strCountry') or '') > country]
        st.attach(h, par, index=list(par).index(after[0]) if after else None)
    k = ET.Element('object', {'type': 'NameRegionRefPair', 'name': 'objNameRegionRefPairs'})
    ET.SubElement(k, 'property', {'name': 'strRegion', 'value': region})
    st.attach(k, h)
    return {'added': True, 'note': '%s es ahora región histórica de %s' % (region, country)}


def _alliance_name(al):
    return prop(al, 'strDisplayName') or prop(al, 'strINITAllianceName') or '?'


def leave_alliance(s, al, member):
    """Removes a member from an alliance. If it was the leader, passes it to the next; if nobody is left, the alliance disappears (and wars
    that named it stop doing so). Before, empty or leaderless alliances remained in gamestate.xml."""
    st = s.s
    mem = [m for m in objs(al) if m.get('type') == 'AllianceMember']
    leader = prop(member, 'bOwner') == 'true'
    st.remove(member)
    rest = [m for m in mem if m is not member]
    if not rest:
        key = prop(al, 'strINITAllianceName')
        st.remove(al)
        for w in s.all('War'):
            for k in ('strINITOffenseAllianceName', 'strINITDefenseAllianceName'):
                if key and prop(w, k) == key:
                    st.set_prop(w, k, '')
        return ['alianza %s: desaparece (no quedan miembros)' % _alliance_name(al)]
    if leader:
        st.set_prop(rest[0], 'bOwner', 'true')
        st.set_prop(rest[0], 'bPrincipal', 'true')
        return ['alianza %s: ahora la lidera %s' % (_alliance_name(al), prop(rest[0], 'strINITCountryName'))]
    return []


def toggle_alliance(s, alliance_id, country):
    """Adds or removes a country from an alliance; a country can only be in one alliance."""
    st = s.s
    a = st.get(alliance_id)
    notes = []
    for m in objs(a):
        if m.get('type') == 'AllianceMember' and prop(m, 'strINITCountryName') == country:
            if prop(m, 'bOwner') == 'true' and len([x for x in objs(a) if x.get('type') == 'AllianceMember']) > 1:
                raise ValueError('%s lidera la alianza: elige otro líder (bOwner) antes de quitarlo' % country)
            return {'added': False, 'notes': ['%s sale de %s' % (country, _alliance_name(a))] + leave_alliance(s, a, m)}
    for other in list(s.all('Alliance')):
        if other is a:
            continue
        for m in [x for x in objs(other) if x.get('type') == 'AllianceMember' and prop(x, 'strINITCountryName') == country]:
            notes.append('%s sale de %s (solo puede estar en una alianza)' % (country, _alliance_name(other)))
            notes += leave_alliance(s, other, m)
    m = ET.Element('object', {'type': 'AllianceMember', 'name': 'objAllMembers'})
    ET.SubElement(m, 'property', {'name': 'strINITCountryName', 'value': country})
    st.attach(m, a)
    notes.append('%s entra en %s' % (country, prop(a, 'strDisplayName')))
    return {'added': True, 'notes': notes}


# ---------------------------------------------------------------------------------------- regiones nuevas: mar, traspasos y unidades
def add_sea_region(s, name, mother=None, text=None):
    """Registers a new sea region in waterWorld.xml (next to the mother if any)."""
    st = s.s
    seas = {prop(r, 'strName'): r for r in s.regions(sea=True)}
    if name in seas:
        return ['%s: ya existía en el escenario' % name]
    ww = os.path.abspath(s.path('waterWorld.xml'))
    if not seas and ww not in st.docs:
        raise ValueError('el escenario no tiene waterWorld.xml')
    ref = seas.get(mother) or next(iter(seas.values()), None)
    par = st.parent[ref] if ref is not None else st.docs[ww].getroot()     # waterWorld.xml without seas (scenario from scratch)
    new = ET.Element('object', {'type': 'Region', 'name': ref.get('name', '') if ref is not None else ''})
    sid = sc.region_sid(name)
    for k, v in (('strName', name), ('strOwner', ''), ('strController', ''), ('sidName', sid)):
        ET.SubElement(new, 'property', {'name': k, 'value': v})
    st.attach(new, par, path=st.doc_of[ref] if ref is not None else ww, index=list(par).index(ref) + 1 if ref is not None else None)   # par es la raiz <objects>
    notes = ['%s registrada en waterWorld.xml' % name]
    notes += sc.set_region_string(s, sid, text or sc.spaced_name(name))
    s._opts = None
    return notes


def _fleet_notes(update_notes):
    """Scenario.update moves docked fleets with their city (docked_follow); keep only those notes, the caller writes its own move note."""
    return [n for n in update_notes if n.startswith('flota ')]


def reassign_by_geometry(s, name, geom, sea=False):
    """Everything left inside the new region goes to it: cities and producers (from any region it was
    clipped from) and armies / aircraft (land) or fleets (sea)."""
    from shapely.geometry import Point
    from shapely.prepared import prep
    st = s.s
    notes = []
    if geom is None:
        return notes
    zone = prep(geom.buffer(1e-6))       # once per region: buffering per city/unit took minutes on «Aplicar»
    inside = lambda e: (lambda xy: xy is not None and zone.covers(Point(xy[0], xy[1])))(sc.parse_vec(prop(e, 'vecPosition')))
    if not sea:
        land = {prop(r, 'strName'): r for r in s.regions(sea=False)}
        new = land.get(name)
        if new is None:
            return notes
        for t in ('City', 'Producer'):
            for c in s.all(t):
                if st.parent.get(c) is not new and inside(c):
                    old = prop(st.parent[c], 'strName')
                    moved = s.update(st.eid(c), {'__region': name})
                    notes.append('%s %s pasa de %s a %s' % ('ciudad' if t == 'City' else 'recurso', prop(c, 'strName'), old, name))
                    notes += _fleet_notes(moved)
        kinds = ('Army', 'AirForce', 'Fleet')   # fleets docked in a port left inside also move
    else:
        kinds = ('Fleet',)
    land_names = {prop(r, 'strName') for r in s.regions(sea=False)}
    if not sea:
        # docked fleets without position: if their region was left without a port and the port went to the new one, they follow it
        lands = {prop(r, 'strName'): r for r in s.regions(sea=False)}
        has_port = lambda r: r is not None and any(c.get('type') == 'City' and prop(c, 'strPortForRegion') for c in objs(r))
        if has_port(lands.get(name)):
            for g in s.all('Fleet'):
                w = prop(g, 'strRegion')
                if w in lands and w != name and not prop(g, 'vecPosition') and not has_port(lands[w]):
                    st.set_prop(g, 'strRegion', name)
                    notes.append('flota %s (%s) sigue a su puerto: pasa de %s a %s' % (prop(g, 'strName'), prop(g, 'strOwner'), w, name))
    for t in kinds:
        for g in s.all(t):
            if t == 'Fleet' and not sea and prop(g, 'strRegion') not in land_names:
                continue        # a fleet at sea does not move to a land region
            if prop(g, 'strRegion') != name and inside(g):
                notes.append('%s %s (%s) pasa de %s a %s' % ({'Army': 'ejército', 'AirForce': 'aviación', 'Fleet': 'flota'}[t],
                                                             prop(g, 'strName'), prop(g, 'strOwner'), prop(g, 'strRegion'), name))
                st.set_prop(g, 'strRegion', name)
    return notes


def reassign_ports(s, name, geom, geom_of, max_dist=1.5):
    """New sea region (e.g. clipped from another sea one): port cities whose port faces another sea region
    and that are closer to the new one get their port in it (strPortForRegion). geom_of(name) gives the shape of
    a map region."""
    from shapely.geometry import Point
    notes = []
    if geom is None:
        return notes
    cache = {}
    for c in s.all('City'):
        port = prop(c, 'strPortForRegion')
        if not port or port == name:
            continue
        xy = sc.parse_vec(prop(c, 'vecPosition'))
        if xy is None:
            continue
        pt = Point(xy[0], xy[1])
        d_new = geom.distance(pt)
        if d_new > max_dist:
            continue
        if port not in cache:
            cache[port] = geom_of(port)
        g_old = cache[port]
        if g_old is not None and d_new >= g_old.distance(pt):
            continue
        s.s.set_prop(c, 'strPortForRegion', name)
        notes.append('puerto de %s: pasa de %s a %s' % (prop(c, 'strName'), port, name))
    return notes


def unit_conflicts(s, name):
    """Armies and aircraft in the new region that belong to a country other than the region owner."""
    reg = next((r for r in s.regions(sea=False) if prop(r, 'strName') == name), None)
    if reg is None:
        return []
    owner = prop(reg, 'strOwner')
    out = []
    for t in ('Army', 'AirForce', 'Fleet'):
        for g in s.all(t):
            if prop(g, 'strRegion') == name and prop(g, 'strOwner') != owner:
                xy = sc.parse_vec(prop(g, 'vecPosition'))
                out.append({'id': s.s.eid(g), 'kind': t, 'unit': prop(g, 'strName'), 'owner': prop(g, 'strOwner'),
                            'region': name, 'region_owner': owner, 'xy': list(xy[:2]) if xy else None})
    return out


def resolve_unit(s, uid, action, target=None, xy=None):
    """action 'owner': the unit goes to the region owner country; 'move': it moves to region 'target' (center xy)."""
    st = s.s
    g = st.get(uid)
    if action == 'owner':
        reg = next((r for r in s.regions(sea=False) if prop(r, 'strName') == prop(g, 'strRegion')), None)
        new_owner = prop(reg, 'strOwner')
        s.update(uid, {'strOwner': new_owner})
        return '%s pasa a ser de %s' % (prop(g, 'strName'), new_owner)
    if action == 'move':
        st.set_prop(g, 'strRegion', target)
        if xy:
            parts = (prop(g, 'vecPosition') or '').strip('[] ').split(',')
            z = parts[2].strip() if len(parts) > 2 else '0'
            st.set_prop(g, 'vecPosition', '[%r, %r, %s]' % (float(xy[0]), float(xy[1]), z))
        return '%s (%s) se traslada a %s' % (prop(g, 'strName'), prop(g, 'strOwner'), target)
    return '%s se queda donde está' % prop(g, 'strName')


# ---------------------------------------------------------------------------------------- multiple selection
def at_war_from_start(s, a, b):
    """Are a and b on opposite sides of a war that already exists at scenario start (gamestate)?"""
    amembers = {prop(x, 'strName'): [prop(m, 'strINITCountryName') for m in objs(x) if m.get('type') == 'AllianceMember']
                for x in s.all('Alliance')}
    for w in s.all('War'):
        att = {prop(w, 'strINITAttackerCountryName')} | set(amembers.get(prop(w, 'strINITOffenseAllianceName') or '', []))
        dfn = {prop(w, 'strINITDefenderCountryName')} | set(amembers.get(prop(w, 'strINITDefenseAllianceName') or '', []))
        if (a in att and b in dfn) or (a in dfn and b in att):
            return True
    return False


def bulk_regions(s, regions, values):
    """Applies the same values (owner, controller, terrain, culture) to several regions."""
    land = {prop(r, 'strName'): r for r in s.regions(sea=False)}
    notes = []
    own, ctl = values.get('strOwner'), values.get('strController')
    if own and ctl and own != ctl and not at_war_from_start(s, own, ctl):
        raise ValueError('el controlador solo puede ser distinto del propietario si %s y %s están en guerra desde el inicio '
                         'del escenario: crea antes esa guerra (selección múltiple de entidades políticas → Guerra inicial)' % (own, ctl))
    for n in regions:
        r = land.get(n)
        if r is None:
            notes.append('%s: sin datos en el escenario (¿mar?)' % n)
            continue
        vals = {k: v for k, v in values.items() if v and prop(r, k) != v}
        if vals:
            s.update(s.s.eid(r), vals)
            notes.append('%s: %s' % (n, ', '.join('%s=%s' % (k[3:], v) for k, v in vals.items())))
    if own:
        notes += unsurrender(s, own, regions[0] if regions else None)
    return notes


def set_region_population(s, region, population):
    """Inhabitants set by hand for a region (without subtracting them from another)."""
    reg = next((r for r in s.regions(sea=False) if prop(r, 'strName') == region), None)
    if reg is None:
        return []
    s.s.set_prop(reg, 'nPopulation', str(int(population)))
    return ['%s: %s hab. (puestos a mano)' % (region, int(population))]


def set_historic(s, region, countries):
    """Makes the region historic of exactly 'countries' (removed from the other historic countries).
    Used by automatic region flows (register, Adecuar) that save without asking: shared ScenarioDefaults lists are left alone."""
    notes = []
    want = set(countries or [])
    have = {prop(h, 'strCountry') for h in s.all('HistoricCountry') if any(prop(k, 'strRegion') == region for k in objs(h))}
    for c in sorted(have - want) + sorted(want - have):
        notes.append(toggle_historic(s, c, region, shared=False)['note'])
    return notes


def historic_all(s, country, mode='add', controlled=False):
    """«Todas las regiones actuales»: the country's historic regions (HistoricCountry, used to release / liberate it)
    get every region it owns now (controlled=True: also those it occupies). mode 'add' keeps the ones it had, 'replace'
    leaves only the current ones. A list in a shared ScenarioDefaults file is not changed (shared=False). The coveted
    territories (player region lists) are not touched."""
    if country not in s.countries():
        raise ValueError('no existe el país «%s»' % country)
    if mode not in ('add', 'replace'):
        raise ValueError('modo no válido: %s (add o replace)' % mode)
    if not s.all('HistoricCountry'):
        raise ValueError('el escenario no tiene lista de países históricos (sharedDataHistoricCountries.xml)')
    regs = list(dict.fromkeys(prop(r, 'strName') for r in s.regions(sea=False)
                              if prop(r, 'strOwner') == country or controlled and prop(r, 'strController') == country))
    if not regs and mode == 'replace':
        raise ValueError('%s no tiene regiones: no se reemplazan sus regiones históricas por ninguna' % country)
    have = {prop(k, 'strRegion') for h in s.all('HistoricCountry') if prop(h, 'strCountry') == country for k in objs(h)}
    todo = [r for r in regs if r not in have] + (sorted(have - set(regs)) if mode == 'replace' else [])
    res = [toggle_historic(s, country, r, shared=False) for r in todo]
    done = [x for x in res if x['added'] is not None]
    notes = ['%s: %d regiones históricas añadidas y %d quitadas' % (country, sum(1 for x in done if x['added']),
                                                                     sum(1 for x in done if x['added'] is False))]
    if len(done) < len(res):
        notes.append('AVISO: %d regiones no cambian: la lista histórica de %s está en un archivo compartido de ScenarioDefaults '
                     '(la usan otros escenarios); guarda como escenario nuevo y cámbialo allí' % (len(res) - len(done), country))
    return notes


def add_to_historic(s, country, regions):
    notes = []
    have = set()
    for h in s.all('HistoricCountry'):
        if prop(h, 'strCountry') == country:
            have |= {prop(k, 'strRegion') for k in objs(h)}
    for r in regions:
        if r not in have:
            notes.append(toggle_historic(s, country, r)['note'])
    return notes


def alliance_add(s, countries, alliance_id=None, new_name=None):
    """Puts several countries in an alliance (existing or new; the first one leads the new one)."""
    st = s.s
    notes = []
    if alliance_id:
        a = st.get(alliance_id)
    else:
        name = (new_name or '').strip()
        if not name:
            raise ValueError('falta el nombre de la alianza nueva')
        same = next((x for x in s.all('Alliance') if name.lower() in ((prop(x, 'strDisplayName') or '').lower(),
                                                                       (prop(x, 'strINITAllianceName') or '').lower())), None)
        if same is not None:      # «alianza nueva» with the name of an existing one: that one is used (before, another identical one was created)
            return alliance_add(s, countries, st.eid(same))
        existing = s.all('Alliance')
        mgr = st.parent[existing[0]] if existing else next(iter(s.all('AllianceManager')), None)
        if mgr is None:
            raise ValueError('el escenario no tiene AllianceManager en gamestate.xml')
        a = ET.Element('object', {'type': 'Alliance', 'name': 'objAllAlliances'})
        ET.SubElement(a, 'property', {'name': 'strDisplayName', 'value': name})
        ET.SubElement(a, 'property', {'name': 'strINITAllianceName', 'value': name})
        idx = list(mgr).index(existing[-1]) + 1 if existing else None
        st.attach(a, mgr, index=idx)
        notes.append('alianza nueva «%s»' % name)
    members = {prop(m, 'strINITCountryName') for m in objs(a) if m.get('type') == 'AllianceMember'}
    for i, c in enumerate(countries):
        if c in members:
            continue
        r = toggle_alliance(s, st.eid(a), c)
        notes += r['notes']
        if not alliance_id and i == 0:   # leader of the new alliance
            m = [x for x in objs(a) if x.get('type') == 'AllianceMember'][-1]
            st.set_prop(m, 'bOwner', 'true')
            st.set_prop(m, 'bPrincipal', 'true')
    return {'notes': notes, 'id': st.eid(a)}


def alliance_of(s, country):
    """strINITAllianceName of the starting alliance the country belongs to ('' if none)."""
    for al in s.all('Alliance'):
        if any(m.get('type') == 'AllianceMember' and prop(m, 'strINITCountryName') == country for m in objs(al)):
            return prop(al, 'strINITAllianceName') or ''
    return ''


def create_wars(s, attacker, defenders, name=None):
    """Initial wars (gamestate): one per defender, as in the game scenarios. A side whose country is in a starting alliance
    names that alliance: with the field empty the engine deletes the war on load («had alliance facade … lone country»)."""
    st = s.s
    wars = s.all('War')
    mgr = st.parent[wars[0]] if wars else (st.parent[s.all('Alliance')[0]] if s.all('Alliance') else next(iter(s.all('AllianceManager')), None))
    if mgr is None:
        raise ValueError('no encuentro dónde van las guerras (AllianceManager de gamestate.xml)')
    notes = []
    off = alliance_of(s, attacker)
    for d in defenders:
        if d == attacker:
            continue
        dfn = alliance_of(s, d)
        if off and off == dfn:
            notes.append('%s y %s están en la misma alianza (%s): no pueden estar en guerra' % (attacker, d, off))
            continue
        # one war per pair of sides: a country of an alliance already at war stands for all its members
        mine = {off or attacker, dfn or d}
        if any({prop(w, 'strINITOffenseAllianceName') or prop(w, 'strINITAttackerCountryName'),
                prop(w, 'strINITDefenseAllianceName') or prop(w, 'strINITDefenderCountryName')} == mine for w in wars):
            notes.append('%s y %s ya están en guerra' % (attacker, d))
            continue
        w = ET.Element('object', {'type': 'War', 'name': 'objAllWars'})
        for k, v in (('strDisplayName', name or '%s - %s War' % (attacker, d)), ('strINITOffenseAllianceName', off),
                     ('strINITDefenseAllianceName', dfn), ('strINITAttackerCountryName', attacker), ('strINITDefenderCountryName', d)):
            ET.SubElement(w, 'property', {'name': k, 'value': v})
        st.attach(w, mgr, index=(list(mgr).index(wars[-1]) + 1) if wars else None)
        wars.append(w)
        notes.append('guerra: %s ataca a %s' % (attacker, d) + (' (con toda su alianza: %s)' % ' / '.join(x for x in (off, dfn) if x)
                                                                   if off or dfn else ''))
    return notes


def create_flows(s, origin, targets, kind='trade'):
    """Trade agreements (objFlows) or aid (objAidFlows) from 'origin' to each destination, in WorldMarket of game.xml."""
    st = s.s
    name = 'objFlows' if kind == 'trade' else 'objAidFlows'
    market = next(iter(s.all('WorldMarket')), None)
    if market is None:
        raise ValueError('el escenario no tiene WorldMarket (game.xml)')
    have = {(prop(f, 'strFromCountry'), prop(f, 'strToCountry')) for f in objs(market) if f.get('name') == name}
    notes = []
    for t in targets:
        if t == origin or (origin, t) in have:
            continue
        f = ET.Element('object', {'type': 'Flow', 'name': name})
        ET.SubElement(f, 'property', {'name': 'strFromCountry', 'value': origin})
        ET.SubElement(f, 'property', {'name': 'strToCountry', 'value': t})
        st.attach(f, market)
        notes.append('%s: %s → %s' % ('comercio' if kind == 'trade' else 'ayuda', origin, t))
    return notes


# ---------------------------------------------------------------------------------------- textos y regionpack
def _list_string_table(s, game_dir):
    """game/namespace.xml must name stringTable.xml, else the game ignores it and a SID only defined there stops the load
    («is not valid for a property of type StringID»; seen on Gold with a «Guardar como» copy of The Politics of Appeasement).
    Through the Store: written on «Guardar», undone by «Revertir» (before, it was written to disk at once)."""
    st = s.s
    ns = os.path.abspath(os.path.join(game_dir, 'namespace.xml'))
    if ns not in st.docs and not os.path.exists(ns):
        files = '<file name="scenarioDefs.xml"/>' if os.path.exists(os.path.join(game_dir, 'scenarioDefs.xml')) else ''
        st.new_doc(ns, '<namespace name="Name Space" version="0.1">%s<stringTable filename="stringTable.xml"/></namespace>' % files)
    else:
        root = st.open(ns).getroot()
        if root.find('stringTable') is None:
            e = ET.SubElement(root, 'stringTable', {'filename': 'stringTable.xml'})
            st.parent[e], st.doc_of[e] = root, ns
            st.dirty.add(ns)
            st.restructured.add(ns)
    if ns not in s.paths:
        s.paths.append(ns)


def set_string(s, sid, value):
    """Visible text of a SID in the scenario game/stringTable.xml (creates it if missing)."""
    if not re.fullmatch(r'SID(\.[A-Za-z0-9_\-]+)+', sid or ''):
        # the game's schema only accepts SID.x.y ids: one FSID.* entry makes the whole scenario fail to load («Error creating game»)
        raise ValueError('identificador de texto no válido para el escenario: %s (debe ser SID.…)' % sid)
    return put_string(s, sid, value)[0]


def put_string(s, sid, value):
    """set_string without the SID check (scenario_core.set_region_string also takes ids already in use).
    Through the Store: written on «Guardar», undone by «Revertir». Returns (path, added: the SID was new)."""
    path = os.path.abspath(os.path.join(s.dir, 'game', 'stringTable.xml'))
    st = s.s
    added = False
    if path not in st.docs and not os.path.exists(path):      # new file on «Guardar», like every other edit
        st.new_doc(path, '<stringTable existence="optional"></stringTable>')
    _list_string_table(s, os.path.dirname(path))
    root = st.open(path).getroot()
    for e in root.iter('string'):
        if e.get('id') == sid:
            if e.get('value') != value:
                e.set('value', value)
                st.dirty.add(path)
            break
    else:
        e = ET.SubElement(root, 'string', {'id': sid, 'value': value})
        st.parent[e] = root
        st.doc_of[e] = path
        st.dirty.add(path)
        st.restructured.add(path)
        added = True
    if path not in s.paths:
        s.paths.append(path)
    s.strings[sid] = value
    return path, added


def set_pack(s, pack):
    """Changes the scenario regionpack (strMapName and fileMapProperties of scenario.xml)."""
    sx = s.all('Scenario', lambda f: f == 'scenario.xml')
    disp = next((o for o in sx[0].iter('object') if o.get('type') == 'ScenarioDisplaySettings'), None) if sx else None
    if disp is None:
        raise ValueError('scenario.xml no tiene ScenarioDisplaySettings')
    s.s.set_prop(disp, 'strMapName', pack)
    s.s.set_prop(disp, 'fileMapProperties', '/../Modern Europe/system/DisplayLibraries/Maps/%s/xml/properties.xml' % pack)
    return ['regionpack: %s' % pack] + fix_sprite_map(s)


def fix_sprite_map(s):
    """strSpriteMapName in scenario.xml must name a file that exists in DisplayLibraries/SpriteMaps (the game only
    has World.xml). If it names another (e.g. the regionpack one, «Tamriel»), the game does not load the map graphics and all
    regions show black («Error loading sprite map»). It is set to «World»."""
    sx = s.all('Scenario', lambda f: f == 'scenario.xml')
    disp = next((o for o in sx[0].iter('object') if o.get('type') == 'ScenarioDisplaySettings'), None) if sx else None
    if disp is None:
        return []
    cur = prop(disp, 'strSpriteMapName')
    if not cur:
        return []
    d = os.path.join(sc.GAME, 'Modern Europe', 'system', 'DisplayLibraries', 'SpriteMaps')
    if os.path.exists(os.path.join(d, cur + '.xml')) or not os.path.isdir(d):
        return []
    s.s.set_prop(disp, 'strSpriteMapName', 'World')
    return ['strSpriteMapName «%s» no existe en DisplayLibraries/SpriteMaps: pasa a «World» (si no, el mapa sale negro)' % cur]


FLAT_CAMERA = 'WorldUnifiedFlat'


def _display(s):
    sx = s.all('Scenario', lambda f: f == 'scenario.xml')
    return next((o for o in sx[0].iter('object') if o.get('type') == 'ScenarioDisplaySettings'), None) if sx else None


def tilt_state(s):
    d = _display(s)
    return (prop(d, 'strCameraSettingsName') or 'WorldUnified') != FLAT_CAMERA if d is not None else True


def set_tilt(s, enable):
    """3D map tilt: WorldUnified (tilts up to 55° when zooming in) or WorldUnifiedFlat (always top-down)."""
    d = _display(s)
    if d is None:
        raise ValueError('scenario.xml no tiene ScenarioDisplaySettings')
    s.s.set_prop(d, 'strCameraSettingsName', 'WorldUnified' if enable else FLAT_CAMERA)
    return ['inclinación 3D %s' % ('activada' if enable else 'desactivada (cámara %s)' % FLAT_CAMERA)]


def ensure_flat_camera():
    """Creates DisplayLibraries/CameraSettings/WorldUnifiedFlat.xml (copy of WorldUnified without elevation) if missing.
    Returns the created path or None."""
    d = os.path.join(sc.GAME, 'Modern Europe', 'system', 'DisplayLibraries', 'CameraSettings')
    src, dst = os.path.join(d, 'WorldUnified.xml'), os.path.join(d, FLAT_CAMERA + '.xml')
    if os.path.exists(dst) or not os.path.exists(src):
        return None
    txt = open(src, encoding='utf-8').read()
    txt = re.sub(r'(name="f(?:Default|Max)Elevation" value=")[^"]*(")', r'\g<1>0.0\2', txt)
    open(dst, 'w', encoding='utf-8', newline='').write(txt)
    return dst


def set_playable(s, countries):
    """List of playable countries from scenarioInfo.xml (objPlayableCountries)."""
    st = s.s
    info = s.all('ScenarioInfo')
    if not info:
        raise ValueError('el escenario no tiene scenarioInfo.xml')
    info = info[0]
    for c in [c for c in objs(info) if c.get('name') == 'objPlayableCountries']:
        st.remove(c)
    for name in countries:
        w = ET.Element('object', {'type': 'WrappedString', 'name': 'objPlayableCountries'})
        ET.SubElement(w, 'property', {'name': 'strString', 'value': name})
        st.attach(w, info)
    # the game also reads it from the nation itself (MECountry eCountryType + bNonPlayable) and its Player in gamestate.xml:
    # with only scenarioInfo changed, a FEATURED nation could be picked but stayed out of the in-game score list
    want = set(countries)
    for name, c in s.countries().items():
        on = name in want
        typ = prop(c, 'eCountryType')
        if on and typ != 'COUNTRYTYPE_PLAYABLE':
            st.set_prop(c, 'eCountryType', 'COUNTRYTYPE_PLAYABLE')
        elif not on and typ == 'COUNTRYTYPE_PLAYABLE':
            st.set_prop(c, 'eCountryType', 'COUNTRYTYPE_FEATURED')
        if prop(c, 'bNonPlayable') != ('false' if on else 'true'):
            st.set_prop(c, 'bNonPlayable', 'false' if on else 'true')
    for p in s.all('Player'):
        if prop(p, 'strName') in s.countries() and prop(p, 'bNonPlayable') != ('false' if prop(p, 'strName') in want else 'true'):
            st.set_prop(p, 'bNonPlayable', 'false' if prop(p, 'strName') in want else 'true')
    return ['%d países jugables' % len(countries)]


# ---------------------------------------------------------------------------------------- IA
DRP_ES = {
    'DRP_EVENT__START_WAR': 'Alguien empieza una guerra', 'DRP_EVENT__MAKE_PEACE': 'Se firma la paz',
    'DRP_EVENT__START_ALLIANCE_WAR': 'Una alianza entra en guerra', 'DRP_EVENT__JOIN_ALLIANCE_WAR': 'Se une a una guerra de alianza',
    'DRP_EVENT__DEFENSE_PACT_RATIFIED': 'Pacto defensivo firmado', 'DRP_EVENT__DEFENSE_PACT_CANCELLED': 'Pacto defensivo roto',
    'DRP_EVENT__NON_AGGRESSION_RATIFIED': 'Pacto de no agresión firmado', 'DRP_EVENT__NON_AGGRESSION_CANCELLED': 'Pacto de no agresión roto',
    'DRP_EVENT__MILITARY_ACCESS_RATIFIED': 'Acceso militar concedido', 'DRP_EVENT__MILITARY_ACCESS_CANCELLED': 'Acceso militar retirado',
    'DRP_EVENT__TERRITORIAL_TRANSFER_PROPOSED': 'Propone ceder territorio', 'DRP_EVENT__UPDATE_FOR_FLOWS': 'Comercio y ayuda (cada turno)',
}


def _args(el):
    out = []
    for al in objs(el):
        if al.get('type') == 'ArgumentList':
            for a in objs(al):
                out.append('%s = %s' % (prop(a, 'strName'), prop(a, 'nValue') if prop(a, 'nValue') is not None else prop(a, 'strValue') or ''))
    return out


def ai_summary(s, country):
    st = s.s
    pd = next((p for p in s.all('MEPlayerData') if prop(p, 'strOwner') == country), None)
    if pd is None:
        raise ValueError('no hay datos de jugador para %s' % country)
    drp_name = prop(pd, 'strDipRelProcListName')
    te_name = prop(pd, 'strAITreatyEvalListName')
    templates = {}
    for p in s.paths:
        for el in st.docs[p].getroot().iter('object'):
            n = prop(el, 'strName')
            if n and (el.get('type') or '').startswith(('DRP', 'TE')):
                templates[(el.get('type')[:2] if el.get('type').startswith('TE') else 'DRP', n)] = el
    out = {'country': country, 'player_id': st.eid(pd), 'reactions_list': drp_name, 'treaties_list': te_name,
           'traits': {k: prop(pd, k) for k in ('eInternationalPosition', 'nAggressiveNature', 'nMilitaryPosture',
                                                'nInternationalInvolvement', 'nPoliticalStability')},
           'reactions': [], 'treaties': [], 'events': []}
    for lst in s.all('DipRelProcessorRefList'):
        if prop(lst, 'strName') == drp_name:
            for r in objs(lst):
                t = templates.get(('DRP', prop(r, 'strName')))
                out['reactions'].append({'event': DRP_ES.get(prop(r, 'eEventType'), prop(r, 'eEventType')), 'name': prop(r, 'strName'),
                                         'id': st.eid(t) if t is not None else st.eid(r), 'args': _args(t) if t is not None else []})
    for lst in s.all('AIEvalRefList'):
        if prop(lst, 'strName') == te_name:
            for r in objs(lst):
                t = templates.get(('TE', prop(r, 'strName')))
                out['treaties'].append({'type': prop(r, 'strType'), 'name': prop(r, 'strName'),
                                        'id': st.eid(t) if t is not None else st.eid(r),
                                        'min': prop(t, 'nMinScore') if t is not None else None,
                                        'args': _args(t) if t is not None else []})
    for ev in s.all('ScriptedEventDef'):
        txt = ET.tostring(ev, encoding='unicode')
        if 'value="%s"' % country not in txt:
            continue
        pct = re.search(r'name="nPercentChance" value="(\d+)"', txt)
        acts = re.findall(r'type="(Act[A-Za-z]+)"', txt)
        out['events'].append({'id': st.eid(ev), 'label': prop(ev, 'strTypeLabel'), 'pct': pct.group(1) if pct else None,
                              'actions': sorted(set(acts)),
                              'date': (re.search(r'GTE (\d\d/\d\d/\d{4})', txt) or [None, None])[1]})
    return out


def move_population(s, name, fractions):
    """Population of a new region: from each source region the given fraction of its inhabitants moves
    (e.g. {'Atacama': 0.35, 'Coquimbo': 0.6}); subtracted from them and added to the new one."""
    st = s.s
    land = {prop(r, 'strName'): r for r in s.regions(sea=False)}
    new = land.get(name)
    if new is None:
        return []
    total, notes = 0, []
    for mother, f in fractions.items():
        r = land.get(mother)
        pop = prop(r, 'nPopulation') if r is not None else None
        if not pop or not pop.isdigit():
            continue
        moved = max(0, min(int(pop), int(round(int(pop) * float(f)))))
        st.set_prop(r, 'nPopulation', str(int(pop) - moved))
        total += moved
        notes.append('población: %s hab. de %s (%.0f %%) pasan a %s; %s queda con %s' % (moved, mother, 100 * float(f), name, mother, int(pop) - moved))
    st.set_prop(new, 'nPopulation', str(total))
    notes.append('%s: %s hab.' % (name, total))
    return notes


def take_population(s, name, amounts):
    """The new region 'name' has sum(amounts) inhabitants (e.g. set by hand or from the GeoJSON), subtracted from each source
    region according to 'amounts' ({mother: inhabitants}; none goes below 0). Before, the hand-set figure was applied without subtracting it from anyone."""
    st = s.s
    land = {prop(r, 'strName'): r for r in s.regions(sea=False)}
    new = land.get(name)
    if new is None:
        return []
    total, notes = 0, []
    for mother, n in amounts.items():
        n = max(0, int(round(n)))
        total += n
        src = land.get(mother)
        pop = prop(src, 'nPopulation') if src is not None else None
        if pop and pop.isdigit():
            st.set_prop(src, 'nPopulation', str(max(0, int(pop) - n)))
            notes.append('población: %s hab. de %s pasan a %s; %s queda con %s' % (n, mother, name, mother, max(0, int(pop) - n)))
    st.set_prop(new, 'nPopulation', str(total))
    notes.append('%s: %s hab. (puestos a mano)' % (name, total))
    return notes


def manual_split(manual, madres, mother, land, only=None):
    """Hand-set (or GeoJSON) inhabitants of a new region -> {source region: inhabitants it gives}: split by the area each
    source region lost ('madres'); with 'only' («quitar población solo de la región seleccionada») all of it comes from that one."""
    if only and only in land:
        return {only: float(manual)}
    ms = {k: float(a or 0) for k, a in (madres or {}).items() if k in land and float(a or 0) > 0} or {mother: 1.0}
    tot = sum(ms.values())
    return {k: float(manual) * a / tot for k, a in ms.items()}


def set_population_from(s, name, mother, amount):
    """Region 'name' gets back exactly 'amount' inhabitants, subtracted from 'mother'."""
    st = s.s
    land = {prop(r, 'strName'): r for r in s.regions(sea=False)}
    new, src = land.get(name), land.get(mother)
    if new is None:
        return []
    st.set_prop(new, 'nPopulation', str(int(amount)))
    if src is not None and (prop(src, 'nPopulation') or '').isdigit():
        st.set_prop(src, 'nPopulation', str(max(0, int(prop(src, 'nPopulation')) - int(amount))))
    return ['población: %s recupera %s hab. (de %s)' % (name, int(amount), mother)]


# ---------------------------------------------------------------------------------------- compatibility with a regionpack
class Projection:
    """Regionpack drawn in its own coordinates (proyeccion.json): real lon/lat -> map coordinates, as a grid
    {lon0, lat0, step, x: [[...] per latitude row], y: [[...]]} interpolated bilinearly."""
    def __init__(self, d):
        import numpy as np
        self.lon0, self.lat0, self.step = float(d['lon0']), float(d['lat0']), float(d['step'])
        self.X, self.Y = np.asarray(d['x'], dtype=float), np.asarray(d['y'], dtype=float)

    @staticmethod
    def load(folder):
        f = os.path.join(folder, 'proyeccion.json')
        if not os.path.exists(f):
            return None
        return Projection(json.load(open(f, encoding='utf-8')))

    def coords(self, c):
        """(n, 2) array of real lon/lat -> (n, 2) map coordinates."""
        import numpy as np
        c = np.asarray(c, dtype=float).reshape(-1, 2)
        ny, nx = self.X.shape
        fx = np.clip((c[:, 0] - self.lon0) / self.step, 0, nx - 1 - 1e-9)
        fy = np.clip((c[:, 1] - self.lat0) / self.step, 0, ny - 1 - 1e-9)
        i, j = fy.astype(int), fx.astype(int)
        ty, tx = fy - i, fx - j
        def bil(A):
            return (A[i, j] * (1 - tx) * (1 - ty) + A[i, j + 1] * tx * (1 - ty)
                    + A[i + 1, j] * (1 - tx) * ty + A[i + 1, j + 1] * tx * ty)
        return np.column_stack([bil(self.X), bil(self.Y)])

    def point(self, x, y):
        p = self.coords([[x, y]])[0]
        return float(p[0]), float(p[1])

    def geom(self, g):
        import shapely
        g = shapely.transform(g, self.coords)
        return g if g.is_valid else g.buffer(0)


def project_positions(s, proj):
    """Moves every vecPosition of the scenario (cities, resources, units...) from real lon/lat to the map's coordinates."""
    n = 0
    for p in s.paths:
        for el in s.s.docs[p].getroot().iter('property'):
            if el.get('name') == 'vecPosition':
                v = (el.get('value') or '').strip('[] ').split(',')
                try:
                    x, y = float(v[0]), float(v[1])
                except (ValueError, IndexError):
                    continue
                nx_, ny_ = proj.point(x, y)
                el.set('value', '[%s, %s, %s]' % (repr(nx_), repr(ny_), (v[2].strip() if len(v) > 2 else '0')))
                s.s.dirty.add(p)
                n += 1
    return ['%d posiciones (ciudades, recursos, unidades) pasadas a las coordenadas del regionpack' % n] if n else []


def city_owners(s):
    """{city element: owner of its region}."""
    return {c: prop(s.s.parent[c], 'strOwner') for c in s.all('City') if s.s.parent.get(c) is not None}


def keep_city_owners(s, pm, before, max_dist=2.5):
    """Projected map: a city that landed in another country's region only because the projection is approximate (Buenos Aires
    in Montevideo) moves to the nearest region of its former owner within max_dist, at the nearest point inside it."""
    from shapely.geometry import Point
    from shapely.ops import nearest_points
    land = [r for r in s.regions(sea=False)]
    notes = []
    for c, owner in before.items():
        par = s.s.parent.get(c)
        if par is None or not owner or prop(par, 'strOwner') == owner:
            continue
        xy = sc.parse_vec(prop(c, 'vecPosition'))
        if xy is None:
            continue
        pt = Point(xy)
        best = None
        for r in land:
            if prop(r, 'strOwner') != owner:
                continue
            g = pm.geom(prop(r, 'strName'))
            if g is None:
                continue
            d = g.distance(pt)
            if d <= max_dist and (best is None or d < best[0]):
                best = (d, r, g)
        if best is None:
            continue
        d, r, g = best
        inner = g.buffer(-0.05)
        q = nearest_points(inner if not inner.is_empty else g, pt)[0]
        old = prop(par, 'strName')
        moved = s.update(s.s.eid(c), {'__region': prop(r, 'strName')})
        el = next((p for p in c.iter('property') if p.get('name') == 'vecPosition'), None)
        if el is not None:
            v = (el.get('value') or '').strip('[] ').split(',')
            el.set('value', '[%s, %s, %s]' % (repr(q.x), repr(q.y), v[2].strip() if len(v) > 2 else '0'))
            s.s.dirty.add(s.s.doc_of[c])
        notes.append('ciudad %s: vuelve a %s (%s) en vez de %s; la proyección del mapa la dejaba %.1f° fuera'
                     % (prop(c, 'strName'), prop(r, 'strName'), owner, old, d))
        notes += _fleet_notes(moved)
    return notes


def fix_ports(s, pm, max_dist=3.0):
    """Port cities whose port sea is not in the scenario any more: port in the nearest sea region of the map (or none if too far)."""
    from shapely.geometry import Point
    seas = {prop(r, 'strName') for r in s.regions(sea=True)}
    cand = [(n, pm.geom(n)) for n in seas if pm.sea.get(n) and pm.geom(n) is not None]
    notes = []
    for c in s.all('City'):
        port = prop(c, 'strPortForRegion')
        if not port or port in seas:
            continue
        xy = sc.parse_vec(prop(c, 'vecPosition'))
        best = min(((g.distance(Point(xy)), n) for n, g in cand), default=None) if xy else None
        new = best[1] if best and best[0] <= max_dist else ''
        s.s.set_prop(c, 'strPortForRegion', new)
        notes.append('puerto de %s: %s ya no existe; pasa a %s' % (prop(c, 'strName'), port, new or '(sin puerto)'))
    return notes


# Region shapes of installed regionpacks, shared by every PackMap of this process. Before, each map compatibility plan rebuilt
# ~3000 shapes one by one (~100 s) and «Aplicar» did it again. Key: map folder + regions.bin/.nts version.
_MESHES = {}
_MESH_LOCK = threading.Lock()


def _mesh_fast(m, r):
    """new_region.mesh_polygon with shapely's array functions (same triangles, same filter, same union: identical result)."""
    import numpy
    import shapely
    import mhmap
    tris = [t for t in (t for s in mhmap.region_shapes(m, r) for t in s.triangles()) if len(set(t)) == 3]
    if not tris:
        return shapely.union_all([])
    polys = shapely.polygons(numpy.asarray(tris, dtype=float))
    return shapely.union_all(polys[shapely.area(polys) > 0])


def _shared_meshes(folder):
    """mesh(m, i) for PackMap: a few shapes one by one; from the 20th, all the missing ones at once in parallel threads
    (shapely releases the GIL), since then the caller is going through the whole map."""
    from concurrent.futures import ThreadPoolExecutor
    x = os.path.join(folder, 'xml')
    key = (os.path.normcase(os.path.abspath(folder)),) + tuple(
        (st.st_mtime_ns, st.st_size) for st in (os.stat(os.path.join(x, f)) for f in ('regions.bin', 'regions.nts')))

    def mesh(m, i):
        with _MESH_LOCK:
            t = _MESHES.get(key)
            if t is None:
                for k in [k for k in _MESHES if k[0] == key[0]]:      # older version of the same map
                    del _MESHES[k]
                t = _MESHES[key] = {}
            if i not in t:
                if len(t) < 20:
                    t[i] = _mesh_fast(m, i)
                else:
                    idx = [g.index for g in m['regions'] if g.index not in t]
                    with ThreadPoolExecutor(os.cpu_count() or 4) as ex:
                        t.update(zip(idx, ex.map(lambda r: _mesh_fast(m, r), idx)))
            return t[i]
    return mesh


class PackMap:
    """Regions of an installed regionpack: names (with RegionRename), whether they are sea, neighbors and geometry."""
    def __init__(self, pack, folder=None):
        import mhmap
        import editor_core
        self.pack = pack
        self.dir = folder or os.path.join(editor_core.MAPS, pack)
        if not os.path.exists(os.path.join(self.dir, 'xml', 'regions.bin')):
            raise ValueError('no existe el regionpack %s' % pack)
        self.m = mhmap.load_map(os.path.join(self.dir, 'xml'))
        ren = editor_core.load_renames(self.dir)
        self.renames = ren          # {name in regions.bin: name in the scenarios} (RegionRename of map.xml)
        R = self.m['regions']
        self.name = {g.index: ren.get(g.name, g.name) for g in R}
        self.idx = {v: k for k, v in self.name.items()}
        self.sea = {self.name[g.index]: g.u_type == 0 for g in R}
        self.nb = {self.name[g.index]: [self.name[n] for n in g.neighbors if n != g.index] for g in R}
        self._geo = {}
        self._mesh = _shared_meshes(self.dir)
        p = os.path.join(self.dir, 'changelog.json')
        import changelog_keys
        self.changelog = changelog_keys.load(p)
        self.proj = Projection.load(self.dir)    # None: the map uses real lon/lat like World
        self.to = None                           # Projection applied to this map's shapes (to compare them with a projected map)

    def geom(self, name):
        if name not in self._geo:
            i = self.idx.get(name)
            g = self._mesh(self.m, i) if i is not None else None
            if g is not None and self.to is not None:
                g = self.to.geom(g)
            self._geo[name] = g
        return self._geo[name]

    def region_at(self, x, y, sea=False):
        from shapely.geometry import Point
        pt = Point(x, y)
        for n, is_sea in self.sea.items():
            if is_sea == sea:
                g = self.geom(n)
                if g is not None and g.covers(pt):
                    return n
        return None


def pack_mismatch(s, pack):
    """Quick check (names only): map regions missing from the scenario and extra regions."""
    pm = PackMap(pack)
    land = {prop(r, 'strName') for r in s.regions(sea=False)}
    seas = {prop(r, 'strName') for r in s.regions(sea=True)}
    skip = {'BasicRegionLists', 'Historic'}
    missing = sorted(n for n, is_sea in pm.sea.items() if n not in skip and n not in (seas if is_sea else land))
    extra = sorted(n for n in land | seas if n not in pm.sea)
    return missing, extra


def _pack_renames(pm, have):
    """Regions renamed in the regionpack that the scenario still has with the old name: [{'de', 'a', 'texto'}], in order.
    Also the map.xml RegionRename entries even if the changelog does not note them (renamed before they were noted): without
    this the region «Rostov» was removed and «Rostov Oblast» recreated from a neighbor, with that neighbor's owner and population."""
    rens = [{'de': a, 'a': b} for a, b in getattr(pm, 'renames', {}).items() if a != b]
    for e in pm.changelog:
        rens += e.get('renombradas', [])
    have, out = set(have), []
    for r in rens:
        if r['de'] in have and r['a'] not in have and r['a'] in pm.sea:
            out.append(r)
            have.discard(r['de'])
            have.add(r['a'])
    return out


def pack_sync_plan(s, pack):
    """What must change for the scenario to match regionpack 'pack':
    'rename': scenario regions the regionpack renamed (pack_sync_apply renames them first, keeping their data);
    'remove': scenario regions the map lacks (their content goes to 'into');
    'add': map regions without data in the scenario (taken from 'mother')."""
    pm = PackMap(pack)
    P = prop
    land = {P(r, 'strName'): r for r in s.regions(sea=False)}
    seas = {P(r, 'strName') for r in s.regions(sea=True)}
    ren = {r['de']: r['a'] for r in _pack_renames(pm, set(land) | seas)}
    ren_to = set(ren.values())
    madre = {}
    logs = list(pm.changelog)
    cur = sc.pack_of(s)
    pa = None                                   # map of the scenario's current regionpack (to translate by geometry)
    if cur and cur != pack:
        try:
            pa = PackMap(cur)
            logs += pa.changelog                # the creation of the extra ones is in the current map changelog
            if pm.proj is not None and pa.proj is None:
                pa.to = pm.proj                 # compare in the new map's coordinates
        except ValueError:
            pass
    for e in logs:
        for x in e.get('regiones_nuevas', []):
            madre[x['nombre']] = x.get('madre')
    skip = {'BasicRegionLists', 'Historic'}
    eqs = pack_equivalences(pm)
    remove, add = [], []
    import progress
    tick = progress.part(5, 30)
    geo_into, geo_src, clash = {}, {}, set()
    if pa is not None:
        # same name, different place (WMR «Piedmont» is in North Carolina, the old map's is Italy's): it goes away and is added again
        for n in land:
            ga, gb = pa.geom(n), pm.geom(n) if n in pm.sea and not pm.sea[n] else None
            if ga is not None and gb is not None and pa.to is not None:
                # projected map: shapes only roughly match (North Island lands a few degrees south), so a same-named region
                # is another place only when it is far away (Georgia the US state vs Georgia the country)
                if ga.distance(gb) > 20:     # the projection can be ~10 degrees off in the Pacific
                    clash.add(n)
            elif ga is not None and gb is not None:
                try:
                    if ga.intersection(gb).area < 0.1 * min(ga.area, gb.area):
                        clash.add(n)
                except Exception:       # invalid geometry: compare the fixed shapes
                    if ga.buffer(0).intersection(gb.buffer(0)).area < 0.1 * min(ga.area, gb.area):
                        clash.add(n)
        # translation by geometry between both maps: each region that goes away ends in the new-map region overlapping it most,
        # and each new-map region comes from the scenario region overlapping it most, even when that one is going away
        # (pack_sync_apply adds before removing), so the owner and cities follow the land and nothing is lost
        gone = [n for n in land if not (n in pm.sea and not pm.sea[n]) or n in clash]
        geo_into = _overlap_best(pa, gone, pm, [m for m, is_sea in pm.sea.items() if not is_sea and m not in skip], nearest=True)
        geo_src = _overlap_best(pm, [m for m, is_sea in pm.sea.items() if not is_sea and (m not in land or m in clash) and m not in skip],
                                pa, list(land))
    for k, (n, r) in enumerate(land.items()):
        if k % 25 == 0:
            tick(k, len(land), 'Comparando las regiones del escenario con el mapa')
        if (n in pm.sea and not pm.sea[n] and n not in clash) or n in ren:
            continue        # on the map it is sea (e.g. a lake created as land): the land one is removed and the sea one added
        into = geo_into.get(n)
        if into is None:
            # where it goes: the map region containing most of its cities / its mother in the changelog
            votes = {}
            for c in objs(r):
                xy = sc.parse_vec(P(c, 'vecPosition')) if c.get('type') in ('City', 'Producer') else None
                if xy:
                    t = pm.region_at(xy[0], xy[1])
                    if t and t in land and t != n:
                        votes[t] = votes.get(t, 0) + 1
            into = max(votes, key=votes.get) if votes else None
        if into is None:
            # its mother in some known changelog, if it exists on the map
            into = next((m for m in [madre.get(n)] if m and m in land and m in pm.sea and not pm.sea[m]), None)
        remove.append({'name': n, 'sea': False, 'into': ren.get(into, into), 'owner': P(r, 'strOwner'), 'clash': n in clash,
                       'cities': [P(c, 'strName') for c in objs(r) if c.get('type') == 'City']})
    gone_seas = [n for n in seas if (n not in pm.sea or not pm.sea[n]) and n not in ren]       # nor if on the map it is now land
    # fleets of a sea that goes away move to the new-map sea overlapping it most (before they pointed to a missing region)
    sea_into = _overlap_best(pa, gone_seas, pm, [m for m, is_sea in pm.sea.items() if is_sea], nearest=True) if pa is not None else {}
    for n in gone_seas:
        remove.append({'name': n, 'sea': True, 'into': sea_into.get(n), 'owner': '', 'cities': []})
    for n, is_sea in pm.sea.items():
        if n in skip or n in ren_to:
            continue
        if is_sea and n not in seas:
            add.append({'name': n, 'sea': True, 'mother': next((x for x in pm.nb[n] if x in seas), None)})
        elif not is_sea and (n not in land or n in clash):
            m = geo_src.get(n)
            if m is not None:
                add.append({'name': n, 'sea': False, 'mother': ren.get(m, m), 'geo': True, 'clash': n in clash})
                continue
            m = madre.get(n)
            if not (m and m in land):
                cand = [x for x in pm.nb[n] if x in land]
                g = pm.geom(n)
                m = max(cand, key=lambda x: (g.intersection(pm.geom(x).buffer(1e-4)).length if g is not None and pm.geom(x) is not None else 0)) if cand else None
            if not (m and m in land):
                m = island_source(pm, n, land, eqs)
            add.append({'name': n, 'sea': False, 'mother': ren.get(m, m)})
    return {'pack': pack, 'rename': [{'from': a, 'to': b} for a, b in ren.items()], 'remove': remove, 'add': add,
            'current_pack': sc.pack_of(s)}


def _overlap_best(src, names, dst, dst_names, nearest=False):
    """{name: the 'dst_names' region overlapping it most}, with each name's geometry from PackMap 'src' and the others' from 'dst'."""
    from shapely.strtree import STRtree
    fix = lambda g: g if g is None or g.is_valid else g.buffer(0)
    dn = [n for n in dst_names if dst.geom(n) is not None]
    dg = [fix(dst.geom(n)) for n in dn]
    if not dg:
        return {}
    tree = STRtree(dg)
    out = {}
    for n in names:
        g = fix(src.geom(n))
        if g is None:
            continue
        best, area = None, 0.0
        for i in tree.query(g):
            a = g.intersection(dg[i]).area
            if a > area and dn[i] != n:
                best, area = dn[i], a
        if best is None and nearest:
            best = dn[tree.nearest(g)]      # e.g. a small island the other map lacks: its content goes to the closest region
        if best is not None:
            out[n] = best
    return out


def _add_owned_region(s, pm, name, c):
    """Adds to the scenario a map region that does not come from another: owner/controller, terrain, population (the one set
    by hand or the country average density times its area) and historic countries from the changelog; what is inside goes to it."""
    import scenario_new
    notes0 = scenario_new.prepare_region(s, c) if c.get('nacion') else []
    owner = match_country(s, c['pais'])
    if owner is None:
        return ['AVISO: %s no se ha añadido: el país %s no existe en este escenario' % (name, c['pais'])]
    if owner != c['pais']:
        c = dict(c, pais=owner, controlador=match_country(s, c.get('controlador')) or owner)
    population = c.get('poblacion_manual')
    if population is None:
        ub = {pm.name[g.index]: g.u_b for g in pm.m['regions']}
        regs = [r for r in s.regions(sea=False) if prop(r, 'strOwner') == owner]
        pop = sum(int(prop(r, 'nPopulation')) for r in regs if (prop(r, 'nPopulation') or '').isdigit())
        area = sum(ub.get(prop(r, 'strName'), 0) for r in regs)
        population = int(round(pop / area * ub.get(name, 0))) if area else 0
        if population <= 2:
            population = 1000          # a region with 0-2 inhabitants is not valid (the game treats it as empty)
    notes = notes0 + sc.add_new_region(s, name, owner=owner, terrain=c.get('terreno'), population=population, text=c.get('texto'))
    ctl = c.get('controlador')
    reg = next((r for r in s.regions(sea=False) if prop(r, 'strName') == name), None)
    if reg is not None and ctl and ctl != owner and ctl in s.countries():
        s.update(s.s.eid(reg), {'strController': ctl})
        notes.append('%s: controlador %s' % (name, ctl))
    if c.get('historicos'):          # empty or not chosen: stays as historic of its owner
        notes += set_historic(s, name, c['historicos'])
    notes += reassign_by_geometry(s, name, pm.geom(name))
    notes += _city_and_liberate(s, name, c, pm.geom(name))
    notes += scenario_new.finish_region(s, c, name)
    return notes


def _city_and_liberate(s, region, c, geom):
    """City requested when creating the region (if there is none inside already and one was requested) and, if the owner was surrendered, liberates it."""
    reg = next((r for r in s.regions(sea=False) if prop(r, 'strName') == region), None)
    if reg is None:
        return []
    notes = []
    want = c.get('ciudad') if c else None
    if want and want.get('name') and not any(ci.get('type') == 'City' for ci in objs(reg)):
        x, y = want.get('x'), want.get('y')
        if x in (None, '') or y in (None, ''):
            if geom is None:
                return ['AVISO: no se pudo elegir un punto al azar para la ciudad %s' % want['name']]
            x, y = random_point_in(geom, region)
        try:
            notes += create_city(s, want['name'], float(x), float(y), want.get('ipus', 1), want.get('population', 0),
                                 want.get('display'), want.get('port') or None, region=region, geom=geom)[1]
        except ValueError as e:
            notes.append('AVISO ciudad %s: %s' % (want['name'], e))
    return notes + unsurrender(s, prop(reg, 'strOwner'), region)


def island_source(pm, name, land, eqs=None):
    """Region with data from which to take a land region that has no land neighbors with data (an island surrounded by sea):
    its vanilla equivalent (changelog) if the scenario has it and, otherwise, the nearest land region with data. None if none."""
    eqs = pack_equivalences(pm) if eqs is None else eqs
    m = next((v for v in eqs.get(name) or [] if v in land and v != name), None)
    if m:
        return m
    g = pm.geom(name)
    if g is None:
        return None
    best, d = None, None
    for r in land:
        if r == name or pm.sea.get(r, True):
            continue
        gr = pm.geom(r)
        if gr is None:
            continue
        d_ = g.distance(gr)
        if d is None or d_ < d:
            best, d = r, d_
    return best


def pack_pop_table(pack):
    """Reference population of the regionpack (poblacion.json: {region: {pop, mother}}), or {} if it has none."""
    import editor_core
    f = os.path.join(editor_core.MAPS, pack, 'poblacion.json')
    try:
        return json.load(open(f, encoding='utf-8')).get('regiones') or {}
    except (OSError, ValueError):
        return {}


def pack_equivalences(pm):
    """{regionpack region: [vanilla regions]} according to its changelog (regiones_nuevas.equivale and «equivalencias» entries)."""
    out = {}
    for e in pm.changelog:
        for x in e.get('regiones_nuevas', []):
            if x.get('equivale'):
                out[x['nombre']] = list(x['equivale'])
        for k, v in (e.get('equivalencias') or {}).items():
            if v:
                out[k] = list(v)
            else:
                out.pop(k, None)
    return out


def apply_equivalences(s, pm):
    """World scenario -> regionpack made from scratch: each new region that claims to be equivalent to vanilla regions replaces them:
    it is born from the first (owner, controller, culture) and takes the cities, resources, units and population of all of them."""
    notes = []
    land = {prop(r, 'strName') for r in s.regions(sea=False)}
    made = {x['nombre']: for_scenario(x, s.name) for e in pm.changelog for x in e.get('regiones_nuevas', [])}
    for new, vanilla in pack_equivalences(pm).items():
        have = [v for v in vanilla if v in land and v != new and pm.sea.get(v) is None]
        if new in land or not have or pm.sea.get(new, True):
            continue
        c = made.get(new, {})
        notes += sc.add_new_region(s, new, mother=have[0], fraction=1.0, goes_to_new=lambda x, y: True, text=c.get('texto'),
                                   terrain=c.get('terreno'))
        for v in have[1:] + have[:1]:
            notes += sc.remove_new_region(s, v, new)
            land.discard(v)
        land.add(new)
        notes.append('%s equivale a %s' % (new, ', '.join(have)))
        owner = c.get('pais')
        reg = next((r for r in s.regions(sea=False) if prop(r, 'strName') == new), None)
        if reg is not None and owner and owner in s.countries() and prop(reg, 'strOwner') != owner:
            notes += s.update(s.s.eid(reg), {'strOwner': owner, 'strController': c.get('controlador') or owner})
    return notes


# the same country with different names (vanilla first): when importing GeoJSON or crossing scenarios they count as one
# (also in editor/index.html, natKey)
COUNTRY_EQUIV = [('Salvador', 'El Salvador'), ('Swaziland', 'Eswatini'), ('Burma', 'Myanmar'),
                 ('South Africa', 'Union of South Africa')]


def country_key(t):
    """Key to compare country names: without case, accents, spaces or punctuation, and with the COUNTRY_EQUIV equivalences."""
    import unicodedata
    n = lambda x: re.sub(r'[^a-z0-9]', '', unicodedata.normalize('NFKD', str(x)).encode('ascii', 'ignore').decode('ascii').lower())
    k = n(t)
    for grp in COUNTRY_EQUIV:
        if k in {n(x) for x in grp}:
            return n(grp[0])
    return k


def match_country(s, name):
    """Scenario country matching 'name' even if written differently: «UnitedKingdom» (MH2) = «United Kingdom»,
    ignoring case, accents, hyphens or spaces. None if there is none."""
    if not name:
        return None
    cs = s.countries()
    if name in cs:
        return name
    k = country_key(name)
    return next((c for c in cs if country_key(c) == k), None)


def for_scenario(c, scen):
    """Changelog new region entry with the owner (and controller) it gets in scenario 'scen':
    «pais_por_escenario» overrides «pais» (e.g. the region south of Kaliningrad belongs to Poland in one scenario and to Russia in another)."""
    o = (c.get('pais_por_escenario') or {}).get(scen)
    if not o:
        return c
    c = dict(c)
    c['pais'] = o
    c['controlador'] = (c.get('controlador_por_escenario') or {}).get(scen) or o
    return c


def apply_texts(s, changelog):
    """Changelog «textos» of a regionpack (visible names, e.g. «Bay of Bangkok» for BayOfBangkok): written into the
    scenario's stringTable for the regions it has. In memory; the caller saves."""
    want = {}
    for e in changelog or []:
        for t in e.get('textos', []):
            if t.get('region') and t.get('texto'):
                want[t['region']] = t['texto']
    n = 0
    for r in s.regions():
        name = prop(r, 'strName')
        sid = prop(r, 'sidName') or sc.default_region_sid(name)     # the game's default when the region has none
        if name in want and s.strings.get(sid) != want[name]:
            if not prop(r, 'sidName'):
                s.s.set_prop(r, 'sidName', sid)
            sc.set_region_string(s, sid, want[name])
            n += 1
    return ['%d nombre(s) visible(s) de región aplicado(s) desde el changelog' % n] if n else []


def pack_sync_apply(s, pack, switch=True, pop_mode='area'):
    """Applies pack_sync_plan in memory (still needs saving): removes, adds and, if 'switch', changes the scenario regionpack.
    pop_mode (population of new regions taken from another): 'area' (default) splits the inhabitants the source region
    has now by area; 'ref' splits them by the regionpack reference population (poblacion.json)
    keeping the source region total; 'ref_abs' sets the reference figure as is (subtracted from the source)."""
    import progress
    progress.step(5, 'Comparando el escenario con el regionpack %s' % pack)
    pm = PackMap(pack)
    notes = []
    # regiones renombradas en el regionpack (changelog «renombradas»): se renombran, no se quitan y se vuelven a crear
    for r in _pack_renames(pm, {prop(r, 'strName') for r in s.regions()}):
        progress.step(8, 'Renombrando %s a %s' % (r['de'], r['a']))
        notes += rename_region(s, r['de'], r['a'], r.get('texto'))
    cur = sc.pack_of(s)
    import editor_core
    owners_before = None
    if pm.proj is not None and cur != pack:
        try:
            cur_proj = PackMap(cur).proj if cur else None
        except ValueError:
            cur_proj = None
        if cur_proj is None:        # scenario in real lon/lat -> map drawn in its own coordinates
            progress.step(9, 'Pasando las posiciones a las coordenadas del regionpack')
            notes += project_positions(s, pm.proj)
            owners_before = city_owners(s)
    if not (cur and cur != pack and os.path.exists(os.path.join(editor_core.MAPS, cur, 'xml', 'regions.bin'))):
        # the changelog equivalences only when there is no map to translate by geometry (they move whole regions)
        notes += apply_equivalences(s, pm)
    plan = pack_sync_plan(s, pack)
    pdata = pack_pop_table(pack) if pop_mode in ('ref', 'ref_abs') else {}
    pending = {}      # source region -> new regions still to be taken from it (to split correctly among several)
    for x_ in plan['add']:
        if x_['mother'] and not x_['sea']:
            pending.setdefault(x_['mother'], []).append(x_['name'])
    # what was chosen when creating each region (owner, controller, terrain, population) according to the regionpack changelog
    log = {x['nombre']: x for e in pm.changelog for x in e.get('regiones_nuevas', [])}
    total = len(plan['remove']) + len(plan['add']) or 1
    tick = progress.part(30, 98)
    done = [0]

    def add(x):
        tick(done[0], total, 'Añadiendo la región %s' % x['name'])
        done[0] += 1
        c = log.get(x['name'], {})
        own = (c.get('pais_por_escenario') or {}).get(s.name)
        own = (own, (c.get('controlador_por_escenario') or {}).get(s.name) or own) if own else None
        try:
            return _pack_add_one(s, pm, x, for_scenario(c, s.name), pending, pdata, pop_mode, own)
        except ValueError as e:
            return ['ERROR %s: %s' % (x['name'], e)]
    # land regions coming from another map's region (by geometry) are added while their source still exists; then the regions
    # that go away are removed (their leftovers go into the new ones); then the rest (seas, and names that change between sea and land)
    seas_now = {prop(r, 'strName') for r in s.regions(sea=True)}
    going = {x['name'] for x in plan['remove'] if not x['sea']}
    # also those whose source (changelog mother, e.g. Falklands for Falkland Islands) is about to be removed
    first = [x for x in plan['add'] if (x.get('geo') or (not x['sea'] and x['mother'] in going))
             and x['name'] not in seas_now and not x.get('clash')]
    for x in first:
        notes += add(x)
    # a same-named region of another place: the old one leaves first (into the new region where it really is), then the new one
    # is added from its own source, before the other removals take that source away
    clashing = [x for x in plan['remove'] if x.get('clash')]
    for x in clashing:
        notes += sc.remove_new_region(s, x['name'], x['into'])
        notes.append('%s del mapa anterior es otro lugar que %s del mapa nuevo: sus datos pasan a %s' % (x['name'], x['name'], x['into']))
    for x in plan['add']:
        if x.get('clash'):
            first.append(x)
            notes += add(x)
    for x in plan['remove']:
        if x.get('clash'):
            continue
        tick(done[0], total, 'Quitando la región %s' % x['name'])
        done[0] += 1
        pop_ = 0
        if not x['sea'] and not x['into']:
            reg_ = next((r for r in s.regions(sea=False) if prop(r, 'strName') == x['name']), None)
            pop_ = int(prop(reg_, 'nPopulation') or 0) if reg_ is not None else 0
        notes += sc.remove_new_region(s, x['name'], x['into'])
        if pop_:
            notes.append('AVISO: %s no tiene región del mapa nuevo adonde ir: se pierden sus %s habitantes' % (x['name'], format(pop_, ',').replace(',', '.')))
        if not x['sea'] and not x['into'] and x['cities']:
            notes.append('AVISO: %s no tenía adónde volver; se pierden %s' % (x['name'], ', '.join(x['cities'])))
    for x in plan['add']:
        if not any(x is y for y in first):
            notes += add(x)
    notes += rehome_transferred(s, pm)
    if owners_before is not None:
        notes += keep_city_owners(s, pm, owners_before)
    notes += fix_ports(s, pm)
    notes += apply_texts(s, pm.changelog)
    if switch and sc.pack_of(s) != pack:
        notes += set_pack(s, pack)
    else:
        notes += fix_sprite_map(s)
    return {'notes': notes, 'plan': plan}


def _pack_add_one(s, pm, x, c, pending, pdata, pop_mode, own_scen):
    """Adds one region of pack_sync_plan's 'add' list to the scenario (see pack_sync_apply); 'c' is its changelog entry.
    A region whose source was found by geometry (x['geo']) keeps that source's data in this scenario (owner, controller,
    historic countries, population share): the changelog owner is the one it had when the regionpack was made, so it only
    counts if the changelog names this scenario («pais_por_escenario»: own_scen = (owner, controller)); its population
    share only if the source found by geometry is one the changelog names (otherwise the names are another map's)."""
    notes = []
    if x['sea']:
        notes += add_sea_region(s, x['name'], x['mother'])
        notes += reassign_by_geometry(s, x['name'], pm.geom(x['name']), sea=True)
        notes += reassign_ports(s, x['name'], pm.geom(x['name']), pm.geom)
        return notes
    if x.get('geo') and not own_scen:
        c = {k: v for k, v in c.items() if k in ('nombre', 'texto', 'terreno', 'ciudad')}
    elif x.get('geo'):
        # made with this scenario open (or its owner set for it): everything chosen in the dialog applies here too (owner,
        # controller, historic countries, population share); before only the owner was kept and the % became the area one
        c = dict(c, pais=own_scen[0], controlador=own_scen[1])
        if x['mother'] not in (c.get('poblacion') or c.get('madres') or {}):
            # the source found by geometry is not one the changelog names: its region names belong to another map
            # (same name, other place), so the % / split is not applied here; the area fraction is used instead
            c = {k: v for k, v in c.items() if k not in ('poblacion', 'madres', 'poblacion_solo')}
    elif c and (not c.get('madre') or not x['mother']) and c.get('pais') and (match_country(s, c['pais']) or not x['mother']):     # without a mother in the scenario (e.g. it came from the sea)
        # region created without a source region (e.g. an island in the sea): with the owner, terrain and population from the changelog
        return _add_owned_region(s, pm, x['name'], c)
    if not x['mother']:
        # drawn without a nation and from no other region: it gets the nation that owns most of its neighbours, so the
        # scenario still matches the map and the game loads it (before it was left out and «Instalar» could never fix it)
        nbs = set(pm.nb.get(x['name'], []))
        owners = [prop(r, 'strOwner') for r in s.regions(sea=False) if prop(r, 'strName') in nbs]
        owners = [o for o in owners if o and o in s.countries()]
        if owners:
            own = max(set(owners), key=owners.count)
            notes += _add_owned_region(s, pm, x['name'], dict(c, nombre=x['name'], pais=own))
            notes.append('AVISO: %s no tenía país; se le ha dado el de sus vecinas (%s). Cámbialo en el editor de escenarios si no es el que quieres'
                         % (x['name'], own))
            return notes
        notes.append('AVISO: %s no se ha añadido: no sale de ninguna región con datos, el changelog no dice de qué país es '
                     'y no tiene vecinas con país (revisa el changelog o créala de nuevo con su propietario)' % x['name'])
        return notes
    gn, gm = pm.geom(x['name']), pm.geom(x['mother'])
    if gm is not None and gn is not None and gm.distance(gn) > 1e-3:
        notes.append('%s: sin vecinas de tierra con datos; sus datos salen de %s' % (x['name'], x['mother']))
    land = {prop(r, 'strName') for r in s.regions(sea=False)}
    pops = {k: v for k, v in (c.get('poblacion') or {}).items() if k in land}
    sib = [n_ for n_ in pending.get(x['mother'], []) if n_ != x['name']]
    pending[x['mother']] = sib

    def _w(n_):      # split weight: reference population or, if missing, area
        g_ = pm.geom(n_)
        return (pdata[n_]['pop'] if n_ in pdata else None), (g_.area if g_ is not None else 0)
    ws = [_w(n_) for n_ in [x['name'], x['mother']] + sib]
    use_ref = bool(pdata) and all(w[0] is not None for w in ws) and sum(w[0] for w in ws) > 0
    if use_ref:
        rest = sum(w[0] for w in ws)
        fr = ws[0][0] / rest if rest else 0
    else:
        rest = sum(w[1] for w in ws)       # its area + that of the source region + that of the ones still missing
        fr = ws[0][1] / rest if rest else 0
    fixed = c.get('fraccion') if not pdata and pop_mode == 'area' else None   # fraction chosen when creating it in the editor
    only = c.get('poblacion_solo')
    if pops and only in pops:
        pops = {only: pops[only]}
    manual = c.get('poblacion_manual') if not pops else None
    notes += sc.add_new_region(s, x['name'], mother=x['mother'], fraction=0 if (pops or manual is not None) else (fixed or fr),
                               text=c.get('texto'), terrain=c.get('terreno'))
    if pops:
        notes += move_population(s, x['name'], pops)
    elif manual is not None:
        # taken from the source regions like register_regions does (before it was set without subtracting it: inhabitants appeared)
        notes += take_population(s, x['name'], manual_split(manual, c.get('madres'), x['mother'], land, only))
    elif pop_mode == 'ref_abs' and use_ref:
        notes += set_population_from(s, x['name'], x['mother'], pdata[x['name']]['pop'])
    vals = {k: v for k, v in (('strOwner', c.get('pais')), ('strController', c.get('controlador') or c.get('pais'))) if v}
    reg = next((r for r in s.regions(sea=False) if prop(r, 'strName') == x['name']), None)
    if reg is not None and vals and any(prop(reg, k) != v for k, v in vals.items()):
        if 'strOwner' in vals:
            vals = {k: (match_country(s, v) or v) for k, v in vals.items()}
        if vals['strOwner'] in s.countries() if 'strOwner' in vals else True:
            s.update(s.s.eid(reg), vals)
        else:
            notes.append('%s: el país %s no existe en este escenario; se queda con el de %s' % (x['name'], vals['strOwner'], x['mother']))
    if c.get('historicos') is not None:     # after the owner: an error here (no historic list) no longer left it with the source's owner
        try:
            notes += set_historic(s, x['name'], c['historicos'])
        except ValueError as e:
            notes.append('AVISO %s: %s' % (x['name'], e))
    notes += reassign_by_geometry(s, x['name'], gn)
    notes += _city_and_liberate(s, x['name'], c, gn)
    return notes


def rehome_transferred(s, pm, areas=None, moved=None):
    """Changelog transfers (cut / add area between existing regions): cities and resources that were in the region
    the area came from and that now fall inside the region that received it move to the latter. Only the source and
    destination regions named by the changelog are checked; a city that falls in none of them is not touched.
    areas = [(from, to, polygon)] (a save in the editor): only what lies inside the area actually moved goes, so a city
    that was already outside its own region elsewhere is left alone. moved: list that receives each move (for «Volver»)."""
    from shapely.geometry import Point
    st = s.s
    if areas is not None:
        from shapely.ops import unary_union
        land = {prop(r, 'strName') for r in s.regions(sea=False)}
        by = {}
        for a, b, p in areas:
            if a in land and b in land and a != b:
                by.setdefault((a, b), []).append(p)
        by = {k: unary_union(v).buffer(1e-6) for k, v in by.items()}
        notes = []
        for t in ('City', 'Producer'):
            for c in s.all(t):
                par = st.parent.get(c)
                old = prop(par, 'strName') if par is not None else None
                xy = sc.parse_vec(prop(c, 'vecPosition'))
                if xy is None:
                    continue
                pt = Point(xy[0], xy[1])
                n = next((b for (a, b), g in by.items() if a == old and g.covers(pt)), None)
                if n is None:
                    continue
                rec = {'type': t, 'name': prop(c, 'strName'), 'pos': prop(c, 'vecPosition'), 'from': old, 'to': n,
                       'owner': prop(c, 'strOwner'), 'controller': prop(c, 'strController'), 'index': list(par).index(c)}
                notes.append('%s %s pasa de %s a %s (área traspasada)' % ('ciudad' if t == 'City' else 'recurso', rec['name'], old, n))
                notes += _fleet_notes(s.update(st.eid(c), {'__region': n}))
                if moved is not None:
                    moved.append(rec)
        return notes
    from shapely import wkt
    notes, old_log = [], []
    for e in pm.changelog:      # saves that recorded their areas: exactly those, in order; older ones: position heuristic
        if e.get('transfer_areas'):
            notes += rehome_transferred(s, pm, areas=[(t['from'], t['to'], wkt.loads(t['polygon'])) for t in e['transfer_areas']])
        else:
            old_log.append(e)
    src, dst = set(), set()
    for e in old_log:
        for t in e.get('traspasos', []):
            if t.get('de') and t.get('a'):
                src.add(t['de'])
                dst.add(t['a'])
    land = {prop(r, 'strName'): r for r in s.regions(sea=False)}
    src &= set(land)
    dst &= set(land)
    if not src or not dst:
        return notes
    geo = {n: g.buffer(1e-6) for n in dst for g in [pm.geom(n)] if g is not None}     # buffered once, not per city
    owns = {n: (lambda g: g.buffer(1e-6) if g is not None else None)(pm.geom(n)) for n in src}
    for t in ('City', 'Producer'):
        for c in s.all(t):
            par = st.parent.get(c)
            if par is None or prop(par, 'strName') not in src:
                continue
            xy = sc.parse_vec(prop(c, 'vecPosition'))
            if xy is None:
                continue
            own = owns[prop(par, 'strName')]
            pt = Point(xy[0], xy[1])
            if own is not None and own.covers(pt):
                continue
            for n, g in geo.items():
                if n != prop(par, 'strName') and g.covers(pt):
                    old = prop(par, 'strName')
                    moved = s.update(st.eid(c), {'__region': n})
                    notes.append('%s %s pasa de %s a %s (área traspasada)' % ('ciudad' if t == 'City' else 'recurso', prop(c, 'strName'), old, n))
                    notes += _fleet_notes(moved)
                    break
    return notes


def replay_rehomed(s, moves, back):
    """Moves recorded by rehome_transferred(moved=...): back=True puts each object in its old region with its old
    owner and controller («Volver»), back=False moves it again («Rehacer»). Objects are found by type, name and position."""
    st = s.s
    notes = []
    for m in (reversed(moves) if back else moves):
        here, there = (m['to'], m['from']) if back else (m['from'], m['to'])
        c = next((c for c in s.all(m['type']) if prop(c, 'strName') == m['name'] and prop(c, 'vecPosition') == m['pos']
                  and st.parent.get(c) is not None and prop(st.parent[c], 'strName') == here), None)
        if c is None:
            notes.append('AVISO: %s %s no está en %s; no se mueve a %s' % ('la ciudad' if m['type'] == 'City' else 'el recurso',
                                                                         m['name'], here, there))
            continue
        notes += _fleet_notes(s.update(st.eid(c), {'__region': there}))
        if back and m.get('index') is not None and m['index'] < len(st.parent[c]):
            reg = st.parent[c]          # same place among its region's children as before: the file is as it was
            st.detach(c)
            st.attach(c, reg, path=st.doc_of[reg], index=m['index'])
        if back:
            for k, v in (('strOwner', m.get('owner')), ('strController', m.get('controller'))):
                if v is not None and prop(c, k) != v:
                    st.set_prop(c, k, v)
                elif v is None:          # it had none (follows its region): the one the move added goes
                    for p in [p for p in c if p.tag == 'property' and p.get('name') == k]:
                        c.remove(p)
                        st.touch(c, structural=True)
        notes.append('%s %s vuelve de %s a %s' % ('ciudad' if m['type'] == 'City' else 'recurso', m['name'], here, there)
                     if back else '%s %s pasa de %s a %s (área traspasada)' % ('ciudad' if m['type'] == 'City' else 'recurso', m['name'], here, there))
    return notes


# ------------------------------------------------------------------ rename a region (with the map.xml RegionRename)
# properties holding region names (not country ones: strOwner, strCountry, strHomelands... are not touched)
REGION_PROPS = {'strRegion', 'strRegions', 'strPortForRegion', 'strRegionList', 'strTargetRegionList', 'strMyRegionNames',
                'strRegionName'}


def rename_region(s, old, new, text=None):
    """Renames a region in the whole scenario (its Region object and all references) and its visible text."""
    st = s.s
    names = {prop(r, 'strName'): r for r in s.regions()}
    if old not in names:
        return ['%s: no está en este escenario' % old]
    if new in names:
        raise ValueError('ya existe una región llamada %s en el escenario' % new)
    reg = names[old]
    # no sidName: the game looks up its default ID built from strName; pin the old ID so the visible name survives the rename
    sid = prop(reg, 'sidName') or sc.default_region_sid(old)
    st.set_prop(reg, 'sidName', sid)
    st.set_prop(reg, 'strName', new)
    n, outside = 0, 0
    ext = set(getattr(s, 'external', []))
    for p in s.paths:
        for el in st.docs[p].getroot().iter('property'):
            if el.get('name') in REGION_PROPS and el.get('value') == old:
                if p in ext:      # shared ScenarioDefaults data: not touched (used by other scenarios)
                    outside += 1
                    continue
                el.set('value', new)
                st.dirty.add(p)
                n += 1
    notes = ['región %s → %s (%d referencias)' % (old, new, n)]
    if outside:
        notes.append('AVISO: %d referencias a %s en archivos compartidos de ScenarioDefaults no se cambian (los usan otros '
                     'escenarios; guarda como escenario nuevo para tener tu propia copia)' % (outside, old))
    if text or sid not in s.strings:      # pinned ID with no string: keep the old name visible
        notes += sc.set_region_string(s, sid, text or old)
    return notes


# ------------------------------------------------------------------ create cities, resources and armies
def _land_region_at(s, x, y):
    """(scenario Region, name) containing the point, according to the map of its regionpack."""
    pack = sc.pack_of(s)
    pm = pack_map(pack)
    n = pm.region_at(x, y)
    land = {prop(r, 'strName'): r for r in s.regions(sea=False)}
    if n is None or n not in land:
        raise ValueError('el punto (%.3f, %.3f) no está dentro de ninguna región de tierra del escenario' % (x, y))
    return land[n], n


def _vec(x, y):
    return '[%s, %s, 0]' % (repr(float(x)), repr(float(y)))


_PM = {}


def pack_map(pack):
    """Reusable PackMap (re-read if regions.bin changes): computed shapes stay in memory."""
    import editor_core
    f = os.path.join(editor_core.MAPS, pack, 'xml', 'regions.bin')
    key = (pack, os.path.getmtime(f) if os.path.exists(f) else None)
    if _PM.get(pack, (None,))[0] != key:
        _PM[pack] = (key, PackMap(pack))
    return _PM[pack][1]


def scenario_pack(s):
    """Regionpack used by the scenario (strMapName of scenario.xml); World if not stated."""
    sx = s.all('Scenario', lambda f: f == 'scenario.xml')
    disp = next((o for o in sx[0].iter('object') if o.get('type') == 'ScenarioDisplaySettings'), None) if sx else None
    return (prop(disp, 'strMapName') if disp is not None else None) or 'World'


def region_point(s, region):
    """Random (x, y) inside 'region' in the map of the scenario regionpack."""
    try:
        g = pack_map(scenario_pack(s)).geom(region)
    except ValueError as e:
        raise ValueError('no puedo situar el punto en %s: %s; indica la posición' % (region, e))
    if g is None:
        raise ValueError('la región %s no está en el mapa del regionpack: indica la posición' % region)
    taken = [sc.parse_vec(prop(e, 'vecPosition'))[:2] for t in ('City', 'Producer', 'Army', 'AirForce', 'Fleet')
             for e in s.all(t) if prop(e, 'vecPosition')]
    return free_point_in(g, taken, region)


def unit_position(s, region):
    """vecPosition for a new army / air force / fleet: a free spot of its region (not on a city, resource or another unit).
    Without one the game draws the unit on the region's city. None if the regionpack has no shape for the region."""
    try:
        return _vec(*region_point(s, region))
    except ValueError:
        return None


def free_point_in(geom, taken, seed=None, tries=300):
    """Point inside the geometry as far as possible from the 'taken' points (cities, resources) and a bit away from the edge.
    The plain seeded random point was the same for every object of a region, so new resources landed on its city."""
    import math
    import random
    from shapely.geometry import Point
    x0, y0, x1, y1 = geom.bounds
    inner = geom.buffer(-min(0.5, 0.1 * min(x1 - x0, y1 - y0)))
    inner = geom if inner.is_empty else inner
    m = max(x1 - x0, y1 - y0)
    near = [q for q in taken if x0 - m <= q[0] <= x1 + m and y0 - m <= q[1] <= y1 + m]
    rnd = random.Random(seed)
    ix0, iy0, ix1, iy1 = inner.bounds
    best = None
    for _ in range(tries):
        p = (rnd.uniform(ix0, ix1), rnd.uniform(iy0, iy1))
        if not inner.contains(Point(p)):
            continue
        d = min((math.dist(p, q) for q in near), default=float('inf'))
        if best is None or d > best[0]:
            best = (d, p)
        if not near:
            break
    return best[1] if best else random_point_in(geom, seed)


def random_point_in(geom, seed=None):
    """Random point inside a geometry (by rejection; if that fails, a representative point)."""
    import random
    from shapely.geometry import Point
    rnd = random.Random(seed)
    x0, y0, x1, y1 = geom.bounds
    for _ in range(400):
        p = Point(rnd.uniform(x0, x1), rnd.uniform(y0, y1))
        if geom.contains(p):
            return p.x, p.y
    p = geom.representative_point()
    return p.x, p.y


def create_city(s, name, x, y, ipus=1, population=0, display=None, port=None, region=None, owner=None, geom=None):
    """New city at (x, y): goes inside the region containing the point and belongs to its owner. Its visible name goes to the
    scenario stringTable. 'port': sea region of the port (optional). 'geom': shape of 'region' on the map being registered
    (not yet installed): the point is checked against it instead of the installed regions.bin."""
    st = s.s
    name = (name or '').strip()
    if not name:
        raise ValueError('la ciudad necesita un nombre')
    if any(prop(c, 'strName') == name for c in s.all('City')):
        raise ValueError('ya existe una ciudad llamada %s' % name)
    notes = []
    if region:      # chosen region (land or sea, e.g. a base in Antarctica); the point may fall outside
        reg = next((r for r in s.regions(sea=False) + s.regions(sea=True) if prop(r, 'strName') == region), None)
        if reg is None:
            raise ValueError('no existe la región %s' % region)
        rname = region
        if geom is not None:
            from shapely.geometry import Point
            here = region if geom.buffer(1e-6).covers(Point(x, y)) else None
        else:
            try:
                here = _land_region_at(s, x, y)[1]
            except Exception:
                here = None
        if here != region:
            notes.append('aviso: el punto (%s, %s) queda fuera de %s%s' % (x, y, region, ' (está en %s)' % here if here else ''))
    else:
        reg, rname = _land_region_at(s, x, y)
    owner = owner or prop(reg, 'strOwner')
    if not owner:
        raise ValueError('la región %s no tiene dueño: elige el país de la ciudad' % rname)
    seas = {prop(r, 'strName') for r in s.regions(sea=True)}
    if port and port not in seas:
        raise ValueError('«%s» no es una región de mar del escenario' % port)
    el = ET.Element('object', {'type': 'City', 'name': 'objGOs'})
    key = re.sub(r'[^A-Za-z0-9]', '', name)
    sid = 'SID.Game.City.Name.' + key if key else None       # a name with no ASCII letters keeps the engine default
    for k, v in (('strName', name), ('sidName', sid), ('strOwner', owner), ('vecPosition', _vec(x, y)), ('nDirection', '0'),
                 ('nPopulation', str(int(population or 0))), ('strPortForRegion', port or None), ('strInitialWorkOrder', '')):
        if v is not None:
            ET.SubElement(el, 'property', {'name': k, 'value': v})
    fac = ET.SubElement(el, 'object', {'type': 'Factory', 'name': 'objFactory'})
    ET.SubElement(fac, 'property', {'name': 'nIPUs', 'value': str(int(ipus))})
    st.attach(el, reg)
    notes = ['ciudad %s creada en %s (de %s), %s IPUs' % (name, rname, owner, int(ipus))] + notes
    # always written: without it the game logs «Found no StringID» and falls back to String.<name>
    if sid:
        notes += sc.set_region_string(s, sid, (display or '').strip() or name)
    return st.eid(el), notes


def fix_landless(s, country, action, member=None, regions=None):
    """A country with no land counts as surrendered and breaks its alliance's wars. 'regions': its historic regions (with their
    cities) become its own and it stops being surrendered; 'leave': the AllianceMember 'member' is removed."""
    st = s.s
    if action == 'leave':
        el = st.get(member)
        if el is None or el.get('type') != 'AllianceMember':
            raise ValueError('ese miembro de alianza ya no existe')
        st.remove(el)
        return ['%s sale de la alianza' % country]
    if action != 'regions':
        raise ValueError('acción desconocida: %s' % action)
    names = set(regions or ()) or {prop(k, 'strRegion') for h in s.all('HistoricCountry') if prop(h, 'strCountry') == country for k in objs(h)}
    moved = []
    for r in s.regions(sea=False):
        if prop(r, 'strName') in names and prop(r, 'strOwner') != country:
            moved.append('%s (de %s)' % (prop(r, 'strName'), prop(r, 'strOwner')))
            s.update(st.eid(r), {'strOwner': country, 'strController': country})
    if not moved:
        raise ValueError('%s no tiene regiones históricas que se le puedan dar' % country)
    return ['%s recibe %s' % (country, ', '.join(moved))] + unsurrender(s, country)


def unsurrender(s, owner, region=None):
    """If 'owner' was surrendered (bSurrendered) and now has regions: it stops being so and its capital moves to a city in its
    territory (of 'region' if any, otherwise the one with most IPUs). Without a city in its territory it warns that one must be created."""
    st = s.s
    c = s.countries().get(owner)
    if c is None or prop(c, 'bSurrendered') != 'true':
        return []
    own = [r for r in s.regions(sea=False) if prop(r, 'strOwner') == owner]
    if not own:
        return []
    st.set_prop(c, 'bSurrendered', 'false')
    notes = ['%s deja de estar rendido' % owner]
    cities = {prop(ci, 'strName'): (ci, r) for r in own for ci in objs(r) if ci.get('type') == 'City'}
    cap = prop(c, 'strCapital')
    if cap in cities:
        return notes + ['capital %s: ya está en su territorio' % cap]
    if not cities:
        reg = region if region in {prop(r, 'strName') for r in own} else prop(own[0], 'strName')
        return notes + ['AVISO: %s no tiene ninguna ciudad en su territorio (%s): asígnale una región con ciudad o crea una en la región para que sea su capital'
                        % (owner, reg)]

    def ipus(ci):
        f = next((o for o in objs(ci) if o.get('type') == 'Factory'), None)
        v = prop(f, 'nIPUs') if f is not None else '0'
        return int(v) if (v or '').isdigit() else 0
    pool = [n for n, (ci, r) in cities.items() if region and prop(r, 'strName') == region] or list(cities)
    best = max(pool, key=lambda n: ipus(cities[n][0]))
    st.set_prop(c, 'strCapital', best)
    notes.append('capital de %s: %s (%s)' % (owner, best, prop(cities[best][1], 'strName')))
    if not prop(c, 'strOriginalCapital'):
        st.set_prop(c, 'strOriginalCapital', best)
    return notes


def create_producer(s, name, resource, x, y, output=1):
    """New resource (producer) at (x, y), inside the region containing the point."""
    st = s.s
    name = (name or '').strip()
    if not name:
        raise ValueError('el recurso necesita un nombre')
    res = {prop(p, 'strResource') for p in s.all('Producer')} | {'Coal', 'Metals', 'Oil'}     # the game's raw materials (a new scenario has no producers yet)
    if resource not in res:
        raise ValueError('recurso desconocido: %s (hay: %s)' % (resource, ', '.join(sorted(r for r in res if r))))
    reg, rname = _land_region_at(s, x, y)
    owner = prop(reg, 'strOwner')
    el = ET.Element('object', {'type': 'Producer', 'name': 'objGOs'})
    for k, v in (('strName', name), ('strOwner', owner), ('vecPosition', _vec(x, y)), ('strResource', resource), ('nBaseOutputRate', str(int(output)))):
        ET.SubElement(el, 'property', {'name': k, 'value': v})
    st.attach(el, reg)
    return st.eid(el), ['recurso %s (%s, %s) creado en %s (de %s)' % (name, resource, int(output), rname, owner)]


def create_army(s, owner, name, region, units):
    """New army of 'owner' in 'region'. units: [{'type': template, 'n': number}]."""
    st = s.s
    countries = s.countries()
    if owner not in countries:
        raise ValueError('no existe el país %s' % owner)
    name = (name or '').strip()
    if not name:
        raise ValueError('el ejército necesita un nombre')
    regions = {prop(r, 'strName') for r in s.regions()}
    if region not in regions:
        raise ValueError('no existe la región %s' % region)
    templates = {prop(t, 'strName') for t in s.all('UnitTemplate')}
    units = [u for u in units or [] if int(u.get('n') or 0) > 0]
    if not units:
        raise ValueError('el ejército necesita al menos una unidad')
    for u in units:
        if u['type'] not in templates:
            raise ValueError('tipo de unidad desconocido: %s' % u['type'])
    if any(prop(a, 'strName') == name and prop(a, 'strOwner') == owner for a in s.all('Army')):
        raise ValueError('%s ya tiene un ejército llamado %s' % (owner, name))
    el = ET.Element('object', {'type': 'Army', 'name': 'objGOs'})
    for k, v in (('strName', name), ('strOwner', owner), ('vecPosition', unit_position(s, region)), ('strRegion', region)):
        if v:
            ET.SubElement(el, 'property', {'name': k, 'value': v})
    for u in units:
        o = ET.SubElement(el, 'object', {'type': 'UnitSummary', 'name': 'objUnits'})
        ET.SubElement(o, 'property', {'name': 'strName', 'value': u['type']})
        ET.SubElement(o, 'property', {'name': 'nNumber', 'value': str(int(u['n']))})
    country = countries[owner]
    kids = list(country)
    arm = [k for k, x in enumerate(kids) if x.tag == 'object' and x.get('type') == 'Army']
    st.attach(el, country, index=(arm[-1] + 1) if arm else None)
    return st.eid(el), ['ejército %s de %s creado en %s con %s' % (name, owner, region, ', '.join('%d %s' % (int(u['n']), u['type']) for u in units))]


# ------------------------------------------------------------------ state of relations among several countries
COUNTRY_KEYS = {'strName', 'strCountry', 'strFromCountry', 'strToCountry', 'strINITCountryName', 'strINITAttackerCountryName',
                'strINITDefenderCountryName', 'strOwner', 'strTargetCountry'}


def relations(s, countries):
    """Relations among the chosen countries at scenario start: alliances, wars, trade, aid, agreements (military
    access...), embargoes and the scheduled events that mention them (and those that declare war or depend on one)."""
    cs = set(countries)
    pairs = {}

    def tag(a, b, text):
        if a in cs and b in cs and a != b:
            pairs.setdefault(tuple(sorted((a, b))), []).append(text)
    amembers = {}
    for al in s.all('Alliance'):
        mem = [prop(m, 'strINITCountryName') for m in objs(al) if m.get('type') == 'AllianceMember']
        amembers[prop(al, 'strINITAllianceName')] = mem
        for i, a in enumerate(mem):
            for b in mem[i + 1:]:
                tag(a, b, 'aliados (%s)' % _alliance_name(al))
    for w in s.all('War'):
        att = {prop(w, 'strINITAttackerCountryName')} | set(amembers.get(prop(w, 'strINITOffenseAllianceName') or '', []))
        dfn = {prop(w, 'strINITDefenderCountryName')} | set(amembers.get(prop(w, 'strINITDefenseAllianceName') or '', []))
        for a in att - {None, ''}:
            for b in dfn - {None, ''}:
                tag(a, b, 'en guerra (%s)' % (prop(w, 'strDisplayName') or 'guerra'))
    for f in s.all('Flow'):
        k = f.get('name')
        a, b = prop(f, 'strFromCountry'), prop(f, 'strToCountry')
        if k in ('objFlows', 'objTradeFlows'):
            tag(a, b, 'comercio %s → %s' % (a, b))
        elif k == 'objAidFlows':
            tag(a, b, 'ayuda %s → %s' % (a, b))
    for t in s.all('TreatyAgreement'):
        a, b = prop(t, 'strFromCountry'), prop(t, 'strToCountry')
        tag(a, b, '%s (%s)' % (prop(t, 'strName') or 'acuerdo', (prop(t, 'eTreatyState') or '').replace('TREATY_', '').lower()))
    events = []
    for ev in s.all('ScriptedEventDef'):
        vals = {e.get('value') for e in ev.iter('property') if e.get('name') in COUNTRY_KEYS and e.get('value')}
        hit = sorted(vals & cs)
        if not hit:
            continue
        types = {o.get('type') for o in ev.iter('object')}
        kind = ('declara guerra' if 'ActProposeDeclareWar' in types or 'ActDeclareWar' in types else
                'embargo' if any(e.get('value') == 'TRADE_RELATIONS_EMBARGOED' for e in ev.iter('property')) else
                'depende de una guerra' if 'AccessorIsAtWar' in types or 'AccessorGetAllCountryWars' in types else 'otro')
        label = prop(ev, 'strTypeLabel') or '(sin nombre)'
        events.append({'id': s.s.eid(ev), 'label': label, 'countries': hit, 'kind': kind})
        if kind in ('declara guerra', 'embargo') and len(hit) >= 2:
            tag(hit[0], hit[1], 'evento: %s (%s)' % (label, kind))
    dm = _dip_map(s)
    for (a, b), (_e, v) in dm.items():       # initial relation figure of each pair (0 terrible - 1000 excellent)
        if a in cs and b in cs and a < b:
            w = dm.get((b, a))
            if w is None or _num(w[1]) == _num(v):
                tag(a, b, 'relación inicial %s/1000 (%s)' % (v, sc.dip_label(v)))
            else:
                tag(a, b, '⚠ relación inicial distinta: %s → %s = %s (%s) · %s → %s = %s (%s)' % (a, b, v, sc.dip_label(v), b, a, w[1], sc.dip_label(w[1])))
        elif a in cs and b in cs and a > b and (b, a) not in dm:
            tag(b, a, 'relación inicial %s/1000 (%s)' % (v, sc.dip_label(v)))
    names = sorted(cs)
    for i, x in enumerate(names):            # all combinations (A-B, A-C, B-C...), even without a relation
        for y in names[i + 1:]:
            pairs.setdefault((x, y), [])
    return {'countries': sorted(cs), 'pairs': [{'a': k[0], 'b': k[1], 'tags': v,
                                                 'dip': {'ab': (dm.get((k[0], k[1])) or (None, None))[1], 'ba': (dm.get((k[1], k[0])) or (None, None))[1]}}
                                                for k, v in sorted(pairs.items())],
            'events': sorted(events, key=lambda e: (e['kind'] == 'otro', e['label']))}


def bulk_elements(s, ids, op, field=None, value=None):
    """Acciones en lote sobre ciudades, recursos y unidades: 'delete' o 'set' (ipus, population, output, owner)."""
    st = s.s
    notes = []
    for i in ids:
        el = st.get(i)
        t, name = el.get('type'), prop(el, 'strName') or el.get('type')
        if op == 'delete':
            if t == 'City':
                for c in s.countries().values():
                    for k in ('strCapital', 'strOriginalCapital'):
                        if prop(c, k) == name:
                            notes.append('AVISO: %s era %s de %s' % (name, 'la capital' if k == 'strCapital' else 'la capital original', prop(c, 'strName')))
            st.remove(el)
            notes.append('%s %s eliminado' % (t, name))
        elif field == 'ipus' and t == 'City':
            f = next((o for o in objs(el) if o.get('type') == 'Factory'), None)
            if f is None:
                notes.append('%s: sin fábrica' % name)
                continue
            if not str(value).strip().isdigit():
                raise ValueError('los IPUs deben ser un número entero')
            st.set_prop(f, 'nIPUs', str(int(value)))
            notes.append('%s: %s IPUs' % (name, int(value)))
        elif field == 'population' and t == 'City':
            if not str(value).strip().isdigit():
                raise ValueError('la población debe ser un número entero')
            st.set_prop(el, 'nPopulation', str(int(value)))
            notes.append('%s: %s hab.' % (name, int(value)))
        elif field == 'output' and t == 'Producer':
            if not str(value).strip().isdigit():
                raise ValueError('la producción debe ser un número entero')
            st.set_prop(el, 'nBaseOutputRate', str(int(value)))
            notes.append('%s: producción %s' % (name, int(value)))
        elif field == 'owner' and t in ('Army', 'AirForce', 'Fleet'):
            notes += ['%s: %s' % (name, n) for n in s.update(i, {'strOwner': value})] or ['%s: país %s' % (name, value)]
        else:
            notes.append('%s: no se puede cambiar «%s»' % (name, field))
    s._opts = None
    return notes



# ------------------------------------------------------------------ actions on countries (multiple selection)
def transfer_assets(s, sources, dest, regions=True, units=True):
    """The regions (with their cities and resources) and military units of 'sources' go to 'dest'."""
    countries = s.countries()
    if dest not in countries:
        raise ValueError('no existe el país %s' % dest)
    notes = []
    for src in sources:
        if src == dest or src not in countries:
            continue
        if regions:
            mine = [r for r in s.regions(sea=False) if prop(r, 'strOwner') == src]
            for r in mine:
                s.update(s.s.eid(r), {'strOwner': dest, 'strController': dest})
            if mine:
                notes.append('%s → %s: %d región(es) con sus ciudades y recursos' % (src, dest, len(mine)))
        if units:
            n = 0
            for t in ('Army', 'AirForce', 'Fleet'):
                for g in list(s.all(t)):
                    if prop(g, 'strOwner') == src:
                        s.update(s.s.eid(g), {'strOwner': dest})
                        n += 1
            if n:
                notes.append('%s → %s: %d unidad(es) militar(es)' % (src, dest, n))
    if regions:
        notes += unsurrender(s, dest)
    return notes


def _owned(s, name):
    regs = [r for r in s.regions(sea=False) if prop(r, 'strOwner') == name]
    units = [g for t in ('Army', 'AirForce', 'Fleet') for g in s.all(t) if prop(g, 'strOwner') == name]
    return regs, units


def duplicate_countries(s):
    """[(duplicate, good)]: nations that are the same written differently («UnitedStates» / «United States»). Keeps the one whose
    name is written as in vanilla (no joined words: «South Africa», not «UnionOfSouthAfrica») and, if tied, the one
    with more regions. Also
    «ElSalvador» / «Salvador» and «UnionOfSouthAfrica» / «South Africa» (article or «Union of» in front)."""
    import unicodedata
    norm = lambda t: re.sub(r'^(el|la|the|unionof)(?=[a-z]{4})', '', country_key(t))
    groups = {}
    for c in s.countries():
        groups.setdefault(norm(c), []).append(c)
    out = []
    for g in groups.values():
        if len(g) > 1:
            keep = max(g, key=lambda c: (not re.search(r'[a-z][A-Z]', c), len(_owned(s, c)[0])))   # «UnionOfSouthAfrica» shows like this in the game
            out += [(c, keep) for c in g if c != keep]
    return out


def merge_country(s, dup, keep):
    """Merges nation 'dup' into 'keep' (the same one written differently): its regions, units and historic regions go to 'keep'
    and 'dup' is removed from the scenario."""
    notes = []
    hist = [prop(k, 'strRegion') for h in s.all('HistoricCountry') if prop(h, 'strCountry') == dup for k in objs(h)]
    have = {prop(k, 'strRegion') for h in s.all('HistoricCountry') if prop(h, 'strCountry') == keep for k in objs(h)}
    for r in hist:
        if r and r not in have:
            toggle_historic(s, keep, r); have.add(r)
    play = [w for w in s.all('WrappedString') if w.get('name') == 'objPlayableCountries']
    for w in play:                         # playable countries (scenarioinfo.xml): the duplicate becomes the good one, without repeating
        if prop(w, 'strString') == dup:
            if any(prop(x, 'strString') == keep for x in play):
                s.s.remove(w)
            else:
                s.s.set_prop(w, 'strString', keep)
    for v in s.all('View'):                # map views (game.xml): alias of the duplicate -> the good one, without repeating
        al = [p for p in v if p.tag == 'property' and p.get('name') == 'strAliases']
        for p in al:
            if p.get('value') == dup:
                if any(x.get('value') == keep for x in al):
                    v.remove(p)
                else:
                    p.set('value', keep)
                s.s.touch(v, structural=True)
    cs = s.countries()
    if prop(cs[dup], 'bNonPlayable') == 'false' and prop(cs[keep], 'bNonPlayable') == 'true':
        s.s.set_prop(cs[keep], 'bNonPlayable', 'false')     # if the duplicate was playable, the good one too
    for t in s.all('TriggerCountry'):      # AI triggers of other countries («war if they invade dup») -> the good one
        if prop(t, 'strName') == dup:
            s.s.set_prop(t, 'strName', keep)
    notes += delete_country(s, dup, keep)
    return ['%s fusionado en %s (%d región(es) histórica(s))' % (dup, keep, len(hist))] + notes


def delete_country(s, name, dest=None):
    """Removes a country from the scenario: its regions and units go to 'dest' (required if it has any), it is removed from alliances, wars,
    trade, aid, agreements and historic countries, and its files stop being loaded (country*/player*.xml leave game.xml and
    the player leaves gamestate.xml; the files stay in the folder but the game ignores them)."""
    st = s.s
    countries = s.countries()
    if name not in countries:
        raise ValueError('no existe el país %s' % name)
    regs, units = _owned(s, name)
    notes = []
    if regs or units:
        if not dest or dest == name:
            raise ValueError('%s tiene %d región(es) y %d unidad(es): elige a qué país pasan' % (name, len(regs), len(units)))
        notes += transfer_assets(s, [name], dest)
    # alliances: removed as a member (if it was the leader, passes to another or the alliance disappears)
    for al in list(s.all('Alliance')):
        mem = [m for m in objs(al) if m.get('type') == 'AllianceMember']
        for m in [m for m in mem if prop(m, 'strINITCountryName') == name]:
            notes += leave_alliance(s, al, m)
            if al not in s.all('Alliance'):
                break
    for w in list(s.all('War')):
        if name in (prop(w, 'strINITAttackerCountryName'), prop(w, 'strINITDefenderCountryName')):
            st.remove(w)
            notes.append('guerra %s: quitada' % (prop(w, 'strDisplayName') or '?'))
    for f in list(s.all('Flow')):
        if name in (prop(f, 'strFromCountry'), prop(f, 'strToCountry')):
            st.remove(f)
    for t in list(s.all('TreatyAgreement')):
        if name in (prop(t, 'strFromCountry'), prop(t, 'strToCountry')):
            st.remove(t)
    for h in list(s.all('HistoricCountry')):
        if prop(h, 'strCountry') == name:
            st.remove(h)
    # other countries' AI reactions to it and starting relations with it (the validator flags them as naming a missing country)
    for t, k in (('TriggerCountry', 'strName'), ('DipRelInitialValue', 'strTargetCountry')):
        for o in list(s.all(t)):
            if prop(o, k) == name:
                st.remove(o)
    notes += remove_skin(s, name)
    import scenario_events
    notes += scenario_events.drop_country(s, name)
    # archivos: game.xml deja de cargarlos; el jugador sale de gamestate.xml
    for g in s.all('GO'):
        ff = g.get('fromFile') or ''
        if ff in ('country%s.xml' % name, 'player%s.xml' % name):
            st.remove(g)
    for pl in list(s.all('Player', lambda f: f == 'gamestate.xml')):
        if prop(pl, 'strName') == name:
            st.remove(pl)
    s.paths = [p for p in s.paths if os.path.basename(p) not in ('country%s.xml' % name, 'player%s.xml' % name)]
    s._opts = None
    notes.append('%s eliminado del escenario (sus archivos ya no se cargan)' % name)
    return notes


# ------------------------------------------------------------------ troop skins (3D unit models per country)
SKIN_FILES = {'land': 'MKDTableCountryAliasesLand.xml', 'air': 'MKDTableCountryAliasesAir.xml'}


def _skin_nodes(s, kind):
    """{country: MKDNode} of the scenario's own CountryAliases<kind> table (shared ScenarioDefaults files are not touched)."""
    ext = set(getattr(s, 'external', []))
    return {prop(e, 'strKey'): e for e in s.model_nodes(SKIN_FILES[kind]) if prop(e, 'strKey') and s.s.doc_of[e] not in ext}


def _skin_default(s, kind):
    ext = set(getattr(s, 'external', []))
    return next((e for e in s.model_nodes(SKIN_FILES[kind]) if not prop(e, 'strKey') and s.s.doc_of[e] not in ext), None)


def _aliases(node):
    return [(prop(a, 'strKey'), next((prop(r, 'strSpriteName') for r in objs(a) if r.get('type') == 'SpriteRefName'), None), a)
            for a in objs(node) if a.get('type') == 'MKDNode']


def country_skins(s, country):
    """For the nation panel: per kind, whether the scenario has the table, the country's aliases (own or the default ones) and the
    sprite names the table already uses, plus which countries have their own node."""
    out = {}
    for kind in SKIN_FILES:
        nodes, default = _skin_nodes(s, kind), _skin_default(s, kind)
        if not nodes and default is None:
            out[kind] = None
            continue
        own = nodes.get(country)
        sprites = sorted({sp for n in list(nodes.values()) + [default] if n is not None for _, sp, _ in _aliases(n) if sp})
        out[kind] = {'own': own is not None, 'countries': sorted(nodes),
                     'aliases': [{'alias': a, 'sprite': sp} for a, sp, _ in _aliases(own if own is not None else default) if a],
                     'sprites': sprites}
    return out


def copy_skin(s, target, source, kinds=('land', 'air')):
    """The target country uses the same unit models as 'source': copy of its node (replaces the target's own one)."""
    st, notes = s.s, []
    if target == source:
        return notes
    for kind in kinds:
        nodes = _skin_nodes(s, kind)
        if source not in nodes:
            notes.append(SKIN_NOTES[kind][0] % (source, target))
            continue
        if target in nodes:
            st.remove(nodes[target])
        e = copy.deepcopy(nodes[source])
        for p in e:
            if p.tag == 'property' and p.get('name') == 'strKey':
                p.set('value', target)
        par = st.parent[nodes[source]]
        st.attach(e, par, index=list(par).index(nodes[source]) + 1)
        notes.append(SKIN_NOTES[kind][1] % (target, source))
    return notes


def set_skin_sprite(s, country, kind, alias, sprite):
    """One alias of the country uses another sprite; a country without its own node gets a copy of the default one first."""
    st = s.s
    node = _skin_nodes(s, kind).get(country)
    if node is None:
        default = _skin_default(s, kind)
        if default is None:
            raise ValueError('el escenario no tiene su propia tabla %s' % SKIN_FILES[kind])
        node = copy.deepcopy(default)
        node.set('name', 'objNodes')
        node.insert(0, ET.Element('property', {'name': 'strKey', 'value': country}))
        st.attach(node, st.parent[default])
    hit = next((a for a in _aliases(node) if a[0] == alias), None)
    if hit is None:
        raise ValueError('%s no tiene la unidad «%s»' % (country, alias))
    ref = next(r for r in objs(hit[2]) if r.get('type') == 'SpriteRefName')
    st.set_prop(ref, 'strSpriteName', sprite)
    return ['%s: %s → %s' % (country, alias, sprite)]


def remove_skin(s, country):
    notes = []
    for kind in SKIN_FILES:
        node = _skin_nodes(s, kind).get(country)
        if node is not None:
            s.s.remove(node)
            notes.append(SKIN_NOTES[kind][2] % country)
    return notes


SKIN_NOTES = {'land': ('%s no tiene modelos de tierra propios: %s se queda como estaba', '%s usa los modelos de tierra de %s',
                       'modelos de tierra de %s: quitados'),
              'air': ('%s no tiene modelos de aire propios: %s se queda como estaba', '%s usa los modelos de aire de %s',
                      'modelos de aire de %s: quitados')}


def make_surrendered(s, name, capital, dest=None):
    """Turns a country into a surrendered nation the player can liberate: no regions, with desired capital in 'capital' and
    that region among its historic regions. If it has regions or units, they go to 'dest' (required)."""
    st = s.s
    countries = s.countries()
    c = countries.get(name)
    if c is None:
        raise ValueError('no existe el país %s' % name)
    cities = _city_region(s)
    if capital not in cities:
        raise ValueError('la ciudad «%s» no existe en el escenario' % capital)
    notes = []
    regs, units = _owned(s, name)
    if regs or units:
        if not dest or dest == name:
            raise ValueError('%s tiene %d región(es) y %d unidad(es): elige a qué país pasan' % (name, len(regs), len(units)))
        notes += transfer_assets(s, [name], dest)
    # the desired capital: cannot belong to this country (it has no regions now); stays as a city of another
    st.set_prop(c, 'bSurrendered', 'true')
    st.set_prop(c, 'strCapital', capital)
    st.set_prop(c, 'strOriginalCapital', capital)
    reg = cities[capital]
    have = set()
    for h in s.all('HistoricCountry'):
        if prop(h, 'strCountry') == name:
            have |= {prop(k, 'strRegion') for k in objs(h)}
    if reg not in have:
        notes.append(toggle_historic(s, name, reg)['note'])
    notes.append('%s es ahora una nación rendida: capital anhelada %s (en %s)' % (name, capital, reg))
    return notes



# ------------------------------------------------------------------ validation of surrendered (liberable) nations
def _best_city_in(s, regions):
    """City (name, region) with most IPUs among the given regions (the one to be desired capital); None if none."""
    st = s.s
    best, score = None, -1
    for c in s.all('City'):
        reg = prop(st.parent.get(c), 'strName')
        if reg not in regions:
            continue
        f = next((o for o in objs(c) if o.get('type') == 'Factory'), None)
        v = prop(f, 'nIPUs') if f is not None else '0'
        sc_ = (int(v) if (v or '').isdigit() else 0) * 10 + (1 if prop(c, 'strPortForRegion') else 0)
        if sc_ > score:
            best, score = (prop(c, 'strName'), reg), sc_
    return best


def surrendered_issues(s):
    """Warnings about surrendered nations (bSurrendered) the player could not liberate: no valid capital, a capital outside
    their historic regions or no historic regions (in that case they do not appear in the game)."""
    out = []
    countries = s.countries()
    for x in surrendered(s):
        name = x['country']
        c = countries.get(name)
        if c is None or prop(c, 'bSurrendered') != 'true' or x['liberable']:
            continue
        hist = set(x['historic'])
        cand = _best_city_in(s, hist) if hist else None
        if not hist:
            msg = ('%s (nación rendida): no aparecerá en el juego como liberable. Le faltan regiones históricas '
                   '(pestaña Historic Countries) y una capital en ellas. Motivos: %s' % (name, '; '.join(x['reasons'])))
        else:
            why = '; '.join(x['reasons'])
            msg = '%s (nación rendida): no se podrá liberar en el juego. %s.' % (name, why[:1].upper() + why[1:])
            if cand is None:
                msg += ' Ninguna de sus regiones históricas tiene una ciudad: crea una (pestaña Cities → ＋ Nueva ciudad).'
        out.append({'level': 'warning', 'msg': msg, 'id': x['id'],
                    'fix': {'kind': 'capital', 'country': name, 'city': cand[0], 'region': cand[1]} if cand else None})
    return out


def auto_capitals(s, only=None):
    """Automatic desired capital for non-liberable surrendered nations: the city with most IPUs in their historic regions."""
    st = s.s
    countries = s.countries()
    notes = []
    for it in surrendered_issues(s):
        fx = it.get('fix')
        if not fx or (only and fx['country'] not in only):
            continue
        c = countries[fx['country']]
        st.set_prop(c, 'strCapital', fx['city'])
        st.set_prop(c, 'strOriginalCapital', fx['city'])
        notes.append('%s: capital anhelada %s (en %s, una de sus regiones históricas)' % (fx['country'], fx['city'], fx['region']))
    if not notes:
        notes.append('no hay naciones rendidas a las que se pueda asignar capital')
    return notes



# ------------------------------------------------------------------ initial diplomatic relations (symmetric)
def _dip_map(s):
    """{(country, towards): (element, value)} of the players' DipRelInitialValue."""
    out = {}
    for e in s.all('DipRelInitialValue'):
        a, b, v = s.owner_of_player(e), prop(e, 'strTargetCountry'), prop(e, 'nValue')
        if a and b:
            out[(a, b)] = (e, v)
    return out


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def diplomacy_issues(s):
    """Two countries must have the same relation figure to each other (A->B = B->A) or the game applies different figures.
    Warns about pairs with different values and those defined in one direction only."""
    out = []
    m = _dip_map(s)
    for (a, b), (e, v) in sorted(m.items()):          # outside the range 0 (terrible) - 1000 (excellent)
        x = _num(v)
        if x is None or not (sc.DIP_MIN <= x <= sc.DIP_MAX) or x != int(x):
            out.append({'level': 'error', 'id': s.s.eid(e),
                        'msg': 'Relación diplomática %s → %s = %s: debe ser un entero de %d (pésimas) a %d (excelentes).' % (a, b, v, sc.DIP_MIN, sc.DIP_MAX),
                        'fix': {'kind': 'range', 'id': s.s.eid(e), 'value': str(int(min(sc.DIP_MAX, max(sc.DIP_MIN, round(x))))) if x is not None else '500',
                                'label': 'Ajustar a %s' % (str(int(min(sc.DIP_MAX, max(sc.DIP_MIN, round(x))))) if x is not None else '500')}})
    seen = set()
    for (a, b), (e, v) in sorted(m.items()):
        key = tuple(sorted((a, b)))
        if key in seen or a == b:
            continue
        seen.add(key)
        other = m.get((b, a))
        if other is None:
            if _num(v) == 0:          # no entry equals the default value (0): not a mismatch
                continue
            out.append({'level': 'warning', 'id': s.s.eid(e),
                        'msg': 'Relación diplomática %s → %s = %s, pero %s no define la suya con %s: en el juego las cifras no coinciden.' % (a, b, v, b, a),
                        'fix': {'kind': 'dip', 'a': a, 'b': b, 'use': 'a', 'label': 'Crear %s → %s = %s' % (b, a, v)}})
        elif _num(v) != _num(other[1]):
            out.append({'level': 'error', 'id': s.s.eid(e),
                        'msg': 'Relaciones diplomáticas distintas entre %s y %s: %s → %s = %s pero %s → %s = %s. Deben tener la misma cifra.' % (a, b, a, b, v, b, a, other[1]),
                        'fix': {'kind': 'dip', 'a': a, 'b': b, 'choices': [
                            {'use': 'a', 'label': 'Usar %s' % v}, {'use': 'b', 'label': 'Usar %s' % other[1]},
                            {'use': 'avg', 'label': 'Promedio (%s)' % _fmt_avg(v, other[1])}]}})
    return out


NATION_REFS = ('strOwner', 'strController', 'strTargetCountry', 'strFromCountry', 'strToCountry', 'strCountry', 'strINITCountryName',
               'strINITAttackerCountryName', 'strINITDefenderCountryName')


def duplicate_issues(s):
    """Repeated entries that prevent creating the game: two Players with the same name in gamestate.xml («Found duplicate
    player named …»), the same file loaded twice in game.xml or a repeated alias in a view."""
    out = []
    players = {}
    for p in s.all('Player', lambda f: f == 'gamestate.xml'):
        if prop(p, 'strName'):
            players.setdefault(prop(p, 'strName'), []).append(p)
    for n, ps in sorted(players.items()):
        if len(ps) < 2:
            continue
        own = s.countries().get(n)
        flag = prop(own, 'strFlagName') if own is not None else None
        choices = []
        for k, p in enumerate(ps, 1):
            what = 'bandera %s, color %s, descripción %s' % (prop(p, 'strFlagName') or '—', prop(p, 'colCountryColor') or '—',
                                                         (prop(p, 'sidShortDescription') or '—').split('.')[-1])
            choices.append({'remove': [s.s.eid(x) for x in ps if x is not p], 'label': 'Dejar el n.º %d (%s)' % (k, what),
                            'best': prop(p, 'strFlagName') == flag or (prop(p, 'sidShortDescription') or '').endswith('.' + re.sub(r'[^A-Za-z0-9]', '', n))})
        choices.sort(key=lambda c: not c['best'])
        out.append({'level': 'error', 'id': s.s.eid(ps[0]),
                    'msg': 'gamestate.xml tiene %d jugadores llamados «%s»: el juego no crea la partida («Found duplicate player named %s»). '
                           'Deja uno.' % (len(ps), n, n),
                    'fix': {'kind': 'dupe', 'choices': [{'remove': c['remove'], 'label': c['label']} for c in choices]}})
    pdata = {}
    for p in s.all('MEPlayerData'):
        pdata.setdefault(prop(p, 'strOwner'), []).append(p)
        if prop(p, 'strName') and prop(p, 'strOwner') and prop(p, 'strName') != prop(p, 'strOwner'):
            out.append({'level': 'error', 'id': s.s.eid(p),
                        'msg': '%s: sus datos de jugador se llaman «%s» (deben llamarse como el país; suele venir de copiar una plantilla).'
                               % (prop(p, 'strOwner'), prop(p, 'strName')),
                        'fix': {'kind': 'nation', 'items': [{'id': s.s.eid(p), 'prop': 'strName', 'dip': False}],
                                'choices': [{'value': prop(p, 'strOwner'), 'label': 'Llamarlos %s' % prop(p, 'strOwner')}]}})
    for n, ps in sorted((k, v) for k, v in pdata.items() if k):
        if len(ps) < 2:
            continue
        out.append({'level': 'error', 'id': s.s.eid(ps[0]),
                    'msg': '%s tiene %d datos de jugador (MEPlayerData): el juego no crea la partida («Found duplicate PlayerData»). Deja uno.' % (n, len(ps)),
                    'fix': {'kind': 'dupe', 'choices': [{'remove': [s.s.eid(x) for x in ps if x is not p],
                            'label': 'Dejar el n.º %d (%s, %d elementos dentro)' % (k, prop(p, 'strName') or '—', len(objs(p)))}
                            for k, p in sorted(enumerate(ps, 1), key=lambda kp: -len(objs(kp[1])))]}})
    for v in s.all('View') + s.all('MEGame', lambda f: f == 'game.xml'):
        seen, extra = set(), []
        for p in list(v):
            key = (p.get('name'), p.get('value')) if p.tag == 'property' and p.get('name') == 'strAliases' else \
                ('GO', p.get('fromFile')) if p.tag == 'object' and p.get('fromFile') else None
            if key is None:
                continue
            if key in seen:
                extra.append(p)
            seen.add(key)
        if extra:
            names = ', '.join(sorted({x.get('value') or x.get('fromFile') for x in extra}))
            out.append({'level': 'error', 'id': s.s.eid(v),
                        'msg': 'game.xml repite %s: %s.' % ('archivos cargados' if extra[0].tag == 'object' else 'alias de la vista', names),
                        'fix': {'kind': 'dupe', 'choices': [{'remove_dupes': s.s.eid(v), 'label': 'Quitar los repetidos (%d)' % len(extra)}]}})
    return out


def remove_duplicates(s, remove=None, parent=None):
    """duplicate_issues fix: deletes the chosen Players or the repeated aliases/files of a game.xml object."""
    st = s.s
    n = 0
    for i in remove or []:
        el = st.get(i)
        if el is not None:
            st.remove(el); n += 1
    if parent is not None:
        v = st.get(parent)
        seen = set()
        for p in list(v):
            key = (p.get('name'), p.get('value')) if p.tag == 'property' and p.get('name') == 'strAliases' else \
                ('GO', p.get('fromFile')) if p.tag == 'object' and p.get('fromFile') else None
            if key is None:
                continue
            if key in seen:
                if p.tag == 'object':
                    st.remove(p)
                else:
                    v.remove(p); st.touch(v, structural=True)
                n += 1
            seen.add(key)
    return ['%d entrada(s) repetida(s) quitada(s)' % n]


def unknown_nation_issues(s):
    """References to nations that do not exist in the scenario (e.g. «Cyrpus» for «Cyprus»): the game ignores them or fails.
    Proposes the most similar nation, or deleting the entry if it is a diplomatic relation."""
    import difflib
    names = set(s.countries())
    if not names:
        return []
    found = {}                  # nombre inexistente -> [(objeto, propiedad, archivo)]
    for p in s.paths:
        for obj in s.s.docs[p].getroot().iter('object'):
            if (obj.get('type') or '').startswith(('Act', 'Accessor', 'Rule')):
                continue
            for pr in obj.findall('property'):
                n, v = pr.get('name'), (pr.get('value') or '').strip()
                if n in NATION_REFS and v and v not in names and not v.startswith(('{', '$')):
                    found.setdefault(v, []).append((obj, n, os.path.basename(p)))
    out = []
    for v, refs in sorted(found.items()):
        near = difflib.get_close_matches(v, names, 1, 0.75)
        items = [{'id': s.s.eid(o), 'prop': n, 'dip': o.get('type') == 'DipRelInitialValue'} for o, n, _ in refs]
        choices = []
        if near:
            choices.append({'value': near[0], 'label': 'Cambiar a %s en todas (%d)' % (near[0], len(items))})
        if any(i['dip'] for i in items):
            choices.append({'delete': True, 'label': 'Borrar sus relaciones diplomáticas (%d)' % sum(i['dip'] for i in items)})
        files = sorted({f for _, _, f in refs})
        out.append({'level': 'error' if near else 'warning', 'id': items[0]['id'],
                    'msg': '«%s» aparece %d vez/veces (%s%s) pero esa nación no existe en el escenario%s.' % (
                        v, len(items), ', '.join(files[:4]), '…' if len(files) > 4 else '',
                        ' — ¿error de escritura de %s?' % near[0] if near else ''),
                    'fix': {'kind': 'nation', 'items': items, 'choices': choices} if choices else None})
    return out


def _fmt_avg(x, y):
    a, b = _num(x), _num(y)
    if a is None or b is None:
        return '?'
    r = (a + b) / 2
    return str(int(round(r))) if abs(r - round(r)) < 1e-9 or True else str(r)


def fix_diplomacy(s, items):
    """items: [{'a','b','use': 'a'|'b'|'avg'}]. Makes both directions have the same figure (creates the missing one)."""
    st = s.s
    m = _dip_map(s)
    notes = []
    for it in items:
        a, b, use = it['a'], it['b'], it.get('use', 'a')
        ea, eb = m.get((a, b)), m.get((b, a))
        va, vb = (ea[1] if ea else None), (eb[1] if eb else None)
        if it.get('value') is not None:                    # figure chosen by hand (0 terrible - 1000 excellent)
            sv = str(it['value']).strip()
            if not re.fullmatch(r'\d+', sv) or not (sc.DIP_MIN <= int(sv) <= sc.DIP_MAX):
                raise ValueError('la relación diplomática va de %d (pésimas) a %d (excelentes): «%s» no vale' % (sc.DIP_MIN, sc.DIP_MAX, it['value']))
            val = str(int(sv))
        elif use == 'b' and vb is not None:
            val = vb
        elif use == 'avg' and _num(va) is not None and _num(vb) is not None:
            val = _fmt_avg(va, vb)
        elif use in ('max', 'min') and _num(va) is not None and _num(vb) is not None:
            val = (max if use == 'max' else min)((va, vb), key=_num)
        else:
            val = va if va is not None else vb
        for (x, y, e) in ((a, b, ea), (b, a, eb)):
            if e is not None:
                if e[1] != val:
                    st.set_prop(e[0], 'nValue', str(val))
            else:           # that direction is missing: added to player x
                pd = next((p for p in s.all('MEPlayerData') if prop(p, 'strOwner') == x), None)
                if pd is None:
                    notes.append('AVISO: %s no tiene datos de jugador donde guardar su relación con %s' % (x, y))
                    continue
                el = ET.Element('object', {'type': 'DipRelInitialValue', 'name': 'objDipRelInitialValues'})
                ET.SubElement(el, 'property', {'name': 'strTargetCountry', 'value': y})
                ET.SubElement(el, 'property', {'name': 'nValue', 'value': str(val)})
                # inside its DipRelInitialValueList: loose in MEPlayerData the game does not load player*.xml («Error creating game»)
                lst = next((o for o in objs(pd) if o.get('type') == 'DipRelInitialValueList'), None)
                if lst is None:
                    lst = ET.Element('object', {'type': 'DipRelInitialValueList', 'name': 'objDipRelInitialValueList'})
                    ET.SubElement(lst, 'property', {'name': 'nDefault', 'value': '500'})
                    st.attach(lst, pd)
                st.attach(el, lst)
        notes.append('%s ↔ %s: relación %s' % (a, b, val))
    return notes



# ------------------------------------------------------------------ desired territories (player region lists)
def _player_data(s, country):
    return next((p for p in s.all('MEPlayerData') if prop(p, 'strOwner') == country), None)


def _region_lists(pd):
    """[(NamedParameterBlock, RegionListParameter)] of BasicRegionLists in the player data."""
    out = []
    for blk in objs(pd):
        if blk.get('type') == 'NamedParameterBlock' and prop(blk, 'strName') == 'BasicRegionLists':
            out += [(blk, rl) for rl in objs(blk) if rl.get('type') == 'RegionListParameter']
    return out


def claims(s, country):
    """Player region lists: «Historic» are the desired territories (those the AI wants to recover); the others are
    named lists used by events and the AI (e.g. GermanyDesiredUSSR1940)."""
    pd = _player_data(s, country)
    if pd is None:
        return {'player': False, 'lists': []}
    lists = []
    for _blk, rl in _region_lists(pd):
        lists.append({'name': prop(rl, 'strName'), 'regions': [p.get('value') for p in rl if p.tag == 'property' and p.get('name') == 'strRegions']})
    lists.sort(key=lambda x: (x['name'] != 'Historic', x['name']))
    return {'player': True, 'lists': lists}


def set_claims(s, country, listname, regions):
    """Sets the player list «listname» to exactly these regions (creates it, and the BasicRegionLists block, if needed)."""
    st = s.s
    pd = _player_data(s, country)
    if pd is None:
        raise ValueError('%s no tiene datos de jugador (player%s.xml)' % (country, country))
    known = {prop(r, 'strName') for r in s.regions()}
    bad = [r for r in regions if r not in known]
    if bad:
        raise ValueError('regiones desconocidas: %s' % ', '.join(bad))
    listname = (listname or 'Historic').strip()
    regions = list(dict.fromkeys(regions))
    blk = next((b for b, _rl in _region_lists(pd)), None) or next(
        (b for b in objs(pd) if b.get('type') == 'NamedParameterBlock' and prop(b, 'strName') == 'BasicRegionLists'), None)
    if blk is None:
        blk = ET.Element('object', {'type': 'NamedParameterBlock', 'name': 'objParameterBlocks'})
        ET.SubElement(blk, 'property', {'name': 'strName', 'value': 'BasicRegionLists'})
        st.attach(blk, pd)
    rl = next((x for b, x in _region_lists(pd) if prop(x, 'strName') == listname), None)
    if rl is None:
        rl = ET.Element('object', {'type': 'RegionListParameter', 'name': 'objRegionLists'})
        ET.SubElement(rl, 'property', {'name': 'strName', 'value': listname})
        st.attach(rl, blk)
    for p_ in [p_ for p_ in rl if p_.tag == 'property' and p_.get('name') == 'strRegions']:
        rl.remove(p_)
        st.parent.pop(p_, None)
    for r in regions:
        el = ET.SubElement(rl, 'property', {'name': 'strRegions', 'value': r})
        st.parent[el] = rl
        st.doc_of[el] = st.doc_of[rl]
    st.touch(rl, structural=True)
    return ['%s · %s: %d territorio(s) anhelado(s)' % (country, listname, len(regions))]



AI_TRAITS = ('nInternationalInvolvement', 'nAggressiveNature', 'nMilitaryPosture', 'nMilitaryDoctrine', 'nDomesticPolicy',
             'nSciencePolicy', 'nPoliticalStability')


def ai_traits(s, country):
    pd = _player_data(s, country)
    if pd is None:
        return {'player': False}
    return {'player': True, 'id': s.s.eid(pd), 'traits': {k: prop(pd, k) for k in AI_TRAITS}}


# ---------------------------------------------------------------------------------------- rename a country
# properties whose value is the internal name of a country (in any object); strName only in objects that are the country
COUNTRY_PROPS = {'strOwner', 'strController', 'strTargetCountry', 'strHomelands', 'strFoggees', 'strINITCountryName', 'strFromCountry',
                 'strToCountry', 'strCountry', 'strCountryName', 'strTargetCountries', 'strINITAttackerCountryName', 'strINITDefenderCountryName',
                 'strWinningCountryName', 'strLosingCountryName', 'strWarTriggerCountriesA', 'strWarTriggerCountriesB', 'strWarTriggerCountryA',
                 'strWarTriggerCountryB', 'strOtherCountry', 'strInCountry', 'strPlayer', 'strAliases', 'strController'}
COUNTRY_NAME_TYPES = {'MECountry', 'Player', 'PlayerGenNames', 'TriggerCountry', 'MEPlayerData'}
SID_KINDS = ('Name', 'Possessive', 'Adjective', 'People', 'Alliance')


def _slug(text):
    return re.sub(r'[^A-Za-z0-9]', '', text or '')


def rename_country(s, old, new, code=True, keep_shown=False):
    """Renames a country. code=False: only the name shown in the game (its SID text).
    code=True: also the internal name throughout the scenario (owners, diplomacy, AI, events, alliances, wars, treaties,
    unit models...), its country/player<País>.xml files (renamed on save) and its name SIDs.
    keep_shown=True: the name shown in the game does not change (e.g. «Myanmar» with internal name «Burma» as in vanilla)."""
    st = s.s
    new = (new or '').strip()
    countries = s.countries()
    if old not in countries:
        raise ValueError('no existe el país «%s»' % old)
    if not new:
        raise ValueError('escribe el nombre nuevo')
    notes = []
    c = countries[old]
    pl = next((p for p in s.all('Player', lambda f: f == 'gamestate.xml') if prop(p, 'strName') == old), None)
    sid_old = prop(c, 'sidName') or (prop(pl, 'sidName') if pl is not None else None) or 'SID.Game.Country.Name.' + _slug(old)
    if not code:
        notes += sc.set_region_string(s, sid_old, new)
        return ['%s se verá en el juego como «%s» (el nombre interno sigue siendo %s)' % (old, new, old)] + notes
    if new in countries:
        raise ValueError('ya existe un país «%s»' % new)
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 .'\-]*", new):
        raise ValueError('nombre interno: letras, números, espacios, puntos, apóstrofos o guiones')
    ext = set(getattr(s, 'external', []))
    n, outside = 0, 0
    q_old = "'%s'" % old
    # goal parameters holding countries: StringParameter strValue, or a VariableStringParameter list of strValues
    # (TargetCountryNames of HGoalFormAlliance and others; the only literal country list in vanilla)
    country_params = ('CountryAName', 'CountryBName', 'TargetCountryNames')
    for p in s.paths:
        for par in st.docs[p].getroot().iter('object'):
            t = par.get('type')
            sp_name = prop(par, 'strName') if t in ('StringParameter', 'VariableStringParameter') else None
            for e in par:
                if e.tag != 'property':
                    continue
                k, v = e.get('name'), e.get('value')
                hit = (v == old and (k in COUNTRY_PROPS or (k == 'strName' and t in COUNTRY_NAME_TYPES)
                                     or (k == 'strKey' and t == 'MKDNode') or (k == 'strString' and t == 'WrappedString')
                                     or (k in ('strValue', 'strValues') and sp_name in country_params)))
                expr = k in ('expRession', 'expWhere') and v and q_old in v
                if not (hit or expr):
                    continue
                if p in ext:          # shared ScenarioDefaults data: not touched (used by other scenarios)
                    outside += 1
                    continue
                e.set('value', new if hit else v.replace(q_old, "'%s'" % new))
                st.touch(par)
                n += 1
    notes.append('%s → %s: %d referencias cambiadas' % (old, new, n))
    if outside:
        notes.append('AVISO: %d referencias a %s en archivos compartidos de ScenarioDefaults no se cambian (los usan otros escenarios)' % (outside, old))
    # country/player<País>.xml files: renamed (on save the new one is written and the old one deleted) and game.xml loads them
    st.renamed = getattr(st, 'renamed', {})
    for pre in ('country', 'player'):
        op = os.path.abspath(os.path.join(s.dir, '%s%s.xml' % (pre, old)))
        np_ = os.path.abspath(os.path.join(s.dir, '%s%s.xml' % (pre, new)))
        if op in st.docs and op in s.paths:
            _rekey(st, op, np_)
            st.dirty.add(np_)
            st.restructured.add(np_)
            st.renamed[np_] = st.renamed.pop(op, op)
            s.paths = [np_ if x == op else x for x in s.paths]
            for g in s.all('GO'):
                if g.get('fromFile') == '%s%s.xml' % (pre, old):
                    g.set('fromFile', '%s%s.xml' % (pre, new))
                    st.touch(g)
            notes.append('%s%s.xml → %s%s.xml (al guardar)' % (pre, old, pre, new))
    # name SID: the new ones with the text of the old ones (the name becomes the new one)
    for kind in SID_KINDS:
        so, sn = 'SID.Game.Country.%s.%s' % (kind, _slug(old)), 'SID.Game.Country.%s.%s' % (kind, _slug(new))
        txt = s.strings.get(so)
        if txt is None:
            try:
                import scenario_events
                txt = scenario_events._string(s, so)
            except Exception:
                txt = None
        if keep_shown:     # the new SIDs with the same text that was shown
            if txt or kind == 'Name':
                notes += sc.set_region_string(s, sn, txt or old)
            continue
        if txt:            # «Chile's» → «Chilean Republic's»; «Chilean» se queda (no es la palabra entera)
            txt = re.sub(r'(?<![A-Za-z])%s(?![A-Za-z])' % re.escape(old), new, txt)
        notes += sc.set_region_string(s, sn, new if kind == 'Name' or not txt else txt)
    for el in (c, pl):
        if el is not None and prop(el, 'sidName'):
            st.set_prop(el, 'sidName', 'SID.Game.Country.Name.' + _slug(new))
    s._opts = None
    return notes
