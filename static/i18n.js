/* FileKnife interface language (English by default, Turkish from Settings).
   Source strings are Turkish; English equivalents come from the server dictionary app/i18n/en.json.
   Translation is applied automatically to text added to the page and to placeholder/title/aria-label attributes;
   fields the user types in, file names and code/result boxes are not translated. */
const I18N = (() => {
  let lang = 'en', dict = {}, pats = [];
  const cache = new Map();
  const NUM = /(?<![A-Za-z\d])\d+(?:[.,]\d+)?(?![A-Za-z\d])/g;
  const PH = /\{(\d+)\}/g;
  const SKIP = 'textarea,pre,code,script,style,.code,.tree,.textout,.diffv,.hl,.file .fn,.out .fn,[contenteditable],[data-noi18n],.devcode';
  const esc = s => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  function build() {
    pats = [];
    for (const [k, v] of Object.entries(dict)) {
      if (!/\{\d+\}/.test(k)) continue;
      const order = []; let lit = 0;
      const rx = k.split(/(\{\d+\})/).map(p => { const m = /^\{(\d+)\}$/.exec(p); if (m) { order.push(+m[1]); return '([\\s\\S]+?)'; } lit += p.length; return esc(p); }).join('');
      pats.push({ lit, rx: new RegExp('^' + rx + '$'), order, v });
    }
    pats.sort((a, b) => b.lit - a.lit);
  }
  const fill = (t, vals) => t.replace(PH, (m, i) => (i in vals ? vals[i] : m));
  function en(text) {
    if (cache.has(text)) return cache.get(text);
    const s = text.trim();
    let r = text;
    if (s) {
      const lead = text.slice(0, text.length - text.trimStart().length), trail = text.slice(text.trimEnd().length);
      if (s in dict) r = lead + dict[s] + trail;
      else {
        let done = false;
        if (s.includes(' · ')) { const parts = s.split(' · '), out = parts.map(en); if (out.some((p, i) => p !== parts[i])) { r = lead + out.join(' · ') + trail; done = true; } }
        if (!done) {
          const nums = s.match(NUM);
          if (nums) { let i = 0; const key = s.replace(NUM, () => `{${i++}}`); if (key in dict) { r = lead + fill(dict[key], nums) + trail; done = true; } }
        }
        if (!done) for (const p of pats) {
          const m = p.rx.exec(s);
          if (m) { const vals = {}; p.order.forEach((idx, j) => { const g = m[j + 1]; vals[idx] = /^\d+(?:[.,]\d+)?$/.test(g) ? g : en(g); }); r = lead + fill(p.v, vals) + trail; break; }
        }
      }
    }
    cache.set(text, r);
    return r;
  }
  const t = s => (lang === 'en' && typeof s === 'string' ? en(s) : s);
  function translateNode(root) {
    if (lang !== 'en' || !root) return;
    if (root.nodeType === 3) { const p = root.parentElement; if (p && !p.closest(SKIP)) { const v = en(root.nodeValue); if (v !== root.nodeValue) root.nodeValue = v; } return; }
    if (root.nodeType !== 1) return;
    if (root.closest(SKIP)) { root.querySelectorAll && [root, ...root.querySelectorAll('[placeholder],[title]')].forEach(attrs); return; }
    const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT, { acceptNode: n => (n.nodeType === 1 && n.matches(SKIP) ? (attrs(n), NodeFilter.FILTER_REJECT) : NodeFilter.FILTER_ACCEPT) });
    let n = root;
    do {
      if (n.nodeType === 3) { const v = en(n.nodeValue); if (v !== n.nodeValue) n.nodeValue = v; }
      else attrs(n);
    } while ((n = w.nextNode()));
  }
  function attrs(n) {
    if (!n.getAttribute || n.closest('[data-noi18n]')) return;
    for (const a of ['placeholder', 'title', 'aria-label']) { const v = n.getAttribute(a); if (v) { const x = en(v); if (x !== v) n.setAttribute(a, x); } }
  }
  let obs;
  function watch() {
    if (lang !== 'en' || obs) return;
    translateNode(document.body);
    document.title = en(document.title);
    obs = new MutationObserver(muts => {
      for (const m of muts) {
        if (m.type === 'childList') m.addedNodes.forEach(translateNode);
        else if (m.type === 'characterData') translateNode(m.target);
        else if (m.type === 'attributes') { const v = m.target.getAttribute(m.attributeName); if (v) { const x = en(v); if (x !== v) m.target.setAttribute(m.attributeName, x); } }
      }
    });
    obs.observe(document.body, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ['placeholder', 'title', 'aria-label'] });
    const c = window.confirm.bind(window); window.confirm = m => c(t(m));
    const a = window.alert.bind(window); window.alert = m => a(t(m));
  }
  async function load() {
    try {
      const r = await fetch('/api/i18n'); const d = await r.json();
      lang = d.lang || 'en'; dict = d.strings || {}; build();
    } catch (e) { lang = 'tr'; }
    document.documentElement.lang = lang;
    watch();
    return lang;
  }
  async function set(l) {
    await fetch('/api/settings', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Panel': '1' }, body: JSON.stringify({ lang: l }) });
    location.reload();
  }
  return { load, set, t, get lang() { return lang; }, _en: s => en(s) };
})();
