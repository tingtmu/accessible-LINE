"""The Scheduled messages window shows every line that will be sent (plan/028)."""

import tkinter as tk
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest

from accessible_line import schedule
from accessible_line.audit import AuditLog
from accessible_line.config import ConfigStore
from accessible_line.gui.scheduled_window import TEXT_MAX_LINES, ScheduledWindow
from accessible_line.gui.strings import t


def _walk(widget: tk.Misc) -> Iterator[tk.Misc]:
    for child in widget.winfo_children():
        yield child
        yield from _walk(child)


@pytest.fixture
def show(root, tmp_path):
    windows = []

    def _show(text: str, width: int = 640) -> tuple[tk.Text, bool, bool]:
        """(text box, its scrollbar is shown, a note with the line count is shown)."""
        store = schedule.ScheduleStore(tmp_path / "scheduled.json")
        now = datetime.now(UTC)
        due = now + timedelta(hours=1)
        store.update(lambda es: schedule.create((), "Keep Memo", text, due, 30, now, True))
        config = ConfigStore(tmp_path / "config.json")
        win = ScheduledWindow(root, store, config, AuditLog(tmp_path / "a.jsonl"), True, lambda: 0)
        windows.append(win)
        win.top.geometry(f"{width}x500")
        for _ in range(5):
            root.update()
        box = next(w for w in _walk(win.inner) if isinstance(w, tk.Text))
        lines = box.count("1.0", "end", "displaylines")[0]
        bar = any(w.winfo_class() == "TScrollbar" and w.winfo_manager() for w in _walk(win.inner))
        note = any(
            w.winfo_class() == "TLabel"
            and w.winfo_manager()
            and str(w.cget("text")) == t("sched_more", n=lines)
            for w in _walk(win.inner)
        )
        return box, bar, note

    yield _show
    for win in windows:
        win.top.destroy()


def test_every_line_of_a_short_message_is_visible(show):
    box, bar, note = show("one\ntwo\n\nfour\nfive\nsix\nseven\neight")
    assert int(box.cget("height")) == 8
    assert not bar and not note


@pytest.mark.parametrize("width", [560, 1100])
def test_wrapped_lines_are_counted(show, width):
    box, bar, _ = show("中" * 150, width)
    lines = box.count("1.0", "end", "displaylines")[0]
    assert lines > 1 and int(box.cget("height")) == lines and not bar


def test_a_longer_message_says_there_is_more(show):
    box, bar, note = show("Hello" + "\n" * 30 + "more")
    assert int(box.cget("height")) == TEXT_MAX_LINES
    assert bar and note
