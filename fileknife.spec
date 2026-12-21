# PyInstaller build config: FileKnife.exe (one folder, no console)
#   pyinstaller --noconfirm fileknife.spec   ->  dist\FileKnife\FileKnife.exe
# Easy way: build_exe.bat
import os
import sys

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

ROOT = os.path.abspath(SPECPATH)
IS_WIN = sys.platform == "win32"

hidden = collect_submodules("uvicorn")
# every module of the app package (tools are loaded dynamically, so they are listed explicitly)
for sub in ("app", "app/core", "app/tools", "app/i18n"):
    for f in sorted(os.listdir(os.path.join(ROOT, sub))):
        if f.endswith(".py"):
            mod = sub.replace("/", ".") + ("" if f == "__init__.py" else "." + f[:-3])
            hidden.append(mod)
for opt in ("win32com", "win32com.client", "pythoncom", "pywintypes", "winreg"):
    if IS_WIN:
        hidden.append(opt)

datas = [(os.path.join(ROOT, "static"), "static"),
         (os.path.join(ROOT, "app", "i18n", "en.json"), os.path.join("app", "i18n")),
         (os.path.join(ROOT, "app", "about.json"), "app"),
         (os.path.join(ROOT, "app", "oauth.json"), "app")]
binaries = []
# FFmpeg ships inside imageio-ffmpeg; fonts, templates and certificates are data files of the libraries.
if IS_WIN:
    # native window: pywebview + WebView2 (via pythonnet)
    hidden += collect_submodules("webview.platforms") + ["clr", "clr_loader", "pythonnet"]
for pkg in ("webview", "imageio_ffmpeg", "reportlab", "docx", "pptx", "certifi", "segno", "pdf2docx", "svglib", "fontTools", "yt_dlp", "pypdfium2_raw", "pymupdf"):
    try:
        datas += collect_data_files(pkg)
        binaries += collect_dynamic_libs(pkg)
    except Exception:
        pass
datas += collect_data_files("imageio_ffmpeg", include_py_files=False, subdir="binaries")

a = Analysis(
    [os.path.join(ROOT, "app", "entry.py")],
    pathex=[ROOT],
    binaries=binaries,
    datas=datas,
    hiddenimports=hidden,
    excludes=["tkinter", "matplotlib", "IPython", "pytest", "torch", "tensorflow"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="FileKnife",
    icon=os.path.join(ROOT, "static", "app.ico"),
    console=False,
    disable_windowed_traceback=False,
    version=None,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="FileKnife")
