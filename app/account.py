"""Optional sign-in with a GitHub or Google account.

Sign-in only shows a profile (name, photo) and gives GitHub Sponsors supporters a "Supporter" badge.
No feature depends on it. Access tokens are not stored; only the name, email / username,
photo URL and badge are written to data/account.json. Signing out deletes that file.

  GitHub: "device code" flow. The user enters a short code at github.com/login/device; no secret is needed.
  Google: desktop app flow (PKCE). The Google sign-in page opens in the default browser and returns to this
          computer (http://127.0.0.1:PORT/api/auth/google/callback).
"""
from __future__ import annotations

import base64
import hashlib
import json
import secrets
import threading
import time
import urllib.parse
import uuid
from pathlib import Path

from .runtime import DATA, RES

ACCOUNT_FILE = DATA / "account.json"
ABOUT_FILE = RES / "app" / "about.json"
OAUTH_FILES = [DATA / "oauth.json", RES / "app" / "oauth.json"]
UA = "FileKnife"


class AuthError(Exception):
    pass


# ---------------------------------------------------------------- settings
def about() -> dict:
    try:
        return json.loads(Path(ABOUT_FILE).read_text(encoding="utf-8"))
    except Exception:
        return {}


def oauth_config() -> dict:
    for f in OAUTH_FILES:
        try:
            d = json.loads(Path(f).read_text(encoding="utf-8"))
            if d.get("github_client_id") or d.get("google_client_id"):
                return d
        except Exception:
            continue
    return {}


def providers() -> dict:
    c = oauth_config()
    return {"github": bool(c.get("github_client_id")), "google": bool(c.get("google_client_id") and c.get("google_client_secret"))}


def current() -> dict | None:
    try:
        return json.loads(ACCOUNT_FILE.read_text(encoding="utf-8"))
    except Exception:
        return None


def save(profile: dict) -> dict:
    profile = {**profile, "since": int(time.time())}
    ACCOUNT_FILE.write_text(json.dumps(profile, ensure_ascii=False, indent=2), encoding="utf-8")
    return profile


def logout():
    ACCOUNT_FILE.unlink(missing_ok=True)


# ---------------------------------------------------------------- HTTP
def _http(method: str, url: str, data: dict | None = None, headers: dict | None = None, json_body=None, timeout=15):
    import requests
    h = {"User-Agent": UA, "Accept": "application/json", **(headers or {})}
    try:
        r = requests.request(method, url, data=data, json=json_body, headers=h, timeout=timeout)
    except requests.RequestException as e:
        raise AuthError(f"Bağlantı kurulamadı ({e.__class__.__name__}). İnternet bağlantınızı kontrol edin.") from e
    try:
        body = r.json()
    except ValueError:
        body = {"_text": r.text[:300]}
    if r.status_code >= 400 and "error" not in body:
        body["error"] = f"HTTP {r.status_code}"
    return body


# ---------------------------------------------------------------- GitHub (device code)
_github: dict[str, dict] = {}


def github_profile(token: str) -> dict:
    auth = {"Authorization": f"Bearer {token}"}
    u = _http("GET", "https://api.github.com/user", headers=auth)
    if "login" not in u:
        raise AuthError("GitHub profili alınamadı.")
    owner = about().get("github", "")
    supporter = False
    if owner and owner.lower() != u["login"].lower():
        q = {"query": "query($l:String!){ user(login:$l){ viewerIsSponsoring } }", "variables": {"l": owner}}
        try:
            g = _http("POST", "https://api.github.com/graphql", headers=auth, json_body=q)
            supporter = bool(((g.get("data") or {}).get("user") or {}).get("viewerIsSponsoring"))
        except AuthError:
            pass
    return {"provider": "github", "name": u.get("name") or u["login"], "handle": "@" + u["login"],
            "avatar": u.get("avatar_url", ""), "url": u.get("html_url", ""), "supporter": supporter,
            "owner": bool(owner) and owner.lower() == u["login"].lower()}


def github_start() -> dict:
    cid = oauth_config().get("github_client_id")
    if not cid:
        raise AuthError("GitHub girişi henüz ayarlanmamış (app/oauth.json içinde github_client_id boş).")
    d = _http("POST", "https://github.com/login/device/code", data={"client_id": cid, "scope": "read:user"})
    if "device_code" not in d:
        raise AuthError(d.get("error_description") or d.get("error") or "GitHub kod vermedi.")
    fid = uuid.uuid4().hex[:10]
    st = {"status": "waiting", "user_code": d["user_code"], "url": d.get("verification_uri", "https://github.com/login/device"),
          "expires": time.time() + int(d.get("expires_in", 900)), "error": "", "profile": None}
    _github[fid] = st

    def poll():
        interval = int(d.get("interval", 5))
        while time.time() < st["expires"] and st["status"] == "waiting":
            time.sleep(interval)
            try:
                r = _http("POST", "https://github.com/login/oauth/access_token",
                          data={"client_id": cid, "device_code": d["device_code"],
                                "grant_type": "urn:ietf:params:oauth:grant-type:device_code"})
            except AuthError as e:
                st["status"], st["error"] = "error", str(e)
                return
            if r.get("access_token"):
                try:
                    st["profile"] = save(github_profile(r["access_token"]))
                    st["status"] = "done"
                except AuthError as e:
                    st["status"], st["error"] = "error", str(e)
                return
            err = r.get("error")
            if err == "slow_down":
                interval += 5
            elif err in ("expired_token", "access_denied", "incorrect_client_credentials", "device_flow_disabled"):
                st["status"] = "error"
                st["error"] = {"expired_token": "Kodun süresi doldu, tekrar deneyin.", "access_denied": "Giriş iptal edildi.",
                               "device_flow_disabled": "GitHub uygulamasında 'Device Flow' açık değil."}.get(err, err)
                return
        if st["status"] == "waiting":
            st["status"], st["error"] = "error", "Kodun süresi doldu, tekrar deneyin."
    threading.Thread(target=poll, daemon=True).start()
    return {"id": fid, "user_code": st["user_code"], "url": st["url"]}


def github_status(fid: str) -> dict:
    st = _github.get(fid)
    if not st:
        raise AuthError("Giriş isteği bulunamadı.")
    return {k: st[k] for k in ("status", "error", "profile")}


def github_cancel(fid: str):
    st = _github.get(fid)
    if st and st["status"] == "waiting":
        st["status"], st["error"] = "error", "İptal edildi."


# ---------------------------------------------------------------- Google (PKCE + local redirect)
_google: dict[str, dict] = {}


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def google_start(redirect_uri: str) -> dict:
    c = oauth_config()
    if not (c.get("google_client_id") and c.get("google_client_secret")):
        raise AuthError("Google girişi henüz ayarlanmamış (app/oauth.json içinde google_client_id / google_client_secret boş).")
    state = secrets.token_urlsafe(24)
    verifier = secrets.token_urlsafe(64)
    challenge = _b64(hashlib.sha256(verifier.encode()).digest())
    _google[state] = {"verifier": verifier, "redirect": redirect_uri, "status": "waiting", "error": "", "profile": None,
                      "expires": time.time() + 600}
    q = {"client_id": c["google_client_id"], "redirect_uri": redirect_uri, "response_type": "code",
         "scope": "openid email profile", "state": state, "code_challenge": challenge, "code_challenge_method": "S256",
         "prompt": "select_account"}
    return {"id": state, "url": "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode(q)}


def google_callback(state: str, code: str | None, error: str | None) -> dict:
    st = _google.get(state or "")
    if not st or time.time() > st["expires"]:
        raise AuthError("Giriş isteği geçersiz ya da süresi dolmuş. Uygulamadan tekrar deneyin.")
    if error or not code:
        st["status"], st["error"] = "error", "Giriş iptal edildi." if error == "access_denied" else (error or "Kod gelmedi.")
        raise AuthError(st["error"])
    c = oauth_config()
    tok = _http("POST", "https://oauth2.googleapis.com/token",
                data={"client_id": c["google_client_id"], "client_secret": c["google_client_secret"], "code": code,
                      "code_verifier": st["verifier"], "grant_type": "authorization_code", "redirect_uri": st["redirect"]})
    if "access_token" not in tok:
        st["status"], st["error"] = "error", tok.get("error_description") or tok.get("error") or "Anahtar alınamadı."
        raise AuthError(st["error"])
    u = _http("GET", "https://openidconnect.googleapis.com/v1/userinfo", headers={"Authorization": f"Bearer {tok['access_token']}"})
    if "email" not in u:
        st["status"], st["error"] = "error", "Google profili alınamadı."
        raise AuthError(st["error"])
    owner_mail = (about().get("email") or "").lower()
    st["profile"] = save({"provider": "google", "name": u.get("name") or u["email"], "handle": u["email"],
                          "avatar": u.get("picture", ""), "url": "", "supporter": False,
                          "owner": bool(owner_mail) and owner_mail == u["email"].lower()})
    st["status"] = "done"
    return st["profile"]


def google_status(state: str) -> dict:
    st = _google.get(state)
    if not st:
        raise AuthError("Giriş isteği bulunamadı.")
    return {k: st[k] for k in ("status", "error", "profile")}
