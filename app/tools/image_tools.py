"""Image tools (Pillow + OpenCV)."""
from __future__ import annotations

import io
from pathlib import Path

from ..core.jobs import resolve_ref
from ..core.registry import P, tool
from ..core.utils import ToolError, pil_font
from ._common import IMG_EXT

try:  # iPhone HEIC support (if available)
    from pillow_heif import register_heif_opener
    register_heif_opener()
except Exception:
    pass

FORMATS = [("jpg", "JPG"), ("png", "PNG"), ("webp", "WEBP"), ("avif", "AVIF"), ("bmp", "BMP"), ("tiff", "TIFF"),
           ("gif", "GIF"), ("ico", "ICO (ikon)"), ("pdf", "PDF")]
PIL_FMT = {"jpg": "JPEG", "jpeg": "JPEG", "png": "PNG", "webp": "WEBP", "avif": "AVIF", "bmp": "BMP", "tiff": "TIFF",
           "tif": "TIFF", "gif": "GIF", "ico": "ICO", "pdf": "PDF"}


def open_image(f: Path):
    from PIL import Image, ImageOps
    try:
        im = Image.open(f)
        im.load()
    except Exception as e:
        if f.suffix.lower() == ".heic":
            raise ToolError("HEIC dosyaları için 'pillow-heif' paketi gerekli.")
        raise ToolError(f"{f.name} bir görsel olarak açılamadı: {e}")
    exif = im.info.get("exif")
    icc = im.info.get("icc_profile")
    try:
        im = ImageOps.exif_transpose(im)
    except Exception:
        pass
    im.info["_exif"], im.info["_icc"] = exif, icc
    return im


def flatten(im, bg="#ffffff"):
    from PIL import Image
    if im.mode in ("RGBA", "LA", "PA") or (im.mode == "P" and "transparency" in im.info):
        im = im.convert("RGBA")
        base = Image.new("RGB", im.size, bg)
        base.paste(im, mask=im.split()[-1])
        return base
    return im.convert("RGB") if im.mode != "RGB" else im


def has_alpha(im):
    return im.mode in ("RGBA", "LA", "PA") or (im.mode == "P" and "transparency" in im.info)


def save_image(im, path: Path, fmt: str, quality: int = 85, bg: str = "#ffffff", keep_meta: bool = False,
               lossy_png: bool = False):
    fmt = fmt.lower()
    pf = PIL_FMT.get(fmt)
    if not pf:
        raise ToolError(f"Desteklenmeyen format: {fmt}")
    kw = {}
    if keep_meta:
        if im.info.get("_exif"):
            kw["exif"] = im.info["_exif"]
        if im.info.get("_icc"):
            kw["icc_profile"] = im.info["_icc"]
    elif im.info.get("_icc") and fmt in ("jpg", "jpeg", "webp", "png", "avif"):
        kw["icc_profile"] = im.info["_icc"]   # keep the color profile (no color shift)
    if pf == "JPEG":
        im = flatten(im, bg)
        im.save(path, "JPEG", quality=quality, optimize=True, progressive=True, subsampling="4:2:0" if quality < 90 else 0, **kw)
    elif pf == "PNG":
        if lossy_png:
            im = quantize(im)
        elif im.mode not in ("RGB", "RGBA", "L", "LA", "P", "1"):
            im = im.convert("RGBA" if has_alpha(im) else "RGB")
        im.save(path, "PNG", optimize=True, **kw)
    elif pf == "WEBP":
        if im.mode not in ("RGB", "RGBA"):
            im = im.convert("RGBA" if has_alpha(im) else "RGB")
        im.save(path, "WEBP", quality=quality, method=6, **kw)
    elif pf == "AVIF":
        if im.mode not in ("RGB", "RGBA"):
            im = im.convert("RGBA" if has_alpha(im) else "RGB")
        try:
            im.save(path, "AVIF", quality=quality, speed=6, **kw)
        except (KeyError, OSError, ValueError) as e:
            try:
                import pillow_avif  # noqa
                im.save(path, "AVIF", quality=quality, **kw)
            except ImportError:
                raise ToolError(f"AVIF kaydetme desteklenmiyor (Pillow 11.3+ gerekir): {e}")
    elif pf == "ICO":
        im = im.convert("RGBA")
        sizes = [s for s in [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
                 if s[0] <= max(im.size)]
        im.save(path, "ICO", sizes=sizes or [(16, 16)])
    elif pf == "GIF":
        im.convert("RGBA").save(path, "GIF") if has_alpha(im) else im.convert("RGB").save(path, "GIF")
    elif pf == "BMP":
        flatten(im, bg).save(path, "BMP")
    elif pf == "TIFF":
        im.save(path, "TIFF", compression="tiff_lzw")
    elif pf == "PDF":
        flatten(im, bg).save(path, "PDF", resolution=150.0)


def quantize(im, colors=256):
    """TinyPNG-style lossy PNG: reduces the number of colors, keeps transparency."""
    from PIL import Image
    if im.mode not in ("RGBA", "RGB"):
        im = im.convert("RGBA" if has_alpha(im) else "RGB")
    try:
        return im.quantize(colors=colors, method=Image.Quantize.LIBIMAGEQUANT, dither=Image.Dither.FLOYDSTEINBERG)
    except Exception:
        if im.mode == "RGBA":
            return im.quantize(colors=colors, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.FLOYDSTEINBERG)
        return im.quantize(colors=colors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.FLOYDSTEINBERG)


def out_fmt(f: Path, choice: str) -> str:
    if choice in ("", "same", "keep"):
        e = f.suffix.lower().lstrip(".")
        return {"jpeg": "jpg", "jfif": "jpg", "tif": "tiff", "heic": "jpg"}.get(e, e if e in PIL_FMT else "png")
    return choice


# ------------------------------------------------------------------ convert
@tool(id="img_convert", name="Görsel Dönüştür", category="image", files="multi", accept=IMG_EXT,
      desc="JPG, PNG, WEBP, AVIF, BMP, TIFF, GIF, ICO ve PDF formatları arasında toplu dönüşüm.",
      requires=["pillow"], optional=["avif"], keywords="convert donustur webp avif png jpg heic",
      params=[P("format", "Hedef format", "select", default="webp", options=FORMATS),
              P("quality", "Kalite", "range", default=85, min=10, max=100,
                show_if={"format": ["jpg", "webp", "avif"]}),
              P("bg", "Saydam alan rengi (JPG/BMP/PDF için)", "color", default="#ffffff",
                show_if={"format": ["jpg", "bmp", "pdf"]}),
              P("keep_meta", "EXIF bilgilerini koru", "checkbox")])
def img_convert(ctx):
    fmt = ctx.p["format"]
    for i, f in ctx.iter(ctx.files, "Dönüştürülüyor"):
        im = open_image(f)
        save_image(im, ctx.out(f"{f.stem}.{fmt}", src=f), fmt, int(ctx.p["quality"]), ctx.p["bg"], ctx.p["keep_meta"])


# ------------------------------------------------------------------ compress
@tool(id="img_compress", name="Görsel Sıkıştır", category="image", files="multi", accept=IMG_EXT,
      desc="TinyPNG benzeri akıllı sıkıştırma: görünür kalite kaybı olmadan boyutu %50-80 küçültün.",
      requires=["pillow"], keywords="compress kucult optimize tinypng tinyjpg",
      params=[P("level", "Seviye", "select", default="balanced", options=[
                  ("high", "Yüksek kalite"), ("balanced", "Dengeli (önerilen)"), ("small", "En küçük boyut"),
                  ("custom", "Özel")]),
              P("quality", "Kalite", "range", default=75, min=10, max=100, show_if={"level": ["custom"]}),
              P("format", "Çıktı formatı", "select", options=[("same", "Aynı format"), ("webp", "WEBP (en küçük)"),
                                                              ("jpg", "JPG"), ("avif", "AVIF")]),
              P("max_side", "En uzun kenar sınırı (px, 0 = değiştirme)", "int", default=0, min=0),
              P("keep_meta", "EXIF bilgilerini koru", "checkbox")])
def img_compress(ctx):
    from PIL import Image
    q = {"high": 85, "balanced": 75, "small": 58}.get(ctx.p["level"], int(ctx.p["quality"]))
    lossy_png = ctx.p["level"] != "high"
    for i, f in ctx.iter(ctx.files, "Sıkıştırılıyor"):
        im = open_image(f)
        ms = ctx.p["max_side"]
        if ms and max(im.size) > ms:
            im.thumbnail((ms, ms), Image.LANCZOS)
        fmt = out_fmt(f, ctx.p["format"])
        out = ctx.out(f"{f.stem}.{fmt}", src=f)
        if fmt == "gif":
            im.save(out, "GIF", optimize=True)
        else:
            save_image(im, out, fmt, q, keep_meta=ctx.p["keep_meta"], lossy_png=lossy_png)
        if fmt == out_fmt(f, "same") and out.stat().st_size >= f.stat().st_size:
            out.write_bytes(f.read_bytes())
            ctx.log(f"{f.name}: zaten iyi sıkıştırılmış, orijinal korundu.")


# ------------------------------------------------------------------ resize
@tool(id="img_resize", name="Görsel Boyutlandır", category="image", files="multi", accept=IMG_EXT,
      desc="Görselleri piksel veya yüzde olarak toplu yeniden boyutlandırın; oran korunur.",
      requires=["pillow"], keywords="resize boyut olcek kucult buyut",
      params=[P("mode", "Yöntem", "select", options=[("percent", "Yüzde"), ("width", "Genişliğe göre"),
                                                     ("height", "Yüksekliğe göre"), ("box", "Kutuya sığdır (en x boy)"),
                                                     ("fill", "Kutuyu doldur ve kırp"), ("pad", "Kutuya sığdır + kenar boşluğu"),
                                                     ("exact", "Tam boyut (oran bozulur)")]),
              P("percent", "Yüzde", "int", default=50, min=1, max=1000, show_if={"mode": ["percent"]}),
              P("width", "Genişlik (px)", "int", default=1200, min=1,
                show_if={"mode": ["width", "box", "fill", "pad", "exact"]}),
              P("height", "Yükseklik (px)", "int", default=1200, min=1,
                show_if={"mode": ["height", "box", "fill", "pad", "exact"]}),
              P("pad_color", "Kenar rengi", "color", default="#ffffff", show_if={"mode": ["pad"]}),
              P("upscale", "Küçük görselleri büyütmeye izin ver", "checkbox", default=False),
              P("format", "Çıktı formatı", "select", options=[("same", "Aynı")] + FORMATS[:4]),
              P("quality", "Kalite", "range", default=90, min=10, max=100)])
def img_resize(ctx):
    from PIL import Image, ImageOps
    p = ctx.p
    for i, f in ctx.iter(ctx.files, "Boyutlandırılıyor"):
        im = open_image(f)
        w, h = im.size
        W, H = p["width"], p["height"]
        m = p["mode"]
        if m == "percent":
            nw, nh = max(1, round(w * p["percent"] / 100)), max(1, round(h * p["percent"] / 100))
            res = im.resize((nw, nh), Image.LANCZOS)
        elif m == "width":
            nw = W if (p["upscale"] or W < w) else w
            res = im.resize((nw, max(1, round(h * nw / w))), Image.LANCZOS)
        elif m == "height":
            nh = H if (p["upscale"] or H < h) else h
            res = im.resize((max(1, round(w * nh / h)), nh), Image.LANCZOS)
        elif m == "box":
            s = min(W / w, H / h)
            if s > 1 and not p["upscale"]:
                s = 1
            res = im.resize((max(1, round(w * s)), max(1, round(h * s))), Image.LANCZOS)
        elif m == "fill":
            res = ImageOps.fit(im, (W, H), Image.LANCZOS)
        elif m == "pad":
            src = im.convert("RGBA") if has_alpha(im) else im.convert("RGB")
            res = ImageOps.pad(src, (W, H), Image.LANCZOS, color=p["pad_color"])
        else:
            res = im.resize((W, H), Image.LANCZOS)
        res.info.update({k: v for k, v in im.info.items() if k.startswith("_")})
        fmt = out_fmt(f, p["format"])
        save_image(res, ctx.out(f"{f.stem}_{res.width}x{res.height}.{fmt}", src=f), fmt, int(p["quality"]))


# ------------------------------------------------------------------ crop / rotate
@tool(id="img_rotate", name="Döndür / Çevir / Kırp", category="image", files="multi", accept=IMG_EXT,
      desc="Görselleri döndürün, aynalayın veya sosyal medya oranlarına göre ortadan kırpın.",
      requires=["pillow"], keywords="rotate flip crop dondur kirp ayna instagram",
      params=[P("rotate", "Döndür", "select", options=[("0", "Döndürme"), ("90", "90° sağa"), ("180", "180°"),
                                                       ("270", "90° sola"), ("custom", "Özel açı")]),
              P("angle", "Açı (derece, saat yönü)", "number", default=15, show_if={"rotate": ["custom"]}),
              P("flip", "Aynala", "select", options=[("none", "Yok"), ("h", "Yatay"), ("v", "Dikey")]),
              P("crop", "Oran kırpma", "select", options=[("none", "Kırpma"), ("1:1", "1:1 Kare (Instagram)"),
                                                          ("4:5", "4:5 Instagram dikey"), ("9:16", "9:16 Story/Reels"),
                                                          ("16:9", "16:9 YouTube"), ("4:3", "4:3"), ("3:2", "3:2"),
                                                          ("trim", "Kenardaki boşlukları otomatik kırp")]),
              P("format", "Çıktı formatı", "select", options=[("same", "Aynı")] + FORMATS[:4])])
def img_rotate(ctx):
    from PIL import Image, ImageChops, ImageOps
    p = ctx.p
    for i, f in ctx.iter(ctx.files, "İşleniyor"):
        im = open_image(f)
        meta = {k: v for k, v in im.info.items() if k.startswith("_")}
        r = p["rotate"]
        if r == "custom":
            fill = (0, 0, 0, 0) if has_alpha(im) or out_fmt(f, p["format"]) in ("png", "webp") else "white"
            if fill != "white":
                im = im.convert("RGBA")
            im = im.rotate(-float(p["angle"]), Image.BICUBIC, expand=True, fillcolor=fill)
        elif r != "0":
            im = im.rotate(-int(r), expand=True)
        if p["flip"] == "h":
            im = ImageOps.mirror(im)
        elif p["flip"] == "v":
            im = ImageOps.flip(im)
        c = p["crop"]
        if c == "trim":
            rgb = flatten(im, "#ffffff")
            bg = Image.new("RGB", rgb.size, rgb.getpixel((0, 0)))
            diff = ImageChops.difference(rgb, bg).convert("L").point(lambda v: 255 if v > 18 else 0)
            box = diff.getbbox()
            if box:
                im = im.crop(box)
        elif c != "none":
            a, b = map(int, c.split(":"))
            w, h = im.size
            if w / h > a / b:
                nw = round(h * a / b)
                im = im.crop(((w - nw) // 2, 0, (w - nw) // 2 + nw, h))
            else:
                nh = round(w * b / a)
                im = im.crop((0, (h - nh) // 2, w, (h - nh) // 2 + nh))
        im.info.update(meta)
        fmt = out_fmt(f, p["format"])
        save_image(im, ctx.out(f"{f.stem}_duzenli.{fmt}", src=f), fmt, 92)


# ------------------------------------------------------------------ remove background
_rembg_sessions = {}


@tool(id="img_rembg", name="Arka Plan Kaldır", category="image", files="multi", accept=IMG_EXT,
      desc="Yapay zekâ ile ürün ve portre fotoğraflarının arka planını otomatik kaldırın.",
      requires=["rembg", "pillow"], keywords="remove background arka plan sil dekupe transparent",
      note="İlk kullanımda yapay zekâ modeli (~170 MB) bir kez indirilir (internet gerekir), sonra tamamen çevrimdışı çalışır.",
      params=[P("model", "Model", "select", options=[("isnet-general-use", "Genel (en iyi kalite)"),
                                                     ("u2net", "U2Net (dengeli)"), ("u2netp", "Hızlı (hafif)"),
                                                     ("u2net_human_seg", "İnsan / portre")]),
              P("bg", "Arka plan", "select", options=[("transparent", "Saydam (PNG)"), ("color", "Düz renk")]),
              P("color", "Arka plan rengi", "color", default="#ffffff", show_if={"bg": ["color"]}),
              P("matting", "Kenar iyileştirme (saç vb., yavaş)", "checkbox"),
              P("crop", "Nesneye göre kırp", "checkbox")])
def img_rembg(ctx):
    import os
    from PIL import Image
    from ..core.utils import MODELS
    os.environ.setdefault("U2NET_HOME", str(MODELS / "rembg"))
    try:
        from rembg import new_session, remove
    except ImportError:
        raise ToolError("Arka plan kaldırma modülü (rembg) kurulu değil. Ayarlar sayfasından kurun.")
    model = ctx.p["model"]
    ctx.progress(2, "Model yükleniyor (ilk seferde indirilir)...")
    try:
        sess = _rembg_sessions.get(model) or new_session(model)
    except Exception as e:
        raise ToolError(f"Model yüklenemedi (ilk kullanımda internet gerekir): {e}")
    _rembg_sessions[model] = sess
    for i, f in ctx.iter(ctx.files, "Arka plan kaldırılıyor"):
        im = open_image(f).convert("RGBA")
        res = remove(im, session=sess, alpha_matting=ctx.p["matting"])
        if not isinstance(res, Image.Image):
            res = Image.open(io.BytesIO(res))
        if ctx.p["crop"]:
            box = res.getchannel("A").getbbox()
            if box:
                res = res.crop(box)
        if ctx.p["bg"] == "color":
            base = Image.new("RGB", res.size, ctx.p["color"])
            base.paste(res, mask=res.getchannel("A"))
            base.save(ctx.out(f"{f.stem}_arkaplansiz.jpg", src=f), "JPEG", quality=95)
        else:
            res.save(ctx.out(f"{f.stem}_arkaplansiz.png", src=f), "PNG", optimize=True)


# ------------------------------------------------------------------ enhance
@tool(id="img_enhance", name="Kalite İyileştir / Büyüt", category="image", files="multi", accept=IMG_EXT,
      desc="Görseli 2x/4x büyütün, gürültüyü azaltın, netleştirin, kontrast ve renkleri otomatik düzeltin.",
      requires=["cv2", "numpy", "pillow"], keywords="enhance upscale iyilestir netlestir buyut sharpen denoise",
      note="Klasik görüntü işleme yöntemleri kullanılır (internet ve GPU gerekmez).",
      params=[P("scale", "Büyütme", "select", default="2", options=[("1", "Büyütme yok"), ("2", "2x"), ("3", "3x"), ("4", "4x")]),
              P("denoise", "Gürültü azaltma", "select", default="low", options=[("off", "Kapalı"), ("low", "Hafif"),
                                                                                ("mid", "Orta"), ("high", "Güçlü")]),
              P("sharpen", "Netleştirme", "range", default=60, min=0, max=200),
              P("contrast", "Otomatik kontrast (CLAHE)", "checkbox", default=True),
              P("wb", "Otomatik beyaz dengesi", "checkbox"),
              P("saturation", "Renk doygunluğu (%)", "range", default=110, min=50, max=200),
              P("format", "Çıktı formatı", "select", options=[("same", "Aynı"), ("png", "PNG"), ("jpg", "JPG"), ("webp", "WEBP")])])
def img_enhance(ctx):
    import cv2
    import numpy as np
    from PIL import Image
    p = ctx.p
    for i, f in ctx.iter(ctx.files, "İyileştiriliyor"):
        src = open_image(f)
        alpha = src.getchannel("A") if has_alpha(src) else None
        img = cv2.cvtColor(np.array(src.convert("RGB")), cv2.COLOR_RGB2BGR)
        dn = {"low": (3, 3), "mid": (6, 6), "high": (10, 10)}.get(p["denoise"])
        if dn:
            img = cv2.fastNlMeansDenoisingColored(img, None, dn[0], dn[1], 7, 21)
        s = int(p["scale"])
        if s > 1:
            img = cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_LANCZOS4)
            if alpha is not None:
                alpha = alpha.resize((img.shape[1], img.shape[0]), Image.LANCZOS)
        if p["wb"]:
            res = img.astype(np.float32)
            means = res.reshape(-1, 3).mean(0)
            res *= means.mean() / np.maximum(means, 1)
            img = np.clip(res, 0, 255).astype(np.uint8)
        if p["contrast"]:
            lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
            l, a, b = cv2.split(lab)
            l = cv2.createCLAHE(clipLimit=1.8, tileGridSize=(8, 8)).apply(l)
            img = cv2.cvtColor(cv2.merge((l, a, b)), cv2.COLOR_LAB2BGR)
        sat = p["saturation"] / 100
        if abs(sat - 1) > 0.01:
            hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV).astype(np.float32)
            hsv[..., 1] = np.clip(hsv[..., 1] * sat, 0, 255)
            img = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)
        amt = p["sharpen"] / 100
        if amt > 0:
            sigma = 1.0 + 0.4 * (s - 1)
            blur = cv2.GaussianBlur(img, (0, 0), sigma)
            img = cv2.addWeighted(img, 1 + amt, blur, -amt, 0)
        out = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
        if alpha is not None:
            out.putalpha(alpha)
        out.info["_icc"] = src.info.get("_icc")
        fmt = out_fmt(f, p["format"])
        save_image(out, ctx.out(f"{f.stem}_iyilestirilmis.{fmt}", src=f), fmt, 95)


# ------------------------------------------------------------------ watermark
@tool(id="img_watermark", name="Görsele Filigran / Logo", category="image", files="multi", accept=IMG_EXT,
      desc="Ürün fotoğraflarına toplu olarak yazı veya logo filigranı ekleyin.", requires=["pillow"],
      keywords="watermark logo filigran damga marka",
      params=[P("kind", "Filigran türü", "select", options=[("text", "Yazı"), ("logo", "Logo görseli")]),
              P("text", "Yazı", default="www.ornekfirma.com.tr", show_if={"kind": ["text"]}),
              P("logo", "Logo dosyası (PNG önerilir)", "file", accept=IMG_EXT, show_if={"kind": ["logo"]}),
              P("pos", "Konum", "select", default="br", options=[("br", "Sağ alt"), ("bl", "Sol alt"), ("tr", "Sağ üst"),
                                                                  ("tl", "Sol üst"), ("c", "Orta"), ("tile", "Döşeme")]),
              P("size", "Boyut (görsel genişliğinin %'si)", "range", default=25, min=3, max=90),
              P("opacity", "Opaklık (%)", "range", default=60, min=5, max=100),
              P("color", "Yazı rengi", "color", default="#ffffff", show_if={"kind": ["text"]}),
              P("shadow", "Yazı gölgesi", "checkbox", default=True, show_if={"kind": ["text"]}),
              P("format", "Çıktı formatı", "select", options=[("same", "Aynı")] + FORMATS[:4])])
def img_watermark(ctx):
    from PIL import Image, ImageDraw
    p = ctx.p
    logo = None
    if p["kind"] == "logo":
        if not p["logo"]:
            raise ToolError("Logo dosyası seçin.")
        logo = open_image(resolve_ref(p["logo"])).convert("RGBA")
    elif not p["text"].strip():
        raise ToolError("Filigran yazısı girin.")
    for i, f in ctx.iter(ctx.files, "Filigran ekleniyor"):
        im = open_image(f)
        meta = {k: v for k, v in im.info.items() if k.startswith("_")}
        base = im.convert("RGBA")
        W, H = base.size
        target_w = max(10, int(W * p["size"] / 100))
        if logo is not None:
            mark = logo.resize((target_w, max(1, round(logo.height * target_w / logo.width))), Image.LANCZOS)
        else:
            fs = 10
            font = pil_font(fs, True)
            while True:
                bb = font.getbbox(p["text"])
                if bb[2] - bb[0] >= target_w or fs > 1000:
                    break
                fs = int(fs * 1.15) + 1
                font = pil_font(fs, True)
            bb = font.getbbox(p["text"])
            pad = max(2, fs // 12)
            mark = Image.new("RGBA", (bb[2] - bb[0] + pad * 3, bb[3] - bb[1] + pad * 3), (0, 0, 0, 0))
            d = ImageDraw.Draw(mark)
            if p["shadow"]:
                d.text((pad - bb[0] + pad // 2 + 1, pad - bb[1] + pad // 2 + 1), p["text"], font=font, fill=(0, 0, 0, 160))
            d.text((pad - bb[0], pad - bb[1]), p["text"], font=font, fill=p["color"])
        a = mark.getchannel("A").point(lambda v: int(v * p["opacity"] / 100))
        mark.putalpha(a)
        layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
        m = int(min(W, H) * 0.03)
        mw, mh = mark.size
        pos = p["pos"]
        if pos == "tile":
            for row, y in enumerate(range(m, H, mh * 3)):
                for x in range(m + (row % 2) * int(mw * 0.8), W, int(mw * 1.6)):
                    tmp = mark.crop((0, 0, min(mw, W - x), min(mh, H - y)))
                    layer.alpha_composite(tmp, (x, y))
        else:
            xy = {"br": (W - mw - m, H - mh - m), "bl": (m, H - mh - m), "tr": (W - mw - m, m), "tl": (m, m),
                  "c": ((W - mw) // 2, (H - mh) // 2)}[pos]
            layer.alpha_composite(mark, (max(0, xy[0]), max(0, xy[1])))
        res = Image.alpha_composite(base, layer)
        if not has_alpha(im):
            res = res.convert("RGB")
        res.info.update(meta)
        fmt = out_fmt(f, p["format"])
        save_image(res, ctx.out(f"{f.stem}_filigranli.{fmt}", src=f), fmt, 92)


# ------------------------------------------------------------------ info
@tool(id="img_info", name="Görsel Bilgisi / EXIF", category="image", files="multi", accept=IMG_EXT, output="text",
      desc="Boyut, format, renk modu, DPI ve EXIF (kamera, tarih, GPS) bilgilerini görün.", requires=["pillow"],
      keywords="exif metadata bilgi info")
def img_info(ctx):
    from PIL import ExifTags, Image
    for f in ctx.files:
        with Image.open(f) as im:
            ctx.log(f"■ {f.name}")
            ctx.log(f"  Boyut: {im.width} x {im.height} px  |  Format: {im.format}  |  Mod: {im.mode}  |  "
                    f"Dosya: {f.stat().st_size / 1024:.1f} KB")
            if im.info.get("dpi"):
                ctx.log(f"  DPI: {tuple(round(x) for x in im.info['dpi'])}")
            ex = im.getexif()
            for k, v in ex.items():
                name = ExifTags.TAGS.get(k, k)
                if isinstance(v, bytes):
                    continue
                ctx.log(f"  {name}: {v}")
            try:
                gps = ex.get_ifd(0x8825)
                if gps:
                    def deg(x):
                        return float(x[0]) + float(x[1]) / 60 + float(x[2]) / 3600
                    lat, lon = deg(gps[2]), deg(gps[4])
                    if gps.get(1) == "S":
                        lat = -lat
                    if gps.get(3) == "W":
                        lon = -lon
                    ctx.log(f"  GPS: {lat:.6f}, {lon:.6f}")
            except Exception:
                pass
            ctx.log("")
