"""Scrolling a popped-out chat for older messages (plan/008): posted wheel, then back."""

from __future__ import annotations

from datetime import date

import pytest

from accessible_line import dates, line_ui, sending, server
from accessible_line.errors import LineError
from accessible_line.nodes import DictNode
from tests.fakes import LINE_PID, MAIN_HWND, FakeLine


def memo_with_history(older: int) -> FakeLine:
    fake = FakeLine()
    fake.popped = ["Keep Memo"]
    fake.chats["Keep Memo"] = [f"memo {i}, 9:{i % 60:02d} PM" for i in range(12)]
    fake.older["Keep Memo"] = [f"old {i}, 8:{i % 60:02d} PM" for i in range(older)]
    return fake


def read(fake: FakeLine, limit: int) -> dict:
    return fake.ui().read("Keep Memo", limit, allow_switch=False)


@pytest.fixture(autouse=True)
def short_load_wait(monkeypatch):
    monkeypatch.setattr(line_ui, "LOAD_WAIT", 0.5)


def test_scrolls_up_for_more_and_back_down():
    fake = memo_with_history(30)
    out = read(fake, 20)
    assert out.count == 20 and out.scrolled and not out.reached_top
    assert out.messages[-1].untrusted_text == "memo 11"  # newest stays last
    assert fake.scroll["Keep Memo"] == 0  # back at the bottom


def test_reached_top_returns_all():
    fake = memo_with_history(6)
    out = read(fake, 100)
    assert out.count == 18 and out.scrolled and out.reached_top
    assert out.messages[0].untrusted_text == "old 0"
    assert fake.scroll["Keep Memo"] == 0


def test_enough_loaded_does_not_scroll():
    fake = memo_with_history(30)
    out = read(fake, 5)
    assert out.count == 5 and not out.scrolled and "wheel" not in fake.poster.log


def test_user_scrolled_up_is_left_alone():
    fake = memo_with_history(30)
    fake.scroll["Keep Memo"] = 1  # the user is reading something older
    out = read(fake, 20)
    assert out.count == 12 and not out.scrolled and "wheel" not in fake.poster.log
    assert fake.scroll["Keep Memo"] == 1


def jumped() -> FakeLine:
    """The user jumped to an old message: LINE's list holds a slice without the newest ones."""
    fake = memo_with_history(0)
    fake.chats["Keep Memo"] = [f"slice {i}, 7:{i:02d} PM" for i in range(12)]
    fake.scroll["Keep Memo"] = 4
    return fake


@pytest.mark.parametrize("limit", [5, 12, 100])
def test_read_after_a_jump_says_the_newest_may_be_missing(limit):
    fake = jumped()
    out = read(fake, limit)
    assert out.may_miss_newest is True and out.count == min(limit, 12) and not out.scrolled
    assert fake.scroll["Keep Memo"] == 4 and "wheel" not in fake.poster.log  # their place is kept


OTHER_APP = 4242


@pytest.mark.parametrize("where", ["popped", "main"])
def test_a_covered_chat_is_brought_to_its_bottom_first(where):
    fake = jumped()
    fake.root_at = OTHER_APP
    if where == "main":
        fake.popped, fake.open_chat = [], "Keep Memo"
    out = read(fake, 5)
    assert out.may_miss_newest is None and fake.scroll["Keep Memo"] == 0
    assert out.messages[-1].untrusted_text == read(fake, 1).messages[0].untrusted_text


@pytest.mark.parametrize("dated", [False, True])
def test_a_covered_chat_waits_for_newer_messages_to_load(dated):
    fake = jumped()
    fake.root_at = OTHER_APP
    fake.chats["Keep Memo"].insert(0, "December 9, 2026")
    fake.newer["Keep Memo"] = [f"newer {i}, 9:{i:02d} PM" for i in range(12)]
    fake.newer_lag = 3  # until then the end of the slice looks like the bottom
    out = read_days(fake, "2026-12-09", "2026-12-09", limit=5) if dated else read(fake, 5)
    assert out.messages[-1].untrusted_text == "newer 11" and out.may_miss_newest is None


def test_a_covered_main_window_that_switches_chats_is_left_alone(monkeypatch):
    monkeypatch.setattr(line_ui, "SCROLL_BURST", 1)
    fake = jumped()
    fake.root_at = OTHER_APP
    fake.popped, fake.open_chat = [], "Keep Memo"
    wheel = fake.poster.wheel

    def switch(*a):
        wheel(*a)
        fake.open_chat = "Family"

    fake.poster.wheel = switch
    fake.ui().read("Keep Memo", 5, allow_switch=False)
    assert fake.poster.log.count("wheel") == 1


@pytest.mark.parametrize("why", ["line_in_front", "line_window_on_top", "nothing_there"])
def test_a_chat_the_user_may_see_is_not_moved(why):
    fake = jumped()
    fake.root_at = {"line_in_front": OTHER_APP, "line_window_on_top": MAIN_HWND}.get(why, 0)
    if why == "line_in_front":
        fake.fg_pid = LINE_PID
    assert read(fake, 5).may_miss_newest is True
    assert fake.scroll["Keep Memo"] == 4 and "wheel" not in fake.poster.log


def test_a_covered_chat_that_comes_into_view_stops_moving(monkeypatch):
    monkeypatch.setattr(line_ui, "SCROLL_BURST", 1)
    fake = jumped()
    fake.root_at = OTHER_APP
    wheel = fake.poster.wheel

    def uncover(*a):
        wheel(*a)
        fake.root_at = 10

    fake.poster.wheel = uncover
    assert read(fake, 5).may_miss_newest is True
    assert fake.scroll["Keep Memo"] == 3


def test_a_covered_chat_that_does_not_reach_the_bottom_is_marked():
    fake = jumped()
    fake.root_at = OTHER_APP
    fake.poster.wheel = lambda *_a: None
    assert read(fake, 5).may_miss_newest is True


def test_read_after_a_jump_in_the_main_window_and_a_new_window():
    fake = jumped()
    fake.popped, fake.open_chat = [], "Keep Memo"
    out = read(fake, 5)
    assert out.source == "main_window" and out.may_miss_newest is True
    fake = jumped()
    fake.popped = []
    out = fake.ui().read("Keep Memo", 5, allow_switch=False, allow_popout=True)
    assert out.source == "popped_out_now" and out.may_miss_newest is True


def test_read_at_the_bottom_or_of_an_empty_chat_is_not_marked():
    fake = memo_with_history(30)
    assert read(fake, 5).may_miss_newest is None
    climbed = read(fake, 20)
    assert climbed.scrolled and climbed.may_miss_newest is None
    fake = memo_with_history(0)
    fake.chats["Keep Memo"] = []
    assert read(fake, 5).may_miss_newest is None


@pytest.mark.parametrize(("before", "after"), [(4, 0), (0, 4)])
def test_the_user_moves_the_list_while_it_is_read(monkeypatch, before, after):
    """The names may come from the old slice: the bottom must hold before and after the read."""
    fake = jumped()
    fake.scroll["Keep Memo"] = before
    orig = line_ui.message_names

    def moves(panel):
        names = orig(panel)
        fake.scroll["Keep Memo"] = after
        return names

    monkeypatch.setattr(line_ui, "message_names", moves)
    assert read(fake, 5).may_miss_newest is True
    fake.scroll["Keep Memo"] = before
    assert read_days(fake, "2026-12-01").coverage == "not_reached"


def test_read_of_a_list_without_layout_is_marked(monkeypatch):
    fake = memo_with_history(0)
    monkeypatch.setattr("tests.fakes.LIST_RECT", (0, 0, 0, 0))
    assert read(fake, 5).may_miss_newest is True


def test_other_line_window_under_the_list_is_not_scrolled():
    fake = memo_with_history(30)
    fake.root_at = MAIN_HWND  # LINE's main window covers the list centre
    out = read(fake, 20)
    assert not out.scrolled and "wheel" not in fake.poster.log


def test_covered_by_another_app_still_scrolls():
    fake = memo_with_history(30)
    fake.root_at = 4242  # not a LINE window: Qt still routes the wheel to the chat window
    assert read(fake, 20).scrolled


def test_user_busy_in_line_skips_scrolling():
    fake = memo_with_history(30)
    fake.fg_pid, fake.idle_ms = LINE_PID, 100
    out = read(fake, 20)
    assert out.count == 12 and not out.scrolled and "wheel" not in fake.poster.log


def test_main_window_scrolls_too():  # plan/018: posted wheel works on the main window
    fake = memo_with_history(30)
    fake.popped, fake.open_chat = [], "Keep Memo"
    out = read(fake, 20)
    assert out.source == "main_window" and out.count == 20 and out.scrolled
    assert fake.scroll["Keep Memo"] == 0


def test_main_window_switched_by_the_user_mid_scroll_returns_what_was_read():
    fake = memo_with_history(30)
    fake.popped, fake.open_chat = [], "Keep Memo"
    fake.chats["Family"] = [f"fam {i}, 7:{i:02d} PM" for i in range(40)]
    orig = fake.poster.wheel

    def user_clicks_family(hwnd: int, x: int, y: int, notches: int) -> None:
        orig(hwnd, x, y, notches)
        fake.open_chat = "Family"

    fake.poster.wheel = user_clicks_family
    out = read(fake, 20)
    assert out.source == "main_window" and out.count == 12  # only what was loaded before
    assert all(m.untrusted_text.startswith("memo") for m in out.messages)
    assert fake.scroll.get("Family", 0) == 0  # never scrolled the chat the user opened


def test_user_holding_a_key_mid_scroll_is_not_fought():
    fake = memo_with_history(300)
    fake.fg_pid = LINE_PID
    polls = {"n": 0}

    def user_arrives() -> None:
        polls["n"] += 1
        if polls["n"] == 4:
            fake.input_time += 1
            fake.keys_held = True  # e.g. the user drags in LINE

    fake.on_input_poll = user_arrives
    out = read(fake, 200)
    assert out.scrolled and out.count < 200
    assert fake.scroll["Keep Memo"] > 0  # not scrolled back under the user's hands


def test_error_mid_scroll_still_scrolls_back(monkeypatch):
    fake = memo_with_history(30)
    real = line_ui.parsing.parse_messages
    calls = {"n": 0}

    def flaky(items):
        calls["n"] += 1
        if "wheel" in fake.poster.log:
            raise RuntimeError("boom")
        return real(items)

    monkeypatch.setattr(line_ui.parsing, "parse_messages", flaky)
    with pytest.raises(RuntimeError):
        read(fake, 20)
    assert fake.scroll["Keep Memo"] == 0


def test_wheel_failure_is_not_swallowed():
    fake = memo_with_history(30)

    def broken(*_a):
        raise OSError("PostMessage failed")

    fake.poster.wheel = broken
    with pytest.raises(OSError):
        read(fake, 20)


def test_missing_list_is_unrecognized():
    with pytest.raises(LineError):
        line_ui._message_list(DictNode("Group"))


def test_mouse_move_mid_scroll_still_scrolls_back():
    fake = memo_with_history(300)
    fake.fg_pid = LINE_PID
    polls = {"n": 0}

    def mouse_moves() -> None:
        polls["n"] += 1
        if polls["n"] == 4:
            fake.input_time += 1  # a mouse move: no key held

    fake.on_input_poll = mouse_moves
    out = read(fake, 200)
    assert out.scrolled and fake.scroll["Keep Memo"] == 0


def test_live_wheel_encoding(monkeypatch):
    from accessible_line import postinput

    posted = []

    class U32:
        def GetWindowRect(self, hwnd, rc):
            r = rc._obj
            r.left, r.top, r.right, r.bottom = -1920, -50, 0, 1000
            return True

        def PostMessageW(self, *args):
            posted.append(args)
            return True

    poster = postinput.LivePoster.__new__(postinput.LivePoster)
    poster._u32 = U32()
    poster.wheel(5, -100, -10, -2)
    assert len(posted) == 2
    _, msg, wparam, lparam = posted[0]
    assert msg == 0x020A and wparam == 0xFF88 << 16
    assert lparam == ((-10 & 0xFFFF) << 16) | (-100 & 0xFFFF)
    with pytest.raises(OSError):
        poster.wheel(5, 10, 10, 1)  # outside the window


def test_main_window_user_click_mid_scroll_discards_a_final_read():
    """The user clicks another chat with LINE in front: input arrives while the header still
    names the old chat and the list already holds the new one. Nothing new is read."""
    fake = memo_with_history(30)
    fake.popped, fake.open_chat = [], "Keep Memo"
    fake.fg_pid = LINE_PID
    orig = fake.poster.wheel

    def click(hwnd: int, x: int, y: int, notches: int) -> None:
        orig(hwnd, x, y, notches)
        fake.input_time += 1  # the guard sees new input
        fake.older["Keep Memo"] = [f"fam {i}, 7:{i:02d} PM" for i in range(30)]

    fake.poster.wheel = click
    out = read(fake, 20)
    assert out.count == 12 and all(m.untrusted_text.startswith("memo") for m in out.messages)


# -- by date (plan/029) -------------------------------------------------------


def by_day(per_day: int = 10, loaded_days: int = 2) -> FakeLine:
    """December 1 to 9, `per_day` messages each; only the last `loaded_days` are loaded."""
    fake = FakeLine()
    fake.popped = ["Keep Memo"]
    items = []
    for d in range(1, 10):
        items.append(f"December {d}, 2026")
        items += [f"d{d} m{i}, 9:{i:02d} AM" for i in range(per_day)]
    cut = len(items) - loaded_days * (per_day + 1)
    fake.older["Keep Memo"], fake.chats["Keep Memo"] = items[:cut], items[cut:]
    return fake


def read_days(fake: FakeLine, since=None, until=None, limit=300, **kw):
    days = dates.parse_range(since, until, date(2026, 12, 20))
    return fake.ui().read("Keep Memo", limit, allow_switch=False, days=days, **kw)


def test_dated_read_scrolls_to_since_and_stops():
    fake = by_day()
    out = read_days(fake, "2026-12-05", "2026-12-05")
    assert [m.date for m in out.messages] == ["December 5, 2026"] * 10
    assert out.coverage == "covered" and out.scrolled and not out.reached_top
    assert out.undated is None
    assert fake.older["Keep Memo"], "stopped before the start of the chat"
    assert fake.scroll["Keep Memo"] == 0


def test_dated_read_within_the_loaded_messages_does_not_scroll():
    fake = by_day()
    out = read_days(fake, "2026-12-09", "2026-12-09")
    assert out.count == 10 and out.coverage == "covered" and not out.scrolled
    assert out.oldest_loaded == "2026-12-08" and "wheel" not in fake.poster.log


def test_dated_read_stops_once_limit_messages_match():
    fake = by_day()
    out = read_days(fake, "2026-12-01", "2026-12-07", limit=3)
    assert [m.untrusted_text for m in out.messages] == ["d7 m7", "d7 m8", "d7 m9"]
    assert out.coverage == "limit_reached" and len(fake.older["Keep Memo"]) > 50


def test_dated_read_before_the_history():
    out = read_days(by_day(per_day=2), "2026-11-01", "2026-11-02")
    assert out.count == 0 and out.coverage == "history_start" and out.reached_top
    assert out.oldest_loaded == "2026-12-01"


def test_dated_read_out_of_time_says_not_reached(monkeypatch):
    monkeypatch.setattr(line_ui, "SCROLL_UP_BY", 0.3)
    fake = by_day()
    out = read_days(fake, "2026-12-01", "2026-12-01")
    assert out.count == 0 and out.coverage == "not_reached" and out.scrolled
    assert out.oldest_loaded and out.oldest_loaded > "2026-12-01"
    assert fake.scroll["Keep Memo"] == 0


def test_dated_read_when_the_user_scrolled_up():
    fake = by_day()
    fake.scroll["Keep Memo"] = 1
    today = read_days(fake, "2026-12-09")  # newer messages may not be loaded
    assert today.coverage == "not_reached" and today.count == 10 and not today.scrolled
    assert today.may_miss_newest is None  # `coverage` says it
    past = read_days(fake, "2026-12-09", "2026-12-09")
    assert past.coverage == "not_reached"
    fake.chats["Keep Memo"] = fake.older["Keep Memo"] + fake.chats["Keep Memo"]
    assert read_days(fake, "2026-12-05", "2026-12-06").coverage == "covered"
    assert fake.scroll["Keep Memo"] == 1 and "wheel" not in fake.poster.log


def test_dated_read_while_the_user_is_busy_in_line():
    fake = by_day()
    fake.fg_pid, fake.idle_ms = LINE_PID, 100
    out = read_days(fake, "2026-12-05", "2026-12-05")
    assert (out.count, out.coverage, out.scrolled) == (0, "not_reached", False)


def test_dated_read_thrown_away_at_the_top_does_not_claim_the_top():
    fake = by_day(per_day=1)
    fake.older["Keep Memo"] = []
    fake.fg_pid = LINE_PID
    orig = fake.poster.wheel

    def moves(hwnd: int, x: int, y: int, notches: int) -> None:
        orig(hwnd, x, y, notches)
        fake.input_time += 1

    fake.poster.wheel = moves
    out = read_days(fake, "2026-12-01", "2026-12-01")
    assert out.coverage == "not_reached" and out.scrolled and not out.reached_top


def test_dated_read_after_a_pop_out_and_in_the_main_window():
    fake = by_day()
    fake.popped = []
    out = read_days(fake, "2026-12-05", "2026-12-05", allow_popout=True)
    assert out.source == "popped_out_now" and out.count == 10 and out.coverage == "covered"
    fake = by_day()
    fake.popped, fake.open_chat = [], "Keep Memo"
    out = read_days(fake, "2026-12-05", "2026-12-05")
    assert out.source == "main_window" and out.count == 10 and out.coverage == "covered"


def test_dated_read_of_a_list_without_layout_proves_nothing(monkeypatch):
    fake = by_day()
    monkeypatch.setattr("tests.fakes.LIST_RECT", (0, 0, 0, 0))
    out = read_days(fake, "2026-12-09")
    assert out.coverage == "not_reached" and not out.scrolled


def test_dated_read_is_redacted():
    fake = by_day()
    fake.chats["Keep Memo"].append("card " + "4" + "1" * 15 + ", 9:30 AM")
    out = read_days(fake, "2026-12-09", "2026-12-09")
    assert out.messages[-1].untrusted_text == "card [REDACTED:card_number]"


def test_new_window_stability_ignores_the_filter(monkeypatch):
    """Two empty filtered reads of a list that is still loading are not "stable"."""
    fake = by_day()
    fake.popped = []
    full = fake.chats["Keep Memo"]
    fake.chats["Keep Memo"] = ["December 1, 2026", "loading, 9:00 AM"]
    real, calls = line_ui.message_names, {"n": 0}

    def loading(panel):
        calls["n"] += 1
        if calls["n"] == 2:
            fake.chats["Keep Memo"] = ["December 1, 2026", "loading, 9:00 AM", "more, 9:01 AM"]
        if calls["n"] == 3:
            fake.chats["Keep Memo"] = full
        return real(panel)

    monkeypatch.setattr(line_ui, "message_names", loading)
    out = read_days(fake, "2026-12-09", "2026-12-09", allow_popout=True)
    assert out.count == 10 and calls["n"] >= 3


def test_undated_calls_carry_no_date_fields():
    out = read(memo_with_history(30), 20)
    assert out.coverage is None and out.oldest_loaded is None and out.undated is None


def test_the_time_budget_fits_the_read_timeout():
    last_step = 2.5  # the wait for growth at the top (grow_wait 2 s) and one more read
    way_back = line_ui.SCROLL_BACK_BY - line_ui.SCROLL_UP_BY - last_step
    assert way_back >= line_ui.SCROLL_BUDGET * 0.55  # back took half as long as the climb
    assert sending.LINE_WAIT + line_ui.SCROLL_BACK_BY < server.READ_TIMEOUT
