"""Interface language. English by default; Turkish can be chosen in Settings.

Source strings are Turkish. English equivalents are in app/i18n/en.json (Turkish -> English).
The same dictionary is used by the server (tool names, descriptions, error messages) and the browser (static/i18n.js).

Matching order:
  1. exact text,
  2. parts separated by " · " one by one,
  3. with numbers replaced by {0}, {1}...,
  4. patterns with {0} placeholders (e.g. "Dosya bulunamadı: {0}"); captured parts are translated too.
Text without an equivalent is left as is.
"""
from __future__ import annotations

import json
import os
import re
from functools import lru_cache
from pathlib import Path

from ..runtime import DATA

HERE = Path(__file__).resolve().parent
LANGS = ("en", "tr")
DEFAULT = "en"
_NUM = re.compile(r"(?<![A-Za-z\d])\d+(?:[.,]\d+)?(?![A-Za-z\d])")
_PH = re.compile(r"\{(\d+)\}")


def lang() -> str:
    env = os.environ.get("FILEKNIFE_LANG")
    if env in LANGS:
        return env
    try:
        v = json.loads((DATA / "settings.json").read_text(encoding="utf-8")).get("lang")
        return v if v in LANGS else DEFAULT
    except Exception:
        return DEFAULT


@lru_cache(maxsize=1)
def _table() -> tuple[dict, list]:
    try:
        strings = json.loads((HERE / "en.json").read_text(encoding="utf-8"))["strings"]
    except Exception:
        strings = {}
    pats = []
    for k, v in strings.items():
        if _PH.search(k):
            parts = _PH.split(k)
            rx, order = "", []
            for i, p in enumerate(parts):
                if i % 2 == 0:
                    rx += re.escape(p)
                else:
                    rx += "(.+?)"
                    order.append(int(p))
            literal = sum(len(p) for p in parts[::2])
            pats.append((literal, re.compile("^" + rx + "$", re.S), order, v))
    pats.sort(key=lambda x: -x[0])
    return strings, pats


def _fill(template: str, values: dict) -> str:
    return _PH.sub(lambda m: values.get(int(m.group(1)), m.group(0)), template)


@lru_cache(maxsize=8192)
def _en(text: str) -> str:
    strings, pats = _table()
    s = text.strip()
    if not s:
        return text
    lead, trail = text[: len(text) - len(text.lstrip())], text[len(text.rstrip()):]
    if s in strings:
        return lead + strings[s] + trail
    if " · " in s:
        parts = s.split(" · ")
        out = [_en(p) for p in parts]
        if out != parts:
            return lead + " · ".join(out) + trail
    nums = _NUM.findall(s)
    if nums:
        i = iter(range(len(nums)))
        key = _NUM.sub(lambda m: "{%d}" % next(i), s)
        if key in strings:
            return lead + _fill(strings[key], dict(enumerate(nums))) + trail
    for _, rx, order, en in pats:
        m = rx.match(s)
        if m:
            vals = {idx: _en(g) if not _NUM.fullmatch(g) else g for idx, g in zip(order, m.groups())}
            return lead + _fill(en, vals) + trail
    return text


def t(text, to: str | None = None):
    """Translates Turkish source text into the current language."""
    if not isinstance(text, str) or (to or lang()) != "en":
        return text
    return _en(text)


def tool_info(info: dict, to: str | None = None) -> dict:
    if (to or lang()) != "en":
        return info
    out = dict(info)
    for k in ("name", "desc", "note", "group"):
        if out.get(k):
            out[k] = _en(out[k])
    params = []
    for p in info.get("params") or []:
        q = dict(p)
        for k in ("label", "help", "placeholder"):
            if isinstance(q.get(k), str):
                q[k] = _en(q[k])
        if q.get("options"):
            q["options"] = [{**o, "label": _en(o["label"]) if isinstance(o.get("label"), str) else o.get("label")} for o in q["options"]]
        params.append(q)
    out["params"] = params
    return out


def strings_for_client() -> dict:
    strings, _ = _table()
    return strings
