"""PDF tools."""
from __future__ import annotations

import io
import json
import shutil
from pathlib import Path

from ..core import utils
from ..core.registry import P, tool
from ..core.utils import ToolError, rl_font
from ._common import IMG_EXT, chunk_text, open_pdf_reader, parse_pages, pdf_text

PDF = ".pdf"


# ------------------------------------------------------------------ merge
@tool(id="pdf_merge", name="PDF Birleştir", category="pdf", files="multi", accept=PDF, min_files=2,
      desc="Birden fazla PDF'i istediğiniz sırayla tek dosyada birleştirin. Sırayı listede sürükleyerek değiştirin.",
      requires=["pypdf"], keywords="merge birlestir combine",
      params=[P("name", "Çıktı dosya adı", default="birlestirilmis.pdf"),
              P("bookmarks", "Her dosya için yer imi ekle", "checkbox", default=True)])
def pdf_merge(ctx):
    from pypdf import PdfWriter
    w = PdfWriter()
    for i, f in ctx.iter(ctx.files, "Ekleniyor"):
        r = open_pdf_reader(f)
        w.append(r, outline_item=f.stem if ctx.p["bookmarks"] else None)
    name = ctx.p["name"] or "birlestirilmis.pdf"
    if not name.lower().endswith(".pdf"):
        name += ".pdf"
    with open(ctx.out(name), "wb") as fh:
        w.write(fh)


# ------------------------------------------------------------------ split
@tool(id="pdf_split", name="PDF Böl", category="pdf", files="single", accept=PDF,
      desc="PDF'i her sayfa ayrı olacak şekilde, belirli aralıklara göre veya N sayfada bir bölün.",
      requires=["pypdf"], keywords="split ayir sayfa cikar extract",
      params=[P("mode", "Bölme şekli", "select", options=[
                  ("each", "Her sayfa ayrı dosya"), ("ranges", "Aralıklara göre (her aralık ayrı dosya)"),
                  ("every", "Her N sayfada bir"), ("extract", "Seçili sayfaları tek PDF'e çıkar")]),
              P("ranges", "Aralıklar", placeholder="1-3, 4-7, 8-", show_if={"mode": ["ranges"]},
                help="Virgülle ayrılan her aralık ayrı dosya olur."),
              P("pages", "Sayfalar", placeholder="1,3,5-8", show_if={"mode": ["extract"]}),
              P("n", "Kaç sayfada bir", "int", default=2, min=1, show_if={"mode": ["every"]})])
def pdf_split(ctx):
    from pypdf import PdfWriter
    for fi, f in enumerate(ctx.files):
        r = open_pdf_reader(f)
        total = len(r.pages)
        mode = ctx.p["mode"]
        groups = []
        if mode == "each":
            groups = [[i] for i in range(total)]
        elif mode == "every":
            n = ctx.p["n"]
            groups = [list(range(i, min(i + n, total))) for i in range(0, total, n)]
        elif mode == "ranges":
            parts = [x for x in ctx.p["ranges"].replace(";", ",").split(",") if x.strip()]
            if not parts:
                raise ToolError("Aralık girin. Örnek: 1-3, 4-7")
            groups = [parse_pages(x, total) for x in parts]
        else:
            groups = [parse_pages(ctx.p["pages"], total)]
        width = len(str(total))
        for gi, g in enumerate(groups):
            ctx.check()
            ctx.progress((fi + gi / max(len(groups), 1)) * 100 / len(ctx.files), f"{f.name}: {gi + 1}/{len(groups)}")
            w = PdfWriter()
            for i in g:
                w.add_page(r.pages[i])
            if len(g) == 1:
                nm = f"{f.stem}_s{g[0] + 1:0{width}d}.pdf"
            else:
                nm = f"{f.stem}_s{g[0] + 1}-{g[-1] + 1}.pdf"
            with open(ctx.out(nm), "wb") as fh:
                w.write(fh)


# ------------------------------------------------------------------ compress
def _compress_images(pdf, max_px: int, quality: int, gray: bool, ctx=None):
    import pikepdf
    from PIL import Image
    seen = set()
    images = []
    for obj in pdf.objects:
        if isinstance(obj, pikepdf.Stream) and obj.get("/Subtype") == "/Image":
            images.append(obj)
    changed = 0
    for idx, obj in enumerate(images):
        if ctx:
            ctx.check()
            ctx.progress(5 + 80 * idx / max(len(images), 1), f"Görseller işleniyor ({idx + 1}/{len(images)})")
        key = obj.objgen
        if key in seen:
            continue
        seen.add(key)
        try:
            if obj.get("/ImageMask") or int(obj.get("/BitsPerComponent", 8)) < 8:
                continue
            w, h = int(obj.Width), int(obj.Height)
            if w < 48 or h < 48:
                continue
            old_len = len(obj.read_raw_bytes())
            pim = pikepdf.PdfImage(obj)
            im = pim.as_pil_image()
            if im.mode in ("RGBA", "LA", "P", "PA", "CMYK", "I", "I;16", "1", "YCbCr", "LAB"):
                im = im.convert("RGB")
            if gray and im.mode != "L":
                im = im.convert("L")
            if im.mode not in ("RGB", "L"):
                im = im.convert("RGB")
            scale = min(1.0, max_px / max(w, h))
            if scale < 1.0:
                im = im.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.LANCZOS)
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=quality, optimize=True, progressive=True)
            data = buf.getvalue()
            if len(data) >= old_len * 0.95:
                continue
            obj.write(data, filter=pikepdf.Name.DCTDecode)
            obj.Width, obj.Height = im.width, im.height
            obj.ColorSpace = pikepdf.Name.DeviceGray if im.mode == "L" else pikepdf.Name.DeviceRGB
            obj.BitsPerComponent = 8
            for k in ("/DecodeParms", "/Decode", "/Interpolate", "/Intent"):
                if k in obj:
                    del obj[k]
            changed += 1
        except Exception:
            continue
    return changed, len(images)


@tool(id="pdf_compress", name="PDF Sıkıştır", category="pdf", files="single", accept=PDF,
      desc="PDF boyutunu küçültün. Görseller yeniden sıkıştırılır, gereksiz veriler temizlenir.",
      requires=["pikepdf", "pillow"], keywords="compress kucult boyut optimize",
      params=[P("level", "Sıkıştırma seviyesi", "select", default="medium", options=[
                  ("lossless", "Kayıpsız (yalnızca yapı optimizasyonu)"), ("light", "Hafif (yüksek kalite)"),
                  ("medium", "Önerilen (iyi kalite, küçük boyut)"), ("strong", "Güçlü (en küçük boyut)"),
                  ("custom", "Özel ayar")]),
              P("max_px", "En uzun kenar (piksel)", "int", default=1600, min=200, max=10000, show_if={"level": ["custom"]}),
              P("quality", "JPEG kalitesi", "range", default=60, min=10, max=95, step=1, show_if={"level": ["custom"]}),
              P("gray", "Siyah-beyaz yap (gri tonlama)", "checkbox"),
              P("strip", "Meta verileri sil", "checkbox", default=True)])
def pdf_compress(ctx):
    import pikepdf
    presets = {"light": (2400, 82), "medium": (1700, 65), "strong": (1150, 45)}
    for i, f in enumerate(ctx.files):
        ctx.progress(i * 100 / len(ctx.files), f"{f.name} açılıyor")
        try:
            pdf = pikepdf.open(f)
        except pikepdf.PasswordError:
            raise ToolError(f"{f.name} şifreli. Önce şifresini kaldırın.")
        lvl = ctx.p["level"]
        if lvl != "lossless":
            mx, q = presets.get(lvl, (ctx.p["max_px"], int(ctx.p["quality"])))
            _compress_images(pdf, mx, q, ctx.p["gray"], ctx if len(ctx.files) == 1 else None)
        elif ctx.p["gray"]:
            _compress_images(pdf, 100000, 90, True)
        if ctx.p["strip"]:
            try:
                with pdf.open_metadata() as meta:
                    for k in list(meta.keys()):
                        del meta[k]
            except Exception:
                pass
            if "/Info" in pdf.trailer:
                del pdf.trailer["/Info"]
        try:
            pdf.remove_unreferenced_resources()
        except Exception:
            pass
        ctx.progress((i + 0.9) * 100 / len(ctx.files), "Kaydediliyor")
        out = ctx.out(f"{f.stem}_sikistirilmis.pdf", src=f)
        pdf.save(out, compress_streams=True, recompress_flate=True,
                 object_stream_mode=pikepdf.ObjectStreamMode.generate)
        pdf.close()
        if out.stat().st_size >= f.stat().st_size:
            shutil.copyfile(f, out)
            ctx.log(f"{f.name}: dosya zaten optimize; daha fazla küçültülemedi (orijinal korundu).")


# ------------------------------------------------------------------ PDF -> Word
@tool(id="pdf_to_word", name="PDF → Word", category="pdf", files="single", accept=PDF,
      desc="PDF'i düzenlenebilir Word (.docx) belgesine dönüştürün. Tablo, görsel ve düzen korunmaya çalışılır.",
      requires=["docx"], optional=["pdf2docx"], keywords="pdf2word docx donustur convert",
      note="Taranmış (resim) PDF'lerde önce OCR aracını kullanın.",
      params=[P("pages", "Sayfalar (boş = tümü)", placeholder="1-5"),
              P("engine", "Yöntem", "select", options=[("auto", "Düzen korumalı (pdf2docx)"), ("text", "Yalnızca metin")])])
def pdf_to_word(ctx):
    for i, f in enumerate(ctx.files):
        r = open_pdf_reader(f)
        total = len(r.pages)
        pages = parse_pages(ctx.p["pages"], total)
        out = ctx.out(f"{f.stem}.docx", src=f)
        ctx.progress(i * 100 / len(ctx.files) + 5, f"{f.name} dönüştürülüyor ({len(pages)} sayfa)")
        done = False
        if ctx.p["engine"] == "auto":
            try:
                from pdf2docx import Converter
                cv = Converter(str(f))
                try:
                    cv.convert(str(out), pages=pages)
                finally:
                    cv.close()
                done = True
            except ImportError:
                ctx.log("pdf2docx kurulu değil; yalnızca metin aktarıldı.")
            except Exception as e:
                ctx.log(f"Düzen korumalı dönüşüm başarısız ({e}); metin olarak aktarıldı.")
        if not done:
            import docx
            d = docx.Document()
            text = pdf_text(f, pages)
            for pi, ptxt in enumerate(text.split("\f")):
                if pi:
                    d.add_page_break()
                for para in ptxt.split("\n"):
                    d.add_paragraph(para.strip())
            d.save(str(out))


# ------------------------------------------------------------------ Office -> PDF
def office_to_pdf(src: Path, out: Path, engine: str, ctx) -> str:
    """Converts to PDF with LibreOffice / MS Office. Returns the method used, or '' if it fails."""
    e = src.suffix.lower()
    if engine in ("auto", "msoffice") and utils.IS_WIN:
        try:
            import pythoncom
            import win32com.client
            pythoncom.CoInitialize()
            try:
                if e in (".doc", ".docx", ".rtf", ".odt", ".txt") and utils.ms_word_available():
                    app = win32com.client.DispatchEx("Word.Application")
                    app.Visible = False
                    app.DisplayAlerts = 0
                    try:
                        doc = app.Documents.Open(str(src), ReadOnly=True, AddToRecentFiles=False)
                        doc.SaveAs(str(out), FileFormat=17)
                        doc.Close(False)
                    finally:
                        app.Quit()
                    return "Microsoft Word"
                if e in (".xls", ".xlsx", ".xlsm", ".csv", ".ods") and utils.ms_excel_available():
                    app = win32com.client.DispatchEx("Excel.Application")
                    app.Visible = False
                    app.DisplayAlerts = False
                    try:
                        wb = app.Workbooks.Open(str(src), ReadOnly=True)
                        wb.ExportAsFixedFormat(0, str(out))
                        wb.Close(False)
                    finally:
                        app.Quit()
                    return "Microsoft Excel"
            finally:
                pythoncom.CoUninitialize()
        except ImportError:
            pass
        except Exception as ex:
            ctx.log(f"Microsoft Office ile dönüştürülemedi: {ex}")
    if engine in ("auto", "libreoffice"):
        so = utils.soffice_exe()
        if so:
            outdir = ctx.tmp / "lo"
            outdir.mkdir(exist_ok=True)
            profile = (ctx.tmp / "lo_profile").resolve().as_uri()
            code, o, er = utils.run_cmd([so, f"-env:UserInstallation={profile}", "--headless", "--norestore",
                                         "--convert-to", "pdf", "--outdir", outdir, src], timeout=600)
            res = outdir / (src.stem + ".pdf")
            if res.exists():
                shutil.move(str(res), out)
                return "LibreOffice"
            ctx.log(f"LibreOffice dönüştüremedi: {er.strip()[-300:]}")
    return ""


def _simple_docx_pdf(src: Path, out: Path):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from xml.sax.saxutils import escape
    fn, fb = rl_font(), rl_font(True)
    st = ParagraphStyle("n", fontName=fn, fontSize=10.5, leading=14)
    hs = {i: ParagraphStyle(f"h{i}", fontName=fb, fontSize=s, leading=s * 1.3, spaceBefore=8, spaceAfter=4)
          for i, s in ((1, 18), (2, 15), (3, 13))}
    story = []
    e = src.suffix.lower()
    if e == ".docx":
        import docx
        d = docx.Document(str(src))
        body = d.element.body
        for child in body.iterchildren():
            tag = child.tag.split("}")[-1]
            if tag == "p":
                from docx.text.paragraph import Paragraph as DP
                para = DP(child, d)
                txt = escape(para.text)
                sname = (para.style.name or "").lower() if para.style is not None else ""
                if not txt.strip():
                    story.append(Spacer(1, 6))
                elif sname.startswith("heading") or sname.startswith("başlık") or sname == "title":
                    lvl = int("".join(c for c in sname if c.isdigit()) or 1)
                    story.append(Paragraph(txt, hs.get(min(lvl, 3), hs[3])))
                else:
                    runs = []
                    for r in para.runs:
                        t = escape(r.text)
                        if r.bold:
                            t = f"<b>{t}</b>"
                        if r.italic:
                            t = f"<i>{t}</i>"
                        runs.append(t)
                    story.append(Paragraph("".join(runs) or txt, st))
            elif tag == "tbl":
                from docx.table import Table as DT
                t = DT(child, d)
                data = [[Paragraph(escape(c.text), st) for c in row.cells] for row in t.rows]
                if data:
                    tb = Table(data, repeatRows=1)
                    tb.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                                            ("VALIGN", (0, 0), (-1, -1), "TOP")]))
                    story += [tb, Spacer(1, 6)]
    else:
        from ._common import any_text
        for line in any_text(src).splitlines():
            story.append(Paragraph(escape(line) or "&nbsp;", st))
    SimpleDocTemplate(str(out), pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm,
                      topMargin=18 * mm, bottomMargin=18 * mm).build(story or [Paragraph(" ", st)])


@tool(id="word_to_pdf", name="Word → PDF", category="pdf", files="single", accept=".docx,.doc,.odt,.rtf,.txt",
      desc="Word belgelerini PDF'e dönüştürün.", requires=["reportlab", "docx"], optional=["office"],
      keywords="docx2pdf word pdf donustur",
      note="Birebir düzen için bilgisayarınızda Microsoft Word veya LibreOffice kurulu olmalı. "
           "Hiçbiri yoksa metin, başlık ve tablolar korunarak basit dönüşüm yapılır.",
      params=[P("engine", "Yöntem", "select", options=[("auto", "Otomatik (en iyisi)"), ("msoffice", "Microsoft Word"),
                                                       ("libreoffice", "LibreOffice"), ("simple", "Basit (dahili)")])])
def word_to_pdf(ctx):
    for i, f in ctx.iter(ctx.files, "Dönüştürülüyor"):
        out = ctx.out(f"{f.stem}.pdf", src=f)
        used = office_to_pdf(f, out, ctx.p["engine"], ctx) if ctx.p["engine"] != "simple" else ""
        if not used:
            if f.suffix.lower() in (".doc", ".odt", ".rtf"):
                raise ToolError(f"{f.suffix} dosyaları için Microsoft Word veya LibreOffice gerekir.")
            _simple_docx_pdf(f, out)
            used = "dahili basit dönüştürücü"
        ctx.log(f"{f.name} → {out.name} ({used})")


# ------------------------------------------------------------------ PDF -> Excel
@tool(id="pdf_to_excel", name="PDF → Excel", category="pdf", files="single", accept=PDF,
      desc="PDF içindeki tabloları Excel'e aktarın. Her tablo ayrı sayfaya veya tek sayfaya yazılır.",
      requires=["pdfplumber", "openpyxl"], keywords="pdf2excel tablo xlsx",
      params=[P("pages", "Sayfalar (boş = tümü)", placeholder="1-3"),
              P("layout", "Yerleşim", "select", options=[("sheets", "Her tablo ayrı çalışma sayfası"),
                                                         ("one", "Tüm tablolar tek sayfada")]),
              P("strategy", "Tablo algılama", "select", options=[("lines", "Çizgili tablolar"),
                                                                 ("text", "Çizgisiz (boşluklara göre)")])])
def pdf_to_excel(ctx):
    import pdfplumber
    from openpyxl import Workbook
    from openpyxl.styles import Font
    from ._common import autosize, parse_number
    settings = {} if ctx.p["strategy"] == "lines" else {"vertical_strategy": "text", "horizontal_strategy": "text"}
    for f in ctx.files:
        wb = Workbook()
        wb.remove(wb.active)
        one = wb.create_sheet("Tablolar") if ctx.p["layout"] == "one" else None
        count = 0
        with pdfplumber.open(str(f)) as pdf:
            idx = parse_pages(ctx.p["pages"], len(pdf.pages))
            for k, pi in enumerate(idx):
                ctx.check()
                ctx.progress(k * 100 / len(idx), f"Sayfa {pi + 1} taranıyor")
                for t in pdf.pages[pi].extract_tables(settings) or []:
                    rows = [[(c or "").replace("\n", " ").strip() for c in row] for row in t if row]
                    if not rows or all(not any(r) for r in rows):
                        continue
                    count += 1
                    ws = one or wb.create_sheet(f"S{pi + 1}_T{count}"[:31])
                    if one is not None and ws.max_row > 1:
                        ws.append([])
                    if one is not None:
                        ws.append([f"Sayfa {pi + 1} - Tablo {count}"])
                        ws.cell(ws.max_row, 1).font = Font(bold=True, color="2563EB")
                    for ri, row in enumerate(rows):
                        vals = []
                        for c in row:
                            n = parse_number(c) if c and any(ch.isdigit() for ch in c) and len(c) < 20 \
                                and not any(ch.isalpha() for ch in c) else None
                            vals.append(n if n is not None else c)
                        ws.append(vals)
                        if ri == 0 and one is None:
                            for cell in ws[ws.max_row]:
                                cell.font = Font(bold=True)
                    autosize(ws)
        if count == 0:
            ws = wb.create_sheet("Metin")
            ctx.log(f"{f.name}: tablo bulunamadı; metin satırları aktarıldı.")
            import re
            for line in pdf_text(f).splitlines():
                if line.strip():
                    ws.append(re.split(r"\s{2,}|\t", line.strip()))
        wb.save(ctx.out(f"{f.stem}.xlsx", src=f))
        ctx.log(f"{f.name}: {count} tablo aktarıldı.")


# ------------------------------------------------------------------ Excel -> PDF
@tool(id="excel_to_pdf", name="Excel → PDF", category="pdf", also=["excel"], files="single",
      accept=".xlsx,.xlsm,.xls,.csv,.ods", desc="Excel veya CSV tablolarını PDF'e dönüştürün.",
      requires=["reportlab", "pandas", "openpyxl"], optional=["office"], keywords="xlsx2pdf tablo",
      note="Excel'deki biçimlendirmeyi birebir korumak için Microsoft Excel veya LibreOffice gerekir; "
           "yoksa veriler düzenli bir tablo olarak PDF'e yazılır.",
      params=[P("engine", "Yöntem", "select", options=[("auto", "Otomatik"), ("simple", "Dahili tablo düzeni")]),
              P("orientation", "Sayfa yönü", "select", options=[("auto", "Otomatik"), ("portrait", "Dikey"),
                                                               ("landscape", "Yatay")])])
def excel_to_pdf(ctx):
    from ._common import read_table
    for f in ctx.files:
        out = ctx.out(f"{f.stem}.pdf", src=f)
        used = office_to_pdf(f, out, "auto", ctx) if ctx.p["engine"] == "auto" else ""
        if used:
            ctx.log(f"{f.name} → PDF ({used})")
            continue
        sheets = read_table(f, all_sheets=True)
        _tables_pdf(sheets, out, ctx.p["orientation"], f.stem)
        ctx.log(f"{f.name} → PDF (dahili tablo düzeni)")


def _tables_pdf(sheets: dict, out: Path, orientation: str, title: str):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Table, TableStyle
    from xml.sax.saxutils import escape
    fn, fb = rl_font(), rl_font(True)
    maxcols = max((len(df.columns) for df in sheets.values()), default=1)
    land = orientation == "landscape" or (orientation == "auto" and maxcols > 6)
    ps = landscape(A4) if land else A4
    avail = ps[0] - 24 * mm
    fs = 9 if maxcols <= 8 else 7.5 if maxcols <= 12 else 6
    cell = ParagraphStyle("c", fontName=fn, fontSize=fs, leading=fs * 1.25)
    head = ParagraphStyle("h", fontName=fb, fontSize=fs, leading=fs * 1.25, textColor=colors.white)
    tstyle = ParagraphStyle("t", fontName=fb, fontSize=13, leading=17, spaceAfter=6)
    story = []
    for si, (name, df) in enumerate(sheets.items()):
        if si:
            story.append(PageBreak())
        story.append(Paragraph(escape(f"{title} – {name}" if len(sheets) > 1 else title), tstyle))
        df = df.fillna("")
        data = [[Paragraph(escape(str(c)), head) for c in df.columns]]
        for row in df.itertuples(index=False):
            data.append([Paragraph(escape(_fmt_cell(v)), cell) for v in row])
        ncol = max(len(df.columns), 1)
        lens = [max([len(str(c))] + [len(_fmt_cell(v)) for v in df.iloc[:200, i]]) for i, c in enumerate(df.columns)] \
            if len(df.columns) else [1]
        tot = sum(min(max(l, 3), 40) for l in lens) or 1
        widths = [avail * min(max(l, 3), 40) / tot for l in lens][:ncol]
        t = Table(data, colWidths=widths, repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2563eb")),
            ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#c7d2e5")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f3f6fc")]),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        story.append(t)
    SimpleDocTemplate(str(out), pagesize=ps, leftMargin=12 * mm, rightMargin=12 * mm, topMargin=12 * mm,
                      bottomMargin=12 * mm).build(story)


def _fmt_cell(v):
    if isinstance(v, float):
        if v != v:
            return ""
        if v.is_integer():
            return str(int(v))
        return f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    if hasattr(v, "strftime"):
        try:
            return v.strftime("%d.%m.%Y") if not getattr(v, "hour", 0) else v.strftime("%d.%m.%Y %H:%M")
        except Exception:
            pass
    return str(v)


# ------------------------------------------------------------------ PDF -> image
@tool(id="pdf_to_img", name="PDF → JPG / PNG", category="pdf", also=["image"], files="single", accept=PDF,
      desc="PDF sayfalarını yüksek kaliteli görsellere dönüştürün.", requires=["pdfium", "pillow"],
      keywords="pdf2jpg pdf2png resim gorsel",
      params=[P("format", "Format", "select", options=[("jpg", "JPG"), ("png", "PNG"), ("webp", "WEBP")]),
              P("dpi", "Çözünürlük (DPI)", "select", default="150",
                options=[("72", "72 (ekran)"), ("150", "150 (önerilen)"), ("200", "200"), ("300", "300 (baskı)"), ("600", "600")]),
              P("pages", "Sayfalar (boş = tümü)", placeholder="1-3,5"),
              P("quality", "Kalite", "range", default=90, min=40, max=100, show_if={"format": ["jpg", "webp"]})])
def pdf_to_img(ctx):
    import pypdfium2 as pdfium
    fmt = ctx.p["format"]
    scale = int(ctx.p["dpi"]) / 72
    for f in ctx.files:
        try:
            pdf = pdfium.PdfDocument(str(f))
        except Exception as e:
            raise ToolError(f"{f.name} açılamadı (şifreli olabilir): {e}")
        idx = parse_pages(ctx.p["pages"], len(pdf))
        width = len(str(len(pdf)))
        for k, i in enumerate(idx):
            ctx.check()
            ctx.progress(k * 100 / len(idx), f"{f.name}: sayfa {i + 1}")
            img = pdf[i].render(scale=scale, fill_color=(255, 255, 255, 255)).to_pil()
            out = ctx.out(f"{f.stem}_s{i + 1:0{width}d}.{fmt}")
            if fmt == "png":
                img.save(out, "PNG", optimize=True)
            elif fmt == "webp":
                img.save(out, "WEBP", quality=int(ctx.p["quality"]))
            else:
                img.convert("RGB").save(out, "JPEG", quality=int(ctx.p["quality"]), optimize=True, dpi=(int(ctx.p["dpi"]),) * 2)
        pdf.close()


# ------------------------------------------------------------------ image -> PDF
@tool(id="img_to_pdf", name="JPG / Görsel → PDF", category="pdf", also=["image"], files="multi", accept=IMG_EXT,
      desc="Görselleri tek bir PDF'te birleştirin veya her birini ayrı PDF yapın.", requires=["pillow", "reportlab"],
      keywords="jpg2pdf png2pdf resimden pdf",
      params=[P("page", "Sayfa boyutu", "select", options=[("A4", "A4"), ("Letter", "Letter"), ("A5", "A5"),
                                                           ("fit", "Görsel boyutunda")]),
              P("orient", "Yön", "select", options=[("auto", "Otomatik"), ("portrait", "Dikey"), ("landscape", "Yatay")],
                show_if={"page": ["A4", "Letter", "A5"]}),
              P("margin", "Kenar boşluğu (mm)", "int", default=10, min=0, max=50, show_if={"page": ["A4", "Letter", "A5"]}),
              P("single", "Tek PDF'te birleştir", "checkbox", default=True),
              P("name", "Dosya adı", default="gorseller.pdf", show_if={"single": [True]})])
def img_to_pdf(ctx):
    from PIL import Image, ImageOps
    from reportlab.lib.pagesizes import A4, A5, LETTER, landscape, portrait
    from reportlab.lib.utils import ImageReader
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas
    sizes = {"A4": A4, "Letter": LETTER, "A5": A5}
    c = None
    out = None
    for i, f in ctx.iter(ctx.files, "Ekleniyor"):
        try:
            im = Image.open(f)
            im = ImageOps.exif_transpose(im)
        except Exception as e:
            raise ToolError(f"{f.name} açılamadı: {e}")
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            bg = Image.new("RGB", im.size, "white")
            bg.paste(im, mask=im.split()[-1])
            im = bg
        elif im.mode != "RGB":
            im = im.convert("RGB")
        if ctx.p["single"]:
            if c is None:
                name = ctx.p["name"] or "gorseller.pdf"
                out = ctx.out(name if name.lower().endswith(".pdf") else name + ".pdf")
                c = canvas.Canvas(str(out))
        else:
            out = ctx.out(f"{f.stem}.pdf", src=f)
            c = canvas.Canvas(str(out))
        if ctx.p["page"] == "fit":
            dpi = (im.info.get("dpi") or (96, 96))[0] or 96
            pw, ph = im.width * 72 / dpi, im.height * 72 / dpi
            c.setPageSize((pw, ph))
            c.drawImage(ImageReader(im), 0, 0, pw, ph)
        else:
            ps = sizes[ctx.p["page"]]
            o = ctx.p["orient"]
            if o == "auto":
                ps = landscape(ps) if im.width > im.height else portrait(ps)
            elif o == "landscape":
                ps = landscape(ps)
            else:
                ps = portrait(ps)
            c.setPageSize(ps)
            m = ctx.p["margin"] * mm
            aw, ah = ps[0] - 2 * m, ps[1] - 2 * m
            s = min(aw / im.width, ah / im.height)
            w, h = im.width * s, im.height * s
            c.drawImage(ImageReader(im), (ps[0] - w) / 2, (ps[1] - h) / 2, w, h)
        c.showPage()
        if not ctx.p["single"]:
            c.save()
            c = None
    if c is not None:
        c.save()


# ------------------------------------------------------------------ encrypt / remove password
@tool(id="pdf_encrypt", name="PDF Şifrele", category="pdf", files="single", accept=PDF,
      desc="PDF'e açılış şifresi koyun ve yazdırma/kopyalama izinlerini sınırlayın (AES-256).",
      requires=["pikepdf"], keywords="encrypt sifre parola koru protect",
      params=[P("password", "Açılış şifresi", "password", required=True),
              P("owner", "Sahip şifresi (izinler için, boşsa otomatik)", "password"),
              P("print", "Yazdırmaya izin ver", "checkbox", default=True),
              P("copy", "Metin kopyalamaya izin ver", "checkbox", default=True),
              P("modify", "Düzenlemeye izin ver", "checkbox", default=False)])
def pdf_encrypt(ctx):
    import secrets

    import pikepdf
    for i, f in ctx.iter(ctx.files, "Şifreleniyor"):
        try:
            pdf = pikepdf.open(f)
        except pikepdf.PasswordError:
            raise ToolError(f"{f.name} zaten şifreli.")
        perms = pikepdf.Permissions(print_lowres=ctx.p["print"], print_highres=ctx.p["print"],
                                    extract=ctx.p["copy"], accessibility=True,
                                    modify_annotation=ctx.p["modify"], modify_assembly=ctx.p["modify"],
                                    modify_form=ctx.p["modify"], modify_other=ctx.p["modify"])
        enc = pikepdf.Encryption(user=ctx.p["password"], owner=ctx.p["owner"] or secrets.token_urlsafe(16),
                                 R=6, allow=perms)
        pdf.save(ctx.out(f"{f.stem}_sifreli.pdf", src=f), encryption=enc)
        pdf.close()


@tool(id="pdf_decrypt", name="PDF Şifre Kaldır", category="pdf", files="single", accept=PDF,
      desc="Şifresini bildiğiniz PDF'in şifresini ve kısıtlamalarını kaldırın.", requires=["pikepdf"],
      keywords="decrypt unlock sifre kaldir kilit ac",
      params=[P("password", "PDF şifresi (yalnızca izin kısıtlaması varsa boş bırakın)", "password")])
def pdf_decrypt(ctx):
    import pikepdf
    for i, f in ctx.iter(ctx.files, "Açılıyor"):
        try:
            pdf = pikepdf.open(f, password=ctx.p["password"])
        except pikepdf.PasswordError:
            raise ToolError(f"{f.name}: şifre yanlış.")
        pdf.save(ctx.out(f"{f.stem}_sifresiz.pdf", src=f))
        pdf.close()


# ------------------------------------------------------------------ page editing
@tool(id="pdf_organize", name="PDF Sayfa Düzenle", category="pdf", files="single", accept=PDF, ui="pdf_pages",
      desc="Sayfaları görerek sürükleyip sıralayın, döndürün, silin veya boş sayfa ekleyin.",
      requires=["pypdf", "pdfium"], keywords="organize sirala sil dondur sayfa duzen reorder delete",
      params=[P("order", "Sayfa sırası (görsel düzenleyici kullanılmazsa)", placeholder="3,1,2,5-",
                help="Görsel düzenleyicide yaptığınız değişiklikler otomatik uygulanır.")])
def pdf_organize(ctx):
    from pypdf import PdfWriter
    f = ctx.files[0]
    r = open_pdf_reader(f)
    total = len(r.pages)
    spec = ctx.p.get("_spec")
    if isinstance(spec, str) and spec:
        spec = json.loads(spec)
    if not spec:
        spec = [{"p": i + 1, "r": 0} for i in parse_pages(ctx.p["order"], total)]
    w = PdfWriter()
    for k, item in enumerate(spec):
        ctx.progress(k * 100 / len(spec))
        if item.get("blank"):
            ref = r.pages[min(k, total - 1)]
            w.add_blank_page(width=float(ref.mediabox.width), height=float(ref.mediabox.height))
            continue
        pi = int(item["p"]) - 1
        if not 0 <= pi < total:
            continue
        page = w.add_page(r.pages[pi])
        rot = int(item.get("r", 0)) % 360
        if rot:
            page.rotate(rot)
    if not len(w.pages):
        raise ToolError("En az bir sayfa kalmalı.")
    with open(ctx.out(f"{f.stem}_duzenlenmis.pdf", src=f), "wb") as fh:
        w.write(fh)


@tool(id="pdf_rotate", name="PDF Döndür", category="pdf", files="single", accept=PDF,
      desc="Tüm sayfaları veya seçili sayfaları 90°/180°/270° döndürün.", requires=["pypdf"],
      keywords="rotate dondur cevir",
      params=[P("angle", "Açı", "select", options=[("90", "90° sağa"), ("180", "180°"), ("270", "90° sola")]),
              P("pages", "Sayfalar (boş = tümü)", placeholder="1,3-5")])
def pdf_rotate(ctx):
    from pypdf import PdfWriter
    for i, f in ctx.iter(ctx.files, "Döndürülüyor"):
        r = open_pdf_reader(f)
        sel = set(parse_pages(ctx.p["pages"], len(r.pages)))
        w = PdfWriter()
        for k, pg in enumerate(r.pages):
            np_ = w.add_page(pg)
            if k in sel:
                np_.rotate(int(ctx.p["angle"]))
        with open(ctx.out(f"{f.stem}_dondurulmus.pdf", src=f), "wb") as fh:
            w.write(fh)


def _overlay(page_w, page_h, draw):
    from pypdf import PdfReader
    from reportlab.pdfgen import canvas
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(page_w, page_h))
    draw(c, page_w, page_h)
    c.save()
    buf.seek(0)
    return PdfReader(buf).pages[0]


def _hex(c):
    from reportlab.lib import colors
    try:
        return colors.HexColor(c)
    except Exception:
        return colors.black


@tool(id="pdf_pagenum", name="Sayfa Numarası Ekle", category="pdf", files="single", accept=PDF,
      desc="PDF sayfalarına istediğiniz konum ve biçimde sayfa numarası ekleyin.", requires=["pypdf", "reportlab"],
      keywords="page number numara",
      params=[P("pos", "Konum", "select", default="bc", options=[("bc", "Alt orta"), ("br", "Alt sağ"), ("bl", "Alt sol"),
                                                                  ("tc", "Üst orta"), ("tr", "Üst sağ"), ("tl", "Üst sol")]),
              P("fmt", "Biçim", "select", options=[("{n}", "1"), ("{n} / {t}", "1 / 10"), ("Sayfa {n}", "Sayfa 1"),
                                                   ("Sayfa {n} / {t}", "Sayfa 1 / 10"), ("- {n} -", "- 1 -")]),
              P("start", "Başlangıç numarası", "int", default=1),
              P("skip_first", "İlk sayfayı numaralandırma", "checkbox"),
              P("size", "Yazı boyutu", "int", default=10, min=6, max=36),
              P("color", "Renk", "color", default="#333333"),
              P("margin", "Kenara uzaklık (mm)", "int", default=10, min=3, max=40)])
def pdf_pagenum(ctx):
    from pypdf import PdfWriter
    from reportlab.lib.units import mm
    font = rl_font()
    for f in ctx.files:
        r = open_pdf_reader(f)
        w = PdfWriter(clone_from=r)
        total = len(w.pages)
        n = ctx.p["start"]
        for k, page in enumerate(w.pages):
            ctx.progress(k * 100 / total)
            if k == 0 and ctx.p["skip_first"]:
                continue
            try:
                page.transfer_rotation_to_content()
            except Exception:
                pass
            pw, ph = float(page.mediabox.width), float(page.mediabox.height)
            ox, oy = float(page.mediabox.left), float(page.mediabox.bottom)
            text = ctx.p["fmt"].replace("{n}", str(n)).replace("{t}", str(total - (1 if ctx.p["skip_first"] else 0) + ctx.p["start"] - 1))
            pos, m, size = ctx.p["pos"], ctx.p["margin"] * mm, ctx.p["size"]

            def draw(c, W, H, text=text, pos=pos, m=m, size=size):
                c.setFont(font, size)
                c.setFillColor(_hex(ctx.p["color"]))
                y = (m if pos[0] == "b" else H - m - size) + oy
                if pos[1] == "c":
                    c.drawCentredString(ox + W / 2, y, text)
                elif pos[1] == "r":
                    c.drawRightString(ox + W - m, y, text)
                else:
                    c.drawString(ox + m, y, text)
            page.merge_page(_overlay(pw + ox, ph + oy, draw))
            n += 1
        with open(ctx.out(f"{f.stem}_numarali.pdf", src=f), "wb") as fh:
            w.write(fh)


@tool(id="pdf_watermark", name="PDF Filigran", category="pdf", files="single", accept=PDF,
      desc="Sayfalara yarı saydam yazı filigranı ekleyin (ör. GİZLİ, TASLAK, firma adı).",
      requires=["pypdf", "reportlab"], keywords="watermark filigran damga",
      params=[P("text", "Filigran yazısı", default="GİZLİ", required=True),
              P("size", "Yazı boyutu", "int", default=60, min=8, max=200),
              P("opacity", "Opaklık (%)", "range", default=18, min=3, max=100),
              P("angle", "Açı", "int", default=45, min=-90, max=90),
              P("color", "Renk", "color", default="#e11d48"),
              P("mode", "Yerleşim", "select", options=[("center", "Ortada tek"), ("tile", "Döşeme (tekrarlı)")]),
              P("pages", "Sayfalar (boş = tümü)")])
def pdf_watermark(ctx):
    from pypdf import PdfWriter
    font = rl_font(True)
    for f in ctx.files:
        r = open_pdf_reader(f)
        w = PdfWriter(clone_from=r)
        sel = set(parse_pages(ctx.p["pages"], len(w.pages)))
        for k, page in enumerate(w.pages):
            ctx.progress(k * 100 / len(w.pages))
            if k not in sel:
                continue
            try:
                page.transfer_rotation_to_content()
            except Exception:
                pass
            pw, ph = float(page.mediabox.width), float(page.mediabox.height)
            ox, oy = float(page.mediabox.left), float(page.mediabox.bottom)

            def draw(c, W, H):
                c.setFillColor(_hex(ctx.p["color"]))
                c.setFillAlpha(ctx.p["opacity"] / 100)
                c.setFont(font, ctx.p["size"])
                txt = ctx.p["text"]
                if ctx.p["mode"] == "center":
                    c.saveState()
                    c.translate(ox + pw / 2, oy + ph / 2)
                    c.rotate(ctx.p["angle"])
                    c.drawCentredString(0, -ctx.p["size"] / 3, txt)
                    c.restoreState()
                else:
                    tw = c.stringWidth(txt, font, ctx.p["size"]) + ctx.p["size"] * 3
                    step_y = ctx.p["size"] * 3
                    c.saveState()
                    c.translate(ox + pw / 2, oy + ph / 2)
                    c.rotate(ctx.p["angle"])
                    rng = int(max(pw, ph) * 1.5)
                    y = -rng
                    row = 0
                    while y < rng:
                        x = -rng + (row % 2) * tw / 2
                        while x < rng:
                            c.drawString(x, y, txt)
                            x += tw
                        y += step_y
                        row += 1
                    c.restoreState()
            page.merge_page(_overlay(pw + ox, ph + oy, draw))
        with open(ctx.out(f"{f.stem}_filigranli.pdf", src=f), "wb") as fh:
            w.write(fh)


# ------------------------------------------------------------------ extract text & images
@tool(id="pdf_to_text", name="PDF → Metin", category="pdf", files="single", accept=PDF,
      desc="PDF içindeki metni .txt dosyasına çıkarın.", requires=["pdfium"], output="mixed",
      keywords="text txt metin cikar extract",
      params=[P("pages", "Sayfalar (boş = tümü)")])
def pdf_to_text(ctx):
    import pypdfium2 as pdfium
    for f in ctx.files:
        n = len(pdfium.PdfDocument(str(f)))
        txt = pdf_text(f, parse_pages(ctx.p["pages"], n))
        txt = txt.replace("\f", "\n\n------\n\n")
        ctx.out(f"{f.stem}.txt", src=f).write_text(txt, encoding="utf-8-sig")
        if not txt.strip():
            ctx.log(f"{f.name}: metin bulunamadı. Taranmış bir belgeyse OCR aracını kullanın.")
        elif len(ctx.files) == 1:
            ctx.text += txt[:20000]


@tool(id="pdf_images", name="PDF'ten Görselleri Çıkar", category="pdf", also=["image"], files="single", accept=PDF,
      desc="PDF içine gömülü tüm fotoğraf ve görselleri orijinal kalitesinde çıkarın.", requires=["pikepdf", "pillow"],
      keywords="extract images resim cikar",
      params=[P("min", "En küçük boyut (piksel)", "int", default=64, min=1)])
def pdf_images(ctx):
    import pikepdf
    for f in ctx.files:
        pdf = pikepdf.open(f)
        seen, n = set(), 0
        for pi, page in enumerate(pdf.pages):
            ctx.progress(pi * 100 / len(pdf.pages), f"Sayfa {pi + 1}")
            for name, raw in page.images.items():
                if raw.objgen in seen:
                    continue
                seen.add(raw.objgen)
                try:
                    im = pikepdf.PdfImage(raw)
                    if im.width < ctx.p["min"] or im.height < ctx.p["min"]:
                        continue
                    n += 1
                    target = ctx.tmp / f"{f.stem}_s{pi + 1}_{n}"
                    written = im.extract_to(fileprefix=str(target))
                    src = Path(written)
                    shutil.move(str(src), ctx.out(src.name))
                except Exception:
                    try:
                        pil = pikepdf.PdfImage(raw).as_pil_image()
                        pil.convert("RGB").save(ctx.out(f"{f.stem}_s{pi + 1}_{n}.png"))
                    except Exception:
                        continue
        ctx.log(f"{f.name}: {n} görsel çıkarıldı.")


# ------------------------------------------------------------------ PDF translation
@tool(id="pdf_translate", name="PDF Çevir", category="pdf", files="single", accept=PDF + ",.docx,.txt",
      desc="PDF/Word belgesinin metnini başka bir dile çevirip Word belgesi olarak alın.",
      requires=["pdfium", "docx"], optional=["argos", "deep_translator"], internet="optional",
      keywords="translate ceviri tercume",
      note="Çevrimiçi motor (Google) internet gerektirir. Çevrimdışı motor için 'Argos Translate' modülünü kurun. "
           "Çıktı, sayfa düzeni korunmadan metin olarak oluşturulur.",
      params=[P("src", "Kaynak dil", "select", default="auto", options=[("auto", "Otomatik algıla")]
                + [(k, v) for k, v in [("tr", "Türkçe"), ("en", "İngilizce"), ("de", "Almanca"), ("fr", "Fransızca"),
                                       ("es", "İspanyolca"), ("it", "İtalyanca"), ("ru", "Rusça"), ("ar", "Arapça"),
                                       ("fa", "Farsça"), ("az", "Azerbaycanca"), ("zh", "Çince"), ("ja", "Japonca"),
                                       ("pt", "Portekizce"), ("nl", "Felemenkçe"), ("pl", "Lehçe"), ("uk", "Ukraynaca"),
                                       ("bg", "Bulgarca"), ("ro", "Romence"), ("el", "Yunanca"), ("ka", "Gürcüce")]]),
              P("dst", "Hedef dil", "select", default="en", options=[
                  ("tr", "Türkçe"), ("en", "İngilizce"), ("de", "Almanca"), ("fr", "Fransızca"), ("es", "İspanyolca"),
                  ("it", "İtalyanca"), ("ru", "Rusça"), ("ar", "Arapça"), ("fa", "Farsça"), ("az", "Azerbaycanca"),
                  ("zh", "Çince"), ("ja", "Japonca"), ("pt", "Portekizce"), ("nl", "Felemenkçe"), ("pl", "Lehçe"),
                  ("uk", "Ukraynaca"), ("bg", "Bulgarca"), ("ro", "Romence"), ("el", "Yunanca"), ("ka", "Gürcüce")]),
              P("engine", "Çeviri motoru", "select", options=[("auto", "Otomatik"), ("online", "Çevrimiçi (Google)"),
                                                             ("offline", "Çevrimdışı (Argos)")])])
def pdf_translate(ctx):
    import docx
    from ._translate import translate
    from ._common import any_text
    for f in ctx.files:
        if f.suffix.lower() == ".pdf":
            pages = pdf_text(f).split("\f")
        else:
            pages = [any_text(f)]
        d = docx.Document()
        d.add_heading(f"{f.stem} – çeviri", level=1)
        engine_used = ""
        for k, ptxt in enumerate(pages):
            ctx.check()
            ctx.progress(k * 100 / len(pages), f"Sayfa {k + 1}/{len(pages)} çevriliyor")
            if not ptxt.strip():
                continue
            res, engine_used = translate(ptxt, ctx.p["src"], ctx.p["dst"], ctx.p["engine"], ctx)
            if k:
                d.add_page_break()
            for para in res.split("\n"):
                d.add_paragraph(para)
        d.save(ctx.out(f"{f.stem}_{ctx.p['dst']}.docx", src=f))
        ctx.log(f"{f.name} çevrildi ({engine_used}).")
