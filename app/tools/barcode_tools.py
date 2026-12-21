"""QR code, barcode (EAN-13, EAN-8, UPC-A, Code128) and Data Matrix generation.

The EAN/UPC and Code128 encoders are written in this file (no external library needed).
"""
from __future__ import annotations

import io
import re
from pathlib import Path

from ..core.jobs import resolve_ref
from ..core.registry import P, tool
from ..core.utils import ToolError, pil_font, rl_font, safe_name
from ._common import IMG_EXT, TABLE_EXT, lines_of, read_table, resolve_column

# ------------------------------------------------------------------ EAN / UPC
_L = ["0001101", "0011001", "0010011", "0111101", "0100011", "0110001", "0101111", "0111011", "0110111", "0001011"]
_R = ["".join("1" if c == "0" else "0" for c in x) for x in _L]
_G = [x[::-1] for x in _R]
_PAR = ["LLLLLL", "LLGLGG", "LLGGLG", "LLGGGL", "LGLLGG", "LGGLLG", "LGGGLL", "LGLGLG", "LGLGGL", "LGGLGL"]


def ean_check(digits: str) -> int:
    s = sum(int(d) * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(digits)))
    return (10 - s % 10) % 10


def ean_normalize(code: str, kind: str) -> str:
    code = re.sub(r"\s|-", "", str(code))
    if code.endswith(".0"):
        code = code[:-2]
    n = {"ean13": 13, "ean8": 8, "upca": 12}[kind]
    if not code.isdigit():
        raise ToolError(f"{kind.upper()} yalnızca rakam içerebilir: '{code}'")
    if len(code) == n - 1:
        code += str(ean_check(code))
    elif len(code) == n:
        if int(code[-1]) != ean_check(code[:-1]):
            raise ToolError(f"Kontrol hanesi hatalı: {code} (doğrusu {code[:-1]}{ean_check(code[:-1])})")
    else:
        raise ToolError(f"{kind.upper()} için {n - 1} veya {n} haneli sayı girin: '{code}' ({len(code)} hane)")
    return code


def ean_modules(code: str, kind: str) -> str:
    if kind == "upca":
        code = "0" + code
        kind = "ean13"
    if kind == "ean13":
        first, left, right = int(code[0]), code[1:7], code[7:]
        bits = "101"
        for d, par in zip(left, _PAR[first]):
            bits += (_L if par == "L" else _G)[int(d)]
        bits += "01010" + "".join(_R[int(d)] for d in right) + "101"
        return bits
    left, right = code[:4], code[4:]
    return "101" + "".join(_L[int(d)] for d in left) + "01010" + "".join(_R[int(d)] for d in right) + "101"


# ------------------------------------------------------------------ Code128
_C128 = ["212222", "222122", "222221", "121223", "121322", "131222", "122213", "122312", "132212", "221213",
         "221312", "231212", "112232", "122132", "122231", "113222", "123122", "123221", "223211", "221132",
         "221231", "213212", "223112", "312131", "311222", "321122", "321221", "312212", "322112", "322211",
         "212123", "212321", "232121", "111323", "131123", "131321", "112313", "132113", "132311", "211313",
         "231113", "231311", "112133", "112331", "132131", "113123", "113321", "133121", "313121", "211331",
         "231131", "213113", "213311", "213131", "311123", "311321", "331121", "312113", "312311", "332111",
         "314111", "221411", "431111", "111224", "111422", "121124", "121421", "141122", "141221", "112214",
         "112412", "122114", "122411", "142112", "142211", "241211", "221114", "413111", "241112", "134111",
         "111242", "121142", "121241", "114212", "124112", "124211", "411212", "421112", "421211", "212141",
         "214121", "412121", "111143", "111341", "131141", "114113", "114311", "411113", "411311", "113141",
         "114131", "311141", "411131", "211412", "211214", "211232", "2331112"]


def code128_values(text: str) -> list[int]:
    if not text:
        raise ToolError("Code128 için boş olmayan bir değer girin.")
    for ch in text:
        if not 32 <= ord(ch) <= 126:
            raise ToolError(f"Code128 yalnızca ASCII karakterleri destekler ('{ch}' desteklenmez). "
                            "Türkçe karakterler için QR veya Data Matrix kullanın.")
    vals = []
    i, n = 0, len(text)
    mode = None

    def digit_run(k):
        j = k
        while j < n and text[j].isdigit():
            j += 1
        return j - k

    while i < n:
        run = digit_run(i)
        use_c = run >= 4 and (i == 0 or i + run == n or run >= 6) or (run >= 2 and run == n - i and mode == "C")
        if use_c and run % 2 == 1 and mode != "C":
            # odd number of digits: write the first digit with B, then switch to C
            if mode is None:
                vals.append(104)
                mode = "B"
            vals.append(ord(text[i]) - 32)
            i += 1
            run -= 1
        if use_c and run >= 2:
            if mode is None:
                vals.append(105)
            elif mode != "C":
                vals.append(99)
            mode = "C"
            while run >= 2:
                vals.append(int(text[i:i + 2]))
                i += 2
                run -= 2
            continue
        if mode is None:
            vals.append(104)
        elif mode != "B":
            vals.append(100)
        mode = "B"
        vals.append(ord(text[i]) - 32)
        i += 1
    check = (vals[0] + sum(k * v for k, v in enumerate(vals[1:], 1))) % 103
    return vals + [check, 106]


def code128_modules(text: str) -> str:
    bits = ""
    for v in code128_values(text):
        for k, w in enumerate(_C128[v]):
            bits += ("1" if k % 2 == 0 else "0") * int(w)
    return bits


# ------------------------------------------------------------------ 2D matrices
def qr_matrix(data: str, ecc: str = "M") -> list[list[int]]:
    try:
        import segno
        qr = segno.make(data, error=ecc.lower(), micro=False, boost_error=False)
        return [[1 if v else 0 for v in row] for row in qr.matrix_iter(scale=1, border=0)]
    except ImportError:
        pass
    import cv2
    import numpy as np
    params = cv2.QRCodeEncoder.Params()
    params.correction_level = {"L": 0, "M": 1, "Q": 2, "H": 3}[ecc]
    enc = cv2.QRCodeEncoder.create(params)
    img = enc.encode(data)
    dark = (img < 128).astype(np.uint8)
    ys, xs = np.where(dark)
    if not len(xs):
        raise ToolError("QR kod üretilemedi.")
    return dark[ys.min():ys.max() + 1, xs.min():xs.max() + 1].tolist()


def datamatrix_matrix(data: str) -> list[list[int]]:
    try:
        from ppf.datamatrix import DataMatrix
        dm = DataMatrix(data)
        svg = dm.svg(geom="rect", fg="#000", bg="#FFF")
        vb = re.search(r'viewBox="(-?[\d.]+) (-?[\d.]+) ([\d.]+) ([\d.]+)"', svg)
        ox, oy, vw, vh = (float(x) for x in vb.groups())
        w, h = round(vw + 2 * ox), round(vh + 2 * oy)
        m = [[0] * w for _ in range(h)]
        for rw, rh, x, y in re.findall(r'<rect width="([\d.]+)" height="([\d.]+)" x="([\d.]+)" y="([\d.]+)"', svg):
            for yy in range(int(float(y)), int(float(y) + float(rh))):
                for xx in range(int(float(x)), int(float(x) + float(rw))):
                    if 0 <= yy < h and 0 <= xx < w:
                        m[yy][xx] = 1
        if not any(any(r) for r in m):
            raise ToolError("Data Matrix üretilemedi.")
        return m
    except ImportError:
        pass
    try:
        from pylibdmtx.pylibdmtx import encode
        from PIL import Image
        import numpy as np
        e = encode(data.encode("utf-8"))
        im = np.array(Image.frombytes("RGB", (e.width, e.height), e.pixels).convert("L"))
        dark = im < 128
        ys, xs = np.where(dark)
        crop = dark[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
        # find the module size (pylibdmtx draws each module as 5 pixels)
        cell = 5
        return [[1 if crop[y, x] else 0 for x in range(cell // 2, crop.shape[1], cell)]
                for y in range(cell // 2, crop.shape[0], cell)]
    except ImportError:
        raise ToolError("Data Matrix için 'ppf-datamatrix' paketi gerekli (Ayarlar > Kur).")


# ------------------------------------------------------------------ drawing
def render_2d(matrix, module: int, border: int, fg: str, bg: str, transparent=False, logo=None):
    from PIL import Image, ImageDraw
    n_h, n_w = len(matrix), len(matrix[0])
    W, H = (n_w + 2 * border) * module, (n_h + 2 * border) * module
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0) if transparent else bg)
    d = ImageDraw.Draw(im)
    for y, row in enumerate(matrix):
        for x, v in enumerate(row):
            if v:
                x0, y0 = (x + border) * module, (y + border) * module
                d.rectangle((x0, y0, x0 + module - 1, y0 + module - 1), fill=fg)
    if logo is not None:
        lg = logo.convert("RGBA")
        side = int(min(W, H) * 0.22)
        lg.thumbnail((side, side), Image.LANCZOS)
        pad = max(4, module)
        box = Image.new("RGBA", (lg.width + pad * 2, lg.height + pad * 2), bg if not transparent else "#ffffff")
        box.alpha_composite(lg, (pad, pad))
        im.alpha_composite(box, ((W - box.width) // 2, (H - box.height) // 2))
    return im


def svg_2d(matrix, module: int, border: int, fg: str, bg: str, transparent=False) -> str:
    n_h, n_w = len(matrix), len(matrix[0])
    W, H = n_w + 2 * border, n_h + 2 * border
    path = []
    for y, row in enumerate(matrix):
        x = 0
        while x < n_w:
            if row[x]:
                s = x
                while x < n_w and row[x]:
                    x += 1
                path.append(f"M{s + border} {y + border}h{x - s}v1h-{x - s}z")
            else:
                x += 1
    rect = "" if transparent else f'<rect width="{W}" height="{H}" fill="{bg}"/>'
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W * module}" height="{H * module}" '
            f'shape-rendering="crispEdges">{rect}<path fill="{fg}" d="{"".join(path)}"/></svg>')


def render_linear(bits: str, text: str, module: int, height: int, fg: str, bg: str, show_text=True, kind="code128",
                  transparent=False):
    from PIL import Image, ImageDraw
    quiet = 11 if kind.startswith("ean") or kind == "upca" else 10
    W = (len(bits) + 2 * quiet) * module
    font_size = max(10, module * 9)
    font = pil_font(font_size)
    th = font_size + module * 3 if show_text else 0
    H = height + th + module * 4
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0) if transparent else bg)
    d = ImageDraw.Draw(im)
    guard = set()
    if kind in ("ean13", "upca"):
        guard = set(range(0, 3)) | set(range(45, 50)) | set(range(92, 95))
    elif kind == "ean8":
        guard = set(range(0, 3)) | set(range(31, 36)) | set(range(64, 67))
    top = module * 2
    for i, b in enumerate(bits):
        if b == "1":
            x0 = (i + quiet) * module
            extra = int(font_size * 0.55) if (show_text and i in guard) else 0
            d.rectangle((x0, top, x0 + module - 1, top + height + extra), fill=fg)
    if show_text:
        ty = top + height + module
        if kind == "ean13":
            d.text((quiet * module - font_size * 0.75, ty), text[0], font=font, fill=fg)
            d.text(((quiet + 3 + 21) * module, ty), text[1:7], font=font, fill=fg, anchor="ma")
            d.text(((quiet + 50 + 21) * module, ty), text[7:], font=font, fill=fg, anchor="ma")
        elif kind == "ean8":
            d.text(((quiet + 3 + 14) * module, ty), text[:4], font=font, fill=fg, anchor="ma")
            d.text(((quiet + 36 + 14) * module, ty), text[4:], font=font, fill=fg, anchor="ma")
        else:
            d.text((W / 2, ty), text, font=font, fill=fg, anchor="ma")
    return im


def svg_linear(bits: str, text: str, module: int, height: int, fg: str, bg: str, show_text=True, transparent=False):
    quiet = 10
    W = (len(bits) + 2 * quiet) * module
    H = height + (module * 12 if show_text else 0) + module * 4
    rects = []
    i = 0
    while i < len(bits):
        if bits[i] == "1":
            s = i
            while i < len(bits) and bits[i] == "1":
                i += 1
            rects.append(f'<rect x="{(s + quiet) * module}" y="{module * 2}" width="{(i - s) * module}" height="{height}"/>')
        else:
            i += 1
    from xml.sax.saxutils import escape
    txt = (f'<text x="{W / 2}" y="{height + module * 11}" font-family="Arial, sans-serif" font-size="{module * 9}" '
           f'text-anchor="middle" fill="{fg}">{escape(text)}</text>') if show_text else ""
    bgr = "" if transparent else f'<rect width="{W}" height="{H}" fill="{bg}"/>'
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">{bgr}'
            f'<g fill="{fg}" shape-rendering="crispEdges">{"".join(rects)}</g>{txt}</svg>')


KINDS = [("qr", "QR Kod"), ("ean13", "EAN-13"), ("ean8", "EAN-8"), ("upca", "UPC-A"), ("code128", "Code128"),
         ("datamatrix", "Data Matrix")]


def make_code(kind: str, value: str, opts: dict, logo=None):
    """Returns (PIL image, svg str, displayed text)."""
    module = int(opts.get("module", 4))
    fg, bg = opts.get("fg", "#000000"), opts.get("bg", "#ffffff")
    tr = bool(opts.get("transparent"))
    value = str(value).strip()
    if kind in ("qr", "datamatrix"):
        m = qr_matrix(value, opts.get("ecc", "M") if logo is None else "H") if kind == "qr" else datamatrix_matrix(value)
        border = int(opts.get("border", 4 if kind == "qr" else 2))
        return render_2d(m, module, border, fg, bg, tr, logo), svg_2d(m, module, border, fg, bg, tr), value
    if kind in ("ean13", "ean8", "upca"):
        code = ean_normalize(value, kind)
        bits = ean_modules(code, kind)
        text = code
    elif kind == "code128":
        bits = code128_modules(value)
        text = value
    else:
        raise ToolError(f"Bilinmeyen kod türü: {kind}")
    h = int(opts.get("height", 60)) * module // 2
    show = opts.get("show_text", True)
    return (render_linear(bits, text, module, h, fg, bg, show, kind, tr),
            svg_linear(bits, text, module, h, fg, bg, show, tr), text)


def save_code(img, svg, path: Path, fmt: str, dpi=300):
    if fmt == "svg":
        path.write_text(svg, encoding="utf-8")
    elif fmt == "jpg":
        from PIL import Image
        base = Image.new("RGB", img.size, "white")
        base.paste(img, mask=img.getchannel("A"))
        base.save(path, "JPEG", quality=95, dpi=(dpi, dpi))
    elif fmt == "pdf":
        from PIL import Image
        base = Image.new("RGB", img.size, "white")
        base.paste(img, mask=img.getchannel("A"))
        base.save(path, "PDF", resolution=dpi)
    else:
        img.save(path, "PNG", dpi=(dpi, dpi))


def label_sheet(items, out: Path, cols: int, rows: int, page="A4", margin_mm=8, gap_mm=3, label_lines=True):
    """items: [(PIL image, caption)] -> A4 label sheet PDF."""
    from reportlab.lib.pagesizes import A4, A5, LETTER
    from reportlab.lib.units import mm
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas
    ps = {"A4": A4, "A5": A5, "Letter": LETTER}[page]
    c = canvas.Canvas(str(out), pagesize=ps)
    font = rl_font()
    m, g = margin_mm * mm, gap_mm * mm
    cw = (ps[0] - 2 * m - (cols - 1) * g) / cols
    ch = (ps[1] - 2 * m - (rows - 1) * g) / rows
    per = cols * rows
    for k, (img, cap) in enumerate(items):
        if k and k % per == 0:
            c.showPage()
        idx = k % per
        cx, cy = m + (idx % cols) * (cw + g), ps[1] - m - (idx // cols + 1) * ch - (idx // cols) * g
        c.setStrokeColorRGB(0.85, 0.87, 0.9)
        c.setLineWidth(0.3)
        c.rect(cx, cy, cw, ch)
        cap_h = 9 if (cap and label_lines) else 0
        avail_w, avail_h = cw - 4 * mm / 2, ch - 3 * mm - cap_h
        s = min(avail_w / img.width, avail_h / img.height)
        w, h = img.width * s, img.height * s
        c.drawImage(ImageReader(img), cx + (cw - w) / 2, cy + cap_h + 1.5 * mm + (avail_h - h) / 2, w, h, mask="auto")
        if cap_h:
            fs = 7.5
            c.setFont(font, fs)
            c.setFillColorRGB(0.1, 0.1, 0.1)
            txt = str(cap)
            while c.stringWidth(txt, font, fs) > cw - 2 * mm and len(txt) > 3:
                txt = txt[:-2]
            c.drawCentredString(cx + cw / 2, cy + 1.2 * mm, txt)
    c.save()


STYLE_PARAMS = [
    P("format", "Dosya formatı", "select", options=[("png", "PNG"), ("svg", "SVG (vektör)"), ("jpg", "JPG"), ("pdf", "PDF")]),
    P("module", "Modül boyutu (px)", "int", default=6, min=1, max=40, help="Her çubuğun/karenin piksel genişliği"),
    P("fg", "Renk", "color", default="#000000"),
    P("bg", "Arka plan", "color", default="#ffffff"),
    P("transparent", "Saydam arka plan (PNG/SVG)", "checkbox"),
]


def _opts(p):
    return {k: p[k] for k in ("module", "fg", "bg", "transparent", "ecc", "border", "height", "show_text")
            if p.get(k) is not None}


# ------------------------------------------------------------------ QR
def build_qr_payload(p) -> str:
    t = p["qtype"]
    if t == "url":
        u = p["url"].strip()
        if u and not re.match(r"^[a-z]+://", u, re.I):
            u = "https://" + u
        return u
    if t == "wifi":
        esc = lambda s: re.sub(r'([\\;,:"])', r"\\\1", s)
        return f"WIFI:T:{p['wifi_sec']};S:{esc(p['ssid'])};P:{esc(p['wifi_pass'])};H:{'true' if p['hidden'] else 'false'};;"
    if t == "vcard":
        lines = ["BEGIN:VCARD", "VERSION:3.0", f"N:{p['vc_last']};{p['vc_first']};;;",
                 f"FN:{(p['vc_first'] + ' ' + p['vc_last']).strip()}"]
        for key, val in (("ORG", p["vc_org"]), ("TITLE", p["vc_title"]), ("TEL;TYPE=CELL", p["vc_phone"]),
                         ("EMAIL", p["vc_email"]), ("URL", p["vc_url"]), ("ADR;TYPE=WORK", f";;{p['vc_addr']};;;;" if p["vc_addr"] else "")):
            if val:
                lines.append(f"{key}:{val}")
        lines.append("END:VCARD")
        return "\n".join(lines)
    if t == "email":
        from urllib.parse import quote
        return f"mailto:{p['email']}?subject={quote(p['subject'])}&body={quote(p['body'])}"
    if t == "sms":
        return f"SMSTO:{p['phone']}:{p['body']}"
    if t == "tel":
        return f"tel:{p['phone']}"
    if t == "whatsapp":
        from urllib.parse import quote
        num = re.sub(r"\D", "", p["phone"])
        if num.startswith("0"):
            num = "90" + num[1:]
        return f"https://wa.me/{num}" + (f"?text={quote(p['body'])}" if p["body"] else "")
    if t == "geo":
        return f"geo:{p['lat']},{p['lon']}"
    return p["text"]


@tool(id="qr_create", name="QR Kod Oluştur", category="barcode", files="none",
      desc="Web adresi, metin, Wi-Fi, kartvizit, WhatsApp, e-posta, SMS için renkli ve logolu QR kod oluşturun.",
      requires=["pillow"], optional=["segno"], keywords="qr kod karekod wifi vcard kartvizit whatsapp",
      params=[P("qtype", "İçerik türü", "select", options=[("url", "Web adresi"), ("text", "Düz metin"), ("wifi", "Wi-Fi"),
                                                           ("vcard", "Kartvizit (vCard)"), ("whatsapp", "WhatsApp"),
                                                           ("email", "E-posta"), ("sms", "SMS"), ("tel", "Telefon"),
                                                           ("geo", "Konum")]),
              P("url", "Adres", default="https://www.ornekfirma.com.tr", show_if={"qtype": ["url"]}),
              P("text", "Metin", "textarea", show_if={"qtype": ["text"]}),
              P("ssid", "Ağ adı (SSID)", show_if={"qtype": ["wifi"]}),
              P("wifi_pass", "Şifre", show_if={"qtype": ["wifi"]}),
              P("wifi_sec", "Güvenlik", "select", options=[("WPA", "WPA/WPA2/WPA3"), ("WEP", "WEP"), ("nopass", "Şifresiz")],
                show_if={"qtype": ["wifi"]}),
              P("hidden", "Gizli ağ", "checkbox", show_if={"qtype": ["wifi"]}),
              P("vc_first", "Ad", show_if={"qtype": ["vcard"]}), P("vc_last", "Soyad", show_if={"qtype": ["vcard"]}),
              P("vc_org", "Firma", show_if={"qtype": ["vcard"]}), P("vc_title", "Ünvan", show_if={"qtype": ["vcard"]}),
              P("vc_phone", "Telefon", show_if={"qtype": ["vcard"]}), P("vc_email", "E-posta", show_if={"qtype": ["vcard"]}),
              P("vc_url", "Web", show_if={"qtype": ["vcard"]}), P("vc_addr", "Adres", show_if={"qtype": ["vcard"]}),
              P("email", "E-posta adresi", show_if={"qtype": ["email"]}),
              P("subject", "Konu", show_if={"qtype": ["email"]}),
              P("phone", "Telefon numarası", placeholder="0531 612 98 10", show_if={"qtype": ["sms", "tel", "whatsapp"]}),
              P("body", "Mesaj", "textarea", show_if={"qtype": ["email", "sms", "whatsapp"]}),
              P("lat", "Enlem", default="41.0082", show_if={"qtype": ["geo"]}),
              P("lon", "Boylam", default="28.9784", show_if={"qtype": ["geo"]}),
              P("ecc", "Hata düzeltme", "select", default="M", options=[("L", "Düşük (%7)"), ("M", "Orta (%15)"),
                                                                       ("Q", "Yüksek (%25)"), ("H", "En yüksek (%30)")]),
              P("logo", "Ortaya logo (isteğe bağlı)", "file", accept=IMG_EXT),
              P("border", "Kenar boşluğu (modül)", "int", default=4, min=0, max=20),
              *STYLE_PARAMS[:1],
              P("module", "Modül boyutu (px)", "int", default=12, min=1, max=60),
              *STYLE_PARAMS[2:],
              P("name", "Dosya adı", default="qr-kod")])
def qr_create(ctx):
    from PIL import Image
    p = ctx.p
    data = build_qr_payload(p)
    if not data.strip():
        raise ToolError("QR içeriği boş olamaz.")
    logo = Image.open(resolve_ref(p["logo"])) if p["logo"] else None
    img, svg, _ = make_code("qr", data, _opts(p), logo)
    name = safe_name(p["name"] or "qr-kod")
    out = ctx.out(f"{name}.{p['format']}")
    if logo is not None and p["format"] == "svg":
        img.save(out.with_suffix(".png"))
        ctx.log("Logolu QR kod SVG olarak değil PNG olarak kaydedildi.")
        out.unlink()
    else:
        save_code(img, svg, out, p["format"])
    ctx.text = "QR içeriği:\n" + data


# ------------------------------------------------------------------ single barcode
@tool(id="barcode_create", name="Barkod Oluştur (EAN-13, Code128…)", category="barcode", files="none",
      desc="EAN-13, EAN-8, UPC-A, Code128 barkod ve Data Matrix üretin. EAN kontrol hanesi otomatik hesaplanır.",
      requires=["pillow"], optional=["datamatrix"], keywords="barkod barcode ean13 ean code128 upc datamatrix",
      params=[P("kind", "Barkod türü", "select", default="ean13", options=KINDS[1:]),
              P("value", "Değer", required=True, default="869000000001",
                help="EAN-13 için 12 hane yazarsanız 13. hane (kontrol) otomatik eklenir."),
              P("height", "Çubuk yüksekliği", "int", default=60, min=10, max=300, show_if={"kind": ["ean13", "ean8", "upca", "code128"]}),
              P("show_text", "Altına numarayı yaz", "checkbox", default=True, show_if={"kind": ["ean13", "ean8", "upca", "code128"]}),
              *STYLE_PARAMS[:1],
              P("module", "Modül boyutu (px)", "int", default=4, min=1, max=40),
              *STYLE_PARAMS[2:]])
def barcode_create(ctx):
    p = ctx.p
    img, svg, text = make_code(p["kind"], p["value"], _opts(p))
    save_code(img, svg, ctx.out(f"{safe_name(text)}_{p['kind']}.{p['format']}"), p["format"])
    ctx.text = f"Kodlanan değer: {text}"


# ------------------------------------------------------------------ batch
BATCH_PARAMS = [
    P("kind", "Kod türü", "select", default="code128", options=KINDS),
    P("format", "Dosya formatı", "select", options=[("png", "PNG"), ("svg", "SVG"), ("jpg", "JPG")]),
    P("module", "Modül boyutu (px)", "int", default=4, min=1, max=40),
    P("height", "Çubuk yüksekliği", "int", default=60, min=10, max=300),
    P("show_text", "Numarayı yaz", "checkbox", default=True),
    P("labels", "Etiket sayfası PDF'i de oluştur", "checkbox", default=True),
    P("cols", "Etiket sütun sayısı", "int", default=3, min=1, max=10, show_if={"labels": [True]}),
    P("rows", "Etiket satır sayısı", "int", default=8, min=1, max=30, show_if={"labels": [True]}),
    P("page", "Sayfa", "select", options=[("A4", "A4"), ("A5", "A5"), ("Letter", "Letter")], show_if={"labels": [True]}),
    P("skip_bad", "Hatalı satırları atla (durma)", "checkbox", default=True),
]


def _batch(ctx, rows):
    """rows: [(value, label, file name)]"""
    p = ctx.p
    opts = _opts(p)
    opts.update(fg="#000000", bg="#ffffff")
    items, bad, used = [], [], set()
    for k, (val, cap, fname) in enumerate(rows):
        ctx.check()
        if k % 10 == 0:
            ctx.progress(k * 90 / max(len(rows), 1), f"Üretiliyor {k + 1}/{len(rows)}")
        try:
            img, svg, text = make_code(p["kind"], val, opts)
        except ToolError as e:
            if p["skip_bad"]:
                bad.append(f"Satır {k + 1}: {e}")
                continue
            raise ToolError(f"Satır {k + 1}: {e}")
        base = safe_name(fname or text)[:80]
        nm = base
        i = 2
        while nm in used:
            nm = f"{base}_{i}"
            i += 1
        used.add(nm)
        save_code(img, svg, ctx.out_in("barkodlar", f"{nm}.{p['format']}"), p["format"])
        items.append((img, cap if cap is not None else ("" if p["kind"] in ("ean13", "ean8", "upca") else "")))
    if p["labels"] and items:
        ctx.progress(92, "Etiket sayfası hazırlanıyor")
        label_sheet(items, ctx.out("etiket_sayfasi.pdf"), p["cols"], p["rows"], p["page"])
    ctx.log(f"{len(items)} kod üretildi." + (f" {len(bad)} satır atlandı:" if bad else ""))
    for b in bad[:50]:
        ctx.log("  • " + b)


@tool(id="barcode_batch", name="Toplu Barkod / QR Üret", category="barcode", files="none",
      desc="Liste halinde girdiğiniz yüzlerce değer için tek seferde barkod/QR üretin, A4 etiket sayfası alın.",
      requires=["pillow", "reportlab"], keywords="toplu barkod bulk batch etiket",
      params=[P("values", "Değerler (her satıra bir tane)", "textarea", rows=10, required=True,
                placeholder="8690000000017\n8690000000024\nveya: DEĞER;Etiket yazısı",
                help="İsterseniz 'değer;etiket yazısı' biçiminde yazın; etiket yazısı etiketin altına basılır."),
              *BATCH_PARAMS])
def barcode_batch(ctx):
    rows = []
    for line in lines_of(ctx.p["values"]):
        parts = [x.strip() for x in re.split(r"[;\t]", line, 1)]
        rows.append((parts[0], parts[1] if len(parts) > 1 else None, None))
    if not rows:
        raise ToolError("En az bir değer girin.")
    _batch(ctx, rows)


@tool(id="barcode_excel", name="Excel'den Barkod Üret", category="barcode", also=["excel"], files="single",
      accept=TABLE_EXT, desc="Excel/CSV'deki bir sütundan toplu barkod/QR üretin; ürün adlarını etiket altına yazdırın.",
      requires=["pillow", "reportlab", "pandas"], keywords="excel barkod xlsx csv toplu etiket urun",
      params=[P("sheet", "Çalışma sayfası", "sheet"),
              P("column", "Kod sütunu", "column", required=True),
              P("label_col", "Etiket yazısı sütunu (isteğe bağlı)", "column"),
              P("name_col", "Dosya adı sütunu (isteğe bağlı)", "column"),
              *BATCH_PARAMS])
def barcode_excel(ctx):
    p = ctx.p
    df = read_table(ctx.files[0], sheet=p["sheet"] or 0)
    col = resolve_column(df, p["column"])
    lab = resolve_column(df, p["label_col"]) if p["label_col"] else None
    nam = resolve_column(df, p["name_col"]) if p["name_col"] else None
    rows = []
    for _, r in df.iterrows():
        v = r[col]
        if v is None or str(v).strip() in ("", "nan", "None"):
            continue
        v = str(v).strip()
        if re.fullmatch(r"\d+\.0", v):
            v = v[:-2]
        rows.append((v, str(r[lab]) if lab is not None and str(r[lab]) != "nan" else None,
                     str(r[nam]) if nam is not None else None))
    if not rows:
        raise ToolError("Seçilen sütunda değer bulunamadı.")
    _batch(ctx, rows)


@tool(id="ean_tools", name="EAN Kontrol Hanesi / Seri Üret", category="barcode", files="none", live=True, output="text",
      desc="EAN-13/EAN-8 numaralarını doğrulayın, kontrol hanesini hesaplayın veya firma önekinizle sıralı EAN listesi üretin.",
      keywords="ean check digit kontrol hanesi dogrula gs1 seri",
      params=[P("mode", "İşlem", "select", options=[("check", "Doğrula / kontrol hanesi hesapla"),
                                                    ("gen", "Sıralı EAN-13 üret")]),
              P("codes", "Numaralar (her satıra bir)", "textarea", rows=6, default="869123456789\n8691234567895",
                show_if={"mode": ["check"]}),
              P("prefix", "Önek (ülke + firma kodu)", default="869123456", show_if={"mode": ["gen"]}),
              P("start", "Başlangıç ürün numarası", "int", default=1, min=0, show_if={"mode": ["gen"]}),
              P("count", "Adet", "int", default=20, min=1, max=10000, show_if={"mode": ["gen"]})])
def ean_tools(ctx):
    p = ctx.p
    out = []
    if p["mode"] == "check":
        for c in lines_of(p["codes"]):
            d = re.sub(r"\D", "", c)
            if len(d) in (7, 11, 12):
                out.append(f"{d}{ean_check(d)}   ← kontrol hanesi: {ean_check(d)}")
            elif len(d) in (8, 12, 13, 14):
                ok = int(d[-1]) == ean_check(d[:-1])
                out.append(f"{d}   {'✓ GEÇERLİ' if ok else '✗ HATALI (doğrusu ' + d[:-1] + str(ean_check(d[:-1])) + ')'}")
            else:
                out.append(f"{c}   ✗ uzunluk geçersiz ({len(d)} hane)")
    else:
        pre = re.sub(r"\D", "", p["prefix"])
        free = 12 - len(pre)
        if free < 1:
            raise ToolError("Önek en fazla 11 haneli olabilir.")
        if p["start"] + p["count"] - 1 >= 10 ** free:
            raise ToolError(f"Bu önekle en fazla {10 ** free} ürün numarası üretilebilir.")
        for n in range(p["start"], p["start"] + p["count"]):
            base = pre + str(n).zfill(free)
            out.append(base + str(ean_check(base)))
    ctx.text = "\n".join(out)
