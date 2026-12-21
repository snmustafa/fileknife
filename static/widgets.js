/* Tools that run instantly in the browser (no data is sent to the server) */
'use strict';
const WIDGETS = {};
const _e = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const _q = (s, el) => el.querySelector(s);
const _qa = (s, el) => [...el.querySelectorAll(s)];
function _btn(id, label, ic, cls = '') { return `<button class="btn sm ${cls}" data-b="${id}">${ic ? icon(ic) : ''}${label}</button>`; }
function _persist(key, el) { try { const v = localStorage.getItem('w_' + key); if (v != null) el.value = v; } catch (e) {} el.addEventListener('input', () => { try { localStorage.setItem('w_' + key, el.value); } catch (e) {} }); }

/* ------------------------------------------------------------------ JSON */
WIDGETS.json = (root, U) => {
  root.innerHTML = `<div class="card pad"><div class="row" style="margin-bottom:10px">
    ${_btn('fmt', 'Biçimlendir', 'check', 'pri')}${_btn('min', 'Küçült')}${_btn('sort', 'Anahtarları sırala')}${_btn('tree', 'Ağaç görünümü', 'eye')}${_btn('esc', 'Metne kaçışla')}${_btn('unesc', 'Kaçışı çöz')}
    <select class="in" data-ind style="width:110px;height:32px"><option value="2">2 boşluk</option><option value="4">4 boşluk</option><option value="t">Sekme</option></select>
    <span class="grow"></span>${_btn('copy', 'Kopyala', 'copy')}${_btn('dl', '.json', 'download')}${_btn('ex', 'Örnek')}</div>
    <div data-st style="min-height:22px;margin-bottom:8px"></div>
    <div class="wgrid"><textarea class="code" data-in spellcheck="false" placeholder='JSON yapıştırın…'></textarea><div data-out><textarea class="code" data-o spellcheck="false" readonly placeholder="Sonuç"></textarea></div></div></div>`;
  const inp = _q('[data-in]', root), st = _q('[data-st]', root), outBox = _q('[data-out]', root);
  _persist('json', inp);
  const ind = () => { const v = _q('[data-ind]', root).value; return v === 't' ? '\t' : +v; };
  const parse = () => {
    try { const o = JSON.parse(inp.value); st.innerHTML = `<span class="okline">✓ Geçerli JSON</span> <span class="muted">· ${inp.value.length.toLocaleString('tr')} karakter</span>`; return o; }
    catch (e) {
      let m = e.message, pos = /position (\d+)/.exec(m), lc = /line (\d+) column (\d+)/.exec(m);
      if (pos && !lc) { const p = +pos[1]; const pre = inp.value.slice(0, p); lc = [0, pre.split('\n').length, p - pre.lastIndexOf('\n')]; inp.focus(); inp.setSelectionRange(p, p + 1); }
      st.innerHTML = `<span class="errline">✗ Hata${lc ? ` (satır ${lc[1]}, sütun ${lc[2]})` : ''}: ${_e(m)}</span>`; return undefined;
    }
  };
  const setOut = t => { outBox.innerHTML = '<textarea class="code" data-o spellcheck="false" readonly></textarea>'; _q('[data-o]', root).value = t; };
  const sortKeys = o => Array.isArray(o) ? o.map(sortKeys) : o && typeof o === 'object' ? Object.fromEntries(Object.keys(o).sort((a, b) => a.localeCompare(b, 'tr')).map(k => [k, sortKeys(o[k])])) : o;
  const tree = (o, k) => {
    const key = k != null ? `<span class="k">${_e(k)}</span>: ` : '';
    if (o === null) return `<div>${key}<span class="b">null</span></div>`;
    if (Array.isArray(o) || typeof o === 'object') {
      const ent = Array.isArray(o) ? o.map((v, i) => [i, v]) : Object.entries(o);
      return `<details open><summary>${key}${Array.isArray(o) ? `[${ent.length}]` : `{${ent.length}}`}</summary>${ent.map(([a, b]) => tree(b, a)).join('')}</details>`;
    }
    return `<div>${key}<span class="${typeof o === 'string' ? 's' : typeof o === 'number' ? 'n' : 'b'}">${_e(JSON.stringify(o))}</span></div>`;
  };
  const act = {
    fmt() { const o = parse(); if (o !== undefined) setOut(JSON.stringify(o, null, ind())); },
    min() { const o = parse(); if (o !== undefined) setOut(JSON.stringify(o)); },
    sort() { const o = parse(); if (o !== undefined) setOut(JSON.stringify(sortKeys(o), null, ind())); },
    tree() { const o = parse(); if (o !== undefined) outBox.innerHTML = `<div class="tree">${tree(o)}</div>`; },
    esc() { setOut(JSON.stringify(inp.value)); },
    unesc() { try { setOut(String(JSON.parse(inp.value.trim().startsWith('"') ? inp.value : '"' + inp.value + '"'))); } catch (e) { st.innerHTML = `<span class="errline">${_e(e.message)}</span>`; } },
    copy() { const o = _q('[data-o]', root); U.copyText(o ? o.value : inp.value); },
    dl() { const o = _q('[data-o]', root); U.downloadText('veri.json', o && o.value ? o.value : inp.value); },
    ex() { inp.value = '{"firma":"Örnek Firma","urunler":[{"kod":"DTC-01","ad":"DTC Eraser","fiyat":1250.5,"stokta":true},{"kod":"ADB-02","ad":"AdBlue Emülatör","fiyat":2500,"stokta":false}],"iletisim":{"web":"www.ornekfirma.com"}}'; act.fmt(); },
  };
  _qa('[data-b]', root).forEach(b => b.onclick = () => act[b.dataset.b]());
  let tm; inp.addEventListener('input', () => { clearTimeout(tm); tm = setTimeout(() => inp.value.trim() ? parse() : st.innerHTML = '', 300); });
  if (inp.value.trim()) parse();
};

/* ------------------------------------------------------------------ XML */
WIDGETS.xml = (root, U) => {
  root.innerHTML = `<div class="card pad"><div class="row" style="margin-bottom:10px">${_btn('fmt', 'Biçimlendir', 'check', 'pri')}${_btn('min', 'Küçült')}${_btn('tree', 'Ağaç görünümü', 'eye')}${_btn('json', "JSON'a çevir")}
    <span class="grow"></span>${_btn('copy', 'Kopyala', 'copy')}${_btn('dl', '.xml', 'download')}${_btn('ex', 'Örnek')}</div><div data-st style="min-height:22px;margin-bottom:8px"></div>
    <div class="wgrid"><textarea class="code" data-in spellcheck="false" placeholder="XML yapıştırın…"></textarea><div data-out><textarea class="code" data-o readonly></textarea></div></div></div>`;
  const inp = _q('[data-in]', root), st = _q('[data-st]', root), out = _q('[data-out]', root);
  _persist('xml', inp);
  const parse = () => {
    const doc = new DOMParser().parseFromString(inp.value, 'application/xml');
    const err = doc.querySelector('parsererror');
    if (err) { st.innerHTML = `<span class="errline">✗ ${_e(err.textContent.split('\n').slice(0, 2).join(' '))}</span>`; return null; }
    st.innerHTML = '<span class="okline">✓ Geçerli XML</span>'; return doc;
  };
  const ser = (n, d, ind) => {
    const pad = ind ? '  '.repeat(d) : '', nl = ind ? '\n' : '';
    if (n.nodeType === 3) { const t = n.nodeValue.trim(); return t ? pad + _e(t) + nl : ''; }
    if (n.nodeType === 4) return pad + `<![CDATA[${n.nodeValue}]]>` + nl;
    if (n.nodeType === 8) return ind ? pad + `<!--${n.nodeValue}-->` + nl : '';
    if (n.nodeType === 7) return pad + `<?${n.target} ${n.data}?>` + nl;
    if (n.nodeType !== 1) return '';
    const attrs = [...n.attributes].map(a => ` ${a.name}="${_e(a.value)}"`).join('');
    const kids = [...n.childNodes].filter(c => !(c.nodeType === 3 && !c.nodeValue.trim()));
    if (!kids.length) return `${pad}<${n.nodeName}${attrs}/>${nl}`;
    if (kids.length === 1 && kids[0].nodeType === 3) return `${pad}<${n.nodeName}${attrs}>${_e(kids[0].nodeValue.trim())}</${n.nodeName}>${nl}`;
    return `${pad}<${n.nodeName}${attrs}>${nl}${kids.map(c => ser(c, d + 1, ind)).join('')}${pad}</${n.nodeName}>${nl}`;
  };
  const toObj = n => {
    const o = {};
    [...n.attributes].forEach(a => o['@' + a.name] = a.value);
    const kids = [...n.children];
    kids.forEach(c => { const v = toObj(c); if (o[c.nodeName] !== undefined) { if (!Array.isArray(o[c.nodeName])) o[c.nodeName] = [o[c.nodeName]]; o[c.nodeName].push(v); } else o[c.nodeName] = v; });
    const txt = [...n.childNodes].filter(c => c.nodeType === 3).map(c => c.nodeValue).join('').trim();
    if (!kids.length && !n.attributes.length) return txt;
    if (txt) o['#text'] = txt;
    return o;
  };
  const tree = n => n.children.length ? `<details open><summary><span class="k">${_e(n.nodeName)}</span>${[...n.attributes].map(a => ` <span class="n">${_e(a.name)}</span>=<span class="s">"${_e(a.value)}"</span>`).join('')}</summary>${[...n.children].map(tree).join('')}</details>`
    : `<div><span class="k">${_e(n.nodeName)}</span>: <span class="s">${_e(n.textContent)}</span></div>`;
  const setOut = t => { out.innerHTML = '<textarea class="code" data-o readonly></textarea>'; _q('[data-o]', root).value = t; };
  const decl = () => (inp.value.trim().match(/^<\?xml[^>]*\?>/) || [''])[0];
  const act = {
    fmt() { const d = parse(); if (d) setOut((decl() ? decl() + '\n' : '') + ser(d.documentElement, 0, true)); },
    min() { const d = parse(); if (d) setOut(decl() + ser(d.documentElement, 0, false)); },
    tree() { const d = parse(); if (d) out.innerHTML = `<div class="tree">${tree(d.documentElement)}</div>`; },
    json() { const d = parse(); if (d) setOut(JSON.stringify({ [d.documentElement.nodeName]: toObj(d.documentElement) }, null, 2)); },
    copy() { const o = _q('[data-o]', root); U.copyText(o ? o.value : inp.value); },
    dl() { const o = _q('[data-o]', root); U.downloadText('veri.xml', o && o.value ? o.value : inp.value); },
    ex() { inp.value = '<?xml version="1.0" encoding="UTF-8"?><katalog><urun kod="DTC-01"><ad>DTC Eraser</ad><fiyat para="TRY">1250.50</fiyat></urun><urun kod="ADB-02"><ad>AdBlue Emülatör</ad><fiyat para="TRY">2500</fiyat></urun></katalog>'; act.fmt(); },
  };
  _qa('[data-b]', root).forEach(b => b.onclick = () => act[b.dataset.b]());
  let tm; inp.addEventListener('input', () => { clearTimeout(tm); tm = setTimeout(() => inp.value.trim() ? parse() : st.innerHTML = '', 300); });
};

/* ------------------------------------------------------------------ HTML/CSS/JS editor */
WIDGETS.code = (root, U) => {
  root.innerHTML = `<div class="card pad"><div class="row" style="margin-bottom:10px"><div class="chips" data-tabs><span class="chip on" data-t="html">HTML</span><span class="chip" data-t="css">CSS</span><span class="chip" data-t="js">JavaScript</span></div>
    <span class="grow"></span><label class="row" style="gap:6px;font-size:13px"><input type="checkbox" data-auto checked> Otomatik yenile</label>${_btn('run', 'Çalıştır', 'play', 'pri')}${_btn('dl', 'HTML indir', 'download')}${_btn('clear', 'Temizle', 'trash')}</div>
    <div class="wgrid"><div><textarea class="code" data-ed="html" spellcheck="false" style="min-height:440px"></textarea><textarea class="code hidden" data-ed="css" spellcheck="false" style="min-height:440px"></textarea><textarea class="code hidden" data-ed="js" spellcheck="false" style="min-height:440px"></textarea></div>
    <div><iframe data-pv sandbox="allow-scripts allow-modals allow-forms" style="width:100%;height:340px;border:1px solid var(--line);border-radius:12px;background:#fff"></iframe>
    <div class="panel-title" style="margin:10px 0 6px">Konsol</div><pre data-con style="height:84px;overflow:auto;margin:0;background:var(--card2);border:1px solid var(--line);border-radius:10px;padding:8px;font-family:var(--mono);font-size:12px"></pre></div></div></div>`;
  const ed = t => _q(`[data-ed="${t}"]`, root);
  const def = { html: '<div class="kart">\n  <h1>Merhaba FileKnife!</h1>\n  <p>HTML, CSS ve JS yazın; önizleme anında güncellenir.</p>\n  <button id="b">Tıkla</button>\n</div>', css: 'body { font-family: Segoe UI, sans-serif; background: #eef3ff; padding: 30px; }\n.kart { background: #fff; padding: 24px; border-radius: 14px; box-shadow: 0 6px 20px #0001; }\nh1 { color: #2563eb; }', js: "document.getElementById('b').onclick = () => {\n  console.log('Butona tıklandı', new Date().toLocaleTimeString());\n};" };
  ['html', 'css', 'js'].forEach(t => { ed(t).value = def[t]; _persist('code_' + t, ed(t)); ed(t).addEventListener('keydown', e => { if (e.key === 'Tab') { e.preventDefault(); const s = e.target.selectionStart; e.target.setRangeText('  ', s, e.target.selectionEnd, 'end'); } }); });
  const con = _q('[data-con]', root);
  const build = (forDl) => `<!doctype html><html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>${ed('css').value}</style></head><body>${ed('html').value}` +
    (forDl ? '' : `<script>(()=>{const s=(t,a)=>parent.postMessage({__c:1,t,m:a.map(x=>{try{return typeof x==='object'?JSON.stringify(x):String(x)}catch(e){return String(x)}}).join(' ')},'*');['log','warn','error','info'].forEach(k=>{const o=console[k];console[k]=(...a)=>{s(k,a);o.apply(console,a)}});window.onerror=(m,u,l)=>s('error',[m+' (satır '+l+')'])})()<\/script>`) +
    `<script>${ed('js').value.replace(/<\/script/gi, '<\\/script')}<\/script></body></html>`;
  const run = () => { con.textContent = ''; _q('[data-pv]', root).srcdoc = build(false); };
  const onMsg = e => { if (e.data && e.data.__c) { con.textContent += (e.data.t === 'error' ? '✗ ' : e.data.t === 'warn' ? '⚠ ' : '› ') + e.data.m + '\n'; con.scrollTop = 1e9; } };
  window.addEventListener('message', onMsg);
  _qa('[data-t]', root).forEach(c => c.onclick = () => { _qa('[data-t]', root).forEach(x => x.classList.toggle('on', x === c)); ['html', 'css', 'js'].forEach(t => ed(t).classList.toggle('hidden', t !== c.dataset.t)); });
  let tm; root.addEventListener('input', e => { if (e.target.dataset.ed && _q('[data-auto]', root).checked) { clearTimeout(tm); tm = setTimeout(run, 500); } });
  _q('[data-b=run]', root).onclick = run;
  _q('[data-b=dl]', root).onclick = () => U.downloadText('sayfa.html', build(true));
  _q('[data-b=clear]', root).onclick = () => { if (confirm('Tüm kod silinsin mi?')) { ['html', 'css', 'js'].forEach(t => { ed(t).value = ''; localStorage.removeItem('w_code_' + t); }); run(); } };
  run();
  return { destroy() { window.removeEventListener('message', onMsg); } };
};

/* ------------------------------------------------------------------ Regex */
WIDGETS.regex = (root, U) => {
  const presets = [['', 'Hazır desen seçin…'], ['[\\w.+-]+@[\\w-]+\\.[\\w.-]+', 'E-posta'], ['(\\+90|0)?\\s*5\\d{2}\\s*\\d{3}\\s*\\d{2}\\s*\\d{2}', 'Cep telefonu (TR)'],
    ['https?:\\/\\/[^\\s"\'<>]+', 'URL'], ['TR\\d{2}\\s?(\\d{4}\\s?){5}\\d{2}', 'IBAN (TR)'], ['\\b(0[1-9]|[1-7]\\d|8[01])\\s?[A-Z]{1,3}\\s?\\d{2,4}\\b', 'Araç plakası (TR)'],
    ['\\b\\d{2}[./-]\\d{2}[./-]\\d{4}\\b', 'Tarih (gg.aa.yyyy)'], ['\\b\\d{13}\\b', 'EAN-13'], ['\\b(?:\\d{1,3}\\.){3}\\d{1,3}\\b', 'IPv4'], ['#[0-9a-fA-F]{6}\\b', 'HEX renk'], ['\\b[A-HJ-NPR-Z0-9]{17}\\b', 'Şasi no (VIN)'], ['\\bP[0-3][0-9A-F]{3}\\b', 'OBD arıza kodu (Pxxxx)']];
  root.innerHTML = `<div class="card pad"><div class="row" style="margin-bottom:10px"><span style="font-family:var(--mono);font-size:18px;color:var(--text3)">/</span>
    <input class="in grow" data-p style="font-family:var(--mono)" placeholder="düzenli ifade" spellcheck="false"><span style="font-family:var(--mono);font-size:18px;color:var(--text3)">/</span>
    ${['g', 'i', 'm', 's', 'u'].map(f => `<label class="row" style="gap:3px;font-family:var(--mono)"><input type="checkbox" data-f="${f}" ${f === 'g' || f === 'u' ? 'checked' : ''}>${f}</label>`).join('')}
    <select class="in" data-pre style="max-width:200px">${presets.map(([v, l]) => `<option value="${_e(v)}">${_e(l)}</option>`).join('')}</select></div>
    <div data-st style="min-height:22px;margin-bottom:8px"></div>
    <div class="wgrid"><div><div class="panel-title">Test metni</div><textarea class="code" data-t spellcheck="false" style="min-height:220px"></textarea>
      <div class="panel-title" style="margin-top:12px">Değiştir (isteğe bağlı, $1 $2 grupları)</div><input class="in" data-r style="font-family:var(--mono)" placeholder="yerine yazılacak">
    </div><div><div class="panel-title">Eşleşmeler</div><div class="tree hl" data-hl style="max-height:220px;white-space:pre-wrap"></div>
      <div class="panel-title" style="margin-top:12px">Gruplar</div><div class="tree" data-g style="max-height:180px"></div>
      <div class="panel-title" style="margin-top:12px">Değiştirme sonucu</div><div class="tree" data-rr style="max-height:160px;white-space:pre-wrap"></div></div></div></div>`;
  const P = _q('[data-p]', root), T = _q('[data-t]', root), R = _q('[data-r]', root), st = _q('[data-st]', root);
  _persist('rx_p', P); _persist('rx_t', T); _persist('rx_r', R);
  if (!T.value) { T.value = 'İletişim: info@ornekfirma.com, satis@ornek.com.tr\nTel: 0531 612 98 10 / +90 537 953 03 80\nWeb: https://www.ornekfirma.com\nArıza kodu: P20EE, P0420'; P.value = '[\\w.+-]+@[\\w-]+\\.[\\w.-]+'; }
  const run = () => {
    const flags = _qa('[data-f]', root).filter(c => c.checked).map(c => c.dataset.f).join('');
    let re;
    try { re = new RegExp(P.value, flags); } catch (e) { st.innerHTML = `<span class="errline">✗ ${_e(e.message)}</span>`; return; }
    if (!P.value) { st.innerHTML = ''; _q('[data-hl]', root).textContent = T.value; return; }
    const txt = T.value, ms = [];
    if (flags.includes('g')) { for (const m of txt.matchAll(re)) { ms.push(m); if (m[0] === '' ) { if (ms.length > 5000) break; } if (ms.length > 5000) break; } }
    else { const m = re.exec(txt); if (m) ms.push(m); }
    let html = '', last = 0;
    ms.forEach(m => { html += _e(txt.slice(last, m.index)) + `<mark>${_e(m[0]) || '∅'}</mark>`; last = m.index + m[0].length; });
    html += _e(txt.slice(last));
    _q('[data-hl]', root).innerHTML = html;
    st.innerHTML = ms.length ? `<span class="okline">✓ ${ms.length} eşleşme</span>` : '<span class="muted">Eşleşme yok</span>';
    _q('[data-g]', root).innerHTML = ms.slice(0, 200).map((m, i) => `<div><b>#${i + 1}</b> <span class="s">"${_e(m[0])}"</span> <span class="muted">@${m.index}</span>${m.length > 1 ? [...m].slice(1).map((g, k) => ` · <span class="k">$${k + 1}</span>=<span class="n">${_e(g ?? '')}</span>`).join('') : ''}${m.groups ? Object.entries(m.groups).map(([k, v]) => ` · <span class="k">${_e(k)}</span>=<span class="n">${_e(v)}</span>`).join('') : ''}</div>`).join('') || '<span class="muted">—</span>';
    _q('[data-rr]', root).textContent = R.value ? txt.replace(re, R.value) : '';
  };
  _q('[data-pre]', root).onchange = e => { if (e.target.value) { P.value = e.target.value; run(); } };
  root.addEventListener('input', run); root.addEventListener('change', run);
  run();
};

/* ------------------------------------------------------------------ text compare */
WIDGETS.diff = (root) => {
  root.innerHTML = `<div class="card pad"><div class="row" style="margin-bottom:10px"><label class="row" style="gap:5px"><input type="checkbox" data-ws> Boşlukları yok say</label><label class="row" style="gap:5px"><input type="checkbox" data-case> Büyük/küçük harf yok say</label><span class="grow"></span><span data-st></span></div>
    <div class="wgrid"><textarea class="code" data-a style="min-height:220px" placeholder="Orijinal metin" spellcheck="false"></textarea><textarea class="code" data-b style="min-height:220px" placeholder="Yeni metin" spellcheck="false"></textarea></div>
    <div class="panel-title" style="margin-top:14px">Farklar</div><div class="diffv" data-o></div></div>`;
  const A = _q('[data-a]', root), B = _q('[data-b]', root);
  _persist('diff_a', A); _persist('diff_b', B);
  const run = () => {
    const ws = _q('[data-ws]', root).checked, cs = _q('[data-case]', root).checked;
    const norm = l => { if (ws) l = l.replace(/\s+/g, ' ').trim(); if (cs) l = l.toLocaleLowerCase('tr'); return l; };
    const a = A.value.split('\n'), b = B.value.split('\n'), na = a.map(norm), nb = b.map(norm);
    const n = a.length, m = b.length;
    if (n * m > 9e6) { _q('[data-o]', root).innerHTML = '<div>Metinler çok büyük; dosya karşılaştırma aracını kullanın.</div>'; return; }
    const L = Array.from({ length: n + 1 }, () => new Uint32Array(m + 1));
    for (let i = n - 1; i >= 0; i--) for (let j = m - 1; j >= 0; j--) L[i][j] = na[i] === nb[j] ? L[i + 1][j + 1] + 1 : Math.max(L[i + 1][j], L[i][j + 1]);
    let i = 0, j = 0, out = [], add = 0, del = 0;
    while (i < n && j < m) {
      if (na[i] === nb[j]) { out.push(`<div>  ${_e(a[i])}</div>`); i++; j++; }
      else if (L[i + 1][j] >= L[i][j + 1]) { out.push(`<div class="d">− ${_e(a[i])}</div>`); i++; del++; }
      else { out.push(`<div class="a">+ ${_e(b[j])}</div>`); j++; add++; }
    }
    while (i < n) { out.push(`<div class="d">− ${_e(a[i++])}</div>`); del++; }
    while (j < m) { out.push(`<div class="a">+ ${_e(b[j++])}</div>`); add++; }
    _q('[data-o]', root).innerHTML = out.join('');
    _q('[data-st]', root).innerHTML = `<b style="color:var(--ok)">+${add}</b> · <b style="color:var(--err)">−${del}</b> satır`;
  };
  let tm; root.addEventListener('input', () => { clearTimeout(tm); tm = setTimeout(run, 250); }); root.addEventListener('change', run);
  run();
};

/* ------------------------------------------------------------------ Time / date */
WIDGETS.time = (root, U) => {
  const zones = ['Europe/Istanbul', 'UTC', 'Europe/London', 'Europe/Berlin', 'Europe/Moscow', 'Asia/Dubai', 'Asia/Baku', 'Asia/Tehran', 'Asia/Shanghai', 'Asia/Tokyo', 'America/New_York', 'America/Chicago', 'America/Los_Angeles', 'Australia/Sydney'];
  const pad = n => String(n).padStart(2, '0');
  const localInput = d => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
  root.innerHTML = `<div class="grid" style="grid-template-columns:repeat(auto-fill,minmax(340px,1fr))">
    <div class="card pad"><h3>Şu an</h3><div data-now style="font-family:var(--mono);line-height:1.9"></div></div>
    <div class="card pad"><h3>Unix zaman damgası → Tarih</h3><input class="in" data-ts placeholder="1735689600 veya 1735689600000"><div data-tsr style="font-family:var(--mono);line-height:1.9;margin-top:10px"></div></div>
    <div class="card pad"><h3>Tarih → Unix zaman damgası</h3><input class="in" type="datetime-local" data-dt><div data-dtr style="font-family:var(--mono);line-height:1.9;margin-top:10px"></div></div>
    <div class="card pad"><h3>Saat dilimi dönüştürücü</h3><div class="row"><input class="in" type="datetime-local" data-zt style="flex:1"><select class="in" data-zf style="flex:1">${zones.map(z => `<option>${z}</option>`).join('')}</select></div><div data-zr style="font-family:var(--mono);line-height:1.8;margin-top:10px;font-size:13px"></div></div>
    <div class="card pad"><h3>İki tarih arası fark</h3><div class="row"><input class="in" type="date" data-d1 style="flex:1"><input class="in" type="date" data-d2 style="flex:1"></div><div data-dr style="line-height:1.9;margin-top:10px"></div></div>
    <div class="card pad"><h3>Tarihe süre ekle / çıkar</h3><div class="row"><input class="in" type="date" data-a1 style="flex:1"><input class="in" type="number" data-an value="30" style="width:90px"><select class="in" data-au style="width:110px"><option value="d">gün</option><option value="w">hafta</option><option value="m">ay</option><option value="y">yıl</option><option value="b">iş günü</option></select></div><div data-ar style="line-height:1.9;margin-top:10px"></div></div>
    <div class="card pad"><h3>Süre dönüştürücü</h3><div class="row"><input class="in" type="number" data-sv value="3600" style="flex:1"><select class="in" data-su style="width:120px"><option value="1">saniye</option><option value="60">dakika</option><option value="3600">saat</option><option value="86400">gün</option></select></div><div data-sr style="font-family:var(--mono);line-height:1.9;margin-top:10px"></div></div></div>`;
  const q = s => _q(s, root);
  const fmt = (d, tz) => d.toLocaleString((I18N.lang === 'en' ? 'en-US' : 'tr-TR'), { timeZone: tz, dateStyle: 'full', timeStyle: 'medium' });
  const tick = () => { const d = new Date(); q('[data-now]').innerHTML = `Unix (sn): <b>${Math.floor(d / 1000)}</b><br>Unix (ms): ${+d}<br>Yerel: ${_e(fmt(d))}<br>UTC: ${d.toISOString()}`; };
  tick(); const iv = setInterval(tick, 1000);
  const today = new Date(); const ymd = d => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  q('[data-ts]').value = Math.floor(Date.now() / 1000); q('[data-dt]').value = localInput(today); q('[data-zt]').value = localInput(today);
  q('[data-d1]').value = ymd(today); q('[data-d2]').value = ymd(new Date(today.getFullYear(), 11, 31)); q('[data-a1]').value = ymd(today);
  const tzOffset = (tz, d) => { const p = new Intl.DateTimeFormat('en-US', { timeZone: tz, hourCycle: 'h23', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit' }).formatToParts(d).reduce((a, x) => (a[x.type] = x.value, a), {}); return (Date.UTC(p.year, p.month - 1, p.day, p.hour, p.minute, p.second) - d) / 60000; };
  const busy = d => { const w = d.getDay(); return w === 0 || w === 6; };
  const upd = () => {
    const v = q('[data-ts]').value.trim();
    if (v) { let n = +v; if (!isNaN(n)) { if (Math.abs(n) < 1e11) n *= 1000; const d = new Date(n); q('[data-tsr]').innerHTML = `Yerel: ${_e(fmt(d))}<br>UTC: ${d.toISOString()}<br>Göreli: ${rel(d)}`; } else q('[data-tsr]').textContent = 'Geçersiz sayı'; }
    const dt = new Date(q('[data-dt]').value); if (!isNaN(dt)) q('[data-dtr]').innerHTML = `Saniye: <b>${Math.floor(dt / 1000)}</b><br>Milisaniye: ${+dt}<br>ISO: ${dt.toISOString()}`;
    const zf = q('[data-zf]').value, zt = q('[data-zt]').value;
    if (zt) { const [Y, M, D, h, mi] = zt.split(/[-T:]/).map(Number); let guess = new Date(Date.UTC(Y, M - 1, D, h, mi)); guess = new Date(guess - tzOffset(zf, guess) * 60000);
      q('[data-zr]').innerHTML = zones.map(z => `${z.padEnd(20, ' ').replace(/ /g, '&nbsp;')} ${_e(guess.toLocaleString((I18N.lang === 'en' ? 'en-US' : 'tr-TR'), { timeZone: z, weekday: 'short', day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' }))}`).join('<br>'); }
    const d1 = new Date(q('[data-d1]').value), d2 = new Date(q('[data-d2]').value);
    if (!isNaN(d1) && !isNaN(d2)) { const days = Math.round((d2 - d1) / 864e5); let wd = 0; const s = new Date(Math.min(d1, d2)), e = new Date(Math.max(d1, d2)); for (let x = new Date(s); x < e; x.setDate(x.getDate() + 1)) if (!busy(x)) wd++;
      const ym = (e.getFullYear() - s.getFullYear()) * 12 + e.getMonth() - s.getMonth() - (e.getDate() < s.getDate() ? 1 : 0);
      q('[data-dr]').innerHTML = `<b>${days} gün</b> · ${(days / 7).toFixed(1).replace('.', ',')} hafta · ${Math.floor(ym / 12)} yıl ${ym % 12} ay<br>İş günü (Pzt-Cuma): <b>${wd}</b> · Saat: ${Math.abs(days) * 24}`; }
    const a = new Date(q('[data-a1]').value), n = +q('[data-an]').value, u = q('[data-au]').value;
    if (!isNaN(a)) { const r = new Date(a); if (u === 'd') r.setDate(r.getDate() + n); else if (u === 'w') r.setDate(r.getDate() + 7 * n); else if (u === 'm') r.setMonth(r.getMonth() + n); else if (u === 'y') r.setFullYear(r.getFullYear() + n); else { let k = Math.abs(n); const st = Math.sign(n) || 1; while (k > 0) { r.setDate(r.getDate() + st); if (!busy(r)) k--; } }
      q('[data-ar]').innerHTML = `<b>${_e(r.toLocaleDateString((I18N.lang === 'en' ? 'en-US' : 'tr-TR'), { dateStyle: 'full' }))}</b>`; }
    const sv = +q('[data-sv]').value * +q('[data-su]').value;
    q('[data-sr]').innerHTML = `${sv.toLocaleString('tr')} saniye<br>${(sv / 60).toLocaleString('tr', { maximumFractionDigits: 3 })} dakika<br>${(sv / 3600).toLocaleString('tr', { maximumFractionDigits: 4 })} saat<br>${(sv / 86400).toLocaleString('tr', { maximumFractionDigits: 4 })} gün<br>${Math.floor(sv / 86400)}g ${Math.floor(sv % 86400 / 3600)}s ${Math.floor(sv % 3600 / 60)}dk ${Math.floor(sv % 60)}sn`;
  };
  const rel = d => { const s = (d - Date.now()) / 1000, a = Math.abs(s); const rtf = new Intl.RelativeTimeFormat(I18N.lang === 'en' ? 'en' : 'tr', { numeric: 'auto' }); for (const [u, k] of [['year', 31536000], ['month', 2592000], ['day', 86400], ['hour', 3600], ['minute', 60]]) if (a >= k) return rtf.format(Math.round(s / k), u); return rtf.format(Math.round(s), 'second'); };
  root.addEventListener('input', upd); root.addEventListener('change', upd); upd();
  return { destroy() { clearInterval(iv); } };
};

/* ------------------------------------------------------------------ unit converter */
WIDGETS.units = (root) => {
  const C = {
    'Uzunluk': { m: 1, km: 1000, cm: .01, mm: .001, 'µm': 1e-6, inç: .0254, ft: .3048, yarda: .9144, mil: 1609.344, 'deniz mili': 1852 },
    'Ağırlık': { kg: 1, g: .001, mg: 1e-6, ton: 1000, lb: .45359237, oz: .028349523125, 'stone': 6.35029318 },
    'Hacim': { L: 1, mL: .001, 'm³': 1000, 'cm³': .001, 'galon (ABD)': 3.785411784, 'galon (İng)': 4.54609, 'quart': .946352946, 'pint (ABD)': .473176473, 'fl oz (ABD)': .0295735296, 'varil (petrol)': 158.987294928 },
    'Alan': { 'm²': 1, 'km²': 1e6, 'cm²': 1e-4, hektar: 1e4, dönüm: 1000, 'ft²': .09290304, 'in²': .00064516, acre: 4046.8564224 },
    'Hız': { 'km/s': 1 / 3.6, 'm/sn': 1, 'mph': .44704, knot: .514444, 'ft/sn': .3048 },
    'Basınç': { bar: 1e5, Pa: 1, kPa: 1e3, MPa: 1e6, psi: 6894.757293, atm: 101325, mmHg: 133.322387, 'kgf/cm²': 98066.5 },
    'Tork': { 'N·m': 1, 'kgf·m': 9.80665, 'lbf·ft': 1.3558179483, 'lbf·in': .112984829 },
    'Güç': { W: 1, kW: 1000, 'HP (metrik, BG)': 735.49875, 'HP (mekanik)': 745.699872, 'BTU/saat': .29307107 },
    'Enerji': { J: 1, kJ: 1000, kWh: 3.6e6, Wh: 3600, kcal: 4184, cal: 4.184, BTU: 1055.05585 },
    'Veri': { B: 1, KB: 1024, MB: 1024 ** 2, GB: 1024 ** 3, TB: 1024 ** 4, bit: .125, 'kB (1000)': 1000, 'MB (1000)': 1e6, 'GB (1000)': 1e9 },
    'Veri hızı': { 'bit/s': 1, 'kbit/s': 1e3, 'Mbit/s': 1e6, 'Gbit/s': 1e9, 'MB/s': 8e6 },
    'Zaman': { saniye: 1, dakika: 60, saat: 3600, gün: 86400, hafta: 604800, ay: 2629800, yıl: 31557600 },
    'Açı': { derece: 1, radyan: 180 / Math.PI, grad: .9, 'dakika (′)': 1 / 60 },
    'Sıcaklık': 'temp', 'Yakıt tüketimi': 'fuel',
  };
  const cats = Object.keys(C);
  root.innerHTML = `<div class="card pad"><div class="chips" data-cats style="margin-bottom:16px">${cats.map((c, i) => `<span class="chip ${i ? '' : 'on'}" data-c="${c}">${c}</span>`).join('')}</div>
    <div class="row"><input class="in" type="number" data-v value="1" step="any" style="max-width:220px;font-size:18px;height:48px"><select class="in" data-u style="max-width:240px;height:48px"></select></div>
    <div data-r style="margin-top:16px"></div></div>`;
  let cat = cats[0];
  const units = () => C[cat] === 'temp' ? ['°C', '°F', 'K'] : C[cat] === 'fuel' ? ['L/100 km', 'km/L', 'mpg (ABD)', 'mpg (İng)'] : Object.keys(C[cat]);
  const fill = () => { _q('[data-u]', root).innerHTML = units().map(u => `<option>${u}</option>`).join(''); calc(); };
  const fmt = n => !isFinite(n) ? '—' : Math.abs(n) >= 1e12 || (Math.abs(n) < 1e-6 && n !== 0) ? n.toExponential(6).replace('.', ',') : n.toLocaleString((I18N.lang === 'en' ? 'en-US' : 'tr-TR'), { maximumFractionDigits: 8 });
  const calc = () => {
    const v = parseFloat(_q('[data-v]', root).value), u = _q('[data-u]', root).value;
    let rows = [];
    if (C[cat] === 'temp') {
      const c = u === '°C' ? v : u === '°F' ? (v - 32) * 5 / 9 : v - 273.15;
      rows = [['°C', c], ['°F', c * 9 / 5 + 32], ['K', c + 273.15]];
    } else if (C[cat] === 'fuel') {
      const l100 = u === 'L/100 km' ? v : u === 'km/L' ? 100 / v : u === 'mpg (ABD)' ? 235.214583 / v : 282.480936 / v;
      rows = [['L/100 km', l100], ['km/L', 100 / l100], ['mpg (ABD)', 235.214583 / l100], ['mpg (İng)', 282.480936 / l100]];
    } else { const base = v * C[cat][u]; rows = Object.entries(C[cat]).map(([k, f]) => [k, base / f]); }
    _q('[data-r]', root).innerHTML = `<table class="t"><tbody>${rows.map(([k, x]) => `<tr ${k === u ? 'style="background:var(--pri-soft)"' : ''}><td style="width:200px"><b>${k}</b></td><td style="font-family:var(--mono);font-size:15px">${fmt(x)}</td><td style="text-align:right"><button class="btn sm ghost" data-cp="${fmt(x)}">${icon('copy')}</button></td></tr>`).join('')}</tbody></table>`;
    _qa('[data-cp]', root).forEach(b => b.onclick = () => navigator.clipboard?.writeText(b.dataset.cp));
  };
  _qa('[data-c]', root).forEach(c => c.onclick = () => { cat = c.dataset.c; _qa('[data-c]', root).forEach(x => x.classList.toggle('on', x === c)); fill(); });
  _q('[data-v]', root).oninput = calc; _q('[data-u]', root).onchange = calc;
  fill();
};

/* ------------------------------------------------------------------ Color */
WIDGETS.color = (root, U) => {
  root.innerHTML = `<div class="grid" style="grid-template-columns:repeat(auto-fill,minmax(340px,1fr))">
    <div class="card pad"><div class="row" style="margin-bottom:12px"><input type="color" data-pick value="#2563eb" style="width:64px;height:48px;border:0;background:none;cursor:pointer"><input class="in grow" data-txt value="#2563eb" placeholder="#hex, rgb(…), hsl(…)" style="height:48px;font-family:var(--mono);font-size:16px"></div>
      <div class="swatch" data-sw></div><div data-codes style="margin-top:14px;display:flex;flex-direction:column;gap:8px"></div></div>
    <div class="card pad"><h3>Tonlar</h3><div class="shades" data-sh></div><h3 style="margin-top:18px">Uyumlu renkler</h3><div data-har></div></div>
    <div class="card pad"><h3>Kontrast kontrolü (WCAG)</h3><div class="row"><span>Metin rengi:</span><input type="color" data-fg value="#ffffff"><span>Arka plan: seçili renk</span></div><div data-con style="margin-top:12px"></div></div></div>`;
  const q = s => _q(s, root);
  const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
  const hex2rgb = h => { h = h.replace('#', ''); if (h.length === 3) h = [...h].map(c => c + c).join(''); const n = parseInt(h, 16); return [n >> 16 & 255, n >> 8 & 255, n & 255]; };
  const rgb2hex = (r, g, b) => '#' + [r, g, b].map(x => clamp(Math.round(x), 0, 255).toString(16).padStart(2, '0')).join('');
  const rgb2hsl = (r, g, b) => { r /= 255; g /= 255; b /= 255; const mx = Math.max(r, g, b), mn = Math.min(r, g, b); let h = 0, s = 0; const l = (mx + mn) / 2; if (mx !== mn) { const d = mx - mn; s = l > .5 ? d / (2 - mx - mn) : d / (mx + mn); h = mx === r ? (g - b) / d + (g < b ? 6 : 0) : mx === g ? (b - r) / d + 2 : (r - g) / d + 4; h *= 60; } return [h, s * 100, l * 100]; };
  const hsl2rgb = (h, s, l) => { s /= 100; l /= 100; const k = n => (n + h / 30) % 12, a = s * Math.min(l, 1 - l); const f = n => l - a * Math.max(-1, Math.min(k(n) - 3, 9 - k(n), 1)); return [f(0) * 255, f(8) * 255, f(4) * 255]; };
  const parse = s => {
    s = s.trim().toLowerCase();
    if (/^#?[0-9a-f]{3}([0-9a-f]{3})?$/.test(s)) return hex2rgb(s);
    let m = s.match(/rgba?\(\s*(\d+)[\s,]+(\d+)[\s,]+(\d+)/); if (m) return [+m[1], +m[2], +m[3]];
    m = s.match(/hsla?\(\s*([\d.]+)[\s,]+([\d.]+)%?[\s,]+([\d.]+)%?/); if (m) return hsl2rgb(+m[1], +m[2], +m[3]);
    const d = document.createElement('div'); d.style.color = s; if (d.style.color) { document.body.appendChild(d); const c = getComputedStyle(d).color; d.remove(); m = c.match(/(\d+),\s*(\d+),\s*(\d+)/); if (m) return [+m[1], +m[2], +m[3]]; }
    return null;
  };
  const lum = ([r, g, b]) => { const f = c => { c /= 255; return c <= .03928 ? c / 12.92 : ((c + .055) / 1.055) ** 2.4; }; return .2126 * f(r) + .7152 * f(g) + .0722 * f(b); };
  const ratio = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + .05) / (Math.min(x, y) + .05); };
  const show = rgb => {
    const [r, g, b] = rgb.map(Math.round), hex = rgb2hex(r, g, b), [h, s, l] = rgb2hsl(r, g, b);
    const mx = Math.max(r, g, b) / 255, v = mx * 100, sv = mx ? (1 - Math.min(r, g, b) / 255 / mx) * 100 : 0;
    const k = 1 - mx, cm = k < 1 ? [(1 - r / 255 - k) / (1 - k), (1 - g / 255 - k) / (1 - k), (1 - b / 255 - k) / (1 - k)] : [0, 0, 0];
    q('[data-pick]').value = hex; q('[data-sw]').style.background = hex;
    const codes = [['HEX', hex.toUpperCase()], ['RGB', `rgb(${r}, ${g}, ${b})`], ['HSL', `hsl(${Math.round(h)}, ${Math.round(s)}%, ${Math.round(l)}%)`], ['HSV', `hsv(${Math.round(h)}, ${Math.round(sv)}%, ${Math.round(v)}%)`], ['CMYK', `cmyk(${cm.map(x => Math.round(x * 100)).join('%, ')}%, ${Math.round(k * 100)}%)`], ['CSS değişken', `--renk: ${hex};`]];
    q('[data-codes]').innerHTML = codes.map(([a, b]) => `<div class="kv"><b>${a}</b><input class="in" readonly value="${b}"><button class="btn sm ghost" data-cp="${b}">${icon('copy')}</button></div>`).join('');
    const sh = [95, 88, 78, 66, 55, 45, 36, 27, 18, 10].map(L => rgb2hex(...hsl2rgb(h, s, L)));
    q('[data-sh]').innerHTML = sh.map((c, i) => `<div style="background:${c};color:${i < 5 ? '#111' : '#fff'}" data-set="${c}" title="${c}">${(i + 1) * 100 > 900 ? 950 : (i === 0 ? 50 : i * 100)}</div>`).join('');
    const har = [['Tamamlayıcı', [180]], ['Analog', [-30, 30]], ['Üçlü (triad)', [120, 240]], ['Bölünmüş tamamlayıcı', [150, 210]], ['Dörtlü', [90, 180, 270]]];
    q('[data-har]').innerHTML = har.map(([n, ds]) => `<div style="margin-bottom:10px"><div class="muted" style="font-size:12px;margin-bottom:4px">${n}</div><div class="row" style="gap:6px">${[0, ...ds].map(d => { const c = rgb2hex(...hsl2rgb((h + d + 360) % 360, s, l)); return `<div data-set="${c}" title="${c}" style="width:54px;height:36px;border-radius:8px;background:${c};cursor:pointer;border:1px solid var(--line)"></div>`; }).join('')}</div></div>`).join('');
    const fg = hex2rgb(q('[data-fg]').value), rt = ratio(rgb, fg);
    const badge = (ok, t) => `<span class="badge ${ok ? 'ok' : 'err'}">${ok ? '✓' : '✗'} ${t}</span>`;
    q('[data-con]').innerHTML = `<div style="background:${hex};color:${q('[data-fg]').value};padding:18px;border-radius:12px;font-size:18px;font-weight:600">Örnek metin – Örnek Firma<div style="font-size:13px;font-weight:400">Küçük yazı örneği</div></div>
      <p style="font-size:22px;font-weight:700;margin:10px 0 6px">${rt.toFixed(2).replace('.', ',')} : 1</p><div class="row">${badge(rt >= 4.5, 'AA normal')}${badge(rt >= 3, 'AA büyük')}${badge(rt >= 7, 'AAA normal')}${badge(rt >= 4.5, 'AAA büyük')}</div>
      <div class="muted" style="font-size:12.5px;margin-top:8px">Beyaz üzerinde: ${ratio(rgb, [255, 255, 255]).toFixed(2)} · Siyah üzerinde: ${ratio(rgb, [0, 0, 0]).toFixed(2)}</div>`;
    _qa('[data-cp]', root).forEach(b => b.onclick = () => U.copyText(b.dataset.cp));
    _qa('[data-set]', root).forEach(b => b.onclick = () => { q('[data-txt]').value = b.dataset.set; show(hex2rgb(b.dataset.set)); });
    try { localStorage.setItem('w_color', hex); } catch (e) {}
  };
  q('[data-pick]').oninput = e => { q('[data-txt]').value = e.target.value; show(hex2rgb(e.target.value)); };
  q('[data-txt]').oninput = e => { const c = parse(e.target.value); if (c) show(c); };
  q('[data-fg]').oninput = () => { const c = parse(q('[data-txt]').value); if (c) show(c); };
  const saved = localStorage.getItem('w_color') || '#2563eb';
  q('[data-txt]').value = saved; show(hex2rgb(saved));
};
