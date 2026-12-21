"""Text translation: online (Google, deep-translator) or offline (Argos Translate)."""
from __future__ import annotations

import importlib.util

from ..core.utils import ToolError
from ._common import chunk_text

GOOGLE_CODES = {"zh": "zh-CN"}


def _online(text, src, dst, ctx=None):
    try:
        from deep_translator import GoogleTranslator
    except ImportError:
        raise ToolError("Çevrimiçi çeviri için 'deep-translator' paketi gerekli (Ayarlar > Kur).")
    tr = GoogleTranslator(source=GOOGLE_CODES.get(src, src) if src != "auto" else "auto",
                          target=GOOGLE_CODES.get(dst, dst))
    out = []
    parts = chunk_text(text, 4500)
    for i, part in enumerate(parts):
        if ctx is not None:
            ctx.check()
        if not part.strip():
            out.append(part)
            continue
        try:
            res = tr.translate(part)
        except Exception as e:
            raise ToolError(f"Çevrimiçi çeviri başarısız (internet bağlantısını kontrol edin): {e}")
        out.append(res or "")
    return "".join(out) if len(parts) == 1 else "\n".join(out)


def _ensure_argos(src, dst, ctx=None):
    import argostranslate.package as pkg
    import argostranslate.translate as tr
    installed = {(p.from_code, p.to_code) for p in pkg.get_installed_packages()}
    need = []
    if (src, dst) not in installed:
        if src != "en" and dst != "en":
            for pair in ((src, "en"), ("en", dst)):
                if pair not in installed:
                    need.append(pair)
        else:
            need.append((src, dst))
    if need:
        if ctx is not None:
            ctx.progress(1, "Dil modeli indiriliyor (yalnızca ilk sefer, internet gerekir)...")
        try:
            pkg.update_package_index()
            avail = pkg.get_available_packages()
        except Exception as e:
            raise ToolError(f"Argos dil modeli indirilemedi (ilk kurulum internet gerektirir): {e}")
        for a, b in need:
            if (a, b) in {(p.from_code, p.to_code) for p in pkg.get_installed_packages()}:
                continue
            match = [p for p in avail if p.from_code == a and p.to_code == b]
            if not match:
                if (a, b) == (src, dst) and src != "en" and dst != "en":
                    continue
                raise ToolError(f"Çevrimdışı motor bu dil çiftini desteklemiyor: {a} → {b}")
            pkg.install_from_path(match[0].download())
    return tr


def _offline(text, src, dst, ctx=None):
    if importlib.util.find_spec("argostranslate") is None:
        raise ToolError("Çevrimdışı çeviri için 'Argos Translate' modülünü kurun (Ayarlar > Kur).")
    if src == "auto":
        raise ToolError("Çevrimdışı çeviride kaynak dili seçmelisiniz (otomatik algılama yok).")
    tr = _ensure_argos(src, dst, ctx)
    out = []
    for part in chunk_text(text, 3000):
        if ctx is not None:
            ctx.check()
        out.append(tr.translate(part, src, dst))
    return "\n".join(out)


def translate(text: str, src: str, dst: str, engine: str = "auto", ctx=None):
    if src == dst:
        return text, "çeviri gerekmedi"
    if engine == "online":
        return _online(text, src, dst, ctx), "Google (çevrimiçi)"
    if engine == "offline":
        return _offline(text, src, dst, ctx), "Argos (çevrimdışı)"
    errors = []
    if importlib.util.find_spec("deep_translator"):
        try:
            return _online(text, src, dst, ctx), "Google (çevrimiçi)"
        except ToolError as e:
            errors.append(str(e))
    if importlib.util.find_spec("argostranslate") and src != "auto":
        try:
            return _offline(text, src, dst, ctx), "Argos (çevrimdışı)"
        except ToolError as e:
            errors.append(str(e))
    raise ToolError("Çeviri yapılamadı. " + (" | ".join(errors) if errors else
                    "Çevrimiçi için 'deep-translator', çevrimdışı için 'Argos Translate' kurun."))
