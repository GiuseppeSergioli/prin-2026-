/* PRIN 2026: every number below is computed from the published unit records. */
(() => {
  'use strict';
  const $ = (id) => document.getElementById(id);
  const fmt = new Intl.NumberFormat('it-IT');
  const dec = new Intl.NumberFormat('it-IT', {maximumFractionDigits: 1});
  const currency = (n) => `${fmt.format(n)} €`;
  const compact = (n) => n >= 1e6 ? `${dec.format(n / 1e6)} mln €` : n >= 1e3 ? `${dec.format(n / 1e3)} mila €` : currency(n);
  const escape = (v) => String(v ?? '').replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
  const fold = (v) => String(v ?? '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  const area = (u) => u.program === 'hybrid' ? 'HYB' : u.sector.slice(0, 2);
  // Valore del filtro settore: 'all', un codice (LS1, IA…) oppure '@LS' = tutto il macrosettore.
  const inSector = (u, v) => v === 'all' || (v[0] === '@' ? u.program !== 'hybrid' && area(u) === v.slice(1) : u.sector === v);
  const programName = (p) => p === 'hybrid' ? 'PRIN Hybrid' : 'PRIN 2026';
  const sectorName = (s) => ({
    CYB: 'Cybersicurezza',
    IA: 'Intelligenza artificiale',
    'HIGH-PERFORMANCE-COMPUTING': 'High-performance computing',
    'INNOVATIVE-TECHNOLOGIES-AND-PATHWAY': 'Innovative technologies and pathway',
    'QUANTUM-TECHNOLOGIES': 'Quantum technologies',
    'LS-GU': 'LS · graduatoria unica',
    'PE-GU': 'PE · graduatoria unica',
    'SH-GU': 'SH · graduatoria unica',
    'HYB-GU': 'Graduatoria unica Hybrid'
  })[s] || s;
  const areaName = (a) => ({PE: 'Scienze fisiche e ingegneristiche', LS: 'Scienze della vita', SH: 'Scienze sociali e umanistiche', HYB: 'Trasversale · Hybrid'})[a] || a;
  const safeSource = (s) => { try { const u = new URL(s); return u.protocol === 'https:' && u.hostname === 'www.mur.gov.it' ? u.href : ''; } catch { return ''; } };
  const state = {data: null, filtered: [], ranking: [], focus: null};
  const controls = {search: $('search'), program: $('program'), sector: $('sector'), role: $('role'), sort: $('sort')};

  function dateLabel(iso) {
    if (!iso) return 'Data da verificare';
    const d = new Date(`${iso.slice(0,10)}T12:00:00Z`);
    return Number.isNaN(d.getTime()) ? iso : new Intl.DateTimeFormat('it-IT', {day:'numeric', month:'long', year:'numeric', timeZone:'Europe/Rome'}).format(d);
  }
  function checkLabel(iso) {
    if (!iso) return 'Fotografia iniziale in attesa del primo aggiornamento automatico';
    const d = new Date(iso);
    return `Ultimo controllo: ${new Intl.DateTimeFormat('it-IT', {dateStyle:'medium',timeStyle:'short',timeZone:'Europe/Rome'}).format(d)}`;
  }
  function query() {
    const p = new URLSearchParams(location.search);
    if (p.has('program')) controls.program.value = p.get('program');
    if (!controls.program.value) controls.program.value = 'all';
    refreshOptions();
    for (const name of ['search','sector','role','sort']) if (p.has(name)) {
      controls[name].value = p.get(name);
      if (!controls[name].value && name !== 'search') controls[name].value = name === 'sort' ? 'funding' : 'all';
    }
    // Vecchi link con ?area=LS: l'area è ora la selezione cumulativa del settore.
    if (!p.has('sector') && ['LS', 'PE', 'SH'].includes(p.get('area'))) controls.sector.value = '@' + p.get('area');
    if (!controls.sector.value) controls.sector.value = 'all';
  }
  function syncQuery() {
    if (location.protocol === 'file:') return; // Standalone offline preview.
    const p = new URLSearchParams();
    for (const [k, input] of Object.entries(controls)) if (input.value && input.value !== 'all' && !(k === 'sort' && input.value === 'funding')) p.set(k, input.value);
    if (state.focus) p.set('sede', state.focus);
    history.replaceState(null, '', location.pathname + (p.size ? `?${p}` : '') + location.hash);
  }
  function sourceStats() {
    const d = state.data;
    const warnings = d.warnings || [];
    const check = checkLabel(d.checkedAt);
    $('statusLine').innerHTML = `<span class="status-badge ${warnings.length ? 'attention' : ''}">${warnings.length ? 'Copertura parziale' : 'Risultati acquisiti'}</span> Dati al ${escape(dateLabel(d.asOf))} · ${d.sources.length} allegati · ${escape(check)}`;
    const isGU = (c) => c.endsWith('-GU');
    const guCount = [...d.coverage.ordinary, ...d.coverage.hybrid].filter(isGU).length;
    $('coverageLabel').textContent = `${d.coverage.ordinary.filter(c => !isGU(c)).length} settori PRIN · ${d.coverage.hybrid.filter(c => !isGU(c)).length} linee Hybrid${guCount ? ` · ${guCount} graduatorie uniche` : ''}`;
    $('sourceDate').textContent = `Dati al ${dateLabel(d.asOf)} · ${d.sources.length} documenti`;
    $('sourceState').textContent = `${d.provenance} ${check}.`;
    $('docCount').textContent = `(${d.sources.length})`;
    $('documents').innerHTML = [...d.sources].sort((a,b) => a.program.localeCompare(b.program) || a.sector.localeCompare(b.sector,'it',{numeric:true})).map(s => {
      const url = safeSource(s.pdf);
      return url ? `<a href="${escape(url)}" target="_blank" rel="noopener noreferrer">${escape(programName(s.program))} · ${escape(sectorName(s.sector))}${s.decreto ? ` · DD ${escape(s.decreto)}` : ''} ↗</a>` : '';
    }).join('');
    $('sourceWarnings').hidden = !warnings.length;
    $('sourceWarnings').innerHTML = warnings.length ? `<strong>Documenti da verificare</strong><ul>${warnings.map(w => `<li>${escape(w)}</li>`).join('')}</ul>` : '';
  }
  function refreshOptions() {
    const p = controls.program.value;
    const list = state.data.units.filter(u => p === 'all' || u.program === p);
    const narrowed = list;
    const codes = (hybrid) => [...new Set(narrowed.filter(u => (u.program === 'hybrid') === hybrid).map(u => u.sector))];
    const lines = codes(true).sort((a,b) => a.endsWith('-GU') - b.endsWith('-GU') || sectorName(a).localeCompare(sectorName(b),'it'));
    const sortKey = (c) => { const m = c.match(/^([A-Z]+)(\d+)?/); return [m[1], m[2] ? Number(m[2]) : 1000]; };
    const sectors = codes(false).sort((a,b) => { const [ma,na] = sortKey(a), [mb,nb] = sortKey(b); return ma.localeCompare(mb) || na - nb; });
    sectorOptions(controls.sector, lines, sectors);
  }
  /* Menu settore/linea: due blocchi (linee Hybrid, settori PRIN) e, nei settori, i sottoblocchi LS, PE, SH
     con la voce cumulativa e i rispettivi sottosettori. Il <select id="sector"> resta nascosto e custodisce
     il valore: filtri, indirizzo e azzeramento continuano a funzionare come prima. */
  const MACROS = ['LS', 'PE', 'SH'];
  const TONE = {LS: 'var(--mint)', PE: 'var(--blue)', SH: 'var(--lav)', HYB: 'var(--peach)'};
  const sm = {btn: $('sectorBtn'), menu: $('sectorMenu'), text: $('sectorValue'), active: -1};
  const sectorText = (v) => v === 'all' ? 'Tutti i settori / linee' : v[0] === '@' ? `${v.slice(1)} · ${areaName(v.slice(1))}` : sectorName(v);
  const chipText = (c) => c.endsWith('-GU') ? 'Graduatoria unica' : c;
  function sectorOptions(select, lines, sectors) {
    const macros = MACROS.filter(m => sectors.some(c => c.slice(0, 2) === m));
    const valid = ['all', ...lines, ...sectors, ...macros.map(m => '@' + m)];
    const prev = select.value;
    select.replaceChildren();
    select.add(new Option('Tutti i settori / linee', 'all'));
    const addGroup = (label, items) => {
      const g = document.createElement('optgroup');
      g.label = label;
      for (const [text, value] of items) g.append(new Option(text, value));
      select.append(g);
    };
    if (lines.length) addGroup('Linee · PRIN Hybrid', lines.map(c => [sectorName(c), c]));
    for (const m of macros) addGroup(`${m} · ${areaName(m)}`, [[`Tutti ${m}`, '@' + m], ...sectors.filter(c => c.slice(0, 2) === m).map(c => [sectorName(c), c])]);
    select.value = valid.includes(prev) ? prev : 'all';

    let n = 0;
    const opt = (value, cls, inner) => `<div class="sm-opt ${cls}" role="option" id="sm-${n++}" data-value="${escape(value)}" aria-selected="false">${inner}</div>`;
    let html = opt('all', 'sm-all', 'Tutti i settori / linee');
    if (lines.length) html += `<div class="sm-head" role="presentation">Linee · PRIN Hybrid</div><div role="group" aria-label="Linee PRIN Hybrid">`
      + lines.map(c => opt(c, 'sm-line', `<i style="background:${TONE.HYB}"></i>${escape(sectorName(c))}`)).join('') + '</div>';
    if (macros.length) html += '<div class="sm-head" role="presentation">Settori · PRIN 2026</div>';
    for (const m of macros) html += `<div class="sm-block" data-macro="${m}" style="--tone:${TONE[m]}">`
      + opt('@' + m, 'sm-macro', `<b>${m}</b><span>${escape(areaName(m))}</span>`)
      + `<div class="sm-chips" role="group" aria-label="Sottosettori ${m}">`
      + sectors.filter(c => c.slice(0, 2) === m).map(c => opt(c, 'sm-chip', escape(chipText(c)))).join('') + '</div></div>';
    sm.menu.innerHTML = html;
    syncSectorButton();
  }
  function syncSectorButton() {
    const v = controls.sector.value || 'all';
    sm.text.textContent = sectorText(v);
    sm.menu.querySelectorAll('.sm-opt').forEach(o => {
      const on = o.dataset.value === v;
      o.setAttribute('aria-selected', String(on));
      o.classList.toggle('is-on', on);
    });
    sm.menu.querySelectorAll('.sm-block').forEach(b => b.classList.toggle('is-all', v === '@' + b.dataset.macro));
  }
  function group(units) {
    const map = new Map();
    for (const u of units) {
      const key = u.cf || fold(u.ateneo).replace(/\W/g, '');
      if (!map.has(key)) map.set(key, {key, names:new Map(), units:[], projects:new Set(), pi:new Set(), ru:new Set(), piFunding:0, ruFunding:0});
      const row = map.get(key);
      row.units.push(u);
      row.names.set(u.ateneo, (row.names.get(u.ateneo) || 0) + 1);
      row.projects.add(`${u.program}/${u.project}`);
      row[u.role === 'PI' ? 'pi' : 'ru'].add(`${u.program}/${u.project}`);
      row[u.role === 'PI' ? 'piFunding' : 'ruFunding'] += Number(u.mur);
    }
    return [...map.values()].map(r => {
      r.name = [...r.names].sort((a,b) => b[1]-a[1] || a[0].length-b[0].length)[0][0];
      r.funding = r.piFunding + r.ruFunding;
      return r;
    });
  }
  function sortRows(rows) {
    const kind = controls.sort.value;
    rows.sort((a,b) => kind === 'name' ? a.name.localeCompare(b.name, 'it') :
      (kind === 'projects' ? b.projects.size - a.projects.size : kind === 'pi' ? b.pi.size - a.pi.size : b.funding - a.funding) || b.funding-a.funding || a.name.localeCompare(b.name,'it'));
  }
  function filteredUnits() {
    const {program, sector, role, search} = controls;
    const term = fold(search.value.trim());
    return state.data.units.filter(u =>
      (program.value === 'all' || u.program === program.value) &&
      inSector(u, sector.value) &&
      (role.value === 'all' || u.role === role.value) &&
      (!term || fold([u.ateneo,u.cf,u.responsabile,u.project,u.unit,u.titolo].join(' ')).includes(term))
    );
  }
  function renderKpis(units, rows) {
    const projects = new Set(units.map(u => `${u.program}/${u.project}`)).size;
    const total = units.reduce((sum,u) => sum + Number(u.mur), 0);
    $('kpiProjects').textContent = fmt.format(projects);
    $('kpiFunding').textContent = compact(total);
    $('kpiFunding').title = currency(total);
    $('kpiInstitutions').textContent = fmt.format(rows.length);
    $('kpiUnits').textContent = fmt.format(units.length);
    $('rolesHint').textContent = `${fmt.format(units.filter(u=>u.role==='PI').length)} PI · ${fmt.format(units.filter(u=>u.role==='RU').length)} RU`;
    $('matchSummary').innerHTML = `<strong>${fmt.format(rows.length)} sedi</strong> · ${fmt.format(projects)} progetti · ${currency(total)}`;
  }
  function renderTable(rows) {
    const part = rows;
    const max = Math.max(1, ...rows.map(r => r.funding));
    $('rankBody').innerHTML = part.length ? part.map((r,i) => `<tr><td class="rank-no">${i+1}</td><td><button type="button" class="inst-button" data-key="${escape(r.key)}">${escape(r.name)}<span class="inst-sub">CF ${escape(r.key)}</span></button><div class="bar-track institution-bar" role="img" aria-label="${escape(r.name)}: ${escape(currency(r.piFunding))} come PI, ${escape(currency(r.ruFunding))} come RU" title="Quota PI: ${escape(currency(r.piFunding))} · Quota RU: ${escape(currency(r.ruFunding))}"><span class="bar-piece pi" style="width:${100*r.piFunding/max}%"></span><span class="bar-piece ru" style="width:${100*r.ruFunding/max}%"></span></div></td><td class="num">${fmt.format(r.projects.size)}</td><td class="num">${fmt.format(r.pi.size)}</td><td class="num">${fmt.format(r.ru.size)}</td><td class="num money-col">${escape(currency(r.funding))}<span class="funding-split">PI ${escape(compact(r.piFunding))} · RU ${escape(compact(r.ruFunding))}</span></td><td><button type="button" class="row-arrow" data-key="${escape(r.key)}" aria-label="Apri ${escape(r.name)}">↗</button></td></tr>`).join('') : '<tr><td colspan="7" class="empty">Nessuna sede trovata. Prova ad allargare i filtri.</td></tr>';
    $('showing').textContent = `Mostrate ${fmt.format(part.length)} di ${fmt.format(rows.length)} sedi`;
  }
  function render() {
    if (!state.data) return;
    syncSectorButton();
    state.filtered = filteredUnits();
    state.ranking = group(state.filtered);
    sortRows(state.ranking);
    renderKpis(state.filtered,state.ranking);
    renderTable(state.ranking);
    $('exportBtn').disabled = state.filtered.length === 0;
    syncQuery();
  }
  /* Rapporto con il personale: quota dei finanziamenti ÷ quota del personale (atenei, tutti i settori). */
  const pct = (v) => `${(v * 100).toLocaleString('it-IT', {minimumFractionDigits: v < 0.01 ? 2 : 1, maximumFractionDigits: v < 0.01 ? 2 : 1})}%`;
  function staffStats(data) {
    const s = data.staff;
    if (!s || !['ok', 'stale'].includes(s.status) || !s.byCf || !s.nationalTotal) return null;
    const fund = {};
    for (const u of data.units) fund[u.cf] = (fund[u.cf] || 0) + Number(u.mur);
    let fundTotal = 0;
    for (const cf of Object.keys(s.byCf)) fundTotal += fund[cf] || 0;
    return fundTotal > 0 ? {fund, fundTotal, staffTotal: s.nationalTotal} : null;
  }
  function staffBox(cf) {
    const info = state.data.staff?.byCf?.[cf];
    if (!state.staff || !info || !info.total) return '';
    const {fund, fundTotal, staffTotal} = state.staff;
    const own = fund[cf] || 0, fundShare = own / fundTotal, staffShare = info.total / staffTotal;
    const index = fundShare / staffShare;
    const verdict = index > 1.05 ? 'sopra la media nazionale' : index < 0.95 ? 'sotto la media nazionale' : 'in linea con la media nazionale';
    const top = Math.max(fundShare, staffShare) || 1;
    const year = String(state.data.staff.asOf || '').slice(0, 4);
    return `<section class="staff-box" aria-labelledby="staffTitle"><div class="staff-head"><h3 id="staffTitle">Rapporto con il personale</h3><span>Tutti i settori · PRIN + Hybrid · non cambia con i filtri</span></div>`
      + `<div class="staff-grid"><div><strong>${fmt.format(info.total)}</strong><em>docenti e ricercatori</em><small>${fmt.format(info.ord)} ordinari · ${fmt.format(info.assoc)} associati · ${fmt.format(info.ric)} ricercatori</small></div>`
      + `<div><strong>${pct(staffShare)}</strong><em>del personale degli atenei</em><small>su ${fmt.format(staffTotal)} in Italia</small></div>`
      + `<div><strong>${pct(fundShare)}</strong><em>dei finanziamenti agli atenei</em><small>${escape(compact(own))} su ${escape(compact(fundTotal))}</small></div>`
      + `<div class="staff-index"><strong>${index.toLocaleString('it-IT', {minimumFractionDigits: 2, maximumFractionDigits: 2})}</strong><em>indice di rendimento</em><small>${verdict} · 1,00 = proporzionale</small></div></div>`
      + `<div class="staff-bars" aria-hidden="true"><div><b>Quota del personale</b><i style="width:${(staffShare / top * 100).toFixed(1)}%"></i></div><div><b>Quota dei finanziamenti</b><i class="f" style="width:${(fundShare / top * 100).toFixed(1)}%"></i></div></div>`
      + `<p class="staff-note">Personale: professori ordinari e associati, ricercatori a tempo indeterminato e determinato${year ? ` al 31/12/${year}` : ''} (MUR · USTAT). Comprende anche RTD che per contratto non potevano candidarsi: la quota del personale è quindi leggermente per eccesso.${state.data.staff.status === 'stale' ? ' Dati non aggiornati: l’ultimo controllo non è riuscito.' : ''}</p></section>`;
  }
  function staffNote() {
    const s = state.data.staff, el = $('staffNote');
    if (!el) return;
    if (s && ['ok', 'stale'].includes(s.status)) {
      const src = s.source?.url ? `<a href="${escape(s.source.url)}" target="_blank" rel="noopener">${escape(s.source.title || 'USTAT')}</a>` : 'USTAT';
      el.innerHTML = `Dati sul personale: ${src}, al ${escape(dateLabel(s.asOf))}${s.status === 'stale' ? ' (ultimo aggiornamento non riuscito)' : ''}.`;
    } else {
      el.textContent = 'Dati sul personale non ancora disponibili: il riquadro “Rapporto con il personale” resta nascosto.';
    }
  }
  function detail(key) {
    const row = state.ranking.find(r => r.key === key);
    if (!row) return;
    state.focus = key;
    $('detailTitle').textContent = row.name;
    $('detailSubtitle').textContent = `Codice fiscale ${row.key} · risultati con i filtri correnti`;
    const projects = new Map();
    for (const u of row.units) {
      const k = `${u.program}/${u.project}`;
      if (!projects.has(k)) projects.set(k, {title:u.titolo || u.project, program:u.program, sector:u.sector, code:u.project, rescued:Boolean(u.fonte), units:[], amount:0});
      const project = projects.get(k);
      project.units.push(u);
      project.amount += Number(u.mur);
    }
    const list = [...projects.values()].sort((a,b) => b.amount-a.amount);
    $('detailContent').innerHTML = `<div class="detail-metrics"><div><strong>${fmt.format(row.projects.size)}</strong><span>progetti distinti</span></div><div><strong>${fmt.format(row.pi.size)} / ${fmt.format(row.ru.size)}</strong><span>come PI / RU</span></div><div><strong>${escape(compact(row.funding))}</strong><span>contributo MUR</span></div></div><p class="detail-split">Contributo come PI: <strong>${escape(currency(row.piFunding))}</strong> · Come RU: <strong>${escape(currency(row.ruFunding))}</strong></p>${staffBox(row.key)}<p class="detail-heading">Progetti e unità (${list.length})</p>` + list.map(p => `<article class="project-card"><div class="project-top"><div><strong>${escape(p.title)}</strong><small>${escape(programName(p.program))} · ${escape(sectorName(p.sector))} · ${escape(p.code)}${p.rescued ? ' <span class="rescued" title="Finanziato con lo scorrimento della graduatoria unica">Ripescato</span>' : ''}</small></div><span class="project-amount">${escape(currency(p.amount))}</span></div>${p.units.map(u => `<div class="project-bottom"><span><span class="role-chip ${u.role==='RU'?'ru':''}">${escape(u.role)}</span> ${escape(u.responsabile)} · ${escape(u.unit)}</span>${safeSource(u.source) ? `<a href="${escape(safeSource(u.source))}" target="_blank" rel="noopener noreferrer">Tabella B ↗</a>` : ''}</div>`).join('')}</article>`).join('');
    const dialog = $('detailDialog');
    dialog.showModal();
    syncQuery();
  }
  function toast(message) {
    const el = $('toast'); el.textContent = message; el.classList.add('visible');
    clearTimeout(toast.timer); toast.timer = setTimeout(()=>el.classList.remove('visible'),2800);
  }
  function exportCsv() {
    const headers = ['Bando','Area','Settore o linea','Codice progetto','Titolo','Codice unità','Ruolo','Sede','Codice fiscale','Responsabile','Contributo MUR (EUR)','Ripescato','Decreto','PDF ufficiale'];
    const safe = value => { let s = String(value ?? ''); if (/^[\s]*[=+\-@]/.test(s)) s = "'"+s; return `"${s.replaceAll('"','""')}"`; };
    const lines = [headers,...state.filtered.map(u => [programName(u.program),areaName(area(u)),sectorName(u.sector),u.project,u.titolo,u.unit,u.role,u.ateneo,u.cf,u.responsabile,u.mur,u.fonte ? 'Sì' : 'No',u.decreto,u.source])].map(row=>row.map(safe).join(';'));
    const blob = new Blob(['\ufeff'+lines.join('\r\n')], {type:'text/csv;charset=utf-8'});
    const url = URL.createObjectURL(blob), a = document.createElement('a');
    a.href = url; a.download = `prin-2026-sedi-${state.data.asOf}.csv`; a.click();
    setTimeout(()=>URL.revokeObjectURL(url),1000);
    toast('CSV della selezione scaricato');
  }
  async function loadData(initial=false) {
    try {
      const initialSeat = initial ? new URLSearchParams(location.search).get('sede') : null;
      const response = await fetch(`./data/prin.json?v=${Date.now()}`, {cache:'no-store'});
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const data = await response.json();
      if (!Array.isArray(data.units) || !Array.isArray(data.sources) || !data.coverage) throw new Error('Formato dati non riconosciuto');
      const changed = JSON.stringify([data.checkedAt,data.asOf,data.warnings]) !== JSON.stringify([state.data?.checkedAt,state.data?.asOf,state.data?.warnings]);
      state.data = data;
      state.staff = staffStats(data);
      if (initial) query();
      refreshOptions(); sourceStats(); staffNote(); render();
      if (initialSeat) {
        detail(initialSeat);
      } else if (changed && !initial) toast('Risultati aggiornati');
    } catch (err) {
      if (initial) {
        $('statusLine').textContent = 'Dati temporaneamente non disponibili';
        $('rankBody').innerHTML = '<tr><td colspan="7" class="empty">Impossibile caricare i dati. Riprova più tardi.</td></tr>';
        $('sourceState').textContent = 'Il file dei risultati non è raggiungibile.';
      } else toast('Controllo aggiornamenti non riuscito; resta visibile l’ultima versione');
      console.error('PRIN data load:',err);
    }
  }
  /* Suggerimenti cliccabili: compaiono dopo 4 lettere. Non toccano il filtro automatico,
     che continua a rispondere a ogni lettera con il listener qui sotto. */
  // SUGGEST-PURE-START
  const SUGGEST_MIN = 4, SUGGEST_MAX = 4;
  function foldMap(text) {
    const chars = [...text], map = []; let folded = '';
    chars.forEach((ch, i) => { const f = fold(ch); for (let k = 0; k < f.length; k++) map.push(i); folded += f; });
    return {chars, folded, map};
  }
  function mark(text, term) {
    const {chars, folded, map} = foldMap(text), at = folded.indexOf(term);
    if (at < 0) return escape(text);
    const s = map[at], e = map[at + term.length - 1] + 1;
    return escape(chars.slice(0, s).join('')) + '<mark>' + escape(chars.slice(s, e).join('')) + '</mark>' + escape(chars.slice(e).join(''));
  }
  const where = (u) => u.program === 'hybrid' && sectorName(u.sector) === u.sector ? 'Hybrid' : sectorName(u.sector);
  function buildSuggestions(pool, term) {
    const seats = new Map(), people = new Map(), projects = new Map();
    for (const u of pool) {
      if (fold(u.ateneo).includes(term)) {
        const s = seats.get(u.cf) || seats.set(u.cf, {text: u.ateneo, set: new Set()}).get(u.cf);
        s.set.add(u.project);
      }
      if (fold(u.responsabile).includes(term)) {
        const key = fold(u.responsabile) + '|' + u.cf;
        if (!people.has(key)) people.set(key, {text: u.responsabile, sub: `${u.ateneo} · ${u.role} · ${where(u)}`});
      }
      if ((fold(u.titolo).includes(term) || fold(u.project).includes(term)) && !projects.has(u.project))
        projects.set(u.project, {text: u.titolo, sub: `${u.project} · ${where(u)}${u.fonte ? ' · ripescato' : ''}`});
    }
    const rank = (r) => { const f = fold(r.text); return f.startsWith(term) ? 0 : f.includes(' ' + term) ? 1 : 2; };
    const top = (rows) => rows.sort((a, b) => rank(a) - rank(b) || a.text.localeCompare(b.text, 'it')).slice(0, SUGGEST_MAX);
    return [
      {label: 'Sedi', rows: top([...seats.values()].map(s => ({text: s.text, sub: `${fmt.format(s.set.size)} ${s.set.size === 1 ? 'progetto' : 'progetti'}`})))},
      {label: 'Persone', rows: top([...people.values()])},
      {label: 'Progetti', rows: top([...projects.values()])}
    ].filter(g => g.rows.length);
  }
  // SUGGEST-PURE-END
  const suggest = {box: $('suggest'), items: [], active: -1};
  controls.search.setAttribute('role', 'combobox');
  controls.search.setAttribute('aria-autocomplete', 'list');
  controls.search.setAttribute('aria-controls', 'suggest');
  controls.search.setAttribute('aria-expanded', 'false');
  function closeSuggest() {
    suggest.box.hidden = true; suggest.active = -1;
    controls.search.setAttribute('aria-expanded', 'false');
    controls.search.removeAttribute('aria-activedescendant');
  }
  function setActive(i) {
    const nodes = suggest.box.querySelectorAll('.sg-item');
    nodes.forEach((n, k) => { n.classList.toggle('sg-active', k === i); n.setAttribute('aria-selected', String(k === i)); });
    suggest.active = i;
    if (i >= 0) { controls.search.setAttribute('aria-activedescendant', 'sg-' + i); nodes[i].scrollIntoView({block: 'nearest'}); }
    else controls.search.removeAttribute('aria-activedescendant');
  }
  function updateSuggest() {
    const raw = controls.search.value.trim();
    if (!state.data || [...raw].length < SUGGEST_MIN) return closeSuggest();
    const term = fold(raw);
    const pool = state.data.units.filter(u =>
      (controls.program.value === 'all' || u.program === controls.program.value) &&
      inSector(u, controls.sector.value) &&
      (controls.role.value === 'all' || u.role === controls.role.value));
    const groups = buildSuggestions(pool, term);
    suggest.items = [];
    let html = '';
    for (const g of groups) {
      html += `<div class="sg-head" role="presentation">${g.label}</div>`;
      for (const r of g.rows) {
        const i = suggest.items.push(r.text) - 1;
        html += `<div class="sg-item" role="option" id="sg-${i}" data-i="${i}" title="${escape(r.text)}" aria-selected="false"><div class="sg-main">${mark(r.text, term)}</div>${r.sub ? `<div class="sg-sub">${mark(r.sub, term)}</div>` : ''}</div>`;
      }
    }
    if (!suggest.items.length) return closeSuggest();
    suggest.box.innerHTML = html;
    suggest.box.hidden = false; suggest.active = -1;
    controls.search.setAttribute('aria-expanded', 'true');
    controls.search.removeAttribute('aria-activedescendant');
  }
  function pickSuggestion(i) {
    controls.search.value = suggest.items[i];
    closeSuggest();
    render();
    controls.search.focus();
  }
  controls.search.addEventListener('input', updateSuggest);
  controls.search.addEventListener('keydown', e => {
    if (suggest.box.hidden) return;
    const n = suggest.items.length;
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      setActive(e.key === 'ArrowDown' ? (suggest.active + 1) % n : (suggest.active <= 0 ? n - 1 : suggest.active - 1));
    } else if (e.key === 'Enter' && suggest.active >= 0) {
      e.preventDefault(); pickSuggestion(suggest.active);
    } else if (e.key === 'Escape') {
      e.preventDefault(); closeSuggest();
    }
  });
  controls.search.addEventListener('blur', closeSuggest);
  suggest.box.addEventListener('mousedown', e => e.preventDefault());
  suggest.box.addEventListener('click', e => { const t = e.target.closest('[data-i]'); if (t) pickSuggestion(Number(t.dataset.i)); });
  $('resetBtn').addEventListener('click', closeSuggest);
  /* Clic sul logo: ricarica la pagina da capo, senza filtri né scheda aperta (i filtri vivono nell'indirizzo). */
  document.querySelector('.brand').addEventListener('click', e => {
    e.preventDefault();
    location.assign(location.pathname);
  });

  /* Comportamento del menu settore/linea (apertura, tastiera, scelta). */
  const smOptions = () => [...sm.menu.querySelectorAll('.sm-opt')];
  function closeSector() {
    sm.menu.hidden = true; sm.active = -1;
    sm.btn.setAttribute('aria-expanded', 'false');
    sm.btn.removeAttribute('aria-activedescendant');
    smOptions().forEach(o => o.classList.remove('is-active'));
  }
  function setSectorActive(i) {
    const all = smOptions();
    if (!all.length) return;
    sm.active = (i + all.length) % all.length;
    all.forEach((o, k) => o.classList.toggle('is-active', k === sm.active));
    sm.btn.setAttribute('aria-activedescendant', all[sm.active].id);
    all[sm.active].scrollIntoView({block: 'nearest'});
  }
  function openSector() {
    closeSuggest();
    sm.menu.hidden = false;
    sm.btn.setAttribute('aria-expanded', 'true');
    const at = smOptions().findIndex(o => o.classList.contains('is-on'));
    setSectorActive(at < 0 ? 0 : at);
  }
  function chooseSector(value) {
    controls.sector.value = value;
    controls.sector.dispatchEvent(new Event('change', {bubbles: true}));
    closeSector();
    sm.btn.focus();
  }
  sm.btn.addEventListener('click', () => sm.menu.hidden ? openSector() : closeSector());
  sm.btn.addEventListener('keydown', e => {
    const open = !sm.menu.hidden;
    if (['ArrowDown', 'ArrowUp', 'ArrowRight', 'ArrowLeft', 'Home', 'End'].includes(e.key)) {
      e.preventDefault();
      if (!open) return openSector();
      if (e.key === 'Home') setSectorActive(0);
      else if (e.key === 'End') setSectorActive(-1);
      else setSectorActive(sm.active + (e.key === 'ArrowDown' || e.key === 'ArrowRight' ? 1 : -1));
    } else if ((e.key === 'Enter' || e.key === ' ') && open) {
      e.preventDefault(); chooseSector(smOptions()[sm.active].dataset.value);
    } else if (e.key === 'Escape' && open) {
      e.preventDefault(); closeSector();
    }
  });
  sm.btn.addEventListener('blur', closeSector);
  sm.menu.addEventListener('mousedown', e => e.preventDefault());
  sm.menu.addEventListener('click', e => { const o = e.target.closest('.sm-opt'); if (o) chooseSector(o.dataset.value); });

  for (const [name,input] of Object.entries(controls)) {
    input.addEventListener(name === 'search' ? 'input' : 'change', () => {
      if (!state.data) return;
      if (name === 'program') refreshOptions();
      render();
    });
  }
  $('resetBtn').addEventListener('click',()=>{for(const [k,input] of Object.entries(controls)) input.value = k === 'search' ? '' : k === 'sort' ? 'funding' : 'all'; refreshOptions();render();});
  $('exportBtn').addEventListener('click',exportCsv);
  $('rankBody').addEventListener('click',e => {const target=e.target.closest('[data-key]');if(target) detail(target.dataset.key);});
  $('closeDialog').addEventListener('click',()=>$('detailDialog').close());
  $('detailDialog').addEventListener('close',()=>{state.focus=null;syncQuery();});
  $('shareBtn').addEventListener('click',async()=>{try{await navigator.clipboard.writeText(location.href);toast('Link ai filtri copiato');}catch{toast('Copia il link dalla barra degli indirizzi');}});
  document.addEventListener('visibilitychange',()=>{if(!document.hidden && state.data?.checkedAt && Date.now()-Date.parse(state.data.checkedAt)>30*60*1000)loadData();});
  setInterval(()=>{if(!document.hidden) loadData();},30*60*1000);
  loadData(true);
})();
