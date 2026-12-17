"""MHEditor MCP server (Model Context Protocol over stdio): lets an AI client use the editor directly - validate scenarios,
fix events (strPlayer...), adapt a scenario to a regionpack, convert MH1 <-> Gold, port regionpacks, read scenario files and
analyse the game log - with the editor's own code.

Usage:   python mh_mcp.py [--juego mh1|gold]          compiled: MHEditor.exe --mcp [--juego gold]
Tests:   --escenarios DIR (scenarios folder instead of the game's), --salida DIR (root for converted scenarios),
         --espera S (seconds before a call answers as a job, default 40)
Protocol: JSON-RPC 2.0, one JSON object per line on stdin/stdout, standard library only. Logs go to stderr.

Safety: scenarios and regionpacks are given by NAME, never by path; writing goes to NEW folders unless save_scenario
mode=in_place with confirm=true. The server never starts the HTTP server, never builds an editor Project (that would wipe
the GUI's undo history) and never changes the game the GUI remembers (gamepaths.select(remember=False)).
"""
import argparse
import json
import os
import re
import sys
import threading
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
PROTOCOLS = ('2025-06-18', '2025-03-26', '2024-11-05')
BAD_NAME = re.compile(r'[\\/:*?"<>|\x00-\x1f]')          # the editor's rule for new folder names (editor_server.xconvert_api)
RESERVED = re.compile(r'(con|prn|aux|nul|com[0-9¹²³]|lpt[0-9¹²³])(\..*)?$', re.I)     # Windows device names
PORT = int(os.environ.get('MH_PORT') or 8765)    # GUI editor, to see which scenarios it has loaded
MAX_READ = 32000          # bytes per read_scenario_file call (JSON escaping of XML quotes adds ~15%)
MAX_LIST = 300            # rows per validate/lint page (also cut by ROWS_OUT)
MAX_PLAN = 100            # items per pack_sync plan list (add and remove each)
MAX_FILES = 400           # entries per list_scenario_files page
ROWS_OUT = 40000          # characters of rows per page: a page ends early (more=true) rather than over the reply cap
MAX_OUT = 50000           # characters per tool reply: dense JSON is ~3 characters per token, Claude Code's default cap is 25k tokens
INSTRUCTIONS = ('MHEditor: Making History 1 / Gold scenario tools. Work on copies or new folders. Flow: validate_scenario, '
                'then apply_fix (with the list_id and an index of the latest list), then save_scenario (mode new). A call that '
                'takes longer than about 40 s answers {"job": N, "running": true}: call job_status with job=N until it returns '
                'the result; other tools are refused meanwhile. Full guide in LLM_GUIDE/SKILL.md.')
E = gamepaths = scenario_core = editor_core = scenario_i18n = ARGS = None
STATE = {'game': None, 'game_error': 'no game selected', 'held': {}, 'plans': {}, 'maps': {}, 'n': 0, 'job': None}


def _root():
    return os.path.abspath(os.environ.get('MH_ROOT') or os.path.join(HERE, '..'))


def _fd_ok(fd):
    try:
        os.fstat(fd)
        return True
    except OSError:
        return False


def _streams():
    """(protocol in, protocol out). Afterwards fd 1 and sys.stdout are stderr: the wrapped code print()s (editor_server.log,
    convert/port log=print...) and one stray line would break the JSON-RPC stream. No stderr (windowed exe): logs/mcp.log."""
    if not _fd_ok(2):
        os.makedirs(os.path.join(_root(), 'logs'), exist_ok=True)
        fd = os.open(os.path.join(_root(), 'logs', 'mcp.log'), os.O_WRONLY | os.O_CREAT | os.O_APPEND)
        os.dup2(fd, 2)
        os.close(fd)
    if not (_fd_ok(0) and _fd_ok(1)):
        os.write(2, b'mh_mcp: no stdin/stdout: an MCP client must start it (it talks over pipes)\n')
        sys.exit(2)
    out = os.fdopen(os.dup(1), 'wb', buffering=0)
    inp = os.fdopen(os.dup(0), 'rb')
    os.dup2(2, 1)
    sys.stdout = sys.stderr = open(2, 'w', encoding='utf-8', errors='replace', buffering=1, closefd=False)
    sys.stdin = open(os.devnull)
    return inp, out


def _load():
    global E, gamepaths, scenario_core, editor_core, scenario_i18n
    import gamepaths as G
    import scenario_core as SC
    import editor_core as EC
    import scenario_i18n as I
    import editor_server     # as a library, like event_lint's CLI: no main(), no select_pack(), no Project
    E, gamepaths, scenario_core, editor_core, scenario_i18n = editor_server, G, SC, EC, I
    I.lang = lambda: 'en'    # messages for the AI in English where scenario_i18n knows them
    g = ARGS.juego or G.load_choice()
    if not ARGS.juego and not G.installed(g):      # load_choice says mh1 when nothing is saved: take the game that is installed
        g = next((k for k in G.GAMES if G.installed(k)), g)
    try:
        _use(g)
    except ValueError as e:
        STATE['game_error'] = str(e)
        print('mh_mcp: %s' % e)


# ------------------------------------------------------------------ guards: names never paths, new folders, confinement
def _other(g):
    return 'gold' if g == 'mh1' else 'mh1'


def _game(g):
    g = g or STATE['game']
    if g is None:
        raise ValueError(STATE['game_error'])
    if g not in gamepaths.GAMES:
        raise ValueError('unknown game: %s (mh1 or gold)' % g)
    if g != STATE['game'] and not gamepaths.installed(g):
        raise ValueError('%s is not installed (%s)' % (gamepaths.GAMES[g]['label'], gamepaths.GAMES[g]['path']))
    return g


def _use(game=None):
    """Points the modules at that game, like the GUI's select_game without its regionpack Project nor remembering the choice.
    It becomes the default for later calls. Refused with unsaved changes (they would be lost)."""
    game = _game(game)
    if game == STATE['game']:
        return game
    if scenario_core.STORE.dirty:
        raise ValueError('unsaved changes in %s (%s): save_scenario (mode new or in_place) or discard them before working on %s'
                         % (STATE['game'], ', '.join(sorted(os.path.basename(p) for p in scenario_core.STORE.dirty)), game))
    gamepaths.select(game, remember=False)
    if ARGS.escenarios:      # same override as editor_server --escenarios
        scenario_core.SCEN_ROOT = os.path.abspath(ARGS.escenarios)
        scenario_core.BACKUP_ROOT = os.path.join(scenario_core.SCEN_ROOT, '_respaldo')
        editor_core.SCEN_DIR = scenario_core.SCEN_ROOT
    E.forget_scenarios()
    STATE.update(game=game, game_error=None, held={}, plans={})
    return game


def _changed(name):
    """The scenario changes (or is saved/discarded): its Validate list and cached pack_sync plans are stale."""
    STATE['held'].pop((STATE['game'], name), None)
    STATE['plans'] = {k: v for k, v in STATE['plans'].items() if k[:2] != (STATE['game'], name)}


def _scen_root(game):
    return os.path.abspath(ARGS.escenarios) if ARGS.escenarios else gamepaths.scen_root(game)


def _inside(base, rel):
    """base/rel, refused unless it stays inside base after resolving '..', links and junctions."""
    if not isinstance(rel, str) or os.path.isabs(rel) or os.path.splitdrive(rel)[0]:
        raise ValueError('only a relative path inside the folder is accepted: %r' % (rel,))
    b = os.path.realpath(base)
    p = os.path.realpath(os.path.join(b, rel))
    try:
        ok = os.path.normcase(os.path.commonpath([b, p])) == os.path.normcase(b)
    except ValueError:
        ok = False
    if not ok:
        raise ValueError('outside the folder: %s' % rel)
    return p


def _scen_dir(game, name):
    """Folder of an existing scenario of that game, by NAME (scenario_core.Scenario(name) joins SCEN_ROOT and name unchecked)."""
    root = _scen_root(_game(game))
    if not isinstance(name, str) or name not in _names(root):
        raise ValueError('no scenario named %r in %s (see list_scenarios)' % (name, root))
    return _inside(root, name)


def _saved(d, name):
    """d, refused while the editor holds unsaved changes inside it: tools that read the folder on disk would miss them."""
    base = os.path.normcase(os.path.realpath(d) + os.sep)       # _scen_dir gives a realpath; the Store keeps joined paths
    dirty = sorted(os.path.basename(p) for p in scenario_core.STORE.dirty if os.path.normcase(os.path.realpath(p)).startswith(base))
    if dirty:
        raise ValueError('unsaved changes in %s (%s): save_scenario (mode new or in_place) or discard them first'
                         % (name, ', '.join(dirty)))
    return d


def _names(root):
    return sorted(x for x in os.listdir(root) if os.path.exists(os.path.join(root, x, 'gamestate.xml'))) if os.path.isdir(root) else []


def _packs(game):
    d = gamepaths.maps_dir(game)
    return sorted(x for x in os.listdir(d) if os.path.exists(os.path.join(d, x, 'xml', 'regions.bin'))) if os.path.isdir(d) else []


def _new_name(name, folder):
    """A new folder name: the editor's character rule, no leading/trailing dots or spaces, and it must not exist yet."""
    if not isinstance(name, str) or not name.strip() or BAD_NAME.search(name) or name.strip('. ') != name or RESERVED.match(name):
        raise ValueError('invalid folder name: %r (no \\ / : * ? " < > |, no leading or trailing dot or space, not a Windows '
                         'device name such as CON or NUL)' % (name,))
    if os.path.exists(os.path.join(folder, name)):
        raise ValueError('%s already exists in %s (nothing is overwritten): choose another name' % (name, folder))
    return name


def _enum(a, key, options, default=None):
    v = default if a.get(key) is None else a[key]
    if v not in options:
        raise ValueError('%s must be one of %s' % (key, ', '.join(map(str, options))))
    return v


def _scenario(a):
    _use(a.get('game'))
    name = a['scenario']
    _scen_dir(STATE['game'], name)
    return E.scenario(name), name


def _gui_up():
    import socket     # not mheditor_app.server_up: in the .exe mheditor_app is __main__, not importable
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(('127.0.0.1', PORT)) == 0


def _gui_loaded():
    """Scenarios the GUI editor (another process) holds in memory: its next Save would overwrite an in-place change."""
    import urllib.request
    if not _gui_up():
        return []
    try:
        op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with op.open('http://127.0.0.1:%d/api/scen/list' % PORT, timeout=5) as r:
            return json.load(r).get('loaded') or []
    except (OSError, ValueError):
        raise ValueError('the GUI editor is running on port %d but did not answer: close it or try again' % PORT)


# ------------------------------------------------------------------ issues (Validate) held per scenario for apply_fix
def _packmap(pack):
    import scenario_layers
    f = os.path.join(editor_core.MAPS, pack, 'xml', 'regions.bin')
    key = (os.path.normcase(os.path.abspath(f)), os.path.getmtime(f) if os.path.exists(f) else 0)
    if key not in STATE['maps']:
        STATE['maps'] = {key: scenario_layers.PackMap(pack)}
    return STATE['maps'][key]


def _issues(s, kind, prefix='', object_id=None):
    if kind == 'lint':
        import event_lint
        return event_lint.issues(s, prefix), None
    try:
        pm = _packmap(scenario_core.pack_of(s) or 'World')
        names, adj, note = pm.sea, pm.nb, None
    except ValueError as e:
        names = adj = None
        note = 'map checks skipped: %s' % e
    return E.scenario_issues(s, names, adj, object_id), note


def _labels(f):
    k = f.get('kind')
    if f.get('choices'):
        return [c.get('label') or k for c in f['choices']]
    if k == 'capital':
        return ['Set capital: %s (%s)' % (f.get('city'), f.get('region'))]
    return [f.get('label') or k]


def _hold(name, issues, kind, prefix, object_id):
    """Keeps the list for apply_fix under a new list_id: an index is only valid together with the list_id it came from.
    The same list again (paging, re-validating with no change) keeps its list_id."""
    old = STATE['held'].get((STATE['game'], name))
    if old and (old['issues'], old['kind'], old['prefix'], old['object_id']) == (issues, kind, prefix, object_id):
        return old['list']
    STATE['n'] += 1
    STATE['held'][(STATE['game'], name)] = {'issues': issues, 'kind': kind, 'prefix': prefix, 'object_id': object_id, 'list': STATE['n']}
    return STATE['n']


def _en(s):
    """English only for whole sentences scenario_i18n knows; the rest stays Spanish (phrase-by-phrase gives mixed text)."""
    t = scenario_i18n.L_msg(s) if isinstance(s, str) else s
    return dict(scenario_i18n.PHRASES).get(s, s) if t == s else t


def _page(a, key, default, most=MAX_LIST):
    n = a.get(key)       # 0 clamps to 1 like negatives, not to the default
    return max(0, int(a.get('offset') or 0)), min(most, max(1, int(default if n is None else n)))


def _show(issues, a, lid, note=None, default=100):
    off, n = _page(a, 'max_issues', default)
    rows, size = [], 0
    for i, x in enumerate(issues[off:off + n], off):
        r = {'index': i, 'level': 'error' if x.get('level') == 'error' else 'warning', 'msg': _en(x.get('msg')), 'id': x.get('id')}
        if x.get('fix'):
            r.update(fix_kind=x['fix'].get('kind'), choices=[_en(c) for c in _labels(x['fix'])])
        size += len(json.dumps(r, ensure_ascii=False, default=str))
        if rows and size > ROWS_OUT:
            break
        rows.append(r)
    err = sum(1 for x in issues if x.get('level') == 'error')
    out = {'list_id': lid, 'errors': err, 'warnings': len(issues) - err, 'offset': off, 'more': off + len(rows) < len(issues),
           'next_offset': off + len(rows), 'issues': rows}
    if note:
        out['note'] = note
    return out


# ------------------------------------------------------------------ tools
def t_game_info(a):
    g = STATE['game']
    return {'mheditor_version': _version(), 'game': g, 'game_error': STATE['game_error'], 'games': gamepaths.info()['games'],
            'scenarios_folder': _scen_root(g) if g else None, 'sww_mh2_engine': gamepaths.sww_path(), 'data_root': gamepaths.ROOT,
            'gui_editor_running': _gui_up(), 'gui_port': PORT}


def t_list_scenarios(a):
    import convert_scenario
    game = _game(a.get('game'))       # read straight from the folder: listing does not switch the server's game
    root, rows = _scen_root(game), []
    for n in _names(root):
        d = os.path.join(root, n)
        g = gamepaths.scenario_game(d)
        rows.append({'name': n, 'game': g['game'], 'installed_in': g['installed_in'], 'mismatch': g['mismatch'],
                     'regionpack': convert_scenario.map_of(d)})
    return {'game': game, 'folder': root, 'scenarios': rows}


def t_list_regionpacks(a):
    import convert_scenario
    game = _game(a.get('game'))
    root, packs, users = _scen_root(game), _packs(game), {}
    for n in _names(root):
        m = convert_scenario.map_of(os.path.join(root, n))
        if m:
            users.setdefault(m, []).append(n)
    return {'game': game, 'folder': gamepaths.maps_dir(game), 'regionpacks': [{'name': p, 'scenarios': users.get(p, [])} for p in packs],
            'missing_but_used': {p: u for p, u in users.items() if p not in packs}}


def t_scenario_summary(a):
    s, name = _scenario(a)
    info = E.scen_get('/api/scen/tabs', {'name': name})['info']
    info.pop('packs', None)
    import scenario_events
    return dict(info, scenario=name, folder=s.dir, start_year=E.scen_year(s), countries=sorted(s.countries()),
                land_regions=len(s.regions(sea=False)), sea_regions=len(s.regions(sea=True)), not_loaded_by_game_xml=s.unused,
                unsaved=E._dirty_of(s), cities=len(s.all('City')), events=len(s.all_types(scenario_events.EVENT_TYPES)))


def t_validate(a):
    s, name = _scenario(a)
    oid = a.get('object_id')
    if oid:
        try:
            s.s.get(oid)
        except KeyError:
            raise ValueError('object_id %s not found in %s' % (oid, name))
    issues, note = _issues(s, 'all', object_id=oid)
    return _show(issues, a, _hold(name, issues, 'all', '', oid), note)


def t_lint_events(a):
    s, name = _scenario(a)
    issues, _ = _issues(s, 'lint', a.get('prefix') or '')
    return _show(issues, a, _hold(name, issues, 'lint', a.get('prefix') or '', None))


KINDS = ('capital', 'dip', 'range', 'dupe', 'nation', 'techunits', 'evplayer', 'evcond', 'evreg', 'landless')


def t_apply_fix(a):
    s, name = _scenario(a)
    h = STATE['held'].get((STATE['game'], name))
    if not h:
        raise ValueError('run validate_scenario (or lint_events) first: apply_fix takes an index from its last list')
    if a.get('list_id') != h['list']:
        raise ValueError('list_id %s is not the current list of %s (%d): every apply_fix renumbers the issues. Use the list_id and '
                         'indexes of the latest validate_scenario / lint_events / apply_fix reply' % (a.get('list_id'), name, h['list']))
    i = int(a['issue'])
    if not 0 <= i < len(h['issues']):
        raise ValueError('no issue %d: the last list had %d' % (i, len(h['issues'])))
    f = h['issues'][i].get('fix')
    if not f:
        raise ValueError('issue %d has no automatic fix' % i)
    k, ch, c = f.get('kind'), f.get('choices'), None
    if ch:
        n = int(a.get('choice') or 0)
        if not 0 <= n < len(ch):
            raise ValueError('choice must be 0..%d' % (len(ch) - 1))
        c = ch[n]
    if k == 'evreg' and c['action'] == 'other':     # checked before the list is dropped, so a resend with new_region works
        new = (a.get('new_region') or '').strip()
        if not new:
            raise ValueError('this choice needs new_region: the region that replaces %s. The list (list_id %d) is still valid'
                             % (c['region'], h['list']))
        import scenario_events
        if new not in {scenario_events.prop(r, 'strName') for r in s.regions()}:
            raise ValueError('no region named %r in %s (new_region). The list (list_id %d) is still valid' % (new, name, h['list']))
    if k not in KINDS:
        raise ValueError('fix kind %s is not available over MCP (use the GUI editor)' % k)
    _changed(name)       # stale from here on, even if the fix fails half-way

    def post(path, **p):
        return E.scen_post(path, dict(p, name=name))
    if k == 'capital':
        r = post('/api/scen/fix_capitals', countries=[f['country']])
    elif k == 'dip':
        r = post('/api/scen/fix_diplomacy', items=[{'a': f['a'], 'b': f['b'], 'use': c['use'] if c else f.get('use', 'a')}])
    elif k == 'range':
        r = post('/api/scen/update', id=f['id'], values={f.get('prop') or 'nValue': f['value']})
        r.pop('detail', None)
    elif k == 'dupe':
        r = post('/api/scen/fix_dupes', remove=c.get('remove'), remove_dupes=c.get('remove_dupes'))
    elif k == 'nation':
        r = post('/api/scen/fix_nation_refs', items=f['items'], delete=bool(c.get('delete')), value=c.get('value'))
    elif k == 'techunits':
        r = post('/api/scen/bulk_units', op='tech_apply', countries=[f['country']])
    elif k == 'evplayer':
        r = post('/api/scen/fix_event_players')
    elif k == 'evcond':
        r = post('/api/scen/remove_condition', obj=int(c['obj']))
    elif k == 'evreg':
        x = dict(c)
        if x['action'] == 'other':
            x.update(action='replace', new=a['new_region'].strip())
        r = post('/api/scen/fix_event_region', obj=x['obj'], prop=x['prop'], region=x['region'], action=x['action'], new=x.get('new'))
    else:
        r = post('/api/scen/fix_landless', country=f['country'], action=c['action'], member=c.get('member'), regions=c.get('regions'))
    issues, note = _issues(s, h['kind'], h['prefix'], h['object_id'])
    lid = _hold(name, issues, h['kind'], h['prefix'], h['object_id'])
    return dict(_show(issues, a, lid, note, default=50), notes=[_en(x) for x in r.get('notes') or []], unsaved=E._dirty_of(s),
                next='Changes are in memory only (save_scenario writes them). The issues were renumbered: the list above, '
                     'with its new list_id, is the current one.')


def t_pack_sync(a):
    s, name = _scenario(a)
    pack = a['pack']
    if pack not in editor_core.Project.packs():
        raise ValueError('no regionpack named %r in %s (see list_regionpacks)' % (pack, STATE['game']))
    if not a.get('apply'):
        f = os.path.join(editor_core.MAPS, pack, 'xml', 'regions.bin')
        key = (STATE['game'], name, pack, os.path.getmtime(f) if os.path.exists(f) else 0)
        if key not in STATE['plans']:        # the plan is slow (shapely geometry): computed once, paged from memory
            STATE['plans'][key] = E.scen_get('/api/scen/pack_sync', {'name': name, 'pack': pack})
        r = dict(STATE['plans'][key])
        r.pop('rename', None)            # the same as 'renamed' («X → Y (renombrada)»): listed once
        off, n = _page(a, 'max_items', 50, MAX_PLAN)
        for k in ('add', 'remove', 'renamed'):
            if isinstance(r.get(k), list):
                r[k + '_count'], r[k] = len(r[k]), r[k][off:off + n]
        r.update(offset=off, more=any(r.get(k + '_count', 0) > off + n for k in ('add', 'remove', 'renamed')))
        return r
    pop = _enum(a, 'pop_mode', ('area', 'ref', 'ref_abs'), 'area')      # before _changed: a refused call keeps the list
    _changed(name)
    r = E.scen_post('/api/scen/pack_sync', {'name': name, 'pack': pack, 'switch': a.get('switch', True) is not False, 'pop_mode': pop})
    # shortcut: thousands of notes and the whole plan would pass the reply cap; only counts and the first max_items notes
    # are returned (they cannot be paged after the fact), the plan itself is the apply=false call
    plan, notes = r.pop('plan', None) or {}, r.pop('notes', None) or []
    n = _page(a, 'max_items', 50, MAX_PLAN)[1]
    return dict({'next': 'Changes are in memory only: save_scenario writes them.'}, **r, notes_count=len(notes),
                notes=[_en(x) for x in notes[:n]], plan_counts={k: len(v) for k, v in plan.items() if isinstance(v, list)})


def t_save(a):
    mode = _enum(a, 'mode', ('new', 'in_place', 'discard'))
    s, name = _scenario(a)
    if mode == 'discard':
        _changed(name)
        if name in E.SCEN:
            E.scen_post('/api/scen/revert', {'name': name})
        return {'discarded': True}
    p = {'name': name, 'ignore_pack': bool(a.get('ignore_pack'))}
    if mode == 'new':
        p.update(mode='new', new_name=_new_name(a.get('new_name'), scenario_core.SCEN_ROOT))
    else:
        if a.get('confirm') is not True:
            raise ValueError('in_place overwrites the scenario files: resend with confirm=true, or use mode new with new_name')
        root = os.path.realpath(scenario_core.SCEN_ROOT)
        if os.path.normcase(os.path.dirname(os.path.realpath(s.dir))) != os.path.normcase(root):
            raise ValueError('the scenario is not inside %s' % root)
        if name in _gui_loaded():
            raise ValueError('the GUI editor has %s open: its next Save would overwrite this change. Close it there (or Refresh '
                             'after discarding its changes), or use mode new' % name)
        dm = a.get('defaults_mode')
        if dm == 'new':
            raise ValueError('defaults_mode new means saving as a new scenario: use mode new with new_name')
        if dm is not None:
            p['mode'] = _enum(a, 'defaults_mode', ('defaults',))
    r = E.scen_post('/api/scen/save', p)
    _changed(name)
    if r.get('needs_fit'):
        for k in ('missing', 'extra'):
            r[k + '_count'], r[k] = len(r.get(k) or []), (r.get(k) or [])[:100]
        r['next'] = ('The scenario does not match its regionpack (the game would not load it): run pack_sync, or resend with '
                     'ignore_pack=true. missing / extra show the first 100 regions (missing_count / extra_count).')
    if r.get('needs_choice'):
        r['next'] = ('Shared ScenarioDefaults files changed (they affect the scenarios listed): use mode new, or resend in_place with '
                     'defaults_mode=defaults to write them for all of them.')
    return r


def t_convert(a):
    src = _game(a.get('game'))
    d = _saved(_scen_dir(src, a['scenario']), a['scenario'])
    dst = _enum(a, 'to', ('mh1', 'gold'), _other(src))
    if dst == src:
        raise ValueError('the scenario is already in %s' % dst)
    if not gamepaths.installed(dst):
        raise ValueError('%s is not installed' % gamepaths.GAMES[dst]['label'])
    root = os.path.join(os.path.abspath(ARGS.salida), dst) if ARGS.salida else gamepaths.scen_root(dst)
    out = _new_name(a.get('out_name') or a['scenario'], root)
    os.makedirs(root, exist_ok=True)
    p = {'dir': d, 'from': src, 'to': dst, 'out': os.path.join(root, out), 'regionpack': _enum(a, 'regionpack', ('auto', 'nuevo', 'no'), 'auto'),
         'infra': _enum(a, 'infra', ('auto', 'si', 'no'), 'auto'), 'colors': bool(a.get('colors')), 'units_only': bool(a.get('units_only')),
         'complete_new': a.get('complete_new', True) is not False, 'remove_partisan_event': a.get('remove_partisan_event', True) is not False,
         'skip_images': bool(a.get('skip_images')), 'restore_research': bool(a.get('restore_research'))}
    rep = E.convert_scenario_api(p)
    chk = rep.get('comprobacion') or []
    rp = rep.get('regionpack')
    return {'output': rep['salida'], 'to': dst, 'summary': rep['resumen'], 'notes': rep.get('notas', []),
            'problems': [{'check': k, 'detail': m} for k, lv, m in chk if lv == 'error'],
            'warnings': [{'check': k, 'detail': m} for k, lv, m in chk if lv == 'aviso'],
            'regionpack_ported': rp.get('regionpack') if isinstance(rp, dict) else None, 'report': rep.get('informe')}


def t_check_conversion(a):
    import convert_scenario
    game = _game(a.get('game'))
    d = _saved(_scen_dir(game, a['scenario']), a['scenario'])
    sd = sg = None
    if a.get('source_scenario'):
        sg = _enum(a, 'source_game', ('mh1', 'gold'), _other(game))
        sd = _saved(_scen_dir(sg, a['source_scenario']), a['source_scenario'])
    res = convert_scenario.self_check(d, game, sd, sg)
    return {'scenario': d, 'game': game, 'passed': sum(1 for _, lv, _ in res if lv == 'ok'),
            'errors': [{'check': k, 'detail': m} for k, lv, m in res if lv == 'error'],
            'warnings': [{'check': k, 'detail': m} for k, lv, m in res if lv not in ('ok', 'error')]}


def t_port_regionpack(a):
    import port_regionpack
    src = _game(a.get('game'))
    dst = _other(src)
    if not gamepaths.installed(dst):
        raise ValueError('%s is not installed' % gamepaths.GAMES[dst]['label'])
    pack = a['pack']
    if pack not in _packs(src):
        raise ValueError('no regionpack named %r in %s (see list_regionpacks)' % (pack, src))
    out = _new_name(a.get('out_name') or pack, gamepaths.maps_dir(dst))
    r = port_regionpack.port_pack(pack, src, dst, out, log=E.log)
    return dict(r, to=dst)


def t_list_files(a):
    base = _scen_dir(a.get('game'), a['scenario'])
    import file_identify
    d = _inside(base, a.get('subdir') or '.')
    if not os.path.isdir(d):
        raise ValueError('not a folder: %s' % a.get('subdir'))
    rows, ents = [], sorted(os.scandir(d), key=lambda e: (not e.is_dir(), e.name.lower()))
    off, n = _page(a, 'max_items', 200, MAX_FILES)
    for e in ents[off:off + n]:
        r = {'name': e.name, 'dir': e.is_dir()}
        if not r['dir']:
            r['size'] = e.stat().st_size
            if e.name.lower().endswith('.xml') and r['size'] < 20 << 20:
                try:
                    r['what'] = file_identify.identify(e.path)['title']
                except (OSError, ValueError):
                    pass
        rows.append(r)
    return {'folder': os.path.relpath(d, os.path.realpath(base)), 'count': len(ents), 'offset': off, 'more': off + n < len(ents),
            'entries': rows}


def _chunk(f, off, n, size):
    """(offset, bytes) of about n bytes at off, both ends on UTF-8 character boundaries so chunks join losslessly:
    an offset inside a character moves back to its first byte, a character cut at the end is left for the next chunk."""
    for _ in range(3):
        f.seek(off)
        if off == 0 or not 0x80 <= (f.read(1) or b'\0')[0] < 0xC0:
            break
        off -= 1
    f.seek(off)
    data = f.read(n)
    if data and off + len(data) < size:
        i = len(data) - 1
        while i > 0 and len(data) - i < 4 and 0x80 <= data[i] < 0xC0:
            i -= 1
        need = 2 if 0xC0 <= data[i] < 0xE0 else 3 if 0xE0 <= data[i] < 0xF0 else 4 if data[i] >= 0xF0 else 1
        if len(data) - i < need:
            data = data[:i] if i else data + f.read(need - len(data))     # max_bytes under one character: read it whole
    return off, data


def t_read_file(a):
    base = _scen_dir(a.get('game'), a['scenario'])
    p = _inside(base, a['path'])
    if not os.path.isfile(p):
        raise ValueError('no such file: %s' % a['path'])
    size = os.path.getsize(p)
    with open(p, 'rb') as f:
        if b'\0' in f.read(8192):
            import file_identify
            return {'path': a['path'], 'size': size, 'binary': True, 'what': file_identify.identify(p)['title']}
        off, n = _page(a, 'max_bytes', 24000, MAX_READ)
        off, data = _chunk(f, off, n, size)
    end = off + len(data)
    return {'path': a['path'], 'size': size, 'offset': off, 'next_offset': end if end < size else None,
            'text': data.decode('utf-8', 'replace')}


def t_game_log(a):
    act = _enum(a, 'action', ('report', 'start', 'stop', 'status'))
    p = {'mode': 'editor'}         # records in a thread here, never opens the .bat window
    if a.get('file'):
        f = os.path.basename(str(a['file']))
        if not re.match(r'juego_.*\.log$', f):
            raise ValueError('file must be the name of a logs/juego_*.log')
        p['file'] = f
    r = E.gamelog_api('/api/gamelog/' + act, p)
    if act == 'report' and p.get('file') and not r.get('file'):     # not "no load attempts": the named log is not there
        raise ValueError('no logs/%s (report without file shows the newest)' % p['file'])
    if act == 'start':
        r['next'] = 'Ask the user to load the scenario in the game now; then game_log stop, then game_log report.'
    return r


G_ = {'game': {'type': 'string', 'enum': ['mh1', 'gold'], 'description': 'default: the game this server works on (game_info). The '
               'scenario tools switch the server to this game and it stays the default (refused while there are unsaved changes); '
               'list_scenarios and list_regionpacks do not switch.'}}
SC_ = {'scenario': {'type': 'string', 'description': 'scenario folder name (list_scenarios)'}}
RO, IN_MEMORY, NEW_FOLDERS, WRITES = (True, False), (False, False), (False, False), (False, True)


def _obj(props, required=()):
    return {'type': 'object', 'properties': props, 'required': list(required)} if required else {'type': 'object', 'properties': props}


LIST_ARGS = {'offset': {'type': 'integer', 'default': 0}, 'max_issues': {'type': 'integer', 'default': 100, 'minimum': 1, 'maximum': MAX_LIST}}
TOOLS = {
    'game_info': ('Which games are installed (MH1 / Gold), their folders, the game this server works on, the MH2-engine SWW install '
                  'if any, the MHEditor version, and whether the GUI editor is running.', _obj({}), RO, t_game_info),
    'list_scenarios': ('Scenarios of a game, each with its detected game (content-based; mismatch = installed in the other game and '
                       'needs converting) and its regionpack (strMapName).', _obj(dict(G_)), RO, t_list_scenarios),
    'list_regionpacks': ('Installed regionpacks of a game and the scenarios that use each one.', _obj(dict(G_)), RO, t_list_regionpacks),
    'scenario_summary': ('One scenario at a glance: game detection, regionpack, start year, countries, land/sea region counts, '
                         'partisans and tilt state, external ScenarioDefaults files, country/player files game.xml does not load, '
                         'unsaved changes.', _obj(dict(G_, **SC_), ['scenario']), RO, t_scenario_summary),
    'validate_scenario': ('The scenario editor\'s Validate: every issue with level, message, object id and an index. Issues with an '
                          'automatic fix have fix_kind and choices (labels). The reply has a list_id: the server keeps that list so '
                          'apply_fix can refer to an issue by list_id + index. object_id limits it to one object subtree. Map checks '
                          'use the INSTALLED regionpack. Messages are English where the editor has a translation, otherwise Spanish. '
                          'Paged: a page can end before max_issues to keep the reply small; continue at next_offset while more=true.', _obj(dict(G_, **SC_, object_id={'type': 'integer'}, **LIST_ARGS), ['scenario']), RO, t_validate),
    'lint_events': ('Event and AI checks only (strPlayer missing, wrong types, AI region lists or blocks, wars tied to alliances, AI '
                    'decision percents), optionally only events whose strTypeLabel starts with prefix. Same output and index as '
                    'validate_scenario.', _obj(dict(G_, **SC_, prefix={'type': 'string', 'default': ''}, **LIST_ARGS), ['scenario']), RO,
                    t_lint_events),
    'apply_fix': ('Applies the automatic fix of one issue from the last validate_scenario / lint_events of this scenario, like its '
                  'button in Validate. Changes stay IN MEMORY until save_scenario. fix_kind evplayer («Set strPlayer on all actions») '
                  'fixes every event at once. Only list_id + index of the server-held list are accepted. Every apply_fix renumbers '
                  'the issues: the reply carries the new list (first max_issues rows) and its new list_id; old indexes are refused.',
                  _obj(dict(G_, **SC_, list_id={'type': 'integer', 'description': 'list_id of the latest validate_scenario / '
                                                'lint_events / apply_fix reply for this scenario'},
                            issue={'type': 'integer', 'description': 'index in that list'},
                            choice={'type': 'integer', 'default': 0},
                            new_region={'type': 'string', 'description': 'only for an evreg choice «replace with another region»'},
                            offset={'type': 'integer', 'default': 0}, max_issues={'type': 'integer', 'default': 50, 'minimum': 1, 'maximum': MAX_LIST}),
                       ['scenario', 'list_id', 'issue']), IN_MEMORY, t_apply_fix),
    'pack_sync': ('Adapt («Adecuar») a scenario to a regionpack. apply=false returns the plan: regions to add (with their mother region), '
                  'to remove (with where their content goes) and renamed («X → Y (renombrada)»: renamed first, keeping their data). apply=true applies it in memory and, with switch, sets strMapName; '
                  'save_scenario then writes it. The plan lists are paged (offset, max_items) with add_count / remove_count / renamed_count.',
                  _obj(dict(G_, **SC_, pack={'type': 'string'}, apply={'type': 'boolean', 'default': False},
                            offset={'type': 'integer', 'default': 0}, max_items={'type': 'integer', 'default': 50, 'minimum': 1, 'maximum': MAX_PLAN},
                            switch={'type': 'boolean', 'default': True}, pop_mode={'type': 'string', 'enum': ['area', 'ref', 'ref_abs'], 'default': 'area'}),
                       ['scenario', 'pack']), IN_MEMORY, t_pack_sync),
    'save_scenario': ('Writes or drops the in-memory changes of a scenario. mode new (recommended) copies the scenario to a NEW folder '
                      'new_name next to it and writes the changes there; the original stays untouched. mode in_place overwrites the '
                      'scenario files and needs confirm=true (refused while the GUI editor has it open). mode discard drops the changes. '
                      'Returns needs_fit (does not match its regionpack: pack_sync, or ignore_pack=true) or needs_choice (shared '
                      'ScenarioDefaults changed: defaults_mode) instead of saving when the editor would ask.',
                      _obj(dict(G_, **SC_, mode={'type': 'string', 'enum': ['new', 'in_place', 'discard']}, new_name={'type': 'string'},
                                confirm={'type': 'boolean', 'default': False}, ignore_pack={'type': 'boolean', 'default': False},
                                defaults_mode={'type': 'string', 'enum': ['defaults']}), ['scenario', 'mode']), WRITES, t_save),
    'convert_scenario': ('Converts a scenario MH1 <-> Gold into a NEW scenario folder of the target game, runs the converter self-check '
                         'and returns summary, problems and warnings. regionpack: auto also ports a missing or different regionpack, '
                         'nuevo always ports it under a new name, no leaves it. Never overwrites. Can take minutes.',
                         _obj(dict(SC_, game={'type': 'string', 'enum': ['mh1', 'gold'], 'description': 'source game'}, to={'type': 'string', 'enum': ['mh1', 'gold']},
                                   out_name={'type': 'string'}, regionpack={'type': 'string', 'enum': ['auto', 'nuevo', 'no'], 'default': 'auto'},
                                   infra={'type': 'string', 'enum': ['auto', 'si', 'no'], 'default': 'auto'}, colors={'type': 'boolean'},
                                   units_only={'type': 'boolean'}, complete_new={'type': 'boolean', 'default': True},
                                   remove_partisan_event={'type': 'boolean', 'default': True}, skip_images={'type': 'boolean'},
                                   restore_research={'type': 'boolean', 'default': False, 'description': 'bring back research '
                                                     'projects the scenario deleted, from the target tree (off: they stay deleted)'}),
                              ['scenario']), NEW_FOLDERS, t_convert),
    'check_conversion': ('Read-only self-check of a scenario for a game: XML that does not parse, missing game files, menu name clashes, '
                         'map and regionpack mismatch, research prerequisites, unit templates, sprite tables, partisans. source_scenario '
                         '(in source_game) adds the lost-characters and removed-research checks.',
                         _obj(dict(G_, **SC_, source_game={'type': 'string', 'enum': ['mh1', 'gold']}, source_scenario={'type': 'string'}), ['scenario']),
                         RO, t_check_conversion),
    'port_regionpack': ('Ports an installed regionpack to the other game: map binaries copied, target game World art, changed terrain '
                        'tiles recoloured. Creates a NEW regionpack folder in the target game, never overwrites. Can take minutes.',
                        _obj({'game': {'type': 'string', 'enum': ['mh1', 'gold'], 'description': 'source game'}, 'pack': {'type': 'string'},
                              'out_name': {'type': 'string'}}, ['pack']), NEW_FOLDERS, t_port_regionpack),
    'list_scenario_files': ('Files of one scenario folder (or a subfolder) with size and, for XML, what each file is. Paged '
                            '(offset, max_items) with count.',
                            _obj(dict(G_, **SC_, subdir={'type': 'string', 'default': ''}, offset={'type': 'integer', 'default': 0},
                                      max_items={'type': 'integer', 'default': 200, 'minimum': 1, 'maximum': MAX_FILES}), ['scenario']), RO, t_list_files),
    'read_scenario_file': ('Reads a text file inside one scenario folder, in chunks (offset, max_bytes up to %d; next_offset gives the '
                           'next chunk). Binary files return only size and type.' % MAX_READ,
                           _obj(dict(G_, **SC_, path={'type': 'string', 'description': 'relative to the scenario folder'},
                                     offset={'type': 'integer', 'default': 0},
                                     max_bytes={'type': 'integer', 'default': 24000, 'minimum': 1, 'maximum': MAX_READ}),
                                ['scenario', 'path']), RO, t_read_file),
    'game_log': ('Why the game does not load a scenario. start records the game debug output (the user then loads the scenario in the '
                 'game), stop ends it, status tells whether it records, report analyses the newest (or a named) logs/juego_*.log: '
                 'each load attempt, its result, the stage that failed, and grouped problems with cause and fix.',
                 _obj({'action': {'type': 'string', 'enum': ['report', 'start', 'stop', 'status']},
                       'file': {'type': 'string', 'description': 'name of a logs/juego_*.log'}}, ['action']), (False, False), t_game_log),
    'job_status': ('Result of a call that took longer than about %d s and answered {"job": N, "running": true}. Waits up to that '
                   'long again: returns the call\'s own result when it has finished, otherwise running=true (call again). '
                   'While a job runs every other tool is refused.' % 40,
                   _obj({'job': {'type': 'integer'}}, ['job']), RO, None),
}


# ------------------------------------------------------------------ JSON-RPC
_VER = []


def _version():
    if not _VER:
        try:
            _VER.append(re.search(r"VERSION = '([^']+)'", open(os.path.join(HERE, 'editor', 'i18n.js'), encoding='utf-8').read()).group(1))
        except (OSError, AttributeError):
            _VER.append('?')
    return _VER[0]


def _args(schema, a):
    """The arguments checked against the tool's inputSchema (clients are not required to): required present, types, enums.
    Integers given as digit strings are converted, like int() did before; null counts as not given."""
    if not isinstance(a, dict):
        raise ValueError('arguments must be an object')
    a = dict(a)
    for k in schema.get('required', ()):
        if a.get(k) is None:
            raise ValueError('missing argument: %s' % k)
    for k, sch in schema['properties'].items():
        v, t = a.get(k), sch.get('type')
        if v is None:
            continue
        if t == 'integer':
            if isinstance(v, str) and re.fullmatch(r'\s*-?\d+\s*', v):
                v = a[k] = int(v)
            elif isinstance(v, float) and v.is_integer():
                v = a[k] = int(v)
            if not isinstance(v, int) or isinstance(v, bool):
                raise ValueError('%s must be an integer' % k)
        elif t == 'string' and not isinstance(v, str):
            raise ValueError('%s must be a string' % k)
        elif t == 'boolean' and not isinstance(v, bool):
            raise ValueError('%s must be true or false' % k)
        if 'enum' in sch and v not in sch['enum']:
            raise ValueError('%s must be one of %s' % (k, ', '.join(map(str, sch['enum']))))
    return a


def _fit(res, size):
    """A dict reply over MAX_OUT as valid JSON: its small entries (next, counts...) kept, the big ones replaced by their size."""
    out, cut = {}, {}
    for k, v in res.items():
        t = json.dumps(v, ensure_ascii=False, default=str)
        if len(t) <= 2000:
            out[k] = v
        else:
            cut[k] = '%d items' % len(v) if isinstance(v, (list, dict)) else '%d characters' % len(t)
    out['truncated'] = dict(cut, note='the reply had %d characters (cap %d): these entries were left out. Ask for less: offset / '
                                      'max_issues / max_items / subdir / max_bytes' % (size, MAX_OUT))
    return json.dumps(out, ensure_ascii=False, default=str)


def _call(name, args):
    err = True
    try:
        res, err = TOOLS[name][3](_args(TOOLS[name][1], args)), False
    except (ValueError, OSError) as e:
        res = scenario_i18n.L_msg(str(e)) if scenario_i18n else str(e)
    except (Exception, SystemExit) as e:          # one bad call never ends the server
        traceback.print_exc()
        res = '%s: %s' % (type(e).__name__, e)
    text = res if isinstance(res, str) else json.dumps(res, ensure_ascii=False, default=str)
    if len(text) > MAX_OUT and isinstance(res, dict):
        text = _fit(res, len(text))
    if len(text) > MAX_OUT:      # shortcut: cut, not re-paged; the paged tools stay under it with their default sizes
        text = '%s\n[TRUNCATED: %d of %d characters shown. Ask for less: offset / max_issues / max_items / subdir / max_bytes]' % (
            text[:MAX_OUT], MAX_OUT, len(text))
    return {'content': [{'type': 'text', 'text': text}], 'isError': err}


def _run(name, args):
    """Runs a tool call in a worker thread and waits up to WAIT s, so no call outlives a client's request timeout (~60 s):
    a longer one answers {"job": N, "running": true} and keeps working; job_status fetches its result. Only one at a time
    (the Store, SCEN_LOCK and gamepaths' module globals assume it), so other tools are refused while it runs."""
    j = STATE['job']
    if j and j['thread'].is_alive():
        return _call_error('busy: %s (job %d) is still running after %d s. Call job_status with job=%d'
                           % (j['tool'], j['id'], time.time() - j['t0'], j['id']))
    if j:
        print('mh_mcp: result of job %d (%s) was never fetched' % (j['id'], j['tool']))
    STATE['n'] += 1
    j = STATE['job'] = {'id': STATE['n'], 'tool': name, 't0': time.time(), 'result': None}
    j['thread'] = threading.Thread(target=lambda: j.update(result=_call(name, args)))     # not daemon: never cut off half-way
    j['thread'].start()
    return _wait(j)


def _wait(j):
    j['thread'].join(ARGS.espera)
    if j['thread'].is_alive():
        return _call_ok({'job': j['id'], 'tool': j['tool'], 'running': True, 'elapsed_s': round(time.time() - j['t0']),
                         'next': 'still working: call job_status with job=%d' % j['id']})
    STATE['job'] = None
    return j['result'] or _call_error('%s ended without a result: see the server log (stderr)' % j['tool'])


def _job_status(args):
    j = STATE['job']
    if not isinstance(args, dict) or not j or args.get('job') != j['id']:
        return _call_error('no job %s: a result is returned once, and only for the latest long call' % (args or {}).get('job'))
    return _wait(j)


def _call_ok(res):
    return {'content': [{'type': 'text', 'text': json.dumps(res, ensure_ascii=False)}], 'isError': False}


def _call_error(msg):
    return {'content': [{'type': 'text', 'text': msg}], 'isError': True}


def _reply(mid, result=None, code=None, msg=None):
    return {'jsonrpc': '2.0', 'id': mid, 'error': {'code': code, 'message': msg}} if code else {'jsonrpc': '2.0', 'id': mid, 'result': result}


def handle(m):
    """One JSON-RPC message -> reply dict, or None for notifications and responses."""
    if not isinstance(m, dict):
        return _reply(None, code=-32600, msg='Invalid Request')
    if 'id' not in m or (not isinstance(m.get('method'), str) and ('result' in m or 'error' in m)):
        return None
    mid, method, p = m['id'], m.get('method'), m.get('params') or {}
    if not isinstance(method, str) or not isinstance(p, dict):
        return _reply(mid, code=-32600, msg='Invalid Request')
    try:
        if method == 'initialize':
            v = p.get('protocolVersion')
            return _reply(mid, {'protocolVersion': v if v in PROTOCOLS else PROTOCOLS[0], 'capabilities': {'tools': {'listChanged': False}},
                                'serverInfo': {'name': 'mheditor', 'version': _version()}, 'instructions': INSTRUCTIONS})
        if method == 'ping':
            return _reply(mid, {})
        if method == 'tools/list':
            return _reply(mid, {'tools': [{'name': n, 'description': d, 'inputSchema': sch,
                                           'annotations': {'readOnlyHint': ro, 'destructiveHint': de}}
                                          for n, (d, sch, (ro, de), _) in TOOLS.items()]})
        if method == 'tools/call':
            if p.get('name') not in TOOLS:
                return _reply(mid, code=-32602, msg='Unknown tool: %s' % p.get('name'))
            if p['name'] == 'job_status':
                return _reply(mid, _job_status(p.get('arguments') or {}))
            return _reply(mid, _run(p['name'], p.get('arguments') or {}))
        return _reply(mid, code=-32601, msg='Method not found: %s' % method)
    except Exception as e:
        traceback.print_exc()
        return _reply(mid, code=-32603, msg='Internal error: %s' % e)


def main(argv=None):
    global ARGS
    inp, out = _streams()
    ap = argparse.ArgumentParser(prog='mh_mcp', description='MHEditor MCP server (stdio)')
    ap.add_argument('--juego', choices=('mh1', 'gold'), help='game to start with (default: the one last chosen in the editor)')
    ap.add_argument('--escenarios', help='(tests) scenarios folder instead of the game\'s')
    ap.add_argument('--salida', help='(tests) root for converted scenarios instead of the target game')
    ap.add_argument('--espera', type=float, default=40, help='seconds a tool call may take before it answers as a job (default 40)')
    ARGS = ap.parse_args(sys.argv[1:] if argv is None else argv)
    _load()
    print('mh_mcp %s ready (game: %s, data: %s)' % (_version(), STATE['game'], gamepaths.ROOT))
    try:
        for raw in iter(inp.readline, b''):     # one request at a time: SCEN_LOCK and gamepaths' module globals assume it
            if not raw.strip():
                continue
            try:
                msg = json.loads(raw.decode('utf-8'))
            except ValueError:
                r = _reply(None, code=-32700, msg='Parse error')
            else:
                r = _reply(None, code=-32600, msg='Batches are not supported') if isinstance(msg, list) else handle(msg)
            if r is not None:
                try:
                    out.write(json.dumps(r, default=str).encode('ascii') + b'\n')
                except OSError:         # the client went away
                    return
    finally:        # stdin closed (client shutdown): let a running conversion/port/save finish, or it leaves a half-made folder
        j = STATE['job']
        if j and j['thread'].is_alive():
            print('mh_mcp: client closed the connection while %s (job %d) runs: finishing it before exiting' % (j['tool'], j['id']))
            j['thread'].join()
            print('mh_mcp: job %d finished' % j['id'])


if __name__ == '__main__':
    main()
