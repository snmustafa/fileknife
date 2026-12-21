"""FileKnife.exe entry point (PyInstaller). One exe runs a different component per command:

  FileKnife.exe                      -> desktop app (starts the server, opens the window)
  FileKnife.exe --server             -> server only (http://localhost:8000)
  FileKnife.exe --panel file...      -> conversion panel (right-click / Send To menu)
  FileKnife.exe --shift              -> Shift + click listener
  FileKnife.exe --install [--context-menu] [--shift] [--no-shortcuts] [--quiet]
                                     -> shortcuts, Shift + click and optional right-click menu
  FileKnife.exe --uninstall          -> removes everything
"""
from __future__ import annotations

import multiprocessing
import os
import sys


def _log_to(name: str):
    if sys.stdout is None or sys.stderr is None:
        from app import runtime
        runtime.DATA.mkdir(parents=True, exist_ok=True)
        sys.stdout = sys.stderr = open(runtime.DATA / name, "a", encoding="utf-8", buffering=1)


def main() -> int:
    multiprocessing.freeze_support()
    argv = sys.argv[1:]
    mode = argv[0] if argv and argv[0].startswith("--") else "--desktop"
    rest = argv[1:] if argv and argv[0] == mode else argv
    from app import runtime
    os.chdir(runtime.HOME)
    if mode == "--server":
        _log_to("server.log")
        from app.__main__ import main as server_main
        return server_main()
    if mode == "--panel":
        _log_to("panel.log")
        from app import shell
        try:
            return shell.main(rest)
        except Exception as e:  # noqa: BLE001
            import traceback
            shell.log(traceback.format_exc())
            shell.message_box(f"Beklenmeyen hata: {e}", icon=0x10)
            return 1
    if mode == "--shift":
        _log_to("shift_click.log")
        from app import shift_click
        return shift_click.main(rest)
    if mode in ("--install", "--uninstall"):
        _log_to("setup.log")
        from app import install
        try:
            if mode == "--install":
                msg = install.install("--shift" in rest, context=bool({"--context-menu", "--sag-tik"} & set(rest)),
                                      app_links="--no-shortcuts" not in rest)
                runtime.DATA.mkdir(parents=True, exist_ok=True)
                (runtime.DATA / "kurulum.ok").write_text("installer", encoding="utf-8")   # skip first-run setup
            else:
                msg = install.uninstall()
        except Exception as e:  # noqa: BLE001
            msg = f"Hata: {e}"
        print(msg)
        if install.IS_WIN and not ({"--quiet", "--sessiz"} & set(rest)):
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, msg, "FileKnife", 0x40)
        return 0
    _log_to("app.log")
    from app import desktop
    return desktop.main([a for a in rest if a != "--desktop"])


if __name__ == "__main__":
    sys.exit(main())
