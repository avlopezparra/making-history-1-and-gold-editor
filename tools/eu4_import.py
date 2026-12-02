"""New MH1 scenario from Europa Universalis IV (history at a start date, 1444.11.11 by default) on the WorldEU4 regionpack.

    python -u eu4_import.py "<scenario name>" [--fecha 1444.11.11] [--eu4 "<EU4 folder>"] [--escenarios <scratch folder>]

WorldEU4 is drawn in EU4's own frame: a pixel (px, py) of map/provinces.bmp (5632x2048) is (px * 360 / 5632 - 180, 80 - py * 360 / 5632),
and every land region is one EU4 province, so each region takes the province under most of its pixels.
What is read:
- history/provinces: owner, controller, capital (-> city name), base tax/production/manpower (development -> population,
  production -> IPUs), trade goods (iron, copper, gold -> Metals; coal -> Coal), cores (-> historic countries), native size.
- history/countries: capital, government (monarchy, theocracy, tribal -> Authoritarian; republic -> Democratic);
  common/countries: colour; localisation: names; gfx/flags: flags; map/positions.txt: city positions.
Land owned by nobody at the start goes to «Uncolonized», a non-playable nation (MH1 has no ownerless land).
Units, diplomacy, religion and culture are not converted (MH1 has no equivalent for most of them).
"""
import argparse, os, re, sys
from collections import Counter, defaultdict
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from shapely.geometry import Point
import scenario_core as sc
from scenario_core import prop, objs
from hoi4_import import parse, get, getall, _date, _safe, _flag, _fix_event_regions

PACK = 'WorldEU4'
W, H = 5632, 2048
K = 360.0 / W
GOV = {'republic': 'Democratic'}            # monarchy, theocracy, tribal, native -> Authoritarian
RES = {'iron': 'Metals', 'copper': 'Metals', 'gold': 'Metals', 'coal': 'Coal'}
POP_PER_DEV = 15000          # 1444: ~25.000 development points ~ 375 million people
POP_PER_NATIVE = 1000
NOBODY = 'Uncolonized'


def localisation(eu4):
    loc = {}
    d = os.path.join(eu4, 'localisation')
    for f in sorted(os.listdir(d)):
        if f.endswith('_l_english.yml'):
            for m in re.finditer(r'^\s*([A-Za-z0-9_.\-]+):\d*\s*"(.*)"\s*$', open(os.path.join(d, f), encoding='utf-8-sig', errors='replace').read(), re.M):
                loc.setdefault(m.group(1), m.group(2))
    return loc


def _read(path):
    return parse(open(path, encoding='latin-1', errors='replace').read())


def _apply_dated(blk, when, keys, state, cores):
    """Applies the dated blocks of a history file up to 'when' on 'state' (keys listed) and on the core set."""
    for dk, b in sorted(((dk, b) for dk, b in blk if _date(dk) and isinstance(b, list)), key=lambda kv: _date(kv[0])):
        if _date(dk) > when:
            break
        for k in keys:
            v = get(b, k)
            if v is not None:
                state[k] = v
        cores |= set(getall(b, 'add_core'))
        cores -= set(getall(b, 'remove_core'))


def read(eu4, start):
    """Provinces, nations and city positions of EU4 at date 'start'."""
    import numpy as np
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    when = _date(start)
    if not when:
        raise ValueError('fecha no válida: %s (formato año.mes.día, p. ej. 1444.11.11)' % start)
    loc = localisation(eu4)
    img = np.asarray(Image.open(os.path.join(eu4, 'map', 'provinces.bmp')).convert('RGB')).astype(np.int32)
    if img.shape[:2] != (H, W):
        raise ValueError('el mapa de EU4 no mide %dx%d: no encaja con WorldEU4' % (W, H))
    key = (img[..., 0] << 16) | (img[..., 1] << 8) | img[..., 2]
    col = {}
    for line in open(os.path.join(eu4, 'map', 'definition.csv'), encoding='latin-1'):
        x = line.strip().split(';')
        if len(x) > 3 and x[0].isdigit():
            col[(int(x[1]) << 16) | (int(x[2]) << 8) | int(x[3])] = int(x[0])
    u, inv = np.unique(key, return_inverse=True)
    ids = np.array([col.get(int(v), 0) for v in u], np.int32)[inv].reshape(key.shape)
    del img, key
    # city positions: first x y of each province's position block, y counted from the bottom of the map
    pos = {}
    for k, blk in _read(os.path.join(eu4, 'map', 'positions.txt')):
        p = get(blk, 'position') if isinstance(blk, list) and k.isdigit() else None
        if p and len(p) >= 2:
            pos[int(k)] = (float(p[0][1]) * K - 180, 80 - (H - float(p[1][1])) * K)
    provs = {}
    d = os.path.join(eu4, 'history', 'provinces')
    keys = ('owner', 'controller', 'capital', 'base_tax', 'base_production', 'base_manpower', 'trade_goods', 'native_size')
    for f in os.listdir(d):
        m = re.match(r'(\d+)', f)
        if not m or not f.endswith('.txt'):
            continue
        blk = _read(os.path.join(d, f))
        st = {k: get(blk, k) for k in keys}
        cores = set(getall(blk, 'add_core'))
        _apply_dated(blk, when, keys, st, cores)
        num = lambda k: float(st[k]) if re.fullmatch(r'\d+(\.\d+)?', str(st.get(k) or '')) else 0.0
        provs[int(m.group(1))] = {'owner': st['owner'], 'ctl': st['controller'] or st['owner'], 'city': st['capital'],
                                  'dev': num('base_tax') + num('base_production') + num('base_manpower'), 'prod': num('base_production'),
                                  'goods': st['trade_goods'], 'natives': num('native_size'), 'cores': cores}
    tags = {}
    for f in os.listdir(os.path.join(eu4, 'common', 'country_tags')):
        if f.endswith('.txt'):
            for k, v in _read(os.path.join(eu4, 'common', 'country_tags', f)):
                if re.fullmatch(r'[A-Z0-9]{3}', k) and isinstance(v, str):
                    tags[k] = v
    hist = {f[:3]: os.path.join(eu4, 'history', 'countries', f) for f in os.listdir(os.path.join(eu4, 'history', 'countries')) if f.endswith('.txt')}
    nations = {}
    used = {p['owner'] for p in provs.values() if p['owner']} | {p['ctl'] for p in provs.values() if p['ctl']} | \
        {t for p in provs.values() for t in p['cores']}
    for tag in used:
        st = {'capital': None, 'government': None}
        rivals, friends, reforms = [], [], []
        if tag in hist:
            h = _read(hist[tag])
            st = {'capital': get(h, 'capital'), 'government': get(h, 'government')}
            _apply_dated(h, when, ('capital', 'government'), st, set())
            rivals, friends, reforms = getall(h, 'historical_rival'), getall(h, 'historical_friend'), getall(h, 'add_government_reform')
        color = None
        if tags.get(tag) and os.path.isfile(os.path.join(eu4, 'common', tags[tag])):
            c = get(_read(os.path.join(eu4, 'common', tags[tag])), 'color')
            nums = [float(x) for _, x in (c if isinstance(c, list) else []) if re.fullmatch(r'\d+(\.\d+)?', x)]
            if len(nums) >= 3:
                color = '#%02x%02x%02x' % tuple(int(max(0, min(255, v))) for v in nums[:3])
        flag = os.path.join(eu4, 'gfx', 'flags', tag + '.tga')
        nations[tag] = {'tag': tag, 'name': loc.get(tag) or tag, 'gov': GOV.get(st['government'], 'Authoritarian'), 'color': color,
                        'capital': int(st['capital']) if str(st['capital'] or '').isdigit() else None,
                        'flag': flag if os.path.isfile(flag) else None, 'rivals': rivals, 'friends': friends, 'reforms': reforms}
    return {'provs': provs, 'nations': nations, 'ids': ids, 'pos': pos, 'date': when,
            'diplomacy': diplomacy(eu4, when), 'wars': wars(eu4, when)}


def diplomacy(eu4, when):
    """[(kind, first, second, subject_type)] of the relations active at 'when' (history/diplomacy: alliance, vassal, union...)."""
    out = []
    d = os.path.join(eu4, 'history', 'diplomacy')
    for f in sorted(os.listdir(d)):
        if f.endswith('.txt'):
            for k, b in _read(os.path.join(d, f)):
                if isinstance(b, list) and get(b, 'first') and get(b, 'second'):
                    a, z = _date(get(b, 'start_date')), _date(get(b, 'end_date'))
                    if a and a <= when and (not z or when < z):
                        out.append((k, get(b, 'first'), get(b, 'second'), get(b, 'subject_type')))
    return out


def wars(eu4, when):
    """[(name, [attackers], [defenders])] of the wars going on at 'when' (history/wars)."""
    out = []
    d = os.path.join(eu4, 'history', 'wars')
    for f in sorted(os.listdir(d)):
        if not f.endswith('.txt'):
            continue
        blk = _read(os.path.join(d, f))
        att, dfn = [], []
        for dk, b in sorted(((dk, b) for dk, b in blk if _date(dk) and isinstance(b, list)), key=lambda kv: _date(kv[0])):
            if _date(dk) > when:
                break
            att += [t for t in getall(b, 'add_attacker') if t not in att]
            dfn += [t for t in getall(b, 'add_defender') if t not in dfn]
            att = [t for t in att if t not in getall(b, 'rem_attacker')]
            dfn = [t for t in dfn if t not in getall(b, 'rem_defender')]
        if att and dfn:
            out.append(((get(blk, 'name') or f[:-4]).strip('"'), att, dfn))
    return out


def _region_province(pm, land, ids):
    """{region: EU4 province under most of its pixels}."""
    import numpy as np
    from PIL import Image, ImageDraw
    canvas = Image.new('I', (W, H), 0)
    d = ImageDraw.Draw(canvas)
    for i, n in enumerate(land, 1):
        g = pm.geom(n)
        for poly in (getattr(g, 'geoms', [g]) if g is not None else []):
            if poly.geom_type == 'Polygon':
                d.polygon([((x + 180) / K, (80 - y) / K) for x, y in poly.exterior.coords], fill=i)
    R = np.asarray(canvas, np.int32)
    m = R > 0
    best = {}
    for (r, p), c in Counter(zip(R[m].tolist(), ids[m].tolist())).items():
        if c > best.get(r, (0, 0))[1]:
            best[r] = (p, c)
    return {land[r - 1]: p for r, (p, c) in best.items()}


def convert(eu4, start, name, display=None, progress=None):
    """Creates scenario 'name' on WorldEU4 from EU4's history at 'start' and saves it. On an error the half-made folder is removed."""
    import shutil
    import editor_core
    import scenario_new
    import scenario_layers as L
    if not os.path.exists(os.path.join(editor_core.MAPS, PACK, 'xml', 'regions.bin')):
        raise ValueError('instala primero el regionpack WorldEU4: el importador de EU4 lo necesita (está dibujado con el mapa de EU4)')
    pm = L.pack_map(PACK)
    tick = progress or (lambda pct, msg: print('%3d%% %s' % (pct, msg), flush=True))
    tick(2, 'Leyendo Europa Universalis IV')
    data = read(eu4, start)
    y, mo, d = data['date']
    name = scenario_new.create_scenario(name, PACK, None, display or name,
                                        'Importado de Europa Universalis IV (%d-%02d-%02d)' % (y, mo, d), y, mo, d)
    try:
        notes, warns = ['escenario %s creado (%02d/%02d/%d, regionpack %s)' % (name, d, mo, y, PACK)], []
        s = sc.Scenario(name)
        _build(s, data, pm, notes, warns, tick)
        _fix_event_regions(s, pm, notes, PACK)
        tick(97, 'Guardando')
        s.s.save(scenario=s)
    except Exception:
        shutil.rmtree(os.path.join(sc.SCEN_ROOT, name), ignore_errors=True)
        raise
    return {'name': name, 'notes': notes, 'warnings': warns}


def _build(s, data, pm, notes, warns, tick):
    import scenario_new
    import scenario_layers as L
    P, N = data['provs'], data['nations']
    skip = {'BasicRegionLists', 'Historic'}
    land = [n for n, sea in pm.sea.items() if not sea and n not in skip]
    seas = [n for n, sea in pm.sea.items() if sea and n not in skip]
    tick(8, 'Situando las provincias de EU4 en las regiones')
    rp = _region_province(pm, land, data['ids'])
    owner = {r: (P[p]['owner'], P[p]['ctl']) for r, p in rp.items() if p in P and P[p]['owner']}
    for r in land:
        owner.setdefault(r, (NOBODY, NOBODY))
    present = sorted(({o for o, _ in owner.values()} | {c for _, c in owner.values()}) - {NOBODY}, key=lambda t: N.get(t, {}).get('name', t))
    nat, used = {NOBODY: NOBODY}, {NOBODY.lower()}
    for t in present:
        n = _safe(N.get(t, {}).get('name')) or t
        while n.lower() in used:
            n += ' (%s)' % t
        used.add(n.lower())
        nat[t] = n

    tick(15, 'Creando las naciones')
    for t in present:
        v = N.get(t, {})
        scenario_new.create_nation(s, {'name': nat[t], 'color': v.get('color'), 'gov': v.get('gov', 'Authoritarian'), 'playable': True},
                                   need_capital=False)
    nobody = any(o == NOBODY for o, _ in owner.values())
    if nobody:
        scenario_new.create_nation(s, {'name': NOBODY, 'color': '#9a9a8a', 'gov': 'Authoritarian', 'playable': False}, need_capital=False)
    notes.append('%d naciones%s' % (len(present), ' (+ %s, no jugable, con la tierra sin dueño)' % NOBODY if nobody else ''))

    tick(30, 'Creando las regiones')
    total, regpop = 0, {}
    for r in land:
        p = P.get(rp.get(r), {})
        o, ctl = owner[r]
        pop = int(p.get('dev', 0) * POP_PER_DEV) if o != NOBODY else int(p.get('natives', 0) * POP_PER_NATIVE)
        pop = max(pop, 1000)            # 0-2 inhabitants: the game takes it as empty
        sc.add_new_region(s, r, owner=nat[o], terrain='Plains', population=pop)
        if ctl != o and ctl in nat:
            reg = next(x for x in s.countries()[nat[o]] if x.tag == 'object' and x.get('type') == 'Region' and prop(x, 'strName') == r)
            s.update(s.s.eid(reg), {'strController': nat[ctl]})
        regpop[r] = pop
        total += pop
    for n in seas:
        L.add_sea_region(s, n)
    notes.append('%d regiones de tierra y %d de mar; %s habitantes' % (len(land), len(seas), format(total, ',').replace(',', '.')))

    tick(50, 'Creando las ciudades')
    names, made, city_in = set(), 0, {}
    for r in land:
        p = P.get(rp.get(r))
        if not p or owner[r][0] == NOBODY or not p.get('city'):
            continue
        nm = _safe(p['city'])
        if nm.lower() in names:
            nm = _safe('%s (%s)' % (nm, r))
        if not nm or nm.lower() in names:
            continue
        g = pm.geom(r)
        x, y = data['pos'].get(rp[r], (None, None))
        if x is None or not g.contains(Point(x, y)):
            q = g.representative_point()
            x, y = q.x, q.y
        port = next((z for z in pm.nb.get(r, []) if pm.sea.get(z)), None)
        try:
            L.create_city(s, nm, x, y, max(1, int(round(p['prod']))), max(1000, regpop[r] // 5), nm, port, region=r)
            names.add(nm.lower())
            city_in[r] = nm
            made += 1
        except ValueError as e:
            warns.append('AVISO ciudad %s: %s' % (nm, e))
    notes.append('%d ciudades (la capital de cada provincia de EU4)' % made)

    tick(65, 'Capitales y países históricos')
    reg_of = {p: r for r, p in rp.items()}
    for t in [*present, NOBODY]:
        regs = [r for r in land if owner[r][0] == t]
        if not regs:
            continue
        home = reg_of.get(N.get(t, {}).get('capital'))
        cap = city_in.get(home) if home and owner[home][0] == t else None
        if not cap:
            cap = next((city_in[r] for r in sorted(regs, key=lambda r: -regpop[r]) if r in city_in), None)
        if not cap:         # no city of its own (Uncolonized, natives without a capital name): one in its biggest region
            r = max(regs, key=lambda r: pm.geom(r).area)
            q = pm.geom(r).representative_point()
            cap = _safe(r)
            while cap.lower() in names:
                cap += ' City'
            try:
                L.create_city(s, cap, q.x, q.y, 1, max(1000, regpop[r] // 5), cap, None, region=r)
                names.add(cap.lower())
            except ValueError as e:
                warns.append('AVISO capital de %s: %s' % (nat[t], e))
                continue
        scenario_new.set_capital(s, nat[t], cap)
    cores = defaultdict(list)
    for r, p in rp.items():
        for t in P.get(p, {}).get('cores', ()):
            if t in nat:
                cores[t].append(r)
    for t, regs in cores.items():
        scenario_new.add_historic(s, nat[t], regs)
    notes.append('países históricos (núcleos de EU4) para %d naciones' % len(cores))

    tick(75, 'Creando los recursos')
    prods = 0
    for r in land:
        p = P.get(rp.get(r))
        kind = RES.get((p or {}).get('goods'))
        if not kind or owner[r][0] == NOBODY:
            continue
        x, y = L.random_point_in(pm.geom(r), seed=r + kind)
        try:
            L.create_producer(s, '%s %s' % (r, kind), kind, x, y, max(1, int(round(p['prod']))))
            prods += 1
        except ValueError as e:
            warns.append('AVISO recurso %s de %s: %s' % (kind, r, e))
    notes.append('%d recursos (hierro, cobre y oro como metales; carbón)' % prods)

    tick(88, 'Banderas')
    flags = 0
    for t in present:
        f = N.get(t, {}).get('flag')
        if f:
            try:
                flags += _flag_decal(s, nat[t], f)
            except Exception as e:      # an unreadable image must not stop the import
                warns.append('AVISO bandera de %s: %s' % (nat[t], e))
    notes.append('banderas y escarapelas de EU4 para %d de %d naciones' % (flags, len(present)))
    tick(92, 'Época, ejércitos, diplomacia y naciones jugables')
    extras(s, data, pm, owner, nat, rp, notes, warns)
    notes.append('no se importan religión ni cultura de EU4')
    warns += ['AVISO naciones: %s' % x for x in scenario_new.check_nations(s)]


def _flag_decal(s, name, path):
    """Flag files plus the roundel (decal) made from the flag in a shield shape."""
    from PIL import Image
    import image_tools as T
    out = os.path.join(T.countries_dir(s.name), T.safe_name(name))
    img = Image.open(path).convert('RGBA')
    files = dict(T.flag_set(img, only='flag'))
    files.update(T.decal_set(img, crop='escudo'))
    T.write_files({os.path.join(out, k): T.encode(im, k, T.FLAG_FMT.get(k, T.DEFAULT_FMT)) for k, im in files.items()}, 'bandera-' + T.safe_name(name))
    return 1


# 1444: no tanks, aircraft, carriers, submarines, missiles, nukes, motor vehicles or oil (their research is removed)
ERA_DROP_PROGRAMS = {'ARMORED', 'FIGHTER', 'BOMBER', 'CARRIER', 'SUBMARINE', 'NUKE', 'ROCKETRY', 'JET', 'OIL'}
ERA_DROP_PROJECTS = {'MotorizedInfantry', 'MechanizedInfantry', 'SelfPropelledArtillery', 'RocketArtillery', 'VehicleRadios',
                     'AdvancedRadar', 'CombinedArms'}
ERA_START = ('FieldArtillery',)          # besides those completed by default: militia, infantry, cavalry, corvettes
N_PLAYABLE = 30          # featured nations besides the famous ones
PROTAGONISTS = ('FRA', 'ENG', 'CAS', 'HAB', 'TUR', 'MOS', 'POL', 'MNG')     # playable, like the 8 of the game's own scenarios
FAMOUS = {'FRA', 'ENG', 'CAS', 'POR', 'ARA', 'HAB', 'BOH', 'HUN', 'POL', 'LIT', 'MOS', 'NOV', 'TUR', 'BYZ', 'VEN', 'MLO', 'NAP', 'PAP',
          'BUR', 'BRA', 'DAN', 'SWE', 'SCO', 'TEU', 'MAM', 'TIM', 'QAR', 'MNG', 'JAP', 'KOR', 'VIJ', 'BAH', 'DLH', 'ETH', 'MAL', 'SON',
          'AZT', 'INC', 'GRA', 'CRI', 'GOL', 'KAZ', 'NOG', 'OIR', 'KHA', 'AYU', 'DAI', 'MOR', 'TUN'}
REL = {'alliance': 900, 'union': 950, 'vassal': 900, 'dependency': 850, 'royal_marriage': 750, 'guarantee': 750, 'friend': 800,
       'rival': 150, 'war': 50}
TRADE = {'alliance', 'union', 'vassal', 'dependency', 'royal_marriage', 'friend'}      # pairs that trade at the start


def _era(s, notes):
    """Removes the research projects of other eras (and those that need them), starts every nation with ERA_START, no oil."""
    import xml.etree.ElementTree as ET
    st = s.s
    projs = [o for t in ('ResearchProjFactoryOutput', 'ResearchProjNoOp', 'ResearchProjUpgradeUnits', 'ResearchProjUpgradeDataTemplateRef')
             for o in s.all(t)]
    drop = {prop(o, 'strName') for o in projs if (prop(o, 'strProgramName') or '').replace('RESEARCH_PROGRAM_', '') in ERA_DROP_PROGRAMS}
    drop |= ERA_DROP_PROJECTS
    while True:         # a project that needs a removed one can never be researched: removed too
        more = {prop(o, 'strName') for o in projs if prop(o, 'strName') not in drop and
                any(q.get('type') == 'ResearchProjectPreReq' and prop(q, 'strProjectName') in drop for q in objs(o))}
        if not more:
            break
        drop |= more
    for o in projs:
        if prop(o, 'strName') in drop:
            st.remove(o)
    for r in s.all('ResearchProjectInitRef'):
        if prop(r, 'strProjectName') in drop:
            st.remove(r)
    for pd in s.all('MEPlayerData'):
        have = {prop(r, 'strProjectName') for r in objs(pd) if r.get('type') == 'ResearchProjectInitRef'}
        for name in ERA_START:
            if name not in have:
                e = ET.Element('object', {'type': 'ResearchProjectInitRef', 'name': 'objInitResearchRefs'})
                ET.SubElement(e, 'property', {'name': 'strProjectName', 'value': name})
                ET.SubElement(e, 'property', {'name': 'eResearchState', 'value': 'RESEARCH_COMPLETED'})
                st.attach(e, pd)
    oil = 0
    for r in s.all('Resource'):
        if prop(r, 'strName') == 'Oil' and prop(r, 'nAmount') not in (None, '0'):
            st.set_prop(r, 'nAmount', '0')
            oil += 1
    notes.append('época: %d investigaciones quitadas (tanques, aviones, portaaviones, submarinos, misiles, motor, combustible '
                 'sintético); sin petróleo (%d reservas a 0); todas las naciones empiezan con milicia, infantería, caballería, '
                 'artillería de campaña y corbetas' % (len(drop), oil))


def extras(s, data, pm, owner, nat, rp, notes, warns):
    """Era research, starting armies, EU4 diplomacy (alliances, subjects, wars, trade, relations), AI character, playables.
    No war triggers: the wars of the start date are created directly."""
    import scenario_layers as L
    P, N = data['provs'], data['nations']
    tags = [t for t in nat if t != NOBODY]
    dev = Counter()
    for r, p in rp.items():
        if owner.get(r, (NOBODY,))[0] != NOBODY and p in P:
            dev[owner[r][0]] += P[p]['dev']
    _era(s, notes)

    # armies: EU4 has no army history; size from development, in the capital
    caps = {prop(c, 'strName'): prop(c, 'strCapital') for c in s.countries().values()}
    city_region = {prop(ci, 'strName'): prop(r, 'strName') for r in s.regions(sea=False) for ci in objs(r) if ci.get('type') == 'City'}
    armies = 0
    for t in tags:
        reg = city_region.get(caps.get(nat[t]))
        if not reg:
            continue
        d = dev[t]
        units = [{'type': 'PreWarInfantry', 'n': max(1, round(d / 25))}, {'type': 'Cavalry', 'n': round(d / 60)},
                 {'type': 'FieldArtillery', 'n': round(d / 120)}]
        try:
            L.create_army(s, nat[t], 'Army of %s' % nat[t], reg, units)
            armies += 1
        except ValueError as e:
            warns.append('AVISO ejército de %s: %s' % (nat[t], e))
    notes.append('%d ejércitos iniciales (infantería, caballería y artillería según el desarrollo de EU4)' % armies)
    import tech_units        # units of research completed by default still need it in the player's list for the validator
    tech_units.apply(s, tech_units.plan(s, [nat[t] for t in tags]))

    # alliances: EU4 alliances, unions, vassals and non-tributary dependencies joined in blocs led by the biggest member
    rel = {}

    def setrel(a, b, kind):
        if a in nat and b in nat and a != b and NOBODY not in (a, b):
            k = tuple(sorted((a, b)))
            if k not in rel or kind == 'war' or (rel[k] != 'war' and abs(REL[kind] - 500) > abs(REL[rel[k]] - 500)):
                rel[k] = kind
    parent = {}

    def find(x):
        while parent.get(x, x) != x:
            x = parent[x]
        return x
    subjects = set()
    for kind, a, b, sub in data['diplomacy']:
        if a not in nat or b not in nat:
            continue
        if kind in ('alliance', 'union', 'vassal') or (kind == 'dependency' and sub != 'tributary_state'):
            if find(a) != find(b):
                parent[find(a)] = find(b)
            if kind != 'alliance':
                subjects.add(b)
        setrel(a, b, kind if kind in REL else 'friend')
    blocs = {}
    for t in set(parent) | set(parent.values()):
        blocs.setdefault(find(t), set()).add(t)
    made = 0
    for mem in blocs.values():
        if len(mem) < 2:
            continue
        mem = sorted(mem, key=lambda t: -dev[t])
        try:
            L.alliance_add(s, [nat[t] for t in mem], None, '%s Alliance' % nat[mem[0]])
            made += 1
        except ValueError as e:
            warns.append('AVISO alianza de %s: %s' % (nat[mem[0]], e))
    notes.append('%d alianzas (alianzas, uniones personales y vasallos de EU4)' % made)
    nw = 0
    for wname, att, dfn in data['wars']:
        att, dfn = [t for t in att if t in nat], [t for t in dfn if t in nat]
        if att and dfn:
            for a in att:
                for d in dfn:
                    setrel(a, d, 'war')
            try:
                warns += ['AVISO guerra %s: %s' % (wname, n) for n in L.create_wars(s, nat[att[0]], [nat[d] for d in dfn], wname)
                          if 'ya están' in n or 'misma alianza' in n]
                nw += 1
            except ValueError as e:
                warns.append('AVISO guerra %s: %s' % (wname, e))
    notes.append('%d guerras en curso en %d (sin war triggers: no hacen falta)' % (nw, data['date'][0]))
    for t in tags:
        for r in N.get(t, {}).get('rivals', []):
            setrel(t, r, 'rival')
        for f in N.get(t, {}).get('friends', []):
            setrel(t, f, 'friend')
    L.fix_diplomacy(s, [{'a': nat[a], 'b': nat[b], 'value': REL[k]} for (a, b), k in sorted(rel.items())])
    notes.append('%d relaciones iniciales (aliados, matrimonios, garantías, amigos y rivales históricos, guerras)' % len(rel))
    flows = 0
    for (a, b), k in sorted(rel.items()):
        if k in TRADE:
            flows += len(L.create_flows(s, nat[a], [nat[b]])) + len(L.create_flows(s, nat[b], [nat[a]]))
    notes.append('%d flujos de comercio (entre aliados, súbditos, matrimonios y amigos)' % flows)

    # AI character: hordes and big independent powers are expansionist; subjects keep the status quo
    big = {t for t in tags if t not in subjects and dev[t] >= 100}
    horde = {t for t in tags if any('horde' in r for r in N.get(t, {}).get('reforms', []))}
    exp = (big | horde) - subjects
    by_name = {nat[t]: t for t in tags}
    for pd in s.all('MEPlayerData'):
        t = by_name.get(prop(pd, 'strOwner'))
        if t is None:
            continue
        if t in exp:
            kind, aggr, pos = 'Expansionist', 8 if t in big else 6, 'EXPANSIONIST'
        elif t in subjects:
            kind, aggr, pos = 'StatusQuo', 1, 'STATUSQUO'
        else:
            kind, aggr, pos = 'Neutral', 4 if N.get(t, {}).get('rivals') else 2, 'NEUTRAL'
        for k, v in (('strDipRelProcListName', kind), ('strAITreatyEvalListName', kind + ('_Interventionist' if t in exp else '_Isolationist')),
                     ('eInternationalPosition', 'PLAYER_INTERNATIONAL_POSITION__' + pos), ('nAggressiveNature', str(aggr))):
            s.s.set_prop(pd, k, v)
    notes.append('expansionistas (%d): %s' % (len(exp), ', '.join(sorted(nat[t] for t in exp))))

    notes += set_roles(s, nat, dev, subjects)


def set_roles(s, nat, dev, subjects):
    """As the game's scenarios: a few playable protagonists, ~30 featured nations (the biggest independents plus the famous
    ones), the rest non-featured."""
    import scenario_layers as L
    tags = [t for t in nat if t != NOBODY]
    play = [nat[t] for t in PROTAGONISTS if t in nat]
    top = sorted((t for t in tags if t not in subjects), key=lambda t: -dev[t])[:N_PLAYABLE]
    feat = {nat[t] for t in top} | {nat[t] for t in FAMOUS if t in nat and t not in subjects}
    notes = L.set_playable(s, play)
    for name, c in s.countries().items():
        typ = 'COUNTRYTYPE_PLAYABLE' if name in play else 'COUNTRYTYPE_FEATURED' if name in feat else 'COUNTRYTYPE_NON_FEATURED'
        if prop(c, 'eCountryType') != typ:
            s.s.set_prop(c, 'eCountryType', typ)
    return notes + ['protagonistas jugables: ' + ', '.join(play),
                    'destacadas (%d): %s' % (len(feat - set(play)), ', '.join(sorted(feat - set(play))))]


def _context(s, data, pm):
    """owner, nat and rp of an already imported scenario (same rules as _build)."""
    P, N = data['provs'], data['nations']
    land = [n for n, sea in pm.sea.items() if not sea and n not in ('BasicRegionLists', 'Historic')]
    rp = _region_province(pm, land, data['ids'])
    owner = {r: (P[p]['owner'], P[p]['ctl']) for r, p in rp.items() if p in P and P[p]['owner']}
    for r in land:
        owner.setdefault(r, (NOBODY, NOBODY))
    present = sorted(({o for o, _ in owner.values()} | {c for _, c in owner.values()}) - {NOBODY}, key=lambda t: N.get(t, {}).get('name', t))
    nat, used = {NOBODY: NOBODY}, {NOBODY.lower()}
    for t in present:
        n = _safe(N.get(t, {}).get('name')) or t
        while n.lower() in used:
            n += ' (%s)' % t
        used.add(n.lower())
        nat[t] = n
    have = s.countries()
    missing = [n for n in nat.values() if n not in have]
    if missing:
        raise ValueError('el escenario no coincide con la importación de EU4: faltan %s' % missing[:5])
    return owner, nat, rp


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('nombre')
    ap.add_argument('--fecha', default='1444.11.11')
    ap.add_argument('--eu4', default='D:/SteamLibrary/steamapps/common/Europa Universalis IV')
    ap.add_argument('--escenarios', help="scenario folder (default: the game's); use a scratch copy to test")
    ap.add_argument('--extras', action='store_true', help='only add decals, era, armies, diplomacy and playables to an imported scenario')
    a = ap.parse_args()
    if a.escenarios:
        import editor_core
        sc.SCEN_ROOT = a.escenarios
        editor_core.SCEN_DIR = a.escenarios
    if a.extras:
        import scenario_layers as L
        s = sc.Scenario(a.nombre)
        data = read(a.eu4, a.fecha)
        pm = L.pack_map(PACK)
        owner, nat, rp = _context(s, data, pm)
        notes, warns = [], []
        for t, n in nat.items():
            f = data['nations'].get(t, {}).get('flag')
            if f:
                _flag_decal(s, n, f)
        extras(s, data, pm, owner, nat, rp, notes, warns)
        s.s.save(scenario=s)
        r = {'notes': notes, 'warnings': warns}
    else:
        r = convert(a.eu4, a.fecha, a.nombre)
    for n in r['notes']:
        print(n)
    for w in r['warnings'][:40]:
        print(w)
    print('%d avisos' % len(r['warnings']))


if __name__ == '__main__':
    st = {'owner': 'FRA'}
    cores = {'FRA'}
    _apply_dated(parse('1420.1.1 = { controller = ENG add_core = ENG } 1500.1.1 = { owner = SPA }'), (1444, 11, 11), ('owner', 'controller'), st, cores)
    assert st == {'owner': 'FRA', 'controller': 'ENG'} and cores == {'FRA', 'ENG'}, (st, cores)
    w = parse('1440.1.1 = { add_attacker = A add_defender = B } 1450.1.1 = { rem_attacker = A }')
    assert [getall(b, 'add_attacker') for k, b in w] == [['A'], []]
    main()
