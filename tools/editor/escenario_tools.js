// Scenario-wide tools (injected into escenario.html like escenario_extra.js): mass remove in the generic lists,
// infrastructure levels editor, global AI rules, ideology bloc and the turn length hint.
(() => {
  const MASS = ['wars', 'trade', 'aid', 'access', 'alliances', 'diplomacy'];
  const sel = new Set();
  let selTab = null;
  const isMass = () => S.scen && S.mode === 'tab' && MASS.includes(S.tab);
  const nations = () => (S.opts && S.opts.strOwner) || [];
  const tools = document.querySelector('#left .tools');
  const bar = document.createElement('span'); bar.id = 'mtBar'; bar.style.display = 'none';
  bar.innerHTML = `<button class="btn small" id="mtAll" title="Marca todas las filas que muestra el filtro">Seleccionar filtrado</button>
    <select id="mtCountry" title="Marca las filas en las que aparece este país (todas sus guerras, sus flujos de o hacia él…)"><option value="">de/hacia país…</option></select>
    <button class="btn small danger" id="mtDel" disabled>Borrar 0</button>`;
  tools.insertBefore(bar, document.getElementById('count'));
  const toolBtn = (id, text, title) => { const b = document.createElement('button'); b.className = 'btn'; b.id = id; b.textContent = text; b.title = title; b.style.display = 'none'; tools.insertBefore(b, document.getElementById('count')); return b; };
  const lvBtn = toolBtn('lvOpen', 'Niveles…', 'Añadir, quitar y editar los niveles de transporte, fortificación y agricultura');
  const aiBtn = toolBtn('aiOpen', 'IA global…', 'Reglas de la IA para todo el escenario (paz, alianzas)');
  const blocBtn = toolBtn('blocOpen', 'Bloque ideológico…', 'Metas de IA para un grupo de países: que se propongan pactos de defensa entre ellos');
  const wipeAiBtn = toolBtn('wipeAiOpen', 'Borrar datos de IA…', 'Quita las metas históricas de la IA de cada país (se conservan los territorios anhelados)');
  const wipeEvBtn = toolBtn('wipeEvOpen', 'Borrar eventos originales…', 'Quita los eventos del escenario y deja las mecánicas del juego y los eventos del editor (MOD_)');
  const syncBar = () => {
    // the ids are per tab and per scenario: a selection left from another scenario would delete its rows
    if (selTab !== S.tab + '\n' + S.scen) { sel.clear(); selTab = S.tab + '\n' + S.scen; }
    bar.style.display = isMass() ? '' : 'none';
    lvBtn.style.display = S.scen && S.mode === 'tab' && S.tab === 'infra' ? '' : 'none';
    aiBtn.style.display = blocBtn.style.display = wipeAiBtn.style.display = S.scen && S.mode === 'tab' && S.tab === 'players' ? '' : 'none';
    wipeEvBtn.style.display = S.scen && S.mode === 'tab' && S.tab === 'events' ? '' : 'none';
    const b = document.getElementById('mtDel'); b.textContent = `Borrar ${sel.size}`; b.disabled = !sel.size;
  };
  const visibleRows = () => [...document.querySelectorAll('#list tbody tr[data-id]')];

  const baseList = renderList;
  renderList = function () {
    baseList();
    syncBar();
    if (!isMass()) return;
    const head = document.querySelector('#list thead tr');
    if (head) head.insertAdjacentHTML('afterbegin', '<th style="width:1.6em"><input type="checkbox" data-mass="all" title="Seleccionar filtrado"></th>');
    visibleRows().forEach(tr => tr.insertAdjacentHTML('afterbegin', `<td><input type="checkbox" data-mass="${esc(tr.dataset.id)}" ${sel.has(tr.dataset.id) ? 'checked' : ''}></td>`));
    const c = document.getElementById('mtCountry'), keep = c.value;
    c.innerHTML = '<option value="">de/hacia país…</option>' + nations().map(n => `<option>${esc(n)}</option>`).join(''); c.value = keep;
  };
  const markAll = on => { visibleRows().forEach(tr => { on ? sel.add(tr.dataset.id) : sel.delete(tr.dataset.id); const i = tr.querySelector('[data-mass]'); if (i) i.checked = on; }); syncBar(); };
  // the checkbox column must not open the object or sort the list
  document.getElementById('list').addEventListener('click', e => {
    const i = e.target.closest('[data-mass]'); if (!i) return;
    e.stopPropagation();
    if (i.dataset.mass === 'all') return markAll(i.checked);
    i.checked ? sel.add(i.dataset.mass) : sel.delete(i.dataset.mass); syncBar();
  }, true);
  document.getElementById('mtAll').onclick = () => markAll(true);
  document.getElementById('mtCountry').onchange = e => {
    const c = e.target.value; e.target.value = ''; if (!c) return;
    S.rows.filter(r => r.cols.includes(c)).forEach(r => sel.add(String(r.id))); renderList();
  };
  document.getElementById('mtDel').onclick = async () => {
    if (!sel.size || !confirm(`¿Quitar ${sel.size} objetos de esta lista? (hasta «Guardar» se puede deshacer con «Revertir»)`)) return;
    const r = await api('/api/scen/rows_remove', { name: S.scen, ids: [...sel].map(Number) });
    if (r.error) return alert(r.error);
    sel.clear(); setDirty(r.dirty); await refreshList();
    $('#right').innerHTML = `<div class="note">${(r.notes || []).map(esc).join('<br>')}<br>Falta «Guardar».</div>`;
  };

  // ---------------------------------------------------------------- dialogs
  const dlg = (id, title) => {
    const d = document.createElement('dialog'); d.id = id; d.style.cssText = 'width:min(900px,96vw);max-height:92vh;overflow:auto';
    d.innerHTML = `<header><b>${esc(title)}</b><button class="btn small" style="margin-left:auto" data-close>Cerrar</button></header><div class="body"></div>`;
    d.querySelector('[data-close]').onclick = () => d.close();
    document.body.appendChild(d); return d;
  };
  const notesHtml = r => `<div class="note">${(r.notes || []).map(esc).join('<br>') || 'Sin cambios'}. Falta «Guardar».</div>`;
  // saving levels rebuilds them (and may copy a shared file into the scenario): an open sheet would edit the old copy
  const dropStaleObj = (msg = 'Los niveles se han rehecho: vuelve a abrir el objeto en la lista para editarlo.') => { if (!S.obj) return; S.obj = null; $('#right').innerHTML = `<div class="note">${msg}</div>`; };

  // Infrastructure levels (F11)
  const lvDlg = dlg('lvDlg', 'Niveles de infraestructura');
  const KIND_ES = { Transportation: 'Transporte', Fortification: 'Fortificación', Agriculture: 'Agricultura' };
  let LV = null;
  const lvLoad = async (kind, note) => {
    const r = await api('/api/scen/levels', { name: S.scen, kind });
    if (r.error) return alert(r.error);
    LV = r; const b = lvDlg.querySelector('.body');
    b.innerHTML = `${note || ''}<div class="row"><select id="lvKind">${Object.keys(KIND_ES).map(k => `<option value="${k}" ${k === r.kind ? 'selected' : ''}>${KIND_ES[k]}</option>`).join('')}</select>
      <span class="muted">${esc(r.file || '')}${r.max_used != null ? ` · nivel más alto usado por una región: ${r.max_used}` : ''}</span></div>
      ${r.shared ? `<div class="note">Estos niveles vienen de un archivo compartido (${esc(r.file)}): al guardar se copia al escenario y el original no se toca.</div>` : ''}
      <div class="hint muted">El nivel se numera desde 0 por orden. Una región con un nivel que no existe impide cargar la partida («Validar» lo avisa).</div>
      <table class="lvT"><thead><tr><th>Nivel</th><th>Nombre</th>${r.fields.map(f => `<th title="${esc(f)}">${esc(f)}</th>`).join('')}<th></th></tr></thead><tbody></tbody></table>
      <div class="row"><button class="btn small" id="lvAdd">＋ Nivel</button><button class="btn primary" id="lvSave">Guardar niveles</button>
      <select id="lvPreset"><option value="">Copiar de…</option>${r.presets.map(p => `<option value="${esc(p.src)}">${esc(p.label)}</option>`).join('')}</select></div>`;
    const body = b.querySelector('tbody');
    const rowHtml = x => `<tr><td class="lvN"></td><td><input data-k="name" value="${esc(x.name)}"></td>${r.fields.map(f => `<td><input data-k="${esc(f)}" value="${esc(x.values[f] ?? '')}" inputmode="numeric" style="width:7em"></td>`).join('')}
      <td><button class="btn small danger" data-lvdel title="Quitar este nivel">✕</button></td></tr>`;
    const renum = () => body.querySelectorAll('.lvN').forEach((td, i) => td.textContent = i);
    body.innerHTML = r.rows.map(rowHtml).join(''); renum();
    body.onclick = e => { if (e.target.closest('[data-lvdel]') && body.children.length > 1) { e.target.closest('tr').remove(); renum(); } };
    b.querySelector('#lvAdd').onclick = () => {
      const last = body.lastElementChild; const tr = last.cloneNode(true); const n = body.children.length;
      tr.querySelector('[data-k="name"]').value = 'Level ' + n; body.appendChild(tr); renum();
    };
    b.querySelector('#lvKind').onchange = e => lvLoad(e.target.value);
    b.querySelector('#lvSave').onclick = async () => {
      const rows = [...body.children].map(tr => { const values = {}; let name = '';
        tr.querySelectorAll('[data-k]').forEach(i => { if (i.dataset.k === 'name') name = i.value; else values[i.dataset.k] = i.value; }); return { name, values }; });
      const s = await api('/api/scen/levels_save', { name: S.scen, kind: LV.kind, rows });
      if (s.error) return alert(s.error);
      dropStaleObj(); setDirty(s.dirty); refreshList(); lvLoad(LV.kind, notesHtml(s));
    };
    b.querySelector('#lvPreset').onchange = async e => {
      const src = e.target.value; if (!src) return;
      if (!confirm(`¿Sustituir los niveles de transporte, fortificación y agricultura por los de ${src}?`)) { e.target.value = ''; return; }
      const s = await api('/api/scen/levels_preset', { name: S.scen, src });
      if (s.error) return alert(s.error);
      dropStaleObj(); setDirty(s.dirty); refreshList(); lvLoad(LV.kind, notesHtml(s));
    };
  };
  lvBtn.onclick = async () => { await lvLoad('Transportation'); lvDlg.showModal(); };

  // Global AI rules (F13 subset)
  const aiDlg = dlg('aiDlg', 'Reglas globales de la IA');
  const aiLoad = async note => {
    const r = await api('/api/scen/ai_global', { name: S.scen });
    if (r.error) return alert(r.error);
    const b = aiDlg.querySelector('.body');
    // one field: input + reset to the ScenarioDefaults value; gov = the points for having the same ideology (TCCSameGovType)
    const fld = f => `<label title="${esc(f.key)}">${esc(f.label)}${f.gov ? ` <span class="pill" style="color:inherit" title="TCCSameGovType">misma ideología</span>` : ''}</label><div class="row" style="flex-wrap:nowrap"><input data-ai="${esc(f.key)}" data-orig="${esc(f.value)}" value="${esc(f.value)}" style="width:7em">
        ${f.default != null ? `<button class="btn small" data-reset="${esc(f.default)}" title="Valor de ScenarioDefaults">restablecer (${esc(f.default)})</button>` : ''}</div>`;
    const group = g => `<details${g.fields.some(f => f.gov) ? ' open' : ''}><summary>${{ IssueBeAggressive: '<span>Ser agresivo</span> · ', IssueManageResearch: '<span>Investigación</span> · ' }[g.name] || ''}${esc(g.name)} <span class="muted">${esc(g.file || '')}${g.shared ? ' · ' + esc(mhTr('compartido')) : ''}</span></summary><div class="grid">${g.fields.map(fld).join('')}</div></details>`;
    b.innerHTML = `${note || ''}<div class="hint muted">Valen para todas las naciones de este escenario. Números mal elegidos pueden bloquear a la IA (por ejemplo, que nunca acepte la paz): cambia poco cada vez y pruébalo.</div>
      ${r.shared ? `<div class="note">Vienen de un archivo compartido (${esc(r.file)}): al guardar se copia al escenario y el original no se toca.</div>` : ''}
      <div class="grid">${r.fields.map(fld).join('')}</div>
      ${(r.calcs || []).length ? `<h3>Cálculos de la IA (tratados, paz, guerra)</h3><div class="hint muted">Solo se cambian los números que ya existen: no se añaden ni se quitan factores. Los marcados «misma ideología» son los puntos por tener la misma ideología.</div>${r.calcs.map(group).join('')}` : ''}
      ${(r.issues || []).length ? `<h3>Tareas de la IA</h3>${r.issues.map(group).join('')}` : ''}
      <div class="row"><button class="btn primary" id="aiSave">Aplicar</button></div>
      <details id="aiChars"><summary>Carácter de la IA por país</summary><div class="body2 muted">…</div></details>
      <details><summary>Listas de la IA según la postura (solo lectura)</summary><table><tr><th>Lista</th><th>Postura</th><th>Implicación</th><th>En guerra</th><th>Nombre</th></tr>
      ${r.stances.map(x => `<tr><td>${esc(x.target)}</td><td>${esc(x.position)}</td><td>${esc(x.involvement)}</td><td>${x.at_war ? 'sí' : ''}</td><td>${esc(x.list)}</td></tr>`).join('')}</table></details>`;
    b.querySelectorAll('[data-reset]').forEach(x => x.onclick = () => { x.parentNode.querySelector('[data-ai]').value = x.dataset.reset; });
    b.querySelector('#aiSave').onclick = async () => {
      const values = {}; b.querySelectorAll('[data-ai]').forEach(i => { if (i.value.trim() !== i.dataset.orig) values[i.dataset.ai] = i.value.trim(); });
      if (!Object.keys(values).length) return alert('No hay cambios');
      const s = await api('/api/scen/ai_global_save', { name: S.scen, values });
      if (s.error) return alert(s.error);
      // the rules came from a shared file that was just copied into the scenario: an open sheet would edit the shared original
      if (r.shared) { dropStaleObj('Las reglas de la IA se han copiado al escenario: vuelve a abrir el objeto en la lista para editarlo.'); refreshList(); }
      setDirty(s.dirty); aiLoad(notesHtml(s));
    };
    b.querySelector('#aiChars').ontoggle = e => { if (e.target.open) charsLoad(e.target.querySelector('.body2')); };
  };
  // AI character per country (ai_characters) and in bulk by ideology, saved through ai_global_save's «__chars» / «__char_bulk»
  const charsLoad = async (box, note) => {
    const r = await api('/api/scen/ai_characters', { name: S.scen });
    if (r.error) { box.textContent = r.error; return; }
    box.className = 'body2';
    const opts = (xs, cur, blank) => (blank != null ? `<option value="">${esc(blank)}</option>` : '') + xs.map(x => `<option${x === cur ? ' selected' : ''}>${esc(x)}</option>`).join('');
    const lim = t => `0-${r.max[t]}`;
    box.innerHTML = `${note || ''}<div class="hint muted">Agresividad (nAggressiveNature) de 0 a 30, el resto de 0 a 50. Si cambias la postura, el juego cambia por sí solo las listas de IA de esa postura.</div>
      <div style="overflow:auto;max-height:50vh"><table><thead><tr><th>País</th><th>Ideología</th><th>Postura</th><th>Lista de tratados</th><th>Lista de relaciones</th>${r.traits.map(t => `<th title="${esc(lim(t))}">${esc(t)}</th>`).join('')}</tr></thead>
      <tbody>${r.rows.map(x => `<tr data-ch="${esc(x.country)}"${x.own ? '' : ' title="Datos de jugador en un archivo compartido: no se cambian"'}><td>${esc(x.country)}</td><td>${esc(x.gov)}</td>
        <td><select data-k="position" data-o="${esc(x.position)}" ${x.own ? '' : 'disabled'}>${opts(r.positions, x.position)}</select></td>
        <td><select data-k="treaty" data-o="${esc(x.treaty)}" ${x.own ? '' : 'disabled'}>${opts(r.lists.treaty, x.treaty)}</select></td>
        <td><select data-k="relations" data-o="${esc(x.relations)}" ${x.own ? '' : 'disabled'}>${opts(r.lists.relations, x.relations)}</select></td>
        ${r.traits.map(t => `<td><input data-t="${esc(t)}" data-o="${esc(x.values[t] ?? '')}" value="${esc(x.values[t] ?? '')}" type="number" min="0" max="${r.max[t]}" title="${esc(mhTr('vacío = sin cambio'))}" style="width:4.5em" ${x.own ? '' : 'disabled'}></td>`).join('')}</tr>`).join('')}</tbody></table></div>
      <div class="row"><button class="btn primary" id="chSave">Aplicar los cambios de la tabla</button></div>
      <h3>En bloque, por ideología</h3><div class="grid"><label for="chGov">Ideología</label><select id="chGov">${opts(r.govs)}</select>
        <label for="chMode">Cómo</label><select id="chMode"><option value="set">fijar el valor</option><option value="add">sumar (o restar) al valor actual</option></select>
        <label for="chPos">Postura</label><select id="chPos">${opts(r.positions, '', '(sin cambio)')}</select>
        ${r.traits.map(t => `<label for="chB_${esc(t)}">${esc(t)}</label><input id="chB_${esc(t)}" data-bt="${esc(t)}" type="number" placeholder="${esc(mhTr('vacío = sin cambio'))}" style="width:7em">`).join('')}</div>
      <div class="row"><button class="btn" id="chBulk">Aplicar a esa ideología</button></div>`;
    const send = async values => {
      const s = await api('/api/scen/ai_global_save', { name: S.scen, values });
      if (s.error) return alert(s.error);
      setDirty(s.dirty); charsLoad(box, notesHtml(s));
    };
    box.querySelector('#chSave').onclick = () => {
      const rows = [];
      box.querySelectorAll('tr[data-ch]').forEach(tr => {
        const row = { country: tr.dataset.ch }, values = {};
        tr.querySelectorAll('select[data-k]').forEach(x => { if (x.value !== x.dataset.o) row[x.dataset.k] = x.value; });
        // an emptied cell means «no change», not 0
        tr.querySelectorAll('input[data-t]').forEach(x => { if (x.value.trim() !== '' && x.value.trim() !== x.dataset.o) values[x.dataset.t] = +x.value; });
        if (Object.keys(values).length) row.values = values;
        if (Object.keys(row).length > 1) rows.push(row);
      });
      if (!rows.length) return alert('No hay cambios');
      send({ __chars: rows });
    };
    box.querySelector('#chBulk').onclick = () => {
      const values = {}; box.querySelectorAll('[data-bt]').forEach(x => { if (x.value.trim() !== '') values[x.dataset.bt] = +x.value; });
      const pos = box.querySelector('#chPos').value;
      if (!Object.keys(values).length && !pos) return alert('No hay cambios');
      send({ __char_bulk: { gov: box.querySelector('#chGov').value, mode: box.querySelector('#chMode').value, values, ...(pos ? { position: pos } : {}) } });
    };
  };

  // «Borrar eventos originales» / «Borrar datos de IA»: a dry run first (counts, examples, warnings), then apply
  const wipeDlg = dlg('wipeDlg', 'Borrar');
  const wipeOpen = async (kind, keepMod = true) => {
    const route = kind === 'events' ? '/api/scen/wipe_events' : '/api/scen/wipe_ai';
    const r = await api(route, { name: S.scen, apply: false, keep_mod: keepMod });
    if (r.error) return alert(r.error);
    wipeDlg.querySelector('header b').textContent = mhTr(kind === 'events' ? 'Borrar eventos originales' : 'Borrar datos de IA');
    const b = wipeDlg.querySelector('.body'), n = kind === 'events' ? r.remove : r.goals + r.blocks;
    b.innerHTML = kind === 'events'
      ? `<div class="hint muted">Quita los eventos del escenario y deja las mecánicas del juego (tratados, unirse a la guerra de un aliado, liberación, crisis por la patria o la capital, economía al azar).</div>
        <p><b>${esc(mhTr('Se quitarán'))} ${r.remove}</b> · ${esc(mhTr('quedan'))} ${r.keep}</p>
        <label><input type="checkbox" id="wpMod" ${keepMod ? 'checked' : ''}> conservar los eventos del editor (MOD_)</label>
        ${(r.examples || []).length ? `<div class="muted">${esc(mhTr('Por ejemplo'))}: ${r.examples.map(esc).join(', ')}</div>` : ''}
        ${(r.files || []).length ? `<ul>${r.files.map(f => `<li>${esc(f.file)}: ${f.n}${f.shared ? ' · ' + esc(mhTr('compartido: se copia al escenario')) : ''}</li>`).join('')}</ul>` : ''}`
      : `<div class="hint muted">Quita solo las metas históricas de la IA de cada país. Los territorios anhelados, los planes de guerra y las reacciones se conservan.</div>
        <p><b>${esc(mhTr('Metas'))}: ${r.goals}</b> · ${esc(mhTr('bloques de parámetros'))}: ${r.blocks} · ${esc(mhTr('países'))}: ${(r.countries || []).length}</p>
        ${(r.countries || []).length ? `<div class="muted">${r.countries.map(esc).join(', ')}</div>` : ''}`;
    b.insertAdjacentHTML('beforeend', `${(r.notes || []).length ? `<div class="note">${r.notes.map(esc).join('<br>')}</div>` : ''}
      <div class="row"><button class="btn danger" id="wpGo" ${n ? '' : 'disabled'}>Borrar</button></div><div id="wpOut"></div>`);
    if (b.querySelector('#wpMod')) b.querySelector('#wpMod').onchange = e => wipeOpen(kind, e.target.checked);
    b.querySelector('#wpGo').onclick = async () => {
      if (!confirm(`¿Borrar ${n} objetos? Hasta «Guardar» se puede deshacer con «Revertir».`)) return;
      const s = await api(route, { name: S.scen, apply: true, keep_mod: keepMod });
      if (s.error) return alert(s.error);
      dropStaleObj('Se han borrado objetos: vuelve a abrir el objeto en la lista para editarlo.');
      setDirty(s.dirty); refreshList();
      b.innerHTML = notesHtml(s);
    };
    if (!wipeDlg.open) wipeDlg.showModal();
  };
  wipeEvBtn.onclick = () => wipeOpen('events');
  wipeAiBtn.onclick = () => wipeOpen('ai');
  aiBtn.onclick = async () => { await aiLoad(); aiDlg.showModal(); };

  // Ideology bloc: goals through ai_global_save's «__bloc» key
  const blocDlg = dlg('blocDlg', 'Bloque ideológico');
  blocBtn.onclick = () => {
    const b = blocDlg.querySelector('.body');
    const list = k => `<div style="columns:3;max-height:40vh;overflow:auto">${nations().map(n => `<label style="display:block"><input type="checkbox" data-${k}="${esc(n)}"> ${esc(n)}</label>`).join('')}</div>`;
    b.innerHTML = `<div class="hint muted">Añade a cada miembro la meta de IA «formar alianza» con los demás miembros (la misma que usan los escenarios del juego), así que su IA les propone pactos de defensa. Que los demás acepten depende de su IA: en las pruebas, a veces dos miembros se aliaron y a veces ninguno en pocos turnos. Si lo vuelves a crear con más miembros, se añaden a la meta que ya tenía cada uno. Si eliges rivales, añade también «ayudar en una guerra» a los otros miembros contra ellos (en las pruebas, sin efecto visible). Para una alianza segura, créala en la pestaña «Alianzas» o con un evento.</div>
      <h3>Miembros</h3>${list('m')}<h3>Rivales (opcional)</h3>${list('r')}<div class="row"><button class="btn primary" id="blocGo">Crear metas</button></div><div id="blocNote"></div>`;
    b.querySelector('#blocGo').onclick = async () => {
      const members = [...b.querySelectorAll('[data-m]:checked')].map(i => i.dataset.m), rivals = [...b.querySelectorAll('[data-r]:checked')].map(i => i.dataset.r);
      if (members.length < 2) return alert('Elige al menos dos miembros');
      const s = await api('/api/scen/ai_global_save', { name: S.scen, values: { __bloc: { members, rivals } } });
      if (s.error) return alert(s.error);
      setDirty(s.dirty); b.querySelector('#blocNote').innerHTML = notesHtml(s);
    };
    blocDlg.showModal();
  };

  // turn length (F12): what the number means
  const baseObj = renderObj;
  renderObj = function (d, note) {
    baseObj(d, note);
    if (d.type !== 'Scenario') return;
    const i = document.querySelector('#form [data-name="nTurnDuration"]'); if (!i) return;
    i.insertAdjacentHTML('afterend', '<div class="hint muted" style="grid-column:1/-1">1 = como el juego original (7 días por turno); 2 = 14 días por turno (probado). Con más semanas, los eventos al azar siguen tirando una vez por turno, los eventos «en el turno N» caen más tarde en el calendario y cada turno tarda más en procesarse. Con 0, un número negativo o vacío el juego se cuelga al crear la partida: el editor no lo acepta.</div>');
  };
  const baseTab = showTab;
  showTab = async function (key) { const r = await baseTab(key); syncBar(); return r; };
})();
