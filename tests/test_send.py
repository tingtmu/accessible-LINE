import threading
from datetime import UTC, datetime, timedelta

import pytest

from accessible_line import policy
from accessible_line.config import Settings
from accessible_line.errors import LineError
from accessible_line.postinput import utf16_units
from tests.fakes import LINE_PID, SECRET_CHAT, FakeLine

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


def settings(**kw) -> Settings:
    base = {"send_enabled": True, "chats": [{"name": "Keep Memo", "send": True}]}
    return Settings.model_validate({**base, **kw})


def code_of(fn) -> str:
    with pytest.raises(LineError) as e:
        fn()
    return e.value.code


# -- policy -----------------------------------------------------------------------------


def test_require_send_order():
    assert code_of(lambda: policy.require_send(settings(), "Family")) == "not_allowed"
    s = settings(chats=[{"name": "Keep Memo", "send": False}])
    assert code_of(lambda: policy.require_send(s, "Keep Memo")) == "not_allowed"
    s = settings(send_enabled=False)
    assert code_of(lambda: policy.require_send(s, "Keep Memo")) == "send_disabled"
    s = settings(agent_changes_to_review=["x"])
    assert code_of(lambda: policy.require_send(s, "Keep Memo")) == "pending_review"
    policy.require_send(settings(), "Keep Memo")


@pytest.mark.parametrize(
    "text,code",
    [
        ("", "empty_message"),
        ("   ", "empty_message"),
        ("\n", "empty_message"),  # blank wins over line break
        ("\r\n", "empty_message"),
        ("a\tb", "invalid_text"),
        ("a\u202eb", "invalid_text"),  # bidi override
        ("a\u200bb", "invalid_text"),  # zero-width space
        ("a\ufeffb", "invalid_text"),  # BOM / zero-width no-break space
        ("a\x00b", "invalid_text"),
        ("a\ud800b", "invalid_text"),  # lone surrogate
    ],
)
def test_final_text_rejects(text, code):
    assert code_of(lambda: policy.final_text(settings(), text)) == code


@pytest.mark.parametrize(
    "text",
    [
        "a\nb",  # LF
        "a\r\nb",  # CRLF
        "a\rb",  # lone CR
        "hello\n",  # trailing LF (never stripped)
        "\nhello",  # leading LF
        "hello\r\n",
        "a\vb",  # vertical tab
        "a\fb",  # form feed
        "a\x85b",  # NEL
        "a\u2028b",  # line separator
        "a\u2029b",  # paragraph separator
    ],
)
def test_final_text_refuses_any_line_break(text):
    assert code_of(lambda: policy.final_text(settings(), text)) == "multiline_text"


def test_final_text_line_break_in_prefix_names_the_setting():
    with pytest.raises(LineError) as e:
        policy.final_text(settings(message_prefix="[bot]\n"), "hi")
    assert e.value.code == "multiline_text" and e.value.detail == "message_prefix"


def test_final_text_prefix_and_length():
    s = settings(message_prefix="[bot] ", max_length=11)
    assert policy.final_text(s, "hi 中文") == "[bot] hi 中文"
    assert code_of(lambda: policy.final_text(s, "hello!")) == "too_long"  # prefix counts
    # Emoji ZWJ sequences stay allowed.
    assert policy.final_text(settings(), "👨‍👩‍👧") == "👨‍👩‍👧"


def test_rate_limit():
    s = settings(rate_limit={"min_interval_sec": 5, "per_hour": 2})
    assert policy.send_wait_seconds(s, [], NOW) == 0
    assert policy.send_wait_seconds(s, [NOW - timedelta(seconds=2)], NOW) == 3
    times = [NOW - timedelta(minutes=50), NOW - timedelta(minutes=10)]
    assert policy.send_wait_seconds(s, times, NOW) == 600
    assert code_of(lambda: policy.require_rate(s, times, NOW)) == "rate_limited"
    old = [NOW - timedelta(hours=2)] * 5
    policy.require_rate(s, old, NOW)


def test_prefix_change_is_widening():
    out = policy.widening_changes({"message_prefix": {"before": "[bot] ", "after": ""}})
    assert out == ["message_prefix changed"]


def test_utf16_units_surrogates():
    assert utf16_units("a😀") == [0x61, 0xD83D, 0xDE00]


# -- LineUi.send ------------------------------------------------------------------------


def send(fake: FakeLine, text="hello 中文 😀", name="Keep Memo", allow_switch=True, abort=None):
    return fake.ui().send(name, text, allow_switch, abort or threading.Event())


def opened(chat="Keep Memo") -> FakeLine:
    fake = FakeLine()
    fake.open_chat = chat
    return fake


def test_send_happy_path():
    fake = opened()
    out = send(fake)
    assert out == {"status": "sent", "source": "main_window"}
    assert fake.sent == [("Keep Memo", "hello 中文 😀")]
    assert fake.inputs["Keep Memo"] == ""
    assert fake.stray == ""


def test_send_switches_to_chat():
    fake = opened(SECRET_CHAT)
    out = send(fake)
    assert out["source"] == "main_window_switched"
    assert fake.sent == [("Keep Memo", "hello 中文 😀")]


def test_send_switch_disabled():
    fake = opened(SECRET_CHAT)
    assert code_of(lambda: send(fake, allow_switch=False)) == "switch_disabled"
    assert fake.poster.log == []


def test_send_prefers_popped_out():
    fake = opened(SECRET_CHAT)
    fake.popped = ["Keep Memo"]
    assert send(fake)["source"] == "popped_out_window"
    assert fake.invoked == []


def test_send_refuses_draft():
    fake = opened()
    fake.inputs["Keep Memo"] = "user draft"
    assert code_of(lambda: send(fake)) == "input_not_empty"
    assert fake.poster.log == [] and fake.inputs["Keep Memo"] == "user draft"


def test_send_refuses_while_user_busy_in_line(monkeypatch):
    monkeypatch.setattr("accessible_line.line_ui.IDLE_WAIT", 0.2)
    fake = opened()
    fake.fg_pid, fake.idle_ms = LINE_PID, 300
    assert code_of(lambda: send(fake)) == "line_in_use"
    assert fake.poster.log == []


def test_send_with_line_in_front_and_user_idle():
    fake = opened()
    fake.fg_pid = LINE_PID
    assert send(fake)["status"] == "sent"


def test_send_refuses_while_a_modifier_is_held(monkeypatch):
    monkeypatch.setattr("accessible_line.line_ui.IDLE_WAIT", 0.2)
    fake = opened()
    fake.fg_pid, fake.keys_held = LINE_PID, True
    assert code_of(lambda: send(fake)) == "line_in_use"
    assert fake.poster.log == []


def test_held_key_ignored_with_line_in_background():
    fake = opened()
    fake.keys_held = True  # e.g. the user holds Shift in another app
    assert send(fake)["status"] == "sent"


def test_user_input_during_typing_aborts_and_cleans_up():
    fake = opened()
    fake.fg_pid = LINE_PID

    def user_moves_mouse():
        if len(fake.inputs.get("Keep Memo", "")) == 1:
            fake.input_time += 7

    fake.after_chars = user_moves_mouse
    assert code_of(lambda: send(fake, text="a" * 300)) == "line_in_use"
    assert fake.sent == [] and fake.inputs["Keep Memo"] == ""
    assert fake.poster.backspaces and max(fake.poster.backspaces) <= 5  # LINE in front


def test_send_refuses_ambiguous_open_panels():
    fake = opened()
    fake.popped = ["Keep Memo"]
    assert code_of(lambda: send(fake)) == "ambiguous"
    assert fake.poster.log == []


def test_send_refuses_ambiguous_rows():
    fake = opened()
    fake.rows.append("Keep Memo, another, December 2, 2026")
    assert code_of(lambda: send(fake)) == "ambiguous"


def test_send_focus_failed_types_one_char_only():
    fake = opened()
    fake.click_focuses = False
    assert code_of(lambda: send(fake, text="abc")) == "input_focus_failed"
    assert fake.stray == "a"
    assert "enter" not in fake.poster.log


def test_send_readback_mismatch_is_left_and_reported():
    # LINE changed our text: it is no longer provably ours, so it is not deleted.
    fake = opened()
    fake.typing_filter = lambda t: t.replace("b", "B")
    assert code_of(lambda: send(fake, text="abc")) == "input_changed"
    assert fake.sent == [] and "enter" not in fake.poster.log


def test_send_partial_typing_is_cleaned():
    fake = opened()
    fake.typing_filter = lambda t: t[:-1] if len(t) > 1 else t  # LINE drops the last char
    assert code_of(lambda: send(fake, text="abcd")) == "input_rejected"
    assert fake.inputs["Keep Memo"] == "" and fake.sent == []


def test_send_header_changed_before_return_keeps_other_drafts():
    fake = opened()
    fake.inputs["Family"] = "user draft"

    def user_switches():  # the user clicks another chat while we type
        if len(fake.inputs.get("Keep Memo", "")) > 1:
            fake.open_chat = "Family"

    fake.after_chars = user_switches
    assert code_of(lambda: send(fake, text="abc")) == "input_changed"
    assert fake.sent == []
    assert fake.inputs["Family"] == "user draft"
    assert "backspace" not in fake.poster.log


def test_send_long_text_in_chunks_and_cleanup_moves_caret_to_end():
    fake = opened()
    text = "中" * 600  # 3 chunks
    fake.enter_sends = False
    assert code_of(lambda: send(fake, text=text)) == "send_failed"
    assert fake.poster.log.count("chars") == 4  # first char + 3 chunks
    assert fake.inputs["Keep Memo"] == ""
    assert fake.poster.log.index("end") < fake.poster.log.index("backspace")


def test_send_post_failure_while_typing_is_cleaned():
    fake = opened()
    fake.poster.fail_chars_after = 2  # first char + one chunk, then PostMessage fails
    assert code_of(lambda: send(fake, text="x" * 600)) == "input_rejected"
    assert fake.inputs["Keep Memo"] == "" and fake.sent == []


def test_send_error_after_return_is_send_unknown():
    fake = opened()
    orig = fake.poster.enter

    def enter_then_crash(hwnd):
        orig(hwnd)
        raise OSError("boom")

    fake.poster.enter = enter_then_crash
    assert code_of(lambda: send(fake)) == "send_unknown"


def test_send_user_brings_line_forward_while_typing():
    fake = opened()

    def user_clicks_line():
        if len(fake.inputs.get("Keep Memo", "")) > 1:
            fake.fg_pid = LINE_PID
            fake.input_time += 1  # the click is input

    fake.after_chars = user_clicks_line
    # Not sent; our text (still ours, nothing held) is removed.
    assert code_of(lambda: send(fake, text="abc")) == "line_in_use"
    assert fake.sent == [] and fake.inputs["Keep Memo"] == ""


def test_cleanup_skipped_while_a_key_is_held_in_front():
    fake = opened()

    def user_holds_shift_in_line():
        if len(fake.inputs.get("Keep Memo", "")) > 1:
            fake.fg_pid, fake.keys_held = LINE_PID, True

    fake.after_chars = user_holds_shift_in_line
    assert code_of(lambda: send(fake, text="abc")) == "input_changed"
    assert fake.sent == []


def test_send_abort_before_return_cleans_up():
    fake = opened()
    abort = threading.Event()
    fake.after_chars = abort.set
    assert code_of(lambda: send(fake, text="abc", abort=abort)) == "send_unknown"
    assert fake.sent == [] and fake.inputs["Keep Memo"] == ""


def test_send_abort_set_before_start_posts_nothing():
    fake = opened()
    abort = threading.Event()
    abort.set()
    assert code_of(lambda: send(fake, abort=abort)) == "send_unknown"
    assert fake.poster.log == []


def test_send_key_not_enter():
    fake = opened()
    fake.send_key_enter = False
    assert code_of(lambda: send(fake, text="abc")) == "send_key_not_enter"
    assert fake.inputs["Keep Memo"] == "" and fake.sent == []


def test_send_not_taken_is_cleaned():
    fake = opened()
    fake.enter_sends = False
    assert code_of(lambda: send(fake, text="abc")) == "send_failed"
    assert fake.inputs["Keep Memo"] == ""


def test_send_unconfirmed_when_message_not_rendered():
    fake = opened()
    orig = fake.poster.enter

    def enter_without_render(hwnd):
        orig(hwnd)
        fake.chats["Keep Memo"].pop()

    fake.poster.enter = enter_without_render
    assert send(fake)["status"] == "unconfirmed"


def test_send_not_visible_and_minimized():
    fake = FakeLine()
    fake.rows = fake.rows[1:]
    assert code_of(lambda: send(fake)) == "not_visible"
    fake = FakeLine()
    fake.iconic = True
    assert code_of(lambda: send(fake)) == "line_minimized"


def test_send_confirms_text_that_looks_like_a_read_marker():
    fake = opened()
    assert send(fake, text="done, Read 2")["status"] == "sent"
    assert send(fake, text="at, 9:05 PM")["status"] == "sent"


def test_cleanup_stops_when_a_key_is_pressed_midway():
    fake = opened()
    fake.fg_pid = LINE_PID
    orig = fake.poster.backspace

    def user_presses_ctrl(hwnd, count):
        orig(hwnd, count)
        fake.keys_held = True  # after our first batch, the user holds Ctrl

    fake.poster.backspace = user_presses_ctrl

    def user_moves_mouse():
        if len(fake.inputs.get("Keep Memo", "")) > 1:  # after the first 250-char chunk
            fake.input_time += 1

    fake.after_chars = user_moves_mouse
    assert code_of(lambda: send(fake, text="a" * 300)) == "input_changed"
    assert fake.poster.backspaces == [5]  # no Backspace posted while Ctrl is held
