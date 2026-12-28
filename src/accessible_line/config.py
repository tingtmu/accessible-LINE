"""Settings file: load / validate / atomic save with external-change detection.

config.json is the single source of truth. Humans edit it directly; agents
edit it through tools. Both paths go through validation and the audit log.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from . import paths
from .errors import LineError
from .paths import ENV_CONFIG

# Longest chat name accepted when the user or an agent ADDS a chat (LINE caps group names at
# 50). Not enforced by `ChatRule`: a longer name already in a config must still load (plan/021).
MAX_CHAT_NAME = 100


class RateLimit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    min_interval_sec: float = Field(5.0, ge=0)
    per_hour: int = Field(30, ge=1)


class ChatRule(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1)
    read: bool = True
    send: bool = False
    # A group chat (header "<name>, <N people>"): only a popped-out window titled exactly
    # `name` matches, and `@` is refused. Human-edited: set_chat_permission keeps it.
    group: bool = False
    # Human-only (no tool sets it): the agent may view this chat's images. Read-tolerant only in
    # this release: kept on save, but nothing uses it yet (plan/030). Saved only while true.
    attachments: bool = False


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # On by default (plan/020): a chat still needs its own `send` permission.
    send_enabled: bool = True
    dry_run_default: bool = False
    message_prefix: str = ""
    max_length: int = Field(2000, ge=1, le=10000)
    rate_limit: RateLimit = Field(default_factory=RateLimit)
    # Off by default: switching chats (row Invoke) brings LINE to the foreground.
    read_opens_chat: bool = False
    switch_main_chat: bool = False
    # On by default since plan/020 (the user can turn it off): pop a chat that is not open out
    # into its own window (row Invoke + the header's "open in separate window" Button). This
    # brings LINE to the front once per chat, only while the user is idle.
    auto_popout: bool = True
    # Human-only (not in UPDATABLE_KEYS): after auto_popout brings LINE to the front, give the
    # foreground back to the window the user was using (best effort, research/foreground.md).
    # On by default: it only acts after an auto_popout jump (plan/009).
    hand_back_focus: bool = True
    # Human-only (not in UPDATABLE_KEYS): a Scheduled message the agent creates waits for the
    # user's approval in the settings app before it can be sent (plan/010).
    approve_scheduled: bool = True
    # Human-only (not in UPDATABLE_KEYS): the MCP server starts the settings tray app.
    start_tray: bool = True
    # Human-only (not in UPDATABLE_KEYS): text size of the settings app.
    font_size: Literal["small", "medium", "large", "xlarge"] = "medium"
    # Human-only (not in UPDATABLE_KEYS): redact likely secrets in message text and previews
    # before they reach the agent (plan/016). Saved only while off (READ_ONLY_KEYS, plan/021).
    redact_messages: bool = True
    chats: list[ChatRule] = Field(default_factory=list)
    # Filled by the server when an agent widens permissions; a human deletes
    # entries to acknowledge them. Agents cannot edit this list.
    agent_changes_to_review: list[str] = Field(default_factory=list)

    @field_validator("chats")
    @classmethod
    def _unique_names(cls, chats: list[ChatRule]) -> list[ChatRule]:
        names = [c.name for c in chats]
        if len(names) != len(set(names)):
            raise ValueError("duplicate chat names")
        return chats

    def rule(self, name: str) -> ChatRule | None:
        return next((c for c in self.chats if c.name == name), None)


# Keys an agent may change via update_settings (dotted for nested).
UPDATABLE_KEYS: tuple[str, ...] = (
    "send_enabled",
    "dry_run_default",
    "message_prefix",
    "max_length",
    "rate_limit.min_interval_sec",
    "rate_limit.per_hour",
    "read_opens_chat",
    "switch_main_chat",
    "auto_popout",
)


# Keys written only while they differ from their default: the file stays readable by servers
# whose Settings (extra="forbid") predate the key (AGENTS.md "Mixed versions", plan/014).
# Servers older than the key's release report `config_invalid` once it is written.
READ_ONLY_KEYS: tuple[str, ...] = ("redact_messages",)


def dump(settings: Settings) -> dict:
    """What `config.json` holds for `settings`: without the keys that older servers do not know
    while they are at their default (READ_ONLY_KEYS, `ChatRule.attachments`)."""
    data = settings.model_dump()
    for key in READ_ONLY_KEYS:
        if data[key] == Settings.model_fields[key].default:
            del data[key]
    for chat in data["chats"]:
        if not chat["attachments"]:
            del chat["attachments"]
    return data


def default_config_path() -> Path:
    env = os.environ.get(ENV_CONFIG)
    if env:
        return Path(env)
    return paths.root() / "config.json"


def _hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class ConfigStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or default_config_path()
        self.last_seen_hash: str | None = None  # last hash we loaded or wrote

    def load(self) -> tuple[Settings, str, bool]:
        """Return (settings, file_hash, changed_externally_since_last_seen)."""
        if not self.path.exists():
            self._write(Settings())
        data = self.path.read_bytes()
        digest = _hash(data)
        try:
            settings = Settings.model_validate(json.loads(data.decode("utf-8-sig")))
        except (ValidationError, json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise LineError("config_invalid", _describe_invalid(exc)) from None
        external = self.last_seen_hash is not None and digest != self.last_seen_hash
        self.last_seen_hash = digest
        return settings, digest, external

    def save(self, settings: Settings, expected_hash: str) -> None:
        current = _hash(self.path.read_bytes()) if self.path.exists() else None
        if current is not None and current != expected_hash:
            raise LineError("config_changed_externally")
        self._write(settings)

    def _write(self, settings: Settings) -> None:
        data = (json.dumps(dump(settings), ensure_ascii=False, indent=2) + "\n").encode()
        # Before replace: readers never see our own write as external.
        atomic_write(self.path, data, before_replace=lambda: self._seen(data))
        self._seen(data)

    def _seen(self, data: bytes) -> None:
        self.last_seen_hash = _hash(data)


def atomic_write(path: Path, data: bytes, before_replace: Callable[[], None] | None = None) -> None:
    """Write `data` to a temp file next to `path`, then replace `path` with it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.stem}-", suffix=".tmp")
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    if before_replace is not None:
        before_replace()
    for attempt in range(5):  # an editor may briefly hold the file
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if attempt == 4:
                os.unlink(tmp)
                raise
            time.sleep(0.1 * (attempt + 1))


def _describe_invalid(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        keys = sorted({".".join(str(p) for p in e["loc"]) for e in exc.errors()})
        return "invalid keys: " + ", ".join(keys)
    return "not valid JSON"


def apply_updates(settings: Settings, changes: dict) -> Settings:
    """Apply agent-requested changes (closed key set). Raises invalid_setting."""
    flat = _flatten(changes)
    unknown = sorted(k for k in flat if k not in UPDATABLE_KEYS)
    if unknown:
        raise LineError(
            "invalid_setting",
            f"unknown or protected keys: {', '.join(unknown)}; allowed: {', '.join(UPDATABLE_KEYS)}",
        )
    data = settings.model_dump()
    for key, value in flat.items():
        target = data
        *parents, leaf = key.split(".")
        for p in parents:
            target = target[p]
        target[leaf] = value
    try:
        return Settings.model_validate(data)
    except ValidationError as exc:
        raise LineError("invalid_setting", _describe_invalid(exc)) from None


def _flatten(d: dict, prefix: str = "") -> dict:
    out: dict = {}
    for k, v in d.items():
        key = f"{prefix}{k}"
        if isinstance(v, dict):
            out.update(_flatten(v, key + "."))
        else:
            out[key] = v
    return out


def _permissions(chat: dict | None) -> dict | None:
    """A dumped `ChatRule` without its name (None: the chat is not on the allowlist)."""
    return None if chat is None else {k: v for k, v in chat.items() if k != "name"}


def diff(before: Settings, after: Settings) -> dict[str, dict]:
    """Flat before/after diff of two Settings (chats keyed by name)."""
    b, a = before.model_dump(), after.model_dump()
    out: dict[str, dict] = {}
    for key in sorted(
        set(_flatten({k: v for k, v in b.items() if k != "chats"}))
        | set(_flatten({k: v for k, v in a.items() if k != "chats"}))
    ):
        bv, av = _flatten(b).get(key), _flatten(a).get(key)
        if bv != av:
            out[key] = {"before": bv, "after": av}
    bc = {c["name"]: c for c in b["chats"]}
    ac = {c["name"]: c for c in a["chats"]}
    for name in sorted(set(bc) | set(ac)):
        if bc.get(name) != ac.get(name):
            out[f"chats[{name}]"] = {
                "before": _permissions(bc.get(name)),
                "after": _permissions(ac.get(name)),
            }
    return out
