"""`accessible-line-settings`: tray icon + settings window (plan/006).

Threading: Tk owns the main thread; pystray runs detached on its own thread. pystray
callbacks only put commands on a queue that Tk drains with `after`, so Tk is never touched
from another thread. Under pythonw there is no stderr: errors go to tray.log (exception type
and stack only, never messages, which could hold UI or config text).
"""

from __future__ import annotations

import ctypes
import logging
import os
import queue
import sys
import threading
import tkinter as tk
import traceback
from logging.handlers import RotatingFileHandler
from pathlib import Path
from tkinter import messagebox

import pystray

from .. import __version__, schedule
from ..audit import AuditLog
from ..config import ENV_CONFIG, ConfigStore, default_config_path
from . import icon, model, shortcut, single_instance, theme
from .scheduled_window import ScheduledWindow
from .scheduler import Scheduler
from .strings import t
from .window import SettingsWindow

POLL_MS = 2000
COINIT_APARTMENTTHREADED = 0x2
LSFW_LOCK, LSFW_UNLOCK = 1, 2
log = logging.getLogger("accessible_line.tray")


def log_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local")
    return Path(base) / "accessible-line"


def _setup_logging() -> None:
    path = log_dir()
    path.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(path / "tray.log", maxBytes=200_000, backupCount=1,
                                  encoding="utf-8")  # fmt: skip
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)


def log_exception(exc_type: type[BaseException], tb: object) -> None:
    """Type and stack frames only: an exception message may quote config or UI text."""
    frames = "".join(traceback.format_tb(tb))  # type: ignore[arg-type]
    log.error("%s\n%s", exc_type.__name__, frames)


class TrayApp:
    def __init__(self, root: tk.Tk, store: ConfigStore) -> None:
        self.root = root
        self.store = store
        self.commands: queue.Queue[str] = queue.Queue()
        self.window: SettingsWindow | None = None
        self.count = 0
        self.digest: str | None = None
        self.audit = AuditLog()
        self.schedule = schedule.ScheduleStore()
        self.scheduler = Scheduler(store, self.schedule, self.audit)
        self.sched_window: ScheduledWindow | None = None
        self.sched_digest: str | None = "unset"
        self.pending = 0
        self.badge = 0
        self.welcome = False  # first-run toast, sent once the icon is visible
        self.icon = pystray.Icon(
            "accessible-line",
            icon.image(64),
            t("app_title"),
            menu=pystray.Menu(
                # The default item is what a left click on the icon does: Scheduled
                # messages while some wait for approval, else the settings (plan/011).
                pystray.MenuItem(
                    t("menu_open"),
                    lambda: self.commands.put("open"),
                    default=lambda _item: not opens_scheduled(self.pending),
                ),
                pystray.MenuItem(
                    lambda _item: t("menu_review", n=self.count),
                    lambda: self.commands.put("open"),
                    enabled=lambda _item: self.count > 0,
                ),
                pystray.MenuItem(
                    lambda _item: (
                        t("menu_scheduled_pending", n=self.pending)
                        if self.pending
                        else t("menu_scheduled")
                    ),
                    lambda: self.commands.put("scheduled"),
                    default=lambda _item: opens_scheduled(self.pending),
                ),
                pystray.Menu.SEPARATOR,
                # About: this tray's own version (two versions can run side by side).
                pystray.MenuItem(t("menu_version", v=__version__), None, enabled=False),
                pystray.MenuItem(t("menu_quit"), lambda: self.commands.put("quit")),
            ),
        )

    def run(self, open_window: bool, welcome: bool = False) -> None:
        self.root.report_callback_exception = self._tk_error  # type: ignore[assignment]
        self.icon.run_detached()
        event = single_instance.open_event(self.store.path)
        threading.Thread(target=self._wait_open, args=(event,), daemon=True).start()
        self.root.after(100, self._drain)
        self.root.after(0, self._poll)
        if open_window:
            self.commands.put("open")
        elif welcome:
            # A new user (plan/012): show the settings without raising or focusing it, at a
            # moment the user did not choose; the toast follows once the icon is visible.
            self.welcome = True
            self.commands.put("welcome")
        self.root.mainloop()
        self.icon.stop()
        self.scheduler.stop()  # let a running scheduled send finish

    def _wait_open(self, event: int) -> None:
        while single_instance.wait(event):
            self.commands.put("open")

    def _drain(self) -> None:
        while True:
            try:
                cmd = self.commands.get_nowait()
            except queue.Empty:
                break
            if cmd == "open":
                self.open_window()
            elif cmd == "welcome":
                self.open_window(focus=False)
            elif cmd == "scheduled":
                self.open_scheduled()
            elif cmd == "quit":
                self.root.quit()
                return
        self.root.after(100, self._drain)

    def _poll(self) -> None:
        self.root.after(POLL_MS, self._poll)  # first: one error must not stop polling
        self.scheduler.tick()  # time-based: every poll, also before the icon shows
        if not self.icon.visible:
            return  # a notification before the icon exists is lost: wait for it
        if self.welcome:
            self.welcome = False
            self.icon.notify(t("toast_welcome"), t("toast_title"))
        self._poll_schedule()
        digest = model.file_digest(self.store.path)
        if digest != self.digest:
            self.digest = digest
            count = model.review_count(self.store) or 0
            if count and not self.count:
                # Only a count: review entries hold chat names, and toasts persist in the
                # Action Center and may show on the lock screen.
                self.icon.notify(t("toast_body", n=count), t("toast_title"))
            self.count = count
            self.icon.update_menu()
            if self.window is not None and self.window.alive():
                self.window.file_changed(digest)
        self._update_badge()

    def _update_badge(self) -> None:
        """Tk thread, only once the icon is visible, only on change (pystray's setters call
        Shell_NotifyIcon on the caller's thread, like `notify`). Counts only."""
        total = self.pending + self.count
        if total == self.badge:
            return
        self.badge = total
        self.icon.icon = icon.image(64, total)
        self.icon.title = tooltip(total)

    def _poll_schedule(self) -> None:
        digest = model.file_digest(self.schedule.path)
        if digest == self.sched_digest:
            return
        self.sched_digest = digest
        try:
            entries = self.schedule.load().entries
        except Exception:  # noqa: BLE001 - schedule_invalid / unreadable: show no count
            entries = ()
        pending = sum(e.state == "pending_approval" for e in entries)
        if pending > self.pending:
            # A count only: never a chat name or message text in a toast.
            self.icon.notify(t("toast_scheduled", n=pending), t("toast_title"))
        self.pending = pending
        self.icon.update_menu()
        if self.window is not None and self.window.alive():
            self.window.set_pending(pending)
        if self.sched_window is not None and self.sched_window.alive():
            self.sched_window.refresh()

    def open_window(self, focus: bool = True) -> None:
        if self.window is None or not self.window.alive():
            self.window = SettingsWindow(self.root, self.store, on_saved=self._after_save,
                                         on_scheduled=self.open_scheduled)  # fmt: skip
            self.window.set_pending(self.pending)
        self.window.show(focus)

    def open_scheduled(self) -> None:
        if self.sched_window is None or not self.sched_window.alive():
            self.sched_window = ScheduledWindow(
                self.root, self.schedule, self.store, self.audit, self.scheduler.active,
                on_change=self._after_schedule_change,
            )  # fmt: skip
        self.sched_window.show()

    def _after_schedule_change(self) -> None:
        self.sched_digest = "unset"  # re-read on the next poll (count, menu)

    def _after_save(self) -> None:
        self.digest = None  # re-read on the next poll (count, menu)

    def _tk_error(self, exc_type, _exc, tb) -> None:
        log_exception(exc_type, tb)
        messagebox.showerror(t("app_title"), t("error"))


def opens_scheduled(pending: int) -> bool:
    """A left click on the icon opens Scheduled messages while some wait for approval."""
    return pending > 0


def tooltip(total: int) -> str:
    """The tray tooltip: the app title, plus how many things wait for the user."""
    return f"{t('app_title')} - {t('tooltip_waiting', n=total)}" if total else t("app_title")


def _hidden_root(keep_foreground: bool) -> tk.Tk:
    """The withdrawn Tk root. A process started by the foreground app may take the
    foreground, and Tk's first update makes its invisible root the foreground window. For a
    tray the MCP server started (`keep_foreground`) that would send the user's typing
    nowhere whenever an agent session starts, so LockSetForegroundWindow blocks it while
    the root is set up (it fails harmlessly without a foreground right; while held it is
    system-wide, see research/foreground.md). Probes showed it also leaves a user-started
    tray's window behind, so a tray the user started (Start menu) skips it."""
    user32 = ctypes.windll.user32
    locked = keep_foreground and user32.LockSetForegroundWindow(LSFW_LOCK)
    try:
        root = tk.Tk()
        root.withdraw()
        root.update()
    finally:
        if locked:
            user32.LockSetForegroundWindow(LSFW_UNLOCK)
    return root


def _dpi_aware() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # per-monitor
    except (AttributeError, OSError):
        log.info("DPI awareness not set")


def main() -> None:
    _setup_logging()
    sys.excepthook = lambda et, _e, tb: log_exception(et, tb)
    threading.excepthook = lambda a: log_exception(a.exc_type, a.exc_traceback)
    store = ConfigStore()
    # Started by the MCP server: stay in the tray. Started by the user: show the window.
    background = "--background" in sys.argv
    mutex = single_instance.acquire(store.path)
    if mutex is None:  # a tray for this config file already runs
        if not background:
            single_instance.signal_open(store.path)
        return
    # Only a tray the MCP server started writes shortcuts (its environment is the one in
    # use); one started from a shortcut never retargets them (plan/012).
    welcome = background and _sync_shortcuts() and _allowlist_empty(store)
    _dpi_aware()
    root = _hidden_root(keep_foreground=background)
    theme.apply(root)
    TrayApp(root, store).run(open_window=not background, welcome=welcome)


def _sync_shortcuts() -> bool:
    """Start the Start menu + Desktop shortcut sync; True on the first run (no marker yet),
    decided before the sync so a slow or failing shortcut never loses the welcome. Never for
    an overridden config (a .lnk cannot carry the env, and test trays must not touch the
    real Start menu). On its own thread with its own COM apartment: a hang or failure never
    stops the tray, and nothing COM runs on the Tk thread."""
    if os.environ.get(ENV_CONFIG):
        return False
    first_run = not (log_dir() / shortcut.MARKER).exists()

    def work() -> None:
        ole32 = ctypes.windll.ole32
        ole32.CoInitializeEx(None, COINIT_APARTMENTTHREADED)
        try:
            shortcut.sync_default(default_config_path().parent, log_dir(), __version__)
        except Exception as exc:  # noqa: BLE001 - shortcuts are a convenience
            log_exception(type(exc), exc.__traceback__)
        finally:
            ole32.CoUninitialize()

    threading.Thread(target=work, daemon=True).start()
    return first_run


def _allowlist_empty(store: ConfigStore) -> bool:
    try:
        return not store.load()[0].chats
    except Exception:  # noqa: BLE001 - an invalid config: the settings window says so
        return False


if __name__ == "__main__":
    main()
