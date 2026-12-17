"""Opt-in auto pop-out (plan/006): row Invoke + the header's pop-out Button."""

from __future__ import annotations

import threading

import pytest

from accessible_line.errors import LineError
from accessible_line.policy import widening_changes
from tests.fakes import LINE_PID, FakeLine


@pytest.fixture
def fake() -> FakeLine:
    f = FakeLine()
    f.invoke_brings_front = True
    return f


def test_read_pops_out_and_reads(fake: FakeLine) -> None:
    out = fake.ui().read("Keep Memo", 5, allow_switch=False, allow_popout=True)
    assert out["source"] == "popped_out_now"
    assert out["messages"][-1]["untrusted_text"] == "second, line"
    assert fake.popped == ["Keep Memo"]
    assert fake.calls == 0


def test_read_without_opt_in_never_pops_out(fake: FakeLine) -> None:
    with pytest.raises(LineError) as exc:
        fake.ui().read("Keep Memo", 5, allow_switch=False)
    assert exc.value.code == "switch_disabled"
    assert fake.popped == [] and fake.invoked == []


def test_send_pops_out_then_asks_for_retry(fake: FakeLine) -> None:
    ui = fake.ui()
    with pytest.raises(LineError) as exc:
        ui.send("Keep Memo", "hi", False, threading.Event(), allow_popout=True)
    assert exc.value.code == "popped_out_retry"
    assert fake.popped == ["Keep Memo"]
    assert fake.sent == [] and fake.poster.log == []  # nothing typed
    fake.fg_pid = 999  # the user switched away
    out = ui.send("Keep Memo", "hi", False, threading.Event(), allow_popout=True)
    assert out["source"] == "popped_out_window" and fake.sent == [("Keep Memo", "hi")]


def test_send_refused_while_line_in_front(fake: FakeLine) -> None:
    fake.fg_pid = LINE_PID
    with pytest.raises(LineError) as exc:
        fake.ui().send("Keep Memo", "hi", False, threading.Event(), allow_popout=True)
    assert exc.value.code == "line_in_use"
    assert fake.popped == [] and fake.invoked == []


def test_open_in_main_is_used_without_popout(fake: FakeLine) -> None:
    fake.open_chat = "Keep Memo"
    out = fake.ui().read("Keep Memo", 5, allow_switch=False, allow_popout=True)
    assert out["source"] == "main_window"
    assert fake.invoked == [] and fake.popped == [] and fake.fg_pid != LINE_PID


def test_group_open_in_main_is_still_popped_out(fake: FakeLine) -> None:
    fake.groups["Family"] = "4 people"
    fake.open_chat = "Family"
    out = fake.ui().read("Family", 5, allow_switch=False, group=True, allow_popout=True)
    assert out["source"] == "popped_out_now" and fake.invoked == []


def test_read_waits_for_late_message_view(fake: FakeLine, monkeypatch) -> None:
    from accessible_line import line_ui

    real = line_ui.message_names
    calls = {"n": 0}

    def late(panel):
        calls["n"] += 1
        if calls["n"] <= 2:
            raise LineError("ui_not_recognized")
        return real(panel)

    monkeypatch.setattr(line_ui, "message_names", late)
    out = fake.ui().read("Keep Memo", 5, allow_switch=False, allow_popout=True)
    assert out["count"] == 2


def test_group_pops_out(fake: FakeLine) -> None:
    fake.groups["Family"] = "4 people"
    out = fake.ui().read("Family", 5, allow_switch=False, group=True, allow_popout=True)
    assert out["source"] == "popped_out_now" and fake.popped == ["Family"]


@pytest.mark.parametrize(("iconic", "visible", "code"), [(True, True, "line_minimized"),
                                                         (False, False, "line_hidden")])  # fmt: skip
def test_minimized_or_hidden_is_refused(fake: FakeLine, iconic, visible, code) -> None:
    fake.iconic, fake.visible = iconic, visible
    with pytest.raises(LineError) as exc:
        fake.ui().read("Keep Memo", 5, allow_switch=False, allow_popout=True)
    assert exc.value.code == code
    assert fake.invoked == []


def test_unknown_button_name_fails_closed(fake: FakeLine, monkeypatch) -> None:
    monkeypatch.setattr("accessible_line.parsing.POPOUT_BUTTON_NAMES", frozenset({"x"}))
    with pytest.raises(LineError) as exc:
        fake.ui().read("Keep Memo", 5, allow_switch=False, allow_popout=True)
    assert exc.value.code == "ui_not_recognized"
    assert fake.calls == 0 and fake.popped == []


def test_window_never_appears(fake: FakeLine) -> None:
    fake.popout_works = False
    with pytest.raises(LineError) as exc:
        fake.ui().read("Keep Memo", 5, allow_switch=False, allow_popout=True)
    assert exc.value.code == "popout_failed"


def test_not_visible_chat(fake: FakeLine) -> None:
    with pytest.raises(LineError) as exc:
        fake.ui().read("Nobody", 5, allow_switch=False, allow_popout=True)
    assert exc.value.code == "not_visible"


def test_enabling_auto_popout_is_widening() -> None:
    assert widening_changes({"auto_popout": {"before": False, "after": True}})
    assert not widening_changes({"auto_popout": {"before": True, "after": False}})


def test_pickable_chats_names_only(fake: FakeLine) -> None:
    fake.groups["Family"] = "4 people"
    fake.popped.append("Family")
    picked = fake.ui().pickable_chats()
    names = {p["name"]: p for p in picked}
    assert names["Family"] == {"name": "Family", "group": True, "popped_out": True}
    assert names["Keep Memo"] == {"name": "Keep Memo", "group": False, "popped_out": False}
    assert all("dinner" not in str(p) and "plans" not in str(p) for p in picked)  # no previews
    assert fake.invoked == [] and fake.fg_pid != LINE_PID


def test_row_candidate() -> None:
    from accessible_line.parsing import row_candidate

    assert row_candidate("Family, 3, 4 people, Mom, dinner, December 7, 2026") == ("Family", True)
    assert row_candidate("Keep Memo, hi, December 1, 2026") == ("Keep Memo", False)
    assert row_candidate("群組, 5人, 你好, 2026年12月10日") == ("群組", True)
