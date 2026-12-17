"""Scrolling a popped-out chat for older messages (plan/008): posted wheel, then back."""

from __future__ import annotations

import pytest

from accessible_line import line_ui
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


def test_scrolls_up_for_more_and_back_down():
    fake = memo_with_history(30)
    out = read(fake, 20)
    assert out["count"] == 20 and out["scrolled"] and not out["reached_top"]
    assert out["messages"][-1]["untrusted_text"] == "memo 11"  # newest stays last
    assert fake.scroll["Keep Memo"] == 0  # back at the bottom


def test_reached_top_returns_all():
    fake = memo_with_history(6)
    out = read(fake, 100)
    assert out["count"] == 18 and out["scrolled"] and out["reached_top"]
    assert out["messages"][0]["untrusted_text"] == "old 0"
    assert fake.scroll["Keep Memo"] == 0


def test_enough_loaded_does_not_scroll():
    fake = memo_with_history(30)
    out = read(fake, 5)
    assert out["count"] == 5 and not out["scrolled"] and "wheel" not in fake.poster.log


def test_user_scrolled_up_is_left_alone():
    fake = memo_with_history(30)
    fake.scroll["Keep Memo"] = 1  # the user is reading something older
    out = read(fake, 20)
    assert out["count"] == 12 and not out["scrolled"] and "wheel" not in fake.poster.log
    assert fake.scroll["Keep Memo"] == 1


def test_other_line_window_under_the_list_is_not_scrolled():
    fake = memo_with_history(30)
    fake.root_at = MAIN_HWND  # LINE's main window covers the list centre
    out = read(fake, 20)
    assert not out["scrolled"] and "wheel" not in fake.poster.log


def test_covered_by_another_app_still_scrolls():
    fake = memo_with_history(30)
    fake.root_at = 4242  # not a LINE window: Qt still routes the wheel to the chat window
    assert read(fake, 20)["scrolled"]


def test_user_busy_in_line_skips_scrolling():
    fake = memo_with_history(30)
    fake.fg_pid, fake.idle_ms = LINE_PID, 100
    out = read(fake, 20)
    assert out["count"] == 12 and not out["scrolled"] and "wheel" not in fake.poster.log


def test_main_window_is_not_scrolled():
    fake = memo_with_history(30)
    fake.popped, fake.open_chat = [], "Keep Memo"
    out = read(fake, 20)
    assert out["source"] == "main_window" and not out["scrolled"]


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
    assert out["scrolled"] and out["count"] < 200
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
    assert out["scrolled"] and fake.scroll["Keep Memo"] == 0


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
