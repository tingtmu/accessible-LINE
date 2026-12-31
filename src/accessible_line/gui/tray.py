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
import time
import tkinter as tk
import traceback
from concurrent.futures import Future
from logging.handlers import RotatingFileHandler
from pathlib import Path
from tkinter import messagebox

import pystray

from .. import __version__, migrate, paths, schedule, watch
from ..audit import AuditLog
from ..config import ENV_CONFIG, ConfigStore, default_config_path
from . import icon, launch, model, shortcut, single_instance, theme, toast, updater
from .dialogs import ask_choice, ask_yes_no
from .scheduled_window import ScheduledWindow
from .scheduler import Scheduler
from .strings import t
from .watcher import Watcher
from .window import SettingsWindow

POLL_MS = 2000
LINK_WAIT_S = 60  # for the Start menu link check, before the first toast (plan/025)
NEW_TRAY_WAIT_S = 120  # then a toast; the old tray still quits once the new one runs
COINIT_APARTMENTTHREADED = 0x2
LSFW_LOCK, LSFW_UNLOCK = 1, 2
NIN_BALLOONUSERCLICK = 0x405  # WM_USER + 5: legacy (pre-version-4) callback lParam
log = logging.getLogger("accessible_line.tray")


def log_dir() -> Path:
    """tray.log and the shortcut marker: the state folder, or next to an overridden config."""
    if os.environ.get(ENV_CONFIG):
        return default_config_path().parent
    return paths.state_dir()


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


class TrayIcon(pystray.Icon):
    """pystray's win32 icon, plus: a click on its toast does what a left click on the icon
    does (plan/024). pystray registers the icon without NOTIFYICON_VERSION_4, so the
    callback's lParam is the event, and its own handler drops NIN_BALLOONUSERCLICK. Runs on
    pystray's thread; the default menu item only queues a command for Tk."""

    def _on_notify(self, wparam: int, lparam: int) -> object:
        if lparam == NIN_BALLOONUSERCLICK:
            self()
            return 0
        return super()._on_notify(wparam, lparam)


class TrayApp:
    def __init__(
        self,
        root: tk.Tk,
        store: ConfigStore,
        updated: bool = False,
        link_ready: Future[bool] | None = None,
    ) -> None:
        self.root = root
        self.store = store
        # Update checks (plan/014): never for an overridden config (tests, smoke, CI).
        self.check_updates = not os.environ.get(ENV_CONFIG)
        self.config_dir = store.path.parent
        self.latest: str | None = None  # a newer version on PyPI (Tk thread only)
        self._found: str | None = None  # handed over by the check thread
        self.updating = False
        self._offering = False  # a dialog of offer_update is open
        self.updated = updated  # restarted by an update: one toast once the icon shows
        self.commands: queue.Queue[str] = queue.Queue()
        self.window: SettingsWindow | None = None
        self.count = 0
        self.digest: str | None = None
        self.audit = AuditLog()
        self.schedule = schedule.ScheduleStore()
        self.scheduler = Scheduler(store, self.schedule, self.audit)
        self.watcher = Watcher(
            store, watch.WatchStore(self.schedule.path.with_name("watches.json")), self.audit
        )
        self.sched_window: ScheduledWindow | None = None
        self.sched_digest: str | None = "unset"
        self.pending = 0
        self.badge = 0
        self.welcome = False  # first-run toast, sent once the icon is visible
        self.icon = TrayIcon(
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
                pystray.MenuItem(
                    lambda _item: t("menu_update", v=self.latest),
                    lambda: self.commands.put("update"),
                    visible=lambda _item: self.latest is not None and not self.updating,
                ),
                # About: this tray's own version (two versions can run side by side).
                pystray.MenuItem(t("menu_version", v=__version__), None, enabled=False),
                pystray.MenuItem(t("menu_quit"), lambda: self.commands.put("quit")),
            ),
        )
        self.link_ready = link_ready

    def run(self, open_window: bool, welcome: bool = False) -> None:
        self.root.report_callback_exception = self._tk_error  # type: ignore[assignment]
        self.icon.run_detached()
        # WinRT toasts: a click, also from the notification center, does what a left click
        # on the icon does (plan/025); the balloon without them. After the icon runs: a click
        # on an older toast may arrive as soon as the activator starts.
        link_ready = self.link_ready
        self.toaster = toast.Toaster(
            toast.aumid(),
            self._toast_clicked,
            self._balloon,
            lambda: link_ready is not None and link_ready.result(timeout=LINK_WAIT_S),
        )
        event = single_instance.open_event(self.store.path)
        threading.Thread(target=self._wait_open, args=(event,), daemon=True).start()
        self.root.after(100, self._drain)
        self.root.after(0, self._poll)
        if self.check_updates:
            threading.Thread(target=self._check_update, daemon=True).start()
        if open_window:
            self.commands.put("open")
        elif self.updated:
            self.commands.put("welcome")  # the window the update was started from, unfocused
        elif welcome:
            # A new user (plan/012): show the settings without raising or focusing it, at a
            # moment the user did not choose; the toast follows once the icon is visible.
            self.welcome = True
            self.commands.put("welcome")
        self.root.mainloop()
        self.icon.stop()
        self.scheduler.stop()  # let a running scheduled send finish
        self.watcher.stop()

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
            elif cmd == "update":
                self.offer_update()
            elif cmd == "update_known":
                if updater.load_state(self.config_dir).check:  # not unticked meanwhile
                    self.latest = self._found
                self._show_update()
            elif cmd == "update_stalled":
                self.notify(t("toast_update_stalled"))
            elif cmd == "update_failed":
                self.updating = False
                self._show_update()
                self.notify(t("toast_update_failed"))
            elif cmd == "quit":
                self.root.quit()
                return
        self.root.after(100, self._drain)

    def _poll(self) -> None:
        self.root.after(POLL_MS, self._poll)  # first: one error must not stop polling
        self.scheduler.tick()  # time-based: every poll, also before the icon shows
        self.watcher.tick()
        if self.window is not None and self.window.alive():
            self.window.set_watching(self.watcher.entries)  # cells set only where they changed
        if not self.icon.visible:
            return  # a notification before the icon exists is lost: wait for it
        if self.welcome:
            self.welcome = False
            self.notify(t("toast_welcome"))
        if self.updated:
            self.updated = False
            self.notify(t("toast_updated", v=__version__))
        replied = self.watcher.take_replied()
        if replied:  # one toast per poll; a chat name only (toasts can show when locked)
            self.notify(watch_toast(replied))
        self._poll_schedule()
        digest = model.file_digest(self.store.path)
        if digest != self.digest:
            self.digest = digest
            count = model.review_count(self.store) or 0
            if count > self.count:  # also while others wait: the agent may be waiting to read
                # Only a count: review entries hold chat names, and toasts persist in the
                # Action Center and may show on the lock screen.
                self.notify(t("toast_body", n=count), tag="review")
            self.count = count
            self.icon.update_menu()
            if self.window is not None and self.window.alive():
                self.window.file_changed(digest)
        self._update_badge()

    def notify(self, text: str, tag: str | None = None) -> None:
        """Queue a toast (never blocks). A tag replaces the older toast with the same tag in
        the notification center, e.g. a stale "N wait for approval"."""
        self.toaster.show(t("toast_title"), text, tag)

    def _toast_clicked(self) -> None:
        """Toast or activator thread: what a left click on the icon does, like a balloon click
        (`TrayIcon`); the default menu item only queues a command for Tk."""
        self.icon()

    def _balloon(self, title: str, text: str) -> None:
        balloon(self.icon, text, title)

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
            self.notify(t("toast_scheduled", n=pending), tag="scheduled")
        self.pending = pending
        self.icon.update_menu()
        if self.window is not None and self.window.alive():
            self.window.set_pending(pending)
        if self.sched_window is not None and self.sched_window.alive():
            self.sched_window.refresh()

    def open_window(self, focus: bool = True) -> None:
        if self.window is None or not self.window.alive():
            check = None
            if self.check_updates:
                check = (updater.load_state(self.config_dir).check, self._set_check)
            self.window = SettingsWindow(self.root, self.store, on_saved=self._after_save,
                                         on_scheduled=self.open_scheduled,
                                         on_update=lambda: self.commands.put("update"),
                                         update_check=check)  # fmt: skip
            self.window.set_pending(self.pending)
            self.window.set_update(self.latest, self.updating)
            self.window.set_watching(self.watcher.entries)
        self.window.show(focus)

    def open_scheduled(self) -> None:
        if self.sched_window is None or not self.sched_window.alive():
            self.sched_window = ScheduledWindow(
                self.root, self.schedule, self.store, self.audit, self.scheduler.active,
                on_change=self._after_schedule_change,
            )  # fmt: skip
        self.sched_window.show()

    # -- updates (plan/014) ---------------------------------------------------------------
    def _check_update(self) -> None:
        """Worker thread: at most one PyPI request a day (updater.check decides)."""
        found = updater.check(self.config_dir)
        if found is not None:
            self._found = found
            self.commands.put("update_known")

    def _show_update(self) -> None:
        self.icon.update_menu()
        if self.window is not None and self.window.alive():
            self.window.set_update(self.latest, self.updating)

    def _set_check(self, on: bool) -> None:
        state = updater.load_state(self.config_dir).model_copy(update={"check": on})
        try:
            updater.save_state(self.config_dir, state)
        except OSError as exc:
            log_exception(type(exc), exc.__traceback__)
        if not on:
            self.latest = None
            self._show_update()

    def offer_update(self) -> None:
        """Ask, then update in the background (uvx), or show the command to run."""
        latest = self.latest
        if latest is None or self.updating or self._offering:
            return
        self._offering = True  # the dialogs run a nested event loop: no second dialog
        try:
            self._offer(latest)
        finally:
            self._offering = False

    def _offer(self, latest: str) -> None:
        self.open_window()
        parent = self.window.top  # type: ignore[union-attr]
        mode = updater.install_mode()
        uv = updater.find_uv() if mode is updater.Mode.UVX else None
        cache = updater.cache_root()
        if uv is None or cache is None:
            cmd = updater.manual_command(mode, latest)
            text = (t("update_manual", v=latest, cmd=cmd) if cmd
                    else t("update_uvx_restart", v=latest))  # fmt: skip
            ask_choice(parent, t("update_title"), text, [], t("update_close"))
            return
        text = t("update_confirm", old=__version__, v=latest, uv=uv)
        if not ask_yes_no(parent, t("update_title"), text, t("update_yes"), t("update_no")):
            return
        self.updating = True
        self._show_update()
        threading.Thread(target=self._run_update, args=(uv, latest, cache), daemon=True).start()

    def _run_update(self, uv: Path, version: str, cache: Path) -> None:
        """Worker thread: build the new environment, start its tray, and quit once that tray
        runs. A failure before the new tray starts leaves this one running, unchanged."""
        built = updater.build_uvx_env(uv, version, self.config_dir, cache)
        if built is None or not launch.spawn_tray(self.config_dir, built.pythonw,
                                                  ("--updated",)):  # fmt: skip
            self.commands.put("update_failed")
            return
        started = time.monotonic()
        stalled = False
        while not single_instance.running(self.store.path, built.version):
            if not stalled and time.monotonic() - started > NEW_TRAY_WAIT_S:
                stalled = True  # keep waiting: a first start of a new env can be slow
                log.warning("update: the new tray has not started yet")
                self.commands.put("update_stalled")
            time.sleep(1)
        log.info("updated to %s", built.version)
        self.commands.put("quit")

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


def balloon(icon_: object, text: str, title: str | None = None) -> None:
    """The tray balloon, when WinRT toasts are unavailable (plan/025). A plain Shell_NotifyIcon
    call, safe on the toast thread. A failure (e.g. text over the 256-char limit) is logged by
    type only and never stops the caller."""
    try:
        icon_.notify(text, title or t("toast_title"))  # type: ignore[attr-defined]
    except Exception as exc:  # noqa: BLE001
        log.error("toast failed: %s", type(exc).__name__)


def watch_toast(chats: list[str]) -> str:
    """One toast for every Watch that fired in a poll: the chat name for one, a count for more."""
    if len(chats) == 1:
        return t("toast_watch_replied", chat=chats[0])
    return t("toast_watch_replied_many", n=len(chats))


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


def _set_app_id() -> None:
    """Give this process the shortcuts' AppUserModelID, before any UI: the taskbar then shows the
    settings window under a pinned shortcut, and pinning the window pins the app instead of a bare
    pythonw.exe (plan/036)."""
    try:
        set_id = ctypes.WinDLL("shell32").SetCurrentProcessExplicitAppUserModelID
        set_id.argtypes, set_id.restype = [ctypes.c_wchar_p], ctypes.HRESULT  # raises OSError
        set_id(toast.aumid())
    except (AttributeError, OSError) as exc:
        log.warning("app ID not set: %s %s", type(exc).__name__, getattr(exc, "winerror", None))


def _dpi_aware() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # per-monitor
    except (AttributeError, OSError):
        log.info("DPI awareness not set")


def main() -> None:
    migrated = migrate.run()  # before any store reads a file, tray.log included (plan/022)
    _setup_logging()
    if migrated is not None:
        log.info("migrated: moved %d, deleted %d, kept %d",
                 migrated.moved, migrated.deleted, migrated.kept)  # fmt: skip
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
    _set_app_id()
    # Only a tray the MCP server started writes shortcuts (its environment is the one in
    # use); one started from a shortcut never retargets them (plan/012).
    first_run, link_ready = _start_shortcuts(sync=background)
    welcome = first_run and _allowlist_empty(store)
    _dpi_aware()
    root = _hidden_root(keep_foreground=background)
    theme.apply(root)
    updated = "--updated" in sys.argv
    TrayApp(root, store, updated=updated, link_ready=link_ready).run(
        open_window=not background, welcome=welcome
    )


def _start_shortcuts(sync: bool) -> tuple[bool, Future[bool]]:
    """Sync the Start menu + Desktop shortcuts (when `sync`), then report whether the Start
    menu link carries our toast identity: Windows shows our toasts only through it, and an
    older link (a tray started from it never retargets it) would lose them (plan/025). True on the first
    run (no marker yet), decided before the sync so a slow or failing shortcut never loses the
    welcome. Never syncs for an overridden config (a .lnk cannot carry the env, and test trays
    must not touch the real Start menu). On its own thread with its own COM apartment: a hang
    or failure never stops the tray, and nothing COM runs on the Tk thread."""
    sync = sync and not os.environ.get(ENV_CONFIG)
    first_run = sync and not (log_dir() / shortcut.MARKER).exists()
    link_ready: Future[bool] = Future()

    def work() -> None:
        ole32 = ctypes.windll.ole32
        ole32.CoInitializeEx(None, COINIT_APARTMENTTHREADED)
        try:
            if sync:
                shortcut.sync_default(default_config_path().parent, log_dir(), __version__)
        except Exception as exc:  # noqa: BLE001 - shortcuts are a convenience
            log_exception(type(exc), exc.__traceback__)
        try:
            link = shortcut.start_menu_link(toast.link_name())
            carried = shortcut.read_toast_identity(link) if link.exists() else None
            link_ready.set_result(carried == shortcut.toast_identity(toast.aumid()))
        except Exception as exc:  # noqa: BLE001 - unreadable: the balloon
            log.error("start menu link not read: %s", type(exc).__name__)
            link_ready.set_result(False)
        finally:
            ole32.CoUninitialize()

    threading.Thread(target=work, daemon=True).start()
    return first_run, link_ready


def _allowlist_empty(store: ConfigStore) -> bool:
    try:
        return not store.load()[0].chats
    except Exception:  # noqa: BLE001 - an invalid config: the settings window says so
        return False


if __name__ == "__main__":
    main()
