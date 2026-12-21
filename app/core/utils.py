"""Shared helpers: folders, file names, external programs, running ffmpeg."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
from pathlib import Path

from ..runtime import DATA, RES

BASE = RES                     # read-only resources (static/); writable data lives under DATA
UPLOADS = DATA / "uploads"
JOBS = DATA / "jobs"
CACHE = DATA / "cache"
BIN = DATA / "bin"
MODELS = DATA / "models"
for _d in (DATA, UPLOADS, JOBS, CACHE, BIN, MODELS):
    _d.mkdir(parents=True, exist_ok=True)

IS_WIN = os.name == "nt"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if IS_WIN else 0


class ToolError(Exception):
    """Readable error shown to the user."""


class Cancelled(Exception):
    pass


# ---------------------------------------------------------------- file names
_BAD = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def safe_name(name: str, default: str = "dosya") -> str:
    name = unicodedata.normalize("NFC", str(name or "")).strip()
    name = name.replace("\\", "/").split("/")[-1]
    name = _BAD.sub("_", name).strip(" .")
    if not name:
        name = default
    if len(name) > 150:
        stem, ext = os.path.splitext(name)
        name = stem[: 150 - len(ext)] + ext
    if name.upper().split(".")[0] in {"CON", "PRN", "AUX", "NUL", "COM1", "LPT1"}:
        name = "_" + name
    return name


def unique_path(folder: Path, name: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    name = safe_name(name)
    p = folder / name
    if not p.exists():
        return p
    stem, ext = os.path.splitext(name)
    i = 2
    while True:
        p = folder / f"{stem} ({i}){ext}"
        if not p.exists():
            return p
        i += 1


def stem(p) -> str:
    return Path(p).stem


def ext(p) -> str:
    return Path(p).suffix.lower().lstrip(".")


def human(n: float) -> str:
    n = float(n or 0)
    for unit in ("B", "KB", "MB", "GB"):
        if abs(n) < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.2f} {unit}".replace(".", ",")
        n /= 1024
    return str(n)


TR_MAP = str.maketrans({
    "ç": "c", "Ç": "C", "ğ": "g", "Ğ": "G", "ı": "i", "İ": "I", "ö": "o", "Ö": "O",
    "ş": "s", "Ş": "S", "ü": "u", "Ü": "U", "â": "a", "Â": "A", "î": "i", "û": "u",
})


def tr_ascii(s: str) -> str:
    s = s.translate(TR_MAP)
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()


def slugify(s: str, sep: str = "-") -> str:
    s = tr_ascii(s).lower()
    s = re.sub(r"[^a-z0-9]+", sep, s)
    return s.strip(sep)


def tr_lower(s: str) -> str:
    return s.replace("I", "ı").replace("İ", "i").lower()


def tr_upper(s: str) -> str:
    return s.replace("i", "İ").replace("ı", "I").upper()


def tr_title(s: str) -> str:
    return " ".join(tr_upper(w[:1]) + tr_lower(w[1:]) for w in s.split(" "))


# ------------------------------------------------------------ external programs
def _first_existing(cands):
    for c in cands:
        if c and Path(c).is_file():
            return str(c)
    return None


def _pf_paths(*rel):
    roots = [os.environ.get("ProgramFiles", r"C:\Program Files"),
             os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
             os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs")]
    return [os.path.join(r, *rel) for r in roots if r]


_exe_cache: dict = {}


def _cached(key, fn):
    v = _exe_cache.get(key)
    if v is None or (v and not Path(v).exists()):
        v = fn() or ""
        _exe_cache[key] = v
    return v or None


def reset_exe_cache():
    _exe_cache.clear()


def ffmpeg_exe():
    def f():
        local = BIN / ("ffmpeg.exe" if IS_WIN else "ffmpeg")
        if local.exists():
            return str(local)
        w = shutil.which("ffmpeg")
        if w:
            return w
        try:
            import imageio_ffmpeg
            return imageio_ffmpeg.get_ffmpeg_exe()
        except Exception:
            return None
    return _cached("ffmpeg", f)


def ffmpeg_dir():
    """Returns a folder containing a file named 'ffmpeg' for tools like yt-dlp."""
    w = shutil.which("ffmpeg")
    if w:
        return str(Path(w).parent)
    local = BIN / ("ffmpeg.exe" if IS_WIN else "ffmpeg")
    if not local.exists():
        src = ffmpeg_exe()
        if not src:
            return None
        shutil.copy2(src, local)
        if not IS_WIN:
            local.chmod(0o755)
    return str(BIN)


def tesseract_exe():
    return _cached("tesseract", lambda: shutil.which("tesseract") or _first_existing(
        _pf_paths("Tesseract-OCR", "tesseract.exe")))


def soffice_exe():
    return _cached("soffice", lambda: shutil.which("soffice") or shutil.which("libreoffice") or _first_existing(
        _pf_paths("LibreOffice", "program", "soffice.exe")))


def sevenzip_exe():
    return _cached("7z", lambda: shutil.which("7z") or shutil.which("7za") or _first_existing(
        _pf_paths("7-Zip", "7z.exe")))


def unrar_exe():
    return _cached("unrar", lambda: shutil.which("unrar") or shutil.which("UnRAR") or _first_existing(
        _pf_paths("WinRAR", "UnRAR.exe")))


def chromium_exe():
    """Microsoft Edge or Google Chrome (for SVG rendering and the app window)."""
    def f():
        for rel in (("Microsoft", "Edge", "Application", "msedge.exe"), ("Google", "Chrome", "Application", "chrome.exe")):
            p = _first_existing(_pf_paths(*rel))
            if p:
                return p
        for n in ("msedge", "microsoft-edge", "google-chrome", "chromium", "chromium-browser", "chrome"):
            w = shutil.which(n)
            if w:
                return w
        return None
    return _cached("chromium", f)


def ms_word_available() -> bool:
    if not IS_WIN:
        return False
    try:
        import winreg
        winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, r"Word.Application")
        return True
    except Exception:
        return False


def ms_excel_available() -> bool:
    if not IS_WIN:
        return False
    try:
        import winreg
        winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, r"Excel.Application")
        return True
    except Exception:
        return False


def font_path(bold: bool = False):
    win = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    cands = ([os.path.join(win, "arialbd.ttf"), os.path.join(win, "segoeuib.ttf"),
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
              "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"] if bold else
             [os.path.join(win, "arial.ttf"), os.path.join(win, "segoeui.ttf"),
              "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
              "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
              "/System/Library/Fonts/Supplemental/Arial.ttf"])
    return _first_existing(cands)


def pil_font(size: int, bold: bool = False):
    from PIL import ImageFont
    fp = font_path(bold)
    try:
        return ImageFont.truetype(fp, size) if fp else ImageFont.load_default(size)
    except Exception:
        return ImageFont.load_default()


_rl_font = None


def rl_font(bold: bool = False) -> str:
    """Registers a font with Turkish character support for ReportLab and returns its name (<b> tags work too)."""
    global _rl_font
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    if _rl_font is None:
        _rl_font = False
        fr, fb = font_path(False), font_path(True)
        try:
            if fr:
                pdfmetrics.registerFont(TTFont("TRFont", fr))
                pdfmetrics.registerFont(TTFont("TRFontB", fb or fr))
                pdfmetrics.registerFontFamily("TRFont", normal="TRFont", bold="TRFontB", italic="TRFont", boldItalic="TRFontB")
                _rl_font = True
        except Exception:
            _rl_font = False
    if _rl_font:
        return "TRFontB" if bold else "TRFont"
    return "Helvetica-Bold" if bold else "Helvetica"


# ------------------------------------------------------------------- time
def parse_time(s) -> float:
    if s is None:
        return 0.0
    s = str(s).strip().replace(",", ".")
    if not s:
        return 0.0
    parts = s.split(":")
    try:
        parts = [float(x) for x in parts]
    except ValueError:
        raise ToolError(f"Geçersiz zaman: '{s}'. Örnek: 1:30 veya 00:01:30.5 veya 90")
    sec = 0.0
    for x in parts:
        sec = sec * 60 + x
    return sec


def fmt_time(sec: float) -> str:
    sec = max(0.0, float(sec))
    h = int(sec // 3600)
    m = int(sec % 3600 // 60)
    s = sec - h * 3600 - m * 60
    return f"{h:02d}:{m:02d}:{s:06.3f}"


# ------------------------------------------------------------------- ffmpeg
def need_ffmpeg():
    exe = ffmpeg_exe()
    if not exe:
        raise ToolError("FFmpeg bulunamadı. 'imageio-ffmpeg' paketini kurun (start.bat otomatik kurar).")
    return exe


def media_info(path) -> dict:
    """Duration, resolution and audio/video stream info from ffmpeg -i output."""
    exe = need_ffmpeg()
    r = subprocess.run([exe, "-hide_banner", "-i", str(path)], capture_output=True,
                       creationflags=NO_WINDOW)
    txt = r.stderr.decode("utf-8", "replace")
    info = {"duration": 0.0, "width": 0, "height": 0, "has_video": False, "has_audio": False, "fps": 0.0}
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", txt)
    if m:
        info["duration"] = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    for line in txt.splitlines():
        if "Video:" in line and "attached pic" not in line and not info["has_video"]:
            info["has_video"] = True
            mm = re.search(r"\b(\d{2,5})x(\d{2,5})\b", line)
            if mm:
                info["width"], info["height"] = int(mm.group(1)), int(mm.group(2))
            mf = re.search(r"([\d.]+)\s*fps", line)
            if mf:
                info["fps"] = float(mf.group(1))
            mr = re.search(r"rotate\s*:\s*(-?\d+)", txt) or re.search(r"rotation of (-?\d+)", txt)
            if mr and abs(int(mr.group(1))) in (90, 270):
                info["width"], info["height"] = info["height"], info["width"]
        if "Audio:" in line:
            info["has_audio"] = True
    if not info["has_video"] and not info["has_audio"]:
        raise ToolError(f"Medya dosyası okunamadı: {Path(path).name}")
    return info


def run_ffmpeg(args, ctx=None, duration: float = 0.0, p0: float = 0, p1: float = 100, msg: str = ""):
    exe = need_ffmpeg()
    cmd = [exe, "-hide_banner", "-y", "-nostdin", "-progress", "pipe:1", "-nostats", *[str(a) for a in args]]
    err = tempfile.TemporaryFile()
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=err, creationflags=NO_WINDOW)
    try:
        for raw in proc.stdout:
            if ctx is not None and ctx.cancelled:
                proc.kill()
                raise Cancelled()
            line = raw.decode("utf-8", "replace").strip()
            if ctx is not None and duration > 0 and line.startswith("out_time_us="):
                try:
                    us = int(line.split("=", 1)[1])
                    frac = min(1.0, max(0.0, us / 1e6 / duration))
                    ctx.progress(p0 + (p1 - p0) * frac, msg or None)
                except ValueError:
                    pass
        proc.wait()
    finally:
        if proc.poll() is None:
            proc.kill()
    if proc.returncode != 0:
        err.seek(0)
        tail = err.read().decode("utf-8", "replace").strip().splitlines()[-6:]
        err.close()
        raise ToolError("FFmpeg hatası:\n" + "\n".join(tail))
    err.close()
    if ctx is not None:
        ctx.progress(p1, msg or None)


def run_cmd(cmd, timeout=None, cwd=None):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, timeout=timeout, cwd=cwd,
                       creationflags=NO_WINDOW)
    return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")


def open_in_explorer(path):
    path = str(path)
    if IS_WIN:
        os.startfile(path)  # noqa
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


def downloads_dir() -> Path:
    """The user's Downloads folder (finds the right path even if it was moved on Windows)."""
    if IS_WIN:
        try:
            import ctypes
            from ctypes import wintypes
            import uuid as _uuid

            class GUID(ctypes.Structure):
                _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                            ("Data4", wintypes.BYTE * 8)]
            u = _uuid.UUID("{374DE290-123F-4565-9164-39C4925E467B}")
            g = GUID(u.time_low, u.time_mid, u.time_hi_version, (wintypes.BYTE * 8)(*u.bytes[8:]))
            buf = ctypes.c_wchar_p()
            if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(buf)) == 0:
                p = Path(buf.value)
                ctypes.windll.ole32.CoTaskMemFree(buf)
                if p.is_dir():
                    return p
        except Exception:
            pass
    p = Path.home() / "Downloads"
    p.mkdir(parents=True, exist_ok=True)
    return p


def reveal_in_explorer(path):
    path = str(path)
    if IS_WIN:
        subprocess.Popen(["explorer", "/select,", path])
    else:
        open_in_explorer(Path(path).parent)


def dir_size(p: Path) -> int:
    total = 0
    for f in p.rglob("*"):
        try:
            if f.is_file():
                total += f.stat().st_size
        except OSError:
            pass
    return total


def cleanup_old(days: int):
    """Deletes uploads and job folders older than the given number of days."""
    if days <= 0:
        return 0
    limit = time.time() - days * 86400
    removed = 0
    for root in (UPLOADS, JOBS, CACHE):
        for d in root.iterdir():
            try:
                if d.stat().st_mtime < limit:
                    shutil.rmtree(d, ignore_errors=True) if d.is_dir() else d.unlink()
                    removed += 1
            except OSError:
                pass
    return removed


class Debounce:
    def __init__(self, interval=0.15):
        self.interval = interval
        self.last = 0.0
        self.lock = threading.Lock()

    def ok(self):
        now = time.time()
        with self.lock:
            if now - self.last >= self.interval:
                self.last = now
                return True
        return False
