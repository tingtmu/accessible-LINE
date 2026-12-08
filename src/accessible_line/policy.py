"""Allowlist checks and detection of permission-widening changes."""

from __future__ import annotations

from .config import ChatRule, Settings
from .errors import LineError


def require_read(settings: Settings, chat_name: str) -> ChatRule:
    rule = settings.rule(chat_name)
    if rule is None or not rule.read:
        raise LineError("not_allowed")
    return rule


def widening_changes(changes: dict[str, dict]) -> list[str]:
    """Human-readable list of diff entries that grant the agent more power."""
    out: list[str] = []
    for key, ch in changes.items():
        before, after = ch["before"], ch["after"]
        if key.startswith("chats["):
            b = before or {"read": False, "send": False}
            a = after or {"read": False, "send": False}
            for perm in ("read", "send"):
                if a[perm] and not b[perm]:
                    out.append(f"{key} {perm} granted")
        elif key in ("send_enabled", "read_opens_chat", "switch_main_chat"):
            if after and not before:
                out.append(f"{key} enabled")
        elif key == "dry_run_default":
            if before and not after:
                out.append("dry_run_default disabled")
        elif key in ("max_length", "rate_limit.per_hour"):
            if after > before:
                out.append(f"{key} raised")
        elif key == "rate_limit.min_interval_sec":
            if after < before:
                out.append(f"{key} lowered")
    return out
