"""Scheduled messages: the `scheduled.json` store and its state transitions (plan/010).

No `uiautomation` here: imported by the MCP server and the tray. Every load-modify-save runs
under a named mutex and re-applies its change to what is on disk, so the MCP server, the
Scheduler and the settings app never overwrite each other. The User's Approve / Cancel is bound
to the entry as shown (`fingerprint`), not to the whole file.

Message text sits here only while an entry can still be sent: it is cleared when the entry
reaches a final state. Never log or audit `text`.
"""

from __future__ import annotations

import hashlib
import json
import os
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal, TypeVar

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError

from . import winmutex
from .config import ENV_CONFIG, atomic_write, default_config_path
from .errors import LineError

T = TypeVar("T")
SCHEMA_VERSION = 1
MAX_ACTIVE = 20
MAX_AHEAD = timedelta(days=30)
WINDOW_MIN, WINDOW_MAX, WINDOW_DEFAULT = 1, 240, 30
KEEP_FINAL = timedelta(hours=24)
BACKOFF_MINUTES = (1, 2, 4, 8, 15)  # then every 15 minutes
LOCK_TIMEOUT = 5.0

State = Literal[
    "pending_approval", "scheduled", "sending", "sent", "failed", "unknown", "cancelled", "missed"
]
FINAL: frozenset[str] = frozenset({"sent", "failed", "unknown", "cancelled", "missed"})
WAITING: frozenset[str] = frozenset({"pending_approval", "scheduled"})

# A send refused or blocked for one of these can succeed later: retry within the Send window.
RETRYABLE: frozenset[str] = frozenset({
    "line_in_use", "rate_limited", "send_busy", "line_busy", "pending_review", "config_invalid",
    "line_not_running", "line_minimized", "line_hidden", "chat_list_unavailable",
    "not_visible", "switch_disabled", "group_not_popped_out", "input_not_empty",
    "popout_failed",
})  # fmt: skip
# The message may have gone out: never retried.
MAYBE_SENT: frozenset[str] = frozenset({
    "send_unknown", "send_failed", "input_changed", "internal_error", "timeout",
})  # fmt: skip


class ScheduledMessage(BaseModel):
    # Ignore unknown keys: a newer file is read (read-only), never written back.
    model_config = ConfigDict(extra="ignore", frozen=True)
    id: str
    chat: str = Field(min_length=1)
    text: str
    # Aware only: a naive time in a hand-edited file would break every comparison.
    due: AwareDatetime
    window_minutes: int = Field(ge=WINDOW_MIN, le=WINDOW_MAX)
    created: AwareDatetime
    state: State
    attempts: int = 0
    next_try: AwareDatetime | None = None
    last_code: str | None = None
    finished: AwareDatetime | None = None

    @property
    def window_end(self) -> datetime:
        return self.due + timedelta(minutes=self.window_minutes)


@dataclass(frozen=True)
class Change:
    """One state change, for the audit log (never the text)."""

    id: str
    before: str | None
    after: str


Entries = tuple[ScheduledMessage, ...]


def default_schedule_path() -> Path:
    """Next to the audit log in LocalAppData (not Roaming: it holds message text), or next to
    config.json when ACCESSIBLE_LINE_CONFIG points elsewhere (tests, smoke)."""
    if os.environ.get(ENV_CONFIG):
        return default_config_path().parent / "scheduled.json"
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "state")
    return Path(base) / "accessible-line" / "scheduled.json"


def scheduler_mutex(path: Path) -> str:
    """Held by the one tray whose Scheduler sends for this file (any version)."""
    return winmutex.name_for("scheduler", path)


def fingerprint(e: ScheduledMessage) -> str:
    """What the User saw: an Approve / Cancel applies only if the entry is still this."""
    raw = "\x1f".join((e.id, e.state, e.chat, e.text, e.due.isoformat()))
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


# -- pure transitions -------------------------------------------------------------------


def _replace(entries: Entries, new: ScheduledMessage) -> Entries:
    return tuple(new if e.id == new.id else e for e in entries)


def _find(entries: Entries, entry_id: str) -> ScheduledMessage:
    for e in entries:
        if e.id == entry_id:
            return e
    raise LineError("schedule_not_found")


def _final(e: ScheduledMessage, state: str, now: datetime, code: str | None) -> ScheduledMessage:
    return e.model_copy(
        update={"state": state, "text": "", "finished": now, "last_code": code or e.last_code}
    )


def create(
    entries: Entries, chat: str, text: str, due: datetime, window: int, now: datetime,
    approval: bool,
) -> tuple[Entries, ScheduledMessage]:  # fmt: skip
    if due.tzinfo is None:
        raise ValueError("due must be timezone-aware")
    if not WINDOW_MIN <= window <= WINDOW_MAX:
        raise LineError("invalid_schedule", f"window_minutes {WINDOW_MIN}-{WINDOW_MAX}")
    if due <= now:
        raise LineError("invalid_schedule", "send_at is not in the future")
    if due > now + MAX_AHEAD:
        raise LineError("invalid_schedule", "send_at is more than 30 days ahead")
    if sum(e.state not in FINAL for e in entries) >= MAX_ACTIVE:
        raise LineError("invalid_schedule", f"at most {MAX_ACTIVE} waiting messages")
    entry = ScheduledMessage(
        id=uuid.uuid4().hex[:12], chat=chat, text=text, due=due.astimezone(UTC),
        window_minutes=window, created=now,
        state="pending_approval" if approval else "scheduled",
    )  # fmt: skip
    return (*entries, entry), entry


def approve(
    entries: Entries, entry_id: str, seen: str, now: datetime
) -> tuple[Entries, list[Change]]:
    e = _find(entries, entry_id)
    if e.state != "pending_approval" or fingerprint(e) != seen:
        raise LineError("schedule_changed")  # changed since shown: the window reloads
    if now >= e.window_end:
        return _replace(entries, _final(e, "missed", now, None)), [Change(e.id, e.state, "missed")]
    return _replace(entries, e.model_copy(update={"state": "scheduled"})), [
        Change(e.id, e.state, "scheduled")
    ]


def cancel(
    entries: Entries, entry_id: str, now: datetime, seen: str | None = None
) -> tuple[Entries, list[Change]]:
    """`seen`: the User's fingerprint (settings app); the Agent cancels by id alone."""
    e = _find(entries, entry_id)
    if seen is not None and fingerprint(e) != seen:
        raise LineError("schedule_changed")
    if e.state not in WAITING:
        raise LineError("schedule_not_cancellable")
    return _replace(entries, _final(e, "cancelled", now, None)), [
        Change(e.id, e.state, "cancelled")
    ]


def housekeep(
    entries: Entries, now: datetime, orphans: bool = False
) -> tuple[Entries, list[Change]]:
    """Expire waiting entries past their Send window, prune old final ones; with `orphans`
    (Scheduler start: nothing of ours is sending), mark `sending` entries `unknown`."""
    out: list[ScheduledMessage] = []
    changes: list[Change] = []
    for e in entries:
        if e.state in FINAL and e.finished is not None and now - e.finished > KEEP_FINAL:
            continue
        if e.state in WAITING and now >= e.window_end:
            changes.append(Change(e.id, e.state, "missed"))
            e = _final(e, "missed", now, None)
        elif orphans and e.state == "sending":
            changes.append(Change(e.id, e.state, "unknown"))
            e = _final(e, "unknown", now, "send_unknown")
        out.append(e)
    return tuple(out), changes


def due(entries: Entries, now: datetime) -> list[ScheduledMessage]:
    """Approved entries to try now, oldest Due time first."""
    ready = [
        e
        for e in entries
        if e.state == "scheduled"
        and e.due <= now < e.window_end
        and (e.next_try is None or e.next_try <= now)
    ]
    return sorted(ready, key=lambda e: e.due)


def needs_housekeeping(entries: Entries, now: datetime) -> bool:
    return any(
        (e.state in WAITING and now >= e.window_end)
        or (e.state in FINAL and e.finished is not None and now - e.finished > KEEP_FINAL)
        for e in entries
    )


def claim(
    entries: Entries, entry_id: str, now: datetime
) -> tuple[Entries, ScheduledMessage | None]:
    """`scheduled` -> `sending` if still due; None if it was cancelled or changed meanwhile."""
    e = next((x for x in entries if x.id == entry_id), None)
    if e is None or e not in due(entries, now):
        return entries, None
    new = e.model_copy(update={"state": "sending"})
    return _replace(entries, new), new


def finish(
    entries: Entries, entry_id: str, code: str | None, now: datetime
) -> tuple[Entries, list[Change]]:
    """Outcome of a send: `code` None = sent. Retryable codes go back to `scheduled` with
    backoff, `MAYBE_SENT` codes are `unknown`, anything else `failed`."""
    e = next((x for x in entries if x.id == entry_id), None)
    if e is None or e.state != "sending":
        return entries, []
    if code is None:
        new = _final(e, "sent", now, None)
    elif code in RETRYABLE:
        attempts = e.attempts + 1
        delay = BACKOFF_MINUTES[min(attempts, len(BACKOFF_MINUTES)) - 1]
        new = e.model_copy(update={
            "state": "scheduled", "attempts": attempts, "last_code": code,
            "next_try": now + timedelta(minutes=delay),
        })  # fmt: skip
    else:
        new = _final(e, "unknown" if code in MAYBE_SENT else "failed", now, code)
    return _replace(entries, new), [Change(e.id, e.state, new.state)]


# -- store ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class Loaded:
    entries: Entries
    writable: bool  # False: written by a newer version, show only
    digest: str | None


class ScheduleStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or default_schedule_path()
        self._mutex = winmutex.name_for("schedule", self.path)

    def load(self) -> Loaded:
        """Without the lock: for display and due checks. Raises schedule_invalid."""
        try:
            data = self.path.read_bytes()
        except FileNotFoundError:
            return Loaded((), True, None)
        except OSError:
            raise LineError("schedule_busy") from None  # e.g. held by an editor: retry
        digest = hashlib.sha256(data).hexdigest()
        try:
            raw = json.loads(data.decode("utf-8-sig"))
            version = int(raw.get("schema_version", 0))
            entries = tuple(ScheduledMessage.model_validate(e) for e in raw["entries"])
        except (ValueError, KeyError, TypeError, AttributeError, ValidationError):
            raise LineError("schedule_invalid") from None
        return Loaded(entries, version <= SCHEMA_VERSION, digest)

    def update(self, fn: Callable[[Entries], tuple[Entries, T]]) -> T:
        """Apply `fn` to the entries on disk under the lock; write only if they changed."""
        with winmutex.held(self._mutex, LOCK_TIMEOUT) as ok:
            if not ok:
                raise LineError("schedule_busy")
            loaded = self.load()
            if not loaded.writable:
                raise LineError("schedule_invalid")
            new, result = fn(loaded.entries)
            if new != loaded.entries:
                self._write(new)
            return result

    def _write(self, entries: Entries) -> None:
        doc = {
            "schema_version": SCHEMA_VERSION,
            "entries": [e.model_dump(mode="json") for e in entries],
        }
        atomic_write(self.path, (json.dumps(doc, ensure_ascii=False, indent=2) + "\n").encode())
