"""Job history (SQLite, data/history.db)."""
from __future__ import annotations

import json
import sqlite3
import threading
import time

from .utils import DATA

_DB = DATA / "history.db"
_lock = threading.Lock()
_conn = sqlite3.connect(str(_DB), check_same_thread=False)
_conn.row_factory = sqlite3.Row
_conn.execute("""CREATE TABLE IF NOT EXISTS jobs(
    id TEXT PRIMARY KEY, tool TEXT, tool_name TEXT, created REAL, finished REAL, status TEXT,
    inputs TEXT, in_size INTEGER, outputs TEXT, out_size INTEGER, message TEXT, params TEXT)""")
_conn.commit()


def save(job) -> None:
    with _lock:
        _conn.execute("INSERT OR REPLACE INTO jobs VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", (
            job.id, job.tool_id, job.tool_name, job.created, job.finished or time.time(), job.status,
            json.dumps(job.inputs, ensure_ascii=False), job.in_size,
            json.dumps(job.outputs, ensure_ascii=False), job.out_size, job.error or job.message or "",
            json.dumps(job.params_summary, ensure_ascii=False)))
        _conn.commit()


def listing(limit: int = 200, q: str = ""):
    with _lock:
        if q:
            rows = _conn.execute("SELECT * FROM jobs WHERE tool_name LIKE ? OR inputs LIKE ? ORDER BY created DESC LIMIT ?",
                                 (f"%{q}%", f"%{q}%", limit)).fetchall()
        else:
            rows = _conn.execute("SELECT * FROM jobs ORDER BY created DESC LIMIT ?", (limit,)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        for k in ("inputs", "outputs", "params"):
            try:
                d[k] = json.loads(d[k] or "[]")
            except Exception:
                d[k] = []
        out.append(d)
    return out


def get(job_id: str):
    with _lock:
        r = _conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    if not r:
        return None
    d = dict(r)
    for k in ("inputs", "outputs", "params"):
        d[k] = json.loads(d[k] or "[]")
    return d


def delete(job_id: str | None = None):
    with _lock:
        if job_id:
            _conn.execute("DELETE FROM jobs WHERE id=?", (job_id,))
        else:
            _conn.execute("DELETE FROM jobs")
        _conn.commit()
