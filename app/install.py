"""Windows desktop integration.

  python -m app.install install                    -> desktop + Start menu shortcut, Send To entry, Shift+click listener
  python -m app.install install --context-menu     -> also adds "Convert with FileKnife" to the right-click menu
  python -m app.install install --context-menu --shift  -> the right-click entry only shows with Shift + right-click
  python -m app.install uninstall                  -> removes everything

No admin rights needed (registered for the current user only).
"""
from __future__ import annotations

import base64
import os
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))
from app import runtime  # noqa: E402

ICON = (runtime.HOME / "FileKnife.exe") if runtime.FROZEN else (runtime.RES / "static" / "app.ico")
VERB = "FileKnifeDonustur"
VERB_TEXT = "FileKnife ile Dönüştür"
APP_NAME = "FileKnife"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE = "FileKnifeShiftTik"
IS_WIN = os.name == "nt"

# Right-click verb and shortcut names of the old version: kept only so setup/uninstall can delete them.
_OLD = bytes.fromhex("5341494c").decode()
LEGACY_VERBS = [_OLD + "Donustur"]
LEGACY_LINKS = [f"{_OLD} Araç Paneli.lnk", f"{_OLD} ile Dönüştür.lnk"]


def _ps(script: str) -> tuple[int, str]:
    enc = base64.b64encode(script.encode("utf-16-le")).decode()
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-EncodedCommand", enc],
                       capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace")


def _q(s) -> str:
    return "'" + str(s).replace("'", "''") + "'"


def input_extensions() -> list[str]:
    from app.tools import convert_hub as ch
    exts = set(ch.IMG_IN + ch.VID_IN + ch.AUD_IN + ch.TABLE_IN + ch.DATA_IN + ch.DOC_IN + ch.FONT_IN + ch.SUB_IN + ch.ARCH_IN)
    return sorted(exts)


def shortcuts(create: bool = True, app_links: bool = True) -> str:
    """Desktop + Start menu shortcuts (app_links) and the Send To entry. The installer makes its own app links."""
    target, args = runtime.target_and_args("desktop")
    tool_target, tool = runtime.target_and_args("panel")
    legacy = ", ".join(_q(n) for n in LEGACY_LINKS)
    cleanup = f"""
foreach ($dir in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'), [Environment]::GetFolderPath('SendTo'))) {{
  foreach ($n in @({legacy})) {{ $p = Join-Path $dir $n; if (Test-Path $p) {{ Remove-Item $p -Force }} }}
}}
"""
    desc = _q('Convert & edit files: PDF, images, video, audio, barcodes')
    app_lines = (f"Make (Join-Path ([Environment]::GetFolderPath('Desktop')) {_q(APP_NAME + '.lnk')}) {_q(target)} {_q(args)} {desc}\n"
                 f"Make (Join-Path ([Environment]::GetFolderPath('Programs')) {_q(APP_NAME + '.lnk')}) {_q(target)} {_q(args)} {desc}\n"
                 ) if app_links else ""
    if create:
        script = cleanup + f"""
$ws = New-Object -ComObject WScript.Shell
function Make($path, $target, $arguments, $desc) {{
  $l = $ws.CreateShortcut($path); $l.TargetPath = $target; $l.Arguments = $arguments
  $l.WorkingDirectory = {_q(runtime.HOME)}; $l.IconLocation = {_q(str(ICON) + ',0')}; $l.Description = $desc; $l.Save()
}}
{app_lines}Make (Join-Path ([Environment]::GetFolderPath('SendTo')) {_q(VERB_TEXT + '.lnk')}) {_q(tool_target)} {_q(tool)} {_q('Seçili dosyaları FileKnife ile dönüştür')}
"""
    else:
        script = cleanup + f"""
foreach ($p in @((Join-Path ([Environment]::GetFolderPath('Desktop')) {_q(APP_NAME + '.lnk')}),
                 (Join-Path ([Environment]::GetFolderPath('Programs')) {_q(APP_NAME + '.lnk')}),
                 (Join-Path ([Environment]::GetFolderPath('SendTo')) {_q(VERB_TEXT + '.lnk')}))) {{
  if (Test-Path $p) {{ Remove-Item $p -Force }}
}}
"""
    code, out = _ps(script)
    if code != 0:
        raise RuntimeError("Kısayollar oluşturulamadı: " + out.strip()[-400:])
    return out


def _delete_verb(winreg, ext: str, verb: str) -> bool:
    key = rf"Software\Classes\SystemFileAssociations\.{ext}\shell\{verb}"
    gone = False
    for sub in (key + r"\command", key):
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, sub)
            gone = gone or sub == key
        except OSError:
            pass
    return gone


def context_menu(install: bool = True, shift_only: bool = False) -> int:
    import winreg
    exe, *rest = runtime.command("panel")
    cmd = " ".join([f'"{exe}"', *[a if a.startswith("-") else f'"{a}"' for a in rest], '"%1"'])
    n = 0
    for ext in input_extensions():
        for old in LEGACY_VERBS:
            _delete_verb(winreg, ext, old)
        key = rf"Software\Classes\SystemFileAssociations\.{ext}\shell\{VERB}"
        if install:
            k = winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, key, 0, winreg.KEY_WRITE)
            winreg.SetValueEx(k, "MUIVerb", 0, winreg.REG_SZ, VERB_TEXT)
            winreg.SetValueEx(k, "Icon", 0, winreg.REG_SZ, f"{ICON},0")
            winreg.SetValueEx(k, "MultiSelectModel", 0, winreg.REG_SZ, "Player")
            if shift_only:
                winreg.SetValueEx(k, "Extended", 0, winreg.REG_SZ, "")
            else:
                try:
                    winreg.DeleteValue(k, "Extended")
                except OSError:
                    pass
            winreg.CloseKey(k)
            c = winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, key + r"\command", 0, winreg.KEY_WRITE)
            winreg.SetValueEx(c, "", 0, winreg.REG_SZ, cmd)
            winreg.CloseKey(c)
            n += 1
        else:
            n += _delete_verb(winreg, ext, VERB)
    try:
        import ctypes
        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)
    except Exception:
        pass
    return n


def startup_entry(enable: bool):
    """Registry entry that starts the Shift+click listener when Windows starts (HKCU\\...\\Run)."""
    import winreg
    k = winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_WRITE | winreg.KEY_READ)
    try:
        if enable:
            exe, *rest = runtime.command("shift")
            winreg.SetValueEx(k, RUN_VALUE, 0, winreg.REG_SZ, " ".join([f'"{exe}"', *[a if a.startswith("-") else f'"{a}"' for a in rest]]))
        else:
            try:
                winreg.DeleteValue(k, RUN_VALUE)
            except OSError:
                pass
    finally:
        winreg.CloseKey(k)


def startup_entry_exists() -> bool:
    import winreg
    try:
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY)
        winreg.QueryValueEx(k, RUN_VALUE)
        return True
    except OSError:
        return False


def shift_click(enable: bool) -> str:
    from app import shift_click as sc
    sc.write_setting("shift_click", bool(enable))
    if IS_WIN:
        startup_entry(enable)
        if enable:
            sc.start_background()
        else:
            sc.stop_background()
    return "Shift + tık açıldı." if enable else "Shift + tık kapatıldı."


def status() -> dict:
    if not IS_WIN:
        return {"supported": False}
    import winreg
    menu = False
    shift = False
    try:
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, rf"Software\Classes\SystemFileAssociations\.png\shell\{VERB}")
        menu = True
        try:
            winreg.QueryValueEx(k, "Extended")
            shift = True
        except OSError:
            pass
    except OSError:
        pass
    lnk = False
    try:
        import ctypes
        buf = ctypes.create_unicode_buffer(520)
        ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, buf)   # CSIDL_DESKTOPDIRECTORY
        lnk = (Path(buf.value) / f"{APP_NAME}.lnk").exists()
    except Exception:
        pass
    from app import shift_click as sc
    return {"supported": True, "context_menu": menu, "shift_only": shift, "shortcut": lnk,
            "shift_click": sc.enabled() and startup_entry_exists(), "listener": sc.is_running()}


def install(shift_only: bool = False, context: bool = False, shift_click_on: bool = True, app_links: bool = True) -> str:
    if context:
        n = context_menu(True, shift_only)
    else:
        context_menu(False)
        n = 0
    shortcuts(True, app_links)
    parts = ["Kısayollar oluşturuldu."]
    if context:
        parts.append(f"{n} dosya türü için sağ tık menüsü eklendi.")
    if shift_click_on:
        shift_click(True)
        parts.append("Gezgin'de Shift + tık ile dönüştürme paneli açılır.")
    return " ".join(parts)


def uninstall() -> str:
    n = context_menu(False)
    shortcuts(False)
    try:
        from app import shift_click as sc
        startup_entry(False)
        sc.stop_background()
    except Exception:
        pass
    return f"Sağ tık menüsü ({n} dosya türü), Shift + tık dinleyicisi ve kısayollar kaldırıldı."


if __name__ == "__main__":
    if not IS_WIN:
        print("Bu işlem yalnızca Windows'ta yapılabilir.")
        sys.exit(1)
    act = sys.argv[1] if len(sys.argv) > 1 else "install"
    try:
        if act in ("install", "kur"):
            print(install("--shift" in sys.argv, context=bool({"--context-menu", "--sag-tik"} & set(sys.argv))))
        else:
            print(uninstall())
    except Exception as e:
        print("[HATA]", e)
        sys.exit(1)
