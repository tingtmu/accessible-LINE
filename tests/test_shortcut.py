import json
import subprocess
import sys
from pathlib import Path

import pytest

from accessible_line.gui import shortcut
from accessible_line.gui.shortcut import LINK_NAME, MARKER, Target


def _target(path: str = r"C:\env\Scripts\pythonw.exe") -> Target:
    return Target(path, "-I -m accessible_line.gui.tray", r"C:\cfg", r"C:\data\app.ico")


class Recorder:
    def __init__(self) -> None:
        self.calls: list[Path] = []

    def __call__(self, path: Path, target: Target) -> None:
        self.calls.append(path)
        path.write_text(target.path, encoding="utf-8")


@pytest.fixture
def dirs(tmp_path: Path) -> tuple[list[Path], Path]:
    return [tmp_path / "programs", tmp_path / "desktop"], tmp_path / "data"


def test_first_run_creates_both_and_marker(dirs):
    links, data = dirs
    write = Recorder()
    assert shortcut.sync(links, data, "2.2.0", _target(), write) is True
    assert write.calls == [d / LINK_NAME for d in links]
    marker = json.loads((data / MARKER).read_text(encoding="utf-8"))
    assert marker == {"version": "2.2.0", "target": _target().path, "icon": _target().icon,
                      "toast": ""}  # fmt: skip


def test_unchanged_does_nothing(dirs):
    links, data = dirs
    shortcut.sync(links, data, "2.2.0", _target(), Recorder())
    write = Recorder()
    assert shortcut.sync(links, data, "2.2.0", _target(), write) is False
    assert write.calls == []


def test_links_from_before_the_toast_identity_are_rewritten_once(dirs):
    """plan/025: an older marker has no toast identity, so the links get it once."""
    links, data = dirs
    shortcut.sync(links, data, "2.2.0", _target(), Recorder())  # as before plan/025
    write = Recorder()
    assert shortcut.sync(links, data, "2.2.0", _target(), write, "App.Id {clsid}") is False
    assert write.calls == [d / LINK_NAME for d in links]
    write = Recorder()
    shortcut.sync(links, data, "2.2.0", _target(), write, "App.Id {clsid}")
    assert write.calls == []


def test_a_failed_write_leaves_the_toast_identity_to_retry(dirs):
    links, data = dirs

    def flaky(path: Path, target: Target) -> None:
        if path.parent == links[0]:
            raise OSError("locked")
        Recorder()(path, target)

    shortcut.sync(links, data, "2.2.0", _target(), flaky, "App.Id {clsid}")
    marker = json.loads((data / MARKER).read_text(encoding="utf-8"))
    assert marker["toast"] == ""


def test_a_moved_icon_retargets_the_existing_links(dirs):
    links, data = dirs
    shortcut.sync(links, data, "2.2.0", _target(), Recorder())
    moved = Target(_target().path, _target().args, _target().workdir, r"C:\pkg\app.ico")
    write = Recorder()
    assert shortcut.sync(links, data, "2.2.0", moved, write) is False
    assert write.calls == [d / LINK_NAME for d in links]


def test_deleted_shortcut_stays_deleted_and_new_target_updates_the_rest(dirs):
    links, data = dirs
    shortcut.sync(links, data, "2.2.0", _target(), Recorder())
    (links[1] / LINK_NAME).unlink()
    write = Recorder()
    assert shortcut.sync(links, data, "2.2.0", _target(r"C:\new\pythonw.exe"), write) is False
    assert write.calls == [links[0] / LINK_NAME]
    assert not (links[1] / LINK_NAME).exists()


def test_older_version_never_retargets_a_live_newer_one(dirs, tmp_path):
    links, data = dirs
    newer = tmp_path / "newer" / "pythonw.exe"
    newer.parent.mkdir()
    newer.write_text("", encoding="utf-8")
    shortcut.sync(links, data, "2.10.0", _target(str(newer)), Recorder())
    write = Recorder()
    assert shortcut.sync(links, data, "2.9.1", _target(r"C:\old\pythonw.exe"), write) is False
    assert write.calls == []
    assert json.loads((data / MARKER).read_text(encoding="utf-8"))["version"] == "2.10.0"


def test_older_version_repairs_when_the_newer_env_is_gone(dirs):
    links, data = dirs
    shortcut.sync(links, data, "2.10.0", _target(r"C:\gone\pythonw.exe"), Recorder())
    write = Recorder()
    shortcut.sync(links, data, "2.9.1", _target(r"C:\old\pythonw.exe"), write)
    assert write.calls == [d / LINK_NAME for d in links]


def test_corrupt_marker_counts_as_first_run(dirs):
    links, data = dirs
    data.mkdir()
    (data / MARKER).write_text("{not json", encoding="utf-8")
    assert shortcut.sync(links, data, "2.2.0", _target(), Recorder()) is True


def test_one_failing_folder_still_writes_the_other_and_the_marker(dirs):
    links, data = dirs
    ok = Recorder()

    def flaky(path: Path, target: Target) -> None:
        if path.parent == links[1]:
            raise OSError("blocked")
        ok(path, target)

    assert shortcut.sync(links, data, "2.2.0", _target(), flaky) is True
    assert ok.calls == [links[0] / LINK_NAME]
    assert (data / MARKER).exists()  # the next start is not a first run again


def test_target_is_isolated_pythonw_without_background(tmp_path):
    t = shortcut.make_target(tmp_path / "cfg", tmp_path / "app.ico")
    assert Path(t.path) == Path(sys.executable).with_name("pythonw.exe")
    assert t.args == subprocess.list2cmdline(["-I", "-m", "accessible_line.gui.tray"])
    assert t.workdir == str(tmp_path / "cfg")


def test_version_key():
    assert shortcut.version_key("2.10.0") > shortcut.version_key("2.9.1")
    assert shortcut.version_key("dev") == ()


def test_packaged_icon_has_all_sizes_and_matches_the_drawing(tmp_path):
    from PIL import Image, ImageChops

    fresh = tmp_path / "fresh.ico"
    shortcut.write_ico(fresh)
    with Image.open(shortcut.ICON_PATH) as packaged, Image.open(fresh) as drawn:
        assert {s[0] for s in packaged.info["sizes"]} == set(shortcut.ICON_SIZES)
        # stale if gui/icon.py changed: run scripts/make_icon.py
        diff = ImageChops.difference(packaged.convert("RGBA"), drawn.convert("RGBA"))
        assert max(hi for _lo, hi in diff.getextrema()) <= 2  # tolerant of a Pillow bump


def test_tray_never_syncs_for_an_overridden_config(monkeypatch, tmp_path):
    from accessible_line.gui import toast, tray

    synced = []
    monkeypatch.setenv("ACCESSIBLE_LINE_CONFIG", "x.json")
    monkeypatch.setattr(shortcut, "sync_default", lambda *a: synced.append(a))
    monkeypatch.setattr(shortcut, "start_menu_link", lambda name: tmp_path / name)
    monkeypatch.setattr(shortcut, "read_toast_identity", lambda _p: "Test.Id {x}")
    monkeypatch.setattr(shortcut, "toast_identity", lambda aumid: "Test.Id {x}")
    (tmp_path / toast.TEST_LINK_NAME).write_text("", encoding="utf-8")
    first_run, link_ready = tray._start_shortcuts(sync=True)
    assert first_run is False
    assert link_ready.result(timeout=10) is True  # the test link carries the test ID
    assert synced == []
