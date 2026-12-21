"""FileKnife - FastAPI sunucusu (http://localhost:8000)."""
from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
import threading
import time
import uuid
import zipfile
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from . import i18n
from .core import history, registry, utils
from .core.jobs import manager, make_ref, resolve_ref, Job
from .core.utils import BASE, DATA, UPLOADS, ToolError

VERSION = "2.1.0"
STATIC = BASE / "static"
SETTINGS_FILE = DATA / "settings.json"
DEFAULT_SETTINGS = {"retention_days": 7, "lang": "en"}

registry.load_tools()

app = FastAPI(title="FileKnife", version=VERSION, docs_url="/api/docs", redoc_url=None)
app.mount("/static", StaticFiles(directory=str(STATIC)), name="static")

_LOCAL_HOSTS = {"localhost", "127.0.0.1", "[::1]", "::1"}


async def _security(request: Request, call_next):
    """Accepts requests only from this computer and from the panel's own page.
    (Stops other websites from sending requests to the panel in the background.)"""
    host = (request.headers.get("host") or "").rsplit(":", 1)[0].lower()
    if host not in _LOCAL_HOSTS:
        return JSONResponse({"error": "Bu panel yalnızca bu bilgisayardan kullanılabilir."}, status_code=403)
    if request.method in ("POST", "PUT", "DELETE", "PATCH") and request.url.path.startswith("/api/") \
            and request.headers.get("x-panel") != "1":
        return JSONResponse({"error": "Geçersiz istek kaynağı."}, status_code=403)
    return await call_next(request)


from starlette.middleware.base import BaseHTTPMiddleware  # noqa: E402
app.add_middleware(BaseHTTPMiddleware, dispatch=_security)


def settings() -> dict:
    try:
        return {**DEFAULT_SETTINGS, **json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))}
    except Exception:
        return dict(DEFAULT_SETTINGS)


def ok(data=None, status=200):
    return JSONResponse(data if data is not None else {"ok": True}, status_code=status)


def err(msg, status=400):
    return JSONResponse({"error": i18n.t(str(msg))}, status_code=status)


async def body_json(request: Request) -> dict:
    try:
        return await request.json()
    except Exception:
        return {}


def guard(fn):
    """Turns ToolErrors into readable JSON errors."""
    import functools

    @functools.wraps(fn)
    async def wrapper(request: Request):
        try:
            return await fn(request)
        except ToolError as e:
            return err(e)
        except Exception as e:
            return err(f"Beklenmeyen hata: {e}", 500)
    return wrapper


# ------------------------------------------------------------------ page
@app.get("/")
async def index(request: Request):
    html = (STATIC / "index.html").read_text(encoding="utf-8").replace("{{V}}", str(int(time.time())))
    return HTMLResponse(html, headers={"Cache-Control": "no-store"})


@app.get("/api/i18n")
async def api_i18n(request: Request):
    lang = i18n.lang()
    return ok({"lang": lang, "strings": i18n.strings_for_client() if lang == "en" else {}},)


@app.get("/api/ping")
async def api_ping(request: Request):
    return ok({"app": "fileknife", "version": VERSION})


@app.get("/manifest.webmanifest")
async def manifest(request: Request):
    return JSONResponse({
        "name": "FileKnife", "short_name": "FileKnife", "start_url": "/", "display": "standalone",
        "background_color": "#ebede8", "theme_color": "#1b211e", "lang": "tr",
        "icons": [{"src": "/static/icon-256.png", "sizes": "256x256", "type": "image/png"},
                  {"src": "/static/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"}],
    }, media_type="application/manifest+json")


_imports: dict = {}


@app.post("/api/local/import")
@guard
async def api_local_import(request: Request):
    """Brings file paths from this computer into the panel (right-click menu > Open in app)."""
    b = await body_json(request)
    files = []
    for p in (b.get("paths") or [])[:500]:
        src = Path(p)
        if not src.is_file():
            continue
        folder = UPLOADS / uuid.uuid4().hex[:12]
        folder.mkdir(parents=True, exist_ok=True)
        dst = folder / utils.safe_name(src.name)
        await run_in_threadpool(shutil.copy2, src, dst)
        files.append({"ref": make_ref(dst), "name": dst.name, "size": dst.stat().st_size})
    if not files:
        return err("Dosya bulunamadı")
    iid = uuid.uuid4().hex[:10]
    _imports[iid] = files
    return ok({"id": iid, "count": len(files)})


@app.get("/api/local/import/{iid}")
async def api_local_import_get(request: Request):
    files = _imports.get(request.path_params["iid"])
    return ok({"files": files}) if files else err("Aktarım bulunamadı (süresi dolmuş olabilir)", 404)


@app.get("/favicon.ico")
async def favicon(request: Request):
    return FileResponse(str(STATIC / "app.ico"), media_type="image/x-icon")


# ------------------------------------------------------------------ tools
@app.get("/api/tools")
async def api_tools(request: Request):
    t_ = i18n.t
    return ok({
        "version": VERSION, "lang": i18n.lang(),
        "categories": [{**c, "name": t_(c["name"])} for c in registry.CATEGORIES],
        "tools": [i18n.tool_info(t.info()) for t in registry.TOOLS.values()],
        "deps": {k: {"label": t_(d["label"]), "ok": registry.dep_ok(k), "kind": d["kind"],
                     "optional": d.get("optional", False), "url": d.get("url", ""), "hint": t_(d.get("hint", ""))}
                 for k, d in registry.DEPS.items()},
        "load_errors": registry.LOAD_ERRORS,
    })


@app.post("/api/upload")
async def api_upload(request: Request):
    """Single file upload with a raw body: POST /api/upload?name=file.pdf"""
    name = utils.safe_name(request.query_params.get("name") or "dosya")
    folder = UPLOADS / uuid.uuid4().hex[:12]
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / name
    size = 0
    with open(dest, "wb") as f:
        async for chunk in request.stream():
            f.write(chunk)
            size += len(chunk)
    return ok({"ref": make_ref(dest), "name": name, "size": size})


@app.post("/api/run/{tool_id}")
@guard
async def api_run(request: Request):
    tool_id = request.path_params["tool_id"]
    b = await body_json(request)
    refs, params = b.get("refs") or [], b.get("params") or {}
    t = registry.TOOLS.get(tool_id)
    if not t:
        return err("Araç bulunamadı", 404)
    if b.get("sync") and t.files in ("none", "optional"):
        try:
            res = await run_in_threadpool(manager.run_sync, tool_id, refs, params, not b.get("preview"))
            return ok(res)
        except ToolError as e:
            return err(e)
        except Exception as e:
            return err(f"Beklenmeyen hata: {e}", 500)
    job = manager.submit(tool_id, refs, params)
    return ok({"job_id": job.id})


@app.post("/api/chain")
@guard
async def api_chain(request: Request):
    b = await body_json(request)
    job = manager.submit_chain(b.get("refs") or [], b.get("steps") or [])
    return ok({"job_id": job.id})


@app.get("/api/jobs/{jid}")
async def api_job(request: Request):
    jid = request.path_params["jid"]
    j = manager.get(jid)
    if j:
        d = j.to_dict()
        for k in ("message", "error", "tool_name"):
            if isinstance(d.get(k), str):
                d[k] = i18n.t(d[k])
        d["warnings"] = [i18n.t(w) for w in d.get("warnings") or []]
        return ok(d)
    h = history.get(jid)
    if h:
        return ok({"id": h["id"], "tool": h["tool"], "tool_name": h["tool_name"], "status": h["status"],
                   "progress": 100, "message": h["message"], "error": h["message"] if h["status"] == "error" else "",
                   "inputs": h["inputs"], "outputs": h["outputs"], "in_size": h["in_size"], "out_size": h["out_size"],
                   "text": "", "html": "", "warnings": [], "elapsed": round((h["finished"] or 0) - (h["created"] or 0), 2)})
    return err("İş bulunamadı", 404)


@app.post("/api/jobs/{jid}/cancel")
async def api_cancel(request: Request):
    return ok({"ok": manager.cancel(request.path_params["jid"])})


@app.get("/api/file")
async def api_file(request: Request):
    try:
        p = resolve_ref(request.query_params.get("ref", ""))
    except ToolError as e:
        return err(e, 404)
    if request.query_params.get("dl"):
        return FileResponse(str(p), filename=p.name)
    return FileResponse(str(p), headers={"Cache-Control": "no-store"})


@app.get("/api/zip/{jid}")
async def api_zip(request: Request):
    jid = request.path_params["jid"]
    out = utils.JOBS / utils.safe_name(jid) / "out"
    if not out.is_dir():
        return err("Çıktı bulunamadı", 404)
    zpath = utils.JOBS / jid / f"sonuclar-{jid}.zip"

    def build():
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
            for f in sorted(out.rglob("*")):
                if f.is_file():
                    z.write(f, f.relative_to(out).as_posix())
    if not zpath.exists():
        await run_in_threadpool(build)
    return FileResponse(str(zpath), filename=zpath.name)


@app.post("/api/open/{jid}")
async def api_open(request: Request):
    jid = utils.safe_name(request.path_params["jid"])
    out = utils.JOBS / jid / "out"
    if not out.is_dir():
        return err("Klasör bulunamadı", 404)
    try:
        utils.open_in_explorer(out)
    except Exception as e:
        return err(f"Klasör açılamadı: {e}")
    return ok()


@app.post("/api/save")
@guard
async def api_save(request: Request):
    """Copies outputs straight to the Downloads folder (no browser download needed)."""
    b = await body_json(request)
    dest_root = utils.downloads_dir()
    refs = b.get("refs") or []
    jid = b.get("job")
    if jid and not refs:
        out = utils.JOBS / utils.safe_name(jid) / "out"
        if not out.is_dir():
            return err("Çıktı bulunamadı", 404)
        files = [f for f in sorted(out.rglob("*")) if f.is_file()]
        if len(files) == 1:
            refs = [make_ref(files[0])]
        else:
            h = history.get(jid)
            base = utils.safe_name(((h or {}).get("tool_name") or "sonuclar").replace("→", "-"))[:60]
            folder = dest_root / f"{base} {jid[:15]}"
            k = 2
            while folder.exists():
                folder = dest_root / f"{base} {jid[:15]} ({k})"
                k += 1
            for f in files:
                t = folder / f.relative_to(out)
                t.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(f, t)
            if b.get("reveal", True):
                try:
                    utils.open_in_explorer(folder)
                except Exception:
                    pass
            return ok({"path": str(folder), "count": len(files)})
    saved = []
    for r in refs:
        src = resolve_ref(r)
        dst = utils.unique_path(dest_root, src.name)
        shutil.copy2(src, dst)
        saved.append(str(dst))
    if not saved:
        return err("Kaydedilecek dosya yok")
    if b.get("reveal", True):
        try:
            utils.reveal_in_explorer(saved[-1])
        except Exception:
            pass
    return ok({"path": saved[0] if len(saved) == 1 else str(dest_root), "count": len(saved)})


@app.post("/api/open-data")
async def api_open_data(request: Request):
    utils.open_in_explorer(DATA)
    return ok()


# ------------------------------------------------------------------ history
@app.get("/api/history")
async def api_history(request: Request):
    q = request.query_params.get("q", "")
    items = history.listing(500, q)
    for it in items:
        it["available"] = (utils.JOBS / it["id"] / "out").is_dir()
    return ok({"items": items})


@app.delete("/api/history")
async def api_history_clear(request: Request):
    for d in utils.JOBS.iterdir():
        if d.is_dir() and not (manager.get(d.name) and manager.get(d.name).status == "running"):
            shutil.rmtree(d, ignore_errors=True)
    history.delete()
    return ok()


@app.delete("/api/history/{jid}")
async def api_history_del(request: Request):
    jid = utils.safe_name(request.path_params["jid"])
    shutil.rmtree(utils.JOBS / jid, ignore_errors=True)
    history.delete(jid)
    return ok()


# ------------------------------------------------------------------ file inspection
@app.get("/api/convert/graph")
async def api_convert_graph(request: Request):
    from .tools import convert_hub
    return ok(await run_in_threadpool(convert_hub.graph))


@app.post("/api/inspect")
@guard
async def api_inspect(request: Request):
    b = await body_json(request)
    p = resolve_ref(b.get("ref", ""))
    from .tools import _inspect
    return ok(await run_in_threadpool(_inspect.inspect, p, b))


@app.post("/api/pdf/thumbs")
@guard
async def api_pdf_thumbs(request: Request):
    b = await body_json(request)
    p = resolve_ref(b.get("ref", ""))
    from .tools import _inspect
    return ok(await run_in_threadpool(_inspect.pdf_thumbs, p))


# ------------------------------------------------------------------ system
@app.get("/api/system")
async def api_system(request: Request):
    registry.reset_dep_cache()
    deps = []
    for k, d in registry.DEPS.items():
        users = [i18n.t(t.name) for t in registry.TOOLS.values() if (k in t.requires or k in t.optional) and t.ui != "alias"]
        deps.append({"key": k, "label": i18n.t(d["label"]), "kind": d["kind"], "ok": registry.dep_ok(k),
                     "optional": d.get("optional", False), "url": d.get("url", ""), "hint": i18n.t(d.get("hint", "")),
                     "pip": d.get("pip", ""), "tools": users})
    usage = await run_in_threadpool(utils.dir_size, DATA)
    return ok({
        "version": VERSION, "python": sys.version.split()[0], "platform": platform.platform(),
        "base": str(BASE), "data": str(DATA), "data_size": usage, "deps": deps,
        "paths": {"ffmpeg": utils.ffmpeg_exe(), "tesseract": utils.tesseract_exe(), "libreoffice": utils.soffice_exe(),
                  "7zip": utils.sevenzip_exe()},
        "settings": settings(), "load_errors": registry.LOAD_ERRORS,
        "tool_count": len(registry.TOOLS),
    })


@app.post("/api/settings")
@guard
async def api_settings(request: Request):
    b = await body_json(request)
    s = settings()
    if "retention_days" in b:
        s["retention_days"] = max(0, int(b["retention_days"]))
    if b.get("lang") in i18n.LANGS:
        s["lang"] = b["lang"]
    SETTINGS_FILE.write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")
    return ok(s)


@app.post("/api/system/cleanup")
@guard
async def api_cleanup(request: Request):
    b = await body_json(request)
    days = int(b.get("days", settings()["retention_days"]))
    if days == 0:
        n = 0
        for root in (utils.UPLOADS, utils.CACHE):
            for d in root.iterdir():
                shutil.rmtree(d, ignore_errors=True) if d.is_dir() else d.unlink(missing_ok=True)
                n += 1
        return ok({"removed": n})
    return ok({"removed": utils.cleanup_old(days)})


_installs: dict = {}


@app.post("/api/system/install")
async def api_install(request: Request):
    """Installs an optional Python package from the panel (needs internet)."""
    b = await body_json(request)
    key = b.get("key")
    d = registry.DEPS.get(key)
    if not d or d["kind"] != "pip":
        return err("Bu bileşen panelden kurulamaz.")
    iid = uuid.uuid4().hex[:8]
    state = {"status": "running", "log": f"pip install -U {d['pip']}\n", "key": key}
    _installs[iid] = state

    def work():
        from .runtime import FROZEN
        if FROZEN:
            state["log"] += "Bu özellik exe sürümünde kullanılamaz. Ek modüller için kaynak koddan (install.bat) kurulum gerekir.\n"
            state["status"] = "error"
            return
        cmd = [sys.executable, "-m", "pip", "install", "-U", d["pip"]]
        try:
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    creationflags=utils.NO_WINDOW)
            for line in proc.stdout:
                state["log"] = (state["log"] + line.decode("utf-8", "replace"))[-20000:]
            proc.wait()
            state["status"] = "done" if proc.returncode == 0 else "error"
        except Exception as e:
            state["log"] += f"\n{e}"
            state["status"] = "error"
        registry.reset_dep_cache()
        if state["status"] == "done":
            state["log"] += "\nKurulum tamamlandı. Bazı modüller için paneli yeniden başlatmanız gerekebilir."
    threading.Thread(target=work, daemon=True).start()
    return ok({"install_id": iid})


@app.get("/api/system/install/{iid}")
async def api_install_status(request: Request):
    s = _installs.get(request.path_params["iid"])
    return ok(s) if s else err("Bulunamadı", 404)


@app.get("/api/system/integration")
async def api_integration(request: Request):
    from . import install
    return ok(await run_in_threadpool(install.status))


@app.post("/api/system/integration")
@guard
async def api_integration_set(request: Request):
    from . import install
    b = await body_json(request)
    if not install.IS_WIN:
        return err("Masaüstü entegrasyonu yalnızca Windows'ta kullanılabilir.")
    action = b.get("action", "install")
    if action == "uninstall":
        msg = await run_in_threadpool(install.uninstall)
    elif action in ("shift_on", "shift_off"):
        msg = await run_in_threadpool(install.shift_click, action == "shift_on")
    elif action == "menu_on":
        n = await run_in_threadpool(install.context_menu, True, bool(b.get("shift")))
        msg = f"{n} dosya türü için sağ tık menüsü eklendi."
    elif action == "menu_off":
        await run_in_threadpool(install.context_menu, False)
        msg = "Sağ tık menüsü kaldırıldı."
    else:
        msg = await run_in_threadpool(install.install, bool(b.get("shift")), bool(b.get("context")))
    return ok({"message": i18n.t(msg), **install.status()})


# ------------------------------------------------------------------ about and optional sign-in
@app.get("/api/about")
async def api_about(request: Request):
    from . import account
    return ok({"about": account.about(), "version": VERSION, "account": account.current(), "providers": account.providers()})


def _auth(fn):
    import functools

    @functools.wraps(fn)
    async def wrapper(request: Request):
        from . import account
        try:
            return await fn(request)
        except account.AuthError as e:
            return err(e)
    return wrapper


@app.post("/api/auth/github/start")
@_auth
async def api_github_start(request: Request):
    from . import account
    return ok(await run_in_threadpool(account.github_start))


@app.get("/api/auth/github/{fid}")
@_auth
async def api_github_status(request: Request):
    from . import account
    return ok(account.github_status(request.path_params["fid"]))


@app.post("/api/auth/github/{fid}/cancel")
@_auth
async def api_github_cancel(request: Request):
    from . import account
    account.github_cancel(request.path_params["fid"])
    return ok()


@app.post("/api/auth/google/start")
@_auth
async def api_google_start(request: Request):
    import webbrowser
    from . import account
    port = request.url.port or 8000
    r = account.google_start(f"http://127.0.0.1:{port}/api/auth/google/callback")
    b = await body_json(request)
    if not b.get("no_browser"):
        webbrowser.open(r["url"])            # in the default browser (not the app window)
    return ok(r)


@app.get("/api/auth/google/callback")
async def api_google_callback(request: Request):
    from . import account
    q = request.query_params
    try:
        p = await run_in_threadpool(account.google_callback, q.get("state", ""), q.get("code"), q.get("error"))
        title, msg = "Giriş tamamlandı", f"{p['name']} olarak giriş yaptınız. Bu sekmeyi kapatıp FileKnife'a dönebilirsiniz."
    except account.AuthError as e:
        title, msg = "Giriş yapılamadı", str(e)
    from html import escape
    return HTMLResponse(f"""<!doctype html><meta charset="utf-8"><title>FileKnife</title>
<body style="font-family:Segoe UI,Arial,sans-serif;background:#ebede8;color:#1b211e;display:grid;place-items:center;min-height:90vh">
<div style="background:#fbfcfa;border:1px solid #d8ddd4;border-radius:16px;padding:28px 32px;max-width:420px">
<h2 style="margin:0 0 8px">{escape(title)}</h2><p style="margin:0;color:#4a534e">{escape(msg)}</p></div>""")


@app.get("/api/auth/google/status/{sid}")
@_auth
async def api_google_status(request: Request):
    from . import account
    return ok(account.google_status(request.path_params["sid"]))


@app.post("/api/auth/logout")
async def api_logout(request: Request):
    from . import account
    account.logout()
    return ok()


# Set by app.desktop when the panel runs inside its own native window (pywebview).
NATIVE = {"window": None, "base": ""}


@app.post("/api/system/quit")
async def api_quit(request: Request):
    """Shuts the app down completely."""
    def later():
        time.sleep(0.4)
        win = NATIVE["window"]
        if win is not None:
            try:
                win.destroy()
                return
            except Exception:
                pass
        os._exit(0)
    threading.Thread(target=later, daemon=True).start()
    return ok()


@app.post("/api/system/restart")
async def api_restart(request: Request):
    """Restarts the app (native window: starts a new instance; start.bat: its loop starts the server again)."""
    def later():
        time.sleep(0.5)
        if NATIVE["window"] is not None:
            from .runtime import command
            subprocess.Popen(command("desktop", "--restart"), cwd=str(BASE))
            try:
                NATIVE["window"].destroy()
                return
            except Exception:
                os._exit(0)
        os._exit(3)
    threading.Thread(target=later, daemon=True).start()
    return ok()


@app.post("/api/app/show")
async def api_app_show(request: Request):
    """Brings the native window to the front, optionally at a page (used when a second instance is started)."""
    b = await body_json(request)
    win = NATIVE["window"]
    if win is None:
        return err("No app window.", 404)
    path = str(b.get("path") or "")
    try:
        if path.startswith("/"):
            win.load_url(NATIVE["base"] + path)
        win.restore()
        win.show()
        try:
            win.on_top = True
            win.on_top = False
        except Exception:
            pass
    except Exception as e:
        return err(e)
    return ok()


def _startup_cleanup():
    try:
        utils.cleanup_old(settings()["retention_days"])
    except Exception:
        pass


threading.Thread(target=_startup_cleanup, daemon=True).start()
