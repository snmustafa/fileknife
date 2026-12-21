"""Shared helpers for tool modules."""
from __future__ import annotations

import csv
import io
import re
from pathlib import Path

from ..core.utils import ToolError

IMG_EXT = ".jpg,.jpeg,.png,.webp,.avif,.bmp,.tif,.tiff,.gif,.ico,.heic,.jfif"
VIDEO_EXT = ".mp4,.mkv,.mov,.avi,.webm,.wmv,.flv,.m4v,.mpg,.mpeg,.3gp,.ts,.mts,.gif"
AUDIO_EXT = ".mp3,.wav,.ogg,.flac,.m4a,.aac,.opus,.wma,.amr,.aiff,.aif,.webm"
TABLE_EXT = ".xlsx,.xlsm,.xls,.csv,.tsv,.txt,.json,.ods"


# ------------------------------------------------------------------ reading/writing tables
def sniff_text(path: Path) -> tuple[str, str]:
    raw = Path(path).read_bytes()[:200000]
    for enc in ("utf-8-sig", "utf-8"):
        try:
            txt = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        enc = "cp1254"
        txt = raw.decode(enc, "replace")
    lines = [l for l in txt.splitlines()[:50] if l.strip()]
    sample = "\n".join(lines)
    delim = ","
    try:
        delim = csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
    except csv.Error:
        counts = {d: sample.count(d) for d in ",;\t|"}
        delim = max(counts, key=counts.get) if any(counts.values()) else ","
    return enc, delim


def read_table(path: Path, sheet: str | int | None = 0, header: bool = True, all_sheets: bool = False):
    import pandas as pd
    path = Path(path)
    e = path.suffix.lower()
    h = 0 if header else None
    try:
        if e in (".xlsx", ".xlsm", ".xls", ".ods"):
            if e == ".xls":
                try:
                    import xlrd  # noqa
                except ImportError:
                    raise ToolError("Eski .xls dosyaları için 'xlrd' paketi gerekir (Ayarlar > Kur).")
            engine = "odf" if e == ".ods" else None
            if all_sheets:
                return pd.read_excel(path, sheet_name=None, header=h, dtype=object, engine=engine)
            if sheet in (None, ""):
                sheet = 0
            if isinstance(sheet, str) and sheet.isdigit():
                sheet = int(sheet)
            return pd.read_excel(path, sheet_name=sheet, header=h, dtype=object, engine=engine)
        if e == ".json":
            import json
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            if isinstance(data, dict):
                for v in data.values():
                    if isinstance(v, list):
                        data = v
                        break
                else:
                    data = [data]
            df = pd.json_normalize(data)
            return {"Sayfa1": df} if all_sheets else df
        enc, delim = sniff_text(path)
        if e == ".tsv":
            delim = "\t"
        df = pd.read_csv(path, sep=delim, encoding=enc, header=h, dtype=str, keep_default_na=False,
                         engine="python", on_bad_lines="warn")
        return {path.stem[:31]: df} if all_sheets else df
    except ToolError:
        raise
    except Exception as ex:
        raise ToolError(f"{path.name} okunamadı: {ex}")


def write_table(df, path: Path, fmt: str, delim: str = ",", encoding: str = "utf-8-sig", sheet_name="Sayfa1"):
    fmt = fmt.lower()
    if fmt in ("xlsx",):
        with __import__("pandas").ExcelWriter(path, engine="openpyxl") as w:
            df.to_excel(w, index=False, sheet_name=sheet_name[:31] or "Sayfa1")
            autosize(w.sheets[sheet_name[:31] or "Sayfa1"])
    elif fmt in ("csv", "tsv", "txt"):
        df.to_csv(path, index=False, sep="\t" if fmt == "tsv" else delim, encoding=encoding,
                  decimal="," if delim == ";" else ".")
    elif fmt == "json":
        path.write_text(df.to_json(orient="records", force_ascii=False, indent=2), encoding="utf-8")
    elif fmt == "html":
        path.write_text("<!doctype html><meta charset='utf-8'><style>table{border-collapse:collapse;font-family:sans-serif}"
                        "td,th{border:1px solid #ccc;padding:4px 8px}th{background:#eef3ff}</style>"
                        + df.to_html(index=False, na_rep=""), encoding="utf-8")
    elif fmt == "md":
        rows = [list(map(str, df.columns))] + df.astype(str).values.tolist()
        lines = ["| " + " | ".join(r) + " |" for r in rows]
        lines.insert(1, "|" + "---|" * len(df.columns))
        path.write_text("\n".join(lines), encoding="utf-8")
    elif fmt == "sql":
        tname = re.sub(r"\W", "_", path.stem) or "tablo"
        cols = ", ".join(f"`{c}`" for c in df.columns)
        out = []
        for row in df.itertuples(index=False):
            vals = ", ".join("NULL" if (v is None or (isinstance(v, float) and v != v)) else
                             "'" + str(v).replace("'", "''") + "'" for v in row)
            out.append(f"INSERT INTO `{tname}` ({cols}) VALUES ({vals});")
        path.write_text("\n".join(out), encoding="utf-8")
    else:
        raise ToolError(f"Bilinmeyen format: {fmt}")


def autosize(ws):
    try:
        from openpyxl.utils import get_column_letter
        for i, col in enumerate(ws.iter_cols(min_row=1, max_row=min(ws.max_row, 300)), 1):
            width = max((len(str(c.value)) for c in col if c.value is not None), default=8)
            ws.column_dimensions[get_column_letter(i)].width = min(60, max(8, width + 2))
        ws.freeze_panes = "A2"
    except Exception:
        pass


def resolve_column(df, col: str):
    """Turns a column name, letter (A, B..) or number (1, 2..) into the actual column."""
    col = (col or "").strip()
    if not col:
        raise ToolError("Sütun seçmelisiniz.")
    cols = list(df.columns)
    if col in [str(c) for c in cols]:
        return cols[[str(c) for c in cols].index(col)]
    low = [str(c).strip().lower() for c in cols]
    if col.lower() in low:
        return cols[low.index(col.lower())]
    if re.fullmatch(r"[A-Za-z]{1,3}", col):
        n = 0
        for ch in col.upper():
            n = n * 26 + ord(ch) - 64
        if 1 <= n <= len(cols):
            return cols[n - 1]
    if col.isdigit() and 1 <= int(col) <= len(cols):
        return cols[int(col) - 1]
    raise ToolError(f"Sütun bulunamadı: '{col}'. Mevcut sütunlar: {', '.join(map(str, cols[:20]))}")


def parse_number(v, fmt: str = "auto"):
    """Turns values like '1.234,56', '1,234.56', '₺1.250', '12,5' into numbers. None if it can't.
    fmt: auto | tr (1.234,56) | en (1,234.56)"""
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return None if v != v else float(v)
    s = str(v).strip()
    if not s:
        return None
    s = re.sub(r"[^\d,.\-]", "", s)
    if not re.search(r"\d", s):
        return None
    if fmt == "tr":
        s = s.replace(".", "").replace(",", ".")
    elif fmt == "en":
        s = s.replace(",", "")
    elif "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        parts = s.split(",")
        if len(parts) == 2 and len(parts[1]) != 3:
            s = s.replace(",", ".")
        elif len(parts) > 2 or len(parts[1]) == 3:
            s = s.replace(",", "") if len(parts) > 2 else s.replace(",", ".")
    elif s.count(".") > 1:
        s = s.replace(".", "")
    elif s.count(".") == 1 and len(s.split(".")[1]) == 3 and s.split(".")[0].lstrip("-") not in ("", "0"):
        s = s.replace(".", "")  # Turkish thousands separator: 1.250 -> 1250
    try:
        return float(s)
    except ValueError:
        return None


def parse_pages(spec: str, total: int) -> list[int]:
    """Turns a page range like '1-3,5,8-' into a list of 0-based indexes. Empty means all pages."""
    spec = (spec or "").replace(" ", "")
    if not spec:
        return list(range(total))
    out = []
    for part in spec.split(","):
        if not part:
            continue
        m = re.fullmatch(r"(\d*)-(\d*)", part)
        if m:
            a = int(m.group(1) or 1)
            b = int(m.group(2) or total)
            if a > b:
                rng = range(min(a, total), max(b, 1) - 1, -1)
            else:
                rng = range(a, min(b, total) + 1)
            out.extend(i - 1 for i in rng if 1 <= i <= total)
        elif part.isdigit():
            i = int(part)
            if 1 <= i <= total:
                out.append(i - 1)
        elif part.lower() in ("son", "last"):
            out.append(total - 1)
        else:
            raise ToolError(f"Geçersiz sayfa ifadesi: '{part}'. Örnek: 1-3,5,8-")
    if not out:
        raise ToolError("Seçilen aralıkta sayfa yok.")
    return out


def lines_of(text: str) -> list[str]:
    return [l.strip() for l in (text or "").splitlines() if l.strip()]


def read_text_file(p: Path) -> str:
    raw = Path(p).read_bytes()
    for enc in ("utf-8-sig", "utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig", "cp1254", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def docx_text(p: Path) -> str:
    import docx
    d = docx.Document(str(p))
    parts = [para.text for para in d.paragraphs]
    for t in d.tables:
        for row in t.rows:
            parts.append("\t".join(c.text for c in row.cells))
    return "\n".join(parts)


def any_text(p: Path) -> str:
    e = p.suffix.lower()
    if e == ".docx":
        return docx_text(p)
    if e == ".pdf":
        return pdf_text(p)
    if e in (".html", ".htm"):
        from bs4 import BeautifulSoup
        return BeautifulSoup(read_text_file(p), "lxml").get_text("\n")
    return read_text_file(p)


def pdf_text(p: Path, pages=None) -> str:
    try:
        import pypdfium2 as pdfium
        pdf = pdfium.PdfDocument(str(p))
        out = []
        for i in (pages if pages is not None else range(len(pdf))):
            tp = pdf[i].get_textpage()
            out.append(tp.get_text_range())
            tp.close()
        pdf.close()
        return "\n\f".join(out).replace("\r\n", "\n")
    except ImportError:
        from pypdf import PdfReader
        r = PdfReader(str(p))
        return "\n\f".join((r.pages[i].extract_text() or "") for i in (pages if pages is not None else range(len(r.pages))))


def open_pdf_reader(p: Path, password: str = ""):
    from pypdf import PdfReader
    try:
        r = PdfReader(str(p))
    except Exception as e:
        raise ToolError(f"{p.name} bir PDF olarak okunamadı: {e}")
    if r.is_encrypted:
        try:
            if not r.decrypt(password or ""):
                raise ToolError(f"{p.name} şifreli. Önce 'PDF Şifre Kaldır' aracını kullanın.")
        except ToolError:
            raise
        except Exception:
            raise ToolError(f"{p.name} şifreli ve açılamadı.")
    return r


def chunk_text(text: str, size: int = 4500) -> list[str]:
    out, cur = [], ""
    for para in re.split(r"(\n+)", text):
        if len(cur) + len(para) <= size:
            cur += para
            continue
        if cur:
            out.append(cur)
        while len(para) > size:
            cut = para.rfind(". ", 0, size)
            cut = cut + 1 if cut > size // 2 else size
            out.append(para[:cut])
            para = para[cut:]
        cur = para
    if cur:
        out.append(cur)
    return out
