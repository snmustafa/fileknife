"""Tool registry.

To add a tool, put a .py file under app/tools/ and define a function with the @tool(...) decorator;
the panel lists it and builds its form automatically.
"""
from __future__ import annotations

import importlib
import importlib.util
import pkgutil
import time
from dataclasses import dataclass, field
from typing import Callable

from . import utils

CATEGORIES = [
    {"id": "convert", "name": "Dönüştürücüler", "icon": "convert", "color": "#2563eb"},
    {"id": "pdf", "name": "PDF Araçları", "icon": "pdf", "color": "#e5484d"},
    {"id": "image", "name": "Görsel", "icon": "image", "color": "#2f80ed"},
    {"id": "video", "name": "Video", "icon": "video", "color": "#8e4ec6"},
    {"id": "audio", "name": "Ses", "icon": "audio", "color": "#e5732e"},
    {"id": "barcode", "name": "QR ve Barkod", "icon": "qr", "color": "#1f2937"},
    {"id": "excel", "name": "Excel / CSV", "icon": "table", "color": "#18a058"},
    {"id": "dev", "name": "Yazılım Araçları", "icon": "code", "color": "#0e7490"},
    {"id": "seo", "name": "SEO / Web", "icon": "globe", "color": "#0891b2"},
    {"id": "files", "name": "Dosya Yönetimi", "icon": "folder", "color": "#ca8a04"},
    {"id": "extra", "name": "Ekstra", "icon": "sparkle", "color": "#db2777"},
]


# ------------------------------------------------------------------ dependencies
def _mod(name):
    return lambda: importlib.util.find_spec(name) is not None


def _avif():
    try:
        from PIL import features
        if features.check("avif"):
            return True
    except Exception:
        pass
    return importlib.util.find_spec("pillow_avif") is not None


DEPS = {
    # kind: pip -> installable from the panel; exe -> external program
    "pypdf": {"label": "pypdf", "kind": "pip", "pip": "pypdf", "check": _mod("pypdf")},
    "pikepdf": {"label": "pikepdf", "kind": "pip", "pip": "pikepdf", "check": _mod("pikepdf")},
    "pdfium": {"label": "pypdfium2 (PDF görüntüleme)", "kind": "pip", "pip": "pypdfium2", "check": _mod("pypdfium2")},
    "pdfplumber": {"label": "pdfplumber", "kind": "pip", "pip": "pdfplumber", "check": _mod("pdfplumber")},
    "pdf2docx": {"label": "pdf2docx (PDF→Word düzen korumalı)", "kind": "pip", "pip": "pdf2docx", "check": _mod("pdf2docx")},
    "reportlab": {"label": "reportlab", "kind": "pip", "pip": "reportlab", "check": _mod("reportlab")},
    "docx": {"label": "python-docx", "kind": "pip", "pip": "python-docx", "check": _mod("docx")},
    "pillow": {"label": "Pillow", "kind": "pip", "pip": "pillow", "check": _mod("PIL")},
    "avif": {"label": "AVIF desteği (Pillow ≥ 11.3)", "kind": "pip", "pip": "pillow>=11.3", "check": _avif},
    "cv2": {"label": "OpenCV", "kind": "pip", "pip": "opencv-python-headless", "check": _mod("cv2")},
    "numpy": {"label": "NumPy", "kind": "pip", "pip": "numpy", "check": _mod("numpy")},
    "pandas": {"label": "pandas", "kind": "pip", "pip": "pandas", "check": _mod("pandas")},
    "openpyxl": {"label": "openpyxl", "kind": "pip", "pip": "openpyxl", "check": _mod("openpyxl")},
    "xlrd": {"label": "xlrd (eski .xls)", "kind": "pip", "pip": "xlrd", "check": _mod("xlrd")},
    "segno": {"label": "segno (QR)", "kind": "pip", "pip": "segno", "check": _mod("segno")},
    "datamatrix": {"label": "ppf-datamatrix", "kind": "pip", "pip": "ppf-datamatrix", "check": _mod("ppf.datamatrix")},
    "lxml": {"label": "lxml", "kind": "pip", "pip": "lxml", "check": _mod("lxml")},
    "bs4": {"label": "BeautifulSoup", "kind": "pip", "pip": "beautifulsoup4", "check": _mod("bs4")},
    "requests": {"label": "requests", "kind": "pip", "pip": "requests", "check": _mod("requests")},
    "py7zr": {"label": "py7zr (7Z)", "kind": "pip", "pip": "py7zr", "check": _mod("py7zr")},
    "pyzipper": {"label": "pyzipper (şifreli ZIP)", "kind": "pip", "pip": "pyzipper", "check": _mod("pyzipper")},
    "rarfile": {"label": "rarfile", "kind": "pip", "pip": "rarfile", "check": _mod("rarfile")},
    "ffmpeg": {"label": "FFmpeg (imageio-ffmpeg ile gelir)", "kind": "pip", "pip": "imageio-ffmpeg",
               "check": lambda: bool(utils.ffmpeg_exe())},
    "ytdlp": {"label": "yt-dlp", "kind": "pip", "pip": "yt-dlp", "check": _mod("yt_dlp")},
    "pytesseract": {"label": "pytesseract", "kind": "pip", "pip": "pytesseract", "check": _mod("pytesseract")},
    "deep_translator": {"label": "deep-translator (çevrimiçi çeviri)", "kind": "pip", "pip": "deep-translator",
                        "check": _mod("deep_translator")},
    "heif": {"label": "pillow-heif (HEIC/iPhone fotoğrafları)", "kind": "pip", "pip": "pillow-heif", "check": _mod("pillow_heif")},
    "svglib": {"label": "svglib (SVG okuma)", "kind": "pip", "pip": "svglib", "check": _mod("svglib")},
    "brotli": {"label": "brotli (WOFF2 font)", "kind": "pip", "pip": "brotli", "check": _mod("brotli")},
    "pptx": {"label": "python-pptx (sunum)", "kind": "pip", "pip": "python-pptx", "check": _mod("pptx")},
    "mammoth": {"label": "mammoth (Word → HTML)", "kind": "pip", "pip": "mammoth", "check": _mod("mammoth")},
    "markdown": {"label": "Markdown", "kind": "pip", "pip": "markdown", "check": _mod("markdown")},
    "yaml": {"label": "PyYAML", "kind": "pip", "pip": "pyyaml", "check": _mod("yaml")},
    "odf": {"label": "odfpy (ODS/ODT)", "kind": "pip", "pip": "odfpy", "check": _mod("odf")},
    "vtracer": {"label": "vtracer (yüksek kaliteli PNG→SVG)", "kind": "pip", "pip": "vtracer", "check": _mod("vtracer"),
                "optional": True},
    # optional heavy modules
    "rembg": {"label": "rembg (arka plan kaldırma, ~200 MB)", "kind": "pip", "pip": "rembg[cpu]",
              "check": _mod("rembg"), "optional": True},
    "whisper": {"label": "faster-whisper (konuşmayı metne çevirme, ~300 MB)", "kind": "pip",
                "pip": "faster-whisper", "check": _mod("faster_whisper"), "optional": True},
    "argos": {"label": "Argos Translate (çevrimdışı çeviri, ~1-2 GB)", "kind": "pip", "pip": "argostranslate",
              "check": _mod("argostranslate"), "optional": True},
    # external programs
    "tesseract": {"label": "Tesseract OCR programı", "kind": "exe", "check": lambda: bool(utils.tesseract_exe()),
                  "url": "https://github.com/UB-Mannheim/tesseract/wiki",
                  "hint": "Windows kurulumunu indirin; kurarken 'Turkish' dil paketini işaretleyin."},
    "office": {"label": "LibreOffice veya Microsoft Office", "kind": "exe",
               "check": lambda: bool(utils.soffice_exe()) or utils.ms_word_available(),
               "url": "https://tr.libreoffice.org/indir/",
               "hint": "Word/Excel → PDF dönüşümünde tam düzen için gerekir. Yoksa basit dönüşüm yapılır."},
    "calibre": {"label": "Calibre e-kitap programı", "kind": "exe",
                "check": lambda: bool(__import__("shutil").which("ebook-convert") or utils._first_existing(
                    utils._pf_paths("Calibre2", "ebook-convert.exe"))),
                "url": "https://calibre-ebook.com/download_windows",
                "hint": "MOBI, AZW3, FB2 e-kitap dönüşümleri için gerekir (EPUB ↔ PDF/Word için gerekmez)."},
    "sevenzip": {"label": "7-Zip programı", "kind": "exe", "check": lambda: bool(utils.sevenzip_exe() or utils.unrar_exe()),
                 "url": "https://www.7-zip.org/",
                 "hint": "RAR arşivlerini açmak için 7-Zip veya WinRAR gerekir."},
}

_dep_cache: dict = {}


def dep_ok(key: str) -> bool:
    c = _dep_cache.get(key)
    if c and time.time() - c[1] < 30:
        return c[0]
    d = DEPS.get(key)
    try:
        ok = bool(d and d["check"]())
    except Exception:
        ok = False
    _dep_cache[key] = (ok, time.time())
    return ok


def reset_dep_cache():
    _dep_cache.clear()
    importlib.invalidate_caches()
    utils.reset_exe_cache()


# ------------------------------------------------------------------ parameters
def P(name, label, type="text", default=None, options=None, help=None, min=None, max=None, step=None,
      show_if=None, placeholder=None, required=False, rows=None, accept=None):
    """Form field definition.

    type: text, textarea, number, int, select, checkbox, color, password, range, column, sheet, file
    show_if: {"field": ["value1", "value2"]} -> visible only for these values
    """
    if options is not None:
        options = [o if isinstance(o, (list, tuple)) else (o, o) for o in options]
        options = [{"value": str(v), "label": str(l)} for v, l in options]
        if default is None:
            default = options[0]["value"]
    if default is None:
        default = {"checkbox": False, "number": 0, "int": 0, "range": 0, "color": "#000000"}.get(type, "")
    return {k: v for k, v in dict(name=name, label=label, type=type, default=default, options=options, help=help,
                                  min=min, max=max, step=step, show_if=show_if, placeholder=placeholder,
                                  required=required, rows=rows, accept=accept).items() if v is not None}


@dataclass
class Tool:
    id: str
    name: str
    category: str
    desc: str = ""
    fn: Callable | None = None
    files: str = "none"            # none | single | multi | optional
    accept: str = ""               # ".pdf,.png" (empty = anything)
    min_files: int = 0
    params: list = field(default_factory=list)
    requires: list = field(default_factory=list)   # won't run without these
    optional: list = field(default_factory=list)   # work better with these
    internet: str = ""             # "" | "required" | "optional"
    note: str = ""                 # description shown to the user
    live: bool = False             # text tools: run as you type
    widget: str = ""               # fully client-side tool
    ui: str = ""                   # custom extra UI (e.g. pdf_pages)
    also: list = field(default_factory=list)       # extra categories
    keywords: str = ""
    output: str = "files"          # files | text | mixed
    group: str = ""                # sub-group heading within the category

    @property
    def chainable(self):
        return bool(self.fn) and self.files in ("single", "multi") and self.output in ("files", "mixed")

    def missing(self):
        return [d for d in self.requires if not dep_ok(d)]

    def missing_optional(self):
        return [d for d in self.optional if not dep_ok(d)]

    def info(self):
        return {
            "id": self.id, "name": self.name, "category": self.category, "desc": self.desc,
            "files": self.files, "accept": self.accept, "min_files": self.min_files, "params": self.params,
            "requires": self.requires, "optional": self.optional, "internet": self.internet, "note": self.note,
            "live": self.live, "widget": self.widget, "ui": self.ui, "also": self.also, "keywords": self.keywords,
            "output": self.output, "chainable": self.chainable, "group": self.group,
            "missing": self.missing(), "missing_optional": self.missing_optional(),
        }

    def coerce(self, raw: dict) -> dict:
        raw = raw or {}
        out = {}
        for p in self.params:
            n, t = p["name"], p["type"]
            v = raw.get(n, p.get("default"))
            try:
                if t == "checkbox":
                    v = v if isinstance(v, bool) else str(v).lower() in ("1", "true", "on", "yes", "evet")
                elif t in ("number", "range"):
                    v = float(str(v).replace(",", ".")) if str(v).strip() != "" else float(p.get("default") or 0)
                elif t == "int":
                    v = int(float(str(v).replace(",", "."))) if str(v).strip() != "" else int(p.get("default") or 0)
                else:
                    v = "" if v is None else str(v)
            except ValueError:
                raise utils.ToolError(f"'{p['label']}' alanı için geçersiz değer: {v}")
            if t in ("number", "range", "int"):
                if "min" in p and v < p["min"]:
                    v = type(v)(p["min"])
                if "max" in p and v > p["max"]:
                    v = type(v)(p["max"])
            if t == "select" and p.get("options") and v not in [o["value"] for o in p["options"]]:
                v = p["options"][0]["value"]
            if p.get("required") and (v == "" or v is None):
                raise utils.ToolError(f"'{p['label']}' alanı zorunludur.")
            out[n] = v
        for k, v in raw.items():   # hidden fields from custom UIs (e.g. page plan)
            if k.startswith("_"):
                out[k] = v
        return out


TOOLS: dict[str, Tool] = {}


def tool(**meta):
    def deco(fn):
        t = Tool(fn=fn, **meta)
        if t.id in TOOLS:
            raise RuntimeError(f"Araç kimliği tekrar ediyor: {t.id}")
        TOOLS[t.id] = t
        return fn
    return deco


def client_tool(**meta):
    """Tool that runs entirely in the browser (JS widget)."""
    t = Tool(fn=None, **meta)
    TOOLS[t.id] = t
    return t


LOAD_ERRORS: dict = {}


BUILTIN_TOOL_MODULES = ["barcode_tools", "convert_hub", "dev_tools", "excel_tools", "extra_tools", "file_tools",
                        "image_tools", "media_tools", "pdf_tools", "seo_tools"]


def load_tools():
    from .. import tools as pkg
    # pkgutil may not list every module in the packaged exe; known modules are always loaded.
    names = {m.name for m in pkgutil.iter_modules(pkg.__path__)} | set(BUILTIN_TOOL_MODULES)
    for name in sorted(names):
        if name.startswith("_"):
            continue
        try:
            importlib.import_module(f"{pkg.__name__}.{name}")
        except Exception as e:  # if one module is broken, the others keep working
            LOAD_ERRORS[name] = repr(e)
    return TOOLS
