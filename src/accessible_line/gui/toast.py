"""Windows toasts whose clicks reach the tray, also from the notification center (plan/025,
research/winrt-toast.md).

The only module that imports `windows_toasts`, and only on its own daemon thread: creating the
notifier makes that thread's COM apartment MTA, and registering may block, so the Tk thread
never touches it. Windows shows the toasts only while a Start menu shortcut carries our
AppUserModelID and activator CLSID (`shortcut.write_link`); the HKCU key tells the library the
activator, with no `LocalServer32` command: while the tray runs, a click on a toast (on screen or
in the notification center) calls `on_click`; with no tray running, a click does nothing.
Without the shortcut, or whatever fails, toasts fall back to the tray balloon: none is lost.
"""

from __future__ import annotations

import logging
import os
import queue
import threading
from collections.abc import Callable

from ..config import ENV_CONFIG
from .shortcut import AUMID, ICON_PATH, LINK_NAME

log = logging.getLogger("accessible_line.tray")

# A test tray (overridden config) must not take the real tray's clicks or rewrite its icon;
# its Start menu link is made by hand for a live test only.
TEST_AUMID = "AccessibleLine.Tray.Test"
TEST_LINK_NAME = "accessible-LINE Test.lnk"
APP_NAME = "accessible-LINE"

Fallback = Callable[[str, str], None]


def aumid() -> str:
    return TEST_AUMID if os.environ.get(ENV_CONFIG) else AUMID


def link_name() -> str:
    """The Start menu link that must carry `aumid()` for Windows to show its toasts."""
    return TEST_LINK_NAME if os.environ.get(ENV_CONFIG) else LINK_NAME


# -- WinRT (on the toast thread only; replaced in tests) ---------------------------------
def make_notifier(app_id: str) -> object:
    from windows_toasts import InteractableWindowsToaster
    from windows_toasts.register_hkey_aumid import register_hkey

    register_hkey(app_id, APP_NAME, ICON_PATH, activator=True)
    return InteractableWindowsToaster(APP_NAME, app_id)


def listen(notifier: object, on_click: Callable[[], None]) -> None:
    """Start the activator: clicks from the notification center, and from earlier toasts."""
    notifier.on_activated = lambda _args: on_click()  # type: ignore[attr-defined]


def show_on(
    notifier: object, title: str, text: str, tag: str | None, on_click: Callable[[], None]
) -> None:
    """The toast's own callback subscribes its Activated event, so a click on it still arrives
    if the activator could not start (the library dedups a click that arrives both ways)."""
    from windows_toasts import Toast

    toast = Toast([title, text], tag=tag, on_activated=lambda _args: on_click())
    notifier.show_toast(toast)  # type: ignore[attr-defined]


# ------------------------------------------------------------------------------------------
class Toaster:
    """`show` only queues; the toast thread sets WinRT up once, then shows each toast. A tag
    makes a new toast replace the older one with the same tag in the notification center."""

    def __init__(
        self,
        app_id: str,
        on_click: Callable[[], None],
        fallback: Fallback,
        can_show: Callable[[], bool],
    ) -> None:
        """`can_show` (on the toast thread, may wait): whether the Start menu link carries
        our AppUserModelID and activator."""
        self._queue: queue.Queue[tuple[str, str, str | None]] = queue.Queue()
        self._on_click = on_click
        self._fallback = fallback
        self._can_show = can_show
        threading.Thread(target=self._run, args=(app_id,), name="toast", daemon=True).start()

    def show(self, title: str, text: str, tag: str | None = None) -> None:
        self._queue.put((title, text, tag))

    def _run(self, app_id: str) -> None:
        notifier = self._setup(app_id)
        while True:
            title, text, tag = self._queue.get()
            if notifier is not None:
                try:
                    show_on(notifier, title, text, tag, self._on_click)
                    continue
                except Exception as exc:  # noqa: BLE001 - this one goes to the balloon
                    log.error("toast failed: %s", type(exc).__name__)
            self._fallback(title, text)

    def _setup(self, app_id: str) -> object | None:
        try:
            if not self._can_show():
                log.info("no Start menu shortcut with our ID: toasts use the balloon")
                return None
            notifier = make_notifier(app_id)
        except Exception as exc:  # noqa: BLE001 - e.g. no WinRT: the balloon instead
            log.error("toasts unavailable, using the balloon: %s", type(exc).__name__)
            return None
        try:
            listen(notifier, self._on_click)
        except Exception as exc:  # noqa: BLE001 - on-screen clicks still arrive
            log.error("toast activator unavailable: %s", type(exc).__name__)
        return notifier
