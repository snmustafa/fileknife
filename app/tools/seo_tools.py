"""SEO / web tools."""
from __future__ import annotations

import html as H
import re
import time
from urllib.parse import parse_qsl, quote, unquote, urlencode, urljoin, urlparse, urlunparse

from ..core.registry import P, tool
from ..core.utils import ToolError, slugify

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36 FileKnife"


def _fetch(url, timeout=15):
    import requests
    if not re.match(r"^https?://", url):
        url = "https://" + url
    try:
        r = requests.get(url, headers={"User-Agent": UA, "Accept-Language": "tr,en;q=0.8"}, timeout=timeout)
    except Exception as e:
        raise ToolError(f"Sayfaya ulaşılamadı (internet bağlantısı?): {e}")
    return r


@tool(id="meta_gen", name="Meta Etiket Oluşturucu", category="seo", files="none", live=True, output="mixed",
      desc="Title, description, Open Graph, Twitter Card ve canonical etiketlerini üretin; Google önizlemesini görün.",
      keywords="meta tag etiket og open graph twitter seo title description",
      params=[P("title", "Sayfa başlığı", default="Ürünlerimiz | Örnek Firma"),
              P("desc", "Açıklama", "textarea", rows=3,
                default="Kamyon ve çekiciler için AdBlue/SCR emülatör çözümleri. Hızlı kargo, teknik destek ve garanti."),
              P("url", "Sayfa adresi (canonical)", default="https://www.ornekfirma.com.tr/"),
              P("image", "Paylaşım görseli URL'si (1200x630)", placeholder="https://.../og.jpg"),
              P("site", "Site adı", default="Örnek Firma"),
              P("keywords", "Anahtar kelimeler (isteğe bağlı)", placeholder="adblue emülatör, scr iptal"),
              P("lang", "Dil", default="tr_TR"),
              P("robots", "Robots", "select", options=[("index, follow", "index, follow"), ("noindex, follow", "noindex, follow"),
                                                       ("noindex, nofollow", "noindex, nofollow")]),
              P("twitter", "Twitter kullanıcı adı", placeholder="@ornekfirma"),
              P("type", "OG türü", "select", options=[("website", "website"), ("article", "article"), ("product", "product")])])
def meta_gen(ctx):
    p = ctx.p
    e = lambda s: H.escape(s.strip(), quote=True)
    t, d = p["title"].strip(), " ".join(p["desc"].split())
    lines = ['<meta charset="utf-8">', '<meta name="viewport" content="width=device-width, initial-scale=1">',
             f"<title>{e(t)}</title>", f'<meta name="description" content="{e(d)}">']
    if p["keywords"]:
        lines.append(f'<meta name="keywords" content="{e(p["keywords"])}">')
    lines.append(f'<meta name="robots" content="{p["robots"]}">')
    if p["url"]:
        lines.append(f'<link rel="canonical" href="{e(p["url"])}">')
    lines += ["", "<!-- Open Graph -->", f'<meta property="og:type" content="{p["type"]}">',
              f'<meta property="og:title" content="{e(t)}">', f'<meta property="og:description" content="{e(d)}">']
    if p["url"]:
        lines.append(f'<meta property="og:url" content="{e(p["url"])}">')
    if p["site"]:
        lines.append(f'<meta property="og:site_name" content="{e(p["site"])}">')
    lines.append(f'<meta property="og:locale" content="{e(p["lang"])}">')
    if p["image"]:
        lines += [f'<meta property="og:image" content="{e(p["image"])}">', '<meta property="og:image:width" content="1200">',
                  '<meta property="og:image:height" content="630">']
    lines += ["", "<!-- Twitter -->", f'<meta name="twitter:card" content="{"summary_large_image" if p["image"] else "summary"}">',
              f'<meta name="twitter:title" content="{e(t)}">', f'<meta name="twitter:description" content="{e(d)}">']
    if p["image"]:
        lines.append(f'<meta name="twitter:image" content="{e(p["image"])}">')
    if p["twitter"]:
        lines.append(f'<meta name="twitter:site" content="{e(p["twitter"])}">')
    ctx.text = "\n".join(lines)
    tl, dl = len(t), len(d)
    tc = "#16a34a" if 30 <= tl <= 60 else "#dc2626"
    dc = "#16a34a" if 70 <= dl <= 160 else "#dc2626"
    host = urlparse(p["url"]).netloc or "ornek.com"
    ctx.html = (f'<div style="font-family:Arial;max-width:600px;padding:12px;border:1px solid #ddd;border-radius:10px;background:#fff">'
                f'<div style="font-size:12px;color:#202124">{e(host)}</div>'
                f'<div style="font-size:20px;color:#1a0dab;margin:2px 0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">{e(t[:65])}</div>'
                f'<div style="font-size:14px;color:#4d5156">{e(d[:160])}{"…" if dl > 160 else ""}</div></div>'
                f'<p style="font-size:13px">Başlık: <b style="color:{tc}">{tl} karakter</b> (ideal 30-60) · '
                f'Açıklama: <b style="color:{dc}">{dl} karakter</b> (ideal 70-160)</p>')


@tool(id="robots_gen", name="robots.txt Oluşturucu", category="seo", files="none", live=True, output="mixed",
      desc="Arama motoru erişim kurallarını içeren robots.txt dosyasını hazırlayın.",
      keywords="robots txt crawler googlebot disallow sitemap",
      params=[P("default", "Varsayılan", "select", options=[("allow", "Tüm botlara izin ver"), ("deny", "Tüm botları engelle")]),
              P("disallow", "Engellenecek yollar (her satıra bir)", "textarea", rows=5,
                default="/wp-admin/\n/sepet/\n/odeme/\n/hesabim/\n/*?add-to-cart="),
              P("allow", "İzin verilecek yollar", "textarea", rows=2, default="/wp-admin/admin-ajax.php"),
              P("block_ai", "Yapay zekâ tarayıcılarını engelle (GPTBot, CCBot…)", "checkbox"),
              P("delay", "Crawl-delay (sn, 0 = yok)", "int", default=0, min=0, max=60),
              P("sitemap", "Sitemap adresi", default="https://www.ornekfirma.com.tr/sitemap.xml")])
def robots_gen(ctx):
    from ._common import lines_of
    p = ctx.p
    out = ["User-agent: *"]
    if p["default"] == "deny":
        out.append("Disallow: /")
    else:
        for a in lines_of(p["allow"]):
            out.append(f"Allow: {a}")
        for d in lines_of(p["disallow"]):
            out.append(f"Disallow: {d}")
        if not lines_of(p["disallow"]):
            out.append("Disallow:")
    if p["delay"]:
        out.append(f"Crawl-delay: {p['delay']}")
    if p["block_ai"]:
        for bot in ("GPTBot", "ChatGPT-User", "CCBot", "Google-Extended", "anthropic-ai", "ClaudeBot", "Bytespider", "PerplexityBot"):
            out += ["", f"User-agent: {bot}", "Disallow: /"]
    if p["sitemap"]:
        out += ["", f"Sitemap: {p['sitemap']}"]
    ctx.text = "\n".join(out) + "\n"
    ctx.out("robots.txt").write_text(ctx.text, encoding="utf-8")


@tool(id="sitemap_gen", name="Sitemap Oluşturucu", category="seo", files="none", internet="optional", output="mixed",
      desc="URL listesinden veya sitenizi tarayarak sitemap.xml oluşturun.", requires=["requests", "bs4"],
      keywords="sitemap xml site haritasi crawl",
      note="'Siteyi tara' seçeneği internet bağlantısı gerektirir; URL listesi yöntemi tamamen çevrimdışıdır.",
      params=[P("mode", "Yöntem", "select", options=[("list", "URL listesinden"), ("crawl", "Siteyi tara (internet)")]),
              P("urls", "URL'ler (her satıra bir)", "textarea", rows=8, show_if={"mode": ["list"]},
                placeholder="https://www.ornekfirma.com.tr/\nhttps://www.ornekfirma.com.tr/iletisim"),
              P("start", "Başlangıç adresi", default="https://www.ornekfirma.com.tr/", show_if={"mode": ["crawl"]}),
              P("max", "En fazla sayfa", "int", default=300, min=1, max=5000, show_if={"mode": ["crawl"]}),
              P("freq", "Değişim sıklığı", "select", default="weekly", options=[("", "Belirtme"), ("daily", "daily"),
                                                                               ("weekly", "weekly"), ("monthly", "monthly")]),
              P("priority", "Öncelik", "select", default="auto", options=[("auto", "Otomatik (derinliğe göre)"), ("", "Belirtme"),
                                                                         ("1.0", "1.0"), ("0.8", "0.8"), ("0.5", "0.5")]),
              P("lastmod", "Bugünün tarihini lastmod olarak ekle", "checkbox", default=True)])
def sitemap_gen(ctx):
    from ._common import lines_of
    p = ctx.p
    urls = []
    if p["mode"] == "list":
        urls = [u for u in lines_of(p["urls"]) if re.match(r"^https?://", u)]
    else:
        from bs4 import BeautifulSoup
        start = p["start"].strip()
        if not re.match(r"^https?://", start):
            start = "https://" + start
        host = urlparse(start).netloc
        queue, seen = [start], {start}
        while queue and len(urls) < p["max"]:
            ctx.check()
            u = queue.pop(0)
            ctx.progress(len(urls) * 100 / p["max"], f"Taranıyor ({len(urls)}): {u[:80]}")
            try:
                r = _fetch(u, 10)
            except ToolError:
                continue
            if r.status_code != 200 or "html" not in r.headers.get("content-type", ""):
                continue
            soup = BeautifulSoup(r.text, "lxml")
            rob = soup.find("meta", attrs={"name": "robots"})
            if rob and "noindex" in (rob.get("content") or "").lower():
                continue
            urls.append(r.url)
            for a in soup.find_all("a", href=True):
                h = urljoin(r.url, a["href"]).split("#")[0]
                pu = urlparse(h)
                if pu.netloc == host and pu.scheme in ("http", "https") and h not in seen and \
                        not re.search(r"\.(jpg|jpeg|png|gif|webp|pdf|zip|rar|mp4|svg|css|js)$|add-to-cart|/wp-admin|/feed/?$|\?replytocom", h, re.I):
                    seen.add(h)
                    queue.append(h)
            time.sleep(0.1)
    if not urls:
        raise ToolError("Hiç geçerli URL bulunamadı (http:// veya https:// ile başlamalı).")
    urls = list(dict.fromkeys(urls))
    today = time.strftime("%Y-%m-%d")
    out = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u in urls:
        out.append("  <url>")
        out.append(f"    <loc>{H.escape(u)}</loc>")
        if p["lastmod"]:
            out.append(f"    <lastmod>{today}</lastmod>")
        if p["freq"]:
            out.append(f"    <changefreq>{p['freq']}</changefreq>")
        pr = p["priority"]
        if pr == "auto":
            depth = len([x for x in urlparse(u).path.split("/") if x])
            pr = f"{max(0.3, 1.0 - depth * 0.2):.1f}"
        if pr:
            out.append(f"    <priority>{pr}</priority>")
        out.append("  </url>")
    out.append("</urlset>")
    xml = "\n".join(out)
    ctx.out("sitemap.xml").write_text(xml, encoding="utf-8")
    ctx.text = f"{len(urls)} URL eklendi.\n\n" + xml[:20000]


@tool(id="qr_link", name="QR Link (UTM'li)", category="seo", also=["barcode"], files="none", output="mixed",
      desc="Bağlantınıza UTM kampanya parametreleri ekleyip izlenebilir QR kod oluşturun (broşür, kartvizit, ürün kutusu).",
      requires=["pillow"], keywords="qr link utm kampanya izleme url",
      params=[P("url", "Hedef adres", default="https://www.ornekfirma.com.tr/", required=True),
              P("source", "utm_source", default="brosur"), P("medium", "utm_medium", default="qr"),
              P("campaign", "utm_campaign", default="fuar2026"), P("content", "utm_content (isteğe bağlı)"),
              P("size", "Modül boyutu (px)", "int", default=12, min=2, max=40),
              P("fg", "Renk", "color", default="#0b3d91"),
              P("format", "Format", "select", options=[("png", "PNG"), ("svg", "SVG")])])
def qr_link(ctx):
    from .barcode_tools import make_code, save_code
    p = ctx.p
    u = p["url"].strip()
    if not re.match(r"^https?://", u):
        u = "https://" + u
    pu = urlparse(u)
    q = dict(parse_qsl(pu.query))
    for k in ("source", "medium", "campaign", "content"):
        if p[k]:
            q[f"utm_{k}"] = p[k]
    final = urlunparse(pu._replace(query=urlencode(q)))
    img, svg, _ = make_code("qr", final, {"module": p["size"], "fg": p["fg"], "bg": "#ffffff", "ecc": "M", "border": 4})
    save_code(img, svg, ctx.out(f"qr-{slugify(p['campaign'] or 'link')}.{p['format']}"), p["format"])
    ctx.text = final


@tool(id="html_clean", name="HTML Temizleyici", category="seo", files="optional", accept=".html,.htm,.txt", live=True, output="mixed",
      desc="Word/editörlerden gelen kirli HTML'i temizleyin: stil, class, boş etiket, script kaldırma; düz metne çevirme.",
      requires=["bs4"], keywords="html clean temizle word paste strip tags inline style",
      params=[P("html", "HTML", "textarea", rows=10),
              P("mode", "Çıktı", "select", options=[("clean", "Temiz HTML"), ("text", "Düz metin"), ("md", "Markdown")]),
              P("styles", "style/class/id özniteliklerini sil", "checkbox", default=True),
              P("scripts", "script, style, iframe etiketlerini sil", "checkbox", default=True),
              P("empty", "Boş etiketleri sil", "checkbox", default=True),
              P("spans", "span / font etiketlerini aç (içeriği koru)", "checkbox", default=True),
              P("keep_attrs", "Korunacak öznitelikler", default="href,src,alt,title,colspan,rowspan")])
def html_clean(ctx):
    from bs4 import BeautifulSoup, Comment
    from ._common import read_text_file
    p = ctx.p
    src = read_text_file(ctx.files[0]) if ctx.files else p["html"]
    if not src.strip():
        ctx.text = ""
        return
    soup = BeautifulSoup(src, "html.parser")
    for c in soup.find_all(string=lambda s: isinstance(s, Comment)):
        c.extract()
    if p["scripts"]:
        for t in soup(["script", "style", "iframe", "noscript", "meta", "link", "object", "embed"]):
            t.decompose()
    for t in soup.find_all(re.compile(r"^(o|w|v|m):")):
        t.unwrap()
    if p["spans"]:
        for t in soup.find_all(["span", "font"]):
            t.unwrap()
    keep = {a.strip() for a in p["keep_attrs"].split(",") if a.strip()}
    if p["styles"]:
        for t in soup.find_all(True):
            t.attrs = {k: v for k, v in t.attrs.items() if k in keep}
    if p["empty"]:
        for _ in range(3):
            for t in soup.find_all(True):
                if t.name not in ("img", "br", "hr", "td", "th", "input", "source") and not t.get_text(strip=True) and not t.find(["img", "br", "hr"]):
                    t.decompose()
    if p["mode"] == "text":
        res = re.sub(r"\n{3,}", "\n\n", soup.get_text("\n")).strip()
    elif p["mode"] == "md":
        try:
            from markdownify import markdownify
            res = markdownify(str(soup), heading_style="ATX").strip()
        except ImportError:
            res = soup.get_text("\n").strip()
    else:
        res = re.sub(r"\n\s*\n", "\n", str(soup)).strip()
    ctx.text = res
    if ctx.files:
        ext = {"text": "txt", "md": "md"}.get(p["mode"], "html")
        ctx.out(f"{ctx.files[0].stem}_temiz.{ext}").write_text(res, encoding="utf-8")
    ctx.html = f"<p>{len(src):,} → {len(res):,} karakter</p>"


@tool(id="url_tools", name="URL Dönüştürücü", category="seo", also=["dev"], files="none", live=True, output="text",
      desc="URL kodlama/çözme, SEO uyumlu slug (Türkçe karakter düzeltmeli), URL parçalama ve UTM oluşturma.",
      keywords="url encode decode slug permalink parse utm punycode",
      params=[P("action", "İşlem", "select", options=[("slug", "Slug oluştur (SEO URL)"), ("enc", "URL kodla (encode)"),
                                                      ("dec", "URL çöz (decode)"), ("parse", "URL'yi parçala"),
                                                      ("utm", "UTM parametreleri ekle"), ("clean", "Takip parametrelerini temizle")]),
              P("text", "Metin / URL (birden fazla satır olabilir)", "textarea", rows=5,
                default="AdBlue Emülatör İptal Çözümü – Kamyonlar İçin!"),
              P("sep", "Ayırıcı", "select", options=[("-", "tire -"), ("_", "alt çizgi _")], show_if={"action": ["slug"]}),
              P("utm", "UTM (source,medium,campaign)", default="google,cpc,kampanya", show_if={"action": ["utm"]})])
def url_tools(ctx):
    from ._common import lines_of
    p = ctx.p
    out = []
    for line in lines_of(p["text"]):
        a = p["action"]
        if a == "slug":
            out.append(slugify(line, p["sep"]))
        elif a == "enc":
            out.append(quote(line, safe=":/?&=#%"))
        elif a == "dec":
            out.append(unquote(line))
        elif a == "parse":
            u = urlparse(line if "://" in line else "https://" + line)
            out += [f"Protokol : {u.scheme}", f"Alan adı : {u.hostname}", f"Port     : {u.port or '-'}", f"Yol      : {u.path or '/'}",
                    f"Parça(#) : {u.fragment or '-'}"]
            try:
                out.append(f"Punycode : {u.hostname.encode('idna').decode()}" if u.hostname else "")
            except Exception:
                pass
            for k, v in parse_qsl(u.query, keep_blank_values=True):
                out.append(f"  {k} = {v}")
            out.append("")
        elif a == "utm":
            s, m, c = (p["utm"].split(",") + ["", "", ""])[:3]
            u = urlparse(line if "://" in line else "https://" + line)
            q = dict(parse_qsl(u.query))
            q.update({k: v.strip() for k, v in (("utm_source", s), ("utm_medium", m), ("utm_campaign", c)) if v.strip()})
            out.append(urlunparse(u._replace(query=urlencode(q))))
        else:
            u = urlparse(line)
            q = [(k, v) for k, v in parse_qsl(u.query, keep_blank_values=True)
                 if not re.match(r"^(utm_|fbclid|gclid|yclid|mc_|_ga|igshid|ref$|srsltid)", k)]
            out.append(urlunparse(u._replace(query=urlencode(q))))
    ctx.text = "\n".join(out)


@tool(id="seo_check", name="Sayfa SEO Analizi", category="seo", files="none", internet="required", output="mixed",
      desc="Bir web sayfasının başlık, açıklama, H1-H6, görsel alt etiketleri, canonical, OG etiketleri ve hızını analiz edin.",
      requires=["requests", "bs4"], keywords="seo analiz audit meta kontrol check h1 alt",
      params=[P("url", "Sayfa adresi", default="https://www.ornekfirma.com.tr/", required=True)])
def seo_check(ctx):
    from bs4 import BeautifulSoup
    t0 = time.time()
    r = _fetch(ctx.p["url"])
    dt = time.time() - t0
    soup = BeautifulSoup(r.text, "lxml")
    rows = []

    def add(name, val, ok, tip=""):
        rows.append((name, val, ok, tip))
    title = soup.title.get_text(strip=True) if soup.title else ""
    add("Durum kodu", r.status_code, r.status_code == 200)
    add("Yanıt süresi", f"{dt:.2f} sn", dt < 1.5, "1,5 sn altı önerilir")
    add("Sayfa boyutu", f"{len(r.content) / 1024:.0f} KB", len(r.content) < 500 * 1024)
    add("HTTPS", r.url.startswith("https"), r.url.startswith("https"))
    add("Başlık (title)", f"{title} ({len(title)} kr.)", 30 <= len(title) <= 60, "30-60 karakter")
    md = soup.find("meta", attrs={"name": "description"})
    d = (md.get("content") or "").strip() if md else ""
    add("Meta açıklama", f"{d} ({len(d)} kr.)" if d else "YOK", 70 <= len(d) <= 160, "70-160 karakter")
    h1 = [h.get_text(" ", strip=True) for h in soup.find_all("h1")]
    add("H1 sayısı", f"{len(h1)} → {' | '.join(h1)[:150]}", len(h1) == 1, "Tek H1 önerilir")
    for lvl in range(2, 4):
        add(f"H{lvl} sayısı", len(soup.find_all(f"h{lvl}")), True)
    can = soup.find("link", rel="canonical")
    add("Canonical", can.get("href") if can else "YOK", bool(can))
    rob = soup.find("meta", attrs={"name": "robots"})
    rv = rob.get("content") if rob else "(yok, varsayılan index)"
    add("Robots", rv, "noindex" not in str(rv).lower())
    add("Dil (html lang)", soup.html.get("lang") if soup.html else "", bool(soup.html and soup.html.get("lang")))
    add("Viewport (mobil)", bool(soup.find("meta", attrs={"name": "viewport"})), bool(soup.find("meta", attrs={"name": "viewport"})))
    imgs = soup.find_all("img")
    noalt = [i.get("src", "")[:60] for i in imgs if not (i.get("alt") or "").strip()]
    add("Görseller", f"{len(imgs)} görsel, {len(noalt)} tanesinde alt yok", not noalt)
    og = {m.get("property"): m.get("content") for m in soup.find_all("meta", property=re.compile(r"^og:"))}
    add("Open Graph", ", ".join(k for k in og) or "YOK", "og:title" in og and "og:image" in og)
    links = soup.find_all("a", href=True)
    host = urlparse(r.url).netloc
    internal = [a for a in links if urlparse(urljoin(r.url, a["href"])).netloc == host]
    add("Bağlantılar", f"{len(internal)} iç, {len(links) - len(internal)} dış", True)
    sd = soup.find_all("script", type="application/ld+json")
    add("Yapısal veri (JSON-LD)", f"{len(sd)} blok", bool(sd))
    words = len(re.findall(r"\w+", soup.get_text(" ")))
    add("Kelime sayısı", words, words > 300, "300+ önerilir")
    score = round(sum(1 for x in rows if x[2]) * 100 / len(rows))
    trs = "".join(f"<tr><td>{'✅' if ok else '⚠️'}</td><td><b>{H.escape(n)}</b></td><td>{H.escape(str(v))}</td>"
                  f"<td style='color:#888'>{H.escape(tip)}</td></tr>" for n, v, ok, tip in rows)
    ctx.html = (f"<h3>SEO puanı: {score}/100</h3><table style='border-collapse:collapse;font-size:14px' cellpadding='6'>{trs}</table>"
                + (f"<p><b>Alt etiketi olmayan görseller:</b><br>{'<br>'.join(H.escape(x) for x in noalt[:30])}</p>" if noalt else ""))
    ctx.text = "\n".join(f"[{'OK' if ok else '!!'}] {n}: {v}" for n, v, ok, tip in rows)


@tool(id="keyword_density", name="Anahtar Kelime Yoğunluğu", category="seo", files="optional", accept=".txt,.html,.htm,.docx,.pdf",
      live=True, output="mixed", desc="Metindeki en sık geçen kelime ve kelime gruplarını, yoğunluk yüzdeleriyle listeleyin.",
      keywords="keyword density anahtar kelime yogunluk sayac", requires=["bs4"],
      params=[P("text", "Metin", "textarea", rows=8), P("ngram", "Kelime grubu", "select", options=[("1", "Tek kelime"), ("2", "2'li"), ("3", "3'lü")]),
              P("stop", "Bağlaç ve edatları (ve, ile, bir…) hariç tut", "checkbox", default=True)])
def keyword_density(ctx):
    from collections import Counter
    from ..core.utils import tr_lower
    from ._common import any_text
    t = any_text(ctx.files[0]) if ctx.files else ctx.p["text"]
    stop = set("ve ile bir bu da de için çok daha en gibi olan olarak ama veya ya ki mi mı mu mü ne şu o her hem kadar sonra "
               "önce the a an and or of to in for is on with by at from as it this that are be".split())
    words = [w for w in re.findall(r"[^\W\d_]+", tr_lower(t)) if len(w) > 1]
    if ctx.p["stop"]:
        words = [w for w in words if w not in stop]
    n = int(ctx.p["ngram"])
    grams = [" ".join(words[i:i + n]) for i in range(len(words) - n + 1)]
    c = Counter(grams)
    tot = max(len(grams), 1)
    ctx.text = f"Toplam {len(words)} kelime\n\n" + "\n".join(f"{k:<30} {v:>4}  %{v * 100 / tot:.2f}" for k, v in c.most_common(40))
