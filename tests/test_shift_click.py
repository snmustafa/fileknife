"""Decision logic of the Shift + click listener (the parts that don't depend on Windows)."""
import json

import pytest

from app import shift_click as sc


def test_file_view_detection():
    assert sc.is_file_view(["DirectUIHWND", "SHELLDLL_DefView", "DUIViewWndClassName", "ShellTabWindowClass", "CabinetWClass"])
    assert sc.is_file_view(["SysListView32", "SHELLDLL_DefView", "Progman"]), "desktop"
    assert sc.is_file_view(["SysListView32", "SHELLDLL_DefView", "WorkerW"]), "desktop (background slideshow)"
    assert not sc.is_file_view(["SysTreeView32", "NamespaceTreeControl", "CabinetWClass"]), "left navigation pane"
    assert not sc.is_file_view(["Microsoft.UI.Content.DesktopChildSiteBridge", "CabinetWClass"]), "Win11 address bar / Home"
    assert not sc.is_file_view(["DirectUIHWND", "SHELLDLL_DefView", "#32770"]), "another program's Open File dialog"
    assert not sc.is_file_view([])


def test_single_click_selects_only_clicked(tmp_path):
    a, b, c = (tmp_path / n for n in ("a.png", "b.png", "c.png"))
    for p in (a, b, c):
        p.write_bytes(b"x")
    # a was selected, then Shift+click on c -> Explorer selects a..c, but only c should open
    assert sc.decide_files(str(c), [str(a)]) == [str(c)]
    assert sc.decide_files(str(c), []) == [str(c)]


def test_click_inside_multi_selection_keeps_selection(tmp_path):
    a, b, c = (tmp_path / n for n in ("a.png", "b.jpg", "c.png"))
    for p in (a, b, c):
        p.write_bytes(b"x")
    assert sc.decide_files(str(b), [str(a), str(b), str(c)]) == [str(a), str(b), str(c)]
    # case differences are the same file on Windows
    if sc.os.name == "nt":
        assert len(sc.decide_files(str(b).upper(), [str(a), str(b)])) == 2


def test_click_outside_multi_selection_uses_clicked(tmp_path):
    a, b, c = (tmp_path / n for n in ("a.png", "b.png", "c.png"))
    for p in (a, b, c):
        p.write_bytes(b"x")
    assert sc.decide_files(str(c), [str(a), str(b)]) == [str(c)]


def test_ignores_folders_unsupported_and_missing(tmp_path):
    (tmp_path / "klasor").mkdir()
    exe = tmp_path / "kur.exe"
    exe.write_bytes(b"MZ")
    assert sc.decide_files(str(tmp_path / "klasor"), []) == []
    assert sc.decide_files(str(exe), []) == []
    assert sc.decide_files(str(tmp_path / "yok.png"), []) == []
    assert sc.decide_files(None, []) == []


def test_unsupported_files_dropped_from_multi_selection(tmp_path):
    a, b, x = tmp_path / "a.png", tmp_path / "b.pdf", tmp_path / "x.exe"
    for p in (a, b, x):
        p.write_bytes(b"x")
    assert sc.decide_files(str(a), [str(a), str(b), str(x)]) == [str(a), str(b)]


def test_drag_tolerance():
    assert not sc.moved_too_far((100, 100), (104, 97))
    assert sc.moved_too_far((100, 100), (120, 100))


def test_settings_roundtrip(tmp_path, monkeypatch):
    f = tmp_path / "settings.json"
    f.write_text(json.dumps({"retention_days": 7}), encoding="utf-8")
    monkeypatch.setattr(sc, "SETTINGS_FILE", f)
    assert sc.enabled() is True, "default: on"
    sc.write_setting("shift_click", False)
    assert sc.enabled() is False
    assert json.loads(f.read_text(encoding="utf-8"))["retention_days"] == 7, "other settings must be kept"


def test_cached_flag_ttl(monkeypatch):
    calls = []
    flag = sc._CachedFlag(lambda: calls.append(1) or len(calls) % 2 == 1, ttl=100)
    assert flag() is True and flag() is True
    assert len(calls) == 1, "TTL dolmadan tekrar okunmaz"


@pytest.mark.skipif(sc.IS_WIN, reason="non-Windows behaviour")
def test_non_windows_main():
    assert sc.main([]) == 1
    assert sc.is_running() is False and sc.start_background() is False


class FakeBridge:
    def __init__(self, focused, selected):
        self._f, self._s, self.restored = focused, selected, None

    def view_for(self, root, cls, title):
        return object()

    def focused(self, doc):
        return self._f

    def selected(self, doc):
        return self._s

    def select_only(self, doc, files):
        self.restored = files


def run_click(monkeypatch, focused, after, before):
    import threading
    from app import shell
    opened = []
    monkeypatch.setattr(shell, "show_panel", lambda files, pt: opened.append((files, pt)))
    monkeypatch.setattr(sc.time, "sleep", lambda s: None)
    lis = sc.Listener()
    lis.snapshots[42] = (sc.time.time(), before)
    br = FakeBridge(focused, after)
    lis.handle_click(br, (500, 300), 42, "CabinetWClass", "İndirilenler")
    for t in threading.enumerate():
        if t is not threading.current_thread() and t.daemon:
            t.join(timeout=1)
    return opened, br, lis


def test_listener_opens_panel_for_clicked_file(monkeypatch, tmp_path):
    a, c = tmp_path / "a.png", tmp_path / "c.mp4"
    for p in (a, c):
        p.write_bytes(b"x")
    opened, br, _ = run_click(monkeypatch, str(c), [str(a), str(c)], [str(a)])
    assert opened == [([str(c)], (500, 300))]
    assert br.restored == [str(c)], "Explorer's range selection must be undone"


def test_listener_ignores_empty_area_and_debounces(monkeypatch, tmp_path):
    a = tmp_path / "a.png"
    a.write_bytes(b"x")
    opened, _, _ = run_click(monkeypatch, str(a), [], [])
    assert opened == [], "no panel when nothing is selected (clicked on empty space)"
    opened, br, lis = run_click(monkeypatch, str(a), [str(a)], [])
    assert len(opened) == 1
    lis.handle_click(br, (1, 1), 42, "CabinetWClass", "")
    assert len(opened) == 1, "a second open right after is blocked"
