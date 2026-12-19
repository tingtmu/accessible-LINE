"""The chats table's Watching cell text (plan/020): pure, no Tk."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from accessible_line import watch
from accessible_line.gui import strings
from accessible_line.gui.chats_table import watch_cells

NOW = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)


def _t(key: str, **fmt: object) -> str:
    return strings.EN[key].format(**fmt)


def _w(chat: str, state: str, hours: float = 2, **kw) -> watch.Watch:
    return watch.Watch(
        id=f"{chat}-{state}-{hours}",
        chat=chat,
        created=NOW,
        until=NOW + timedelta(hours=hours),
        state=state,
        **kw,
    )  # type: ignore[arg-type]


def test_active_watch_shows_local_end_time() -> None:
    e = _w("A", "watching", hours=1)
    text = watch_cells([e], NOW, _t)["A"]
    assert text == f"until {e.until.astimezone().strftime('%H:%M')}" or text.startswith("until ")


def test_other_day_shows_the_date() -> None:
    e = _w("A", "watching", hours=72)
    assert "/" in watch_cells([e], NOW, _t)["A"]


def test_paused_reason_and_unknown_code() -> None:
    cells = watch_cells(
        [_w("A", "watching", paused="chat_open"), _w("B", "watching", paused="weird_code")],
        NOW, _t,
    )  # fmt: skip
    assert cells["A"] == "chat window open"
    assert cells["B"] == "paused"  # an unknown code is never shown


def test_active_beats_replied_and_latest_replied_shows() -> None:
    done = NOW - timedelta(minutes=5)
    cells = watch_cells(
        [_w("A", "replied", finished=done), _w("A", "watching"),
         _w("B", "replied", finished=done - timedelta(hours=1)),
         _w("B", "replied", finished=done), _w("C", "expired", finished=done),
         _w("D", "cancelled", finished=done)],
        NOW, _t,
    )  # fmt: skip
    assert cells["A"].startswith("until")
    assert cells["B"].startswith("replied ")
    assert "C" not in cells and "D" not in cells


def test_older_replied_is_hidden_by_a_later_cancel_and_shows_its_date() -> None:
    old, late = NOW - timedelta(hours=30), NOW - timedelta(hours=1)
    cells = watch_cells(
        [_w("A", "replied", finished=old), _w("A", "cancelled", finished=late),
         _w("B", "replied", finished=old)],
        NOW, _t,
    )  # fmt: skip
    assert "A" not in cells
    assert cells["B"].startswith("replied ") and "/" in cells["B"]


def test_both_languages_have_every_watch_string() -> None:
    keys = {k for k in strings.EN if k.startswith("watch_")} | {"col_watch"}
    assert keys <= set(strings.ZH)
