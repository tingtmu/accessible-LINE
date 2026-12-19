"""The Watcher: fires Watches from the tray app (plan/019).

`tick` runs on the Tk thread every poll and only reads `watches.json`; the chat-list read runs
on a helper thread (one pass at a time) through `App.unread`, whose UI work happens on its own
UIA worker thread. `uiautomation` is never imported here. One tray per watch file, of any
version, holds the Watcher mutex (on the Tk main thread, for the process lifetime); a second
tray does nothing until the first quits. Toasts are shown by the tray on the Tk thread
(`take_replied`): a toast carries the chat name only, never text or sender.
"""

from __future__ import annotations

import logging
import queue
import threading
from collections.abc import Callable
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from .. import watch, winmutex
from ..audit import AuditLog
from ..config import ConfigStore
from ..errors import LineError

if TYPE_CHECKING:
    from ..sending import App

log = logging.getLogger("accessible_line.tray")
POLL_SECONDS = 20.0
STOP_WAIT = 30.0


def _default_app(config: ConfigStore, store: watch.WatchStore, audit: AuditLog) -> App:
    from ..sending import App  # only once a watch is active

    # Its own ConfigStore, and no "human" config_change records (see gui/scheduler.py).
    return App(store=ConfigStore(config.path), audit=audit, line_mutex=winmutex.LINE_MUTEX,
               audit_external=False)  # fmt: skip


class Watcher:
    def __init__(
        self,
        config: ConfigStore,
        store: watch.WatchStore,
        audit: AuditLog | None = None,
        make_app: Callable[[], App] | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        interval: float = POLL_SECONDS,
    ) -> None:
        self.store = store
        self.audit = audit or AuditLog()
        self._make_app = make_app or (lambda: _default_app(config, store, self.audit))
        self._clock = clock
        self._interval = interval
        self._app: App | None = None
        self._thread: threading.Thread | None = None
        self._stopping = threading.Event()
        self._last_start: datetime | None = None
        self._groups: frozenset[str] = frozenset()
        self._replied: queue.SimpleQueue[str] = queue.SimpleQueue()
        self._mutex = winmutex.NamedMutex(watch.watcher_mutex(store.path))
        self.active = False
        # The entries of the last successful read, for the settings window's Watching column.
        self.entries: watch.Entries = ()
        self._activate()

    def _activate(self) -> None:
        """Become the Watcher if no other tray is (Tk thread: it holds the mutex for good).
        Retried every tick, so a second tray takes over when the first one quits."""
        if self._mutex.acquire(0):
            self.active = True

    def busy(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def take_replied(self) -> list[str]:
        """Chat names of watches that just fired, for the tray's toasts (Tk thread)."""
        out = []
        while True:
            try:
                out.append(self._replied.get_nowait())
            except queue.Empty:
                return out

    def tick(self) -> None:
        """Expire and prune; start a poll pass every `interval` while a watch is active.
        Never raises."""
        if self._stopping.is_set() or self.busy():
            return
        try:
            entries = self.entries = self.store.load().entries  # also in a tray that is not
            if not self.active:  # the Watcher: the window shows what the active one does
                self._activate()
                if not self.active:
                    return
            now = self._clock()
            if watch.needs_housekeeping(entries, now):
                self.store.update(lambda es: watch.housekeep(es, now))
                entries = self.entries = self.store.load().entries
            if not any(e.state == "watching" for e in entries):
                return
            if self._last_start is not None and (now - self._last_start).total_seconds() < (
                self._interval
            ):
                return
            self._last_start = now
            self._thread = threading.Thread(target=self._pass, daemon=True, name="watcher")
            self._thread.start()
        except LineError as exc:
            log.warning("watcher: %s", exc.code)
        except Exception as exc:  # noqa: BLE001 - type only; the tray must keep polling
            log.error("watcher tick error: %s", type(exc).__name__)

    def _pass(self) -> None:
        try:
            if self._app is None:
                self._app = self._make_app()
            watched = self._allowed_watches()
            if not watched:
                return
            outcomes = self._read(watched)
            now = self._clock()
            fired = self.store.update(lambda es: watch.apply_polls(es, outcomes, now))
            for w in fired:
                self._announce(w)
        except LineError as exc:
            log.warning("watcher pass: %s", exc.code)
        except Exception as exc:  # noqa: BLE001 - type only: never chat names
            log.error("watcher pass error: %s", type(exc).__name__)

    def _allowed_watches(self) -> list[watch.Watch]:
        """Active watches whose chat still has read permission; a watch whose chat lost it is
        cancelled (the allowlist is checked again on every poll)."""
        assert self._app is not None
        settings = self._app.settings()
        active = [e for e in self.store.load().entries if e.state == "watching"]
        lost = [e for e in active if (r := settings.rule(e.chat)) is None or not r.read]
        now = self._clock()
        for e in lost:
            for c in self.store.update(lambda es, i=e.id: watch.cancel(es, i, now)):
                self._record("watch_cancelled", e.chat, c.id)
        self._groups = frozenset(c.name for c in settings.chats if c.group)
        return [e for e in active if e not in lost]

    def _read(self, watched: list[watch.Watch]) -> dict[str, watch.Outcome]:
        """One chat-list read for all watched chats, keyed by watch id (a watch created after
        this read started is never given its result); an error pauses them all (retried)."""
        assert self._app is not None
        chats = sorted({w.chat for w in watched})
        try:
            counts = self._app.unread(chats, self._groups)
        except LineError as exc:
            return {w.id: exc.code for w in watched}
        except Exception as exc:  # noqa: BLE001 - type only
            log.error("watcher read error: %s", type(exc).__name__)
            return {w.id: "internal_error" for w in watched}
        return {w.id: counts.get(w.chat) for w in watched}

    def _announce(self, w: watch.Watch) -> None:
        self._record("watch_replied", w.chat, w.id)
        self._replied.put(w.chat)

    def _record(self, event: str, chat: str, watch_id: str) -> None:
        try:
            self.audit.record(event, actor="watcher", chat=chat, id=watch_id)
        except (TimeoutError, OSError) as exc:
            log.warning("watcher audit: %s", type(exc).__name__)

    def stop(self, timeout: float = STOP_WAIT) -> None:
        """Before the tray exits: let a running poll finish, then close its worker."""
        self._stopping.set()
        if self._thread is not None:
            self._thread.join(timeout)
        if self._app is not None and not self.busy():
            self._app.close()
