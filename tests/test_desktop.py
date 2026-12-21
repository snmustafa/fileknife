"""Native window mode: the embedded server, forwarding to a running window, the data folder."""
import time

import pytest

from app import desktop, runtime


def test_embedded_server_starts_and_stops(tmp_path, monkeypatch):
    srv = desktop.EmbeddedServer()
    assert srv.start(timeout=30), "the embedded server must start"
    monkeypatch.setattr(desktop, "URL", f"http://127.0.0.1:{srv.port}")
    assert desktop.alive()
    assert desktop.api("/api/tools", timeout=10)["tools"]
    srv.stop()
    time.sleep(0.3)
    assert not desktop.alive()


def test_show_endpoint_drives_native_window(monkeypatch):
    from fastapi.testclient import TestClient
    from app import main
    calls = []

    class FakeWindow:
        def load_url(self, url): calls.append(("load", url))
        def restore(self): calls.append(("restore",))
        def show(self): calls.append(("show",))

    c = TestClient(main.app, base_url="http://localhost")
    assert c.post("/api/app/show", json={}, headers={"X-Panel": "1"}).status_code == 404
    monkeypatch.setitem(main.NATIVE, "window", FakeWindow())
    monkeypatch.setitem(main.NATIVE, "base", "http://127.0.0.1:9")
    r = c.post("/api/app/show", json={"path": "/#/t/convert?ice=x"}, headers={"X-Panel": "1"})
    assert r.status_code == 200
    assert calls[0] == ("load", "http://127.0.0.1:9/#/t/convert?ice=x") and ("show",) in calls


def test_forward_returns_false_when_nothing_runs(monkeypatch):
    monkeypatch.setattr(desktop, "URL", "http://127.0.0.1:9")
    assert desktop._forward_to_running("/", []) is False


@pytest.mark.parametrize("frozen,portable,expected", [(False, False, "project"), (True, False, "localappdata"), (True, True, "exe")])
def test_data_dir(monkeypatch, tmp_path, frozen, portable, expected):
    monkeypatch.delenv("FILEKNIFE_DATA", raising=False)
    monkeypatch.setattr(runtime, "FROZEN", frozen)
    monkeypatch.setattr(runtime, "IS_WIN", True)
    monkeypatch.setattr(runtime, "HOME", tmp_path / "exe")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    (tmp_path / "exe").mkdir()
    if portable:
        (tmp_path / "exe" / "portable.txt").write_text("")
    d = runtime._data_dir()
    assert d == {"project": tmp_path / "exe" / "data", "localappdata": tmp_path / "local" / "FileKnife",
                 "exe": tmp_path / "exe" / "data"}[expected]
