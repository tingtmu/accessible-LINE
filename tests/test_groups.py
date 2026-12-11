"""Group chats (`group: true`): header "<name>, <N people>" AND a popped-out window titled
exactly <name>. The title separates a group from a contact named "Family, 4 people"."""

import threading

import pytest

from accessible_line.errors import LineError
from tests.fakes import FakeLine

TOKEN = "4 people"


def group_fake(popped: bool = True) -> FakeLine:
    fake = FakeLine()
    fake.groups = {"Family": TOKEN}
    if popped:
        fake.popped = ["Family"]
    else:
        fake.open_chat = "Family"
    return fake


def code_of(fn) -> str:
    with pytest.raises(LineError) as e:
        fn()
    return e.value.code


def read(fake: FakeLine, group=True, name="Family"):
    return fake.ui().read(name, 5, False, group)


def send(fake: FakeLine, text="hello", group=True, name="Family"):
    return fake.ui().send(name, text, False, threading.Event(), group)


def test_group_popout_is_read_and_sent():
    fake = group_fake()
    assert read(fake)["source"] == "popped_out_window"
    assert send(fake)["status"] == "sent"
    assert fake.sent == [("Family", "hello")]


def test_group_popout_works_while_the_main_window_is_hidden():
    fake = group_fake()
    fake.visible = False
    assert read(fake)["source"] == "popped_out_window"
    assert send(fake)["status"] == "sent"


def test_list_chats_reports_a_group_popout_only_for_group_entries():
    fake = group_fake()
    assert fake.ui().list_chats(["Family"], frozenset({"Family"}))[0]["popped_out"] is True
    assert fake.ui().list_chats(["Family"])[0]["popped_out"] is False


def test_group_in_the_main_window_is_refused():
    """The main window's title is "LINE": nothing tells a group from a contact there."""
    fake = group_fake(popped=False)
    assert code_of(lambda: read(fake)) == "group_not_popped_out"
    assert code_of(lambda: send(fake)) == "group_not_popped_out"
    assert fake.poster.log == []


def test_one_to_one_entry_never_accepts_a_group_header():
    """A group renamed to an allowlisted contact's name must not pass as that contact."""
    fake = group_fake()
    assert code_of(lambda: read(fake, group=False)) == "switch_disabled"
    assert code_of(lambda: send(fake, group=False)) == "switch_disabled"
    assert fake.poster.log == []


def test_group_entry_never_accepts_an_exact_header():
    fake = FakeLine()
    fake.popped = ["Family"]  # a plain chat named Family: no member suffix
    assert code_of(lambda: read(fake)) == "group_not_popped_out"
    assert code_of(lambda: send(fake)) == "group_not_popped_out"


def test_contact_named_like_the_suffix_is_refused_even_without_the_group_row():
    """The real group's row can be scrolled away (the list is virtualized): the window title
    still tells them apart. This contact's title is its full name."""
    fake = FakeLine()
    fake.chats["Family, 4 people"] = ["hi, 9:00 PM"]
    fake.rows = [r for r in fake.rows if not r.startswith("Family, ")]
    fake.rows.append("Family, 4 people, hi, December 2, 2026")
    fake.popped = ["Family, 4 people"]
    assert code_of(lambda: read(fake)) == "group_not_popped_out"
    assert code_of(lambda: send(fake)) == "group_not_popped_out"
    assert fake.poster.log == [] and fake.sent == []


def test_two_windows_for_the_group_are_ambiguous():
    fake = group_fake()
    fake.popped = ["Family", "Family"]
    assert code_of(lambda: send(fake)) == "ambiguous"
    assert fake.poster.log == []


@pytest.mark.parametrize(
    "text",
    [
        "@Mom",
        "hi @Mom",
        "＠Mom",
        "hi ＠Mom",
        "hi\u3000@Mom",
        "hi\u00a0@Mom",
        "\u200d@Mom",
        "hi \ufe0f@Mom",
        "ok a@b @Mom",
    ],
)
def test_an_at_that_opens_mention_suggestions_is_refused_before_anything_is_posted(text):
    fake = group_fake()
    assert code_of(lambda: send(fake, text)) == "mention_text"
    assert fake.poster.log == [] and fake.sent == []


@pytest.mark.parametrize("text", ["mail a@b.example", "你好@Mom", "（@Mom", "(@Mom", "hi＠Mom"])
def test_an_at_after_a_letter_or_punctuation_is_sent_in_a_group(text):
    fake = group_fake()
    assert send(fake, text)["status"] == "sent"
    assert fake.sent == [("Family", text)]


def test_at_sign_is_fine_in_a_one_to_one_chat():
    fake = FakeLine()
    fake.open_chat = "Keep Memo"
    out = fake.ui().send("Keep Memo", "mail me@example.com", False, threading.Event())
    assert out["status"] == "sent"


def test_group_send_failure_is_cleaned_up_through_the_group_title_check():
    fake = group_fake()
    fake.enter_sends = False  # Return does nothing: _fail must remove our text again
    assert code_of(lambda: send(fake, "hello")) == "send_failed"
    assert fake.inputs["Family"] == "" and fake.sent == []
    assert "backspace" in fake.poster.log


def _rename_popouts(fake: FakeLine, title: str) -> list:
    """Make every popped-out window report `title` as its UIA name (also after a send began)."""
    seen: list = []
    original = fake.windows

    def windows():
        out = original()
        for w in out:
            if w.root is not None and w.root.class_name == "ChatWindow":
                seen.append(w.root)
                w.root.name = title
        return out

    fake.windows = windows  # type: ignore[method-assign]
    return seen


@pytest.mark.parametrize("title", ["Family (2)", "LINE", "Family, 4 people"])
def test_group_window_with_another_title_is_refused(title):
    fake = group_fake()
    _rename_popouts(fake, title)
    assert code_of(lambda: read(fake)) == "group_not_popped_out"
    assert code_of(lambda: send(fake)) == "group_not_popped_out"
    assert fake.poster.log == []


def test_group_title_changing_during_a_send_stops_it():
    fake = group_fake()
    seen = _rename_popouts(fake, "Family")

    def retitle():
        for root in seen:
            root.name = "Someone Else"

    fake.after_chars = retitle
    # Like a changed header: nothing is sent and nothing is deleted from a window that is no
    # longer provably ours (the user must check).
    assert code_of(lambda: send(fake, "hello")) == "input_changed"
    assert fake.sent == [] and "backspace" not in fake.poster.log
