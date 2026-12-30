"""Allowlist checks and detection of permission-widening changes."""

from __future__ import annotations

import math
import re
import unicodedata
from datetime import datetime

from .config import ChatRule, Settings
from .errors import LineError

# Invisible format characters (category Cf: bidi controls, zero-width, soft hyphen...) can
# disguise what a message says. U+200D (zero-width joiner) stays allowed: emoji need it.
_ALLOWED_FORMAT = frozenset("\u200d")
MENTION_CHARS = "@\uff20"  # ASCII and full-width (CJK IMEs) at sign
# Zero-width marks that do not separate characters: skipped when looking at what is before "@".
# (Of Cf, only U+200D gets here: `final_text` refuses the rest.)
_INVISIBLE_CATEGORIES = ("Mn", "Me", "Cf")
# Every line break: LF, CR, VT, FF, NEL, LS, PS (Unicode's mandatory breaks); CRLF is one.
_LINE_BREAK = re.compile("\r\n|[\n\r\v\f\x85\u2028\u2029]")


# The start of a Review entry, before the change (`server._save_change` writes it).
_REVIEW_STAMP = re.compile(r"\S+ agent \([^)]*\): ")


def read_pending(settings: Settings, chat_name: str) -> bool:
    """True while a Read permission the agent granted for this chat awaits the Review (plan/034).
    The whole change must be equal: no other chat's name can imitate it."""
    return any(_grants_read(entry, chat_name) for entry in settings.agent_changes_to_review)


def _grants_read(entry: str, chat_name: str) -> bool:
    return _REVIEW_STAMP.sub("", entry, count=1) == _granted(chat_name, "read")


def drop_read_grants(entries: list[str], chat_names: set[str]) -> list[str]:
    """Review entries without the Read grants of chats the user just allowed to be read."""
    return [e for e in entries if not any(_grants_read(e, name) for name in chat_names)]


def may_read(settings: Settings, rule: ChatRule) -> bool:
    """The one rule for reading a chat: the Read permission, and the user knows about it."""
    return rule.read and not read_pending(settings, rule.name)


def require_read(settings: Settings, chat_name: str) -> ChatRule:
    rule = settings.rule(chat_name)
    if rule is None or not rule.read:
        raise LineError("not_allowed")
    if not may_read(settings, rule):
        raise LineError("read_pending_review")
    return rule


def require_attachments(settings: Settings, chat_name: str) -> ChatRule:
    """The Read permission first: a chat the agent may not read looks as it always did."""
    rule = require_read(settings, chat_name)
    if not rule.attachments:
        raise LineError("attachments_not_allowed")
    return rule


def require_send(settings: Settings, chat_name: str) -> None:
    rule = settings.rule(chat_name)
    if rule is None or not rule.send:
        raise LineError("not_allowed")
    if not settings.send_enabled:
        raise LineError("send_disabled")
    if settings.agent_changes_to_review:
        raise LineError("pending_review")


def normalize_breaks(text: str) -> str:
    """`text` with "\\n" as its only line break, and none at its start or end. So the typed text
    never ends with a break, and one LINE adds on Return can be told apart (plan/028)."""
    return _LINE_BREAK.sub("\n", text).strip("\n")


def final_text(settings: Settings, text: str) -> str:
    """The exact text to type: prefix + text, validated; "\\n" is its only line break."""
    if not text.strip():
        raise LineError("empty_message")
    if _LINE_BREAK.search(settings.message_prefix):
        raise LineError("invalid_text", "message_prefix")  # name the cause: it is a setting
    final = settings.message_prefix + normalize_breaks(text)
    for ch in final:
        if ch == "\n":
            continue
        cat = unicodedata.category(ch)
        bad_format = cat == "Cf" and ch not in _ALLOWED_FORMAT
        if cat in ("Cc", "Cs", "Zl", "Zp") or bad_format:
            raise LineError("invalid_text")
    if len(final) > settings.max_length:
        raise LineError("too_long", f"max_length {settings.max_length}")
    return final


def mention_trigger(final: str) -> bool:
    """True if an "@"/"＠" in `final` would open LINE's mention suggestions: one at the start
    of the input or a line, or after a space (Zs), ignoring zero-width marks in between. The line
    start is assumed, not probed (plan/028). The rest was observed live
    (2026-12-11, LINE 26.6, zh-TW UI, plan/005): the list opens there and not after a
    letter, CJK character or punctuation. Re-check on a LINE update or another UI language.
    `final_text` leaves "\\n" as the only line break."""
    for i, ch in enumerate(final):
        if ch not in MENTION_CHARS:
            continue
        j = i - 1
        while j >= 0 and unicodedata.category(final[j]) in _INVISIBLE_CATEGORIES:
            j -= 1
        if j < 0 or final[j] == "\n" or unicodedata.category(final[j]) == "Zs":
            return True
    return False


def require_no_mention(final: str, group: bool) -> None:
    """In a group, an "@" that opens LINE's mention suggestions could make Return pick an
    entry instead of sending: refuse. Also checked in `LineUi.send` as a second guard."""
    if group and mention_trigger(final):
        raise LineError("mention_text")


RATE_WINDOW_SEC = 3600  # per_hour's window; audit.CARRY_WINDOW must cover it


def send_wait_seconds(settings: Settings, send_times: list[datetime], now: datetime) -> int:
    """Seconds until the rate limit allows a send (0 = now). `send_times`: last hour's sends."""
    rl = settings.rate_limit
    waits = [0.0]
    recent = sorted(t for t in send_times if (now - t).total_seconds() < RATE_WINDOW_SEC)
    if len(recent) >= rl.per_hour:
        waits.append(RATE_WINDOW_SEC - (now - recent[-rl.per_hour]).total_seconds())
    if recent:
        waits.append(rl.min_interval_sec - (now - recent[-1]).total_seconds())
    return max(0, math.ceil(max(waits)))


def require_rate(settings: Settings, send_times: list[datetime], now: datetime) -> None:
    wait = send_wait_seconds(settings, send_times, now)
    if wait > 0:
        raise LineError("rate_limited", f"retry in {wait} s")


def _granted(chat_name: str, perm: str) -> str:
    """How `widening_changes` words a permission granted on a chat."""
    return f"chats[{chat_name}] {perm} granted"


def widening_changes(changes: dict[str, dict]) -> list[str]:
    """Human-readable list of diff entries that grant the agent more power."""
    out: list[str] = []
    for key, ch in changes.items():
        before, after = ch["before"], ch["after"]
        if key.startswith("chats["):
            b = before or {"read": False, "send": False, "group": False}
            a = after or {"read": False, "send": False, "group": False}
            for perm in ("read", "send", "group"):
                if a.get(perm) and not b.get(perm):
                    out.append(f"{key} {perm} granted")  # as `_granted`
        elif key in ("send_enabled", "read_opens_chat", "switch_main_chat", "auto_popout"):
            if after and not before:
                out.append(f"{key} enabled")
        elif key == "message_prefix":
            out.append("message_prefix changed")
        elif key == "redact_messages":
            if before and not after:
                out.append("redact_messages disabled")
        elif key == "dry_run_default":
            if before and not after:
                out.append("dry_run_default disabled")
        elif key in ("max_length", "rate_limit.per_hour"):
            if after > before:
                out.append(f"{key} raised ({_num(before)} -> {_num(after)})")
        elif key == "rate_limit.min_interval_sec":
            if after < before:
                out.append(f"{key} lowered ({_num(before)} -> {_num(after)})")
    return out


def _num(value: float) -> str:
    """5.0 -> "5", 0.5 -> "0.5": the settings app shows these values (gui/changes.py)."""
    return f"{value:g}"
