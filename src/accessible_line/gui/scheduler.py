"""The Scheduler: sends due Scheduled messages from the tray app (plan/010).

`tick` runs on the Tk thread every poll and only reads `scheduled.json`; a send runs on a
helper thread (one pass at a time) through `sending.send`, whose UI work happens on its own
UIA worker thread. `uiautomation` is never imported here. One tray per schedule file, of any
version, holds the Scheduler mutex (on the Tk main thread, for the process lifetime); a second
tray only shows the list.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from .. import schedule, winmutex
from ..audit import AuditLog
from ..config import ConfigStore
from ..errors import LineError

if TYPE_CHECKING:
    from ..sending import App

log = logging.getLogger("accessible_line.tray")
STOP_WAIT = 60.0
FINISH_TRIES = 3


def _default_app(config: ConfigStore, store: schedule.ScheduleStore, audit: AuditLog) -> App:
    from ..sending import App  # only once something is due

    # Its own ConfigStore (not the window's), and no "human" config_change records: the tray
    # cannot tell an agent's write from the user's (the MCP server records those).
    return App(store=ConfigStore(config.path), audit=audit, schedule=store,
               line_mutex=winmutex.LINE_MUTEX, audit_external=False)  # fmt: skip


class Scheduler:
    def __init__(
        self,
        config: ConfigStore,
        store: schedule.ScheduleStore,
        audit: AuditLog | None = None,
        make_app: Callable[[], App] | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.store = store
        self.audit = audit or AuditLog()
        self._make_app = make_app or (lambda: _default_app(config, store, self.audit))
        self._clock = clock
        self._app: App | None = None
        self._thread: threading.Thread | None = None
        self._stopping = threading.Event()
        # A send outcome that could not be written yet (store busy): (id, code, time).
        self._unfinished: tuple[str, str | None, datetime] | None = None
        self._mutex = winmutex.NamedMutex(schedule.scheduler_mutex(store.path))
        self.active = False
        self._activate()

    def _activate(self) -> None:
        """Become the Scheduler if no other tray is (Tk thread: it holds the mutex for good).
        Retried every tick, so a second tray takes over when the first one quits."""
        if not self._mutex.acquire(0):
            return
        self.active = True
        # Nothing of ours is sending yet: a `sending` entry is from a tray that died.
        try:
            self._update(lambda es: schedule.housekeep(es, self._clock(), orphans=True))
        except LineError as exc:
            log.warning("scheduler start: %s", exc.code)

    def tick(self) -> None:
        """Expire and prune; start a pass when an approved entry is due. Never raises."""
        if self._stopping.is_set() or self.busy():
            return
        try:
            if not self.active:
                self._activate()
                if not self.active:
                    return
            if self._unfinished is not None:
                entry_id, code, done = self._unfinished
                self._update(lambda es: schedule.finish(es, entry_id, code, done))
                self._unfinished = None
            now = self._clock()
            entries = self.store.load().entries
            if schedule.needs_housekeeping(entries, now):
                self._update(lambda es: schedule.housekeep(es, now))
            if schedule.due(entries, now):
                self._thread = threading.Thread(target=self._pass, daemon=True, name="scheduler")
                self._thread.start()
        except LineError as exc:
            log.warning("scheduler: %s", exc.code)
        except Exception as exc:  # noqa: BLE001 - type only; the tray must keep polling
            log.error("scheduler tick error: %s", type(exc).__name__)

    def busy(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def _pass(self) -> None:
        try:
            for entry in schedule.due(self.store.load().entries, self._clock()):
                if self._stopping.is_set():  # the tray is quitting: start nothing new
                    break
                self._send_one(entry.id)
        except LineError as exc:
            log.warning("scheduler pass: %s", exc.code)
        except Exception as exc:  # noqa: BLE001 - type only: never message text
            log.error("scheduler pass error: %s", type(exc).__name__)

    def _send_one(self, entry_id: str) -> None:
        now = self._clock()
        claimed = self.store.update(lambda es: schedule.claim(es, entry_id, now))
        if claimed is None:  # cancelled or changed since the load
            return
        self._record(schedule.Change(entry_id, "scheduled", "sending"))
        if self._app is None:
            self._app = self._make_app()
        code: str | None = None
        try:
            from ..sending import send

            send(self._app, claimed.chat, claimed.text, False, "scheduled", entry_id)
        except LineError as exc:
            code = exc.code
        except Exception as exc:  # noqa: BLE001 - may have happened mid-typing: unknown
            log.error("scheduled send error: %s", type(exc).__name__)
            code = "internal_error"
        done = self._clock()
        for attempt in range(FINISH_TRIES):
            try:
                self._update(lambda es: schedule.finish(es, entry_id, code, done))
                return
            except LineError:
                if attempt < FINISH_TRIES - 1:
                    time.sleep(1.0)
        self._unfinished = (entry_id, code, done)  # written by the next tick
        log.warning("scheduler: outcome not written yet")

    def _update(self, fn: Callable[[schedule.Entries], tuple]) -> None:
        for change in self.store.update(fn):
            self._record(change)

    def _record(self, c: schedule.Change) -> None:
        self.audit.record("schedule_state", actor="scheduler", id=c.id, before=c.before,
                          after=c.after)  # fmt: skip

    def stop(self, timeout: float = STOP_WAIT) -> None:
        """Before the tray exits: let a running send finish (an exit mid-typing could leave half
        a message in LINE's box)."""
        self._stopping.set()
        deadline = time.monotonic() + timeout
        if self._thread is not None:
            self._thread.join(max(0.0, deadline - time.monotonic()))
        while self._app is not None and self._app.sending.is_set():
            if time.monotonic() >= deadline:
                log.warning("scheduler: exiting while a send is still running")
                break
            time.sleep(0.2)
        if self._app is not None and not self.busy():
            self._app.close()
