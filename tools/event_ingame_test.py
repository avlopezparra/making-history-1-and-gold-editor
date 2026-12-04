"""In-game test of a scenario's events: plays N turns headless and reports freezes.

Runs the game's own headless core (bin/console.exe, driven by mh_console.Console) - no window, no Steam, the GUI game
is never touched. It hosts a single-player game of the scenario, takes one nation, ends turns with the CLI and answers
every window of that nation in the GUI's order - notices, event decisions, treaty votes - (rotating through the
choices; --pick 2 starts each window on its 2nd choice, so a second run covers the other branches), like the user
would. report.json 'fired' lists every event window that came up (any nation: turn, choice taken). Everything the game prints (CLI answers + its debug log) is saved.

The scenario must be installed (system/ or user/ scenarios of the game); nothing in the game folder is written.

Usage:
  python event_ingame_test.py --game mh1 --scenario "The Politics of Appeasement" --nation Germany --turns 3
      [--content-pack "Modern Europe"] [--turn-timeout 600] [--turn-limit 30] [--out DIR] [--dbwin] [--pick 2]
      [--watch "controller Corsica"] ...   (a check read at the start of every turn)
      [--check "owner Bavaria = Germany"] [--check "war Germany France"] [--check "gov Germany = Fascist"] ...
      [--cli "show wars {game} all"] ...   (extra CLI lines run after the last turn; {game} {gs} {data} {player})
  Exit code: 0 ok, 1 freeze/crash/load failure, 2 a --check failed.
  Checks: owner|controller <region> = <country>, war|nowar <a> <b>, relation <a> <b> >= <n>, trade <a> <b> = <state>,
  gov <country> = <type>, research <country> <project> = RESEARCH_COMPLETED, player|country <country> <prop> = <v>,
  resource <country> <Oil|Coal|Food|...> >= <n>, units <region> (true when any unit is there). Names with spaces go in double quotes inside the check.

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
stopped answering; 'crash' = console.exe exited), the last end-of-turn phase reached, every nation's open decisions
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


def value_of(line):
    """Value column of a 'Property: NNN name type subtype value' line (fixed columns, as ai_player.Bot.show)."""
    m = ai_player.PROP.search(line)
    return m.group(1)[56:].strip() if m else None


class Harness(ai_player.Bot):
    """ai_player.Bot (its popup reading/answering and object readers) on a console.exe that hosts the game itself."""

    def __init__(self, game, out_dir, log=None):
        self.cfg = {'game': game}
        self.log = log or (lambda kind, data: print('[%s] %s' % (kind, json.dumps(data, ensure_ascii=False)), flush=True))
        os.makedirs(out_dir, exist_ok=True)
        self.out_dir = out_dir
        self.con = Console(gamepaths.GAMES[game]['path'], os.path.join(out_dir, 'console.log'))
        self.lock = threading.RLock()
        self.picks = {}         # decision type label -> how many times answered (choice rotation)
        self.answered = []
        self.timed_out = False
        self.defaulted = []
        self.turn_limit = 0
        self.pick_offset = 0     # --pick: which choice each window gets first (0 = the first)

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
            raise RuntimeError('init network failed')
        session = int(m.group(1))
        t = time.time()
        out = c.cmd('create game "%s" "%s" EvTest' % (content_pack, scenario), timeout=600)
        m = re.search(r'Created game with object ID (\d+) and game ID (\d+)', out) or \
            c.wait_for(r'Created game with object ID (\d+) and game ID (\d+)|Error creating game', timeout=600)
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
        line = next((l for l in out.splitlines() if re.search(r'Property: \d{3} %s\b' % prop, l)), None)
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

    def wars(self):
        """[(state, side A, side B)] from 'show wars'; a side is a country or an alliance name."""
        out = self.con.cmd('show wars %d all' % self.game)
        return [(m.group(1), m.group(2).strip(), m.group(3).strip()) for m in
                re.finditer(r'State (\d+) - (.+?)\s{2,}\S+\s+\(AID.*?vs\.\s+(.+?)\s{2,}\S+\s+\(AID', out)]

    def at_war(self, a, b):
        """shortcut: matches a war's side names only, not members of an alliance side; read the alliance if needed."""
        return any({a, b} == {x, y} for _, x, y in self.wars())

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

    def _pick(self, label, opts):
        n = self.picks.get(label, 0)
        self.picks[label] = n + 1
        return opts[(n + self.pick_offset) % len(opts)]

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
                stuck += self._answer_dp(d, None)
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
        opts = [o for o in (self.fixed(c).get('strKey') for c in self.refs(d, 'objDisplayChoices')) if o]
        if not opts:
            return [dict(pop, problem='no choices')]
        pop.update(turn=getattr(self, '_turn', None), choices=opts, picked=self._pick(label, opts))
        if ref_id is None:
            self.answer_popup(pop['id'], pop['picked'])
        else:
            self.send_action('ActSelectDPChoice', {'nDPID': int(pop['id']), 'strChoiceKey': pop['picked'],
                                                   'nFeedbackRefID': ref_id})
        answered.add(d)
        self.answered.append(pop)
        self.log('decision', pop)
        return []

    def _answer_player_decision(self, did, ref_id):
        pdm = self.__dict__.get('_pdm') or self.__dict__.setdefault('_pdm', self.pdm())
        d = next((d for d in self.refs(pdm, 'objDecisions') if self.show(d)[0].get('nID') == str(did)), None)
        if d is None:
            return [{'id': did, 'problem': 'PlayerDecision not found'}]
        self.send_action('ActGetPlayerDecision', {'nDecisionID': did})     # the window asks: fills objChoices
        p = self.show(d)[0]
        pop = {'id': did, 'type': p.get('strTypeLabel'), 'turn': getattr(self, '_turn', None)}
        if p.get('eDecisionState') != 'DECISION_OPEN':
            return []
        opts = [o for o in (self.show(c)[0].get('strLabel') for c in self.refs(d, 'objChoices')) if o]
        if not opts:
            return [dict(pop, problem='no choices')]
        pop.update(choices=opts, picked=self._pick(pop['type'], opts))
        self.send_action('ActSelectPlayerDecisionChoice', {'nFeedbackRefID': ref_id, 'nDecisionID': did,
                                                           'strChoiceLabel': pop['picked']})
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
        n = self._turn = self.turn()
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
                last_probe = time.time()
                out = self.con.cmd('dump property %d nCurrentTurn' % self.gs, timeout=60)
                if '\n>' not in out[out.find('\n'):]:
                    return round(time.time() - t, 1), self.freeze('unresponsive', n, mark)
                before = len(self.answered)
                stuck = self.answer_open()      # a decision that appeared after we ended the turn
                if len(self.answered) > before and 'End turn ready for turn %d' % n not in self.con._text[mark:]:
                    self.con.cmd('action ActEndTurn')
        return round(time.time() - t, 1), self.freeze('decision' if stuck else 'turn', n, mark, stuck)

    def freeze(self, kind, turn, mark, stuck=()):
        text = self.con._text[mark:]
        lines = text.splitlines()
        phase = next((p for p in reversed(PHASES) if p in text), None)
        info = {'kind': kind, 'turn': turn, 'last_phase': phase, 'stuck_decisions': list(stuck),
                'errors': [l.split('::', 1)[-1].strip() for l in lines if re.search(r' - 1::', l)
                           and not any(x in l for x in game_log_report.NOISE)][-15:],
                'event_lines': [l.split('::', 1)[-1].strip() for l in lines if EVENTISH.search(l)
                                and 'Property:' not in l and not l.startswith('>')][-15:]}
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


class LoadError(Exception):
    pass


def run_check(h, spec):
    """'owner Bavaria = Germany', 'war Germany France', 'nowar A B', 'relation A B >= 600', 'trade A B = X',
    'gov Germany = Fascist', 'research Germany <project> = RESEARCH_COMPLETED', 'player Germany <prop> = v',
    'country Germany <prop> = v'. Names with spaces go in double quotes."""
    import shlex
    w = shlex.split(spec)
    op = next((x for x in ('>=', '<=', '!=', '=', '>', '<') if x in w), None)
    args, want = (w[:w.index(op)], ' '.join(w[w.index(op) + 1:])) if op else (w, None)
    k, a = args[0], args[1:]
    got = {'owner': lambda: h.region_owner(a[0]), 'controller': lambda: h.region_controller(a[0]),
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
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--game', choices=('mh1', 'gold'), default='mh1')
    ap.add_argument('--scenario', required=True)
    ap.add_argument('--nation', required=True)
    ap.add_argument('--turns', type=int, default=3)
    ap.add_argument('--content-pack', default='Modern Europe')
    ap.add_argument('--turn-timeout', type=float, default=600)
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
    t0, h, code = time.time(), None, 0
    try:
        h = Harness(a.game, out)
        h.pick_offset = a.pick - 1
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
            pdm = h.pdm()
            report['fired'] = [{k: p.get(k) for k in ('strTypeLabel', 'strPlayer', 'nTurn', 'eDecisionState',
                                                       'strChoiceSelected')}
                               for p in (h.show(d)[0] for d in (h.refs(pdm, 'objDecisions') if pdm > 0 else []))]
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
    f = Fake()
    assert run_check(f, 'owner Bavaria = Germany')['ok'] and not run_check(f, 'owner Bavaria = France')['ok']
    assert run_check(f, 'war China Japan')['ok'] and not run_check(f, 'nowar Japan China')['ok']
    assert run_check(f, 'relation A B >= 600')['ok'] and not run_check(f, 'relation A B > 600')['ok']
    line = 'LOG:       Game - 7::        War   1 (OID:  3325) State 0 - Japan                Country    (AID:  -1) ' \
           '(CID:  39) - Attacker Japan                    vs.     China                Country    (AID:  -1)'
    assert [(m.group(2).strip(), m.group(3).strip()) for m in re.finditer(
        r'State (\d+) - (.+?)\s{2,}\S+\s+\(AID.*?vs\.\s+(.+?)\s{2,}\S+\s+\(AID', line)] == [('Japan', 'China')]
    assert value_of('LOG:  OM - Info - 7::     Property: 002 strOwner               String                           Republican Spain') == 'Republican Spain'
    assert value_of('LOG:  OM - Info - 7::     Property: 050 objPlayerData          Object          PlayerData       Object: 8899') == 'Object: 8899'


if __name__ == '__main__':
    _selftest()
    sys.exit(main())
