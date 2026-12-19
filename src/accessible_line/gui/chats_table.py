"""The "Watching" cell text of the chats table (plan/020). Pure: no Tk, no `uiautomation`.

Per chat, an active watch wins; otherwise the latest final one shows (`replied` only: an
expired or cancelled watch leaves the cell empty). Times are shown in local time."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from datetime import datetime

from .. import watch

Tr = Callable[..., str]


def _local(dt: datetime) -> datetime:
    return dt.astimezone()


def _until(e: watch.Watch, now: datetime, t: Tr) -> str:
    end = _local(e.until)
    time = end.strftime("%H:%M")
    if end.date() == _local(now).date():
        return t("watch_until", time=time)
    return t("watch_until_day", date=f"{end.month}/{end.day}", time=time)


_PAUSE_KEYS = frozenset({"watch_paused_chat_open", "watch_paused_line_minimized"})


def _active_text(e: watch.Watch, now: datetime, t: Tr) -> str:
    if e.paused:
        key = f"watch_paused_{e.paused}"
        return t(key) if key in _PAUSE_KEYS else t("watch_paused")
    return _until(e, now, t)


def _replied_text(e: watch.Watch, now: datetime, t: Tr) -> str:
    assert e.finished is not None
    end = _local(e.finished)
    time = end.strftime("%H:%M")
    if end.date() == _local(now).date():
        return t("watch_replied", time=time)
    return t("watch_replied_day", date=f"{end.month}/{end.day}", time=time)


def watch_cells(entries: Iterable[watch.Watch], now: datetime, t: Tr) -> dict[str, str]:
    """Cell text by chat name; chats without a visible watch are absent."""
    active: dict[str, watch.Watch] = {}
    final: dict[str, watch.Watch] = {}  # the latest final entry per chat, whatever its state
    for e in entries:
        if e.state == "watching":
            if e.chat not in active or e.until > active[e.chat].until:
                active[e.chat] = e
        elif e.finished is not None:
            prev = final.get(e.chat)
            if prev is None or (prev.finished is not None and e.finished > prev.finished):
                final[e.chat] = e
    out = {chat: _active_text(e, now, t) for chat, e in active.items()}
    for chat, e in final.items():
        if chat not in out and e.state == "replied":  # a later cancel or expiry hides it
            out[chat] = _replied_text(e, now, t)
    return out
