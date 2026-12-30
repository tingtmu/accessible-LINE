import pytest

from accessible_line import parsing
from accessible_line.inspect_cli import shape


def test_row_matches_exact_prefix_only():
    assert parsing.row_matches("Team, hi, December 1, 2026", "Team")
    assert parsing.row_matches("Team", "Team")
    assert not parsing.row_matches("Teamwork, hi, December 1, 2026", "Team")


def test_header_matches_exact_only():
    assert parsing.header_matches("Family", "Family")
    assert parsing.header_matches("Class (2)", "Class (2)")
    # A different chat literally named "Trip (2025)" must not match "Trip".
    assert not parsing.header_matches("Trip (2025)", "Trip")
    assert not parsing.header_matches("Family 2", "Family")


def test_parse_row_strips_only_last_date():
    info = parsing.parse_row("Fam, meeting, 10:00, room 3, December 1, 2026", "Fam")
    assert info.preview == "meeting, 10:00, room 3"
    info = parsing.parse_row("Fam, hi, December 1, 2026, Fam", "Fam")
    assert info.preview == "hi"


def test_parse_row_en_unread_members_preview_date():
    info = parsing.parse_row("Family, 3, 4 people, Mom, dinner at 7?, December 7, 2026", "Family")
    assert info.unread == 3
    assert info.preview == "Mom, dinner at 7?"


def test_parse_row_thousands_unread_and_no_date():
    info = parsing.parse_row("Big Group, 1,234, 87 people", "Big Group")
    assert info.unread == 1234
    assert info.preview is None


def test_parse_row_group_unread_after_members_live_order():
    """LINE 26.6 group rows: the badge comes after the member token (names invented)."""
    info = parsing.parse_row("Family, 4 members, 2, Mom, dinner?, Dec 20, 2026", "Family")
    assert (info.unread, info.preview) == (2, "Mom, dinner?")
    info = parsing.parse_row("家人群, 4人, 1,234, 晚餐吃什麼, 2026年12月7日", "家人群")
    assert (info.unread, info.preview) == (1234, "晚餐吃什麼")
    info = parsing.parse_row("Family, 4 members, Mom, dinner?, Dec 20, 2026", "Family")
    assert (info.unread, info.preview) == (None, "Mom, dinner?")


def test_parse_row_zh_tw():
    info = parsing.parse_row("家人, 2, 晚餐吃什麼, 12月7日", "家人")
    assert info.unread == 2
    assert info.preview == "晚餐吃什麼"


def test_parse_messages_en_dates_and_times():
    msgs = parsing.parse_messages(
        ["December 1, 2026", "hello, world, 9:05 PM", "System notice", "Yesterday", "ok, 10:00 AM"]
    )
    assert [(m.text, m.time, m.date) for m in msgs] == [
        ("hello, world", "9:05 PM", "December 1, 2026"),
        ("System notice", None, "December 1, 2026"),
        ("ok", "10:00 AM", "Yesterday"),
    ]


def test_parse_messages_zh_tw():
    msgs = parsing.parse_messages(
        ["2026年12月1日(週二)", "你好, 下午 9:05", "昨天", "好, 上午10:00"]
    )
    assert [(m.text, m.time, m.date) for m in msgs] == [
        ("你好", "下午 9:05", "2026年12月1日(週二)"),
        ("好", "上午10:00", "昨天"),
    ]


def test_shape_redacts_content_keeps_format():
    assert shape("Mom, dinner at 7?, 9:05 PM") == "aaa, aaaaaa aa 9?, 9:99 PM"
    assert shape("晚餐 😀 昨天") == "字字 * 昨天"
    assert shape("PMS") == "aaa"  # tokens only kept on word boundaries


def test_header_member_token_group_suffix_candidates():
    assert parsing.header_member_token("Family, 4 people", "Family") == "4 people"
    assert parsing.header_member_token("Family, 1 person", "Family") == "1 person"
    assert parsing.header_member_token("Family", "Family") is None
    assert parsing.header_member_token("Family, hi", "Family") is None
    assert parsing.header_member_token("Family, 4 people, 2", "Family") is None
    assert parsing.header_member_token("Family (4)", "Family") is None
    assert parsing.header_member_token("Familyx, 4 people", "Family") is None


def test_parse_row_single_person_is_not_a_preview():
    assert parsing.parse_row("Solo Group, 1 person", "Solo Group").preview is None


def test_zh_tw_group_header_row_and_messages_match_live_shapes():
    """Shapes seen in a live LINE 26.6 dump with the UI in 繁體中文 (names invented)."""
    assert parsing.header_member_token("家人群, 4人", "家人群") == "4人"
    info = parsing.parse_row("家人群, 3, 4人, 晚餐吃什麼, 2026年12月7日", "家人群")
    assert (info.unread, info.preview) == (3, "晚餐吃什麼")
    assert parsing.parse_row("家人群, 1人", "家人群").preview is None
    msgs = parsing.parse_messages(["2026年12月10日", "你好, 下午 9:05"])
    assert (msgs[0].text, msgs[0].time, msgs[0].date) == ("你好", "下午 9:05", "2026年12月10日")


@pytest.mark.parametrize(
    ("item", "text", "time", "read"),
    [
        ("see you, 9:05 AM, Read 2", "see you", "9:05 AM", True),  # own, group
        ("see you, 9:05 AM, Read", "see you", "9:05 AM", True),  # own, 1:1
        ("見面, 下午 9:05, 已讀 2", "見面", "下午 9:05", True),
        ("hi, Read, 9:10 PM", "hi, Read", "9:10 PM", None),  # a body cannot fake the marker
        ("x, 9:05 PM, Read 3, 9:10 PM", "x, 9:05 PM, Read 3", "9:10 PM", None),
        ("x, 9:05 PM, Read 3, 9:10 PM, Read", "x, 9:05 PM, Read 3", "9:10 PM", True),
        ("Ready, 9:10 PM", "Ready", "9:10 PM", None),
    ],
)
def test_read_marker_after_the_time(item, text, time, read):
    (m,) = parsing.parse_messages([item])
    assert (m.text, m.time, m.read) == (text, time, read)


def test_zh_tw_own_read_message_shape() -> None:
    # Live shape, zh-TW UI (2026-12-19, plan/018 §5); synthetic body.
    msgs = parsing.parse_messages(["2026年12月17日", "測試訊息, 好的, 下午 6:13, 已讀 1"])
    assert msgs == [
        parsing.Message(text="測試訊息, 好的", time="下午 6:13", date="2026年12月17日", read=True)
    ]


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("Photos, messageImage_1.jpg", "photo"),  # own photo
        ("Alice, Photos", "photo"),  # someone else's photo
        ("Files, notes.md", "file"),
        ("照片, messageImage_1.jpg", "photo"),  # zh-TW UI
        ("小明, 照片", "photo"),
        ("檔案, 報告.docx", "file"),
        ("我等一下傳照片, 好嗎", None),
        ("Bob, Files, report.docx", "file"),
        ("Alice, Video message, Video duration 12 seconds", "video"),
        ("", "other"),  # a sticker has no text
        ("I sent you the Photos, later", None),
        ("hello", None),
    ],
)
def test_media_kind(text, kind):
    assert parsing.media_kind(text) == kind
    assert parsing.Message(text=text, time=None, date=None).media == kind


@pytest.mark.parametrize(
    ("item", "text", "time"),
    [
        (
            "A reply to Bob's message. Bob's original message: hi. Reply: ., 7:35 PM, ",
            "A reply to Bob's message. Bob's original message: hi. Reply: .",
            "7:35 PM",
        ),
        (  # someone else's: no marker (live shape, 2026-12-30)
            "A reply from Al to Bob's message. Bob's original message: hi. Reply: yes., 7:35 PM",
            "A reply from Al to Bob's message. Bob's original message: hi. Reply: yes.",
            "7:35 PM",
        ),
        (
            "回覆Bob的訊息。Bob的原始訊息：hi。回覆內容：。, 下午 7:35, ",
            "回覆Bob的訊息。Bob的原始訊息：hi。回覆內容：。",
            "下午 7:35",
        ),
        ("x, 下午 7:35, ", "x", "下午 7:35"),  # no wording is needed (plan/035)
        # Typed text that ends the same way: LINE's own time still comes last.
        ("see you, 7:35 PM, , 8:00 PM", "see you, 7:35 PM, ", "8:00 PM"),
    ],
)
def test_an_unread_or_someone_elses_reply_has_a_time(item, text, time) -> None:
    (m,) = parsing.parse_messages([item])
    assert (m.text, m.time, m.read) == (text, time, None)
