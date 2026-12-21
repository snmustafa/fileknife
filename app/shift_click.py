"""Conversion panel with Shift + click.

A small background listener (starts when you sign in to Windows, shows no window):
when you left-click a file in File Explorer or on the desktop while holding Shift, the FileKnife conversion panel
opens next to it. No right-click menu needed.

Selection rule:
  * If several files were selected before Shift was pressed and the clicked file is one of them -> all selected files.
  * Otherwise -> only the clicked file. (Explorer's Shift+click range selection is undone.)
  * Folders, unsupported file types and clicks outside the file list are left alone.

Usage:
  pythonw shift_click.pyw          -> starts the listener (exits at once if it is already running)
  python -m app.shift_click stop   -> stops the running listener
"""
from __future__ import annotations

import json
import os
import queue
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
LOG = DATA / "shift_click.log"
SETTINGS_FILE = DATA / "settings.json"
IS_WIN = os.name == "nt"

MUTEX_NAME = "Local\\FileKnifeShiftClick"
QUIT_EVENT = "Local\\FileKnifeShiftClickQuit"
EXPLORER_TOPS = {"CabinetWClass", "ExploreWClass", "Progman", "WorkerW"}
DESKTOP_TOPS = {"Progman", "WorkerW"}
VIEW_CLASS = "SHELLDLL_DefView"
DRAG_TOLERANCE = 6          # px: moving further counts as a drag
DEBOUNCE = 0.6              # s: prevents opening twice in a row


def log(msg: str):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
    except Exception:
        pass


# ====================================================================== settings
def read_settings() -> dict:
    try:
        return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def write_setting(key: str, value) -> dict:
    s = read_settings()
    s[key] = value
    SETTINGS_FILE.write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")
    return s


def enabled() -> bool:
    return bool(read_settings().get("shift_click", True))


class _CachedFlag:
    """Reads the settings file at most every two seconds (less disk access inside the hook)."""

    def __init__(self, fn, ttl=2.0):
        self.fn, self.ttl, self.t, self.v = fn, ttl, 0.0, True

    def __call__(self):
        now = time.time()
        if now - self.t > self.ttl:
            try:
                self.v = self.fn()
            except Exception:
                pass
            self.t = now
        return self.v


# ====================================================================== pure logic (testable)
_SUPPORTED: set[str] | None = None


def supported_exts() -> set[str]:
    global _SUPPORTED
    if _SUPPORTED is None:
        from app.tools import convert_hub as ch
        _SUPPORTED = set(ch.IMG_IN + ch.VID_IN + ch.AUD_IN + ch.TABLE_IN + ch.DATA_IN + ch.DOC_IN + ch.FONT_IN + ch.SUB_IN + ch.ARCH_IN)
    return _SUPPORTED


def is_supported(path: str) -> bool:
    from app.tools import convert_hub as ch
    return os.path.isfile(path) and ch.norm_ext(os.path.basename(path)) in supported_exts()


def is_file_view(chain: list[str]) -> bool:
    """chain: class names from the clicked window up to the top-level window. Is it inside the file list?"""
    return bool(chain) and chain[-1] in EXPLORER_TOPS and VIEW_CLASS in chain[:-1]


def _key(p: str) -> str:
    return os.path.normcase(os.path.abspath(p))


def decide_files(clicked: str | None, before: list[str]) -> list[str]:
    """Decides which files to open in the panel (the selection rule at the top of this module)."""
    if not clicked or not is_supported(clicked):
        return []
    before = [p for p in before if os.path.isfile(p)]
    if len(before) > 1 and _key(clicked) in {_key(p) for p in before}:
        files = [p for p in before if is_supported(p)]
        return files or [clicked]
    return [clicked]


def moved_too_far(a: tuple[int, int], b: tuple[int, int]) -> bool:
    return abs(a[0] - b[0]) > DRAG_TOLERANCE or abs(a[1] - b[1]) > DRAG_TOLERANCE


# ====================================================================== File Explorer (COM)
class ExplorerBridge:
    """Reads and changes File Explorer selections via Shell.Application. Use only on the COM thread."""

    def __init__(self):
        import pythoncom
        import win32com.client
        pythoncom.CoInitialize()
        self.pythoncom = pythoncom
        self.client = win32com.client
        self.shell = win32com.client.Dispatch("Shell.Application")

    def _desktop_view(self):
        pc, cl = self.pythoncom, self.client
        try:
            hwnd = cl.VARIANT(pc.VT_BYREF | pc.VT_I4, 0)
            w = self.shell.Windows().FindWindowSW(cl.VARIANT(pc.VT_I4, 0), cl.VARIANT(pc.VT_EMPTY, None), 8, hwnd, 1)
            return w.Document if w is not None else None
        except Exception:
            log("Masaüstü görünümü alınamadı:\n" + traceback.format_exc())
            return None

    def view_for(self, top: int, top_class: str, title: str):
        if top_class in DESKTOP_TOPS:
            return self._desktop_view()
        cands = []
        for w in self.shell.Windows():
            try:
                if int(w.HWND) == int(top):
                    cands.append(w)
            except Exception:
                continue
        if not cands:
            return None
        if len(cands) > 1:                           # Windows 11 tabs: find the active tab from the window title
            for w in cands:
                try:
                    name = w.LocationName or ""
                    if name and title.startswith(name):
                        return w.Document
                except Exception:
                    continue
        try:
            return cands[0].Document
        except Exception:
            return None

    @staticmethod
    def selected(doc) -> list[str]:
        out = []
        try:
            items = doc.SelectedItems()
            for i in range(items.Count):
                try:
                    out.append(items.Item(i).Path)
                except Exception:
                    pass
        except Exception:
            pass
        return out

    @staticmethod
    def focused(doc) -> str | None:
        try:
            it = doc.FocusedItem
            return it.Path if it is not None else None
        except Exception:
            return None

    @staticmethod
    def select_only(doc, files: list[str]):
        """Undoes Explorer's Shift+click range selection: only the files opened in the panel stay selected."""
        try:
            folder = doc.Folder
            for i, p in enumerate(files):
                item = folder.ParseName(os.path.basename(p))
                if item is not None:
                    doc.SelectItem(item, (1 | 4 | 8 | 16) if i == 0 else 1)
        except Exception:
            pass


# ====================================================================== listener
class Listener:
    def __init__(self):
        self.q: queue.Queue = queue.Queue()
        self.pending = None
        self.last_open = 0.0
        self.snapshots: dict[int, tuple[float, list[str]]] = {}
        self.is_enabled = _CachedFlag(enabled)
        self.main_tid = 0
        self.stop = threading.Event()

    # ---------------------------------------------------------------- helpers (Win32)
    def _setup_win32(self):
        import ctypes
        from ctypes import wintypes as W
        self.ctypes, self.W = ctypes, W
        u = ctypes.WinDLL("user32", use_last_error=True)
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        self.u, self.k = u, k
        try:
            ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)
        except Exception:
            try:
                u.SetProcessDPIAware()
            except Exception:
                pass

        class MSLLHOOKSTRUCT(ctypes.Structure):
            _fields_ = [("pt", W.POINT), ("mouseData", W.DWORD), ("flags", W.DWORD), ("time", W.DWORD),
                        ("dwExtraInfo", ctypes.c_size_t)]
        self.MSLL = MSLLHOOKSTRUCT
        self.LRESULT = ctypes.c_ssize_t
        self.HOOKPROC = ctypes.WINFUNCTYPE(self.LRESULT, ctypes.c_int, W.WPARAM, W.LPARAM)
        u.SetWindowsHookExW.argtypes = [ctypes.c_int, self.HOOKPROC, W.HINSTANCE, W.DWORD]
        u.SetWindowsHookExW.restype = W.HHOOK
        u.CallNextHookEx.argtypes = [W.HHOOK, ctypes.c_int, W.WPARAM, W.LPARAM]
        u.CallNextHookEx.restype = self.LRESULT
        u.UnhookWindowsHookEx.argtypes = [W.HHOOK]
        u.WindowFromPoint.argtypes = [W.POINT]
        u.WindowFromPoint.restype = W.HWND
        u.GetAncestor.argtypes = [W.HWND, W.UINT]
        u.GetAncestor.restype = W.HWND
        u.GetParent.argtypes = [W.HWND]
        u.GetParent.restype = W.HWND
        u.GetClassNameW.argtypes = [W.HWND, W.LPWSTR, ctypes.c_int]
        u.GetWindowTextW.argtypes = [W.HWND, W.LPWSTR, ctypes.c_int]
        u.GetAsyncKeyState.argtypes = [ctypes.c_int]
        u.GetAsyncKeyState.restype = ctypes.c_short
        u.GetForegroundWindow.restype = W.HWND
        u.GetMessageW.argtypes = [ctypes.POINTER(W.MSG), W.HWND, W.UINT, W.UINT]
        u.PostThreadMessageW.argtypes = [W.DWORD, W.UINT, W.WPARAM, W.LPARAM]
        k.GetModuleHandleW.argtypes = [W.LPCWSTR]
        k.GetModuleHandleW.restype = W.HMODULE
        k.GetCurrentThreadId.restype = W.DWORD
        k.CreateMutexW.argtypes = [ctypes.c_void_p, W.BOOL, W.LPCWSTR]
        k.CreateMutexW.restype = W.HANDLE
        k.CreateEventW.argtypes = [ctypes.c_void_p, W.BOOL, W.BOOL, W.LPCWSTR]
        k.CreateEventW.restype = W.HANDLE
        k.WaitForSingleObject.argtypes = [W.HANDLE, W.DWORD]
        k.WaitForSingleObject.restype = W.DWORD

    def cls(self, hwnd) -> str:
        buf = self.ctypes.create_unicode_buffer(256)
        self.u.GetClassNameW(hwnd, buf, 256)
        return buf.value

    def title(self, hwnd) -> str:
        buf = self.ctypes.create_unicode_buffer(512)
        self.u.GetWindowTextW(hwnd, buf, 512)
        return buf.value

    def chain(self, hwnd) -> tuple[list[str], int]:
        names, top = [], hwnd
        h = hwnd
        for _ in range(12):
            if not h:
                break
            names.append(self.cls(h))
            top = h
            h = self.u.GetParent(h)
        root = self.u.GetAncestor(hwnd, 2) or top        # GA_ROOT
        if names and names[-1] != self.cls(root):
            names.append(self.cls(root))
        return names, root

    def down(self, vk) -> bool:
        return bool(self.u.GetAsyncKeyState(vk) & 0x8000)

    # ---------------------------------------------------------------- mouse hook (main thread)
    def hook_proc(self, ncode, wparam, lparam):
        try:
            if ncode == 0 and wparam in (0x0201, 0x0202):          # WM_LBUTTONDOWN / UP
                info = self.ctypes.cast(lparam, self.ctypes.POINTER(self.MSLL)).contents
                pt = (info.pt.x, info.pt.y)
                if wparam == 0x0201:
                    self.pending = None
                    if self.down(0x10) and not (self.down(0x11) or self.down(0x12) or self.down(0x5B) or self.down(0x5C)) \
                            and self.is_enabled():
                        hwnd = self.u.WindowFromPoint(info.pt)
                        names, root = self.chain(hwnd)
                        if is_file_view(names):
                            self.pending = (pt, root, names[-1], time.time())
                elif self.pending is not None:
                    p0, root, top_cls, t0 = self.pending
                    self.pending = None
                    if not moved_too_far(p0, pt) and time.time() - t0 < 1.5:
                        self.q.put(("click", pt, root, top_cls, self.title(root)))
        except Exception:
            log(traceback.format_exc())
        return self.u.CallNextHookEx(None, ncode, wparam, lparam)

    # ---------------------------------------------------------------- COM thread
    def worker(self):
        try:
            bridge = ExplorerBridge()
        except Exception:
            log("COM başlatılamadı (pywin32 kurulu mu?):\n" + traceback.format_exc())
            self.quit()
            return
        quit_evt = self.k.CreateEventW(None, True, False, QUIT_EVENT)
        shift_was = False
        while not self.stop.is_set():
            if quit_evt and self.k.WaitForSingleObject(quit_evt, 0) == 0:
                log("Durdurma isteği alındı")
                self.quit()
                return
            # When Shift goes down, remember the Explorer selection (before the click changes it into a range)
            shift_now = self.down(0x10)
            if shift_now and not shift_was and self.is_enabled():
                fg = self.u.GetForegroundWindow()
                top_cls = self.cls(fg) if fg else ""
                if top_cls in EXPLORER_TOPS:
                    try:
                        doc = bridge.view_for(fg, top_cls, self.title(fg))
                        if doc is not None:
                            self.snapshots[int(fg)] = (time.time(), bridge.selected(doc))
                    except Exception:
                        log(traceback.format_exc())
            shift_was = shift_now
            try:
                ev = self.q.get(timeout=0.04)
            except queue.Empty:
                continue
            try:
                self.handle_click(bridge, *ev[1:])
            except Exception:
                log(traceback.format_exc())

    def handle_click(self, bridge: ExplorerBridge, pt, root, top_cls, title):
        if time.time() - self.last_open < DEBOUNCE:
            return
        time.sleep(0.09)                                   # let Explorer handle the click
        doc = bridge.view_for(root, top_cls, title)
        if doc is None:
            log(f"Gezgin görünümü bulunamadı ({top_cls})")
            return
        clicked = bridge.focused(doc)
        after = bridge.selected(doc)
        if not after:                                      # clicked on empty space
            return
        snap_t, before = self.snapshots.get(int(root), (0.0, []))
        if time.time() - snap_t > 30:
            before = []
        files = decide_files(clicked, before)
        if not files:
            return
        bridge.select_only(doc, files)
        self.last_open = time.time()
        log("Shift+tık: " + " | ".join(files[:5]) + (f" (+{len(files) - 5})" if len(files) > 5 else ""))
        from app import shell
        threading.Thread(target=shell.show_panel, args=(files, pt), daemon=True).start()

    def quit(self):
        self.stop.set()
        if self.main_tid:
            self.u.PostThreadMessageW(self.main_tid, 0x0012, 0, 0)   # WM_QUIT

    # ---------------------------------------------------------------- run
    def run(self) -> int:
        self._setup_win32()
        mutex = self.k.CreateMutexW(None, False, MUTEX_NAME)
        if self.ctypes.get_last_error() == 183:            # ERROR_ALREADY_EXISTS
            return 0
        _ = mutex
        if not enabled():
            log("Shift+tık kapalı; dinleyici başlatılmadı")
            return 0
        # preload the panel modules so the first Shift+click opens without delay
        threading.Thread(target=_warm_up, daemon=True).start()
        self.main_tid = self.k.GetCurrentThreadId()
        proc = self.HOOKPROC(self.hook_proc)
        hook = self.u.SetWindowsHookExW(14, proc, self.k.GetModuleHandleW(None), 0)    # WH_MOUSE_LL
        if not hook:
            log(f"Fare kancası kurulamadı ({self.ctypes.get_last_error()})")
            return 1
        threading.Thread(target=self.worker, daemon=True).start()
        log("Dinleyici başladı")
        msg = self.W.MSG()
        try:
            while self.u.GetMessageW(self.ctypes.byref(msg), None, 0, 0) > 0:
                pass
        finally:
            self.u.UnhookWindowsHookEx(hook)
            log("Dinleyici kapandı")
        return 0


def _warm_up():
    try:
        from app import shell  # noqa: F401
        from app.core import registry
        from app.tools import convert_hub  # noqa: F401
        registry.load_tools()
        supported_exts()
        import numpy  # noqa: F401
        from PIL import Image  # noqa: F401
        shell.font(14)
    except Exception:
        log(traceback.format_exc())


# ====================================================================== process management (used by the panel and setup)
def is_running() -> bool:
    if not IS_WIN:
        return False
    import ctypes
    k = ctypes.windll.kernel32
    k.OpenMutexW.restype = ctypes.c_void_p
    h = k.OpenMutexW(0x00100000, False, MUTEX_NAME)          # SYNCHRONIZE
    if h:
        k.CloseHandle(ctypes.c_void_p(h))
        return True
    return False


def start_background() -> bool:
    """Starts the listener without a console. Does nothing if it is already running."""
    if not IS_WIN or is_running():
        return False
    import subprocess
    subprocess.Popen(runtime.command("shift"), cwd=str(runtime.HOME),
                     creationflags=getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return True


def stop_background() -> bool:
    if not IS_WIN:
        return False
    import ctypes
    k = ctypes.windll.kernel32
    k.OpenEventW.restype = ctypes.c_void_p
    h = k.OpenEventW(0x0002 | 0x00100000, False, QUIT_EVENT)  # EVENT_MODIFY_STATE | SYNCHRONIZE
    if not h:
        return False
    k.SetEvent(ctypes.c_void_p(h))
    k.CloseHandle(ctypes.c_void_p(h))
    return True


def main(argv: list[str]) -> int:
    if not IS_WIN:
        print("Shift+tık dinleyicisi yalnızca Windows'ta çalışır.")
        return 1
    if argv and argv[0] in ("durdur", "stop"):
        return 0 if stop_background() else 1
    return Listener().run()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
