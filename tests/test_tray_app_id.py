"""The tray process carries the shortcuts' AppUserModelID (plan/036)."""

import ctypes
from types import SimpleNamespace

import pytest

from accessible_line.config import ENV_CONFIG
from accessible_line.gui import toast, tray


class Stop(Exception):
    pass


def _shell32(monkeypatch, func) -> None:
    lib = SimpleNamespace()
    if func is not None:
        lib.SetCurrentProcessExplicitAppUserModelID = func
    monkeypatch.setattr(tray.ctypes, "WinDLL", lambda name: lib, raising=False)


def test_uses_the_shortcuts_id_and_test_trays_their_own(monkeypatch):
    ids: list[str] = []

    def set_id(app_id):
        ids.append(app_id)

    _shell32(monkeypatch, set_id)
    monkeypatch.delenv(ENV_CONFIG, raising=False)
    tray._set_app_id()
    monkeypatch.setenv(ENV_CONFIG, "x.json")
    tray._set_app_id()
    assert ids == [toast.AUMID, toast.TEST_AUMID]
    assert set_id.argtypes == [ctypes.c_wchar_p]
    assert set_id.restype is ctypes.HRESULT  # a failing call raises OSError


def test_a_failure_never_stops_the_tray(monkeypatch):
    def fail(_app_id):
        raise OSError("boom")

    _shell32(monkeypatch, fail)
    tray._set_app_id()
    _shell32(monkeypatch, None)  # the function is missing
    tray._set_app_id()


@pytest.fixture
def started(monkeypatch, tmp_path):
    """`main()` up to its Tk root, with every step before it recorded or stubbed."""
    calls: list[str] = []

    def root(keep_foreground):
        calls.append("root")
        raise Stop

    monkeypatch.setenv(ENV_CONFIG, str(tmp_path / "config.json"))
    monkeypatch.setattr(tray.sys, "argv", ["tray", "--background"])
    monkeypatch.setattr(tray.sys, "excepthook", tray.sys.excepthook)  # main() replaces both
    monkeypatch.setattr(tray.threading, "excepthook", tray.threading.excepthook)
    monkeypatch.setattr(tray.migrate, "run", lambda: None)
    monkeypatch.setattr(tray, "_setup_logging", lambda: None)
    monkeypatch.setattr(tray, "_dpi_aware", lambda: None)
    monkeypatch.setattr(tray, "_set_app_id", lambda: calls.append("id"))
    monkeypatch.setattr(
        tray, "_start_shortcuts", lambda sync: calls.append("shortcuts") or (False, None)
    )
    monkeypatch.setattr(tray, "_hidden_root", root)
    return calls


def test_the_id_is_set_before_any_ui(started, monkeypatch):
    monkeypatch.setattr(tray.single_instance, "acquire", lambda path: object())
    with pytest.raises(Stop):
        tray.main()
    assert started == ["id", "shortcuts", "root"]


def test_a_second_tray_sets_no_id(started, monkeypatch):
    monkeypatch.setattr(tray.single_instance, "acquire", lambda path: None)
    tray.main()
    assert started == []
