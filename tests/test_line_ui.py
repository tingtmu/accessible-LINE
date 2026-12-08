import pytest

from accessible_line.errors import LineError
from tests.fakes import SECRET_CHAT, FakeLine


def test_list_returns_only_requested_names():
    fake = FakeLine()
    out = fake.ui().list_chats(["Keep Memo", "Family", "Nope"])
    assert [c["name"] for c in out] == ["Keep Memo", "Family", "Nope"]
    fam = out[1]
    assert fam["list_status"] == "visible" and fam["unread"] == 3
    assert out[2]["list_status"] == "not_visible"
    assert SECRET_CHAT not in repr(out)
    assert "secret plans" not in repr(out)


def test_list_ambiguous():
    fake = FakeLine()
    fake.rows.append("Family, other family, December 2, 2026")
    assert fake.ui().list_chats(["Family"])[0]["list_status"] == "ambiguous"


def test_read_open_chat_without_switch():
    fake = FakeLine()
    fake.open_chat = "Keep Memo"
    out = fake.ui().read("Keep Memo", 10, allow_switch=False)
    assert out["source"] == "main_window"
    assert [m["untrusted_text"] for m in out["messages"]] == ["hello memo", "second, line"]
    assert fake.invoked == []


def test_read_switches_via_invoke():
    fake = FakeLine()
    fake.open_chat = SECRET_CHAT
    out = fake.ui().read("Family", 1, allow_switch=True)
    assert out["source"] == "main_window_switched"
    assert out["count"] == 1
    assert out["messages"][0]["untrusted_text"] == "Mom, dinner at 7?"
    assert len(fake.invoked) == 1


def test_read_prefers_popped_out_window():
    fake = FakeLine()
    fake.popped = ["Family"]
    out = fake.ui().read("Family", 5, allow_switch=True)
    assert out["source"] == "popped_out_window"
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
    assert fake.ui().status()["main_window"] == ("minimized" if iconic else "hidden")


def test_not_running():
    from accessible_line.line_ui import LineUi

    ui = LineUi(lambda: [])
    with pytest.raises(LineError) as e:
        ui.list_chats(["x"])
    assert e.value.code == "line_not_running"
    assert ui.status() == {"running": False, "state": "line_not_running"}


def test_main_hidden_with_popped_out_window_listed_first():
    fake = FakeLine()
    fake.visible = False
    fake.popped = ["Family"]
    original = fake.windows
    fake.windows = lambda: list(reversed(original()))  # popped-out window first in z-order
    ui = fake.ui()
    assert ui.status()["main_window"] == "hidden"
    assert ui.status()["popped_out_chat_windows"] == 1
    with pytest.raises(LineError) as e:
        ui.list_chats(["Family"])
    assert e.value.code == "line_hidden"
    assert ui.read("Family", 5, allow_switch=True)["source"] == "popped_out_window"


def test_popped_out_secret_chat_is_ignored():
    fake = FakeLine()
    fake.popped = [SECRET_CHAT]
    fake.open_chat = "Keep Memo"
    out = fake.ui().read("Keep Memo", 5, allow_switch=False)
    assert out["source"] == "main_window"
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
    assert fake.ui().list_chats(["Family"])[0]["list_status"] == "ambiguous"
