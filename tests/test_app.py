"""Server, UI files and the rename."""
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BASE = Path(__file__).resolve().parents[1]
H = {"X-Panel": "1"}


@pytest.fixture(scope="module")
def client():
    from app.main import app
    return TestClient(app, base_url="http://localhost")


def test_ping(client):
    assert client.get("/api/ping").json()["app"] == "fileknife"


def test_index_branding(client):
    html = client.get("/").text
    assert "<title>FileKnife</title>" in html and "Dosya dönüştür" in html


def test_manifest(client):
    m = client.get("/manifest.webmanifest").json()
    assert m["name"] == "FileKnife"


def test_tools_and_graph(client):
    from app.core import registry
    import os
    files = sorted(f[:-3] for f in os.listdir(BASE / "app" / "tools") if f.endswith(".py") and not f.startswith("_"))
    assert files == sorted(registry.BUILTIN_TOOL_MODULES), "new tool modules must be added to BUILTIN_TOOL_MODULES"
    d = client.get("/api/tools").json()
    assert len(d["tools"]) > 100 and d["categories"]
    g = client.get("/api/convert/graph").json()
    assert "jpg" in g["formats"]["png"]["targets"][0]["fmt"] or g["formats"]["png"]["targets"]


def test_static_assets(client):
    for p in ("/static/app.css", "/static/app.js", "/static/widgets.js", "/static/icons.js", "/static/icon-256.png", "/favicon.ico"):
        assert client.get(p).status_code == 200, p


def test_security_rejects_foreign_post(client):
    r = client.post("/api/settings", json={"retention_days": 3})
    assert r.status_code == 403


def test_integration_endpoint_off_windows(client):
    from app import install
    if install.IS_WIN:                       # read-only, so a real computer's settings are not changed
        assert client.get("/api/system/integration").json()["supported"] is True
    else:
        r = client.post("/api/system/integration", json={"action": "shift_on"}, headers=H)
        assert r.status_code == 400 and "Windows" in r.json()["error"]
        assert client.get("/api/system/integration").json() == {"supported": False}


TEXT_EXT = {".py", ".pyw", ".js", ".css", ".html", ".md", ".bat", ".txt", ".json", ".htaccess"}


def project_text_files():
    for p in BASE.rglob("*"):
        rel = p.relative_to(BASE).parts
        if not p.is_file() or rel[0] in (".venv", "data", "__pycache__", ".pytest_cache") or rel[0].startswith("_yedek") or "__pycache__" in rel:
            continue
        if p.suffix.lower() in TEXT_EXT or p.name == ".htaccess":
            yield p


def test_old_name_is_gone_everywhere():
    old = bytes.fromhex("7361696c").decode()        # old name, lower case
    hits = []
    for p in project_text_files():
        for i, line in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if re.search(old, line, re.I):
                hits.append(f"{p.relative_to(BASE)}:{i}: {line.strip()[:80]}")
    assert not hits, "\n".join(hits)


def test_legacy_cleanup_names():
    from app import install
    assert install.LEGACY_VERBS[0].lower().endswith("donustur") and install.LEGACY_VERBS[0] != install.VERB
    assert all(n.endswith(".lnk") for n in install.LEGACY_LINKS)
    assert install.VERB_TEXT == "FileKnife ile Dönüştür"


def test_input_extensions_cover_common_types():
    from app import install
    exts = set(install.input_extensions())
    assert {"png", "jpg", "pdf", "mp4", "mp3", "docx", "xlsx", "json", "zip"} <= exts


def test_js_syntax():
    import shutil
    import subprocess
    node = shutil.which("node")
    if not node:
        pytest.skip("node yok")
    for f in ("app.js", "widgets.js", "icons.js"):
        r = subprocess.run([node, "--check", str(BASE / "static" / f)], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr


def test_css_braces_balanced():
    css = (BASE / "static" / "app.css").read_text(encoding="utf-8")
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    assert css.count("{") == css.count("}")
