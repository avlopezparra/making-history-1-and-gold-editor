"""In-game test of a scenario's events: plays N turns headless and reports freezes.

Runs the game's own headless core (bin/console.exe, driven by mh_console.Console) - no window, no Steam, the GUI game
is never touched. It hosts a single-player game of the scenario, takes one nation, ends turns with the CLI and answers
every window of that nation in the GUI's order - notices, event decisions, treaty votes - (rotating through the
choices; --pick 2 starts each window on its 2nd choice, so a second run covers the other branches), like the user
would. console.exe cannot type accented letters, so a choice label that has them is copied into the answer from the
choice object itself (CLI 'copy property'); the event builder (scenario_events) writes ASCII-only labels since 4.4. report.json 'fired' lists every event window that came up (any nation: turn, choice taken). Everything the game prints (CLI answers + its debug log) is saved.

The scenario must be installed (system/ or user/ scenarios of the game). The game autosaves while it plays (Gold into
<install>\\Output Files\\Saves\\<profile>\\, MH1 into %ProgramData%\\Muzzy Lane Software\\Output Files\\Saves\\<profile>\\,
as the registry's OutputFilesDirectory says): SaveGuard renames every such Saves folder aside before console.exe starts
and renames it back afterwards (the user's saves stay byte-identical; what the test wrote goes to <out>\\game_saves_N).
A run refuses to start while a folder is still set aside (another test running, or a killed one: --restore-saves).

Usage:
  python event_ingame_test.py --game mh1 --scenario "The Politics of Appeasement" --nation Germany --turns 3
      [--content-pack "Modern Europe"] [--turn-timeout 600] [--probe-timeout 300] [--turn-limit 30] [--out DIR] [--dbwin] [--pick 2]
      [--watch "controller Corsica"] ...   (a check read at the start of every turn)
      [--check "owner Bavaria = Germany"] [--check "war Germany France"] [--check "gov Germany = Fascist"] ...
      [--cli "show wars {game} all"] ...   (extra CLI lines run after the last turn; {game} {gs} {data} {player})
  Exit code: 0 ok, 1 freeze/crash/load failure, 2 a --check failed.
  Checks: owner|controller <region> = <country>, war|nowar <a> <b> (opposite sides of a running war; a side may be an
  alliance),relation <a> <b> >= <n>, trade <a> <b> = <state>,
  gov <country> = <type>, research <country> <project> = RESEARCH_COMPLETED, player|country <country> <prop> = <v>,
  resource <country> <Oil|Coal|Food|...> >= <n>, units <region> (true when any unit is there), ally <a> <b> (same
  alliance), fired <decision label> [= DECISION_ANSWERED] (state of its latest window), count <decision label> [>= n]
  (how many windows of that type fired: repeat events). Names with spaces go in double quotes inside the check.

  Output (default D:\\Claude\\scratch_evtest\\run_<stamp>\\): console.log (everything console.exe printed: CLI answers
  and the game's full debug log, with 'action logging on' every action each nation receives), report.json (turn
  timings, decisions answered, freeze details, check results). --dbwin also records the OutputDebugString channel
  (game_log.py, juego_<stamp>.log): the same lines, but each message then waits for the listener (load 93 s vs 8 s).

Timings seen (MH1 and Gold, The Politics of Appeasement, Germany): load 7-13 s, turns 1-2 ~6 s each, turn 3 ~= the
turn limit (console.exe only re-checks "all players ready" on the turn timer from there on; with no limit turn 3
never ended, see main), whole 3-turn run ~2 min.

How a freeze shows up: after 'action ActEndTurn' the log normally reads "End turn ready for turn N since all players
are ready" -> "Start server end of turn processing for turn N" -> "Starting turn N+1". "...since we ran out of time"
instead means a decision nobody answered got its default answer from the turn limit: report.json flags that turn
'ended_by_time_limit' (in the GUI with no limit that is a frozen turn), and 'defaulted' lists our own windows the
game closed that way ("Player decision <nation> X selected default choice Y"). The limit is off while we answer. If "Starting turn N+1" does not come within
--turn-timeout, report.json 'freeze' holds: kind ('turn' = the CLI answers but the turn does not advance;
'decision' = one of our decisions stays open after being answered, or has no choices; 'unresponsive' = the CLI
stopped answering and console.exe printed nothing for --probe-timeout s (default 300: a big scenario's turn keeps it busy
for minutes, printing its log); 'crash' = console.exe exited), the last end-of-turn phase reached, every nation's open decisions
and the game's unanswered PlayerDecisions (what CGameState::AreDecisionsPending waits for), GameState flags, the last
level-1 (error) log lines and the last event/decision/treaty log lines. A scenario that fails to load gives kind
'load' with game_log_report's explanation.

Effect helpers (Harness methods, one CLI read each; for --check or from Python):
  region_owner(r) / region_controller(r), at_war(a, b), relation(a, b), trade_relation(a, b), gov_type(c),
  research_state(c, project), units_in_region(r), resource(c, name) (stockpile), player_value(c, prop) (any
  PlayerData property), country_value(c, prop) (any Country property), pending_decisions() (every nation's).
"""
import argparse
import datetime
import json
import os
import re
import shutil
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ai_player       # noqa: E402
import gamepaths       # noqa: E402
import game_log        # noqa: E402
import game_log_report  # noqa: E402
from mh_console import Console  # noqa: E402

SCRATCH = r'D:\Claude\scratch_evtest'
PHASES = ('End turn ready for turn', 'NotifyEndTurnStarted', 'Start server end of turn processing', 'Starting turn')
EVENTISH = re.compile(r'Event|Decision|Treaty|PlayerGen|Can\'t find player|unable to find player', re.I)


class Synced:
    """Every command's answer is consumed by that command. console.exe queues what we type while it is busy (a long end
    of turn) and answers later: a probe left behind at 'Starting turn', or a 'set property' that timed out, used to
    leave its prompt pending, so the next reads returned the previous command's answer (1-2 behind). Each answer ends
    with one new prompt row ('\\n>', also when a log line is then printed on it): 'pending' counts typed commands
    whose prompt has not come back, and cmd() waits for them before typing."""
    pending = 0
    _seen = 0

    def send(self, line, delay=0.02):
        super().send(line, delay)
        self.pending += 1

    def poll_output(self):
        new = super().poll_output()
        n = self._text.count('\n>', self._seen)
        self._seen = max(self._seen, len(self._text) - 1)   # a '\n' at the end may pair with the next read's '>'
        self.pending = max(0, self.pending - n)
        return new

    def cmd(self, line, timeout=30.0, delay=0.04):
        t = time.time()
        self.poll_output()
        while self.pending and time.time() - t < timeout:
            if self.proc.poll() is not None:
                raise RuntimeError('console.exe exited (%s)' % self.proc.returncode)
            time.sleep(0.3)
            self.poll_output()
        # shortcut: resync by forgetting what never answered in 'timeout' s; the next read may then still be stale
        self.pending = 0
        return super().cmd(line, timeout, delay)


class SyncConsole(Synced, Console):
    pass


def value_of(line):
    """Value column of a 'Property: NNN name type subtype value' line (fixed columns, as ai_player.Bot.show)."""
    m = ai_player.PROP.search(line)
    return m.group(1)[56:].strip() if m else None


HOLD = '.evtest_hold'


def save_dirs():
    """Every Saves folder either game may autosave into: the registry's OutputFilesDirectory (all hives, VirtualStore
    too) plus the defaults (<install>\\Output Files, %ProgramData%\\Muzzy Lane Software[\\Making History Gold])."""
    roots = []
    try:
        import winreg
        for sub in gamepaths.REG_KEYS.values():
            for hive, base in ((winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\WOW6432Node'), (winreg.HKEY_LOCAL_MACHINE, 'SOFTWARE'),
                               (winreg.HKEY_CURRENT_USER, 'Software'),
                               (winreg.HKEY_CURRENT_USER, r'Software\Classes\VirtualStore\MACHINE\SOFTWARE\WOW6432Node')):
                try:
                    with winreg.OpenKey(hive, base + '\\Muzzy Lane Software\\' + sub) as k:
                        roots.append(winreg.QueryValueEx(k, 'OutputFilesDirectory')[0])
                except OSError:
                    pass
    except ImportError:
        pass
    pd = os.path.join(os.environ.get('PROGRAMDATA', r'C:\ProgramData'), 'Muzzy Lane Software')
    roots += [os.path.join(g['path'], 'Output Files') for g in gamepaths.GAMES.values() if g.get('path')]
    roots += [os.path.join(pd, 'Output Files'), os.path.join(pd, 'Making History Gold', 'Output Files')]
    out = {}
    for r in roots:     # keep the folder's own spelling (a rename back must not change its case)
        d = os.path.join(os.path.normpath(r.rstrip('\\/')), 'Saves')
        out.setdefault(os.path.normcase(d), d)
    return list(out.values())


def _tree(d):
    """{relative path: (size, mtime_ns)} of every file under d (a rename keeps both)."""
    out = {}
    for root, _, files in os.walk(d):
        for f in files:
            st = os.stat(os.path.join(root, f))
            out[os.path.relpath(os.path.join(root, f), d)] = (st.st_size, st.st_mtime_ns)
    return out


class SaveGuard:
    """Keeps the user's saves and autosaves out of the test's reach: every Saves folder is renamed to Saves.evtest_hold
    (same volume: no copy, nothing rewritten), the game autosaves into a fresh folder, and on exit that folder is moved
    to <out>\\game_saves_N and the user's is renamed back, then compared file by file (size + mtime)."""

    def __init__(self, out_dir):
        self.out_dir, self.moved = out_dir, []

    def __enter__(self):
        dirs = save_dirs()
        held = [d + HOLD for d in dirs if os.path.exists(d + HOLD)]
        if held:
            raise RuntimeError('saves still set aside by another test (or a killed one): %s. If no test is running, '
                               'run event_ingame_test.py --restore-saves' % ', '.join(held))
        try:
            for d in dirs:
                if os.path.isdir(d):
                    tree = _tree(d)
                    os.rename(d, d + HOLD)      # fails while the game has a save open: then nothing runs
                    self.moved.append((d, tree))
                else:
                    self.moved.append((d, None))    # absent: a folder the game creates is moved out afterwards
        except OSError as e:
            self.restore()
            raise RuntimeError('cannot set the saves aside (is Making History running?): %s' % e)
        return self

    def restore(self):
        bad = []
        for i, (d, tree) in enumerate(self.moved):
            if os.path.exists(d):       # what the test's game wrote (autosave): evidence in the run folder
                shutil.move(d, os.path.join(self.out_dir, 'game_saves_%d' % i))
            if tree is not None:
                os.rename(d + HOLD, d)
                if _tree(d) != tree:
                    bad.append(d)
        self.moved = []
        if bad:
            raise RuntimeError('saves changed during the test: %s' % ', '.join(bad))

    def __exit__(self, *exc):
        self.restore()


def restore_saves():
    """--restore-saves: puts back folders a killed run left set aside (its fresh Saves goes to the scratch folder)."""
    os.makedirs(SCRATCH, exist_ok=True)
    for d in save_dirs():
        if os.path.exists(d + HOLD):
            if os.path.exists(d):
                shutil.move(d, os.path.join(SCRATCH, 'leftover_saves_%s' % datetime.datetime.now().strftime('%Y%m%d-%H%M%S%f')))
            os.rename(d + HOLD, d)
            print('restored', d)


class Harness(ai_player.Bot):
    """ai_player.Bot (its popup reading/answering and object readers) on a console.exe that hosts the game itself."""

    def __init__(self, game, out_dir, log=None):
        self.cfg = {'game': game}
        self.log = log or (lambda kind, data: print('[%s] %s' % (kind, json.dumps(data, ensure_ascii=False)), flush=True))
        os.makedirs(out_dir, exist_ok=True)
        self.out_dir = out_dir
        self.con = SyncConsole(gamepaths.GAMES[game]['path'], os.path.join(out_dir, 'console.log'))
        self.lock = threading.RLock()
        self.picks = {}         # decision type label -> how many times answered (choice rotation)
        self.answered = []
        self.timed_out = False
        self.defaulted = []
        self.turn_limit = 0
        self.pick_offset = 0     # --pick: which choice each window gets first (0 = the first)
        self.probe_quiet = 300   # --probe-timeout: silent seconds before a busy end of turn counts as 'unresponsive'

    # --- starting -----------------------------------------------------------------------------------------
    def start(self, scenario, nation, content_pack='Modern Europe'):
        c = self.con
        if not c.wait_ready():
            raise RuntimeError('console.exe did not start')
        c.enable_dev_mode()
        c.enable_dispatch()         # Bot.send_action (popup answers) sends objects through 'action ActPauseGame <id>'
        c.cmd('action logging on')  # the log then shows every action an avatar receives (who did what, in order)
        quiet = time.time()
        while time.time() - quiet < 3:      # typing while it still lists scenarios garbles the line ('initnetwork')
            if c.poll_output():
                quiet = time.time()
            time.sleep(0.5)
        mark = len(c._text)
        c.cmd('init network')
        m = self.wait_text(r'Session ID for this Driver: (\d+)', mark, 60)
        if not m:
            port = re.search(r'failed to listen to port (\d+)', c._text[mark:])
            raise RuntimeError('init network failed' + (
                ': el puerto UDP %s lo está usando otro Making History o console.exe (¿otra prueba en curso?). '
                'Ciérralo o espera a que termine y vuelve a intentarlo.' % port.group(1) if port else ''))
        session = int(m.group(1))
        t = time.time()
        mark = len(c._text)
        c.cmd('create game "%s" "%s" EvTest' % (content_pack, scenario), timeout=600)
        # from 'mark': the error line is usually already printed when cmd() returns
        m = self.wait_text(r'Created game with object ID (\d+) and game ID (\d+)|Error creating game', mark, 600)
        if not m or not m.group(1):
            raise LoadError(game_log_report.analyze(os.path.join(self.out_dir, 'console.log')))
        self.load_seconds = round(time.time() - t, 1)
        self.game, gid = int(m.group(1)), int(m.group(2))
        self.cfg['country'], self.scenario = nation, scenario
        c.cmd('action ActJoinGame %d "%s" "Tester" %d false' % (gid, nation, session))
        c.cmd('action ActReadyToStartGame')
        mark = len(c._text)
        c.cmd('start %d' % gid)
        if not self.wait_text(r'Starting turn 1\b', mark, 120):
            raise RuntimeError('the game did not start (is %s a playable nation?)' % nation)
        self.gs = self.obj_id(self.prop(self.game, 'objGameState'))
        self.data = self.obj_id(self.country_value(nation, 'objPlayerData'))
        if self.data < 0:
            raise RuntimeError('%s is not a playable nation of this scenario' % nation)
        self.driver = next(o for o in self.show(0)[1].get('objAllObjects', []) if self.show(o)[0].get('__type') == 'Driver')
        ns = re.search(r'NS: (\d+)', c.cmd('show object %d' % self.data))
        c.set_create_namespace(int(ns.group(1)))    # 'create' must know the scenario's action types
        self.log('started', {'game': self.game, 'gamestate': self.gs, 'playerdata': self.data,
                             'load_seconds': self.load_seconds})

    def _data(self):            # Bot reads our PlayerData through the avatar; we already know it
        return self.data

    def player(self):           # our Player object (treaty list, bTurnEnded)
        if getattr(self, '_pid', -1) < 0:
            self._pid = self.obj_id(self.prop(self.data, 'objPlayer'))
        return self._pid

    # --- reading ----------------------------------------------------------------------------------------
    def prop(self, oid, name):
        """Value text of one property of an object ('Object: 123' for object refs)."""
        return self._value(self.con.cmd('dump property %d %s' % (oid, name)), name) or ''

    @staticmethod
    def _value(out, prop):
        # the console cuts property names to 22 characters ('strAITreatyEvalListNam', b56_mh1/console.log:18828)
        line = next((l for l in out.splitlines() if re.search(r'Property: \d{3} %s\s' % re.escape(prop[:22]), l)), None)
        return value_of(line) if line else None

    def _dump(self, kind, name, prop):
        return self._value(self.con.cmd('dump %s "%s" %s' % (kind, name, prop)), prop)

    def country_value(self, country, prop):
        return self._dump('country', country, prop)

    def region_value(self, region, prop):
        return self._dump('region', region, prop)

    def region_owner(self, region):
        return self.region_value(region, 'strOwner')

    def region_controller(self, region):
        return self.region_value(region, 'strController')

    def gov_type(self, country):
        return self.country_value(country, 'strGovType')

    def player_value(self, country, prop):
        """Any PlayerData property of a nation (money, resources, research...)."""
        return self.prop(self.obj_id(self.country_value(country, 'objPlayerData') or ''), prop)

    def resource(self, country, name):
        """Stock of a resource (Oil, Coal, Food, Consumer, Armaments, Money...) from the Resource Table that
        'dump country' prints after the country's properties."""
        m = re.search(r'Resource:\s+%s\s+Raw Material:.*?Amount:\s+(-?\d+)' % re.escape(name),
                      self.con.cmd('dump country "%s"' % country, timeout=60))
        return int(m.group(1)) if m else None

    def turn(self):
        v = self.prop(self.gs, 'nCurrentTurn')
        return int(v) if v.lstrip('-').isdigit() else None

    WAR_RE = re.compile(r'State (\d+) - (.+?)\s{2,}\S+\s+\(AID:\s*(-?\d+)\).*?vs\.\s+(.+?)\s{2,}\S+\s+\(AID:\s*(-?\d+)\)')

    def wars(self):
        """[(state, side A, its AID, side B, its AID)] from 'show wars'; a side is a country (AID -1) or an alliance."""
        out = self.con.cmd('show wars %d all' % self.game)
        return [(m.group(1), m.group(2).strip(), m.group(3), m.group(4).strip(), m.group(5)) for m in self.WAR_RE.finditer(out)]

    def at_war(self, a, b):
        """a and b on opposite sides of a running war. A side is a country or a whole alliance (its AID): every member is at
        war, as in the game (Crusades: «Byzantine alliance» vs Rum, so Byzantium-Rum). 'show wars all' also lists finished
        wars: only State 0 is a running war (a peace leaves State 1, seen in game)."""
        aid = {}

        def on(c, name, al):
            if c == name:
                return True
            if al == '-1':
                return False
            if c not in aid:
                aid[c] = self.alliance_id(c)
            return aid[c] == al
        return any(st == '0' and ((on(a, x, xa) and on(b, y, ya)) or (on(a, y, ya) and on(b, x, xa)))
                   for st, x, xa, y, ya in self.wars())

    def relation(self, a, b):
        m = re.search(r'^\s+%s\s+(\d+)\s*$' % re.escape(b),
                      self.con.cmd('show diplomatic relations %d "%s"' % (self.game, a), timeout=60), re.M)
        return int(m.group(1)) if m else None

    def trade_relation(self, a, b):
        out = self.con.cmd('show trade relations %d "%s" "%s"' % (self.game, a, b))
        m = re.search(r'Relations:\s+(\w+)', out)       # Normal / Embargoed ... (the game's own report)
        return m.group(1) if m else None

    def research_state(self, country, project):
        gov = self.obj_id(self.player_value(country, 'objGovData'))
        rs = self.obj_id(self.prop(gov, 'objResearchState'))
        names = self.con.cmd('dump property %d objResearchProjectStates strProjectName' % rs)
        states = self.con.cmd('dump property %d objResearchProjectStates eResearchState' % rs)
        idx = {m.group(1): m.group(2).strip() for m in re.finditer(r'=>\s+(\d+)\] strProjectName : (.+)', names)}
        st = {m.group(1): m.group(2).strip() for m in re.finditer(r'=>\s+(\d+)\] eResearchState : (\S+)', states)}
        return next((st.get(o) for o, n in idx.items() if n == project), None)

    def alliance_id(self, country):
        """objAllianceRef is a per-country AllianceRef object; its nAllianceID names the alliance ('-1' or '' = none)."""
        r = self.obj_id(self.country_value(country, 'objAllianceRef') or '')
        return (self.prop(r, 'nAllianceID') or '').strip() if r > 0 else ''

    def allied(self, a, b):
        """Same alliance."""
        x, y = self.alliance_id(a), self.alliance_id(b)
        return bool(x) and x == y and x != '-1'

    def fired(self):
        """Every event window that came up so far (any nation), in the game's PlayerDecisionManager order."""
        pdm = self.pdm()
        return [{k: p.get(k) for k in ('strTypeLabel', 'strPlayer', 'nTurn', 'eDecisionState', 'strChoiceSelected')}
                for p in (self.show(d)[0] for d in (self.refs(pdm, 'objDecisions') if pdm > 0 else []))]

    def units_in_region(self, region):
        """[(unit name, owner, unit count)] from the region's objUnitTable (RegionUnitTable)."""
        table = self.obj_id(self.region_value(region, 'objUnitTable') or '')
        out = self.con.cmd('show object %d' % table) if table > 0 else ''
        return [(m.group(2).strip(), m.group(3).strip(), int(m.group(1))) for m in
                re.finditer(r'Unit:.*?Unit Count: (\d+)\s+Name: (.+?)\s+Owner: (.+?)\s+Type:', out)]

    # --- decisions -------------------------------------------------------------------------------------
    def pdm(self):
        """The game's PlayerDecisionManager (event windows). 'dump property' can't name it: the console cuts
        property names to 22 characters ('objPlayerDecisionManag')."""
        m = re.search(r'objPlayerDecisionManag\S*\s.*?Object: (\d+)', self.con.cmd('show object %d' % self.game))
        return int(m.group(1)) if m else -1

    def _pick(self, label, opts, ascii_only=False):
        """Next choice in turn (ascii_only: among those console.exe can type: its CLI drops every non-ASCII key, so
        such a label reaches the game cut short and matches no choice). None if there is none."""
        opts = [o for o in opts if o.isascii() or not ascii_only]
        if not opts:
            return None
        n = self.picks.get(label, 0)
        self.picks[label] = n + 1
        return opts[(n + self.pick_offset) % len(opts)]

    def _untypeable(self, pop):
        """Notes the choices console.exe cannot type (report.json 'decisions'); a problem when none can be typed."""
        bad = [o for o in pop['choices'] if not o.isascii()]
        if bad:
            pop['untypeable'] = bad
        if pop['picked'] is not None:
            return []
        pop['problem'] = 'choice labels have non-ASCII characters (accents): console.exe cannot type them'
        self.answered.append(pop)
        self.log('decision', pop)
        return [pop]

    def _send_choice(self, def_name, values, key_prop, key, src, src_prop):
        """send_action with key_prop = key. console.exe cannot type a non-ASCII key (á, ñ...), so then the game
        copies it into the action from the choice object itself (CLI 'copy property')."""
        if key.isascii():
            return self.send_action(def_name, dict(values, **{key_prop: key}))
        avatar = self.obj_id(self.show(self.driver)[0].get('objMyAvatar', ''))
        oid = self._new_child(avatar, 'objAvatarActions', def_name) if avatar > 0 else -1
        if oid < 0:
            raise RuntimeError('could not create %s' % def_name)
        self._set(oid, dict(values, strPlayer=self.cfg['country']))
        self.con.cmd('copy property %d %s %d %s' % (oid, key_prop, src, src_prop))
        out = self.con.cmd('action ActPauseGame %d' % oid)   # the dispatcher, as in send_action
        self.log('sent', {'action': def_name, 'values': values, 'copied': [key_prop, src, src_prop]})
        return out

    def answer_open(self):
        """Answers our nation's open windows as the GUI does, each decision with the next choice in turn, and returns
        the ones still open after being answered once (a broken decision: the turn will not end).
        The GUI walks our feedback queue in order (UI2DMERoot objCmdHandleSpecialFeedbackRefs): notices (PopOut) are
        closed with ActToggleFeedbackRead, event windows (PlayerDecision, in the game's PlayerDecisionManager, their
        choices filled in by ActGetPlayerDecision) answered with ActSelectPlayerDecisionChoice, DecisionPoints with
        ActSelectDPChoice. The game refuses an answer whose ref is not the current one ("Current feedback ref X does
        not match desired feedback ref id Y"), so the queue goes strictly in order."""
        stuck = []
        fm = self.obj_id(self.show(self.data)[0].get('objFeedbackRefManager', ''))
        queue = self.obj_id(self.show(fm)[0].get('objRefQueue', '')) if fm > 0 else -1
        done = self.__dict__.setdefault('_refs_done', set())
        tried = self.__dict__.setdefault('_refs_tried', set())
        todo = []
        for r in (self.refs(queue, 'objRefs') if queue > 0 else []):
            if r in done:
                continue
            p = self.show(r)[0]
            if p.get('bHandled') == 'true' or p.get('bRequiresSpecialHandli') != 'true':
                done.add(r)
                continue
            todo.append((int(p.get('nOrderOfAppearance', 0)), r, p))
        for _, r, p in sorted(todo):    # the list is not stored in queue order
            kind, fid, rid = p.get('strFeedbackType'), int(p.get('nFeedbackID', -1)), int(p.get('nID', -1))
            if r in tried:      # we acted on it and it is still the current ref: everything after it waits
                stuck.append({'ref': rid, 'kind': kind, 'id': fid, 'problem': 'still open after it was answered'})
                break
            try:
                if kind == 'PlayerDecision':
                    stuck += self._answer_player_decision(fid, rid)
                elif kind == 'Decision':
                    d = next((d for d in self.refs(self.data, 'objDecisionPoints')
                              if self.show(d)[0].get('nDPID') == str(fid)), None)
                    stuck += self._answer_dp(d, rid) if d else []
                else:               # a notice: the OK button
                    self.send_action('ActToggleFeedbackRead', {'strManagerName': kind, 'nID': fid,
                                                                'nFeedbackRefID': rid, 'bRead': True})
            except RuntimeError as e:   # 'create' refused while the server is busy (end of turn): next time
                self.log('retry', {'ref': rid, 'kind': kind, 'error': str(e)})
                break
            tried.add(r)
            if stuck:
                break
        # DecisionPoints with no ref (none seen so far): every open one holds the turn (AreDecisionsPending)
        closed = self.__dict__.setdefault('_dp_closed', set())
        for d in self.refs(self.data, 'objDecisionPoints'):
            if d not in closed and not stuck:
                stuck += [p for p in self._answer_dp(d, None) if p.get('picked', '') is not None]   # untypeable: reported, not stuck
        return stuck

    def _answer_dp(self, d, ref_id):
        closed = self.__dict__.setdefault('_dp_closed', set())
        answered = self.__dict__.setdefault('_dp_answered', set())
        p = self.show(d)[0]
        if p.get('eDecisionState') != 'DECISION_OPEN':
            closed.add(d)
            return []
        label = self.fixed(self.obj_id(p.get('objDPRef', ''))).get('strTypeLabel', '')
        pop = {'id': p.get('nDPID'), 'title': p.get('strTitle'), 'type': label}
        if d in answered:
            return [dict(pop, problem='still open after it was answered')]
        keys = {}
        for c in self.refs(d, 'objDisplayChoices'):
            keys.setdefault(self.fixed(c).get('strKey'), c)
        opts = [o for o in keys if o]
        if not opts:
            return [dict(pop, problem='no choices')]
        # shortcut: with no ref (none seen so far) answer_popup types the key, so only ASCII keys; copy it like below if one shows up
        pop.update(turn=getattr(self, '_turn', None), choices=opts, picked=self._pick(label, opts, ref_id is None))
        if ref_id is None and self._untypeable(pop):
            closed.add(d)       # already reported; left to its default, it must not hold the other windows
            return [pop]
        if ref_id is None:
            self.answer_popup(pop['id'], pop['picked'])
        else:
            self._send_choice('ActSelectDPChoice', {'nDPID': int(pop['id']), 'nFeedbackRefID': ref_id},
                              'strChoiceKey', pop['picked'], keys[pop['picked']], 'strKey')
        answered.add(d)
        self.answered.append(pop)
        self.log('decision', pop)
        return []

    def _answer_player_decision(self, did, ref_id):
        pdm = self.__dict__.get('_pdm') or self.__dict__.setdefault('_pdm', self.pdm())
        # nID -> object of every window read so far: rereading the whole list per window took ~4 min a turn with 130 windows
        ids = self.__dict__.setdefault('_pd_ids', {})
        if did not in ids:
            for d in self.refs(pdm, 'objDecisions'):
                if d not in ids.values():
                    n = self.show(d)[0].get('nID')
                    if n is not None and n.isdigit():
                        ids[int(n)] = d
                    if did in ids:
                        break
        d = ids.get(did)
        if d is None:
            return [{'id': did, 'problem': 'PlayerDecision not found'}]
        self.send_action('ActGetPlayerDecision', {'nDecisionID': did})     # the window asks: fills objChoices
        p = self.show(d)[0]
        pop = {'id': did, 'type': p.get('strTypeLabel'), 'turn': getattr(self, '_turn', None)}
        if p.get('eDecisionState') != 'DECISION_OPEN':
            return []
        labels = {}
        for c in self.refs(d, 'objChoices'):
            labels.setdefault(self.show(c)[0].get('strLabel'), c)
        opts = [o for o in labels if o]
        if not opts:
            return [dict(pop, problem='no choices')]
        pop.update(choices=opts, picked=self._pick(pop['type'], opts))
        self._send_choice('ActSelectPlayerDecisionChoice', {'nFeedbackRefID': ref_id, 'nDecisionID': did},
                          'strChoiceLabel', pop['picked'], labels[pop['picked']], 'strLabel')
        state = self.show(d)[0]
        pop['selected'] = state.get('strChoiceSelected')
        self.answered.append(pop)
        self.log('decision', pop)
        if state.get('eDecisionState') == 'DECISION_OPEN':
            return [dict(pop, problem='still open after it was answered')]
        return []

    def pending_decisions(self):
        """What holds the turn: CGameState::UpdateState only ends it when AreDecisionsPending is false, i.e. no
        nation (CPU ones too) has a DecisionPoint in DECISION_OPEN and the game's PlayerDecisionManager has no
        unanswered PlayerDecision (game.dll 0x100cc2e0). ~1 s per nation: only used for freeze reports."""
        pdm = self.pdm()
        out = {'player_decisions': [p for p in ({k: v for k, v in self.show(d)[0].items() if v and '\n' not in v}
                                                for d in (self.refs(pdm, 'objDecisions') if pdm > 0 else []))
                                    if p.get('eDecisionState') == 'DECISION_OPEN'],
               'open_decision_points': []}
        datas = re.findall(r'objData : Object: (\d+)', self.con.cmd('dump property %d objPlayers objData' % self.gs,
                                                                     timeout=120))
        for data in map(int, datas):
            st = self.con.cmd('dump property %d objDecisionPoints eDecisionState' % data)
            for m in re.finditer(r'=>\s+(\d+)\] eDecisionState : DECISION_OPEN', st):
                p = self.show(int(m.group(1)))[0]
                out['open_decision_points'].append({
                    'owner': self.prop(data, 'strOwner'), 'id': p.get('nDPID'), 'title': p.get('strTitle'),
                    'type': self.fixed(self.obj_id(p.get('objDPRef', ''))).get('strTypeLabel'),
                    'choices': [self.fixed(c).get('strKey') for c in self.refs(int(m.group(1)), 'objDisplayChoices')]})
        return out

    # --- turns -----------------------------------------------------------------------------------------
    def wait_text(self, pattern, start, timeout):
        """Waits for 'pattern' in the game's output from text offset 'start' (no race with lines printed while
        the previous command returned). Returns the match or None."""
        t = time.time()
        while time.time() - t < timeout:
            self.con.poll_output()
            m = re.search(pattern, self.con._text[start:])
            if m:
                return m
            if self.con.proc.poll() is not None:
                return None
            time.sleep(0.5)
        return None

    def end_turn(self, timeout=600, probe_every=20):
        """Answers our decisions, ends the turn and waits for the next. Returns (seconds, None) or (seconds, freeze)."""
        n = self.turn()
        for _ in range(3):      # a garbled CLI echo under load ('mp property ...') gives no turn: ask again
            if n is not None:
                break
            time.sleep(1)
            n = self.turn()
        if n is None:
            n = getattr(self, '_turn', None)
            n = n + 1 if n is not None else None    # the previous end_turn reached the next turn
        self._turn = n
        if n is None:
            return 0, self.freeze('unresponsive', None, len(self.con._text))
        # mark first: with a turn limit the turn can end while we answer (evtest 12-04 «turn 5 -> FREEZE» while the game reached turn 30)
        mark = len(self.con._text)
        self.con.cmd('action ActReadyForTurn')     # as the GUI client does on each new turn (repeats are harmless)
        # reading the queue takes longer than a 30 s limit on busy turns: the limit would close our windows with
        # their defaults while we answer them (evtest 12-04), so it is off until we end the turn
        if self.turn_limit:
            self.con.cmd('set property %d nTurnTimeLimit 0' % self.gs)
        stuck = self.answer_open()
        t = time.time()
        # end first, then restore the limit: restored first, the time already spent (> limit) ended the turn at once,
        # console.exe ran the queued ActEndTurn after that end-of-turn processing, so it ended the NEXT turn before
        # we answered it (turns skipped, our windows closed with their defaults; evtest 12-04)
        self.con.cmd('action ActEndTurn')
        if self.turn_limit:
            self.con.cmd('set property %d nTurnTimeLimit %d' % (self.gs, self.turn_limit))
        last_probe = time.time()
        while time.time() - t < timeout:
            if self.wait_text(r'Starting turn %d\b' % (n + 1), mark, 2):
                # hold the new turn at once (no limit until we have answered it)
                self.con.cmd('action ActReadyForTurn')
                if self.turn_limit:
                    self.con.cmd('set property %d nTurnTimeLimit 0' % self.gs)
                # "ran out of time": the turn limit made the game pick the default answer of a pending decision
                self.timed_out = 'since we ran out of time' in self.con._text[mark:]
                # our event windows the game closed itself with their default (unanswered by the time limit)
                self.defaulted = re.findall(r'Player decision %s (\S+) \d+ selected default choice (\S+)'
                                            % re.escape(self.cfg['country']), self.con._text[mark:])
                return round(time.time() - t, 1), None
            if self.con.proc.poll() is not None:
                return round(time.time() - t, 1), self.freeze('crash', n, mark)
            if time.time() - last_probe > probe_every:
                if not self._cli_alive(self.probe_quiet, t + timeout):
                    return round(time.time() - t, 1), self.freeze('unresponsive', n, mark, detail=(
                        'console.exe neither answered the CLI nor printed anything for %d s (--probe-timeout; a big scenario '
                        'still processing the turn keeps printing its log)' % self.probe_quiet))
                last_probe = time.time()
                if re.search(r'Starting turn %d\b' % (n + 1), self.con._text[mark:]):
                    continue        # it came while we probed: the top of the loop takes it
                before = len(self.answered)
                stuck = self.answer_open()      # a decision that appeared after we ended the turn
                if len(self.answered) > before and 'End turn ready for turn %d' % n not in self.con._text[mark:]:
                    self.con.cmd('action ActEndTurn')
        return round(time.time() - t, 1), self.freeze('decision' if stuck else 'turn', n, mark, stuck)

    def _cli_alive(self, quiet, deadline):
        """Probe while waiting for the next turn: True when the CLI answers. A big scenario's end of turn keeps console.exe
        busy for minutes (Crusades 1095, 231 nations, Gold: the old fixed 60 s probe called that 'unresponsive'); while it
        keeps printing its log it is busy, not hung. False only after 'quiet' s with no answer and no output at all.
        Past 'deadline' (the turn timeout) True: the caller reports a 'turn' freeze."""
        c = self.con
        c.poll_output()
        start = len(c._text)
        if not c.pending:       # one still unanswered (a timed-out 'set property') is the probe already
            c.send('dump property %d nCurrentTurn' % self.gs, 0.04)
        want = c.pending - 1    # one answer back = alive; the rest is consumed by the next cmd()
        seen, last = start, time.time()
        while time.time() < deadline:
            c.poll_output()
            if c.pending <= want or 'Starting turn' in c._text[start:] or c.proc.poll() is not None:
                return True
            if len(c._text) > seen:
                seen, last = len(c._text), time.time()
            elif time.time() - last > quiet:
                return False
            time.sleep(0.5)
        return True

    def freeze(self, kind, turn, mark, stuck=(), detail=None):
        text = self.con._text[mark:]
        lines = text.splitlines()
        phase = next((p for p in reversed(PHASES) if p in text), None)
        info = {'kind': kind, 'turn': turn, 'last_phase': phase, 'stuck_decisions': list(stuck),
                'errors': [l.split('::', 1)[-1].strip() for l in lines if re.search(r' - 1::', l)
                           and not any(x in l for x in game_log_report.NOISE)][-15:],
                'event_lines': [l.split('::', 1)[-1].strip() for l in lines if EVENTISH.search(l)
                                and 'Property:' not in l and not l.startswith('>')][-15:]}
        if detail:
            info['detail'] = detail
        if kind in ('turn', 'decision'):
            try:     # a hung game may not answer: the log lines above still tell the story
                info['gamestate'] = {k: self.prop(self.gs, k) for k in (
                    'dateCurrent', 'nTurnTimeLimit', 'bEndTurnReady', 'bEndOfTurnProcessing', 'bEOTOrAIProcessing')}
                info['pending'] = self.pending_decisions()
            except Exception as e:
                info['pending'] = 'unreadable: %s' % e
        self.log('freeze', info)
        return info

    def close(self):
        self.con.close()        # 'quit', then kill: only our own console.exe (it is also in a kill-on-close job)
        self.con.proc.wait(30)  # gone for real before SaveGuard moves the folder it autosaved into


class LoadError(Exception):
    pass


def run_check(h, spec):
    """'owner Bavaria = Germany', 'war Germany France', 'nowar A B', 'relation A B >= 600', 'trade A B = X',
    'gov Germany = Fascist', 'research Germany <project> = RESEARCH_COMPLETED', 'player Germany <prop> = v',
    'country Germany <prop> = v', 'ally A B', 'fired <label> [= DECISION_ANSWERED]' (state of its latest window,
    None if it never fired), 'count <label> [>= n]' (how many windows of that type fired). Names with spaces go in
    double quotes."""
    import shlex
    w = shlex.split(spec)
    op = next((x for x in ('>=', '<=', '!=', '=', '>', '<') if x in w), None)
    args, want = (w[:w.index(op)], ' '.join(w[w.index(op) + 1:])) if op else (w, None)
    k, a = args[0], args[1:]
    # after the last turn main() reads the windows once (_fired): each read is minutes with a few hundred of them
    mine = lambda: [f for f in (getattr(h, '_fired', None) or h.fired()) if f.get('strTypeLabel') == a[0]]     # noqa: E731
    got = {'ally': lambda: h.allied(a[0], a[1]), 'count': lambda: len(mine()),
           'fired': lambda: (mine() or [{}])[-1].get('eDecisionState'),
           'owner': lambda: h.region_owner(a[0]), 'controller': lambda: h.region_controller(a[0]),
           'war': lambda: h.at_war(a[0], a[1]), 'nowar': lambda: not h.at_war(a[0], a[1]),
           'relation': lambda: h.relation(a[0], a[1]), 'trade': lambda: h.trade_relation(a[0], a[1]),
           'gov': lambda: h.gov_type(a[0]), 'research': lambda: h.research_state(a[0], a[1]),
           'player': lambda: h.player_value(a[0], a[1]), 'country': lambda: h.country_value(a[0], a[1]),
           'units': lambda: h.units_in_region(a[0]), 'resource': lambda: h.resource(a[0], a[1])}[k]()
    if op is None:
        ok = bool(got)
    elif op in ('=', '!='):
        ok = (str(got) == want) == (op == '=')
    else:
        try:
            g, v = float(got), float(want)
            ok = {'>=': g >= v, '<=': g <= v, '>': g > v, '<': g < v}[op]
        except (TypeError, ValueError):
            ok = False
    return {'check': spec, 'got': got, 'ok': ok}


def main(argv=None):
    if '--restore-saves' in (sys.argv[1:] if argv is None else argv):
        restore_saves()
        return 0
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--game', choices=('mh1', 'gold'), default='mh1')
    ap.add_argument('--scenario', required=True)
    ap.add_argument('--nation', required=True)
    ap.add_argument('--turns', type=int, default=3)
    ap.add_argument('--content-pack', default='Modern Europe')
    ap.add_argument('--turn-timeout', type=float, default=600)
    ap.add_argument('--probe-timeout', type=float, default=300, help='seconds console.exe may go without answering the CLI '
                    'AND without printing anything before the run reports it unresponsive (output means it is still processing)')
    ap.add_argument('--out')
    ap.add_argument('--dbwin', action='store_true')
    ap.add_argument('--turn-limit', type=int, default=30, help='game turn time limit in seconds (0 = none)')
    ap.add_argument('--pick', type=int, default=1, help='choice each decision window gets first (1 = the first; '
                    'later windows of the same type take the next ones)')
    ap.add_argument('--check', action='append', default=[])
    ap.add_argument('--watch', action='append', default=[], help='a --check read after every turn (report turns[].watch)')
    ap.add_argument('--cli', action='append', default=[])
    a = ap.parse_args(argv)
    out = a.out or os.path.join(SCRATCH, 'run_%s' % datetime.datetime.now().strftime('%Y%m%d-%H%M%S'))
    os.makedirs(out, exist_ok=True)
    stop = threading.Event()
    if a.dbwin:       # also the OutputDebugString channel: same lines as console.log, but each message waits for the
        game_log.LOGS = out      # listener (loading took 93 s instead of 14 s), so it is off by default
        threading.Thread(target=game_log.main, kwargs={'stop': stop}, daemon=True).start()
    report = {'game': a.game, 'scenario': a.scenario, 'nation': a.nation, 'turns': [], 'out': out}
    t0, h, code, guard = time.time(), None, 0, SaveGuard(out)
    try:
        guard.__enter__()       # before console.exe starts: the user's saves are out of its reach
        h = Harness(a.game, out)
        h.pick_offset = a.pick - 1
        h.probe_quiet = a.probe_timeout
        report['pid'] = h.con.proc.pid
        h.start(a.scenario, a.nation, a.content_pack)
        report['load_seconds'] = h.load_seconds
        # Without a turn time limit console.exe's game only re-checks "all players ready" when something nudges
        # CGameState::UpdateState; from turn 3 of Politics of Appeasement nothing did (all players ready, no
        # decision open, yet no end of turn). With a limit the turn timer calls it every tick, the turn ends "since
        # all players are ready", and a decision nobody answers gets its default once the limit passes ("since we
        # ran out of time", flagged per turn). A decision even that can't close still freezes: that is reported.
        h.turn_limit = a.turn_limit
        if a.turn_limit:
            h.con.cmd('set property %d nTurnTimeLimit %d' % (h.gs, a.turn_limit))
        for _ in range(a.turns):
            secs, fr = h.end_turn(a.turn_timeout)
            n = h._turn
            report['turns'].append({'turn': n, 'seconds': secs})
            if not fr and a.watch:          # state at the start of each turn (effects the game may undo later)
                report['turns'][-1]['watch'] = {w['check']: w['got'] for w in (run_check(h, s) for s in a.watch)}
            if not fr and h.timed_out:      # a decision nobody answered (an event's popup, a CPU's broken one)
                report['turns'][-1]['ended_by_time_limit'] = True
            if not fr and h.defaulted:      # our windows we could not answer (GUI without a limit: a stuck turn)
                report['turns'][-1]['defaulted'] = h.defaulted
            print('turn %s -> %s in %.1fs' % (n, n + 1 if not fr else 'FREEZE', secs), flush=True)
            if fr:
                report['freeze'], code = fr, 1
                break
        report['decisions'] = h.answered
        if not report.get('freeze') or report['freeze']['kind'] in ('turn', 'decision'):
            h.con.cmd('set property %d nTurnTimeLimit 0' % h.gs)   # else the limit keeps ending turns while we read
            # every event window that fired (any nation): which events ran, when, and what was chosen
            report['fired'] = h._fired = h.fired()
            report['checks'] = [run_check(h, c) for c in a.check]
            if any(not c['ok'] for c in report['checks']) and not code:
                code = 2
            report['cli'] = {line: h.con.cmd(line.format(game=h.game, gs=h.gs, data=h.data, player=h.player()),
                                             timeout=120)
                             for line in a.cli}
    except LoadError as e:
        report['freeze'], code = {'kind': 'load', 'analysis': e.args[0]}, 1
    except Exception as e:
        import traceback
        report['error'], code = traceback.format_exc(limit=3).strip().splitlines()[-3:], 1
    finally:
        if h:
            h.close()
        try:
            guard.restore()     # console.exe is gone (close kills it): its autosave goes to <out>\game_saves_N
        except Exception as e:
            report['saves_error'], code = str(e), 1
        stop.set()
        report['total_seconds'] = round(time.time() - t0, 1)
        with open(os.path.join(out, 'report.json'), 'w', encoding='utf-8') as f:
            json.dump(report, f, ensure_ascii=False, indent=1)
        print(json.dumps({k: v for k, v in report.items() if k != 'cli'}, ensure_ascii=False, indent=1))
        for line, text in report.get('cli', {}).items():
            print('=====', line, '\n', text)
    return code


def _selftest():
    class Fake:
        def at_war(self, a, b):
            return {a, b} == {'Japan', 'China'}

        def relation(self, a, b):
            return 600

        def region_owner(self, r):
            return 'Germany'

        def allied(self, a, b):
            return {a, b} == {'USSR', 'Ukraine'}

        def fired(self):
            return [{'strTypeLabel': 'MOD_A_Decision', 'eDecisionState': 'DECISION_ANSWERED'},
                    {'strTypeLabel': 'MOD_B_Decision', 'eDecisionState': 'DECISION_ANSWERED'},
                    {'strTypeLabel': 'MOD_B_Decision', 'eDecisionState': 'DECISION_OPEN'}]
    f = Fake()
    assert run_check(f, 'ally Ukraine USSR')['ok'] and not run_check(f, 'ally USSR Poland')['ok']
    assert run_check(f, 'fired MOD_A_Decision = DECISION_ANSWERED')['ok'] and run_check(f, 'fired MOD_B_Decision')['ok']
    assert not run_check(f, 'fired MOD_B_Decision = DECISION_ANSWERED')['ok'] and not run_check(f, 'fired MOD_C')['ok']
    assert run_check(f, 'count MOD_B_Decision = 2')['ok'] and run_check(f, 'count MOD_C = 0')['ok']
    assert not run_check(f, 'count MOD_A_Decision >= 2')['ok']
    long_name = 'LOG:  OM - Info - 7::     Property: 058 strAITreatyEvalListNam String' + ' ' * 27 + \
                'Expansionist_Interventionist_AtWar'     # b56_mh1/console.log:18828: name cut to 22 characters
    assert Harness._value(long_name, 'strAITreatyEvalListName') == 'Expansionist_Interventionist_AtWar'
    assert Harness._value(long_name, 'strAITreatyEval') is None
    assert Harness._value('LOG: x     Property: 111 objAllianceRef         EmbeddedObject  AllianceRef      Object: -1',
                          'objAllianceRef') == 'Object: -1'
    assert run_check(f, 'owner Bavaria = Germany')['ok'] and not run_check(f, 'owner Bavaria = France')['ok']
    assert run_check(f, 'war China Japan')['ok'] and not run_check(f, 'nowar Japan China')['ok']
    assert run_check(f, 'relation A B >= 600')['ok'] and not run_check(f, 'relation A B > 600')['ok']
    h = Harness.__new__(Harness)
    h.game = 1
    # b56_gold/console.log: a finished country war, then a running alliance-vs-alliance and an alliance-vs-country war
    text = '\n'.join([
        'LOG:       Game - 7::        War   1 (OID:  3325) State 1 - Japan               Country    (AID:  -1) (CID:  39) - '
        'Attacker Japan                    vs.     China                Country    (AID:  -1) (CID:  12) - Defender China',
        'LOG:       Game - 7::        War  14 (OID: 50164) State 0 - French Alliance      Alliance   (AID:   5) (CID:  -1) - '
        'Attacker France                   vs.     Soviet Alliance      Alliance   (AID:   4) (CID:  -1) - Defender USSR',
        'LOG:       Game - 7::        War   7 (OID: 50089) State 0 - German Alliance      Alliance   (AID:   3) (CID:  -1) - '
        'Attacker Hungary                  vs.     Czechoslovakia       Country    (AID:  -1) (CID:  18) - Defender Czechoslovakia',
        '>'])
    h.con = type('C', (), {'cmd': lambda self, line, timeout=30: text})()
    members = {'France': '5', 'Belgium': '5', 'USSR': '4', 'Mongolia': '4', 'Germany': '3', 'Hungary': '3', 'Poland': '-1'}
    h.alliance_id = lambda c: members.get(c, '')
    assert h.wars()[0] == ('1', 'Japan', '-1', 'China', '-1') and len(h.wars()) == 3
    assert not h.at_war('China', 'Japan')                                   # State 1: over
    assert h.at_war('USSR', 'France') and h.at_war('Belgium', 'Mongolia')   # members of both alliance sides
    assert h.at_war('Czechoslovakia', 'Germany') and h.at_war('Hungary', 'Czechoslovakia')
    assert not h.at_war('France', 'Belgium') and not h.at_war('Poland', 'USSR') and not h.at_war('Germany', 'France')
    assert run_check(h, 'war "Czechoslovakia" Germany')['ok'] and run_check(h, 'nowar Germany France')['ok']

    class BusyIO:       # console.exe in a long end of turn: prints its log, answers the CLI only after 'answer_at' s
        def __init__(self, answer_at, prints):
            self._text, self.t0, self.answer_at, self.prints = '', time.time(), answer_at, prints
            self.proc = type('P', (), {'poll': lambda self: None})()

        def send(self, line, delay):
            self._text += line + '\n'

        def poll_output(self):
            el = time.time() - self.t0
            if self.prints:
                self._text += 'LOG: AI - 7:: thinking\n'
            if el >= self.answer_at and not self._text.endswith('>'):
                self._text += 'Property: nCurrentTurn 3\n>'

    class Busy(Synced, BusyIO):
        pass

    class LateIO:       # queues what is typed while busy, answers it in order later; 'Starting turn' comes first
        cmd = Console.cmd

        def __init__(self, busy, turn_at):
            self._text, self.queue, self.turn_at = '', [], time.time() + turn_at
            self.busy = time.time() + busy
            self.proc = type('P', (), {'poll': lambda self: None})()

        def send(self, line, delay):
            self.queue.append(line)

        def poll_output(self):
            new = ''
            if self.turn_at and time.time() >= self.turn_at:
                new, self.turn_at = 'LOG: Game - 7:: CGameState::UpdateState - Starting turn 2\n', 0
            if time.time() >= self.busy:
                new += ''.join('%s\nLOG: Property: ANS %s\n>' % (l, l) for l in self.queue)
                self.queue = []
            self._text += new
            return new

    class Late(Synced, LateIO):
        pass
    h.gs = 1
    h.con = Late(1.5, 0.3)
    assert h._cli_alive(5, time.time() + 5) and h.con.pending == 1     # left at 'Starting turn', probe unanswered
    out = h.con.cmd('dump property 9 bA')
    assert 'ANS dump property 9 bA' in out and 'nCurrentTurn' not in out, out     # its own answer, not the probe's
    h.con.busy = time.time() + 1.5
    out = h.con.cmd('set property 1 nTurnTimeLimit 30', timeout=0.5)     # times out: answer arrives late
    assert 'ANS' not in out and h.con.pending == 1
    out = h.con.cmd('dump property 9 bB', timeout=5)
    assert 'ANS dump property 9 bB' in out and 'nTurnTimeLimit' not in out and h.con.pending == 0, out
    h.con = Busy(1.2, prints=True)
    assert h._cli_alive(0.6, time.time() + 5)                    # busy past the quiet limit, but printing: alive
    h.con = Busy(99, prints=False)
    assert not h._cli_alive(0.6, time.time() + 5)                # silent and not answering: unresponsive
    h.con = Busy(99, prints=True)
    assert h._cli_alive(0.6, time.time() + 1)                    # turn timeout first: left to the 'turn' report
    assert value_of('LOG:  OM - Info - 7::     Property: 002 strOwner               String                           Republican Spain') == 'Republican Spain'
    assert value_of('LOG:  OM - Info - 7::     Property: 050 objPlayerData          Object          PlayerData       Object: 8899') == 'Object: 8899'


if __name__ == '__main__':
    _selftest()
    sys.exit(main())
