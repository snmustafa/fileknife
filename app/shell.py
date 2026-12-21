"""FileKnife conversion panel.

When a file is clicked with Shift held in File Explorer (see app/shift_click.py), or "Convert with FileKnife" is chosen
from the right-click / Send To menu, a small panel opens next to the cursor:

  * the file type and name at the top,
  * a grid of target formats you can filter by typing (arrow keys + Enter work too),
  * a progress bar while converting, then "Show in folder / Open / Another format" buttons.

The new file is saved next to the original ("(2)" is added if the name exists).

Drawing is done entirely with Pillow and pushed to a layered (translucent) window on Windows. Drawing and panel
logic (PanelUI) are independent of Win32, so they can be tested on other systems.

When several files are chosen from the right-click menu, Windows starts one process per file; the first process
collects the other paths over a local socket and shows a single panel.
"""
from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))
from app import runtime  # noqa: E402

DATA = runtime.DATA
DATA.mkdir(parents=True, exist_ok=True)
LOG = DATA / "panel.log"
LOCK_PORT = 47811
IS_WIN = os.name == "nt"
APP_TITLE = "FileKnife"

# Priority order of target formats shown in the panel (by file family)
PREF = {
    "image": ["jpg", "png", "webp", "pdf", "avif", "ico", "svg", "gif", "tiff", "bmp", "mp4", "webm", "apng", "webp-anim"],
    "video": ["mp4", "mp3", "gif", "webm", "mov", "mkv", "avi", "wav", "m4a", "webp-anim", "wmv", "flv", "m4v", "mpg", "3gp", "ts"],
    "audio": ["mp3", "wav", "m4a", "ogg", "flac", "aac", "opus", "m4r", "mp4", "wma", "aiff"],
    "document": ["pdf", "docx", "txt", "html", "md", "epub", "jpg", "png", "xlsx", "pptx", "odt", "rtf", "doc"],
    "ebook": ["pdf", "docx", "epub", "txt", "html", "md", "mobi", "azw3", "fb2"],
    "presentation": ["pdf", "pptx", "jpg", "png", "txt"],
    "table": ["xlsx", "csv", "pdf", "json", "xml", "html", "tsv", "md", "yaml", "sql", "ods", "txt"],
    "data": ["json", "xml", "yaml", "xlsx", "csv", "toml", "html", "md", "tsv"],
    "font": ["woff2", "woff", "ttf", "otf"],
    "subtitle": ["srt", "vtt", "txt"],
    "archive": ["zip", "7z", "tar.gz"],
}
COLS = 4
MAX_ROWS = 5
MAX_CELLS = COLS * MAX_ROWS


# ---------------------------------------------------------------- language (panel window)
_EN = {
    "{n} dosya seçildi": "{n} files selected", "{size} {fam} dosyası": "{size} {fam} file", "Toplam {size}": "{size} in total",
    ", {n} farklı tür": ", {n} different types", "Format yazın: jpg, pdf, mp3…": "Type a format: jpg, pdf, mp3…",
    "temizle": "clear", "kapat": "close", "dönüştür": "convert", "Panelde aç": "Open in app",
    "Bu dosya için dönüşüm yok.": "No conversions for this file.", "“{q}” ile eşleşen format yok.": "No format matches “{q}”.",
    "{label} için eksik bileşen: {needs}. Panelde Ayarlar'dan kurabilirsiniz.": "{label} needs a missing component: {needs}. Install it from Settings in the app.",
    "{fmt} biçimine dönüştürülüyor": "Converting to {fmt}", "Pencereyi gizleyebilirsiniz, iş arka planda sürer.":
    "You can hide this window; the job keeps running.", "{n} dosya sırayla işleniyor": "Processing {n} files one by one",
    "Arka planda sürsün": "Run in background", "Hazır": "Done", "{n} dosya hazır": "{n} files ready",
    "%{p} küçüldü": "{p}% smaller", "%{p} büyüdü": "{p}% larger", "boyut aynı": "same size", "Klasörde göster": "Show in folder",
    "Aç": "Open", "Başka format": "Another format", "{fmt} dönüşümü yapılamadı": "{fmt} conversion failed",
    "Ayrıntılar data\\panel.log dosyasında.": "Details are in data\\panel.log.", "Geri dön": "Back", "Kapat": "Close",
    "Bilinmeyen hata": "Unknown error", "Dönüştürülemedi:\n\n{msg}": "Conversion failed:\n\n{msg}",
    "Dönüştürülecek dosya bulunamadı.": "No file to convert was found.", "Dosya açılamadı: {e}": "Could not open the file: {e}",
    "Beklenmeyen hata: {e}\n\nAyrıntılar: data\\panel.log": "Unexpected error: {e}\n\nDetails: data\\panel.log",
    "FileKnife ile Dönüştür": "Convert with FileKnife",
}
_KIND_EN = {"görsel": "image", "video": "video", "ses": "audio", "belge": "document", "e-kitap": "e-book", "tablo": "table",
            "veri": "data", "font": "font", "altyazı": "subtitle", "arşiv": "archive", "sunum": "presentation", "animasyon": "animation",
            "vektör": "vector", "simge": "icon", "metin": "text", "web": "web", "veritabanı": "database", "panelde": "in app"}


def _lang() -> str:
    try:
        from app import i18n
        return i18n.lang()
    except Exception:
        return "en"


def T(text: str, **kw) -> str:
    if _lang() == "en":
        if text in _EN:
            text = _EN[text]
        elif text in _KIND_EN:
            text = _KIND_EN[text]
        else:
            try:
                from app import i18n
                text = i18n.t(text, "en")
            except Exception:
                pass
    return text.format(**kw) if kw else text


def log(msg: str):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
    except Exception:
        pass


def message_box(text: str, title: str = APP_TITLE, icon: int = 0x40):
    if IS_WIN:
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, text, title, icon | 0x40000)
            return
        except Exception:
            pass
    print(f"[{title}] {text}")


def human(n: float) -> str:
    n = float(n or 0)
    units = ["B", "KB", "MB", "GB"]
    i = 0
    while n >= 1024 and i < 3:
        n /= 1024
        i += 1
    s = f"{n:.0f}" if i == 0 else (f"{n:.2f}" if n < 10 else f"{n:.1f}")
    return s.replace(".", ",") + " " + units[i]


# ====================================================================== multi-selection collection
def collect_paths(initial: list[str]) -> list[str] | None:
    """The first process collects the other processes' file paths for a short while. Other processes return None."""
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        srv.bind(("127.0.0.1", LOCK_PORT))
    except OSError:
        srv.close()
        try:
            c = socket.create_connection(("127.0.0.1", LOCK_PORT), timeout=2)
            c.sendall(("\n".join(initial) + "\n").encode("utf-8"))
            c.close()
            return None
        except OSError:
            return initial
    srv.listen(64)
    srv.settimeout(0.12)
    paths = list(initial)
    start = time.time()
    deadline = start + 0.6
    while time.time() < deadline:
        try:
            conn, _ = srv.accept()
        except socket.timeout:
            continue
        except OSError:
            break
        with conn:
            conn.settimeout(2)
            data = b""
            while True:
                try:
                    chunk = conn.recv(65536)
                except OSError:
                    break
                if not chunk:
                    break
                data += chunk
        paths += [p for p in data.decode("utf-8", "replace").splitlines() if p.strip()]
        deadline = min(start + 4, time.time() + 0.35)
    srv.close()
    return dedupe_files(paths)


def dedupe_files(paths) -> list[str]:
    seen, out = set(), []
    for p in paths:
        k = os.path.normcase(os.path.abspath(p))
        if k not in seen and os.path.isfile(p):
            seen.add(k)
            out.append(p)
    return out


# ====================================================================== model
def label(fmt: str) -> str:
    return {"webp-anim": "WEBP", "tar.gz": "TAR.GZ", "tgz": "TAR.GZ"}.get(fmt, fmt.upper())


_KIND = {"webp-anim": "animasyon", "apng": "animasyon", "gif": "animasyon", "pdf": "belge", "svg": "vektör",
         "ico": "simge", "tar.gz": "arşiv", "txt": "metin", "md": "metin", "html": "web", "sql": "veritabanı"}


def kind_of(fmt: str) -> str:
    if fmt in _KIND:
        return _KIND[fmt]
    try:
        from app.tools import convert_hub as ch
        return ch.FAMILY_NAMES.get(ch.family(fmt), "").lower()
    except Exception:
        return ""


class Model:
    def __init__(self, files: list[str]):
        from app.tools import convert_hub as ch
        self.files = [Path(f) for f in files]
        self.exts = sorted({ch.norm_ext(f.name) for f in self.files})
        self.state = "idle"        # idle | work | done | err
        self.progress = 0.0
        self.message = ""
        self.outputs: list[Path] = []
        self.target = ""
        self.job = None
        try:
            self.in_size = sum(f.stat().st_size for f in self.files)
        except OSError:
            self.in_size = 0
        sets = []
        for e in self.exts:
            ts = []
            same = {"jpeg": "jpg", "jfif": "jpg", "tif": "tiff", "htm": "html", "yml": "yaml", "aif": "aiff", "mpeg": "mpg"}.get(e, e)
            for t in ch.targets_for(e):
                if t == same and len(self.exts) == 1:
                    continue
                nd = ch.needs(e, t)
                ts.append({"fmt": t, "ok": all(ch.need_ok(k) for k in nd), "needs": nd})
            sets.append(ts)
        common = []
        if sets:
            names = [{t["fmt"] for t in s} for s in sets]
            inter = set.intersection(*names) if names else set()
            common = [t for t in sets[0] if t["fmt"] in inter]
        if any(e in ("png", "webp", "apng", "gif") for e in self.exts):
            try:
                from PIL import Image
                anim = False
                for f in self.files:
                    with Image.open(f) as im:
                        anim = anim or getattr(im, "n_frames", 1) > 1
                if not anim:
                    common = [t for t in common if t["fmt"] not in ("mp4", "webm", "apng", "webp-anim")]
            except Exception:
                pass
        self.family = ch.family(self.exts[0]) if self.exts else ""
        order = {f: i for i, f in reversed(list(enumerate(PREF.get(self.family, []))))}
        common.sort(key=lambda t: (not t["ok"], order.get(t["fmt"], 999)))
        self.targets = [{**t, "label": label(t["fmt"]), "kind": T(kind_of(t["fmt"]))} for t in common]

    @property
    def kind_label(self) -> str:
        if len(self.exts) == 1:
            return self.exts[0].upper().replace("TGZ", "TAR.GZ")[:7]
        return "MIXED" if _lang() == "en" else "KARIŞIK"

    @property
    def title(self) -> str:
        if len(self.files) == 1:
            return self.files[0].name
        return T("{n} dosya seçildi", n=len(self.files))

    @property
    def subtitle(self) -> str:
        fam = ""
        try:
            from app.tools import convert_hub as ch
            fam = T(ch.FAMILY_NAMES.get(self.family, "").lower())
        except Exception:
            pass
        if len(self.files) == 1:
            return T("{size} {fam} dosyası", size=human(self.in_size), fam=fam) if fam else human(self.in_size)
        return T("Toplam {size}", size=human(self.in_size)) + (T(", {n} farklı tür", n=len(self.exts)) if len(self.exts) > 1 else "")


# ====================================================================== theme and fonts
LIGHT = {
    "card": (251, 252, 250), "card2": (243, 245, 241), "line": (216, 221, 212), "line2": (191, 198, 187),
    "ink": (27, 33, 30), "ink2": (74, 83, 78), "ink3": (127, 136, 130), "on_ink": (251, 252, 250),
    "sig": (255, 208, 46), "sig_ink": (27, 33, 30), "ok": (29, 133, 86), "err": (196, 55, 44), "warn": (154, 92, 0),
    "shadow": 70,
}
DARK = {
    "card": (27, 32, 29), "card2": (23, 27, 25), "line": (46, 53, 49), "line2": (64, 73, 68),
    "ink": (233, 237, 230), "ink2": (174, 183, 176), "ink3": (120, 130, 123), "on_ink": (20, 24, 22),
    "sig": (255, 208, 46), "sig_ink": (27, 33, 30), "ok": (76, 199, 140), "err": (255, 123, 110), "warn": (240, 180, 74),
    "shadow": 150,
}


def system_dark() -> bool:
    if not IS_WIN:
        return False
    try:
        import winreg
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize")
        v, _ = winreg.QueryValueEx(k, "AppsUseLightTheme")
        return int(v) == 0
    except Exception:
        return False


_font_cache: dict = {}


def font(size: float, weight: int = 400):
    """Inter (same font as the app); otherwise Segoe UI, otherwise DejaVu."""
    from PIL import ImageFont
    key = (round(size * 2) / 2, weight)
    if key in _font_cache:
        return _font_cache[key]
    w = min((400, 500, 600, 700, 800), key=lambda x: abs(x - weight))
    win = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    cands = [runtime.RES / "static" / "fonts" / f"inter-{w}.woff",
             os.path.join(win, "seguisb.ttf" if weight >= 600 else "segoeui.ttf"),
             "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if weight >= 600 else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
    f = None
    for c in cands:
        try:
            if os.path.exists(c):
                f = ImageFont.truetype(str(c), max(1, int(round(key[0]))))
                break
        except Exception:
            continue
    if f is None:
        f = ImageFont.load_default()
    _font_cache[key] = f
    return f


# ====================================================================== layout
CARD_W = 392
PAD = 20
SHADOW = 26           # space around the card for the shadow
CELL_H = 46
GAP = 8
HEAD_H = 76
SEARCH_H = 38
FOOT_H = 62


class Rect(tuple):
    """(x, y, w, h) in logical coordinates."""
    def __new__(cls, x, y, w, h):
        return super().__new__(cls, (float(x), float(y), float(w), float(h)))

    def contains(self, px, py) -> bool:
        x, y, w, h = self
        return x <= px < x + w and y <= py < y + h

    def scaled(self, k):
        x, y, w, h = self
        return (x * k, y * k, (x + w) * k, (y + h) * k)


def grid_rows(n: int) -> int:
    return max(2, min(MAX_ROWS, (n + COLS - 1) // COLS))


def card_height(n_targets: int) -> int:
    rows = grid_rows(n_targets)
    return int(HEAD_H + SEARCH_H + 14 + rows * CELL_H + (rows - 1) * GAP + 18 + FOOT_H)


def window_size(model: Model) -> tuple[int, int]:
    return CARD_W + 2 * SHADOW, card_height(len(model.targets)) + 2 * SHADOW


# ====================================================================== panel logic (independent of Win32)
class PanelUI:
    def __init__(self, model: Model, dark: bool = False):
        self.m = model
        self.theme = DARK if dark else LIGHT
        self.query = ""
        self.focus = 0                 # keyboard focus in the visible list
        self.hover = None              # region id
        self.regions: list[tuple[Rect, object]] = []
        self.t0 = time.time()
        self.notice = ""               # short notice (e.g. missing component)
        self.notice_at = 0.0

    # ---------------------------------------------------------------- visible list
    def visible(self) -> list[dict]:
        q = self.query.strip().lower().lstrip(".")
        ts = self.m.targets
        if q:
            starts = [t for t in ts if t["fmt"].startswith(q) or t["label"].lower().startswith(q)]
            rest = [t for t in ts if t not in starts and (q in t["fmt"] or q in t["kind"])]
            ts = starts + rest
        return ts

    def cells(self) -> list[dict]:
        """Cells shown in the grid (a '+N' cell for the ones that don't fit)."""
        vis = self.visible()
        if len(vis) > MAX_CELLS:
            return vis[:MAX_CELLS - 1] + [{"fmt": "__more__", "label": f"+{len(vis) - MAX_CELLS + 1}", "kind": T("panelde"),
                                            "ok": True, "needs": []}]
        return vis

    # ---------------------------------------------------------------- events -> effects
    def hit(self, x: float, y: float):
        for r, rid in reversed(self.regions):
            if r.contains(x, y):
                return rid
        w, h = window_size(self.m)
        card = Rect(SHADOW, SHADOW, w - 2 * SHADOW, h - 2 * SHADOW)
        return "card" if card.contains(x, y) else None

    def move(self, x, y) -> bool:
        h = self.hit(x, y)
        h = None if h == "card" else h
        if h != self.hover:
            self.hover = h
            if isinstance(h, tuple) and h[0] == "cell":
                self.focus = h[1]
            return True
        return False

    def choose(self, i: int) -> list[str]:
        cells = self.cells()
        if not (0 <= i < len(cells)):
            return []
        c = cells[i]
        if c["fmt"] == "__more__":
            return ["open_panel", "close"]
        if not c["ok"]:
            self.notice = T("{label} için eksik bileşen: {needs}. Panelde Ayarlar'dan kurabilirsiniz.", label=c["label"], needs=", ".join(c["needs"]))
            self.notice_at = time.time()
            return ["redraw"]
        self.m.target = c["fmt"]
        self.m.state = "work"
        self.m.progress = 0
        self.hover = None
        return [f"convert:{c['fmt']}", "redraw"]

    def click(self, x, y) -> list[str]:
        h = self.hit(x, y)
        st = self.m.state
        if h is None:
            return [] if st == "work" else ["close"]
        if h == "close":
            return ["hide"] if st == "work" else ["close"]
        if st == "idle":
            if isinstance(h, tuple) and h[0] == "cell":
                return self.choose(h[1])
            if h == "open_panel":
                return ["open_panel", "close"]
            if h == "search" and self.query:
                self.query = ""
                self.focus = 0
                return ["redraw"]
            return []
        if st == "work":
            return ["hide"] if h == "background" else []
        if h == "reveal":
            return ["reveal", "close"]
        if h == "open_out":
            return ["open_output", "close"]
        if h in ("again", "back"):
            self.reset()
            return ["redraw"]
        if h == "open_panel":
            return ["open_panel", "close"]
        if h == "dismiss":
            return ["close"]
        return []

    def reset(self):
        self.m.state = "idle"
        self.m.outputs = []
        self.m.message = ""
        self.m.progress = 0
        self.query = ""
        self.focus = 0

    def key(self, vk: int) -> list[str]:
        st = self.m.state
        if vk == 0x1B:                                   # Esc
            if st == "idle" and self.query:
                self.query = ""
                self.focus = 0
                return ["redraw"]
            return ["hide"] if st == "work" else ["close"]
        if st == "idle":
            n = len(self.cells())
            if vk == 0x0D:                               # Enter
                return self.choose(self.focus) if n else []
            moves = {0x25: -1, 0x27: 1, 0x26: -COLS, 0x28: COLS}
            if vk in moves and n:
                f = self.focus + moves[vk]
                if 0 <= f < n:
                    self.focus = f
                return ["redraw"]
            if vk == 0x08:                               # Backspace
                if self.query:
                    self.query = self.query[:-1]
                    self.focus = 0
                    return ["redraw"]
            if vk == 0x09:                               # Tab -> open in app
                return []
        elif st == "done":
            if vk == 0x0D:
                return ["reveal", "close"]
        elif st == "err":
            if vk == 0x0D:
                self.reset()
                return ["redraw"]
        return []

    def char(self, ch: str) -> list[str]:
        if self.m.state != "idle" or not ch or not ch.isprintable() or len(self.query) >= 12:
            return []
        ch = ch.lower()
        if ch.isalnum() or ch in ".-":
            self.query += ch
            self.focus = 0
            return ["redraw"]
        return []

    # ---------------------------------------------------------------- drawing
    def render(self, scale: float = 1.0):
        img, self.regions = render(self, scale)
        return img


def _tag_shape(d, box, k, fill, outline, hole_bg):
    """Punched tag: pointed left end with a hole."""
    x0, y0, x1, y1 = box
    h = y1 - y0
    tip = h * 0.42
    pts = [(x0 + tip, y0), (x1 - 4 * k, y0), (x1, y0 + 4 * k), (x1, y1 - 4 * k), (x1 - 4 * k, y1), (x0 + tip, y1), (x0, y0 + h / 2)]
    d.polygon(pts, fill=fill, outline=outline, width=max(1, int(1.5 * k)) if outline else 0)
    r = 3.2 * k
    cx, cy = x0 + tip * 0.95, y0 + h / 2
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=hole_bg, outline=outline, width=max(1, int(1.3 * k)) if outline else 0)


def _ellipsize(d, text, fnt, maxw):
    if d.textlength(text, font=fnt) <= maxw:
        return text
    stem, ext = os.path.splitext(text)
    if len(ext) > 8:
        stem, ext = text, ""
    tail = stem[-4:] + ext if len(stem) > 10 else ext
    head = stem[:-4] if len(stem) > 10 else stem
    while head and d.textlength(head.rstrip() + "…" + tail, font=fnt) > maxw:
        head = head[:-1]
    return head.rstrip() + "…" + tail


def _wrap(d, text, fnt, maxw, max_lines=3):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if d.textlength(t, font=fnt) <= maxw:
            cur = t
        else:
            if cur:
                lines.append(cur)
            cur = w
            while d.textlength(cur, font=fnt) > maxw and len(cur) > 1:
                cut = len(cur) - 1
                while cut > 1 and d.textlength(cur[:cut], font=fnt) > maxw:
                    cut -= 1
                lines.append(cur[:cut])
                cur = cur[cut:]
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = _ellipsize(d, lines[-1] + " …", fnt, maxw)
    return lines


_shadow_cache: dict = {}


def _shadow(size, card_box, k, alpha):
    from PIL import Image, ImageDraw, ImageFilter
    key = (size, card_box, alpha)
    if key not in _shadow_cache:
        sh = Image.new("L", size, 0)
        x0, y0, x1, y1 = card_box
        ImageDraw.Draw(sh).rounded_rectangle((x0 + 4 * k, y0 + 12 * k, x1 - 4 * k, y1 + 6 * k), radius=18 * k, fill=alpha)
        sh = sh.filter(ImageFilter.GaussianBlur(13 * k))
        _shadow_cache[key] = sh
    return _shadow_cache[key]


def render(ui: PanelUI, scale: float = 1.0):
    """Draws the panel. Returns (RGBA image, clickable regions). Regions are in logical coordinates."""
    from PIL import Image, ImageDraw
    m, TH = ui.m, ui.theme
    W, H = window_size(m)
    ss = 2                                         # draw at 2x for anti-aliasing, then scale down
    k = scale * ss
    S = (int(round(W * k)), int(round(H * k)))
    img = Image.new("RGBA", S, (0, 0, 0, 0))
    cx0, cy0, cx1, cy1 = SHADOW, SHADOW, W - SHADOW, H - SHADOW
    card_box = (cx0 * k, cy0 * k, cx1 * k, cy1 * k)
    sh = _shadow(S, card_box, k, TH["shadow"])
    black = Image.new("RGBA", S, (10, 14, 12, 255))
    black.putalpha(sh)
    img.alpha_composite(black)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(card_box, radius=16 * k, fill=TH["card"] + (255,), outline=TH["line"] + (255,), width=max(1, int(k)))
    regions: list[tuple[Rect, object]] = []
    hov = ui.hover

    def R(x, y, w, h, rid=None):
        r = Rect(cx0 + x, cy0 + y, w, h)
        if rid is not None:
            regions.append((r, rid))
        return r

    def text(x, y, s, size, weight=400, fill=None, anchor="la"):
        d.text(((cx0 + x) * k, (cy0 + y) * k), s, font=font(size * k, weight), fill=(fill or TH["ink"]) + (255,), anchor=anchor)

    def button(r: Rect, label_, kind="ghost", rid=None):
        on = hov == rid
        box = r.scaled(k)
        if kind == "pri":
            fill = TH["sig"] if on else TH["ink"]
            fg = TH["sig_ink"] if on else TH["on_ink"]
            d.rounded_rectangle(box, radius=9 * k, fill=fill + (255,))
        else:
            d.rounded_rectangle(box, radius=9 * k, fill=(TH["card2"] if on else TH["card"]) + (255,),
                                outline=(TH["ink"] if on else TH["line2"]) + (255,), width=max(1, int(k)))
            fg = TH["ink"]
        x, y, w, h = r
        d.text(((x + w / 2) * k, (y + h / 2 + .5) * k), label_, font=font(13 * k, 600), fill=fg + (255,), anchor="mm")

    cw = CARD_W
    # ---------------------------------------------------------------- header
    tag_w = max(58, 26 + d.textlength(m.kind_label, font=font(12 * k, 700)) / k)
    tb = R(PAD, 22, tag_w, 30).scaled(k)
    _tag_shape(d, tb, k, TH["sig"] + (255,), TH["sig_ink"] + (255,), TH["card"] + (255,))
    d.text(((tb[0] + tb[2]) / 2 + 6.5 * k, (tb[1] + tb[3]) / 2 + .5 * k), m.kind_label, font=font(12 * k, 700),
           fill=TH["sig_ink"] + (255,), anchor="mm")
    tx = PAD + tag_w + 12
    maxw = (cw - tx - PAD - 34) * k
    text(tx, 19, _ellipsize(d, m.title, font(14.5 * k, 600), maxw), 14.5, 600)
    text(tx, 40, _ellipsize(d, m.subtitle, font(12.5 * k, 400), maxw), 12.5, 400, TH["ink3"])
    rc = R(cw - PAD - 26, 18, 28, 28, "close")
    if hov == "close":
        d.rounded_rectangle(rc.scaled(k), radius=8 * k, fill=TH["card2"] + (255,))
    ccx, ccy = (rc[0] + 14) * k, (rc[1] + 14) * k
    a = 4.5 * k
    for s_ in (1, -1):
        d.line([(ccx - a, ccy - a * s_), (ccx + a, ccy + a * s_)], fill=(TH["ink"] if hov == "close" else TH["ink3"]) + (255,),
               width=max(1, int(1.7 * k)))
    d.line([(cx0 * k, (cy0 + HEAD_H - 6) * k), (cx1 * k, (cy0 + HEAD_H - 6) * k)], fill=TH["line"] + (255,), width=max(1, int(k)))

    body_y = HEAD_H + 8
    body_h = card_height(len(m.targets)) - body_y - FOOT_H
    foot_y = body_y + body_h

    if m.state == "idle":
        # ------------------------------------------------------------ search row
        rs = R(PAD, body_y, cw - 2 * PAD, SEARCH_H - 4, "search")
        d.rounded_rectangle(rs.scaled(k), radius=9 * k, fill=TH["card2"] + (255,),
                            outline=(TH["ink"] if ui.query else TH["line"]) + (255,), width=max(1, int(k)))
        ix, iy = (rs[0] + 17) * k, (rs[1] + 16) * k
        d.ellipse((ix - 5.5 * k, iy - 5.5 * k, ix + 5.5 * k, iy + 5.5 * k), outline=TH["ink3"] + (255,), width=max(1, int(1.6 * k)))
        d.line([(ix + 4 * k, iy + 4 * k), (ix + 8.5 * k, iy + 8.5 * k)], fill=TH["ink3"] + (255,), width=max(1, int(1.6 * k)))
        qx = (rs[0] + 32) * k
        qy = (rs[1] + rs[3] / 2) * k
        if ui.query:
            f = font(13.5 * k, 600)
            d.text((qx, qy), ui.query, font=f, fill=TH["ink"] + (255,), anchor="lm")
            if int((time.time() - ui.t0) * 2) % 2 == 0:
                caret = qx + d.textlength(ui.query, font=f) + 2 * k
                d.line([(caret, qy - 8 * k), (caret, qy + 8 * k)], fill=TH["ink"] + (255,), width=max(1, int(1.5 * k)))
            d.text(((rs[0] + rs[2] - 12) * k, qy), T("temizle"), font=font(11.5 * k, 500), fill=TH["ink3"] + (255,), anchor="rm")
        else:
            d.text((qx, qy), T("Format yazın: jpg, pdf, mp3…"), font=font(13 * k, 400), fill=TH["ink3"] + (255,), anchor="lm")
        # ------------------------------------------------------------ grid
        cells = ui.cells()
        gy = body_y + SEARCH_H + 10
        cell_w = (cw - 2 * PAD - (COLS - 1) * GAP) / COLS
        if not cells:
            msg = T("Bu dosya için dönüşüm yok.") if not m.targets else T("“{q}” ile eşleşen format yok.", q=ui.query)
            text(cw / 2, gy + 40, msg, 13, 500, TH["ink3"], "mm")
        ui.focus = min(ui.focus, max(0, len(cells) - 1))
        for i, c in enumerate(cells):
            r_, c_ = divmod(i, COLS)
            r = R(PAD + c_ * (cell_w + GAP), gy + r_ * (CELL_H + GAP), cell_w, CELL_H, ("cell", i))
            box = r.scaled(k)
            focused = i == ui.focus
            is_hover = hov == ("cell", i)
            if focused:
                fill, fg, sub, outline = TH["sig"], TH["sig_ink"], TH["sig_ink"], TH["sig_ink"]
            elif is_hover:
                fill, fg, sub, outline = TH["card"], TH["ink"], TH["ink2"], TH["ink"]
            else:
                fill, fg, sub, outline = TH["card"], TH["ink"] if c["ok"] else TH["ink3"], TH["ink3"], TH["line2"]
            d.rounded_rectangle(box, radius=9 * k, fill=fill + (255,), outline=outline + (255,), width=max(1, int((1.5 if focused or is_hover else 1) * k)))
            mx = (box[0] + box[2]) / 2
            d.text((mx, box[1] + 18 * k), c["label"], font=font((13.5 if len(c["label"]) <= 5 else 11.5) * k, 700),
                   fill=fg + (255,), anchor="mm")
            d.text((mx, box[1] + 33 * k), c.get("kind") or "", font=font(10.5 * k, 500), fill=sub + (255,), anchor="mm")
            if not c["ok"]:
                rr = 3.5 * k
                d.ellipse((box[2] - 10 * k - rr, box[1] + 9 * k - rr, box[2] - 10 * k + rr, box[1] + 9 * k + rr), fill=TH["warn"] + (255,))
        if ui.notice and time.time() - ui.notice_at < 6:
            lines = _wrap(d, ui.notice, font(11.5 * k, 500), (cw - 2 * PAD) * k, 2)
            for j, ln in enumerate(lines):
                text(PAD, foot_y - 10 - (len(lines) - j) * 15, ln, 11.5, 500, TH["warn"])
        # ------------------------------------------------------------ footer bar
        button(R(PAD, foot_y + 14, 124, 34, "open_panel"), T("Panelde aç"), "ghost", "open_panel")
        hx = cw - PAD
        hy = foot_y + 31
        for cap, desc in (("Esc", T("kapat")), ("Enter", T("dönüştür"))):
            fd = font(11.5 * k, 500)
            dw = d.textlength(desc, font=fd) / k
            text(hx, hy, desc, 11.5, 500, TH["ink3"], "rm")
            hx -= dw + 6
            fc = font(10.5 * k, 700)
            kw = d.textlength(cap, font=fc) / k + 12
            kb = R(hx - kw, hy - 10, kw, 20).scaled(k)
            d.rounded_rectangle(kb, radius=5 * k, fill=TH["card2"] + (255,), outline=TH["line2"] + (255,), width=max(1, int(k)))
            d.text(((kb[0] + kb[2]) / 2, (kb[1] + kb[3]) / 2), cap, font=fc, fill=TH["ink2"] + (255,), anchor="mm")
            hx -= kw + 14

    elif m.state == "work":
        tl = label(m.target)
        text(PAD, body_y + 26, T("{fmt} biçimine dönüştürülüyor", fmt=tl), 15, 600)
        text(PAD, body_y + 48, T("Pencereyi gizleyebilirsiniz, iş arka planda sürer."), 12.5, 400, TH["ink3"])
        pct = int(m.progress)
        text(cw - PAD, body_y + 98, (f"{pct}%" if _lang() == "en" else f"%{pct}"), 34, 800, TH["ink"], "rs")
        bar = R(PAD, body_y + 112, cw - 2 * PAD, 10).scaled(k)
        d.rounded_rectangle(bar, radius=5 * k, fill=TH["card2"] + (255,), outline=TH["line"] + (255,), width=max(1, int(k)))
        el = time.time() - ui.t0
        if pct > 0:
            fw = (bar[2] - bar[0]) * max(0.03, min(1, pct / 100))
            seg = (bar[0], bar[1], bar[0] + fw, bar[3])
        else:                                       # indeterminate progress: sliding segment
            span = (bar[2] - bar[0]) * .3
            pos = ((el * .8) % 1.3 - .3) * (bar[2] - bar[0])
            seg = (max(bar[0], bar[0] + pos), bar[1], min(bar[2], bar[0] + pos + span), bar[3])
        if seg[2] > seg[0] + 2:
            d.rounded_rectangle(seg, radius=5 * k, fill=TH["sig"] + (255,))
            off = (el * 24 * k) % (12 * k)
            xx = seg[0] - 12 * k + off
            while xx < seg[2]:
                d.line([(max(seg[0], xx), seg[3]), (min(seg[2], xx + (seg[3] - seg[1])), seg[1])], fill=(27, 33, 30, 40), width=int(3 * k))
                xx += 12 * k
        if len(m.files) > 1:
            text(PAD, body_y + 142, T("{n} dosya sırayla işleniyor", n=len(m.files)), 12, 500, TH["ink2"])
        button(R(PAD, foot_y + 14, 150, 34, "background"), T("Arka planda sürsün"), "ghost", "background")

    elif m.state == "done":
        ic = R(PAD, body_y + 16, 40, 40).scaled(k)
        d.rounded_rectangle(ic, radius=10 * k, fill=TH["ok"] + (255,))
        ccx, ccy = (ic[0] + ic[2]) / 2, (ic[1] + ic[3]) / 2
        d.line([(ccx - 8 * k, ccy), (ccx - 2.5 * k, ccy + 6 * k), (ccx + 8.5 * k, ccy - 6 * k)], fill=(255, 255, 255, 255),
               width=int(2.6 * k), joint="curve")
        n = len(m.outputs)
        text(PAD + 54, body_y + 18, T("Hazır") if n <= 1 else T("{n} dosya hazır", n=n), 16, 700)
        first = m.outputs[0].name if m.outputs else ""
        text(PAD + 54, body_y + 41, _ellipsize(d, first, font(12.5 * k, 500), (cw - 2 * PAD - 54) * k), 12.5, 500, TH["ink2"])
        out_size = 0
        for o in m.outputs:
            try:
                out_size += o.stat().st_size if o.is_file() else sum(p.stat().st_size for p in o.rglob("*") if p.is_file())
            except OSError:
                pass
        if m.in_size and out_size:
            ch_ = (out_size - m.in_size) / m.in_size * 100
            verdict = T("%{p} küçüldü", p=f"{abs(ch_):.0f}") if ch_ < -1 else (T("%{p} büyüdü", p=f"{ch_:.0f}") if ch_ > 1 else T("boyut aynı"))
            ry = body_y + 82
            box = R(PAD, ry, cw - 2 * PAD, 44).scaled(k)
            d.rounded_rectangle(box, radius=9 * k, fill=TH["card2"] + (255,))
            text(PAD + 14, ry + 22, human(m.in_size), 13, 600, TH["ink2"], "lm")
            aw = d.textlength(human(m.in_size), font=font(13 * k, 600)) / k
            text(PAD + 22 + aw, ry + 22, "→", 13, 600, TH["ink3"], "lm")
            text(PAD + 42 + aw, ry + 22, human(out_size), 13, 700, TH["ink"], "lm")
            text(cw - PAD - 14, ry + 22, verdict, 12.5, 600, TH["ok"] if ch_ < -1 else TH["ink3"], "rm")
        bw = (cw - 2 * PAD - 2 * GAP) / 3
        button(R(PAD, foot_y + 14, bw + 18, 34, "reveal"), T("Klasörde göster"), "pri", "reveal")
        button(R(PAD + bw + 18 + GAP, foot_y + 14, bw - 9, 34, "open_out"), T("Aç"), "ghost", "open_out")
        button(R(PAD + 2 * bw + 9 + 2 * GAP, foot_y + 14, bw - 9, 34, "again"), T("Başka format"), "ghost", "again")

    else:  # err
        ic = R(PAD, body_y + 16, 40, 40).scaled(k)
        d.rounded_rectangle(ic, radius=10 * k, fill=TH["err"] + (255,))
        d.text(((ic[0] + ic[2]) / 2, (ic[1] + ic[3]) / 2), "!", font=font(20 * k, 800), fill=(255, 255, 255, 255), anchor="mm")
        text(PAD + 54, body_y + 18, T("{fmt} dönüşümü yapılamadı", fmt=label(m.target)), 15, 700)
        text(PAD + 54, body_y + 41, T("Ayrıntılar data\\panel.log dosyasında."), 12, 400, TH["ink3"])
        lines = _wrap(d, T(m.message) if m.message else T("Bilinmeyen hata"), font(12.5 * k, 500), (cw - 2 * PAD) * k, 4)
        for j, ln in enumerate(lines):
            text(PAD, body_y + 82 + j * 18, ln, 12.5, 500, TH["ink2"])
        button(R(PAD, foot_y + 14, 110, 34, "back"), T("Geri dön"), "pri", "back")
        button(R(PAD + 110 + GAP, foot_y + 14, 120, 34, "open_panel"), T("Panelde aç"), "ghost", "open_panel")
        button(R(cw - PAD - 80, foot_y + 14, 80, 34, "dismiss"), T("Kapat"), "ghost", "dismiss")

    img = img.reduce(ss)
    return img, regions


# ====================================================================== converting
def unique(folder: Path, name: str) -> Path:
    p = folder / name
    stem, ext = os.path.splitext(name)
    k = 2
    while p.exists():
        p = folder / f"{stem} ({k}){ext}"
        k += 1
    return p


def convert_worker(model: Model, fmt: str):
    try:
        from app.core import history, registry
        from app.core.jobs import Ctx, Job
        from app.tools import convert_hub
        registry.load_tools()
        job = Job(f"Hızlı panel: {model.kind_label} → {label(fmt)}", "convert")
        model.job = job
        n = len(model.files)
        outs = []
        for i, f in enumerate(model.files):
            sub = job.dir / "out" / str(i)
            ctx = Ctx(job, [f], {}, sub, p0=i * 100 / n, p1=(i + 1) * 100 / n)
            convert_hub.convert_one(ctx, f, fmt, "standard", 0, 100)
            produced = sorted(p for p in sub.rglob("*") if p.is_file() and p.stat().st_size > 0)
            if not produced:
                raise RuntimeError(f"{f.name}: çıktı üretilemedi.")
            if len(produced) == 1:
                dst = unique(f.parent, produced[0].name)
                shutil.move(str(produced[0]), dst)
                outs.append(dst)
            else:
                folder = f.parent / f"{f.stem}_{fmt.replace('.', '_')}"
                k = 2
                while folder.exists():
                    folder = f.parent / f"{f.stem}_{fmt.replace('.', '_')} ({k})"
                    k += 1
                for p in produced:
                    t = folder / p.relative_to(sub)
                    t.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(p), t)
                outs.append(folder)
        job.status = "done"
        job.outputs = [{"name": str(o), "size": o.stat().st_size if o.is_file() else 0, "ref": ""} for o in outs]
        job.inputs = [{"name": f.name, "size": f.stat().st_size} for f in model.files]
        job.in_size = sum(i["size"] for i in job.inputs)
        job.out_size = sum(o["size"] for o in job.outputs)
        job.finished = time.time()
        try:
            history.save(job)
        except Exception:
            pass
        shutil.rmtree(job.dir, ignore_errors=True)
        model.outputs = outs
        model.progress = 100
        model.state = "done"
    except Exception as e:
        log(traceback.format_exc())
        model.message = str(e) or e.__class__.__name__
        model.state = "err"


def open_in_panel(files: list[Path]):
    subprocess.Popen(runtime.command("desktop", "--ice", *[str(f) for f in files]), cwd=str(runtime.HOME))


def reveal(paths: list[Path]):
    if not paths:
        return
    p = paths[0]
    if IS_WIN:
        subprocess.Popen(["explorer", "/select,", str(p)])
    else:
        subprocess.Popen(["xdg-open", str(p.parent)])


def open_path(paths: list[Path]):
    if not paths:
        return
    p = paths[0]
    if IS_WIN:
        os.startfile(str(p))  # noqa: S606
    else:
        subprocess.Popen(["xdg-open", str(p)])


# ====================================================================== Win32 layered window
_class_lock = threading.Lock()
_class_registered = {"ok": False, "proc": None}


def run_window(model: Model, anchor: tuple[int, int] | None = None):
    """Opens the panel and waits until it closes. anchor: screen coordinate (default: the cursor)."""
    import ctypes
    from ctypes import wintypes as W

    import numpy as np

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    try:
        ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass

    LRESULT = ctypes.c_ssize_t
    WNDPROC = ctypes.WINFUNCTYPE(LRESULT, W.HWND, W.UINT, W.WPARAM, W.LPARAM)

    class WNDCLASSEXW(ctypes.Structure):
        _fields_ = [("cbSize", W.UINT), ("style", W.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                    ("cbWndExtra", ctypes.c_int), ("hInstance", W.HINSTANCE), ("hIcon", W.HICON), ("hCursor", W.HANDLE),
                    ("hbrBackground", W.HBRUSH), ("lpszMenuName", W.LPCWSTR), ("lpszClassName", W.LPCWSTR), ("hIconSm", W.HICON)]

    class BLENDFUNCTION(ctypes.Structure):
        _fields_ = [("BlendOp", ctypes.c_ubyte), ("BlendFlags", ctypes.c_ubyte), ("SourceConstantAlpha", ctypes.c_ubyte),
                    ("AlphaFormat", ctypes.c_ubyte)]

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [("biSize", W.DWORD), ("biWidth", W.LONG), ("biHeight", W.LONG), ("biPlanes", W.WORD), ("biBitCount", W.WORD),
                    ("biCompression", W.DWORD), ("biSizeImage", W.DWORD), ("biXPelsPerMeter", W.LONG), ("biYPelsPerMeter", W.LONG),
                    ("biClrUsed", W.DWORD), ("biClrImportant", W.DWORD)]

    class BITMAPINFO(ctypes.Structure):
        _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", W.DWORD * 3)]

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", W.DWORD), ("rcMonitor", W.RECT), ("rcWork", W.RECT), ("dwFlags", W.DWORD)]

    user32.DefWindowProcW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]
    user32.DefWindowProcW.restype = LRESULT
    user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
    user32.RegisterClassExW.restype = W.ATOM
    user32.CreateWindowExW.argtypes = [W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                       W.HWND, W.HMENU, W.HINSTANCE, W.LPVOID]
    user32.CreateWindowExW.restype = W.HWND
    user32.ShowWindow.argtypes = [W.HWND, ctypes.c_int]
    user32.SetForegroundWindow.argtypes = [W.HWND]
    user32.GetForegroundWindow.restype = W.HWND
    user32.GetWindowThreadProcessId.argtypes = [W.HWND, ctypes.POINTER(W.DWORD)]
    user32.GetWindowThreadProcessId.restype = W.DWORD
    user32.AttachThreadInput.argtypes = [W.DWORD, W.DWORD, W.BOOL]
    user32.SetFocus.argtypes = [W.HWND]
    user32.BringWindowToTop.argtypes = [W.HWND]
    user32.DestroyWindow.argtypes = [W.HWND]
    user32.IsWindowVisible.argtypes = [W.HWND]
    user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
    user32.GetAsyncKeyState.restype = ctypes.c_short
    user32.SetTimer.argtypes = [W.HWND, ctypes.c_size_t, W.UINT, ctypes.c_void_p]
    user32.SetTimer.restype = ctypes.c_size_t
    user32.GetMessageW.argtypes = [ctypes.POINTER(W.MSG), W.HWND, W.UINT, W.UINT]
    user32.GetMessageW.restype = W.BOOL
    user32.TranslateMessage.argtypes = [ctypes.POINTER(W.MSG)]
    user32.DispatchMessageW.argtypes = [ctypes.POINTER(W.MSG)]
    user32.DispatchMessageW.restype = LRESULT
    user32.PostQuitMessage.argtypes = [ctypes.c_int]
    user32.GetCursorPos.argtypes = [ctypes.POINTER(W.POINT)]
    user32.MonitorFromPoint.argtypes = [W.POINT, W.DWORD]
    user32.MonitorFromPoint.restype = W.HANDLE
    user32.GetMonitorInfoW.argtypes = [W.HANDLE, ctypes.POINTER(MONITORINFO)]
    user32.GetDC.argtypes = [W.HWND]
    user32.GetDC.restype = W.HDC
    user32.ReleaseDC.argtypes = [W.HWND, W.HDC]
    user32.UpdateLayeredWindow.argtypes = [W.HWND, W.HDC, ctypes.POINTER(W.POINT), ctypes.POINTER(W.SIZE), W.HDC,
                                           ctypes.POINTER(W.POINT), W.COLORREF, ctypes.POINTER(BLENDFUNCTION), W.DWORD]
    user32.UpdateLayeredWindow.restype = W.BOOL
    user32.LoadCursorW.argtypes = [W.HINSTANCE, ctypes.c_void_p]
    user32.LoadCursorW.restype = W.HANDLE
    user32.SetCursor.argtypes = [W.HANDLE]
    user32.SetCapture.argtypes = [W.HWND]
    gdi32.CreateCompatibleDC.argtypes = [W.HDC]
    gdi32.CreateCompatibleDC.restype = W.HDC
    gdi32.CreateDIBSection.argtypes = [W.HDC, ctypes.POINTER(BITMAPINFO), W.UINT, ctypes.POINTER(ctypes.c_void_p), W.HANDLE, W.DWORD]
    gdi32.CreateDIBSection.restype = W.HBITMAP
    gdi32.SelectObject.argtypes = [W.HDC, W.HGDIOBJ]
    gdi32.SelectObject.restype = W.HGDIOBJ
    gdi32.DeleteObject.argtypes = [W.HGDIOBJ]
    gdi32.DeleteDC.argtypes = [W.HDC]
    kernel32.GetModuleHandleW.argtypes = [W.LPCWSTR]
    kernel32.GetModuleHandleW.restype = W.HMODULE
    kernel32.GetCurrentThreadId.restype = W.DWORD

    WS_POPUP = 0x80000000
    WS_EX_LAYERED, WS_EX_TOPMOST, WS_EX_TOOLWINDOW = 0x00080000, 0x00000008, 0x00000080
    WM_DESTROY, WM_ACTIVATE, WM_SETCURSOR, WM_KEYDOWN, WM_CHAR, WM_TIMER = 0x0002, 0x0006, 0x0020, 0x0100, 0x0102, 0x0113
    WM_MOUSEMOVE, WM_LBUTTONUP, WM_RBUTTONUP = 0x0200, 0x0202, 0x0205
    ULW_ALPHA, AC_SRC_OVER, AC_SRC_ALPHA = 0x2, 0x0, 0x1
    IDC_ARROW, IDC_HAND = 32512, 32649

    try:
        dpi = user32.GetDpiForSystem()
    except Exception:
        dpi = 96
    scale = max(1.0, dpi / 96.0)
    ui = PanelUI(model, dark=system_dark())
    lw, lh = window_size(model)
    w, h = int(lw * scale), int(lh * scale)

    pt = W.POINT()
    if anchor:
        pt.x, pt.y = anchor
    else:
        user32.GetCursorPos(ctypes.byref(pt))
    mi = MONITORINFO()
    mi.cbSize = ctypes.sizeof(MONITORINFO)
    user32.GetMonitorInfoW(user32.MonitorFromPoint(pt, 2), ctypes.byref(mi))
    wa = mi.rcWork
    sh = int(SHADOW * scale)
    x = pt.x + int(14 * scale) - sh                    # below and to the right of the cursor
    y = pt.y - int(30 * scale) - sh
    if x + w - sh > wa.right:
        x = pt.x - w + sh - int(14 * scale)              # open to the left if it doesn't fit on the right
    x = min(max(x, wa.left - sh), wa.right - w + sh)
    y = min(max(y, wa.top - sh), wa.bottom - h + sh)

    hinst = kernel32.GetModuleHandleW(None)
    state = {"alpha": 0, "last": None, "t0": time.time(), "done_at": None, "closing": False, "hwnd": None, "hidden": False}

    def push(img, alpha=None):
        if alpha is not None:
            state["alpha"] = alpha
        arr = np.asarray(img.convert("RGBa"))[..., [2, 1, 0, 3]].copy(order="C")
        ih, iw = arr.shape[:2]
        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = iw
        bmi.bmiHeader.biHeight = -ih
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        screen = user32.GetDC(None)
        mem = gdi32.CreateCompatibleDC(screen)
        bits = ctypes.c_void_p()
        hbmp = gdi32.CreateDIBSection(screen, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
        ctypes.memmove(bits, arr.ctypes.data, arr.nbytes)
        old = gdi32.SelectObject(mem, hbmp)
        blend = BLENDFUNCTION(AC_SRC_OVER, 0, int(state["alpha"]), AC_SRC_ALPHA)
        user32.UpdateLayeredWindow(state["hwnd"], screen, ctypes.byref(W.POINT(x, y)), ctypes.byref(W.SIZE(iw, ih)), mem,
                                   ctypes.byref(W.POINT(0, 0)), 0, ctypes.byref(blend), ULW_ALPHA)
        gdi32.SelectObject(mem, old)
        gdi32.DeleteObject(hbmp)
        gdi32.DeleteDC(mem)
        user32.ReleaseDC(None, screen)
        state["last"] = img

    def redraw():
        push(ui.render(scale))

    def close():
        if not state["closing"]:
            state["closing"] = True
            user32.DestroyWindow(state["hwnd"])

    def apply(effects):
        for e in effects:
            if e == "close":
                close()
            elif e == "hide":
                state["hidden"] = True
                user32.ShowWindow(state["hwnd"], 0)
            elif e == "redraw":
                redraw()
            elif e == "open_panel":
                open_in_panel(model.files)
            elif e == "reveal":
                reveal(model.outputs)
            elif e == "open_output":
                try:
                    open_path(model.outputs)
                except Exception as ex:
                    message_box(T("Dosya açılamadı: {e}", e=ex), icon=0x30)
            elif e.startswith("convert:"):
                state["done_at"] = None
                threading.Thread(target=convert_worker, args=(model, e.split(":", 1)[1]), daemon=True).start()

    def lp_xy(lparam):
        return ctypes.c_short(lparam & 0xFFFF).value / scale, ctypes.c_short((lparam >> 16) & 0xFFFF).value / scale

    @WNDPROC
    def wndproc(hwnd, msg, wparam, lparam):
        try:
            if msg == WM_MOUSEMOVE:
                if ui.move(*lp_xy(lparam)):
                    redraw()
                return 0
            if msg == WM_SETCURSOR:
                user32.SetCursor(user32.LoadCursorW(None, ctypes.c_void_p(IDC_HAND if ui.hover is not None else IDC_ARROW)))
                return 1
            if msg == WM_LBUTTONUP:
                apply(ui.click(*lp_xy(lparam)))
                return 0
            if msg == WM_RBUTTONUP:
                if model.state != "work":
                    close()
                return 0
            if msg == WM_KEYDOWN:
                apply(ui.key(int(wparam)))
                return 0
            if msg == WM_CHAR:
                if wparam >= 0x20:
                    apply(ui.char(chr(wparam)))
                return 0
            if msg == WM_ACTIVATE:
                if (wparam & 0xFFFF) == 0 and model.state in ("idle", "done", "err") and state["alpha"] >= 255:
                    close()
                return 0
            if msg == WM_TIMER:
                el = time.time() - state["t0"]
                job = model.job
                if model.state == "work" and job is not None:
                    model.progress = max(model.progress, min(99.0, float(job.progress)))
                # if the window couldn't get focus: close on a click outside
                if model.state != "work" and state["alpha"] >= 255 and \
                        (user32.GetAsyncKeyState(0x01) & 0x8000 or user32.GetAsyncKeyState(0x02) & 0x8000):
                    cp = W.POINT()
                    user32.GetCursorPos(ctypes.byref(cp))
                    if ui.hit((cp.x - x) / scale, (cp.y - y) / scale) is None:
                        close()
                        return 0
                if state["alpha"] < 255:
                    push(state["last"] if state["last"] is not None else ui.render(scale), min(255, int(el / 0.12 * 255)))
                if model.state == "work":
                    redraw()
                elif model.state == "idle" and ui.query:
                    redraw()                       # blink the caret
                elif model.state in ("done", "err"):
                    if state["done_at"] is None:
                        state["done_at"] = time.time()
                        redraw()
                        if state["hidden"]:
                            if model.state == "err":
                                message_box(T("Dönüştürülemedi:\n\n{msg}", msg=T(model.message)), icon=0x10)
                            close()
                    elif model.state == "done" and time.time() - state["done_at"] > 20 and ui.hover is None:
                        close()
                return 0
            if msg == WM_DESTROY:
                user32.PostQuitMessage(0)
                return 0
        except Exception:
            log(traceback.format_exc())
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    cls_name = "FileKnifePanel"
    with _class_lock:
        cls = WNDCLASSEXW()
        cls.cbSize = ctypes.sizeof(WNDCLASSEXW)
        cls.lpfnWndProc = WNDPROC(_static_wndproc)
        cls.hInstance = hinst
        cls.lpszClassName = cls_name
        cls.hCursor = user32.LoadCursorW(None, ctypes.c_void_p(IDC_ARROW))
        if not _class_registered["ok"]:
            _class_registered["proc"] = cls.lpfnWndProc
            user32.RegisterClassExW(ctypes.byref(cls))
            _class_registered["ok"] = True
    hwnd = user32.CreateWindowExW(WS_EX_LAYERED | WS_EX_TOPMOST | WS_EX_TOOLWINDOW, cls_name, "FileKnife ile Dönüştür",
                                  WS_POPUP, x, y, w, h, None, None, hinst, None)
    if not hwnd:
        raise OSError(f"Pencere oluşturulamadı ({ctypes.get_last_error()})")
    _wndprocs[hwnd] = wndproc
    state["hwnd"] = hwnd
    push(ui.render(scale), 0)
    user32.ShowWindow(hwnd, 5)
    # Take focus: briefly attaching to the foreground window's thread gets around the SetForegroundWindow restriction.
    fg = user32.GetForegroundWindow()
    fg_tid = user32.GetWindowThreadProcessId(fg, None) if fg else 0
    me = kernel32.GetCurrentThreadId()
    attached = bool(fg_tid and fg_tid != me and user32.AttachThreadInput(me, fg_tid, True))
    user32.BringWindowToTop(hwnd)
    user32.SetForegroundWindow(hwnd)
    user32.SetFocus(hwnd)
    if attached:
        user32.AttachThreadInput(me, fg_tid, False)
    user32.SetTimer(hwnd, 1, 40, None)
    msg = W.MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        user32.TranslateMessage(ctypes.byref(msg))
        user32.DispatchMessageW(ctypes.byref(msg))
    _wndprocs.pop(hwnd, None)
    # if the window closed while a conversion is running, wait for it to finish
    while model.state == "work":
        time.sleep(0.2)


# Several panels can open in one process (Shift+click listener), so the window class is registered once;
# messages are routed to the right panel by window handle.
_wndprocs: dict = {}


def _static_wndproc(hwnd, msg, wparam, lparam):
    proc = _wndprocs.get(hwnd)
    if proc is not None:
        return proc(hwnd, msg, wparam, lparam)
    import ctypes
    return ctypes.windll.user32.DefWindowProcW(hwnd, msg, wparam, lparam)


def _install_defproc_types():
    if IS_WIN:
        import ctypes
        from ctypes import wintypes as W
        u = ctypes.windll.user32
        u.DefWindowProcW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]
        u.DefWindowProcW.restype = ctypes.c_ssize_t


_install_defproc_types()


def show_panel(files: list[str], anchor: tuple[int, int] | None = None) -> bool:
    """Opens the panel from long-running processes such as the Shift+click listener. Returns when the panel closes."""
    files = dedupe_files(files)
    if not files:
        return False
    log("Panel: " + " | ".join(files[:5]) + (f" (+{len(files) - 5})" if len(files) > 5 else ""))
    model = Model(files)
    try:
        run_window(model, anchor)
    except Exception:
        log(traceback.format_exc())
        open_in_panel(model.files)
    return True


# ====================================================================== preview (development / tests)
def preview_sheet(files: list[str], out: Path, dark: bool = False):
    """Shows every panel state in a single PNG."""
    from PIL import Image
    m = Model(files)
    shots = []
    scenarios = [("idle", None, "", 0), ("idle", ("cell", 2), "", 1), ("idle", None, "p", 0), ("work", None, "", 0),
                 ("done", "reveal", "", 0), ("err", None, "", 0)]
    for st, hover, q, focus in scenarios:
        ui = PanelUI(m, dark=dark)
        ui.query, ui.focus = q, focus
        m.state = st
        m.progress = 63
        m.target = m.targets[0]["fmt"] if m.targets else "pdf"
        m.outputs = [Path(files[0])]
        m.message = "ffmpeg bulunamadı. Ayarlar sayfasından eksik bileşeni kurup tekrar deneyin."
        ui.render(1.0)
        ui.hover = hover
        shots.append(ui.render(1.0))
    m.state = "idle"
    W, H = shots[0].size
    bg = (20, 24, 22, 255) if dark else (226, 229, 223, 255)
    sheet = Image.new("RGBA", (W * 3, H * 2), bg)
    for i, im in enumerate(shots):
        sheet.alpha_composite(im, ((i % 3) * W, (i // 3) * H))
    sheet.save(out)
    return out


# ====================================================================== entry
def main(argv: list[str]) -> int:
    if "--onizleme" in argv:
        out = Path(argv[argv.index("--onizleme") + 1])
        files = [a for a in argv if os.path.isfile(a) and a != str(out)]
        preview_sheet(files, out, dark="--koyu" in argv)
        return 0
    files = [a for a in argv if not a.startswith("--")]
    files = collect_paths(files)
    if files is None:
        return 0
    if not files:
        message_box(T("Dönüştürülecek dosya bulunamadı."), icon=0x30)
        return 1
    log("Menü: " + " | ".join(files[:5]) + (f" (+{len(files) - 5})" if len(files) > 5 else ""))
    model = Model(files)
    if IS_WIN:
        try:
            run_window(model)
            return 0
        except Exception:
            log(traceback.format_exc())
    open_in_panel(model.files)       # fallback: open the files in the app
    return 0


if __name__ == "__main__":
    if sys.stdout is None or sys.stderr is None:
        sys.stdout = sys.stderr = open(LOG, "a", encoding="utf-8", buffering=1)
    try:
        sys.exit(main(sys.argv[1:]))
    except Exception as e:
        log(traceback.format_exc())
        message_box(T("Beklenmeyen hata: {e}\n\nAyrıntılar: data\\panel.log", e=e), icon=0x10)
