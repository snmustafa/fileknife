"""Universal converter: finds every format a file can go to by extension and runs the right engine.

The conversion graph is built from the FAMILIES table below. To add a format, add it to its family and
define its engine in convert().
"""
from __future__ import annotations

import html as H
import json
import re
import shutil
import uuid
import zipfile
from pathlib import Path

from ..core import utils
from ..core.jobs import Ctx
from ..core.registry import P, TOOLS, dep_ok, tool
from ..core.utils import ToolError, media_info, run_ffmpeg

# ------------------------------------------------------------------ format graph
IMG_IN = ["jpg", "jpeg", "jfif", "png", "webp", "avif", "bmp", "tif", "tiff", "gif", "ico", "heic", "heif", "svg", "tga",
          "ppm", "psd", "apng"]
IMG_OUT = ["jpg", "png", "webp", "avif", "bmp", "tiff", "gif", "ico", "pdf", "svg"]
VID_IN = ["mp4", "mkv", "mov", "avi", "webm", "wmv", "flv", "m4v", "mpg", "mpeg", "3gp", "ts", "mts", "m2ts", "vob", "ogv"]
VID_OUT = ["mp4", "mkv", "mov", "webm", "avi", "wmv", "flv", "m4v", "mpg", "3gp", "ts", "gif", "webp-anim", "mp3", "wav",
           "m4a", "aac", "ogg", "opus", "flac"]
AUD_IN = ["mp3", "wav", "ogg", "oga", "flac", "m4a", "aac", "opus", "wma", "amr", "aiff", "aif", "ac3", "mka", "m4r"]
AUD_OUT = ["mp3", "wav", "m4a", "aac", "ogg", "opus", "flac", "wma", "aiff", "m4r", "mp4"]
TABLE_IN = ["xlsx", "xlsm", "xls", "ods", "csv", "tsv"]
DATA_IN = ["json", "xml", "yaml", "yml", "toml"]
TABLE_OUT = ["xlsx", "csv", "tsv", "json", "xml", "yaml", "html", "md", "sql", "pdf", "ods", "txt"]
DATA_OUT = ["json", "xml", "yaml", "toml", "xlsx", "csv", "html", "md"]
DOC_IN = ["docx", "doc", "odt", "rtf", "txt", "md", "html", "htm", "epub", "pdf", "pptx", "ppt", "odp", "mobi", "azw3", "fb2"]
FONT_IN = ["ttf", "otf", "woff", "woff2"]
SUB_IN = ["srt", "vtt", "ass", "ssa"]
ARCH_IN = ["zip", "7z", "rar", "tar", "tgz", "gz", "bz2", "xz", "tbz2", "txz"]
ARCH_OUT = ["zip", "7z", "tar.gz"]

DOC_TARGETS = {
    "pdf": ["docx", "txt", "html", "md", "epub", "jpg", "png", "xlsx", "pptx"],
    "docx": ["pdf", "txt", "html", "md", "epub", "odt", "rtf", "doc"],
    "doc": ["docx", "pdf", "txt", "html", "odt", "rtf"],
    "odt": ["docx", "pdf", "txt", "html", "rtf", "doc"],
    "rtf": ["docx", "pdf", "txt", "html", "odt"],
    "txt": ["docx", "pdf", "html", "md", "epub"],
    "md": ["html", "docx", "pdf", "txt", "epub"],
    "html": ["pdf", "docx", "md", "txt", "epub"],
    "htm": ["pdf", "docx", "md", "txt", "epub"],
    "epub": ["pdf", "docx", "html", "txt", "md", "mobi", "azw3", "fb2"],
    "pptx": ["pdf", "txt", "jpg", "png"],
    "ppt": ["pdf", "pptx"],
    "odp": ["pdf", "pptx"],
    "mobi": ["epub", "pdf", "azw3", "txt", "docx"],
    "azw3": ["epub", "pdf", "mobi", "txt", "docx"],
    "fb2": ["epub", "pdf", "mobi", "txt", "docx"],
}
LO_ONLY = {("docx", "odt"), ("docx", "rtf"), ("docx", "doc"), ("odt", "rtf"), ("odt", "doc"), ("rtf", "odt"), ("doc", "odt"),
           ("doc", "rtf"), ("ppt", "pptx"), ("odp", "pptx")}
CALIBRE = {"mobi", "azw3", "fb2"}

FAMILY_NAMES = {"image": "Görsel", "video": "Video", "audio": "Ses", "document": "Belge", "ebook": "E-kitap",
                "table": "Tablo", "data": "Veri", "font": "Font", "subtitle": "Altyazı", "archive": "Arşiv",
                "presentation": "Sunum"}


def norm_ext(name: str) -> str:
    n = name.lower()
    for e in ("tar.gz", "tar.bz2", "tar.xz"):
        if n.endswith("." + e):
            return {"tar.gz": "tgz", "tar.bz2": "tbz2", "tar.xz": "txz"}[e]
    return n.rsplit(".", 1)[-1] if "." in n else ""


def calibre_exe():
    return utils._cached("calibre", lambda: shutil.which("ebook-convert") or utils._first_existing(
        utils._pf_paths("Calibre2", "ebook-convert.exe")))


def family(ext: str) -> str:
    if ext in ("pptx", "ppt", "odp"):
        return "presentation"
    if ext in ("epub", "mobi", "azw3", "fb2"):
        return "ebook"
    if ext in DOC_IN:
        return "document"
    if ext in IMG_IN:
        return "image"
    if ext in VID_IN:
        return "video"
    if ext in AUD_IN:
        return "audio"
    if ext in TABLE_IN:
        return "table"
    if ext in DATA_IN:
        return "data"
    if ext in FONT_IN:
        return "font"
    if ext in SUB_IN:
        return "subtitle"
    if ext in ARCH_IN:
        return "archive"
    return ""


def needs(src: str, dst: str) -> list[str]:
    """Components a conversion needs (registry.DEPS keys or 'calibre')."""
    fam = family(src)
    n = []
    if fam in ("video", "audio") or dst in ("mp4", "mp3") and fam != "document":
        n.append("ffmpeg")
    if src in CALIBRE or dst in CALIBRE:
        n.append("calibre")
    if (src, dst) in LO_ONLY or src in ("doc", "odt", "rtf", "ppt", "odp") or (src == "pptx" and dst in ("pdf", "jpg", "png")):
        n.append("office")
    if dst == "avif" or src == "avif":
        n.append("avif")
    if src in ("heic", "heif"):
        n.append("heif")
    if src == "svg" and not utils.chromium_exe():
        n.append("svglib")
    if dst == "woff2" or src == "woff2":
        n.append("brotli")
    if src == "pdf" and dst in ("jpg", "png", "pptx"):
        n.append("pdfium")
    if dst == "pptx":
        n.append("pptx")
    if src == "7z" or dst == "7z":
        n.append("py7zr")
    if src == "rar":
        n.append("sevenzip")
    return n


def need_ok(k: str) -> bool:
    return dep_ok(k)


def targets_for(ext: str) -> list[str]:
    fam = family(ext)
    if fam == "image":
        t = list(IMG_OUT)
        if ext in ("gif", "webp", "apng"):
            t += ["mp4", "webm", "apng", "webp-anim"]
    elif fam == "video":
        t = list(VID_OUT)
    elif fam == "audio":
        t = list(AUD_OUT)
    elif fam in ("document", "ebook", "presentation"):
        t = list(DOC_TARGETS.get(ext, []))
    elif fam == "table":
        t = list(TABLE_OUT)
    elif fam == "data":
        t = list(DATA_OUT)
        if ext != "json":
            t.append("tsv")
    elif fam == "font":
        t = ["ttf" if ext != "otf" else "otf", "woff", "woff2"]
    elif fam == "subtitle":
        t = ["srt", "vtt", "txt"]
    elif fam == "archive":
        t = list(ARCH_OUT)
    else:
        t = []
    same = {"jpeg": "jpg", "jfif": "jpg", "tif": "tiff", "htm": "html", "yml": "yaml", "aif": "aiff", "mpeg": "mpg", "oga": "ogg"}
    me = same.get(ext, ext)
    out = []
    for x in t:
        if x == me and fam not in ("image", "video", "audio", "font"):
            continue
        if x not in out:
            out.append(x)
    return out


def graph() -> dict:
    fams = {}
    allin = sorted(set(IMG_IN + VID_IN + AUD_IN + TABLE_IN + DATA_IN + DOC_IN + FONT_IN + SUB_IN + ARCH_IN))
    res = {}
    for e in allin:
        tg = []
        for t in targets_for(e):
            nd = needs(e, t)
            tg.append({"fmt": t, "needs": nd, "ok": all(need_ok(k) for k in nd)})
        res[e] = {"family": family(e), "family_name": FAMILY_NAMES.get(family(e), ""), "targets": tg}
        fams.setdefault(family(e), []).append(e)
    return {"formats": res, "families": fams, "family_names": FAMILY_NAMES}


# ------------------------------------------------------------------ helpers
def sub_run(ctx, tool_id: str, files, overrides: dict, p0=0.0, p1=100.0):
    """Runs another tool so that it writes to the same output folder."""
    t = TOOLS[tool_id]
    miss = t.missing()
    if miss:
        from ..core.registry import DEPS
        raise ToolError("Eksik bileşen: " + ", ".join(DEPS[m]["label"] for m in miss))
    prm = t.coerce(overrides)
    span = ctx._p1 - ctx._p0
    sc = Ctx(ctx.job, list(files), prm, ctx.out_dir, ctx._p0 + span * p0 / 100, ctx._p0 + span * p1 / 100)
    sc.tmp = ctx.tmp
    t.fn(sc)
    ctx.sources.update(sc.sources)
    if sc.text and "→" not in sc.text[:3]:
        ctx.text += sc.text
    return sc


def _out(ctx, src: Path, ext: str) -> Path:
    return ctx.out(f"{src.stem}.{ext}", src=src)


def _lo_convert(src: Path, fmt: str, ctx) -> Path:
    so = utils.soffice_exe()
    if not so:
        raise ToolError(f"{src.suffix} ↔ {fmt} dönüşümü için LibreOffice gerekir (ücretsiz: https://tr.libreoffice.org/indir/).")
    outdir = ctx.tmp / ("lo_" + uuid.uuid4().hex[:6])
    outdir.mkdir()
    profile = (ctx.tmp / "lo_profile").resolve().as_uri()
    filt = {"doc": "doc:MS Word 97", "pptx": "pptx:Impress MS PowerPoint 2007 XML"}.get(fmt, fmt)
    code, o, e = utils.run_cmd([so, f"-env:UserInstallation={profile}", "--headless", "--norestore", "--convert-to", filt,
                                "--outdir", outdir, src], timeout=900)
    res = outdir / f"{src.stem}.{fmt}"
    if not res.exists():
        raise ToolError(f"LibreOffice dönüştüremedi: {(e or o).strip()[-300:]}")
    return res


# ------------------------------------------------------------------ document helpers
def to_html(src: Path, ctx) -> tuple[str, Path | None]:
    """Converts a document to HTML. (html, folder with its images)"""
    e = norm_ext(src.name)
    from ._common import pdf_text, read_text_file
    if e in ("html", "htm"):
        return read_text_file(src), src.parent
    if e == "md":
        import markdown
        return markdown.markdown(read_text_file(src), extensions=["tables", "fenced_code", "toc", "sane_lists"]), None
    if e == "txt":
        txt = read_text_file(src)
        return "".join(f"<p>{H.escape(p).replace(chr(10), '<br>')}</p>" for p in re.split(r"\n\s*\n", txt)), None
    if e == "docx":
        img_dir = ctx.tmp / ("img_" + uuid.uuid4().hex[:6])
        img_dir.mkdir()
        try:
            import mammoth
            counter = [0]

            def save_img(image):
                counter[0] += 1
                ext = (image.content_type or "image/png").split("/")[-1].replace("jpeg", "jpg")
                name = f"resim{counter[0]}.{ext}"
                with image.open() as s, open(img_dir / name, "wb") as d:
                    shutil.copyfileobj(s, d)
                return {"src": name}
            with open(src, "rb") as fh:
                res = mammoth.convert_to_html(fh, convert_image=mammoth.images.img_element(save_img))
            return res.value, img_dir
        except ImportError:
            from ._common import docx_text
            return "".join(f"<p>{H.escape(l)}</p>" for l in docx_text(src).splitlines()), None
    if e == "pdf":
        pages = pdf_text(src).split("\f")
        out = []
        for i, pg in enumerate(pages, 1):
            out.append(f"<h2>Sayfa {i}</h2>" if len(pages) > 1 else "")
            out += [f"<p>{H.escape(p.strip()).replace(chr(10), ' ')}</p>" for p in re.split(r"\n\s*\n", pg) if p.strip()]
        return "\n".join(out), None
    if e == "epub":
        return epub_to_html(src, ctx)
    if e in ("doc", "odt", "rtf"):
        return to_html(_lo_convert(src, "docx", ctx), ctx)
    if e in CALIBRE:
        return to_html(_calibre(src, "epub", ctx), ctx)
    raise ToolError(f"{e} HTML'e çevrilemiyor.")


def epub_to_html(src: Path, ctx):
    from bs4 import BeautifulSoup
    d = ctx.tmp / ("epub_" + uuid.uuid4().hex[:6])
    with zipfile.ZipFile(src) as z:
        z.extractall(d)
    cont = BeautifulSoup((d / "META-INF/container.xml").read_text(encoding="utf-8"), "xml")
    opf_path = d / cont.find("rootfile")["full-path"]
    opf = BeautifulSoup(opf_path.read_text(encoding="utf-8"), "xml")
    items = {i["id"]: i["href"] for i in opf.find_all("item")}
    parts = []
    for ref in opf.find("spine").find_all("itemref"):
        href = items.get(ref["idref"])
        if not href:
            continue
        f = (opf_path.parent / href).resolve()
        if not f.exists():
            continue
        soup = BeautifulSoup(f.read_text(encoding="utf-8", errors="replace"), "lxml")
        body = soup.body or soup
        for img in body.find_all(["img", "image"]):
            s = img.get("src") or img.get("xlink:href") or img.get("href")
            if s:
                img.name = "img"
                img["src"] = str((f.parent / s).resolve())
        parts.append(body.decode_contents())
    return "\n".join(parts), None


def _calibre(src: Path, fmt: str, ctx) -> Path:
    exe = calibre_exe()
    if not exe:
        raise ToolError("MOBI / AZW3 / FB2 e-kitap formatları için ücretsiz Calibre programı gerekir (https://calibre-ebook.com).")
    out = ctx.tmp / f"{src.stem}.{fmt}"
    code, o, e = utils.run_cmd([exe, src, out], timeout=1800)
    if not out.exists():
        raise ToolError(f"Calibre dönüştüremedi: {(e or o).strip()[-300:]}")
    return out


def html_to_docx(html: str, out: Path, base: Path | None = None, title: str = ""):
    import docx
    from bs4 import BeautifulSoup, NavigableString
    from docx.shared import Inches
    d = docx.Document()
    soup = BeautifulSoup(html, "lxml")

    def runs(par, node, bold=False, ital=False, under=False):
        for ch in node.children:
            if isinstance(ch, NavigableString):
                t = str(ch)
                if t.strip() or t == " ":
                    r = par.add_run(re.sub(r"\s+", " ", t))
                    r.bold, r.italic, r.underline = bold or None, ital or None, under or None
            elif ch.name == "br":
                par.add_run().add_break()
            elif ch.name == "img":
                _img(par, ch)
            else:
                runs(par, ch, bold or ch.name in ("b", "strong", "th"), ital or ch.name in ("i", "em"), under or ch.name == "u")

    def _img(par, tag):
        s = tag.get("src", "")
        p = Path(s) if Path(s).is_absolute() else ((base / s) if base else None)
        if p and p.exists():
            try:
                par.add_run().add_picture(str(p), width=Inches(5.5))
            except Exception:
                pass

    def block(node):
        for el in node.children:
            if isinstance(el, NavigableString):
                if el.strip():
                    d.add_paragraph(el.strip())
                continue
            n = el.name
            if n in ("h1", "h2", "h3", "h4", "h5", "h6"):
                d.add_heading(el.get_text(" ", strip=True), level=min(int(n[1]), 4))
            elif n in ("p", "blockquote", "figcaption"):
                par = d.add_paragraph(style="Quote" if n == "blockquote" else None)
                runs(par, el)
            elif n in ("ul", "ol"):
                for li in el.find_all("li", recursive=False):
                    par = d.add_paragraph(style="List Bullet" if n == "ul" else "List Number")
                    runs(par, li)
            elif n == "pre":
                par = d.add_paragraph()
                r = par.add_run(el.get_text())
                r.font.name = "Consolas"
            elif n == "table":
                rows = el.find_all("tr")
                if not rows:
                    continue
                ncol = max(len(r.find_all(["td", "th"])) for r in rows)
                t = d.add_table(rows=len(rows), cols=ncol)
                t.style = "Table Grid"
                for i, r in enumerate(rows):
                    for j, c in enumerate(r.find_all(["td", "th"])):
                        cell = t.cell(i, j)
                        cell.text = ""
                        runs(cell.paragraphs[0], c, bold=c.name == "th")
            elif n == "img":
                _img(d.add_paragraph(), el)
            elif n == "hr":
                d.add_paragraph("―" * 30)
            elif n in ("div", "section", "article", "body", "main", "header", "footer", "figure", "html", "span", "a",
                       "b", "strong", "i", "em", "center", "font"):
                if n in ("span", "a", "b", "strong", "i", "em", "font") and el.parent and el.parent.name in ("body", "div"):
                    par = d.add_paragraph()
                    runs(par, el, n in ("b", "strong"), n in ("i", "em"))
                else:
                    block(el)
            elif n in ("script", "style", "head", "title", "meta", "link", "nav"):
                continue
            else:
                txt = el.get_text(" ", strip=True)
                if txt:
                    d.add_paragraph(txt)
    if title:
        d.core_properties.title = title
    block(soup.body or soup)
    d.save(str(out))


def html_to_pdf(html: str, out: Path, base: Path | None = None, title: str = ""):
    from bs4 import BeautifulSoup, NavigableString
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import (Image as RLImage, ListFlowable, ListItem, Paragraph, Preformatted, SimpleDocTemplate,
                                    Spacer, Table, TableStyle)
    fn, fb = utils.rl_font(), utils.rl_font(True)
    base_st = ParagraphStyle("b", fontName=fn, fontSize=10.5, leading=14.5, spaceAfter=5)
    hs = {i: ParagraphStyle(f"h{i}", parent=base_st, fontName=fb, fontSize=s, leading=s * 1.25, spaceBefore=8, spaceAfter=5)
          for i, s in ((1, 20), (2, 16), (3, 13.5), (4, 12), (5, 11), (6, 10.5))}
    pre = ParagraphStyle("pre", fontName="Courier", fontSize=8.5, leading=10.5, backColor=colors.HexColor("#f4f6fa"))
    avail = A4[0] - 40 * mm
    soup = BeautifulSoup(html, "lxml")

    def inline(node):
        out = []
        for ch in node.children:
            if isinstance(ch, NavigableString):
                out.append(H.escape(re.sub(r"\s+", " ", str(ch))))
            elif ch.name == "br":
                out.append("<br/>")
            elif ch.name in ("b", "strong"):
                out.append(f"<b>{inline(ch)}</b>")
            elif ch.name in ("i", "em"):
                out.append(f"<i>{inline(ch)}</i>")
            elif ch.name == "u":
                out.append(f"<u>{inline(ch)}</u>")
            elif ch.name == "a" and ch.get("href", "").startswith("http"):
                out.append(f'<link href="{H.escape(ch["href"])}" color="blue">{inline(ch)}</link>')
            elif ch.name == "img":
                continue
            else:
                out.append(inline(ch))
        return "".join(out)

    def img_flow(tag):
        s = tag.get("src", "")
        p = Path(s) if s and Path(s).is_absolute() else ((base / s) if base and s else None)
        if p and p.exists():
            try:
                from PIL import Image
                with Image.open(p) as im:
                    w, h = im.size
                sc = min(avail / w, 200 * mm / h, 1.0 if w < avail else 10)
                return RLImage(str(p), w * sc, h * sc)
            except Exception:
                return None
        return None

    story = []

    def para(text, st):
        try:
            story.append(Paragraph(text, st))
        except Exception:
            story.append(Paragraph(H.escape(BeautifulSoup(text, "lxml").get_text()), st))

    def walk(node):
        for el in node.children:
            if isinstance(el, NavigableString):
                if el.strip():
                    para(H.escape(el.strip()), base_st)
                continue
            n = el.name
            if n in hs or (n and re.fullmatch(r"h[1-6]", n)):
                para(inline(el), hs[int(n[1])])
            elif n in ("p", "blockquote", "figcaption", "dt", "dd"):
                for im in el.find_all("img"):
                    f = img_flow(im)
                    if f:
                        story.append(f)
                t = inline(el)
                if t.strip():
                    para(t, base_st)
            elif n in ("ul", "ol"):
                items = [ListItem(Paragraph(inline(li), base_st)) for li in el.find_all("li", recursive=False)]
                if items:
                    story.append(ListFlowable(items, bulletType="bullet" if n == "ul" else "1", leftIndent=12))
            elif n == "pre":
                story.append(Preformatted(el.get_text(), pre))
            elif n == "table":
                rows = el.find_all("tr")
                data = [[Paragraph(inline(c), base_st) for c in r.find_all(["td", "th"])] for r in rows]
                data = [r for r in data if r]
                if data:
                    nc = max(len(r) for r in data)
                    data = [r + [""] * (nc - len(r)) for r in data]
                    t = Table(data, colWidths=[avail / nc] * nc, repeatRows=1)
                    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.3, colors.grey), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
                    story.append(t)
                    story.append(Spacer(1, 6))
            elif n == "img":
                f = img_flow(el)
                if f:
                    story.append(f)
            elif n == "hr":
                story.append(Spacer(1, 10))
            elif n in ("script", "style", "head", "title", "meta", "link", "nav"):
                continue
            else:
                walk(el)
    walk(soup.body or soup)
    SimpleDocTemplate(str(out), pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm, bottomMargin=18 * mm,
                      title=title).build(story or [Paragraph(" ", base_st)])


def html_to_epub(html: str, out: Path, title: str, base: Path | None = None, lang="tr"):
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "lxml")
    body = soup.body or soup
    # split into sections (h1/h2)
    chapters, cur, cur_title = [], [], title
    for el in list(body.children):
        if getattr(el, "name", None) in ("h1", "h2") and cur:
            chapters.append((cur_title, "".join(str(x) for x in cur)))
            cur, cur_title = [], el.get_text(" ", strip=True)
        elif getattr(el, "name", None) in ("h1", "h2"):
            cur_title = el.get_text(" ", strip=True) or title
        cur.append(el)
    if cur:
        chapters.append((cur_title, "".join(str(x) for x in cur)))
    images = {}
    uid = f"urn:uuid:{uuid.uuid4()}"

    def fix_imgs(x):
        s2 = BeautifulSoup(x, "html.parser")
        for im in s2.find_all("img"):
            src = im.get("src", "")
            p = Path(src) if src and Path(src).is_absolute() else ((base / src) if base and src else None)
            if p and p.exists():
                name = f"img{len(images) + 1}{p.suffix.lower()}"
                images[name] = p
                im["src"] = f"images/{name}"
            else:
                im.decompose()
        return str(s2)
    with zipfile.ZipFile(out, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip")
        z.writestr("META-INF/container.xml", '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
                   '<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
        manifest, spine, nav = [], [], []
        for i, (t, content) in enumerate(chapters, 1):
            xhtml = ('<?xml version="1.0" encoding="utf-8"?><!DOCTYPE html><html xmlns="http://www.w3.org/1999/xhtml" '
                     f'xmlns:epub="http://www.idpf.org/2007/ops" lang="{lang}"><head><title>{H.escape(t)}</title>'
                     '<link rel="stylesheet" href="style.css"/></head><body>' +
                     BeautifulSoup(fix_imgs(content), "html.parser").decode(formatter="html5") + "</body></html>")
            xhtml = re.sub(r"<(br|hr|img)([^>]*?)(?<!/)>", r"<\1\2/>", xhtml)
            z.writestr(f"OEBPS/b{i}.xhtml", xhtml)
            manifest.append(f'<item id="b{i}" href="b{i}.xhtml" media-type="application/xhtml+xml"/>')
            spine.append(f'<itemref idref="b{i}"/>')
            nav.append(f'<li><a href="b{i}.xhtml">{H.escape(t or f"Bölüm {i}")}</a></li>')
        for name, p in images.items():
            mt = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "gif": "image/gif", "webp": "image/webp",
                  "svg": "image/svg+xml"}.get(p.suffix.lower().lstrip("."), "image/png")
            z.write(p, f"OEBPS/images/{name}")
            manifest.append(f'<item id="{name.replace(".", "_")}" href="images/{name}" media-type="{mt}"/>')
        z.writestr("OEBPS/style.css", "body{font-family:serif;line-height:1.5;margin:0 4%}img{max-width:100%}"
                   "table{border-collapse:collapse}td,th{border:1px solid #999;padding:3px}")
        z.writestr("OEBPS/nav.xhtml", '<?xml version="1.0" encoding="utf-8"?><!DOCTYPE html><html xmlns="http://www.w3.org/1999/xhtml" '
                   f'xmlns:epub="http://www.idpf.org/2007/ops"><head><title>İçindekiler</title></head><body>'
                   f'<nav epub:type="toc"><h1>İçindekiler</h1><ol>{"".join(nav)}</ol></nav></body></html>')
        import time
        z.writestr("OEBPS/content.opf", f'<?xml version="1.0" encoding="utf-8"?><package xmlns="http://www.idpf.org/2007/opf" '
                   f'version="3.0" unique-identifier="uid"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
                   f'<dc:identifier id="uid">{uid}</dc:identifier><dc:title>{H.escape(title)}</dc:title><dc:language>{lang}</dc:language>'
                   f'<meta property="dcterms:modified">{time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}</meta></metadata>'
                   f'<manifest><item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>'
                   f'<item id="css" href="style.css" media-type="text/css"/>{"".join(manifest)}</manifest>'
                   f'<spine>{"".join(spine)}</spine></package>')


def html_to_text(html: str) -> str:
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "lxml")
    for b in soup.find_all(["p", "h1", "h2", "h3", "h4", "li", "tr", "div", "br"]):
        b.append("\n")
    return re.sub(r"\n{3,}", "\n\n", soup.get_text()).strip()


def html_to_md(html: str) -> str:
    try:
        from markdownify import markdownify
        return markdownify(html, heading_style="ATX").strip()
    except ImportError:
        return html_to_text(html)


# ------------------------------------------------------------------ data helpers
def load_data(src: Path):
    e = norm_ext(src.name)
    from ._common import read_text_file
    txt = read_text_file(src)
    if e == "json":
        return json.loads(txt)
    if e in ("yaml", "yml"):
        import yaml
        return yaml.safe_load(txt)
    if e == "toml":
        try:
            import tomllib
        except ImportError:
            import tomli as tomllib
        return tomllib.loads(txt)
    if e == "xml":
        from lxml import etree
        root = etree.fromstring(txt.encode("utf-8"), parser=etree.XMLParser(recover=True, remove_blank_text=True))
        return {_tag(root): _xml_to_obj(root)}
    raise ToolError(f"{e} veri olarak okunamıyor.")


def _tag(el):
    t = el.tag
    return t.split("}", 1)[1] if isinstance(t, str) and "}" in t else str(t)


def _xml_to_obj(el):
    d = {}
    for k, v in el.attrib.items():
        d["@" + (k.split("}", 1)[1] if "}" in k else k)] = v
    children = [c for c in el if isinstance(c.tag, str)]
    for c in children:
        v = _xml_to_obj(c)
        t = _tag(c)
        if t in d:
            if not isinstance(d[t], list):
                d[t] = [d[t]]
            d[t].append(v)
        else:
            d[t] = v
    text = (el.text or "").strip()
    if not children and not el.attrib:
        return text
    if text:
        d["#text"] = text
    return d


def _obj_to_xml(obj, tag="root"):
    from xml.sax.saxutils import escape, quoteattr
    tag = re.sub(r"[^\w.-]", "_", str(tag)) or "item"
    if tag[0].isdigit():
        tag = "_" + tag
    if isinstance(obj, dict):
        attrs = "".join(f" {k[1:]}={quoteattr(str(v))}" for k, v in obj.items() if str(k).startswith("@"))
        inner = []
        for k, v in obj.items():
            if str(k).startswith("@"):
                continue
            if k == "#text":
                inner.append(escape(str(v)))
            elif isinstance(v, list):
                inner += [_obj_to_xml(x, k) for x in v]
            else:
                inner.append(_obj_to_xml(v, k))
        return f"<{tag}{attrs}>{''.join(inner)}</{tag}>"
    if isinstance(obj, list):
        return f"<{tag}>" + "".join(_obj_to_xml(x, "item") for x in obj) + f"</{tag}>"
    if obj is None:
        return f"<{tag}/>"
    return f"<{tag}>{escape(str(obj).lower() if isinstance(obj, bool) else str(obj))}</{tag}>"


def dump_data(obj, fmt: str) -> str:
    if fmt == "json":
        return json.dumps(obj, ensure_ascii=False, indent=2, default=str)
    if fmt == "yaml":
        import yaml
        return yaml.safe_dump(obj, allow_unicode=True, sort_keys=False, default_flow_style=False)
    if fmt == "toml":
        if not isinstance(obj, dict):
            obj = {"veri": obj}
        obj = json.loads(json.dumps(obj, default=str))
        obj = _toml_safe(obj)
        try:
            import tomli_w
            return tomli_w.dumps(obj)
        except ImportError:
            try:
                import toml
                return toml.dumps(obj)
            except ImportError:
                raise ToolError("TOML yazmak için 'tomli-w' paketi gerekli.")
    if fmt == "xml":
        from lxml import etree
        if isinstance(obj, dict) and len(obj) == 1:
            k, v = next(iter(obj.items()))
            s = _obj_to_xml(v, k)
        else:
            s = _obj_to_xml(obj, "root")
        return etree.tostring(etree.fromstring(s.encode("utf-8")), pretty_print=True, encoding="unicode",
                              xml_declaration=False)
    raise ToolError(f"Bilinmeyen veri formatı: {fmt}")


def _toml_safe(o):
    if isinstance(o, dict):
        return {str(k): _toml_safe(v) for k, v in o.items() if v is not None}
    if isinstance(o, list):
        return [_toml_safe(x) for x in o if x is not None]
    return o


def data_to_df(obj):
    import pandas as pd
    rec = obj
    if isinstance(rec, dict):
        # treat the largest list field as the record list
        stack = [rec]
        best = None
        while stack:
            cur = stack.pop()
            if isinstance(cur, dict):
                for v in cur.values():
                    if isinstance(v, list) and (best is None or len(v) > len(best)):
                        best = v
                    elif isinstance(v, dict):
                        stack.append(v)
        rec = best if best is not None else [obj]
    if not isinstance(rec, list):
        rec = [rec]
    rec = [r if isinstance(r, dict) else {"değer": r} for r in rec]
    return pd.json_normalize(rec)


def df_to_records(df):
    return json.loads(df.to_json(orient="records", force_ascii=False, date_format="iso"))


def write_any_table(df, out: Path, fmt: str, title: str = "", delim: str = ","):
    from ._common import write_table
    if fmt in ("xlsx", "csv", "tsv", "json", "html", "md", "sql"):
        write_table(df, out, fmt, delim)
    elif fmt == "txt":
        out.write_text(df.to_string(index=False), encoding="utf-8")
    elif fmt in ("xml", "yaml", "toml"):
        recs = df_to_records(df)
        out.write_text(dump_data({"rows": {"row": recs}} if fmt == "xml" else {"rows": recs} if fmt == "toml" else recs, fmt),
                       encoding="utf-8")
    elif fmt == "ods":
        try:
            df.to_excel(out, index=False, engine="odf")
        except ImportError:
            raise ToolError("ODS yazmak için 'odfpy' paketi gerekli.")
    elif fmt == "pdf":
        from .pdf_tools import _tables_pdf
        _tables_pdf({title or "Tablo": df}, out, "auto", title or out.stem)
    else:
        raise ToolError(f"Bilinmeyen tablo formatı: {fmt}")


# ------------------------------------------------------------------ image helpers
def _svg_size(src: Path):
    from lxml import etree
    try:
        root = etree.parse(str(src), etree.XMLParser(recover=True, huge_tree=True)).getroot()
    except Exception:
        return 800, 600
    def num(v):
        m = re.match(r"\s*([\d.]+)\s*(px|pt|mm|cm|in)?", v or "")
        if not m:
            return None
        f = {"pt": 1.333, "mm": 3.7795, "cm": 37.795, "in": 96}.get(m.group(2) or "", 1)
        return float(m.group(1)) * f
    w, h = num(root.get("width")), num(root.get("height"))
    vb = (root.get("viewBox") or "").replace(",", " ").split()
    if (not w or not h) and len(vb) == 4:
        vw, vh = float(vb[2]), float(vb[3])
        if w and not h:
            h = w * vh / vw
        elif h and not w:
            w = h * vw / vh
        else:
            w, h = vw, vh
    return max(1, int(round(w or 800))), max(1, int(round(h or 600)))


def svg_browser_render(src: Path, scale: float = 2.0):
    """Renders SVG with Edge/Chrome (headless): browser quality, every SVG feature."""
    from PIL import Image
    exe = utils.chromium_exe()
    if not exe:
        raise ToolError("SVG okumak için Microsoft Edge/Chrome veya 'svglib' paketi gerekli.")
    w, h = _svg_size(src)
    k = min(scale, 8000 / max(w, h))
    tmp = src.parent / f"_svg_{uuid.uuid4().hex[:6]}"
    tmp.mkdir()
    try:
        shutil.copy(src, tmp / "g.svg")
        (tmp / "g.html").write_text(f'<html><body style="margin:0;background:transparent;overflow:hidden">'
                                     f'<img src="g.svg" style="display:block;width:{w}px;height:{h}px"></body></html>', encoding="utf-8")
        out = tmp / "o.png"
        utils.run_cmd([exe, "--headless", "--disable-gpu", "--hide-scrollbars", "--no-first-run", f"--user-data-dir={tmp / 'p'}",
                       f"--force-device-scale-factor={k}", f"--window-size={max(w, 800)},{max(h, 600)}",
                       "--default-background-color=00000000",
                       f"--screenshot={out}", (tmp / "g.html").resolve().as_uri()], timeout=90)
        if not out.exists():
            raise ToolError("SVG tarayıcı ile çizilemedi.")
        img = Image.open(out)
        img.load()
        return img.convert("RGBA").crop((0, 0, int(round(w * k)), int(round(h * k))))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def svg_to_png_image(src: Path, scale: float = 2.0):
    try:
        from svglib.svglib import svg2rlg
        from reportlab.graphics import renderPDF
    except ImportError:
        return svg_browser_render(src, scale)
    import pypdfium2 as pdfium
    try:
        drawing = svg2rlg(str(src))
    except Exception:
        drawing = None
    if drawing is None:
        return svg_browser_render(src, scale)
    tmp = src.parent / f"_svg_{uuid.uuid4().hex[:6]}.pdf"
    renderPDF.drawToFile(drawing, str(tmp))
    pdf = pdfium.PdfDocument(str(tmp))
    img = pdf[0].render(scale=scale, may_draw_forms=True, fill_color=(0, 0, 0, 0)).to_pil()
    pdf.close()
    tmp.unlink(missing_ok=True)
    return img


def vectorize(img, out: Path, colors: int = 8, detail: str = "mid"):
    """Splits an image into color layers and turns them into SVG paths (OpenCV)."""
    try:
        import vtracer  # higher quality engine (if available)
        tmp = out.with_suffix(".src.png")
        img.convert("RGBA").save(tmp)
        vtracer.convert_image_to_svg_py(str(tmp), str(out), colormode="color", hierarchical="stacked", mode="spline",
                                        filter_speckle=4, color_precision=6, layer_difference=16)
        tmp.unlink(missing_ok=True)
        return "vtracer"
    except ImportError:
        pass
    import cv2
    import numpy as np
    rgba = np.array(img.convert("RGBA"))
    h, w = rgba.shape[:2]
    maxs = 1600
    if max(h, w) > maxs:
        s = maxs / max(h, w)
        rgba = cv2.resize(rgba, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA)
        h, w = rgba.shape[:2]
    alpha = rgba[..., 3]
    rgb = cv2.bilateralFilter(rgba[..., :3].copy(), 7, 40, 7)
    data = rgb.reshape(-1, 3).astype(np.float32)
    mask_vis = (alpha.reshape(-1) > 127)
    k = max(2, min(32, colors))
    pts = data[mask_vis] if mask_vis.any() else data
    sample = pts[np.random.default_rng(0).choice(len(pts), min(len(pts), 60000), replace=False)]
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.5)
    _, _, centers = cv2.kmeans(sample, k, None, crit, 3, cv2.KMEANS_PP_CENTERS)
    dist = ((data[:, None, :] - centers[None, :, :]) ** 2).sum(-1)
    labels = dist.argmin(1).reshape(h, w)
    eps = {"low": 2.0, "mid": 1.0, "high": 0.5}[detail]
    min_area = {"low": 40, "mid": 12, "high": 4}[detail]
    order = np.argsort([-(labels == i).sum() for i in range(k)])
    paths = []
    for ci in order:
        m = ((labels == ci) & (alpha > 127)).astype(np.uint8) * 255
        if not m.any():
            continue
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
        cnts, hier = cv2.findContours(m, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
        d = []
        for c in cnts:
            if cv2.contourArea(c) < min_area:
                continue
            a = cv2.approxPolyDP(c, eps, True).reshape(-1, 2)
            if len(a) < 3:
                continue
            d.append("M" + " ".join(f"{x},{y}" for x, y in a) + "Z")
        if d:
            r, g, b = (int(v) for v in centers[ci])
            paths.append(f'<path fill="#{r:02x}{g:02x}{b:02x}" fill-rule="evenodd" d="{"".join(d)}"/>')
    out.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">{"".join(paths)}</svg>',
                   encoding="utf-8")
    return "opencv"


# ------------------------------------------------------------------ main converter
QUALITY = {"high": (92, 19, "256k"), "standard": (82, 23, "192k"), "small": (65, 28, "128k")}


def convert_one(ctx, src: Path, dst: str, quality: str = "standard", p0=0.0, p1=100.0):
    e = norm_ext(src.name)
    fam = family(e)
    if not fam:
        raise ToolError(f"'.{e}' uzantısı tanınmadı.")
    if dst not in targets_for(e):
        raise ToolError(f".{e} → .{dst} dönüşümü desteklenmiyor. Desteklenenler: {', '.join(targets_for(e))}")
    for k in needs(e, dst):
        if not need_ok(k):
            from ..core.registry import DEPS
            lbl = DEPS.get(k, {}).get("label", k)
            raise ToolError(f"Bu dönüşüm için gerekli bileşen eksik: {lbl}. Ayarlar sayfasına bakın.")
    iq, crf, abr = QUALITY.get(quality, QUALITY["standard"])

    def prog(pct, msg=None):
        ctx.progress(p0 + (p1 - p0) * pct / 100, msg)

    # ---------------- images
    if fam == "image":
        from .image_tools import open_image, save_image
        if dst in ("mp4", "webm"):
            return sub_run(ctx, "gif_to_video", [src], {"format": dst}, p0, p1)
        if dst in ("apng", "webp-anim") or (dst == "gif" and e in ("webp", "apng", "png")):
            from PIL import Image
            with Image.open(src) as im:
                if getattr(im, "n_frames", 1) > 1 or dst != "gif":
                    return sub_run(ctx, "anim_convert", [src], {"format": "webp" if dst == "webp-anim" else dst}, p0, p1)
        img = svg_to_png_image(src) if e == "svg" else open_image(src)
        if dst == "svg":
            out = _out(ctx, src, "svg")
            engine = vectorize(img, out)
            ctx.log(f"{src.name} → SVG ({'vtracer' if engine == 'vtracer' else 'OpenCV renk katmanları'})")
            return
        if dst == "gif" and e == "gif":
            pass
        save_image(img, _out(ctx, src, dst), dst, iq)
        return
    # ---------------- video
    if fam == "video":
        if dst in ("gif", "webp-anim"):
            info = media_info(src)
            return sub_run(ctx, "video_gif", [src], {"start": "0", "duration": min(info["duration"] or 10, 60), "fps": 12,
                                                     "width": 480, "format": "webp" if dst == "webp-anim" else "gif"}, p0, p1)
        if dst in ("mp3", "wav", "m4a", "aac", "ogg", "opus", "flac"):
            return sub_run(ctx, "audio_convert", [src], {"format": dst, "bitrate": abr}, p0, p1)
        return sub_run(ctx, "video_convert", [src], {"format": dst, "quality": str(crf - 2 if quality == "high" else crf)}, p0, p1)
    # ---------------- audio
    if fam == "audio":
        if dst == "mp4":
            info = media_info(src)
            out = _out(ctx, src, "mp4")
            run_ffmpeg(["-f", "lavfi", "-i", "color=c=0x0b1f44:s=1280x720:r=1", "-i", src, "-shortest", "-c:v", "libx264",
                        "-tune", "stillimage", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", abr, "-movflags", "+faststart", out],
                       ctx, info["duration"], p0, p1, "Videoya dönüştürülüyor")
            return
        if dst == "m4r":
            info = media_info(src)
            out = _out(ctx, src, "m4r")
            run_ffmpeg(["-i", src, "-t", "40", "-vn", "-c:a", "aac", "-b:a", "192k", "-f", "ipod", out], ctx, min(40, info["duration"]), p0, p1)
            return
        return sub_run(ctx, "audio_convert", [src], {"format": dst, "bitrate": abr}, p0, p1)
    # ---------------- table / data
    if fam in ("table", "data"):
        from ._common import read_table
        if fam == "data" and dst in ("json", "xml", "yaml", "toml"):
            obj = load_data(src)
            _out(ctx, src, dst).write_text(dump_data(obj, dst), encoding="utf-8")
            return
        if fam == "data":
            df = data_to_df(load_data(src))
            write_any_table(df, _out(ctx, src, dst), dst, src.stem, ";" if dst == "csv" else ",")
            return
        if dst in ("xlsx", "ods") and e in ("xlsx", "xls", "xlsm", "ods"):
            import pandas as pd
            sheets = read_table(src, all_sheets=True)
            out = _out(ctx, src, dst)
            with pd.ExcelWriter(out, engine="openpyxl" if dst == "xlsx" else "odf") as w:
                for n, df in sheets.items():
                    df.to_excel(w, sheet_name=str(n)[:31], index=False)
            return
        sheets = read_table(src, all_sheets=True)
        if dst == "pdf":
            from .pdf_tools import _tables_pdf
            _tables_pdf(sheets, _out(ctx, src, "pdf"), "auto", src.stem)
            return
        for n, df in sheets.items():
            name = src.stem if len(sheets) == 1 else f"{src.stem}_{n}"
            write_any_table(df, ctx.out(f"{utils.safe_name(name)}.{dst}", src=src), dst, str(n), ";" if dst == "csv" else ",")
        return
    # ---------------- font
    if fam == "font":
        from fontTools.ttLib import TTFont
        f = TTFont(str(src))
        f.flavor = None if dst in ("ttf", "otf") else dst
        if dst in ("ttf", "otf"):
            dst = "otf" if "CFF " in f or "CFF2" in f else "ttf"
        f.save(str(_out(ctx, src, dst)))
        return
    # ---------------- subtitles
    if fam == "subtitle":
        from ._common import read_text_file
        cues = parse_subs(read_text_file(src), e)
        _out(ctx, src, dst).write_text(write_subs(cues, dst), encoding="utf-8")
        return
    # ---------------- archives
    if fam == "archive":
        return sub_run(ctx, "archive_convert", [src], {"format": dst}, p0, p1)
    # ---------------- document / e-book / presentation
    if dst in CALIBRE or e in CALIBRE:
        if e in CALIBRE and dst in ("txt", "docx", "pdf", "epub") or dst in CALIBRE:
            res = _calibre(src, dst, ctx)
            shutil.move(str(res), _out(ctx, src, dst))
            return
    if (e, dst) in LO_ONLY or (e in ("doc", "odt", "rtf") and dst in ("pdf", "docx")) or (e in ("ppt", "odp", "pptx") and dst == "pdf"):
        if dst == "pdf":
            from .pdf_tools import office_to_pdf
            out = _out(ctx, src, "pdf")
            if not office_to_pdf(src, out, "auto", ctx):
                raise ToolError("Bu dönüşüm için Microsoft Office veya LibreOffice gerekir.")
            return
        res = _lo_convert(src, dst, ctx)
        shutil.move(str(res), _out(ctx, src, dst))
        return
    if e in ("pptx",):
        if dst == "txt":
            from pptx import Presentation
            prs = Presentation(str(src))
            lines = []
            for i, s in enumerate(prs.slides, 1):
                lines.append(f"--- Slayt {i} ---")
                for sh in s.shapes:
                    if sh.has_text_frame:
                        lines.append(sh.text_frame.text)
            _out(ctx, src, "txt").write_text("\n".join(lines), encoding="utf-8-sig")
            return
        if dst in ("jpg", "png"):
            pdf = ctx.tmp / f"{src.stem}.pdf"
            from .pdf_tools import office_to_pdf
            if not office_to_pdf(src, pdf, "auto", ctx):
                raise ToolError("Slaytları görsele çevirmek için PowerPoint veya LibreOffice gerekir.")
            return sub_run(ctx, "pdf_to_img", [pdf], {"format": dst, "dpi": "150"}, p0, p1)
    if e == "pdf":
        if dst == "docx":
            return sub_run(ctx, "pdf_to_word", [src], {}, p0, p1)
        if dst in ("jpg", "png"):
            return sub_run(ctx, "pdf_to_img", [src], {"format": dst, "dpi": "150"}, p0, p1)
        if dst == "xlsx":
            return sub_run(ctx, "pdf_to_excel", [src], {}, p0, p1)
        if dst == "txt":
            from ._common import pdf_text
            _out(ctx, src, "txt").write_text(pdf_text(src).replace("\f", "\n\n"), encoding="utf-8-sig")
            return
        if dst == "pptx":
            import pypdfium2 as pdfium
            from pptx import Presentation
            from pptx.util import Emu
            pdf = pdfium.PdfDocument(str(src))
            w0, h0 = pdf[0].get_size()
            prs = Presentation()
            prs.slide_width, prs.slide_height = Emu(int(w0 * 12700)), Emu(int(h0 * 12700))
            for i in range(len(pdf)):
                prog(i * 100 / len(pdf), f"Slayt {i + 1}/{len(pdf)}")
                img = pdf[i].render(scale=2).to_pil().convert("RGB")
                f = ctx.tmp / f"s{i}.jpg"
                img.save(f, quality=88)
                sl = prs.slides.add_slide(prs.slide_layouts[6])
                sl.shapes.add_picture(str(f), 0, 0, prs.slide_width, prs.slide_height)
            prs.save(str(_out(ctx, src, "pptx")))
            return
    # general path: HTML as the intermediate format
    prog(10, "Belge okunuyor")
    html, base = to_html(src, ctx)
    title = src.stem
    out = _out(ctx, src, dst)
    prog(50, "Dönüştürülüyor")
    if dst == "html":
        if base and base != src.parent:
            # embed images into the HTML
            import base64
            import mimetypes
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html, "html.parser")
            for im in soup.find_all("img"):
                p = Path(im.get("src", ""))
                p = p if p.is_absolute() else base / p
                if p.exists():
                    im["src"] = f"data:{mimetypes.guess_type(p.name)[0] or 'image/png'};base64," + base64.b64encode(p.read_bytes()).decode()
            html = str(soup)
        out.write_text(f"<!doctype html><html lang='tr'><head><meta charset='utf-8'><title>{H.escape(title)}</title>"
                       "<style>body{font-family:Segoe UI,Arial,sans-serif;max-width:860px;margin:30px auto;line-height:1.6;padding:0 16px}"
                       "img{max-width:100%}table{border-collapse:collapse}td,th{border:1px solid #ccc;padding:4px 8px}</style>"
                       f"</head><body>{html}</body></html>", encoding="utf-8")
    elif dst == "txt":
        out.write_text(html_to_text(html), encoding="utf-8-sig")
    elif dst == "md":
        out.write_text(html_to_md(html), encoding="utf-8")
    elif dst == "docx":
        html_to_docx(html, out, base, title)
    elif dst == "pdf":
        used = ""
        if e in ("docx",):
            from .pdf_tools import office_to_pdf
            used = office_to_pdf(src, out, "auto", ctx)
        if not used:
            html_to_pdf(html, out, base, title)
    elif dst == "epub":
        html_to_epub(html, out, title, base)
    else:
        raise ToolError(f".{e} → .{dst} dönüşümü desteklenmiyor.")
    prog(100)


# ------------------------------------------------------------------ subtitles
def parse_subs(txt: str, kind: str):
    def ts(s):
        s = s.strip().replace(",", ".")
        parts = s.split(":")
        sec = 0.0
        for p in parts:
            sec = sec * 60 + float(p)
        return sec
    cues = []
    if kind in ("ass", "ssa"):
        for line in txt.splitlines():
            if line.startswith("Dialogue:"):
                parts = line.split(",", 9)
                if len(parts) == 10:
                    text = re.sub(r"\{[^}]*\}", "", parts[9]).replace("\\N", "\n").replace("\\n", "\n")
                    cues.append((ts(parts[1]), ts(parts[2]), text))
        return cues
    for block in re.split(r"\n\s*\n", txt.replace("\r", "")):
        lines = [l for l in block.strip().splitlines()]
        for i, l in enumerate(lines):
            m = re.match(r"\s*([\d:.,]+)\s*-->\s*([\d:.,]+)", l)
            if m:
                cues.append((ts(m.group(1)), ts(m.group(2)), "\n".join(lines[i + 1:])))
                break
    return cues


def write_subs(cues, fmt):
    def t(sec, sep):
        h, m = int(sec // 3600), int(sec % 3600 // 60)
        s = sec - h * 3600 - m * 60
        return f"{h:02d}:{m:02d}:{int(s):02d}{sep}{int(round((s - int(s)) * 1000)) % 1000:03d}"
    if fmt == "srt":
        return "\n".join(f"{i}\n{t(a, ',')} --> {t(b, ',')}\n{x}\n" for i, (a, b, x) in enumerate(cues, 1))
    if fmt == "vtt":
        return "WEBVTT\n\n" + "\n".join(f"{t(a, '.')} --> {t(b, '.')}\n{x}\n" for a, b, x in cues)
    return "\n".join(x for a, b, x in cues)


# ------------------------------------------------------------------ tools
@tool(id="convert", name="Evrensel Dönüştürücü", category="convert", files="multi", ui="convert",
      desc="Her türlü dosyayı yükleyin; panel türünü algılar ve dönüştürülebileceği tüm formatları listeler "
           "(görsel, video, ses, belge, e-kitap, tablo, veri, font, altyazı, arşiv).",
      keywords="convert donustur cevir universal convertio format", optional=["office", "ffmpeg"],
      params=[P("target", "Hedef format", "text", required=True, help="Dosya seçince uygun formatlar listelenir."),
              P("quality", "Kalite", "select", default="standard", options=[("high", "Yüksek"), ("standard", "Standart"),
                                                                           ("small", "Küçük dosya")])])
def convert(ctx):
    dst = ctx.p["target"].lower().lstrip(".")
    n = len(ctx.files)
    for i, f in enumerate(ctx.files):
        ctx.check()
        ctx.progress(i * 100 / n, f"{f.name} → {dst.upper()}")
        convert_one(ctx, f, dst, ctx.p["quality"], i * 100 / n, (i + 1) * 100 / n)


# Popular ready-made conversions (shown as "X -> Y" in search and menus)
POPULAR = [
    ("Görsel", ["webp>png", "webp>jpg", "jfif>png", "jfif>jpg", "png>jpg", "jpg>png", "jpg>webp", "png>webp", "heic>jpg",
                "heic>png", "heic>pdf", "avif>jpg", "avif>png", "jpg>avif", "png>ico", "png>svg", "jpg>svg", "svg>png",
                "svg>jpg", "svg>pdf", "bmp>jpg", "tiff>jpg", "tiff>pdf", "jpg>pdf", "png>pdf", "gif>png"]),
    ("Video & Ses", ["mov>mp4", "mkv>mp4", "avi>mp4", "webm>mp4", "wmv>mp4", "flv>mp4", "mp4>webm", "mp4>avi", "mp4>mov",
                     "mp4>mp3", "mov>mp3", "webm>mp3", "mkv>mp3", "mp3>ogg", "mp3>wav", "wav>mp3", "m4a>mp3", "ogg>mp3",
                     "flac>mp3", "aac>mp3", "opus>mp3", "wma>mp3", "mp3>m4r", "mp3>mp4"]),
    ("GIF", ["mp4>gif", "mov>gif", "webm>gif", "avi>gif", "mkv>gif", "gif>mp4", "gif>webm", "gif>apng", "apng>gif",
             "webp>gif", "gif>webp-anim"]),
    ("Belge & E-kitap", ["pdf>docx", "docx>pdf", "pdf>jpg", "pdf>png", "pdf>txt", "pdf>epub", "epub>pdf", "pdf>xlsx",
                         "pdf>pptx", "pptx>pdf", "doc>docx", "doc>pdf", "odt>docx", "odt>pdf", "rtf>docx", "docx>txt",
                         "docx>html", "docx>md", "docx>epub", "md>pdf", "md>docx", "md>html", "html>pdf", "html>docx",
                         "html>md", "txt>pdf", "txt>docx", "epub>docx", "epub>txt", "mobi>epub", "epub>mobi"]),
    ("Tablo & Veri", ["xlsx>csv", "csv>xlsx", "xls>xlsx", "xlsx>json", "json>xlsx", "csv>json", "json>csv", "xml>json",
                      "json>xml", "xml>xlsx", "xlsx>xml", "xml>csv", "csv>xml", "json>yaml", "yaml>json", "toml>json",
                      "json>toml", "yaml>xml", "xlsx>pdf", "csv>pdf", "xlsx>html", "csv>sql", "xlsx>sql", "ods>xlsx",
                      "xlsx>ods", "tsv>xlsx", "xlsx>md"]),
    ("Font, Altyazı, Arşiv", ["ttf>woff2", "ttf>woff", "otf>woff2", "woff2>ttf", "woff>ttf", "srt>vtt", "vtt>srt", "ass>srt",
                              "rar>zip", "7z>zip", "zip>7z", "tgz>zip"]),
]

LABEL = {"webp-anim": "WEBP (animasyonlu)", "tgz": "TAR.GZ"}


def _mk_alias(src, dst, group):
    sid = f"conv_{src}_{dst.replace('-', '_')}"
    acc = {"jpg": ".jpg,.jpeg", "jfif": ".jfif,.jpg,.jpeg", "tiff": ".tif,.tiff", "html": ".html,.htm", "yaml": ".yaml,.yml",
           "heic": ".heic,.heif", "tgz": ".tgz,.gz,.tar", "apng": ".png,.apng", "aiff": ".aiff,.aif", "mpg": ".mpg,.mpeg"}.get(src, "." + src)
    s_l, d_l = LABEL.get(src, src.upper()), LABEL.get(dst, dst.upper())

    def fn(ctx, _dst=dst):
        n = len(ctx.files)
        for i, f in enumerate(ctx.files):
            convert_one(ctx, f, _dst, ctx.p["quality"], i * 100 / n, (i + 1) * 100 / n)
    nd = needs(src, dst)
    from ..core.registry import DEPS, Tool, TOOLS as T
    T[sid] = Tool(id=sid, name=f"{s_l} → {d_l}", category="convert", fn=fn, files="multi", accept=acc,
                  desc=f"{s_l} dosyalarını {d_l} formatına dönüştürün. Toplu dönüştürme desteklenir.",
                  optional=[k for k in nd if k in DEPS], keywords=f"{src} to {dst} {src}2{dst} {src} {dst} donustur",
                  params=[P("quality", "Kalite", "select", default="standard",
                            options=[("high", "Yüksek"), ("standard", "Standart"), ("small", "Küçük dosya")])],
                  ui="alias", note=" ".join(f"Not: {_need_note(k)}" for k in nd if _need_note(k)))
    T[sid].group = group
    T[sid].optional = [k for k in nd if k in DEPS]


def _need_note(k):
    return {"office": "Bu dönüşüm için bilgisayarınızda LibreOffice veya Microsoft Office kurulu olmalı.",
            "calibre": "Bu dönüşüm için ücretsiz Calibre programı gerekir (calibre-ebook.com).",
            "sevenzip": "RAR açmak için 7-Zip veya WinRAR kurulu olmalı.",
            "heif": "HEIC için 'pillow-heif' paketi gerekir.", "svglib": "SVG okumak için 'svglib' paketi gerekir."}.get(k, "")


for _g, _pairs in POPULAR:
    for _p in _pairs:
        _s, _d = _p.split(">")
        _mk_alias(_s, _d, _g)


@tool(id="subtitle_convert", name="Altyazı Dönüştür / Kaydır", category="video", files="multi", accept=".srt,.vtt,.ass,.ssa",
      desc="SRT, VTT, ASS altyazılarını dönüştürün; senkron kaymasını düzeltmek için zamanları ileri/geri kaydırın.",
      keywords="altyazi subtitle srt vtt ass senkron kaydir",
      params=[P("format", "Hedef", "select", options=[("srt", "SRT"), ("vtt", "VTT (web)"), ("txt", "Düz metin")]),
              P("shift", "Zaman kaydırma (sn, eksi = geri)", "number", default=0),
              P("speed", "Hız düzeltme (ör. 25/23.976 için 1.0427)", "number", default=1)])
def subtitle_convert(ctx):
    from ._common import read_text_file
    for f in ctx.files:
        cues = parse_subs(read_text_file(f), norm_ext(f.name))
        if not cues:
            raise ToolError(f"{f.name}: altyazı satırı bulunamadı.")
        sp, sh = ctx.p["speed"] or 1, ctx.p["shift"]
        cues = [(max(0, a * sp + sh), max(0, b * sp + sh), x) for a, b, x in cues]
        ctx.out(f"{f.stem}.{ctx.p['format']}", src=f).write_text(write_subs(cues, ctx.p["format"]), encoding="utf-8")
