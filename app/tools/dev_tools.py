"""Developer tools. Some run instantly in the browser (JS widgets)."""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import math
import os
import re
import secrets
import string
import time
import uuid
import zlib

from ..core.registry import P, client_tool, tool
from ..core.utils import ToolError

# ------------------------------------------------------------------ browser-side tools
client_tool(id="json_editor", name="JSON Düzenleyici", category="dev", widget="json",
            desc="JSON'u biçimlendirin, küçültün, doğrulayın (hata satırını gösterir), anahtarları sıralayın, ağaç görünümünde inceleyin.",
            keywords="json format beautify minify validate pretty")
client_tool(id="xml_editor", name="XML Düzenleyici", category="dev", widget="xml",
            desc="XML'i biçimlendirin, küçültün ve doğrulayın; XPath benzeri ağaç görünümü.",
            keywords="xml format beautify minify validate")
client_tool(id="code_editor", name="HTML / CSS / JS Düzenleyici", category="dev", widget="code",
            desc="HTML, CSS ve JavaScript yazın; canlı önizlemeyi anında görün, tek dosya HTML olarak indirin.",
            keywords="html css js javascript editor playground canli onizleme codepen")
client_tool(id="regex_tester", name="Regex Test", category="dev", widget="regex",
            desc="Düzenli ifadeleri canlı test edin: eşleşmeler vurgulanır, gruplar listelenir, değiştirme önizlenir.",
            keywords="regex regexp duzenli ifade test match")
client_tool(id="diff_text", name="Metin Karşılaştır", category="dev", also=["files"], widget="diff",
            desc="İki metni yan yana karşılaştırın; eklenen ve silinen satırlar renklendirilir.",
            keywords="diff compare karsilastir fark metin")
client_tool(id="timestamp", name="Zaman / Tarih Dönüştürücü", category="extra", also=["dev"], widget="time",
            desc="Unix zaman damgası ↔ tarih, saat dilimleri arası çeviri, iki tarih arası fark ve süre hesaplama.",
            keywords="time converter zaman tarih unix timestamp epoch saat dilimi timezone sure")


# ------------------------------------------------------------------ formatting / minifying
def _min_css(s):
    s = re.sub(r"/\*.*?\*/", "", s, flags=re.S)
    s = re.sub(r"\s+", " ", s)
    s = re.sub(r"\s*([{}:;,>+~])\s*", r"\1", s)
    return s.replace(";}", "}").strip()


def _beauty_css(s):
    s = _min_css(s)
    out, ind = [], 0
    buf = ""
    for ch in s:
        if ch == "{":
            out.append("  " * ind + buf.strip() + " {")
            ind += 1
            buf = ""
        elif ch == "}":
            if buf.strip():
                out.append("  " * ind + buf.strip() + ";")
            ind = max(0, ind - 1)
            out.append("  " * ind + "}")
            buf = ""
        elif ch == ";":
            out.append("  " * ind + buf.strip() + ";")
            buf = ""
        else:
            buf += ch
    return "\n".join(l.replace(":", ": ", 1) if l.strip().endswith(";") and "://" not in l else l for l in out)


def _min_js(s):
    # safe, simple minifying: removes comments and extra whitespace (leaves strings and regex alone)
    out, i, n = [], 0, len(s)
    while i < n:
        c = s[i]
        if c in "\"'`":
            j = i + 1
            while j < n and s[j] != c:
                j += 2 if s[j] == "\\" else 1
            out.append(s[i:j + 1])
            i = j + 1
        elif s.startswith("//", i):
            j = s.find("\n", i)
            i = n if j < 0 else j
        elif s.startswith("/*", i):
            j = s.find("*/", i + 2)
            i = n if j < 0 else j + 2
        else:
            out.append(c)
            i += 1
    code = "".join(out)
    lines = [re.sub(r"[ \t]+", " ", l).strip() for l in code.splitlines()]
    return "\n".join(l for l in lines if l)


def _min_html(s):
    s = re.sub(r"<!--(?!\[if).*?-->", "", s, flags=re.S)
    keep = {}

    def save(m):
        k = f"\x00{len(keep)}\x00"
        keep[k] = m.group(0)
        return k
    s = re.sub(r"<(pre|textarea|script|style)\b.*?</\1>", save, s, flags=re.S | re.I)
    s = re.sub(r">\s+<", "><", s)
    s = re.sub(r"\s{2,}", " ", s)
    for k, v in keep.items():
        s = s.replace(k, v)
    return s.strip()


def _beauty_html(s):
    from bs4 import BeautifulSoup
    return BeautifulSoup(s, "html.parser").prettify()


@tool(id="code_format", name="CSS / JS / HTML / SQL Biçimlendir & Küçült", category="dev", also=["seo"], files="optional",
      accept=".css,.js,.html,.htm,.sql,.json,.xml,.scss", live=True, output="mixed",
      desc="CSS, JavaScript, HTML, SQL kodunu okunur hale getirin veya küçültün (minify); kazancı görün.",
      requires=["bs4"], keywords="minify beautify css js html sql format kucult sikistir",
      params=[P("lang", "Dil", "select", options=[("css", "CSS"), ("js", "JavaScript"), ("html", "HTML"), ("sql", "SQL")]),
              P("action", "İşlem", "select", options=[("min", "Küçült (minify)"), ("beauty", "Biçimlendir (beautify)")]),
              P("code", "Kod", "textarea", rows=12, placeholder="Kodu yapıştırın veya dosya yükleyin")])
def code_format(ctx):
    from ._common import read_text_file
    p = ctx.p
    srcs = [(f.name, read_text_file(f)) for f in ctx.files] or [("", p["code"])]
    for name, code in srcs:
        lang = p["lang"]
        if name:
            e = name.rsplit(".", 1)[-1].lower()
            lang = {"htm": "html", "scss": "css"}.get(e, e if e in ("css", "js", "html", "sql") else lang)
        if not code.strip():
            ctx.text = ""
            return
        mn = p["action"] == "min"
        if lang == "css":
            res = _min_css(code) if mn else _beauty_css(code)
        elif lang == "js":
            res = _min_js(code) if mn else code
            if not mn:
                res = _beauty_js(code)
        elif lang == "html":
            res = _min_html(code) if mn else _beauty_html(code)
        else:
            res = _sql(code, mn)
        if name:
            st, ex = name.rsplit(".", 1)
            ctx.out(f"{st}.{'min.' if mn else ''}{ex}").write_text(res, encoding="utf-8")
        a, b = len(code.encode()), len(res.encode())
        ctx.text = res if not name or len(srcs) == 1 else ctx.text
        ctx.html = f"<p>{a:,} → {b:,} bayt ({(b - a) / a * 100:+.1f}%)</p>" if a else ""


def _beauty_js(code):
    code = _min_js(code)
    out, ind, i, n, line = [], 0, 0, len(code), ""
    while i < n:
        c = code[i]
        if c in "\"'`":
            j = i + 1
            while j < n and code[j] != c:
                j += 2 if code[j] == "\\" else 1
            line += code[i:j + 1]
            i = j + 1
            continue
        if c == "{":
            out.append("  " * ind + (line.strip() + " {").strip())
            ind += 1
            line = ""
        elif c == "}":
            if line.strip():
                out.append("  " * ind + line.strip())
            ind = max(0, ind - 1)
            line = "}"
            if i + 1 < n and code[i + 1] in ";,)":
                line += code[i + 1]
                i += 1
            out.append("  " * ind + line)
            line = ""
        elif c == ";" and line.count("(") <= line.count(")"):
            out.append("  " * ind + line.strip() + ";")
            line = ""
        elif c == "\n":
            if line.strip():
                out.append("  " * ind + line.strip())
            line = ""
        else:
            line += c
        i += 1
    if line.strip():
        out.append(line.strip())
    return "\n".join(l for l in out if l.strip())


SQL_KW = ["SELECT", "FROM", "WHERE", "AND", "OR", "ORDER BY", "GROUP BY", "HAVING", "LIMIT", "INSERT INTO", "VALUES",
          "UPDATE", "SET", "DELETE FROM", "LEFT JOIN", "RIGHT JOIN", "INNER JOIN", "JOIN", "ON", "UNION", "CREATE TABLE"]


def _sql(code, minify):
    s = re.sub(r"--[^\n]*", "", code)
    s = re.sub(r"\s+", " ", s).strip()
    if minify:
        return s
    alt = "|".join(k.replace(" ", r"\s+") for k in sorted(SQL_KW, key=len, reverse=True))
    s = re.sub(r"\s*\b(" + alt + r")\b\s*", lambda m: "\n" + re.sub(r"\s+", " ", m.group(1)).upper() + " ", s, flags=re.I)
    s = re.sub(r"\n(AND|OR|ON) ", r"\n  \1 ", s)
    s = re.sub(r",\s*", ", ", s)
    return s.strip()


# ------------------------------------------------------------------ Base64
@tool(id="base64", name="Base64 Kodla / Çöz", category="dev", files="optional", live=True, output="mixed",
      desc="Metni veya dosyayı Base64'e çevirin; Base64'ü metne ya da dosyaya geri dönüştürün (görsel için data URI).",
      keywords="base64 encode decode data uri kodla coz",
      params=[P("action", "İşlem", "select", options=[("enc", "Kodla (→ Base64)"), ("dec", "Çöz (Base64 →)")]),
              P("text", "Metin / Base64", "textarea", rows=8),
              P("urlsafe", "URL güvenli (-_ karakterleri)", "checkbox"),
              P("datauri", "Dosyalarda data URI üret (data:image/png;base64,...)", "checkbox", default=True),
              P("outname", "Çözülen dosya adı (ikili veri ise)", default="cozulmus.bin", show_if={"action": ["dec"]})])
def b64tool(ctx):
    import mimetypes
    p = ctx.p
    if ctx.files:
        outs = []
        for f in ctx.files:
            data = f.read_bytes()
            if p["action"] == "enc":
                b = (base64.urlsafe_b64encode if p["urlsafe"] else base64.b64encode)(data).decode()
                if p["datauri"]:
                    b = f"data:{mimetypes.guess_type(f.name)[0] or 'application/octet-stream'};base64,{b}"
                ctx.out(f"{f.name}.b64.txt").write_text(b, encoding="utf-8")
                outs.append(b)
            else:
                raw = _b64dec(data.decode("utf-8", "ignore"), p["urlsafe"])
                ctx.out(f.stem.replace(".b64", "") + ".bin").write_bytes(raw)
        ctx.text = outs[0][:200000] if outs else "Dosya çözüldü, indirebilirsiniz."
        return
    t = p["text"]
    if not t:
        ctx.text = ""
        return
    if p["action"] == "enc":
        ctx.text = (base64.urlsafe_b64encode if p["urlsafe"] else base64.b64encode)(t.encode("utf-8")).decode()
    else:
        raw = _b64dec(t, p["urlsafe"])
        try:
            ctx.text = raw.decode("utf-8")
        except UnicodeDecodeError:
            name = p["outname"] or "cozulmus.bin"
            ctx.out(name).write_bytes(raw)
            ctx.text = f"İkili veri çözüldü ({len(raw):,} bayt). Dosya olarak indirebilirsiniz."


def _b64dec(t, urlsafe):
    t = t.strip()
    if t.startswith("data:") and "," in t:
        t = t.split(",", 1)[1]
    t = re.sub(r"\s", "", t)
    t += "=" * (-len(t) % 4)
    try:
        return (base64.urlsafe_b64decode if urlsafe or "-" in t or "_" in t else base64.b64decode)(t)
    except (binascii.Error, ValueError) as e:
        raise ToolError(f"Geçersiz Base64: {e}")


# ------------------------------------------------------------------ hash
@tool(id="hash", name="Hash Hesapla (MD5, SHA…)", category="dev", also=["files"], files="optional", live=True, output="text",
      desc="Metin veya dosyalar için MD5, SHA-1, SHA-256, SHA-512, CRC32 değerlerini hesaplayın ve doğrulayın.",
      keywords="hash md5 sha1 sha256 sha512 crc32 checksum dogrula",
      params=[P("text", "Metin (dosya seçmediyseniz)", "textarea", rows=4),
              P("algos", "Algoritmalar", "select", default="all", options=[("all", "Hepsi"), ("md5", "MD5"), ("sha1", "SHA-1"),
                                                                          ("sha256", "SHA-256"), ("sha512", "SHA-512"), ("crc32", "CRC32")]),
              P("upper", "Büyük harf", "checkbox"),
              P("expect", "Karşılaştırılacak hash (isteğe bağlı)"),
              P("hmac_key", "HMAC anahtarı (isteğe bağlı)")])
def hash_tool(ctx):
    import hmac
    p = ctx.p
    algos = ["md5", "sha1", "sha256", "sha512", "crc32"] if p["algos"] == "all" else [p["algos"]]
    items = []
    if ctx.files:
        for f in ctx.files:
            hs = {a: hashlib.new(a) for a in algos if a != "crc32"} if not p["hmac_key"] else \
                {a: hmac.new(p["hmac_key"].encode(), digestmod=a) for a in algos if a != "crc32"}
            crc = 0
            size = f.stat().st_size
            done = 0
            with open(f, "rb") as fh:
                while True:
                    b = fh.read(1 << 20)
                    if not b:
                        break
                    for h in hs.values():
                        h.update(b)
                    crc = zlib.crc32(b, crc)
                    done += len(b)
                    ctx.progress(done * 100 / max(size, 1))
            items.append((f.name, {**{a: h.hexdigest() for a, h in hs.items()}, **({"crc32": f"{crc:08x}"} if "crc32" in algos else {})}))
    else:
        data = p["text"].encode("utf-8")
        res = {}
        for a in algos:
            if a == "crc32":
                res[a] = f"{zlib.crc32(data):08x}"
            elif p["hmac_key"]:
                res[a] = hmac.new(p["hmac_key"].encode(), data, a).hexdigest()
            else:
                res[a] = hashlib.new(a, data).hexdigest()
        items.append(("metin", res))
    exp = p["expect"].strip().lower()
    lines = []
    for name, res in items:
        if len(items) > 1 or ctx.files:
            lines.append(f"■ {name}")
        for a, v in res.items():
            v2 = v.upper() if p["upper"] else v
            mark = "  ✓ EŞLEŞTİ" if exp and v == exp else ""
            lines.append(f"{(('HMAC-' if p['hmac_key'] and a != 'crc32' else '') + a.upper()):<12} {v2}{mark}")
        lines.append("")
    if exp and not any(exp == v for _, r in items for v in r.values()):
        lines.append("✗ Girilen hash hiçbir değerle eşleşmedi.")
    ctx.text = "\n".join(lines).strip()


# ------------------------------------------------------------------ UUID
def uuid7():
    ms = int(time.time() * 1000)
    rnd = secrets.token_bytes(10)
    b = ms.to_bytes(6, "big") + bytes([0x70 | (rnd[0] & 0x0F), rnd[1], 0x80 | (rnd[2] & 0x3F)]) + rnd[3:]
    return uuid.UUID(bytes=b)


@tool(id="uuid_gen", name="UUID / GUID Üret", category="dev", files="none", live=True, output="text",
      desc="Toplu UUID v4 (rastgele), v7 (zaman sıralı), v1, v5 veya kısa ID üretin.",
      keywords="uuid guid id uret generate v4 v7 nanoid",
      params=[P("version", "Tür", "select", default="4", options=[("4", "UUID v4 (rastgele)"), ("7", "UUID v7 (zaman sıralı)"),
                                                                   ("1", "UUID v1"), ("5", "UUID v5 (isimden)"),
                                                                   ("nano", "Kısa ID (21 karakter)")]),
              P("count", "Adet", "int", default=5, min=1, max=10000),
              P("name", "İsim (v5 için)", default="ornekfirma.com.tr", show_if={"version": ["5"]}),
              P("upper", "Büyük harf", "checkbox"), P("nohyphen", "Tiresiz", "checkbox"),
              P("braces", "{ } içinde (GUID)", "checkbox")])
def uuid_gen(ctx):
    p = ctx.p
    out = []
    alphabet = string.ascii_letters + string.digits + "_-"
    for i in range(p["count"]):
        v = p["version"]
        if v == "nano":
            s = "".join(secrets.choice(alphabet) for _ in range(21))
        else:
            u = {"4": uuid.uuid4, "7": uuid7, "1": uuid.uuid1}.get(v)
            u = u() if u else uuid.uuid5(uuid.NAMESPACE_DNS, f"{p['name']}{'' if p['count'] == 1 else i}")
            s = u.hex if p["nohyphen"] else str(u)
            if p["upper"]:
                s = s.upper()
            if p["braces"]:
                s = "{" + s + "}"
        out.append(s)
    ctx.text = "\n".join(out)


# ------------------------------------------------------------------ password generator
@tool(id="password_gen", name="Şifre Üretici", category="dev", files="none", live=True, output="text",
      desc="Kriptografik olarak güvenli, istenen uzunluk ve karakterlerde şifreler üretin; güç (entropi) hesaplanır.",
      keywords="password sifre parola uret generate guvenli strong passphrase",
      params=[P("length", "Uzunluk", "range", default=16, min=4, max=128),
              P("count", "Adet", "int", default=5, min=1, max=500),
              P("upper", "Büyük harf (A-Z)", "checkbox", default=True), P("lower", "Küçük harf (a-z)", "checkbox", default=True),
              P("digits", "Rakam (0-9)", "checkbox", default=True), P("symbols", "Sembol (!@#…)", "checkbox", default=True),
              P("ambiguous", "Karışabilen karakterleri çıkar (0 O l 1 I)", "checkbox", default=True),
              P("mode", "Tür", "select", options=[("chars", "Karakter şifresi"), ("words", "Kelime şifresi (hatırlanabilir)"),
                                                  ("pin", "PIN (yalnızca rakam)")])])
def password_gen(ctx):
    p = ctx.p
    n = int(p["length"])
    out = []
    if p["mode"] == "words":
        words = ("elma armut kiraz deniz bulut yildiz gunes ay kalem kitap masa kapi pencere agac cicek nehir dag orman "
                 "kartal aslan kaplan tilki kurt ayi balina yunus mavi yesil kirmizi sari turuncu mor beyaz siyah gri "
                 "hizli yavas buyuk kucuk sicak soguk tatli eksi yeni eski guclu sessiz parlak derin uzun kisa genis "
                 "motor kablo vida cekic anahtar kilit sinyal sensor devre modul pil lamba ekran tus kart kod").split()
        k = max(3, n // 5)
        for _ in range(p["count"]):
            ws = [secrets.choice(words).capitalize() for _ in range(k)]
            out.append("-".join(ws) + "-" + str(secrets.randbelow(100)))
        ent = k * math.log2(len(words)) + math.log2(100)
    else:
        pool = ""
        req = []
        if p["mode"] == "pin":
            pool = string.digits
            req = []
        else:
            sets = [(p["upper"], string.ascii_uppercase), (p["lower"], string.ascii_lowercase), (p["digits"], string.digits),
                    (p["symbols"], "!@#$%^&*()-_=+[]{};:,.?/")]
            for on, s in sets:
                if on:
                    if p["ambiguous"]:
                        s = "".join(c for c in s if c not in "0Ol1I|")
                    pool += s
                    req.append(s)
        if not pool:
            raise ToolError("En az bir karakter türü seçin.")
        for _ in range(p["count"]):
            while True:
                pw = "".join(secrets.choice(pool) for _ in range(n))
                if all(any(c in s for c in pw) for s in req) or n < len(req):
                    break
            out.append(pw)
        ent = n * math.log2(len(pool))
    lvl = "Çok zayıf" if ent < 40 else "Zayıf" if ent < 60 else "İyi" if ent < 80 else "Güçlü" if ent < 110 else "Çok güçlü"
    ctx.text = "\n".join(out)
    ctx.html = f"<p><b>Güç:</b> {lvl} — yaklaşık {ent:.0f} bit entropi</p>"


# ------------------------------------------------------------------ URL / text encoding
@tool(id="text_tools", name="Metin Dönüştürücü", category="dev", also=["extra"], files="none", live=True, output="text",
      desc="Büyük/küçük harf, Türkçe karakter temizleme, satır sıralama/tekilleştirme, kelime-karakter sayımı ve daha fazlası.",
      keywords="text metin buyuk kucuk harf sirala tekrar say sayac case slug trim",
      params=[P("action", "İşlem", "select", options=[
                  ("upper", "TÜMÜ BÜYÜK"), ("lower", "tümü küçük"), ("title", "Baş Harfler Büyük"), ("sentence", "Cümle düzeni"),
                  ("ascii", "Türkçe karakterleri çevir (ş→s)"), ("sort", "Satırları sırala (A→Z)"), ("sortd", "Satırları sırala (Z→A)"),
                  ("uniq", "Tekrarlanan satırları kaldır"), ("rev", "Satırları ters çevir"), ("trim", "Boşlukları temizle"),
                  ("noempty", "Boş satırları sil"), ("join", "Satırları birleştir (virgülle)"), ("split", "Virgülleri satıra böl"),
                  ("count", "Say (karakter, kelime, satır)"), ("camel", "camelCase"), ("snake", "snake_case"), ("kebab", "kebab-case")]),
              P("text", "Metin", "textarea", rows=10)])
def text_tools(ctx):
    from ..core.utils import slugify, tr_ascii, tr_lower, tr_title, tr_upper
    t, a = ctx.p["text"], ctx.p["action"]
    lines = t.splitlines()
    if a == "upper":
        r = tr_upper(t)
    elif a == "lower":
        r = tr_lower(t)
    elif a == "title":
        r = "\n".join(tr_title(l) for l in lines)
    elif a == "sentence":
        r = re.sub(r"(^\s*|[.!?]\s+)(\w)", lambda m: m.group(1) + tr_upper(m.group(2)), tr_lower(t), flags=re.M)
    elif a == "ascii":
        r = tr_ascii(t)
    elif a in ("sort", "sortd"):
        alpha = "0123456789abcçdefgğhıijklmnoöprsştuüvyz"
        r = "\n".join(sorted(lines, key=lambda s: [alpha.find(c) if c in alpha else 100 + ord(c) for c in tr_lower(s)],
                             reverse=a == "sortd"))
    elif a == "uniq":
        seen, out = set(), []
        for l in lines:
            if l not in seen:
                seen.add(l)
                out.append(l)
        r = "\n".join(out) + f"\n\n— {len(lines) - len(out)} tekrar kaldırıldı"
    elif a == "rev":
        r = "\n".join(reversed(lines))
    elif a == "trim":
        r = "\n".join(re.sub(r"[ \t]+", " ", l).strip() for l in lines)
    elif a == "noempty":
        r = "\n".join(l for l in lines if l.strip())
    elif a == "join":
        r = ", ".join(l.strip() for l in lines if l.strip())
    elif a == "split":
        r = "\n".join(x.strip() for x in t.split(",") if x.strip())
    elif a == "count":
        words = re.findall(r"\w+", t)
        nospace = len(re.sub(r"\s", "", t))
        paras = len([x for x in re.split(r"\n\s*\n", t) if x.strip()])
        sents = len(re.findall(r"[.!?]+(\s|$)", t))
        r = (f"Karakter: {len(t):,}\nKarakter (boşluksuz): {nospace:,}\nKelime: {len(words):,}\n"
             f"Satır: {len(lines):,}\nParagraf: {paras:,}\nCümle: {sents:,}\n"
             f"Tahmini okuma süresi: {max(1, round(len(words) / 200))} dk")
    else:
        parts = re.findall(r"[A-Za-z0-9]+", tr_ascii(t))
        if a == "camel":
            r = (parts[0].lower() + "".join(w.capitalize() for w in parts[1:])) if parts else ""
        elif a == "snake":
            r = "_".join(w.lower() for w in parts)
        else:
            r = "-".join(w.lower() for w in parts)
    ctx.text = r
