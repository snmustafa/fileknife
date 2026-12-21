/* FileKnife single-page UI */
'use strict';
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const LS = (k, d) => { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch (e) { return d; } };
const LSset = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} };
const sleep = ms => new Promise(r => setTimeout(r, ms));
const trNorm = s => String(s || '').toLocaleLowerCase('tr').replace(/ı/g, 'i').replace(/ş/g, 's').replace(/ğ/g, 'g').replace(/ü/g, 'u').replace(/ö/g, 'o').replace(/ç/g, 'c').replace(/[→>]/g, ' ');
function human(n) { n = +n || 0; const u = ['B', 'KB', 'MB', 'GB']; let i = 0; while (n >= 1024 && i < 3) { n /= 1024; i++; } return (i ? n.toFixed(n < 10 ? 2 : 1) : n.toFixed(0)).replace('.', ',') + ' ' + u[i]; }
function extOf(name) { const n = name.toLowerCase(); for (const [a, b] of [['tar.gz', 'tgz'], ['tar.bz2', 'tbz2'], ['tar.xz', 'txz']]) if (n.endsWith('.' + a)) return b; const i = n.lastIndexOf('.'); return i > 0 ? n.slice(i + 1) : ''; }
const IMG_EXT = ['jpg', 'jpeg', 'png', 'webp', 'gif', 'bmp', 'avif', 'svg', 'ico', 'jfif'];
const fileUrl = (ref, dl) => '/api/file?ref=' + encodeURIComponent(ref) + (dl ? '&dl=1' : '');

const API = {
  async req(method, url, body) {
    const r = await fetch(url, { method, headers: body ? { 'Content-Type': 'application/json', 'X-Panel': '1' } : { 'X-Panel': '1' }, body: body ? JSON.stringify(body) : undefined });
    let j = {};
    try { j = await r.json(); } catch (e) {}
    if (!r.ok || j.error) throw new Error(j.error || ('Sunucu hatası: ' + r.status));
    return j;
  },
  get: u => API.req('GET', u), post: (u, b) => API.req('POST', u, b || {}), del: u => API.req('DELETE', u),
};

const S = {
  tools: [], byId: {}, cats: [], catById: {}, deps: {}, graph: null,
  favs: LS('favs', []), recent: LS('recent', []), chains: LS('chains', []),
  handoff: null, running: {}, view: null,
};

function toast(msg, kind = '', ms = 4200) {
  const d = document.createElement('div');
  d.className = 'toast ' + kind; d.innerHTML = msg;
  $('#toasts').appendChild(d);
  setTimeout(() => d.remove(), ms);
}
function modal(title, body, wide) {
  const m = document.createElement('div');
  m.className = 'modal';
  m.innerHTML = `<div class="box" style="${wide ? 'width:min(1100px,100%)' : ''}"><div class="mh"><span>${title}</span><button class="ibtn" data-x>${icon('x')}</button></div><div class="mb"></div></div>`;
  const mb = $('.mb', m);
  if (typeof body === 'string') mb.innerHTML = body; else mb.appendChild(body);
  const close = () => { m.remove(); document.removeEventListener('keydown', onk); };
  const onk = e => { if (e.key === 'Escape') close(); };
  document.addEventListener('keydown', onk);
  m.addEventListener('click', e => { if (e.target === m || e.target.closest('[data-x]')) close(); });
  document.body.appendChild(m);
  return { el: m, body: mb, close };
}
async function copyText(t) {
  try { await navigator.clipboard.writeText(t); } catch (e) {
    const ta = document.createElement('textarea'); ta.value = t; document.body.appendChild(ta); ta.select(); document.execCommand('copy'); ta.remove();
  }
  toast('Panoya kopyalandı', 'ok', 1500);
}
function downloadText(name, text) {
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([text], { type: 'text/plain;charset=utf-8' }));
  a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}

/* ------------------------------------------------------------------ startup */
async function init() {
  await I18N.load();
  document.documentElement.classList.remove('i18n-wait');
  $('#langBtn').innerHTML = `${icon('globe')}<b>${I18N.lang === 'en' ? 'EN' : 'TR'}</b>`;
  $('#langBtn').onclick = () => I18N.set(I18N.lang === 'en' ? 'tr' : 'en');
  $('#menuBtn').innerHTML = icon('menu');
  $('#sIcon').outerHTML = icon('search');
  $('#histBtn').innerHTML = icon('history');
  setThemeIcon();
  const flip = () => {
    const t = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
    document.documentElement.dataset.theme = t; localStorage.setItem('theme', t); setThemeIcon();
  };
  $('#themeBtn').onclick = flip; $('#themeSw').onclick = flip;
  $('#histBtn').onclick = () => location.hash = '#/gecmis';
  $('#menuBtn').onclick = () => document.body.classList.toggle('menu-open');
  document.addEventListener('click', e => { if (document.body.classList.contains('menu-open') && !e.target.closest('.side,#menuBtn')) document.body.classList.remove('menu-open'); });
  try {
    const d = await API.get('/api/tools');
    S.tools = d.tools; S.cats = d.categories; S.deps = d.deps; S.version = d.version;
    S.tools.forEach(t => S.byId[t.id] = t);
    S.cats.forEach(c => S.catById[c.id] = c);
    if (Object.keys(d.load_errors || {}).length) toast('Bazı araç modülleri yüklenemedi. Ayarlar sayfasına bakın.', 'err', 8000);
  } catch (e) {
    $('#view').innerHTML = `<div class="note err">${icon('alert')}<div><b>Sunucuya bağlanılamadı.</b><br>Panel penceresinin (start.bat) açık olduğundan emin olun.<br><small>${esc(e.message)}</small></div></div>`;
    return;
  }
  API.get('/api/convert/graph').then(g => { S.graph = g; if (S.view && S.view.onGraph) S.view.onGraph(); }).catch(() => {});
  setupSearch();
  renderSide();
  loadAccount();
  window.addEventListener('hashchange', route);
  route();
  document.addEventListener('dragover', e => e.preventDefault());
  document.addEventListener('drop', e => { if (!e.target.closest('.drop,.orbit-card,.pg,.file')) e.preventDefault(); });
}
function setThemeIcon() {
  const dark = document.documentElement.dataset.theme === 'dark';
  $('#themeBtn').innerHTML = icon(dark ? 'sun' : 'moon');
  $('#themeIco').innerHTML = icon('moon'); $('#themeTxt').textContent = 'Koyu tema';
}
function well(cat) { return `well" style="--c:${catColor(cat)}`; }

function catColor(id) { return (S.catById[id] || {}).color || '#2563eb'; }
function catIcon(id) { return (S.catById[id] || {}).icon || 'file'; }
function toolsOf(cat) { return S.tools.filter(t => t.category === cat || (t.also || []).includes(cat)); }
function isFav(id) { return S.favs.includes(id); }
function toggleFav(id) {
  S.favs = isFav(id) ? S.favs.filter(x => x !== id) : [...S.favs, id];
  LSset('favs', S.favs); renderSide();
  $$(`[data-fav="${id}"]`).forEach(b => b.classList.toggle('on', isFav(id)));
}
function addRecent(id) { S.recent = [id, ...S.recent.filter(x => x !== id)].slice(0, 12); LSset('recent', S.recent); }

/* ------------------------------------------------------------------ side menu */
function renderSide() {
  const h = location.hash || '#/';
  const nav = (href, ic, label, cnt, color) => `<a class="nav ${h === href || (href !== '#/' && h.startsWith(href + '/')) ? 'on' : ''}" href="${href}">
    ${color ? `<span class="ci well" style="--c:${color}">${icon(ic)}</span>` : icon(ic)}<span>${label}</span>${cnt != null ? `<span class="cnt">${cnt}</span>` : ''}</a>`;
  let html = nav('#/', 'home', 'Ana Sayfa') + nav('#/favoriler', 'star', 'Favoriler', S.favs.length) + nav('#/son', 'clock', 'Son Kullanılanlar') +
    nav('#/zincir', 'chain', 'Zincirleme İşlem') + nav('#/gecmis', 'history', 'İşlem Geçmişi');
  html += '<div class="grp">Kategoriler</div>';
  for (const c of S.cats) html += nav('#/k/' + c.id, c.icon, c.name, toolsOf(c.id).length, c.color);
  html += '<div class="grp">Sistem</div>' + nav('#/sistem', 'settings', 'Ayarlar') + nav('#/hakkinda', 'heart', 'Hakkımda');
  html += '<div class="jobs" id="sideJobs"></div>';
  $('#sideNav').innerHTML = html;
  renderSideJobs();
}
function renderSideJobs() {
  const el = $('#sideJobs'); if (!el) return;
  const js = Object.values(S.running);
  el.innerHTML = js.length ? '<div class="grp" style="padding-left:6px">Çalışan işlemler</div>' + js.map(j => `<div class="minijob" data-tool="${j.tool}">
    <b>${esc(j.name)}</b> <span class="num">%${Math.round(j.progress)}</span><div class="bar"><div style="width:${j.progress}%"></div></div></div>`).join('') : '';
  $$('.minijob', el).forEach(m => m.onclick = () => location.hash = '#/t/' + m.dataset.tool);
}

/* ------------------------------------------------------------------ search */
function searchTools(q) {
  q = trNorm(q).trim(); if (!q) return [];
  const words = q.split(/\s+|\bto\b|2/).filter(Boolean);
  const res = [];
  for (const t of S.tools) {
    const name = trNorm(t.name), hay = trNorm(t.name + ' ' + t.desc + ' ' + t.keywords + ' ' + ((S.catById[t.category] || {}).name || ''));
    let score = 0;
    if (name.startsWith(q)) score += 100; else if (name.includes(q)) score += 60;
    let all = true;
    for (const w of words) { if (hay.includes(w)) score += name.includes(w) ? 12 : 4; else all = false; }
    if (!all && score < 60) continue;
    if (t.category === 'convert' && t.ui === 'alias') score -= 5;
    res.push([score, t]);
  }
  res.sort((a, b) => b[0] - a[0]);
  return res.map(r => r[1]);
}
function convPairsFromQuery(q) {
  if (!S.graph) return [];
  const toks = trNorm(q).replace(/\b(to|den|dan|ye|ya|e|a|cevir|donustur|convert)\b/g, ' ').split(/[\s,.\-→>]+/).filter(Boolean);
  const F = S.graph.formats, out = [];
  const alias = { jpeg: 'jpg', tif: 'tiff', htm: 'html', yml: 'yaml', word: 'docx', excel: 'xlsx', resim: 'jpg' };
  const f = toks.map(x => alias[x] || x).filter(x => F[x] || ['jpg', 'png', 'pdf', 'mp3', 'mp4', 'gif', 'svg', 'docx', 'xlsx', 'webp-anim', 'tar.gz'].includes(x));
  if (f.length >= 2 && F[f[0]]) { const tg = F[f[0]].targets.find(t => t.fmt === f[1]); if (tg) out.push([f[0], f[1]]); }
  else if (f.length === 1 && F[f[0]]) F[f[0]].targets.slice(0, 6).forEach(t => out.push([f[0], t.fmt]));
  return out;
}
function convToolFor(src, dst) {
  const id = 'conv_' + src + '_' + dst.replace('-', '_');
  return S.byId[id] ? '#/t/' + id : `#/t/convert?hedef=${encodeURIComponent(dst)}&kaynak=${encodeURIComponent(src)}`;
}
function setupSearch() {
  const q = $('#q'), box = $('#sres');
  let sel = 0, items = [];
  const close = () => box.classList.add('hidden');
  const draw = () => {
    const v = q.value.trim();
    if (!v) { close(); return; }
    const tools = searchTools(v).slice(0, 9), pairs = convPairsFromQuery(v);
    items = [];
    let html = '';
    if (pairs.length) {
      html += '<div class="sec">Dönüştür</div>';
      for (const [a, b] of pairs) { items.push(convToolFor(a, b)); html += `<div class="it" data-i="${items.length - 1}"><span class="well" style="--c:#2e5bff;width:34px;height:34px;border-radius:10px;display:grid;place-items:center;flex:none">${icon('convert')}</span><div><div class="t">${a.toUpperCase()} → ${b.toUpperCase()}</div><div class="d">Evrensel dönüştürücü ile</div></div></div>`; }
    }
    if (tools.length) html += '<div class="sec">Araçlar</div>';
    for (const t of tools) { items.push('#/t/' + t.id); html += `<div class="it" data-i="${items.length - 1}"><span class="${well(t.category)};width:34px;height:34px;border-radius:10px;display:grid;place-items:center;flex:none">${icon(catIcon(t.category))}</span><div style="min-width:0"><div class="t">${esc(t.name)}</div><div class="d">${esc(t.desc)}</div></div></div>`; }
    if (!items.length) html = '<div class="empty" style="padding:20px">Sonuç bulunamadı</div>';
    box.innerHTML = html; box.classList.remove('hidden'); sel = 0; mark();
    $$('.it', box).forEach(el => el.onmousedown = e => { e.preventDefault(); go(+el.dataset.i); });
  };
  const mark = () => $$('.it', box).forEach((el, i) => el.classList.toggle('on', i === sel));
  const go = i => { if (items[i]) { location.hash = items[i]; q.value = ''; close(); q.blur(); } };
  q.addEventListener('input', draw);
  q.addEventListener('focus', draw);
  q.addEventListener('blur', () => setTimeout(close, 150));
  q.addEventListener('keydown', e => {
    if (e.key === 'ArrowDown') { sel = Math.min(sel + 1, items.length - 1); mark(); e.preventDefault(); }
    else if (e.key === 'ArrowUp') { sel = Math.max(sel - 1, 0); mark(); e.preventDefault(); }
    else if (e.key === 'Enter') go(sel);
    else if (e.key === 'Escape') { close(); q.blur(); }
  });
  document.addEventListener('keydown', e => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); q.focus(); q.select(); } });
}

/* ------------------------------------------------------------------ routing */
function route() {
  const h = location.hash || '#/';
  document.body.classList.remove('menu-open');
  if (S.view && S.view.destroy) S.view.destroy();
  S.view = null;
  renderSide();
  window.scrollTo(0, 0);
  const [path, qs] = h.slice(1).split('?');
  const parts = path.split('/').filter(Boolean);
  const query = Object.fromEntries(new URLSearchParams(qs || ''));
  const v = $('#view');
  if (!parts.length) return viewHome(v);
  if (parts[0] === 'k') return viewCategory(v, parts[1]);
  if (parts[0] === 't') return viewTool(v, parts[1], query);
  if (parts[0] === 'favoriler') return viewList(v, 'Favoriler', S.favs.map(id => S.byId[id]).filter(Boolean), 'Henüz favori aracınız yok. Araç kartlarındaki ☆ simgesine tıklayarak ekleyin.');
  if (parts[0] === 'son') return viewList(v, 'Son Kullanılanlar', S.recent.map(id => S.byId[id]).filter(Boolean), 'Henüz araç kullanmadınız.');
  if (parts[0] === 'gecmis') return viewHistory(v);
  if (parts[0] === 'zincir') return viewChain(v);
  if (parts[0] === 'sistem') return viewSystem(v);
  if (parts[0] === 'hakkinda') return viewAbout(v);
  v.innerHTML = '<div class="empty">Sayfa bulunamadı</div>';
}

/* ------------------------------------------------------------------ cards */
function toolCard(t) {
  const isAlias = t.ui === 'alias';
  const src = isAlias ? (t.name.split(' → ')[0] || '').slice(0, 5) : '';
  const flags = [];
  if (t.internet === 'required') flags.push(`<span title="İnternet gerekir" style="background:var(--warn)"></span>`);
  if ((t.missing || []).length) flags.push(`<span title="Eksik bileşen var" style="background:var(--err)"></span>`);
  return `<div class="tool" data-go="${t.id}">
    <div class="ti ${isAlias ? 'fmt' : ''} ${well(t.category)}">${isAlias ? esc(src) : icon(catIcon(t.category))}</div>
    <div style="min-width:0"><div class="tn">${esc(t.name)}</div><div class="td">${esc(t.desc)}</div></div>
    <button class="fav ${isFav(t.id) ? 'on' : ''}" data-fav="${t.id}" title="Favorilere ekle" aria-label="Favorilere ekle">${icon('star')}</button>
    <div class="flags">${flags.join('')}</div></div>`;
}
function bindCards(root) {
  $$('[data-go]', root).forEach(el => el.onclick = e => {
    const f = e.target.closest('[data-fav]');
    if (f) { e.stopPropagation(); toggleFav(f.dataset.fav); return; }
    location.hash = '#/t/' + el.dataset.go;
  });
}

/* ------------------------------------------------------------------ home page */
function viewHome(v) {
  const n = S.tools.length;
  const conv = () => S.graph ? Object.values(S.graph.formats).reduce((a, f) => a + f.targets.length, 0) : 0;
  const fmts = ['JPG', 'PNG', 'WEBP', 'PDF', 'MP4', 'MP3', 'GIF', 'DOCX', 'XLSX', 'SVG', 'HEIC', 'ZIP'];
  const ring = fmts.map((f, i) => `<span class="oc" style="--a:${i * 360 / fmts.length - 90}deg">${f}</span>`).join('');
  const quick = [['conv_heic_jpg', 'HEIC', 'JPG'], ['conv_webp_png', 'WEBP', 'PNG'], ['conv_pdf_docx', 'PDF', 'DOCX'], ['conv_mov_mp4', 'MOV', 'MP4'], ['conv_mp4_mp3', 'MP4', 'MP3'], ['conv_xlsx_csv', 'XLSX', 'CSV']];
  let html = `<div class="bento">
    <div class="orbit-card" id="heroDrop" tabindex="0" role="button" aria-label="Dosya seç veya bırak">
      <div><h1>Bir dosya bırakın, nereye dönüşebileceğini görün.</h1>
        <p>FileKnife dosyanın türünü tanır; gidebileceği formatları ve işinize yarayacak araçları listeler. Dosyalar bu bilgisayardan çıkmaz.</p>
        <span class="btn pri big">${icon('upload')} Dosya seç</span><div class="hint">Ya da sürükleyip bırakın. Panelde <span class="num">${n}</span> araç ve <span class="num" id="convCount">${conv() || '…'}</span> dönüşüm yolu var.</div></div>
      <div class="orbit"><div class="ring">${ring}</div><div class="core">${icon('convert')}</div></div>
    </div>
    <div class="tile"><h3>Gezginden dönüştürün</h3>
      <p>Windows Gezgini'nde <b>Shift</b> basılıyken bir dosyaya tıklayın; dönüştürme paneli imlecin yanında açılır. Sağ tık menüsüne gerek yok.</p>
      <div class="keys"><kbd>Shift</kbd> + <kbd>Tık</kbd></div>
      <a class="all" href="#/sistem" style="margin-top:auto;font-size:13px;font-weight:600">Ayarlar</a></div>
    <div class="tile"><h3>Sık kullanılan dönüşümler</h3><div class="quick">${quick.filter(q => S.byId[q[0]]).map(([id, a, b]) =>
      `<a href="#/t/${id}"><span class="fm">${a}</span><span class="arr">${icon('arrow')}</span><span class="fm to">${b}</span></a>`).join('')}
      <a href="#/k/convert" class="all">Tüm dönüştürücüler</a></div></div>
  </div>`;
  const favs = S.favs.map(id => S.byId[id]).filter(Boolean);
  if (favs.length) html += `<div class="section-head"><h2>Favoriler</h2></div><div class="grid">${favs.map(toolCard).join('')}</div>`;
  const rec = S.recent.map(id => S.byId[id]).filter(Boolean).slice(0, 8);
  if (rec.length) html += `<div class="section-head"><h2>Son kullanılanlar</h2><a class="more" href="#/son">Tümünü gör</a></div><div class="grid">${rec.map(toolCard).join('')}</div>`;
  html += `<div class="section-head"><h2>Kategoriler</h2></div><div class="cats">${S.cats.map(c => {
    const list = toolsOf(c.id).filter(t => t.category === c.id && t.ui !== 'alias');
    return `<a class="cat" href="#/k/${c.id}" style="--c:${c.color}"><div class="ch"><span class="ci2 well">${icon(c.icon)}</span><div><b>${esc(c.name)}</b><span class="n">${toolsOf(c.id).length} araç</span></div></div>
      <ul>${list.slice(0, 3).map(t => `<li>${esc(t.name)}</li>`).join('')}</ul></a>`;
  }).join('')}</div>`;
  v.innerHTML = html;
  bindCards(v);
  S.view = { onGraph() { const c = $('#convCount'); if (c) c.textContent = conv(); } };
  const hd = $('#heroDrop');
  const pick = files => smartDrop(files);
  hd.onclick = () => pickFiles(true, '', pick);
  hd.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); hd.click(); } };
  hd.ondragover = e => { e.preventDefault(); hd.classList.add('over'); };
  hd.ondragleave = e => { if (!hd.contains(e.relatedTarget)) hd.classList.remove('over'); };
  hd.ondrop = e => { e.preventDefault(); hd.classList.remove('over'); pick([...e.dataTransfer.files]); };
}
function pickFiles(multi, accept, cb) {
  const inp = $('#hiddenFile');
  inp.multiple = multi; inp.accept = accept || '';
  inp.value = '';
  inp.onchange = () => cb([...inp.files]);
  inp.click();
}
function acceptsExt(t, ext) {
  if (!t.accept) return t.files !== 'none';
  return t.accept.split(',').map(s => s.trim().replace('.', '')).includes(ext);
}
function smartDrop(files) {
  if (!files.length) return;
  const ext = extOf(files[0].name);
  const tools = S.tools.filter(t => !t.widget && t.files !== 'none' && t.accept && acceptsExt(t, ext) && t.ui !== 'alias');
  const targets = S.graph && S.graph.formats[ext] ? S.graph.formats[ext].targets : [];
  const box = document.createElement('div');
  box.innerHTML = `<p class="sub"><b>${esc(files.length > 1 ? files.length + ' dosya' : files[0].name)}</b> (${ext.toUpperCase() || '?'}) için öneriler:</p>
    ${targets.length ? `<h3>Dönüştür</h3><div class="chips" style="margin-bottom:16px">${targets.map(t => `<span class="chip ${t.ok ? '' : 'dis'}" data-to="${t.fmt}">${t.fmt.toUpperCase().replace('-ANIM', ' (anim)')}</span>`).join('')}</div>` : ''}
    <h3>Araçlar</h3><div class="grid">${tools.map(toolCard).join('') || '<div class="muted">Bu dosya türüne özel araç yok.</div>'}</div>`;
  const m = modal('Ne yapmak istersiniz?', box, true);
  const go = hash => { S.handoff = { files }; m.close(); location.hash = hash; };
  $$('[data-to]', box).forEach(c => c.onclick = () => go(`#/t/convert?hedef=${c.dataset.to}`));
  $$('[data-go]', box).forEach(el => el.onclick = e => { if (e.target.closest('[data-fav]')) return; go('#/t/' + el.dataset.go); });
}

function viewList(v, title, list, empty) {
  v.innerHTML = `<h1>${title}</h1><p class="sub">${list.length} araç</p>` + (list.length ? `<div class="grid">${list.map(toolCard).join('')}</div>` : `<div class="card empty">${icon('star')}<div>${empty}</div></div>`);
  bindCards(v);
}
function viewCategory(v, id) {
  const c = S.catById[id];
  if (!c) { v.innerHTML = '<div class="empty">Kategori bulunamadı</div>'; return; }
  const list = toolsOf(id);
  let html = `<div class="thead"><div class="ti ${well(id)}">${icon(c.icon)}</div><div><h1>${esc(c.name)}</h1><p class="sub" style="margin:0">${list.length} araç</p></div></div>`;
  const groups = {};
  list.forEach(t => (groups[t.category === id ? (t.group || '') : 'Diğer kategorilerden'] ||= []).push(t));
  const keys = Object.keys(groups).sort((a, b) => (a === '' ? -1 : b === '' ? 1 : a === 'Diğer kategorilerden' ? 1 : b === 'Diğer kategorilerden' ? -1 : 0));
  for (const k of keys) { if (k) html += `<h2>${esc(k)}</h2>`; html += `<div class="grid">${groups[k].map(toolCard).join('')}</div>`; }
  if (id === 'convert') html = html.replace('</p></div></div>', `, ${S.graph ? Object.values(S.graph.formats).reduce((a, f) => a + f.targets.length, 0) + ' dönüşüm yolu' : ''}</p></div></div>
    <div class="note">${icon('info')}<div>Listede olmayan bir dönüşüm mü arıyorsunuz? <a href="#/t/convert"><b>Evrensel Dönüştürücü</b></a>'ye dosyanızı bırakın ya da üstteki arama kutusuna örneğin <b>"xml json"</b>, <b>"heic pdf"</b> yazın.</div></div>`);
  v.innerHTML = html;
  bindCards(v);
}

/* ------------------------------------------------------------------ file list + upload */
class FileList {
  constructor(el, opts) {
    this.el = el; this.opts = opts; this.items = []; this.onchange = opts.onchange || (() => {});
  }
  add(files) {
    const single = this.opts.single;
    for (const f of files) {
      if (this.opts.accept && !this.okType(f.name)) { toast(`<b>${esc(f.name)}</b>: bu araç bu dosya türünü desteklemiyor.<br><small>Kabul edilenler: ${esc(this.opts.accept)}</small>`, 'err'); continue; }
      const it = { file: f, name: f.name, size: f.size, ref: null, pct: 0, state: 'up', url: IMG_EXT.includes(extOf(f.name)) ? URL.createObjectURL(f) : null };
      if (single && !this.opts.multiOk) this.items = [];
      this.items.push(it);
      this.upload(it);
    }
    this.render(); this.onchange();
  }
  addRefs(list) {
    for (const o of list) this.items.push({ file: null, name: o.name.split('/').pop(), size: o.size, ref: o.ref, pct: 100, state: 'ok', url: IMG_EXT.includes(extOf(o.name)) ? fileUrl(o.ref) : null });
    this.render(); this.onchange();
  }
  okType(name) { const e = '.' + extOf(name); const acc = this.opts.accept.split(',').map(s => s.trim().toLowerCase()); return acc.includes(e) || acc.includes('.' + name.toLowerCase().split('.').pop()); }
  upload(it) {
    it.promise = new Promise((res, rej) => {
      const x = new XMLHttpRequest();
      x.open('POST', '/api/upload?name=' + encodeURIComponent(it.name));
      x.setRequestHeader('X-Panel', '1');
      x.upload.onprogress = e => { if (e.lengthComputable) { it.pct = e.loaded * 100 / e.total; this.updateItem(it); } };
      x.onload = () => {
        try { const j = JSON.parse(x.responseText); if (j.error) throw new Error(j.error); it.ref = j.ref; it.state = 'ok'; it.pct = 100; this.updateItem(it); res(it); this.onchange('uploaded', it); }
        catch (e) { it.state = 'err'; this.updateItem(it); rej(e); }
      };
      x.onerror = () => { it.state = 'err'; this.updateItem(it); rej(new Error('Yükleme başarısız')); };
      x.send(it.file);
      it.xhr = x;
    });
    it.promise.catch(() => {});
  }
  async ready() {
    await Promise.all(this.items.map(i => i.promise || Promise.resolve()));
    if (this.items.some(i => !i.ref)) throw new Error('Bazı dosyalar yüklenemedi; listeden kaldırıp tekrar ekleyin.');
    return this.items.map(i => i.ref);
  }
  updateItem(it) {
    const el = this.el.querySelector(`[data-k="${this.items.indexOf(it)}"] .st`);
    if (el) el.innerHTML = this.stateHtml(it);
  }
  stateHtml(it) {
    if (it.state === 'up') return `Yükleniyor %${Math.round(it.pct)} <div class="bar" style="height:4px;margin-top:3px;width:120px"><div style="width:${it.pct}%"></div></div>`;
    if (it.state === 'err') return '<span style="color:var(--err)">Yüklenemedi</span>';
    return human(it.size);
  }
  render() {
    const multi = !this.opts.single || this.opts.multiOk;
    this.el.innerHTML = this.items.map((it, i) => `<div class="file" draggable="${multi}" data-k="${i}">
      ${multi && this.items.length > 1 ? `<span class="handle" title="Sürükleyerek sıralayın">${icon('grip')}</span>` : ''}
      <div class="fi">${it.url ? `<img src="${it.url}" alt="">` : esc(extOf(it.name).toUpperCase().slice(0, 4))}</div>
      <div class="fn"><div title="${esc(it.name)}">${esc(it.name)}</div><div class="st">${this.stateHtml(it)}</div></div>
      <div class="acts">${multi && this.items.length > 1 ? `<button data-up title="Yukarı">${icon('up')}</button><button data-down title="Aşağı">${icon('down')}</button>` : ''}<button data-rm title="Kaldır">${icon('x')}</button></div></div>`).join('');
    $$('.file', this.el).forEach(row => {
      const i = +row.dataset.k;
      $('[data-rm]', row).onclick = () => { const it = this.items[i]; if (it.xhr && it.state === 'up') it.xhr.abort(); this.items.splice(i, 1); this.render(); this.onchange(); };
      const up = $('[data-up]', row), dn = $('[data-down]', row);
      if (up) up.onclick = () => this.move(i, i - 1);
      if (dn) dn.onclick = () => this.move(i, i + 1);
      row.ondragstart = e => { this.dragI = i; row.classList.add('dragging'); e.dataTransfer.effectAllowed = 'move'; };
      row.ondragend = () => row.classList.remove('dragging');
      row.ondragover = e => { if (this.dragI != null) { e.preventDefault(); row.classList.add('over'); } };
      row.ondragleave = () => row.classList.remove('over');
      row.ondrop = e => { e.preventDefault(); e.stopPropagation(); row.classList.remove('over'); if (this.dragI != null) this.move(this.dragI, i); this.dragI = null; };
    });
  }
  move(a, b) { if (b < 0 || b >= this.items.length) return; const [x] = this.items.splice(a, 1); this.items.splice(b, 0, x); this.render(); this.onchange(); }
  clear() { this.items = []; this.render(); this.onchange(); }
}

function makeDrop(el, t, fl) {
  const multi = t.files === 'multi' || t.files === 'single' || t.files === 'optional';
  el.innerHTML = `<div class="big">${icon('upload')}</div><b>Dosyaları buraya sürükleyin</b> veya <a>bilgisayardan seçin</a>
    <div class="muted">${t.accept ? 'Desteklenen: ' + esc(t.accept.replace(/\./g, '').toUpperCase().replace(/,/g, ', ')) : 'Her tür dosya'}${t.files === 'single' ? ' · birden fazla dosya seçerseniz her biri ayrı işlenir' : ''}${t.min_files > 1 ? ` · en az ${t.min_files} dosya` : ''} · Ctrl+V ile yapıştırabilirsiniz</div>`;
  el.onclick = () => pickFiles(multi, t.accept, fs => fl.add(fs));
  el.ondragover = e => { e.preventDefault(); el.classList.add('over'); };
  el.ondragleave = () => el.classList.remove('over');
  el.ondrop = e => { e.preventDefault(); el.classList.remove('over'); fl.add([...e.dataTransfer.files]); };
}

/* ------------------------------------------------------------------ form builder */
function renderForm(el, params, values, opts = {}) {
  values = values || {};
  const getFirstRef = opts.firstRef || (() => null);
  el.innerHTML = '';
  const state = {};
  params.forEach(p => state[p.name] = values[p.name] ?? p.default);
  const rows = {};
  for (const p of params) {
    const d = document.createElement('div');
    d.className = 'fld' + (p.type === 'checkbox' ? ' check' : '');
    d.dataset.name = p.name;
    const id = 'f_' + p.name + '_' + Math.random().toString(36).slice(2, 6);
    const v = state[p.name];
    const help = p.help ? `<div class="help">${esc(p.help)}</div>` : '';
    const req = p.required ? ' <span style="color:var(--err)">*</span>' : '';
    if (p.type === 'checkbox') d.innerHTML = `<label><input type="checkbox" id="${id}" ${v ? 'checked' : ''}> ${esc(p.label)}</label>${help}`;
    else if (p.type === 'select') d.innerHTML = `<label for="${id}">${esc(p.label)}${req}</label><select id="${id}">${p.options.map(o => `<option value="${esc(o.value)}" ${String(o.value) === String(v) ? 'selected' : ''}>${esc(o.label)}</option>`).join('')}</select>${help}`;
    else if (p.type === 'textarea') d.innerHTML = `<label for="${id}">${esc(p.label)}${req}</label><textarea id="${id}" rows="${p.rows || 5}" placeholder="${esc(p.placeholder || '')}" spellcheck="false">${esc(v)}</textarea>${help}`;
    else if (p.type === 'range') d.innerHTML = `<label for="${id}">${esc(p.label)} <span class="rv">${v}</span></label><input type="range" id="${id}" min="${p.min ?? 0}" max="${p.max ?? 100}" step="${p.step ?? 1}" value="${v}">${help}`;
    else if (p.type === 'color') d.innerHTML = `<label>${esc(p.label)}</label><div class="colorrow"><input type="color" id="${id}" value="${esc(v)}"><input class="in" value="${esc(v)}" data-hex></div>${help}`;
    else if (p.type === 'column' || p.type === 'sheet') d.innerHTML = `<label for="${id}">${esc(p.label)}${req}</label><select id="${id}" data-dyn="${p.type}"><option value="${esc(v)}">${v ? esc(v) : (p.type === 'sheet' ? 'İlk sayfa' : '— dosya seçince listelenir —')}</option></select>${help}`;
    else if (p.type === 'file') d.innerHTML = `<label>${esc(p.label)}</label><div class="row"><button class="btn sm" type="button" data-pick>${icon('upload')} Dosya seç</button><span class="muted" data-fname>${v ? 'seçildi' : 'seçilmedi'}</span><button class="btn sm ghost hidden" type="button" data-clear>${icon('x')}</button></div>${help}`;
    else d.innerHTML = `<label for="${id}">${esc(p.label)}${req}</label><input type="${p.type === 'password' ? 'password' : p.type === 'number' || p.type === 'int' ? 'number' : 'text'}" id="${id}" value="${esc(v)}" placeholder="${esc(p.placeholder || '')}" ${p.min != null ? `min="${p.min}"` : ''} ${p.max != null ? `max="${p.max}"` : ''} ${p.type === 'int' ? 'step="1"' : p.type === 'number' ? 'step="any"' : ''} ${p.type === 'password' ? 'autocomplete="new-password"' : 'autocomplete="off"'}>${help}`;
    el.appendChild(d);
    rows[p.name] = d;
    const input = $('input,select,textarea', d);
    const fire = () => { vis(); opts.onchange && opts.onchange(state, p.name); };
    if (p.type === 'checkbox') input.onchange = () => { state[p.name] = input.checked; fire(); };
    else if (p.type === 'range') input.oninput = () => { state[p.name] = +input.value; $('.rv', d).textContent = input.value; fire(); };
    else if (p.type === 'color') {
      const hx = $('[data-hex]', d);
      input.oninput = () => { state[p.name] = input.value; hx.value = input.value; fire(); };
      hx.oninput = () => { if (/^#[0-9a-f]{6}$/i.test(hx.value)) { state[p.name] = hx.value; input.value = hx.value; fire(); } };
    } else if (p.type === 'file') {
      $('[data-pick]', d).onclick = () => pickFiles(false, p.accept || '', async fs => {
        if (!fs.length) return;
        const fname = $('[data-fname]', d); fname.textContent = 'yükleniyor…';
        try {
          const r = await fetch('/api/upload?name=' + encodeURIComponent(fs[0].name), { method: 'POST', body: fs[0], headers: { 'X-Panel': '1' } });
          const j = await r.json(); state[p.name] = j.ref; fname.textContent = fs[0].name; $('[data-clear]', d).classList.remove('hidden'); fire();
        } catch (e) { fname.textContent = 'hata'; }
      });
      $('[data-clear]', d).onclick = () => { state[p.name] = ''; $('[data-fname]', d).textContent = 'seçilmedi'; $('[data-clear]', d).classList.add('hidden'); fire(); };
    } else {
      const ev = p.type === 'select' || p.type === 'column' || p.type === 'sheet' ? 'onchange' : 'oninput';
      input[ev] = () => { state[p.name] = input.value; fire(); if (p.type === 'sheet') loadDyn(); };
    }
  }
  function vis() {
    for (const p of params) {
      if (!p.show_if || opts.hidden?.includes(p.name)) { if (opts.hidden?.includes(p.name)) rows[p.name].classList.add('hidden'); continue; }
      const ok = Object.entries(p.show_if).every(([k, vals]) => vals.map(String).includes(String(state[k])));
      rows[p.name].classList.toggle('hidden', !ok);
    }
  }
  async function loadDyn() {
    const ref = getFirstRef();
    const dyn = params.filter(p => p.type === 'column' || p.type === 'sheet');
    if (!ref || !dyn.length) return;
    const sheetP = params.find(p => p.type === 'sheet');
    try {
      const info = await API.post('/api/inspect', { ref, sheet: sheetP ? state[sheetP.name] : undefined });
      if (info.type !== 'table') return;
      for (const p of dyn) {
        const sel = $('select', rows[p.name]);
        const cur = state[p.name];
        if (p.type === 'sheet') {
          sel.innerHTML = (info.sheets.length ? info.sheets : ['(tek sayfa)']).map(s => `<option value="${info.sheets.length ? esc(s) : ''}" ${s === cur ? 'selected' : ''}>${esc(s)}</option>`).join('');
          if (!cur && info.sheets.length) state[p.name] = info.sheets[0];
          rows[p.name].classList.toggle('hidden', info.sheets.length < 2 && !p.show_if);
        } else {
          const opt = (p.required ? '' : '<option value="">— seçilmedi —</option>') + info.columns.map((c, i) => `<option value="${esc(c)}" ${c === cur ? 'selected' : ''}>${String.fromCharCode(65 + (i % 26))}: ${esc(c)}</option>`).join('');
          sel.innerHTML = opt;
          if (!info.columns.includes(cur)) state[p.name] = p.required ? (info.columns[guessCol(p, info.columns)] || '') : '';
          sel.value = state[p.name];
        }
      }
      if (opts.onInspect) opts.onInspect(info);
    } catch (e) { /* not a table */ }
  }
  function guessCol(p, cols) {
    const n = cols.map(c => trNorm(c));
    const pats = p.name === 'column' ? ['fiyat', 'price', 'tutar', 'barkod', 'barcode', 'ean', 'kod', 'code'] : [];
    for (const k of pats) { const i = n.findIndex(c => c.includes(k)); if (i >= 0) return i; }
    return 0;
  }
  vis();
  return { state, refresh: loadDyn, rows, vis };
}

/* ------------------------------------------------------------------ tool page */
function viewTool(v, id, query) {
  const t = S.byId[id];
  if (!t) { v.innerHTML = '<div class="empty">Araç bulunamadı</div>'; return; }
  const c = S.catById[t.category] || {};
  const missing = (t.missing || []).map(k => (S.deps[k] || {}).label || k);
  const missOpt = (t.missing_optional || []).filter(k => !['office', 'sevenzip', 'calibre'].includes(k) || true).map(k => (S.deps[k] || {}).label || k);
  let html = `<div class="thead"><div class="ti ${well(t.category)}">${icon(c.icon)}</div><div class="grow">
    <div class="crumb"><a href="#/">Ana sayfa</a> / <a href="#/k/${c.id}">${esc(c.name)}</a></div>
    <div class="row"><h1>${esc(t.name)}</h1><button class="ibtn fav ${isFav(t.id) ? 'on' : ''}" data-fav="${t.id}" title="Favorilere ekle" aria-label="Favorilere ekle" style="width:38px;height:38px;border-radius:12px">${icon('star')}</button></div>
    <p class="sub" style="margin:4px 0 8px">${esc(t.desc)}</p>
    <div class="row">${t.internet === 'required' ? `<span class="badge warn">${icon('wifi')} İnternet gerekir</span>` : t.internet === 'optional' ? `<span class="badge">${icon('wifi')} İnternet isteğe bağlı</span>` : `<span class="badge ok">${icon('check')} Çevrimdışı çalışır</span>`}
    ${t.files === 'multi' ? `<span class="badge pri">Toplu işlem</span>` : ''}${t.chainable ? `<span class="badge">${icon('chain')} Zincirlenebilir</span>` : ''}</div></div></div>`;
  if (missing.length) html += `<div class="note err">${icon('alert')}<div><b>Bu araç için eksik bileşen var:</b> ${esc(missing.join(', '))}.<br><a href="#/sistem">Ayarlar</a> sayfasından tek tıkla kurabilirsiniz.</div></div>`;
  else if (missOpt.length) html += `<div class="note warn">${icon('info')}<div>Daha iyi sonuç için önerilen bileşen: <b>${esc(missOpt.join(', '))}</b> — <a href="#/sistem">Ayarlar</a></div></div>`;
  if (t.note) html += `<div class="note">${icon('info')}<div>${esc(t.note)}</div></div>`;
  if (t.widget) {
    v.innerHTML = html + '<div id="wbox"></div>';
    bindFavBtn(v);
    addRecent(t.id);
    const w = WIDGETS[t.widget];
    if (w) S.view = w($('#wbox'), { toast, copyText, downloadText, API }) || {};
    return;
  }
  const hasFiles = t.files !== 'none';
  const noFileLayout = !hasFiles || (t.files === 'optional');
  html += `<div class="tlayout ${hasFiles && !noFileLayout ? '' : ''}" id="tl">
    <div id="leftCol">
      ${hasFiles ? `<div class="drop" id="drop"></div><div class="files" id="files"></div><div id="extraUi"></div>` : ''}
      ${noFileLayout ? `<div class="card pad" id="formCard" style="${hasFiles ? 'margin-top:14px' : ''}"><div class="panel-title">${icon('settings')} Ayarlar</div><div class="form" id="form"></div>${runBar(t)}</div>` : ''}
      <div id="result"></div></div>
    ${noFileLayout ? `<div id="rightCol"><div class="sticky" id="liveBox"></div></div>` : `<div><div class="card pad sticky"><div class="panel-title">${icon('settings')} Ayarlar</div><div class="form" id="form"></div>${runBar(t)}<div id="progBox"></div></div></div>`}
  </div>`;
  v.innerHTML = html;
  bindFavBtn(v);
  const fl = hasFiles ? new FileList($('#files'), { accept: t.accept, single: false }) : null;
  if (fl) makeDrop($('#drop'), t, fl);
  let extra = null;
  const hidden = [];
  if (t.ui === 'convert') hidden.push('target');
  const form = renderForm($('#form'), t.params, query.hedef ? { target: query.hedef } : {}, {
    hidden, firstRef: () => fl && fl.items.find(i => i.ref)?.ref,
    onchange: () => { if (t.live) liveRun(); },
  });
  if (t.ui === 'convert') extra = convertUi($('#extraUi'), fl, form, query);
  if (t.ui === 'pdf_pages') extra = pdfPagesUi($('#extraUi'), fl);
  if (extra && extra.onGraph) S.view = { onGraph: extra.onGraph };
  if (fl) {
    fl.onchange = (ev, it) => {
      if (ev === 'uploaded' && fl.items[0] === it) form.refresh();
      if (!ev && fl.items.length && fl.items[0].ref) form.refresh();
      extra && extra.update && extra.update(ev, it);
      if (t.live && ev === 'uploaded') liveRun();
    };
    if (S.handoff) {
      const h = S.handoff; S.handoff = null;
      if (h.files) fl.add(h.files); else if (h.refs) fl.addRefs(h.refs);
    }
    if (query.ice) {   // files that came from "Open in app" in the desktop right-click menu
      API.get('/api/local/import/' + encodeURIComponent(query.ice)).then(r => fl.addRefs(r.files)).catch(e => toast(esc(e.message), 'err'));
    }
    const onPaste = e => { const fs = [...(e.clipboardData?.files || [])]; if (fs.length && !e.target.closest('textarea,input')) { fl.add(fs); e.preventDefault(); } };
    document.addEventListener('paste', onPaste);
    S.view = { ...(S.view || {}), destroy() { document.removeEventListener('paste', onPaste); } };
  }
  const resultEl = $('#result');
  const progBox = $('#progBox') || resultEl;
  const liveBox = $('#liveBox');
  let liveTimer = null, liveSeq = 0;
  async function liveRun() {
    clearTimeout(liveTimer);
    liveTimer = setTimeout(async () => {
      const seq = ++liveSeq;
      try {
        const refs = fl ? fl.items.filter(i => i.ref).map(i => i.ref) : [];
        const r = await API.post('/api/run/' + t.id, { refs, params: form.state, sync: true, preview: true });
        if (seq === liveSeq) showLive(r);
      } catch (e) { if (seq === liveSeq) liveBox.innerHTML = `<div class="note err">${icon('alert')}<div>${esc(e.message)}</div></div>`; }
    }, 300);
  }
  function showLive(r) {
    liveBox.innerHTML = '';
    if (!r.text && !r.html) { liveBox.innerHTML = `<div class="card empty">${icon('play')}<div>Sonuç burada görünecek</div></div>`; return; }
    const card = document.createElement('div'); card.className = 'card';
    card.innerHTML = `<div class="rhead" style="padding:12px 16px"><b>Sonuç</b><span class="muted" style="font-size:12px">yazdıkça güncellenir</span></div>`;
    appendTextHtml(card, r, t);
    liveBox.appendChild(card);
  }
  if (noFileLayout && liveBox) { if (t.live) liveRun(); else liveBox.innerHTML = `<div class="card empty">${icon('play')}<div>Ayarları yapıp <b>Çalıştır</b>'a basın.<br>Sonuç burada görünecek.</div></div>`; }
  $('#runBtn').onclick = async () => {
    const btn = $('#runBtn');
    try {
      if (missing.length) throw new Error('Önce eksik bileşenleri kurun (Ayarlar).');
      if (fl && (t.files === 'single' || t.files === 'multi') && !fl.items.length) throw new Error('Lütfen önce dosya ekleyin.');
      if (fl && t.min_files > 1 && fl.items.length < t.min_files) throw new Error(`Bu araç en az ${t.min_files} dosya gerektirir.`);
      for (const p of t.params) if (p.required && !String(form.state[p.name] ?? '').trim() && !form.rows[p.name].classList.contains('hidden')) throw new Error(`"${p.label}" alanını doldurun.`);
      if (t.ui === 'convert' && !form.state.target) throw new Error('Hedef formatı seçin.');
      btn.disabled = true;
      const params = { ...form.state };
      if (extra && extra.params) Object.assign(params, extra.params());
      const outBox = noFileLayout ? liveBox : resultEl;
      progress(progBox, 0, 'Dosyalar yükleniyor…', true);
      const refs = fl ? await fl.ready() : [];
      addRecent(t.id);
      if (t.files === 'none' || (t.files === 'optional' && !refs.length && t.output === 'text')) {
        progBox.innerHTML = '';
        const r = await API.post('/api/run/' + t.id, { refs, params, sync: true });
        noFileLayout ? showResult(r, outBox, t) : showResult(r, resultEl, t);
      } else if (t.files === 'optional' && !refs.length) {
        progBox.innerHTML = '';
        const r = await API.post('/api/run/' + t.id, { refs, params, sync: true });
        showResult(r, outBox, t);
      } else {
        const { job_id } = await API.post('/api/run/' + t.id, { refs, params });
        const job = await trackJob(job_id, t, progBox);
        progBox.innerHTML = '';
        showResult(job, outBox, t);
      }
    } catch (e) {
      progBox.innerHTML = '';
      toast(esc(e.message), 'err', 6000);
    } finally { btn.disabled = false; }
  };
}
function runBar(t) {
  const label = t.live ? 'Çalıştır' : t.ui === 'convert' || t.ui === 'alias' ? 'Dönüştür' : 'Çalıştır';
  return `<div class="runbar"><button class="btn pri big" id="runBtn">${icon('play')} ${label}</button></div>`;
}
function bindFavBtn(v) { $$('.thead [data-fav]', v).forEach(b => b.onclick = () => toggleFav(b.dataset.fav)); }
function progress(el, pct, msg, indet, onCancel) {
  el.innerHTML = `<div class="prog"><div class="bar ${indet ? 'indet' : ''}"><div style="width:${pct}%"></div></div>
    <div class="msg"><span>${esc(msg || '')}</span><span>${indet ? '' : '%' + Math.round(pct)}</span></div>
    ${onCancel ? `<button class="btn sm ghost danger" style="margin-top:8px" data-cancel>${icon('stop')} İptal</button>` : ''}</div>`;
  if (onCancel) $('[data-cancel]', el).onclick = onCancel;
}
async function trackJob(id, t, el) {
  S.running[id] = { tool: t.id, name: t.name, progress: 0 };
  renderSideJobs();
  let cancelled = false;
  const cancel = async () => { cancelled = true; try { await API.post(`/api/jobs/${id}/cancel`); } catch (e) {} };
  try {
    while (true) {
      const j = await API.get('/api/jobs/' + id);
      S.running[id].progress = j.progress;
      renderSideJobs();
      if (el && el.isConnected) progress(el, j.progress, j.message, j.status === 'queued', cancelled ? null : cancel);
      if (!['queued', 'running'].includes(j.status)) {
        if (!el || !el.isConnected) {
          if (j.status === 'done') toast(`✓ <b>${esc(t.name)}</b> tamamlandı. <a href="#/gecmis">Geçmişte gör</a>`, 'ok', 7000);
          else if (j.status === 'error') toast(`<b>${esc(t.name)}</b>: ${esc(j.error)}`, 'err', 8000);
        }
        return j;
      }
      await sleep(j.progress > 0 ? 400 : 250);
    }
  } finally { delete S.running[id]; renderSideJobs(); }
}

/* ------------------------------------------------------------------ results */
function previewKind(name) {
  const e = extOf(name);
  if (IMG_EXT.includes(e) || e === 'avif') return 'img';
  if (['mp4', 'webm', 'mov', 'm4v', 'ogv'].includes(e)) return 'video';
  if (['mp3', 'wav', 'ogg', 'm4a', 'aac', 'opus', 'flac', 'oga'].includes(e)) return 'audio';
  if (e === 'pdf') return 'pdf';
  if (['txt', 'csv', 'json', 'xml', 'md', 'srt', 'vtt', 'html', 'htm', 'css', 'js', 'yaml', 'toml', 'sql', 'diff', 'tsv', 'log'].includes(e)) return 'text';
  return '';
}
function preview(o) {
  const k = previewKind(o.name), url = fileUrl(o.ref);
  if (k === 'img') return modal(esc(o.name), `<img src="${url}">`, true);
  if (k === 'video') return modal(esc(o.name), `<video src="${url}" controls autoplay></video>`, true);
  if (k === 'audio') return modal(esc(o.name), `<audio src="${url}" controls autoplay style="width:100%"></audio>`);
  if (k === 'pdf' || extOf(o.name) === 'html') return modal(esc(o.name), `<iframe src="${url}"></iframe>`, true);
  if (k === 'text') fetch(url).then(r => r.text()).then(tx => modal(esc(o.name), `<pre style="white-space:pre-wrap;font-family:var(--mono);font-size:13px;max-height:70vh;overflow:auto">${esc(tx.slice(0, 300000))}</pre>`, true));
}
function sizeCmp(a, b) {
  if (!a || !b) return '';
  const d = (b - a) / a * 100;
  if (Math.abs(d) < 0.5) return '<span class="muted">(aynı boyut)</span>';
  return `<span class="save ${d <= 0 ? 'good' : 'bad'}">${d <= 0 ? '−' : '+'}%${Math.abs(d).toFixed(Math.abs(d) < 10 ? 1 : 0).replace('.', ',')}</span>`;
}
function showResult(j, el, t) {
  el.innerHTML = '';
  const card = document.createElement('div');
  card.className = 'card result';
  if (j.status === 'error' || j.status === 'cancelled') {
    card.innerHTML = `<div class="rhead"><div class="okicon err">${icon(j.status === 'cancelled' ? 'stop' : 'alert')}</div><div class="grow"><b>${j.status === 'cancelled' ? 'İşlem iptal edildi' : 'İşlem tamamlanamadı'}</b>
      <div style="white-space:pre-wrap;color:var(--text2);font-size:13.5px;margin-top:4px">${esc(j.error || '')}</div></div></div>`;
    el.appendChild(card); return;
  }
  const outs = j.outputs || [];
  const tot = j.out_size || 0, inn = j.in_size || 0;
  const showCmp = inn && tot && outs.some(o => o.src_size);
  card.innerHTML = `<div class="rhead"><div class="okicon">${icon('check')}</div><div class="grow"><b>İşlem tamamlandı</b>
      <div class="muted" style="font-size:13px">${outs.length ? outs.length + ' dosya · ' + human(tot) : ''}${showCmp ? ` · ${human(inn)} → ${human(tot)} ${sizeCmp(inn, tot)}` : ''}${j.elapsed ? ' · ' + j.elapsed + ' sn' : ''}</div></div>
      <div class="row">${outs.length ? `<button class="btn pri" data-saveall title="Dosyayı doğrudan bilgisayarınızın İndirilenler klasörüne kaydeder">${icon('save')} ${outs.length > 1 ? 'Tümünü Kaydet' : 'Kaydet'}</button>` : ''}
      ${outs.length === 1 ? `<a class="btn" href="${fileUrl(outs[0].ref, 1)}" download="${esc(outs[0].name.split('/').pop())}">${icon('download')} Tarayıcıyla İndir</a>` : ''}
      ${outs.length > 1 ? `<a class="btn" href="/api/zip/${j.id}" download>${icon('zip')} ZIP İndir</a>` : ''}
      ${outs.length ? `<button class="btn" data-open title="Çıktı klasörünü Windows Gezgini'nde aç">${icon('open')} Klasörde Aç</button>` : ''}</div></div>`;
  const imgs = outs.filter(o => previewKind(o.name) === 'img');
  if (imgs.length && imgs.length <= 3 && outs.length <= 4) {
    const pv = document.createElement('div');
    pv.style.cssText = 'display:flex;gap:12px;justify-content:center;flex-wrap:wrap;padding:16px;background:repeating-conic-gradient(var(--bg2) 0 25%, var(--card) 0 50%) 0 0/18px 18px;border-bottom:1px solid var(--line)';
    pv.innerHTML = imgs.map(o => `<img src="${fileUrl(o.ref)}" style="max-width:${imgs.length > 1 ? 260 : 420}px;max-height:300px;object-fit:contain;border-radius:8px;box-shadow:var(--shadow);cursor:zoom-in" data-big="${esc(o.ref)}">`).join('');
    card.appendChild(pv);
    $$('[data-big]', pv).forEach(im => im.onclick = () => preview(outs.find(o => o.ref === im.dataset.big)));
  }
  if (outs.length) {
    const list = document.createElement('div'); list.className = 'outs';
    list.innerHTML = outs.slice(0, 500).map((o, i) => {
      const k = previewKind(o.name);
      return `<div class="out"><div class="fi" data-pv="${i}" title="Önizle">${k === 'img' ? `<img src="${fileUrl(o.ref)}" loading="lazy">` : esc(extOf(o.name).toUpperCase().slice(0, 4))}</div>
      <div class="fn"><div title="${esc(o.name)}">${esc(o.name)}</div><div class="sz">${o.src_size ? `${human(o.src_size)} → <b>${human(o.size)}</b> ${sizeCmp(o.src_size, o.size)}` : human(o.size)}</div></div>
      ${k ? `<button class="btn sm ghost" data-pv="${i}" title="Önizle">${icon('eye')}</button>` : ''}<button class="btn sm" data-save="${i}" title="İndirilenler klasörüne kaydet">${icon('save')} Kaydet</button><a class="btn sm ghost" href="${fileUrl(o.ref, 1)}" download="${esc(o.name.split('/').pop())}" title="Tarayıcıyla indir">${icon('download')}</a></div>`;
    }).join('') + (outs.length > 500 ? `<div class="muted" style="padding:8px">… ve ${outs.length - 500} dosya daha (ZIP ile indirin)</div>` : '');
    card.appendChild(list);
    $$('[data-pv]', list).forEach(b => b.onclick = () => preview(outs[+b.dataset.pv]));
    $$('[data-save]', list).forEach(b => b.onclick = () => saveLocal({ refs: [outs[+b.dataset.save].ref] }));
  }
  appendTextHtml(card, j, t);
  if (outs.length && t) {
    const exts = [...new Set(outs.map(o => extOf(o.name)))];
    const cands = S.tools.filter(x => x.chainable && x.id !== t.id && x.ui !== 'alias' && x.missing.length === 0 && exts.every(e => acceptsExt(x, e)));
    if (cands.length) {
      const cb = document.createElement('div'); cb.className = 'chainbox';
      cb.innerHTML = `${icon('chain')}<b>Sonucu başka araçla işle:</b><select class="in" style="max-width:320px;height:36px">${cands.map(x => `<option value="${x.id}">${esc(x.name)}</option>`).join('')}</select><button class="btn sm pri">Gönder ${icon('arrow')}</button>`;
      $('button', cb).onclick = () => { S.handoff = { refs: outs }; location.hash = '#/t/' + $('select', cb).value; };
      card.appendChild(cb);
    }
  }
  el.appendChild(card);
  const sa = $('[data-saveall]', card);
  if (sa) sa.onclick = () => saveLocal(outs.length === 1 ? { refs: [outs[0].ref] } : { job: j.id });
  const ob = $('[data-open]', card);
  if (ob) ob.onclick = () => API.post('/api/open/' + j.id).catch(e => toast(esc(e.message), 'err'));
  card.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
}
async function saveLocal(body) {
  try {
    const r = await API.post('/api/save', body);
    toast(`✓ ${r.count > 1 ? r.count + ' dosya kaydedildi' : 'Kaydedildi'}:<br><b style="word-break:break-all">${esc(r.path)}</b>`, 'ok', 7000);
  } catch (e) { toast(esc(e.message), 'err'); }
}
function appendTextHtml(card, j, t) {
  if (j.html) {
    const d = document.createElement('div'); d.className = 'htmlout';
    const fr = document.createElement('iframe');
    fr.setAttribute('sandbox', 'allow-same-origin');
    fr.srcdoc = `<!doctype html><meta charset="utf-8"><style>body{font-family:Segoe UI,Arial,sans-serif;margin:12px;color:#111;font-size:14px}</style>${j.html}`;
    fr.onload = () => { try { fr.style.height = Math.min(900, fr.contentDocument.body.scrollHeight + 30) + 'px'; } catch (e) {} };
    d.appendChild(fr); card.appendChild(d);
  }
  if (j.text) {
    const d = document.createElement('div'); d.className = 'textout';
    d.innerHTML = `<div class="tbtns"><button class="btn sm" data-c>${icon('copy')} Kopyala</button><button class="btn sm" data-d>${icon('download')} .txt</button></div><pre></pre>`;
    $('pre', d).textContent = j.text;
    $('[data-c]', d).onclick = () => copyText(j.text);
    $('[data-d]', d).onclick = () => downloadText((t ? t.id : 'sonuc') + '.txt', j.text);
    card.appendChild(d);
  }
}

/* ------------------------------------------------------------------ custom UI: universal converter */
function convertUi(el, fl, form, query) {
  let chosen = query.hedef || '';
  const draw = () => {
    if (!S.graph) { el.innerHTML = '<div class="muted" style="margin-top:12px">Format listesi yükleniyor…</div>'; return; }
    const exts = [...new Set(fl.items.map(i => extOf(i.name)))];
    if (!exts.length) {
      const F = S.graph.formats, fams = S.graph.families, names = S.graph.family_names;
      el.innerHTML = `<div class="card pad" style="margin-top:14px"><div class="panel-title">${icon('convert')} Desteklenen formatlar</div>` +
        Object.entries(fams).filter(([k]) => k).map(([k, list]) => `<div style="margin-bottom:10px"><b>${esc(names[k] || k)}:</b> <span class="muted">${list.map(x => x.toUpperCase()).join(', ')}</span></div>`).join('') +
        (query.kaynak ? `<div class="note">${icon('info')}<div><b>${esc(query.kaynak.toUpperCase())}</b> dosyanızı yükleyin; hedef: <b>${esc((query.hedef || '').toUpperCase())}</b></div></div>` : '') + '</div>';
      return;
    }
    const sets = exts.map(e => (S.graph.formats[e] || { targets: [] }).targets);
    let common = sets[0].filter(t => sets.every(s => s.some(x => x.fmt === t.fmt)));
    if (!common.length) { el.innerHTML = `<div class="note err" style="margin-top:12px">${icon('alert')}<div>${exts.map(e => '.' + e).join(', ')} için ortak hedef format yok${exts.some(e => !S.graph.formats[e]) ? ' (desteklenmeyen dosya türü)' : ''}. Aynı türdeki dosyaları birlikte yükleyin.</div></div>`; form.state.target = ''; return; }
    if (!common.some(t => t.fmt === chosen)) chosen = '';
    form.state.target = chosen;
    const fam = (S.graph.formats[exts[0]] || {}).family_name || '';
    el.innerHTML = `<div class="card pad" style="margin-top:14px"><div class="panel-title">${icon('convert')} ${esc(exts.map(e => e.toUpperCase()).join(', '))} (${esc(fam)}) → Hedef format seçin</div>
      <div class="chips">${common.map(t => `<span class="chip ${t.fmt === chosen ? 'on' : ''} ${t.ok ? '' : 'dis'}" data-f="${t.fmt}" title="${t.ok ? '' : 'Gerekli bileşen eksik: ' + esc(t.needs.join(', '))}">${t.fmt.toUpperCase().replace('-ANIM', ' (animasyon)')}${t.ok ? '' : ' <small>⚠</small>'}</span>`).join('')}</div>
      <div class="muted" style="font-size:12.5px;margin-top:10px">${common.length} hedef format · ⚠ işaretliler için Ayarlar'dan bileşen kurmanız gerekir</div></div>`;
    $$('[data-f]', el).forEach(c => c.onclick = () => { chosen = c.dataset.f; form.state.target = chosen; draw(); });
  };
  draw();
  return { update: draw, onGraph: draw, params: () => ({ target: chosen }) };
}

/* ------------------------------------------------------------------ custom UI: PDF page editor */
function pdfPagesUi(el, fl) {
  let spec = [], ref = null, thumbs = {};
  const draw = () => {
    if (!ref) { el.innerHTML = ''; return; }
    el.innerHTML = `<div class="card pad" style="margin-top:14px"><div class="row"><div class="panel-title" style="margin:0">${icon('file')} Sayfalar (${spec.length})</div>
      <span class="muted" style="font-size:12.5px">Sürükleyerek sıralayın · üzerine gelip döndürün/silin</span><span class="grow"></span>
      <button class="btn sm" data-a="rotall">${icon('rotate')} Tümünü döndür</button><button class="btn sm" data-a="rev">Ters çevir</button><button class="btn sm" data-a="reset">Sıfırla</button></div>
      <div class="pages">${spec.map((s, i) => `<div class="pg ${s.blank ? 'blank' : ''}" draggable="true" data-i="${i}">
        <img src="${s.blank ? '' : thumbs[s.p] || ''}" style="transform:rotate(${s.r || 0}deg)"><div class="pn">${s.blank ? '—' : 'Sayfa ' + s.p}${s.r ? ' · ' + s.r + '°' : ''}</div>
        <div class="pa"><button data-r="${i}" title="Döndür">${icon('rotate')}</button><button data-b="${i}" title="Sonrasına boş sayfa ekle">${icon('plus')}</button><button data-d="${i}" title="Sil">${icon('trash')}</button></div></div>`).join('')}</div></div>`;
    $$('[data-r]', el).forEach(b => b.onclick = () => { const s = spec[+b.dataset.r]; s.r = ((s.r || 0) + 90) % 360; draw(); });
    $$('[data-d]', el).forEach(b => b.onclick = () => { spec.splice(+b.dataset.d, 1); draw(); });
    $$('[data-b]', el).forEach(b => b.onclick = () => { spec.splice(+b.dataset.b + 1, 0, { blank: true }); draw(); });
    $('[data-a=rotall]', el).onclick = () => { spec.forEach(s => s.r = ((s.r || 0) + 90) % 360); draw(); };
    $('[data-a=rev]', el).onclick = () => { spec.reverse(); draw(); };
    $('[data-a=reset]', el).onclick = () => { spec = Object.keys(thumbs).map(p => ({ p: +p, r: 0 })); draw(); };
    let drag = null;
    $$('.pg', el).forEach(pg => {
      const i = +pg.dataset.i;
      pg.ondragstart = e => { drag = i; e.dataTransfer.effectAllowed = 'move'; };
      pg.ondragover = e => { e.preventDefault(); pg.classList.add('over'); };
      pg.ondragleave = () => pg.classList.remove('over');
      pg.ondrop = e => { e.preventDefault(); e.stopPropagation(); pg.classList.remove('over'); if (drag == null || drag === i) return; const [x] = spec.splice(drag, 1); spec.splice(i, 0, x); drag = null; draw(); };
    });
  };
  const load = async () => {
    const it = fl.items.find(i => i.ref);
    if (!it) { ref = null; draw(); return; }
    if (it.ref === ref) return;
    ref = it.ref;
    el.innerHTML = '<div class="muted" style="margin-top:12px">Sayfalar hazırlanıyor…</div>';
    try {
      const r = await API.post('/api/pdf/thumbs', { ref });
      thumbs = {}; r.pages.forEach(p => thumbs[p.n] = fileUrl(p.ref));
      spec = r.pages.map(p => ({ p: p.n, r: 0 }));
      draw();
    } catch (e) { el.innerHTML = `<div class="note err" style="margin-top:12px">${icon('alert')}<div>${esc(e.message)}</div></div>`; }
  };
  return { update: () => load(), params: () => ({ _spec: spec.length ? JSON.stringify(spec) : '' }) };
}

/* ------------------------------------------------------------------ history */
async function viewHistory(v) {
  v.innerHTML = `<div class="row"><div><h1>İşlem Geçmişi</h1><p class="sub" style="margin:0">Tüm işlemleriniz ve çıktılarınız bilgisayarınızda saklanır.</p></div><span class="grow"></span>
    <input class="in" id="hq" placeholder="Geçmişte ara…" style="max-width:240px"><button class="btn danger" id="hclear">${icon('trash')} Tümünü temizle</button></div><div class="card" style="margin-top:16px;overflow:auto" id="hl"><div class="empty">Yükleniyor…</div></div>`;
  const load = async () => {
    const d = await API.get('/api/history?q=' + encodeURIComponent($('#hq').value));
    const el = $('#hl');
    if (!d.items.length) { el.innerHTML = `<div class="empty">${icon('history')}<div>Henüz kayıt yok</div></div>`; return; }
    el.innerHTML = `<table class="t"><thead><tr><th>Tarih</th><th>Araç</th><th>Girdi</th><th>Çıktı</th><th>Durum</th><th></th></tr></thead><tbody>${d.items.map(h => {
      const st = { done: ['var(--ok)', 'Tamamlandı'], error: ['var(--err)', 'Hata'], cancelled: ['var(--text3)', 'İptal'] }[h.status] || ['var(--warn)', h.status];
      const dt = new Date(h.created * 1000);
      return `<tr><td style="white-space:nowrap">${dt.toLocaleDateString((I18N.lang === 'en' ? 'en-US' : 'tr-TR'))} <span class="muted">${dt.toLocaleTimeString((I18N.lang === 'en' ? 'en-US' : 'tr-TR'), { hour: '2-digit', minute: '2-digit' })}</span></td>
        <td><a href="#/t/${h.tool}">${esc(h.tool_name)}</a></td>
        <td style="max-width:260px"><div style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="${esc(h.inputs.map(i => i.name).join(', '))}">${esc(h.inputs.map(i => i.name).join(', ') || '—')}</div><span class="muted" style="font-size:12px">${h.in_size ? human(h.in_size) : ''}</span></td>
        <td>${h.outputs.length ? `${h.outputs.length} dosya<br><span class="muted" style="font-size:12px">${human(h.out_size)} ${h.in_size ? sizeCmp(h.in_size, h.out_size) : ''}</span>` : '—'}</td>
        <td><span class="dotst" style="background:${st[0]}"></span>${st[1]}${h.status === 'error' ? `<div class="muted" style="font-size:12px;max-width:220px">${esc(h.message).slice(0, 120)}</div>` : ''}</td>
        <td style="white-space:nowrap;text-align:right">${h.outputs.length && h.available ? `<button class="btn sm" data-show="${h.id}">${icon('eye')} Dosyalar</button> <a class="btn sm" href="/api/zip/${h.id}" title="ZIP indir">${icon('zip')}</a> <button class="btn sm" data-open="${h.id}" title="Klasörde aç">${icon('open')}</button>` : h.outputs.length ? '<span class="muted" style="font-size:12px">dosyalar silinmiş</span>' : ''}
        <button class="btn sm ghost danger" data-del="${h.id}" title="Sil">${icon('trash')}</button></td></tr>`;
    }).join('')}</tbody></table>`;
    $$('[data-del]', el).forEach(b => b.onclick = async () => { await API.del('/api/history/' + b.dataset.del); load(); });
    $$('[data-open]', el).forEach(b => b.onclick = () => API.post('/api/open/' + b.dataset.open).catch(e => toast(esc(e.message), 'err')));
    $$('[data-show]', el).forEach(b => b.onclick = async () => {
      const j = await API.get('/api/jobs/' + b.dataset.show);
      const box = document.createElement('div');
      modal(esc(j.tool_name), box, true);
      showResult(j, box, S.byId[j.tool]);
    });
  };
  $('#hq').oninput = () => { clearTimeout(S.hqT); S.hqT = setTimeout(load, 250); };
  $('#hclear').onclick = async () => { if (!confirm('Tüm geçmiş ve çıktı dosyaları silinsin mi?')) return; await API.del('/api/history'); load(); toast('Geçmiş temizlendi', 'ok'); };
  load().catch(e => $('#hl').innerHTML = `<div class="note err">${esc(e.message)}</div>`);
}

/* ------------------------------------------------------------------ tool chains */
const CHAIN_PRESETS = [
  { name: 'Ürün fotoğrafı hazırla (1200px + logo yazısı + WEBP)', steps: [{ tool: 'img_resize', params: { mode: 'box', width: 1200, height: 1200 } }, { tool: 'img_watermark', params: { text: 'www.ornekfirma.com.tr', pos: 'br', size: 30 } }, { tool: 'img_compress', params: { format: 'webp' } }] },
  { name: 'PDF birleştir + sayfa numarası + sıkıştır', steps: [{ tool: 'pdf_merge', params: {} }, { tool: 'pdf_pagenum', params: { fmt: 'Sayfa {n} / {t}' } }, { tool: 'pdf_compress', params: { level: 'medium' } }] },
  { name: 'Taranmış belge → aranabilir ve küçük PDF', steps: [{ tool: 'ocr', params: { output: 'pdf' } }, { tool: 'pdf_compress', params: { level: 'medium' } }] },
  { name: 'Video → WhatsApp (16 MB) ', steps: [{ tool: 'video_compress', params: { mode: 'size', target_mb: 15, res: '720' } }] },
  { name: 'Görselleri PDF yap + filigran + şifrele', steps: [{ tool: 'img_to_pdf', params: {} }, { tool: 'pdf_watermark', params: { text: 'GİZLİ' } }, { tool: 'pdf_encrypt', params: { password: '' } }] },
];
function viewChain(v) {
  const chainable = S.tools.filter(t => t.chainable && t.ui !== 'alias');
  let steps = [];
  v.innerHTML = `<h1>Zincirleme İşlem</h1><p class="sub">Birden fazla aracı sırayla çalıştırın: her adımın çıktısı bir sonraki adımın girdisi olur. Sık kullandığınız zincirleri kaydedebilirsiniz.</p>
    <div class="tlayout"><div><div class="drop" id="drop"></div><div class="files" id="files"></div><div id="result"></div></div>
    <div><div class="card pad sticky"><div class="panel-title">${icon('chain')} Adımlar</div>
      <div class="row" style="margin-bottom:10px"><select class="in grow" id="preset"><option value="">Hazır / kayıtlı zincir yükle…</option>
        <optgroup label="Hazır zincirler">${CHAIN_PRESETS.map((p, i) => `<option value="p${i}">${esc(p.name)}</option>`).join('')}</optgroup>
        ${S.chains.length ? `<optgroup label="Kaydettiklerim">${S.chains.map((p, i) => `<option value="s${i}">${esc(p.name)}</option>`).join('')}</optgroup>` : ''}</select></div>
      <div id="steps"></div>
      <div class="row"><select class="in grow" id="addSel"><option value="">+ Adım ekle…</option>${S.cats.filter(c => c.id !== 'convert').map(c => `<optgroup label="${esc(c.name)}">${chainable.filter(t => t.category === c.id).map(t => `<option value="${t.id}">${esc(t.name)}</option>`).join('')}</optgroup>`).join('')}
        <optgroup label="Dönüştürücü"><option value="convert">Evrensel Dönüştürücü</option></optgroup></select></div>
      <div class="runbar"><button class="btn pri big" id="runBtn">${icon('play')} Zinciri Çalıştır</button><button class="btn big" id="saveBtn" title="Zinciri kaydet">${icon('save')}</button></div><div id="progBox"></div></div></div></div>`;
  const fl = new FileList($('#files'), { accept: '' });
  makeDrop($('#drop'), { accept: '', files: 'multi' }, fl);
  if (S.handoff && S.handoff.refs) { fl.addRefs(S.handoff.refs); S.handoff = null; }
  const forms = [];
  const draw = () => {
    const el = $('#steps');
    el.innerHTML = steps.length ? '' : '<div class="muted" style="margin-bottom:12px;font-size:13px">Henüz adım yok. Aşağıdan ekleyin veya hazır bir zincir seçin.</div>';
    forms.length = 0;
    steps.forEach((s, i) => {
      const t = S.byId[s.tool];
      const d = document.createElement('div'); d.className = 'step';
      d.innerHTML = `<div class="sh"><span class="num">${i + 1}</span><b class="grow">${esc(t.name)}</b>
        <button class="btn sm ghost" data-up>${icon('up')}</button><button class="btn sm ghost" data-dn>${icon('down')}</button><button class="btn sm ghost danger" data-rm>${icon('x')}</button></div>
        <div class="sb ${s.open ? '' : 'hidden'}"><div class="form"></div></div>`;
      el.appendChild(d);
      if (i < steps.length - 1) el.insertAdjacentHTML('beforeend', `<div class="arrow">${icon('down')}</div>`);
      const f = renderForm($('.form', d), t.params, s.params, { hidden: t.ui === 'convert' ? [] : [], firstRef: () => fl.items.find(x => x.ref)?.ref });
      forms.push(f);
      $('.sh', d).onclick = e => { if (e.target.closest('button')) return; s.open = !s.open; $('.sb', d).classList.toggle('hidden'); };
      $('[data-rm]', d).onclick = () => { sync(); steps.splice(i, 1); draw(); };
      $('[data-up]', d).onclick = () => { sync(); if (i) { [steps[i - 1], steps[i]] = [steps[i], steps[i - 1]]; draw(); } };
      $('[data-dn]', d).onclick = () => { sync(); if (i < steps.length - 1) { [steps[i + 1], steps[i]] = [steps[i], steps[i + 1]]; draw(); } };
    });
  };
  const sync = () => steps.forEach((s, i) => { if (forms[i]) s.params = { ...forms[i].state }; });
  $('#addSel').onchange = e => { if (!e.target.value) return; sync(); steps.push({ tool: e.target.value, params: {}, open: true }); e.target.value = ''; draw(); };
  $('#preset').onchange = e => {
    const v = e.target.value; if (!v) return;
    const p = v[0] === 'p' ? CHAIN_PRESETS[+v.slice(1)] : S.chains[+v.slice(1)];
    steps = JSON.parse(JSON.stringify(p.steps)).filter(s => S.byId[s.tool]).map(s => ({ ...s, open: false }));
    draw();
  };
  $('#saveBtn').onclick = () => {
    sync(); if (!steps.length) return toast('Önce adım ekleyin', 'err');
    const name = prompt('Zincir adı:', steps.map(s => S.byId[s.tool].name).join(' → '));
    if (!name) return;
    S.chains.push({ name, steps: steps.map(s => ({ tool: s.tool, params: s.params })) }); LSset('chains', S.chains); toast('Zincir kaydedildi', 'ok');
  };
  $('#runBtn').onclick = async () => {
    sync();
    try {
      if (!steps.length) throw new Error('En az bir adım ekleyin.');
      if (!fl.items.length) throw new Error('Dosya ekleyin.');
      const miss = steps.filter(s => S.byId[s.tool].missing.length);
      if (miss.length) throw new Error(`${S.byId[miss[0].tool].name}: eksik bileşen var (Ayarlar).`);
      $('#runBtn').disabled = true;
      progress($('#progBox'), 0, 'Dosyalar yükleniyor…', true);
      const refs = await fl.ready();
      const { job_id } = await API.post('/api/chain', { refs, steps: steps.map(s => ({ tool: s.tool, params: s.params })) });
      const j = await trackJob(job_id, { id: 'chain', name: 'Zincir' }, $('#progBox'));
      $('#progBox').innerHTML = '';
      showResult(j, $('#result'), { id: 'chain', name: 'Zincir' });
    } catch (e) { $('#progBox').innerHTML = ''; toast(esc(e.message), 'err', 6000); }
    finally { $('#runBtn').disabled = false; }
  };
  draw();
}

/* ------------------------------------------------------------------ settings */
async function viewSystem(v) {
  v.innerHTML = '<div class="empty">Sistem bilgileri alınıyor…</div>';
  let d;
  try { d = await API.get('/api/system'); } catch (e) { v.innerHTML = `<div class="note err">${esc(e.message)}</div>`; return; }
  const groups = [['Temel bileşenler', x => x.kind === 'pip' && !x.optional], ['İsteğe bağlı yapay zekâ / ağır modüller', x => x.kind === 'pip' && x.optional], ['Harici programlar (bilgisayara kurulur)', x => x.kind === 'exe']];
  const missingCore = d.deps.filter(x => x.kind === 'pip' && !x.optional && !x.ok);
  let html = `<h1>Ayarlar</h1><p class="sub">Panel v${esc(d.version)} · Python ${esc(d.python)} · ${d.tool_count} araç · ${esc(d.platform)}</p>`;
  if (Object.keys(d.load_errors || {}).length) html += `<div class="note err">${icon('alert')}<div><b>Yüklenemeyen modüller:</b><br>${Object.entries(d.load_errors).map(([k, e]) => `<code>${esc(k)}</code>: ${esc(e)}`).join('<br>')}</div></div>`;
  if (missingCore.length) html += `<div class="note warn">${icon('alert')}<div><b>${missingCore.length} temel bileşen eksik.</b> <button class="btn sm pri" id="instAll">Hepsini kur</button> (internet gerekir) ya da install.bat'ı tekrar çalıştırın.</div></div>`;
  html += `<div class="grid" style="grid-template-columns:repeat(auto-fill,minmax(300px,1fr));margin-bottom:6px">
    <div class="card pad"><h3>Dil / Language</h3><p class="muted" style="font-size:13px;margin:0 0 10px">Panelin ve dönüştürme penceresinin dili.</p>
      <div class="seg" data-noi18n><button class="${I18N.lang === 'en' ? 'on' : ''}" data-lang="en">English</button><button class="${I18N.lang === 'tr' ? 'on' : ''}" data-lang="tr">Türkçe</button></div></div>
    <div class="card pad"><h3>Veri klasörü</h3><div class="muted" style="word-break:break-all;font-size:13px">${esc(d.data)}</div><div style="margin:8px 0;font-size:20px;font-weight:700">${human(d.data_size)}</div>
      <div class="row"><button class="btn sm" id="openData">${icon('open')} Aç</button><button class="btn sm" id="clean">${icon('trash')} Geçici dosyaları temizle</button></div></div>
    <div class="card pad"><h3>Otomatik temizlik</h3><p class="muted" style="font-size:13px;margin:0 0 8px">Belirtilen günden eski yüklemeler ve çıktılar panel açılışında silinir.</p>
      <div class="row"><select class="in" id="ret" style="max-width:200px">${[[1, '1 gün'], [3, '3 gün'], [7, '7 gün'], [30, '30 gün'], [90, '90 gün'], [0, 'Asla silme']].map(([k, l]) => `<option value="${k}" ${+d.settings.retention_days === k ? 'selected' : ''}>${l}</option>`).join('')}</select></div></div>
    <div class="card pad"><h3>Uygulama</h3><p class="muted" style="font-size:13px;margin:0 0 8px">Yeni modül kurduktan sonra paneli yeniden başlatın.</p><div class="row"><button class="btn sm" id="restart">${icon('rotate')} Yeniden başlat</button><button class="btn sm danger" id="quit">${icon('stop')} Paneli kapat</button></div></div>
    <div class="card pad" id="integ"><h3>Gezgin ile kullanım</h3><p class="muted" style="font-size:13px;margin:0">Yükleniyor…</p></div></div>`;
  for (const [title, f] of groups) {
    const list = d.deps.filter(f);
    html += `<h2>${title}</h2><div class="card" style="overflow:auto"><table class="t"><tbody>${list.map(x => `<tr>
      <td style="width:34px">${x.ok ? `<span class="badge ok">${icon('check')}</span>` : `<span class="badge ${x.optional || x.kind === 'exe' ? 'warn' : 'err'}">${icon('x')}</span>`}</td>
      <td><b>${esc(x.label)}</b>${x.hint ? `<div class="muted" style="font-size:12.5px">${esc(x.hint)}</div>` : ''}${x.tools.length ? `<div class="muted" style="font-size:12px;margin-top:2px">Kullanan: ${esc(x.tools.slice(0, 6).join(', '))}${x.tools.length > 6 ? ' …' : ''}</div>` : ''}</td>
      <td style="text-align:right;white-space:nowrap">${x.kind === 'pip' ? (x.ok ? (['ytdlp'].includes(x.key) ? `<button class="btn sm" data-inst="${x.key}">${icon('rotate')} Güncelle</button>` : '<span class="muted">Kurulu</span>') : `<button class="btn sm pri" data-inst="${x.key}">${icon('download')} Kur</button>`) :
        (x.ok ? '<span class="muted">Bulundu</span>' : `<a class="btn sm" href="${esc(x.url)}" target="_blank" rel="noopener">${icon('open')} İndir</a>`)}</td></tr>`).join('')}</tbody></table></div>`;
  }
  html += `<h2>Program yolları</h2><div class="card pad" style="font-family:var(--mono);font-size:12.5px;line-height:1.8">${Object.entries(d.paths).map(([k, p]) => `<div><b>${esc(k)}:</b> ${p ? esc(p) : '<span style="color:var(--text3)">bulunamadı</span>'}</div>`).join('')}</div>`;
  v.innerHTML = html;
  $('#openData').onclick = () => API.post('/api/open-data').catch(e => toast(esc(e.message), 'err'));
  $('#clean').onclick = async () => { const r = await API.post('/api/system/cleanup', { days: 0 }); toast(`${r.removed} geçici öğe silindi`, 'ok'); viewSystem(v); };
  $('#ret').onchange = async e => { await API.post('/api/settings', { retention_days: +e.target.value }); toast('Kaydedildi', 'ok', 1500); };
  $('#restart').onclick = () => restartServer();
  $('#quit').onclick = async () => { if (!confirm('Panel kapatılsın mı? Açık işlemler durur.')) return; try { await API.post('/api/system/quit'); } catch (e) {} document.body.innerHTML = '<div class="empty" style="padding-top:20vh"><h2 style="justify-content:center">Panel kapatıldı</h2><p>Bu pencereyi kapatabilirsiniz.</p></div>'; };
  $$('[data-lang]', v).forEach(b => b.onclick = () => { if (b.dataset.lang !== I18N.lang) I18N.set(b.dataset.lang); });
  loadIntegration();
  $$('[data-inst]', v).forEach(b => b.onclick = () => installDep([b.dataset.inst]));
  if ($('#instAll')) $('#instAll').onclick = () => installDep(missingCore.map(x => x.key));
}
async function loadIntegration() {
  const el = $('#integ'); if (!el) return;
  const head = '<h3>Gezgin ile kullanım</h3>';
  let st;
  try { st = await API.get('/api/system/integration'); } catch (e) { el.innerHTML = `${head}<p class="muted">${esc(e.message)}</p>`; return; }
  if (!st.supported) { el.innerHTML = head + '<p class="muted" style="font-size:13px">Yalnızca Windows\'ta kullanılabilir.</p>'; return; }
  const b = (on, t) => `<span class="badge ${on ? 'ok' : ''}">${icon(on ? 'check' : 'x')} ${t}</span>`;
  el.innerHTML = `${head}
    <p class="muted" style="font-size:13px;margin:0 0 12px">Gezgin'de <b>Shift</b> basılıyken bir dosyaya tıklayınca dönüştürme paneli açılır.</p>
    <div class="fld check" style="margin-bottom:8px"><label><input type="checkbox" id="intShiftClick" ${st.shift_click ? 'checked' : ''}> Shift + tık ile paneli aç</label></div>
    <div class="row" style="margin-bottom:14px">${b(st.listener, st.listener ? 'Dinleyici çalışıyor' : 'Dinleyici kapalı')}${b(st.shortcut, 'Masaüstü kısayolu')}</div>
    <div class="fld check" style="margin-bottom:6px"><label><input type="checkbox" id="intMenu" ${st.context_menu ? 'checked' : ''}> Sağ tık menüsüne de ekle</label></div>
    <div class="fld check ${st.context_menu ? '' : 'hidden'}" style="margin:0 0 12px 47px"><label><input type="checkbox" id="intShift" ${st.shift_only ? 'checked' : ''}> Yalnızca Shift + sağ tıkta görünsün</label></div>
    <div class="row">${st.shortcut ? '' : `<button class="btn sm pri" id="intOn">${icon('check')} Kısayolları oluştur</button>`}${st.context_menu || st.shortcut || st.shift_click ? `<button class="btn sm danger" id="intOff">${icon('trash')} Tümünü kaldır</button>` : ''}</div>`;
  const act = async (action, extra = {}) => { try { const r = await API.post('/api/system/integration', { action, ...extra }); toast(esc(r.message), 'ok'); setTimeout(loadIntegration, 600); } catch (e) { toast(esc(e.message), 'err'); loadIntegration(); } };
  $('#intShiftClick').onchange = e => act(e.target.checked ? 'shift_on' : 'shift_off');
  $('#intMenu').onchange = e => act(e.target.checked ? 'menu_on' : 'menu_off', { shift: $('#intShift').checked });
  $('#intShift').onchange = e => act('menu_on', { shift: e.target.checked });
  if ($('#intOn')) $('#intOn').onclick = () => act('install', { context: st.context_menu, shift: st.shift_only });
  if ($('#intOff')) $('#intOff').onclick = () => { if (confirm('Kısayollar, sağ tık menüsü ve Shift + tık kaldırılsın mı?')) act('uninstall'); };
}
async function installDep(keys) {
  const box = document.createElement('div');
  box.innerHTML = `<pre class="logpre" id="ilog">Başlatılıyor…</pre><div class="row" style="margin-top:10px"><span class="grow" id="ist"></span><button class="btn" id="irs">${icon('rotate')} Paneli yeniden başlat</button></div>`;
  const m = modal('Bileşen kurulumu', box, true);
  $('#irs', box).onclick = () => { m.close(); restartServer(); };
  let ok = true;
  for (const k of keys) {
    try {
      const { install_id } = await API.post('/api/system/install', { key: k });
      while (true) {
        const s = await API.get('/api/system/install/' + install_id);
        $('#ilog', box).textContent = s.log; $('#ilog', box).scrollTop = 1e9;
        if (s.status !== 'running') { if (s.status !== 'done') ok = false; break; }
        await sleep(700);
      }
    } catch (e) { ok = false; $('#ilog', box).textContent += '\n' + e.message; }
  }
  $('#ist', box).innerHTML = ok ? '<b style="color:var(--ok)">✓ Kurulum tamamlandı.</b> Etkinleşmesi için paneli yeniden başlatın.' : '<b style="color:var(--err)">Kurulum sırasında hata oluştu (internet bağlantısını kontrol edin).</b>';
}
async function restartServer() {
  toast('Panel yeniden başlatılıyor…', '', 3000);
  try { await API.post('/api/system/restart'); } catch (e) {}
  await sleep(1500);
  for (let i = 0; i < 60; i++) { try { await API.get('/api/tools'); location.reload(); return; } catch (e) { await sleep(1000); } }
  toast('Panel yeniden açılamadı. start.bat ile tekrar başlatın.', 'err', 10000);
}

init();


/* ------------------------------------------------------------------ about and optional sign-in */
async function loadAccount() {
  try { S.about = await API.get('/api/about'); } catch (e) { S.about = null; }
  renderAccountChip();
}
function badgeFor(a) {
  if (!a) return '';
  if (a.owner) return `<span class="badge pri">${icon('code')} Geliştirici</span>`;
  if (a.supporter) return `<span class="badge pri">${icon('heart')} Destekçi</span>`;
  return '';
}
function avatar(a, size = 30) {
  return a && a.avatar ? `<img class="avatar" src="${esc(a.avatar)}" alt="" width="${size}" height="${size}" referrerpolicy="no-referrer">`
    : `<span class="avatar ph" style="width:${size}px;height:${size}px">${icon('user')}</span>`;
}
function renderAccountChip() {
  const el = $('#acct'); if (!el) return;
  const a = S.about && S.about.account;
  el.innerHTML = a ? `<a class="acct" href="#/hakkinda">${avatar(a, 28)}<span class="an"><b>${esc(a.name)}</b><small>${a.supporter ? 'Destekçi' : a.owner ? 'Geliştirici' : esc(a.handle)}</small></span></a>`
    : `<a class="acct" href="#/hakkinda">${avatar(null, 28)}<span class="an"><b>Giriş yap</b><small>İsteğe bağlı</small></span></a>`;
}
async function viewAbout(v) {
  if (!S.about) await loadAccount();
  const d = S.about || { about: {}, providers: {} };
  const ab = d.about || {};
  const gh = ab.github ? `https://github.com/${ab.github}` : '', ig = ab.instagram ? `https://instagram.com/${ab.instagram}` : '';
  const bmc = ab.buymeacoffee ? `https://buymeacoffee.com/${ab.buymeacoffee}` : '';
  const a = d.account;
  const p = d.providers || {};
  const loginBtn = (prov, ic, label) => `<button class="btn" data-login="${prov}" ${p[prov] ? '' : 'disabled title="Bu giriş henüz ayarlanmadı"'}>${icon(ic)} ${label}</button>`;
  v.innerHTML = `<h1>Hakkımda</h1><p class="sub">FileKnife'ı kimin yaptığı, nasıl destek olabileceğin ve isteğe bağlı hesap girişi.</p>
  <div class="about">
    <section class="card ab-me">
      <div class="ab-app"><img src="/static/icon-256.png" alt="" width="64" height="64"><b>${esc(ab.app || 'FileKnife')}</b><small>Sürüm ${esc(d.version || '')}</small></div>
      <div class="ab-body"><h2>Merhaba, ben ${esc(ab.name || '')}</h2><p>${esc(ab.intro || '')}</p>
        <div class="row">${gh ? `<a class="lchip" href="${gh}" target="_blank" rel="noopener">${icon('github')}<b>GitHub</b><span>github.com/${esc(ab.github)}</span></a>` : ''}
        ${ig ? `<a class="lchip" href="${ig}" target="_blank" rel="noopener">${icon('instagram')}<b>Instagram</b><span>@${esc(ab.instagram)}</span></a>` : ''}</div></div>
    </section>
    ${bmc ? `<section class="card ab-support">
      <span class="ab-ic">${icon('coffee')}</span>
      <div class="ab-body"><h2>FileKnife'ı destekle</h2><p>FileKnife ücretsiz ve açık kaynak. İşine yaradıysa bana bir kahve ısmarlayabilirsin; yeni özellikler ve düzeltmeler bu sayede gelmeye devam ediyor.</p>
        <a class="ab-link" href="${bmc}" target="_blank" rel="noopener">buymeacoffee.com/${esc(ab.buymeacoffee)}</a></div>
      <a class="btn big coffee" href="${bmc}" target="_blank" rel="noopener">${icon('coffee')} Bir kahve ısmarla</a>
    </section>` : ''}
    ${ab.email ? `<section class="card ab-mail">
      <div class="ab-body"><h2>Birlikte bir proje yapalım</h2><p>Bir uygulama, web sitesi ya da otomasyon fikrin mi var? Anlat, birlikte hayata geçirelim.</p>
        <div class="ab-addr">${icon('mail')} <b>${esc(ab.email)}</b></div></div>
      <div class="ab-acts"><a class="btn pri" href="mailto:${esc(ab.email)}?subject=${encodeURIComponent('FileKnife')}">${icon('mail')} E-posta gönder</a>
        <button class="btn" id="copyMail">${icon('copy')} Kopyala</button></div>
    </section>` : ''}
    <section class="card ab-account" id="abAcct">
      ${a ? `<div class="ab-prof">${avatar(a, 52)}<div class="ab-body"><h2>${esc(a.name)} ${badgeFor(a)}</h2>
          <p>${a.provider === 'github' ? 'GitHub' : 'Google'} hesabıyla giriş yapıldı (${esc(a.handle)}).${!a.supporter && !a.owner && a.provider === 'github' ? ' GitHub Sponsors üzerinden destek olanlara burada "Destekçi" rozeti görünür.' : ''}</p></div></div>
        <div class="ab-acts"><button class="btn" id="logout">${icon('logout')} Çıkış yap</button></div>`
      : `<div class="ab-body"><h2>Hesap</h2><p>Giriş yapmak zorunlu değil; panelin tüm araçları girişsiz çalışır. Giriş yaparsan adın ve fotoğrafın panelde görünür, GitHub Sponsors destekçilerine "Destekçi" rozeti verilir. Dosyaların hiçbir yere gönderilmez.</p>
          ${!p.github && !p.google ? '<p class="muted" style="font-size:12.5px;margin-top:6px">Giriş seçenekleri bu kurulumda henüz ayarlanmadı.</p>' : ''}</div>
        <div class="ab-acts">${loginBtn('github', 'github', 'GitHub ile giriş')}${loginBtn('google', 'google', 'Google ile giriş')}</div>`}
    </section>
  </div>`;
  if ($('#copyMail')) $('#copyMail').onclick = () => copyText(ab.email);
  if ($('#logout')) $('#logout').onclick = async () => { await API.post('/api/auth/logout'); toast('Çıkış yapıldı', 'ok', 2000); await loadAccount(); viewAbout(v); };
  $$('[data-login]', v).forEach(b => b.onclick = () => b.dataset.login === 'github' ? loginGithub(v) : loginGoogle(v));
}
async function loginDone(v, prof) {
  toast(`${esc(prof.name)} olarak giriş yapıldı`, 'ok');
  await loadAccount();
  if (location.hash === '#/hakkinda') viewAbout(v);
}
async function loginGithub(v) {
  let r;
  try { r = await API.post('/api/auth/github/start'); } catch (e) { toast(esc(e.message), 'err'); return; }
  const box = document.createElement('div');
  box.innerHTML = `<p style="margin:0 0 14px">GitHub'da aşağıdaki kodu girin. Kod girilince giriş kendiliğinden tamamlanır.</p>
    <div class="devcode num">${esc(r.user_code)}</div>
    <div class="row" style="margin-top:16px"><button class="btn pri" id="ghOpen">${icon('open')} Kodu kopyala ve GitHub'ı aç</button><span class="muted grow" id="ghSt">Bekleniyor…</span></div>`;
  let alive = true;
  const m = modal('GitHub ile giriş', box);
  const oldClose = m.close; m.close = () => { alive = false; API.post(`/api/auth/github/${r.id}/cancel`).catch(() => {}); oldClose(); };
  $('#ghOpen', box).onclick = () => { copyText(r.user_code); window.open(r.url, '_blank', 'noopener'); };
  while (alive) {
    await sleep(2000);
    if (!alive || !document.body.contains(box)) break;
    let s; try { s = await API.get(`/api/auth/github/${r.id}`); } catch (e) { break; }
    if (s.status === 'done') { alive = false; oldClose(); loginDone(v, s.profile); return; }
    if (s.status === 'error') { $('#ghSt', box).innerHTML = `<span style="color:var(--err)">${esc(s.error)}</span>`; return; }
  }
}
async function loginGoogle(v) {
  let r;
  try { r = await API.post('/api/auth/google/start', {}); } catch (e) { toast(esc(e.message), 'err'); return; }
  const box = document.createElement('div');
  box.innerHTML = `<p style="margin:0 0 12px">Google giriş sayfası varsayılan tarayıcınızda açıldı. Hesabınızı seçip izin verdikten sonra buraya dönün.</p>
    <div class="row"><a class="btn" href="${esc(r.url)}" target="_blank" rel="noopener">${icon('open')} Sayfayı tekrar aç</a><span class="muted grow" id="goSt">Bekleniyor…</span></div>`;
  let alive = true;
  const m = modal('Google ile giriş', box);
  const oldClose = m.close; m.close = () => { alive = false; oldClose(); };
  const until = Date.now() + 10 * 60 * 1000;
  while (alive && Date.now() < until) {
    await sleep(1500);
    if (!document.body.contains(box)) break;
    let s; try { s = await API.get(`/api/auth/google/status/${r.id}`); } catch (e) { break; }
    if (s.status === 'done') { alive = false; oldClose(); loginDone(v, s.profile); return; }
    if (s.status === 'error') { $('#goSt', box).innerHTML = `<span style="color:var(--err)">${esc(s.error)}</span>`; return; }
  }
}
