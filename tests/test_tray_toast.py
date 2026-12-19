"""A click on a tray toast does what a left click on the icon does (plan/024, plan/025)."""

import subprocess
import sys
import threading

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


# -- WinRT toasts (plan/025): the toast thread, with WinRT replaced -------------------------
def _toaster(monkeypatch, setup_error=None, listen_error=None, show_error=None, can_show=True):
    from accessible_line.gui import toast

    shown, fallen, done = [], [], threading.Event()
    clicks = []

    def make_notifier(app_id):
        if setup_error:
            raise setup_error
        return f"notifier:{app_id}"

    def listen(notifier, on_click):
        if listen_error:
            raise listen_error
        on_click()  # stands in for a click delivered by the activator

    def show_on(notifier, title, text, tag, on_click):
        if show_error:
            raise show_error
        shown.append((notifier, title, text, tag))
        done.set()

    def fallback(title, text):
        fallen.append((title, text))
        done.set()

    monkeypatch.setattr(toast, "make_notifier", make_notifier)
    monkeypatch.setattr(toast, "listen", listen)
    monkeypatch.setattr(toast, "show_on", show_on)
    toaster = toast.Toaster("Test.App", lambda: clicks.append("click"), fallback, lambda: can_show)
    toaster.show("Title", "Body", "scheduled")
    assert done.wait(5)
    return shown, fallen, clicks


def test_toast_goes_to_winrt_with_its_tag(monkeypatch):
    shown, fallen, clicks = _toaster(monkeypatch)
    assert shown == [("notifier:Test.App", "Title", "Body", "scheduled")]
    assert fallen == [] and clicks == ["click"]


def test_no_winrt_falls_back_to_the_balloon(monkeypatch):
    shown, fallen, _ = _toaster(monkeypatch, setup_error=ImportError("no winrt"))
    assert shown == [] and fallen == [("Title", "Body")]


def test_no_start_menu_link_falls_back_to_the_balloon(monkeypatch):
    """Windows stores, but never shows, toasts of an ID no Start menu link carries."""
    shown, fallen, clicks = _toaster(monkeypatch, can_show=False)
    assert shown == [] and fallen == [("Title", "Body")] and clicks == []


def test_activator_failure_keeps_winrt_toasts(monkeypatch):
    shown, fallen, clicks = _toaster(monkeypatch, listen_error=OSError("COM refused"))
    assert len(shown) == 1 and fallen == [] and clicks == []


def test_a_failed_toast_goes_to_the_balloon(monkeypatch):
    shown, fallen, _ = _toaster(monkeypatch, show_error=RuntimeError("boom"))
    assert shown == [] and fallen == [("Title", "Body")]


def test_test_trays_use_their_own_aumid(monkeypatch):
    from accessible_line.config import ENV_CONFIG
    from accessible_line.gui import toast

    monkeypatch.delenv(ENV_CONFIG, raising=False)
    assert (toast.aumid(), toast.link_name()) == (toast.AUMID, "accessible-LINE.lnk")
    monkeypatch.setenv(ENV_CONFIG, "x.json")
    assert (toast.aumid(), toast.link_name()) == (toast.TEST_AUMID, toast.TEST_LINK_NAME)


def test_importing_the_tray_loads_no_winrt():
    """pytest and CI never register an AUMID: WinRT loads only on a tray's toast thread."""
    code = "import sys, accessible_line.gui.tray; print('windows_toasts' in sys.modules)"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "False"
