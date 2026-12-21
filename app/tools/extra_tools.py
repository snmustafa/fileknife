"""Extra tools: OCR, text translation, serial numbers, units/colors (in the browser)."""
from __future__ import annotations

import re
import secrets
import string

from ..core import utils
from ..core.registry import P, client_tool, tool
from ..core.utils import ToolError
from ._common import IMG_EXT, parse_pages

client_tool(id="unit_converter", name="Birim Dönüştürücü", category="extra", widget="units",
            desc="Uzunluk, ağırlık, sıcaklık, hacim, alan, hız, basınç, enerji, güç, veri boyutu, tork, yakıt tüketimi dönüşümleri.",
            keywords="unit birim cevir donustur metre inch kg lb celsius bar psi nm km mil")
client_tool(id="color_tools", name="Renk Kodları", category="extra", also=["dev", "seo"], widget="color",
            desc="Renk seçici; HEX, RGB, HSL, HSV, CMYK dönüşümü, tonlar, uyumlu paletler ve WCAG kontrast kontrolü.",
            keywords="color renk hex rgb hsl cmyk palet kontrast picker")

OCR_LANGS = [("tur", "Türkçe"), ("eng", "İngilizce"), ("tur+eng", "Türkçe + İngilizce"), ("deu", "Almanca"),
             ("fra", "Fransızca"), ("ara", "Arapça"), ("rus", "Rusça"), ("spa", "İspanyolca"), ("ita", "İtalyanca"),
             ("aze", "Azerbaycanca"), ("chi_sim", "Çince (basit)")]


def _tess():
    try:
        import pytesseract
    except ImportError:
        raise ToolError("OCR için 'pytesseract' paketi gerekli.")
    exe = utils.tesseract_exe()
    if not exe:
        raise ToolError("Tesseract OCR programı bulunamadı. https://github.com/UB-Mannheim/tesseract/wiki adresinden "
                        "Windows kurulumunu indirip kurun (Türkçe dil paketini işaretleyin), ardından paneli yeniden başlatın.")
    pytesseract.pytesseract.tesseract_cmd = exe
    return pytesseract


def _lang(pt, want: str, ctx) -> str:
    try:
        have = set(pt.get_languages(config=""))
    except Exception:
        return want
    parts = [l for l in want.split("+") if l in have]
    if not parts:
        ctx.log(f"Uyarı: '{want}' dil paketi kurulu değil; İngilizce kullanıldı. Tesseract kurulumunda dil paketini ekleyin.")
        return "eng" if "eng" in have else sorted(have)[0]
    if len(parts) < len(want.split("+")):
        ctx.log(f"Uyarı: bazı dil paketleri eksik, kullanılan: {'+'.join(parts)}")
    return "+".join(parts)


def _prep(img, enhance: bool):
    from PIL import ImageOps
    img = ImageOps.exif_transpose(img)
    if img.mode not in ("RGB", "L"):
        img = img.convert("RGB")
    if enhance:
        g = ImageOps.autocontrast(img.convert("L"))
        if max(g.size) < 1800:
            s = 1800 / max(g.size)
            g = g.resize((int(g.width * s), int(g.height * s)))
        return g
    return img


@tool(id="ocr", name="OCR (Görselden / PDF'ten Metin)", category="extra", also=["pdf", "image"], files="multi",
      accept=IMG_EXT + ",.pdf", output="mixed",
      desc="Taranmış belge, fotoğraf veya PDF'teki yazıları metne çevirin; aranabilir PDF veya Word oluşturun.",
      requires=["pytesseract", "tesseract", "pillow"], optional=["pdfium"], keywords="ocr metin tanima scan tarama yazi okuma",
      note="Bilgisayarınızda Tesseract OCR programı kurulu olmalıdır (ücretsiz). Tamamen çevrimdışı çalışır.",
      params=[P("lang", "Dil", "select", default="tur", options=OCR_LANGS),
              P("output", "Çıktı", "select", options=[("txt", "Metin (.txt)"), ("pdf", "Aranabilir PDF"),
                                                      ("docx", "Word (.docx)"), ("all", "Hepsi")]),
              P("pages", "PDF sayfaları (boş = tümü)"),
              P("dpi", "PDF tarama çözünürlüğü", "select", default="300", options=[("200", "200"), ("300", "300 (önerilen)"), ("400", "400")]),
              P("enhance", "Görüntüyü iyileştir (kontrast, büyütme)", "checkbox", default=True),
              P("psm", "Sayfa düzeni", "select", default="3", options=[("3", "Otomatik"), ("6", "Tek blok metin"),
                                                                      ("4", "Sütunlar / tablolar"), ("11", "Dağınık metin")])])
def ocr(ctx):
    import io

    from PIL import Image
    pt = _tess()
    p = ctx.p
    lang = _lang(pt, p["lang"], ctx)
    cfg = f"--psm {p['psm']}"
    all_text = []
    for fi, f in enumerate(ctx.files):
        pages = []
        if f.suffix.lower() == ".pdf":
            import pypdfium2 as pdfium
            pdf = pdfium.PdfDocument(str(f))
            idx = parse_pages(p["pages"], len(pdf))
            for i in idx:
                pages.append(("p", i, pdf[i].render(scale=int(p["dpi"]) / 72).to_pil()))
        else:
            im = Image.open(f)
            try:
                n = getattr(im, "n_frames", 1)
            except Exception:
                n = 1
            for k in range(n):
                im.seek(k)
                pages.append(("i", k, im.copy()))
        texts, pdf_pages = [], []
        for k, (_, i, img) in enumerate(pages):
            ctx.check()
            ctx.progress((fi + k / len(pages)) * 100 / len(ctx.files), f"{f.name}: sayfa {k + 1}/{len(pages)} okunuyor")
            img2 = _prep(img, p["enhance"])
            texts.append(pt.image_to_string(img2, lang=lang, config=cfg))
            if p["output"] in ("pdf", "all"):
                pdf_pages.append(pt.image_to_pdf_or_hocr(_prep(img, False), lang=lang, extension="pdf", config=cfg))
        text = "\n\n".join(t.strip() for t in texts)
        all_text.append(text)
        if p["output"] in ("txt", "all"):
            ctx.out(f"{f.stem}_ocr.txt", src=f).write_text(text, encoding="utf-8-sig")
        if p["output"] in ("docx", "all"):
            import docx
            d = docx.Document()
            for k, t in enumerate(texts):
                if k:
                    d.add_page_break()
                for para in re.split(r"\n\s*\n", t.strip()):
                    d.add_paragraph(para.replace("\n", " "))
            d.save(ctx.out(f"{f.stem}_ocr.docx", src=f))
        if pdf_pages:
            from pypdf import PdfReader, PdfWriter
            w = PdfWriter()
            for b in pdf_pages:
                for pg in PdfReader(io.BytesIO(b)).pages:
                    w.add_page(pg)
            with open(ctx.out(f"{f.stem}_aranabilir.pdf", src=f), "wb") as fh:
                w.write(fh)
    ctx.text = ("\n\n" + "─" * 40 + "\n\n").join(all_text)[:100000]
    if not ctx.text.strip():
        ctx.log("Metin bulunamadı. Daha yüksek çözünürlük veya farklı dil deneyin.")


LANGS = [("tr", "Türkçe"), ("en", "İngilizce"), ("de", "Almanca"), ("fr", "Fransızca"), ("es", "İspanyolca"), ("it", "İtalyanca"),
         ("ru", "Rusça"), ("ar", "Arapça"), ("fa", "Farsça"), ("az", "Azerbaycanca"), ("zh", "Çince"), ("ja", "Japonca"),
         ("pt", "Portekizce"), ("nl", "Felemenkçe"), ("pl", "Lehçe"), ("uk", "Ukraynaca"), ("bg", "Bulgarca"),
         ("ro", "Romence"), ("el", "Yunanca"), ("ka", "Gürcüce"), ("kk", "Kazakça"), ("uz", "Özbekçe")]


@tool(id="translate_text", name="Metin Çevirisi", category="extra", files="optional", accept=".txt,.docx,.md,.html,.srt,.csv",
      internet="optional", output="mixed", desc="Metin veya belgeleri 20+ dile çevirin. Çevrimiçi (Google) veya çevrimdışı (Argos) motor.",
      optional=["deep_translator", "argos"], keywords="translate ceviri tercume dil ingilizce",
      note="Çevrimiçi motor internet gerektirir. Çevrimdışı çeviri için Ayarlar'dan 'Argos Translate' kurun; "
           "her dil çifti modeli ilk kullanımda bir kez indirilir.",
      params=[P("text", "Metin", "textarea", rows=8),
              P("src", "Kaynak dil", "select", default="auto", options=[("auto", "Otomatik algıla")] + LANGS),
              P("dst", "Hedef dil", "select", default="en", options=LANGS),
              P("engine", "Motor", "select", options=[("auto", "Otomatik"), ("online", "Çevrimiçi (Google)"),
                                                      ("offline", "Çevrimdışı (Argos)")])])
def translate_text(ctx):
    from ._common import any_text
    from ._translate import translate
    p = ctx.p
    if ctx.files:
        for f in ctx.files:
            if f.suffix.lower() == ".srt":
                blocks = re.split(r"\n\s*\n", any_text(f).strip())
                out = []
                for k, b in enumerate(blocks):
                    ls = b.splitlines()
                    ctx.progress(k * 100 / len(blocks))
                    if len(ls) >= 3:
                        tr, _ = translate("\n".join(ls[2:]), p["src"], p["dst"], p["engine"], ctx)
                        out.append("\n".join(ls[:2] + [tr]))
                    else:
                        out.append(b)
                res = "\n\n".join(out)
                ctx.out(f"{f.stem}_{p['dst']}.srt").write_text(res, encoding="utf-8")
            elif f.suffix.lower() == ".docx":
                import docx
                d = docx.Document(str(f))
                paras = [x for x in d.paragraphs if x.text.strip()]
                for k, para in enumerate(paras):
                    ctx.check()
                    ctx.progress(k * 100 / max(len(paras), 1), f"Paragraf {k + 1}/{len(paras)}")
                    tr, _ = translate(para.text, p["src"], p["dst"], p["engine"], ctx)
                    for r in para.runs[1:]:
                        r.text = ""
                    if para.runs:
                        para.runs[0].text = tr
                    else:
                        para.text = tr
                d.save(ctx.out(f"{f.stem}_{p['dst']}.docx", src=f))
                res = "Word belgesi biçimi korunarak çevrildi."
            else:
                res, eng = translate(any_text(f), p["src"], p["dst"], p["engine"], ctx)
                ctx.out(f"{f.stem}_{p['dst']}.txt", src=f).write_text(res, encoding="utf-8-sig")
            ctx.text = res[:50000]
        return
    if not p["text"].strip():
        raise ToolError("Çevrilecek metni yazın veya dosya yükleyin.")
    res, eng = translate(p["text"], p["src"], p["dst"], p["engine"], ctx)
    ctx.text = res
    ctx.html = f"<p style='color:#888'>Motor: {eng}</p>"


@tool(id="serial_gen", name="Seri Numarası Üretici", category="extra", files="none", output="mixed",
      desc="Ürün, lisans ve garanti için şablona göre benzersiz seri numaraları üretin; TXT, CSV veya Excel olarak indirin.",
      keywords="serial seri numara lisans key anahtar kod uret garanti",
      params=[P("pattern", "Şablon", default="FK-####-****",
                help="# = rakam, ? = büyük harf, * = büyük harf veya rakam, % = küçük harf, {n} = sıra no, {yil}, {ay}. "
                     "Diğer tüm karakterler aynen yazılır."),
              P("count", "Adet", "int", default=50, min=1, max=100000),
              P("start", "Sıra no başlangıcı ({n} için)", "int", default=1),
              P("digits", "Sıra no basamak", "int", default=5, min=1, max=12),
              P("exclude", "Karışan karakterleri çıkar (0 O 1 I)", "checkbox", default=True),
              P("check", "Sona kontrol karakteri ekle (Luhn mod 36)", "checkbox"),
              P("format", "Dosya", "select", options=[("txt", "TXT"), ("csv", "CSV"), ("xlsx", "Excel")])])
def serial_gen(ctx):
    import time
    p = ctx.p
    pat = p["pattern"]
    if not pat:
        raise ToolError("Şablon girin.")
    up = string.ascii_uppercase
    dg = string.digits
    if p["exclude"]:
        up = "".join(c for c in up if c not in "OI")
        dg_x = "".join(c for c in dg if c not in "01")
    else:
        dg_x = dg
    pools = {"#": dg, "?": up, "*": up + dg_x, "%": string.ascii_lowercase}
    rand_slots = sum(1 for c in pat if c in pools)
    space = 1
    for c in pat:
        if c in pools:
            space *= len(pools[c])
    if "{n}" not in pat and space < p["count"] * 2:
        raise ToolError(f"Şablon en fazla ~{space} benzersiz kod üretebilir; daha fazla rastgele karakter ekleyin.")
    alnum = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"

    def luhn36(s):
        s = re.sub(r"[^0-9A-Z]", "", s.upper())
        tot, factor = 0, 2
        for ch in reversed(s):
            v = factor * alnum.index(ch)
            factor = 1 if factor == 2 else 2
            tot += v // 36 + v % 36
        return alnum[(36 - tot % 36) % 36]
    seen, out = set(), []
    n = p["start"]
    tries = 0
    while len(out) < p["count"]:
        tries += 1
        if tries > p["count"] * 50:
            raise ToolError("Yeterli benzersiz kod üretilemedi; şablonu genişletin.")
        s = pat.replace("{yil}", time.strftime("%Y")).replace("{ay}", time.strftime("%m")).replace("{n}", "\x00")
        s = "".join(secrets.choice(pools[c]) if c in pools else c for c in s)
        s = s.replace("\x00", str(n).zfill(p["digits"]))
        if p["check"]:
            s += luhn36(s)
        if s in seen:
            continue
        seen.add(s)
        out.append(s)
        n += 1
        if len(out) % 1000 == 0:
            ctx.progress(len(out) * 100 / p["count"])
    fmt = p["format"]
    f = ctx.out(f"seri_numaralari.{fmt}")
    if fmt == "txt":
        f.write_text("\n".join(out), encoding="utf-8")
    elif fmt == "csv":
        f.write_text("Sira;Seri No\n" + "\n".join(f"{i};{s}" for i, s in enumerate(out, 1)), encoding="utf-8-sig")
    else:
        import pandas as pd
        from ._common import write_table
        write_table(pd.DataFrame({"Sıra": range(1, len(out) + 1), "Seri No": out}), f, "xlsx")
    ctx.text = "\n".join(out[:500]) + (f"\n… toplam {len(out)} kod (tamamı dosyada)" if len(out) > 500 else "")
