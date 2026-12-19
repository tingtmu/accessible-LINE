"""Server state (`App`) and the one send path, shared by the MCP tool and the tray's
Scheduler (plan/010).

Every UI call takes the session-wide LINE mutex on the thread that runs it (the UIA worker),
so a call that timed out but is still typing keeps it, and two processes never drive LINE at
once. The rate check and the attempt record happen inside that scope.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, TypeVar

from . import policy, winmutex
from .audit import AuditLog
from .config import ConfigStore, Settings
from .errors import LineError
from .line_ui import LineUi, live_windows
from .results import SendResult, SendStatus, Source
from .schedule import ScheduleStore
from .watch import WatchStore
from .worker import UiaWorker

log = logging.getLogger("accessible_line")
T = TypeVar("T")

UI_TIMEOUT = 15.0
# Switch (2 s) + typing 10000 chars (~20 s) + read-backs + confirm (6 s), with COM slack.
SEND_TIMEOUT = 60.0
# Wait this long for the other process's UI call before giving up (line_busy / send_busy).
LINE_WAIT = 3.0
# Errors after which the message may have gone out.
MAYBE_SENT = frozenset({"send_unknown", "send_failed", "input_changed"})


class App:
    """Server state. One instance per process (tests inject their own)."""

    def __init__(
        self,
        store: ConfigStore | None = None,
        audit: AuditLog | None = None,
        ui_call: Callable[[Callable[[LineUi], Any]], Any] | None = None,
        line_mutex: str | None = None,
        schedule: ScheduleStore | None = None,
        watches: WatchStore | None = None,
        audit_external: bool = True,
    ) -> None:
        self.store = store or ConfigStore()
        self.audit = audit or AuditLog()
        self.schedule = schedule or ScheduleStore()
        # Next to scheduled.json, so a test's temp schedule file gives a temp watch file too.
        self.watches = watches or WatchStore(self.schedule.path.with_name("watches.json"))
        self._worker: UiaWorker | None = None
        self._ui_call = ui_call
        # The session-wide LINE mutex (winmutex.LINE_MUTEX in real processes; None in tests).
        self.line_mutex = line_mutex
        # Record config.json changes made elsewhere as "human" (the MCP server only: the tray
        # cannot tell an agent's write from the user's).
        self.audit_external = audit_external
        self.config_lock = threading.Lock()
        self.send_lock = threading.Lock()
        self._worker_lock = threading.Lock()
        # One UI call at a time: a read queued behind a long send would otherwise time out
        # and restart the worker while the send is still typing.
        self._ui_lock = threading.Lock()
        # Set while LineUi.send runs; stays set after a timeout until that thread finishes.
        self.sending = threading.Event()
        # Set while read_messages runs (it may scroll a chat); stays set after a timeout until
        # that thread finishes, so no other call reads a chat mid-scroll.
        self.reading = threading.Event()

    def ui(
        self,
        fn: Callable[[LineUi], T],
        timeout: float = UI_TIMEOUT,
        hand_back_focus: bool = False,
        busy_code: str = "line_busy",
        line_lock: bool = False,
    ) -> T:
        """`line_lock`: the call may post input to LINE (send, read with scrolling): hold the
        LINE mutex. Pure UIA reads skip it, so a hung read never blocks the other process."""
        busy = busy_code if line_lock else None
        with self._ui_lock:
            if self.sending.is_set():
                raise LineError("send_busy")  # a timed-out send is still finishing
            if self.reading.is_set():
                raise LineError("line_busy")  # a timed-out read is still scrolling
            if self._ui_call is not None:
                return self._ui_call(lambda ui: self._locked(lambda: fn(ui), busy))
            with self._worker_lock:
                if self._worker is None or self._worker.init_failed:
                    if self._worker is not None:
                        self._worker.close()
                    self._worker = UiaWorker()
                worker = self._worker

            def call() -> T:
                return fn(LineUi(live_windows, hand_back_focus=hand_back_focus))

            return worker.call(lambda: self._locked(call, busy), timeout=timeout)

    def _locked(self, call: Callable[[], T], busy_code: str | None) -> T:
        """Run `call` holding the LINE mutex (on the calling thread: the UIA worker)."""
        if self.line_mutex is None or busy_code is None:
            return call()
        with winmutex.held(self.line_mutex, LINE_WAIT) as ok:
            if not ok:
                raise LineError(busy_code)  # the other process is using LINE
            return call()

    def unread(
        self, names: list[str], groups: frozenset[str] = frozenset()
    ) -> dict[str, int | str | None]:
        """Unread counts of allowlisted chats from the chat list (a Watch poll, plan/019). A pure
        UIA read: no LINE mutex, nothing is typed or opened."""
        return self.ui(lambda ui: ui.unread_counts(names, groups))

    def settings(self) -> Settings:
        with self.config_lock:
            settings, _, external = self.store.load()
            if external and self.audit_external:
                self.audit.record("config_change", actor="human", tool=None)
        return settings

    def close(self) -> None:
        if self._worker is not None:
            self._worker.close()


def safe_chat(s: Settings, chat_name: str) -> str | None:
    """Chat name for the audit log only if allowlisted (never log other names)."""
    return chat_name if s.rule(chat_name) is not None else None


def _send_times(app: App) -> list[datetime]:
    """The last hour's sends for the rate check; fail closed if the audit log is locked."""
    try:
        return app.audit.send_times(strict=True)
    except OSError:  # TimeoutError (locked) or the file held by another program
        raise LineError("send_busy") from None


def _record_outcome(app: App, event: str, **fields: Any) -> None:
    """Record a refusal or a send's result. Best effort: if the audit log cannot be written
    (locked, held by another program), the agent must still get the real outcome (sent,
    send_busy, send_unknown...), never internal_error, which might invite a second send.
    The rate limit is unaffected: it counts the `send` attempt, written before typing."""
    try:
        app.audit.record(event, **fields)
    except Exception as exc:  # noqa: BLE001
        log.warning("audit log: %s not recorded (%s)", event, type(exc).__name__)


def send(
    app: App,
    chat_name: str,
    text: str,
    dry_run: bool | None,
    actor: str = "agent",
    entry_id: str | None = None,
) -> SendResult:
    """Check, type and send one message; raises LineError with a fixed code. Settings are read
    now (send time). `actor` "scheduled" with the Scheduled message's `entry_id`."""
    extra = {"id": entry_id} if entry_id else {}
    with app.send_lock:
        s = app.settings()  # inside the lock: no settings change races the checks
        try:
            policy.require_send(s, chat_name)
            final = policy.final_text(s, text)
            group = s.rule(chat_name).group  # type: ignore[union-attr] # require_send
            policy.require_no_mention(final, group)
            policy.require_rate(s, _send_times(app), datetime.now(UTC))
        except LineError as exc:
            if exc.code != "send_busy":  # send_busy here: the audit log itself is locked
                _record_outcome(app, "send_refused", actor=actor, chat=safe_chat(s, chat_name),
                                code=exc.code, **extra)  # fmt: skip
            raise
        if s.dry_run_default if dry_run is None else dry_run:
            return SendResult(chat_name=chat_name, dry_run=True, policy_allows=True,
                              length=len(final), final_text=final)  # fmt: skip
        abort = threading.Event()

        def on_typing() -> None:
            # Fail closed: counted by the rate limit before the first posted input. Refusals
            # before it (chat not open, user busy in LINE...) do not use up the limit.
            try:
                app.audit.record("send", actor=actor, chat=chat_name, length=len(final),
                                 outcome="attempt", **extra)  # fmt: skip
            except TimeoutError:
                raise LineError("send_busy") from None  # audit log locked: nothing typed

        def job(ui: LineUi) -> tuple[SendStatus, Source]:
            app.sending.set()
            try:
                # Again under the LINE mutex: the other process may have sent meanwhile.
                policy.require_rate(s, _send_times(app), datetime.now(UTC))
                # Never switch chats to send: a row Invoke brings LINE to the foreground
                # (verified live 2026-12-10). auto_popout opens the window (LINE comes to the
                # front); the send goes on behind the input guard.
                return ui.send(chat_name, final, False, abort, group, s.auto_popout, on_typing)
            finally:
                app.sending.clear()

        try:
            status, source = app.ui(job, timeout=SEND_TIMEOUT, busy_code="send_busy",
                                    hand_back_focus=s.hand_back_focus, line_lock=True)  # fmt: skip
        except LineError as exc:
            abort.set()
            code = "send_unknown" if exc.code == "timeout" else exc.code
            outcome = "unknown" if code in MAYBE_SENT else "failed"
            _record_outcome(app, "send_result", actor=actor, chat=chat_name,
                            length=len(final), outcome=outcome, code=code, **extra)  # fmt: skip
            if code != exc.code:
                raise LineError(code) from None
            raise
        except BaseException:
            abort.set()
            _record_outcome(app, "send_result", actor=actor, chat=chat_name, length=len(final),
                            outcome="unknown", code="internal_error", **extra)  # fmt: skip
            raise
        _record_outcome(app, "send_result", actor=actor, chat=chat_name, length=len(final),
                        outcome=status, **extra)  # fmt: skip
    try:
        return SendResult(chat_name=chat_name, dry_run=False, status=status, source=source,
                          length=len(final))  # fmt: skip
    except Exception as exc:  # noqa: BLE001 - after Return: never invite a retry
        log.error("send result error: %s", type(exc).__name__)
        raise LineError("send_unknown") from None
