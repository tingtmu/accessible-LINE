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
