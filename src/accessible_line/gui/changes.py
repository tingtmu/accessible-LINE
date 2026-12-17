"""Review entries in plain language (plan/007).

`agent_changes_to_review` holds strings the server writes as
`<ISO time> agent (<tool>): <change>`, `<change>` coming from `policy.widening_changes`.
Each one is rendered from the string tables; an entry that does not parse (an older or a
hand-edited one) is shown as it is. Never raises. Chat names shown here are the allowlist
names already in config.json; no other text from LINE is involved."""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import datetime

from .strings import t

_ENTRY = re.compile(r"(?P<stamp>\S+) agent \([^)]*\): (?P<change>.+)", re.S)
_CHAT = re.compile(r"chats\[(?P<name>.+)\] (?P<perm>read|send|group) granted", re.S)
_FLAG = re.compile(r"(?P<key>send_enabled|read_opens_chat|switch_main_chat|auto_popout) enabled")
_NUM = re.compile(
    r"(?P<key>max_length|rate_limit\.per_hour|rate_limit\.min_interval_sec) (?:raised|lowered)"
    r"(?: \((?P<was>[0-9.eE+-]+|inf) -> (?P<now>[0-9.eE+-]+|inf)\))?"
)
_NUM_KEYS = {
    "max_length": "max_length",
    "rate_limit.per_hour": "per_hour",
    "rate_limit.min_interval_sec": "min_interval",
}
PREFIX_SHOWN = 40  # characters of the message prefix shown in the dialog
# Control characters (incl. line breaks) and bidi overrides: agent-written names and
# prefixes must not be able to fake extra lines or reorder text in the approval view.
_UNSAFE = re.compile("[\x00-\x1f\x7f-\x9f\u2028\u2029\u202a-\u202e\u2066-\u2069]")


def _clean(text: str) -> str:
    return _UNSAFE.sub("\u23ce", text)


def describe(entry: str, prefix: str = "", tr: Callable[..., str] = t) -> str:
    """One review entry as a sentence plus its local time. `prefix`: the current
    message_prefix, shown for a prefix change."""
    m = _ENTRY.fullmatch(entry)
    if m is None:
        return _clean(entry)
    text = _change(m["change"], prefix, tr)
    if text is None:
        return _clean(entry)
    when = _local_time(m["stamp"])
    return tr("chg_with_time", text=text, time=when) if when else text


def _change(change: str, prefix: str, tr: Callable[..., str]) -> str | None:
    if m := _CHAT.fullmatch(change):
        return tr(f"chg_chat_{m['perm']}", name=_clean(m["name"]))
    if m := _FLAG.fullmatch(change):
        return tr(f"chg_{m['key']}")
    if m := _NUM.fullmatch(change):
        key = _NUM_KEYS[m["key"]]
        if m["was"] is None:
            return tr(f"chg_{key}")
        return tr(f"chg_{key}_values", was=m["was"], now=m["now"])
    if change == "message_prefix changed":
        prefix = _clean(prefix)
        shown = prefix if len(prefix) <= PREFIX_SHOWN else prefix[:PREFIX_SHOWN] + "…"
        return tr("chg_prefix", now=shown) if prefix else tr("chg_prefix_empty")
    if change == "dry_run_default disabled":
        return tr("chg_dry_run_default")
    return None


def _local_time(stamp: str) -> str:
    try:
        return datetime.fromisoformat(stamp).astimezone().strftime("%Y-%m-%d %H:%M")
    except (ValueError, OverflowError, OSError):
        return ""
