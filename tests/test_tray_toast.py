"""A click on a tray toast does what a left click on the icon does (plan/024)."""

import pystray
import pytest

from accessible_line.gui import tray

WM_LBUTTONUP = 0x0202
NIN_BALLOONTIMEOUT = 0x404


class StubIcon(tray.TrayIcon):
    """Built without __init__: no window class, no Shell icon."""

    calls: list[str]

    def __call__(self) -> None:
        self.calls.append("activate")

    def __del__(self) -> None:
        pass


@pytest.fixture
def icon(monkeypatch):
    stub = StubIcon.__new__(StubIcon)
    stub.calls = []
    monkeypatch.setattr(
        pystray.Icon, "_on_notify", lambda self, _w, lparam: self.calls.append(f"base{lparam:#x}")
    )
    return stub


def test_balloon_click_activates_the_icon(icon):
    assert icon._on_notify(0, tray.NIN_BALLOONUSERCLICK) == 0
    assert icon.calls == ["activate"]


@pytest.mark.parametrize("lparam", [WM_LBUTTONUP, NIN_BALLOONTIMEOUT])
def test_other_messages_go_to_pystray(icon, lparam):
    icon._on_notify(0, lparam)
    assert icon.calls == [f"base{lparam:#x}"]
