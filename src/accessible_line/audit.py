"""Append-only JSONL audit log, rotated by size (plan/015).

Never records message content or names of chats outside the allowlist.
Allowlisted chat names are stored in plain text (they are already in config.json).
At `max_bytes` the log rolls over to `audit.jsonl.1` (then `.2`, `.3`; the oldest is
dropped). The new `audit.jsonl` starts with trimmed copies (`"carried": true`) of the last
hour's sends and of the last settings change, so every reader, released versions included, finds
what the rate limit and `get_status` need in `audit.jsonl` alone; rotated files are never
read. The file is user-editable: entries without a valid timestamp are skipped.
"""

from __future__ import annotations

import json
import logging
import os
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

from . import winmutex

log = logging.getLogger(__name__)
ENV_AUDIT = "ACCESSIBLE_LINE_AUDIT"
# The MCP server and the tray's Scheduler both append (plan/010): one writer at a time.
WRITE_TIMEOUT = 10.0
MAX_BYTES = 5 * 1024 * 1024
KEEP = 3  # rotated files: audit.jsonl.1 (newest) .. audit.jsonl.3
CARRY_WINDOW = timedelta(hours=1)  # the rate limit's window (policy.send_wait_seconds)
ROTATE_RETRY = timedelta(minutes=1)  # after a failed rotation


def default_audit_path() -> Path:
    env = os.environ.get(ENV_AUDIT)
    if env:
        return Path(env)
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "state")
    return Path(base) / "accessible-line" / "audit.jsonl"


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def entry_time(entry: dict) -> datetime | None:
    """The entry's timestamp, or None if missing, malformed or without a timezone."""
    ts = entry.get("ts")
    if not isinstance(ts, str):
        return None
    try:
        t = datetime.fromisoformat(ts)
    except ValueError:
        return None
    return t if t.tzinfo is not None else None


def _read(path: Path) -> list[dict]:
    """JSON-object lines of one file; anything else is skipped. Missing file: []."""
    try:
        f = path.open(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return []
    out = []
    with f:
        for line in f:
            try:
                entry = json.loads(line)
            except (ValueError, RecursionError):  # also huge ints and deep nesting
                continue
            if isinstance(entry, dict):
                out.append(entry)
    return out


def _is_config_change(e: dict) -> bool:
    return e.get("event") == "config_change" and entry_time(e) is not None


CARRIED_KEYS = ("ts", "event", "actor", "tool")  # what the readers of carried entries use


def _carried(entries: list[dict], now: datetime) -> bytes:
    """What a new file must start with: the sends of the last CARRY_WINDOW (later ones too,
    as the rate limit counts them) and the last settings change, in their order. Trimmed
    (the full entries stay in `.1`), so an agent cannot make the carry fill a file."""
    cutoff = now - CARRY_WINDOW
    last_change = next((e for e in reversed(entries) if _is_config_change(e)), None)
    out = []
    for e in entries:
        t = entry_time(e)
        if e is last_change or (e.get("event") == "send" and t is not None and t >= cutoff):
            trimmed = {k: e[k] for k in CARRIED_KEYS if k in e}
            out.append(json.dumps({**trimmed, "carried": True}) + "\n")  # ASCII: never fails
    return "".join(out).encode("ascii")


class AuditLog:
    def __init__(self, path: Path | None = None, max_bytes: int = MAX_BYTES) -> None:
        self.path = path or default_audit_path()
        self.max_bytes = max_bytes
        self._lock = threading.Lock()
        self._mutex = winmutex.name_for("audit", self.path)
        self._retry_at: datetime | None = None  # no rotation attempt before this time

    def _rotated(self, n: int) -> Path:
        return self.path.with_name(f"{self.path.name}.{n}")

    @contextmanager
    def _held(self) -> Iterator[bool]:
        """Both locks (this process's threads, then other processes); yields whether both
        were acquired within WRITE_TIMEOUT."""
        if not self._lock.acquire(timeout=WRITE_TIMEOUT):
            yield False
            return
        try:
            with winmutex.held(self._mutex, WRITE_TIMEOUT) as ok:
                yield ok
        finally:
            self._lock.release()

    @contextmanager
    def _reading(self, strict: bool) -> Iterator[None]:
        """Read under the writers' lock, so no rotation happens mid-read. If a writer holds
        it too long: `strict` (the send path) raises TimeoutError, else read anyway."""
        with self._held() as ok:
            if not ok:
                if strict:
                    raise TimeoutError("audit log lock")
                log.warning("audit log lock busy; reading without it")
            yield

    def record(self, event: str, **fields) -> dict:
        entry = {"ts": now_iso(), "event": event, **fields}
        line = json.dumps(entry, ensure_ascii=False) + "\n"
        with self._held() as ok:
            if not ok:
                raise TimeoutError("audit log lock")  # never write interleaved lines
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self._rotate_if_full()
            with self.path.open("a", encoding="utf-8") as f:
                f.write(line)
        return entry

    def _rotate_if_full(self) -> None:
        """Rotate a full file. Best effort: Windows refuses to rename a file another program
        holds open (an older version reading it, an editor); the log then keeps growing and
        a later write tries again (after ROTATE_RETRY)."""
        now = datetime.now(UTC)
        try:
            if self.path.stat().st_size < self.max_bytes:
                return
        except FileNotFoundError:
            return
        if self._retry_at is not None and now < self._retry_at:
            return
        try:
            self._rotate(_carried(_read(self.path), now))
        except OSError as exc:
            log.warning("audit log rotation skipped: %s", type(exc).__name__)
            self._retry_at = now + ROTATE_RETRY  # do not re-read a full file every write
        else:
            self._retry_at = None

    def _rotate(self, carried: bytes) -> None:
        """The new file is complete before it replaces the old one: every reader (an older
        version reads without our lock) always sees an `audit.jsonl` holding the carried
        entries. Older files move only when `.1` is taken, so a failure never pushes history
        out; a failure after the move puts the current file back."""
        tmp = self.path.with_name(f"{self.path.name}.tmp")
        tmp.write_bytes(carried)
        try:
            if self._rotated(1).exists():
                for n in range(KEEP - 1, 0, -1):
                    if self._rotated(n).exists():
                        os.replace(self._rotated(n), self._rotated(n + 1))
            first = self._rotated(1)
            try:
                os.link(self.path, first)  # NTFS: the old file stays in place meanwhile
                linked = True
            except OSError:  # no hard links (FAT, some shares): brief gap instead
                os.replace(self.path, first)
                linked = False
            try:
                os.replace(tmp, self.path)
            except OSError:
                if linked:
                    first.unlink()
                else:
                    os.replace(first, self.path)
                raise
        finally:
            tmp.unlink(missing_ok=True)

    def entries(self) -> list[dict]:
        """Entries of the current file (not the rotated ones), oldest first."""
        with self._reading(strict=False):
            return _read(self.path)

    def last_config_change(self) -> dict | None:
        """The last valid `config_change` (a rotation carries it, trimmed, into the new
        file)."""
        last = next((e for e in reversed(self.entries()) if _is_config_change(e)), None)
        if last is None:
            return None
        return {"ts": last["ts"], "actor": last.get("actor"), "tool": last.get("tool")}

    def sends_within(self, seconds: float, strict: bool = False) -> list[dict]:
        """`send` entries newer than `seconds` ago (at most CARRY_WINDOW), oldest first."""
        cutoff = datetime.now(UTC) - timedelta(seconds=seconds)
        with self._reading(strict):
            entries = _read(self.path)
        return [
            e
            for e in entries
            if e.get("event") == "send" and (t := entry_time(e)) is not None and t >= cutoff
        ]

    def send_times(self, seconds: float = 3600, strict: bool = False) -> list[datetime]:
        """`strict` (the send path): raise TimeoutError rather than read without the lock."""
        return [t for e in self.sends_within(seconds, strict) if (t := entry_time(e)) is not None]
