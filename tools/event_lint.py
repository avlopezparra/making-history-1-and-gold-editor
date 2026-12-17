"""Strict checker for a scenario's scripted events and AI parameter blocks (MH1/Gold).
Rules come from bugs found in real games (2026-11): dated wars re-declared every turn, peace with no war, regions
transferred during a battle, debug actions, missing AI parameter blocks and region lists.

    python event_lint.py "<scenario name>" [--prefix MOD_] [--gold]
    from event_lint import issues; issues(scenario) -> [{'level', 'msg', 'id'}]   (what «Validar» shows)

Messages are Spanish UI text: each one is «<label or file>: <fixed sentence>[ <data>]»; the fixed sentences are in i18n_en.json.
"""
import re
import sys

import scenario_core as C
import scenario_events as EV

P, objs = C.prop, C.objs
ONE_SHOT = {'ActProposeDeclareWar', 'ActTransferRegionOwnership', 'ActTransferRegionControl', 'ActSetCountryGov', 'ActGrantIndependence',
            'ActCountrySurrender', 'ActFormSeparatePeaceConcessions', 'ActFormAlliancePeaceConcessions', 'ActDevCreateUnits',
            'ActIncResourceStock', 'ActIncDipRelations'}
REPEAT_BAD = {'ActProposeDeclareWar', 'ActTransferRegionOwnership', 'ActTransferRegionControl', 'ActSetCountryGov', 'ActGrantIndependence',
              'ActCountrySurrender', 'ActFormSeparatePeaceConcessions', 'ActFormAlliancePeaceConcessions'}   # repeating units/aid can be on purpose
PEACE_OFFER = {'ActProposeSeparatePeaceEndWar', 'ActProposeSeparatePeaceConcessions', 'ActProposeAlliancePeaceEndWar', 'ActProposeAlliancePeaceConcessions'}
PEACE = {'ActFormSeparatePeaceConcessions', 'ActFormAlliancePeaceConcessions', 'ActDevMakePeace'} | PEACE_OFFER
ANSWERED = ('TriggerEvalUntilAnsweredPlayerDecision', 'TriggerEvalUntilAnsweredPlayerDecisionThisTurn')
DEV_OK = {'ActDevCreateUnits'}
DEV_WARN = {'ActDevCompleteResearchProject', 'ActDevFormDefensePact'}     # editor options with a warning: research completion, forced alliance
TRANSFER = {'ActTransferRegionOwnership', 'ActTransferRegionControl'}
BUILTIN_VARS = ('scratch.objPlayer', 'scratch.objScriptEvent', 'scratch.bDPInterrupt')   # filled by the game
VAR = re.compile(r'\{[^}]*\}scratch\.\w+')
DATE = re.compile(r'dateGameDate GTE (\S+)')
# actions (and their subclasses) whose Execute looks up the acting player by strPlayer. Evidence: game.dll/moderneurope.dll
# messages («CActProposeTreatyDef::Execute - unable to find player %s», «CActSetTradeRelations::Execute - Couldn't find ID of
# player country %s», «Can't find player %s while executing ActAlterProperty/ActAddToProp/ActIncrementProperty/ActRemoveProperty»,
# «CActBuildObject::Execute - Can't find player», «CActJoin/RejectAllianceWar - unable to get player», «Missing player in
# CActCancelBuildOrder/CActCreateProducerBO/CActSetForceSize», «CActToggleGoalRef - Couldn't get player», «ActEvalHistGoalRef»),
# and the official MH1/Gold scenarios, which always set strPlayer on treaty state changes, unit orders and alliance war votes
PLAYER_ACTS = ('ActProposeTreatyDef', 'ActSetTradeRelations', 'ActChangeTreatyState', 'ActRunTreatyStateProcessor', 'ActCancelSingleDefensePact',
               'ActJoinAllianceWar', 'ActRejectAllianceWar', 'ActAlterProp', 'ActIncrementProperty', 'ActBuildObject', 'ActUnitOrder',
               'ActEvalHistGoalRef', 'ActToggleGoalRef', 'ActCancelBuildOrder', 'ActCreateProducerBO', 'ActSetForceSize', 'ActAddLogEntry')
PLAYER_NAME = '{Object:Single:Player}scratch.objPlayer.strName'
COUNTRY_PROPS = ('strPlayer', 'strCountry','strFromCountry', 'strToCountry', 'strOtherCountry', 'strLosingCountryName', 'strWinningCountryName', 'strCountryName')

# fixed sentences (translation keys in i18n_en.json)
M_DUP = 'la etiqueta del evento está repetida'
M_VAR = 'usa una variable que ningún accesorio rellena:'
M_DECVAR = ('una elección usa una variable que solo se rellena en las condiciones del evento: la decisión no la ve, la acción '
            'falla («Failed to get GO with id -1»), la elección no se ejecuta y el turno no termina. Búscala también en la decisión:')
M_UNPACT = ('cancela un pacto de defensa sin comprobar que existe (AccessorIsAllied): sin pacto la acción falla, la elección '
            'no se ejecuta y el turno no termina')
M_BRACES = 'tiene llaves dobles «{{» en una variable: el juego rechaza el archivo entero y el escenario no carga'
M_UNDERSCORE = 'una condición usa una variable con «_»: el juego no la entiende y el escenario no carga:'
M_COUNTRY = 'nombra un país que no existe:'
M_REGION = 'nombra una región que no existe:'
M_TO = 'va dirigido a un país que no existe:'
M_DEV = 'usa una acción de depuración que ningún escenario del juego usa:'
M_DEVPEACE = 'usa una acción de depuración que ningún escenario del juego usa (para la paz: ActFormSeparatePeaceConcessions):'
M_DATE = 'fecha que no está en formato MM/DD/AAAA:'
M_BADDATE = 'fecha que no existe o es anterior a 1601 (el juego no carga el escenario):'
M_CHANCE = 'la probabilidad es 0 % o menos: el evento nunca ocurre:'
M_GOV = 'usa una ideología que no existe (la elección falla y la ventana no se puede cerrar):'
M_RES = 'usa un recurso que no existe (la elección falla y la ventana no se puede cerrar):'
M_UNIT = 'usa una plantilla de unidad que no existe (la elección falla y la ventana no se puede cerrar):'
M_NUNITS = 'crea menos de 1 unidad (la elección falla y la ventana no se puede cerrar):'
M_PROJ = 'usa un proyecto de investigación que no existe (la elección falla y la ventana no se puede cerrar):'
M_CITY = 'nombra una ciudad que no existe en esa región (la elección falla y la ventana no se puede cerrar):'
VALUE_CHECKS = ((('ActSetCountryGov',), 'strGovType', 'gov', M_GOV),
                (('ActIncResourceStock', 'ActDecResourceStock'), 'strResource', 'resource', M_RES),
                (('ActDevCreateUnits',), 'strUnitTemplate', 'template', M_UNIT),
                (('ActIncResearchProjectPoints', 'ActDecResearchProjectPoints'), 'strProjectName', 'project', M_PROJ))
M_TRIG = 'el disparador abre una decisión que no existe:'
M_LISTEN = 'el disparador escucha un evento que no existe:'
M_ORPHAN = 'la decisión nunca se abre (ningún disparador apunta a ella)'
M_NODEF = 'la decisión no tiene opción por defecto: la IA puede no responderla nunca'
M_NOCHOICE = 'la decisión no tiene ninguna elección: la ventana no se puede cerrar y el turno se bloquea'
M_BADDEF = 'la opción por defecto no es ninguna de las elecciones de la decisión (la IA no puede responderla):'
M_BADDEFPL = 'la respuesta por defecto para un jugador humano que no contesta (strDefaultChoicePlayer) no es ninguna de las elecciones de la decisión:'
M_NOTRIG ='el evento no tiene activador (objTriggerEval)'
M_WAITS = 'el evento espera una decisión que no existe:'
M_REPEAT = ('el activador TriggerEvalRandomChance se evalúa cada turno: estos efectos se repetirán mientras se cumplan las condiciones '
            '(p. ej. la guerra se vuelve a declarar después de la paz). Usa una decisión (TriggerEvalUntilAnsweredPlayerDecision):')
M_ALL = ('PlayerGenAll en un evento que espera una decisión: el evento corre para cada país y cada uno espera su propia '
         'respuesta, así que todos reciben la ventana (solo sirve para noticias sin efectos)')
M_GENMISMATCH = ('el evento y el disparador de su decisión van a países distintos (objPlayerGen): el país del evento nunca recibe '
                 'la decisión que espera, el evento se repite cada turno y las ventanas se acumulan. Pon el mismo objPlayerGen en los dos:')
M_ORDER = 'traspasa regiones antes de firmar la paz: con una batalla en la región el turno puede bloquearse. Haz primero la paz'
M_PEACE = 'firma la paz sin comprobar que la guerra sigue (AccessorIsAtWar): una paz sin guerra rompe el juego'
M_PEACENOWAR = ('ofrece la paz sin comprobar que la guerra sigue (AccessorIsAtWar): sin guerra el tratado no encuentra la guerra '
                '(«GetWar unable to find war -1») y la elección falla')
M_CHOICEREF = 'nombra una elección que la decisión no tiene (el evento nunca se cumple o nunca se detiene):'
M_REPEATED = 'el evento se repite a propósito, pero este efecto no se puede repetir sin problemas (guerra, traspaso, independencia…):'
M_PEACEBACK = ('traspasa regiones al país que acaba de firmar la paz (ActFormSeparatePeaceConcessions): la paz ya le devuelve las '
               'regiones, así que esta transferencia falla, la elección no se ejecuta y la ventana no se puede cerrar. Quita la transferencia:')
M_OWNER = ('traspasa una región sin comprobar quién la posee o controla (nOwnerID/nControllerID): si ya es del país que la recibe, '
           'la transferencia falla, la elección no se ejecuta y la ventana no se puede cerrar. Comprueba cada región:')
M_WAR = 'declara la guerra sin comprobar que no estén ya en guerra'
M_EXISTS = 'usa un país sin comprobar que existe (exists):'
M_TYPE = 'usa un tipo de objeto que no existe en el juego:'
M_FIELD = 'pone un campo que ese tipo no tiene (el juego lo ignora o falla):'
M_BLOCK = 'una meta de la IA apunta a un bloque de parámetros que no existe:'
M_RLIST = 'usa una lista de regiones que no está definida:'
M_RLREG = 'una lista de regiones nombra una región que no existe:'
M_TRIGRL = 'la reacción a un país usa una lista de regiones que no está en su archivo player:'
M_TRIGC = 'reacción a un país que no existe:'
M_WARALLY = ('la guerra inicial arrastra a toda una alianza: todos sus miembros empiezan en guerra y la IA de otras alianzas '
             'puede entrar y escalar a una guerra mundial. Deja la alianza vacía si es una guerra entre dos países:')
M_NOPLAYER = ('la propuesta de tratado no dice qué jugador la hace (strPlayer): el juego no puede crear el tratado, la decisión queda '
              'sin responder y el turno se bloquea. Pon strPlayer = el país que declara la guerra o pide la paz:')
M_ALLYWAR = ('la guerra del evento toca a un miembro de una alianza: toda la alianza vota si entra (los jugadores humanos deben '
             'responder antes de terminar el turno) y la IA puede escalarla a una guerra entre alianzas:')
M_ALTER = ('el evento cambia una propiedad de un objeto (nombre visible, cultura…): el juego rechaza esa acción en un evento '
           '(«Can\'t find player while executing ActAlterProperty»), así que la elección no se ejecuta, la ventana no se cierra '
           'y el turno queda trabado. Quita la acción:')
M_ZERO = 'TriggerEvalRandomChance con 0 %: el juego compara rand()%100 <= 0, así que igual dispara el 1 % de los turnos'
M_AIPCT = ('la IA casi nunca elige la opción por defecto: nDefaultChoicePercent falta o es bajo (la IA tira rand()%100 '
           'contra ese porcentaje). Pon 100 para que siempre la elija:')
M_NOPLAYER_ACT = ('la acción no dice qué jugador la ejecuta (strPlayer): el juego no la puede ejecutar («Can\'t find player»), '
                  'la decisión queda sin responder y el turno se bloquea. Pon strPlayer = el país que actúa:')
M_FIXPLAYER = 'Poner strPlayer en todas las acciones'
M_EMBARGO_NOPLAYER = ('embargo sin strPlayer (quién embarga): «Couldn\'t find ID of player country», la decisión falla y el turno '
                      'puede trabarse. Pon strPlayer = el país que embarga:')
M_BADNUM = 'tiene un valor que no es un número entero:'
M_WARNOALLY = 'la guerra inicial nombra una alianza que no existe:'
M_WARLONE = ('el juego borra esta guerra al cargar: un país de la guerra está en una alianza y la guerra no la nombra. '
             'Pon esa alianza en su bando (atacante o defensor):')
M_PATH = 'una variable usa una propiedad que su tipo no tiene: el juego no carga el escenario. Revisa el nombre:'
TYPED = re.compile(r'\{Object:(?:Single|Variable):(\w+)\}(?:\w+\.)*?scratch\.\w+\.(\w+)')   # first step after a typed variable
ISA = re.compile(r'\binput ISA (\w+)')
INPUT = re.compile(r'\binput\.(\w+)')


def _name(v):
    """«{bool:Single}scratch.x» -> «scratch.x»: the game fills «{bool}scratch.bIsPending» and reads «{bool:Single}…» (sharedData.xml)."""
    return v.split('}', 1)[1]


def _vars(el):
    """Variables read, by name (a {…:PlayEvent} one is filled by the game)."""
    out = set()
    for p in el.iter('property'):
        for a in ('value', 'inheritFrom'):
            out |= {_name(v) for v in VAR.findall(p.get(a) or '') if ':PlayEvent' not in v}
    return out


def _defined(el):
    return {_name(VAR.match(p.get('value')).group(0)) for p in el.iter('property')
            if p.get('name') in ('pathOutput', 'pathSingleObject', 'pathManyObjects') and p.get('value') and VAR.match(p.get('value'))}


def _default_labels():
    """Event labels that come from the game's ScenarioDefaults (generic events every scenario loads)."""
    import glob
    import os
    out = set()
    for d in (os.path.join(C.GAME, 'Modern Europe', 'system', 'ScenarioDefaults'), os.path.join(C.GAME, 'system', 'ScenarioDefaults')):
        for f in glob.glob(os.path.join(d, '*.xml')):
            try:
                out |= set(re.findall(r'(?:strTypeLabel|strTypeToTrigger)" value="([^"]+)"', open(f, encoding='utf-8', errors='replace').read()))
            except OSError:
                pass
    return out


def _texts(el):
    return ' '.join((p.get('value') or '') for p in el.iter('property'))


def _gen(x):
    """(PlayerGen type, its country names) of an event or trigger, None without objPlayerGen."""
    g = next((o for o in objs(x) if o.get('name') == 'objPlayerGen'), None)
    return None if g is None else (g.get('type'), sorted(p.get('value') or '' for p in g.findall('property') if p.get('name') == 'strName'))


def _gen_txt(g):
    return ' '.join([g[0]] + g[1])


def _country(o, names):
    """Country of an action's property, normalised so «scratch.objCountryUnitedStates.nCountryID» == «United States»."""
    for n in names:
        p = next((p for p in o.findall('property') if p.get('name') == n), None)
        if p is not None:
            v = p.get('inheritFrom') or p.get('value') or ''
            m = re.search(r'scratch\.objCountry(\w+)', v)
            return re.sub(r'\W', '', m.group(1) if m else v).lower() or None
    return None


def _region(o, names):
    """Region an action transfers: the AccessorGetRegion name behind its variable (else the variable or value itself)."""
    p = next((p for p in o.findall('property') if p.get('name') == 'nRegionID'), None)
    v = '' if p is None else (p.get('inheritFrom') or p.get('value') or '')
    m = re.search(r'(scratch\.[\w.]+?)\.nRegionID', v)
    return names.get(m.group(1), m.group(1)) if m else v


def _war_reaction(els):
    """True when the rules need one AccessorIsAtWar output true (a war to react to) and one false (not already at war)."""
    outs = {P(o, 'pathOutput') for x in els for o in x.iter('object') if o.get('type') == 'AccessorIsAtWar'} - {None, ''}
    exps = [P(o, 'expRession') or '' for x in els for o in x.iter('object') if o.get('type') == 'RuleDefExpression']
    neg = any(('!' + v) in x for v in outs for x in exps)
    pos = any(re.search(r'(?<!!)' + re.escape(v), x) for v in outs for x in exps)
    return neg and pos


def lint(s, prefix=''):
    """Events whose label starts with prefix: [(level, label, msg, element)]."""
    out = []
    countries = set(s.countries())
    regions = {P(r, 'strName') for r in s.regions()}
    kv = EV.known_values(s)
    evs = list(s.all_types(EV.EVENT_TYPES))
    by_label = {}
    for e in evs:
        by_label.setdefault(P(e, 'strTypeLabel'), []).append(e)
    defaults = _default_labels()
    decisions = {P(e, 'strTypeLabel') for e in evs if e.get('type') == 'PlayerDecisionDef'} | defaults
    triggered = {P(e, 'strTypeToTrigger') for e in evs if e.get('type') == 'PlayerDecisionTrigPlayEvent'} | defaults
    scripted = {P(e, 'strTypeLabel') for e in evs if e.get('type') == 'ScriptedEventDef'} | defaults
    choices_of = {P(e, 'strTypeLabel'): {P(c, 'strLabel') for c in objs(e) if c.get('name') == 'objChoiceDefs'}
                  for e in evs if e.get('type') == 'PlayerDecisionDef'}
    triggers_of = {}
    waiters = {}
    for e in evs:
        if e.get('type') == 'PlayerDecisionTrigPlayEvent':
            triggers_of.setdefault(P(e, 'strTypeToTrigger'), []).append(e)
        te = next((o for o in objs(e) if o.get('name') == 'objTriggerEval'), None) if e.get('type') == 'ScriptedEventDef' else None
        if te is not None and P(te, 'strDecisionType'):
            waiters.setdefault(P(te, 'strDecisionType'), []).append(e)

    def upstream(lab):
        """Events up a decision's chain: scripted events waiting for it, events its triggers listen to, recursively
        (the label suffix alone misses «TPOA_MunichBetrayalDecision» and chains of answered decisions)."""
        seen, todo, out = {lab}, [lab], []
        while todo:
            l = todo.pop()
            heard = [m.group(1) for tr in triggers_of.get(l, []) for m in [re.search(r"strTypeLabel == '([^']+)'", _texts(tr))] if m]
            # a window opened by a war declaration has no scripted event: its triggers' conditions are the guards
            war = [tr for tr in triggers_of.get(l, []) if (P(tr, 'otPlayEventType') or '').startswith('PlayEventWarDeclare')]
            out += [tr for tr in war if tr not in out]
            for x in waiters.get(l, []) + [x for h in heard for x in by_label.get(h, [])]:
                xl = P(x, 'strTypeLabel')
                if x not in out:
                    out.append(x)
                if xl not in seen:
                    seen.add(xl)
                    todo.append(xl)
        return out

    for e in evs:
        lab = P(e, 'strTypeLabel') or ''
        if not lab.startswith(prefix):
            continue
        add = lambda lv, msg: out.append((lv, lab, msg, e))
        t = e.get('type')
        txt = _texts(e)
        if len([x for x in by_label.get(lab, []) if x.get('type') == t]) > 1:
            add('error', M_DUP)
        # a decision's conditions usually live in its scripted event (label without «_Decision»): check the chain as a whole
        pair = [x for x in by_label.get(lab[:-len('_Decision')], []) if x.get('type') == 'ScriptedEventDef'] if lab.endswith('_Decision') else []
        pair += [x for x in upstream(lab) if x is not e and x not in pair]
        chain_txt = txt + ' '.join(_texts(x) for x in pair)
        chain_war = any(o.get('type') == 'AccessorIsAtWar' for x in [e] + pair for o in x.iter('object'))
        # variables flow along the chain: scripted event -> trigger -> decision
        chain = [e] + pair + triggers_of.get(lab, [])
        if t == 'PlayerDecisionTrigPlayEvent':
            m = re.search(r"strTypeLabel == '([^']+)'", txt)
            chain += [x for x in by_label.get(m.group(1), [])] if m else []
        known = set().union(*[_defined(x) for x in chain])
        if '{{' in txt or '}}' in txt:
            add('error', M_BRACES)
        bad = sorted({m.group(0) for x in e.iter('property') if x.get('name') == 'expRession'
                      for m in re.finditer(r'scratch\.[A-Za-z0-9]*_\w*', x.get('value') or '')})
        if bad:
            add('error', '%s %s' % (M_UNDERSCORE, ', '.join(bad)))
        for v in sorted(_vars(e) - known):
            if not v.endswith(BUILTIN_VARS):
                add('error', '%s %s' % (M_VAR, v))
        # a ScenarioDefaults event naming a missing country is dropped by the game at load (ValidateDefs): nothing to fix
        nocountry = 'warning' if lab in defaults else 'error'
        # once per country: strPlayer usually repeats strFromCountry on the same action
        for v in sorted({p.get('value') for p in e.iter('property') if p.get('value') and p.get('name') in COUNTRY_PROPS} - set(countries)):
            add(nocountry, '%s %s' % (M_COUNTRY, v))
        for o in e.iter('object'):
            ot = o.get('type') or ''
            if ot == 'AccessorGetRegion' and P(o, 'strName') and P(o, 'strName') not in regions:
                add('error', '%s %s' % (M_REGION, P(o, 'strName')))
            rp = next((p for p in o.findall('property') if p.get('name') == 'strRegionName'), None)
            if ot == 'ActDevCreateUnits' and (rp is None or rp.get('value') is not None) and (P(o, 'strRegionName') or '') not in regions:
                add('error', '%s %s' % (M_REGION, P(o, 'strRegionName') or '""'))
            if ot == 'PlayerGenNames' and P(o, 'strName') not in countries:
                add(nocountry, '%s %s' % (M_TO, P(o, 'strName')))
            if ot.startswith('ActDev') and ot not in DEV_OK:
                add('warning' if ot in DEV_WARN else 'error', '%s %s' % (M_DEVPEACE if 'Peace' in ot else M_DEV, ot))
            # a choice label a trigger stops on, or a «Después de…» waits for: it must be one of that decision's choices
            ref = ((P(o, 'strDecisionType'), P(o, 'strChoiceLabel')) if ot in ANSWERED else
                   (P(o, 'strTypeLabel'), P(o, 'strChoiceSelected')) if ot == 'PlayerDecisionRef' else (None, None))
            if ref[1] and ref[0] in choices_of and ref[1] not in choices_of[ref[0]]:
                add('error', '%s %s (%s)' % (M_CHOICEREF, ref[1], ref[0]))
            # values the game looks up by name: unknown, the choice fails and the window can't be closed (turn freeze)
            lit = lambda n: P(o, n) if P(o, n) and '{' not in P(o, n) else None
            for types, field, key, msg in VALUE_CHECKS:
                if ot in types and lit(field) and kv[key] and lit(field) not in kv[key]:
                    add(nocountry, '%s %s' % (msg, lit(field)))
            if ot == 'ActDevCreateUnits' and lit('nNumUnits') and not (lit('nNumUnits').lstrip('-').isdigit() and int(lit('nNumUnits')) >= 1):
                add(nocountry, '%s %s' % (M_NUNITS, lit('nNumUnits')))
            for rf, cf in (('strRegion', 'strCity'), ('strRegionName', 'strCityName')):
                if ot in ('ActSetNewCapital', 'AccessorGetCity') and lit(rf) and lit(cf):
                    if lit(rf) not in regions:
                        add('error', '%s %s' % (M_REGION, lit(rf)))
                    elif kv['cities'] and lit(cf) not in kv['cities'].get(lit(rf), ()):
                        add(nocountry, '%s %s (%s)' % (M_CITY, lit(cf), lit(rf)))
        for d in DATE.findall(txt):
            if not re.fullmatch(r'\d\d/\d\d/\d{4}', d):
                add('error', '%s %s' % (M_DATE, d))
            else:
                try:
                    EV.check_date(d)
                except ValueError:
                    add('error', '%s %s' % (M_BADDATE, d))
        for n in re.findall(r'nRandomRoll LTE (-?\d+)', txt):
            if int(n) < 1:
                add('error', '%s %s' % (M_CHANCE, n))
        if t == 'PlayerDecisionTrigPlayEvent':
            if P(e, 'strTypeToTrigger') not in decisions:
                add('error', '%s %s' % (M_TRIG, P(e, 'strTypeToTrigger')))
            m = re.search(r"strTypeLabel == '([^']+)'", txt)
            # PlayEventPlayerDecisionAnswered listens to a decision being answered, not to a scripted event
            heard = decisions if P(e, 'otPlayEventType') == 'PlayEventPlayerDecisionAnswered' else scripted
            if m and m.group(1) not in heard:
                add('error', '%s %s' % (M_LISTEN, m.group(1)))
        if t == 'PlayerDecisionDef':
            # a choice runs in the decision's own scratch space: it sees what the decision and its trigger look up, not
            # the scripted event's conditions (evtest 12-04: NULL producer, «Failed to get GO with id -1», turn 2 never ended)
            own = _defined(e).union(*[_defined(x) for x in triggers_of.get(lab, [])])
            used = set().union(*[_vars(c) for c in objs(e) if c.get('name') == 'objChoiceDefs'] or [set()])
            for v in sorted(used - own):
                if v in known and not v.endswith(BUILTIN_VARS):
                    add('error', '%s %s' % (M_DECVAR, v))
            if lab not in triggered:
                add('error', M_ORPHAN)
            if not P(e, 'strDefaultChoice'):
                add('warning', M_NODEF)
            labels = [P(c, 'strLabel') for c in objs(e) if c.get('name') == 'objChoiceDefs']
            if not labels:
                add('error', M_NOCHOICE)
            if labels and P(e, 'strDefaultChoice') and P(e, 'strDefaultChoice') not in labels:
                add('error', '%s %s' % (M_BADDEF, P(e, 'strDefaultChoice')))
            # strDefaultChoicePlayer = answer for a human who doesn't respond; official-scenario effect unknown, so only a warning
            if labels and P(e, 'strDefaultChoicePlayer') and P(e, 'strDefaultChoicePlayer') not in labels:
                add('warning', '%s %s' % (M_BADDEFPL, P(e, 'strDefaultChoicePlayer')))
        if t == 'ScriptedEventDef':
            te = next((o for o in objs(e) if o.get('name') == 'objTriggerEval'), None)
            tt = te.get('type') if te is not None else None
            if tt is None:
                add('error', M_NOTRIG)
            if tt in ANSWERED and P(te, 'strDecisionType') not in decisions:
                add('error', '%s %s' % (M_WAITS, P(te, 'strDecisionType')))
            acts = {o.get('type') for o in e.iter('object') if (o.get('type') or '').startswith('Act')}
            if EV.is_repeat(lab) and tt in ('TriggerEvalRandomChance',) + ANSWERED:
                # repeats on purpose (editor «Repetir» or «Independencia en el turno N»): only warn about what can't repeat safely
                if tt != 'TriggerEvalRandomChance':
                    acts |= {o.get('type') for d in by_label.get(P(te, 'strDecisionType'), []) for o in d.iter('object') if (o.get('type') or '').startswith('Act')}
                # «Independencia en el turno N» stops itself: its «<country> is not active» guard fails once the country exists
                guarded = any((P(c, 'strDebugLabel') or '').endswith(' is not active') for c in objs(te) if c.get('name') == 'objConditions')
                if acts & REPEAT_BAD and not guarded:
                    add('warning', '%s %s' % (M_REPEATED, ', '.join(sorted(acts & REPEAT_BAD))))
            elif tt == 'TriggerEvalRandomChance' and acts & REPEAT_BAD:
                # «protect an ally» repeats by design: it reacts to another war (an at-war check that must be TRUE) and is
                # guarded by «not already at war» (one that must be FALSE). A date war with only the guard re-declares after
                # every peace, so it stays an error.
                guarded = acts & REPEAT_BAD == {'ActProposeDeclareWar'} and _war_reaction([e] + pair)
                add('warning' if guarded else 'error', '%s %s' % (M_REPEAT, ', '.join(sorted(acts & REPEAT_BAD))))
            gen = _gen(e)
            # a trigger that compares the running player's country picks who gets the window (vanilla GENERIC_ResearchBreakthrough)
            if gen and gen[0] == 'PlayerGenAll' and tt in ANSWERED and 'scratch.objPlayer.objCountry.nCountryID' not in _texts(te):
                add('warning', M_ALL)
            # a repeated label (M_DUP; Making Future's stray DisplayLibraries\sharedData*.xml) would cross-pair its copies
            if gen and tt in ANSWERED and len([x for x in by_label.get(lab, []) if x.get('type') == t]) == 1:
                # the event waits per player: a trigger opening the decision for other players leaves it unanswered (MOD_News_*: 9,356 copies by turn 150)
                for g in sorted({_gen_txt(_gen(x)) for x in triggers_of.get(P(te, 'strDecisionType'), []) if _gen(x) and _gen(x) != gen}):
                    add('error', '%s %s ≠ %s' % (M_GENMISMATCH, _gen_txt(gen), g))
        # region variable -> region name, so a guard on «objRegionCondX» covers a transfer of «objRegionX» of the same region
        rnames = {VAR.search(P(o, 'pathOutput') or '').group(0).split('}')[1]: P(o, 'strName') for x in [e] + pair for o in x.iter('object')
                  if o.get('type') == 'AccessorGetRegion' and VAR.search(P(o, 'pathOutput') or '')}
        # the decision's trigger gates it too; a region fetched by id from another variable stands for that one (GENERIC liberate:
        # «Original Owner is Not Player»), and one picked by a selection filtered on its owner/controller (the editor's random
        # region: AccessorSelectObjects expWhere input.nControllerID, then AccessorSelectRandomObject of that list) is guarded
        own = r'\.(?:nOwnerID|nControllerID|strOwner|strController)\b'
        alias, sel = dict(rnames), set()
        for o in (o for x in [e] + pair + triggers_of.get(lab, []) for o in x.iter('object')):
            m = VAR.search(P(o, 'pathOutput') or '')
            v = m.group(0).split('}')[1] if m else None
            if v and o.get('type') == 'AccessorGetRegion' and not P(o, 'strName') and _region(o, {}):
                alias[v] = _region(o, rnames)
            src = VAR.search(next((p.get('value') or p.get('inheritFrom') or '' for p in o.findall('property') if p.get('name') == 'pathInput'), ''))
            if v and (o.get('type') == 'AccessorSelectObjects' and re.search(r'input' + own, P(o, 'expWhere') or '')
                      or o.get('type') == 'AccessorSelectRandomObject' and src and src.group(0).split('}')[1] in sel):
                sel.add(v)
        guarded = sel | {alias.get(v, v) for v in re.findall(r'(scratch\.[\w.]+?)' + own, chain_txt + ' '.join(_texts(x) for x in triggers_of.get(lab, [])))}
        sibs = {c: [x for x in objs(p) if x.get('type') == 'CustomEffectDefActions'] for p in e.iter('object') for c in objs(p)
                if c.get('type') == 'CustomEffectDefActions'}
        for ce in [o for o in e.iter('object') if o.get('type') == 'CustomEffectDefActions']:
            seq = [o.get('type') for o in objs(ce)]
            pi = [i for i, x in enumerate(seq) if x in PEACE]
            ti = [i for i, x in enumerate(seq) if x in TRANSFER]
            if pi and ti and min(ti) < min(pi):
                add('error', M_ORDER)
            if pi and not chain_war:
                add('error', M_PEACE if {seq[i] for i in pi} - PEACE_OFFER else M_PEACENOWAR)
            unguarded = sorted({r for r in (_region(o, rnames) for o in objs(ce) if o.get('type') in TRANSFER) if r not in guarded})
            # a region from a play event (conquered/restored region, the game's GENERIC_*Liberate*) is guarded by the event itself
            for lv, rs in (('error', [r for r in unguarded if r in rnames.values()]), ('warning', [r for r in unguarded if r not in rnames.values()])):
                if rs:
                    add(lv, '%s %s' % (M_OWNER, ', '.join(rs)))
            # a separate peace hands the source country its regions back: transferring them again to it fails («already controls it»)
            # the peace may sit in a sibling block of the same choice (the editor writes one block per peace variant)
            src = {_country(o, ('nSourceCountryID', 'strPlayer')) for x in sibs.get(ce, [ce]) for o in objs(x)
                   if o.get('type') in ('ActFormSeparatePeaceConcessions', 'ActFormAlliancePeaceConcessions')} - {None}
            back = {_region(o, rnames) for o in objs(ce) if o.get('type') in TRANSFER and _country(o, ('nNewCountryID', 'strNewCountry', 'strCountry')) in src}
            if back:
                add('error', '%s %s' % (M_PEACEBACK, ', '.join(sorted(back))))
            if 'ActCancelDefensePact' in seq and not any(o.get('type') in ('AccessorIsAllied', 'AccessorIsInAlliance') for x in [e] + pair for o in x.iter('object')):
                add('error', M_UNPACT)
            if 'ActProposeDeclareWar' in seq and not chain_war:
                add('warning', M_WAR)
        if t != 'PlayerDecisionTrigPlayEvent':
            # a rule «R owns/controls X» (region.nOwnerID == X.nCountryID) only holds when X exists; «!=», an OR or a
            # selection's expWhere (GENERIC_USSRNearDefeat) guarantee nothing
            rules = ' '.join(x for x in (P(o, 'expRession') or '' for o in e.iter('object') if o.get('type') == 'RuleDefExpression') if ' OR ' not in x)
            for v in sorted(set(re.findall(r'scratch\.objCountry(\w+)\.nCountryID', txt))):
                cv = r'\{[^}]*\}scratch\.objCountry%s\.nCountryID' % v
                owns = re.search(r'\.n(?:Owner|Controller)ID == %s|%s == [^ ]*\.n(?:Owner|Controller)ID\b' % (cv, cv), rules)
                if v != 'Player' and not owns and 'exists({Object:Single:Country}scratch.objCountry%s)' % v not in txt:
                    add('warning', '%s %s' % (M_EXISTS, v))
    return out


def _game_defs():
    """{objectDef type: (superType, {property/embedded names})} from the game's *Defs.xml files."""
    import glob
    import os
    import xml.etree.ElementTree as ET
    defs = {}
    roots = [os.path.join(C.GAME, 'system', 'game'), os.path.join(C.GAME, 'Modern Europe', 'system', 'game')]
    for f in [f for r in roots for f in glob.glob(os.path.join(r, '*.xml'))]:
        try:
            root = ET.parse(f).getroot()
        except ET.ParseError:
            continue
        for d in root.iter('objectDef'):
            names = {p.get('name') for p in d if p.tag in ('propertyDef', 'object')}
            old = defs.get(d.get('type'))
            defs[d.get('type')] = (d.get('superType') or (old[0] if old else None), names | (old[1] if old else set()))
    return defs


def _props_of(defs, t):
    out, seen = set(), set()
    while t in defs and t not in seen:
        seen.add(t)
        out |= defs[t][1]
        t = defs[t][0]
    return out


def _is_a(defs, t, base):
    seen = set()
    while t in defs and t not in seen:
        if t == base:
            return True
        seen.add(t)
        t = defs[t][0]
    return t == base


def lint_types(s, prefix=''):
    """Every object in the events is a real game type, and every field it sets exists on that type."""
    out = []
    defs = _game_defs()
    if not defs:
        return out
    for e in s.all_types(EV.EVENT_TYPES):
        lab = P(e, 'strTypeLabel') or ''
        if not lab.startswith(prefix):
            continue
        for o in [e] + list(e.iter('object')):
            t = o.get('type')
            if t not in defs:
                out.append(('error', lab, '%s %s' % (M_TYPE, t), e))
                continue
            allowed = _props_of(defs, t)
            noplayer = needs_player(defs, t) and not _has_player(o)
            fix = {'kind': 'evplayer', 'label': M_FIXPLAYER} if noplayer and _player_src(o, e, s) else None
            if t in ('ActAlterProperty', 'ActAlterPropertyImmed', 'ActIncrementProperty'):
                # 1121 Malvinas popup stuck: the game's message is the player lookup; with strPlayer it is untested in game
                out.append(('error' if noplayer else 'warning', lab, '%s %s.%s' % (M_ALTER, t, P(o, 'strPropName')), e, fix))
            elif noplayer and _is_a(defs, t, 'ActProposeTreatyDef'):
                out.append(('error', lab, '%s %s' % (M_NOPLAYER, t), e, fix))   # «unable to find player for treaty», turn 40 lock
            elif noplayer and t == 'ActSetTradeRelations':
                out.append(('error', lab, '%s %s' % (M_EMBARGO_NOPLAYER, t), e, fix))
            elif noplayer:
                out.append(('error', lab, '%s %s' % (M_NOPLAYER_ACT, t), e, fix))
            for c in o:
                n = c.get('name')
                if n and allowed and n not in allowed:
                    out.append(('error', lab, '%s %s.%s' % (M_FIELD, t, n), e))
    return out


def lint_paths(s, prefix=''):
    """«{Object:Single:Unit}scratch.x.nGOID» or «input ISA Unit AND input.nGOID»: the game refuses to load the scenario when the
    property right after a typed variable is not on that type. Only that first step is checked (later steps need each property's type)."""
    out = []
    defs = _game_defs()
    for e in s.all_types(EV.EVENT_TYPES):
        lab = P(e, 'strTypeLabel') or ''
        if not lab.startswith(prefix):
            continue
        bad = set()
        for p in e.iter('property'):
            for v in (p.get('value'), p.get('inheritFrom')):
                hits = TYPED.findall(v or '')
                isa = sorted(set(ISA.findall(v or '')))
                if len(isa) == 1:      # «input ISA A OR input ISA B»: input.x may belong to either, skip
                    hits += [(isa[0], n) for n in INPUT.findall(v)]
                bad |= {'%s.%s' % h for h in hits if h[0] in defs and h[1] not in _props_of(defs, h[0])}
        for b in sorted(bad):
            out.append(('error', lab, '%s %s' % (M_PATH, b), e))
    return out


def needs_player(defs, t):
    return any(_is_a(defs, t, b) for b in PLAYER_ACTS)


def _has_player(o):
    return any(c.get('name') == 'strPlayer' and (c.get('value') or c.get('inheritFrom') or c.get('computeFrom')) for c in o)   # value="" counts as missing


def _player_src(o, e, s):
    """(attribute, value) for the strPlayer an action lacks, as the official scenarios do: the proposing country
    (strFromCountry) if the action names it, else the player the event runs for (scratch.objPlayer), else the event's only country."""
    frm = next((c for c in o if c.get('name') == 'strFromCountry'), None)
    if frm is not None and (frm.get('value') or frm.get('inheritFrom')):
        return ('value', frm.get('value')) if frm.get('value') else ('inheritFrom', frm.get('inheritFrom'))
    if P(e, 'pathPlayer'):
        return 'inheritFrom', PLAYER_NAME
    who = [c.get('value') for g in objs(e) if g.get('type') == 'PlayerGenNames' for c in g if c.get('name') == 'strName']
    return ('value', who[0]) if len(who) == 1 and who[0] in s.countries() else None


def fix_players(s, prefix=''):
    """Puts strPlayer on every event action that needs it and lacks it. Returns notes."""
    import xml.etree.ElementTree as ET
    defs, st, notes = _game_defs(), s.s, []
    for e in s.all_types(EV.EVENT_TYPES):
        lab = P(e, 'strTypeLabel') or ''
        if not lab.startswith(prefix):
            continue
        n = 0
        for o in e.iter('object'):
            if needs_player(defs, o.get('type')) and not _has_player(o):
                src = _player_src(o, e, s)
                if src:
                    for old in [c for c in o if c.get('name') == 'strPlayer']:
                        o.remove(old)
                        st.parent.pop(old, None), st.doc_of.pop(old, None)
                    new = ET.Element('property', {'name': 'strPlayer', src[0]: src[1]})
                    o.insert(0, new)
                    st.parent[new], st.doc_of[new] = o, st.doc_of[e]   # registered like Store.set_prop does
                    n += 1
        if n:
            st.touch(e, structural=True)
            notes.append('%s: strPlayer en %d acción(es)' % (lab, n))
    return notes


def lint_players(s):
    """AI goals and region lists in country*/player*.xml («Failed to get param block», «Couldn't find region list»)."""
    out = []
    st = s.s
    countries = s.countries()
    regions = {P(r, 'strName') for r in s.regions()}
    pdata = {}
    for p in s.paths:
        b = p.replace('\\', '/').split('/')[-1]
        if b.startswith('player') and b.endswith('.xml'):
            pdata[b[6:-4]] = st.docs[p].getroot()
    for c, root in pdata.items():
        f = 'player%s.xml' % c
        blocks = {P(b, 'strName') for b in root.iter('object') if b.get('name') == 'objParameterBlocks'}
        rlists = {P(r, 'strName') for r in root.iter('object') if r.get('type') == 'RegionListParameter'}
        for g in [g for g in root.iter('object') if g.get('type') == 'HistoricalGoalRef' and P(g, 'bActive') != 'false']:
            for k in ('strTargetBlockName', 'strHistoricBlockName'):
                if P(g, k) and P(g, k) not in blocks:
                    out.append(('error', f, '%s %s (%s)' % (M_BLOCK, P(g, k), P(g, 'strName')), g))
        for sp in [x for x in root.iter('object') if x.get('type') == 'StringParameter']:
            n, v = P(sp, 'strName'), P(sp, 'strValue')
            if n == 'RegionList' and v and v not in rlists:
                out.append(('error', f, '%s %s' % (M_RLIST, v), sp))
            if n and n.startswith('Country') and n.endswith('Name') and v and v not in countries:
                out.append(('error', f, '%s %s' % (M_COUNTRY, v), sp))
        for r in [x for x in root.iter('object') if x.get('type') == 'RegionListParameter']:
            for p in r:
                if p.get('name') == 'strRegions' and p.get('value') not in regions:
                    out.append(('error', f, '%s %s (%s)' % (M_RLREG, p.get('value'), P(r, 'strName')), r))
    for c, cel in countries.items():
        have = {P(r, 'strName') for r in pdata[c].iter('object') if r.get('type') == 'RegionListParameter'} if c in pdata else set()
        for tcn in [x for x in cel.iter('object') if x.get('type') == 'TriggerCountry']:
            rl = P(tcn, 'strRegionList')
            if rl and rl not in have:
                out.append(('error', 'country%s.xml' % c, '%s %s (%s)' % (M_TRIGRL, rl, P(tcn, 'strName')), tcn))
            if P(tcn, 'strName') not in countries:
                out.append(('error', 'country%s.xml' % c, '%s %s' % (M_TRIGC, P(tcn, 'strName')), tcn))
    return out


def lint_wars(s):
    """Starting wars (gamestate War) tied to an alliance: in 1117 «Syrian Civil War» with the Axis of Resistance as attacker
    put every Axis member at war with HTS on turn 1, and NATO and the CSTO joined in by turn 7."""
    out = []
    allies = {}
    for a in [a for a in s.all_types(('Alliance', 'AllianceManager'))]:
        allies[P(a, 'strINITAllianceName')] = 1 + sum(1 for m in a.iter('object') if m.get('type') == 'AllianceMember')
    member = _alliances(s)
    for w in s.all('War'):
        for k, ck in (('strINITOffenseAllianceName', 'strINITAttackerCountryName'), ('strINITDefenseAllianceName', 'strINITDefenderCountryName')):
            a, c = P(w, k), P(w, ck)
            own = member.get(c)
            if own and a != own:     # the engine deletes the war on load («had alliance facade … lone country»)
                out.append(('error', P(w, 'strDisplayName'), '%s %s (%s)' % (M_WARLONE, c, own), w))
            elif not a:
                continue
            elif a not in allies:
                out.append(('error', P(w, 'strDisplayName'), '%s %s' % (M_WARNOALLY, a), w))
            elif a != own:
                out.append(('warning', P(w, 'strDisplayName'), '%s %s (%d)' % (M_WARALLY, a, allies[a]), w))
    return out


def _alliances(s):
    """{country: alliance name} from the starting alliances in gamestate."""
    out = {}
    for a in s.all_types(('Alliance', 'AllianceManager')):
        n = P(a, 'strINITAllianceName')
        for c in [P(a, 'strINITCountryName')] + [P(m, 'strINITCountryName') for m in a.iter('object') if m.get('type') == 'AllianceMember']:
            if c:
                out[c] = n
    return out


def lint_ai(s, prefix=''):
    """How the engine runs events for the AI (MH1 decomp, see MH1-EVENTOS-INFORME.md)."""
    out = []
    ally = _alliances(s)
    for e in s.all_types(EV.EVENT_TYPES):
        lab = P(e, 'strTypeLabel') or ''
        if not lab.startswith(prefix):
            continue
        if e.get('type') == 'PlayerDecisionDef' and P(e, 'strDefaultChoice'):
            pct = P(e, 'nDefaultChoicePercent')
            if pct and not re.fullmatch(r'\s*-?\d+\s*', pct):      # «70%», «70.0» in hand-edited scenarios: don't crash Validate
                out.append(('warning', lab, '%s nDefaultChoicePercent = %s' % (M_BADNUM, pct), e))
            elif not pct or int(pct) < 50:
                out.append(('warning', lab, '%s %s' % (M_AIPCT, pct or '0'), e))
        for o in e.iter('object'):
            if o.get('type') == 'TriggerEvalRandomChance' and P(o, 'nPercentChance') and not re.fullmatch(r'\s*-?\d+\s*', P(o, 'nPercentChance')):
                out.append(('warning', lab, '%s nPercentChance = %s' % (M_BADNUM, P(o, 'nPercentChance')), e))
            elif o.get('type') == 'TriggerEvalRandomChance' and (P(o, 'nPercentChance') or '0') == '0':
                out.append(('warning', lab, M_ZERO, e))
            if o.get('type') == 'ActProposeDeclareWar':
                hit = ['%s (%s)' % (c, ally[c]) for c in (P(o, 'strFromCountry'), P(o, 'strToCountry')) if c in ally]
                if hit:
                    out.append(('warning', lab, '%s %s' % (M_ALLYWAR, ', '.join(hit)), e))
    return out


def issues(s, prefix=''):
    """All checks in the editor's validation format."""
    st = s.s
    return [dict({'level': x[0], 'msg': '%s: %s' % (x[1], x[2]), 'id': st.eid(x[3]), 'cat': 'event'}, **({'fix': x[4]} if len(x) > 4 and x[4] else {}))
            for x in lint(s, prefix) + lint_types(s, prefix) + lint_paths(s, prefix) + lint_players(s) + lint_wars(s) + lint_ai(s, prefix)]


if __name__ == '__main__':
    if len([a for a in sys.argv[1:] if not a.startswith('-')]) < 1 + ('--prefix' in sys.argv) or {'-h', '--help'} & set(sys.argv):
        print('usage: python event_lint.py "<scenario name>" [--prefix MOD_] [--gold]')
        sys.exit(2)
    import gamepaths
    gamepaths.select('gold' if '--gold' in sys.argv else 'mh1', remember=False)    # a CLI check keeps the editor's game choice
    import editor_server as E
    ip = sys.argv.index('--prefix') + 1 if '--prefix' in sys.argv else 0
    pre = sys.argv[ip] if ip else ''
    # drop the prefix value by position: a scenario may share its name (event_lint.py MOD --prefix MOD)
    args = [a for k, a in enumerate(sys.argv) if k and k != ip and not a.startswith('--')]
    try:
        scen = E.scenario(args[0])
    except ValueError as e:      # malformed XML the game loads: show the Spanish message, not a traceback
        print(e, file=sys.stderr)
        sys.exit(2)
    except FileNotFoundError:    # unknown scenario: exit 2 like bad usage, not 1 (= lint errors)
        print('escenario no encontrado: %s' % args[0], file=sys.stderr)
        sys.exit(2)
    res = issues(scen, pre)
    for i in res:
        print('%-7s %s' % (i['level'].upper(), i['msg']))
    print('%d errors, %d warnings' % (sum(1 for i in res if i['level'] == 'error'), sum(1 for i in res if i['level'] != 'error')))
    sys.exit(1 if any(i['level'] == 'error' for i in res) else 0)
