from types import SimpleNamespace

import pytest

from accessible_line.gui import tray


class FakeRoot:
    def __init__(self, calls: list[str]) -> None:
        self.calls = calls
        calls.append("Tk")

    def withdraw(self) -> None:
        self.calls.append("withdraw")

    def update(self) -> None:
        self.calls.append("update")


@pytest.fixture
def calls(monkeypatch):
    calls: list[str] = []
    user32 = SimpleNamespace(LockSetForegroundWindow=lambda code: calls.append(f"lock{code}") or 1)
    monkeypatch.setattr(tray.ctypes, "windll", SimpleNamespace(user32=user32), raising=False)
    monkeypatch.setattr(tray.tk, "Tk", lambda: FakeRoot(calls))
    return calls


def test_background_tray_sets_up_the_root_under_a_foreground_lock(calls):
    tray._hidden_root(keep_foreground=True)
    assert calls == ["lock1", "Tk", "withdraw", "update", "lock2"]


def test_user_started_tray_keeps_its_foreground_right(calls):
    tray._hidden_root(keep_foreground=False)
    assert calls == ["Tk", "withdraw", "update"]


def test_unlocks_when_tk_fails(calls, monkeypatch):
    def boom():
        calls.append("Tk")
        raise RuntimeError("no display")

    monkeypatch.setattr(tray.tk, "Tk", boom)
    with pytest.raises(RuntimeError):
        tray._hidden_root(keep_foreground=True)
    assert calls == ["lock1", "Tk", "lock2"]


def test_no_unlock_when_the_lock_failed(calls, monkeypatch):
    user32 = SimpleNamespace(LockSetForegroundWindow=lambda code: calls.append(f"lock{code}") and 0)
    monkeypatch.setattr(tray.ctypes, "windll", SimpleNamespace(user32=user32), raising=False)
    tray._hidden_root(keep_foreground=True)
    assert calls == ["lock1", "Tk", "withdraw", "update"]
