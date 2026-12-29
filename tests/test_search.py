"""Searching a chat with LINE's own search bar (plan/032)."""

from __future__ import annotations

import json

import pytest

from accessible_line import chat_search, line_ui, server
from accessible_line.audit import AuditLog
from accessible_line.config import ConfigStore
from accessible_line.errors import LineError
from accessible_line.schedule import ScheduleStore
from tests.fakes import LINE_PID, MAIN_HWND, SECRET_CHAT, FakeLine

MEMO = "Keep Memo"
NEVER = {"next", "open_result", "calendar", "close", "call"}


@pytest.fixture(autouse=True)
def short_waits(monkeypatch):
    monkeypatch.setattr(chat_search, "CLICK_WAITS", (0.06, 0.1, 0.1))
    monkeypatch.setattr(chat_search, "RESULT_WAIT", 0.1)
    monkeypatch.setattr(chat_search, "FIND_WAIT", 0.3)
    monkeypatch.setattr(chat_search, "SETTLE", 0)
    monkeypatch.setattr(chat_search, "LOOK_STEP", 0.01)
    monkeypatch.setattr(chat_search, "ESCAPE_WAIT", 0.1)
    monkeypatch.setattr(chat_search, "NEWEST_WAIT", 0.5)
    monkeypatch.setattr(chat_search, "RELEASE_WAIT", 0.5)
    monkeypatch.setattr(line_ui, "IDLE_WAIT", 0.2)


def memo(n: int = 60, **at: str) -> FakeLine:
    """Keep Memo popped out, `n` messages "text <i>"; `at` replaces some: m5="budget plan"."""
    fake = FakeLine()
    fake.popped = [MEMO]
    items = [f"text {i:03d}, 9:{i % 60:02d} PM" for i in range(n)]
    for key, text in at.items():
        items[int(key[1:])] = f"{text}, 8:00 PM"
    fake.chats[MEMO] = items
    return fake


def search(fake: FakeLine, keyword: str = "budget", limit: int = 5, context: int = 2, **kw):
    return chat_search.search(fake.ui(), MEMO, keyword, limit, context, **kw)


def texts(out) -> list[str]:
    return [h.message.untrusted_text for h in out.hits]


def code(fake: FakeLine, *a, **kw) -> str:
    with pytest.raises(LineError) as e:
        search(fake, *a, **kw)
    return e.value.code


def assert_restored(fake: FakeLine, last: str = "text 059, 9:59 PM") -> None:
    assert fake.bar_chat is None and fake.popped == [MEMO]
    assert fake.scroll.get(MEMO, 0) == 0 and fake.chats[MEMO][-1] == last
    assert not NEVER & set(fake.bar_clicks)
    assert fake.sent == [] and not fake.inputs.get(MEMO)


def test_hits_are_newest_first_with_context():
    fake = memo(m10="Budget one", m30="the budget two", m40="budget three")
    out = search(fake, limit=2)
    assert texts(out) == ["budget three", "the budget two"]
    assert (out.count, out.total_hits) == (2, 3)
    assert [m.untrusted_text for m in out.hits[0].before] == ["text 038", "text 039"]
    assert [m.untrusted_text for m in out.hits[0].after] == ["text 041", "text 042"]
    assert out.not_located is None and out.stopped_early is None and out.chat_not_restored is None
    assert_restored(fake)


def test_context_can_be_none_or_more():
    assert search(memo(m30="budget"), context=0).hits[0].before == []
    assert len(search(memo(m30="budget"), context=5).hits[0].after) == 5


def test_hits_near_the_bottom_are_told_by_their_text():
    fake = memo(m53="budget 1", m56="budget 2", m59="budget 3")
    assert texts(search(fake)) == ["budget 3", "budget 2", "budget 1"]
    assert_restored(fake, "budget 3, 8:00 PM")


def test_hits_near_the_top_are_told_by_their_text():
    assert texts(search(memo(m0="budget 1", m2="budget 2"))) == ["budget 2", "budget 1"]


def test_a_chat_that_fits_the_window():
    fake = memo(6, m0="budget 1", m5="budget 2")
    assert texts(search(fake)) == ["budget 2", "budget 1"]


def test_same_text_twice():
    out = search(memo(m30="budget", m31="budget"))
    assert out.count == 2
    assert out.hits[1].after[0].untrusted_text == "budget"
    assert out.hits[0].after[0].untrusted_text == "text 032"


def test_a_message_lines_search_misses_is_not_taken_for_the_hit():
    fake = memo(m30="budget old", m33="budget missed")
    fake.search_misses = {"budget missed, 8:00 PM"}
    assert texts(search(fake)) == ["budget old"]


def test_latin_words_match_from_their_start_also_near_the_bottom():
    fake = memo(m54="port one", m56="port two", m58="report ready")
    assert texts(search(fake, "port")) == ["port two", "port one"]


def test_a_senders_name_near_the_bottom_is_not_a_hit():
    fake = memo(m52="Budget Bob, the budget", m56="budget, please", m58="Budget Bob, hello")
    fake.groups[MEMO] = "3 people"
    fake.search_misses = {"Budget Bob, hello, 8:00 PM"}
    out = search(fake, group=True)
    assert texts(out) == ["budget, please", "Budget Bob, the budget"]


def test_an_old_hit_replaces_the_loaded_history_and_the_newest_come_back():
    fake = memo(60, m50="budget new")
    old = [f"old {i:03d}, 7:{i % 60:02d} PM" for i in range(80)]
    old[20] = "budget old, 7:20 PM"
    fake.older[MEMO] = old
    out = search(fake)
    assert texts(out) == ["budget new", "budget old"]
    assert out.hits[1].before[-1].untrusted_text == "old 019"
    assert out.chat_not_restored is None
    assert_restored(fake)


def test_the_way_back_goes_on_while_line_is_loading():
    fake = memo(60)
    fake.older[MEMO] = [f"old {i:03d}, 7:{i % 60:02d} PM" for i in range(60)]
    fake.older[MEMO][20] = "budget old, 7:20 PM"
    fake.newer_lag = fake.newer_lag_each = (
        1  # one stop of 0.2 s per part, longer than NEWEST_WAIT in all
    )
    assert search(fake).chat_not_restored is None
    assert_restored(fake)


def test_a_way_back_that_ends_early_is_reported():
    fake = memo(60)
    fake.older[MEMO] = [
        "budget old, 7:20 PM",
        *(f"old {i:03d}, 7:{i % 60:02d} PM" for i in range(60)),
    ]
    fake.newer_lag = 1000
    assert search(fake).chat_not_restored


def test_no_hit():
    fake = memo()
    out = search(fake)
    assert (out.count, out.total_hits, out.hits) == (0, 0, [])
    assert out.stopped_early is None
    assert_restored(fake)


def test_a_counter_in_an_unknown_form_is_not_no_hit():
    fake = memo(m30="budget")
    fake.counter_text = "999+"
    assert code(fake) == "ui_not_recognized"
    assert_restored(fake)


@pytest.mark.parametrize("state", ["scrolled", "bar", "other_window", "draft", "busy"])
def test_refused_before_anything_is_clicked(state):
    fake = memo(m30="budget")
    if state == "scrolled":
        fake.scroll[MEMO] = 5
    elif state == "bar":
        fake.bar_chat, fake.bar_text = MEMO, "mine"
    elif state == "other_window":
        fake.root_at = MAIN_HWND
    elif state == "draft":
        fake.inputs[MEMO] = "draft"
    else:
        fake.fg_pid, fake.idle_ms = LINE_PID, 0
    assert code(fake) == ("input_not_empty" if state == "draft" else "search_unavailable")
    assert fake.poster.log == [] and fake.bar_clicks == []
    assert fake.bar_text == ("mine" if state == "bar" else "")


def test_an_unknown_header_is_not_clicked():
    for name in ("", "Open in separate window", MEMO):
        fake = memo(m30="budget")
        fake.opener_name = name
        assert code(fake) == "ui_not_recognized"
        assert fake.bar_clicks == []


def test_a_first_character_in_the_message_box_is_taken_out():
    fake = memo(m30="budget")
    fake.bar_focuses = False
    fake.focus = MEMO
    assert code(fake) == "search_failed"
    assert fake.poster.log.count("enter") == 0
    assert_restored(fake)


def test_the_rest_in_the_message_box_is_taken_out():
    fake = memo(m30="budget")

    def lose_focus():
        fake.focus, fake.after_chars = MEMO, None

    fake.after_chars = lose_focus
    assert code(fake) == "search_failed"
    assert "enter" not in fake.poster.log
    assert_restored(fake)


def test_user_input_while_line_is_in_front_stops_and_restores():
    fake = memo(m10="budget 1", m30="budget 2", m40="budget 3")

    def take_over():
        if fake.bar_at == 2:
            fake.fg_pid, fake.input_time = LINE_PID, fake.input_time + 5

    fake.on_jump = take_over
    out = search(fake)
    assert texts(out) == ["budget 3"] and out.stopped_early
    assert_restored(fake)


def test_the_users_own_search_is_left_alone():
    fake = memo(m10="budget 1", m30="budget 2", m40="budget 3")

    def retype():
        if fake.bar_at == 2:
            fake.bar_text = "holiday"

    fake.on_jump = retype
    out = search(fake)
    assert out.stopped_early and out.chat_not_restored
    assert fake.bar_text == "holiday" and "escape" not in fake.poster.log


def test_a_bar_that_stays_open_is_reported_and_the_window_kept():
    fake = memo(m30="budget")
    fake.escape_works = False
    assert search(fake).chat_not_restored
    assert fake.poster.log.count("escape") == 2 and fake.popped == [MEMO]


def test_restored_also_after_an_unexpected_error(monkeypatch):
    fake = memo(m30="budget")

    def boom(*_a):
        raise RuntimeError

    monkeypatch.setattr(chat_search._Run, "_look", boom)
    with pytest.raises(RuntimeError):
        search(fake)
    assert_restored(fake)


def test_a_failed_search_that_cannot_be_undone_says_so():
    fake = memo(m30="budget")
    fake.counter_text, fake.escape_works = "999+", False
    assert code(fake) == "search_not_restored"


def test_a_short_click_in_line_does_not_stop_the_cleanup():
    fake = memo(m10="budget 1", m30="budget 2")
    polls = {"n": 0}

    def click():
        fake.fg_pid, fake.keys_held = LINE_PID, True
        fake.input_time += 5

    def release():
        polls["n"] += 1
        if polls["n"] > 6:
            fake.keys_held = False

    real = fake.windows
    fake.windows = lambda: (fake.keys_held and release()) or real()
    fake.on_jump = click
    with pytest.raises(LineError, match="line_in_use"):
        search(fake)
    assert_restored(fake)


def test_a_chat_named_like_the_button_can_be_searched():
    fake = memo()
    fake.popped, fake.chats["Search"] = ["Search"], ["budget, 9:00 PM"]
    assert chat_search.search(fake.ui(), "Search", "budget", 5, 2).count == 1


def test_time_runs_out(monkeypatch):
    monkeypatch.setattr(line_ui, "SCROLL_UP_BY", 0)
    out = search(memo(m10="budget 1", m30="budget 2"))
    assert texts(out) == ["budget 2"] and out.stopped_early


def test_the_main_window_is_never_searched():
    fake = memo(m30="budget")
    fake.popped, fake.open_chat = [], MEMO
    assert code(fake) == "chat_not_popped_out"
    out = search(fake, allow_popout=True)
    assert out.source == "popped_out_now" and out.count == 1


# -- redaction ------------------------------------------------------------------

SECRET = "password: hunter2xyz"


def test_text_and_context_are_redacted():
    out = search(memo(m30="budget", m31=SECRET))
    assert "hunter2xyz" not in out.model_dump_json()
    assert (
        "hunter2xyz" in search(memo(m30="budget", m31=SECRET), redact_text=False).model_dump_json()
    )
    assert texts(search(memo(m30=SECRET), "password"))[0].startswith("password: [REDACTED")


def test_a_hit_inside_a_secret_looks_like_no_hit():
    none = search(memo(), "hunter2")
    assert search(memo(m30=SECRET), "hunter2") == none
    assert search(memo(m30=SECRET), "hunter2", redact_text=False).count == 1


# -- tool -----------------------------------------------------------------------


@pytest.fixture
def env(tmp_path):
    fake = memo(m30="budget plan", m31="next")
    store = ConfigStore(tmp_path / "config.json")
    store.path.write_text(json.dumps({"chats": [{"name": MEMO}]}), encoding="utf-8")
    app = server.App(
        store,
        AuditLog(tmp_path / "audit.jsonl"),
        ui_call=lambda fn: fn(fake.ui()),
        schedule=ScheduleStore(tmp_path / "scheduled.json"),
    )
    server.set_app(app)
    yield app, fake
    server.set_app(None)


def test_tool_result_and_audit_without_the_keyword(env):
    app, _ = env
    out = server.search_messages(MEMO, "  budget ")
    assert out.count == 1 and "does NOT mean" in out.note
    log = app.audit.path.read_text(encoding="utf-8")
    assert '"search"' in log and "budget" not in log
    assert not app.reading.is_set()


def test_tool_refuses_other_chats_and_bad_keywords(env):
    _, fake = env
    with pytest.raises(server.ToolError, match="not_allowed"):
        server.search_messages(SECRET_CHAT, "plans")
    for bad in ("", "  ", "a\nb", "x" * 51, "a\u2028b"):
        with pytest.raises(server.ToolError, match="invalid_keyword"):
            server.search_messages(MEMO, bad)
    assert fake.poster.log == []


def test_reading_is_set_during_the_search_and_cleared_after_an_error(env, monkeypatch):
    app, _ = env
    seen = []

    def boom(*_a, **_k):
        seen.append(app.reading.is_set())
        raise LineError("search_failed")

    monkeypatch.setattr(chat_search, "search", boom)
    with pytest.raises(server.ToolError, match="search_failed"):
        server.search_messages(MEMO, "budget")
    assert seen == [True] and not app.reading.is_set()


def test_limits_are_capped(env):
    out = server.search_messages(MEMO, "text", limit=999, context=99)
    assert out.count == server.MAX_HITS and len(out.hits[3].before) == server.MAX_CONTEXT


def test_matching():
    assert chat_search.contains("a report", "rep") and not chat_search.contains("a report", "port")
    assert chat_search.contains("\u6e2c\u8a66\u8a0a\u606f", "\u8a66\u8a0a")
    assert chat_search.contains("the  BUDGET\nplan", "budget plan")
    assert chat_search.contains("\uff22udget", "budget")
    assert not chat_search.contains("bud", "budget")
