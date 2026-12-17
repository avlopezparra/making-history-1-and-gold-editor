// Editors' language (Spanish / English). Translates interface texts on the fly:
// static texts, titles (tooltips), placeholders and whatever gets added to the page (MutationObserver).
// Texts not in the dictionary stay in Spanish.
(() => {
  const EN = {
    'Editor de escenarios': 'Scenario editor', 'Editor de escenarios · Making History': 'Scenario editor · Making History',
    'Editor de regiones · Making History': 'Region editor · Making History', 'Imágenes del escenario · Making History': 'Scenario images · Making History',
    'Editor de escenarios (como ed.exe)': 'Scenario editor (like ed.exe)', 'Editor de escenarios ↗': 'Scenario editor ↗', 'Editor de mapa ↗': 'Map editor ↗',
    'Abrir escenario…': 'Open scenario…', 'Abrir archivo…': 'Open file…', 'Abrir archivo': 'Open file', 'Guardar escenario': 'Save scenario',
    'Revertir': 'Revert', 'Validar': 'Validate', 'Validación': 'Validation', 'Nueva guerra…': 'New war…', 'Convertir…': 'Convert…', 'Convertir': 'Convert',
    'Convertir escenario': 'Convert scenario', 'Inclinar mapa 3D': 'Tilt 3D map', 'Partisans': 'Partisans', 'regionpack': 'regionpack',
    'Editar objeto': 'Edit object', 'Mapa': 'Map', 'Filtrar…': 'Filter…', 'Aplicar': 'Apply', 'Revertir objeto': 'Revert object',
    'Duplicar': 'Duplicate', 'Quitar': 'Remove', 'Abrir': 'Open', 'Cerrar': 'Close', 'Cancelar': 'Cancel', 'Aceptar': 'OK', 'Guardar': 'Save',
    'Contenido': 'Contents', 'Ubicación (región)': 'Location (region)', '↳ texto visible': '↳ visible text', '(sin texto)': '(no text)',
    'todo guardado': 'all saved', 'Capa': 'Layer', 'clic modifica': 'click edits', 'Ciudades': 'Cities', 'Recursos': 'Resources',
    'Ejércitos': 'Armies', 'Aviación': 'Air forces', 'Flotas': 'Fleets', 'Propiedad (nación)': 'Ownership (nation)',
    'Regiones históricas': 'Historic regions', 'Etnia (cultura)': 'Ethnicity (culture)', 'Tipo de región (terreno)': 'Region type (terrain)',
    'Ideología (gobierno)': 'Ideology (government)', 'Colonias': 'Colonies', 'Marcar como colonia': 'Mark as colony', 'Quitar colonia': 'Remove colony', 'Bandos': 'Sides', 'Alianzas': 'Alliances', 'Guerras': 'Wars', '(solo ver)': '(view only)',
    '(todas las guerras)': '(all wars)', 'Nueva guerra por fecha': 'New war by date', 'Atacante': 'Attacker', 'Objetivo': 'Target',
    'Fecha (MM/DD/AAAA)': 'Date (MM/DD/YYYY)', 'Probabilidad por turno (%)': 'Chance per turn (%)', 'Crear evento': 'Create event',
    'Destino': 'Target game', 'Carpeta nueva (en scenarios del destino)': 'New folder (in the target scenarios)', 'Qué fusionar': 'What to merge',
    'Colores': 'Colors', 'Infraestructura (TransportationLevel)': 'Infrastructure (TransportationLevel)', 'Investigación nueva': 'New research',
    'Evento de partisanos de MH1': 'MH1 partisan event', 'Guardar: archivos compartidos por defecto': 'Save: shared default files',
    'Sustituir los defaults': 'Replace the defaults', 'Guardar como escenario nuevo': 'Save as a new scenario',
    'Nombre de la carpeta nueva': 'New folder name', 'Surrendered': 'Surrendered', 'Países jugables (menú de inicio)': 'Playable countries (start menu)',
    'Aplicar países jugables': 'Apply playable countries', 'Filtrar países…': 'Filter countries…',
    'Editar regiones históricas en el mapa': 'Edit historic regions on the map', 'Asignarle regiones en el mapa': 'Assign regions on the map',
    'Nombre visible': 'Display name', 'Descripción': 'Description', 'Versión': 'Version', 'Tipo de escenario': 'Scenario type',
    'Año de inicio': 'Start year', 'Mes de inicio': 'Start month', 'Día de inicio': 'Start day', 'Año de fin': 'End year', 'Mes de fin': 'End month',
    'Día de fin': 'End day', 'Fecha de inicio': 'Start date', 'Fecha de fin': 'End date', 'Comparación histórica (texto al final)': 'Historical comparison (end text)',
    'Orden en la lista de escenarios': 'Order in the scenario list', 'Duración del turno': 'Turn length', 'Duración (turnos)': 'Length (turns)',
    'Propietario': 'Owner', 'Controlador': 'Controller', 'Nombre': 'Name', 'Tipo': 'Type', 'Capital': 'Capital', 'Gobierno': 'Government',
    'Ubicación': 'Location', 'Recurso': 'Resource', 'Miembros': 'Members', 'Defensor': 'Defender', 'Exportador': 'Exporter', 'Importador': 'Importer',
    'De': 'From', 'A': 'To', 'Estado': 'State', 'Posición': 'Position', 'Agresividad': 'Aggressiveness', 'Color': 'Color', 'No jugable': 'Not playable',
    'Con': 'With', 'Valor': 'Value', 'Regiones': 'Regions', 'Archivo': 'File', 'Unidades': 'Units', 'Nivel': 'Level', 'Coste': 'Cost',
    'Mantenimiento': 'Maintenance', 'Rama': 'Branch', 'Objeto': 'Object', 'Liberable': 'Liberable', 'Históricas': 'Historic', 'País': 'Country',
    'Evento': 'Event', 'Desde': 'From', '% por turno': '% per turn', 'Acciones': 'Actions',
    // editor de regiones
    'Modo': 'Mode', 'Ver / propiedad': 'View / ownership', 'Editar forma': 'Edit shape', 'Propiedad': 'Ownership', 'Seleccionar': 'Select',
    'Pintar propiedad': 'Paint ownership', 'Edición': 'Editing', 'Área': 'Area', 'Historial': 'History', 'Mover': 'Move', 'Insertar': 'Insert',
    'Borrar': 'Delete', 'Dibujar': 'Draw', 'Recortar': 'Cut', 'Rellenar': 'Fill', 'Pintar': 'Paint', 'Nueva región': 'New region',
    'Deshacer': 'Undo', 'Rehacer': 'Redo', 'Descartar': 'Discard', 'Instalar': 'Install', 'Escenario': 'Scenario', 'Escenarios': 'Scenarios',
    'Colorear': 'Color', 'por región': 'by region', 'por país': 'by country', 'Juego': 'Game', 'Regionpack': 'Regionpack', 'Centro': 'Center',
    'Opciones': 'Options', 'Topología': 'Topology', 'Cambios sin guardar': 'Unsaved changes', 'Informe': 'Report', 'Buscar región…': 'Search region…',
    'Acerca el mapa y haz clic en una región.': 'Zoom in and click a region.', 'Changelog del regionpack': 'Regionpack changelog',
    'Registrar': 'Register', '(elige escenario)': '(choose a scenario)', 'Solo tierra (no quitar mar)': 'Land only (keep the sea)',
    'Rellenar huecos al dibujar/pintar': 'Fill holes when drawing/painting', 'Repintar fronteras en la textura al guardar': 'Repaint borders on the texture when saving',
    'Todos los vértices (modificar sin seleccionar)': 'All vertices (edit without selecting)', '¿Dónde guardar los cambios del mapa?': 'Where to save the map changes?',
    'Solo se pregunta una vez por proyecto.': 'Asked only once per project.', 'En un regionpack nuevo (copia del actual):': 'In a new regionpack (copy of the current one):',
    'Escenarios que pasarán a usar el regionpack nuevo:': 'Scenarios that will use the new regionpack:', 'Crear una región nueva': 'Create a new region',
    'Añadir el área a una región existente:': 'Add the area to an existing region:', 'Terreno del mapa': 'Map terrain',
    // imagenes
    'Imágenes del escenario': 'Scenario images', 'Título y botones': 'Title and buttons', 'Banderas y escarapelas': 'Flags and roundels',
    'Iconos de unidades y productos': 'Unit and product icons', 'Vista previa': 'Preview', 'Bandera': 'Flag', 'Escarapela / emblema': 'Roundel / emblem',
    'Foto del líder': 'Leader photo', 'Descargar PNG': 'Download PNG', 'Escribir en el escenario…': 'Write to scenario…', 'Escribir archivos…': 'Write files…',
    'Escribir…': 'Write…', 'Imagen': 'Image', 'Fondo': 'Background', 'Zoom': 'Zoom', 'Capas': 'Layers', '+ Imagen': '+ Image', '+ Texto': '+ Text', '+ Relleno': '+ Fill',
    'Volver': 'Back', 'Medida': 'Size', 'Margen': 'Margin', 'Ajuste': 'Fit', 'Forma': 'Shape', 'Círculo': 'Circle', 'Cuadrado': 'Square', 'Escudo': 'Shield',
  };
  const PATTERNS = [
    [/^¿Cambiar el nombre interno de (.+?) a (.+?) en todo el escenario\?$/, 'Change the internal name of $1 to $2 throughout the scenario?'],
    [/^Sus archivos se renombran al guardar\.$/, 'Its files are renamed when saving.'],
    [/^(\d+) de (\d+)$/, '$1 of $2'], [/^(\d+) archivo\(s\) sin guardar$/, '$1 unsaved file(s)'],
    [/^(\d+) regiones históricas de (.+)\. Clic: añadir \/ quitar\.$/, '$1 historic regions of $2. Click: add / remove.'],
    [/^(\d+) regiones con cultura (.+)\. Clic: .*$/, '$1 regions with culture $2. Click: assign it to the region.'],
    [/^(\d+) regiones con terreno (.+)\. Clic: .*$/, '$1 regions with terrain $2. Click: assign it to the region.'],
    [/^(\d+) regiones · zoom (\d+)$/, '$1 regions · zoom $2'], [/^Cargando regiones…$/, 'Loading regions…'], [/^Cargando…$/, 'Loading…'],
    [/^Comportamiento de la IA de (.+)$/, 'AI behaviour of $1'],
    [/^(\d+) regiones · (\d+) históricas(:.*)?$/, (m, a, b, c) => `${a} regions · ${b} historic${c || ''}`],
    [/^Posición (\S*) · agresividad (\S*) · postura militar (\S*) · implicación internacional (\S*)$/,
      'Position $1 · aggressiveness $2 · military posture $3 · international involvement $4'],
    [/^(\d+) regiones (con cultura|con terreno|de países con gobierno)$/, (m, n, w) =>
      n + ' regions ' + { 'con cultura': 'with culture', 'con terreno': 'with terrain', 'de países con gobierno': 'of countries with government' }[w]],
    [/^(\d+) seleccionad[ao]s$/, '$1 selected'], [/^Capa: (.*)$/, (m, x) => 'Layer: ' + (EN[x] || x)],
    [/^(\S+) · TGA (\d+) bits · (RLE|sin comprimir) · origen (arriba|abajo)(?: · zona visible (\S+) en (\(.+\)))?$/, (m, sz, b, c, o, vz, at) =>
      `${sz} · TGA ${b} bits · ${c === 'RLE' ? 'RLE' : 'uncompressed'} · origin ${o === 'arriba' ? 'top' : 'bottom'}` + (vz ? ` · visible area ${vz} at ${at}` : '')], [/^Vecinos: (.*)$/, 'Neighbours: $1'],
    [/^(.+?)( \(controla (.+?)\))?( · .*?)?( · ([\d.]+) hab\.)$/, (m, a, c, ctl, ter, p, n) =>
      a + (c ? ` (controlled by ${ctl})` : '') + (ter || '') + ` · ${n.replace(/\./g, ',')} inh.`], [/^Ver «(.+)» en el mapa( ↗)?$/, 'Show «$1» on the map$2'],
    [/^mín\. (.*)$/, 'min. $1'], [/^no: (.+)$/, (m, r) => 'no: ' + tr(r)],
    [/^Eventos con fecha y probabilidad \((\d+)\)$/, 'Dated events and their chance ($1)'],
  ];
  const lang = () => { try { return localStorage.getItem('mh-lang') || 'es'; } catch (e) { return 'es'; } };
  // full dictionary (i18n_en.json, generated with tools/i18n_extract.py): interface texts and server messages
  let PHRASE_RE = null, PHRASES = {}, SHAPES = [];
  // a language other than English (Russian…): the dictionary and patterns above are English; everything comes from i18n_<lang>.json
  const L = lang(), TR = L !== 'es';
  if (TR && L !== 'en') { for (const k in EN) delete EN[k]; PATTERNS.length = 0; }
  // the server builds some texts in its own language (idioma.json): tell it this page's one before the first request
  // (localStorage is per origin, so another port or 127.0.0.1 vs localhost may have left a different one); unset = leave it
  try {
    if (localStorage.getItem('mh-lang')) {
      const x = new XMLHttpRequest(); x.open('POST', '/api/lang', false); x.setRequestHeader('Content-Type', 'application/json');
      if (window.MH_TOKEN) x.setRequestHeader('X-MH-Token', window.MH_TOKEN);   // POSTs need the page token (editor_server TOKEN_JS)
      x.send(JSON.stringify({ lang: L }));
    }
  } catch (e) {}
  if (TR) {
    try {
      const x = new XMLHttpRequest(); x.open('GET', '/i18n_' + L + '.json', false); x.send();
      if (x.status === 200) {
        const ext = JSON.parse(x.responseText);
        const isShape = k => k.includes('{}');
        for (const [k, v] of Object.entries(ext)) if (v && !isShape(k) && !(k in EN)) EN[k] = v;
        // phrases (three or more words) also replaced inside texts with variable data;
        // with fewer words you'd get mixes («vuelve a the region»)
        const keys = Object.keys(ext).filter(k => ext[k] && !isShape(k) && k.trim().split(/\s+/).length >= 3).sort((a, b) => b.length - a.length);
        keys.forEach(k => { PHRASES[k] = ext[k]; });
        const escRe = s => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
        // word boundary only where the phrase starts/ends with a letter or digit («(texto)» or «texto:» also match)
        const W = /[\p{L}\p{N}]/u;
        // a key starting in lower case also matches with a capital first letter (sentence start: «La región de la capital (X) …»)
        const first = c => (c !== c.toUpperCase() && c.toUpperCase().length === 1 ? '[' + c + c.toUpperCase() + ']' : escRe(c));
        const bound = k => (W.test(k[0]) ? '(?<![\\p{L}\\p{N}])' : '') + first(k[0]) + escRe(k.slice(1)) + (W.test(k[k.length - 1]) ? '(?![\\p{L}\\p{N}])' : '');
        if (keys.length) PHRASE_RE = new RegExp(keys.map(bound).join('|'), 'gu');
        // phrases with «{}» slots for data, like SHAPES in scenario_i18n.py («Ciudad {} creada en {}» -> «City {} created in {}»;
        // in the translation, {1} {2}… if the order changes). Those with more fixed text first, and those starting and ending in fixed text
        // before those with a slot at one end. [longest fixed piece (quick filter), expression, translation]
        const fixed = k => k.replace(/\{\}/g, '').length, ends = k => k.startsWith('{}') + k.endsWith('{}');
        // number-only phrases («2 de 2»): as a {} shape they would also catch names like «Costa de Marfil»
        const NUM = { '{} de {}': /^(\d+) de (\d+)$/ };
        if (L !== 'en') for (const k in NUM) if (ext[k]) PATTERNS.push([NUM[k], (m, ...g) => { let i = 0; return ext[k].replace(/\{\}/g, () => g[i++]); }]);
        SHAPES = Object.keys(ext).filter(k => ext[k] && isShape(k) && !NUM[k]).sort((a, b) => ends(a) - ends(b) || fixed(b) - fixed(a))
          .map(k => [k.split('{}').reduce((a, b) => (b.length > a.length ? b : a), ''), new RegExp('^' + k.split('{}').map(escRe).join('(.*?)') + '$', 's'), ext[k],   // an empty slot is fine (`${x ? ' (…)' : ''}`)
            ends(k) === 2 ? fixed(k) : 0]);
      }
    } catch (e) {}
  }
  // a whole text (spaces already normalized): exact, with final punctuation, patterns or phrase with slots; null if none
  const whole = (t, shapes = true) => {
    if (EN[t]) return EN[t];
    const m = t.match(/^(.+?)( [▲▼+↗]|[.:…]+)$/);   // sortable headers, addable fields, links, final period
    if (m && EN[m[1]]) return EN[m[1]] + m[2];
    const b = t.match(/^([•·→–—-] )(.+)$/);        // list items in warnings («• Región X: …»)
    if (b) { const q = whole(b[2], shapes); if (q != null) return b[1] + q; }
    const nb = t.match(/^(\d+ · )(.+)$/);         // value and its word («300 · malas», Diplomacy tab)
    if (nb) { const q = whole(nb[2], shapes); if (q != null) return nb[1] + q; }
    for (const [re, to] of PATTERNS) if (re.test(t)) return t.replace(re, to);
    if (shapes) for (const [needle, re, to, loose] of SHAPES) {
      if (!t.includes(needle)) continue;
      const g = t.match(re); if (!g) continue;
      // with slots at both ends («{} regiones {}»), yields if known phrases cover more text («Faltan regiones del mapa: …»)
      if (loose && (loose < t.length / 4 || (PHRASE_RE && (t.match(PHRASE_RE) || []).join('').length > loose))) continue;
      const v = g.slice(1).map(x => tr(x)); let i = 0;       // the data is translated in turn («histórica de X»)
      return to.replace(/\{(\d*)\}/g, (_, n) => (n ? v[n - 1] : v[i++]) ?? '');
    }
    return null;
  };
  // unambiguous single words left between already translated pieces («. Clic: …», «… Falta «Guardar».»)
  const words = x => x.replace(/(?<![\p{L}])Clic(?![\p{L}])/gu, 'Click').replace(/Falta «Guardar»\.?/g, 'Remember to «Save».')
    .replace(/\(desde ([^()]+)\)/g, '(from $1)').replace(/\(controla ([^()]+)\)/g, '(controlled by $1)');   // inside lists («A (desde B), C»)
  const lowFirst = k => k[0].toLowerCase() + k.slice(1), capFirst = v => v[0].toUpperCase() + v.slice(1);
  const phrases = x => (PHRASE_RE ? x.replace(PHRASE_RE, k => PHRASES[k] || (PHRASES[lowFirst(k)] ? capFirst(PHRASES[lowFirst(k)]) : k)) : x);
  const tr = s => {
    if (!s) return s;
    const t0 = s.trim(); if (!t0) return s;
    // Server reports combine a header with errors that have their own translation.
    const errorPrefix = t0.match(/^(No se guardó|Error):\s*([\s\S]+)$/);
    if (errorPrefix) {
      const heading = errorPrefix[1] === 'No se guardó' ? 'Not saved' : 'Error';
      const details = errorPrefix[2].split('\n').map(line => tr(line)).join('\n');
      // if the detail has no own translation, take the normal path: some dictionary entries include the header
      if (details !== errorPrefix[2]) return s.replace(t0, () => heading + ': ' + details);
    }
    const t = t0.replace(/\s+/g, ' ');            // texts split over several lines in the HTML
    // several sentences or lines ('…' + x + '…', warnings with lists): each on its own, with its line breaks; sentences with
    // slots are tried per sentence before the whole text (a slot would swallow the following sentences)
    const multi = /[.?!…]\s|\n/.test(t0);
    let r = whole(t, !multi);
    if (r == null && multi) {
      // consecutive sentences without their own translation are joined before trying single sentences (some span two sentences)
      let hit = false, out = '', buf = '';
      const flush = () => { if (buf) { const a = phrases(buf), c = buf.replace(/\s+/g, ' '); out += a !== buf || !PHRASE_RE ? a : phrases(c) !== c ? phrases(c) : buf; } buf = ''; };
      for (const p of t0.split(/(\s*\n\s*|(?<=[.?!…])\s+)/)) {
        const q = p.trim() ? whole(p.replace(/\s+/g, ' ')) : null;
        if (q != null) { flush(); out += q; hit = true; } else buf += p;
      }
      flush();
      r = hit ? out : whole(t);
    }
    if (r == null) r = phrases(t);
    return s.replace(t0, words(r));
  };
  window.mhTr = s => (TR ? tr(s) : s);   // for texts set without going through the observed DOM
  // server notes shown in one text: each translated on its own before joining («a; b. Falta «Guardar».» as one text matches
  // no whole sentence of the dictionary, and a note of two sentences is split before its own entry is tried)
  window.mhNotes = (notes, sep = '; ') => (notes || []).map(n => (n == null ? '' : window.mhTr(String(n)))).join(sep);   // null/undefined -> '' as Array.join
  // in-page dialog with several (translated) buttons, shared by every page: [[value, label, primary], ...] -> value or null.
  // Used instead of an OK-only alert when the editor can offer the fix itself.
  window.mhChoice = (msg, buttons) => {
    const d = document.createElement('dialog');
    d.style.cssText = 'border:1px solid var(--line,#888);border-radius:10px;background:var(--panel,#fff);color:var(--ink,#111);max-width:560px';
    d.innerHTML = '<div style="white-space:pre-wrap;margin-bottom:12px"></div><div style="display:flex;gap:8px;justify-content:flex-end;flex-wrap:wrap"></div>';
    d.firstChild.textContent = window.mhTr(msg);
    document.body.appendChild(d);
    return new Promise(res => {
      const finish = v => { if (d.open) d.close(); d.remove(); res(v); };
      for (const [v, label, primary] of buttons) {
        const b = document.createElement('button'); b.type = 'button'; b.textContent = window.mhTr(label);
        if (primary) b.style.cssText = 'background:#0ea5e9;color:#fff;border:0;border-radius:6px;padding:5px 12px';
        b.onclick = () => finish(v); d.lastChild.appendChild(b);
      }
      d.addEventListener('cancel', () => finish(null));
      d.showModal();
    });
  };
  if (TR) {   // browser dialogs (confirm / alert / prompt)
    const c = window.confirm.bind(window), a = window.alert.bind(window), p = window.prompt.bind(window);
    window.confirm = m => c(tr(String(m ?? '')));
    window.alert = m => a(tr(String(m ?? '')));
    window.prompt = (m, d) => p(tr(String(m ?? '')), d);
  }
  function walk(root) {
    if (!TR) return;
    const it = document.createTreeWalker(root, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
    let n = root;
    while (n) {
      if (n.nodeType === 3) { const p = n.parentNode; if (p && !/^(SCRIPT|STYLE|TEXTAREA)$/.test(p.nodeName)) { const v = tr(n.nodeValue); if (v !== n.nodeValue) n.nodeValue = v; } }
      else if (n.nodeType === 1) {
        for (const a of ['title', 'placeholder']) { const v = n.getAttribute && n.getAttribute(a); if (v) { const w = tr(v); if (w !== v) n.setAttribute(a, w); } }
        if (n.nodeName === 'OPTION') { const v = tr(n.textContent); if (v !== n.textContent) n.textContent = v; }
      }
      n = it.nextNode();
    }
  }
  // ---- dark mode: system default; if the user changes it, it is remembered (mh-theme = light | dark).
  // The page's @media (prefers-color-scheme: dark) rules move to an own <style> toggled without reloading
  // (recargar el editor de escenarios descarta lo no guardado).
  const DARKQ = window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null;
  let darkStyle = null;
  const themePref = () => { try { return localStorage.getItem('mh-theme'); } catch (e) { return null; } };
  const isDark = () => (themePref() || (DARKQ && DARKQ.matches ? 'dark' : 'light')) === 'dark';
  function captureDark() {
    if (darkStyle) return;
    let css = '';
    for (const sh of [...document.styleSheets]) {
      let rules; try { rules = sh.cssRules; } catch (e) { continue; }
      for (let i = rules.length - 1; i >= 0; i--) {
        const r = rules[i];
        if (r.media && /prefers-color-scheme:\s*dark/.test(r.media.mediaText)) { css = [...r.cssRules].map(x => x.cssText).join('\n') + '\n' + css; sh.deleteRule(i); }
      }
    }
    darkStyle = document.createElement('style'); darkStyle.id = 'mhDarkTheme'; darkStyle.textContent = css;
    document.head.appendChild(darkStyle);
  }
  function applyTheme() {
    captureDark();
    const d = isDark(); darkStyle.disabled = !d;
    document.documentElement.style.colorScheme = d ? 'dark' : 'light';
    document.documentElement.dataset.theme = d ? 'dark' : 'light';
    for (const b of document.querySelectorAll('.mhThemeBtn')) { b.textContent = d ? '☀' : '☾'; b.title = window.mhTr(d ? 'Modo claro' : 'Modo oscuro'); }
  }
  window.MH_APPLY_THEME = applyTheme;
  if (DARKQ && DARKQ.addEventListener) DARKQ.addEventListener('change', () => { if (!themePref()) applyTheme(); });
  function themeToggle(after) {
    const b = document.createElement('button'); b.type = 'button'; b.className = 'mhThemeBtn';
    b.style.cssText = 'margin-left:6px;min-width:30px;font-size:15px;line-height:1;cursor:pointer';
    b.onclick = () => {
      try { localStorage.setItem('mh-theme', isDark() ? 'light' : 'dark'); } catch (e) {}
      applyTheme();
      for (const f of document.querySelectorAll('iframe')) { try { f.contentWindow.MH_APPLY_THEME && f.contentWindow.MH_APPLY_THEME(); } catch (e) {} }
      try { if (parent !== window && parent.MH_APPLY_THEME) parent.MH_APPLY_THEME(); } catch (e) {}
    };
    after.after(b); applyTheme();
  }
  try { applyTheme(); } catch (e) {}      // as soon as it loads (the <head> stylesheets are already there)
  function selector() {
    const sel = document.createElement('select');
    sel.title = 'Idioma del editor / Editor language';
    sel.innerHTML = '<option value="es">Español</option><option value="en">English</option><option value="ru">Русский</option>';
    sel.value = lang();
    sel.onchange = async () => {
      try { localStorage.setItem('mh-lang', sel.value); } catch (e) {}
      try { await fetch('/api/lang', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ lang: sel.value }) }); } catch (e) {}
      location.reload();
    };
    const bar = document.getElementById('bar');
    const langSlot = document.getElementById('langSlot');     // page's own slot (regions editor: to the right of Créditos and Fondo)
    if (langSlot) langSlot.appendChild(sel); else if (bar) { sel.style.marginLeft = 'auto'; bar.appendChild(sel); }
    if (bar) {
      const slot = document.getElementById('creditsSlot');
      (slot || bar).appendChild(credits());
      // editor de regiones (#creditsSlot): Discord, debajo GameBanana y debajo Actualizaciones; en el de escenarios, en fila: GameBanana · Discord · Actualizaciones
      const box = document.createElement('span');
      box.style.cssText = slot ? 'display:flex;flex-direction:column;gap:2px;margin-left:6px' : 'display:inline-flex;flex-wrap:wrap;gap:6px;align-items:center';
      if (slot) box.append(discord(), hub(), updBtn()); else box.append(hub(), discord(), updBtn());
      (slot || bar).appendChild(box);
      if (slot) {     // the three stacked no taller than the bar's «Ver / propiedad» button
        const fit = () => {
          const ref = document.getElementById('viewBtn') || document.querySelector('.tool'); if (!ref || !ref.offsetHeight) return;
          box.style.height = ref.offsetHeight + 'px'; box.style.gap = '1px';
          for (const a of box.children) Object.assign(a.style, { flex: '1 1 0', minHeight: '0', display: 'flex', alignItems: 'center', justifyContent: 'center',
            padding: '0 8px', fontSize: '10px', lineHeight: '1', borderRadius: '4px', overflow: 'hidden' });
        };
        requestAnimationFrame(fit); [300, 1000, 3000].forEach(t => setTimeout(fit, t)); window.addEventListener('resize', fit);
      }
      themeToggle(sel);
      setTimeout(() => checkUpdates(false), 1500);
    }   // #creditsSlot: page's own slot (e.g. next to Topología)
    else { Object.assign(sel.style, { position: 'fixed', right: '8px', bottom: '8px', zIndex: 9999 }); document.body.appendChild(sel); }
  }
  // credits, Discord (news and updates) and where to report bugs
  const VERSION = '4.4';
  const DISCORD = 'https://discord.com/invite/gFJyCjWEnr', BUGS = 'alopezcl@protonmail.com',
    UPDATES = 'https://github.com/avlopezparra/making-history-1-and-gold-editor/releases/', HUB = 'https://gamebanana.com/games/6530';
  // separate «Join Discord» button, in Discord purple
  const pill = (txt, bg, fg) => { const a = document.createElement('a'); a.textContent = txt;
    a.style.cssText = `background:${bg};color:${fg};border-radius:6px;padding:3px 9px;font:600 11px system-ui,sans-serif;text-decoration:none;white-space:nowrap;cursor:pointer;text-align:center`; return a; };
  function hub() {      // GameBanana, en amarillo
    const en = lang() === 'en', a = pill('GameBanana Hub', '#FFD43B', '#1d1d1f');
    a.href = HUB; a.target = '_blank'; a.rel = 'noopener'; a.title = en ? 'Upload and download regionpacks and scenarios' : 'Sube y descarga regionpacks y escenarios'; return a;
  }
  function updBtn() {
    const en = lang() === 'en', a = pill(en ? 'Check for updates' : 'Buscar actualización', '#2f6f3e', '#fff');
    a.href = '#'; a.onclick = e => { e.preventDefault(); checkUpdates(true); }; return a;
  }
  // updates: latest release on GitHub; notice once per version («no volver a mostrar»)
  const newer = (a, b) => { const p = x => String(x).replace(/^v/i, '').split('.').map(n => parseInt(n, 10) || 0);
    const x = p(a), y = p(b); for (let i = 0; i < Math.max(x.length, y.length); i++) { if ((x[i] || 0) !== (y[i] || 0)) return (x[i] || 0) > (y[i] || 0); } return false; };
  async function checkUpdates(manual) {
    const en = lang() === 'en';
    if (!manual) { try { const last = +localStorage.getItem('mh-upd-checked') || 0; if (Date.now() - last < 864e5) return; localStorage.setItem('mh-upd-checked', Date.now()); } catch (e) {} }
    let rel = null;
    if (manual || navigator.onLine !== false)          // offline: no request at all; otherwise give up after 5 s
      try { rel = await (await fetch('https://api.github.com/repos/avlopezparra/making-history-1-and-gold-editor/releases/latest', { signal: AbortSignal.timeout(5000) })).json(); } catch (e) { rel = null; }
    const tag = rel && rel.tag_name;
    if (!tag) { if (manual) alert(en ? 'Could not check for updates (no connection or no releases yet).' : 'No se pudo buscar actualizaciones (sin conexión o aún no hay versiones publicadas).'); return; }
    if (!newer(tag, VERSION)) { if (manual) alert((en ? 'You have the latest version (' : 'Tienes la última versión (') + VERSION + ').'); return; }
    let skip = ''; try { skip = localStorage.getItem('mh-upd-skip') || ''; } catch (e) {}
    if (!manual && skip === tag) return;
    let d = document.getElementById('mhUpd');
    if (!d) { d = document.createElement('dialog'); d.id = 'mhUpd'; d.style.cssText = 'border:1px solid #888;border-radius:10px;max-width:420px;font:14px system-ui,sans-serif;background:var(--panel,#fff);color:var(--ink,#111)'; document.body.appendChild(d); }
    d.innerHTML = `<h3 style="margin-top:0">${en ? 'New version available' : 'Hay una versión nueva'}: ${tag}</h3>
      <p>${en ? 'You have' : 'Tienes la'} ${VERSION}. <a href="${UPDATES}" target="_blank" rel="noopener">${en ? 'Download it on GitHub' : 'Descárgala en GitHub'}</a></p>
      <label><input type="checkbox" id="mhUpdSkip"> ${en ? "Don't show again for this version" : 'No volver a mostrar para esta versión'}</label>
      <form method="dialog" style="text-align:right;margin-top:10px"><button>${en ? 'Close' : 'Cerrar'}</button></form>`;
    d.onclose = () => { if (d.querySelector('#mhUpdSkip').checked) try { localStorage.setItem('mh-upd-skip', tag); } catch (e) {} };
    d.showModal();
  }
  function discord() {
    const en = lang() === 'en', a = document.createElement('a');
    a.href = DISCORD; a.target = '_blank'; a.rel = 'noopener'; a.textContent = en ? 'Join Discord' : 'Únete al Discord';
    a.title = en ? 'Community, news and updates' : 'Comunidad, novedades y actualizaciones';
    a.style.cssText = 'background:#5865F2;color:#fff;border-radius:6px;padding:4px 10px;font:600 12px system-ui,sans-serif;text-decoration:none;align-self:stretch;text-align:center;white-space:nowrap';
    return a;
  }
  function credits() {
    const en = lang() === 'en', b = document.createElement('button');
    b.type = 'button'; b.textContent = en ? 'Credits / contact' : 'Créditos / contacto'; b.title = en ? 'Credits, updates and Discord' : 'Créditos, actualizaciones y Discord';
    b.onclick = () => {
      let d = document.getElementById('mhCredits');
      if (!d) {
        d = document.createElement('dialog'); d.id = 'mhCredits';
        d.style.cssText = 'border:1px solid #888;border-radius:10px;max-width:420px;font:14px system-ui,sans-serif;background:var(--panel,#fff);color:var(--ink,#111)';
        d.innerHTML = `<h3 style="margin-top:0">Making History Editor ${VERSION}</h3>
          <p style="margin-top:-6px;opacity:.75"><span>${en ? 'Version' : 'Versión'}</span> ${VERSION}</p>
          <p>${en ? 'Made by' : 'Hecho por'} <b>Alejandro Víctor López Parra</b> @avlopezparra, 2026</p>
          <p><a href="${UPDATES}" target="_blank" rel="noopener">${en ? 'Check for updates' : 'Buscar actualizaciones'}</a> · <a href="${DISCORD}" target="_blank" rel="noopener">${en ? 'Join the Discord' : 'Únete al Discord'}</a></p>
          <p><a href="${HUB}" target="_blank" rel="noopener">${en ? 'GameBanana hub of the game' : 'Hub del juego en GameBanana'}</a> · ${en ? 'upload your regionpacks and scenarios' : 'sube tus regionpacks y escenarios'}</p>
          <p>${en ? 'Report bugs to' : 'Informa de errores a'} <a href="mailto:${BUGS}">${BUGS}</a></p>
          <p>${en ? 'Support the editor:' : 'Apoya el editor:'} <a href="https://paypal.me/alopcl" target="_blank" rel="noopener">${en ? 'Donate' : 'Donar'}</a></p>
          <p>${en ? 'Diagnostic log (send it with your bug report):' : 'Registro de diagnóstico (envíalo con tu aviso de error):'}<br>
            <button type="button" id="mhLogOpen">${en ? 'Open log' : 'Abrir log'}</button> <button type="button" id="mhLogDir">${en ? 'Open log folder' : 'Abrir carpeta del log'}</button> <button type="button" id="mhLogCopy">${en ? 'Copy log' : 'Copiar log'}</button>
            <span id="mhLogNote" style="opacity:.75"></span><br>
            <label><input type="checkbox" id="mhLogOn" checked> ${en ? 'Save diagnostic log' : 'Guardar registro de diagnóstico'}</label></p>
          <form method="dialog" style="text-align:right"><button>${en ? 'Close' : 'Cerrar'}</button></form>`;
        document.body.appendChild(d);
        const note = t => { d.querySelector('#mhLogNote').textContent = t; };
        d.querySelector('#mhLogOpen').onclick = async () => {
          try { const r = await (await fetch('/api/log/open', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' })).json(); note(r.path || ''); } catch (e) { note(String(e)); }
        };
        const chk = d.querySelector('#mhLogOn');
        fetch('/api/log').then(r => r.json()).then(r => { chk.checked = r.enabled !== false; }).catch(() => {});
        chk.onchange = async () => {
          try {
            const r = await (await fetch('/api/log/enable', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ on: chk.checked }) })).json();
            chk.checked = !!r.enabled; note(r.enabled ? (en ? 'Log on' : 'Registro activado') : (en ? 'Log off' : 'Registro desactivado'));
          } catch (e) { note(String(e)); }
        };
        d.querySelector('#mhLogDir').onclick = async () => {
          try { const r = await (await fetch('/api/log/folder', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' })).json(); note(r.path || ''); } catch (e) { note(String(e)); }
        };
        d.querySelector('#mhLogCopy').onclick = async () => {
          try {
            const r = await (await fetch('/api/log')).json();
            await navigator.clipboard.writeText(r.text || '');
            note((en ? 'Copied: ' : 'Copiado: ') + (r.path || ''));
          } catch (e) { note(String(e)); }
        };
      }
      d.showModal();
    };
    return b;
  }
  function start() {
    document.documentElement.lang = lang();
    selector();
    if (!TR) return;
    document.title = tr(document.title);
    walk(document.body);
    new MutationObserver(ms => { for (const m of ms) { if (m.type === 'characterData') walk(m.target); else m.addedNodes.forEach(x => walk(x)); } })
      .observe(document.body, { childList: true, subtree: true, characterData: true });
  }
  window.MH_LANG = lang; window.MH_TR = tr;
  // ---- diagnostic log (MHEditor.log, POST /api/log): JavaScript errors, console.error/warn, warnings (alert and report(…, 'err'))
  // and the user's steps (buttons pressed) to see what led to the error. Sent in batches; never the content of text fields.
  (() => {
    const page = (location.pathname.replace(/^\//, '') || 'map').replace(/\.html$/, '');
    let queue = [], timer = null, last = '', sending = false;
    const flush = () => {
      timer = null; if (!queue.length || sending) return;
      const entries = queue.splice(0, 50); sending = true;
      fetch('/api/log', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ entries }) })
        .then(r => r.text())          // read the reply: an unread body leaves the request open in Chromium (never «finished»)
        .catch(() => {}).finally(() => { sending = false; if (queue.length) timer = setTimeout(flush, 2000); });
    };
    const put = (level, msg, stack) => {
      msg = String(msg ?? '').slice(0, 1500);
      if (level !== 'info' && msg === last) return; last = msg;             // the same error in a loop, once
      queue.push({ page, level, action: window.mhLastAction || '', msg, stack: stack ? String(stack).slice(0, 3000) : undefined, ts: new Date().toISOString() });
      if (queue.length > 200) queue = queue.slice(-200);
      if (!timer) timer = setTimeout(flush, level === 'error' ? 300 : 2000);
    };
    window.mhLog = (action, msg) => { window.mhLastAction = action; put('info', msg || action); };      // named steps from code
    window.addEventListener('error', e => put('error', e.message + (e.filename ? ` @ ${e.filename.split('/').pop()}:${e.lineno}` : ''), e.error && e.error.stack));
    window.addEventListener('unhandledrejection', e => put('error', 'unhandled promise: ' + (e.reason && e.reason.message || e.reason), e.reason && e.reason.stack));
    for (const k of ['error', 'warn']) { const f = console[k].bind(console); console[k] = (...a) => { put(k, a.map(x => x && x.stack || (typeof x === 'object' ? JSON.stringify(x) : x)).join(' ')); f(...a); }; }
    const al = window.alert, cf = window.confirm;
    window.alert = m => { put('warn', 'alert: ' + m); return al(m); };
    window.confirm = m => { const r = cf(m); put('info', `confirm (${r ? 'OK' : 'Cancel'}): ` + String(m).slice(0, 300)); return r; };
    // steps: each button or menu item pressed (text or title), and the regions editor's status bar error warnings
    document.addEventListener('click', e => {
      const b = e.target.closest && e.target.closest('button, [role=button], .tool, a[href="#"], summary, label.tool');
      if (!b) return;
      const name = (b.id ? '#' + b.id + ' ' : '') + ((b.textContent || '').trim() || b.title || '').slice(0, 60);
      window.mhLastAction = name; put('info', 'click ' + name);
    }, true);
    document.addEventListener('change', e => {
      const s = e.target; if (!s || s.tagName !== 'SELECT' || !s.id) return;       // open regionpack / scenario / game…
      window.mhLastAction = '#' + s.id; put('info', `select #${s.id} = ${String(s.value).slice(0, 80)}`);
    }, true);
    window.mhLogErr = m => put('error', m);          // the page's own error warnings (report(…, 'err') of the regions editor)
    window.addEventListener('load', () => put('info', 'page loaded (' + lang() + ')'));
    window.addEventListener('pagehide', flush);
  })();
  // inside MHEditor.exe: the program needs to know if there are unsaved changes to warn on close
  setInterval(() => { try { if (window.pywebview && window.pywebview.api) window.pywebview.api.set_dirty(!!(window.mhDirty && window.mhDirty())); } catch (e) {} }, 1000);
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();
