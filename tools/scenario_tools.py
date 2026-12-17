"""Scenario-wide tools: mass remove (F10), infrastructure levels (F11), global AI rules (F13 subset) and the ideology bloc.

Shared data the scenario reads from outside its folder (ScenarioDefaults) is never written: on the first edit the whole
file is copied into the scenario and scenario.xml points to the copy (as TMWR does with its own sharedData.xml).
"""
import copy
import os
import re
import xml.etree.ElementTree as ET

import scenario_core as sc
import scenario_events as _E
from scenario_core import objs, prop


# ---------------------------------------------------------------------------------------- shared files
def _is_own(s, path):
    return os.path.normcase(os.path.abspath(path)).startswith(os.path.normcase(os.path.abspath(s.dir)) + os.sep)


def _localize(s, path):
    """Copies an external shared file (ScenarioDefaults…) into the scenario and repoints scenario.xml. Returns notes."""
    if _is_own(s, path):
        return []
    st = s.s
    local = os.path.abspath(os.path.join(s.dir, os.path.basename(path)))
    if local in st.docs or os.path.exists(local):
        raise ValueError('el escenario ya tiene un %s que scenario.xml no carga; quítalo o cámbiale el nombre antes de editar'
                         % os.path.basename(path))
    ref = next((r for r in s.all('SharedDataFileRef') if os.path.normcase(os.path.abspath(os.path.join(
        s.dir, (prop(r, 'fileSharedData') or '').replace('/', os.sep)))) == os.path.normcase(os.path.abspath(path))), None)
    if ref is None:
        raise ValueError('scenario.xml no carga %s' % path)
    tree = ET.ElementTree(copy.deepcopy(st.docs[path].getroot()))
    st.docs[local] = tree
    st._index(tree.getroot(), local)
    st.dirty.add(local)
    st.restructured.add(local)
    st.set_prop(ref, 'fileSharedData', os.path.basename(path))
    s.paths = [local if p == path else p for p in s.paths]
    if path in getattr(s, 'external', []):
        s.external.remove(path)
    s._opts = None
    notes = ['%s copiado al escenario (el original compartido no se toca); scenario.xml ahora carga la copia' % os.path.basename(path)]
    size = os.path.getsize(path) if os.path.exists(path) else 0
    if size > 500000:       # ScenarioDefaults/sharedData.xml is 1.17 MB: units, AI tasks, events… all frozen in the copy
        notes.append('AVISO: %s pesa %.2f MB y se copia entero: el escenario deja de seguir las actualizaciones de ese '
                     'archivo del juego' % (os.path.basename(path), size / 1e6))
    return notes


def _defaults_file(name):
    for d in (os.path.join(os.path.dirname(sc.SCEN_ROOT), 'ScenarioDefaults'),
              os.path.join(sc.GAME, 'Modern Europe', 'system', 'ScenarioDefaults')):
        if os.path.exists(os.path.join(d, name)):
            return os.path.join(d, name)
    return None


_READ = {}


def _read(path):
    """Read-only parse of a file outside the store (cached by mtime)."""
    k = (path, os.path.getmtime(path))
    if k not in _READ:
        _READ[k] = sc.parse(path).getroot()
    return _READ[k]


# ---------------------------------------------------------------------------------------- F10 mass remove
REMOVABLE = {'War', 'Flow', 'Treaty', 'TreatyAgreement', 'Alliance', 'DipRelInitialValue'}


def rows_remove(s, ids):
    """Removes the rows of the generic lists (wars, flows, military access, alliances, diplomacy). A war that named a
    removed alliance keeps going between the two countries (its alliance field is emptied). Returns notes plus the
    lint_wars findings afterwards."""
    st = s.s
    els = []
    if not isinstance(ids, list):
        raise ValueError('«Borrar» en masa necesita una lista de objetos')
    for i in dict.fromkeys(ids):                          # a repeated id would fail halfway through
        if not str(i).strip().isdigit():
            raise ValueError('«Borrar» en masa necesita una lista de objetos')
        el = st.get(i)
        if el.get('type') not in REMOVABLE:
            raise ValueError('«Borrar» en masa no admite objetos %s' % el.get('type'))
        if st.doc_of.get(el) not in s.paths:          # the store is shared by every open scenario
            raise ValueError('el objeto %s no es de este escenario: vuelve a cargar la lista' % i)
        els.append(el)
    # an initial relation is kept the same both ways (Scenario.update copies A→B to B→A): take the mirror too
    notes = []
    if any(e.get('type') == 'DipRelInitialValue' for e in els):
        dips = {(s.owner_of_player(d), prop(d, 'strTargetCountry')): d for d in s.all('DipRelInitialValue')}
        for e in [e for e in els if e.get('type') == 'DipRelInitialValue']:
            a, b = s.owner_of_player(e), prop(e, 'strTargetCountry')
            m = dips.get((b, a))
            if m is not None and m not in els:
                els.append(m)
                notes.append('también se quita %s → %s: la relación inicial es la misma en los dos sentidos' % (b, a))
    chosen = set(els)

    def inside_chosen(el):
        p = st.parent.get(el)
        while p is not None:
            if p in chosen:
                return True
            p = st.parent.get(p)
        return False
    gone = {prop(a, 'strINITAllianceName') for a in els if a.get('type') == 'Alliance'} - {None, ''}
    for w in s.all('War'):
        if w in chosen:
            continue
        for k in ('strINITOffenseAllianceName', 'strINITDefenseAllianceName'):
            if prop(w, k) in gone:
                notes.append('guerra %s: ya no nombra la alianza %s' % (prop(w, 'strDisplayName'), prop(w, k)))
                st.set_prop(w, k, '')
    n = 0
    for el in els:
        if not inside_chosen(el):
            st.remove(el)
            n += 1
    s._opts = None
    notes.insert(0, '%d objetos quitados' % n)
    import event_lint
    lvl = {'error': 'error', 'warning': 'aviso'}
    notes += ['%s: %s: %s' % (lvl.get(x[0], x[0]), x[1], x[2]) for x in event_lint.lint_wars(s)]
    return notes


# ---------------------------------------------------------------------------------------- F11 levels
LEVEL_KINDS = {'Transportation': 'nTransInfrastructure', 'Fortification': 'nFortification', 'Agriculture': 'nAgriculture'}
KIND_ES = {'Transportation': 'Transporte', 'Fortification': 'Fortificación', 'Agriculture': 'Agricultura'}    # as the dialog names them


def _kind(kind):
    k = re.sub(r'Level$', '', str(kind or '').strip(), flags=re.I).capitalize()
    if k not in LEVEL_KINDS:
        raise ValueError('tipo de nivel desconocido: %s (Transportation, Fortification o Agriculture)' % kind)
    return k


def _sid(kind, n):
    return 'SID.Game.%sLevel.Name.Level%d' % (kind, n)


def _level_rows(els, strings, kind):
    return [{'level': prop(e, 'nLevel'), 'name': strings.get(prop(e, 'sidName') or _sid(kind, k)) or '',
             'values': {p.get('name'): p.get('value') for p in e if p.tag == 'property' and p.get('name') not in ('nLevel', 'sidName')}}
            for k, e in enumerate(els)]


_PRESETS = {}


def _presets():
    """ScenarioDefaults plus every installed scenario whose own sharedData.xml has more than 5 transport levels."""
    if sc.SCEN_ROOT not in _PRESETS:
        out = [{'src': 'ScenarioDefaults', 'label': 'ScenarioDefaults (5 niveles)'}]
        for name in sorted(os.listdir(sc.SCEN_ROOT)) if os.path.isdir(sc.SCEN_ROOT) else []:
            f = os.path.join(sc.SCEN_ROOT, name, 'sharedData.xml')
            if os.path.isfile(f):
                n = open(f, encoding='utf-8', errors='replace').read().count('type="TransportationLevel"')
                if n > 5:
                    out.append({'src': name, 'label': '%s (%d niveles)' % (name, n)})
        _PRESETS[sc.SCEN_ROOT] = out
    return _PRESETS[sc.SCEN_ROOT]


def levels_get(s, kind):
    """{'kind', 'rows': [{'level','name','values':{prop: value}}], 'fields', 'file', 'shared', 'max_used', 'presets'}."""
    kind = _kind(kind)
    els = s.all(kind + 'Level')
    fields = []
    for e in els:
        fields += [p.get('name') for p in e if p.tag == 'property' and p.get('name') not in ('nLevel', 'sidName') + tuple(fields)]
    used = [int(v) for r in s.regions(sea=False) for v in [prop(r, LEVEL_KINDS[kind])] if v and re.fullmatch(r'-?\d+', v)]
    return {'kind': kind, 'rows': _level_rows(els, s.strings, kind), 'fields': fields,
            'file': os.path.basename(s.s.doc_of[els[0]]) if els else None,
            'shared': bool(els) and not _is_own(s, s.s.doc_of[els[0]]), 'max_used': max(used) if used else None,
            'presets': _presets()}


def levels_save(s, kind, rows):
    """Rewrites the kind's level list: rows [{'name', 'values': {prop: integer}}] in order; nLevel renumbered from 0 and
    the SID.Game.<Kind>Level.Name.LevelN texts written to game/stringTable.xml."""
    kind = _kind(kind)
    if not rows:
        raise ValueError('hace falta al menos un nivel (el 0)')
    clean = []
    for k, r in enumerate(rows):
        vals = {}
        for n, v in ((r or {}).get('values') or {}).items():
            v = str(v if v is not None else '').strip()
            if not re.fullmatch(r'n[A-Z]\w*', n or '') or n == 'nLevel':
                raise ValueError('campo no válido en el nivel %d: %s' % (k, n))
            if v and not re.fullmatch(r'-?\d+', v):
                raise ValueError('nivel %d: %s debe ser un número entero (valor: %s)' % (k, n, v))
            if v:
                vals[n] = v
        clean.append((str((r or {}).get('name') or '').strip(), vals))
    st = s.s
    els = s.all(kind + 'Level')
    if not els:
        raise ValueError('el escenario no carga ningún archivo con niveles de %s' % KIND_ES[kind])
    notes = _localize(s, st.doc_of[els[0]])
    els = [e for e in s.all(kind + 'Level') if _is_own(s, st.doc_of[e])]
    par = st.parent[els[0]]
    at = list(par).index(els[0])
    for e in els:
        st.remove(e)
    for k, (name, vals) in enumerate(clean):
        e = ET.Element('object', {'type': kind + 'Level', 'name': 'obj%sLevels' % kind})
        ET.SubElement(e, 'property', {'name': 'nLevel', 'value': str(k)})
        ET.SubElement(e, 'property', {'name': 'sidName', 'value': _sid(kind, k)})
        for n, v in vals.items():
            ET.SubElement(e, 'property', {'name': n, 'value': v})
        st.attach(e, par, index=at + k)
    import scenario_layers
    for k, (name, _) in enumerate(clean):
        sid = _sid(kind, k)
        if name and s.strings.get(sid) != name or not name and not s.strings.get(sid):
            scenario_layers.set_string(s, sid, name or 'Level %d' % k)
    notes.append('%s: 1 nivel (0)' % KIND_ES[kind] if len(clean) == 1 else '%s: %d niveles (0-%d)' % (KIND_ES[kind], len(clean), len(clean) - 1))
    over = [prop(r, 'strName') for r in s.regions(sea=False) if re.fullmatch(r'\d+', prop(r, LEVEL_KINDS[kind]) or '')
            and int(prop(r, LEVEL_KINDS[kind])) >= len(clean)]
    if over:
        tail = (LEVEL_KINDS[kind], len(clean), ', '.join(over[:10]))
        notes.append('AVISO: 1 región tiene %s ≥ %d (no existe ese nivel): %s' % tail if len(over) == 1 else
                     'AVISO: %d regiones tienen %s ≥ %d (no existe ese nivel): %s' % ((len(over),) + tail))
    return notes


def levels_preset(s, src):
    """Copies the three level lists (and their names) from ScenarioDefaults or from an installed scenario."""
    if src == 'ScenarioDefaults':
        f = _defaults_file('sharedData.xml')
        files, strings = [f] if f else [], sc.load_strings(os.path.dirname(f or ''))
    else:
        if src not in (os.listdir(sc.SCEN_ROOT) if os.path.isdir(sc.SCEN_ROOT) else []):
            raise ValueError('no existe el escenario %s' % src)
        import scenario_layers
        d = os.path.join(sc.SCEN_ROOT, src)
        files, strings = [p for _, p in scenario_layers.shared_refs(d) if os.path.exists(p)], sc.load_strings(d)
    notes = []
    for kind in LEVEL_KINDS:
        els = next(([e for e in _read(f).iter('object') if e.get('type') == kind + 'Level'] for f in files
                    if any(e.get('type') == kind + 'Level' for e in _read(f).iter('object'))), [])
        if els:
            notes += levels_save(s, kind, [{'name': r['name'], 'values': r['values']} for r in _level_rows(els, strings, kind)])
    if not notes:
        raise ValueError('%s no tiene niveles de infraestructura' % src)
    return notes


# ---------------------------------------------------------------------------------------- F13 global AI rules
STANCE_ES = {'StatusQuo': 'statu quo', 'Expansionist': 'expansionista', 'Neutral': 'neutral', 'Tutorial': 'tutorial'}
AI_FIELDS = [   # (type, field, label); the TE/DRP fields are ArgumentElementInt, nMinScore is a property
    ('TEPeace', 'nLostCapitalScore', 'Paz: puntos para aceptar si perdió la capital'),
    ('TEPeace', 'nLostHomeRegions1', 'Paz: puntos por patria perdida (tramo 1)'),
    ('TEPeace', 'nLostHomeRegions2', 'Paz: puntos por patria perdida (tramo 2)'),
    ('TEPeace', 'nLostHomeRegions3', 'Paz: puntos por patria perdida (tramo 3)'),
    ('TEPeace', 'nLostHomeRegions4', 'Paz: puntos por patria perdida (tramo 4)'),
    ('DRPMakePeace', 'nTargetNationValue', 'Al firmar la paz (%s): cambio de relación con el antiguo enemigo'),
    ('DRPMakePeace', 'nNoMoreWarsValueChange', 'Al firmar la paz (%s): cambio de relación si ya no quedan guerras'),
    ('TEProposeAlliance', 'nMinScore', 'Proponer alianza: puntuación mínima'),
]


def _ai_slots(root_iter):
    """{key: (element holding the value, label)}; key = '<type>.<strName>.<field>'."""
    out = {}
    for o in root_iter:
        for typ, field, label in AI_FIELDS:
            if o.get('type') != typ:
                continue
            name = prop(o, 'strName') or ''
            if field == 'nMinScore':
                el = o
            else:
                el = next((a for a in o.iter('object') if a.get('type') == 'ArgumentElementInt' and prop(a, 'strName') == field), None)
                if el is None:
                    continue
            stance = re.sub(r'MakePeace$', '', name)
            out['%s.%s.%s' % (typ, name, field)] = (el, label % STANCE_ES.get(stance, stance) if '%s' in label else label)
    return out


def _ai_val(el, key):
    return prop(el, 'nMinScore' if key.endswith('.nMinScore') else 'nValue')


# numbers of the calcs (TreatyCalcConditionList / TreatyCalcRiskThreshold) and of two AI tasks of sharedData.xml; only
# values already in the file (no factor or property is added or removed: the engine's default for a missing one is unknown)
ISSUE_PROPS = {'IssueBeAggressive': ('nMaxRegions', 'nCountriesToConsider', 'fDistanceThreshold'),
               'IssueManageResearch': ('bCancelPartialProgress',)}      # nAIPriority (the AI's order) is left alone: untested


def _num_slots(root_iter):
    """{key: (element, property, group, label)}: 'calc.<calc>.<property>', 'calc.<calc>.<k>.<TCC type>.<property>' (k-th
    factor of the calc) and 'issue.<Issue type>.<property>'."""
    out = {}
    for o in root_iter:
        if o.get('name') == 'objTreatyCalcs':
            calc = prop(o, 'strName') or '?'
            for p in o:
                if p.tag == 'property' and re.fullmatch(r'n[A-Z]\w*', p.get('name') or '') and p.get('name') != 'nCacheWeeks':
                    out['calc.%s.%s' % (calc, p.get('name'))] = (o, p.get('name'), 'calc.' + calc, p.get('name'))
            for k, c in enumerate(x for x in o if x.tag == 'object' and x.get('name') == 'objConditions'):
                t = c.get('type') or '?'
                for p in c:
                    if p.tag == 'property' and re.fullmatch(r'n[A-Z]\w*', p.get('name') or ''):
                        out['calc.%s.%d.%s.%s' % (calc, k, t, p.get('name'))] = (c, p.get('name'), 'calc.' + calc,
                                                                                 '%s: %s' % (re.sub('^TCC', '', t), p.get('name')))
        elif o.get('type') in ISSUE_PROPS:
            for p in o:
                if p.tag == 'property' and p.get('name') in ISSUE_PROPS[o.get('type')]:
                    out['issue.%s.%s' % (o.get('type'), p.get('name'))] = (o, p.get('name'), 'issue.' + o.get('type'), p.get('name'))
    return out


def _num_check(key, label, v):
    """The value to write, as text; ValueError if out of range. Task numbers (issue.*) can't be negative."""
    v = str(v if v is not None else '').strip()
    field = key.rsplit('.', 1)[1]
    low = 0 if key.startswith('issue.') else -100000
    if field.startswith('b'):
        if v.lower() not in ('true', 'false'):
            raise ValueError('%s: debe ser true o false (valor: %s)' % (label, v))
        return v.lower()
    if field.startswith('f'):
        try:
            x = float(v)
        except ValueError:
            x = None
        if x is None or not low <= x <= 100000:
            raise ValueError('%s: debe ser un número entre %d y 100000 (valor: %s)' % (label, low, v))
        return repr(x)
    if not re.fullmatch(r'-?\d+', v) or not low <= int(v) <= 100000:
        raise ValueError('%s: debe ser un número entero entre %d y 100000 (valor: %s)' % (label, low, v))
    return str(int(v))


def _num_groups(s, slots, dflt):
    groups = {}
    for k, (el, name, g, label) in slots.items():
        path = s.s.doc_of.get(el)
        grp = groups.setdefault(g, {'name': g.split('.', 1)[1], 'file': os.path.basename(path or ''),
                                    'shared': bool(path) and not _is_own(s, path), 'fields': []})
        d = dflt.get(k)
        grp['fields'].append({'key': k, 'label': label, 'value': prop(el, name), 'default': prop(d[0], d[1]) if d else None,
                              'gov': '.TCCSameGovType.' in k})
    return list(groups.values())


def ai_global_get(s):
    """{'fields': [{'key','label','value','default'}], 'file', 'shared', 'stances': [{'target','position','involvement','at_war','list'}],
    'calcs' / 'issues': [{'name', 'file', 'shared', 'fields': [{'key','label','value','default','gov'}]}]}. 'gov' marks the
    TCCSameGovType points (the «ideologies» page: same government type, true/false)."""
    slots = _ai_slots(o for p in s.paths for o in s.s.docs[p].getroot().iter('object'))
    f = _defaults_file('sharedDataAI.xml')
    dflt = _ai_slots(_read(f).iter('object')) if f else {}
    fields = [{'key': k, 'label': lab, 'value': _ai_val(el, k), 'default': _ai_val(dflt[k][0], k) if k in dflt else None}
              for k, (el, lab) in slots.items()]
    f = _defaults_file('sharedData.xml')
    groups = _num_groups(s, _num_slots(o for p in s.paths for o in s.s.docs[p].getroot().iter('object')),
                         _num_slots(_read(f).iter('object')) if f else {})
    first = next(iter(slots.values()), (None,))[0]
    path = s.s.doc_of.get(first) if first is not None else None
    stances = [{'target': prop(e, 'strTarget'), 'position': (prop(e, 'ePosition') or '').replace('PLAYER_INTERNATIONAL_POSITION__', ''),
                'involvement': (prop(e, 'eInvolvement') or '').replace('PLAYER_INTERNATIONAL_INVOLVEMENT__', ''),
                'at_war': prop(e, 'eCharacterFlag') == 'CHARACTER_ELEMENT_FLAG__AT_WAR', 'list': prop(e, 'strElementName')}
               for e in s.all('AICharElement') if prop(e, 'strElementName')]
    return {'fields': fields, 'file': os.path.basename(path) if path else None, 'shared': bool(path) and not _is_own(s, path),
            'stances': stances, 'calcs': [g for g in groups if g['fields'][0]['key'].startswith('calc.')],
            'issues': [g for g in groups if g['fields'][0]['key'].startswith('issue.')]}


def _all_slots(s):
    """{key: (element, property, label)} of every editable global AI value (rules, calcs, tasks)."""
    objs_ = lambda: (o for p in s.paths for o in s.s.docs[p].getroot().iter('object'))
    out = {k: (el, 'nMinScore' if k.endswith('.nMinScore') else 'nValue', lab) for k, (el, lab) in _ai_slots(objs_()).items()}
    out.update({k: (el, n, '%s · %s' % (g.split('.', 1)[1], lab)) for k, (el, n, g, lab) in _num_slots(objs_()).items()})
    return out


def ai_global_save(s, values):
    """values {key: value} for the keys of ai_global_get (fields, calcs, issues). Special keys: '__bloc' {'members',
    'rivals'} runs bloc_goals; '__chars' [rows] runs ai_characters_save; '__char_bulk' {'gov','values','mode','position'}
    runs ai_char_bulk."""
    values = dict(values or {})
    notes = []
    bloc = values.pop('__bloc', None)
    chars, bulk = values.pop('__chars', None), values.pop('__char_bulk', None)
    for k, v in (('__bloc', bloc), ('__char_bulk', bulk)):
        if v and not isinstance(v, dict):
            raise ValueError('%s: formato no válido' % k)
    # every value is checked before anything changes
    st = s.s
    slots = _all_slots(s) if values else {}
    clean = {}
    for k, v in values.items():
        if k not in slots:
            raise ValueError('regla de IA desconocida: %s' % k)
        if k.startswith(('calc.', 'issue.')):
            clean[k] = _num_check(k, slots[k][2], v)
        elif not re.fullmatch(r'-?\d+', str(v).strip()) or abs(int(str(v).strip())) > 100000:
            raise ValueError('%s: debe ser un número entero entre -100000 y 100000 (valor: %s)' % (slots[k][2], v))
        else:
            clean[k] = str(int(str(v).strip()))
    if bloc:
        _bloc_check(s, bloc.get('members') or [], bloc.get('rivals') or [])
    if chars:
        _chars_check(s, chars)
    if bulk:
        _bulk_check(s, bulk.get('gov'), bulk.get('values') or {}, bulk.get('mode') or 'set', bulk.get('position'))
    if bloc:
        notes += bloc_goals(s, bloc.get('members') or [], bloc.get('rivals') or [])
    if chars:
        notes += ai_characters_save(s, chars)
    if bulk:
        notes += ai_char_bulk(s, bulk.get('gov'), bulk.get('values') or {}, bulk.get('mode') or 'set', bulk.get('position'))
    if not clean:
        return notes
    for path in {st.doc_of[slots[k][0]] for k in clean}:
        notes += _localize(s, path)
    slots = _all_slots(s)
    for k, v in clean.items():
        el, name, label = slots[k]
        st.set_prop(el, name, v)
        notes.append('%s = %s' % (label, v))
    return notes


# ---------------------------------------------------------------------------------------- AI character per country
POSITIONS = ('EXPANSIONIST', 'STATUSQUO', 'NEUTRAL', 'TUTORIAL')
TRAIT_MAX = {'nAggressiveNature': 30}        # the vanilla data range; the other traits go up to 50 in shipped scenarios


def _trait_max(t):
    return TRAIT_MAX.get(t, 50)


def _stance_lists(s):
    """{(target, ePosition): {list names}} from the AICharElement map (as Validate uses it)."""
    out = {}
    for e in s.all('AICharElement'):
        if prop(e, 'strElementName') and prop(e, 'strTarget'):
            out.setdefault((prop(e, 'strTarget'), prop(e, 'ePosition')), set()).add(prop(e, 'strElementName'))
    return out


def _list_warning(s, pd, allowed):
    pos = prop(pd, 'eInternationalPosition')
    bad = []
    for target, key in (('DipRelProcListName', 'strDipRelProcListName'), ('AITreatyEvalListName', 'strAITreatyEvalListName')):
        ok = allowed.get((target, pos))
        if ok and prop(pd, key) not in ok:
            bad.append('%s = %s (esperado: %s)' % (key, prop(pd, key) or '', ', '.join(sorted(ok))))
    return ('AVISO: %s cambia a la postura %s pero sus listas de IA no corresponden: %s; en el juego la postura las cambia '
            'por sí sola al cambiar' % (prop(pd, 'strOwner'), (pos or '').replace('PLAYER_INTERNATIONAL_POSITION__', ''),
                                         '; '.join(bad))) if bad else None


def ai_characters(s):
    """Every country's AI character: {'rows': [{'id','country','gov','position','treaty','relations','values','own'}],
    'traits': [...], 'max': {trait: n}, 'positions', 'govs', 'lists': {'treaty': [...], 'relations': [...]}}.
    own=False: the player file is outside the scenario folder (read only)."""
    import scenario_layers
    cs = s.countries()
    rows = []
    for pd in s.all('MEPlayerData'):
        c = prop(pd, 'strOwner')
        rows.append({'id': s.s.eid(pd), 'country': c, 'gov': prop(cs[c], 'strGovType') if c in cs else None,
                     'position': (prop(pd, 'eInternationalPosition') or '').replace('PLAYER_INTERNATIONAL_POSITION__', ''),
                     'treaty': prop(pd, 'strAITreatyEvalListName'), 'relations': prop(pd, 'strDipRelProcListName'),
                     'values': {t: prop(pd, t) for t in scenario_layers.AI_TRAITS}, 'own': _is_own(s, s.s.doc_of[pd])})
    rows.sort(key=lambda r: r['country'] or '')
    return {'rows': rows, 'traits': list(scenario_layers.AI_TRAITS), 'max': {t: _trait_max(t) for t in scenario_layers.AI_TRAITS},
            'positions': list(POSITIONS), 'govs': sorted({r['gov'] for r in rows if r['gov']}),
            'lists': {'treaty': sorted({prop(e, 'strName') for e in s.all('AIEvalRefList') if prop(e, 'strName')}),
                      'relations': sorted({prop(e, 'strName') for e in s.all('DipRelProcessorRefList') if prop(e, 'strName')})}}


def _char_apply(s, changes):
    """changes [(MEPlayerData, {property: value})], already validated; writes them and warns when a new stance doesn't
    match the AI lists."""
    allowed = _stance_lists(s)
    notes = []
    for pd, vals in changes:
        before = prop(pd, 'eInternationalPosition')
        for k, v in vals.items():
            s.s.set_prop(pd, k, v)
        if prop(pd, 'eInternationalPosition') != before:
            w = _list_warning(s, pd, allowed)
            if w:
                notes.append(w)
    return notes


def _char_values(country, values):
    import scenario_layers
    if not isinstance(values or {}, dict):
        raise ValueError('%s: los valores deben ser {rasgo: número}' % country)
    out = {}
    for t, v in (values or {}).items():
        if t not in scenario_layers.AI_TRAITS:
            raise ValueError('%s: rasgo de IA desconocido: %s' % (country, t))
        v = str(v if v is not None else '').strip()
        if not re.fullmatch(r'-?\d+', v) or not 0 <= int(v) <= _trait_max(t):
            raise ValueError('%s: %s debe ser un número entero entre 0 y %d (valor: %s)' % (country, t, _trait_max(t), v))
        out[t] = str(int(v))
    return out


def _position(country, pos):
    p = str(pos or '').strip().upper().replace('PLAYER_INTERNATIONAL_POSITION__', '')
    if p not in POSITIONS:
        raise ValueError('%s: postura no válida: %s (%s)' % (country, pos, ', '.join(POSITIONS)))
    return 'PLAYER_INTERNATIONAL_POSITION__' + p


def _own_pd(s, country):
    pd = next((p for p in s.all('MEPlayerData') if prop(p, 'strOwner') == country), None)
    if pd is None:
        raise ValueError('%s no tiene datos de jugador (player%s.xml)' % (country, country))
    if not _is_own(s, s.s.doc_of[pd]):
        raise ValueError('los datos de jugador de %s están en un archivo compartido (%s): no se cambian'
                         % (country, os.path.basename(s.s.doc_of[pd])))
    return pd


def _chars_check(s, rows):
    """The validated changes [(MEPlayerData, {property: value})] of ai_characters_save; changes nothing."""
    if not isinstance(rows or [], list) or not all(isinstance(r, dict) for r in rows or []):
        raise ValueError('caracteres de IA: se espera una lista de filas {country, values, …}')
    lists = ai_characters(s)['lists']
    changes = []
    for r in rows or []:
        c = r.get('country')
        pd = _own_pd(s, c)
        vals = _char_values(c, r.get('values'))
        if r.get('position'):
            vals['eInternationalPosition'] = _position(c, r['position'])
        for k, key, known in (('treaty', 'strAITreatyEvalListName', lists['treaty']), ('relations', 'strDipRelProcListName', lists['relations'])):
            if r.get(k):
                if r[k] not in known:
                    raise ValueError('%s: lista de IA desconocida: %s' % (c, r[k]))
                vals[key] = r[k]
        changes.append((pd, vals))
    return changes


def ai_characters_save(s, rows):
    """rows [{'country', 'values': {trait: int}, 'position'?, 'treaty'?, 'relations'?}]: all validated before any change."""
    changes = _chars_check(s, rows)
    notes = _char_apply(s, changes)
    return ['carácter de IA de %s cambiado' % ', '.join(prop(pd, 'strOwner') for pd, _ in changes)] + notes if changes else notes


def ai_char_bulk(s, gov, values, mode='set', position=None):
    """Every country of ideology gov (strGovType): traits set to values (mode 'set') or increased by them (mode 'add',
    clamped to the range in the direction of the change), and optionally the stance."""
    targets, vals, pos = _bulk_check(s, gov, values, mode, position)
    changes, skipped, clamped = [], [], []
    for c in targets:
        pd = next((p for p in s.all('MEPlayerData') if prop(p, 'strOwner') == c), None)
        if pd is None or not _is_own(s, s.s.doc_of[pd]):
            skipped.append(c)
            continue
        new = dict(vals)
        if mode == 'add':
            for t, d in vals.items():
                cur = int(prop(pd, t)) if re.fullmatch(r'-?\d+', prop(pd, t) or '') else 0
                # clamp only in the direction of the change: a value already past the limit is never pulled back
                x = min(cur + d, max(cur, _trait_max(t))) if d >= 0 else max(cur + d, min(cur, 0))
                if x != cur + d:
                    clamped.append(c)
                new[t] = str(x)
        if pos:
            new['eInternationalPosition'] = pos
        changes.append((pd, new))
    notes = ['%s: carácter de IA cambiado en %d país(es)' % (gov, len(changes))]
    if clamped:
        notes.append('AVISO: valores fuera de rango ajustados al límite en %s' % ', '.join(sorted(set(clamped))))
    if skipped:
        notes.append('AVISO: sin datos de jugador propios, no cambian: %s' % ', '.join(skipped))
    return notes + _char_apply(s, changes)


def _bulk_check(s, gov, values, mode, position):
    """(target countries, {trait: value}, stance) of ai_char_bulk, validated; changes nothing."""
    import scenario_layers
    if mode not in ('set', 'add'):
        raise ValueError('modo no válido: %s (set o add)' % mode)
    cs = s.countries()
    targets = [c for c in sorted(cs) if gov and prop(cs[c], 'strGovType') == gov]
    if not targets:
        raise ValueError('ningún país tiene la ideología «%s»' % gov)
    if mode == 'set':
        vals = _char_values(gov, values)
    else:
        if not isinstance(values or {}, dict):
            raise ValueError('%s: los valores deben ser {rasgo: número}' % gov)
        vals = {}
        for t, v in (values or {}).items():
            if t not in scenario_layers.AI_TRAITS or not re.fullmatch(r'-?\d+', str(v).strip()):
                raise ValueError('%s: %s debe ser un número entero (valor: %s)' % (gov, t, v))
            vals[t] = int(str(v).strip())
    pos = _position(gov, position) if position else None
    if not vals and not pos:
        raise ValueError('pon algún valor')
    return targets, vals, pos


# ---------------------------------------------------------------------------------------- wipe events / AI goals
CORE_EVENT = re.compile(r'^(Generic_TreatyProposed|Generic_JoinAllianceWar|Generic_ALERT_PathInvasion|GENERIC_(Democratic|Communist|Fascist)'
                        r'LiberateCountryDecision|GENERIC__CityNuked|GENERIC__Lost_Homeland_Crisis|GENERIC__Restore_Original_Capital|'
                        r'GENERIC_(\w+_)?Research_?(Breakthrough|Setback)|GENERIC_(\w+_)?WorkerMorale|GENERIC_(\w+_)?ProducerExpand|'
                        r'GENERIC_\w+NearDefeat)')     # near-defeat windows: the game's and the editor's (create_near_defeat)


def _ev_label(e):
    return prop(e, 'strTypeLabel') or prop(e, 'strName') or ''


def _event_split(s, keep_mod=True):
    """(kept, removed) event objects. Kept: decision points, the game's mechanics (CORE_EVENT), MOD_* (the editor's) and
    whatever a kept one names (strDecisionType / strTypeToTrigger), plus the triggers that play a kept event."""
    evs = s.all_types(_E.EVENT_TYPES)
    keep = {id(e) for e in evs if e.get('type') == 'DecisionPointDef' or CORE_EVENT.search(_ev_label(e))
            or keep_mod and _ev_label(e).startswith('MOD_')}
    by_label = {}
    for e in evs:
        by_label.setdefault(_ev_label(e), []).append(e)
    changed = True
    while changed:
        changed = False
        for e in evs:
            if id(e) in keep:
                refs = {p.get('value') for p in e.iter('property') if p.get('name') in ('strDecisionType', 'strTypeToTrigger')}
                for x in (x for r in refs for x in by_label.get(r, [])):
                    if id(x) not in keep:
                        keep.add(id(x))
                        changed = True
            elif e.get('type') == 'PlayerDecisionTrigPlayEvent' and any(id(x) in keep for x in by_label.get(prop(e, 'strTypeToTrigger'), [])):
                keep.add(id(e))
                changed = True
    return [e for e in evs if id(e) in keep], [e for e in evs if id(e) not in keep]


def _event_of(st, el):
    p = el
    while p is not None and p.get('type') not in _E.EVENT_TYPES:
        p = st.parent.get(p)
    return _ev_label(p) if p is not None else '?'


def wipe_events(s, apply=False, keep_mod=True):
    """«Borrar eventos originales»: removes the scenario's events (vanilla or a mod's) and keeps the game's mechanics
    (treaty answers, joining an ally's war, liberation by ideology, homeland / capital crises, random economy events,
    near-defeat windows)
    and the editor's MOD_ ones. Event files outside the scenario (ScenarioDefaults) are copied into it first (_localize).
    apply=False only counts. Returns {'remove', 'keep', 'files': [{'file','n','shared','bytes'}], 'examples', 'notes'}."""
    st = s.s
    kept, gone = _event_split(s, keep_mod)
    files = {}
    for e in gone:
        files[st.doc_of[e]] = files.get(st.doc_of[e], 0) + 1
    notes = []
    if apply and gone:
        for f in [f for f in files if not _is_own(s, f)]:
            notes += _localize(s, f)
        kept, gone = _event_split(s, keep_mod)
    labels = {_ev_label(e) for e in gone}
    # what of ours depends on what goes: «Después de…» waiting on a removed decision, goals only a removed event toggles
    for a in (a for p in s.paths for a in st.docs[p].getroot().iter('object') if a.get('type') == 'AccessorHasPlayerDecisionBeenMade'):
        r = next((x for x in objs(a) if x.get('name') == 'objRef'), None)
        lab = prop(r, 'strTypeLabel') if r is not None else None
        owner = _event_of(st, a)
        if lab in labels and owner not in labels:
            notes.append('AVISO: «%s» espera la respuesta a «%s», que se borra: no se cumplirá nunca' % (owner, lab))
    for e in gone:
        for t in (t for t in e.iter('object') if t.get('type') == 'ActToggleGoalRef'):
            notes.append('AVISO: «%s» activaba o desactivaba la meta %s de %s: queda como esté al empezar'
                         % (_ev_label(e), prop(t, 'strGoalRef') or '?', prop(t, 'strPlayer') or '?'))
    if apply:
        n = 0
        for e in gone:
            if st.alive(e):
                st.remove(e)
                n += 1
        s._opts = None
        notes.insert(0, '%d objetos de eventos quitados; quedan %d (mecánicas del juego%s)' % (n, len(kept), ' y eventos MOD_' if keep_mod else ''))
    else:
        big = [f for f in files if not _is_own(s, f) and os.path.exists(f) and os.path.getsize(f) > 500000]
        notes += ['AVISO: se copiará %s entero al escenario (%.2f MB): deja de seguir las actualizaciones de ese archivo del juego'
                  % (os.path.basename(f), os.path.getsize(f) / 1e6) for f in big]
    # a file copied into the scenario but not saved yet has no size on disk: measure the copy in memory
    size = lambda f: os.path.getsize(f) if os.path.exists(f) else len(ET.tostring(st.docs[f].getroot(), encoding='utf-8'))
    return {'remove': len(gone), 'keep': len(kept), 'examples': sorted(labels)[:12], 'notes': list(dict.fromkeys(notes)),
            'files': [{'file': os.path.basename(f), 'n': n, 'shared': not _is_own(s, f), 'bytes': size(f)}
                      for f, n in sorted(files.items())]}


GOAL_BLOCKS = ('HistoricalGoalTargetBlock', 'HistoricalGoalComparisonBlock')   # never NamedParameterBlock (BasicRegionLists)


def wipe_ai(s, apply=False):
    """«Borrar datos de IA»: every country's historical goals (HistoricalGoalRef) and their parameter blocks
    (HistoricalGoalTargetBlock / HistoricalGoalComparisonBlock). The region lists (NamedParameterBlock BasicRegionLists:
    coveted territories), war plans and reactions stay. Player files outside the scenario are not touched.
    apply=False only counts. Returns {'goals', 'blocks', 'countries', 'notes'}."""
    st = s.s
    goals, blocks, countries, skipped = [], [], set(), []
    for pd in s.all('MEPlayerData'):
        mine = [x for x in objs(pd) if x.get('type') == 'HistoricalGoalRef' or x.get('type') in GOAL_BLOCKS]
        if not mine:
            continue
        if not _is_own(s, st.doc_of[pd]):
            skipped.append(prop(pd, 'strOwner'))
            continue
        countries.add(prop(pd, 'strOwner'))
        goals += [(prop(pd, 'strOwner'), x) for x in mine if x.get('type') == 'HistoricalGoalRef']
        blocks += [x for x in mine if x.get('type') in GOAL_BLOCKS]
    names = {(c, prop(g, 'strName')) for c, g in goals}
    notes = []
    toggles = [a for a in s.all_types(('ActToggleGoalRef', 'ActEvalHistGoalRef'))
               if (prop(a, 'strPlayer'), prop(a, 'strGoalRef')) in names or prop(a, 'strPlayer') is None and prop(a, 'strGoalRef') in {n for _, n in names}]
    if toggles:
        notes.append('AVISO: %d acciones de eventos activan o evalúan metas que se borran (%s): no harán nada'
                     % (len(toggles), ', '.join(sorted({_event_of(st, a) for a in toggles})[:10])))
    if skipped:
        notes.append('AVISO: datos de jugador en un archivo compartido, no se tocan: %s' % ', '.join(skipped))
    if apply:
        for x in [g for _, g in goals] + blocks:
            st.remove(x)
        notes.insert(0, 'IA guionizada quitada: %d metas y %d bloques de parámetros en %d países; los territorios anhelados se conservan'
                     % (len(goals), len(blocks), len(countries)))
    return {'goals': len(goals), 'blocks': len(blocks), 'countries': sorted(countries), 'notes': notes}


def _bloc_check(s, members, rivals):
    """(members, rivals) of bloc_goals, validated; changes nothing."""
    if not isinstance(members, (list, tuple)) or not isinstance(rivals or [], (list, tuple)):
        raise ValueError('el bloque: se espera una lista de países')
    members = list(dict.fromkeys(m for m in members if m))
    rivals = [r for r in dict.fromkeys(rivals or []) if r and r not in members]
    if len(members) < 2:
        raise ValueError('el bloque necesita al menos dos países')
    countries = s.countries()
    for c in members + rivals:
        if c not in countries:
            raise ValueError('no existe el país «%s»' % c)
    for c in members:
        _E._pd(s, c)
    return members, rivals


def bloc_goals(s, members, rivals=()):
    """Ideology bloc: AI goals for every member, form an alliance with the others (HGoalFormAlliance with
    TargetCountryNames, whose IssueAllyWithCountries makes the AI propose defence pacts; HGoalAcceptAlliance has no AI
    issue and did nothing) and, for each rival, help the other members win a war against it (HGoalHelpCountryWinWar).
    Goals that already exist are not repeated: running it again with more members adds them to the member's existing
    «form an alliance» list (and folds duplicate lists left by older builds into one). Whether the others accept is up
    to their AI: in TPoA tests sometimes two members allied within a few turns, sometimes none did."""
    import scenario_events as E
    members, rivals = _bloc_check(s, members, rivals)
    notes = []
    for x in members:
        pd = E._pd(s, x)
        blocks = E._blocks(pd)
        vals = [(prop(g, 'otGoalType'), E._block_vals(blocks.get(prop(g, 'strTargetBlockName')))) for g in objs(pd) if g.get('type') == 'HistoricalGoalRef']
        have = {(t, v.get('CountryAName'), v.get('CountryBName')) for t, v in vals}
        others = [y for y in members if y != x]
        if not any(t == 'HGoalFormAlliance' and v.get('CountryAName') == x and set(others) <= set((v.get('TargetCountryNames') or '').split(', '))
                   for t, v in vals):
            # this bloc's earlier goal(s): a TargetCountryNames list sharing a member; merged into the first one
            lists = []
            for g in objs(pd):
                blk = blocks.get(prop(g, 'strTargetBlockName')) if g.get('type') == 'HistoricalGoalRef' and prop(g, 'otGoalType') == 'HGoalFormAlliance' else None
                vsp = next((o for o in objs(blk) if o.get('type') == 'VariableStringParameter' and prop(o, 'strName') == 'TargetCountryNames'), None) if blk is not None else None
                if vsp is not None and E._block_vals(blk).get('CountryAName') == x and set(E._multi(vsp, 'strValues')) & set(others):
                    lists.append((g, vsp))
            if lists:
                merged = list(dict.fromkeys([t for _, v in lists for t in E._multi(v, 'strValues')] + others))
                E._set_multi(s.s, lists[0][1], 'strValues', merged)
                for g, _ in lists[1:]:
                    E.ai_rule_delete(s, s.s.eid(g))
            else:
                E.ai_goal_set(s, x, 'HGoalFormAlliance', x, others)
                merged = others
            notes.append('IA de %s: meta «formar alianza» con %s' % (x, ', '.join(merged)))
        for g in [('HGoalHelpCountryWinWar', y, r) for y in others for r in rivals]:
            if g not in have:
                E.ai_goal_set(s, x, g[0], g[1], g[2])
                notes.append('IA de %s: meta «ayudar a %s en una guerra contra %s»' % (x, g[1], g[2]))
    return notes or ['el bloque ya tenía todas sus metas']
