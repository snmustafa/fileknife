"""Excel / CSV tools (pandas + openpyxl)."""
from __future__ import annotations

import math
import re

from ..core.registry import P, tool
from ..core.utils import ToolError, safe_name, tr_lower, tr_title, tr_upper
from ._common import TABLE_EXT, parse_number, read_table, resolve_column, write_table

OUT_FMTS = [("xlsx", "Excel (.xlsx)"), ("csv", "CSV"), ("json", "JSON"), ("html", "HTML tablo"), ("tsv", "TSV")]


def _csv_opts():
    return [P("delim", "CSV ayırıcı", "select", default=";", options=[(";", "Noktalı virgül ; (Türkçe Excel)"),
                                                                     (",", "Virgül ,"), ("\t", "Sekme")],
              show_if={"out": ["csv"]}),
            P("encoding", "CSV kodlaması", "select", options=[("utf-8-sig", "UTF-8 (Excel uyumlu)"), ("utf-8", "UTF-8 (BOM'suz)"),
                                                             ("cp1254", "Windows-1254 (Türkçe)")], show_if={"out": ["csv"]})]


def _write(ctx, df, stem, src=None, sheet="Sayfa1"):
    fmt = ctx.p.get("out", "xlsx")
    out = ctx.out(f"{stem}.{fmt}", src=src)
    write_table(df, out, fmt, ctx.p.get("delim", ";"), ctx.p.get("encoding", "utf-8-sig"), sheet)
    return out


@tool(id="table_merge", name="Excel / CSV Birleştir", category="excel", files="multi", accept=TABLE_EXT, min_files=1,
      desc="Birden çok Excel/CSV dosyasını (ve sayfalarını) tek tabloda alt alta veya ayrı sayfalar olarak birleştirin.",
      requires=["pandas", "openpyxl"], keywords="merge birlestir excel csv combine append",
      params=[P("mode", "Birleştirme şekli", "select", options=[("stack", "Alt alta (tek tablo)"),
                                                               ("sheets", "Her dosya ayrı çalışma sayfası")]),
              P("all_sheets", "Excel dosyalarındaki tüm sayfaları al", "checkbox", default=True),
              P("source", "Kaynak dosya adını sütun olarak ekle", "checkbox", default=True, show_if={"mode": ["stack"]}),
              P("dedupe", "Tekrarlanan satırları kaldır", "checkbox", show_if={"mode": ["stack"]}),
              P("out", "Çıktı formatı", "select", options=OUT_FMTS, show_if={"mode": ["stack"]}),
              *_csv_opts(),
              P("name", "Dosya adı", default="birlesik")])
def table_merge(ctx):
    import pandas as pd
    p = ctx.p
    frames = []
    for i, f in ctx.iter(ctx.files, "Okunuyor"):
        if p["all_sheets"]:
            for sh, df in read_table(f, all_sheets=True).items():
                frames.append((f"{f.stem}" + (f" - {sh}" if f.suffix.lower() in (".xlsx", ".xls", ".xlsm", ".ods") else ""), df))
        else:
            frames.append((f.stem, read_table(f)))
    name = safe_name(p["name"] or "birlesik")
    if p["mode"] == "sheets":
        out = ctx.out(f"{name}.xlsx")
        from ._common import autosize
        used = set()
        with pd.ExcelWriter(out, engine="openpyxl") as w:
            for label, df in frames:
                sh = re.sub(r"[\[\]:*?/\\]", "_", label)[:31] or "Sayfa"
                k = 2
                while sh.lower() in used:
                    sh = f"{sh[:28]}_{k}"
                    k += 1
                used.add(sh.lower())
                df.to_excel(w, sheet_name=sh, index=False)
                autosize(w.sheets[sh])
        return
    parts = []
    for label, df in frames:
        df = df.copy()
        df.columns = [str(c).strip() for c in df.columns]
        if p["source"]:
            df.insert(0, "Kaynak", label)
        parts.append(df)
    res = pd.concat(parts, ignore_index=True, sort=False)
    before = len(res)
    if p["dedupe"]:
        cols = [c for c in res.columns if c != "Kaynak"]
        res = res.drop_duplicates(subset=cols)
    _write(ctx, res, name)
    ctx.log(f"{len(frames)} tablo birleştirildi, {len(res)} satır." + (f" {before - len(res)} tekrar kaldırıldı." if p["dedupe"] else ""))


@tool(id="table_clean", name="Veri Temizle", category="excel", files="multi", accept=TABLE_EXT,
      desc="Boş satır/sütunları, gereksiz boşlukları, tekrarları kaldırın; metni düzeltin, sayıları gerçek sayıya çevirin.",
      requires=["pandas", "openpyxl"], keywords="clean temizle duplicate tekrar bosluk trim normalize",
      params=[P("sheet", "Çalışma sayfası", "sheet"),
              P("trim", "Baştaki/sondaki ve çift boşlukları temizle", "checkbox", default=True),
              P("empty_rows", "Boş satırları sil", "checkbox", default=True),
              P("empty_cols", "Boş sütunları sil", "checkbox", default=True),
              P("dedupe", "Tekrarlanan satırları sil", "checkbox", default=True),
              P("dedupe_col", "Tekrar kontrol sütunu (boş = tüm satır)", "column", show_if={"dedupe": [True]}),
              P("case", "Büyük/küçük harf", "select", options=[("keep", "Değiştirme"), ("upper", "TÜMÜ BÜYÜK"),
                                                               ("lower", "tümü küçük"), ("title", "Baş Harfler Büyük")]),
              P("numbers", "Sayı gibi görünen metinleri sayıya çevir (1.234,56 → 1234.56)", "checkbox", default=True),
              P("ascii", "Türkçe karakterleri İngilizceye çevir (ş→s, ğ→g…)", "checkbox"),
              P("strip_chars", "Silinecek karakterler", placeholder="örn. *#\""),
              P("phone", "Telefon sütunu (normalize et: 05XX XXX XX XX)", "column"),
              P("out", "Çıktı formatı", "select", options=[("same", "Aynı format")] + OUT_FMTS),
              *_csv_opts()])
def table_clean(ctx):
    import pandas as pd
    from ..core.utils import tr_ascii
    p = ctx.p
    for f in ctx.files:
        df = read_table(f, sheet=p["sheet"] or 0)
        n0, c0 = df.shape
        df.columns = [re.sub(r"\s+", " ", str(c)).strip() if p["trim"] else str(c) for c in df.columns]
        sc = p["strip_chars"]

        def fix(v):
            if not isinstance(v, str):
                return v
            if p["trim"]:
                v = re.sub(r"[ \t ]+", " ", v).strip()
            if sc:
                v = v.translate({ord(ch): None for ch in sc})
            if p["case"] == "upper":
                v = tr_upper(v)
            elif p["case"] == "lower":
                v = tr_lower(v)
            elif p["case"] == "title":
                v = tr_title(v)
            if p["ascii"]:
                v = tr_ascii(v)
            if p["numbers"] and v and re.fullmatch(r"[-+]?(₺|\$|€)?\s*[\d.,\s]*\d[\d.,]*\s*(%|₺|TL|tl|\$|€)?", v) and not re.fullmatch(r"0\d{6,}", v.replace(" ", "")):
                n = parse_number(v.replace("%", "").replace("TL", "").replace("tl", ""))
                if n is not None:
                    return int(n) if n.is_integer() and abs(n) < 1e15 and "," not in v and "." not in v else n
            return v
        df = df.map(fix) if hasattr(df, "map") else df.applymap(fix)
        if p["phone"]:
            col = resolve_column(df, p["phone"])

            def ph(v):
                d = re.sub(r"\D", "", str(v))
                if d.startswith("90") and len(d) == 12:
                    d = "0" + d[2:]
                if len(d) == 10 and d.startswith("5"):
                    d = "0" + d
                if len(d) == 11 and d.startswith("0"):
                    return f"{d[:4]} {d[4:7]} {d[7:9]} {d[9:]}"
                return v
            df[col] = df[col].map(ph)
        if p["empty_rows"]:
            df = df[~df.apply(lambda r: all(str(x).strip() in ("", "nan", "None") for x in r), axis=1)]
        if p["empty_cols"]:
            keep = [c for c in df.columns if not all(str(x).strip() in ("", "nan", "None") for x in df[c])]
            df = df[keep]
        if p["dedupe"]:
            sub = [resolve_column(df, p["dedupe_col"])] if p["dedupe_col"] else None
            df = df.drop_duplicates(subset=sub)
        n1, c1 = df.shape
        fmt = p["out"]
        if fmt == "same":
            e = f.suffix.lower().lstrip(".")
            fmt = e if e in ("xlsx", "csv", "json", "tsv") else "xlsx"
        ctx.p["out"] = fmt
        _write(ctx, df.reset_index(drop=True), f"{f.stem}_temiz", src=f)
        ctx.p["out"] = p["out"]
        ctx.log(f"{f.name}: {n0}→{n1} satır, {c0}→{c1} sütun.")


ROUND = [("2", "2 ondalık (12,35)"), ("0", "Tam sayı (12)"), ("90", "…,90 ile bitir"), ("99", "…,99 ile bitir"),
         ("5", "5'in katına yuvarla"), ("10", "10'un katına yuvarla"), ("none", "Yuvarlama yok")]


def round_price(v: float, mode: str) -> float:
    if mode == "none":
        return v
    if mode == "2":
        return round(v + 1e-9, 2)
    if mode == "0":
        return float(math.floor(v + 0.5))
    if mode in ("90", "99"):
        return math.floor(v) + int(mode) / 100
    step = int(mode)
    return float(round(v / step) * step)


@tool(id="price_edit", name="Toplu Fiyat Düzenle", category="excel", files="single", accept=TABLE_EXT,
      desc="Fiyat sütununa toplu zam/indirim, KDV ekleme/çıkarma, kur çevirme ve psikolojik fiyat yuvarlama uygulayın.",
      requires=["pandas", "openpyxl"], keywords="fiyat zam indirim kdv price toplu guncelle yuvarla",
      params=[P("sheet", "Çalışma sayfası", "sheet"),
              P("column", "Fiyat sütunu", "column", required=True),
              P("op", "İşlem", "select", options=[("inc", "% Zam"), ("dec", "% İndirim"), ("add", "Sabit tutar ekle"),
                                                  ("sub", "Sabit tutar çıkar"), ("mul", "Çarp (kur, katsayı)"),
                                                  ("kdv_add", "KDV ekle (hariç → dahil)"), ("kdv_sub", "KDV çıkar (dahil → hariç)"),
                                                  ("set", "Sabit değere ayarla")]),
              P("value", "Değer", "number", default=10, help="Yüzde, tutar, katsayı veya KDV oranı (%)"),
              P("round", "Yuvarlama", "select", default="2", options=ROUND),
              P("target", "Sonucu nereye yaz", "select", options=[("new", "Yeni sütuna"), ("same", "Aynı sütunun üzerine")]),
              P("new_name", "Yeni sütun adı", default="Yeni Fiyat", show_if={"target": ["new"]}),
              P("numfmt", "Sayı biçimi (metin fiyatlar için)", "select", options=[("auto", "Otomatik"), ("tr", "1.234,56"),
                                                                                  ("en", "1,234.56")]),
              P("filter_col", "Sadece şu sütunda… (isteğe bağlı)", "column"),
              P("filter_val", "…bu değeri içeren satırlara uygula"),
              P("out", "Çıktı formatı", "select", options=OUT_FMTS), *_csv_opts()])
def price_edit(ctx):
    p = ctx.p
    f = ctx.files[0]
    df = read_table(f, sheet=p["sheet"] or 0)
    col = resolve_column(df, p["column"])
    v = p["value"]
    mask = None
    if p["filter_col"] and p["filter_val"]:
        fc = resolve_column(df, p["filter_col"])
        mask = df[fc].astype(str).str.contains(p["filter_val"], case=False, regex=False)
    changed, bad = 0, 0
    results = []
    for i, x in enumerate(df[col]):
        n = parse_number(x, p["numfmt"])
        apply = mask is None or bool(mask.iloc[i])
        if n is None or not apply:
            if n is None and str(x).strip() not in ("", "nan", "None"):
                bad += 1
            results.append(x if p["target"] == "same" else (n if n is not None else None))
            continue
        op = p["op"]
        r = {"inc": n * (1 + v / 100), "dec": n * (1 - v / 100), "add": n + v, "sub": n - v, "mul": n * v,
             "kdv_add": n * (1 + v / 100), "kdv_sub": n / (1 + v / 100), "set": v}[op]
        results.append(round_price(r, p["round"]))
        changed += 1
    if p["target"] == "same":
        df[col] = results
    else:
        idx = list(df.columns).index(col) + 1
        name = p["new_name"] or "Yeni Fiyat"
        if name in df.columns:
            name += " (2)"
        df.insert(idx, name, results)
    _write(ctx, df, f"{f.stem}_fiyat", src=f)
    ctx.log(f"{changed} fiyat güncellendi." + (f" {bad} hücre sayıya çevrilemedi ve değiştirilmedi." if bad else ""))


@tool(id="kdv_calc", name="KDV ve Yüzde Hesaplama", category="excel", also=["extra"], files="none", live=True, output="text",
      desc="KDV dahil/hariç hesaplama, yüzde, kâr marjı ve değişim oranını anında hesaplayın.",
      keywords="kdv vat yuzde hesap kar marji iskonto tevkifat",
      params=[P("mode", "Hesaplama", "select", options=[
                  ("kdv_ex", "KDV hariç tutardan → dahil"), ("kdv_in", "KDV dahil tutardan → hariç"),
                  ("pct_of", "A'nın %B'si kaç?"), ("what_pct", "A, B'nin yüzde kaçı?"), ("change", "A'dan B'ye % değişim"),
                  ("margin", "Maliyet ve satıştan kâr / marj"), ("markup", "Maliyete % kâr ekle"),
                  ("discount", "Art arda iskonto (A tutarına %B ve %C)")]),
              P("a", "A / Tutar", "number", default=1000),
              P("rate", "KDV oranı (%)", "select", default="20", options=[("1", "%1"), ("10", "%10"), ("20", "%20"),
                                                                         ("0", "%0")], show_if={"mode": ["kdv_ex", "kdv_in"]}),
              P("b", "B", "number", default=20, show_if={"mode": ["pct_of", "what_pct", "change", "margin", "markup", "discount"]}),
              P("c", "C", "number", default=10, show_if={"mode": ["discount"]})])
def kdv_calc(ctx):
    p = ctx.p
    a, b = p["a"], p["b"]

    def m(x):
        return f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    mode = p["mode"]
    if mode in ("kdv_ex", "kdv_in"):
        r = float(p["rate"]) / 100
        if mode == "kdv_ex":
            net, kdv = a, a * r
        else:
            net = a / (1 + r)
            kdv = a - net
        ctx.text = (f"KDV hariç tutar : {m(net)} ₺\nKDV (%{p['rate']})       : {m(kdv)} ₺\nKDV dahil tutar : {m(net + kdv)} ₺")
    elif mode == "pct_of":
        ctx.text = f"{m(a)} sayısının %{m(b)}'si = {m(a * b / 100)}\n{m(a)} + %{m(b)} = {m(a * (1 + b / 100))}\n{m(a)} − %{m(b)} = {m(a * (1 - b / 100))}"
    elif mode == "what_pct":
        if b == 0:
            raise ToolError("B sıfır olamaz.")
        ctx.text = f"{m(a)}, {m(b)} sayısının %{m(a / b * 100)}'ü/'sı"
    elif mode == "change":
        if a == 0:
            raise ToolError("A sıfır olamaz.")
        ch = (b - a) / a * 100
        ctx.text = f"{m(a)} → {m(b)} : %{m(ch)} {'artış' if ch >= 0 else 'azalış'}  (fark {m(b - a)})"
    elif mode == "margin":
        if b == 0 or a == 0:
            raise ToolError("Değerler sıfır olamaz.")
        ctx.text = (f"Maliyet: {m(a)}  Satış: {m(b)}\nKâr: {m(b - a)}\nKâr marjı (satışa göre): %{m((b - a) / b * 100)}\n"
                    f"Kâr oranı (maliyete göre, markup): %{m((b - a) / a * 100)}")
    elif mode == "markup":
        s = a * (1 + b / 100)
        ctx.text = f"Maliyet {m(a)} + %{m(b)} kâr = {m(s)}\nKDV %20 dahil: {m(s * 1.2)}\nKDV %10 dahil: {m(s * 1.1)}"
    else:
        s1 = a * (1 - b / 100)
        s2 = s1 * (1 - p["c"] / 100)
        ctx.text = (f"%{m(b)} iskonto sonrası: {m(s1)}\n+ %{m(p['c'])} iskonto sonrası: {m(s2)}\n"
                    f"Toplam indirim: {m(a - s2)} (%{m((a - s2) / a * 100 if a else 0)})")


@tool(id="table_split", name="Excel Böl", category="excel", files="single", accept=TABLE_EXT,
      desc="Çalışma sayfalarını ayrı dosyalara ayırın, bir sütun değerine göre veya N satırda bir bölün.",
      requires=["pandas", "openpyxl"], keywords="split bol ayir sayfa",
      params=[P("mode", "Bölme şekli", "select", options=[("sheets", "Her çalışma sayfası ayrı dosya"),
                                                          ("column", "Sütun değerine göre (ör. il, kategori)"),
                                                          ("rows", "Her N satırda bir")]),
              P("sheet", "Çalışma sayfası", "sheet", show_if={"mode": ["column", "rows"]}),
              P("column", "Sütun", "column", show_if={"mode": ["column"]}),
              P("n", "Satır sayısı", "int", default=1000, min=1, show_if={"mode": ["rows"]}),
              P("out", "Çıktı formatı", "select", options=OUT_FMTS), *_csv_opts()])
def table_split(ctx):
    p = ctx.p
    f = ctx.files[0]
    if p["mode"] == "sheets":
        for name, df in read_table(f, all_sheets=True).items():
            _write(ctx, df, safe_name(f"{f.stem}_{name}"), sheet=str(name))
        return
    df = read_table(f, sheet=p["sheet"] or 0)
    if p["mode"] == "column":
        col = resolve_column(df, p["column"])
        for val, g in df.groupby(df[col].astype(str), sort=True):
            _write(ctx, g, safe_name(f"{f.stem}_{str(val).strip()}"[:100]))
    else:
        n = p["n"]
        for k in range(0, len(df), n):
            _write(ctx, df.iloc[k:k + n], f"{f.stem}_{k // n + 1:03d}")


@tool(id="table_compare", name="İki Tabloyu Karşılaştır", category="excel", files="multi", accept=TABLE_EXT, min_files=2,
      desc="İki Excel/CSV listesini bir anahtar sütuna göre karşılaştırın: eklenen, silinen ve değişen kayıtları bulun.",
      requires=["pandas", "openpyxl"], keywords="compare karsilastir fark diff vlookup duseyara eslestir",
      params=[P("key", "Anahtar sütun (ör. Stok Kodu)", "column", required=True)])
def table_compare(ctx):
    import pandas as pd
    a, b = read_table(ctx.files[0]), read_table(ctx.files[1])
    ka, kb = resolve_column(a, ctx.p["key"]), resolve_column(b, ctx.p["key"])
    a[ka], b[kb] = a[ka].astype(str).str.strip(), b[kb].astype(str).str.strip()
    sa, sb = set(a[ka]), set(b[kb])
    only_a = a[a[ka].isin(sa - sb)]
    only_b = b[b[kb].isin(sb - sa)]
    common_cols = [c for c in a.columns if c in b.columns and c != ka]
    m = a.merge(b, left_on=ka, right_on=kb, suffixes=(" (1)", " (2)"))
    diffs = []
    for _, r in m.iterrows():
        for c in common_cols:
            x, y = r[f"{c} (1)"], r[f"{c} (2)"]
            if str(x) != str(y) and not (pd.isna(x) and pd.isna(y)):
                diffs.append({"Anahtar": r[ka], "Sütun": c, ctx.files[0].stem: x, ctx.files[1].stem: y})
    out = ctx.out("karsilastirma.xlsx")
    from ._common import autosize
    with pd.ExcelWriter(out, engine="openpyxl") as w:
        pd.DataFrame([{"Bilgi": "Yalnızca 1. dosyada", "Adet": len(only_a)}, {"Bilgi": "Yalnızca 2. dosyada", "Adet": len(only_b)},
                      {"Bilgi": "Değişen hücre", "Adet": len(diffs)}]).to_excel(w, sheet_name="Özet", index=False)
        only_a.to_excel(w, sheet_name="Sadece 1. dosya", index=False)
        only_b.to_excel(w, sheet_name="Sadece 2. dosya", index=False)
        pd.DataFrame(diffs or [{"Anahtar": "", "Sütun": "Fark yok"}]).to_excel(w, sheet_name="Değişenler", index=False)
        for ws in w.sheets.values():
            autosize(ws)
    ctx.text = (f"Yalnızca {ctx.files[0].name}: {len(only_a)} kayıt\nYalnızca {ctx.files[1].name}: {len(only_b)} kayıt\n"
                f"Ortak kayıt: {len(sa & sb)}\nDeğişen hücre: {len(diffs)}")
