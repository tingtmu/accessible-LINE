"""Opt-in auto pop-out (plan/006): row Invoke + the header's pop-out Button."""

from __future__ import annotations

import threading

import pytest

from accessible_line import line_ui
from accessible_line.errors import LineError
from accessible_line.policy import widening_changes
from tests.fakes import LINE_PID, MAIN_HWND, PREV_HWND, FakeLine


@pytest.fixture
def fake() -> FakeLine:
    f = FakeLine()
    f.invoke_brings_front = True
    return f


def test_read_pops_out_and_reads(fake: FakeLine) -> None:
    out = fake.ui().read("Keep Memo", 5, allow_switch=False, allow_popout=True)
    assert out.source == "popped_out_now"
    assert out.messages[-1].untrusted_text == "second, line"
    assert fake.popped == ["Keep Memo"]
    assert fake.calls == 0


def test_read_without_opt_in_never_pops_out(fake: FakeLine) -> None:
    with pytest.raises(LineError) as exc:
        fake.ui().read("Keep Memo", 5, allow_switch=False)
    assert exc.value.code == "switch_disabled"
    assert fake.popped == [] and fake.invoked == []


def test_send_pops_out_and_sends_in_one_call(fake: FakeLine) -> None:
    out = fake.ui().send("Keep Memo", "hi", False, threading.Event(), allow_popout=True)
    assert out == ("sent", "popped_out_now")
    assert fake.popped == ["Keep Memo"] and fake.sent == [("Keep Memo", "hi")]
    assert fake.fg_pid == LINE_PID and fake.handed_back == []  # no hand-back without opt-in


def test_send_not_popped_out_while_user_busy_in_line(fake: FakeLine, monkeypatch) -> None:
    monkeypatch.setattr("accessible_line.line_ui.IDLE_WAIT", 0.2)
    fake.fg_pid, fake.idle_ms = LINE_PID, 200  # the user is using LINE right now
    with pytest.raises(LineError) as exc:
        fake.ui().send("Keep Memo", "hi", False, threading.Event(), allow_popout=True)
    assert exc.value.code == "line_in_use"
    assert fake.popped == [] and fake.invoked == []


@pytest.mark.parametrize("busy", ["idle_ms", "keys_held"])
def test_read_not_popped_out_while_user_types_elsewhere(fake: FakeLine, monkeypatch, busy) -> None:
    monkeypatch.setattr("accessible_line.line_ui.IDLE_WAIT", 0.2)
    assert fake.fg_pid != LINE_PID  # another app is in front, LINE in the background
    if busy == "idle_ms":
        fake.idle_ms = 200
    else:
        fake.keys_held = True
    with pytest.raises(LineError) as exc:
        fake.ui().read("Keep Memo", 5, allow_switch=False, allow_popout=True)
    assert exc.value.code == "line_in_use"
    assert fake.popped == [] and fake.invoked == [] and fake.fg_pid != LINE_PID


def test_send_not_popped_out_while_user_types_elsewhere(fake: FakeLine, monkeypatch) -> None:
    monkeypatch.setattr("accessible_line.line_ui.IDLE_WAIT", 0.2)
    fake.idle_ms = 200
    with pytest.raises(LineError) as exc:
        fake.ui().send("Keep Memo", "hi", False, threading.Event(), allow_popout=True)
    assert exc.value.code == "line_in_use"
    assert fake.popped == [] and fake.invoked == [] and fake.sent == []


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
    assert out[0] == "sent"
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
    assert out.source == "popped_out_now" and fake.handed_back == [PREV_HWND]


def test_open_in_main_is_used_without_popout(fake: FakeLine) -> None:
    fake.open_chat = "Keep Memo"
    out = fake.ui().read("Keep Memo", 5, allow_switch=False, allow_popout=True)
    assert out.source == "main_window"
    assert fake.invoked == [] and fake.popped == [] and fake.fg_pid != LINE_PID


def test_group_open_in_main_is_still_popped_out(fake: FakeLine) -> None:
    fake.groups["Family"] = "4 people"
    fake.open_chat = "Family"
    out = fake.ui().read("Family", 5, allow_switch=False, group=True, allow_popout=True)
    assert out.source == "popped_out_now" and fake.invoked == []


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
    assert out.count == 2


def test_group_pops_out(fake: FakeLine) -> None:
    fake.groups["Family"] = "4 people"
    out = fake.ui().read("Family", 5, allow_switch=False, group=True, allow_popout=True)
    assert out.source == "popped_out_now" and fake.popped == ["Family"]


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


# z-order after the hand-back (plan/018): LINE's windows that jumped go back below the window
# that was above LINE before the pop-out.
OTHER = 555  # some other app's window, between the user's window and LINE


def _pop(fake: FakeLine) -> None:
    fake.ui(hand_back_focus=True).read("Keep Memo", 5, False, allow_popout=True)


def test_restack_puts_jumped_line_windows_back_below_the_anchor(fake: FakeLine) -> None:
    fake.z = [PREV_HWND, OTHER, MAIN_HWND]
    _pop(fake)
    assert fake.z == [PREV_HWND, OTHER, 10, MAIN_HWND]  # order of LINE's windows kept
    assert fake.handed_back == [PREV_HWND]


def test_no_restack_when_line_was_right_below_the_users_window(fake: FakeLine) -> None:
    _pop(fake)  # default z-order: PREV, MAIN
    assert fake.placed == [] and fake.handed_back == [PREV_HWND]


def test_no_restack_without_hand_back(fake: FakeLine) -> None:
    fake.z = [PREV_HWND, OTHER, MAIN_HWND]
    fake.ui().read("Keep Memo", 5, False, allow_popout=True)
    assert fake.placed == []
    fake.hand_back_works = False
    fake.popped.clear()
    _pop(fake)
    assert fake.placed == []


def test_topmost_anchor_is_never_used(fake: FakeLine) -> None:
    fake.z = [PREV_HWND, OTHER, MAIN_HWND]
    fake.topmost = {OTHER}
    _pop(fake)
    assert fake.placed == []


def test_pinned_line_window_is_never_moved(fake: FakeLine) -> None:
    fake.z = [PREV_HWND, OTHER, MAIN_HWND]
    fake.topmost = {MAIN_HWND}  # LINE's "Pin" (always on top)
    _pop(fake)
    assert [h for h, _ in fake.placed] == [10]


def test_hidden_or_minimized_window_is_not_an_anchor(fake: FakeLine) -> None:
    hidden = 556
    fake.z = [PREV_HWND, OTHER, hidden, MAIN_HWND]
    fake.unusable = {hidden}
    _pop(fake)
    assert fake.placed and all(after == OTHER for _, after in fake.placed)


def test_no_restack_when_anchor_is_gone(fake: FakeLine) -> None:
    fake.z = [PREV_HWND, OTHER, MAIN_HWND]
    orig = fake.pop_out

    def pop_and_close_other(title: str) -> None:
        orig(title)
        fake.z.remove(OTHER)

    fake.pop_out = pop_and_close_other
    _pop(fake)
    assert fake.placed == []


# Search box fallback (plan/018): a chat not in the shown list is found by typing its name
# into the chat list's search box with posted input, then cleared.
HIDDEN = "Old Friend"


@pytest.fixture(autouse=True)
def _no_search_left_over():
    line_ui._search_left.clear()
    yield
    line_ui._search_left.clear()


@pytest.fixture
def offlist(fake: FakeLine) -> FakeLine:
    fake.chats[HIDDEN] = ["December 2, 2026", "long ago, 9:00 AM"]
    fake.offlist = [f"{HIDDEN}, long ago, December 2, 2026"]
    return fake


def test_search_finds_a_chat_not_in_the_list_and_clears(offlist: FakeLine) -> None:
    out = offlist.ui().read(HIDDEN, 5, False, allow_popout=True)
    assert out.source == "popped_out_now" and offlist.popped == [HIDDEN]
    assert offlist.search == "" and offlist.stray == ""


def test_search_never_touches_the_users_own_search(offlist: FakeLine) -> None:
    offlist.search = "fam"
    with pytest.raises(LineError) as exc:
        offlist.ui().read(HIDDEN, 5, False, allow_popout=True)
    assert exc.value.code == "not_visible"
    assert offlist.search == "fam" and offlist.poster.log == []


def test_search_that_does_not_filter_is_not_visible(offlist: FakeLine) -> None:
    offlist.search_works = False
    with pytest.raises(LineError) as exc:
        offlist.ui().read(HIDDEN, 5, False, allow_popout=True)
    assert exc.value.code == "not_visible" and offlist.popped == []


def test_search_waits_for_a_busy_user_in_line(offlist: FakeLine, monkeypatch) -> None:
    monkeypatch.setattr("accessible_line.line_ui.IDLE_WAIT", 0.2)
    offlist.fg_pid, offlist.idle_ms = LINE_PID, 200
    with pytest.raises(LineError) as exc:
        offlist.ui().read(HIDDEN, 5, False, allow_popout=True)
    assert exc.value.code == "line_in_use" and offlist.search == ""


def test_search_left_over_is_cleared_by_the_next_call(offlist: FakeLine) -> None:
    ui = offlist.ui()
    orig = offlist.poster.backspace
    offlist.poster.backspace = lambda hwnd, count: None  # the clear does not take
    ui.read(HIDDEN, 5, False, allow_popout=True)
    assert offlist.search == HIDDEN
    offlist.poster.backspace = orig
    with pytest.raises(LineError):
        ui.read("Nobody", 5, False, allow_popout=True)
    assert offlist.search == ""


def test_search_probe_that_misses_the_box_is_taken_out_of_the_draft(offlist: FakeLine) -> None:
    offlist.open_chat = "Family"  # a chat is open in the main window, with the user's draft
    offlist.inputs["Family"], offlist.focus = "see you", "Family"
    offlist.poster.caret = len("see you")
    offlist.search_works = False  # the click does not move focus to the search box
    with pytest.raises(LineError) as exc:
        offlist.ui().read(HIDDEN, 5, False, allow_popout=True)
    assert exc.value.code == "not_visible"
    assert offlist.inputs["Family"] == "see you" and offlist.search == ""


def test_search_clear_never_types_into_a_chat_open_in_the_main_window(offlist: FakeLine) -> None:
    line_ui._search_left[MAIN_HWND] = "Keep"  # left over by an earlier call
    offlist.search = "Keep"
    offlist.open_chat = "Family"
    offlist.inputs["Family"], offlist.focus = "draft", "Family"
    offlist.ui().read("Keep Memo", 5, False, allow_popout=True)  # Keep Memo is in the list
    assert offlist.inputs["Family"] == "draft"
    assert offlist.search == ""  # cleared once the pop-out left the main window empty


def test_input_during_the_search_stops_before_the_row_invoke(offlist: FakeLine) -> None:
    """The search can take seconds: the idle gate is checked again right before the Invoke."""
    orig = offlist.poster.chars

    def user_types(hwnd: int, text: str) -> None:
        orig(hwnd, text)
        offlist.input_time += 1  # the user touched a key meanwhile (LINE is in the back)

    offlist.poster.chars = user_types
    with pytest.raises(LineError) as exc:
        offlist.ui().read(HIDDEN, 5, False, allow_popout=True)
    assert exc.value.code == "line_in_use"
    assert offlist.invoked == [] and offlist.popped == [] and offlist.search == ""


def test_input_before_the_popout_button_stops_it(fake: FakeLine) -> None:
    fake.groups["Family"] = "4 people"
    fake.open_chat = "Family"  # shown in main: no row Invoke, only the header button
    polls = {"n": 0}

    def user_arrives() -> None:
        polls["n"] += 1
        if polls["n"] == 2:  # after the gate's own reading
            fake.input_time += 1

    fake.on_input_poll = user_arrives
    with pytest.raises(LineError) as exc:
        fake.ui().read("Family", 5, allow_switch=False, group=True, allow_popout=True)
    assert exc.value.code == "line_in_use" and fake.popped == []


def test_minimized_line_is_reported_before_the_idle_wait(fake: FakeLine, monkeypatch) -> None:
    monkeypatch.setattr("accessible_line.line_ui.IDLE_WAIT", 30)  # would hang if waited
    fake.iconic = True
    fake.keys_held = True
    with pytest.raises(LineError) as exc:
        fake.ui().read("Keep Memo", 5, allow_switch=False, allow_popout=True)
    assert exc.value.code == "line_minimized"


def test_read_opens_chat_row_invoke_waits_for_an_idle_user(monkeypatch) -> None:
    monkeypatch.setattr("accessible_line.line_ui.IDLE_WAIT", 0.2)
    f = FakeLine()
    f.open_chat = "Keep Memo"
    f.idle_ms = 200
    with pytest.raises(LineError) as exc:
        f.ui().read("Family", 1, allow_switch=True)
    assert exc.value.code == "line_in_use" and f.invoked == []
