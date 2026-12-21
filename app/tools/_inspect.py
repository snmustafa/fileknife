"""Inspecting uploaded files: table columns, PDF page thumbnails, media info."""
from __future__ import annotations

import hashlib
from pathlib import Path

from ..core.jobs import make_ref
from ..core.utils import CACHE, ToolError, media_info
from ._common import read_table


def inspect(p: Path, b: dict) -> dict:
    e = p.suffix.lower()
    if e in (".xlsx", ".xlsm", ".xls", ".csv", ".tsv", ".txt", ".json", ".ods"):
        sheets = []
        if e in (".xlsx", ".xlsm", ".xls", ".ods"):
            import pandas as pd
            try:
                sheets = pd.ExcelFile(p).sheet_names
            except Exception:
                sheets = []
        sheet = b.get("sheet") or (sheets[0] if sheets else 0)
        df = read_table(p, sheet=sheet, header=b.get("header", True))
        prev = df.head(8).fillna("").astype(str).values.tolist()
        return {"type": "table", "sheets": sheets, "columns": [str(c) for c in df.columns],
                "rows": len(df), "preview": prev}
    if e == ".pdf":
        from pypdf import PdfReader
        r = PdfReader(str(p))
        enc = r.is_encrypted
        n = 0
        if enc:
            try:
                r.decrypt("")
                n = len(r.pages)
            except Exception:
                n = 0
        else:
            n = len(r.pages)
        return {"type": "pdf", "pages": n, "encrypted": bool(enc)}
    try:
        info = media_info(p)
        return {"type": "media", **info}
    except ToolError:
        pass
    try:
        from PIL import Image
        with Image.open(p) as im:
            return {"type": "image", "width": im.width, "height": im.height, "mode": im.mode, "format": im.format}
    except Exception:
        return {"type": "file"}


def pdf_thumbs(p: Path, max_pages: int = 300) -> dict:
    try:
        import pypdfium2 as pdfium
    except ImportError:
        raise ToolError("Sayfa önizleme için 'pypdfium2' gerekli.")
    h = hashlib.md5(f"{p}{p.stat().st_mtime}{p.stat().st_size}".encode()).hexdigest()[:16]
    d = CACHE / f"thumb-{h}"
    d.mkdir(parents=True, exist_ok=True)
    try:
        pdf = pdfium.PdfDocument(str(p))
    except Exception as e:
        raise ToolError(f"PDF açılamadı (şifreli olabilir): {e}")
    pages = []
    n = len(pdf)
    for i in range(min(n, max_pages)):
        f = d / f"s{i + 1}.jpg"
        if not f.exists():
            page = pdf[i]
            w, hgt = page.get_size()
            scale = 180 / max(w, hgt)
            img = page.render(scale=scale).to_pil().convert("RGB")
            img.save(f, "JPEG", quality=70)
            page.close()
        pages.append({"n": i + 1, "ref": make_ref(f)})
    pdf.close()
    return {"pages": pages, "total": n}
