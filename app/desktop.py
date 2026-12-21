"""FileKnife desktop app.

The desktop shortcut / FileKnife.exe runs this:
  1. starts the panel server inside this process (on a free local port, never shown to the user),
  2. opens the panel in its own native window (pywebview + Microsoft WebView2, built into Windows 10/11),
  3. stops everything when the window closes.

If a FileKnife window is already open, a second start just brings that window to the front (and passes on files).
Without pywebview / WebView2, it falls back to a separate server process and an Edge/Chrome app window.

Usage:
  pythonw -m app.desktop                       -> open the app
  pythonw -m app.desktop --ac "#/t/pdf_merge"  -> open at a page
  pythonw -m app.desktop --ice file1 file2     -> open with the files loaded into the Universal Converter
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
PORT_FILE = DATA / "port.txt"


def _saved_port() -> int:
    try:
        return int(PORT_FILE.read_text().strip())
    except Exception:
        return int(os.environ.get("ARAC_PORT", "8000"))


PORT = _saved_port()
URL = f"http://127.0.0.1:{PORT}"


def _set_port(port: int):
    global PORT, URL
    PORT, URL = port, f"http://127.0.0.1:{port}"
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


# ---------------------------------------------------------------- native window (default)
def _free_port() -> int:
    import socket
    for p in (8765, 8766, 8767, 0):
        with socket.socket() as so:
            try:
                so.bind(("127.0.0.1", p))
                return so.getsockname()[1]
            except OSError:
                continue
    return 0


class EmbeddedServer:
    """The panel server running in a thread of this process."""

    def __init__(self):
        import uvicorn
        from app.main import app
        self.port = _free_port()
        self.server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=self.port, log_level="warning",
                                                    timeout_keep_alive=30, lifespan="off"))
        self.server.install_signal_handlers = lambda: None
        self.thread = threading.Thread(target=self.server.run, daemon=True)

    def start(self, timeout: float = 60) -> bool:
        self.thread.start()
        end = time.time() + timeout
        while time.time() < end:
            if self.server.started:
                return True
            if not self.thread.is_alive():
                return False
            time.sleep(0.05)
        return False

    def stop(self):
        self.server.should_exit = True
        self.thread.join(timeout=5)


def _webview():
    try:
        import webview
        return webview
    except Exception as e:
        log(f"pywebview kullanılamıyor: {e}")
        return None


def _forward_to_running(path: str, files: list[str]) -> bool:
    """If a FileKnife window is already open, hand the request to it."""
    if not alive():
        return False
    try:
        if files:
            r = api("/api/local/import", {"paths": files}, timeout=120)
            path = f"/#/t/convert?ice={r['id']}"
        api("/api/app/show", {"path": path if path != "/" else ""}, timeout=5)
        return True
    except Exception as e:
        log(f"Açık pencereye iletilemedi: {e}")
        return False


def run_native(webview, path: str, files: list[str]) -> int:
    srv = EmbeddedServer()
    if not srv.start():
        _fatal("FileKnife başlatılamadı. Ayrıntılar: " + str(DATA / "app.log"))
        return 1
    _set_port(srv.port)
    PORT_FILE.write_text(str(srv.port), encoding="utf-8")
    from app import main as server_main
    server_main.NATIVE["base"] = URL
    _first_run_setup()
    _ensure_shift_listener()
    if files:
        try:
            r = api("/api/local/import", {"paths": files}, timeout=120)
            path = f"/#/t/convert?ice={r['id']}"
        except Exception as e:
            log(f"Dosya aktarılamadı: {e}")
    try:
        webview.settings["ALLOW_DOWNLOADS"] = True
        webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
    except Exception:
        pass
    win = webview.create_window("FileKnife", URL + path, width=1360, height=880, min_size=(900, 600),
                                background_color="#EBEDE8", text_select=True)
    server_main.NATIVE["window"] = win
    storage = DATA / "webview"
    storage.mkdir(parents=True, exist_ok=True)
    kw = {"private_mode": False, "storage_path": str(storage)}
    if IS_WIN:
        kw["gui"] = "edgechromium"
        icon = runtime.RES / "static" / "app.ico"
        if icon.exists():
            kw["icon"] = str(icon)
    try:
        webview.start(**kw)
    except TypeError:                       # older pywebview without icon/storage options
        kw.pop("icon", None)
        webview.start(**kw)
    server_main.NATIVE["window"] = None
    try:
        PORT_FILE.unlink()
    except OSError:
        pass
    srv.stop()
    return 0


def main(argv: list[str]) -> int:
    path = "/"
    files = []
    if "--ac" in argv:
        path = "/" + argv[argv.index("--ac") + 1].lstrip("/")
    if "--ice" in argv:
        files = [a for a in argv[argv.index("--ice") + 1:] if not a.startswith("--")]
    if "--restart" in argv:                 # wait for the old window to close
        for _ in range(40):
            if not alive():
                break
            time.sleep(0.25)
    elif _forward_to_running(path, files):
        return 0
    wv = _webview() if os.environ.get("FILEKNIFE_BROWSER_WINDOW") != "1" else None
    if wv is not None:
        try:
            return run_native(wv, path, files)
        except Exception:
            import traceback
            log("Yerel pencere açılamadı, tarayıcı penceresine geçiliyor:\n" + traceback.format_exc())
            if alive():
                return 1
    return run_browser_window(path, files)


def run_browser_window(path: str, files: list[str]) -> int:
    """Fallback: separate server process + Edge/Chrome app window."""
    _set_port(int(os.environ.get("ARAC_PORT", "8000")))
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
