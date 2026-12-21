"""FileKnife desktop app.

The desktop shortcut runs this file without a console (pythonw):
  1. starts the panel server in the background if it isn't running (and handles restart requests),
  2. opens the panel in its own window instead of a browser tab (Microsoft Edge "app window"),
  3. stops the server when the window closes.

Usage:
  pythonw -m app.desktop                 -> open the panel
  pythonw -m app.desktop --ac "#/t/pdf_merge"
  pythonw -m app.desktop --ice file1 file2   -> open with the files loaded into the Universal Converter
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))
from app import runtime  # noqa: E402

DATA = runtime.DATA
DATA.mkdir(parents=True, exist_ok=True)
LOG = DATA / "app.log"
PORT = int(os.environ.get("ARAC_PORT", "8000"))
URL = f"http://localhost:{PORT}"
IS_WIN = os.name == "nt"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if IS_WIN else 0


def log(msg: str):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
    except Exception:
        pass


def api(path: str, body: dict | None = None, timeout: float = 2.0):
    req = urllib.request.Request(URL + path, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", "X-Panel": "1"},
                                 method="POST" if body is not None else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def alive() -> bool:
    try:
        return api("/api/ping", timeout=0.8).get("app") == "fileknife"
    except Exception:
        return False


class ServerSupervisor:
    """Runs the server in a separate process; starts it again on a 'restart' request (exit code 3)."""

    def __init__(self):
        self.proc = None
        self.stop = False
        self.thread = threading.Thread(target=self._loop, daemon=True)

    def start(self):
        self.thread.start()

    def _loop(self):
        env = dict(os.environ, ARAC_NO_BROWSER="1", ARAC_PORT=str(PORT))
        while not self.stop:
            log("Sunucu başlatılıyor")
            self.proc = subprocess.Popen(runtime.command("server"), cwd=str(runtime.HOME), env=env, creationflags=NO_WINDOW)
            code = self.proc.wait()
            log(f"Sunucu kapandı (kod {code})")
            if code != 3 or self.stop:
                break
        self.stop = True

    def shutdown(self):
        self.stop = True
        if self.proc and self.proc.poll() is None:
            try:
                api("/api/system/quit", {}, timeout=1)
                self.proc.wait(timeout=5)
            except Exception:
                self.proc.terminate()


def find_browser() -> str | None:
    """Finds a browser that can open an app window (Edge first, then Chrome)."""
    if IS_WIN:
        roots = [os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), os.environ.get("ProgramFiles", r"C:\Program Files"),
                 os.environ.get("LOCALAPPDATA", "")]
        for rel in (("Microsoft", "Edge", "Application", "msedge.exe"), ("Google", "Chrome", "Application", "chrome.exe")):
            for r in roots:
                p = Path(r, *rel)
                if r and p.exists():
                    return str(p)
        try:
            import winreg
            for name in ("msedge.exe", "chrome.exe"):
                for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                    try:
                        k = winreg.OpenKey(hive, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{name}")
                        v, _ = winreg.QueryValueEx(k, "")
                        if v and Path(v).exists():
                            return v
                    except OSError:
                        pass
        except ImportError:
            pass
        return None
    for n in ("microsoft-edge", "google-chrome", "chromium", "chromium-browser"):
        w = shutil.which(n)
        if w:
            return w
    return None


PROFILE = DATA / "pencere"


def profile_in_use() -> bool:
    lock = PROFILE / "lockfile"
    if not lock.exists():
        return False
    try:
        lock.unlink()
        return False
    except PermissionError:
        return True
    except OSError:
        return True


def open_window(path: str = "/"):
    exe = find_browser()
    target = URL + path
    if not exe:
        webbrowser.open(target)
        return None
    PROFILE.mkdir(parents=True, exist_ok=True)
    args = [exe, f"--app={target}", f"--user-data-dir={PROFILE}", "--window-size=1440,920", "--no-first-run",
            "--no-default-browser-check", "--disable-features=Translate,msEdgeSidebarV2", "--lang=tr", "--disable-sync"]
    return subprocess.Popen(args)


def main(argv: list[str]) -> int:
    path = "/"
    files = []
    if "--ac" in argv:
        path = "/" + argv[argv.index("--ac") + 1].lstrip("/")
    if "--ice" in argv:
        files = [a for a in argv[argv.index("--ice") + 1:] if not a.startswith("--")]
    sup = None
    if not alive():
        sup = ServerSupervisor()
        sup.start()
        for _ in range(240):            # first start can take a few seconds
            if alive():
                break
            if sup.stop:
                _fatal("Panel sunucusu başlatılamadı. Ayrıntılar: data\\server.log\n\nKurulumu onarmak için install.bat'ı tekrar çalıştırın.")
                return 1
            time.sleep(0.25)
        else:
            _fatal("Panel sunucusu 60 saniyede açılamadı. Ayrıntılar: data\\server.log")
            sup.shutdown()
            return 1
    _first_run_setup()
    _ensure_shift_listener()
    if files:
        try:
            r = api("/api/local/import", {"paths": files}, timeout=120)
            path = f"/#/t/convert?ice={r['id']}"
        except Exception as e:
            log(f"Dosya aktarılamadı: {e}")
    proc = open_window(path)
    if sup is None:
        return 0                      # the server belongs to another window; we only opened a new window
    if proc is None:
        # Couldn't open an app window (no Edge/Chrome): the server stays up until the panel is shut down.
        while not sup.stop:
            time.sleep(1)
        return 0
    proc.wait()
    time.sleep(2)
    while profile_in_use() and not sup.stop:   # if the window was handed to another Edge process, wait for it to close
        time.sleep(2)
    sup.shutdown()
    return 0


def _first_run_setup():
    """On the first start of the exe build, creates shortcuts and turns on Shift+click (install.bat does this for source)."""
    marker = DATA / "kurulum.ok"
    if not (runtime.FROZEN and IS_WIN) or marker.exists():
        return
    try:
        from app import install
        log(install.install())
    except Exception as e:
        log(f"İlk kurulum yapılamadı: {e}")
    marker.write_text(time.strftime("%Y-%m-%d %H:%M:%S"), encoding="utf-8")


def _ensure_shift_listener():
    """Starts the listener if Shift+click is on and it isn't running (even if the Windows startup entry was removed)."""
    if not IS_WIN:
        return
    try:
        from app import shift_click
        if shift_click.enabled():
            shift_click.start_background()
    except Exception as e:
        log(f"Shift+tık dinleyicisi başlatılamadı: {e}")


def _fatal(msg: str):
    log(msg)
    if IS_WIN:
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, msg, "FileKnife", 0x10)
            return
        except Exception:
            pass
    print(msg, file=sys.stderr)


if __name__ == "__main__":
    if sys.stdout is None or sys.stderr is None:
        sys.stdout = sys.stderr = open(LOG, "a", encoding="utf-8", buffering=1)
    try:
        sys.exit(main(sys.argv[1:]))
    except Exception as e:  # unexpected error: show it to the user
        import traceback
        log(traceback.format_exc())
        _fatal(f"Beklenmeyen hata: {e}\n\nAyrıntılar: data\\app.log")
        sys.exit(1)
