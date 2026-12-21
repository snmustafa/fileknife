"""About info and optional sign-in (network calls are faked)."""
import json
import urllib.parse

import pytest

from app import account


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    f = tmp_path / "oauth.json"
    monkeypatch.setattr(account, "OAUTH_FILES", [f])
    monkeypatch.setattr(account, "ACCOUNT_FILE", tmp_path / "account.json")
    return f


def test_about_profile():
    a = account.about()
    assert a["name"] == "Mustafa" and a["github"] == "snmustafa" and a["instagram"] == "snmustafa01"
    assert a["buymeacoffee"] == "snmustafa" and a["email"] == "mustafagehan01@gmail.com"


def test_not_configured(cfg):
    assert account.providers() == {"github": False, "google": False}
    with pytest.raises(account.AuthError):
        account.github_start()
    with pytest.raises(account.AuthError):
        account.google_start("http://127.0.0.1:8000/api/auth/google/callback")


def test_google_url_uses_pkce_and_state(cfg):
    cfg.write_text(json.dumps({"google_client_id": "cid.apps.googleusercontent.com", "google_client_secret": "s"}))
    r = account.google_start("http://127.0.0.1:8000/api/auth/google/callback")
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(r["url"]).query))
    assert q["code_challenge_method"] == "S256" and len(q["code_challenge"]) >= 43
    assert q["state"] == r["id"] and q["redirect_uri"].startswith("http://127.0.0.1:")
    assert "email" in q["scope"]


def test_google_callback_rejects_unknown_state(cfg):
    with pytest.raises(account.AuthError):
        account.google_callback("sahte", "kod", None)


def test_google_callback_saves_profile_and_owner(cfg, monkeypatch):
    cfg.write_text(json.dumps({"google_client_id": "cid", "google_client_secret": "s"}))
    r = account.google_start("http://127.0.0.1:8000/cb")
    calls = []

    def fake(method, url, data=None, headers=None, json_body=None, timeout=15):
        calls.append(url)
        if "token" in url:
            assert data["code_verifier"] and data["redirect_uri"] == "http://127.0.0.1:8000/cb"
            return {"access_token": "t"}
        return {"email": "MustafaGehan01@gmail.com", "name": "Mustafa", "picture": "https://x/p.png"}
    monkeypatch.setattr(account, "_http", fake)
    p = account.google_callback(r["id"], "kod", None)
    assert p["owner"] is True and account.current()["name"] == "Mustafa"
    assert account.google_status(r["id"])["status"] == "done"
    account.logout()
    assert account.current() is None


def test_github_profile_supporter(monkeypatch):
    def fake(method, url, data=None, headers=None, json_body=None, timeout=15):
        if url.endswith("/user"):
            return {"login": "ayse", "name": "Ayşe", "avatar_url": "a", "html_url": "h"}
        assert json_body["variables"]["l"] == "snmustafa"
        return {"data": {"user": {"viewerIsSponsoring": True}}}
    monkeypatch.setattr(account, "_http", fake)
    p = account.github_profile("t")
    assert p["supporter"] is True and p["owner"] is False and p["handle"] == "@ayse"


def test_about_api():
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app, base_url="http://localhost")
    d = c.get("/api/about").json()
    assert d["about"]["name"] == "Mustafa" and d["version"]
    assert c.post("/api/auth/logout").status_code == 403, "a POST without the header must be rejected"
    assert c.get("/api/auth/google/callback?state=x&code=y").status_code == 200
