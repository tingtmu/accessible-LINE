"""Watches: the `watches.json` store and its state transitions (plan/019).

A Watch is a one-shot wait for the next incoming message in one allowlisted chat. The tray's
Watcher reads the chat list's unread counts and fires a watch when its chat's count rises.

No `uiautomation` here: imported by the MCP server and the tray. Every load-modify-save runs
under a named mutex and re-applies its change to what is on disk, so the MCP server and the
Watcher never overwrite each other. Only chat names and counts are stored, never message text.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal, TypeVar

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError

from . import winmutex
from .config import atomic_write
from .errors import LineError
from .schedule import Change, default_schedule_path

T = TypeVar("T")
SCHEMA_VERSION = 1
MAX_ACTIVE = 5
HOURS_MIN, HOURS_MAX, HOURS_DEFAULT = 1, 168, 24
KEEP_FINAL = timedelta(hours=24)
LOCK_TIMEOUT = 5.0

State = Literal["watching", "replied", "expired", "cancelled"]
FINAL: frozenset[str] = frozenset({"replied", "expired", "cancelled"})
# What a poll can report for one chat: its unread count, or a fixed error code.
Outcome = int | str | None


class Watch(BaseModel):
    # Ignore unknown keys: a newer file is read (read-only), never written back.
    model_config = ConfigDict(extra="ignore", frozen=True)
    id: str
    chat: str = Field(min_length=1)
    created: AwareDatetime
    until: AwareDatetime
    state: State
    last_unread: int | None = None  # None until the first successful read (the baseline)
    paused: str | None = None  # the last pause code: the chat list could not be read
    last_poll: AwareDatetime | None = None
    finished: AwareDatetime | None = None


Entries = tuple[Watch, ...]


def default_watch_path() -> Path:
    """Next to `scheduled.json` (the state folder, or next to config.json when overridden)."""
    return default_schedule_path().with_name("watches.json")


def watcher_mutex(path: Path) -> str:
    """Held by the one tray whose Watcher polls for this file (any version)."""
    return winmutex.name_for("watcher", path)


def check_hours(hours: int) -> None:
    if not HOURS_MIN <= hours <= HOURS_MAX:
        raise LineError("invalid_setting", f"hours must be {HOURS_MIN}-{HOURS_MAX}")


# -- pure transitions -------------------------------------------------------------------


def _replace(entries: Entries, new: Watch) -> Entries:
    return tuple(new if e.id == new.id else e for e in entries)


def _end(e: Watch, state: str, now: datetime) -> Watch:
    return e.model_copy(update={"state": state, "finished": now})


def create(
    entries: Entries, chat: str, hours: int, now: datetime, baseline: int | None = None,
    paused: str | None = None,
) -> tuple[Entries, Watch]:  # fmt: skip
    check_hours(hours)
    active = [e for e in entries if e.state == "watching"]
    if any(e.chat == chat for e in active):
        raise LineError("already_watching")
    if len(active) >= MAX_ACTIVE:
        raise LineError("too_many_watches")
    entry = Watch(
        id=uuid.uuid4().hex[:12], chat=chat, created=now, until=now + timedelta(hours=hours),
        state="watching", last_unread=baseline, paused=paused,
        last_poll=now if baseline is not None else None,
    )  # fmt: skip
    return (*entries, entry), entry


def cancel(entries: Entries, entry_id: str, now: datetime) -> tuple[Entries, list[Change]]:
    """Idempotent: a watch that already ended is left as it is (no change)."""
    e = next((x for x in entries if x.id == entry_id), None)
    if e is None:
        raise LineError("watch_not_found")
    if e.state != "watching":
        return entries, []
    return _replace(entries, _end(e, "cancelled", now)), [Change(e.id, e.state, "cancelled")]


def apply_poll(w: Watch, outcome: Outcome, now: datetime) -> Watch:
    """One poll result for one watch. An int is the chat's unread count: the first one is the
    baseline, a rise above the last seen count fires (`replied`), equal or lower never does (a
    drop becomes the new baseline, so a later rise fires). A str code (or None: row not
    shown) pauses the watch without changing the baseline, except "chat_open": the user is in
    the chat and it has no badge, so the baseline is 0. Ended watches never change."""
    if w.state != "watching":
        return w
    if now >= w.until:
        return _end(w, "expired", now)
    if not isinstance(outcome, int):
        last = 0 if outcome == "chat_open" else w.last_unread
        return w.model_copy(update={"paused": outcome or "not_visible", "last_poll": now,
                                    "last_unread": last})  # fmt: skip
    new = w.model_copy(update={"paused": None, "last_poll": now, "last_unread": outcome})
    if w.last_unread is not None and outcome > w.last_unread:
        return _end(new, "replied", now)
    return new


def apply_polls(
    entries: Entries, outcomes: dict[str, Outcome], now: datetime
) -> tuple[Entries, list[Watch]]:
    """Apply a poll to the entries on disk (claim pattern). `outcomes` is keyed by watch id:
    only a watch still `watching` that was part of the poll changes, so a cancel made meanwhile
    wins, and a watch created after the read started (even for the same chat) is not touched
    with a stale count. Returns the watches that just fired."""
    out: list[Watch] = []
    fired: list[Watch] = []
    for e in entries:
        if e.state == "watching" and e.id in outcomes:
            e = apply_poll(e, outcomes[e.id], now)
            if e.state == "replied":
                fired.append(e)
        out.append(e)
    return tuple(out), fired


def needs_housekeeping(entries: Entries, now: datetime) -> bool:
    return any(
        (e.state == "watching" and now >= e.until)
        or (e.state in FINAL and e.finished is not None and now - e.finished > KEEP_FINAL)
        for e in entries
    )


def housekeep(entries: Entries, now: datetime) -> tuple[Entries, list[Change]]:
    """Expire watches past their end time; prune final ones after 24 h."""
    out: list[Watch] = []
    changes: list[Change] = []
    for e in entries:
        if e.state in FINAL and e.finished is not None and now - e.finished > KEEP_FINAL:
            continue
        if e.state == "watching" and now >= e.until:
            changes.append(Change(e.id, e.state, "expired"))
            e = _end(e, "expired", now)
        out.append(e)
    return tuple(out), changes


def signature(entries: Entries) -> tuple[tuple[str, str], ...]:
    """What `list_watches(wait_seconds)` waits to change: ids and states."""
    return tuple((e.id, e.state) for e in entries)


# -- store ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class Loaded:
    entries: Entries
    writable: bool  # False: written by a newer version, show only


class WatchStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or default_watch_path()
        self._mutex = winmutex.name_for("watch", self.path)

    def load(self) -> Loaded:
        """Without the lock: for display and polling. Raises watch_invalid / watch_busy."""
        try:
            data = self.path.read_bytes()
        except FileNotFoundError:
            return Loaded((), True)
        except OSError:
            raise LineError("watch_busy") from None  # e.g. held by an editor: retry
        try:
            raw = json.loads(data.decode("utf-8-sig"))
            version = int(raw.get("schema_version", 0))
            entries = tuple(Watch.model_validate(e) for e in raw["entries"])
        except (ValueError, KeyError, TypeError, AttributeError, ValidationError):
            raise LineError("watch_invalid") from None
        return Loaded(entries, version <= SCHEMA_VERSION)

    def digest(self) -> str | None:
        try:
            return hashlib.sha256(self.path.read_bytes()).hexdigest()
        except OSError:
            return None

    def update(self, fn: Callable[[Entries], tuple[Entries, T]]) -> T:
        """Apply `fn` to the entries on disk under the lock; write only if they changed."""
        with winmutex.held(self._mutex, LOCK_TIMEOUT) as ok:
            if not ok:
                raise LineError("watch_busy")
            loaded = self.load()
            if not loaded.writable:
                raise LineError("watch_invalid")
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
