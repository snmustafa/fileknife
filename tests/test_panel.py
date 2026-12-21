"""Conversion panel (app/shell.py): model, keyboard/mouse logic, drawing and real conversions."""
from pathlib import Path

from app import shell
from app.shell import Model, PanelUI


def fmts(ui):
    return [c["fmt"] for c in ui.cells()]


# ---------------------------------------------------------------- model
def test_model_targets_png(png):
    m = Model([str(png)])
    f = [t["fmt"] for t in m.targets]
    assert "png" not in f, "the file's own format must not be listed"
    assert f[:3] == ["jpg", "webp", "pdf"], "the preferred order for images must be kept"
    assert "mp4" not in f, "a still PNG cannot become a video"
    assert m.kind_label == "PNG"
    assert m.title == png.name
    assert "görsel dosyası" in m.subtitle


def test_model_multi(png, jsonfile, tmp_path):
    from PIL import Image
    p2 = tmp_path / "b.png"
    Image.new("RGB", (10, 10)).save(p2)
    m = Model([str(png), str(p2)])
    assert m.title == "2 dosya seçildi"
    assert m.subtitle.startswith("Toplam")
    mixed = Model([str(png), str(jsonfile)])
    assert mixed.kind_label == "KARIŞIK"
    assert mixed.targets == [], "with no common target format the list must be empty"


def test_kind_labels():
    assert shell.kind_of("pdf") == "belge"
    assert shell.kind_of("mp3") == "ses"
    assert shell.kind_of("webp-anim") == "animasyon"
    assert shell.label("webp-anim") == "WEBP"


# ---------------------------------------------------------------- keyboard
def test_typing_filters_and_enter_converts(png):
    ui = PanelUI(Model([str(png)]))
    assert ui.char("p") == ["redraw"]
    assert ui.char("d") == ["redraw"]
    assert fmts(ui)[0] == "pdf"
    eff = ui.key(0x0D)                       # Enter
    assert eff[0] == "convert:pdf"
    assert ui.m.state == "work" and ui.m.target == "pdf"


def test_arrow_navigation_bounds(png):
    ui = PanelUI(Model([str(png)]))
    n = len(ui.cells())
    ui.key(0x25)                             # left: stays at 0
    assert ui.focus == 0
    ui.key(0x27)
    assert ui.focus == 1
    ui.key(0x28)                             # down: one row
    assert ui.focus == 1 + shell.COLS
    for _ in range(10):
        ui.key(0x28)
    assert ui.focus < n


def test_escape_clears_query_then_closes(png):
    ui = PanelUI(Model([str(png)]))
    ui.char("j")
    assert ui.key(0x1B) == ["redraw"] and ui.query == ""
    assert ui.key(0x1B) == ["close"]


def test_escape_while_working_hides(png):
    ui = PanelUI(Model([str(png)]))
    ui.m.state = "work"
    assert ui.key(0x1B) == ["hide"]


def test_backspace_and_query_limit(png):
    ui = PanelUI(Model([str(png)]))
    for ch in "abcdefghijklmnop":
        ui.char(ch)
    assert len(ui.query) == 12
    ui.key(0x08)
    assert len(ui.query) == 11
    assert ui.char("*") == [], "special characters are not typed into the search"


def test_missing_dependency_shows_notice(png):
    m = Model([str(png)])
    m.targets[0] = {**m.targets[0], "ok": False, "needs": ["ffmpeg"]}
    ui = PanelUI(m)
    assert ui.choose(0) == ["redraw"]
    assert "ffmpeg" in ui.notice and m.state == "idle"


def test_more_cell_when_too_many(png):
    m = Model([str(png)])
    base = m.targets[0]
    m.targets = [{**base, "fmt": f"f{i}", "label": f"F{i}"} for i in range(30)]
    ui = PanelUI(m)
    cells = ui.cells()
    assert len(cells) == shell.MAX_CELLS
    assert cells[-1]["fmt"] == "__more__" and cells[-1]["label"] == f"+{30 - shell.MAX_CELLS + 1}"
    assert ui.choose(len(cells) - 1) == ["open_panel", "close"]


# ---------------------------------------------------------------- mouse and drawing
def center(rect):
    x, y, w, h = rect
    return x + w / 2, y + h / 2


def region(ui, rid):
    for r, i in ui.regions:
        if i == rid:
            return r
    raise AssertionError(f"region {rid} was not drawn")


def test_click_cell_starts_conversion(png):
    ui = PanelUI(Model([str(png)]))
    ui.render()
    r = region(ui, ("cell", 1))
    assert ui.move(*center(r)) is True and ui.focus == 1
    eff = ui.click(*center(r))
    assert eff[0] == f"convert:{ui.m.targets[1]['fmt']}"


def test_click_close_and_outside(png):
    ui = PanelUI(Model([str(png)]))
    ui.render()
    assert ui.click(*center(region(ui, "close"))) == ["close"]
    assert ui.click(2, 2) == ["close"], "clicking the shadow area (outside the card) closes"
    w, h = shell.window_size(ui.m)
    assert ui.click(shell.SHADOW + 5, h / 2) == [], "clicking an empty spot on the card does nothing"


def test_done_state_buttons(png):
    ui = PanelUI(Model([str(png)]))
    ui.m.state, ui.m.outputs = "done", [png]
    ui.render()
    assert ui.click(*center(region(ui, "reveal"))) == ["reveal", "close"]
    ui.render()
    assert ui.click(*center(region(ui, "open_out"))) == ["open_output", "close"]
    ui.m.state = "done"
    ui.render()
    assert ui.click(*center(region(ui, "again"))) == ["redraw"]
    assert ui.m.state == "idle" and ui.m.outputs == []


def test_err_state_buttons(png):
    ui = PanelUI(Model([str(png)]))
    ui.m.state, ui.m.message = "err", "A long error message " * 20
    ui.render()
    assert ui.click(*center(region(ui, "dismiss"))) == ["close"]
    assert ui.click(*center(region(ui, "back"))) == ["redraw"] and ui.m.state == "idle"


def test_render_all_states_both_themes(png, jsonfile):
    for f in (png, jsonfile):
        for dark in (False, True):
            for st in ("idle", "work", "done", "err"):
                ui = PanelUI(Model([str(f)]), dark=dark)
                ui.m.state, ui.m.outputs, ui.m.progress, ui.m.target = st, [Path(f)], 40, "pdf"
                for scale in (1.0, 1.5):
                    img = ui.render(scale)
                    w, h = shell.window_size(ui.m)
                    assert img.size == (round(w * scale), round(h * scale))
                    assert img.mode == "RGBA"
                    assert img.getpixel((0, 0))[3] == 0, "the window corner must be transparent"
                    cx, cy = img.size[0] // 2, shell.SHADOW * scale + 5
                    assert img.getpixel((int(cx), int(cy)))[3] == 255, "the card must be opaque"


def test_long_filename_is_ellipsized(tmp_path):
    from PIL import Image, ImageDraw
    d = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    fnt = shell.font(14)
    s = shell._ellipsize(d, "Çok uzun bir dosya adı ki panele asla sığmayacak kadar uzun 2026.png", fnt, 200)
    assert s.endswith("2026.png") and "…" in s
    assert d.textlength(s, font=fnt) <= 200


def test_preview_sheet(png, tmp_path):
    out = shell.preview_sheet([str(png)], tmp_path / "onizleme.png")
    assert out.exists() and out.stat().st_size > 10_000


# ---------------------------------------------------------------- real conversions
def test_convert_worker_writes_next_to_original(png):
    m = Model([str(png)])
    shell.convert_worker(m, "jpg")
    assert m.state == "done", m.message
    out = m.outputs[0]
    assert out.parent == png.parent and out.suffix == ".jpg" and out.stat().st_size > 0
    m2 = Model([str(png)])
    shell.convert_worker(m2, "jpg")
    assert m2.outputs[0].name.endswith("(2).jpg"), "(2) must be added when the name exists"


def test_convert_worker_json_to_xml(jsonfile):
    m = Model([str(jsonfile)])
    shell.convert_worker(m, "xml")
    assert m.state == "done", m.message
    assert "<firma>" in m.outputs[0].read_text(encoding="utf-8")


def test_convert_worker_reports_errors(tmp_path):
    bad = tmp_path / "bozuk.png"
    bad.write_bytes(b"bu bir png degil")
    m = Model.__new__(Model)
    m.files, m.exts, m.state, m.job, m.message, m.outputs = [bad], ["png"], "work", None, "", []
    shell.convert_worker(m, "jpg")
    assert m.state == "err" and m.message


def test_unique_name(tmp_path):
    (tmp_path / "a.jpg").write_text("x")
    (tmp_path / "a (2).jpg").write_text("x")
    assert shell.unique(tmp_path, "a.jpg").name == "a (3).jpg"


def test_dedupe_files(png, tmp_path):
    assert shell.dedupe_files([str(png), str(png), str(tmp_path / "yok.png"), str(tmp_path)]) == [str(png)]
