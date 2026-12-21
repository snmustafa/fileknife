"""Job queue: runs tools in the background and keeps progress and results."""
from __future__ import annotations

import os
import shutil
import threading
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import history
from .registry import TOOLS, Tool
from .utils import DATA, JOBS, Cancelled, ToolError, unique_path


class Ctx:
    """Context passed to tool functions."""

    def __init__(self, job: "Job", files: list[Path], params: dict, out_dir: Path, p0=0.0, p1=100.0):
        self.job = job
        self.files = files
        self.p = params
        self.out_dir = out_dir
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.tmp = job.dir / "tmp" / uuid.uuid4().hex[:6]
        self.tmp.mkdir(parents=True, exist_ok=True)
        self._p0, self._p1 = p0, p1
        self.text = ""
        self.html = ""
        self.sources: dict[str, str] = {}

    # progress
    def progress(self, pct: float, msg: str | None = None):
        pct = max(0.0, min(100.0, float(pct)))
        self.job.progress = self._p0 + (self._p1 - self._p0) * pct / 100.0
        if msg:
            self.job.message = msg

    def iter(self, items, msg="İşleniyor"):
        n = len(items) or 1
        for i, it in enumerate(items):
            self.check()
            name = getattr(it, "name", str(it))
            self.progress(i * 100.0 / n, f"{msg}: {name} ({i + 1}/{n})")
            yield i, it
        self.progress(100)

    def sub(self, i, n):
        """Returns a 0-100 sub-progress function for item i."""
        def f(pct, msg=None):
            self.progress((i + pct / 100.0) * 100.0 / max(n, 1), msg)
        return f

    @property
    def cancelled(self):
        return self.job.cancel_flag

    def check(self):
        if self.job.cancel_flag:
            raise Cancelled()

    def out(self, name: str, src: Path | None = None) -> Path:
        p = unique_path(self.out_dir, name)
        p.touch()
        if src is not None:
            self.sources[p.name] = str(src)
        return p

    def out_in(self, rel_dir: str, name: str) -> Path:
        """Output inside a subfolder (e.g. extracting archives)."""
        d = self.out_dir / rel_dir
        d.mkdir(parents=True, exist_ok=True)
        return unique_path(d, name)

    def log(self, line: str):
        self.text += line + "\n"


class Job:
    def __init__(self, tool_name: str, tool_id: str):
        self.id = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
        self.tool_id = tool_id
        self.tool_name = tool_name
        self.dir = JOBS / self.id
        self.dir.mkdir(parents=True, exist_ok=True)
        self.status = "queued"
        self.progress = 0.0
        self.message = "Sırada bekliyor"
        self.created = time.time()
        self.started = None
        self.finished = None
        self.error = ""
        self.cancel_flag = False
        self.inputs: list[dict] = []
        self.outputs: list[dict] = []
        self.in_size = 0
        self.out_size = 0
        self.text = ""
        self.html = ""
        self.warnings: list[str] = []
        self.params_summary: dict = {}

    def to_dict(self):
        return {
            "id": self.id, "tool": self.tool_id, "tool_name": self.tool_name, "status": self.status,
            "progress": round(self.progress, 1), "message": self.message, "error": self.error,
            "inputs": self.inputs, "outputs": self.outputs, "in_size": self.in_size, "out_size": self.out_size,
            "text": self.text, "html": self.html, "warnings": self.warnings,
            "elapsed": round((self.finished or time.time()) - (self.started or self.created), 2),
        }


def resolve_ref(ref: str) -> Path:
    """Safely resolves a path under data/ such as 'uploads/..../file.pdf' or 'jobs/<id>/out/x.pdf'."""
    p = (DATA / ref).resolve()
    if DATA.resolve() not in p.parents or not p.is_file():
        raise ToolError(f"Dosya bulunamadı: {ref}")
    return p


def make_ref(p: Path) -> str:
    return p.resolve().relative_to(DATA.resolve()).as_posix()


class JobManager:
    def __init__(self, workers: int = 2):
        self.pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="arac")
        self.jobs: dict[str, Job] = {}
        self.lock = threading.Lock()

    def get(self, jid) -> Job | None:
        return self.jobs.get(jid)

    def _validate(self, t: Tool, files):
        miss = t.missing()
        if miss:
            from .registry import DEPS
            names = ", ".join(DEPS[m]["label"] for m in miss)
            raise ToolError(f"Bu araç için eksik bileşen: {names}. 'Ayarlar' sayfasından kurabilirsiniz.")
        if t.files in ("single", "multi") and not files:
            raise ToolError("Lütfen dosya seçin.")
        if t.files == "single" and len(files) > 1:
            pass  # single-file tools process each file separately (batch)
        if t.min_files and len(files) < t.min_files:
            raise ToolError(f"Bu araç en az {t.min_files} dosya gerektirir.")
        if t.accept and files:
            allowed = {a.strip().lower() for a in t.accept.split(",") if a.strip()}
            bad = [f.name for f in files if f.suffix.lower() not in allowed]
            if bad:
                raise ToolError(f"Desteklenmeyen dosya türü: {', '.join(bad[:3])}. Kabul edilenler: {t.accept}")

    def submit(self, tool_id: str, refs: list[str], params: dict) -> Job:
        t = TOOLS.get(tool_id)
        if not t or not t.fn:
            raise ToolError("Araç bulunamadı.")
        files = [resolve_ref(r) for r in refs]
        self._validate(t, files)
        prm = t.coerce(params)
        job = Job(t.name, t.id)
        job.params_summary = {k: v for k, v in prm.items() if not k.startswith("_") and "pass" not in k.lower()}
        self._set_inputs(job, files)
        self.jobs[job.id] = job
        self.pool.submit(self._run, job, [(t, prm)], files)
        return job

    def submit_chain(self, refs: list[str], steps: list[dict]) -> Job:
        if not steps:
            raise ToolError("Zincirde en az bir adım olmalı.")
        plan = []
        for i, s in enumerate(steps):
            t = TOOLS.get(s.get("tool"))
            if not t or not t.chainable:
                raise ToolError(f"{i + 1}. adım zincirde kullanılamaz.")
            plan.append((t, t.coerce(s.get("params") or {})))
        files = [resolve_ref(r) for r in refs]
        self._validate(plan[0][0], files)
        for t, _ in plan[1:]:
            if t.missing():
                self._validate(t, files)
        job = Job(" → ".join(t.name for t, _ in plan), "chain")
        job.params_summary = {"adimlar": [t.id for t, _ in plan]}
        self._set_inputs(job, files)
        self.jobs[job.id] = job
        self.pool.submit(self._run, job, plan, files)
        return job

    def run_sync(self, tool_id: str, refs: list[str], params: dict, keep: bool = True) -> dict:
        """Instant run for quick text tools."""
        t = TOOLS.get(tool_id)
        if not t or not t.fn:
            raise ToolError("Araç bulunamadı.")
        files = [resolve_ref(r) for r in refs]
        self._validate(t, files)
        job = Job(t.name, t.id)
        prm = t.coerce(params)
        ctx = Ctx(job, files, prm, job.dir / "out")
        try:
            t.fn(ctx)
            job.text, job.html = ctx.text, ctx.html
            job.status = "done"
            self._collect(job, job.dir / "out", ctx.sources)
            if job.outputs and keep:
                job.finished = time.time()
                history.save(job)
            else:
                job.outputs = []
                shutil.rmtree(job.dir, ignore_errors=True)
        finally:
            shutil.rmtree(job.dir / "tmp", ignore_errors=True)
        return job.to_dict()

    def _set_inputs(self, job, files):
        job.inputs = [{"name": f.name, "size": f.stat().st_size} for f in files]
        job.in_size = sum(i["size"] for i in job.inputs)

    def _run(self, job: Job, plan, files):
        if job.cancel_flag:
            job.status = "cancelled"
            return
        job.status = "running"
        job.started = time.time()
        job.message = "Başladı"
        n = len(plan)
        cur = files
        sources = {}
        try:
            for i, (t, prm) in enumerate(plan):
                last = i == n - 1
                out_dir = job.dir / ("out" if last else f"adim{i + 1}")
                ctx = Ctx(job, cur, prm, out_dir, p0=i * 100.0 / n, p1=(i + 1) * 100.0 / n)
                if n > 1:
                    job.message = f"Adım {i + 1}/{n}: {t.name}"
                t.fn(ctx)
                ctx.check()
                job.text += ctx.text
                job.html = ctx.html or job.html
                sources = ctx.sources
                if not last:
                    cur = sorted([p for p in out_dir.rglob("*") if p.is_file()])
                    if not cur:
                        raise ToolError(f"{t.name} adımı dosya üretmedi; zincir devam edemiyor.")
            self._collect(job, job.dir / "out", sources)
            job.status = "done"
            job.progress = 100
            job.message = "Tamamlandı"
        except Cancelled:
            job.status = "cancelled"
            job.message = "İptal edildi"
        except ToolError as e:
            job.status = "error"
            job.error = str(e)
            job.message = "Hata"
        except Exception as e:
            job.status = "error"
            job.error = f"Beklenmeyen hata: {e}"
            job.message = "Hata"
            (job.dir / "hata.log").write_text(traceback.format_exc(), encoding="utf-8")
        finally:
            job.finished = time.time()
            shutil.rmtree(job.dir / "tmp", ignore_errors=True)
            for d in job.dir.glob("adim*"):
                shutil.rmtree(d, ignore_errors=True)
            try:
                history.save(job)
            except Exception:
                pass

    def _collect(self, job: Job, out_dir: Path, sources: dict):
        outs = []
        if out_dir.exists():
            for p in sorted(out_dir.rglob("*")):
                if p.is_file():
                    if p.stat().st_size == 0:
                        continue
                    rel = p.relative_to(out_dir).as_posix()
                    item = {"name": rel, "size": p.stat().st_size, "ref": make_ref(p)}
                    src = sources.get(p.name) if "/" not in rel else None
                    if src and os.path.exists(src):
                        item["src_size"] = os.path.getsize(src)
                        item["src_name"] = Path(src).name
                    outs.append(item)
        job.outputs = outs
        job.out_size = sum(o["size"] for o in outs)

    def cancel(self, jid):
        j = self.jobs.get(jid)
        if j and j.status in ("queued", "running"):
            j.cancel_flag = True
            if j.status == "queued":
                j.status = "cancelled"
            return True
        return False


manager = JobManager(workers=max(2, min(4, (os.cpu_count() or 2) // 2)))
