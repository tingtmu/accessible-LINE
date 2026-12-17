"""Append-only JSONL audit log.

Never records message content or names of chats outside the allowlist.
Allowlisted chat names are stored in plain text (they are already in config.json).
"""

from __future__ import annotations

import json
import os
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path

from . import winmutex

ENV_AUDIT = "ACCESSIBLE_LINE_AUDIT"
# The MCP server and the tray's Scheduler both append (plan/010): one writer at a time.
WRITE_TIMEOUT = 10.0


def default_audit_path() -> Path:
    env = os.environ.get(ENV_AUDIT)
    if env:
        return Path(env)
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "state")
    return Path(base) / "accessible-line" / "audit.jsonl"


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class AuditLog:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or default_audit_path()
        self._lock = threading.Lock()
        self._mutex = winmutex.name_for("audit", self.path)

    def record(self, event: str, **fields) -> dict:
        entry = {"ts": now_iso(), "event": event, **fields}
        line = json.dumps(entry, ensure_ascii=False) + "\n"
        with self._lock, winmutex.held(self._mutex, WRITE_TIMEOUT) as ok:
            if not ok:
                raise TimeoutError("audit log lock")  # never write interleaved lines
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as f:
                f.write(line)
        return entry

    def entries(self) -> list[dict]:
        if not self.path.exists():
            return []
        out = []
        with self.path.open(encoding="utf-8") as f:
            for line in f:
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
        return out

    def last_config_change(self) -> dict | None:
        changes = [e for e in self.entries() if e.get("event") == "config_change"]
        if not changes:
            return None
        last = changes[-1]
        return {"ts": last["ts"], "actor": last.get("actor"), "tool": last.get("tool")}

    def sends_within(self, seconds: float) -> list[dict]:
        cutoff = datetime.now(UTC) - timedelta(seconds=seconds)
        return [
            e
            for e in self.entries()
            if e.get("event") == "send" and datetime.fromisoformat(e["ts"]) >= cutoff
        ]

    def send_times(self, seconds: float = 3600) -> list[datetime]:
        return [datetime.fromisoformat(e["ts"]) for e in self.sends_within(seconds)]
