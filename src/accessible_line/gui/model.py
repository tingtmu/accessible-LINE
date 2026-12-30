"""Settings window logic without Tk (unit-testable).

Approval is bound to what the user saw (plan/006, I1): a save always passes the hash of
the file as it was loaded into the window, so a change an agent made in between makes the
save fail with `config_changed_externally` instead of being approved unseen.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from .. import policy
from ..config import ConfigStore, Settings
from ..errors import LineError


@dataclass(frozen=True)
class Snapshot:
    settings: Settings
    digest: str  # sha256 of config.json as loaded


def load(store: ConfigStore) -> Snapshot:
    settings, digest, _ = store.load()  # raises config_invalid
    return Snapshot(settings, digest)


def file_digest(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def review_count(store: ConfigStore) -> int | None:
    """Pending agent changes in the file on disk; None if it cannot be read or parsed."""
    try:
        settings, _, _ = store.load()
    except (LineError, OSError):
        return None
    return len(settings.agent_changes_to_review)


def build(base: Settings, form: dict[str, Any]) -> Settings:
    """Settings from the window's values. `agent_changes_to_review` always comes from `base`:
    only `save(..., approve=True)` clears it, except that a user who turns Read on for a chat
    has decided about the agent's own Read grant for it (plan/034)."""
    data = base.model_dump()
    data.update({k: v for k, v in form.items() if k not in ("rate_limit", "chats")})
    if "rate_limit" in form:
        data["rate_limit"] = {**data["rate_limit"], **form["rate_limit"]}
    if "chats" in form:
        # Never dropped by a form without `attachments`, and off without Read (plan/030).
        granted = {c.name for c in base.chats if c.attachments}
        data["chats"] = [
            {
                **c,
                "attachments": bool(
                    c.get("read", True) and c.get("attachments", c["name"] in granted)
                ),
            }
            for c in form["chats"]
        ]
    readable = {c.name for c in base.chats if c.read}
    allowed = {c["name"] for c in data["chats"] if c.get("read", True)} - readable
    data["agent_changes_to_review"] = policy.drop_read_grants(base.agent_changes_to_review, allowed)
    try:
        return Settings.model_validate(data)
    except ValidationError as exc:
        keys = sorted({".".join(str(p) for p in e["loc"]) for e in exc.errors()})
        raise LineError("invalid_setting", ", ".join(keys)) from None


def reset(base: Settings) -> Settings:
    """Shipped defaults for every setting; the allowlist (`chats`) and the review list are the
    user's data and stay as they are (plan/009). `send_enabled` and `auto_popout` keep their
    current values: a human reset never widens what an agent may do (plan/020)."""
    return Settings(
        chats=base.chats,
        agent_changes_to_review=list(base.agent_changes_to_review),
        send_enabled=base.send_enabled,
        auto_popout=base.auto_popout,
    )


def save(store: ConfigStore, shown: Snapshot, new: Settings, approve: bool) -> Snapshot:
    """Write `new` on top of exactly the file the user saw. `approve` clears the review list
    shown in the window (the file cannot hold others: the hash check guarantees it)."""
    if approve:
        new = new.model_copy(update={"agent_changes_to_review": []})
    store.save(new, shown.digest)  # raises config_changed_externally
    # The hash of the bytes written, not a re-read: a change made right after the write
    # must show as stale, never become the window's new baseline unseen.
    return Snapshot(new, store.last_seen_hash or "")
