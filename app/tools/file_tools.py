"""File management: open/create/convert archives, bulk rename, file compare."""
from __future__ import annotations

import difflib
import hashlib
import html as H
import json
import os
import re
import shutil
import tarfile
import time
import zipfile
from pathlib import Path

from ..core import utils
from ..core.registry import P, tool
from ..core.utils import DATA, ToolError, safe_name, slugify, tr_ascii, tr_lower, tr_title, tr_upper

ARCH_EXT = ".zip,.7z,.rar,.tar,.gz,.tgz,.bz2,.tbz2,.xz,.txz"


def _arch_kind(f: Path) -> str:
    n = f.name.lower()
    for k in (".tar.gz", ".tgz", ".tar.bz2", ".tbz2", ".tar.xz", ".txz", ".tar"):
        if n.endswith(k):
            return "tar"
    e = f.suffix.lower()
    if e == ".zip":
        return "zip"
    if e == ".7z":
        return "7z"
    if e == ".rar":
        return "rar"
    if e in (".gz", ".bz2", ".xz"):
        return "single"
    with open(f, "rb") as fh:
        head = fh.read(8)
    if head.startswith(b"PK"):
        return "zip"
    if head.startswith(b"7z\xbc\xaf"):
        return "7z"
    if head.startswith(b"Rar!"):
        return "rar"
    raise ToolError(f"{f.name}: arşiv türü tanınmadı.")


def _safe_members(dest: Path):
    dest = dest.resolve()
    for p in dest.rglob("*"):
        if dest not in p.resolve().parents and p.resolve() != dest:
            raise ToolError("Arşiv güvenli olmayan yol içeriyor (dizin dışına yazma girişimi).")


def extract_archive(f: Path, dest: Path, password: str = "", ctx=None):
    kind = _arch_kind(f)
    dest.mkdir(parents=True, exist_ok=True)
    pw = password or None
    if kind == "zip":
        try:
            import pyzipper
            zf = pyzipper.AESZipFile(f)
        except ImportError:
            zf = zipfile.ZipFile(f)
        with zf:
            if pw:
                zf.setpassword(pw.encode())
            names = zf.infolist()
            for i, info in enumerate(names):
                if ctx:
                    ctx.check()
                    ctx.progress(i * 100 / max(len(names), 1), f"Açılıyor: {info.filename[:60]}")
                name = info.filename
                if not (info.flag_bits & 0x800):  # without the UTF-8 flag, fix names from Turkish Windows (cp857)
                    try:
                        name = name.encode("cp437").decode("cp857")
                    except Exception:
                        pass
                target = (dest / name).resolve()
                if dest.resolve() not in target.parents and target != dest.resolve():
                    continue
                if info.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                try:
                    with zf.open(info) as src, open(target, "wb") as out:
                        shutil.copyfileobj(src, out)
                except RuntimeError as e:
                    if "password" in str(e).lower() or "encrypted" in str(e).lower():
                        raise ToolError("Arşiv şifreli: doğru şifreyi girin.")
                    raise
                except Exception as e:
                    if "Bad password" in str(e) or "password" in str(e).lower():
                        raise ToolError("Şifre yanlış.")
                    raise
    elif kind == "7z":
        try:
            import py7zr
        except ImportError:
            if not _sevenzip(f, dest, password):
                raise ToolError("7Z için 'py7zr' paketi veya 7-Zip programı gerekli.")
            return
        try:
            with py7zr.SevenZipFile(f, "r", password=pw) as z:
                z.extractall(path=dest)
        except Exception as e:
            if "password" in str(e).lower() or "Password" in type(e).__name__:
                raise ToolError("Arşiv şifreli veya şifre yanlış.")
            if not _sevenzip(f, dest, password):
                raise ToolError(f"7Z açılamadı: {e}")
    elif kind == "rar":
        if _sevenzip(f, dest, password):
            return
        try:
            import rarfile
            if utils.unrar_exe():
                rarfile.UNRAR_TOOL = utils.unrar_exe()
            with rarfile.RarFile(f) as r:
                r.extractall(dest, pwd=pw)
        except ImportError:
            raise ToolError("RAR açmak için bilgisayarınızda 7-Zip veya WinRAR kurulu olmalı.")
        except Exception as e:
            raise ToolError(f"RAR açılamadı ({e}). 7-Zip (https://www.7-zip.org) kurmanız önerilir.")
    elif kind == "tar":
        with tarfile.open(f) as t:
            try:
                t.extractall(dest, filter="data")
            except TypeError:
                for m in t.getmembers():
                    if m.name.startswith(("/", "..")) or ".." in Path(m.name).parts:
                        continue
                    t.extract(m, dest)
    else:
        import bz2
        import gzip
        import lzma
        opener = {".gz": gzip.open, ".bz2": bz2.open, ".xz": lzma.open}[f.suffix.lower()]
        with opener(f, "rb") as src, open(dest / f.stem, "wb") as out:
            shutil.copyfileobj(src, out)
    _safe_members(dest)


def _sevenzip(f, dest, password) -> bool:
    exe = utils.sevenzip_exe()
    if not exe:
        return False
    code, out, err = utils.run_cmd([exe, "x", "-y", f"-o{dest}", f"-p{password or ''}", f], timeout=3600)
    if code != 0:
        if "Wrong password" in (out + err) or "password" in (out + err).lower():
            raise ToolError("Arşiv şifreli veya şifre yanlış.")
        raise ToolError(f"7-Zip hatası: {(err or out).strip()[-300:]}")
    return True


def create_archive(src_items: list[tuple[Path, str]], out: Path, fmt: str, password: str = "", level: int = 6, ctx=None):
    """src_items: [(file path, name inside the archive)]"""
    total = len(src_items) or 1
    if fmt == "zip":
        if password:
            try:
                import pyzipper
            except ImportError:
                raise ToolError("Şifreli ZIP için 'pyzipper' paketi gerekli.")
            with pyzipper.AESZipFile(out, "w", compression=pyzipper.ZIP_DEFLATED, compresslevel=level,
                                     encryption=pyzipper.WZ_AES) as z:
                z.setpassword(password.encode())
                for i, (p, arc) in enumerate(src_items):
                    if ctx:
                        ctx.check()
                        ctx.progress(i * 100 / total, f"Ekleniyor: {arc[:60]}")
                    z.write(p, arc)
        else:
            with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=level) as z:
                for i, (p, arc) in enumerate(src_items):
                    if ctx:
                        ctx.check()
                        ctx.progress(i * 100 / total, f"Ekleniyor: {arc[:60]}")
                    z.write(p, arc)
    elif fmt == "7z":
        try:
            import py7zr
        except ImportError:
            raise ToolError("7Z oluşturmak için 'py7zr' paketi gerekli.")
        filters = [{"id": py7zr.FILTER_LZMA2, "preset": min(9, max(0, level))}]
        if password:
            filters.append({"id": py7zr.FILTER_CRYPTO_AES256_SHA256})
        with py7zr.SevenZipFile(out, "w", password=password or None, filters=filters,
                                header_encryption=bool(password)) as z:
            for i, (p, arc) in enumerate(src_items):
                if ctx:
                    ctx.check()
                    ctx.progress(i * 100 / total, f"Ekleniyor: {arc[:60]}")
                z.write(p, arc)
    elif fmt in ("tar", "tar.gz", "tar.bz2", "tar.xz"):
        if password:
            raise ToolError("TAR arşivleri şifrelemeyi desteklemez; ZIP veya 7Z seçin.")
        mode = {"tar": "w", "tar.gz": "w:gz", "tar.bz2": "w:bz2", "tar.xz": "w:xz"}[fmt]
        with tarfile.open(out, mode) as t:
            for i, (p, arc) in enumerate(src_items):
                if ctx:
                    ctx.progress(i * 100 / total, f"Ekleniyor: {arc[:60]}")
                t.add(p, arc)
    elif fmt == "rar":
        raise ToolError("RAR oluşturma WinRAR lisansı gerektirdiği için desteklenmez; ZIP veya 7Z kullanın.")
    else:
        raise ToolError(f"Bilinmeyen arşiv formatı: {fmt}")


@tool(id="archive_extract", name="Arşiv Aç (ZIP, RAR, 7Z…)", category="files", files="multi", accept=ARCH_EXT,
      desc="ZIP, RAR, 7Z, TAR, GZ arşivlerini açın; şifreli arşivleri destekler. İçerik tek tek veya toplu indirilebilir.",
      optional=["py7zr", "pyzipper", "sevenzip"], keywords="unzip unrar extract ac zip rar 7z tar",
      note="RAR arşivleri için bilgisayarınızda 7-Zip veya WinRAR kurulu olmalıdır.",
      params=[P("password", "Şifre (varsa)", "password"),
              P("subfolder", "Her arşivi kendi klasörüne aç", "checkbox", default=True)])
def archive_extract(ctx):
    for i, f in enumerate(ctx.files):
        if ctx.p["subfolder"] or len(ctx.files) > 1:
            base = safe_name(re.sub(r"\.(tar\.gz|tar\.bz2|tar\.xz|tgz|tbz2|txz|zip|7z|rar|tar|gz|bz2|xz)$", "", f.name, flags=re.I))
            dest = ctx.out_dir / base
            k = 2
            while dest.exists():
                dest = ctx.out_dir / f"{base} ({k})"
                k += 1
        else:
            dest = ctx.out_dir
        sub = ctx.sub(i, len(ctx.files))

        class C:
            cancelled = False

            def check(self):
                ctx.check()

            def progress(self, p, m=None):
                sub(p, m)
        extract_archive(f, dest, ctx.p["password"], C())
    n = sum(1 for p in ctx.out_dir.rglob("*") if p.is_file())
    if n == 0:
        raise ToolError("Arşiv boş veya açılamadı.")
    ctx.log(f"{n} dosya çıkarıldı.")


@tool(id="archive_create", name="Arşiv Oluştur (ZIP / 7Z)", category="files", files="multi",
      desc="Dosyaları ZIP, 7Z veya TAR.GZ olarak sıkıştırın; AES-256 şifre koyabilirsiniz.",
      optional=["py7zr", "pyzipper"], keywords="zip 7z sikistir arsiv olustur compress sifreli",
      params=[P("format", "Format", "select", options=[("zip", "ZIP"), ("7z", "7Z (en iyi sıkıştırma)"),
                                                       ("tar.gz", "TAR.GZ"), ("tar.xz", "TAR.XZ")]),
              P("level", "Sıkıştırma seviyesi", "range", default=6, min=0, max=9),
              P("password", "Şifre (isteğe bağlı, AES-256)", "password"),
              P("name", "Arşiv adı", default="arsiv")])
def archive_create(ctx):
    items = [(f, f.name) for f in ctx.files]
    seen = {}
    fixed = []
    for p, arc in items:
        k = arc.lower()
        if k in seen:
            seen[k] += 1
            st, ex = os.path.splitext(arc)
            arc = f"{st} ({seen[k]}){ex}"
        else:
            seen[k] = 1
        fixed.append((p, arc))
    fmt = ctx.p["format"]
    out = ctx.out(f"{safe_name(ctx.p['name'] or 'arsiv')}.{fmt}")
    create_archive(fixed, out, fmt, ctx.p["password"], int(ctx.p["level"]), ctx)


@tool(id="archive_convert", name="Arşiv Dönüştür", category="files", files="multi", accept=ARCH_EXT,
      desc="RAR → ZIP, 7Z → ZIP, ZIP → 7Z, TAR.GZ → ZIP gibi arşiv format dönüşümleri.",
      optional=["py7zr", "pyzipper", "sevenzip"], keywords="archive converter rar to zip 7z to zip arsiv donustur",
      params=[P("format", "Hedef format", "select", options=[("zip", "ZIP"), ("7z", "7Z"), ("tar.gz", "TAR.GZ")]),
              P("password", "Kaynak arşiv şifresi (varsa)", "password"),
              P("new_password", "Yeni arşiv şifresi (isteğe bağlı)", "password")])
def archive_convert(ctx):
    for i, f in ctx.iter(ctx.files, "Dönüştürülüyor"):
        tmp = ctx.tmp / f"x{i}"
        extract_archive(f, tmp, ctx.p["password"])
        items = [(p, p.relative_to(tmp).as_posix()) for p in sorted(tmp.rglob("*")) if p.is_file()]
        base = re.sub(r"\.(tar\.gz|tar\.bz2|tar\.xz|tgz|zip|7z|rar|tar)$", "", f.name, flags=re.I)
        out = ctx.out(f"{base}.{ctx.p['format']}", src=f)
        create_archive(items, out, ctx.p["format"], ctx.p["new_password"])


# ------------------------------------------------------------------ bulk rename
def _new_name(name: str, i: int, p: dict, mtime: float) -> str:
    stem, ext = os.path.splitext(name)
    s = stem
    if p["find"]:
        if p["regex"]:
            try:
                s = re.sub(p["find"], p["replace"], s)
            except re.error as e:
                raise ToolError(f"Geçersiz düzenli ifade: {e}")
        else:
            s = s.replace(p["find"], p["replace"])
    case = p["case"]
    if case == "upper":
        s = tr_upper(s)
    elif case == "lower":
        s = tr_lower(s)
    elif case == "title":
        s = tr_title(s)
    if p["ascii"]:
        s = tr_ascii(s)
    if p["slug"]:
        s = slugify(s)
    if p["pattern"]:
        num = str(p["start"] + i * p["step"]).zfill(p["digits"])
        date = time.strftime("%Y-%m-%d", time.localtime(mtime))
        s = (p["pattern"].replace("{ad}", s).replace("{n}", num).replace("{tarih}", date)
             .replace("{uzanti}", ext.lstrip(".")))
    s = p["prefix"] + s + p["suffix"]
    if p["ext_case"] == "lower":
        ext = ext.lower()
    elif p["ext_case"] == "upper":
        ext = ext.upper()
    if p["new_ext"].strip():
        ext = "." + p["new_ext"].strip().lstrip(".")
    return safe_name(s + ext)


RENAME_PARAMS = [
    P("pattern", "Ad şablonu (isteğe bağlı)", placeholder="urun-{n} veya {tarih}_{ad}",
      help="{ad} = mevcut ad, {n} = sıra numarası, {tarih} = dosya tarihi, {uzanti} = uzantı"),
    P("start", "Numara başlangıcı", "int", default=1), P("step", "Artış", "int", default=1, min=1),
    P("digits", "Basamak (001 için 3)", "int", default=3, min=1, max=8),
    P("prefix", "Başa ekle"), P("suffix", "Sona ekle"),
    P("find", "Bul"), P("replace", "Değiştir"), P("regex", "Bul/Değiştir için regex kullan", "checkbox"),
    P("case", "Harf", "select", options=[("keep", "Değiştirme"), ("lower", "küçük"), ("upper", "BÜYÜK"), ("title", "Baş Harf")]),
    P("ascii", "Türkçe karakterleri çevir", "checkbox"), P("slug", "Web uyumlu yap (boşluk → -)", "checkbox"),
    P("ext_case", "Uzantı", "select", options=[("keep", "Değiştirme"), ("lower", ".jpg (küçük)"), ("upper", ".JPG (büyük)")]),
    P("new_ext", "Yeni uzantı (isteğe bağlı)", placeholder="jpg"),
    P("sort", "Sıralama (numaralama için)", "select", options=[("name", "Ada göre"), ("date", "Tarihe göre"), ("size", "Boyuta göre")]),
]


@tool(id="bulk_rename", name="Toplu İsim Değiştir", category="files", files="optional", output="mixed",
      desc="Bilgisayarınızdaki bir klasördeki dosyaları (veya yüklediklerinizi) şablon, numara, bul-değiştir ile toplu yeniden adlandırın.",
      keywords="rename isim degistir toplu ad numarala batch",
      note="Klasör modunda dosyalar doğrudan bilgisayarınızda yeniden adlandırılır. Önce 'Önizleme' ile kontrol edin; "
           "her işlem için geri alma dosyası (_geri_al.json) tutulur.",
      params=[P("mode", "Kaynak", "select", options=[("folder", "Bilgisayarımdaki klasör"), ("upload", "Yüklenen dosyalar (ZIP olarak al)")]),
              P("folder", "Klasör yolu", placeholder=r"D:\Fotograflar\Urunler", show_if={"mode": ["folder"]}),
              P("filter", "Dosya filtresi", default="*", show_if={"mode": ["folder"]}, help="örn. *.jpg"),
              P("action", "İşlem", "select", options=[("preview", "Önizleme (değişiklik yapmaz)"), ("apply", "Uygula"),
                                                      ("undo", "Son işlemi geri al")], show_if={"mode": ["folder"]}),
              *RENAME_PARAMS])
def bulk_rename(ctx):
    p = ctx.p
    if p["mode"] == "upload":
        if not ctx.files:
            raise ToolError("Dosya yükleyin veya klasör modunu seçin.")
        key = {"name": lambda f: f.name.lower(), "date": lambda f: f.stat().st_mtime, "size": lambda f: f.stat().st_size}[p["sort"]]
        files = sorted(ctx.files, key=key)
        rows = []
        for i, f in enumerate(files):
            nn = _new_name(f.name, i, p, f.stat().st_mtime)
            dst = ctx.out(nn)
            shutil.copy2(f, dst)
            rows.append((f.name, dst.name))
        ctx.text = "\n".join(f"{a}  →  {b}" for a, b in rows)
        return
    folder = Path(p["folder"].strip().strip('"'))
    if not p["folder"].strip() or not folder.is_dir():
        raise ToolError("Geçerli bir klasör yolu girin (ör. D:\\Fotograflar).")
    undo_file = folder / "_geri_al.json"
    if p["action"] == "undo":
        if not undo_file.exists():
            raise ToolError("Bu klasörde geri alınacak işlem bulunamadı.")
        moves = json.loads(undo_file.read_text(encoding="utf-8"))
        tmp_moves = []
        for new, old in moves:
            src = folder / new
            if src.exists():
                t = folder / f".__tmp_{len(tmp_moves)}_{old}"
                src.rename(t)
                tmp_moves.append((t, folder / old))
        for t, dst in tmp_moves:
            t.rename(dst)
        undo_file.unlink()
        ctx.text = f"{len(tmp_moves)} dosya eski adına döndürüldü."
        return
    import fnmatch
    files = [f for f in folder.iterdir() if f.is_file() and f.name != "_geri_al.json"
             and fnmatch.fnmatch(f.name.lower(), (p["filter"] or "*").lower())]
    key = {"name": lambda f: f.name.lower(), "date": lambda f: f.stat().st_mtime, "size": lambda f: f.stat().st_size}[p["sort"]]
    files.sort(key=key)
    plan = [(f.name, _new_name(f.name, i, p, f.stat().st_mtime)) for i, f in enumerate(files)]
    targets = [b.lower() for a, b in plan]
    dupes = {t for t in targets if targets.count(t) > 1}
    existing = {f.name.lower() for f in folder.iterdir()} - {a.lower() for a, b in plan}
    conflicts = [b for a, b in plan if b.lower() in dupes or b.lower() in existing]
    lines = [f"{'⚠ ' if b in conflicts else ''}{a}  →  {b}" for a, b in plan if a != b]
    if not lines:
        ctx.text = f"{len(files)} dosya bulundu; değişecek ad yok."
        return
    if p["action"] == "preview" or conflicts:
        ctx.text = (f"ÖNİZLEME — {len(lines)} dosya değişecek:\n\n" if not conflicts else
                    f"ÇAKIŞMA VAR ({len(conflicts)} ad tekrar ediyor) — uygulanmadı:\n\n") + "\n".join(lines[:2000])
        return
    tmp = []
    for k, (a, b) in enumerate(plan):
        if a == b:
            continue
        t = folder / f".__ren_{k}_{os.getpid()}"
        (folder / a).rename(t)
        tmp.append((t, b, a))
    for t, b, a in tmp:
        t.rename(folder / b)
    undo_file.write_text(json.dumps([(b, a) for t, b, a in tmp], ensure_ascii=False), encoding="utf-8")
    ctx.text = f"✓ {len(tmp)} dosya yeniden adlandırıldı (geri almak için 'Son işlemi geri al').\n\n" + "\n".join(lines[:2000])


# ------------------------------------------------------------------ compare
def _is_text(b: bytes) -> bool:
    if b"\x00" in b[:8000]:
        return False
    try:
        b[:8000].decode("utf-8")
        return True
    except UnicodeDecodeError:
        try:
            b[:8000].decode("cp1254")
            return True
        except UnicodeDecodeError:
            return False


@tool(id="file_compare", name="Dosya Karşılaştır", category="files", files="multi", min_files=2, output="mixed",
      desc="İki dosyayı karşılaştırın: metin dosyalarında satır satır fark, diğerlerinde hash ve bayt düzeyinde fark.",
      keywords="compare karsilastir diff fark dosya hash ayni mi",
      params=[P("ignore_ws", "Boşluk farklarını yok say", "checkbox"), P("ignore_case", "Büyük/küçük harf farkını yok say", "checkbox"),
              P("context", "Bağlam satırı", "int", default=3, min=0, max=50)])
def file_compare(ctx):
    from ._common import any_text
    a, b = ctx.files[0], ctx.files[1]
    ba, bb = a.read_bytes(), b.read_bytes()
    ha, hb = hashlib.sha256(ba).hexdigest(), hashlib.sha256(bb).hexdigest()
    head = (f"<p><b>{H.escape(a.name)}</b>: {len(ba):,} bayt · SHA-256 {ha[:16]}…<br>"
            f"<b>{H.escape(b.name)}</b>: {len(bb):,} bayt · SHA-256 {hb[:16]}…</p>")
    if ha == hb:
        ctx.html = head + "<h3 style='color:#16a34a'>✓ Dosyalar birebir aynı</h3>"
        ctx.text = "Dosyalar birebir aynı."
        return
    textual = a.suffix.lower() in (".docx", ".pdf") or (_is_text(ba) and _is_text(bb))
    if not textual:
        n = min(len(ba), len(bb))
        first = next((i for i in range(n) if ba[i] != bb[i]), n)
        diff = sum(1 for i in range(n) if ba[i] != bb[i]) + abs(len(ba) - len(bb))
        ctx.html = head + (f"<h3 style='color:#dc2626'>✗ Dosyalar farklı</h3><p>İlk fark: 0x{first:X} ({first:,}). bayt<br>"
                           f"Farklı bayt sayısı: {diff:,}</p>")
        rows = []
        for i in range(max(0, first - 16) // 16 * 16, min(max(len(ba), len(bb)), first + 64), 16):
            ca, cb = ba[i:i + 16], bb[i:i + 16]
            rows.append(f"{i:08X}  {ca.hex(' '):<48}  |  {cb.hex(' ')}")
        ctx.html += "<pre style='font-size:12px'>" + H.escape("\n".join(rows)) + "</pre>"
        ctx.text = f"Dosyalar farklı. İlk fark: {first}. bayt, {diff} farklı bayt."
        return
    ta, tb = any_text(a).splitlines(), any_text(b).splitlines()

    def norm(ls):
        out = ls
        if ctx.p["ignore_ws"]:
            out = [re.sub(r"\s+", " ", l).strip() for l in out]
        if ctx.p["ignore_case"]:
            out = [tr_lower(l) for l in out]
        return out
    na, nb = norm(ta), norm(tb)
    sm = difflib.SequenceMatcher(None, na, nb, autojunk=False)
    added = sum(j2 - j1 for t, i1, i2, j1, j2 in sm.get_opcodes() if t in ("insert", "replace"))
    removed = sum(i2 - i1 for t, i1, i2, j1, j2 in sm.get_opcodes() if t in ("delete", "replace"))
    hd = difflib.HtmlDiff(wrapcolumn=80).make_table(na, nb, a.name, b.name, context=True, numlines=ctx.p["context"])
    style = ("<style>table.diff{font-family:Consolas,monospace;font-size:12px;border-collapse:collapse;width:100%}"
             ".diff_header{background:#eef2ff;color:#555}.diff_next{background:#f5f5f5}.diff_add{background:#c9f7d4}"
             ".diff_chg{background:#fff2a8}.diff_sub{background:#ffd0d0}td{padding:1px 4px;vertical-align:top}</style>")
    ctx.html = head + f"<p><b style='color:#16a34a'>+{added}</b> satır eklendi · <b style='color:#dc2626'>−{removed}</b> satır silindi · " \
                      f"benzerlik %{sm.ratio() * 100:.1f}</p>" + style + hd
    udiff = "\n".join(difflib.unified_diff(ta, tb, a.name, b.name, n=ctx.p["context"], lineterm=""))
    ctx.out("fark.diff").write_text(udiff, encoding="utf-8")
    ctx.out("fark.html").write_text("<!doctype html><meta charset='utf-8'>" + ctx.html, encoding="utf-8")
    ctx.text = udiff[:30000]


@tool(id="find_duplicates", name="Kopya Dosya Bulucu", category="files", files="none", output="mixed",
      desc="Bilgisayarınızdaki bir klasörde içeriği aynı olan (kopya) dosyaları bulun ve kapladıkları alanı görün.",
      keywords="duplicate kopya ayni dosya temizle yer kazan",
      params=[P("folder", "Klasör yolu", required=True, placeholder=r"D:\Belgeler"),
              P("recursive", "Alt klasörleri de tara", "checkbox", default=True),
              P("min_kb", "En küçük dosya (KB)", "int", default=1, min=0)])
def find_duplicates(ctx):
    folder = Path(ctx.p["folder"].strip().strip('"'))
    if not folder.is_dir():
        raise ToolError("Geçerli bir klasör yolu girin.")
    it = folder.rglob("*") if ctx.p["recursive"] else folder.iterdir()
    by_size = {}
    for f in it:
        try:
            if f.is_file() and f.stat().st_size >= ctx.p["min_kb"] * 1024:
                by_size.setdefault(f.stat().st_size, []).append(f)
        except OSError:
            continue
    cands = [g for g in by_size.values() if len(g) > 1]
    groups = {}
    for k, g in enumerate(cands):
        ctx.check()
        ctx.progress(k * 100 / max(len(cands), 1), "Karşılaştırılıyor")
        for f in g:
            h = hashlib.sha1()
            try:
                with open(f, "rb") as fh:
                    for b in iter(lambda: fh.read(1 << 20), b""):
                        h.update(b)
            except OSError:
                continue
            groups.setdefault(h.hexdigest(), []).append(f)
    dup = [g for g in groups.values() if len(g) > 1]
    waste = sum(g[0].stat().st_size * (len(g) - 1) for g in dup)
    lines = [f"{len(dup)} kopya grubu, boşa kullanılan alan: {utils.human(waste)}\n"]
    for g in sorted(dup, key=lambda g: -g[0].stat().st_size * len(g)):
        lines.append(f"■ {utils.human(g[0].stat().st_size)} × {len(g)}")
        lines += [f"   {x}" for x in g]
    ctx.text = "\n".join(lines)
