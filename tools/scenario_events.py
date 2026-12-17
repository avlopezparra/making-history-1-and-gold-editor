"""A scenario's events, decisions and AI explained in words, and templates to create them.

- describe(s, el): a ScriptedEventDef / PlayerDecisionDef / PlayerDecisionTrigPlayEvent / DecisionPointDef in words:
  who receives it, when it fires, conditions, window (title, text, choices) and effects; links to the chain
  event → trigger → decision.
- short(s, el): one-line summary for the Events tab list.
- create_template(s, kind, p): new events (war, embargo, ideology, resources, units, culture, decision with
  choices, allied state of the same ideology). One-time effects go in a decision (like mods: the
  event repeats until answered; the AI chooses by itself and the player sees the window).
- set_when / remove_chain: change the date or turn of an event; remove an event with its trigger and its decision.
- ai_rules / ai_rule_*: what a country's AI (player<País>.xml) does, in words: whom it helps if attacked,
  whom it wants to conquer, war plans with their condition «if A and B are at war», diplomatic pressure and
  embargoes and reactions by event.
- terrains / terrain_create / terrain_delete: terrain types (TerrainType of sharedData + stringTable text).

Format analysed in ESCENARIOS_NOTAS.md («Eventos, decisiones e IA»).
"""
import copy
import datetime
import os
import re
import unicodedata
import zlib
import xml.etree.ElementTree as ET

import scenario_core as sc
from scenario_core import prop, objs

EVENT_TYPES = ('ScriptedEventDef', 'PlayerDecisionDef', 'PlayerDecisionTrigPlayEvent', 'DecisionPointDef')
KIND_ES = {'ScriptedEventDef': 'Evento', 'PlayerDecisionDef': 'Decisión (ventana)', 'PlayerDecisionTrigPlayEvent': 'Disparador de decisión',
           'DecisionPointDef': 'Punto de decisión'}
TRADE_ES = {'TRADE_RELATIONS_EMBARGOED': 'embargo', 'TRADE_RELATIONS_SANCTIONED': 'sanciones', 'TRADE_RELATIONS_FAVORED': 'trato favorable',
            'TRADE_RELATIONS_NEUTRAL': 'comercio normal'}
OPS = {'GTE': '≥', 'GT': '>', 'LTE': '≤', 'LT': '<', '==': '=', '!=': '≠'}
VAR = r'\{[^}]*\}scratch\.(\w+)((?:\.\w+)*)'
PLAYER = 'el país que recibe el evento'


# ---------------------------------------------------------------------------------------- variables (accesores)
def _ctx(el):
    """What each scratch.X variable of the event is: country, region, war between two, date… (from its accessors)."""
    ctx = {}
    for a in el.iter('object'):
        t = a.get('type') or ''
        if not t.startswith('Accessor') or t == 'AccessorRuleSet':
            continue
        out = re.match(VAR, prop(a, 'pathOutput') or '')
        if not out:
            continue
        v = out.group(1)
        P = {p.get('name'): (p.get('value'), p.get('inheritFrom')) for p in a if p.tag == 'property'}
        ref = lambda n: _ref(P.get(n, (None, None)), ctx)
        if t == 'AccessorGetCountry':
            ctx[v] = ('country', ref('strCountry'))
        elif t == 'AccessorGetRegion':
            ctx[v] = ('region', ref('strName'))
        elif t == 'AccessorIsAtWar':
            ctx[v] = ('war', ref('nCountryID'), ref('nEnemyCountryID'))
        elif t == 'AccessorIsAllied':
            ctx[v] = ('allied', ref('nCountryID'), ref('nAllyID'))
        elif t == 'AccessorGetAllCountryWars':
            ctx[v] = ('wars', ref('nCountryID'))
        elif t == 'AccessorGetCurrentDate':
            ctx[v] = ('date',)
        elif t == 'AccessorGetCurrentTurn':
            ctx[v] = ('turn',)
        elif t == 'AccessorGetRandomNumberSimple':
            ctx[v] = ('rand', P.get('nMinValue', (None,))[0], P.get('nMaxValue', (None,))[0])
        elif t in ('AccessorGetCountryRank', 'AccessorGetTeamRank'):
            ctx[v] = ('rank', ref('nCountryID') if 'nCountryID' in P else ref('nTeamID'))
        elif t == 'AccessorGetCountryAllies':
            ctx[v] = ('allies', None)
        elif t == 'AccessorGetCountryIndependenceCandidates':
            ctx[v] = ('candidates', ref('nCountryID'))
        elif t == 'AccessorGetCurrentWar':
            ctx[v] = ('curwar', ref('strCountry'), ref('strOtherCountry'))
        elif t == 'AccessorHasMilitaryAccess':
            ctx[v] = ('access', ref('strCountry'), ref('strInCountry'))
        elif t == 'AccessorHasPlayerDecisionBeenMade':
            r = next((x for x in objs(a) if x.get('name') == 'objRef'), None)
            ctx[v] = ('after',) + tuple(prop(r, n) if r is not None else None for n in ('strTypeLabel', 'strPlayer', 'strChoiceSelected'))
        else:
            ctx[v] = ('other', t.replace('Accessor', ''))
    return ctx


def _ref(pair, ctx):
    """Readable value of a property: the written value or, if inherited from a variable, what that variable is."""
    val, inh = pair if isinstance(pair, tuple) else (pair, None)
    if val is not None:
        return val
    if not inh:
        return '?'
    return _name(inh, ctx)


def _name(path, ctx):
    if 'objPlayer.objCountry' in path or path.endswith('objPlayer'):
        return PLAYER
    m = re.search(VAR, path)
    if not m:
        return path
    v = m.group(1)
    if v in ('objCountryWarAggressor', 'objCountryWarTarget', 'objCountryEventPlayer'):    # the creator's @aggressor / @target / @player
        return {'objCountryWarAggressor': 'el agresor', 'objCountryWarTarget': 'el atacado'}.get(v, PLAYER)
    k = ctx.get(v)
    if k and k[0] in ('country', 'region'):
        return k[1]
    if k and k[0] == 'candidates':
        return 'un país liberable'
    if v == 'objCandidateCountry':
        return 'el país liberable'
    return (re.sub(r'^(obj|b|n|str|date)', '', v) or v) + re.sub(r'\.(n|str|b|obj)(?=[A-Z])', '.', m.group(2) or '')


def rule_text(expr, ctx):
    e = (expr or '').strip()
    neg = e.startswith('!')
    body = e[1:].strip() if neg else e
    no = 'no ' if neg else ''
    nm = lambda v, a='': _name('{x}scratch.' + v + a, ctx)
    m = re.fullmatch(r'exists\(\s*' + VAR + r'\s*\)', body)
    if m and m.group(1).startswith('objAlliance') and not m.group(2):
        c = m.group(1)[len('objAlliance'):]
        return '%s %sestá en una alianza' % (next((PSEUDO_ES[k] for k, v in PSEUDO.items() if v[0] == c), c), no)
    if m:
        return '%s %sexiste' % (nm(m.group(1)), no)
    parts = [re.fullmatch(VAR, x.strip()) for x in body.split(' OR ')]
    if len(parts) > 1 and not neg and all(p and (ctx.get(p.group(1)) or ('',))[0] == 'after' for p in parts):
        k = ctx[parts[0].group(1)]
        return '%s respondió «%s» (cualquier elección)' % (k[2], k[1])
    m = re.fullmatch(VAR + r'\s*%\s*(\d+)\s*==\s*\d+', body)
    if m and (ctx.get(m.group(1)) or ('',))[0] == 'turn':
        return '%scada %s turnos' % ('no ' if neg else '', m.group(3))
    m = re.fullmatch(VAR, body)
    if m:
        v, attr = m.group(1), m.group(2)
        if attr == '.bSurrendered':
            return '%s %sestá rendido (sin territorio)' % (nm(v), no)
        if v == 'objPlayer' and attr == '.bAIControlled':
            return 'lo juega una persona' if neg else 'lo juega la IA'
        k = ctx.get(v)
        if k and k[0] == 'after':
            return '%s %srespondió «%s»%s' % (k[2], no, k[1], ' con «%s»' % k[3] if k[3] else '')
        if k and k[0] == 'war':
            return '%s %sestá en guerra con %s' % (k[1], no, k[2])
        if k and k[0] == 'allied':
            return '%s %sestá aliado con %s' % (k[1], no, k[2])
        if k and k[0] == 'access':
            return '%s %stiene acceso militar en %s' % (k[1], no, k[2])
        return '%s%s' % ('NO: ' if neg else '', re.sub(r'^b', '', v))
    m = re.fullmatch(VAR + r'\s*(==|!=)\s*' + VAR, body)
    if m and m.group(2) in ('.nOwnerID', '.nControllerID') and m.group(5).endswith('.nCountryID'):
        verb = 'posee' if m.group(2) == '.nOwnerID' else 'controla'
        yes = (m.group(3) == '==') != neg
        return '%s %s%s %s' % (nm(m.group(4)), '' if yes else 'no ', verb, nm(m.group(1)))
    if m and m.group(2) == '.nCountryID' and m.group(5).endswith('.nCountryID'):
        return '%s %s %s' % (nm(m.group(1)), 'es' if (m.group(3) == '==') != neg else 'no es', nm(m.group(4), m.group(5)))
    m = re.fullmatch(VAR + r"\s*(==|!=)\s*'([^']*)'", body)
    if m:
        v, attr, op, val = m.groups()
        eq = (op == '==') != neg
        if attr == '.strGovType':
            return '%s %stiene gobierno %s' % (nm(v), '' if eq else 'no ', val)
        if v == 'objScriptEvent' and attr == '.strTypeLabel':
            return 'se dispara el evento «%s»' % val
        if attr == '.strTypeLabel':
            return 'se ha respondido la decisión «%s»' % val
        if attr == '.strChoiceSelected':
            return 'la elección es «%s»' % val
        if attr == '.strPlayer':
            return 'quien responde %s %s' % ('es' if eq else 'no es', val)
        if attr == '.strTreatyDefType':
            return 'el tratado %s %s' % ('es' if eq else 'no es', val)
        return '%s%s %s %s' % (nm(v), attr, OPS.get(op, op), val)
    m = re.fullmatch(VAR + r'\s*(GTE|GT|LTE|LT|==|!=)\s*([^{\s]\S*)', body)
    if m:
        v, attr, op, val = m.groups()
        k = ctx.get(v) or ()
        if k[:1] == ('date',):
            return {'GTE': 'desde el %s', 'GT': 'después del %s', 'LT': 'antes del %s', 'LTE': 'hasta el %s', '==': 'el día %s'}.get(op, 'fecha ' + op + ' %s') % val
        if k[:1] == ('turn',):
            return {'==': 'en el turno %s', 'GTE': 'desde el turno %s', 'GT': 'después del turno %s', 'LT': 'antes del turno %s', 'LTE': 'hasta el turno %s'}.get(op, 'turno ' + op + ' %s') % val
        if k[:1] == ('rand',) and v == 'nOutcomeRoll':     # «La suerte decide»: one roll, a range per outcome
            return 'dado (1–100) %s %s' % (OPS.get(op, op), val)
        if k[:1] == ('rand',):
            try:
                pct = round(100.0 * (int(val) - int(k[1]) + (1 if op in ('LTE', 'GTE') else 0)) / (int(k[2]) - int(k[1]) + 1))
                return 'azar: %d %% de probabilidad' % (pct if op in ('LTE', 'LT') else 100 - pct)
            except (TypeError, ValueError):
                pass
            return 'número al azar %s %s' % (OPS.get(op, op), val)
        if k[:1] == ('rank',):
            return 'puesto de %s en la clasificación %s %s' % (k[1], OPS.get(op, op), val)
        return '%s %s %s' % (re.sub(r'^(n|str)', '', v) + attr, OPS.get(op, op), val)
    m = re.fullmatch(r'sizeOf\(\s*' + VAR + r'\s*\)\s*(GTE|GT|LTE|LT|==|!=)\s*(\d+)', body)
    if m:
        v, _a, op, val = m.groups()
        k = ctx.get(v) or ()
        if k[:1] == ('wars',):
            if (op, val) in (('LTE', '0'), ('==', '0'), ('LT', '1')):
                return '%s no está en ninguna guerra' % k[1]
            if (op, val) in (('GTE', '1'), ('GT', '0')):
                return '%s está en alguna guerra' % k[1]
            return 'número de guerras de %s %s %s' % (k[1], OPS.get(op, op), val)
        if k[:1] == ('candidates',):
            return '%s tiene países que puede liberar' % k[1] if (op, val) in (('GTE', '1'), ('GT', '0')) else 'países liberables %s %s' % (OPS.get(op, op), val)
        return 'cantidad de %s %s %s' % (re.sub(r'^obj', '', v), OPS.get(op, op), val)
    return re.sub(VAR, lambda x: _name(x.group(0), ctx), e)


# ---------------------------------------------------------------------------------------- acciones
def action_text(a, ctx):
    t = a.get('type') or ''
    P = {p.get('name'): (p.get('value'), p.get('inheritFrom') or p.get('computeFrom')) for p in a if p.tag == 'property'}
    g = lambda n: _ref(P.get(n, (None, None)), ctx) if n in P else None
    who = g('strFromCountry') or (PLAYER if 'strPlayer' in P or t.startswith('ActPropose') else None)
    if t == 'ActProposeDeclareWar':
        return '%s declara la guerra a %s' % (who or PLAYER, g('strToCountry'))
    if t == 'ActSetTradeRelations':
        rel = TRADE_ES.get(g('eTradeRelations') or 'TRADE_RELATIONS_NEUTRAL', g('eTradeRelations'))
        return '%s pone %s a %s' % (P.get('strPlayer', (None,))[0] or PLAYER, rel, g('strCountry'))
    if t == 'ActSetCountryFlagName':
        return '%s cambia su bandera a %s' % (g('strCountryName'), g('strFlagName'))
    if t == 'ActSetCountryGov':
        return '%s cambia su ideología a %s' % (g('strCountry'), g('strGovType'))
    if t == 'ActIncResourceStock':
        n = g('nIncrement') or '0'
        return '%s %s %s de %s' % (g('strCountry'), 'pierde' if n.startswith('-') else 'recibe', n.lstrip('-'), g('strResource'))
    if t == 'ActIncTreasury':
        return '%s recibe %s de dinero' % (g('strCountry'), g('nIncrement'))
    if t == 'ActGrantIndependence':
        return '%s concede la independencia a %s (aparece o se libera %s)' % (g('strFromCountry'), g('strToCountry'), g('strToCountry'))
    if t == 'ActCountrySurrender':
        return '%s se rinde ante %s (anexión)' % (g('strLosingCountryName'), g('strWinningCountryName'))
    if t == 'ActDevCreateUnits':
        return '%s recibe %s × %s en %s («%s»)' % (g('strCountryName'), g('nNumUnits'), g('strUnitTemplate'), g('strRegionName'), g('strUnitName') or '')
    if t in ('ActTransferRegionOwnership', 'ActTransferRegionControl'):
        return 'la región %s pasa %s %s' % (g('nRegionID'), 'a ser de' if t.endswith('Ownership') else 'a estar controlada por',
                                            g('nNewCountryID'))
    if t == 'ActDevCompleteResearchProject':
        return '%s completa la investigación %s' % (g('strCountry'), g('strProjectName'))
    if t in ('ActIncResearchProjectPoints', 'ActDecResearchProjectPoints'):
        return '%s %s %s puntos en %s' % (g('strCountry'), 'gana' if 'Inc' in t else 'pierde', g('nAmount'), g('strProjectName'))
    if t == 'ActSetNewCapital':
        return '%s traslada su capital a %s (%s)' % (g('strCountry'), g('strCity'), g('strRegion'))
    if t == 'ActProposeDefensePact':
        return '%s propone un pacto de defensa a %s' % (g('strFromCountry'), g('strToCountry'))
    if t == 'ActFormMilitaryAccess':
        return '%s obtiene acceso militar de %s' % (g('strFromCountry'), g('strToCountry'))
    if t == 'ActCancelDefensePact':
        return 'cancela el pacto de defensa con %s' % g('strCountry')
    if t == 'ActSetCountryInternationalPosition':
        return '%s cambia su postura internacional a %s' % (g('nCountryID'), (g('ePosition') or '').split('__')[-1])
    if t == 'ActSetCountryAggressiveNature':
        return '%s cambia su agresividad a %s' % (g('nCountryID'), g('nAggression'))
    if t in ('ActIncProducerBaseOutput', 'ActDecProducerBaseOutput'):
        return 'la producción de %s %s %s' % (g('nGOID'), 'sube' if t.startswith('ActInc') else 'baja', g('nAmount'))
    if t in ('ActAddCityWorkOrderIPUBonus', 'ActAddCityWorkOrderIPUPenalty'):
        return '%s %s %s IPU' % (g('nCityGOID'), 'gana' if t.endswith('Bonus') else 'pierde', g('nIPUBonus') or g('nIPUPenalty'))
    if t == 'ActIncDipRelations':
        return 'relación de %s con %s %s %s' % (g('nSourceCountryID'), g('nTargetCountryID'), '−' if (g('nAmount') or '').startswith('-') else '+', (g('nAmount') or '').lstrip('-'))
    if t == 'ActDevCompleteResearchProject':
        return '%s completa la investigación %s' % (g('strCountry'), g('strProjectName'))
    if t in ('ActIncResearchProjectPoints', 'ActDecResearchProjectPoints'):
        return '%s %s %s puntos a la investigación %s' % (g('strCountry'), 'suma' if t.startswith('ActInc') else 'resta', g('nAmount'), g('strProjectName'))
    if t == 'ActSetNewCapital':
        return '%s traslada su capital a %s (%s)' % (g('strCountry'), g('strCity'), g('strRegion'))
    if t == 'ActSetCountryInternationalPosition':
        return '%s pasa a posición %s' % (g('nCountryID'), (g('ePosition') or '').replace('PLAYER_INTERNATIONAL_POSITION__', ''))
    if t == 'ActSetCountryAggressiveNature':
        return 'agresividad de %s = %s' % (g('nCountryID'), g('nAggression'))
    if t == 'ActProposeDefensePact':
        return '%s propone un pacto defensivo a %s' % (who or PLAYER, g('strToCountry'))
    if t == 'ActFormMilitaryAccess':
        return '%s da acceso militar a %s' % (who or PLAYER, g('strToCountry'))
    if t in ('ActAcceptTreaty', 'ActRejectTreaty'):
        return '%s el tratado propuesto' % ('acepta' if 'Accept' in t else 'rechaza')
    if t in ('ActJoinAllianceWar', 'ActRejectAllianceWar'):
        return '%s a la guerra de su alianza' % ('se une' if 'Join' in t else 'no se une')
    if t == 'ActIncRegionPop':
        return 'la población de %s cambia en %s' % (g('strRegion'), g('nIncrement'))
    if t == 'ActSetRegionController':
        return '%s pasa a estar controlada por %s' % (g('strRegion'), g('strController'))
    if t in ('ActAlterProperty', 'ActAlterPropertyImmed') and g('strPropName') == 'strCulture':
        return 'la región %s pasa a cultura %s (experimental)' % (g('nGOID'), g('strNewValue'))
    if t == 'ActActionRepeater':
        inner = [action_text(c, ctx) for c in objs(a)]
        return 'para cada uno de «%s»: %s' % (_name(g('pathManyObjects') or '', ctx), '; '.join(inner))
    if re.fullmatch(r'Act(Propose|Form)(Separate|Alliance)Peace(Concessions|EndWar)', t):
        war = ctx.get((re.search(VAR, P.get('nWarID', ('', ''))[1] or '') or [None, None])[1]) or ()
        vs = ' con %s' % war[2] if war[:1] == ('curwar',) else ''
        return '%s %s la paz%s (%s%s)' % (P.get('strPlayer', (None,))[0] or PLAYER, 'firma' if 'Form' in t else 'ofrece', vs,
                                          'separada' if 'Separate' in t else 'de su alianza', ', cede lo conquistado' if g('bCedeConqueredRegions') == 'true' else '')
    if t == 'ActDevFormDefensePact':
        return '%s y %s quedan aliados (alianza forzada, experimental)' % (g('strFromCountry'), g('strToCountry'))
    if t == 'ActEstablishCountry':
        return 'aparece %s en %s' % (g('strCountry'), g('strRegion'))
    if t == 'ActDynProposeTreatyDef':
        return 'propone un tratado' + (' a %s' % g('strToCountry') if 'strToCountry' in P else '')
    vals = ', '.join('%s=%s' % (k, _ref(v, ctx)) for k, v in P.items())
    return '%s (%s)' % (t.replace('Act', ''), vals)


def _effects(holder, ctx, name):
    out = []
    for ce in objs(holder):
        if ce.get('name') == name and ce.get('type') == 'CustomEffectDefActions':
            # per-effect conditions (peace by alliance, «La suerte decide» ranges): without them every block looks like it runs
            out.append({'label': prop(ce, 'strLabel') or '', 'actions': [action_text(a, ctx) for a in objs(ce) if (a.get('type') or '').startswith('Act')],
                        'conditions': [r for c in _conditions(ce, ctx) for r in c['rules']]})
    return out


def _conditions(holder, ctx):
    out = []
    for rs in objs(holder):
        if rs.get('type') == 'AccessorRuleSet':
            rules = [rule_text(prop(r, 'expRession'), ctx) for r in rs.iter('object') if r.get('type') == 'RuleDefExpression']
            out.append({'label': prop(rs, 'strDebugLabel') or '', 'rules': _merge_exists(rules)})
    return out


def _merge_exists(rules):
    """«X exists» + «X is surrendered» = «X does not exist (surrendered)»; «X exists» + «X is not surrendered» = «X exists»."""
    out = []
    for r in rules:
        m = re.fullmatch(r'(.+?) (no )?está rendido \(sin territorio\)', r)
        if m and out and out[-1] == '%s existe' % m.group(1):
            out[-1] = '%s existe' % m.group(1) if m.group(2) else '%s no existe (rendido, sin territorio)' % m.group(1)
            continue
        out.append(r)
    return out


def _who(el):
    gen = next((g for g in objs(el) if g.get('name') == 'objPlayerGen'), None)
    if gen is None:
        return ''
    if gen.get('type') == 'PlayerGenAll':
        return 'todos los países'
    names = [p.get('value') for p in gen if p.tag == 'property' and p.get('name') == 'strName']
    return ', '.join(names) or gen.get('type')


def _texts(s, holder):
    """Title, description and effect shown (ArgumentList «Display Data»): text, element id and whether it can be edited."""
    out = {}
    for al in objs(holder):
        if al.get('type') != 'ArgumentList' or prop(al, 'strName') != 'Display Data':
            continue
        for a in objs(al):
            n = prop(a, 'strName')
            node = next((p for p in a if p.tag == 'property' and p.get('name') == 'strValue'), None)
            if node is None:
                out[n] = {'id': s.s.eid(a), 'text': '', 'editable': True}
            elif node.get('value') is not None:
                out[n] = {'id': s.s.eid(a), 'text': node.get('value'), 'editable': True}
            else:
                cf = node.get('computeFrom') or node.get('inheritFrom') or ''
                sid = re.search(r'F?SID\.[\w.]+', cf)
                txt = _string(s, sid.group(0)) if sid else None
                out[n] = {'id': s.s.eid(a), 'text': txt or cf, 'editable': False, 'sid': sid.group(0) if sid else None}
    return out


_FEEDBACK = {}


def _string(s, sid):
    if sid in s.strings:
        return s.strings[sid]
    if not _FEEDBACK:
        for f in ('stringTableFeedback.xml', 'stringTableGame.xml'):
            p = os.path.join(sc.GAME, 'system', 'locale', 'en', f)
            if os.path.exists(p):
                try:
                    for x in ET.parse(p).getroot():
                        if x.get('id'):
                            _FEEDBACK[x.get('id')] = x.get('value')
                except ET.ParseError:
                    pass
    return _FEEDBACK.get(sid)


def _trigger(el, ctx):
    te = next((t for t in objs(el) if t.get('name') in ('objTriggerEval', 'objEvalRule')), None)
    if te is None:
        return '', None
    t = te.get('type')
    if t == 'TriggerEvalRandomChance':
        pct = prop(te, 'nPercentChance') or '100'
        txt = 'cada turno en que se cumplan las condiciones' + ('' if pct == '100' else ', con %s %% de probabilidad' % pct)
    elif t == 'TriggerEvalUntilTurn':
        txt = 'se comprueba hasta el turno %s' % prop(te, 'nTurn')
    elif t == 'TriggerEvalUntilAnsweredPlayerDecision':
        txt = 'cada turno hasta que se responda la decisión «%s»' % prop(te, 'strDecisionType')
    elif t == 'TriggerEvalUntilAnsweredPlayerDecisionThisTurn':
        txt = 'hasta que se responda «%s» (se reinicia cada turno)' % prop(te, 'strDecisionType')
    else:
        txt = t
    return txt, te


def _index(s):
    idx = {}
    for el in s.all_types(EVENT_TYPES):
        lab = prop(el, 'strTypeLabel')
        if lab:
            idx.setdefault((el.get('type'), lab), el)
    return idx


def _fires_on(el):
    """Label of the event a PlayerDecisionTrigPlayEvent fires (condition strTypeLabel == '...')."""
    for r in el.iter('object'):
        if r.get('type') == 'RuleDefExpression':
            m = re.search(r"objScriptEvent\.strTypeLabel == '([^']*)'", prop(r, 'expRession') or '')
            if m:
                return m.group(1)
    return None


def describe(s, el):
    t = el.get('type')
    ctx = _ctx(el)
    st = s.s
    lab = prop(el, 'strTypeLabel') or ''
    d = {'id': st.eid(el), 'type': t, 'kind': KIND_ES.get(t, t), 'label': lab, 'who': _who(el), 'file': os.path.basename(st.doc_of.get(el, '')),
         'trigger': '', 'conditions': [], 'effects': [], 'choices': [], 'links': [], 'when': when(el)}
    d['class'], d['class_expl'], d['generic'] = event_class(s, el)
    trig_txt, te = _trigger(el, ctx)
    d['trigger'] = trig_txt
    d['conditions'] = _conditions(te if te is not None else el, ctx)
    if t in ('PlayerDecisionDef', 'DecisionPointDef') and te is not None:
        d['conditions'] = _conditions(el, ctx) + d['conditions']
    d['effects'] = _effects(el, ctx, 'objEffects')
    if t == 'PlayerDecisionDef':
        tx = _texts(s, el)
        d['title'], d['desc'] = tx.get('strTitle'), tx.get('strDesc')
        ai, ai_pct, pl = prop(el, 'strDefaultChoice'), prop(el, 'nDefaultChoicePercent'), prop(el, 'strDefaultChoicePlayer')
        d['ai'] = {'choice': ai, 'pct': ai_pct, 'player': pl}
        for ch in objs(el):
            if ch.get('type') != 'PlayerDecisionChoiceDefCustom':
                continue
            ctxt = _texts(s, ch)
            cl = prop(ch, 'strLabel')
            d['choices'].append({'id': st.eid(ch), 'label': cl, 'title': ctxt.get('strTitle'), 'desc': ctxt.get('strDesc'),
                                 'effects': _effects(ch, ctx, 'objChoiceEffects'), 'ai': cl == ai, 'player_default': cl == pl})
    idx = _index(s)
    link = lambda e, rel: d['links'].append({'id': st.eid(e), 'label': prop(e, 'strTypeLabel'), 'kind': KIND_ES.get(e.get('type')), 'rel': rel})
    if t == 'ScriptedEventDef':
        if te is not None and prop(te, 'strDecisionType'):
            dec = idx.get(('PlayerDecisionDef', prop(te, 'strDecisionType')))
            if dec is not None:
                link(dec, 'se repite hasta que se responda')
                d['outcome'] = _outcome(s, dec)
        for (k, l), e in idx.items():
            if k == 'PlayerDecisionTrigPlayEvent' and _fires_on(e) == lab:
                link(e, 'lo escucha')
                dec = idx.get(('PlayerDecisionDef', prop(e, 'strTypeToTrigger')))
                if dec is not None and not any(x['id'] == st.eid(dec) for x in d['links']):
                    link(dec, 'abre la ventana')
                    d.setdefault('outcome', _outcome(s, dec))
    elif t == 'PlayerDecisionTrigPlayEvent':
        src = _fires_on(el)
        ev = idx.get(('ScriptedEventDef', src)) if src else None
        if ev is not None:
            link(ev, 'se activa con')
        if not src:
            d['trigger'] = 'cuando ocurre: %s' % (prop(el, 'otPlayEventType') or '').replace('PlayEvent', '')
        dec = idx.get(('PlayerDecisionDef', prop(el, 'strTypeToTrigger')))
        if dec is not None:
            link(dec, 'abre la ventana')
    elif t == 'PlayerDecisionDef':
        for (k, l), e in idx.items():
            if k == 'PlayerDecisionTrigPlayEvent' and prop(e, 'strTypeToTrigger') == lab:
                link(e, 'la abre')
                src = _fires_on(e)
                if src and ('ScriptedEventDef', src) in idx:
                    link(idx[('ScriptedEventDef', src)], 'evento de origen')
        if not d['who']:                                  # create_decision puts the country on the trigger / source event, not on the decision
            d['who'] = next((w for w in (_who(st.get(x['id'])) for x in d['links']) if w), '')
    if d.get('outcome') and d['who'] and ',' not in d['who'] and d['who'] != 'todos los países':
        d['outcome'] = [x.replace(PLAYER, d['who']) for x in d['outcome']]
    return d


def _outcome(s, dec):
    """What happens when answering an event's window: [«button»: effects (AI)]."""
    ctx = _ctx(dec)
    ai = prop(dec, 'strDefaultChoice')
    out = []
    for ch in objs(dec):
        if ch.get('type') == 'PlayerDecisionChoiceDefCustom':
            t = (_texts(s, ch).get('strTitle') or {}).get('text') or prop(ch, 'strLabel')
            acts = [('(si %s) ' % ' y '.join(e['conditions']) if e['conditions'] else '') + '; '.join(e['actions'])
                    for e in _effects(ch, ctx, 'objChoiceEffects') if e['actions']]
            out.append('«%s»: %s%s' % (t, '; '.join(acts) or 'nada', ' (la IA elige esta, %s %%)' % (prop(dec, 'nDefaultChoicePercent') or '100') if prop(ch, 'strLabel') == ai else ''))
    return out


def short(s, el):
    """One line for the list: what it does (the effects or, if none, its window's title)."""
    t = el.get('type')
    ctx = None
    acts = []
    for a in el.iter('object'):
        if (a.get('type') or '').startswith('Act') and a.get('type') != 'ActActionRepeater':
            ctx = ctx if ctx is not None else _ctx(el)
            acts.append(action_text(a, ctx))
            if len(acts) >= 2:
                break
    if t == 'PlayerDecisionDef':
        tx = _texts(s, el).get('strTitle')
        if tx and tx['text']:
            return '«%s»%s' % (tx['text'][:60], (': ' + acts[0]) if acts else '')
    if t == 'PlayerDecisionTrigPlayEvent':
        return '→ %s' % prop(el, 'strTypeToTrigger')
    if not acts and t == 'ScriptedEventDef':       # its effects are in the window it opens
        te = next((x for x in objs(el) if x.get('name') == 'objTriggerEval'), None)
        dec = _decisions(s).get(prop(te, 'strDecisionType')) if te is not None else None
        if dec is not None:
            return 'ventana: ' + short(s, dec)
    return '; '.join(acts)


def _decisions(s):
    """Decisions by label (recomputed at most every 3 s: the tab's list asks for one per row)."""
    import time
    c = getattr(s, '_dec_cache', None)
    if c is None or time.time() - c[0] > 3:
        c = (time.time(), {prop(e, 'strTypeLabel'): e for e in s.all_types(('PlayerDecisionDef',))})
        s._dec_cache = c
    return c[1]


# ---------------------------------------------------------------------------------------- clase de evento
# (label pattern, class, explanation) — the GENERIC_/Generic_/SCRIPTEDEVENT_ ones come from the game (ScenarioDefaults)
EVENT_CLASSES = [
    (r'Lost_Homeland_Crisis', 'Crisis por perder la patria', 'el país pierde regiones de su patria: ventana de crisis (rendirse, seguir luchando…)'),
    (r'Restore_Original_Capital', 'Recuperar la capital original', 'el país reconquista su capital original: decide si la vuelve a hacer capital'),
    (r'CityNuked', 'Ciudad atacada con bomba atómica', 'respuesta de la IA cuando bombardean una de sus ciudades con una bomba atómica'),
    (r'LiberateCountryDecision', 'Estado aliado de la misma ideología', 'al conquistar la capital histórica de un país liberable, crearlo como aliado con la misma ideología'),
    (r'(Axis|Allies|Allied|Central)Eligibility', 'Unirse a un bando', 'un país decide si entra en el Eje, los Aliados o las Potencias Centrales'),
    (r'NearDefeat', 'País al borde de la derrota', 'el país está casi derrotado: rendición, paz separada o seguir'),
    (r'Liberation', 'Liberación de un país', 'un país liberado (o por liberar) vuelve a existir'),
    (r'Formable', 'Formar un país', 'un país que reúne ciertas regiones puede formar otro mayor'),
    (r'Puppet', 'Estado títere', 'crear un estado títere en territorio conquistado'),
    (r'Coup|Revolt|Revolution', 'Golpe o revuelta', 'cambio de gobierno o levantamiento interno'),
    (r'Research_?Breakthrough', 'Avance en investigación', 'puntos extra de investigación'),
    (r'ResearchSetback', 'Retraso en investigación', 'se pierden puntos de investigación'),
    (r'ProducerExpand', 'Ampliación de producción', 'una mina, pozo o granja produce más'),
    (r'WorkerMorale', 'Moral de los trabajadores', 'sube o baja la producción de las fábricas'),
    (r'TreatyProposed', 'Respuesta a un tratado', 'la IA responde a un tratado propuesto (alianza, paz, comercio, acceso…)'),
    (r'JoinAllianceWar', 'Unirse a la guerra de la alianza', 'un miembro de una alianza decide si entra en la guerra de sus aliados'),
    (r'ALERT_PathInvasion', 'Aviso de paso de tropas', 'tropas extranjeras quieren cruzar su territorio'),
    (r'PartisanUprising', 'Levantamiento partisano', 'aparecen partisanos en regiones ocupadas'),
    (r'^\d{4}$', 'Tecnología por año', 'al llegar la fecha todos completan la investigación de ese año'),
]
EFFECT_CLASSES = [('ActProposeDeclareWar', 'Declaración de guerra'), ('ActSetTradeRelations', 'Embargo / comercio'), ('ActSetCountryGov', 'Cambio de ideología'),
                  ('ActGrantIndependence', 'Crear o liberar un país'), ('ActCountrySurrender', 'Anexión'), ('ActIncResourceStock', 'Ayuda de recursos'),
                  ('ActTransferRegion', 'Cesión de regiones'), ('ActDevCreateUnits', 'Unidades nuevas'), ('ActAlterProperty', 'Cambio de cultura'),
                  ('ActIncDipRelations', 'Relaciones diplomáticas'), ('ActDevCompleteResearchProject', 'Investigación'), ('ActProposeDefensePact', 'Pacto defensivo')]


def is_generic(label):
    return bool(re.match(r'(GENERIC|Generic|SCRIPTEDEVENT)_', label or ''))


def event_class(s, el):
    """(class, explanation, generic): what kind of event it is, by its label or, if not recognized, by what it does."""
    lab = prop(el, 'strTypeLabel') or ''
    gen = is_generic(lab)
    for pat, name, expl in EVENT_CLASSES:
        if re.search(pat, lab):
            return name, expl, gen
    target = el
    if el.get('type') == 'ScriptedEventDef':
        te = next((x for x in objs(el) if x.get('name') == 'objTriggerEval'), None)
        dec = _decisions(s).get(prop(te, 'strDecisionType')) if te is not None else None
        target = dec if dec is not None else el
    elif el.get('type') == 'PlayerDecisionTrigPlayEvent':
        dec = _decisions(s).get(prop(el, 'strTypeToTrigger'))
        target = dec if dec is not None else el
    types = {a.get('type') for a in target.iter('object')}
    for t, name in EFFECT_CLASSES:
        if any((x or '').startswith(t) for x in types):
            return name, '', gen
    return 'Otro', '', gen


# ---------------------------------------------------------------------------------------- fecha / turno
def when(el):
    out = {}
    for r in el.iter('object'):
        if r.get('type') == 'RuleDefExpression':
            e = prop(r, 'expRession') or ''
            m = re.search(r'dateGameDate (GTE|GT|==) (\d\d/\d\d/\d{4})', e)
            if m:
                out['date'] = m.group(2)
            m = re.search(r'nGameTurn (==|GTE) (\d+)', e)
            if m:
                out['turn'] = int(m.group(2))
    return out


def check_date(d):
    """MM/DD/AAAA of a day that exists, from 1601 on; else the game aborts loading the whole scenario
    («CDate::CreateFromYearMonthDay - Got invalid month 13»). Returns the date."""
    m = re.fullmatch(r'(\d\d)/(\d\d)/(\d{4})', str(d).strip())
    try:
        datetime.date(int(m.group(3)), int(m.group(1)), int(m.group(2)))
    except (AttributeError, ValueError):
        raise ValueError('fecha no válida (MM/DD/AAAA)') from None
    if int(m.group(3)) < 1601:
        raise ValueError('el juego no admite fechas anteriores a 1601')
    return m.group(0)


def _event(st, i):
    """The element of event id i, or «ese evento ya no existe» (unknown id, or already removed: Store keeps removed ones)."""
    try:
        el = st.get(i)
    except (KeyError, ValueError, TypeError):
        el = None
    par = st.parent.get(el) if el is not None else None
    if par is None or not any(c is el for c in par):
        raise ValueError('ese evento ya no existe')
    return el


def set_when(s, i, date=None, turn=None):
    """Changes the date (MM/DD/AAAA) or turn of an event (and of those of its chain); turns a turn embargo into
    a future-date one and vice versa."""
    st = s.s
    el = _event(st, i)
    if date:
        date = check_date(date)
    chain = [el] + [st.get(x['id']) for x in describe(s, el)['links']]
    n = 0
    for e in chain:
        for rs in [r for r in e.iter('object') if r.get('type') == 'AccessorRuleSet']:
            rules = [r for r in objs(rs) if r.get('type') == 'RuleDefExpression']
            for r in rules:
                ex = prop(r, 'expRession') or ''
                if re.search(r'dateGameDate (GTE|GT|==) \d', ex) or re.search(r'nGameTurn (==|GTE) \d', ex):
                    acc = next((a for a in objs(rs) if a.get('type') in ('AccessorGetCurrentDate', 'AccessorGetCurrentTurn')), None)
                    if date:
                        if acc is not None and acc.get('type') != 'AccessorGetCurrentDate':
                            acc.set('type', 'AccessorGetCurrentDate')
                            st.set_prop(acc, 'pathOutput', '{Date:Single}scratch.dateGameDate')
                        st.set_prop(r, 'expRession', '{Date:Single}scratch.dateGameDate GTE %s' % date)
                        st.set_prop(rs, 'strDebugLabel', 'Date is %s or later' % date)
                    else:
                        if acc is not None and acc.get('type') != 'AccessorGetCurrentTurn':
                            acc.set('type', 'AccessorGetCurrentTurn')
                            st.set_prop(acc, 'pathOutput', '{int:Single}scratch.nGameTurn')
                        op = '==' if '==' in ex else 'GTE'
                        st.set_prop(r, 'expRession', '{int:Single}scratch.nGameTurn %s %d' % (op, int(turn)))
                        st.set_prop(rs, 'strDebugLabel', 'Turn is %d%s' % (int(turn), '' if op == '==' else ' or later'))
                    st.touch(rs)
                    n += 1
        te = next((t for t in objs(e) if t.get('type') == 'TriggerEvalUntilTurn'), None)
        if te is not None:
            if date:          # «until turn N» with a date makes no sense: it becomes repeated every turn (with its condition)
                te.set('type', 'TriggerEvalRandomChance')
                for p in [p for p in te if p.tag == 'property' and p.get('name') == 'nTurn']:
                    te.remove(p)
                st.set_prop(te, 'nPercentChance', '100')
                st.touch(te, structural=True)
            else:
                st.set_prop(te, 'nTurn', str(int(turn) + 1))
    if not n:
        raise ValueError('este evento no tiene una condición de fecha o de turno que cambiar')
    return ['%s: ahora %s' % (prop(el, 'strTypeLabel'), ('desde el %s' % date) if date else ('en el turno %d' % int(turn)))]


def remove_chain(s, i):
    """Removes an event and its chain (trigger and decision) if no other event uses them."""
    st = s.s
    el = _event(st, i)
    d = describe(s, el)
    gone = [el] + [st.get(x['id']) for x in d['links']]
    notes = []
    for e in gone:
        if st.parent.get(e) is not None and any(c is e for c in st.parent[e]):     # a link already removed stays in Store
            st.remove(e)
            notes.append('quitado %s «%s»' % (KIND_ES.get(e.get('type'), e.get('type')), prop(e, 'strTypeLabel')))
    return notes


# ---------------------------------------------------------------------------------------- plantillas
def _x(v):
    return (str(v) if v is not None else '').replace('&', '&amp;').replace('"', '&quot;').replace('<', '&lt;').replace('>', '&gt;')


# countries known only when the event runs: the player it runs for, and the two sides of a war declaration (passed to the
# window with pathTriggerProps). _w names their variable; _resolve turns value="@…" into the inheritFrom the game reads
PSEUDO = {'@player': ('EventPlayer', '{Object:Single:Player}scratch.objPlayer.objCountry.strName'),
          '@aggressor': ('WarAggressor', '{Object:Single:Country}scratch.objCountryWarAggressor.strName'),
          '@target': ('WarTarget', '{Object:Single:Country}scratch.objCountryWarTarget.strName')}


PSEUDO_ES = {'@player': 'el país del evento', '@aggressor': 'el agresor', '@target': 'el atacado'}       # what the user reads
PSEUDO_EN = {'@player': 'Our nation', '@aggressor': 'The aggressor', '@target': 'The attacked country'}   # in-game texts (titles)


def _readable(text, names=PSEUDO_ES):
    """Text shown to the user (or in game, names=PSEUDO_EN) with the pseudo-countries by name, never '@player'."""
    return re.sub(r'@(player|aggressor|target)\b', lambda m: names[m.group(0)], text or '')


def _w(x):
    return PSEUDO[x][0] if x in PSEUDO else re.sub(r'\W', '', x or '')


def _resolve(xml):
    return re.sub(r'value="(@player|@aggressor|@target)"', lambda m: 'inheritFrom="%s"' % PSEUDO[m.group(1)][1], xml)


def _a(x):
    """_w folded to ASCII (á->a, ñ->n): console.exe cannot type other characters, so event/choice labels use this."""
    return re.sub(r'[^A-Za-z0-9_]', '', unicodedata.normalize('NFKD', x or '').encode('ascii', 'ignore').decode())


def _int(v, what):
    """int() with a message the editor can show (the AI chat and hand-typed forms can send anything)."""
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        raise ValueError('%s debe ser un número' % what) from None


def _unique_label(s, base):
    """base, or base_2, base_3… if an event (or its _Decision) already uses it: a repeated label is a Validate error (M_DUP)."""
    used = {prop(e, 'strTypeLabel') for e in s.all_types(EVENT_TYPES)}
    lab, k = base, 2
    while lab in used or lab + '_Decision' in used:
        lab, k = '%s_%d' % (base, k), k + 1
    return lab


def _country_set(label, names):
    """Condition «these countries exist and are not surrendered» (and leaves their variables for the effects)."""
    acc, rules = [], []
    for n in names:
        v = 'objCountry' + _w(n)
        acc.append('<object type="AccessorGetCountry" name="objAccessors"><property name="pathOutput" value="{Object:Single:Country}scratch.%s"/>'
                   '<property name="strCountry" value="%s"/></object>' % (v, _x(n)))
        rules.append('<object type="RuleDefExpression" name="objRules"><property name="expRession" value="exists({Object:Single:Country}scratch.%s)"/></object>' % v)
        rules.append('<object type="RuleDefExpression" name="objRules"><property name="expRession" value="!{Object:Single:Country}scratch.%s.bSurrendered"/></object>' % v)
    return _set(label, ''.join(acc) + ''.join(rules))


def _set(label, inner):
    return ('<object type="AccessorRuleSet" name="objConditions"><property name="strDebugLabel" value="%s"/>'
            '<property name="pathPlayer" value="{Object:Single:Player}scratch.objPlayer"/>%s</object>' % (_x(label), inner))


def _when_set(w):
    if w.get('date'):
        w = dict(w, date=check_date(w['date']))
        return _set('Date is %s or later' % w['date'],
                    '<object type="AccessorGetCurrentDate" name="objAccessors"><property name="pathOutput" value="{Date:Single}scratch.dateGameDate"/></object>'
                    '<object type="RuleDefExpression" name="objRules"><property name="expRession" value="{Date:Single}scratch.dateGameDate GTE %s"/></object>' % w['date'])
    if w.get('turn'):
        n = _int(w['turn'], 'el turno')
        return _set('Turn is %d or later' % n,
                    '<object type="AccessorGetCurrentTurn" name="objAccessors"><property name="pathOutput" value="{int:Single}scratch.nGameTurn"/></object>'
                    '<object type="RuleDefExpression" name="objRules"><property name="expRession" value="{int:Single}scratch.nGameTurn GTE %d"/></object>' % n)
    return ''


def _chance_set(pct):
    # not «pct or 100»: 0 became 100 and the event always fired
    pct = 100 if pct is None or str(pct).strip() == '' else _int(pct, 'la probabilidad')
    if not 1 <= pct <= 100:
        raise ValueError('la probabilidad debe estar entre 1 y 100 %')
    if pct == 100:
        return ''
    return _set('Random %d percent' % pct,
                '<object type="AccessorGetRandomNumberSimple" name="objAccessors"><property name="pathOutput" value="{int:Single}scratch.nRandomRoll"/>'
                '<property name="nMinValue" value="1"/><property name="nMaxValue" value="100"/></object>'
                '<object type="RuleDefExpression" name="objRules"><property name="expRession" value="{int:Single}scratch.nRandomRoll LTE %d"/></object>' % pct)


def _not_at_war_set(a, b, at=False):
    va, vb = 'objCountry' + _w(a), 'objCountry' + _w(b)
    return _set('%s and %s are %sat war' % (a, b, '' if at else 'not '),
                '<object type="AccessorGetCountry" name="objAccessors"><property name="pathOutput" value="{Object:Single:Country}scratch.%s"/><property name="strCountry" value="%s"/></object>'
                '<object type="AccessorGetCountry" name="objAccessors"><property name="pathOutput" value="{Object:Single:Country}scratch.%s"/><property name="strCountry" value="%s"/></object>'
                '<object type="AccessorIsAtWar" name="objAccessors"><property name="pathOutput" value="{bool:Single}scratch.b%s%sWar"/>'
                '<property name="nCountryID" inheritFrom="{Object:Single:Country}scratch.%s.nCountryID"/><property name="nEnemyCountryID" inheritFrom="{Object:Single:Country}scratch.%s.nCountryID"/></object>'
                '<object type="RuleDefExpression" name="objRules"><property name="expRession" value="%s{bool:Single}scratch.b%s%sWar"/></object>'
                % (va, _x(a), vb, _x(b), _w(a), _w(b), va, vb, '' if at else '!', _w(a), _w(b)))


def _alliance_acc(b):
    """Accessors leaving country b's alliance in scratch.objAlliance<b> (missing if it has none)."""
    vb = 'objCountry' + _w(b)
    return ('<object type="AccessorGetCountry" name="objAccessors"><property name="pathOutput" value="{Object:Single:Country}scratch.%s"/><property name="strCountry" value="%s"/></object>'
            '<object type="AccessorGetAlliance" name="objAccessors"><property name="pathOutput" value="{Object:Single:Alliance}scratch.objAlliance%s"/>'
            '<property name="nAllianceID" computeFrom="if(exists({Object:Single:Country}scratch.%s.objAllianceRef), {Object:Single:Country}scratch.%s.objAllianceRef.nAllianceID, -1)"/></object>'
            % (vb, _x(b), _w(b), vb, vb))


def _get_alliance(b):
    """Variable with country b's alliance (if it has none, the exists() rule fails)."""
    return _alliance_acc(b) + ('<object type="RuleDefExpression" name="objRules"><property name="expRession" value="exists({Object:Single:Alliance}scratch.objAlliance%s)"/></object>'
                               % _w(b))


BLOCK = '<object type="CustomEffectDefActions"'      # an _action xml that starts so is whole effect blocks, each with its own conditions


def _peace(a, b, mode, cede):
    """Peace between a and b, offered or forced. Two effect blocks, one runs: like vanilla (sharedData.xml GENERIC__CityNuked…,
    GENERIC_USSRNearDefeatDecision), a country in an alliance makes a separate peace and a lone one the alliance-level peace."""
    if not a or not b:
        raise ValueError('elige los dos países')
    if mode not in ('offer', 'force'):
        raise ValueError('elige ofrecer o forzar la paz')
    va, war = 'objCountry' + _w(a), '{Object:Single:War}scratch.objWar%s%s' % (_w(a), _w(b))
    # peace with no war breaks the game (events.md) and nWarID -1 gives «CTreatyDefPeace::GetWar unable to find war -1»
    guard = _set('%s and %s are at war' % (a, b), _country_acc(a) + _country_acc(b) +
                 '<object type="AccessorIsAtWar" name="objAccessors"><property name="pathOutput" value="{bool:Single}scratch.b%s%sWar"/>'
                 '<property name="nCountryID" inheritFrom="{Object:Single:Country}scratch.%s.nCountryID"/><property name="nEnemyCountryID" '
                 'inheritFrom="{Object:Single:Country}scratch.objCountry%s.nCountryID"/></object>'
                 '<object type="AccessorGetCurrentWar" name="objAccessors"><property name="pathOutput" value="%s"/><property name="strCountry" value="%s"/>'
                 '<property name="strOtherCountry" value="%s"/></object>'
                 '<object type="RuleDefExpression" name="objRules"><property name="expRession" value="{bool:Single}scratch.b%s%sWar"/></object>'
                 '<object type="RuleDefExpression" name="objRules"><property name="expRession" value="exists(%s)"/></object>'
                 % (_w(a), _w(b), va, _w(b), war, _x(a), _x(b), _w(a), _w(b), war))
    out = ''
    for kind, rule in (('Separate', 'exists'), ('Alliance', '!exists')):
        t = 'Act%s%sPeace%s' % ('Form' if mode == 'force' else 'Propose', kind, 'Concessions' if cede or mode == 'force' else 'EndWar')
        out += ('%s name="objEffects"><property name="strLabel" value="%s"/>%s'
                '<object type="%s" name="objActions"><property name="strPlayer" value="%s"/><property name="nSourceCountryID" inheritFrom="{Object:Single:Country}scratch.%s.nCountryID"/>'
                '<property name="nWarID" inheritFrom="%s.nWarID"/><property name="bCedeConqueredRegions" value="%s"/></object></object>'
                % (BLOCK, _x('%s %s peace with %s (%s)' % (a, 'makes' if mode == 'force' else 'offers', b, kind.lower())),
                   _set('%s is %sin an alliance' % (a, '' if rule == 'exists' else 'not '), _alliance_acc(a) +
                        '<object type="RuleDefExpression" name="objRules"><property name="expRession" value="%s({Object:Single:Alliance}scratch.objAlliance%s)"/></object>' % (rule, _w(a))),
                   t, _x(a), va, war, 'true' if cede else 'false'))
    return out, [a, b], [], [guard], '%s %s peace with %s' % (a, 'makes' if mode == 'force' else 'offers', b)


def _in_alliance_set(b):
    """The event's country (its player) is in b's alliance."""
    return _set('Player is in the alliance of %s' % b, _get_alliance(b) +
                '<object type="AccessorIsInAlliance" name="objAccessors"><property name="pathOutput" value="{bool:Single}scratch.bInAlliance%s"/>'
                '<property name="nAllianceID" inheritFrom="{Object:Single:Alliance}scratch.objAlliance%s.nAllianceID"/></object>'
                '<object type="RuleDefExpression" name="objRules"><property name="expRession" value="{bool:Single}scratch.bInAlliance%s"/></object>' % (_w(b), _w(b), _w(b)))


def _war_alliance_set(a, b):
    va = 'objCountry' + _w(a)
    return _set('%s is at war with the alliance of %s' % (a, b), _get_alliance(b) +
                '<object type="AccessorGetCountry" name="objAccessors"><property name="pathOutput" value="{Object:Single:Country}scratch.%s"/><property name="strCountry" value="%s"/></object>'
                '<object type="AccessorIsAtWarWithAlliance" name="objAccessors"><property name="pathOutput" value="{bool:Single}scratch.b%sWarAlliance%s"/>'
                '<property name="nCountryID" inheritFrom="{Object:Single:Country}scratch.%s.nCountryID"/>'
                '<property name="nEnemyAllianceID" inheritFrom="{Object:Single:Alliance}scratch.objAlliance%s.nAllianceID"/></object>'
                '<object type="RuleDefExpression" name="objRules"><property name="expRession" value="{bool:Single}scratch.b%sWarAlliance%s"/></object>'
                % (va, _x(a), _w(a), _w(b), va, _w(b), _w(a), _w(b)))


def _random_pick(kind, out, inp, where):
    """Randomly picks an object from a filtered list (AccessorSelectObjects + AccessorSelectRandomObject, as in vanilla)."""
    lst = '{Object:Variable:%s}scratch.%sList' % (kind, out.split('.')[-1])
    return ('<object type="AccessorSelectObjects" name="objAccessors"><property name="pathOutput" value="%s"/>'
            '<property name="pathInput" value="%s"/><property name="expWhere" value="%s"/></object>'
            '<object type="AccessorSelectRandomObject" name="objAccessors"><property name="pathOutput" value="%s"/><property name="pathInput" value="%s"/></object>'
            '<object type="RuleDefExpression" name="objRules"><property name="expRession" value="exists(%s)"/></object>'
            % (lst, _x(inp), _x(where), out, lst, out))


def _country_acc(c):
    return ('<object type="AccessorGetCountry" name="objAccessors"><property name="pathOutput" value="{Object:Single:Country}scratch.objCountry%s"/>'
            '<property name="strCountry" value="%s"/></object>' % (_w(c), _x(c)))


_DEFAULT_NAMES = {}


def _default_names(game):
    """(unit templates, research projects) of the game's ScenarioDefaults: what a scenario without its own uses."""
    d = os.path.join(game, 'Modern Europe', 'system', 'ScenarioDefaults')
    if d not in _DEFAULT_NAMES:
        units, projects = set(), set()
        for f in (os.listdir(d) if os.path.isdir(d) else []):
            if f.lower().endswith('.xml'):
                try:
                    root = ET.parse(os.path.join(d, f)).getroot()
                except (ET.ParseError, OSError):
                    continue
                for o in root.iter('object'):
                    if o.get('type') == 'UnitTemplate':
                        units.add(prop(o, 'strName'))
                    elif o.get('type') == 'ResearchProjectSet':
                        projects |= {prop(p, 'strName') for p in objs(o) if (p.get('type') or '').startswith('ResearchProj')}
        _DEFAULT_NAMES[d] = (units - {None, ''}, projects - {None, ''})
    return _DEFAULT_NAMES[d]


def known_values(s):
    """Names the game looks effect values up by (an unknown one makes the choice fail: the window can't be closed and
    the turn freezes). An empty set means «not readable here»: not checked."""
    st = s.s
    par = lambda e: st.parent.get(e)
    cities = {}
    for c in s.all('City'):
        cities.setdefault(prop(par(c), 'strName') if par(c) is not None else None, set()).add(prop(c, 'strName'))
    units = {prop(t, 'strName') for t in s.all('UnitTemplate')} - {None, ''}
    projects = {prop(e, 'strName') for e in s.all_prefix('ResearchProj')
                if par(e) is not None and par(e).get('type') == 'ResearchProjectSet'} - {None, ''}
    if not units or not projects:       # the scenario uses the game's ScenarioDefaults ones
        du, dp = _default_names(sc.GAME)
        units, projects = units or du, projects or dp
    return {'gov': _govs(s) - {None, ''},
            'resource': set(STOCK_RESOURCES) | {prop(x, 'strName') for x in s.all('Resource')} | {prop(x, 'strResource') for x in s.all('Producer')},
            'template': units, 'project': projects, 'cities': cities}


def _check_values(s, spec):
    """Refuses effect values the game cannot find (same rule as unknown countries and regions)."""
    k = spec.get('type')
    g = lambda n: spec.get(n) if spec.get(n) not in (None, '', []) else None
    if k not in ('gov', 'resource', 'units', 'research', 'capital', 'ipu'):
        return
    if k == 'units' and isinstance(g('template'), list):          # several templates: each one checked on its own
        for t in g('template'):
            _check_values(s, dict(spec, template=t))
        return
    kv = known_values(s)
    if k == 'resource' and not g('resource'):
        raise ValueError('elige el recurso')
    if k == 'units':
        if not g('template'):
            raise ValueError('elige la plantilla de unidad')
        if _int(g('n') if g('n') is not None else 1, 'la cantidad de unidades') < 1:
            raise ValueError('la cantidad de unidades debe ser al menos 1')
    field, msg = {'gov': ('gov', 'no existe la ideología «%s» en el escenario'),
                  'resource': ('resource', 'no existe el recurso «%s» en el escenario'),
                  'units': ('template', 'no existe la plantilla de unidad «%s» en el escenario'),
                  'research': ('project', 'no existe el proyecto de investigación «%s» en el escenario')}.get(k, (None, None))
    if field and g(field) and kv[field] and g(field) not in kv[field]:
        raise ValueError(msg % g(field))
    if k in ('capital', 'ipu') and g('city') and g('region') and kv['cities'] and g('city') not in kv['cities'].get(g('region'), ()):
        raise ValueError('no existe la ciudad «%s» en la región «%s»' % (g('city'), g('region')))


def _action(spec, owner):
    """(action xml, countries that must exist, regions it needs, extra conditions)."""
    k = spec.get('type')
    g = lambda n, d=None: (spec.get(n) if spec.get(n) not in (None, '') else d)
    if k in ('war', 'embargo', 'lift', 'pact', 'access', 'peace') and not g('from', owner):
        # strPlayer (the acting country) is required by these actions; an event «for all countries» has no own country
        raise ValueError('elige el país que actúa (el evento no tiene un país propio)')
    if k == 'independence' and not g('to'):
        # the new country is not in «must» (it usually doesn't exist yet): a blank «(elige)» would write strToCountry=""
        raise ValueError('elige el país')
    if k in ('war', 'embargo', 'lift', 'pact', 'access', 'dip', 'annex', 'independence', 'peace'):
        x, y = {'dip': ('a', 'b'), 'annex': ('winner', 'loser')}.get(k, ('from', 'to'))
        if g(x, owner) is not None and g(x, owner) == g(y):
            raise ValueError('elige dos países distintos')
    if k == 'war':
        a, b = g('from', owner), g('to')
        # strPlayer = the proposing player: without it the treaty fails, the decision stays unanswered and the turn hangs
        return ('<object type="ActProposeDeclareWar" name="objActions"><property name="strPlayer" value="%s"/><property name="strFromCountry" value="%s"/>'
                '<property name="strToCountry" value="%s"/></object>' % (_x(a), _x(a), _x(b)),
                [a, b], [], [_not_at_war_set(a, b)], '%s declares war on %s' % (a, b))
    if k in ('embargo', 'lift'):
        rel = 'TRADE_RELATIONS_EMBARGOED' if k == 'embargo' else 'TRADE_RELATIONS_NEUTRAL'
        a = g('from', owner)
        # strPlayer = who embargoes: without it «CActSetTradeRelations::Execute - Couldn't find ID of player country» (1121, turn 2 lock)
        return ('<object type="ActSetTradeRelations" name="objActions"><property name="strPlayer" value="%s"/><property name="strCountry" value="%s"/><property name="eTradeRelations" value="%s"/></object>' % (_x(a), _x(g('to')), rel),
                [a, g('to')], [], [], '%s %s %s' % (a, 'embargoes' if k == 'embargo' else 'resumes trade with', g('to')))
    if k == 'gov':
        if not g('gov'):
            raise ValueError('elige la ideología')
        return ('<object type="ActSetCountryGov" name="objActions"><property name="strCountry" value="%s"/><property name="strGovType" value="%s"/></object>' % (_x(g('country', owner)), _x(g('gov'))),
                [g('country', owner)], [], [], '%s becomes %s' % (g('country', owner), g('gov')))
    if k == 'resource':
        n = _int(g('amount', 0), 'la cantidad')
        xml = '<object type="ActIncResourceStock" name="objActions"><property name="strCountry" value="%s"/><property name="strResource" value="%s"/><property name="nIncrement" value="%d"/></object>' % (_x(g('country', owner)), _x(g('resource')), n)
        # no donor subtraction: a negative ActIncResourceStock below the donor's stock can fail («Failed to set resource %s
        # stock to %d») and no accessor reads a stock to guard it. The caller notes it (_spec_notes)
        return xml, [g('country', owner)], [], [], '%s receives %d %s' % (g('country', owner), n, g('resource'))
    if k == 'independence':
        # the game only hands over regions the grantor OWNS: the historic regions it merely occupies are first made its own
        frm, to, xml = g('from', owner), g('to'), ''
        for i, _own in enumerate(sorted(spec.get('_cede') or {})):
            lst = '{Object:Variable:Region}scratch.objCede%s%d' % (_w(to), i)
            xml += ('<object type="ActActionRepeater" name="objActions"><property name="pathManyObjects" value="%s"/>'
                    '<property name="pathSingleObject" value="{Object:Single:Region}scratch.objCedeOne"/>'
                    '<object type="ActTransferRegionOwnership" name="objAction"><property name="nRegionID" inheritFrom="{Object:Single:Region}scratch.objCedeOne.nRegionID"/>'
                    '<property name="nNewCountryID" inheritFrom="{Object:Single:Country}scratch.objCountry%s.nCountryID"/></object></object>' % (lst, _w(frm)))
        if xml:
            return (xml + '<object type="ActGrantIndependence" name="objActions"><property name="strFromCountry" value="%s"/><property name="strToCountry" value="%s"/></object>' % (_x(frm), _x(to)),
                    [frm], [r for v in spec['_cede'].values() for r in v], [_cede_set(spec['_cede'], frm, to)],
                    '%s grants independence to %s (with the historic regions it occupies)' % (frm, to))
        return ('<object type="ActGrantIndependence" name="objActions"><property name="strFromCountry" value="%s"/><property name="strToCountry" value="%s"/></object>' % (_x(g('from', owner)), _x(g('to'))),
                [g('from', owner)], [], [], '%s grants independence to %s' % (g('from', owner), g('to')))
    if k == 'annex':
        return ('<object type="ActCountrySurrender" name="objActions"><property name="strLosingCountryName" value="%s"/><property name="strWinningCountryName" value="%s"/></object>' % (_x(g('loser')), _x(g('winner', owner))),
                [g('loser'), g('winner', owner)], [], [], '%s annexes %s' % (g('winner', owner), g('loser')))
    if k == 'units':
        # one ActDevCreateUnits per region and template (Gold sharedDataROTR.xml); region / template = a name or a list of names
        rs = list(dict.fromkeys(r for r in (g('region') if isinstance(g('region'), list) else [g('region')]) if r))
        ts = list(dict.fromkeys(t for t in (g('template') if isinstance(g('template'), list) else [g('template')]) if t))
        if not rs:
            raise ValueError('elige la región donde aparecen las unidades')
        if not ts:
            raise ValueError('elige la plantilla de unidad')
        n = _int(g('n', 1), 'la cantidad de unidades')
        return (''.join('<object type="ActDevCreateUnits" name="objActions"><property name="strCountryName" value="%s"/><property name="strUnitTemplate" value="%s"/>'
                        '<property name="strRegionName" value="%s"/><property name="strUnitName" value="%s"/><property name="nNumUnits" value="%d"/></object>'
                        % (_x(g('country', owner)), _x(t), _x(r), _x(g('name', 'New Army')), n) for r in rs for t in ts),
                [g('country', owner)], rs, [], '%s raises %s %s%s' % (g('country', owner), n, ', '.join(ts), ' in %d regions' % len(rs) if len(rs) > 1 else ''))
    if k == 'money':
        c, n = g('country', owner), _int(g('amount', 0), 'la cantidad de dinero')
        if n < 1:      # a negative ActIncTreasury above the treasury is untested in game (plan T0-E)
            raise ValueError('el dinero solo se puede dar (1 o más); quitarlo está pendiente de una prueba en el juego')
        return ('<object type="ActIncTreasury" name="objActions"><property name="strCountry" value="%s"/><property name="nIncrement" value="%d"/></object>' % (_x(c), n),
                [c], [], [], '%s receives %d money' % (c, n))
    if k == 'peace_all':
        # the game's own «seek peace» blocks (GENERIC_USSRNearDefeatDecision, OfferSurrender), put in spec by _cede: every war of
        # the event's player, separate peace in an alliance and alliance peace alone, ceding what the enemy holds. Not an
        # alliance peace for members: it needs the allies' approval (France rejected it in game). Limits: PEACE_ALL_NOTE
        if not spec.get('_blocks'):
            raise ValueError('no se encuentra la paz en todas las guerras del juego para copiarla')
        return spec['_blocks'], [], [], [], 'Seeks peace in all its wars'
    if k == 'flag':
        if not g('flag'):
            raise ValueError('elige la bandera')
        return ('<object type="ActSetCountryFlagName" name="objActions"><property name="strCountryName" value="%s"/><property name="strFlagName" value="%s"/></object>' % (_x(g('country', owner)), _x(g('flag'))),
                [g('country', owner)], [], [], '%s changes its flag' % g('country', owner))
    if k in ('regname', 'culture'):
        # ActAlterProperty(Immed) on a region in an event: «Can't find player while executing ActAlterProperty», the choice is
        # rejected and the window can't be closed (1121 Malvinas). Refused until a working action is found.
        raise ValueError('el juego no permite cambiar el nombre visible ni la cultura de una región desde un evento: la elección falla '
                         'y la ventana no se puede cerrar')
    if k in ('transfer', 'control'):
        to, frm, r = g('to', owner), g('from'), g('region')
        if r:
            # the game rejects giving a region to its current owner/controller («… that already controls it»): the whole
            # choice fails and a human can't close the window (1122 Venezuela). Same guard as ScenarioDefaults sharedData.xml
            reg, regs = '{Object:Single:Region}scratch.objRegion%s' % _w(r), [r]
            fld = 'nOwnerID' if k == 'transfer' else 'nControllerID'
            extra = [_set('%s is not already %s by %s' % (r, 'owned' if k == 'transfer' else 'controlled', to),
                          '<object type="RuleDefExpression" name="objRules"><property name="expRession" value="%s.%s != '
                          '{Object:Single:Country}scratch.objCountry%s.nCountryID"/></object>' % (reg, fld, _w(to)))]
        elif frm and frm == to:
            raise ValueError('la región saldría de %s para volver a %s: elige otro país' % (frm, to))
        elif frm:                                         # a random region that frm owns and controls
            reg, regs = '{Object:Single:Region}scratch.objRegionRandom%s' % _w(frm), []
            cf = '{Object:Single:Country}scratch.objCountry%s' % _w(frm)
            extra = [_set('Random region of %s' % frm, _country_acc(frm) +
                          '<object type="AccessorGetRegionsOwned" name="objAccessors"><property name="pathOutput" value="{Object:Variable:Region}scratch.objRegionsOf%s"/>'
                          '<property name="strOwner" value="%s"/></object>' % (_w(frm), _x(frm)) +
                          _random_pick('Region', reg, '{Object:Variable:Region}scratch.objRegionsOf%s' % _w(frm),
                                       '{Object}input ISA Region AND {Object}input.nControllerID == %s.nCountryID' % cf))]
        else:
            raise ValueError('elige la región (o el país del que sale una al azar)')
        act = 'ActTransferRegionOwnership' if k == 'transfer' else 'ActTransferRegionControl'
        return ('<object type="%s" name="objActions"><property name="nRegionID" inheritFrom="%s.nRegionID"/>'
                '<property name="nNewCountryID" inheritFrom="{Object:Single:Country}scratch.objCountry%s.nCountryID"/></object>' % (act, reg, _w(to)),
                [to] if r else [to, frm], regs, extra, '%s %s %s' % (r or 'a random region of %s' % frm, 'passes to' if k == 'transfer' else 'is occupied by', to))
    if k == 'output':
        c, n = g('country', owner), _int(g('amount', 1), 'el cambio')
        cv = '{Object:Single:Country}scratch.objCountry%s' % _w(c)
        out = '{Object:Single:Producer}scratch.objRandomProducer%s' % _w(c)
        extra = [_set('Random producer of %s' % c, _country_acc(c) +
                      '<object type="AccessorGetAllProducers" name="objAccessors"><property name="pathOutput" value="{Object:Variable:Producer}scratch.objProducersOf%s"/>'
                      '<property name="nCountryID" inheritFrom="%s.nCountryID"/></object>' % (_w(c), cv) +
                      _random_pick('Producer', out, '{Object:Variable:Producer}scratch.objProducersOf%s' % _w(c),
                                   '{Object}input ISA Producer AND {Object}input.nControllerID == %s.nCountryID' % cv))]
        t = 'ActIncProducerBaseOutput' if n >= 0 else 'ActDecProducerBaseOutput'
        return ('<object type="%s" name="objActions"><property name="nGOID" inheritFrom="%s.nGameObject"/><property name="nAmount" value="%d"/></object>' % (t, out, abs(n)),
                [c], [], extra, 'a random producer of %s %+d output' % (c, n))
    if k == 'ipu':
        r, city, n = g('region'), g('city'), _int(g('amount', 1), 'el IPU')
        if not r or not city:
            raise ValueError('elige la región y la ciudad')
        cv = '{Object:Single:City}scratch.objCity%s' % _w(city)
        extra = [_set('City %s exists' % city, '<object type="AccessorGetCity" name="objAccessors"><property name="pathOutput" value="%s"/>'
                      '<property name="strRegionName" value="%s"/><property name="strCityName" value="%s"/></object>'
                      '<object type="RuleDefExpression" name="objRules"><property name="expRession" value="exists(%s)"/></object>' % (cv, _x(r), _x(city), cv))]
        t, pn = ('ActAddCityWorkOrderIPUBonus', 'nIPUBonus') if n >= 0 else ('ActAddCityWorkOrderIPUPenalty', 'nIPUPenalty')
        return ('<object type="%s" name="objActions"><property name="nCityGOID" inheritFrom="%s.nGameObject"/><property name="%s" value="%d"/></object>' % (t, cv, pn, abs(n)),
                [], [], extra, '%s %s %d IPU' % (city, 'gains' if n >= 0 else 'loses', abs(n)))
    if k == 'research':
        c, proj, n = g('country', owner), g('project'), g('amount')
        if not proj:
            raise ValueError('escribe el proyecto de investigación')
        if spec.get('complete'):
            # debug action (Validate warns M_DEV), but mods use it for «technology per year»
            return ('<object type="ActDevCompleteResearchProject" name="objActions"><property name="strCountry" value="%s"/><property name="strProjectName" value="%s"/></object>'
                    % (_x(c), _x(proj)), [c], [], [], '%s completes %s' % (c, proj))
        if n in (None, '', '0', 0):
            # ActDevCompleteResearchProject is a debug action no official scenario uses (Validate M_DEV): points only
            raise ValueError('escribe los puntos de investigación (+/−)')
        n = _int(n, 'los puntos')
        t = 'ActIncResearchProjectPoints' if n > 0 else 'ActDecResearchProjectPoints'
        return ('<object type="%s" name="objActions"><property name="strCountry" value="%s"/><property name="strProjectName" value="%s"/><property name="nAmount" value="%d"/></object>'
                % (t, _x(c), _x(proj), abs(n)), [c], [], [], '%s %+d points in %s' % (c, n, proj))
    if k == 'capital':
        c, city, r = g('country', owner), g('city'), g('region')
        if not city or not r:
            raise ValueError('elige la región y la ciudad')
        return ('<object type="ActSetNewCapital" name="objActions"><property name="strCountry" value="%s"/><property name="strCity" value="%s"/><property name="strRegion" value="%s"/></object>'
                % (_x(c), _x(city), _x(r)), [c], [r], [], '%s moves its capital to %s' % (c, city))
    if k == 'pact' and spec.get('force'):
        # «Alianza forzada (experimental)»: the debug action (DEVactionDefs.xml); a merge into an existing alliance logged a
        # NULL alliance (sp_chat), so A must not be in one
        a, b = g('from', owner), g('to')
        return ('<object type="ActDevFormDefensePact" name="objActions"><property name="strPlayer" value="%s"/>'
                '<property name="strFromCountry" value="%s"/><property name="strToCountry" value="%s"/></object>' % (_x(a), _x(a), _x(b)),
                [a, b], [], [_set('%s is not in an alliance' % a, _alliance_acc(a) + '<object type="RuleDefExpression" name="objRules"><property name="expRession" '
                                  'value="!exists({Object:Single:Alliance}scratch.objAlliance%s)"/></object>' % _w(a))],
                '%s and %s become allies (forced)' % (a, b))
    if k == 'peace':
        return _peace(g('from', owner), g('to'), g('mode', 'offer'), bool(spec.get('cede')))
    if k in ('pact', 'access'):
        a, b = g('from', owner), g('to')
        t = 'ActProposeDefensePact' if k == 'pact' else 'ActFormMilitaryAccess'
        # strPlayer = the proposer (the event's player may be another country)
        return ('<object type="%s" name="objActions"><property name="strPlayer" value="%s"/>'
                '<property name="strFromCountry" value="%s"/><property name="strToCountry" value="%s"/></object>' % (t, _x(a), _x(a), _x(b)),
                [a, b], [], [], ('%s proposes a defense pact to %s' if k == 'pact' else '%s gets military access from %s') % (a, b))
    if k == 'unpact':
        b = g('to')
        return ('<object type="ActCancelDefensePact" name="objActions"><property name="strPlayer" inheritFrom="{Object:Single:Player}scratch.objPlayer.strName"/>'
                '<property name="strCountry" value="%s"/></object>' % _x(b), [b], [],
                # without a pact the action fails («error running TSPAlliance DoUndo»), the AI's choice fails and the turn never ends (evtest 12-04)
                # same guard as ScenarioDefaults GENERIC_YugoslaviaCoup (AccessorIsAllied)
                [_set('Player is allied with %s' % b, _country_acc(b) +
                      '<object type="AccessorIsAllied" name="objAccessors"><property name="pathOutput" value="{bool:Single}scratch.bAllied%s"/>'
                      '<property name="nCountryID" inheritFrom="{Object:Single:Player}scratch.objPlayer.objCountry.nCountryID"/>'
                      '<property name="nAllyID" inheritFrom="{Object:Single:Country}scratch.objCountry%s.nCountryID"/></object>'
                      '<object type="RuleDefExpression" name="objRules"><property name="expRession" value="{bool:Single}scratch.bAllied%s"/></object>'
                      % (_w(b), _w(b), _w(b)))], 'cancels the defense pact with %s' % b)
    if k == 'posture':
        c, pos, ag = g('country', owner), g('position'), g('aggression')
        if not pos and ag is None:
            raise ValueError('elige la postura o la agresividad')
        cv = '{Object:Single:Country}scratch.objCountry%s.nCountryID' % _w(c)
        xml = ''
        if pos:
            xml += ('<object type="ActSetCountryInternationalPosition" name="objActions"><property name="nCountryID" inheritFrom="%s"/>'
                    '<property name="ePosition" value="PLAYER_INTERNATIONAL_POSITION__%s"/></object>' % (cv, _x(pos)))
        if ag is not None:
            ag = _int(ag, 'la agresividad')
            if not 0 <= ag <= 30:          # the game's data range (vanilla and mods: 0-30); game.dll checks it
                raise ValueError('la agresividad va de 0 a 30 (el rango del juego)')
            xml += ('<object type="ActSetCountryAggressiveNature" name="objActions"><property name="nCountryID" inheritFrom="%s"/>'
                    '<property name="nAggression" value="%d"/></object>' % (cv, ag))
        return xml, [c], [], [], '%s changes its stance' % c
    if k == 'dip':
        a, b = g('a', owner), g('b')
        return ('<object type="ActIncDipRelations" name="objActions"><property name="nSourceCountryID" inheritFrom="{Object:Single:Country}scratch.objCountry%s.nCountryID"/>'
                '<property name="nTargetCountryID" inheritFrom="{Object:Single:Country}scratch.objCountry%s.nCountryID"/><property name="nAmount" value="%d"/></object>' % (_w(a), _w(b), _int(g('amount', 100), 'el cambio')),
                [a, b], [], [], 'Relations %s - %s change' % (a, b))
    if k == 'none':
        return '', [], [], [], ''
    raise ValueError('efecto desconocido: %s' % k)


def _one_move_per_region(xml):
    """A region may change hands only once per choice: the second transfer/occupation finds it already done, the game
    rejects the whole choice and the window can't be closed (1122 Venezuela: peace returned the regions first)."""
    moved = re.findall(r'inheritFrom="(\{Object:Single:Region\}scratch\.objRegion\w+)\.nRegionID"', xml)
    if len(moved) != len(set(moved)):
        raise ValueError('esa región ya cambia de manos en esta elección: el segundo traspaso fallaría («already controls it») '
                         'y la ventana no se podría cerrar')
    # a forced peace already hands its source country its regions back: a transfer to it fails (lint M_PEACEBACK)
    src = set(re.findall(r'type="ActForm\w+Peace\w*" name="objActions"><property name="strPlayer" value="[^"]*"\s*/><property name="nSourceCountryID" '
                         r'inheritFrom="\{Object:Single:Country\}scratch\.objCountry(\w+)\.nCountryID"', xml))
    if src & set(re.findall(r'type="ActTransferRegion\w+" name="objActions?">.*?nNewCountryID" inheritFrom="\{Object:Single:Country\}scratch\.objCountry(\w+)\.nCountryID"', xml)):
        raise ValueError('la paz ya devuelve sus regiones a ese país: el traspaso fallaría y la ventana no se podría cerrar. Quita el traspaso')


def _spec_notes(spec):
    """What the editor changed from what was asked (shown to the user)."""
    if spec.get('type') == 'resource' and spec.get('from'):
        return ['a %s no se le restan recursos: el juego puede fallar si no tiene bastantes y no hay forma de comprobarlo; '
                'solo %s los recibe' % (_readable(spec['from']), _readable(spec.get('country') or '@player'))]
    if spec.get('type') == 'peace_all':
        return [PEACE_ALL_NOTE]
    return []


# in game (MH1 and Gold): a signed peace or an alliance change rebuilds that alliance's wars with new ids, and the offers
# still pending fail («CTreatyDefPeace::ExecuteRatified - country X is not a participant in war N»); a repeat re-offers
PEACE_ALL_NOTE = ('«Pedir la paz en todas sus guerras» solo ofrece la paz y cada enemigo puede rechazarla. Sin alianza, el país la ofrece a '
                  'cada enemigo; en una alianza, ofrece una paz separada en cada guerra (sus aliados siguen luchando). Al firmarse una paz '
                  'o cambiar una alianza, el juego rehace las guerras de esa alianza y las ofertas pendientes fallan: para acabar con '
                  'todas, pon «Repetir: Cada turno» y la condición «Un país está en alguna guerra» con el país del evento')


def _condition_xml(s, spec):
    """(conditions xml, note) for a condition spec: {'type': 'exists', 'countries'} | 'when' {date|turn} | 'chance' {pct}
    | 'notwar' {a, b} | 'ally' {b} | 'allywar' {a, b} | 'after' {event, country, choice} | _condition_xml2's."""
    x, note = _condition_xml1(s, spec)
    return x, _readable(note)


def _condition_xml1(s, spec):
    k = spec.get('type')
    if k == 'exists':
        cs = [c for c in spec.get('countries') or [] if c]
        if not cs:
            raise ValueError('elige al menos un país')
        return _country_set('%s exist' % ', '.join(cs), cs), 'condición: existen %s' % ', '.join(cs)
    if k == 'when':
        w = _when_set({'date': spec.get('date'), 'turn': spec.get('turn')})
        if not w:
            raise ValueError('pon una fecha MM/DD/AAAA o un turno')
        return w, 'condición: desde %s' % (spec.get('date') or 'el turno %s' % spec.get('turn'))
    if k == 'chance':
        c = _chance_set(spec.get('pct'))
        if not c:
            raise ValueError('la probabilidad debe ser menor que 100 %')
        return c, 'condición: %s %% de probabilidad por turno' % spec.get('pct')
    if k in ('notwar', 'allywar'):
        if not spec.get('a') or not spec.get('b') or spec['a'] == spec['b']:
            raise ValueError('elige dos países distintos')
        if k == 'notwar':
            return _not_at_war_set(spec['a'], spec['b']), 'condición: %s y %s no están en guerra' % (spec['a'], spec['b'])
        return _war_alliance_set(spec['a'], spec['b']), 'condición: %s está en guerra con la alianza de %s' % (spec['a'], spec['b'])
    if k == 'ally':
        if not spec.get('b'):
            raise ValueError('elige el país')
        return _in_alliance_set(spec['b']), 'condición: el país del evento está en la alianza de %s' % spec['b']
    if k == 'after':
        return _after_set(s, spec.get('event'), spec.get('country'), spec.get('choice'))
    return _condition_xml2(s, spec)


GOVS = ('Authoritarian', 'Democratic', 'Fascist', 'Communist')       # the game's ideologies (not only the ones in use)
PLAYER_AI = '{Object:Single:Player}scratch.objPlayer.bAIControlled'   # vanilla sharedData.xml GENERIC__CityNukedAIDefenderDecision


def _cond_country(s, c):
    """A condition's country: one of the scenario, or '@player' (the country the event runs for)."""
    if not c:
        raise ValueError('elige el país')
    if c != '@player' and c not in s.countries():
        raise ValueError('no existe el país «%s»' % c)
    return c


def _country_chk(c):
    """c's lookup plus exists(): a condition reading a missing country gets NULL, and lint/Validate warn (M_EXISTS)."""
    return _country_acc(c) + _rule('exists({Object:Single:Country}scratch.objCountry%s)' % _w(c))


def _rule(expr):
    return '<object type="RuleDefExpression" name="objRules"><property name="expRession" value="%s"/></object>' % _x(expr)


def _condition_xml2(s, spec):
    """The conditions from the 4.4.2 fork, rebuilt on vanilla patterns: 'atwar' / 'allied' / 'notallied' {a, b}; 'peace' / 'inwar' /
    'in_alliance' / 'no_alliance' {country}; 'gov' {country, gov, negate}; 'owns' / 'controls' {country, region, negate};
    'before' {turn}; 'ai_only' / 'human_only'."""
    k = spec.get('type')
    if k in ('atwar', 'allied', 'notallied'):
        a, b = _cond_country(s, spec.get('a')), _cond_country(s, spec.get('b'))
        if a == b:
            raise ValueError('elige dos países distintos')
        if k == 'atwar':
            return _not_at_war_set(a, b, at=True), 'condición: %s y %s están en guerra' % (a, b)
        yes = k == 'allied'
        # AccessorIsAllied nCountryID / nAllyID, as ScenarioDefaults GENERIC_YugoslaviaCoup
        return (_set('%s and %s are %sallied' % (a, b, '' if yes else 'not '), _country_chk(a) + _country_chk(b) +
                     '<object type="AccessorIsAllied" name="objAccessors"><property name="pathOutput" value="{bool:Single}scratch.bAllied%s%s"/>'
                     '<property name="nCountryID" inheritFrom="{Object:Single:Country}scratch.objCountry%s.nCountryID"/>'
                     '<property name="nAllyID" inheritFrom="{Object:Single:Country}scratch.objCountry%s.nCountryID"/></object>' % (_w(a), _w(b), _w(a), _w(b)) +
                     _rule('%s{bool:Single}scratch.bAllied%s%s' % ('' if yes else '!', _w(a), _w(b)))),
                'condición: %s y %s %sson aliados' % (a, b, '' if yes else 'no '))
    if k in ('peace', 'inwar', 'in_alliance', 'no_alliance'):
        c = _cond_country(s, spec.get('country'))
        if k in ('peace', 'inwar'):
            # AccessorGetAllCountryWars + sizeOf LTE 0 / GTE 1, as sharedDataTPOA.xml TPOA_MunichConference
            wars = '{Object:Variable:War}scratch.objWarsOf%s' % _w(c)
            return (_set('%s is %sat war' % (c, 'not ' if k == 'peace' else ''), _country_chk(c) +
                         '<object type="AccessorGetAllCountryWars" name="objAccessors"><property name="pathOutput" value="%s"/>'
                         '<property name="nCountryID" inheritFrom="{Object:Single:Country}scratch.objCountry%s.nCountryID"/></object>' % (wars, _w(c)) +
                         _rule('sizeOf(%s) %s' % (wars, 'LTE 0' if k == 'peace' else 'GTE 1'))),
                    'condición: %s %s' % (c, 'no está en ninguna guerra' if k == 'peace' else 'está en alguna guerra'))
        yes = k == 'in_alliance'
        return (_set('%s is %sin an alliance' % (c, '' if yes else 'not '), _alliance_acc(c) +
                     _rule('%sexists({Object:Single:Alliance}scratch.objAlliance%s)' % ('' if yes else '!', _w(c)))),
                'condición: %s %sestá en una alianza' % (c, '' if yes else 'no '))
    if k == 'gov':
        c, gov, neg = _cond_country(s, spec.get('country')), spec.get('gov'), bool(spec.get('negate'))
        if gov not in GOVS:
            raise ValueError('elige la ideología (%s)' % ', '.join(GOVS))
        return (_set('%s is %s%s' % (c, 'not ' if neg else '', gov), _country_chk(c) +
                     _rule("{Object:Single:Country}scratch.objCountry%s.strGovType %s '%s'" % (_w(c), '!=' if neg else '==', gov))),
                'condición: %s %stiene gobierno %s' % (c, 'no ' if neg else '', gov))
    if k in ('owns', 'controls'):
        c, r, neg = _cond_country(s, spec.get('country')), spec.get('region'), bool(spec.get('negate'))
        if r not in {prop(x, 'strName') for x in s.regions(sea=False)}:
            raise ValueError('no existe la región «%s»' % r if r else 'elige la región')
        fld = 'nOwnerID' if k == 'owns' else 'nControllerID'
        verb = {('owns', False): 'owns', ('owns', True): 'does not own', ('controls', False): 'controls', ('controls', True): 'does not control'}[(k, neg)]
        return (_set('%s %s %s' % (c, verb, r), _country_chk(c) +
                     '<object type="AccessorGetRegion" name="objAccessors"><property name="pathOutput" value="{Object:Single:Region}scratch.objRegion%s"/>'
                     '<property name="strName" value="%s"/></object>' % (_w(r), _x(r)) + _rule('exists({Object:Single:Region}scratch.objRegion%s)' % _w(r)) +
                     _rule('{Object:Single:Region}scratch.objRegion%s.%s %s {Object:Single:Country}scratch.objCountry%s.nCountryID' % (_w(r), fld, '!=' if neg else '==', _w(c)))),
                'condición: %s %s%s %s' % (c, 'no ' if neg else '', 'posee' if k == 'owns' else 'controla', r))
    if k == 'before':
        n = _int(spec.get('turn'), 'el turno')
        if n < 2:
            raise ValueError('«antes del turno» necesita un turno de 2 o más')
        # LTE n-1, not LT n: vanilla event files only use LTE (LT only appears in brainDefs.xml)
        return (_set('Turn is before %d' % n, '<object type="AccessorGetCurrentTurn" name="objAccessors"><property name="pathOutput" value="{int:Single}scratch.nGameTurn"/></object>' +
                     _rule('{int:Single}scratch.nGameTurn LTE %d' % (n - 1))),
                'condición: antes del turno %d' % n)
    if k in ('ai_only', 'human_only'):
        # own labels: never the GATE_* ones of AI-weight gates, which their tools delete in bulk
        ai = k == 'ai_only'
        return (_set('Only if the AI plays it' if ai else 'Only if a human plays it', _rule(('' if ai else '!') + PLAYER_AI)),
                'condición: solo si lo juega %s' % ('la IA' if ai else 'una persona'))
    raise ValueError('condición desconocida: %s' % k)


def _after_set(s, lab, who, choice):
    """«Después de…»: the decision lab (an editor event's label or its _Decision, or a vanilla decision) was answered by
    who [with choice]. AccessorHasPlayerDecisionBeenMade as in TPOA_MunichBetrayal (sharedDataTPOA.xml); «any choice» is one
    accessor per choice OR-ed in one rule (an empty strChoiceSelected is untested)."""
    if not lab:
        raise ValueError('elige el evento')
    decs = {prop(e, 'strTypeLabel'): e for e in s.all_types(('PlayerDecisionDef',))}
    if lab not in decs and lab + '_Decision' in decs:
        lab += '_Decision'
    dec = decs.get(lab)
    if dec is None and _loaded_label(s, lab):             # a game decision (ScenarioDefaults) the scenario loads: read only
        dec = _from_defaults(lambda e: e.get('type') == 'PlayerDecisionDef' and prop(e, 'strTypeLabel') == lab)
    if dec is None:
        raise ValueError('no existe la decisión «%s»' % lab)
    labels = [prop(c, 'strLabel') for c in objs(dec) if c.get('type') == 'PlayerDecisionChoiceDefCustom']
    if not who and lab in decs:                           # the event's only country, if it has one (a game decision: ask)
        w = describe(s, dec)['who']
        who = w if w in s.countries() else None
    if who not in s.countries():
        raise ValueError('elige el país que responde la decisión')
    if choice and choice not in labels:
        raise ValueError('la decisión «%s» no tiene la elección «%s»' % (lab, choice))
    picks = [choice] if choice else labels
    if not picks:
        raise ValueError('la decisión «%s» no tiene elecciones' % lab)
    # the expression tokenizer stops at '_' («Can't tokenize input near "_UnitedKingdom…"», game load fails): letters and
    # digits only, plus a checksum of the whole label so two labels with the same start don't share the variable
    v = 'bAfter%s%08x%s' % (re.sub('[^A-Za-z0-9]', '', _a(lab))[:30], zlib.crc32(lab.encode('utf-8')), re.sub('[^A-Za-z0-9]', '', _a(who)))
    acc = ''.join('<object type="AccessorHasPlayerDecisionBeenMade" name="objAccessors"><property name="pathOutput" value="{bool:Single}scratch.%s%d"/>'
                  '<object type="PlayerDecisionRef" name="objRef"><property name="strTypeLabel" value="%s"/><property name="strPlayer" value="%s"/>'
                  '<property name="strChoiceSelected" value="%s"/></object></object>' % (v, n, _x(lab), _x(who), _x(c)) for n, c in enumerate(picks))
    rule = ' OR '.join('{bool:Single}scratch.%s%d' % (v, n) for n in range(len(picks)))
    return (_set('%s answered %s%s' % (who, lab, ' with %s' % choice if choice else ''),
                 acc + '<object type="RuleDefExpression" name="objRules"><property name="expRession" value="%s"/></object>' % rule),
            'condición: después de que %s responda «%s»%s' % (who, lab, ' con «%s»' % choice if choice else ''))


def event_add(s, i, what, spec, choice=None):
    """Adds to an existing event an effect (to the event or to one of its choices) or a condition.
    what: 'effect' | 'condition'. spec (effect): as in the templates ({'type': 'war', 'to': …}).
    spec (condition): {'type': 'exists', 'countries': [...]} | {'type': 'when', 'date'|'turn'} | {'type': 'chance', 'pct'}
    | {'type': 'notwar', 'a', 'b'}. Returns notes."""
    st = s.s
    el = _event(st, i)
    if what == 'condition' and el.get('type') == 'PlayerDecisionDef':
        # a condition («from a date», «probability»…) decides when the event fires: goes to the chain's ScriptedEventDef,
        # not to the decision (there it didn't limit anything)
        ev = next((e for e in (st.get(x['id']) for x in describe(s, el).get('links') or []) if e is not None and e.get('type') == 'ScriptedEventDef'), None)
        if ev is not None:
            el = ev
    _t, te = _trigger(el, _ctx(el))
    cond_holder = te if te is not None else el            # where its conditions are (and the countries' variables)
    holders = [cond_holder]
    if what == 'condition' and el.get('type') == 'PlayerDecisionDef':
        # «when a war is declared» has no scripted event: the condition goes to each PlayEventWarDeclare* trigger's
        # objConditions, next to its sides (never inside the once-guard objEvalRule), as the vanilla war triggers
        holders = [t for t in s.all_types(('PlayerDecisionTrigPlayEvent',)) if prop(t, 'strTypeToTrigger') == prop(el, 'strTypeLabel')
                   and (prop(t, 'otPlayEventType') or '').startswith('PlayEventWarDeclare')] or holders
    elif what == 'condition' and (prop(el, 'otPlayEventType') or '').startswith('PlayEventWarDeclare'):
        holders = [el]
    have = {prop(a, 'pathOutput') for a in cond_holder.iter('object') if a.get('type') == 'AccessorGetCountry'}
    owner = (describe(s, el)['who'] or '').strip() or None   # a decision takes its country from its source event
    if owner not in s.countries():                        # «all countries» or several countries: the one it runs for
        owner = '@player' if owner else None
    allowed = _allowed(s, el)
    xmls, notes = [], []
    if what == 'effect':
        xml, must, regs, extra, txt = _action(_cede(s, spec, owner), owner)
        xml = _resolve(xml)
        _check_values(s, spec)
        if not xml:
            raise ValueError('ese efecto no hace nada')
        for c in must:                                    # same checks as create_decision: no action with an empty or unknown country
            if not c:
                raise ValueError('elige el país')
            if c not in allowed:
                raise ValueError(_no_country(c))
        land = {prop(r, 'strName') for r in s.regions(sea=None if spec.get('type') == 'units' else False)}   # units: land or sea (fleets)
        for r in regs:
            if r not in land:
                raise ValueError('no existe la región «%s»' % r)
        need =[c for c in dict.fromkeys(x for x in must if x) if '{Object:Single:Country}scratch.objCountry' + _w(c) not in have]
        if need:                                          # effects use the countries' variables: they are read in the conditions
            xmls.append(_country_set('%s exist' % ', '.join(need), need))
        if regs:
            xmls.append(_region_set(regs))
        xmls += [x for x in extra if x]
        if choice is not None:
            holder = st.get(choice)
            name = 'objChoiceEffects'
        else:
            holder, name = el, 'objEffects'
        ces = [c for c in objs(holder) if c.get('type') == 'CustomEffectDefActions' and c.get('name') == name]
        _one_move_per_region(''.join(ET.tostring(c, encoding='unicode') for c in ces) + xml)
        if xml.startswith(BLOCK):                         # effect blocks with their own conditions (peace)
            for b in ET.fromstring('<x>%s</x>' % xml):
                b.set('name', name)
                st.attach(b, holder)
        else:
            # the first block without conditions of its own (a conditioned one, e.g. a peace variant, may not run)
            ce = next((c for c in ces if not any(o.get('name') == 'objConditions' for o in objs(c))), None)
            if ce is None:
                ce = ET.Element('object', {'type': 'CustomEffectDefActions', 'name': name})
                ET.SubElement(ce, 'property', {'name': 'strLabel', 'value': (prop(holder, 'strLabel') or prop(el, 'strTypeLabel') or 'Effect') + ' Effects'})
                st.attach(ce, holder)
            for a in ET.fromstring('<x>%s</x>' % xml):
                st.attach(a, ce)
        notes.append('efecto añadido: %s' % _readable(txt, PSEUDO_EN))      # txt is the English effect text
        if choice is not None and any(extra):             # guards live in the event's conditions, not in one choice
            notes.append('aviso: la comprobación de este efecto (por ejemplo, que sigan en guerra) vale para toda la ventana: sin ella el evento no aparece')
        notes += _spec_notes(spec)
    elif what == 'condition':
        x, note = _condition_xml(s, spec)
        xmls.append(x)
        notes.append(note)
    else:
        raise ValueError('¿efecto o condición?')
    for h in holders:
        for x in xmls:                                    # conditions go next to the others (before the effects)
            kids = list(h)
            last = [n for n, c in enumerate(kids) if c.tag == 'object' and c.get('name') == 'objConditions']
            st.attach(ET.fromstring(_resolve(x)), h, index=(last[-1] + 1) if last else None)
    return notes


def _allowed(s, el):
    """Countries an effect of event el may name: the scenario's, '@player', and '@aggressor' / '@target' only where the window
    gets them (pathTriggerProps of a «when war is declared» decision)."""
    return set(s.countries()) | {'@player'} | {k for k, (v, _p) in PSEUDO.items() if any(
        p.get('name') == 'pathTriggerProps' and (p.get('value') or '').endswith('objCountry' + v) for p in el if p.tag == 'property')}


def _no_country(c):
    return ('no existe el país «%s»' % c if not str(c).startswith('@') else
            'este evento no tiene «%s» (solo los que se abren al declarar una guerra)' % _readable(c))


def _owners(s):
    """{region: owner at the start of the scenario}."""
    return {sc.prop(r, 'strName'): n for n, c in s.countries().items() for r in sc.objs(c) if r.get('type') == 'Region'}


def capital_region(s, country):
    """Region of a country's historic capital (strOriginalCapital, else strCapital, a city name), or None."""
    c = s.countries().get(country)
    city = c is not None and (prop(c, 'strOriginalCapital') or prop(c, 'strCapital'))
    if not city:
        return None
    par = next((s.s.parent.get(x) for x in s.all('City') if prop(x, 'strName') == city), None)
    return prop(par, 'strName') if par is not None and par.get('type') == 'Region' else None


def _cede(s, spec, owner):
    """independence: adds to spec the historic regions of the new country, grouped by their current owner. With no grantor
    («from»), the grantor is whoever owns the new country's historic capital at the start (else the event's country).
    peace_all: adds the game's «seek peace» blocks (_peace_all_blocks)."""
    if spec.get('type') == 'peace_all':
        return dict(spec, _blocks=_peace_all_blocks(s))
    if spec.get('type') != 'independence' or not spec.get('to'):
        return spec
    if not spec.get('from'):
        o = _owners(s).get(capital_region(s, spec['to']))   # a country that holds its own capital at start: the event's country frees it
        spec = dict(spec, **{'from': o if o and o != spec['to'] else owner})
    if spec.get('cede') is False:
        return spec
    frm, own, cede = spec.get('from') or owner, _owners(s), {}
    hist = []
    for h in s.all('HistoricCountry'):
        if sc.prop(h, 'strCountry') == spec['to']:
            for k in sc.objs(h):
                r = sc.prop(k, 'strRegion')
                hist.append(r)
                if r and own.get(r) and own[r] not in (frm, spec['to']):
                    cede.setdefault(own[r], []).append(r)
    # the game only hands over the new country's historic regions: with none held by the grantor nothing happens (evtest 12-04 Slovakia)
    if not cede and not any(own.get(r) == frm for r in hist):
        raise ValueError('%s no tiene regiones históricas en manos de %s: la independencia no le daría ninguna región. '
                         'Añádelas en «Regiones históricas»' % (spec['to'], frm))
    return dict(spec, _cede=cede) if cede else spec


def _cede_set(cede, frm, to):
    """Lists, per current owner, the new country's historic regions that frm occupies (an empty list is fine)."""
    cf = '{Object:Single:Country}scratch.objCountry%s' % _w(frm)
    inner = ''
    for i, (own, regs) in enumerate(sorted(cede.items())):
        ids = ' OR '.join('{Object}input.nRegionID == {Object:Single:Region}scratch.objRegion%s.nRegionID' % _w(r) for r in regs)
        inner += ('<object type="AccessorGetRegionsOwned" name="objAccessors"><property name="pathOutput" value="{Object:Variable:Region}scratch.objCedeFrom%s%d"/>'
                  '<property name="strOwner" value="%s"/></object>'
                  '<object type="AccessorSelectObjects" name="objAccessors"><property name="pathOutput" value="{Object:Variable:Region}scratch.objCede%s%d"/>'
                  '<property name="pathInput" value="{Object:Variable:Region}scratch.objCedeFrom%s%d"/><property name="expWhere" value="%s"/></object>'
                  % (_w(to), i, _x(own), _w(to), i, _w(to), i, _x('{Object}input ISA Region AND {Object}input.nControllerID == %s.nCountryID AND (%s)' % (cf, ids))))
    return _set('Historic regions of %s occupied by %s' % (to, frm), inner + '<object type="RuleDefExpression" name="objRules"><property name="expRession" value="exists(%s)"/></object>' % cf)


def _region_set(regs):
    if not regs:
        return ''
    inner = ''.join('<object type="AccessorGetRegion" name="objAccessors"><property name="pathOutput" value="{Object:Single:Region}scratch.objRegion%s"/>'
                    '<property name="strName" value="%s"/></object>' % (_w(r), _x(r)) for r in regs)
    inner += ''.join('<object type="RuleDefExpression" name="objRules"><property name="expRession" value="exists({Object:Single:Region}scratch.objRegion%s)"/></object>' % _w(r) for r in regs)
    return _set('Regions exist', inner)


def _arg_list(title, desc, effect=None):
    el = lambda n, v: ('<object type="ArgumentElementString" name="objArgElements"><property name="strName" value="%s"/>%s</object>'
                       % (n, '<property name="strValue" value="%s"/>' % _x(v) if v is not None else ''))
    return ('<object type="ArgumentList" name="objArgLists"><property name="strName" value="Display Data"/>%s%s%s</object>'
            % (el('strTitle', title), el('strDesc', desc), el('strEffect', effect) if effect is not None else ''))


def _effect_blocks(s, owner, specs, name, where, fallback='OK', countries=None):
    """Effect specs -> (CustomEffectDefActions xml blocks named name, must, regs, fleet regions, extra conditions, notes).
    The plain actions go in one block; an effect that brings its own blocks (peace) adds them."""
    countries = countries if countries is not None else s.countries()
    flat, blocks, effs, must, regs, fleet, extra, notes = [], [], [], [], [], set(), [], []
    for spec in specs or []:
        xml, m, r, ex, eff = _action(_cede(s, spec, owner), owner)
        _check_values(s, spec)
        for c in m:
            if c and not isinstance(c, str):
                raise ValueError('elige un solo país en %s' % where)
            if c and c not in countries:
                raise ValueError(_no_country(c))
            if not c:
                raise ValueError('falta elegir un país en %s' % where)
        (blocks if xml.startswith(BLOCK) else flat).append(xml)
        effs.append(eff)
        must += [c for c in m if c not in must]
        regs += [x for x in r if x not in regs]
        fleet |= set(r) if spec.get('type') == 'units' else set()      # units may appear at sea (fleets)
        extra += [x for x in ex if x not in extra]
        notes += _spec_notes(spec)
    _one_move_per_region(''.join(flat + blocks))
    out = ['<object type="CustomEffectDefActions" name="%s"><property name="strLabel" value="%s"/>%s</object>'
           % (name, _x('; '.join(e for e in effs if e) or fallback), ''.join(flat))] if any(flat) else []
    out += [x for b in blocks for x in _split_blocks(b, name)]
    return out, must, regs, fleet, extra, notes


def _split_blocks(xml, name, cond=''):
    """Blocks of an effect xml, renamed to name, with cond (objConditions sets) put first in each."""
    out = []
    for b in ET.fromstring('<x>%s</x>' % xml):
        b.set('name', name)
        for k, c in enumerate(ET.fromstring('<x>%s</x>' % cond)):
            b.insert(1 + k, c)
        out.append(ET.tostring(b, encoding='unicode'))
    return out


def _choice_xml(cl, title, desc, effects_xml):
    """A window's choice (PlayerDecisionChoiceDefCustom): create_decision and choice_add."""
    return ('<object type="PlayerDecisionChoiceDefCustom" name="objChoiceDefs"><property name="strLabel" value="%s"/>%s%s</object>'
            % (_x(cl), _arg_list(title or 'OK', desc or '', ''), effects_xml))


ROLL = '{int:Single}scratch.nOutcomeRoll'


def _roll_set():
    """«La suerte decide»: one roll 1-100 in the decision's conditions, read by every outcome's range."""
    return _set('Outcome roll', '<object type="AccessorGetRandomNumberSimple" name="objAccessors"><property name="pathOutput" value="%s"/>'
                                '<property name="nMinValue" value="1"/><property name="nMaxValue" value="100"/></object>' % ROLL)


def _luck_blocks(s, owner, ch, n, countries):
    """(blocks, must, regs, fleet, extra, notes) of a «La suerte decide» choice: ch['luck'] = [{'pct', 'effects'}, …], the
    pcts add up to 100; each outcome's blocks only run when the roll falls in its range."""
    outs = ch.get('luck') or []
    pcts = [_int(o.get('pct'), 'el porcentaje') for o in outs]
    if len(outs) < 2 or sum(pcts) != 100 or min(pcts) < 1:
        raise ValueError('«La suerte decide» necesita al menos dos resultados con porcentajes de 1 o más que sumen 100')
    res, lo = [[], [], [], set(), [], []], 0
    for k, (o, pct) in enumerate(zip(outs, pcts)):
        bl, m, r, f, ex, nt = _effect_blocks(s, owner, o.get('effects'), 'objChoiceEffects', 'la elección %d, resultado %d' % (n + 1, k + 1),
                                             'Outcome %d' % (k + 1), countries)
        hi = lo + pct
        rules = ''.join('<object type="RuleDefExpression" name="objRules"><property name="expRession" value="%s %s %d"/></object>' % (ROLL, op, v)
                        for op, v in (('GT', lo), ('LTE', hi)) if (op, v) not in (('GT', 0), ('LTE', 100)))
        cond = _set('Outcome %d: roll %d-%d' % (k + 1, lo + 1, hi), rules)
        res[0] += [x for b in bl for x in _split_blocks(b, 'objChoiceEffects', cond)]
        res[1] += [c for c in m if c not in res[1]]
        res[2] += [x for x in r if x not in res[2]]
        res[3] |= f
        res[4] += [x for x in ex if x not in res[4]]
        res[5] += nt
        lo = hi
    return tuple(res)


def _repeat(rep):
    """'once' | 'turn' | 'every:N' | 'silent' | 'silent_once' -> (kind, N)."""
    if isinstance(rep, dict) and 'every' in rep:          # {'every': N} is accepted too
        rep = 'every:%s' % rep['every']
    rep = str(rep or 'once').strip()
    if rep in ('once', 'turn', 'silent', 'silent_once'):
        return rep, None
    m = re.fullmatch(r'every:(\d+)', rep)
    if m and int(m.group(1)) >= 2:
        return 'every', int(m.group(1))
    raise ValueError('repetición no válida (una vez, cada turno, cada N turnos con N de 2 o más, silencioso, una vez sin ventana)')


REPEAT_MARK = '_Repeat'       # label suffix of events the editor made repeat on purpose (event_lint: warnings, not errors)


def is_repeat(label):
    """An event the editor made repeat on purpose (REPEAT_MARK, maybe followed by _unique_label's _2, _3…)."""
    return bool(re.search(REPEAT_MARK + r'(_\d+)?$', label or ''))


def _every_set(n, frm=None, to=None):
    """Every n turns (nGameTurn % n == 0, in game on turns 3, 6, 9) counted from turn frm (the remainder becomes frm % n; the
    «from turn» rule itself is _when_set's GTE, which set_when edits) and up to turn to (LTE). n None: only «up to».
    '' if there is nothing to check."""
    frm = _int(frm, 'el turno de inicio') if str(frm if frm is not None else '').strip() else None
    to = _int(to, 'el último turno') if str(to if to is not None else '').strip() else None
    if (frm is not None and frm < 1) or (to is not None and to < 1) or (frm and to and to < frm):
        raise ValueError('los turnos «desde» y «hasta» deben ser 1 o más, y «hasta» no puede ser anterior a «desde»')
    rules = ([('{int:Single}scratch.nGameTurn %% %d == %d' % (n, (frm or 0) % n))] if n else []) + \
            (['{int:Single}scratch.nGameTurn LTE %d' % to] if to else [])
    if not rules:
        return ''
    lab = ' '.join(x for x in ('Every %d turns' % n if n else '', 'from turn %d' % frm if frm and n else '', 'to turn %d' % to if to else '') if x)
    return _set(lab[0].upper() + lab[1:], '<object type="AccessorGetCurrentTurn" name="objAccessors"><property name="pathOutput" value="{int:Single}scratch.nGameTurn"/></object>' +
                ''.join(_rule(r) for r in rules))


WAR_KINDS = ('CountryToCountry', 'CountryToAlliance', 'AllianceToCountry', 'AllianceToAlliance')


def _recipients(s, owner):
    """owner: a country, a list of countries or '@all' -> (objPlayerGen xml, the effects' default country, label part).
    With several recipients the effects' own country is '@player' (the one the event runs for)."""
    if owner == '@all':
        return '<object type="PlayerGenAll" name="objPlayerGen"/>', '@player', 'All'
    names = list(dict.fromkeys(x for x in (owner if isinstance(owner, (list, tuple)) else [owner]) if x))
    if not names:
        raise ValueError('elige quién recibe el evento')
    cs = s.countries()
    for n in names:
        if n not in cs:
            raise ValueError('no existe el país «%s»' % n)
    gen = '<object type="PlayerGenNames" name="objPlayerGen">%s</object>' % ''.join('<property name="strName" value="%s"/>' % _x(n) for n in names)
    return (gen, names[0], _a(names[0])) if len(names) == 1 else (gen, '@player', 'Several')


def _war_triggers(s, dec, gen, war, conds, used):
    """«When a war is declared»: one PlayerDecisionTrigPlayEvent per PlayEventWarDeclare* kind (sharedDataTPOA.xml
    TPOA_AnotherWorldWarByGermanyDecision; PlayEventDeclareWar is not defined in either game). war: {'aggressor', 'target'
    (a country, '@player' or none = anyone), 'once'}. The sides go to scratch.objCountryWarAggressor / WarTarget for the window
    (pathTriggerProps). A side that is an alliance has no single country: when the window uses an unnamed side, those kinds are
    left out. Conditions in objConditions, like every vanilla war trigger. Returns (xmls, notes)."""
    agg, tgt = war.get('aggressor') or None, war.get('target') or None
    for c in (agg, tgt):
        if c and c != '@player' and c not in s.countries():
            raise ValueError('no existe el país «%s»' % c)
    if agg and agg == tgt:
        raise ValueError('el agresor y el atacado deben ser distintos')
    kinds = [k for k in WAR_KINDS if not ('@aggressor' in used and not agg and k.startswith('Alliance'))
             and not ('@target' in used and not tgt and k.endswith('ToAlliance'))]
    out = []
    for k in kinds:
        pe = '{Object:Single:PlayEventWarDeclare%s}scratch.objWarEvent' % k
        sets = ''
        for side, who, var, ally in (('Declaring', agg, 'WarAggressor', k.startswith('Alliance')), ('Targetted', tgt, 'WarTarget', k.endswith('ToAlliance'))):
            cv = '{Object:Single:Country}scratch.objCountry%s' % _w(who) if who else None
            if ally and who:          # contains(alliance members, country), as TPOA
                lst = '{Object:Variable:Country}scratch.objAlliance%sCountries' % side
                inner = (_country_acc(who) + '<object type="AccessorGetAllianceCurrentCountries" name="objAccessors"><property name="pathOutput" value="%s"/>'
                         '<property name="nAllianceID" inheritFrom="%s.nAllianceID%s"/></object>' % (lst, pe, side) + _rule('contains(%s, %s)' % (lst, cv)))
                if ('@aggressor' if side == 'Declaring' else '@target') in used:
                    inner += ('<object type="AccessorGetCountry" name="objAccessors"><property name="pathOutput" value="{Object:Single:Country}scratch.objCountry%s"/>'
                              '<property name="strCountry" value="%s"/></object>' % (var, _x(who)))
            elif not ally:
                inner = ('<object type="AccessorGetCountry" name="objAccessors"><property name="pathOutput" value="{Object:Single:Country}scratch.objCountry%s"/>'
                         '<property name="nCountryID" inheritFrom="%s.nCountryID%s"/></object>' % (var, pe, side))
                if who:
                    inner += _country_acc(who) + _rule('%s.nCountryID == %s.nCountryID%s' % (cv, pe, side))
            else:
                continue
            sets += _set('%s is %s' % ('Aggressor' if side == 'Declaring' else 'Target', who or 'any country'), inner)
        once = ('<object type="TriggerEvalUntilAnsweredPlayerDecision" name="objEvalRule"><property name="strDecisionType" value="%s"/></object>' % _x(dec)
                if war.get('once') else '')
        out.append('<object type="PlayerDecisionTrigPlayEvent" name="objPlayerDecisionTriggers"><property name="pathPlayer" value="{Object:Single:Player}scratch.objPlayer"/>'
                   '<property name="otPlayEventType" value="PlayEventWarDeclare%s"/><property name="pathPlayEvent" value="%s"/>'
                   '<property name="strTypeLabel" value="%s_War%s"/><property name="strTypeToTrigger" value="%s"/>%s%s%s</object>'
                   % (k, pe, _x(dec), k, _x(dec), gen, once, sets + conds))
    notes = []
    if len(kinds) < len(WAR_KINDS):
        notes.append('la ventana usa %s sin elegirlo: solo salta cuando ese lado es un país sin alianza (si está en una, el juego '
                     'declara la guerra a nivel de alianza y no hay un único país)' % ' y '.join(
                         x for x, y in (('el agresor', '@aggressor' in used and not agg), ('el atacado', '@target' in used and not tgt)) if y))
    return out, notes


def create_decision(s, owner, title, text, choices, when=None, pct=100, ai_choice=0, ai_pct=100, label=None, extra_conditions=None, repeat='once',
                    from_turn=None, until_turn=None, trigger=None):
    """Event with window (like mods): ScriptedEventDef (repeats until answered) + trigger + decision.
    owner: a country, a list of countries or '@all' (several: the effects' «own country» is '@player', the one it runs for).
    choices: [{'title', 'desc', 'effects': [spec, …]} | {'title', 'desc', 'luck': [{'pct', 'effects'}, …]}]; the AI chooses
    'ai_choice' with 'ai_pct' % (a «La suerte decide» choice gets the AI at 100 %).
    repeat: 'once' (until answered) | 'turn' (a window every turn) | 'every:N' | 'silent' (no window: choices[0]'s effects
    every turn the conditions hold) | 'silent_once' (no window, once on turn when['turn']: TriggerEvalUntilTurn N+1 with
    nGameTurn == N, as sharedDataTPOA.xml TPOA_MunichConference).
    from_turn / until_turn: «desde el turno» (also the start of 'every:N') and «hasta el turno».
    trigger: {'type': 'war', 'aggressor', 'target', 'once'}: the window opens when a war is declared (_war_triggers); effects
    may name '@aggressor' / '@target'."""
    countries = s.countries()
    gen, me, who_lab = _recipients(s, owner)
    if not choices:
        raise ValueError('la decisión necesita al menos una elección')
    war = trigger if isinstance(trigger, dict) and trigger.get('type') == 'war' else None
    if trigger and not war:
        raise ValueError('disparador desconocido')
    rep, every = _repeat(repeat)
    if war and rep != 'once':
        raise ValueError('«al declarar la guerra» abre una ventana: no se combina con repeticiones ni con «sin ventana»')
    if rep in ('silent', 'silent_once'):
        choices = choices[:1]
        if choices[0].get('luck'):
            raise ValueError('«La suerte decide» necesita la ventana: no funciona con «Silencioso»')
    when = dict(when or {})
    has = lambda v: str(v if v is not None else '').strip() != ''
    if has(from_turn):
        # one start only: a date (or a different turn) would silently drop from_turn or shift every:N's offset
        if when.get('date') or (has(when.get('turn')) and _int(when['turn'], 'el turno') != _int(from_turn, 'el turno de inicio')):
            raise ValueError('pon el inicio una sola vez: «desde el turno» o la fecha o el turno del evento')
        when['turn'] = _int(from_turn, 'el turno de inicio')
    if has(until_turn) and has(when.get('turn')) and _int(until_turn, 'el último turno') < _int(when['turn'], 'el turno'):
        raise ValueError('los turnos «desde» y «hasta» deben ser 1 o más, y «hasta» no puede ser anterior a «desde»')
    if rep == 'silent_once' and (when.get('date') or not when.get('turn')):
        raise ValueError('«una vez sin ventana» necesita un turno, no una fecha')
    allowed = set(countries) | {'@player'} | ({'@aggressor', '@target'} if war else set())
    st = s.s
    path, notes = sc._events_doc(s)
    shared = next(o for o in st.docs[path].getroot().iter('object') if o.get('type') == 'MESharedData')
    base = _a(label or 'MOD_%s_%s' % (who_lab, _a(title)[:40] or 'Event'))
    lab = _unique_label(s, base + (REPEAT_MARK if rep not in ('once', 'silent_once') and not base.endswith(REPEAT_MARK) else ''))
    dec = lab + '_Decision'
    must, regs, extra, ch_xml = [me], [], list(extra_conditions or []), []
    labels, passive, fleet_ok, luck, blocks0 = [], None, set(), None, []
    for n, ch in enumerate(choices):
        if ch.get('luck'):
            bl, m, r, f, ex, nt = _luck_blocks(s, me, ch, n, allowed)
        else:
            bl, m, r, f, ex, nt = _effect_blocks(s, me, ch.get('effects'), 'objChoiceEffects', 'la elección %d' % (n + 1), ch.get('title') or 'OK', allowed)
        must += [c for c in m if c not in must]
        regs += [x for x in r if x not in regs]
        fleet_ok |= f
        extra += [x for x in ex if x not in extra]
        notes += nt
        blocks0 = blocks0 or bl
        cl = 'Choice%d_%s' % (n + 1, _a(ch.get('title'))[:30] or 'OK')
        while cl in labels:
            cl += 'x'
        labels.append(cl)
        if ch.get('luck') and luck is None:
            luck = len(labels) - 1
        if passive is None and not bl:
            # a human who doesn't answer gets the passive choice, as in ScenarioDefaults (strDefaultChoicePlayer = DoNothing)
            passive = cl
        ch_xml.append(_choice_xml(cl, ch.get('title'), ch.get('desc'), ''.join(bl)))
    land, allr = {prop(r, 'strName') for r in s.regions(sea=False)}, {prop(r, 'strName') for r in s.regions()}
    for r in regs:
        if r not in (allr if r in fleet_ok else land):
            raise ValueError('no existe la región «%s»' % r)
    exist = _country_set('Countries exist', must) + _region_set(regs)
    turn = _int(when['turn'], 'el turno') if when.get('turn') else None
    if rep == 'silent_once':
        when_xml = _set('Turn is %d' % turn, '<object type="AccessorGetCurrentTurn" name="objAccessors"><property name="pathOutput" value="{int:Single}scratch.nGameTurn"/></object>'
                        + _rule('{int:Single}scratch.nGameTurn == %d' % turn))
    else:
        when_xml = _when_set(when)
    # the start offset only with an explicit from_turn: a plain «from turn N» + «every K» keeps 4.4's tested nGameTurn % K == 0
    conds = when_xml + _chance_set(pct) + _every_set(every, turn if has(from_turn) else None, until_turn) + exist + ''.join(extra)
    # the decision runs in its own scratch space: the lookups an effect reads (random producer/region, city, ceded regions)
    # go in it too, or the action gets NULL («Failed to get GO with id -1»), the choice fails and the turn never ends
    used = ''.join(ch_xml)
    exist += ''.join(x for x in extra if any(v in used for v in re.findall(r'name="pathOutput" value="([^"]+)"', x)))
    if rep in ('silent', 'silent_once'):
        if not blocks0:
            raise ValueError('un evento silencioso necesita al menos un efecto')
        # no window: ScriptedEventDef with its effects (Gold sharedDataROTR.xml SpainRevolution). The effects get the lookups
        # in their own conditions too, like ROTR does
        effs = ''.join(x for b in blocks0 for x in _split_blocks(b, 'objEffects', exist))
        te = ('<object type="TriggerEvalUntilTurn" name="objTriggerEval"><property name="nTurn" value="%d"/>%s</object>' % (turn + 1, conds) if rep == 'silent_once' else
              '<object type="TriggerEvalRandomChance" name="objTriggerEval"><property name="nPercentChance" value="100"/>%s</object>' % conds)
        ev = ('<object type="ScriptedEventDef" name="objScriptedEventDefs"><property name="strTypeLabel" value="%s"/>'
              '<property name="pathPlayer" value="{Object:Single:Player}scratch.objPlayer"/>%s%s%s</object>' % (_x(lab), gen, te, effs))
        e = ET.fromstring(_resolve(ev))
        st.attach(e, shared, path=path)
        s._dec_cache = None
        notes.append(('evento sin ventana «%s» añadido: se aplica una vez, en el turno %d' % (lab, turn)) if rep == 'silent_once' else
                     'evento silencioso «%s» añadido: se aplica cada turno mientras se cumplan sus condiciones' % lab)
        if owner == '@all' and any(c in countries for c in must):
            notes.append('aviso: el evento es para todos los países y su efecto nombra un país fijo: se aplica una vez por cada país')
        return st.eid(e), notes
    ai_i = max(0, min(len(labels) - 1, _int(ai_choice or 0, 'la elección de la IA')))
    if luck is not None:            # the engine has no per-choice weights: the AI always takes the luck choice
        ai_i, ai_pct = luck, 100
        exist = _roll_set() + exist
    passive = passive or labels[ai_i]
    sides = [p for p in ('@aggressor', '@target') if p in must]
    # the window gets the war's sides through pathTriggerProps value= (every vanilla use; inheritFrom gives a NULL country)
    tprops = ''.join('<property name="pathTriggerProps" value="{Object:Single:Country}scratch.objCountry%s"/>' % _w(p) for p in sides)
    pdef = ('<object type="PlayerDecisionDef" name="objPlayerDecisionDefs"><property name="pathPlayer" value="{Object:Single:Player}scratch.objPlayer"/>%s'
            '<property name="strTypeLabel" value="%s"/><property name="strDefaultChoice" value="%s"/><property name="nDefaultChoicePercent" value="%d"/>'
            '<property name="strDefaultChoicePlayer" value="%s"/>%s%s%s</object>'
            % (tprops, _x(dec), labels[ai_i], max(0, min(100, _int(ai_pct, 'el % de la IA'))), passive, exist, ''.join(ch_xml), _arg_list(title or lab, text or '')))
    if war:
        xmls, wn = _war_triggers(s, dec, gen, war, conds, sides)
        notes += wn
        xmls.append(pdef)
    else:
        te = 'TriggerEvalUntilAnsweredPlayerDecision' if rep == 'once' else 'TriggerEvalUntilAnsweredPlayerDecisionThisTurn'   # ThisTurn: vanilla sharedData.xml
        ev = ('<object type="ScriptedEventDef" name="objScriptedEventDefs"><property name="strTypeLabel" value="%s"/>'
              '<property name="pathPlayer" value="{Object:Single:Player}scratch.objPlayer"/>%s'
              '<object type="%s" name="objTriggerEval"><property name="strDecisionType" value="%s"/>%s</object>'
              '<object type="ArgumentList" name="objArgLists"><property name="strName" value="Display Data"/></object></object>' % (_x(lab), gen, te, _x(dec), conds))
        # several recipients: only the player the event fired for (sharedData.xml GENERIC_ResearchBreakthrough, nPlayerID)
        mine = ('' if me != '@player' else
                _rule('{Object:Single:PlayEventNewScriptedEvent}scratch.objScriptEvent.nPlayerID == {Object:Single:Player}scratch.objPlayer.objCountry.nCountryID'))
        trig = ('<object type="PlayerDecisionTrigPlayEvent" name="objPlayerDecisionTriggers"><property name="pathPlayer" value="{Object:Single:Player}scratch.objPlayer"/>'
                '<property name="strTypeLabel" value="%s_PlayEvent"/><property name="strTypeToTrigger" value="%s"/>'
                '<property name="otPlayEventType" value="PlayEventNewScriptedEvent"/><property name="pathPlayEvent" value="{Object:Single:PlayEventNewScriptedEvent}scratch.objScriptEvent"/>'
                '<object type="TriggerEvalRandomChance" name="objEvalRule"><property name="nPercentChance" value="100"/>%s</object>%s</object>'
                % (_x(dec), _x(dec), _set('Scripted Event is %s' % lab, mine + '<object type="RuleDefExpression" name="objRules"><property name="expRession" '
                                           'value="{Object:Single:PlayEventNewScriptedEvent}scratch.objScriptEvent.strTypeLabel == \'%s\'"/></object>' % _x(lab)), gen))
        xmls = [ev, trig, pdef]
    ids = []
    for xml in xmls:
        e = ET.fromstring(_resolve(xml))
        st.attach(e, shared, path=path)
        ids.append(st.eid(e))
    s._dec_cache = None
    notes.append('evento «%s» añadido (con su ventana «%s»)' % (lab, title or lab))
    if war:
        notes.append('se abre cuando se declara una guerra%s%s%s' % (' de %s' % _readable(war['aggressor']) if war.get('aggressor') else '',
                                                                    ' contra %s' % _readable(war['target']) if war.get('target') else '',
                                                                    ', una sola vez' if war.get('once') else ', cada vez'))
    return ids[-1] if war else ids[0], notes      # war: the decision (its card lists the triggers that open it)


def _decision_of(s, i):
    """The PlayerDecisionDef of an event id (the decision itself, or the one its chain opens)."""
    st = s.s
    el = _event(st, i)
    if el.get('type') == 'PlayerDecisionDef':
        dec = el
    else:
        dec = next((e for e in (st.get(x['id']) for x in describe(s, el)['links']) if e.get('type') == 'PlayerDecisionDef'), None)
    if dec is None:
        raise ValueError('este evento no tiene ventana con elecciones')
    if st.doc_of.get(dec) in getattr(s, 'external', []):
        raise ValueError('esa decisión es del juego (ScenarioDefaults, compartida con otros escenarios): no se puede cambiar desde aquí')
    return dec


def _choices(dec):
    return [c for c in objs(dec) if c.get('type') == 'PlayerDecisionChoiceDefCustom']


def choice_refs(s, dec_label, choice):
    """Events that name a decision's choice: TriggerEvalUntilAnswered*.strChoiceLabel, PlayerDecisionRef.strChoiceSelected."""
    out = []
    for e in s.all_types(EVENT_TYPES):
        for o in e.iter('object'):
            t = o.get('type') or ''
            if (t.startswith('TriggerEvalUntilAnsweredPlayerDecision') and prop(o, 'strDecisionType') == dec_label and prop(o, 'strChoiceLabel') == choice
                    or t == 'PlayerDecisionRef' and prop(o, 'strTypeLabel') == dec_label and prop(o, 'strChoiceSelected') == choice):
                out.append(prop(e, 'strTypeLabel'))
                break
    return out


def choice_remove(s, i, choice):
    """Removes a choice (by label or element id) from an event's window. Refuses the last one (0 choices locks the turn);
    an AI or human default that named it moves to the first remaining choice. Returns notes (with warnings for events
    that still name it)."""
    st = s.s
    dec = _decision_of(s, i)
    chs = _choices(dec)
    ch = next((c for c in chs if prop(c, 'strLabel') == str(choice) or str(st.eid(c)) == str(choice)), None)
    if ch is None:
        raise ValueError('la ventana no tiene la elección «%s»' % choice)
    if len(chs) < 2:
        raise ValueError('es la única elección: una ventana sin elecciones no se puede cerrar y el turno se bloquea')
    lab, dl = prop(ch, 'strLabel'), prop(dec, 'strTypeLabel')
    st.remove(ch)
    rest = _choices(dec)
    notes = ['elección «%s» quitada de «%s»' % (lab, dl)]
    for p, what in (('strDefaultChoice', 'la IA'), ('strDefaultChoicePlayer', 'un jugador que no responde')):
        if prop(dec, p) == lab:
            # the human default prefers a choice with no effects (ScenarioDefaults: DoNothing)
            new = next((c for c in rest if p == 'strDefaultChoicePlayer' and not any(o.get('name') == 'objChoiceEffects' for o in objs(c))), rest[0])
            st.set_prop(dec, p, prop(new, 'strLabel'))
            notes.append('%s elige ahora «%s»' % (what, prop(new, 'strLabel')))
    for ev in choice_refs(s, dl, lab):
        notes.append('aviso: %s todavía nombra la elección «%s»: corrígelo o quítalo' % (ev, lab))
    s._dec_cache = None
    return notes


def choice_add(s, i, label, effects):
    """Adds a choice (button text label, effect specs) to an event's window. Returns notes."""
    st = s.s
    dec = _decision_of(s, i)
    owner = (describe(s, dec)['who'] or '').strip() or None
    owner = owner if owner in s.countries() else '@player' if owner else None
    # check every effect (countries, pseudo-countries this window gets, regions) before changing anything
    _bl, _m, regs, fleet, _ex, _nt = _effect_blocks(s, owner, effects, 'objChoiceEffects', 'la elección nueva', countries=_allowed(s, dec))
    land, allr = {prop(r, 'strName') for r in s.regions(sea=False)}, {prop(r, 'strName') for r in s.regions()}
    for r in regs:
        if r not in (allr if r in fleet else land):
            raise ValueError('no existe la región «%s»' % r)
    labels = [prop(c, 'strLabel') for c in _choices(dec)]
    cl = 'Choice%d_%s' % (len(labels) + 1, _a(label)[:30] or 'OK')
    while cl in labels:
        cl += 'x'
    ch = ET.fromstring(_choice_xml(cl, label, '', ''))
    last = [k for k, c in enumerate(dec) if c.get('type') == 'PlayerDecisionChoiceDefCustom']
    st.attach(ch, dec, index=last[-1] + 1 if last else None)
    notes = ['elección «%s» añadida a «%s»' % (label or 'OK', prop(dec, 'strTypeLabel'))]
    for spec in effects or []:         # same lookups and guards as «＋ Añadir al evento» on a choice
        notes += event_add(s, st.eid(dec), 'effect', spec, st.eid(ch))
    s._dec_cache = None
    return notes


def ai_weights_set(s, i, weights):
    """AI weight of a 2-choice window: weights [w1, w2] (0-100, in choice order) -> strDefaultChoice = the heavier one and
    nDefaultChoicePercent = its share, which is all vanilla has (nothing else per choice; 3 or more choices are refused).
    Returns notes."""
    st = s.s
    dec = _decision_of(s, i)
    chs = _choices(dec)
    if len(chs) != 2:
        raise ValueError('el peso de la IA solo se puede repartir entre 2 elecciones (esta ventana tiene %d)' % len(chs))
    if any(o.get('type') == 'AccessorRuleSet' and re.match(r'Outcome (roll|\d+: roll)', prop(o, 'strDebugLabel') or '') for o in dec.iter('object')):
        # create_decision forces the AI onto the luck choice at 100 %: the engine has no per-choice weights
        raise ValueError('esta ventana tiene «La suerte decide»: la IA siempre elige esa elección y su peso no se puede cambiar')
    w = [_int(x, 'el peso de la IA') for x in (weights or [])]
    if len(w) != 2 or min(w) < 0 or max(w) > 100 or not sum(w):
        raise ValueError('pon un peso de 0 a 100 para cada elección (al menos uno mayor que 0)')
    k = 0 if w[0] >= w[1] else 1
    pct = max(1, min(100, int(round(100.0 * w[k] / sum(w)))))
    st.set_prop(dec, 'strDefaultChoice', prop(chs[k], 'strLabel'))
    st.set_prop(dec, 'nDefaultChoicePercent', str(pct))
    s._dec_cache = None
    return ['la IA elige «%s» el %d %% de las veces y «%s» el resto' % (prop(chs[k], 'strLabel'), pct, prop(chs[1 - k], 'strLabel'))]


GATE_LABELS = ('GATE_HUMAN', 'GATE_AI', 'Outcome roll')     # AI-weight gates (4.4.2 fork) and «La suerte decide»'s roll: never alone
GUARD_LABEL = re.compile(r'(are (not )?at war|is not already (owned|controlled) by|Player is allied with|is (not )?in an alliance)$')


def remove_part(s, ids):
    """Removes conditions (AccessorRuleSet) and effects (Act…) of the scenario's own events, by element id. All ids are checked
    before anything changes: a bad one changes nothing. Refused: events of the game (ScenarioDefaults), AI-weight gates and
    «La suerte decide»'s roll, the trigger's link to its event, and a condition whose lookups other conditions or effects still
    read (they would get NULL: the choice fails and the turn never ends). In an ActActionRepeater only that Act goes; a repeater
    or effect block left empty goes too. Returns notes (warnings when a guard goes)."""
    st = s.s
    ext = set(getattr(s, 'external', []))
    picked = []
    for i in dict.fromkeys(ids or []):
        try:
            el = st.get(i)
        except (KeyError, ValueError):
            raise ValueError('esa condición o efecto ya no existe') from None
        t = el.get('type') or ''
        if t != 'AccessorRuleSet' and not (t.startswith('Act') and el.get('name') in ('objActions', 'objAction')):
            raise ValueError('solo se pueden quitar condiciones y efectos')
        ev = el
        while ev is not None and ev.get('type') not in EVENT_TYPES:
            ev = st.parent.get(ev)
        if ev is None:
            raise ValueError('eso no es parte de un evento')
        if st.doc_of.get(ev) in ext:
            raise ValueError('«%s» es del juego (ScenarioDefaults, compartido con otros escenarios): no se puede cambiar desde aquí' % prop(ev, 'strTypeLabel'))
        if t == 'AccessorRuleSet':
            lab = prop(el, 'strDebugLabel') or ''
            if lab.startswith(GATE_LABELS):
                raise ValueError('«%s» la necesitan las elecciones de esta ventana: no se puede quitar sola' % lab)
            if re.match(r'Outcome \d+: roll', lab):
                raise ValueError('«%s» es el reparto de «La suerte decide»: sin él se aplicarían todos los resultados a la vez' % lab)
            if any('objScriptEvent.strTypeLabel ==' in (prop(r, 'expRession') or '') for r in el.iter('object')):
                raise ValueError('esa condición une el disparador con su evento: sin ella la ventana se abriría con cualquier evento')
            if (prop(ev, 'otPlayEventType') or '').startswith('PlayEventWarDeclare') and re.match(r'(Aggressor|Target) is (?!any country$)', lab):
                raise ValueError('esa condición elige qué guerra abre la ventana (quién la declara o a quién): sin ella se abriría con cualquier guerra')
        picked.append((el, ev))
    els = [e for e, _ev in picked]
    out = lambda o: (re.search(r'scratch\.(\w+)$', prop(o, 'pathOutput') or '') or [None, None])[1]
    reads = lambda o, skip='pathOutput': ' '.join(x for p in o if p.tag == 'property' and p.get('name') != skip
                                                  for x in (p.get('value'), p.get('inheritFrom'), p.get('computeFrom')) if x)
    for el, ev in picked:
        if el.get('type') != 'AccessorRuleSet':
            continue
        made = {out(a) for a in el.iter('object')} - {None}
        # the rest of the event without every picked part (two copies of one lookup can't cover each other)
        rest = [o for o in ev.iter('object') if not any(_inside(st, o, x) for x in els)]
        # a lookup elsewhere covers a reader only at event level or in the reader's own effect block; a lookup of a variable
        # by itself (AccessorGetCountry objCountryWarAggressor from objCountryWarAggressor.strName) defines nothing
        defs = {}
        for o in rest:
            if out(o) and not re.search(r'scratch\.%s\b' % out(o), reads(o)):
                defs.setdefault(out(o), set()).add(_block_of(st, o))
        read = {v for o in rest for v in made if (_block_of(st, o) not in defs.get(v, ()) and None not in defs.get(v, ()))
                and re.search(r'scratch\.%s\b' % v, reads(o))}
        # a war trigger's variables reach its window through the decision's pathTriggerProps
        for dec in (d for d in s.all_types(('PlayerDecisionDef',)) if ev.get('type') == 'PlayerDecisionTrigPlayEvent'
                    and prop(d, 'strTypeLabel') == prop(ev, 'strTypeToTrigger')):
            read |= {v for v in made if v not in defs and re.search(r'scratch\.%s\b' % v, ' '.join(
                p.get('value') or '' for p in dec if p.tag == 'property' and p.get('name') == 'pathTriggerProps'))}
        if read:
            raise ValueError('esa condición lee %s, que usan otras condiciones o efectos del evento: sin ella fallarían '
                             '(la ventana no se podría cerrar y el turno no acabaría)' % ', '.join(sorted(read)))
    notes = []
    for el, ev in picked:
        if any(o is not el and _inside(st, el, o) for o in els):      # already inside another removed part
            continue
        par = st.parent.get(el)
        lab = prop(ev, 'strTypeLabel')
        if el.get('type') == 'AccessorRuleSet':
            st.remove(el)
            notes.append('%s: quitada la condición «%s»' % (lab, prop(el, 'strDebugLabel') or ''))
            if par is not None and par.get('type') == 'CustomEffectDefActions' or GUARD_LABEL.search(prop(el, 'strDebugLabel') or ''):
                notes.append('aviso: era la comprobación de un efecto; sin ella el efecto se aplica aunque no se cumpla y puede fallar '
                             '(la ventana no se podría cerrar)')
            continue
        st.remove(el)
        notes.append('%s: quitado «%s»' % (lab, action_text(el, _ctx(ev))))
        if par is not None and par.get('type') == 'ActActionRepeater' and not any((c.get('type') or '').startswith('Act') for c in objs(par)):
            el, par = par, st.parent.get(par)
            st.remove(el)
        if par is not None and par.get('type') == 'CustomEffectDefActions' and not any((c.get('type') or '').startswith('Act') for c in objs(par)):
            st.remove(par)
            if ev.get('type') == 'ScriptedEventDef' and not any(c.get('type') == 'CustomEffectDefActions' for c in objs(ev)) and _decision_link(s, ev) is None:
                notes.append('aviso: %s ya no tiene efectos: no hace nada' % lab)
    s._dec_cache = None
    return notes


def _inside(st, el, anc):
    """el is anc or hangs from it."""
    while el is not None:
        if el is anc:
            return True
        el = st.parent.get(el)
    return False


def _block_of(st, o):
    """The effect block (CustomEffectDefActions) o hangs from, or None (event level)."""
    while o is not None and o.get('type') != 'CustomEffectDefActions':
        o = st.parent.get(o)
    return o


def _decision_link(s, ev):
    te = next((x for x in objs(ev) if x.get('name') == 'objTriggerEval'), None)
    return prop(te, 'strDecisionType') if te is not None else None


def drop_country(s, name):
    """A country is deleted: the scenario's own events lose it. An event whose PlayerGenNames names it with others loses only that
    name (the game drops at load an event that names a missing country, for every recipient); one that names only it goes with
    its chain (remove_chain). The game's shared events (ScenarioDefaults) are not touched. Returns notes.
    The only place events lose a deleted country: scenario_layers' country delete calls this, before the country goes."""
    st, ext = s.s, set(getattr(s, 'external', []))
    notes = []
    for ev in list(s.all_types(EVENT_TYPES)):
        if st.doc_of.get(ev) in ext or not st.alive(ev):
            continue
        g, names = _gen_names(s, ev)
        if g is None or g.get('type') != 'PlayerGenNames' or name not in names:
            continue
        rest = [n for n in names if n != name]
        if rest:
            _set_multi(st, g, 'strName', rest)
            notes.append('evento %s: %s ya no lo recibe' % (prop(ev, 'strTypeLabel'), name))
        else:
            # a trigger whose window other triggers still open (another country's, the game's crisis…) goes alone
            others = ev.get('type') == 'PlayerDecisionTrigPlayEvent' and any(
                t is not ev and st.alive(t) and prop(t, 'strTypeToTrigger') == prop(ev, 'strTypeToTrigger') and _gen_names(s, t)[1] != [name]
                for t in s.all_types(('PlayerDecisionTrigPlayEvent',)))
            if others:
                st.remove(ev)
            else:
                remove_chain(s, st.eid(ev))
            notes.append('evento %s: quitado (era de %s)' % (prop(ev, 'strTypeLabel'), name))
    s._dec_cache = None
    return notes


TEMPLATE_KINDS = ('war', 'embargo', 'gov', 'resource', 'units', 'independence', 'decision', 'liberate', 'peace', 'near_defeat', 'independence_turn',
                  'money', 'peace_all')


def create_template(s, kind, p):
    """Templates of the Events tab; p = form data. Returns (id, notes).
    p['repeat']: 'once' | 'turn' | 'every:N' | 'silent'; p['conditions']: extra condition specs (as event_add's)."""
    owner = p.get('owner')
    w = {'date': p.get('date') or None, 'turn': _int(p['turn'], 'el turno') if str(p.get('turn') or '').strip() else None}
    pct = p.get('pct')          # _chance_set: empty = 100 %, 0 or less is refused
    if kind == 'liberate':
        return create_liberate(s, p.get('gov'))
    if kind == 'near_defeat':
        return create_near_defeat(s, p)
    if kind == 'independence_turn':
        return create_independence_turn(s, p)
    conds = [_condition_xml(s, c) for c in p.get('conditions') or []]
    i, notes = _create_template(s, kind, p, owner, w, pct, [x for x, _n in conds])
    return i, notes + [n for _x, n in conds]


def _create_template(s, kind, p, owner, w, pct, conds):
    rep = p.get('repeat') or 'once'
    more = {'from_turn': p.get('from_turn'), 'until_turn': p.get('until_turn'), 'trigger': p.get('trigger')}
    if kind == 'decision':
        return create_decision(s, owner, p.get('title'), p.get('text'), p.get('choices') or [], w, pct, p.get('ai_choice', 0), p.get('ai_pct', 100),
                               extra_conditions=conds, repeat=rep, **more)
    spec = dict(p.get('effect') or {})
    spec['type'] = kind
    if kind == 'gov':
        owner = owner or spec.get('country')
    # no country in the effect: _action uses the event's own (one owner) or '@player' (a list or '@all'), never the list
    me = owner if isinstance(owner, str) and owner != '@all' else '@player'      # several recipients: the one it runs for
    xml, _m, _r, _e, eff = _action(_cede(s, spec, me), me)
    title = p.get('title') or _readable(eff, PSEUDO_EN)      # in game: never '@player receives…'
    if p.get('ask'):        # that country's human player chooses in a window; the AI applies the effect with ai_pct %
        yes = p.get('yes') or {'war': 'Declare war', 'embargo': 'Declare the embargo'}.get(kind, 'Accept')
        no = p.get('no') or {'war': 'Not now', 'embargo': 'Keep trading'}.get(kind, 'Refuse')
        return create_decision(s, owner, title, p.get('text') or '', [{'title': yes, 'desc': '', 'effects': [spec]}, {'title': no, 'desc': '', 'effects': []}],
                               w, pct, 0, _int(p['ai_pct'], 'el % de la IA') if str(p.get('ai_pct', '')).strip() != '' else 100,
                               extra_conditions=conds, repeat=rep, **more)
    return create_decision(s, owner, title, p.get('text') or '', [{'title': 'OK', 'desc': '', 'effects': [spec]}], w, pct, extra_conditions=conds, repeat=rep, **more)


def _govs(s):
    return {prop(g, 'strName') for g in s.all('GovTypeTemplate')} | {prop(c, 'strGovType') for c in s.countries().values()}


CEDE_CONQUERED = ('<object type="ActTransferRegionOwnership" name="objActions">'
                  '<property name="nRegionID" inheritFrom="{Object:Single:PlayEventConqueredRegion}scratch.objRegionEvent.nRegionIDConquered"/>'
                  '<property name="nNewCountryID" inheritFrom="{Object:Single:Player}scratch.objPlayer.objCountry.nCountryID"/></object>')


def cede_conquered(dec):
    """Generic «liberate» decisions: the game only hands over regions the liberator OWNS, and a conquered capital is only
    occupied, so the conqueror first takes ownership of it. Returns how many grants were fixed."""
    n = 0
    for ce in dec.iter('object'):
        kids = list(ce)
        for i, a in enumerate(kids):
            if a.get('type') == 'ActGrantIndependence' and 'objCandidateCountry' in ET.tostring(a, encoding='unicode') \
                    and not (i and kids[i - 1].get('type') == 'ActTransferRegionOwnership'):
                ce.insert(list(ce).index(a), ET.fromstring(CEDE_CONQUERED))
                n += 1
    return n


def create_liberate(s, gov):
    """«Create an allied state of the same ideology» when conquering the historic capital of a liberable country, for an
    ideology that lacks it: copies the scenario's GENERIC_Democratic… decision (the texts work, they use @GovType@)."""
    if not gov:
        raise ValueError('elige la ideología')
    if gov not in _govs(s):
        raise ValueError('no existe la ideología «%s» en el escenario' % gov)
    idx = _index(s)
    lab = 'GENERIC_%sLiberateCountryDecision' % _w(gov)
    if ('PlayerDecisionDef', lab) in idx:
        raise ValueError('la ideología %s ya tiene su decisión de crear un estado aliado (%s)' % (gov, lab))
    src = 'GENERIC_DemocraticLiberateCountryDecision'
    src_d = idx.get(('PlayerDecisionDef', src))
    src_t = next((e for (k, l), e in idx.items() if k == 'PlayerDecisionTrigPlayEvent' and prop(e, 'strTypeToTrigger') == src), None)
    if src_d is None or src_t is None:      # some mods remove it: copied from ScenarioDefaults (read only)
        for f in (os.path.join(os.path.dirname(sc.SCEN_ROOT), 'ScenarioDefaults', 'sharedData.xml'),
                  os.path.join(sc.GAME, 'Modern Europe', 'system', 'ScenarioDefaults', 'sharedData.xml')):
            if os.path.exists(f):
                for e in ET.parse(f).getroot().iter('object'):
                    if e.get('type') == 'PlayerDecisionDef' and prop(e, 'strTypeLabel') == src and src_d is None:
                        src_d = e
                    if e.get('type') == 'PlayerDecisionTrigPlayEvent' and prop(e, 'strTypeToTrigger') == src and src_t is None:
                        src_t = e
                break
    if src_d is None or src_t is None:
        raise ValueError('no se encuentra la decisión %s (ni en el escenario ni en ScenarioDefaults) para copiarla' % src)
    st = s.s
    path, notes = sc._events_doc(s)
    shared = next(o for o in st.docs[path].getroot().iter('object') if o.get('type') == 'MESharedData')
    ids = []
    for src in (src_t, src_d):
        new = copy.deepcopy(src)
        cede_conquered(new)
        for p in new.iter('property'):
            v = p.get('value')
            if v and p.get('name') in ('strTypeLabel', 'strTypeToTrigger'):
                p.set('value', v.replace('GENERIC_Democratic', 'GENERIC_' + _w(gov)))
            elif v and p.get('name') == 'expRession' and "strGovType == 'Democratic'" in v:
                p.set('value', v.replace("'Democratic'", "'%s'" % gov))
            elif v == 'Player is Democratic Gov Type':
                p.set('value', 'Player is %s Gov Type' % gov)
        st.attach(new, shared, path=path)
        ids.append(st.eid(new))
    notes.append('decisión «%s» añadida: un país %s que conquiste la capital histórica de un país liberable podrá crearlo como aliado %s' % (lab, gov, gov))
    return ids[1], notes


def _from_defaults(pred):
    """First event of the game's ScenarioDefaults (read only) for which pred(el) holds, or None."""
    d = os.path.join(sc.GAME, 'Modern Europe', 'system', 'ScenarioDefaults')
    for f in sorted(os.listdir(d) if os.path.isdir(d) else [], key=lambda f: f.lower() != 'shareddata.xml'):
        if f.lower().startswith('shareddata') and f.lower().endswith('.xml'):
            try:
                hit = next((e for e in ET.parse(os.path.join(d, f)).getroot().iter('object') if e.get('type') in EVENT_TYPES and pred(e)), None)
            except (ET.ParseError, OSError):
                continue
            if hit is not None:
                return hit
    return None


def _loaded_label(s, label):
    """True if the scenario loads an event with that label: its own files, or a shared file its scenario.xml points to."""
    if any(prop(e, 'strTypeLabel') == label for e in s.all_types(EVENT_TYPES)):
        return True
    sx = os.path.join(s.dir, 'scenario.xml')
    refs = re.findall(r'name="fileSharedData" value="([^"]+)"', open(sx, encoding='utf-8', errors='replace').read()) if os.path.exists(sx) else []
    for r in refs:
        f = os.path.normpath(os.path.join(s.dir, r))
        if os.path.exists(f) and 'value="%s"' % label in open(f, encoding='utf-8', errors='replace').read():
            return True
    return False


_DEFS = {}


def _has_def(t):
    """The game (MH1 or Gold, the selected one) defines object type t."""
    if sc.GAME not in _DEFS:
        txt = ''
        for d in (os.path.join(sc.GAME, 'system', 'game'), os.path.join(sc.GAME, 'Modern Europe', 'system', 'game')):
            for f in (os.listdir(d) if os.path.isdir(d) else []):
                if f.endswith('.xml'):
                    txt += open(os.path.join(d, f), encoding='utf-8', errors='replace').read()
        _DEFS[sc.GAME] = set(re.findall(r'objectDef type="(\w+)"', txt))
    return t in _DEFS[sc.GAME]


def _attach_new(s, xmls):
    """Attaches new events to the scenario's sharedDataEvents.xml: (ids, notes)."""
    st = s.s
    path, notes = sc._events_doc(s)
    shared = next(o for o in st.docs[path].getroot().iter('object') if o.get('type') == 'MESharedData')
    ids = []
    for x in xmls:
        e = ET.fromstring(x) if isinstance(x, str) else x
        st.attach(e, shared, path=path)
        ids.append(st.eid(e))
    s._dec_cache = None
    return ids, notes


# ---------------------------------------------------------------------------------------- crisis al perder la patria
CRISIS = 'GENERIC__Lost_Homeland_Crisis'
CRISIS_TRIG = CRISIS + '__Play_Event'
MOD_CRISIS_TRIG = 'MOD__Lost_Homeland_Crisis__Play_Event'      # the scenario's own list when the game's is shared (ScenarioDefaults)


def _gen_names(s, el):
    g = next((o for o in objs(el) if o.get('name') == 'objPlayerGen'), None)
    if g is None:
        return g, []
    return g, list(s.countries()) if g.get('type') == 'PlayerGenAll' else [p.get('value') for p in g if p.tag == 'property' and p.get('name') == 'strName']


def _crisis_trigs(s):
    return [e for e in s.all_types(('PlayerDecisionTrigPlayEvent',)) if prop(e, 'strTypeLabel') in (CRISIS_TRIG, MOD_CRISIS_TRIG)]


def _crisis_live(s, t):
    """False when the list names a country the scenario lacks: the game then drops the whole trigger at load («PlayerGen is
    invalid», seen in game with vanilla's «Spain» in The Politics of Appeasement), so nobody on it gets the crisis."""
    cs = s.countries()
    return all(n in cs for n in _gen_names(s, t)[1])


def near_defeat_countries(s):
    """Countries that get the game's «lost homeland» crisis window (GENERIC__Lost_Homeland_Crisis: offer peace or fight on).
    {'countries': [...], 'fixed': [...]}: fixed = in the game's shared list (ScenarioDefaults), not removable here."""
    ext, on, fixed = set(getattr(s, 'external', [])), set(), set()
    for t in [t for t in _crisis_trigs(s) if _crisis_live(s, t)]:
        g, names = _gen_names(s, t)
        on |= set(names)
        if s.s.doc_of.get(t) in ext or (g is not None and g.get('type') == 'PlayerGenAll'):
            fixed |= set(names)
    return {'countries': sorted(on), 'fixed': sorted(fixed)}


def near_defeat_set(s, country, enable):
    """Country checkbox «Crisis al perder la patria»: adds/removes the country in the PlayerGenNames of the trigger
    GENERIC__Lost_Homeland_Crisis__Play_Event (vanilla ScenarioDefaults sharedData.xml lists only 9 countries, so a new
    nation never gets it). The game's shared copy is not edited: the scenario gets its own trigger (MOD__…) for the same
    decision. Returns notes."""
    countries = s.countries()
    if country not in countries:
        raise ValueError('no existe el país «%s»' % country)
    st, ext = s.s, set(getattr(s, 'external', []))
    trigs = _crisis_trigs(s)
    has = [t for t in trigs if country in _gen_names(s, t)[1] and _crisis_live(s, t)]
    if not enable:
        if not has:
            return ['%s no tiene la crisis al perder la patria' % country]
        for t in has:
            if st.doc_of.get(t) in ext or _gen_names(s, t)[0].get('type') == 'PlayerGenAll':
                raise ValueError('%s está en la lista del juego (ScenarioDefaults, compartida con otros escenarios): no se puede quitar desde este escenario' % country)
        for t in has:
            g, names = _gen_names(s, t)
            rest = [n for n in names if n != country]
            if not rest and prop(t, 'strTypeLabel') == MOD_CRISIS_TRIG:
                st.remove(t)
            else:
                _set_multi(st, g, 'strName', rest)
        return ['%s ya no tiene la crisis al perder la patria' % country]
    if has:
        return ['%s ya tiene la crisis al perder la patria' % country]
    local = [t for t in trigs if st.doc_of.get(t) not in ext and _gen_names(s, t)[0] is not None and _gen_names(s, t)[0].get('type') == 'PlayerGenNames']
    t = next((t for t in local if prop(t, 'strTypeLabel') == CRISIS_TRIG), None) or next((t for t in local if prop(t, 'strTypeLabel') == MOD_CRISIS_TRIG), None)
    notes = []
    if t is None:
        src = next(iter(trigs), None)
        src = src if src is not None else _from_defaults(lambda e: e.get('type') == 'PlayerDecisionTrigPlayEvent' and prop(e, 'strTypeLabel') == CRISIS_TRIG)
        if src is None:
            raise ValueError('no se encuentra la crisis al perder la patria (%s) ni en el escenario ni en ScenarioDefaults' % CRISIS_TRIG)
        t = copy.deepcopy(src)
        next(p for p in t if p.tag == 'property' and p.get('name') == 'strTypeLabel').set('value', MOD_CRISIS_TRIG)
        g = next(o for o in objs(t) if o.get('name') == 'objPlayerGen')
        g.attrib['type'] = 'PlayerGenNames'
        for p in [p for p in g if p.tag == 'property']:
            g.remove(p)
        new = [t]
        if not _loaded_label(s, CRISIS):          # a mod without the game's sharedData.xml: bring the decision too
            dec = _from_defaults(lambda e: e.get('type') == 'PlayerDecisionDef' and prop(e, 'strTypeLabel') == CRISIS)
            if dec is None:
                raise ValueError('no se encuentra la decisión %s en ScenarioDefaults para copiarla' % CRISIS)
            new.append(copy.deepcopy(dec))
        _ids, notes = _attach_new(s, new)
        notes.append('lista propia de la crisis al perder la patria creada (%s)' % MOD_CRISIS_TRIG)
    g, names = _gen_names(s, t)
    # one missing country (vanilla lists «Spain»; The Politics of Appeasement has none) and the game drops the whole
    # trigger at load («PlayerGen is invalid», seen in game): the crisis never fired for anyone
    gone = [n for n in names if n not in countries]
    if gone:
        notes.append('quitados de la lista de la crisis los países que no existen en este escenario (el juego descartaba la lista entera): %s' % ', '.join(gone))
    _set_multi(st, g, 'strName', [n for n in names if n in countries] + [country])
    return notes + ['%s tendrá la crisis al perder la patria (ofrecer la paz o seguir luchando)' % country]


# ---------------------------------------------------------------------------------------- al borde de la derrota
NEAR_TEXTS = {'': ('%s is on the brink of defeat', 'The capital has fallen and most of the homeland is occupied. Do we seek peace?'),
              'OfferSurrender': ('Seek peace', 'Propose peace to every enemy, ceding the regions they hold.'),
              'DoNothing': ('Fight on', 'The war goes on.')}


NEAR_SRC = 'GENERIC_USSRNearDefeat'


def _near_defeat_src(s, parts=(0, 1, 2)):
    """The game's GENERIC_USSRNearDefeat [event, trigger, decision] (the scenario's copy, else ScenarioDefaults), only the parts asked."""
    want = (lambda e: e.get('type') == 'ScriptedEventDef' and prop(e, 'strTypeLabel') == NEAR_SRC,
            lambda e: e.get('type') == 'PlayerDecisionTrigPlayEvent' and prop(e, 'strTypeToTrigger') == NEAR_SRC + 'Decision',
            lambda e: e.get('type') == 'PlayerDecisionDef' and prop(e, 'strTypeLabel') == NEAR_SRC + 'Decision')
    want = [want[k] for k in parts]
    found = [next((e for e in s.all_types(EVENT_TYPES) if w(e)), None) for w in want]
    found = [f if f is not None else _from_defaults(w) for f, w in zip(found, want)]
    if any(f is None for f in found):
        raise ValueError('no se encuentra %s (ni en el escenario ni en ScenarioDefaults) para copiarlo' % NEAR_SRC)
    return found


def _peace_all_blocks(s):
    """The effect blocks of the game's near-defeat «OfferSurrender» choice (sharedData.xml GENERIC_USSRNearDefeatDecision), as xml."""
    ch = next((c for c in _choices(_near_defeat_src(s, (2,))[0]) if prop(c, 'strLabel') == 'OfferSurrender'), None)
    out = ''
    for b in (objs(ch) if ch is not None else []):
        if b.get('type') == 'CustomEffectDefActions':
            b = copy.deepcopy(b)
            b.tail = None
            out += ET.tostring(b, encoding='unicode')
    if not out:
        raise ValueError('no se encuentra la paz en todas las guerras (%sDecision, OfferSurrender) para copiarla' % NEAR_SRC)
    return out


def create_near_defeat(s, p):
    """Template «Al borde de la derrota»: a copy of the game's GENERIC_USSRNearDefeat (event, trigger, decision) for country
    p['country']: at war, without its capital region p['capital'] (default: its historic capital), with p['lost'] homeland
    regions out of its control and at least p['keep'] still held. Offer peace (AI: p['ai_pct'] %, default 70) or fight on."""
    c = p.get('country') or p.get('owner')
    if c not in s.countries():
        raise ValueError('no existe el país «%s»' % c)
    lab = 'GENERIC_%sNearDefeat' % _a(c)
    if any(_loaded_label(s, x) for x in (lab, lab + 'Decision', lab + 'Decision_PlayEvent_ScriptEvent')):
        raise ValueError('%s ya tiene su evento «al borde de la derrota» (%s)' % (c, lab))
    cap = p.get('capital') or capital_region(s, c)
    if not cap or cap not in {prop(r, 'strName') for r in s.regions(sea=False)}:
        raise ValueError('elige la región de la capital de %s' % c)
    held = sum(1 for r in objs(s.countries()[c]) if r.get('type') == 'Region')
    lost = _int(p.get('lost') or max(1, held // 2), 'las regiones perdidas')
    keep = _int(p.get('keep') or 1, 'las regiones que conserva')
    pct = _int(p.get('ai_pct') if str(p.get('ai_pct') or '').strip() else 70, 'el % de la IA')
    if lost < 1 or keep < 1 or not 0 <= pct <= 100:
        raise ValueError('las regiones deben ser al menos 1 y el % de la IA entre 0 y 100')
    found = _near_defeat_src(s)
    new = []
    for f in found:
        x = ET.tostring(f, encoding='unicode')
        x = x.replace('scratch.objUSSRControlledHomelandRegions) GTE 1"', 'scratch.objUSSRControlledHomelandRegions) GTE %d"' % keep)
        x = x.replace('Controls 1 or More', 'Controls %d or More' % keep).replace('GTE 26"', 'GTE %d"' % lost).replace('26 or More', '%d or More' % lost)
        x = x.replace('value="USSR"', 'value="%s"' % _x(c)).replace('value="Muscovy"', 'value="%s"' % _x(cap))
        x = x.replace('Muscovy', _w(cap)).replace('USSR', _a(c))
        e = ET.fromstring(x)
        for pp in e.iter('property'):
            if pp.get('name') == 'nDefaultChoicePercent':
                pp.set('value', str(pct))
        for al in e.iter('object'):        # the game's texts name the USSR: plain English texts instead
            if al.get('type') != 'ArgumentElementString' or not any((q.get('computeFrom') or '').startswith('getString') for q in al):
                continue
            m = re.search(r'NearDefeatDecision\.PopOut\.(?:Choice\.(\w+)\.)?(Title|Desc|Effect)', ''.join(q.get('computeFrom') or '' for q in al))
            txt = NEAR_TEXTS.get(m.group(1) or '', ('', '')) if m else ('', '')
            val = (txt[0] % c if '%s' in txt[0] else txt[0]) if m and m.group(2) == 'Title' else txt[1] if m and m.group(2) == 'Desc' else ''
            for q in [q for q in al if q.get('name') == 'strValue']:
                al.remove(q)
            ET.SubElement(al, 'property', {'name': 'strValue', 'value': val})
        new.append(e)
    ids, notes = _attach_new(s, new)
    notes.append('evento «%s» añadido: %s, sin %s y con %d regiones de su patria perdidas, puede pedir la paz' % (lab, c, cap, lost))
    return ids[0], notes


# ---------------------------------------------------------------------------------------- independencia en el turno N
PLAYER_COUNTRY = '{Object:Single:Player}scratch.objPlayer.objCountry'


def _silent_event(lab, gen, conds, effects):
    return ('<object type="ScriptedEventDef" name="objScriptedEventDefs"><property name="strTypeLabel" value="%s"/>'
            '<property name="pathPlayer" value="{Object:Single:Player}scratch.objPlayer"/>%s'
            '<object type="TriggerEvalRandomChance" name="objTriggerEval"><property name="nPercentChance" value="100"/>%s</object>%s</object>'
            % (_x(lab), gen, conds, effects))


def create_independence_turn(s, p):
    """Template «Independencia en el turno N»: from turn p['turn'] (or date p['date']) the inactive country p['to'] becomes
    independent, whoever owns its historic capital (p['grantor'] = 'owner', the default) or from a fixed country. A silent
    event that checks every turn until the country is active. p['establish'] (Gold only): ActEstablishCountry, no grantor.
    p['no_alliance']: the next turns the grantor cancels the alliance the engine always makes (−300 relations); the AI may
    ally again. Returns (id, notes)."""
    to, grantor = p.get('to'), p.get('grantor') or 'owner'
    countries = s.countries()
    if to not in countries:
        raise ValueError('no existe el país «%s»' % to)
    w = {'date': p.get('date') or None, 'turn': _int(p['turn'], 'el turno') if str(p.get('turn') or '').strip() else None}
    when = _when_set(w)
    if not when:
        raise ValueError('pon el turno (o la fecha) de la independencia')
    cap = p.get('capital') or capital_region(s, to)
    if not cap or cap not in {prop(r, 'strName') for r in s.regions(sea=False)}:
        raise ValueError('%s no tiene capital histórica (strOriginalCapital): elige su región' % to)
    establish, no_ally = bool(p.get('establish')), bool(p.get('no_alliance'))
    if establish and not _has_def('ActEstablishCountry'):
        raise ValueError('crear un país sin concedente (ActEstablishCountry) solo existe en Making History Gold')
    if no_ally and not w['turn']:
        raise ValueError('«sin alianza» necesita un turno, no una fecha')
    vt = '{Object:Single:Country}scratch.objCountry%s' % _w(to)
    inactive = _set('%s is not active' % to, _country_acc(to) +
                    '<object type="RuleDefExpression" name="objRules"><property name="expRession" value="exists(%s)"/></object>'
                    '<object type="RuleDefExpression" name="objRules"><property name="expRession" value="%s.bSurrendered"/></object>' % (vt, vt))
    notes = []
    if grantor != 'owner' and not establish:
        if grantor not in countries:
            raise ValueError('no existe el país «%s»' % grantor)
        i, notes = create_decision(s, grantor, '%s independence' % to, '', [{'title': 'OK', 'effects': [{'type': 'independence', 'from': grantor, 'to': to}]}],
                                   w, label='MOD_%s_Independence' % _a(to), extra_conditions=[inactive], repeat='silent')
    else:
        # only the capital's owner runs it (PlayerGenAll would grant once per country); it is the grantor
        vr = '{Object:Single:Region}scratch.objRegion%s' % _w(cap)
        own = _set('Player owns %s' % cap, '<object type="RuleDefExpression" name="objRules"><property name="expRession" value="%s.nOwnerID == %s.nCountryID"/></object>' % (vr, PLAYER_COUNTRY))
        look = inactive + _region_set([cap])
        act = ('<object type="ActEstablishCountry" name="objActions"><property name="strCountry" value="%s"/><property name="strRegion" value="%s"/></object>' % (_x(to), _x(cap))
               if establish else
               '<object type="ActGrantIndependence" name="objActions"><property name="strFromCountry" inheritFrom="%s.strName"/><property name="strToCountry" value="%s"/></object>'
               % (PLAYER_COUNTRY, _x(to)))
        eff = '<object type="CustomEffectDefActions" name="objEffects"><property name="strLabel" value="%s"/>%s%s</object>' % (_x('%s becomes independent' % to), look, act)
        lab = _unique_label(s, 'MOD_%s_Independence%s' % (_a(to), REPEAT_MARK))
        ids, notes = _attach_new(s, [_silent_event(lab, '<object type="PlayerGenAll" name="objPlayerGen"/>', when + look + own, eff)])
        i = ids[0]
        notes.append(('evento «%s» añadido: desde %s, %s se crea en %s sin concedente' % (lab, w['date'] or 'el turno %d' % w['turn'], to, cap)) if establish else
                     'evento «%s» añadido: desde %s, quien posea %s concede la independencia a %s' % (lab, w['date'] or 'el turno %d' % w['turn'], cap, to))
    if no_ally and not establish:
        n = w['turn']
        ally = ('<object type="AccessorIsAllied" name="objAccessors"><property name="pathOutput" value="{bool:Single}scratch.bAllied%s"/>'
                '<property name="nCountryID" inheritFrom="%s.nCountryID"/><property name="nAllyID" inheritFrom="%s.nCountryID"/></object>'
                '<object type="RuleDefExpression" name="objRules"><property name="expRession" value="{bool:Single}scratch.bAllied%s"/></object>' % (_w(to), PLAYER_COUNTRY, vt, _w(to)))
        # only a 2-member alliance (the grantor and the new country): every member of a bigger alliance is allied with it
        # too and would leave or wreck relations; then nothing happens (vanilla «Player Is In Alliance», sharedData.xml:7434)
        pair = ('<object type="AccessorGetCountryAllies" name="objAccessors"><property name="pathOutput" value="{Object:Variable:Country}scratch.objAllies"/></object>'
                '<object type="RuleDefExpression" name="objRules"><property name="expRession" value="sizeOf({Object:Variable:Country}scratch.objAllies) == 2"/></object>')
        look = _country_set('%s exists' % to, [to]) + _set('Player is allied with %s' % to, _country_acc(to) + ally) + _set('Alliance of two', pair)
        window = _set('Turn %d to %d' % (n + 1, n + 3), '<object type="AccessorGetCurrentTurn" name="objAccessors"><property name="pathOutput" value="{int:Single}scratch.nGameTurn"/></object>'
                      '<object type="RuleDefExpression" name="objRules"><property name="expRession" value="{int:Single}scratch.nGameTurn GTE %d"/></object>'
                      '<object type="RuleDefExpression" name="objRules"><property name="expRession" value="{int:Single}scratch.nGameTurn LTE %d"/></object>' % (n + 1, n + 3))
        dip = ''.join('<object type="ActIncDipRelations" name="objActions"><property name="nSourceCountryID" inheritFrom="%s.nCountryID"/>'
                      '<property name="nTargetCountryID" inheritFrom="%s.nCountryID"/><property name="nAmount" value="-300"/></object>' % (x, y)
                      for x, y in ((PLAYER_COUNTRY, vt), (vt, PLAYER_COUNTRY)))
        eff = ('<object type="CustomEffectDefActions" name="objEffects"><property name="strLabel" value="%s"/>%s'
               '<object type="ActCancelDefensePact" name="objActions"><property name="strPlayer" inheritFrom="{Object:Single:Player}scratch.objPlayer.strName"/>'
               '<property name="strCountry" value="%s"/></object>%s</object>' % (_x('Break the alliance with %s' % to), look, _x(to), dip))
        lab2 = _unique_label(s, 'MOD_%s_NoAlliance%s' % (_a(to), REPEAT_MARK))
        _ids, n2 = _attach_new(s, [_silent_event(lab2, '<object type="PlayerGenAll" name="objPlayerGen"/>', window + look, eff)])
        notes += [x for x in n2 if x not in notes]
        notes.append('evento «%s» añadido: en los turnos %d a %d, el aliado de %s rompe la alianza (−300 de relaciones); la IA puede volver a aliarse' % (lab2, n + 1, n + 3, to))
        notes.append('solo si la alianza es de dos países: si quien la concede ya tenía aliados, no se rompe nada')
    if not establish:
        notes.append('el juego siempre alía al país liberado con quien lo libera y le copia la ideología')
    return i, notes


# ---------------------------------------------------------------------------------------- AI (player<País>.xml)
GOAL_ES = {
    'HGoalHelpCountryWinWar': 'Si {B} ataca a {A}, {me} ayuda a {A} (dinero, armas y, si puede, entra en la guerra)',
    'HGoalConquerCountry': '{A} quiere conquistar {B}',
    'HGoalLiberateCountry': '{A} quiere liberar {B}',
    'HGoalMaintainIndepend': '{A} quiere mantener su independencia frente a {B}',
    'HGoalOverpowerCountry': '{A} quiere ser militarmente más fuerte que {B}',
    'HGoalWeakenCountry': '{A} quiere debilitar a {B}',
    'HGoalAcquireRegions': '{A} quiere conseguir las regiones de la lista «{RegionList}»',
    'HGoalProtectRegions': '{A} quiere proteger las regiones de la lista «{RegionList}»',
    'HGoalKeepRegions': '{A} quiere conservar las regiones de la lista «{RegionList}»',
    'HGoalLiberateRegions': '{A} quiere liberar las regiones de la lista «{RegionList}»',
    'HGoalFormAlliance': '{A} quiere aliarse con {TargetCountryNames}',
    'HGoalAvoidWar': '{A} quiere evitar la guerra con {TargetCountryNames}',
    'HGoalTurnOneUnitOrder': 'en el primer turno, la unidad {UnitName} recibe la orden {UnitOrder} ({ObjectiveName})',
}
GOAL_EXPL = {
    'HGoalHelpCountryWinWar': 'Support this country through financial aid, arms trades, and, possibly, your intervention in its war.',
    'HGoalConquerCountry': 'Conquer this country.',
    'HGoalFormAlliance': 'Build alliances by proposing and signing Defense Pacts.',
}


def _pd(s, country):
    pd = next((p for p in s.all('MEPlayerData') if prop(p, 'strOwner') == country), None)
    if pd is None:
        raise ValueError('no hay datos de jugador (player%s.xml) para %s' % (country, country))
    return pd


def _blocks(pd):
    out = {}
    for b in objs(pd):
        if b.get('name') == 'objParameterBlocks' and prop(b, 'strName'):
            out[prop(b, 'strName')] = b
    return out


def _block_vals(b):
    vals = {}
    if b is None:
        return vals
    for x in objs(b):
        n = prop(x, 'strName')
        if x.get('type') == 'StringParameter':
            vals[n] = prop(x, 'strValue')
        else:
            vs = [p.get('value') for p in x if p.tag == 'property' and p.get('name') not in ('strName',)]
            vals[n] = ', '.join(v for v in vs if v)
    return vals


def _multi(el, name):
    return [p.get('value') for p in el if p.tag == 'property' and p.get('name') == name and p.get('value')]


def _set_multi(st, el, name, values):
    for p in [p for p in el if p.tag == 'property' and p.get('name') == name]:
        el.remove(p)
    kids = list(el)
    idx = max([k for k, c in enumerate(kids) if c.tag == 'property'] or [-1]) + 1
    for v in values:
        n = ET.Element('property', {'name': name, 'value': v})
        el.insert(idx, n)
        idx += 1
        st.parent[n] = el
        st.doc_of[n] = st.doc_of[el]
    st.touch(el, structural=True)


def _op_text(me, op):
    tg = _multi(op, 'strTargetCountries')
    rl = prop(op, 'strTargetRegionList')
    a, b = _multi(op, 'strWarTriggerCountriesA'), _multi(op, 'strWarTriggerCountriesB')
    t = '%s ataca a %s' % (me, ', '.join(tg) or '?') if tg else '%s ataca las regiones de «%s»' % (me, rl or '?')
    if tg and rl:
        t += ' (regiones de «%s»)' % rl
    if a or b:
        t += ' cuando %s esté en guerra con %s' % (' o '.join(a) or '?', ' o '.join(b) or '?')
    if prop(op, 'dateTrigger'):
        t += ', desde el %s' % prop(op, 'dateTrigger')
    if prop(op, 'dateExpires'):
        t += ' hasta el %s' % prop(op, 'dateExpires')
    pre = _multi(op, 'strPrereqOperations')
    if pre:
        t += ', después de la operación %s' % ', '.join(pre)
    if prop(op, 'bSuppressesAggression') == 'true':
        t += ' (mientras tanto no busca otras guerras)'
    return t


def ai_rules(s, country):
    st = s.s
    pd = _pd(s, country)
    blocks = _blocks(pd)
    out = {'country': country, 'player_id': st.eid(pd), 'goals': [], 'warplans': [], 'allegiance': [], 'events': [],
           'triggers': [dict(t, text=_trigger_text(country, t)) for t in triggers(s, country)]}
    for g in objs(pd):
        if g.get('type') != 'HistoricalGoalRef':
            continue
        t = prop(g, 'otGoalType') or ''
        vals = _block_vals(blocks.get(prop(g, 'strTargetBlockName')))
        txt = GOAL_ES.get(t, t.replace('HGoal', '') + ' {A} {B}')
        rep = {'me': country, 'A': vals.get('CountryAName') or country, 'B': vals.get('CountryBName') or '?'}
        rep.update({k: v for k, v in vals.items() if k not in ('CountryAName', 'CountryBName')})
        txt = re.sub(r'\{(\w+)\}', lambda m: rep.get(m.group(1), '?'), txt)
        if prop(g, 'bActive') == 'false':
            txt += ' (desactivada)'
        out['goals'].append({'id': st.eid(g), 'type': t, 'text': txt, 'a': vals.get('CountryAName'), 'b': vals.get('CountryBName'),
                             'editable': t in ('HGoalHelpCountryWinWar', 'HGoalConquerCountry', 'HGoalOverpowerCountry', 'HGoalLiberateCountry')})
    ai = next((x for x in objs(pd) if x.get('type') == 'MEAIData'), None)
    if ai is not None:
        for wp in objs(ai):
            if wp.get('type') == 'WarPlan':
                ops = [{'id': st.eid(op), 'text': _op_text(country, op), 'name': prop(op, 'strName'), 'targets': _multi(op, 'strTargetCountries'),
                        'region_list': prop(op, 'strTargetRegionList') or '', 'trig_a': _multi(op, 'strWarTriggerCountriesA'),
                        'trig_b': _multi(op, 'strWarTriggerCountriesB'), 'date': prop(op, 'dateTrigger') or '', 'expires': prop(op, 'dateExpires') or ''}
                       for op in objs(wp) if op.get('type') == 'WarPlanOperation']
                out['warplans'].append({'id': st.eid(wp), 'name': prop(wp, 'strName'), 'weight': prop(wp, 'nWeight'), 'ops': ops})
            elif wp.get('type') == 'ForceAllegiancePlan':
                tg = _multi(wp, 'strTargetCountries')
                txt = 'Cuando %s esté en guerra con %s, %s presiona a %s para que se unan a su bando (%s–%s tratados cada %s–%s turnos%s)' % (
                    prop(wp, 'strWarTriggerCountryA'), prop(wp, 'strWarTriggerCountryB'), country, ', '.join(tg),
                    prop(wp, 'nMinTreatyCount'), prop(wp, 'nMaxTreatyCount'), prop(wp, 'nMinTreatyInterval'), prop(wp, 'nMaxTreatyInterval'),
                    ('; %s %% de declararles la guerra si no' % prop(wp, 'nDeclareWarPct')) if prop(wp, 'nDeclareWarPct') not in (None, '0') else '')
                out['allegiance'].append({'id': st.eid(wp), 'text': txt})
    # this country's events with embargo, war or intervention
    for ev in s.all('ScriptedEventDef'):
        if country not in _who(ev).split(', '):
            continue
        d = describe(s, ev)
        acts = [a for e in d['effects'] for a in e['actions']]
        for l in d['links']:
            if l['kind'] == KIND_ES['PlayerDecisionDef']:
                dd = describe(s, st.get(l['id']))
                for c in dd['choices']:
                    acts += [a for e in c['effects'] for a in e['actions']]
        acts = [a.replace(PLAYER, country) for a in acts]
        kind = 'embargo' if any(' pone embargo' in a for a in acts) else 'guerra' if any('declara la guerra' in a for a in acts) else None
        if kind:
            cond = [r for c in d['conditions'] for r in c['rules'] if 'en guerra con' in r and not r.startswith(country)]
            out['events'].append({'id': d['id'], 'label': d['label'], 'kind': kind, 'actions': acts, 'when': d['when'], 'conditions': cond,
                                  'text': ('Si ' + ' y '.join(cond) + ': ' if cond else '') + '; '.join(acts) +
                                          (' (desde el %s)' % d['when']['date'] if d['when'].get('date') else ' (turno %s)' % d['when']['turn'] if d['when'].get('turn') else '')})
    return out


def _next_goal_num(pd):
    nums = [int(m.group(1)) for b in objs(pd) for m in [re.search(r'(\d+)$', prop(b, 'strName') or '')] if m]
    return max(nums or [0]) + 1


def _insert_after_last(st, pd, el, pred):
    kids = list(pd)
    idx = max([k for k, c in enumerate(kids) if c.tag == 'object' and pred(c)] or [-1])
    if idx < 0:
        idx = max([k for k, c in enumerate(kids) if c.tag == 'property'] or [-1])
    st.attach(el, pd, index=idx + 1)


def ai_goal_set(s, country, gtype, a, b, gid=None):
    """Adds (or changes) an AI goal with two countries (e.g. HGoalHelpCountryWinWar: if B attacks A, help A). A new goal
    with b a list writes it as TargetCountryNames (HGoalFormAlliance, as vanilla Tutorial/playerUSSR.xml does)."""
    st = s.s
    countries = s.countries()
    targets = b if isinstance(b, list) and not gid else None
    for c in [a] + (targets or [b]):
        if c not in countries:
            raise ValueError('no existe el país «%s»' % c)
    pd = _pd(s, country)
    if gid:
        g = st.get(gid)
        blk = _blocks(pd).get(prop(g, 'strTargetBlockName'))
        if blk is None:
            raise ValueError('la meta no tiene su bloque de países')
        for x in objs(blk):
            if prop(x, 'strName') == 'CountryAName':
                st.set_prop(x, 'strValue', a)
            if prop(x, 'strName') == 'CountryBName':
                st.set_prop(x, 'strValue', b)
        return st.eid(g), ['meta de %s cambiada: A = %s, B = %s' % (country, a, b)]
    n = _next_goal_num(pd)
    g = ET.fromstring('<object type="HistoricalGoalRef" name="objHistoricGoalRefs"><property name="strName" value="Title%d"/>'
                      '<property name="strDescription" value=""/><property name="strExplanation" value="%s"/><property name="bActive" value="true"/>'
                      '<property name="bAIOnly" value="true"/><property name="otGoalType" value="%s"/><property name="strTargetBlockName" value="GoalRefTarget%d"/>'
                      '<property name="strHistoricBlockName" value="GoalRefHistory%d"/><property name="nMaxDelay" value="0"/></object>'
                      % (n, _x(GOAL_EXPL.get(gtype, '')), _x(gtype), n, n))
    second = ('<object type="VariableStringParameter" name="objVarStrings"><property name="strName" value="TargetCountryNames"/>%s</object>'
              % ''.join('<property name="strValues" value="%s"/>' % _x(t) for t in targets) if targets else
              '<object type="StringParameter" name="objStrings"><property name="strName" value="CountryBName"/><property name="strValue" value="%s"/></object>' % _x(b))
    tb = ET.fromstring('<object type="HistoricalGoalTargetBlock" name="objParameterBlocks"><property name="strName" value="GoalRefTarget%d"/>'
                       '<object type="StringParameter" name="objStrings"><property name="strName" value="CountryAName"/><property name="strValue" value="%s"/></object>%s</object>'
                       % (n, _x(a), second))
    hb = ET.fromstring('<object type="HistoricalGoalComparisonBlock" name="objParameterBlocks"><property name="strName" value="GoalRefHistory%d"/></object>' % n)
    _insert_after_last(st, pd, g, lambda c: c.get('type') == 'HistoricalGoalRef')
    _insert_after_last(st, pd, tb, lambda c: c.get('name') == 'objParameterBlocks')
    _insert_after_last(st, pd, hb, lambda c: c.get('name') == 'objParameterBlocks')
    txt = GOAL_ES.get(gtype, gtype).format(me=country, A=a, B=b, TargetCountryNames=', '.join(targets or [b]))
    return st.eid(g), ['IA de %s: %s' % (country, txt)]


def ai_operation_set(s, country, data, oid=None):
    """AI war plan: attack some countries (or a list of regions) from a date, or when A and B are at war."""
    st = s.s
    countries = s.countries()
    targets = [x for x in data.get('targets') or [] if x]
    ta, tb = [x for x in data.get('trig_a') or [] if x], [x for x in data.get('trig_b') or [] if x]
    for c in targets + ta + tb:
        if c not in countries:
            raise ValueError('no existe el país «%s»' % c)
    if not targets and not data.get('region_list'):
        raise ValueError('elige a quién ataca (países o una lista de regiones)')
    for k in ('date', 'expires'):
        if data.get(k) and not re.fullmatch(r'\d\d/\d\d/\d{4}', data[k]):
            raise ValueError('fecha no válida (MM/DD/AAAA)')
    pd = _pd(s, country)
    if oid:
        op = st.get(oid)
    else:
        ai = next((x for x in objs(pd) if x.get('type') == 'MEAIData'), None)
        if ai is None:
            ai = ET.Element('object', {'type': 'MEAIData', 'name': 'objAIData'})
            _insert_after_last(st, pd, ai, lambda c: c.get('type') == 'HistoricalGoalRef')
        used = {prop(w, 'strName') for w in objs(ai)}
        name = 'Editor_' + _w('_'.join(targets) or data.get('region_list'))[:40]
        while name in used:
            name += '2'
        wp = ET.fromstring('<object type="WarPlan" name="objWarPlans"><property name="strName" value="%s"/><property name="nWeight" value="100"/>'
                           '<object type="WarPlanOperation" name="objOperations"><property name="strName" value="%s"/></object></object>' % (_x(name), _x(name)))
        st.attach(wp, ai)
        op = objs(wp)[0]
    _set_multi(st, op, 'strTargetCountries', targets)
    st.set_prop(op, 'strTargetRegionList', data.get('region_list') or '')
    _set_multi(st, op, 'strWarTriggerCountriesA', ta)
    _set_multi(st, op, 'strWarTriggerCountriesB', tb)
    for k, n in (('date', 'dateTrigger'), ('expires', 'dateExpires')):
        if data.get(k):
            st.set_prop(op, n, data[k])
        else:
            for p in [p for p in op if p.tag == 'property' and p.get('name') == n]:
                op.remove(p)
                st.touch(op, structural=True)
    if not prop(op, 'strTargetRegionList'):
        for p in [p for p in op if p.tag == 'property' and p.get('name') == 'strTargetRegionList']:
            op.remove(p)
    # usual file order: name, goals, list, requirements, triggers, dates
    order = ['strName', 'strTargetCountries', 'strTargetRegionList', 'strPrereqOperations', 'strWarTriggerCountriesA', 'strWarTriggerCountriesB',
             'dateTrigger', 'dateExpires', 'bSuppressesAggression']
    ps = [p for p in op if p.tag == 'property']
    for p in ps:
        op.remove(p)
    ps.sort(key=lambda p: order.index(p.get('name')) if p.get('name') in order else 99)
    for k, p in enumerate(ps):
        op.insert(k, p)
    st.touch(op, structural=True)
    return st.eid(op), ['IA de %s: %s' % (country, _op_text(country, op))]


def ai_rule_delete(s, i):
    st = s.s
    el = st.get(i)
    t = el.get('type')
    notes = []
    if t == 'HistoricalGoalRef':
        pd = st.parent[el]
        tb, hb = prop(el, 'strTargetBlockName'), prop(el, 'strHistoricBlockName')
        st.remove(el)
        others = {prop(g, 'strTargetBlockName') for g in objs(pd)} | {prop(g, 'strHistoricBlockName') for g in objs(pd)}
        for b in objs(pd):
            if b.get('name') == 'objParameterBlocks' and prop(b, 'strName') in (tb, hb) and prop(b, 'strName') not in others:
                st.remove(b)
        notes.append('meta quitada')
    elif t == 'WarPlanOperation':
        wp = st.parent[el]
        st.remove(el)
        if not any(o.get('type') == 'WarPlanOperation' for o in objs(wp)):
            st.remove(wp)
        notes.append('operación de guerra quitada')
    elif t in ('WarPlan', 'ForceAllegiancePlan'):
        st.remove(el)
        notes.append('plan quitado')
    elif t == 'TriggerCountry':
        st.remove(el)
        notes.append('reacción quitada')
    elif t in EVENT_TYPES:
        notes += remove_chain(s, i)
    else:
        raise ValueError('no se puede quitar un %s desde aquí' % t)
    return notes


# ---------------------------------------------------------------------------------------- reactions by country (country<País>.xml)
# MECountry's TriggerCountry: if country 'strName' is invaded (COUNTRY_TRIGGER_INVASION, optionally in the regions of
# strRegionList) or enters a war (COUNTRY_TRIGGER_WAR), this country declares war or an embargo on the aggressor according to its
# sensitivity (0–100: the higher, the more likely). It's what the game's scenarios and mods use to «intervene».
def triggers(s, country):
    c = s.countries().get(country)
    if c is None:
        raise ValueError('no existe el país «%s»' % country)
    return [{'id': s.s.eid(t), 'country': prop(t, 'strName'), 'type': 'invasion' if prop(t, 'eTriggerType') == 'COUNTRY_TRIGGER_INVASION' else 'war',
             'war': prop(t, 'nWarSensitivity') or '0', 'embargo': prop(t, 'nEmbargoSensitivity') or '0', 'region_list': prop(t, 'strRegionList') or '',
             'active': prop(t, 'bActive') != 'false'} for t in objs(c) if t.get('type') == 'TriggerCountry']


def triggers_all(s):
    """Every reaction of the scenario, for the «Reacciones (guerra / embargo)» tab: who reacts, to which country, how likely."""
    out = []
    for c, ce in sorted(s.countries().items()):
        for t in triggers(s, c):
            t['owner'] = c
            t['text'] = _trigger_text(c, t)
            out.append(t)
    return out


def triggers_bulk(s, ids, war=None, embargo=None, delete=False):
    """Changes many reactions at once. war / embargo: {'mode': 'set' | 'scale' (percent) | 'cap' | 'add', 'value': n};
    the result is kept in 0–100 (rounded to whole numbers). delete=True removes them."""
    st = s.s
    els = [st.get(int(i)) for i in ids]
    if any(e is None or e.get('type') != 'TriggerCountry' for e in els):
        raise ValueError('alguna reacción ya no existe: recarga la pestaña')
    if delete:
        for e in els:
            st.remove(e)
        return ['%d reacción(es) quitada(s)' % len(els)]

    def calc(old, how):
        v = float(how.get('value') or 0)
        m = how.get('mode')
        new = {'set': v, 'scale': old * v / 100.0, 'cap': min(old, v), 'add': old + v}.get(m)
        if new is None:
            raise ValueError('modo desconocido: %s' % m)
        return max(0, min(100, int(round(new))))
    changed = 0
    for e in els:
        for key, how in (('nWarSensitivity', war), ('nEmbargoSensitivity', embargo)):
            if how:
                old = int(prop(e, key) or 0)
                new = calc(old, how)
                if new != old:
                    st.set_prop(e, key, str(new))
                    changed += 1
    return ['%d reacción(es) revisada(s), %d valor(es) cambiado(s)' % (len(els), changed)]


def _trigger_text(me, t):
    who = '%s es invadido%s' % (t['country'], ' en las regiones de «%s»' % t['region_list'] if t['region_list'] else '') if t['type'] == 'invasion' \
        else '%s entra en guerra' % t['country']
    return 'Si %s, %s reacciona contra el agresor: guerra %s/100, embargo %s/100%s' % (who, me, t['war'], t['embargo'], '' if t['active'] else ' (desactivada)')


def trigger_set(s, country, data, tid=None):
    st = s.s
    countries = s.countries()
    c = countries.get(country)
    if c is None or data.get('country') not in countries:
        raise ValueError('elige un país que exista')
    if data.get('country') == country:
        raise ValueError('el país no puede reaccionar a sí mismo')
    vals = {}
    for k in ('war', 'embargo'):
        v = int(data.get(k) or 0)
        if not 0 <= v <= 100:
            raise ValueError('la sensibilidad va de 0 a 100')
        vals[k] = str(v)
    if tid:
        t = st.get(tid)
    else:
        t = ET.Element('object', {'type': 'TriggerCountry', 'name': 'objTriggerCountries'})
        _insert_after_last(st, c, t, lambda x: x.get('type') in ('TriggerCountry', 'Region', 'Army', 'AirForce', 'Fleet'))
    st.set_prop(t, 'strName', data['country'])
    st.set_prop(t, 'eTriggerType', 'COUNTRY_TRIGGER_INVASION' if data.get('type') == 'invasion' else 'COUNTRY_TRIGGER_WAR')
    st.set_prop(t, 'nWarSensitivity', vals['war'])
    st.set_prop(t, 'nEmbargoSensitivity', vals['embargo'])
    if 'region_list' not in data:
        pass                                     # any existing region list is kept
    elif data.get('region_list'):
        st.set_prop(t, 'strRegionList', data['region_list'])
    else:
        for p in [p for p in t if p.tag == 'property' and p.get('name') == 'strRegionList']:
            t.remove(p)
            st.touch(t, structural=True)
    x = triggers(s, country)
    return st.eid(t), ['%s: %s' % (country, _trigger_text(country, next(y for y in x if y['id'] == st.eid(t))))]


# ---------------------------------------------------------------------------------------- culturas (CultureTemplate)
def cultures(s):
    used = {}
    for r in s.regions(sea=False):
        k = prop(r, 'strCulture')
        used[k] = used.get(k, 0) + 1
    nat = {}
    for c in s.countries().values():
        for cs in objs(c):
            if cs.get('type') == 'CultureSet':
                for k in objs(cs):
                    nat.setdefault(prop(k, 'strCultureName'), []).append(prop(c, 'strName'))
    return [{'id': s.s.eid(t), 'name': prop(t, 'strCultureName'), 'display': _string(s, prop(t, 'sidDisplayName') or '') or '',
             'regions': used.get(prop(t, 'strCultureName'), 0), 'nations': sorted(nat.get(prop(t, 'strCultureName'), [])),
             'file': os.path.basename(s.s.doc_of[t]), 'shared': s.s.doc_of[t] in getattr(s, 'external', [])} for t in s.all('CultureTemplate')]


def country_cultures_set(s, country, names):
    """The nation's culture set (CultureSet objCultureSet > Culture objCultures strCultureName), as in the official
    editor's nation dialog. names: the cultures it keeps, at least one, all existing CultureTemplates."""
    st = s.s
    c = s.countries().get(country)
    if c is None:
        raise ValueError('no existe la nación %s' % country)
    names = list(dict.fromkeys(n.strip() for n in names if n and n.strip()))
    known = {prop(t, 'strCultureName') for t in s.all('CultureTemplate')}
    if not names:
        raise ValueError('una nación necesita al menos una cultura')
    bad = [n for n in names if n not in known]
    if bad:
        raise ValueError('no existe la cultura: %s' % ', '.join(bad))
    cs = next((x for x in objs(c) if x.get('type') == 'CultureSet'), None)
    if cs is None:
        cs = ET.fromstring('<object type="CultureSet" name="objCultureSet"/>')
        st.attach(cs, c)
    old = [prop(k, 'strCultureName') for k in objs(cs)]
    for k in list(objs(cs)):
        if prop(k, 'strCultureName') not in names:
            st.remove(k)
    for n in names:
        if n not in old:
            st.attach(ET.fromstring('<object type="Culture" name="objCultures"><property name="strCultureName" value="%s"/></object>' % _x(n)), cs)
    return ['%s: culturas %s' % (country, ', '.join(names))]


STOCK_RESOURCES = {'Coal': 'Coal', 'Oil': 'Oil', 'Metals': 'Metals', 'Food': 'Food', 'Armaments': 'Arms', 'Consumer': 'Goods'}   # name -> SID suffix


def country_stockpile(s, country):
    """Starting stockpile of a nation (Resource objResources: strName, nAmount), as the official editor's «Stockpiles»."""
    c = s.countries().get(country)
    if c is None:
        raise ValueError('no existe la nación %s' % country)
    have = {prop(r, 'strName'): int(prop(r, 'nAmount') or 0) for r in objs(c) if r.get('type') == 'Resource'}
    return [{'resource': n, 'amount': have.get(n)} for n in list(STOCK_RESOURCES) + [n for n in have if n not in STOCK_RESOURCES]]


def country_stockpile_set(s, country, amounts):
    """amounts: {resource: amount or None}. None/'' removes it; a number sets or adds it (amount ≥ 0)."""
    st = s.s
    c = s.countries().get(country)
    if c is None:
        raise ValueError('no existe la nación %s' % country)
    rs = {prop(r, 'strName'): r for r in objs(c) if r.get('type') == 'Resource'}
    notes = []
    for name, v in amounts.items():
        if v in (None, ''):
            if name in rs:
                st.remove(rs[name])
                notes.append('%s: sin %s' % (country, name))
            continue
        v = int(v)
        if v < 0:
            raise ValueError('cantidad negativa: %s' % name)
        if name in rs:
            if str(v) != prop(rs[name], 'nAmount'):
                st.set_prop(rs[name], 'nAmount', str(v))
                notes.append('%s: %s %d' % (country, name, v))
        else:
            sid = 'SID.Game.Resource.Name.' + STOCK_RESOURCES.get(name, re.sub(r'[^A-Za-z0-9]', '', name))
            st.attach(ET.fromstring('<object type="Resource" name="objResources"><property name="strName" value="%s"/>'
                                    '<property name="sidDisplayName" value="%s"/><property name="nAmount" value="%d"/></object>' % (_x(name), sid, v)), c)
            notes.append('%s: %s %d' % (country, name, v))
    return notes or ['%s: sin cambios' % country]


def culture_create(s, name, display=None):
    st = s.s
    name = (name or '').strip()
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9 '\-]*", name):
        raise ValueError('nombre interno: letras, números, espacios o guiones (p. ej. Patagonian)')
    sets = s.all('CultureTemplateSet')
    if not sets:
        raise ValueError('el escenario no tiene CultureTemplateSet (sharedDataCultureTemplates.xml)')
    if any(prop(t, 'strCultureName') == name for t in s.all('CultureTemplate')):
        raise ValueError('ya existe la cultura %s' % name)
    sid = 'SID.Game.CultureTemplate.Name.' + re.sub(r'[^A-Za-z0-9]', '', name)
    t = ET.fromstring('<object type="CultureTemplate" name="objCultureTemplates"><property name="strCultureName" value="%s"/>'
                      '<property name="sidDisplayName" value="%s"/></object>' % (_x(name), sid))
    st.attach(t, sets[0])
    notes = ['cultura %s creada en %s' % (name, os.path.basename(st.doc_of[t]))]
    notes += sc.set_region_string(s, sid, display or name)
    s._opts = None
    return st.eid(t), notes


def culture_delete(s, cid, to=None):
    st = s.s
    t = st.get(cid)
    name = prop(t, 'strCultureName')
    regs = [r for r in s.regions(sea=False) if prop(r, 'strCulture') == name]
    names = {prop(x, 'strCultureName') for x in s.all('CultureTemplate')}
    if regs and (not to or to not in names or to == name):
        raise ValueError('%d regiones tienen la cultura %s: elige a cuál pasan' % (len(regs), name))
    for r in regs:
        st.set_prop(r, 'strCulture', to)
    n = 0
    for c in s.countries().values():           # also in each nation's culture set
        for cs in objs(c):
            if cs.get('type') == 'CultureSet':
                for k in objs(cs):
                    if prop(k, 'strCultureName') == name:
                        if to and not any(prop(x, 'strCultureName') == to for x in objs(cs)):
                            st.set_prop(k, 'strCultureName', to)
                        else:
                            st.remove(k)
                        n += 1
    st.remove(t)
    s._opts = None
    return ['cultura %s quitada' % name] + (['%d regiones pasan a %s' % (len(regs), to)] if regs else []) + (['%d naciones la tenían' % n] if n else [])


# ---------------------------------------------------------------------------------------- tipos de terreno
SEASONS = ('Spring', 'Summer', 'Fall', 'Winter')
TERRAIN_FIELDS = ('nFoodProductionPenaltyPct', 'nMoveSpeedPenaltyPct', 'nCombatDefenderResistBonus')
BUILTIN_TERRAINS = ('Plains', 'Water')


def terrains(s):
    used = {}
    for r in s.regions():
        t = prop(r, 'strTerrain')
        used[t] = used.get(t, 0) + 1
    out = []
    for t in s.all('TerrainType'):
        name = prop(t, 'strTerrain')
        base = next((x for x in objs(t) if x.get('type') == 'TerrainBaseData'), None)
        seas = {prop(x, 'strSeason'): {f: prop(x, f) or '0' for f in TERRAIN_FIELDS} for x in objs(t) if x.get('type') == 'TerrainSeasonData'}
        out.append({'id': s.s.eid(t), 'name': name, 'display': _string(s, prop(t, 'sidDisplayName') or '') or '',
                    'upgrade_penalty': prop(t, 'nRegionUpgradePenalty') or '0',
                    'base': {f: prop(base, f) or '0' for f in TERRAIN_FIELDS} if base is not None else {},
                    'seasons': seas, 'regions': used.get(name, 0), 'file': os.path.basename(s.s.doc_of[t]),
                    'shared': s.s.doc_of[t] in getattr(s, 'external', [])})
    return out


def terrain_save(s, data, tid=None):
    """Creates a terrain type (copy of 'base') or changes one: penalties per season, visible name."""
    st = s.s
    name = re.sub(r'\s', '', data.get('terrain') or '')
    if not tid and not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*', name):
        raise ValueError('nombre interno: letras y números sin espacios (p. ej. Swamp)')
    types = {prop(t, 'strTerrain'): t for t in s.all('TerrainType')}
    notes = []
    if tid:
        t = st.get(tid)
        name = prop(t, 'strTerrain')
    else:
        if name in types:
            raise ValueError('ya existe el terreno %s' % name)
        src = types.get(data.get('copy_from') or 'Plains') or next(iter(types.values()), None)
        if src is None:
            raise ValueError('el escenario no tiene tipos de terreno que copiar')
        t = copy.deepcopy(src)
        par = st.parent[src]
        last = max(i for i, c in enumerate(par) if c.tag == 'object' and c.get('type') == 'TerrainType')
        st.attach(t, par, index=last + 1)
        st.set_prop(t, 'strTerrain', name)
        st.set_prop(t, 'sidDisplayName', 'SID.Game.TerrainType.Name.' + name)
        notes.append('terreno %s creado (copia de %s) en %s' % (name, prop(src, 'strTerrain'), os.path.basename(st.doc_of[t])))
    if data.get('upgrade_penalty') not in (None, ''):
        st.set_prop(t, 'nRegionUpgradePenalty', str(int(data['upgrade_penalty'])))
    base = next((x for x in objs(t) if x.get('type') == 'TerrainBaseData'), None)
    for f, v in (data.get('base') or {}).items():
        if base is not None and f in TERRAIN_FIELDS and str(v).strip() != '':
            st.set_prop(base, f, str(int(v)))
    for season, vals in (data.get('seasons') or {}).items():
        sd = next((x for x in objs(t) if x.get('type') == 'TerrainSeasonData' and prop(x, 'strSeason') == season), None)
        if sd is None and season in SEASONS:
            sd = ET.Element('object', {'type': 'TerrainSeasonData', 'name': 'objTerrainSeasonDatas'})
            ET.SubElement(sd, 'property', {'name': 'strSeason', 'value': season})
            st.attach(sd, t)
        for f, v in vals.items():
            if sd is not None and f in TERRAIN_FIELDS and str(v).strip() != '':
                st.set_prop(sd, f, str(int(v)))
    if data.get('display'):
        notes += sc.set_region_string(s, prop(t, 'sidDisplayName'), data['display'])
    s._opts = None
    return st.eid(t), notes or ['terreno %s cambiado' % name]


def terrain_delete(s, tid, to=None):
    st = s.s
    t = st.get(tid)
    name = prop(t, 'strTerrain')
    if name in BUILTIN_TERRAINS:
        raise ValueError('%s lo usa el juego por defecto: no se puede quitar' % name)
    regs = [r for r in s.regions() if prop(r, 'strTerrain') == name]
    names = {prop(x, 'strTerrain') for x in s.all('TerrainType')}
    if regs and (not to or to not in names or to == name):
        raise ValueError('%d regiones usan %s: elige a qué terreno pasan' % (len(regs), name))
    for r in regs:
        st.set_prop(r, 'strTerrain', to)
    st.remove(t)
    s._opts = None
    return ['terreno %s quitado' % name] + (['%d regiones pasan a %s' % (len(regs), to)] if regs else [])


# colour of each terrain in the «Terreno» map mode: MapOverlayColorMapping of DisplayLibraries/MapViews/UnifiedMapViews.xml.
# It's a game-wide file (not the scenario's). In Gold that map mode is active; in MH1 it is commented out.
def _mapviews_path():
    return os.path.abspath(os.path.join(sc.GAME, 'Modern Europe', 'system', 'DisplayLibraries', 'MapViews', 'UnifiedMapViews.xml'))


def _terrain_colormap(st):
    path = _mapviews_path()
    if not os.path.exists(path):
        return path, None
    root = st.open(path).getroot()
    for v in root.iter('object'):
        if v.get('type') == 'MapView' and prop(v, 'strName') == 'Terrain':
            cm = next((o for o in v.iter('object') if o.get('type') == 'MapOverlayColorMap'), None)
            return path, cm
    return path, None


def terrain_colors(s):
    path, cm = _terrain_colormap(s.s)
    if cm is None:
        return {'active': False, 'file': path, 'colors': {},
                'note': 'Este juego no tiene el modo de mapa «Terreno» (en MH1 está comentado en UnifiedMapViews.xml): el color no se usa.'}
    return {'active': True, 'file': path, 'colors': {prop(m, 'strValue'): prop(m, 'colColor') for m in objs(cm) if m.get('type') == 'MapOverlayColorMapping'},
            'note': 'Color del modo de mapa «Terreno»: está en %s y vale para todo el juego, no solo para este escenario.' % os.path.relpath(path, sc.GAME)}


def terrain_color_set(s, terrain, color):
    """Changes (or adds) a terrain's colour in UnifiedMapViews.xml and saves it in the game (explicit button)."""
    st = s.s
    if not re.fullmatch(r'#[0-9A-Fa-f]{8}', color or ''):
        raise ValueError('color no válido: #RRGGBBAA')
    path, cm = _terrain_colormap(st)
    if cm is None:
        raise ValueError('este juego no tiene el modo de mapa «Terreno»: el color no se usa')
    m = next((m for m in objs(cm) if m.get('type') == 'MapOverlayColorMapping' and prop(m, 'strValue') == terrain), None)
    if m is None:
        m = ET.fromstring('<object type="MapOverlayColorMapping" name="objMappings"><property name="strValue" value="%s"/>'
                          '<property name="strDisplayName" value="%s"/><property name="colColor" value="%s"/><property name="fTransparency" value="0.45"/></object>'
                          % (_x(terrain), _x(terrain), color.upper()))
        st.attach(m, cm)
    else:
        st.set_prop(m, 'colColor', color.upper())
    r = st.save([path])
    return ['color de %s = %s guardado en %s (todo el juego)' % (terrain, color.upper(), ', '.join(r['written']) or 'sin cambios')]


# ---------------------------------------------------------------------------------------- units on the map
# Army / AirForce / Fleet: strRegion (region where they start), optional vecPosition ([lon, lat, 0]; without it the game places them
# in their region) and nDirection (VisibleGO: degrees, 0 = north, 90 = east; default 225). A fleet in port has strRegion =
# the land region and strCity = its owner's port city (strPortForRegion).
UNIT_TYPES = ('Army', 'AirForce', 'Fleet')


def _port_cities(s, owner):
    out = []
    for r in s.regions(sea=False):
        for c in objs(r):
            if c.get('type') == 'City' and prop(c, 'strPortForRegion') and prop(c, 'strOwner') == owner:
                xy = sc.parse_vec(prop(c, 'vecPosition'))
                out.append({'city': prop(c, 'strName'), 'region': prop(r, 'strName'), 'sea': prop(c, 'strPortForRegion'), 'x': xy[0] if xy else None, 'y': xy[1] if xy else None})
    return sorted(out, key=lambda x: x['city'] or '')


def fleet_ports(s, i):
    el = s.s.get(i)
    return _port_cities(s, prop(el, 'strOwner'))


def move_unit(s, i, x=None, y=None, port=None):
    """Moves an army, air force or fleet to a point (changes its region if it falls in another) or puts a fleet in a port."""
    import scenario_layers as sl
    st = s.s
    el = st.get(i)
    t = el.get('type')
    if t not in UNIT_TYPES:
        raise ValueError('solo se pueden mover ejércitos, fuerzas aéreas y flotas')
    owner, old = prop(el, 'strOwner'), prop(el, 'strRegion')
    name = prop(el, 'strName') or t
    if port:
        if t != 'Fleet':
            raise ValueError('solo las flotas entran en un puerto')
        pc = next((p for p in _port_cities(s, owner) if p['city'] == port), None)
        if pc is None:
            raise ValueError('%s no es una ciudad con puerto de %s' % (port, owner))
        st.set_prop(el, 'strRegion', pc['region'])
        st.set_prop(el, 'strCity', pc['city'])
        if pc['x'] is not None:
            st.set_prop(el, 'vecPosition', sl._vec(pc['x'], pc['y']))
        return ['%s pasa al puerto de %s (%s, mar %s)' % (name, pc['city'], pc['region'], pc['sea'])]
    x, y = float(x), float(y)
    land = None
    try:
        land = sl._land_region_at(s, x, y)[1]
    except ValueError:
        pass
    sea = None
    if land is None:
        try:
            sea = sl.pack_map(sl.scenario_pack(s)).region_at(x, y, sea=True)
        except Exception:
            sea = None
        if sea not in {prop(r, 'strName') for r in s.regions(sea=True)}:
            sea = None
    notes = []
    if t == 'Fleet':
        if land:                     # on land: only in a port of its owner in that region (the nearest to the point)
            ports = [p for p in _port_cities(s, owner) if p['region'] == land]
            if not ports:
                raise ValueError('%s no tiene puerto en %s: una flota en tierra debe estar en una ciudad con puerto de su dueño' % (owner, land))
            pc = min(ports, key=lambda p: ((p['x'] or 0) - x) ** 2 + ((p['y'] or 0) - y) ** 2)
            return move_unit(s, i, port=pc['city'])
        if not sea:
            raise ValueError('el punto no está en ninguna región de mar del escenario')
        st.set_prop(el, 'strRegion', sea)
        for p in [p for p in el if p.tag == 'property' and p.get('name') == 'strCity']:
            el.remove(p)
            st.touch(el, structural=True)
            notes.append('sale del puerto')
        region = sea
    else:
        if not land:
            raise ValueError('%s: %s debe estar en una región de tierra' % (name, 'un ejército' if t == 'Army' else 'una fuerza aérea'))
        region = land
        st.set_prop(el, 'strRegion', land)
    st.set_prop(el, 'vecPosition', sl._vec(x, y))
    notes.insert(0, '%s → %.4f, %.4f%s' % (name, x, y, ' (región %s → %s)' % (old, region) if region != old else ''))
    return notes


def set_direction(s, i, deg):
    """Orientation (nDirection, degrees: 0 north, 90 east, 180 south, 270 west) of a city or unit."""
    st = s.s
    el = st.get(i)
    if el.get('type') not in UNIT_TYPES + ('City',):
        raise ValueError('solo ciudades y unidades tienen orientación')
    d = int(round(float(deg))) % 360
    st.set_prop(el, 'nDirection', str(d))
    return ['%s: orientación %d°' % (prop(el, 'strName') or el.get('type'), d)]


# ---------------------------------------------------------------------------------------- air range
def air_ranges(s):
    """Air forces with units that bomb (bombers or with % impact on structures/land) and their range (miles)."""
    tpl = {}
    for u in s.all('UnitTemplate'):
        if prop(u, 'eType') == 'UNIT_TYPE_AIR_FORCE':
            tpl[prop(u, 'strName')] = {'range': int(prop(u, 'nRange') or 0), 'cat': prop(u, 'eUnitCategory') or '',
                                       'bomb': prop(u, 'eUnitCategory') == 'UNIT_CATEGORY_BOMBER' or int(prop(u, 'nStructureHitPercent') or 0) > 0}
    out = []
    for af in s.all('AirForce'):
        best, kinds = 0, []
        for us in objs(af):
            t = tpl.get(prop(us, 'strName'))
            if t and t['bomb']:
                best = max(best, t['range'])
                kinds.append(prop(us, 'strName'))
        if best:
            out.append({'id': s.s.eid(af), 'range': best, 'units': kinds})
    return out


# ---------------------------------------------------------------------------------------- event regions and the regionpack
REGION_PROPS = ('strRegion', 'strRegionName', 'strCapitalRegion', 'strRegions')


def _region_history(s):
    """From the scenario's regionpack changelog: ({removed region: the one that absorbed it}, {region: [regions that came out of it]})."""
    import json
    import editor_core
    absorbed, children = {}, {}
    p = os.path.join(editor_core.MAPS, sc.pack_of(s) or '', 'changelog.json')
    try:
        log = json.load(open(p, encoding='utf-8'))
    except (OSError, ValueError):
        return absorbed, children
    for e in log if isinstance(log, list) else log.get('entries', []):
        for x in e.get('deleted_regions') or e.get('regiones_eliminadas') or []:
            n = x.get('name') or x.get('nombre')
            if n:
                absorbed[n] = x.get('absorbed_by') or x.get('absorbida_por')
        for x in e.get('new_regions') or e.get('regiones_nuevas') or []:
            n, m = x.get('name') or x.get('nombre'), x.get('mother') or x.get('madre')
            if n and m:
                children.setdefault(m, []).append(n)
    return absorbed, children


def _event_region_refs(s):
    """[(event, object, property, region)] of the regions named by the events."""
    out = []
    for ev in s.all_types(EVENT_TYPES):
        for o in ev.iter('object'):
            for p in o.findall('property'):
                n, v = p.get('name'), p.get('value')
                if v and (n in REGION_PROPS or (n == 'strName' and o.get('type') == 'AccessorGetRegion')):
                    out.append((ev, o, n, v))
    return out


def event_region_issues(s):
    """Events naming a region the regionpack removed (error) or split (warning), with options to adapt them."""
    from scenario_i18n import L

    have = {prop(r, 'strName') for r in s.regions()}
    absorbed, children = _region_history(s)
    out, seen = [], set()
    for ev, o, n, r in _event_region_refs(s):
        key = (id(ev), r)               # one issue per event and region: the fix applies to the whole event
        if key in seen:
            continue
        seen.add(key)
        label = prop(ev, 'strTypeLabel') or ev.get('type')
        base = {'kind': 'evreg', 'obj': s.s.eid(o), 'prop': n, 'region': r}
        ch = []
        if r not in have:
            a = absorbed.get(r)
            if a and a in have:
                ch.append(dict(base, action='replace', new=a, label=L('Cambiar por %s (la absorbió)' % a)))
            ch += [dict(base, action='replace', new=k, label=L('Cambiar por %s (salió de ella)' % k)) for k in children.get(r, []) if k in have]
            ch.append(dict(base, action='other', label=L('Cambiar por otra región…')))
            ch.append(dict(base, action='remove', label=L('Quitar esa condición o acción')))
            out.append({'level': 'error', 'id': s.s.eid(ev), 'msg': 'Evento %s: nombra la región %s, que ya no existe' % (label, r),
                        'fix': {'kind': 'evreg', 'choices': ch}})
        elif [k for k in children.get(r, []) if k in have]:
            kids = [k for k in children[r] if k in have]
            ch = [dict(base, action='replace', new=k, label='Cambiar por %s' % k) for k in kids]
            ch.append(dict(base, action='other', label='Cambiar por otra región…'))
            out.append({'level': 'aviso', 'id': s.s.eid(ev), 'msg': 'Evento %s: nombra la región %s, que se dividió (ahora también %s); si no cambias nada, sigue usando %s'
                        % (label, r, ', '.join(kids), r), 'fix': {'kind': 'evreg', 'choices': ch}})
    return out


def fix_event_region(s, obj, name, region, action, new=None):
    """Adapts the region 'region' of property 'name' of object 'obj' of an event: 'replace' with 'new' (also in the
    event's scratch.objRegion<Región> variables) or 'remove' (the condition or action using it is removed)."""
    st = s.s
    o = st.get(obj)
    if o is None:
        raise ValueError('ese objeto del evento ya no existe')
    if action == 'replace':
        have = {prop(r, 'strName') for r in s.regions()}
        if new not in have:
            raise ValueError('no existe la región %s' % new)
        ev = o
        while ev in st.parent and ev.get('type') not in EVENT_TYPES:
            ev = st.parent[ev]
        old_v, new_v = 'objRegion' + _w(region), 'objRegion' + _w(new)
        for p in ev.iter('property'):
            for att in ('value', 'inheritFrom'):
                v = p.get(att)
                if v and (v == region and (p.get('name') in REGION_PROPS or (p.get('name') == 'strName' and st.parent.get(p) is not None
                                                                                and st.parent[p].get('type') == 'AccessorGetRegion'))):
                    p.set(att, new)
                elif v and old_v in v:
                    p.set(att, re.sub(r'\b%s\b' % re.escape(old_v), new_v, v))
        st.touch(ev)
        return ['%s: %s → %s' % (prop(ev, 'strTypeLabel') or ev.get('type'), region, new)]
    if action == 'remove':                  # every condition or action of the event that uses the region
        ev = o
        while ev in st.parent and ev.get('type') not in EVENT_TYPES:
            ev = st.parent[ev]
        gone = []
        for e2, o2, n2, r2 in _event_region_refs(s):
            if e2 is not ev or r2 != region:
                continue
            el = o2
            while el in st.parent and not (el.get('type') == 'AccessorRuleSet' or el.get('name') in ('objActions', 'objAction')):
                el = st.parent[el]
            if el in st.parent and el.get('type') not in EVENT_TYPES and el not in gone:
                gone.append(el)
        if not gone:
            raise ValueError('no se encuentra la condición o acción que usa %s' % region)
        for el in gone:
            if el in st.parent:
                st.remove(el)
        return ['%s: quitadas %d condiciones o acciones que usaban %s' % (prop(ev, 'strTypeLabel') or ev.get('type'), len(gone), region)]
    raise ValueError('acción desconocida: %s' % action)


def event_surrender_issues(s):
    """Events that only fire if a country existing at start surrenders completely (condition «X.bSurrendered»).
    In scenarios where other events split its territory (liberations) that country almost never surrenders and the event never
    fires: this is what a modder fixed in TMWR 1022 (Novorossiya Unification required Ukraine to be surrendered)."""
    landed = {prop(r, 'strOwner') for r in s.regions(sea=False)}
    out = []
    # the country an event creates may rightly have to be «gone» first: only third countries are flagged
    made = {}
    for ev in s.all_types(EVENT_TYPES):
        made[prop(ev, 'strTypeLabel')] = {prop(x, 'strToCountry') for x in ev.iter('object') if x.get('type') == 'ActGrantIndependence'}
    for ev in s.all_types(EVENT_TYPES):
        lab = prop(ev, 'strTypeLabel') or ''
        mine = made.get(lab, set()) | made.get(lab + '_Decision', set()) | made.get(re.sub(r'_Decision(_PlayEvent)?$', '', lab), set())
        for rs in ev.iter('object'):
            if rs.get('type') != 'AccessorRuleSet':
                continue
            for r in rs.iter('object'):
                e = prop(r, 'expRession') or '' if r.get('type') == 'RuleDefExpression' else ''
                m = re.fullmatch(r'\s*\{Object:Single:Country\}scratch\.objCountry(\w+)\.bSurrendered\s*', e)
                if not m:
                    continue
                c = next((a for a in rs.iter('object') if a.get('type') == 'AccessorGetCountry'
                          and (prop(a, 'pathOutput') or '').endswith('objCountry' + m.group(1))), None)
                name = prop(c, 'strCountry') if c is not None else m.group(1)
                if name in landed and name not in mine:
                    out.append({'level': 'aviso', 'id': s.s.eid(ev),
                                'msg': 'Evento %s: solo salta si %s se rinde por completo («%s»); si otros eventos reparten su territorio, puede no saltar nunca'
                                       % (prop(ev, 'strTypeLabel') or ev.get('type'), name, prop(rs, 'strDebugLabel') or ''),
                                'fix': {'kind': 'evcond', 'choices': [{'obj': s.s.eid(rs), 'label': 'Quitar esa condición'}]}})
    return out


def remove_condition(s, obj):
    from scenario_i18n import L

    st = s.s
    el = st.get(obj)
    if el is None or el.get('type') != 'AccessorRuleSet':
        raise ValueError('esa condición ya no existe')
    lab = prop(el, 'strDebugLabel') or 'condición'
    st.remove(el)
    return [L('quitada la condición «%s»' % lab)]
