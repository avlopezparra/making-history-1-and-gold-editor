"""Scenario editor (equivalent to ed.exe) and generic store of game XML documents.

Store     open XML documents (any game file), with an id per <object>,
          property editing, duplicate/remove objects, save with backup.
Scenario  a scenario: its XMLs, the ed.exe tabs, field options, validation and the
          format rules (e.g. a region always lives in its owner's file).
"""
import copy
import os
import re
import shutil
import sys
import time
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict

GAME = r"C:\Program Files (x86)\Steam\steamapps\common\Making History The Calm and The Storm"
SCEN_ROOT = os.path.join(GAME, 'Modern Europe', 'system', 'scenarios')
HERE = os.path.dirname(os.path.abspath(__file__))
# file backups (originals and version before each save): disabled unless MH_RESPALDOS=1.
# What can be undone stays in the regionpack changelog and in the editor session's undo/redo.
BACKUPS = os.environ.get('MH_RESPALDOS') == '1'
BACKUP_ROOT = os.path.join(os.environ.get('MH_ROOT') or os.path.join(HERE, '..'), 'backup')


# nTurnDuration below 1 or empty: console.exe dies with STATUS_INTEGER_DIVIDE_BY_ZERO while creating the match
M_TURN = ('Duración del turno no válida: tiene que ser un número entero de semanas, 1 o más (con 0, un número negativo '
          'o vacío el juego se cuelga al crear la partida)')
_ENUMS = {}


def enum_options():
    """{property: values} of the game's Enum-type properties (propertyDef subType → defEnum of namespace.xml)."""
    if GAME in _ENUMS:
        return _ENUMS[GAME]
    dirs = [os.path.join(GAME, 'system', 'game'), os.path.join(GAME, 'Modern Europe', 'system', 'game')]
    enums, subtype = {}, {}
    for d in dirs:
        if not os.path.isdir(d):
            continue
        for f in sorted(os.listdir(d)):
            if not f.endswith('.xml'):
                continue
            try:
                root = ET.parse(os.path.join(d, f)).getroot()
            except ET.ParseError:
                continue
            for e in root.iter('defEnum'):
                enums[e.get('name')] = [v.get('name') for v in e.iter('value') if v.get('name')]
            for p in root.iter('propertyDef'):
                if p.get('type') == 'Enum' and p.get('subType'):
                    subtype.setdefault(p.get('name'), p.get('subType'))
    _ENUMS[GAME] = {n: enums[t] for n, t in subtype.items() if t in enums}
    _ENUMS[GAME, 'defs'] = enums
    return _ENUMS[GAME]


def enum_values(enum):
    """Values of one of the game's defEnum (e.g. 'UnitType'); empty if the game folder lacks it."""
    enum_options()
    return set(_ENUMS.get((GAME, 'defs'), {}).get(enum, []))


def _ev():
    import scenario_events          # events in words (imports this module: loaded on use)
    return scenario_events


def _i18n():
    import scenario_i18n            # server texts in the editor's language
    return scenario_i18n


def _rel_game(path):
    """Path relative to the game folder; absolute when the scenario is on another drive (relpath raises ValueError)."""
    try:
        return os.path.relpath(path, GAME)
    except ValueError:
        return path


def parse(path):
    import xml_tolerant          # tolerates what the game tolerates (ANSI bytes, stray «&»…) and, otherwise, says which file and line
    return xml_tolerant.parse(path, comments=True)


def objs(el):
    return [c for c in el if c.tag == 'object']


def prop(el, name, default=None):
    for p in el:
        if p.tag == 'property' and p.get('name') == name:
            return p.get('value', default)
    return default


# ---------------------------------------------------------------------------------------- etiquetas
LABELS = {
    'strName': 'Nombre', 'strOwner': 'Propietario', 'strController': 'Controlador', 'strTerrain': 'Terreno',
    'strCulture': 'Cultura', 'nPopulation': 'Población', 'nTransInfrastructure': 'Infraestructura (transporte)',
    'nFortification': 'Fortificación', 'nAgriculture': 'Agricultura', 'bColony': 'Es colonia',
    'strGovType': 'Gobierno', 'strCapital': 'Capital', 'strOriginalCapital': 'Capital original',
    'eCountryType': 'Tipo de nación', 'bSurrendered': 'Rendida', 'bNonPlayable': 'No jugable',
    'nTransportCredits': 'Reserva de transporte', 'n64GovernmentWealth': 'Tesoro', 'strHomelands': 'Patria',
    'strFlagName': 'Bandera', 'vecPosition': 'Posición [lon, lat, z]', 'nDirection': 'Orientación',
    'strPortForRegion': 'Puerto (mar)', 'strInitialWorkOrder': 'Orden de trabajo inicial',
    'nInitialPercentComplete': '% completado', 'eCityState': 'Estado', 'nIPUs': 'IPUs', 'nTechLevel': 'Nivel tecnológico',
    'strResource': 'Recurso', 'nBaseOutputRate': 'Producción base', 'strRegion': 'Ubicación', 'nNumber': 'Unidades',
    'strDisplayName': 'Nombre visible', 'strINITCountryName': 'País', 'bPrincipal': 'Principal', 'bOwner': 'Dueño',
    'strINITAttackerCountryName': 'Atacante', 'strINITDefenderCountryName': 'Defensor',
    'strINITOffenseAllianceName': 'Alianza atacante', 'strINITDefenseAllianceName': 'Alianza defensora',
    'strFromCountry': 'De', 'strToCountry': 'A', 'eTreatyState': 'Estado del tratado', 'bLand': 'Tierra', 'bAir': 'Aire',
    'bSea': 'Mar', 'bToTerm': 'Sentido', 'nAmount': 'Cantidad', 'colCountryColor': 'Color', 'bAIDisabled': 'IA desactivada',
    'eInternationalPosition': 'Posición internacional', 'nInternationalInvolvement': 'Implicación internacional',
    'nAggressiveNature': 'Agresividad', 'nMilitaryPosture': 'Postura militar', 'nMilitaryDoctrine': 'Doctrina militar',
    'nDomesticPolicy': 'Política interior', 'nSciencePolicy': 'Política científica', 'nPoliticalStability': 'Estabilidad política',
    'strDipRelProcListName': 'Perfil diplomático', 'strAITreatyEvalListName': 'Perfil de tratados',
    'strProjectName': 'Proyecto', 'eResearchState': 'Estado', 'strCultureName': 'Cultura',
    'strTargetCountry': 'País', 'nValue': 'Valor', 'nDefault': 'Valor por defecto',
    'nSpeed': 'Velocidad', 'nHitPoints': 'Puntos de vida', 'nAttackPower': 'Ataque', 'nLandHitPercent': '% impacto tierra',
    'nSeaHitPercent': '% impacto mar', 'nAirHitPercent': '% impacto aire', 'nStructureHitPercent': '% impacto estructuras',
    'nMaintenanceCost': 'Coste de mantenimiento', 'nRequiredMPUs': 'MPUs necesarios', 'eType': 'Tipo', 'eUnitCategory': 'Categoría',
    'strIconName': 'Icono', 'nBuildCost': 'Coste de construcción', 'nIPUsRequired': 'IPUs necesarios', 'bPortOnly': 'Solo puerto',
    'bAvailableByDefault': 'Disponible por defecto', 'strDisplayCategory': 'Categoría visible', 'nCost': 'Coste',
    'nResearchPoints': 'Puntos de investigación', 'nNeededIPUs': 'IPUs necesarios', 'strBranchName': 'Rama',
    'strProgramName': 'Programa', 'bCompletedByDefault': 'Completado por defecto',
    'dateStart': 'Fecha de inicio', 'dateEnd': 'Fecha de fin', 'nScenarioDuration': 'Duración (turnos)',
    'nTurnDuration': 'Duración del turno (semanas)','nStartYear': 'Año de inicio', 'strDescription': 'Descripción', 'strVersion': 'Versión',
    'nStartMonth': 'Mes de inicio', 'nStartDay': 'Día de inicio', 'nEndYear': 'Año de fin', 'nEndMonth': 'Mes de fin', 'nEndDay': 'Día de fin',
    'strHistoricalComparison': 'Comparación histórica (texto al final)', 'nScenarioNumber': 'Orden en la lista de escenarios',
    'eScenarioType': 'Tipo de escenario', 'fileScenario': 'Archivo del escenario', 'fileGame': 'Archivo de partida',
    'strContentPackName': 'Paquete de contenido', 'bColonialPower': 'Potencia colonial', 'bIsScored': 'Puntúa',
    'bCanPlay': 'Se puede jugar', 'strGovType': 'Gobierno (ideología)', 'strCulture': 'Cultura (etnia)', 'strTerrain': 'Terreno',
}
COUNTRY_TYPE = {'COUNTRYTYPE_PLAYABLE': 'Playable', 'COUNTRYTYPE_FEATURED': 'Major', 'COUNTRYTYPE_NON_FEATURED': 'Minor'}
# values the game accepts (system/game/namespace.xml); another value makes the game not be created («Error creating game»)
COUNTRY_TYPE_FIX = {'COUNTRYTYPE_MINOR': 'COUNTRYTYPE_NON_FEATURED', 'COUNTRYTYPE_MAJOR': 'COUNTRYTYPE_FEATURED'}
FREE_TEXT = re.compile(r'^(strName|sid|vec|str?Description|strDisplayName|strTypeLabel|path|exp)')
_ATTR = re.compile(r'(\s[\w:.-]+=")([^"]*)(")')


# comments, CDATA and processing instructions are skipped whole; only real start tags have attributes
_TAG = re.compile(r'<!--.*?-->|<!\[CDATA\[.*?\]\]>|<[!?][^>]*>|<[\w:.-]+(?:\s+[\w:.-]+\s*=\s*(?:"[^"]*"|\'[^\']*\'))*\s*/?>', re.S)
_REF = re.compile(r'&(#x[0-9a-fA-F]+|#[0-9]+|lt|gt|amp|apos|quot);')
_ENT = {'lt': '<', 'gt': '>', 'amp': '&', 'apos': "'", 'quot': '"'}


def _xml_unescape(v):
    """XML (not HTML) reference decoding: &#150; is U+0096, as the parser reads it."""
    def ref(m):
        r = m.group(1)
        try:
            return chr(int(r[2:], 16) if r[:2] == '#x' else int(r[1:])) if r[0] == '#' else _ENT[r]
        except ValueError:
            return m.group(0)
    return _REF.sub(ref, v)


def _keep_attr_spelling(data, raw):
    """ElementTree rewrites escapes in its own style (&apos; -> ', &#010; -> &#10;): every attribute value that was in the
    original file keeps the original spelling, so a save only changes the bytes of what was edited."""
    orig = {}
    for t in _TAG.finditer(raw):
        if t.group(0)[1] in '!?':
            continue
        for m in _ATTR.finditer(t.group(0)):
            v = m.group(2)
            if '<' in v or '&' in _REF.sub('', v):      # not valid XML as written (tolerated stray «&»): never copied back
                continue
            # the parser turns literal tabs/newlines in an attribute into spaces
            orig.setdefault(_xml_unescape(re.sub(r'\r\n|[\t\n\r]', ' ', v)), set()).add(v)

    def keep(m):
        spell = orig.get(_xml_unescape(m.group(2)))
        if not spell or m.group(2) in spell:
            return m.group(0)
        return m.group(1) + min(spell) + m.group(3)

    def tag(t):
        return t.group(0) if t.group(0)[1] in '!?' else _ATTR.sub(keep, t.group(0))
    return _TAG.sub(tag, data) if orig else data


# ---------------------------------------------------------------------------------------- almacen
class StaleId(KeyError):
    """Id of an element no longer in the store; a KeyError (as before) whose text is the message, not a quoted repr."""
    def __str__(self):
        return str(self.args[0])


class Store:
    def __init__(self):
        self.docs = {}          # ruta absoluta -> ElementTree
        self.dirty = set()
        self.restructured = set()
        self.parent = {}        # elemento -> padre
        self.doc_of = {}        # elemento -> ruta
        self.ids = {}           # elemento -> id
        self.els = {}           # id -> elemento
        self.next = 1

    def open(self, path):
        path = os.path.abspath(path)
        if path not in self.docs:
            tree = parse(path)
            self.docs[path] = tree
            self._index(tree.getroot(), path)
        return self.docs[path]

    def new_doc(self, path, xml):
        """New document not yet on disk (created on save)."""
        path = os.path.abspath(path)
        tree = ET.ElementTree(ET.fromstring(xml))
        self.docs[path] = tree
        self._index(tree.getroot(), path)
        self.dirty.add(path)
        self.restructured.add(path)
        return tree

    def _index(self, root, path):
        for p in root.iter():
            for c in p:
                self.parent[c] = p
                self.doc_of[c] = path

    def eid(self, el):
        if el not in self.ids:
            self.ids[el] = self.next
            self.els[self.next] = el
            self.next += 1
        return self.ids[el]

    def get(self, i):
        """Element of a live id. Stale ids (reverted, deleted, a document that left the store) raise StaleId."""
        try:
            el = self.els.get(int(i))
        except (TypeError, ValueError):     # «?id=abc»: a clean message, not Python's «invalid literal for int()»
            raise StaleId('id de objeto no válido: %s' % i if str(i or '').strip() else 'falta el id del objeto') from None
        if el is None or not self.alive(el):
            raise StaleId('ese objeto ya no existe')
        return el

    def alive(self, el):
        """The element still hangs, link by link, from the root of a document open in the store."""
        doc = self.docs.get(self.doc_of.get(el))
        if doc is None:     # roots have no doc_of entry
            return any(t.getroot() is el for t in self.docs.values())
        root = doc.getroot()
        while el is not root:
            par = self.parent.get(el)
            if par is None or not any(c is el for c in par):
                return False
            el = par
        return True

    def touch(self, el, structural=False):
        p = self.doc_of[el]
        self.dirty.add(p)
        if structural:
            self.restructured.add(p)

    # ---- propiedades
    def set_prop(self, el, name, value):
        nth = 0
        if '#' in name:
            name, nth = name.split('#')
            nth = int(nth)
        k = -1
        for p in el:
            if p.tag == 'property' and p.get('name') == name:
                k += 1
                if k != nth:
                    continue
                if p.get('value') != value:
                    p.set('value', value)
                    self.touch(el)
                return
        if value in (None, ''):
            return
        new = ET.Element('property', {'name': name, 'value': value})
        props = [i for i, c in enumerate(el) if c.tag == 'property']
        el.insert(props[-1] + 1 if props else 0, new)
        self.parent[new] = el
        self.doc_of[new] = self.doc_of[el]
        self.touch(el, structural=True)

    # ---- estructura
    def detach(self, el):
        par = self.parent[el]
        self.touch(el, structural=True)
        par.remove(el)
        return par

    def attach(self, el, new_parent, path=None, index=None):
        if index is None:
            new_parent.append(el)
        else:
            new_parent.insert(index, el)
        self.parent[el] = new_parent
        path = path or self.doc_of[new_parent]
        for c in el.iter():
            self.doc_of[c] = path
        for p in el.iter():
            for c in p:
                self.parent[c] = p
        self.doc_of[el] = path
        self.touch(el, structural=True)

    def duplicate(self, el):
        par = self.parent[el]
        new = copy.deepcopy(el)
        name = prop(new, 'strName')
        if name is not None:
            for p in new:
                if p.tag == 'property' and p.get('name') == 'strName':
                    p.set('value', name + ' (copia)')
        self.attach(new, par, index=list(par).index(el) + 1)
        return new

    def remove(self, el):
        self.detach(el)

    # ---- guardar
    def fix_load_errors(self, paths):
        """Before writing: fixes what would make the game fail to create the match («Error creating game»), whoever
        produced it (region editor when creating nations, scenario editor, hand-edited files):
        eCountryType outside PLAYABLE/FEATURED/NON_FEATURED and a Player's sidShortDescription without text in any
        stringTable (created empty in <escenario>/game/stringTable.xml). Returns (paths to write, notes)."""
        paths, notes = list(paths), []
        dirs = {os.path.dirname(p) for p in paths}
        trees = {d: research_tree(d) for d in dirs}
        for path in [p for p in self.docs if os.path.dirname(p) in dirs]:     # all those loaded in the scenario
            for pd in list(self.docs[path].getroot().iter('object')):
                if pd.get('type') != 'MEPlayerData':
                    continue
                # completed research whose requirements are not: they are completed too
                refs = [o for o in pd if o.tag == 'object' and o.get('type') == 'ResearchProjectInitRef']
                miss = missing_prereqs(trees[os.path.dirname(path)], [prop(o, 'strProjectName') for o in refs if prop(o, 'eResearchState') == 'RESEARCH_COMPLETED'])
                if miss:
                    at = list(pd).index(refs[-1]) + 1
                    for q in miss:
                        e = ET.Element('object', {'type': 'ResearchProjectInitRef', 'name': 'objInitResearchRefs'})
                        ET.SubElement(e, 'property', {'name': 'strProjectName', 'value': q})
                        ET.SubElement(e, 'property', {'name': 'eResearchState', 'value': 'RESEARCH_COMPLETED'})
                        pd.insert(at, e)
                        at += 1
                        for x in e.iter():
                            self.doc_of[x] = path
                        self.parent[e] = pd
                    notes.append('%s: investigación completada también %s (requisitos)' % (os.path.basename(path), ', '.join(miss)))
                    self.dirty.add(path)
                    self.restructured.add(path)
                    if path not in paths:
                        paths.append(path)
            for pd in list(self.docs[path].getroot().iter('object')):
                # stray DipRelInitialValue in MEPlayerData (outside its list): the game discards the whole player*.xml
                stray = [o for o in pd if o.tag == 'object' and o.get('type') == 'DipRelInitialValue'] if pd.get('type') == 'MEPlayerData' else []
                if not stray:
                    continue
                lst = next((o for o in pd if o.tag == 'object' and o.get('type') == 'DipRelInitialValueList'), None)
                if lst is None:
                    lst = ET.SubElement(pd, 'object', {'type': 'DipRelInitialValueList', 'name': 'objDipRelInitialValueList'})
                    ET.SubElement(lst, 'property', {'name': 'nDefault', 'value': '500'})
                    self.parent[lst], self.doc_of[lst] = pd, path
                for o in stray:
                    pd.remove(o)
                    lst.append(o)
                    self.parent[o] = lst
                notes.append('%s: %d relaciones diplomáticas movidas a su DipRelInitialValueList' % (os.path.basename(path), len(stray)))
                self.dirty.add(path)
                self.restructured.add(path)
                if path not in paths:
                    paths.append(path)
            for c in self.docs[path].getroot().iter('object'):
                if c.get('type') != 'MECountry':
                    continue
                for p in c.findall('property'):
                    if p.get('name') == 'eCountryType' and p.get('value') not in COUNTRY_TYPE:
                        good = COUNTRY_TYPE_FIX.get(p.get('value'), 'COUNTRYTYPE_NON_FEATURED')
                        notes.append('%s: eCountryType %s → %s' % (os.path.basename(path), p.get('value'), good))
                        p.set('value', good)
                        self.dirty.add(path)
                        if path not in paths:
                            paths.append(path)
        for d in sorted({os.path.dirname(p) for p in paths}):
            gs = os.path.join(d, 'gamestate.xml')
            tp = os.path.join(d, 'game', 'stringTable.xml')
            if gs not in self.docs or (tp not in self.docs and not os.path.exists(tp)):     # also a table made this session
                continue
            known = set()
            for f in (os.path.join(GAME, 'system', 'locale', 'en', 'stringTableGame.xml'),
                      os.path.join(GAME, 'system', 'locale', 'en', 'stringTableScenarios.xml')):
                try:
                    known |= {s.get('id') for s in ET.parse(f).getroot().iter('string')}
                except (OSError, ET.ParseError):
                    pass
            table = self.open(tp).getroot()
            known |= {s.get('id') for s in table.iter('string')}
            for pl in self.docs[gs].getroot().iter('object'):
                sid = prop(pl, 'sidShortDescription') if pl.get('type') == 'Player' else None
                if sid and sid not in known:
                    e = ET.Element('string', {'id': sid, 'value': ''})
                    table.append(e)
                    self.parent[e], self.doc_of[e] = table, tp
                    self.dirty.add(tp)
                    self.restructured.add(tp)
                    known.add(sid)
                    notes.append('game/stringTable.xml: texto %s creado (vacío)' % sid)
                    if tp not in paths:
                        paths.append(tp)
        return paths, notes

    def backup(self, path, stamp):
        """Copy of the file on disk before it is rewritten (also for writes outside save); returns its relative path."""
        # test copies (--escenarios) outside the game: the backup hangs from their folder
        in_game = os.path.normcase(path).startswith(os.path.normcase(os.path.abspath(GAME)) + os.sep)
        rel = os.path.relpath(path, GAME if in_game else os.path.dirname(os.path.abspath(SCEN_ROOT)))
        if BACKUPS and os.path.exists(path):
            orig = os.path.join(BACKUP_ROOT, 'archivos_originales', rel)
            if not os.path.exists(orig):
                os.makedirs(os.path.dirname(orig), exist_ok=True)
                shutil.copy2(path, orig)       # the game's original, only the first time
            hist = os.path.join(BACKUP_ROOT, 'historial', stamp, rel)
            os.makedirs(os.path.dirname(hist), exist_ok=True)
            shutil.copy2(path, hist)           # la version anterior a este guardado
        return rel

    def save(self, paths=None, scenario=None):
        written = []
        stamp = time.strftime('%Y%m%d-%H%M%S')
        paths, fixed = self.fix_load_errors([p for p in (paths if paths is not None else self.dirty) if p in self.dirty and p in self.docs])
        for path in sorted(paths):
            if path not in self.dirty:
                continue
            try:
                rel = self.backup(path, stamp)
                raw = open(path, 'rb').read() if os.path.exists(path) else b'\r\n'     # new file: CRLF like the game's
            except OSError as e:        # a file locked by another program fails in read() with no file name: name it for the message
                e.filename = e.filename or path
                raise
            crlf = b'\r\n' in raw[:4000]
            bom = raw.startswith(b'\xef\xbb\xbf')
            tree = self.docs[path]
            if path in self.restructured:
                ET.indent(tree, space='\t')
            data = ET.tostring(tree.getroot(), encoding='unicode')
            data = _keep_attr_spelling(data, raw.decode('utf-8', 'replace'))
            # ElementTree drops unused xmlns declarations: the original root tag (any name) is restored if it is otherwise unchanged
            m_old = re.search(r'<(?![?!])[^>]*>', re.sub(r'<!--.*?-->', '', raw.decode('utf-8', 'replace'), flags=re.S))
            m_new = re.match(r'<[^>]*>', data)
            if m_old and m_new and m_old.group(0).endswith('/>') == m_new.group(0).endswith('/>'):
                try:
                    root, old = tree.getroot(), m_old.group(0)
                    old_el = ET.fromstring(old if old.endswith('/>') else old + '</%s>' % re.match(r'<([^\s/>]+)', old).group(1))
                    same = old_el.tag == root.tag and old_el.attrib == root.attrib
                except (ET.ParseError, AttributeError):
                    same = False
                if same:
                    data = old + data[m_new.end():]
            elif not m_old and m_new and data.startswith('<objects ') and 'xmlns:xsi' not in m_new.group(0):
                data = m_new.group(0)[:-1] + ' xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">' + data[m_new.end():]
            if b'/>' in raw and b' />' not in raw:      # same closing as the original (scenarioInfo.xml and treaties.xml: «/>» without space)
                data = data.replace(' />', '/>')
            data = ('﻿' if bom else '') + '<?xml version="1.0" encoding="UTF-8"?>\n' + data + '\n'
            if crlf:
                data = data.replace('\r\n', '\n').replace('\n', '\r\n')
            tmp = None
            os.makedirs(os.path.dirname(path), exist_ok=True)      # new document in a folder not made yet (game/stringTable.xml)
            try:
                with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', newline='', dir=os.path.dirname(path), delete=False) as f:
                    tmp = f.name
                    f.write(data)
                os.replace(tmp, path)
                tmp = None
            finally:
                if tmp and os.path.exists(tmp):
                    os.remove(tmp)
            old = getattr(self, 'renamed', {}).get(path)      # mantener pendiente si falla retirar el nombre anterior
            if old and os.path.normcase(old) != os.path.normcase(path) and os.path.exists(old):
                os.remove(old)
                written.append('(antes %s)' % os.path.basename(old))
            getattr(self, 'renamed', {}).pop(path, None)
            self.dirty.discard(path)
            self.restructured.discard(path)
            written.append(rel)
        return {'written': written, 'history': stamp if written and BACKUPS else None, 'fixed': fixed}

    def revert(self, paths=None):
        removed = set(paths if paths is not None else self.dirty)
        for el, path in list(self.doc_of.items()):
            if path in removed:
                ident = self.ids.pop(el, None)
                if ident is not None:
                    self.els.pop(ident, None)
        for path in list(paths if paths is not None else self.dirty):
            if path in self.docs:
                del self.docs[path]
            getattr(self, 'renamed', {}).pop(path, None)
            self.dirty.discard(path)
            self.restructured.discard(path)
        # se reabre lo descartado bajo demanda; limpiar indices huerfanos
        alive = set(self.docs)
        for d in (self.parent, self.doc_of):
            for k in [k for k, v in self.doc_of.items() if v not in alive]:
                d.pop(k, None)

    # ---- vista generica de un objeto
    def label(self, el):
        n = prop(el, 'strName') or prop(el, 'strDisplayName') or prop(el, 'strINITCountryName') or prop(el, 'strProjectName') \
            or prop(el, 'strCultureName') or prop(el, 'strTargetCountry') or prop(el, 'strTypeLabel') or prop(el, 'strCountry') \
            or prop(el, 'strRegion') or prop(el, 'strKey') or prop(el, 'strSpriteName') or prop(el, 'strString')
        if n is None and prop(el, 'strFromCountry'):
            n = '%s → %s' % (prop(el, 'strFromCountry'), prop(el, 'strToCountry'))
        return n or el.get('name') or ''

    def tree(self, el, depth=1):
        """Summary of an object and its children (for the file viewer)."""
        out = {'id': self.eid(el), 'type': el.get('type'), 'name': el.get('name'), 'label': self.label(el),
               'fromFile': el.get('fromFile'),
               'nprops': sum(1 for c in el if c.tag == 'property'), 'nchildren': len(objs(el))}
        if depth > 0:
            out['children'] = [self.tree(c, depth - 1) for c in objs(el)[:2000]]
        return out


STORE = Store()


# ---------------------------------------------------------------------------------------- scenario
DIP_MIN, DIP_MAX = 0, 1000                      # diplomatic relation: 0 = terrible … 1000 = excellent
_DIP_BANDS = ((200, 'pésimas'), (400, 'malas'), (600, 'regulares'), (800, 'buenas'), (1001, 'excelentes'))


def dip_label(v):
    """Approximate name of the band of a diplomatic relation (five equal bands between 0 and 1000)."""
    try:
        x = float(v)
    except (TypeError, ValueError):
        return '?'
    return next((n for lim, n in _DIP_BANDS if x < lim), 'excelentes') if x >= DIP_MIN else 'pésimas'


class Scenario:
    def __init__(self, name, store=None):
        self.name = name
        self.dir = os.path.join(SCEN_ROOT, name)
        store = self.s = store or STORE          # the current store (switching game creates another)
        self.paths = [os.path.abspath(os.path.join(self.dir, f)) for f in sorted(os.listdir(self.dir)) if f.endswith('.xml')]
        # like the game: country*/player*.xml only count if game.xml loads them (fromFile=...); the rest are ignored
        self.unused = []
        gx = os.path.join(self.dir, 'game.xml')
        if os.path.exists(gx):
            used = set(re.findall(r'fromFile="([^"]+)"', open(gx, encoding='utf-8', errors='replace').read()))
            if any(u.startswith('country') for u in used):
                keep = []
                for p in self.paths:
                    f = os.path.basename(p)
                    if f.startswith(('country', 'player')) and f not in used:
                        self.unused.append(f)
                    else:
                        keep.append(p)
                self.paths = keep
        dl = os.path.join(self.dir, 'DisplayLibraries')
        if os.path.isdir(dl):
            self.paths += [os.path.abspath(os.path.join(dl, f)) for f in sorted(os.listdir(dl)) if f.endswith('.xml')]
        refs = set()      # files scenario.xml/game.xml point to; a malformed file outside this set is a stray note
        for f in ('scenario.xml', 'game.xml'):
            fp = os.path.join(self.dir, f)
            if os.path.exists(fp):
                refs |= {r.lower() for r in re.findall(r'"([^"]+\.xml)"', open(fp, encoding='utf-8', errors='replace').read(), re.I)}
        refs |= {'scenario.xml', 'game.xml', 'scenarioinfo.xml'}   # the game loads these by name, nothing points to them
        for p in list(self.paths):
            f = os.path.basename(p)
            try:
                store.open(p)
            except ValueError:
                if f.lower() in refs or os.path.dirname(p) != os.path.abspath(self.dir):
                    raise
                self.paths.remove(p)          # the game never loads it, so neither do we
                self.unused.append(f)
                print('Aviso: %s no es un XML válido y ningún archivo del escenario lo usa; se ignora.' % f, file=sys.stderr)
        self._opts = None
        self.strings = load_strings(self.dir)

    def path(self, f):
        return os.path.join(self.dir, f)

    def all(self, typ, files=None, pred=None):
        res = []
        for p in self.paths:
            f = os.path.basename(p)
            if files and not files(f):
                continue
            for el in self.s.docs[p].getroot().iter('object'):
                if el.get('type') == typ and (pred is None or pred(el)):
                    res.append(el)
        return res

    def countries(self):
        return {prop(e, 'strName'): e for e in self.all('MECountry', lambda f: f.startswith('country'))}

    def regions(self, sea=None):
        land = self.all('Region', lambda f: f.startswith('country'))
        water = self.all('Region', lambda f: f == 'waterWorld.xml')
        return land if sea is False else water if sea is True else land + water

    # ---------------------------------------------------------------- pestanas
    def tabs(self):
        P = prop
        par = lambda e: self.s.parent.get(e)
        ctype = lambda e: COUNTRY_TYPE.get(P(e, 'eCountryType'), 'Minor')
        country_files = lambda f: f.startswith('country')
        T = [
            ('global', 'Global Data', lambda: self.all('Scenario', lambda f: f == 'scenario.xml') + self.all('ScenarioInfo'),
             [('Objeto', lambda e: e.get('type')), ('Nombre', lambda e: P(e, 'strName'))]),
            ('nations', 'Nations', lambda: self.all('MECountry', country_files),
             [('Nombre', lambda e: P(e, 'strName')), ('Tipo', ctype), ('Capital', lambda e: P(e, 'strCapital')), ('Gobierno', lambda e: P(e, 'strGovType'))]),
            ('regions', 'Land Regions', lambda: self.regions(sea=False),
             [('Nombre', lambda e: P(e, 'strName')), ('Propietario', lambda e: P(e, 'strOwner')), ('Controlador', lambda e: P(e, 'strController'))]),
            ('seas', 'Sea Regions', lambda: self.regions(sea=True), [('Nombre', lambda e: P(e, 'strName'))]),
            ('cities', 'Cities', lambda: self.all('City', country_files),
             [('Nombre', lambda e: P(e, 'strName')), ('Ubicación', lambda e: P(par(e), 'strName')), ('Propietario', lambda e: P(e, 'strOwner'))]),
            ('producers', 'Producers', lambda: self.all('Producer', country_files),
             [('Ubicación', lambda e: P(par(e), 'strName')), ('Recurso', lambda e: P(e, 'strResource')), ('Nombre', lambda e: P(e, 'strName'))]),
            ('armies', 'Armies', lambda: self.all('Army', country_files),
             [('Propietario', lambda e: P(e, 'strOwner')), ('Nombre', lambda e: P(e, 'strName')), ('Ubicación', lambda e: P(e, 'strRegion'))]),
            ('airforces', 'Air Forces', lambda: self.all('AirForce', country_files),
             [('Propietario', lambda e: P(e, 'strOwner')), ('Nombre', lambda e: P(e, 'strName')), ('Ubicación', lambda e: P(e, 'strRegion'))]),
            ('navies', 'Navies', lambda: self.all('Fleet', country_files),
             [('Propietario', lambda e: P(e, 'strOwner')), ('Nombre', lambda e: P(e, 'strName')), ('Ubicación', lambda e: P(e, 'strRegion'))]),
            ('govtypes', 'Ideologies', lambda: self.all('GovTypeTemplate'),
             [('Nombre', lambda e: P(e, 'strName')), ('Nombre visible', lambda e: self.strings.get(P(e, 'sidDisplayName') or '') or ''),
              ('Color', lambda e: P(e, 'colColor')), ('Icono', lambda e: P(e, 'strIconName'))]),
            ('cultures', 'Cultures', lambda: self.all('CultureTemplate'),
             [('Cultura', lambda e: P(e, 'strCultureName')), ('Nombre visible', lambda e: _ev()._string(self, P(e, 'sidDisplayName') or '') or ''),
              ('Regiones', lambda e: str(self._culture_count().get(P(e, 'strCultureName'), 0)))]),
            ('alliances', 'Alliances', lambda: self.all('Alliance'),
             [('Nombre', lambda e: P(e, 'strDisplayName')), ('Miembros', lambda e: str(len(objs(e))))]),
            ('wars', 'Wars', lambda: self.all('War'),
             [('Nombre', lambda e: P(e, 'strDisplayName')), ('Atacante', lambda e: P(e, 'strINITAttackerCountryName')), ('Defensor', lambda e: P(e, 'strINITDefenderCountryName'))]),
            ('trade', 'Trade Flows', lambda: self.all('Flow', pred=lambda e: e.get('name') in ('objFlows', 'objTradeFlows')),
             [('Exportador', lambda e: P(e, 'strFromCountry')), ('Importador', lambda e: P(e, 'strToCountry'))]),
            ('aid', 'Aid Flows', lambda: self.all('Flow', pred=lambda e: e.get('name') == 'objAidFlows'),
             [('De', lambda e: P(e, 'strFromCountry')), ('A', lambda e: P(e, 'strToCountry'))]),
            ('access', 'Military Access', lambda: self.all('Treaty', lambda f: f == 'treaties.xml') + self.all('TreatyAgreement', lambda f: f == 'treaties.xml'),
             [('De', lambda e: P(e, 'strFromCountry')), ('A', lambda e: P(e, 'strToCountry')), ('Estado', lambda e: P(e, 'eTreatyState'))]),
            ('players', 'Players / AI', lambda: self.all('MEPlayerData'),
             [('País', lambda e: P(e, 'strOwner')), ('Posición', lambda e: (P(e, 'eInternationalPosition') or '').replace('PLAYER_INTERNATIONAL_POSITION__', '')),
              ('Agresividad', lambda e: P(e, 'nAggressiveNature'))]),
            ('colors', 'Colors', lambda: self.all('Player', lambda f: f == 'gamestate.xml'),
             [('País', lambda e: P(e, 'strName')), ('Color', lambda e: P(e, 'colCountryColor')), ('No jugable', lambda e: P(e, 'bNonPlayable'))]),
            ('diplomacy', 'Diplomacy', lambda: self.all('DipRelInitialValue'),
             [('País', lambda e: self.owner_of_player(e)), ('Con', lambda e: P(e, 'strTargetCountry')), ('Valor (0 pésimas – 1000 excelentes)', lambda e: '%s · %s' % (P(e, 'nValue'), dip_label(P(e, 'nValue'))))]),
            ('historic', 'Historic Countries', lambda: self.all('HistoricCountry'),
             [('País', lambda e: P(e, 'strCountry')), ('Regiones', lambda e: ', '.join(P(k, 'strRegion') or '' for k in objs(e)))]),
            ('events', 'Events', lambda: [e for e in self.all_types(('ScriptedEventDef', 'PlayerDecisionDef', 'PlayerDecisionTrigPlayEvent', 'DecisionPointDef'))],
             [('Clase', lambda e: _i18n().L('%s%s' % (_ev().event_class(self, e)[0], '' if _ev().is_generic(P(e, 'strTypeLabel')) else ' · del escenario'))),
              ('Tipo', lambda e: _ev().KIND_ES.get(e.get('type'), e.get('type'))), ('Nombre', lambda e: P(e, 'strTypeLabel') or P(e, 'strName') or ''),
              ('Quién', lambda e: _i18n().L(_ev()._who(e))), ('Qué hace', lambda e: _i18n().L(_ev().short(self, e))), ('Archivo', lambda e: os.path.basename(self.s.doc_of[e]))]),
            ('terrains', 'Terrain Types', lambda: self.all('TerrainType'),
             [('Terreno', lambda e: P(e, 'strTerrain')), ('Nombre visible', lambda e: _ev()._string(self, P(e, 'sidDisplayName') or '') or ''),
              ('Regiones', lambda e: str(sum(1 for r in self.regions() if P(r, 'strTerrain') == P(e, 'strTerrain')))),
              ('Archivo', lambda e: os.path.basename(self.s.doc_of[e]))]),
            ('models_land', 'Unit Models (land)', lambda: self.model_nodes('MKDTableCountryAliasesLand.xml'),
             [('País', lambda e: P(e, 'strKey') or '(por defecto)'), ('Unidades', lambda e: str(len(objs(e))))]),
            ('models_air', 'Unit Models (air)', lambda: self.model_nodes('MKDTableCountryAliasesAir.xml'),
             [('País', lambda e: P(e, 'strKey') or '(por defecto)'), ('Unidades', lambda e: str(len(objs(e))))]),
            ('infra', 'Infrastructure', lambda: self.all('TransportationLevel') + self.all('FortificationLevel') + self.all('AgricultureLevel'),
             [('Tipo', lambda e: {'TransportationLevel': 'Transporte', 'FortificationLevel': 'Fortificación', 'AgricultureLevel': 'Agricultura'}[e.get('type')]),
              ('Nivel', lambda e: P(e, 'nLevel')), ('Coste', lambda e: P(e, 'nCost') or P(e, 'nCostPerMPU')),
              ('Mantenimiento', lambda e: P(e, 'nMaintenanceCost') or P(e, 'nMaintenanceCostPerMPU') or '0'),
              ('Archivo', lambda e: os.path.basename(self.s.doc_of[e]))]),
            ('units', 'Unit Templates', lambda: self.all('UnitTemplate'),
             [('Nombre', lambda e: P(e, 'strName')), ('Tipo', lambda e: (P(e, 'eType') or '').replace('UNIT_TYPE_', ''))]),
            ('outputs', 'Factory Outputs', lambda: [e for e in self.all_prefix('FactoryOutput')],
             [('Nombre', lambda e: P(e, 'strName')), ('Tipo', lambda e: e.get('type'))]),
            ('research', 'Research Projects', lambda: [e for e in self.all_prefix('ResearchProj') if self.s.parent.get(e) is not None
                                                       and self.s.parent[e].get('type') == 'ResearchProjectSet'],
             [('Nombre', lambda e: P(e, 'strName')), ('Rama', lambda e: (P(e, 'strBranchName') or '').replace('RESEARCH_BRANCH_', ''))]),
        ]
        return T

    def _culture_count(self):
        c = getattr(self, '_cc', None)          # the tab's list asks for it on every row: reused for a few seconds
        if c is None or time.time() - c[0] > 3:
            c = self._cc = (time.time(), Counter(prop(r, 'strCulture') for r in self.regions(sea=False)))
        return c[1]

    def all_types(self, types):
        res = []
        for p in self.paths:
            for el in self.s.docs[p].getroot().iter('object'):
                if el.get('type') in types:
                    res.append(el)
        return res

    def owner_of_player(self, el):
        p = self.s.parent.get(el)
        while p is not None and p.tag == 'object' and p.get('type') != 'MEPlayerData':
            p = self.s.parent.get(p)
        return prop(p, 'strOwner') if p is not None else ''

    def model_nodes(self, fname):
        res = []
        for p in self.paths:
            if os.path.basename(p) == fname:
                root = self.s.docs[p].getroot()
                for el in root.iter('object'):
                    if el.get('type') == 'MKDNode' and prop(el, 'strSubNodeKeyName', '').startswith('CountryAlias'):
                        res.append(el)
        return res

    def all_prefix(self, prefix):
        res = []
        for p in self.paths:
            for el in self.s.docs[p].getroot().iter('object'):
                t = el.get('type') or ''
                par = self.s.parent.get(el)
                if t.startswith(prefix) and par is not None and (par.get('type') or '').endswith('Set'):
                    res.append(el)
        return res

    def tab_rows(self, key):
        for k, label, finder, cols in self.tabs():
            if k == key:
                rows = []
                for e in finder():
                    rows.append({'id': self.s.eid(e), 'cols': [c(e) or '' for _, c in cols]})
                return {'key': k, 'label': label, 'columns': [c for c, _ in cols], 'rows': rows}
        raise KeyError(key)

    # ---------------------------------------------------------------- field options
    def options(self):
        if self._opts is not None:
            return self._opts
        vals = defaultdict(Counter)
        for p in self.paths:
            for el in self.s.docs[p].getroot().iter('property'):
                n = el.get('name')
                if n and el.get('value') is not None and not FREE_TEXT.match(n) and not n.startswith(('n', 'f')):
                    vals[n][el.get('value')] += 1
        nations = sorted(self.countries())
        land = sorted(prop(e, 'strName') for e in self.regions(sea=False))
        sea = sorted(prop(e, 'strName') for e in self.regions(sea=True))
        units = sorted(prop(e, 'strName') for e in self.all('UnitTemplate'))
        outputs = sorted(prop(e, 'strName') for e in self.all_prefix('FactoryOutput'))
        cities = sorted(prop(e, 'strName') for e in self.all('City'))
        opts = {n: sorted(c) for n, c in vals.items() if len(c) <= 80}
        for n in ('strOwner', 'strController', 'strFromCountry', 'strToCountry', 'strINITCountryName', 'strTargetCountry',
                  'strINITAttackerCountryName', 'strINITDefenderCountryName', 'strHomelands', 'strFlagName'):
            opts[n] = nations
        opts['strRegion'] = land + sea
        opts['strCountry'] = nations
        opts['strSpriteName'] = sorted({e.get('value') for p in self.paths for e in self.s.docs[p].getroot().iter('property')
                                        if e.get('name') == 'strSpriteName' and e.get('value')})
        opts['strPortForRegion'] = sea
        opts['strInitialWorkOrder'] = [''] + outputs
        opts['strCapital'] = opts['strOriginalCapital'] = cities
        opts['strGovType'] = sorted({prop(e, 'strName') for e in self.all('GovTypeTemplate') if prop(e, 'strName')}
                                    | {prop(c, 'strGovType') for c in self.countries().values() if prop(c, 'strGovType')})
        opts['__region'] = land + sea
        opts['__unit'] = units
        # pickers of the unit template / production / research forms
        opts['__output'] = outputs
        opts['__project'] = sorted({prop(e, 'strName') for e in self.all_prefix('ResearchProj') if prop(e, 'strName')})
        opts['__templates'] = {prop(t, 'otTemplateType'): [prop(x, 'strTemplateName') for x in objs(t)]
                               for t in self.all('DataTemplateSet') if prop(t, 'otTemplateType')}
        opts['bool'] = ['true', 'false']
        # full lists (not only those already used): international position and diplomatic and treaty profiles
        pos = {'PLAYER_INTERNATIONAL_POSITION__' + x for x in ('EXPANSIONIST', 'NEUTRAL', 'STATUSQUO', 'TUTORIAL')}
        opts['eInternationalPosition'] = sorted(pos | set(opts.get('eInternationalPosition', [])))
        opts['strDipRelProcListName'] = sorted({prop(e, 'strName') for e in self.all('DipRelProcessorRefList') if prop(e, 'strName')}
                                               | set(opts.get('strDipRelProcListName', [])))
        opts['strAITreatyEvalListName'] = sorted({prop(e, 'strName') for e in self.all('AIEvalRefList') if prop(e, 'strName')}
                                                 | set(opts.get('strAITreatyEvalListName', [])))
        # closed types: all values of each game Enum (namespace.xml), not only those already used
        for n, vals in enum_options().items():
            opts[n] = sorted(set(vals) | set(opts.get(n, [])))
        opts['strCulture'] = opts['strCultureName'] = sorted({prop(e, 'strCultureName') for e in self.all('CultureTemplate') if prop(e, 'strCultureName')}
                                                              | {prop(r, 'strCulture') for r in self.regions(sea=False) if prop(r, 'strCulture')})
        opts['strTerrain'] = sorted({prop(e, 'strTerrain') for e in self.all('TerrainType') if prop(e, 'strTerrain')}
                                    | {prop(r, 'strTerrain') for r in self.regions() if prop(r, 'strTerrain')})
        opts['strResource'] = sorted({prop(e, 'strResource') for e in self.all('Producer') if prop(e, 'strResource')} | set(opts.get('strResource', [])))
        self._opts = opts
        return opts

    # ---------------------------------------------------------------- detalle
    def detail(self, i):
        el = self.s.get(i)
        s = self.s
        crumbs = []
        p = s.parent.get(el)
        while p is not None and p.tag == 'object':
            crumbs.insert(0, {'id': s.eid(p), 'label': '%s %s' % (p.get('type'), s.label(p))})
            p = s.parent.get(p)
        props = []
        seen = Counter()
        for c in el:
            if c.tag != 'property':
                continue
            n = c.get('name')
            v = c.get('value')
            key = n if seen[n] == 0 else '%s#%d' % (n, seen[n])
            seen[n] += 1
            props.append({'name': n, 'key': key, 'value': v, 'inherit': c.get('inheritFrom') or c.get('computeFrom'),
                          'label': LABELS.get(n, n), 'text': self.strings.get(v) if v and v.startswith('SID.') else None,
                          'kind': 'bool' if n.startswith('b') and v in ('true', 'false') else
                          'color' if n.startswith('col') else 'number' if re.match(r'^(n|f|n64)[A-Z]', n) else 'text'})
        import scenario_extra      # optional fields ed.exe edits even if the file doesn't have them
        props += scenario_extra.missing_props(el, {p['name'] for p in props}, LABELS)
        shared = scenario_extra.is_shared(s.doc_of.get(el, ''))
        children = [{'id': s.eid(c), 'type': c.get('type'), 'name': c.get('name'), 'label': s.label(c), 'summary': self.child_summary(c),
                     'values': {p.get('name'): p.get('value') for p in reversed(c) if p.tag == 'property'}} for c in objs(el)]
        extra = {}
        extra['child_options'] = [kind for kind, _ in scenario_extra.CHILDREN.get(el.get('type'), [])]
        t = el.get('type')
        if t in ('City', 'Producer'):
            extra['region'] = prop(s.parent.get(el), 'strName')
        if t in ('Region', 'City') and prop(el, 'strName'):
            extra['map'] = prop(el, 'strName') if t == 'Region' else prop(s.parent.get(el), 'strName')
        if t in ('Army', 'AirForce', 'Fleet'):
            extra['map'] = prop(el, 'strRegion')
        if shared:
            extra['shared'] = True
        return {'id': s.eid(el), 'type': t, 'name': el.get('name'), 'label': s.label(el),
                'file': _rel_game(s.doc_of.get(el, '')), 'crumbs': crumbs, 'props': props,
                'children': children, 'extra': extra, 'dirty': sorted(os.path.basename(p) for p in s.dirty)}

    def child_summary(self, c):
        if c.get('type') == 'UnitSummary':
            return '%s × %s' % (prop(c, 'nNumber'), prop(c, 'strName'))
        if c.get('type') == 'Factory':
            return 'IPUs %s, nivel %s' % (prop(c, 'nIPUs'), prop(c, 'nTechLevel') or '-')
        return ''

    # ---------------------------------------------------------------- editing with rules
    def docked_follow(self, city, old, new):
        """Fleets docked in a city (strRegion + strCity) follow it to its new region: the game deletes a fleet whose
        strCity is not a city of its strRegion."""
        notes = []
        for g in self.all('Fleet'):
            if prop(g, 'strCity') == city and prop(g, 'strRegion') == old:
                self.s.set_prop(g, 'strRegion', new)
                notes.append('flota %s (%s) sigue a su puerto: pasa de %s a %s' % (prop(g, 'strName'), prop(g, 'strOwner'), old, new))
        return notes

    def update(self, i, values, move_children=True):
        """values: {property: value}; '__region' moves a city/producer to another region."""
        el = self.s.get(i)
        t = el.get('type')
        notes = []
        old_owner = prop(el, 'strOwner')
        new_region = values.pop('__region', None)
        move_point = values.pop('__movepoint', None)      # '1': also bring the point (vecPosition) inside the region
        if move_point and not new_region and t in ('City', 'Producer'):
            new_region = prop(self.s.parent.get(el), 'strName')
        if t == 'Scenario' and 'nTurnDuration' in values:          # 0 crashes the game while it creates the match (divide by zero)
            v = str(values['nTurnDuration'] if values['nTurnDuration'] is not None else '').strip()
            if not re.fullmatch(r'\d+', v) or int(v) < 1:
                raise ValueError(M_TURN)
            values['nTurnDuration'] = str(int(v))
        if t == 'DipRelInitialValue' and 'nValue' in values:      # before changing anything: 0 (terrible) to 1000 (excellent)
            v = str(values['nValue']).strip()
            if not re.fullmatch(r'-?\d+', v) or not (DIP_MIN <= int(v) <= DIP_MAX):
                raise ValueError('la relación diplomática va de %d (pésimas) a %d (excelentes): «%s» no vale' % (DIP_MIN, DIP_MAX, values['nValue']))
        for n, v in values.items():
            self.s.set_prop(el, n, v)
        # a region / army lives in its owner's file
        new_owner = prop(el, 'strOwner')
        if t in ('Region', 'Army', 'AirForce', 'Fleet') and new_owner != old_owner and self.s.doc_of[el].endswith('.xml') \
                and os.path.basename(self.s.doc_of[el]).startswith('country'):
            dst = self.countries().get(new_owner)
            if dst is None:
                raise ValueError('no existe el país «%s»' % new_owner)
            self.s.detach(el)
            # before the target's first Army/AirForce/Fleet if it is a region (usual file order)
            idx = None
            if t == 'Region':
                kids = list(dst)
                firsts = [k for k, c in enumerate(kids) if c.tag == 'object' and c.get('type') in ('Army', 'AirForce', 'Fleet', 'CultureSet', 'WarList')]
                regs = [k for k, c in enumerate(kids) if c.tag == 'object' and c.get('type') == 'Region']
                idx = (regs[-1] + 1) if regs else (firsts[0] if firsts else None)
            self.s.attach(el, dst, path=self.s.doc_of[dst], index=idx)
            notes.append('movida a %s' % os.path.basename(self.s.doc_of[dst]))
            if t == 'Region' and move_children:
                ctrl = prop(el, 'strController')
                for c in el.iter('object'):
                    if c is not el and c.get('type') in ('City', 'Producer'):
                        if prop(c, 'strOwner') == old_owner:
                            self.s.set_prop(c, 'strOwner', new_owner)
                        self.s.set_prop(c, 'strController', ctrl)
                notes.append('ciudades y productores pasan a %s' % new_owner)
        elif t == 'Region' and 'strController' in values and move_children:
            for c in el.iter('object'):
                if c is not el and c.get('type') in ('City', 'Producer'):
                    self.s.set_prop(c, 'strController', values['strController'])
        if new_region and t in ('City', 'Producer'):
            # also sea: a city can depend on a region even if far away (e.g. bases in Antarctica)
            reg = next((r for r in self.regions(sea=False) + self.regions(sea=True) if prop(r, 'strName') == new_region), None)
            if reg is None:
                raise ValueError('no existe la región «%s»' % new_region)
            if move_point:
                import scenario_layers
                x, y = scenario_layers.region_point(self, new_region)
                self.s.set_prop(el, 'vecPosition', scenario_layers._vec(x, y))
                notes.append('punto movido dentro de %s (%.3f, %.3f)' % (new_region, x, y))
            if reg is not self.s.parent[el]:
                old_region = prop(self.s.parent[el], 'strName')
                self.s.detach(el)
                self.s.attach(el, reg, path=self.s.doc_of[reg])
                if prop(reg, 'strOwner'):         # a sea region has no owner: the city keeps its own
                    self.s.set_prop(el, 'strOwner', prop(reg, 'strOwner'))
                    self.s.set_prop(el, 'strController', prop(reg, 'strController'))
                notes.append('movida a la región %s (%s)' % (new_region, os.path.basename(self.s.doc_of[reg])))
                if t == 'City':
                    notes += self.docked_follow(prop(el, 'strName'), old_region, new_region)
        # initial diplomatic relation: the A→B figure is copied to B→A (in the other country's player*.xml) so they match
        if t == 'DipRelInitialValue' and 'nValue' in values:
            import scenario_layers
            a, b = self.owner_of_player(el), prop(el, 'strTargetCountry')
            if a and b and a != b:
                notes += scenario_layers.fix_diplomacy(self, [{'a': a, 'b': b, 'use': 'a'}])
        # region given to a surrendered nation from the sheet: it stops being so and its capital moves to a city of that region
        if t == 'Region' and new_owner != old_owner:
            import scenario_layers
            notes += scenario_layers.unsurrender(self, new_owner, prop(el, 'strName'))
        self._opts = None
        return notes

    # ---------------------------------------------------------------- validacion
    def validate(self, map_regions=None, adjacency=None):
        """map_regions: {name: is_sea} of the map; adjacency: {name: set(neighbours)}."""
        P = prop
        issues = []
        for f in getattr(self, 'unused', []):
            issues.append(('aviso', '%s no está en game.xml: el juego no lo carga (se ignora)' % f, None))
        countries = self.countries()
        land = {}
        for r in self.regions(sea=False):
            n = P(r, 'strName')
            if n in land:
                issues.append(('error', 'Región repetida: %s' % n, self.s.eid(r)))
            land[n] = r
            f = os.path.basename(self.s.doc_of[r])
            if f != 'country%s.xml' % P(r, 'strOwner'):
                issues.append(('error', 'La región %s es de %s pero está en %s' % (n, P(r, 'strOwner'), f), self.s.eid(r)))
            for k in ('strOwner', 'strController'):
                if P(r, k) not in countries:
                    issues.append(('error', '%s de %s: no existe el país «%s»' % (LABELS[k], n, P(r, k)), self.s.eid(r)))
        sea = {P(r, 'strName') for r in self.regions(sea=True)}
        if map_regions:
            for n, is_sea in map_regions.items():
                if not is_sea and n not in land and n not in ('BasicRegionLists', 'Historic'):
                    issues.append(('aviso', 'La región del mapa %s no tiene datos en el escenario' % n, None))
            for n in land:
                if n not in map_regions:
                    issues.append(('error', 'La región %s no existe en el mapa' % n, self.s.eid(land[n])))
        cities = {}
        for c in self.all('City'):
            n = P(c, 'strName')
            cities.setdefault(n, []).append(c)
            reg = P(self.s.parent[c], 'strName')
            port = P(c, 'strPortForRegion')
            if port:
                if port not in sea:
                    issues.append(('error', 'Ciudad %s: el puerto %s no es una región de mar' % (n, port), self.s.eid(c)))
                elif adjacency and port not in adjacency.get(reg, set()):
                    issues.append(('aviso', 'Ciudad %s: %s no es vecina de %s' % (n, port, reg), self.s.eid(c)))
        for n, cs in cities.items():
            if len(cs) > 1:
                issues.append(('aviso', 'Ciudad repetida: %s (%d)' % (n, len(cs)), self.s.eid(cs[0])))
        for name, c in countries.items():
            if not any(o.get('type') == 'Region' for o in objs(c)):
                continue   # country that doesn't exist yet in the scenario (may appear during the game)
            cap = P(c, 'strCapital')
            if cap and cap not in cities:
                issues.append(('error', 'País %s: la capital %s no existe' % (name, cap), self.s.eid(c)))
            elif cap and P(cities[cap][0], 'strOwner') != name:
                issues.append(('aviso', 'País %s: su capital %s pertenece a %s' % (name, cap, P(cities[cap][0], 'strOwner')), self.s.eid(c)))
        for a in self.all('Alliance'):
            if not any(m.get('type') == 'AllianceMember' and P(m, 'strINITCountryName') in countries for m in objs(a)):
                issues.append(('aviso', 'Alianza %s: no tiene miembros' % (P(a, 'strDisplayName') or P(a, 'strINITAllianceName')), self.s.eid(a)))
        # a member with no land counts as surrendered: every war of its alliance fails («War has already surrendered»)
        landed = {P(r, 'strOwner') for r in self.regions(sea=False)}
        hist = {}
        for h in self.all('HistoricCountry'):
            hist.setdefault(P(h, 'strCountry'), []).extend(P(k, 'strRegion') for k in objs(h) if P(k, 'strRegion'))

        def landless_fix(c, member=None):
            owner = {P(r, 'strName'): P(r, 'strOwner') for r in self.regions(sea=False)}
            ch = [{'action': 'regions', 'regions': [r], 'label': 'Darle la región %s, que hoy es de %s' % (r, owner[r])}
                  for r in dict.fromkeys(hist.get(c, [])) if owner.get(r) and owner[r] != c][:8]
            if member is not None:
                ch.append({'action': 'leave', 'member': self.s.eid(member), 'label': 'Quitarlo de la alianza'})
            return {'kind': 'landless', 'country': c, 'choices': ch} if ch else None
        for a in self.all('Alliance'):
            for m in objs(a):
                c = P(m, 'strINITCountryName')
                if m.get('type') == 'AllianceMember' and c in countries and c not in landed:
                    issues.append(('error', 'Alianza %s: %s es miembro pero no tiene regiones (el juego lo da por rendido y las guerras de la alianza fallan)'
                                   % (P(a, 'strDisplayName') or P(a, 'strINITAllianceName'), c), self.s.eid(a), landless_fix(c, m)))
        for w in self.all('War'):
            for k in ('strINITAttackerCountryName', 'strINITDefenderCountryName'):
                c = P(w, k)
                if c in countries and c not in landed:
                    issues.append(('error', 'Guerra %s: %s no tiene regiones (el juego lo da por rendido y la guerra falla)' % (P(w, 'strDisplayName'), c), self.s.eid(w), landless_fix(c)))
        # the game names each wartime alliance after its leader's text: a shared text shows up as repeated, empty-looking alliances
        seen = {}
        for c in self.all('MECountry'):
            al = self.strings.get(P(c, 'sidAllianceName') or '')
            if not al:
                continue
            if al in seen:
                issues.append(('aviso', 'País %s: usa el mismo nombre de alianza que %s (%s)' % (P(c, 'strName'), seen[al], al), self.s.eid(c)))
            else:
                seen[al] = P(c, 'strName')
        import scenario_new       # each nation with territory: own capital and inhabitants > 2
        for m in scenario_new.check_nations(self):
            issues.append(('aviso', m, None))
        units = {norm(P(u, 'strName')) for u in self.all('UnitTemplate')}
        for t in ('Army', 'AirForce', 'Fleet'):
            for g in self.all(t):
                n, where = P(g, 'strName'), P(g, 'strRegion')
                if P(g, 'strOwner') not in countries:
                    issues.append(('error', '%s %s: no existe el país %s' % (t, n, P(g, 'strOwner')), self.s.eid(g)))
                # a fleet can be at sea or docked in a land region with a port city
                if t == 'Fleet' and where not in sea:
                    if where not in land:
                        issues.append(('error', 'Flota %s: la región %s no existe' % (n, where), self.s.eid(g)))
                    elif not any(c.get('type') == 'City' and P(c, 'strPortForRegion') for c in objs(land[where])):
                        issues.append(('error', 'Flota %s: está atracada en %s, que no tiene ciudad con puerto' % (n, where), self.s.eid(g)))
                # an army can be at sea (transported), as in the game's scenarios
                if t != 'Fleet' and where not in land and where not in sea:
                    issues.append(('error', '%s %s: la región %s no existe' % (t, n, where), self.s.eid(g)))
                for u in objs(g):
                    if units and norm(P(u, 'strName')) not in units:
                        issues.append(('error', '%s %s: unidad desconocida %s' % (t, n, P(u, 'strName')), self.s.eid(g)))
        for a in self.all('AllianceMember'):
            if P(a, 'strINITCountryName') not in countries:
                issues.append(('error', 'Alianza: no existe el país %s' % P(a, 'strINITCountryName'), self.s.eid(a)))
        # official editor rules (ed.exe, EditorStringTable.dll): wars, units and repeated names
        players = {P(p, 'strName') for p in self.all('Player')}
        ally = {}
        for a in self.all('Alliance'):
            for m in objs(a):
                if m.get('type') == 'AllianceMember':
                    ally[P(m, 'strINITCountryName')] = P(a, 'strDisplayName')
        seen_wars = set()
        for w in self.all('War'):
            wn = P(w, 'strDisplayName')
            a, d = P(w, 'strINITAttackerCountryName'), P(w, 'strINITDefenderCountryName')
            for k in ('strINITAttackerCountryName', 'strINITDefenderCountryName'):
                if P(w, k) and P(w, k) not in countries:
                    issues.append(('error', 'Guerra %s: no existe %s' % (wn, P(w, k)), self.s.eid(w)))
                elif P(w, k) and players and P(w, k) not in players:
                    issues.append(('error', 'Guerra %s: %s no está registrado en la partida (gamestate.xml)' % (wn, P(w, k)), self.s.eid(w)))
            if a and a == d:
                issues.append(('error', 'Guerra %s: el atacante también es el defensor' % wn, self.s.eid(w)))
            elif a and d and ally.get(a) and ally.get(a) == ally.get(d):
                issues.append(('error', 'Guerra %s: %s y %s están en la misma alianza (%s)' % (wn, a, d, ally[a]), self.s.eid(w)))
            if a and d and (a, d) in seen_wars:
                issues.append(('error', 'Guerra %s: %s ya está en guerra con %s' % (wn, a, d), self.s.eid(w)))
            seen_wars |= {(a, d), (d, a)}
        for t in ('Army', 'AirForce', 'Fleet'):
            for g in self.all(t):
                for u in objs(g):
                    if u.get('type') == 'UnitSummary' and not (P(u, 'nNumber') or '1').lstrip('-').isdigit() or \
                            u.get('type') == 'UnitSummary' and int(P(u, 'nNumber') or 1) <= 0:
                        issues.append(('error', '%s %s: el número de unidades de %s debe ser mayor que 0' % (t, P(g, 'strName'), P(u, 'strName')), self.s.eid(g)))
        # more ed.exe rules (errors 0-75 of EditorStringTable.dll; see docs_texto/editor_oficial/COMPARACION.md)
        surr = {n for n, c in countries.items() if P(c, 'bSurrendered') == 'true'}
        for w in self.all('War'):
            for k in ('strINITAttackerCountryName', 'strINITDefenderCountryName'):
                if P(w, k) in surr:
                    issues.append(('error', 'Guerra %s: %s está rendido y no puede estar en guerra' % (P(w, 'strDisplayName'), P(w, k)), self.s.eid(w)))
        for r in self.regions(sea=False):
            for k in ('strOwner', 'strController'):
                if P(r, k) in surr:
                    issues.append(('error', 'Región %s: %s está rendido y no puede poseer ni controlar regiones' % (P(r, 'strName'), P(r, k)), self.s.eid(r)))
        resources = set(_ev().STOCK_RESOURCES) | {P(x, 'strName') for x in self.all('Resource')} | {P(x, 'strResource') for x in self.all('Producer')}
        for t, items in (('Flujo comercial', self.all('Flow')), ('Tratado de acceso militar', self.all('Treaty'))):
            for f in items:
                for k in ('strFromCountry', 'strToCountry'):
                    v = P(f, k)
                    if v and v not in countries:
                        issues.append(('error', '%s %s → %s: no existe el país %s' % (t, P(f, 'strFromCountry'), P(f, 'strToCountry'), v), self.s.eid(f)))
                    elif v and players and v not in players:
                        issues.append(('error', '%s %s → %s: %s no está registrado en la partida (gamestate.xml)' % (t, P(f, 'strFromCountry'), P(f, 'strToCountry'), v), self.s.eid(f)))
                for g in objs(f):
                    if g.get('type') == 'ResourceTrade' and P(g, 'strResource') not in resources:
                        issues.append(('error', '%s %s → %s: no existe el recurso %s' % (t, P(f, 'strFromCountry'), P(f, 'strToCountry'), P(g, 'strResource')), self.s.eid(f)))

        def num(e, k):
            v = P(e, k)
            try:
                return int(v) if v not in (None, '') else None
            except (ValueError, TypeError):
                issues.append(('error', '%s %s: %s debe ser un número entero (valor: %s)' %
                               (e.get('type'), P(e, 'strName') or '', k, v), self.s.eid(e)))
                return None
        for e in self.all('Scenario') + self.all('ScenarioInfo'):
            d = num(e, 'nScenarioDuration')
            if d is not None and not 1 <= d <= 99999:
                issues.append(('error', 'Duración del escenario %d: debe estar entre 1 y 99999 turnos' % d, self.s.eid(e)))
            for k in ('nStartYear', 'nEndYear'):
                if (num(e, k) or 0) < 0:
                    issues.append(('error', 'Fecha del escenario no válida: %s = %s' % (k, P(e, k)), self.s.eid(e)))
        outputs = {P(e, 'strName') for e in self.all_prefix('FactoryOutput') if P(e, 'strName')}
        for c in self.all('City'):
            if not (P(c, 'strName') or '').strip():
                issues.append(('error', 'Ciudad sin nombre en %s' % P(self.s.parent[c], 'strName'), self.s.eid(c)))
            if (num(c, 'nInitialPercentComplete') or 0) < 0:
                issues.append(('error', 'Ciudad %s: el porcentaje inicial de la orden no puede ser negativo' % P(c, 'strName'), self.s.eid(c)))
            order = P(c, 'strInitialWorkOrder')
            if order and order not in outputs:
                issues.append(('aviso', 'Ciudad %s: no se encontró la producción inicial %s' % (P(c, 'strName'), order), self.s.eid(c)))
            for fa in objs(c):
                if fa.get('type') == 'Factory' and (num(fa, 'nIPUs') or 0) < 0:
                    issues.append(('error', 'Ciudad %s: los IPUs no pueden ser negativos' % P(c, 'strName'), self.s.eid(c)))
        templates = Counter(P(t, 'strResource') for t in self.all('ProducerTemplate'))
        for p in self.all('Producer'):
            v = num(p, 'nBaseOutputRate')
            if v is not None and v < 0:
                issues.append(('error', 'Productor %s: la producción base no puede ser negativa' % (P(p, 'strName') or P(p, 'strResource')), self.s.eid(p)))
            elif v == 0:
                issues.append(('aviso', 'Productor %s: la producción base inicial es 0; comprueba su funcionamiento en el juego' % (P(p, 'strName') or P(p, 'strResource')), self.s.eid(p)))
            resource = P(p, 'strResource')
            if not templates[resource]:
                issues.append(('aviso', 'Productor %s: no se encontró una plantilla para el recurso %s en los archivos cargados' % (P(p, 'strName'), resource or ''), self.s.eid(p)))
        for t in self.all('ProducerTemplate'):
            value = num(t, 'nMPUsPerBaseOutput')
            if value is not None and value < 0:
                issues.append(('error', 'Plantilla %s: los trabajadores por producción base no pueden ser negativos' % P(t, 'strResource'), self.s.eid(t)))
        for r in self.regions(sea=False):
            if (num(r, 'nPopulation') or 0) < 0:
                issues.append(('error', 'Región %s: la población no puede ser negativa' % P(r, 'strName'), self.s.eid(r)))
        # ed.exe errors 76-91 (its «Required MPUs» check reads nMen); nLandDefenseHitPercent is Gold's
        unit_rules = {'nHitPoints': (1, None), 'nSpeed': (1, None), 'nAttackPower': (0, None),
                      'nMen': (0, None), 'nMaintenanceCost': (0, None), 'nSupplyArms': (0, None),
                      'nActiveArms': (0, None), 'nCarrierAirHitPoints': (0, None), 'nRange': (0, None),
                      **{key: (0, 100) for key in ('nLandHitPercent', 'nSeaHitPercent', 'nAirHitPercent', 'nStructureHitPercent',
                                                   'nLandDefenseHitPercent', 'nResistance', 'nAirSquadsResistance')}}
        productions = [e for e in self.all_prefix('FactoryOutput') if e.get('type') in ('FactoryOutput', 'FactoryOutputUnit', 'FactoryOutputFactory', 'FactoryOutputResource')]
        projects = [e for e in self.all_prefix('ResearchProj') if P(e, 'strName')]
        # no nIPUsPerOutputUnit rule: Gold's own Destroy* outputs use -1 (they remove IPUs)
        for elements, rules in ((self.all('UnitTemplate'), unit_rules),
                                (productions, {key: (0, None) for key in ('nTechLevel', 'nIPUsRequired', 'nMPUsRequired', 'nBuildCost', 'nAmountPerOutputUnit')}),
                                (projects, {key: (0, None) for key in ('nCost', 'nNeededIPUs', 'nResearchPoints')})):
            for element in elements:
                ident = self.s.eid(element)
                if not (P(element, 'strName') or '').strip():
                    issues.append(('error', '%s: falta el nombre interno' % element.get('type'), ident))
                for key, (minimum, maximum) in rules.items():
                    value = num(element, key)
                    if value is not None and (value < minimum or maximum is not None and value > maximum):
                        issues.append(('error', '%s: %s fuera de rango (%s)' % (P(element, 'strName'), key, value), ident))
        project_names = {P(e, 'strName') for e in projects}
        unit_names = {P(e, 'strName') for e in self.all('UnitTemplate')}
        references = [('ResearchProjectPreReq', 'strProjectName', project_names),
                      ('ResearchProjectInitRef', 'strProjectName', project_names),
                      ('ResearchFactoryOutputAvailableData', 'strFactoryOutputName', outputs),
                      ('ResearchFactoryOutputUnavailableData', 'strFactoryOutputName', outputs),
                      ('ResearchFactoryOutputUnavailableData', 'strReplacementFactoryOutputName', outputs),
                      ('FactoryOutputUnit', 'strUnitType', unit_names)]
        def owner(e):        # a production's or project's child: the issue opens the parent's form
            par = self.s.parent.get(e)
            kind = par.get('type') or '' if par is not None else ''
            return par if kind.startswith(('ResearchProj', 'FactoryOutput')) and not kind.endswith('Set') else e
        for typ, key, known in references:
            # unknown unit type of a production and unknown prerequisite: ed.exe errors 96 and 110
            level = 'error' if key == 'strUnitType' or typ == 'ResearchProjectPreReq' else 'aviso'
            for element in self.all(typ):
                value = P(element, key)
                if (value and value not in known) or (not value and key != 'strReplacementFactoryOutputName'):
                    issues.append((level, '%s %s: referencia no encontrada (%s = %s)' % (typ, P(owner(element), 'strName') or '', key, value),
                                   self.s.eid(owner(element))))
        for element in self.all('ResourceAmountPair'):
            if self.s.parent.get(element) not in productions:
                continue
            amount = num(element, 'nAmount')
            if amount is not None and amount < 0:
                issues.append(('error', 'Requisito de recurso: cantidad negativa (%s)' % amount, self.s.eid(owner(element))))
            resource = P(element, 'strResource')
            if not resource or resource not in resources:
                issues.append(('aviso', 'Requisito de recurso: recurso no encontrado (%s)' % (resource or ''), self.s.eid(owner(element))))
        issues += self.shared_data_issues(productions, projects, resources)
        for typ, label in (('MECountry', 'País'), ('UnitTemplate', 'Plantilla de unidad')):
            names = Counter(P(e, 'strName') for e in self.all(typ))
            for n, k in names.items():
                if k > 1:
                    issues.append(('error', '%s repetido: %s (%d veces)' % (label, n, k), next(self.s.eid(e) for e in self.all(typ) if P(e, 'strName') == n)))
        # a region level at or above the list length: «CRegion::GetTransportationLevelObject - Couldn't find transporation level»
        for kind, key in (('TransportationLevel', 'nTransInfrastructure'), ('FortificationLevel', 'nFortification'), ('AgricultureLevel', 'nAgriculture')):
            n = len(self.all(kind))
            for r in self.regions(sea=False) if n else []:
                v = num(r, key)
                if v is not None and v >= n:
                    issues.append(('error', 'Región %s: %s = %d, pero el escenario solo tiene %d niveles (0-%d); el juego no encuentra ese nivel'
                                   % (P(r, 'strName'), LABELS[key], v, n, n - 1), self.s.eid(r)))
        for e in self.all('Scenario', lambda f: f == 'scenario.xml'):
            raw, d = P(e, 'nTurnDuration'), num(e, 'nTurnDuration')
            if raw is not None and (d is None and not raw.strip() or d is not None and d < 1):
                issues.append(('error', M_TURN, self.s.eid(e)))
            elif d is not None and d > 2:
                issues.append(('aviso', 'Duración del turno %d semanas: solo se ha probado hasta 2 (el juego original usa 1); los turnos serán más lentos' % d, self.s.eid(e)))
        # starting AI lists that disagree with the stance (AICharElementList); in game a stance change swaps them by itself
        allowed = defaultdict(set)
        for e in self.all('AICharElement'):
            if P(e, 'strElementName') and P(e, 'strTarget'):
                allowed[P(e, 'strTarget'), P(e, 'ePosition')].add(P(e, 'strElementName'))
        for pd in self.all('MEPlayerData'):
            pos = P(pd, 'eInternationalPosition')
            for target, key in (('DipRelProcListName', 'strDipRelProcListName'), ('AITreatyEvalListName', 'strAITreatyEvalListName')):
                ok, v = allowed.get((target, pos)), P(pd, key)
                if ok and v and v not in ok:
                    issues.append(('aviso', 'Jugador %s: %s = %s no corresponde a la posición %s (esperado: %s)'
                                   % (P(pd, 'strOwner'), LABELS[key], v, (pos or '').replace('PLAYER_INTERNATIONAL_POSITION__', ''), ', '.join(sorted(ok))), self.s.eid(pd)))
        import scenario_events      # regions named by events that the regionpack removed or split
        return [dict({'level': x[0], 'msg': x[1], 'id': x[2]}, **({'fix': x[3]} if len(x) > 3 else {})) for x in issues]             + scenario_events.event_region_issues(self) + scenario_events.event_surrender_issues(self) + __import__('tech_units').issues(self) + self.load_errors()

    def shared_data_issues(self, productions, projects, resources):
        """ed.exe errors 88, 90, 99, 100, 105-107, 111 and 113 on unit templates, productions and research projects
        (sharedData*.xml). Tuples like validate()'s; each names the object so «Editar» opens its form."""
        P, out = prop, []
        types, categories, flags = enum_values('UnitType'), enum_values('UnitCategory'), enum_values('FactoryOutputDisplayFlag')
        for u in self.all('UnitTemplate'):
            for key, valid in (('eType', types), ('eUnitCategory', categories)):
                if valid and P(u, key) not in valid:
                    out.append(('error', 'Plantilla de unidad %s: %s no válido (%s)' % (P(u, 'strName'), key, P(u, key) or ''), self.s.eid(u)))
        for f in productions:
            for p in f:
                if p.tag == 'property' and p.get('name') == 'eDisplayFlags' and flags and p.get('value') not in flags:
                    out.append(('error', 'Producción %s: eDisplayFlags no válido (%s)' % (P(f, 'strName'), p.get('value')), self.s.eid(f)))
            if f.get('type') == 'FactoryOutputResource' and P(f, 'strResource') not in resources:
                out.append(('error', 'Producción %s: no existe el recurso %s' % (P(f, 'strName'), P(f, 'strResource') or ''), self.s.eid(f)))
        templates = {P(t, 'otTemplateType'): {P(x, 'strTemplateName') for x in objs(t)} for t in self.all('DataTemplateSet') if P(t, 'otTemplateType')}
        upgrades = {P(u, 'strUpgradeName') for u in self.all('UnitUpgrade')}
        for r in projects:
            name, ident = P(r, 'strName'), self.s.eid(r)
            for key in ('sidDescription', 'sidEffect'):
                if not (P(r, key) or '').strip():
                    out.append(('error', 'Investigación %s: falta %s' % (name, key), ident))
            if r.get('type') == 'ResearchProjUpgradeDataTemplateRef' and templates:
                kind = P(r, 'otTemplateType')
                if kind not in templates:
                    out.append(('error', 'Investigación %s: no existe el tipo de plantilla %s' % (name, kind or ''), ident))
                else:
                    for key in ('strOldTemplateName', 'strNewTemplateName'):
                        if P(r, key) not in templates[kind]:
                            out.append(('error', 'Investigación %s: %s no es una plantilla de %s (%s)' % (name, key, kind, P(r, key) or ''), ident))
            for u in objs(r):
                if (u.get('type') or '').startswith('ResearchUnitUpgrade') and upgrades and P(u, 'strUpgradeName') not in upgrades:
                    out.append(('aviso', 'Investigación %s: no existe la mejora de unidad %s' % (name, P(u, 'strUpgradeName') or ''), ident))
        return out

    def load_errors(self):
        """Values the game rejects when reading the scenario and that prevent creating the match («Error creating game»):
        eCountryType outside its list and a Player's sidShortDescription without text. Each comes with its fix."""
        out = []
        for d in self.all('ScenarioDisplaySettings'):
            mp = prop(d, 'strMapName')
            if mp and not os.path.exists(os.path.join(GAME, 'Modern Europe', 'system', 'DisplayLibraries', 'Maps', mp, 'xml', 'map.xml')):
                out.append({'level': 'error', 'id': self.s.eid(d),
                            'msg': 'El regionpack %s no está instalado (falta DisplayLibraries/Maps/%s/xml/map.xml) y la partida no se crea.' % (mp, mp)})
        for pd in self.all('MEPlayerData'):
            n = sum(1 for o in objs(pd) if o.get('type') == 'DipRelInitialValue')
            if n:
                out.append({'level': 'error', 'id': self.s.eid(pd),
                            'msg': 'Jugador %s: %d relaciones diplomáticas fuera de su DipRelInitialValueList; el juego descarta el archivo y la partida no se crea (se corrige al guardar).'
                                   % (prop(pd, 'strOwner') or prop(pd, 'strName'), n)})
        tree = research_tree(self.dir)
        for pd in self.all('MEPlayerData'):
            done = [prop(o, 'strProjectName') for o in objs(pd) if o.get('type') == 'ResearchProjectInitRef' and prop(o, 'eResearchState') == 'RESEARCH_COMPLETED']
            miss = missing_prereqs(tree, done)
            if miss:
                out.append({'level': 'error', 'id': self.s.eid(pd),
                            'msg': 'Jugador %s: investigaciones completadas sin sus requisitos (%s); la partida no se crea (se corrige al guardar).'
                                   % (prop(pd, 'strOwner') or prop(pd, 'strName'), ', '.join(miss))})
        for c in self.all('MECountry'):
            v = prop(c, 'eCountryType')
            if v and v not in COUNTRY_TYPE:
                good = COUNTRY_TYPE_FIX.get(v, 'COUNTRYTYPE_NON_FEATURED')
                out.append({'level': 'error', 'id': self.s.eid(c),
                            'msg': 'País %s: eCountryType = %s no existe en el juego y la partida no se crea (válidos: %s).'
                                   % (prop(c, 'strName'), v, ', '.join(COUNTRY_TYPE)),
                            'fix': {'kind': 'range', 'id': self.s.eid(c), 'prop': 'eCountryType', 'value': good, 'label': 'Cambiar a %s' % good}})
        known = set(self.strings)
        f = os.path.join(GAME, 'system', 'locale', 'en', 'stringTableScenarios.xml')
        if os.path.exists(f):
            try:
                known |= {s.get('id') for s in ET.parse(f).getroot().iter('string')}
            except ET.ParseError:
                pass
        for p in self.all('Player'):
            sid = prop(p, 'sidShortDescription')
            if sid and sid not in known:
                alt = prop(p, 'sidName') if prop(p, 'sidName') in known else None
                out.append({'level': 'error', 'id': self.s.eid(p),
                            'msg': 'Jugador %s: el texto %s no existe y la partida no se crea.' % (prop(p, 'strName'), sid),
                            'fix': {'kind': 'range', 'id': self.s.eid(p), 'prop': 'sidShortDescription', 'value': alt,
                                    'label': 'Usar %s' % alt} if alt else None})
        return out


def norm(s):
    return re.sub(r'[^a-z0-9]', '', (s or '').lower())


def load_strings(scen_dir):
    out = {}
    files = [os.path.join(GAME, 'system', 'locale', 'en', 'stringTableGame.xml'), os.path.join(scen_dir, 'game', 'stringTable.xml')]
    for f in files:
        if os.path.exists(f):
            try:
                for s in ET.parse(f).getroot().iter('string'):
                    out[s.get('id')] = s.get('value')
            except ET.ParseError:
                pass
    return out


def research_tree(scen_dir):
    """{project: (bCompletedByDefault, [requirements])} from the scenario's sharedDataResearch.xml (or from ScenarioDefaults)."""
    tree = {}
    for f in (os.path.join(scen_dir, 'sharedDataResearch.xml'),
              os.path.join(GAME, 'Modern Europe', 'system', 'ScenarioDefaults', 'sharedDataResearch.xml')):
        if os.path.exists(f):
            try:
                root = ET.parse(f).getroot()
            except ET.ParseError:
                continue
            for o in root.iter('object'):
                if (o.get('type') or '').startswith('ResearchProj') and prop(o, 'strName'):
                    tree[prop(o, 'strName')] = (prop(o, 'bCompletedByDefault') == 'true',
                                                [prop(q, 'strProjectName') for q in o.findall('object') if q.get('type') == 'ResearchProjectPreReq'])
            break
    return tree


def missing_prereqs(tree, completed):
    """Requirements (of all levels) missing for the game to be able to complete 'completed' at start: those not
    completed nor having bCompletedByDefault. With any, the match is not created («pre-reqs never met»)."""
    have, out, todo = set(completed), [], list(completed)
    while todo:
        for q in tree.get(todo.pop(), (False, []))[1]:
            if q in tree and q not in have and not tree[q][0]:
                have.add(q)
                out.append(q)
                todo.append(q)
    return out


def scenarios():
    return sorted(x for x in os.listdir(SCEN_ROOT) if os.path.exists(os.path.join(SCEN_ROOT, x, 'gamestate.xml')))


class DocView(Scenario):
    """View of loose documents (not of a scenario): same detail, editing without special rules."""
    def __init__(self, store=None):
        store = self.s = store or STORE
        self.name = None
        self.paths = []
        self._opts = {}
        self.strings = load_strings(os.path.join(GAME, '_'))

    def options(self):
        return {'bool': ['true', 'false']}

    def update(self, i, values, move_children=True):
        el = self.s.get(i)
        for n, v in values.items():
            if not n.startswith('__'):
                self.s.set_prop(el, n, v)
        return []


def create_war_event(scen, attacker, target, date, pct=80):
    """'attacker' declares war on 'target' from 'date' (MM/DD/YYYY) with 'pct' % per turn. Built as an event with a
    one-button window (TriggerEvalUntilAnsweredPlayerDecision), like the Events tab war template: the old
    TriggerEvalRandomChance event was evaluated every turn and declared the war again after each peace."""
    countries = scen.countries()
    for c in (attacker, target):
        if c not in countries:
            raise ValueError('no existe el país «%s»' % c)
    if not re.match(r'^\d{2}/\d{2}/\d{4}$', date):
        raise ValueError('fecha no válida (MM/DD/AAAA)')
    label = 'MOD_%sWarOn%s_%s' % (_ev()._a(attacker), _ev()._a(target), date.replace('/', ''))
    return _ev().create_decision(scen, attacker, '%s declares war on %s' % (attacker, target), '',
                                 [{'title': 'Declare war', 'desc': '', 'effects': [{'type': 'war', 'from': attacker, 'to': target}]}],
                                 {'date': date}, int(pct), label=label)


def _events_doc(scen):
    """The scenario's sharedDataEvents.xml (creates it and registers it in scenario.xml if missing)."""
    st = scen.s
    path = os.path.abspath(os.path.join(scen.dir, 'sharedDataEvents.xml'))
    notes = []
    if path not in scen.paths:
        if os.path.exists(path):
            st.open(path)
        else:       # in memory only: the file is written on «Guardar»
            st.new_doc(path, '<objects name="Object Load" version="0.1" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
                             '<object type="MESharedData" name=""></object></objects>')
        scen.paths.append(path)
        sx = scen.all('Scenario', lambda f: f == 'scenario.xml')[0]
        refs = [o for o in objs(sx) if o.get('type') == 'SharedDataFileRef']
        nid = max(int(prop(o, 'nFileRefID', '0')) for o in refs) + 1 if refs else 1
        ref = ET.fromstring('<object type="SharedDataFileRef" name="objSharedDataFileRefs"><property name="nFileRefID" value="%d"/>'
                            '<property name="bScenario" value="true"/><property name="strFileLoadName" value="Shared Data - Events"/>'
                            '<property name="fileSharedData" value="sharedDataEvents.xml"/></object>' % nid)
        idx = list(sx).index(refs[-1]) + 1 if refs else len(sx)
        st.attach(ref, sx, index=idx)
        notes.append('creado sharedDataEvents.xml y registrado en scenario.xml')
    return path, notes


# trade embargo at start: an event fired only once (on the given turn), like the game's events
EMBARGO_EVENT = """<object type="ScriptedEventDef" name="objScriptedEventDefs">
	<property name="strTypeLabel" value="{label}"/>
	<property name="pathPlayer" value="{{Object:Single:Player}}scratch.objPlayer"/>
	<object type="PlayerGenNames" name="objPlayerGen"><property name="strName" value="{org}"/></object>
	<object type="TriggerEvalUntilTurn" name="objTriggerEval">
		<property name="nTurn" value="{until}"/>
		<object type="AccessorRuleSet" name="objConditions">
			<property name="strDebugLabel" value="Turn is {turn}"/>
			<property name="pathPlayer" value="{{Object:Single:Player}}scratch.objPlayer"/>
			<object type="AccessorGetCurrentTurn" name="objAccessors"><property name="pathOutput" value="{{int:Single}}scratch.nGameTurn"/></object>
			<object type="RuleDefExpression" name="objRules"><property name="expRession" value="{{int:Single}}scratch.nGameTurn == {turn}"/></object>
		</object>
		<object type="AccessorRuleSet" name="objConditions">
			<property name="strDebugLabel" value="Both countries exist"/>
			<property name="pathPlayer" value="{{Object:Single:Player}}scratch.objPlayer"/>
			<object type="AccessorGetCountry" name="objAccessors"><property name="pathOutput" value="{{Object:Single:Country}}scratch.objCountryFrom"/><property name="strCountry" value="{org}"/></object>
			<object type="AccessorGetCountry" name="objAccessors"><property name="pathOutput" value="{{Object:Single:Country}}scratch.objCountryTo"/><property name="strCountry" value="{tgt}"/></object>
			<object type="RuleDefExpression" name="objRules"><property name="expRession" value="exists({{Object:Single:Country}}scratch.objCountryFrom)"/></object>
			<object type="RuleDefExpression" name="objRules"><property name="expRession" value="exists({{Object:Single:Country}}scratch.objCountryTo)"/></object>
		</object>
	</object>
	<object type="CustomEffectDefActions" name="objEffects">
		<property name="strLabel" value="{org} embargoes {tgt}"/>
		<object type="ActSetTradeRelations" name="objActions"><property name="strPlayer" value="{org}"/><property name="strCountry" value="{tgt}"/><property name="eTradeRelations" value="TRADE_RELATIONS_EMBARGOED"/></object>
	</object>
	<object type="ArgumentList" name="objArgLists"><property name="strName" value="Display Data"/></object>
</object>"""


def create_embargo_event(scen, origin, target, turn=1):
    """Event: 'origin' embargoes trade with 'target' on turn 'turn' (only once; the player can lift it)."""
    countries = scen.countries()
    for c in (origin, target):
        if c not in countries:
            raise ValueError('no existe el país «%s»' % c)
    st = scen.s
    path, notes = _events_doc(scen)
    shared = next(o for o in st.docs[path].getroot().iter('object') if o.get('type') == 'MESharedData')
    turn = max(0, _ev()._int(turn, 'el turno'))
    label = _ev()._unique_label(scen, 'MOD_%sEmbargo%s_T%d' % (_ev()._a(origin), _ev()._a(target), turn))
    x = _ev()._x
    ev = ET.fromstring(EMBARGO_EVENT.format(label=label, org=x(origin), tgt=x(target), turn=turn, until=turn + 1))
    st.attach(ev, shared, path=path)
    notes.append('evento %s añadido (embargo de %s a %s en el turno %d)' % (label, origin, target, turn))
    return st.eid(ev), notes



def partisans_state(scen):
    sx = scen.all('Scenario', lambda f: f == 'scenario.xml')[0]
    return any(o.get('type') == 'SharedDataFileRef' and prop(o, 'fileSharedData') == 'sharedDataPartisans.xml' for o in objs(sx))


def set_partisans(scen, enable):
    """Enables/disables Partisans: registration of sharedDataPartisans.xml in scenario.xml
    (if the scenario lacks the file, it is copied from another that has it)."""
    st = scen.s
    sx = scen.all('Scenario', lambda f: f == 'scenario.xml')[0]
    refs = [o for o in objs(sx) if o.get('type') == 'SharedDataFileRef']
    cur = [o for o in refs if prop(o, 'fileSharedData') == 'sharedDataPartisans.xml']
    if not enable:
        for o in cur:
            st.remove(o)
        return ['Partisans desactivados (el archivo se conserva)'] if cur else ['ya estaban desactivados']
    if cur:
        return ['ya estaban activados']
    notes = []
    dst = os.path.join(scen.dir, 'sharedDataPartisans.xml')
    if not os.path.exists(dst):
        src = next((os.path.join(SCEN_ROOT, x, 'sharedDataPartisans.xml') for x in os.listdir(SCEN_ROOT)
                    if os.path.exists(os.path.join(SCEN_ROOT, x, 'sharedDataPartisans.xml'))), None)
        if src is None:
            raise ValueError('ningún escenario tiene sharedDataPartisans.xml para copiarlo')
        shutil.copy2(src, dst)
        notes.append('copiado sharedDataPartisans.xml desde %s' % os.path.basename(os.path.dirname(src)))
    nid = max(int(prop(o, 'nFileRefID', '0')) for o in refs) + 1 if refs else 1
    ref = ET.fromstring('<object type="SharedDataFileRef" name="objSharedDataFileRefs"><property name="nFileRefID" value="%d"/>'
                        '<property name="bScenario" value="true"/><property name="strFileLoadName" value="Shared Data - Partisans"/>'
                        '<property name="fileSharedData" value="sharedDataPartisans.xml"/></object>' % nid)
    st.attach(ref, sx, index=list(sx).index(refs[-1]) + 1 if refs else len(sx))
    notes.append('Partisans activados (registrado en scenario.xml)')
    return notes



# ---------------------------------------------------------------------------------------- new map regions
def region_sid(name):
    import unicodedata
    base = unicodedata.normalize('NFKD', name).encode('ascii', 'ignore').decode('ascii')
    return 'SID.Game.Region.Name.' + re.sub(r'[^A-Za-z0-9]', '', base)


def default_region_sid(name):
    """ID the game looks up for a region without sidName: each word capitalized, then letters and digits only
    (Gulf of St. Lawrence -> SID.Game.Region.Name.GulfOfStLawrence; matches all 852 such regions of Tutorial)."""
    return region_sid(re.sub(r'(^|\s)(\S)', lambda m: m.group(1) + m.group(2).upper(), name))


def parse_vec(v):
    try:
        x, y = [float(a) for a in (v or '').strip('[] ').split(',')[:2]]
        return x, y
    except ValueError:
        return None


def pack_of(scen):
    sx = scen.all('Scenario', lambda f: f == 'scenario.xml')
    disp = next((o for o in sx[0].iter('object') if o.get('type') == 'ScenarioDisplaySettings'), None) if sx else None
    return prop(disp, 'strMapName') if disp is not None else None


def scenarios_using(pack):
    """Escenarios (de SCEN_ROOT) cuyo scenario.xml usa el regionpack 'pack'."""
    out = []
    for s in scenarios():
        f = os.path.join(SCEN_ROOT, s, 'scenario.xml')
        m = re.search(r'name="strMapName" value="([^"]*)"', open(f, encoding='utf-8', errors='replace').read())
        if m and m.group(1) == pack:
            out.append(s)
    return out


def spaced_name(name):
    """Visible text for a region name written without spaces (MH2 / WorldMoreRegions names such as «BayOfBangkok»):
    «Bay of Bangkok». Names that already have spaces, or no inner capitals, are returned unchanged."""
    if not name or ' ' in name or not re.search(r'[a-z][A-Z]|[A-Z][A-Z][a-z]|[A-Za-z][0-9]', name):
        return name
    words = re.sub(r'(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])|(?<=[A-Za-z])(?=[0-9])', ' ', name).split(' ')
    return ' '.join(words[:1] + [{'Of': 'of', 'And': 'and', 'The': 'the'}.get(w, w) for w in words[1:]])


def set_region_string(scen, sid, text):
    """SID text in <escenario>/game/stringTable.xml (creates it and registers it in game/namespace.xml if missing).
    Through the Store like scenario_layers.set_string: nothing is written until «Guardar»; «Revertir» undoes it."""
    import scenario_layers
    st = scen.s
    game = os.path.abspath(os.path.join(scen.dir, 'game'))
    tp, ns = os.path.join(game, 'stringTable.xml'), os.path.join(game, 'namespace.xml')
    created = tp not in st.docs and not os.path.exists(tp)
    listed = (ns in st.docs or os.path.exists(ns)) and st.open(ns).getroot().find('stringTable') is not None
    added = scenario_layers.put_string(scen, sid, text)[1]
    notes = ['texto %s = %s' % (sid, text)] if added else []
    if created:
        notes.append('creado game/stringTable.xml')
    if not listed:
        notes.append('registrado stringTable.xml en game/namespace.xml')
    return notes


def _region_refs(scen, name):
    """References by name to a region: strRegions properties and NameRegionRefPair objects, plus a warning for those
    in shared ScenarioDefaults files (other scenarios use them: they are never changed)."""
    props, pairs, shared = [], [], 0
    ext = set(getattr(scen, 'external', []))
    for p in scen.paths:
        for el in scen.s.docs[p].getroot().iter():
            if el.tag == 'property' and el.get('name') == 'strRegions' and el.get('value') == name:
                hit = props
            elif el.tag == 'object' and el.get('type') == 'NameRegionRefPair' and prop(el, 'strRegion') == name:
                hit = pairs
            else:
                continue
            if p in ext:
                shared += 1
            else:
                hit.append(el)
    warn = ['AVISO: %d listas de regiones con %s están en archivos compartidos de ScenarioDefaults y no se cambian '
            '(los usan otros escenarios; guarda como escenario nuevo para tener tu propia copia)' % (shared, name)] if shared else []
    return props, pairs, warn


def add_new_region(scen, name, mother=None, fraction=None, owner=None, terrain=None, goes_to_new=None, population=None, text=None):
    """Registers a new map region in the scenario (does not save).
    mother:  region it comes from (subdivision): same owner, controller, terrain, culture, infrastructure;
             takes 'fraction' of the population; cities, producers and armies with goes_to_new(x, y) move to it;
             added next to the mother in the region lists (HistoricCountry, strRegions).
    owner:   (no mother: drawn on the sea) country it is assigned to; terrain 'terrain', 'population' inhabitants.
    text:    visible name (SID in game/stringTable.xml); defaults to 'name'."""
    st = scen.s
    land = {prop(r, 'strName'): r for r in scen.regions(sea=False)}
    if name in land:
        return ['%s: ya existía en el escenario' % name]
    notes = []
    sid = region_sid(name)
    if mother is not None:
        src = land.get(mother)
        if src is None:
            raise ValueError('%s: no existe la región madre %s en el escenario' % (name, mother))
        new = copy.deepcopy(src)
        for c in objs(new):
            new.remove(c)
        par = st.parent[src]
        st.attach(new, par, index=list(par).index(src) + 1)
        st.set_prop(new, 'strName', name)
        st.set_prop(new, 'sidName', sid)
        if terrain:
            st.set_prop(new, 'strTerrain', terrain)
        pop = prop(src, 'nPopulation')
        if pop and pop.isdigit():
            moved = int(round(int(pop) * float(fraction or 0)))
            st.set_prop(new, 'nPopulation', str(moved))
            st.set_prop(src, 'nPopulation', str(int(pop) - moved))
            if fraction:
                notes.append('población: %s hab. pasan a %s (%d %% del área); %s queda con %s' % (
                    moved, name, round(100 * float(fraction or 0)), mother, int(pop) - moved))
        if goes_to_new is not None:
            for c in objs(src):
                if c.get('type') in ('City', 'Producer'):
                    xy = parse_vec(prop(c, 'vecPosition'))
                    if xy and goes_to_new(*xy):
                        st.detach(c)
                        st.attach(c, new)
                        notes.append('%s %s pasa a %s' % ('ciudad' if c.get('type') == 'City' else 'productor', prop(c, 'strName'), name))
            for t in ('Army', 'AirForce'):
                for g in scen.all(t):
                    xy = parse_vec(prop(g, 'vecPosition'))
                    if prop(g, 'strRegion') == mother and xy and goes_to_new(*xy):
                        st.set_prop(g, 'strRegion', name)
                        notes.append('%s %s (%s) pasa a %s' % (t, prop(g, 'strName'), prop(g, 'strOwner'), name))
        props, pairs, warn = _region_refs(scen, mother)
        notes += warn
        for p in props:
            par = st.parent[p]
            el = ET.Element('property', {'name': 'strRegions', 'value': name})
            par.insert(list(par).index(p) + 1, el)
            st.parent[el] = par
            st.doc_of[el] = st.doc_of[par]
            st.touch(par, structural=True)
        for p in pairs:
            dup = copy.deepcopy(p)
            for q in dup:
                if q.tag == 'property' and q.get('name') == 'strRegion':
                    q.set('value', name)
            par = st.parent[p]
            st.attach(dup, par, index=list(par).index(p) + 1)
        if props or pairs:
            notes.append('añadida junto a %s en %d listas de regiones (países históricos, IA)' % (mother, len(props) + len(pairs)))
        owner_name = prop(src, 'strOwner')
    else:
        countries = scen.countries()
        if owner not in countries:
            raise ValueError('%s: el país %s no existe en el escenario' % (name, owner))
        c = countries[owner]
        own = [r for r in objs(c) if r.get('type') == 'Region']
        cult = Counter(prop(r, 'strCulture') for r in own if prop(r, 'strCulture')).most_common(1)
        if not cult:
            cult = Counter(prop(r, 'strCulture') for r in land.values() if prop(r, 'strCulture')).most_common(1)
        if not cult:        # scenario from scratch: the nation's first culture
            cs = next((k for k in objs(c) if k.get('type') == 'CultureSet'), None)
            first = next((prop(k, 'strCultureName') for k in objs(cs) if prop(k, 'strCultureName')), None) if cs is not None else None
            cult = [(first, 1)] if first else []
        new = ET.Element('object', {'type': 'Region', 'name': 'objGOs'})
        for k, v in (('strName', name), ('strOwner', owner), ('strController', owner), ('sidName', sid),
                     ('strTerrain', terrain or 'Plains'), ('nPopulation', str(int(population or 0))),
                     ('nTransInfrastructure', '1'), ('nFortification', '0'), ('strCulture', cult[0][0] if cult else '')):
            if v != '':
                ET.SubElement(new, 'property', {'name': k, 'value': v})
        kids = list(c)
        regs = [k for k, x in enumerate(kids) if x.tag == 'object' and x.get('type') == 'Region']
        if regs:
            idx = regs[-1] + 1
        else:
            idx = next((k for k, x in enumerate(kids) if x.tag == 'object'), len(kids))
        st.attach(new, c, path=st.doc_of[c], index=idx)
        notes.append('%s: %s, %s hab.' % (name, terrain or 'Plains', int(population or 0)))
        ext = set(getattr(scen, 'external', []))      # shared ScenarioDefaults data: not touched (used by other scenarios)
        hc = [h for h in scen.all('HistoricCountry') if prop(h, 'strCountry') == owner and st.doc_of.get(h) not in ext]
        for h in hc:
            pair = ET.Element('object', {'type': 'NameRegionRefPair', 'name': 'objNameRegionRefPairs'})
            ET.SubElement(pair, 'property', {'name': 'strRegion', 'value': name})
            st.attach(pair, h)
        if hc:
            notes.append('añadida al país histórico %s' % owner)
        owner_name = owner
    notes.insert(0, '%s registrada en country%s.xml' % (name, owner_name))
    notes += set_region_string(scen, sid, text or spaced_name(name))
    scen._opts = None
    return notes


def remove_new_region(scen, name, mother=None, fractions=None):
    """Undoes add_new_region: cities, producers, armies and population return to the mother; references are removed."""
    st = scen.s
    land = {prop(r, 'strName'): r for r in scen.regions(sea=False)}
    el = land.get(name)
    if el is None:
        sea = next((r for r in scen.regions(sea=True) if prop(r, 'strName') == name), None)
        if sea is None:
            return ['%s: no estaba en el escenario' % name]
        # sea region: fleets return to the mother and it is removed from waterWorld.xml
        for g in scen.all('Fleet'):
            if prop(g, 'strRegion') == name and mother:
                st.set_prop(g, 'strRegion', mother)
        st.remove(sea)
        return ['%s quitada de waterWorld.xml' % name]
    dst = land.get(mother) if mother else None
    if dst is not None:
        for c in objs(el):
            if c.get('type') in ('City', 'Producer'):
                st.detach(c)
                st.attach(c, dst)
                for k in ('strOwner', 'strController'):   # returns with the mother region's owner
                    st.set_prop(c, k, prop(dst, k))
        a, b = prop(el, 'nPopulation'), prop(dst, 'nPopulation')
        if fractions:
            # each source region recovers what it gave: if fraction f was taken, it now has R = P(1-f) -> gave R*f/(1-f)
            for m, f in fractions.items():
                r = land.get(m)
                cur = prop(r, 'nPopulation') if r is not None else None
                if cur and cur.isdigit() and 0 <= float(f) < 1:
                    st.set_prop(r, 'nPopulation', str(int(round(int(cur) / (1 - float(f))))))
        elif a and b and a.isdigit() and b.isdigit():
            st.set_prop(dst, 'nPopulation', str(int(a) + int(b)))
        for t in ('Army', 'AirForce', 'Fleet'):     # also the fleets docked in its ports
            for g in scen.all(t):
                if prop(g, 'strRegion') == name:
                    st.set_prop(g, 'strRegion', mother)
    props, pairs, warn = _region_refs(scen, name)
    for p in props:
        par = st.parent[p]
        par.remove(p)
        st.touch(par, structural=True)
    for p in pairs:
        st.remove(p)
    st.remove(el)
    scen._opts = None
    return ['%s quitada del escenario%s' % (name, ' (todo vuelve a %s)' % mother if dst is not None else '')] + warn



# «if the protected is attacked by the aggressor, the protector acts»: one event per turn with probability (war or embargo)
PROTECT_EVENT = """<object type="ScriptedEventDef" name="objScriptedEventDefs">
	<property name="strTypeLabel" value="{label}"/>
	<property name="pathPlayer" value="{{Object:Single:Player}}scratch.objPlayer"/>
	<object type="PlayerGenNames" name="objPlayerGen"><property name="strName" value="{prot}"/></object>
	<object type="TriggerEvalRandomChance" name="objTriggerEval">
		<property name="nPercentChance" value="{pct}"/>
		<object type="AccessorRuleSet" name="objConditions">
			<property name="strDebugLabel" value="{agg} is at war with {pro}"/>
			<property name="pathPlayer" value="{{Object:Single:Player}}scratch.objPlayer"/>
			<object type="AccessorGetCountry" name="objAccessors"><property name="pathOutput" value="{{Object:Single:Country}}scratch.objCountryProtector"/><property name="strCountry" value="{prot}"/></object>
			<object type="AccessorGetCountry" name="objAccessors"><property name="pathOutput" value="{{Object:Single:Country}}scratch.objCountryProtected"/><property name="strCountry" value="{pro}"/></object>
			<object type="AccessorGetCountry" name="objAccessors"><property name="pathOutput" value="{{Object:Single:Country}}scratch.objCountryAggressor"/><property name="strCountry" value="{agg}"/></object>
			<object type="RuleDefExpression" name="objRules"><property name="expRession" value="exists({{Object:Single:Country}}scratch.objCountryProtector)"/></object>
			<object type="RuleDefExpression" name="objRules"><property name="expRession" value="exists({{Object:Single:Country}}scratch.objCountryProtected)"/></object>
			<object type="RuleDefExpression" name="objRules"><property name="expRession" value="exists({{Object:Single:Country}}scratch.objCountryAggressor)"/></object>
			<object type="AccessorIsAtWar" name="objAccessors"><property name="pathOutput" value="{{bool:Single}}scratch.bProtectedAtWar"/><property name="nCountryID" inheritFrom="{{Object:Single:Country}}scratch.objCountryProtected.nCountryID"/><property name="nEnemyCountryID" inheritFrom="{{Object:Single:Country}}scratch.objCountryAggressor.nCountryID"/></object>
			<object type="RuleDefExpression" name="objRules"><property name="expRession" value="{{bool:Single}}scratch.bProtectedAtWar"/></object>
{extra}		</object>
	</object>
	<object type="CustomEffectDefActions" name="objEffects">
		<property name="strLabel" value="{effect_label}"/>
{action}
	</object>
	<object type="ArgumentList" name="objArgLists"><property name="strName" value="Display Data"/></object>
</object>"""

# passed to format() as an argument, not formatted itself: single braces («{{bool…}}» reached the XML and the game refused the file)
PROTECT_NOT_AT_WAR = """			<object type="AccessorIsAtWar" name="objAccessors"><property name="pathOutput" value="{bool:Single}scratch.bProtectorAtWar"/><property name="nCountryID" inheritFrom="{Object:Single:Country}scratch.objCountryProtector.nCountryID"/><property name="nEnemyCountryID" inheritFrom="{Object:Single:Country}scratch.objCountryAggressor.nCountryID"/></object>
			<object type="RuleDefExpression" name="objRules"><property name="expRession" value="!{bool:Single}scratch.bProtectorAtWar"/></object>
"""


def create_protection_event(scen, protector, protected, aggressor, action='war', pct=30):
    """Event: if 'aggressor' is at war with 'protected' and 'protector' not yet, each turn there is a 'pct' % chance that
    'protector' declares war on it (action 'war') or embargoes it (action 'embargo')."""
    countries = scen.countries()
    for c in (protector, protected, aggressor):
        if c not in countries:
            raise ValueError('no existe el país «%s»' % c)
    if len({protector, protected, aggressor}) < 3:
        raise ValueError('protector, protegido y agresor deben ser tres países distintos')
    if action not in ('war', 'embargo'):
        raise ValueError('la reacción es guerra o embargo')
    pct = max(1, min(100, _ev()._int(pct, 'la probabilidad')))
    x = _ev()._x
    if action == 'war':
        act = ('\t\t<object type="ActProposeDeclareWar" name="objActions"><property name="strPlayer" value="%s"/><property name="strFromCountry" value="%s"/>'
               '<property name="strToCountry" value="%s"/></object>' % (x(protector), x(protector), x(aggressor)))
        extra = PROTECT_NOT_AT_WAR
        eff = '%s declares war on %s (protecting %s)' % (protector, aggressor, protected)
    else:
        act = ('\t\t<object type="ActSetTradeRelations" name="objActions"><property name="strPlayer" value="%s"/><property name="strCountry" value="%s"/>'
               '<property name="eTradeRelations" value="TRADE_RELATIONS_EMBARGOED"/></object>' % (x(protector), x(aggressor)))   # strPlayer: who embargoes
        extra = ''
        eff = '%s embargoes %s (protecting %s)' % (protector, aggressor, protected)
    st = scen.s
    path, notes = _events_doc(scen)
    shared = next(o for o in st.docs[path].getroot().iter('object') if o.get('type') == 'MESharedData')
    w = _ev()._a      # ASCII labels: console.exe cannot type other characters
    label = _ev()._unique_label(scen, 'MOD_%sProtects%sFrom%s_%s' % (w(protector), w(protected), w(aggressor), action))
    ev = ET.fromstring(PROTECT_EVENT.format(label=label, prot=x(protector), pro=x(protected), agg=x(aggressor), pct=pct, extra=extra,
                                            effect_label=x(eff), action=act))
    st.attach(ev, shared, path=path)
    notes.append('evento %s añadido: si %s ataca a %s, %s %s (%d %% por turno)' % (
        label, aggressor, protected, protector, 'le declara la guerra' if action == 'war' else 'le embarga', pct))
    return st.eid(ev), notes
