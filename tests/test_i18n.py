"""Language: English by default, switching to Turkish, dictionary integrity."""
import json
import re

import pytest

from app import i18n


def test_exact_numbers_patterns_and_segments():
    t = lambda s: i18n.t(s, "en")  # noqa: E731
    assert t("Dönüştür") == "Convert"
    assert t("  Ana Sayfa ") == "  Home "
    assert t("Bu araç en az 3 dosya gerektirir.") == "This tool needs at least 3 files."
    assert t("Dosya bulunamadı: D:\\a.png") == "File not found: D:\\a.png"
    assert t("Desteklenen: PDF · en az 2 dosya · Ctrl+V ile yapıştırabilirsiniz") == \
        "Supported: PDF · at least 2 files · You can paste with Ctrl+V"
    assert t("WEBP dosyalarını PNG formatına dönüştürün. Toplu dönüştürme desteklenir.") == \
        "Convert WEBP files to PNG. Batch conversion supported."
    assert t("hiç bilinmeyen bir cümle") == "hiç bilinmeyen bir cümle"
    assert i18n.t("Dönüştür", "tr") == "Dönüştür"


def test_dictionary_placeholders_match():
    d = json.loads((i18n.HERE / "en.json").read_text(encoding="utf-8"))["strings"]
    bad = [k for k, v in d.items() if sorted(re.findall(r"\{\d+\}", k)) != sorted(re.findall(r"\{\d+\}", v))]
    assert not bad, bad[:5]


def test_default_language_is_english(tmp_path, monkeypatch):
    monkeypatch.delenv("FILEKNIFE_LANG", raising=False)
    monkeypatch.setattr(i18n, "DATA", tmp_path)
    assert i18n.lang() == "en"
    (tmp_path / "settings.json").write_text('{"lang": "tr"}', encoding="utf-8")
    assert i18n.lang() == "tr"


def test_every_tool_and_category_has_english(monkeypatch):
    from app.core import registry
    registry.load_tools()
    tr_chars = re.compile(r"[çğıöşüÇĞİÖŞÜ]")
    left = []
    for t in registry.TOOLS.values():
        info = i18n.tool_info(t.info(), "en")
        for k in ("name", "desc"):
            if tr_chars.search(info[k] or ""):
                left.append(f"{t.id}.{k}: {info[k]}")
        for p in info["params"]:
            if tr_chars.search(p.get("label", "")) and "→" not in p.get("label", ""):
                left.append(f"{t.id}.{p['name']}: {p['label']}")
    for c in registry.CATEGORIES:
        if tr_chars.search(i18n.t(c["name"], "en")):
            left.append(c["name"])
    assert not left, "\n".join(left[:20])


@pytest.fixture
def client(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    from app import main
    monkeypatch.setattr(main, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(i18n, "DATA", tmp_path)
    monkeypatch.delenv("FILEKNIFE_LANG", raising=False)
    return TestClient(main.app, base_url="http://localhost")


def test_api_language_switch(client):
    d = client.get("/api/tools").json()
    assert d["lang"] == "en"
    names = {t["id"]: t["name"] for t in d["tools"]}
    assert names["pdf_merge"] == "Merge PDF"
    assert client.get("/api/i18n").json()["strings"]["Dönüştür"] == "Convert"
    r = client.post("/api/settings", json={"lang": "tr"}, headers={"X-Panel": "1"})
    assert r.json()["lang"] == "tr"
    d = client.get("/api/tools").json()
    assert d["lang"] == "tr" and {t["id"]: t["name"] for t in d["tools"]}["pdf_merge"] == "PDF Birleştir"
    assert client.get("/api/i18n").json()["strings"] == {}
    client.post("/api/settings", json={"lang": "xx"}, headers={"X-Panel": "1"})
    assert client.get("/api/tools").json()["lang"] == "tr", "an invalid language is ignored"


def test_errors_are_translated(client):
    r = client.post("/api/run/pdf_merge", json={"refs": [], "params": {}}, headers={"X-Panel": "1"})
    assert r.status_code == 400
    assert not re.search(r"[çğıöşüÇĞİÖŞÜ]", r.json()["error"]), r.json()["error"]


def test_panel_strings_english(monkeypatch, png):
    monkeypatch.setenv("FILEKNIFE_LANG", "en")
    from app import shell
    m = shell.Model([str(png)])
    assert m.subtitle.endswith("image file")
    assert m.targets[0]["kind"] == "image"
    ui = shell.PanelUI(m)
    ui.render()
    assert shell.T("Klasörde göster") == "Show in folder"
