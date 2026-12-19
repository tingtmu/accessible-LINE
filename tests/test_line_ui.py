import threading

import pytest

from accessible_line.errors import LineError
from accessible_line.line_ui import MAIN_CLASS
from accessible_line.nodes import find_first
from accessible_line.results import LineState
from tests.fakes import POPOUT_CLASS, SECRET_CHAT, FakeLine


def test_list_returns_only_requested_names():
    fake = FakeLine()
    out = fake.ui().list_chats(["Keep Memo", "Family", "Nope"])
    assert [c.name for c in out] == ["Keep Memo", "Family", "Nope"]
    fam = out[1]
    assert fam.list_status == "visible" and fam.unread == 3
    assert out[2].list_status == "not_visible"
    assert SECRET_CHAT not in repr(out)
    assert "secret plans" not in repr(out)


def test_list_ambiguous():
    fake = FakeLine()
    fake.rows.append("Family, other family, December 2, 2026")
    assert fake.ui().list_chats(["Family"])[0].list_status == "ambiguous"


def test_read_open_chat_without_switch():
    fake = FakeLine()
    fake.open_chat = "Keep Memo"
    out = fake.ui().read("Keep Memo", 10, allow_switch=False)
    assert out.source == "main_window"
    assert [m.untrusted_text for m in out.messages] == ["hello memo", "second, line"]
    assert fake.invoked == []


def test_read_switches_via_invoke():
    fake = FakeLine()
    fake.open_chat = SECRET_CHAT
    out = fake.ui().read("Family", 1, allow_switch=True)
    assert out.source == "main_window_switched"
    assert out.count == 1
    assert out.messages[0].untrusted_text == "Mom, dinner at 7?"
    assert len(fake.invoked) == 1


def test_read_prefers_popped_out_window():
    fake = FakeLine()
    fake.popped = ["Family"]
    out = fake.ui().read("Family", 5, allow_switch=True)
    assert out.source == "popped_out_window"
    assert fake.invoked == []


def test_read_switch_disabled():
    fake = FakeLine()
    with pytest.raises(LineError) as e:
        fake.ui().read("Family", 5, allow_switch=False)
    assert e.value.code == "switch_disabled"


def test_read_switch_failed_does_not_echo_header():
    fake = FakeLine()
    fake.switch_works = False
    fake.open_chat = SECRET_CHAT
    with pytest.raises(LineError) as e:
        fake.ui().read("Family", 5, allow_switch=True)
    assert e.value.code == "switch_failed"
    assert SECRET_CHAT not in str(e.value)


def test_read_ambiguous_does_not_invoke():
    fake = FakeLine()
    fake.rows.append("Family, other family, December 2, 2026")
    with pytest.raises(LineError) as e:
        fake.ui().read("Family", 5, allow_switch=True)
    assert e.value.code == "ambiguous"
    assert fake.invoked == []


@pytest.mark.parametrize(
    ("iconic", "visible", "code"), [(True, True, "line_minimized"), (False, False, "line_hidden")]
)
def test_window_states(iconic, visible, code):
    fake = FakeLine()
    fake.iconic, fake.visible = iconic, visible
    with pytest.raises(LineError) as e:
        fake.ui().list_chats(["Family"])
    assert e.value.code == code
    assert fake.ui().status().main_window == ("minimized" if iconic else "hidden")


def test_not_running():
    from accessible_line.line_ui import LineUi

    ui = LineUi(lambda: [])
    with pytest.raises(LineError) as e:
        ui.list_chats(["x"])
    assert e.value.code == "line_not_running"
    assert ui.status() == LineState(running=False, state="line_not_running")


def test_main_hidden_with_popped_out_window_listed_first():
    fake = FakeLine()
    fake.visible = False
    fake.popped = ["Family"]
    original = fake.windows
    fake.windows = lambda: list(reversed(original()))  # popped-out window first in z-order
    ui = fake.ui()
    assert ui.status().main_window == "hidden"
    assert ui.status().popped_out_chat_windows == 1
    with pytest.raises(LineError) as e:
        ui.list_chats(["Family"])
    assert e.value.code == "line_hidden"
    assert ui.read("Family", 5, allow_switch=True).source == "popped_out_window"


def test_popped_out_secret_chat_is_ignored():
    fake = FakeLine()
    fake.popped = [SECRET_CHAT]
    fake.open_chat = "Keep Memo"
    out = fake.ui().read("Keep Memo", 5, allow_switch=False)
    assert out.source == "main_window"
    assert "secret" not in repr(out)


def test_header_lookalike_chat_not_read():
    fake = FakeLine()
    fake.chats["Trip (2025)"] = ["private trip talk, 1:00 PM"]
    fake.open_chat = "Trip (2025)"
    with pytest.raises(LineError) as e:
        fake.ui().read("Trip", 5, allow_switch=False)
    assert e.value.code == "switch_disabled"


def test_prefix_collision_is_ambiguous_when_both_visible():
    fake = FakeLine()
    fake.chats["Family, extended"] = ["x, 1:00 PM"]
    fake.rows.append("Family, extended, x, December 2, 2026")
    assert fake.ui().list_chats(["Family"])[0].list_status == "ambiguous"


# -- structure changes fail closed (a LINE update that renames classes) ---------------------


def _expect_code(fn, code):
    with pytest.raises(LineError) as e:
        fn()
    assert e.value.code == code
    text = str(e.value)
    assert SECRET_CHAT not in text and "Keep Memo" not in text and "Family" not in text


def test_renamed_input_panel_refuses_send_and_posts_nothing():
    fake = FakeLine()
    fake.open_chat = "Keep Memo"
    fake.class_aliases = {"MessageInputPanel": "MessageInputPanel2"}
    _expect_code(
        lambda: fake.ui().send("Keep Memo", "hi", False, threading.Event()), "ui_not_recognized"
    )
    assert fake.poster.log == [] and fake.sent == []


def test_renamed_input_edit_refuses_send_and_posts_nothing():
    fake = FakeLine()
    fake.popped = ["Keep Memo"]
    fake.class_aliases = {"AutoSuggestTextArea": "TextArea"}
    _expect_code(
        lambda: fake.ui().send("Keep Memo", "hi", False, threading.Event()), "ui_not_recognized"
    )
    assert fake.poster.log == [] and fake.sent == []


def test_renamed_message_view_refuses_read():
    fake = FakeLine()
    fake.open_chat = "Keep Memo"
    fake.class_aliases = {"ChatMessageView": "ChatMessageView2"}
    _expect_code(lambda: fake.ui().read("Keep Memo", 5, False), "ui_not_recognized")


def test_renamed_chat_panel_means_chat_not_shown_so_send_posts_nothing():
    fake = FakeLine()
    fake.open_chat = "Keep Memo"
    fake.class_aliases = {"ChatMessagePanel": "ChatPanel2"}
    # Misleading code, but safe: the chat is not recognized as shown, so nothing is posted.
    _expect_code(
        lambda: fake.ui().send("Keep Memo", "hi", False, threading.Event()), "switch_disabled"
    )
    assert fake.poster.log == [] and fake.sent == []


def test_renamed_chat_list_panel():
    fake = FakeLine()
    fake.class_aliases = {"MainChatPanel": "MainPanel2"}
    _expect_code(lambda: fake.ui().list_chats(["Keep Memo"]), "chat_list_unavailable")


def test_renamed_main_window_class_is_unrecognized_not_hidden():
    fake = FakeLine()
    fake.class_aliases = {MAIN_CLASS: "AllInOneWindow2"}
    _expect_code(lambda: fake.ui().list_chats(["Keep Memo"]), "ui_not_recognized")
    _expect_code(lambda: fake.ui().read("Keep Memo", 5, True), "ui_not_recognized")
    _expect_code(
        lambda: fake.ui().send("Keep Memo", "hi", False, threading.Event()), "ui_not_recognized"
    )
    assert fake.poster.log == []
    assert fake.ui().status() == LineState(
        running=True, main_window="unrecognized", popped_out_chat_windows=0
    )


def test_hidden_main_window_stays_hidden_not_unrecognized():
    fake = FakeLine()
    fake.visible = False
    _expect_code(lambda: fake.ui().list_chats(["Keep Memo"]), "line_hidden")
    assert fake.ui().status().main_window == "hidden"


def test_popped_out_chat_works_while_main_window_is_hidden():
    fake = FakeLine()
    fake.visible = False
    fake.popped = ["Keep Memo"]
    out = fake.ui().read("Keep Memo", 5, False)
    assert out.source == "popped_out_window"
    fake.ui().send("Keep Memo", "hi", False, threading.Event())
    assert fake.sent == [("Keep Memo", "hi")]


def test_renamed_main_window_with_open_chat_fails_closed():
    """The main window under a changed class name must not pass as a popped-out chat."""
    fake = FakeLine()
    fake.open_chat = "Keep Memo"
    fake.class_aliases = {MAIN_CLASS: "AllInOneWindow2"}
    _expect_code(lambda: fake.ui().list_chats(["Keep Memo"]), "ui_not_recognized")
    _expect_code(lambda: fake.ui().read("Keep Memo", 5, False), "ui_not_recognized")
    _expect_code(
        lambda: fake.ui().send("Keep Memo", "hi", False, threading.Event()), "ui_not_recognized"
    )
    assert fake.poster.log == [] and fake.sent == []
    status = fake.ui().status()
    assert status.main_window == "unrecognized" and status.popped_out_chat_windows == 0


def test_renamed_main_window_does_not_skip_the_ambiguity_check():
    fake = FakeLine()
    fake.open_chat = "Keep Memo"
    fake.rows.append("Keep Memo, a second chat with the same name, December 2, 2026")
    fake.class_aliases = {MAIN_CLASS: "AllInOneWindow2"}
    _expect_code(
        lambda: fake.ui().send("Keep Memo", "hi", False, threading.Event()), "ui_not_recognized"
    )
    assert fake.poster.log == []


def test_real_popout_is_still_a_popout_next_to_a_main_window():
    fake = FakeLine()
    fake.open_chat = "Family"
    fake.popped = ["Keep Memo"]
    assert fake.ui().status().popped_out_chat_windows == 1
    assert fake.ui().read("Keep Memo", 5, False).source == "popped_out_window"


def test_popout_fixture_matches_live_shape():
    """Popped-out window: root class `ChatWindow`, a chat panel, no chat list."""
    fake = FakeLine()
    fake.popped = ["Keep Memo"]
    popout = next(w for w in fake.windows() if w.root.class_name == POPOUT_CLASS)
    assert POPOUT_CLASS == "ChatWindow"
    assert find_first(popout.root, class_name="ChatMessagePanel") is not None
    assert find_first(popout.root, class_name="MainChatPanel") is None


def test_popout_is_recognised_by_structure_not_by_its_root_class():
    """A LINE update that renames the window class must not break reading or sending."""
    fake = FakeLine()
    fake.popped = ["Keep Memo"]
    fake.class_aliases = {POPOUT_CLASS: "ChatWindow2"}
    assert fake.ui().status().popped_out_chat_windows == 1
    assert fake.ui().read("Keep Memo", 5, False).source == "popped_out_window"


def test_popout_with_changed_chat_panel_is_not_used_while_main_is_hidden():
    fake = FakeLine()
    fake.popped = ["Keep Memo"]
    fake.visible = False  # main window hidden: the popout is the only readable window
    fake.class_aliases = {"ChatMessagePanel": "ChatMessagePanel2"}
    ui = fake.ui()
    assert ui.status().popped_out_chat_windows == 0
    _expect_code(lambda: ui.read("Keep Memo", 5, False), "line_hidden")
    _expect_code(lambda: ui.send("Keep Memo", "hi", False, threading.Event()), "line_hidden")
    assert fake.poster.log == [] and fake.sent == []


CARD = "4" + "1" * 15  # synthetic, Luhn-valid test number


def _with_card(fake: FakeLine) -> FakeLine:
    fake.chats["Keep Memo"].append(f"card {CARD}, 9:07 PM")
    fake.rows[0] = f"Keep Memo, card {CARD}, December 1, 2026"
    fake.open_chat = "Keep Memo"
    return fake


def test_messages_and_previews_are_redacted_by_default():
    fake = _with_card(FakeLine())
    out = fake.ui().read("Keep Memo", 10, allow_switch=False)
    assert out.messages[-1].untrusted_text == "card [REDACTED:card_number]"
    assert out.messages[-1].time == "9:07 PM"
    preview = fake.ui().list_chats(["Keep Memo"])[0].untrusted_preview
    assert preview == "card [REDACTED:card_number]"
    assert CARD not in repr(out) and CARD not in preview


def test_redaction_off_returns_raw_text():
    fake = _with_card(FakeLine())
    out = fake.ui().read("Keep Memo", 10, allow_switch=False, redact_text=False)
    assert out.messages[-1].untrusted_text == f"card {CARD}"
    chat = fake.ui().list_chats(["Keep Memo"], redact_text=False)[0]
    assert chat.untrusted_preview == f"card {CARD}"
