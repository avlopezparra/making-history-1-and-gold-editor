"""Self-check of the MCP server (mh_mcp.py): starts it as a subprocess and talks JSON-RPC over its pipes.

Usage:  python check_mh_mcp.py [--scratch DIR] [--juego mh1|gold] [--keep]
The protocol part needs no game. With a game installed it copies its smallest scenario (and the game's ScenarioDefaults,
which Gold scenarios load as ../../ScenarioDefaults/...) into DIR (default: a temp folder) and runs the scenario tools there
(--escenarios / --salida / MH_ROOT point into DIR): nothing is written to the game, and that is checked file by file.
Exit code 0 = all checks passed.
"""
import argparse
import http.server
import json
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
MAX_OUT = 50000       # mh_mcp.MAX_OUT


class Client:
    """mh_mcp.py (or `MHEditor.exe --mcp`) as a child process; every stdout line must be one JSON-RPC message."""
    def __init__(self, cmd, env, log):
        self.p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, env=env)
        self.q, self.n, self.jobs, self.biggest = queue.Queue(), 0, [], 0
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for line in iter(self.p.stdout.readline, b''):
            assert line.endswith(b'\n') and not line.endswith(b'\r\n'), 'framing: %r' % line[-20:]
            self.q.put(json.loads(line))      # a stray print() on stdout fails here
        self.q.put(None)

    def send(self, obj):
        self.p.stdin.write((obj if isinstance(obj, bytes) else json.dumps(obj).encode()) + b'\n')
        self.p.stdin.flush()

    def recv(self, timeout=900):
        m = self.q.get(timeout=timeout)
        assert m is not None, 'server ended'
        return m

    def request(self, method, params=None):
        self.n += 1
        self.send({'jsonrpc': '2.0', 'id': self.n, 'method': method, **({'params': params} if params is not None else {})})
        m = self.recv()
        assert m.get('id') == self.n, m
        return m

    def call(self, tool, ok=True, **args):
        r = self.request('tools/call', {'name': tool, 'arguments': args})['result']
        text = r['content'][0]['text']
        while not r['isError'] and text.startswith('{"job": '):       # a long call answered as a job: poll it
            self.jobs.append(tool)
            r = self.request('tools/call', {'name': 'job_status', 'arguments': {'job': json.loads(text)['job']}})['result']
            text = r['content'][0]['text']
        self.biggest = max(self.biggest, len(text))
        assert len(text) <= MAX_OUT + 300, '%s reply of %d characters' % (tool, len(text))
        assert r['isError'] is (not ok), '%s %s -> %s' % (tool, args, text[:600])
        return json.loads(text) if ok else text

    def close(self, timeout=30):
        self.p.stdin.close()
        return self.p.wait(timeout)


def gui_stub(loaded):
    """Fake GUI editor answering GET /api/scen/list with the names in `loaded` (a list changed by the test)."""
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            b = json.dumps({'loaded': loaded}).encode()
            self.send_response(200)
            self.send_header('Content-Length', str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv.server_address[1]


def smallest_scenario(root):
    if not root or not os.path.isdir(root):
        return None
    size = lambda d: sum(os.path.getsize(os.path.join(a, f)) for a, _, fs in os.walk(d) for f in fs)
    names = [n for n in os.listdir(root) if os.path.exists(os.path.join(root, n, 'gamestate.xml'))]
    return min(names, key=lambda n: size(os.path.join(root, n))) if names else None


def all_issues(c, name):
    """Every page of validate_scenario; paging an unchanged scenario keeps the list_id."""
    v = c.call('validate_scenario', scenario=name, max_issues=300)
    while v['more']:
        p = c.call('validate_scenario', scenario=name, max_issues=300, offset=v['next_offset'])
        assert p['list_id'] == v['list_id'], 'nothing changed: the list keeps its list_id'
        v['issues'] += p['issues']
        v['more'], v['next_offset'] = p['more'], p['next_offset']
    assert [i['index'] for i in v['issues']] == list(range(v['errors'] + v['warnings']))
    return v


def tree_state(*dirs):
    """{file: (size, mtime_ns)} of every file under dirs (scandir: on Windows the stat comes with the listing)."""
    out = {}
    def walk(d):
        try:
            ents = list(os.scandir(d))
        except OSError:
            return
        for e in ents:
            if e.is_dir(follow_symlinks=False):
                walk(e.path)
            else:
                st = e.stat(follow_symlinks=False)
                out[e.path] = (st.st_size, st.st_mtime_ns)
    for d in dirs:
        walk(d)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--scratch')
    ap.add_argument('--juego', choices=('mh1', 'gold'))
    ap.add_argument('--keep', action='store_true', help='keep the scratch folder')
    a = ap.parse_args()
    if a.scratch and os.path.exists(a.scratch) and os.listdir(a.scratch):
        sys.exit('--scratch must be a new or empty folder (it is deleted at the end): %s' % a.scratch)
    scratch = os.path.abspath(a.scratch) if a.scratch else tempfile.mkdtemp(prefix='mh_mcp_')
    try:        # everything inside: a failure anywhere still removes the scratch folder (C: may be nearly full)
        return run(a, scratch)
    finally:
        if not a.keep:
            shutil.rmtree(scratch, ignore_errors=True)


def run(a, scratch):
    # scenarios in <scratch>/system/scenarios so a scenario's ../../ScenarioDefaults/... resolves to the copy next to it
    root, scen, out = (os.path.join(scratch, x) for x in ('root', os.path.join('system', 'scenarios'), 'out'))
    for d in (root, scen, out):
        os.makedirs(d, exist_ok=True)
    sys.path.insert(0, HERE)
    os.environ['MH_ROOT'] = root      # gamepaths reads it on import
    import gamepaths
    installed = [g for g in gamepaths.GAMES if gamepaths.installed(g)]
    game = a.juego or (installed[0] if installed else None)
    if game and game not in installed:
        print('SKIP scenario tools: %s is not installed' % game)
    name = smallest_scenario(gamepaths.scen_root(game)) if game in installed else None
    if name:
        shutil.copytree(os.path.join(gamepaths.scen_root(game), name), os.path.join(scen, name))
        sd = os.path.join(os.path.dirname(gamepaths.scen_root(game)), 'ScenarioDefaults')
        if os.path.isdir(sd):
            shutil.copytree(sd, os.path.join(scratch, 'system', 'ScenarioDefaults'))
    real = [os.path.join(gamepaths.GAMES[g]['path'], 'Modern Europe', 'system') for g in installed]
    t0 = time.time()
    before = tree_state(*real)
    print('game folders: %d files recorded (%.0f s)' % (len(before), time.time() - t0))
    loaded = []
    env = dict(os.environ, MH_ROOT=root, MH_PORT=str(gui_stub(loaded)), PYTHONIOENCODING='utf-8')
    cmd = [sys.executable, os.path.join(HERE, 'mh_mcp.py'), '--escenarios', scen, '--salida', out, '--espera', '0.2'] + \
        (['--juego', game] if game else [])         # --espera 0.2: calls over 0.2 s answer as jobs, so job_status is exercised
    log = open(os.path.join(scratch, 'server.log'), 'wb')
    c = Client(cmd, env, log)
    try:
        # protocol (no game needed)
        r = c.request('initialize', {'protocolVersion': '2024-11-05', 'capabilities': {}, 'clientInfo': {'name': 'check', 'version': '1'}})
        assert r['result']['protocolVersion'] == '2024-11-05' and r['result']['serverInfo']['name'] == 'mheditor', r
        assert 'tools' in r['result']['capabilities'] and r['result']['instructions']
        c.send({'jsonrpc': '2.0', 'method': 'notifications/initialized'})          # no reply
        assert c.request('ping')['result'] == {}
        r = c.request('initialize', {'protocolVersion': '1999-01-01'})
        assert r['result']['protocolVersion'] == '2025-06-18', r
        tools = {t['name']: t for t in c.request('tools/list')['result']['tools']}
        want = {'game_info', 'list_scenarios', 'list_regionpacks', 'scenario_summary', 'validate_scenario', 'lint_events', 'apply_fix',
                'pack_sync', 'save_scenario', 'convert_scenario', 'check_conversion', 'port_regionpack', 'list_scenario_files',
                'read_scenario_file', 'game_log', 'job_status'}
        assert set(tools) == want, set(tools) ^ want
        assert all(t['inputSchema']['type'] == 'object' and 'readOnlyHint' in t['annotations'] for t in tools.values())
        props = [p for t in tools.values() for p in t['inputSchema']['properties'].values()]
        assert all('type' in p for p in props), [p for p in props if 'type' not in p]
        assert all(set(t['inputSchema'].get('required', ())) <= set(t['inputSchema']['properties']) for t in tools.values())
        c.send(b'{not json')
        assert c.recv()['error']['code'] == -32700
        c.send(b'[{"jsonrpc": "2.0", "id": 99, "method": "ping"}]')
        assert c.recv()['error']['code'] == -32600
        assert c.request('nope')['error']['code'] == -32601
        assert c.request('tools/call', {'name': 'nope', 'arguments': {}})['error']['code'] == -32602
        info = c.call('game_info')
        print('protocol: ok (MHEditor %s, game %s)' % (info['mheditor_version'], info['game']))
        if not name:
            print('SKIP scenario tools: no Making History game installed' if not installed else 'SKIP scenario tools')
            return 0
        # read-only tools on the scratch copy
        names = [s['name'] for s in c.call('list_scenarios')['scenarios']]
        assert names == [name], names
        other = 'gold' if game == 'mh1' else 'mh1'
        if other in installed:        # listing another game does not switch the server
            c.call('list_scenarios', game=other)
            c.call('list_regionpacks', game=other)
            assert c.call('game_info')['game'] == game
        # a slow call answers as a job; other tools are refused until job_status returns it
        r = c.request('tools/call', {'name': 'scenario_summary', 'arguments': {'scenario': name}})['result']
        if r['content'][0]['text'].startswith('{"job": '):
            job = json.loads(r['content'][0]['text'])['job']
            assert 'busy' in c.call('game_info', ok=False)
            c.call('job_status', ok=False, job=job + 1000)
            r = c.request('tools/call', {'name': 'job_status', 'arguments': {'job': job}})['result']
            while r['content'][0]['text'].startswith('{"job": '):
                r = c.request('tools/call', {'name': 'job_status', 'arguments': {'job': job}})['result']
            c.call('job_status', ok=False, job=job)        # returned once
            print('job: ok (scenario_summary ran as job %d)' % job)
        else:
            print('SKIP job check: scenario_summary took under 0.2 s')
        summ = c.call('scenario_summary', scenario=name)
        assert summ['countries'] and summ['land_regions'] > 0, summ
        v = c.call('validate_scenario', scenario=name)
        c.call('lint_events', scenario=name)
        files = c.call('list_scenario_files', scenario=name)
        assert any(e['name'] == 'gamestate.xml' for e in files['entries'])
        p = c.call('list_scenario_files', scenario=name, max_items=2, offset=1)
        assert len(p['entries']) <= 2 and p['count'] == files['count'] and p['entries'][0] == files['entries'][1], p
        t = c.call('read_scenario_file', scenario=name, path='gamestate.xml', max_bytes=100)
        assert t['offset'] == 0 and len(t['text']) <= 100 and t['next_offset'] == 100
        t = c.call('read_scenario_file', scenario=name, path='gamestate.xml', max_bytes=10 ** 7)
        assert len(t['text']) <= 32000, len(t['text'])
        assert len(v['issues']) <= 100 and 'list_id' in v
        c.call('check_conversion', scenario=name)
        print('read-only tools: ok (%s: %d errors, %d warnings)' % (name, v['errors'], v['warnings']))
        # guards: names only, confinement, confirm, GUI-open scenario
        for bad in ('..\\%s' % name, '../x', os.path.join(scen, name)):
            c.call('scenario_summary', ok=False, scenario=bad)
        for bad in ('..\\..\\..\\root\\x.txt', '../scenario.xml', os.path.join(scen, name, 'gamestate.xml'), 'C:gamestate.xml'):
            c.call('read_scenario_file', ok=False, scenario=name, path=bad)
        c.call('list_scenario_files', ok=False, scenario=name, subdir='..')
        c.call('save_scenario', ok=False, scenario=name, mode='new', new_name='..')
        c.call('save_scenario', ok=False, scenario=name, mode='new', new_name='a\\b')
        c.call('save_scenario', ok=False, scenario=name, mode='new', new_name=name)       # exists
        for bad in ('CON', 'nul.txt', 'COM1', 'x.'):
            c.call('save_scenario', ok=False, scenario=name, mode='new', new_name=bad)
        v = all_issues(c, name)
        kinds = {}
        for i in v['issues']:
            if i.get('fix_kind'):
                kinds[i['fix_kind']] = kinds.get(i['fix_kind'], 0) + 1
        print('fix kinds: %s' % kinds)
        c.call('apply_fix', ok=False, scenario=name, list_id=v['list_id'], issue=10 ** 6)
        c.call('apply_fix', ok=False, scenario=name, issue=0)                                # no list_id
        ev = next((i for i in v['issues'] if i.get('fix_kind') == 'evreg'), None)
        if ev:      # an evreg 'other region' choice without / with a wrong new_region is refused and keeps the list
            assert 'new_region' in c.call('apply_fix', ok=False, scenario=name, list_id=v['list_id'], issue=ev['index'], choice=0)
            c.call('apply_fix', ok=False, scenario=name, list_id=v['list_id'], issue=ev['index'], choice=0, new_region='No Such Region')
            assert 'no issue' in c.call('apply_fix', ok=False, scenario=name, list_id=v['list_id'], issue=10 ** 6)
            print('evreg: refused new_region keeps list %d: ok' % v['list_id'])
        # apply_fix -> save new -> in place
        order = ('evplayer', 'techunits', 'evcond', 'range', 'capital', 'dip', 'evreg')     # evreg with choice 1 = remove
        fix = next((i for k in order for i in v['issues'] if i.get('fix_kind') == k), None)
        if fix:
            r = c.call('apply_fix', scenario=name, list_id=v['list_id'], issue=fix['index'], choice=int(fix['fix_kind'] == 'evreg'))
            assert r['unsaved'] and r['list_id'] != v['list_id'], r
            msg = c.call('apply_fix', ok=False, scenario=name, list_id=v['list_id'], issue=fix['index'])   # stale list
            assert 'list_id' in msg, msg
            print('apply_fix %s: %s' % (fix['fix_kind'], '; '.join(r['notes'])[:200]))
        else:
            print('SKIP apply_fix: %s has no fix of the kinds %s' % (name, ', '.join(order)))
        r = c.call('save_scenario', scenario=name, mode='new', new_name=name + ' mcp', ignore_pack=True)
        assert os.path.exists(os.path.join(scen, name + ' mcp', 'gamestate.xml')), r
        if fix:     # a change again (the original still holds the first one in memory), now for the in-place save
            v = all_issues(c, name)
            fix = next((i for k in order for i in v['issues'] if i.get('fix_kind') == k), None)
            if fix:
                assert c.call('apply_fix', scenario=name, list_id=v['list_id'], issue=fix['index'], choice=int(fix['fix_kind'] == 'evreg'))['unsaved']
            if other in installed:     # switching game with unsaved changes: refused, in English
                assert 'unsaved changes' in c.call('scenario_summary', ok=False, game=other, scenario=name)
        c.call('save_scenario', ok=False, scenario=name, mode='in_place')                  # no confirm
        loaded.append(name)
        c.call('save_scenario', ok=False, scenario=name, mode='in_place', confirm=True)    # open in the GUI
        loaded.clear()
        r = c.call('save_scenario', scenario=name, mode='in_place', confirm=True, ignore_pack=True)
        if r.get('needs_choice'):        # shared ScenarioDefaults changed: here they are the scratch copy
            r = c.call('save_scenario', scenario=name, mode='in_place', confirm=True, ignore_pack=True, defaults_mode='defaults')
        assert not (r.get('needs_choice') or r.get('needs_fit')), r
        c.call('save_scenario', scenario=name, mode='discard')
        print('save/guards: ok (%d calls answered as jobs, biggest reply %d characters)' % (len(c.jobs), c.biggest))
    finally:
        try:
            c.close()
        finally:
            log.close()
    # stdin closed while a long call runs: the server finishes it before exiting (convert to scratch, regionpack untouched)
    if other in installed:
        c2 = Client(cmd, env, open(os.path.join(scratch, 'server2.log'), 'wb'))
        c2.request('initialize', {'protocolVersion': '2025-06-18'})
        r = c2.request('tools/call', {'name': 'convert_scenario', 'arguments': {'scenario': name, 'out_name': 'EOF test', 'regionpack': 'no'}})
        assert r['result']['content'][0]['text'].startswith('{"job": '), r
        t0 = time.time()
        code = c2.close(timeout=900)
        rep = os.path.join(root, 'backup', 'conversiones')
        assert code == 0 and os.path.isdir(rep) and os.listdir(rep), 'conversion cut off at EOF (code %s)' % code
        assert os.path.exists(os.path.join(out, other, 'EOF test', 'gamestate.xml'))
        print('EOF during a job: ok (server finished the conversion %.0f s after stdin closed, report written)' % (time.time() - t0))
    t0 = time.time()
    after = tree_state(*real)
    diff = sorted(set(before) ^ set(after)) + sorted(k for k in before if k in after and before[k] != after[k])
    assert not diff, 'changed in the game folders: %s' % diff[:10]
    print('game folders untouched, file by file: ok (%.0f s)' % (time.time() - t0))
    return 0


if __name__ == '__main__':
    sys.exit(main())
