"""Runtime: are we running from source (python) or from the packaged FileKnife.exe?

The packaged build has a single FileKnife.exe; the server, the conversion panel and the Shift+click listener are
started with different commands of the same exe (see app/entry.py). This module builds launch commands for both cases.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

FROZEN = bool(getattr(sys, "frozen", False))
IS_WIN = os.name == "nt"

# Resources (static/, app/): the bundle folder in the exe, the project folder in source
RES = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
# Writable app folder: next to the exe in the exe, the project folder in source
HOME = Path(sys.executable).resolve().parent if FROZEN else Path(__file__).resolve().parents[1]
DATA = Path(os.environ.get("FILEKNIFE_DATA") or (HOME / "data"))

# Command names (exe) <-> module / script (source)
_MODES = {
    "desktop": ("-m", "app.desktop"),
    "server": ("-m", "app"),
    "panel": (str(HOME / "context_menu.pyw"),),
    "shift": (str(HOME / "shift_click.pyw"),),
    "install": ("-m", "app.install"),
}


def python(windowless: bool = True) -> str:
    exe = Path(sys.executable)
    if IS_WIN and not FROZEN:
        cand = exe.with_name("pythonw.exe" if windowless else "python.exe")
        if cand.exists():
            return str(cand)
    return str(exe)


def command(mode: str, *args: str, windowless: bool = True) -> list[str]:
    """Command line that starts the given component."""
    if FROZEN:
        return [sys.executable, f"--{mode}", *args]
    return [python(windowless), *_MODES[mode], *args]


def target_and_args(mode: str, *args: str) -> tuple[str, str]:
    """Target program and arguments for a shortcut (.lnk)."""
    cmd = command(mode, *args)
    return cmd[0], " ".join(a if a.startswith("-") else f'"{a}"' for a in cmd[1:])
