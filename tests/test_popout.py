"""Opt-in auto pop-out (plan/006): row Invoke + the header's pop-out Button."""

from __future__ import annotations

import threading

import pytest

from accessible_line.errors import LineError
from accessible_line.policy import widening_changes
from tests.fakes import LINE_PID, PREV_HWND, FakeLine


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


def test_send_pops_out_and_sends_in_one_call(fake: FakeLine) -> None:
    out = fake.ui().send("Keep Memo", "hi", False, threading.Event(), allow_popout=True)
    assert out == {"status": "sent", "source": "popped_out_now"}
    assert fake.popped == ["Keep Memo"] and fake.sent == [("Keep Memo", "hi")]
    assert fake.fg_pid == LINE_PID and fake.handed_back == []  # no hand-back without opt-in


def test_send_not_popped_out_while_user_busy_in_line(fake: FakeLine, monkeypatch) -> None:
    monkeypatch.setattr("accessible_line.line_ui.IDLE_WAIT", 0.2)
    fake.fg_pid, fake.idle_ms = LINE_PID, 200  # the user is using LINE right now
    with pytest.raises(LineError) as exc:
        fake.ui().send("Keep Memo", "hi", False, threading.Event(), allow_popout=True)
    assert exc.value.code == "line_in_use"
    assert fake.popped == [] and fake.invoked == []


def test_send_after_popout_waits_out_a_busy_user(fake: FakeLine, monkeypatch) -> None:
    monkeypatch.setattr("accessible_line.line_ui.IDLE_WAIT", 0.3)
    orig = fake.pop_out

    def pop_out_while_user_moves_mouse(title: str) -> None:
        orig(title)
        fake.idle_ms = 100

    fake.pop_out = pop_out_while_user_moves_mouse
    with pytest.raises(LineError) as exc:
        fake.ui().send("Keep Memo", "hi", False, threading.Event(), allow_popout=True)
    assert exc.value.code == "line_in_use"
    assert fake.popped == ["Keep Memo"] and fake.poster.log == []  # nothing typed


def test_hand_back_focus_after_popout(fake: FakeLine) -> None:
    out = fake.ui(hand_back_focus=True).send(
        "Keep Memo", "hi", False, threading.Event(), allow_popout=True
    )
    assert out["status"] == "sent"
    assert fake.handed_back == [PREV_HWND] and fake.fg_pid != LINE_PID


def test_no_hand_back_after_user_input(fake: FakeLine) -> None:
    orig = fake.pop_out

    def user_clicks(title: str) -> None:
        orig(title)
        fake.idle_ms = 50  # the user is using the mouse right now

    fake.pop_out = user_clicks
    fake.ui(hand_back_focus=True).read("Keep Memo", 5, allow_switch=False, allow_popout=True)
    assert fake.handed_back == []


def test_hand_back_failure_is_ignored(fake: FakeLine) -> None:
    fake.hand_back_works = False
    out = fake.ui(hand_back_focus=True).read("Keep Memo", 5, False, allow_popout=True)
    assert out["source"] == "popped_out_now" and fake.handed_back == [PREV_HWND]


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
    assert names["Family"] == {"name": "Family", "group": True, "members": 4, "popped_out": True}
    assert names["Keep Memo"] == {
        "name": "Keep Memo",
        "group": False,
        "members": None,
        "popped_out": False,
    }
    assert all("dinner" not in str(p) and "plans" not in str(p) for p in picked)  # no previews
    assert fake.invoked == [] and fake.fg_pid != LINE_PID


def test_row_candidate() -> None:
    from accessible_line.parsing import row_candidate

    assert row_candidate("Family, 3, 4 people, Mom, dinner, December 7, 2026") == ("Family", 4)
    assert row_candidate("Team, 1 person, hi, December 7, 2026") == ("Team", 1)
    assert row_candidate("Keep Memo, hi, December 1, 2026") == ("Keep Memo", None)
    assert row_candidate("群組, 5人, 你好, 2026年12月10日") == ("群組", 5)
    assert row_candidate("Solo") == ("Solo", None)
    # A token right after the unread count counts (a preview "3人" there is the documented
    # residual); later segments are preview text and never do.
    assert row_candidate("Bob, 2, 3人, December 1, 2026") == ("Bob", 3)
    assert row_candidate("Bob, 2, hi, 3人, December 1, 2026") == ("Bob", None)
    assert row_candidate("Bob, hi, 3 people, December 1, 2026") == ("Bob", None)


def test_member_count() -> None:
    from accessible_line.parsing import member_count

    assert member_count("4 people") == 4
    assert member_count("1 person") == 1
    assert member_count("12 members") == 12
    assert member_count("5人") == 5
    assert member_count("成員 7") == 7
    assert member_count("hello 3") is None
    assert member_count("") is None
    assert member_count(None) is None


def test_hand_back_also_when_the_window_never_comes(fake: FakeLine, monkeypatch) -> None:
    monkeypatch.setattr("accessible_line.line_ui.HAND_BACK_WAIT", 0.1)
    fake.popout_works = False
    with pytest.raises(LineError) as exc:
        fake.ui(hand_back_focus=True).read("Keep Memo", 5, False, allow_popout=True)
    assert exc.value.code == "popout_failed" and fake.handed_back == [PREV_HWND]


def test_live_set_foreground_falls_back_to_one_zero_move(monkeypatch) -> None:
    from accessible_line import focusback, winapi

    calls: list[str] = []

    class U32:
        def __init__(self, answers):
            self.answers = list(answers)

        def SetForegroundWindow(self, hwnd):
            calls.append("set")
            return self.answers.pop(0)

    monkeypatch.setattr(focusback, "zero_mouse_move", lambda: calls.append("zero") or True)
    monkeypatch.setattr(winapi, "_user32", U32([True]))
    assert winapi.LiveDesktop().set_foreground(5) and calls == ["set"]  # no input needed
    calls.clear()
    monkeypatch.setattr(winapi, "_user32", U32([False, True]))
    assert winapi.LiveDesktop().set_foreground(5) and calls == ["set", "zero", "set"]
    calls.clear()
    monkeypatch.setattr(winapi, "_user32", U32([False, False]))
    assert not winapi.LiveDesktop().set_foreground(5) and calls == ["set", "zero", "set"]
