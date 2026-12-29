"""Typed tool results: the MCP output contract (plan/013).

Every tool but `view_attachment` returns one of the `*Result` models below, so the SDK publishes an
`outputSchema` and returns `structuredContent` next to the same JSON as text. The producers (`line_ui.py`,
`sending.py`, `compat.py`, `server.py`) build these models directly.

Rules for `Result` models:
- `None` means unknown / not applicable. Every nullable field defaults to `None` (never
  required), and JSON output omits `None` values, so results stay valid for the schema.
- Field order is the order of keys on the wire.
- Error codes are plain `str` (see `errors.py`), so adding a code changes no schema.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    SerializationInfo,
    SerializerFunctionWrapHandler,
    model_serializer,
)

from .config import Settings

Source = Literal["main_window", "main_window_switched", "popped_out_window", "popped_out_now"]
Coverage = Literal["covered", "history_start", "limit_reached", "not_reached"]
SendStatus = Literal["sent", "unconfirmed"]
ScheduleWarning = Literal["send_disabled", "pending_review", "tray_starting", "tray_not_running"]


class Result(BaseModel):
    """Base of every tool result and its parts: immutable, no unknown keys, and JSON output
    without `None` values (Python-mode dumps keep them)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    @model_serializer(mode="wrap")
    def _drop_none(
        self, handler: SerializerFunctionWrapHandler, info: SerializationInfo
    ) -> dict[str, Any]:
        data = handler(self)
        if not info.mode_is_json():
            return data
        return {k: v for k, v in data.items() if v is not None}


# -- messages -----------------------------------------------------------------


class Message(Result):
    untrusted_text: str
    time: str | None = None
    date: str | None = None
    read: bool | None = None  # True: an own message LINE marks as read
    media: Literal["photo", "video", "file", "other"] | None = None  # a placeholder, no content
    # Only in a chat whose Attachments the agent may view (plan/030): 1 is the newest one.
    attachment_number: int | None = None


class MessagesRead(Result):
    chat_name: str
    source: Source
    count: int
    messages: list[Message]
    scrolled: bool = False
    reached_top: bool = False
    # True: read without dates while the chat was not at its bottom (plan/031); else absent
    may_miss_newest: bool | None = None
    # Only with a date filter (plan/029):
    coverage: Coverage | None = None  # how much of the range was loaded and returned
    oldest_loaded: str | None = None  # YYYY-MM-DD of the oldest dated message loaded
    undated: int | None = None  # left out: date unknown, may be in the range; absent: none


class ReadMessagesResult(MessagesRead):
    note: str


class SearchHit(Result):
    message: Message
    before: list[Message]  # oldest first
    after: list[Message]


class MessagesFound(Result):
    chat_name: str
    source: Source
    count: int
    total_hits: int  # LINE's own counter
    hits: list[SearchHit]  # newest first
    # Only when there is something to say (plan/032):
    not_located: int | None = None  # hits whose message could not be told
    stopped_early: bool | None = None  # older hits were not looked at (time, or the user)
    chat_not_restored: bool | None = None  # the search bar or an old place is left in LINE


class SearchMessagesResult(MessagesFound):
    note: str


class AttachmentInfo(Result):
    """The text part of a `view_attachment` result; the image is a second content block. Sent
    without `structuredContent`: with both, each agent drops a different one
    (research/mcp-image-results.md)."""

    chat_name: str
    attachment_number: int
    kind: Literal["photo", "video", "sticker"]
    untrusted_text: str
    time: str | None = None
    date: str | None = None
    width: int
    height: int
    clipped: bool  # the row is taller than the window: only a part is in the image
    scrolled: bool
    note: str


# -- chats ----------------------------------------------------------------------


class ChatPermissions(Result):
    read: bool
    send: bool
    group: bool
    attachments: bool


class ChatState(Result):
    """An allowlisted Chat as LINE shows it. `unread` absent: no badge (or not visible)."""

    name: str
    popped_out: bool
    open_in_main: bool
    list_status: Literal["visible", "ambiguous", "not_visible"]
    unread: int | None = None
    untrusted_preview: str | None = None


class AllowedChat(ChatState):
    permissions: ChatPermissions


class ChatListResult(Result):
    chats: list[AllowedChat]
    note: str


# -- LINE state -------------------------------------------------------------------


class VersionSupport(Result):
    version: str | None = None
    support: Literal["supported", "untested", "unknown"]
    tested_series: str
    warning: str | None = None


class LineState(Result):
    """Flat on purpose (no union at the schema root): `state` is an error code when LINE is not
    running; `error` is set when the state could not be read."""

    running: bool | None = None
    state: str | None = None
    main_window: Literal["ok", "hidden", "minimized", "unrecognized"] | None = None
    popped_out_chat_windows: int | None = None
    version: str | None = None
    support: Literal["supported", "untested", "unknown"] | None = None
    tested_series: str | None = None
    warning: str | None = None
    error: str | None = None


# -- sending ------------------------------------------------------------------------


class SendResult(Result):
    chat_name: str
    dry_run: bool
    policy_allows: bool | None = None  # dry run only
    status: SendStatus | None = None  # real send only
    source: Source | None = None  # real send only
    length: int
    final_text: str | None = None  # dry run only


class ReadyToSend(Result):
    ready: bool
    blockers: list[str]
    will_pop_out: bool | None = None  # only true: auto_popout will open the chat


# -- status ---------------------------------------------------------------------------


class ConfigChange(Result):
    ts: str
    actor: str | None = None
    tool: str | None = None


class StatusResult(Result):
    server_version: str
    config_path: str
    audit_log_path: str
    send_message_available: bool
    local_time: str
    utc_offset: str
    settings: Settings | None = None
    sends_blocked_by_review: bool | None = None
    next_send_allowed_in_sec: int | None = None
    settings_error: str | None = None
    last_config_change: ConfigChange | None = None
    sends_last_hour: int
    line: LineState
    ready_to_send: dict[str, ReadyToSend] | None = None
    # A 2.5.x config is back in %APPDATA% (an older server still runs somewhere, plan/022).
    config_warning: Literal["legacy_config_present"] | None = None


# -- scheduled messages ------------------------------------------------------------------


class ScheduledView(Result):
    id: str
    chat_name: str
    state: str
    send_at: str
    window_minutes: int
    attempts: int
    last_code: str | None = None
    text: str | None = None  # only while waiting
    length: int | None = None  # only while waiting


class ScheduleCreated(ScheduledView):
    send_at_utc: str
    warnings: list[ScheduleWarning]
    local_time: str
    utc_offset: str


class ScheduledList(Result):
    scheduled: list[ScheduledView]
    local_time: str
    utc_offset: str


class CancelResult(Result):
    id: str
    state: Literal["cancelled"]


# -- watches ----------------------------------------------------------------------------------


class WatchView(Result):
    """No message text and no sender, ever: a watch only says that something new arrived."""

    id: str
    chat_name: str
    state: Literal["watching", "replied", "expired", "cancelled"]
    until: str
    paused: str | None = None  # the last code that kept the tray from reading the chat list
    last_checked: str | None = None


class WatchCreated(WatchView):
    warnings: list[str]
    local_time: str
    utc_offset: str


class WatchList(Result):
    watches: list[WatchView]
    watcher_running: bool
    warnings: list[str]
    local_time: str
    utc_offset: str


class WatchCancelled(Result):
    id: str
    state: Literal["watching", "replied", "expired", "cancelled"]


# -- settings changes -----------------------------------------------------------------------


class DiffEntry(BaseModel):
    """Not a `Result`: `null` is meaningful here (a chat added or removed)."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    before: Any = None
    after: Any = None


class SettingsChange(Result):
    warning: str | None = None
    changed: bool
    diff: dict[str, DiffEntry] | None = None
    settings: Settings
