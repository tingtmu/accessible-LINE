"""Plain-language review entries, text size setting, icon shape (plan/007). Synthetic only."""

from __future__ import annotations

import re

import pytest

from accessible_line import policy
from accessible_line.config import Settings, apply_updates, diff
from accessible_line.errors import LineError
from accessible_line.gui import changes, icon, strings

STAMP = "2026-12-17T04:48:11+00:00"


def tr_for(table: dict[str, str]):
    return lambda key, **fmt: table[key].format(**fmt)


EN, ZH = tr_for(strings.EN), tr_for(strings.ZH)


def entry(change: str, tool: str = "update_settings") -> str:
    """As server._save_change writes it."""
    return f"{STAMP} agent ({tool}): {change}"


def widened(before: Settings, after: Settings) -> list[str]:
    return policy.widening_changes(diff(before, after))


def test_numbers_carry_before_and_after() -> None:
    before = Settings()
    after = apply_updates(
        before,
        {"max_length": 3000, "rate_limit": {"per_hour": 40, "min_interval_sec": 2.5}},
    )
    assert sorted(widened(before, after)) == [
        "max_length raised (2000 -> 3000)",
        "rate_limit.min_interval_sec lowered (5 -> 2.5)",
        "rate_limit.per_hour raised (30 -> 40)",
    ]


def test_every_widening_kind_is_plain_language() -> None:
    before = Settings(chats=[{"name": "A [x] B", "read": False}], dry_run_default=True)
    after = Settings(
        chats=[{"name": "A [x] B", "read": True, "send": True, "group": True}],
        send_enabled=True,
        read_opens_chat=True,
        switch_main_chat=True,
        auto_popout=True,
        message_prefix="[bot] ",
        dry_run_default=False,
        max_length=3000,
        rate_limit={"per_hour": 40, "min_interval_sec": 1},
    )
    kinds = widened(before, after)
    assert len(kinds) == 12  # every kind policy.widening_changes knows
    for tr in (EN, ZH):
        for change in kinds:
            text = changes.describe(entry(change), "[bot] ", tr)
            assert "agent" in text  # a sentence, not the raw key
            for raw in ("_", "->", "granted", "update_settings", STAMP):
                assert raw not in text, (change, text)


def test_examples_en_and_zh() -> None:
    e = entry("rate_limit.per_hour raised (30 -> 40)")
    assert changes.describe(e, tr=EN).startswith(
        "The AI agent raised the hourly sending limit (was 30, now 40 messages per hour)"
    )
    assert changes.describe(e, tr=ZH).startswith(
        "AI agent 調高了每小時可傳送的訊息上限（30 → 40 則）"
    )
    e = entry("chats[A [x] B] send granted", "set_chat_permission")
    assert "\u201cA [x] B\u201d" in changes.describe(e, tr=EN)
    assert "「A [x] B」" in changes.describe(e, tr=ZH)


def test_time_is_local_and_short() -> None:
    text = changes.describe(entry("send_enabled enabled"), tr=EN)
    assert re.search(r"\(\d{4}-\d\d-\d\d \d\d:\d\d\)$", text)


def test_old_format_entries_still_render() -> None:
    text = changes.describe(entry("rate_limit.per_hour raised"), tr=EN)
    assert text.startswith("The AI agent raised the hourly sending limit  (")
    assert "was" not in text


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "x agent: send_enabled enabled",  # hand-written
        entry("something new happened"),
        entry("chats[] read granted"),
        "not-a-time agent (t): send_enabled enabled",
    ],
)
def test_unknown_entries_fall_back_without_error(raw: str) -> None:
    text = changes.describe(raw, tr=EN)
    if raw.startswith("not-a-time"):
        assert text == "The AI agent turned on sending messages"
    else:
        assert text == raw


def test_prefix_change_shows_current_prefix_shortened() -> None:
    e = entry("message_prefix changed")
    assert "(now: none)" in changes.describe(e, "", EN)
    long = "p" * 100
    assert "p" * changes.PREFIX_SHOWN + "…" in changes.describe(e, long, EN)


def test_string_tables_match() -> None:
    assert set(strings.EN) == set(strings.ZH)
    fields = re.compile(r"\{(\w+)\}")
    for key in strings.EN:
        assert set(fields.findall(strings.EN[key])) == set(fields.findall(strings.ZH[key])), key


def test_font_size_is_human_only() -> None:
    assert Settings().font_size == "medium"
    with pytest.raises(LineError) as exc:
        apply_updates(Settings(), {"font_size": "large"})
    assert exc.value.code == "invalid_setting"
    with pytest.raises(ValueError):
        Settings(font_size="huge")


def test_shield_is_symmetric_and_inside_the_bubble() -> None:
    pts = icon.shield_outline()
    xs = sorted(round(x, 6) for x, _ in pts)
    assert xs == sorted(round(64 - x, 6) for x, _ in pts)
    assert all(13 < y < 43 and 11 < x < 53 for x, y in pts)
    for size in (16, 32, 64):
        assert icon.image(size).size == (size, size)


def test_agent_written_text_cannot_fake_lines_or_reorder() -> None:
    evil = "x\n• fake line‮\x00"
    chat = changes.describe(
        f"2026-12-17T04:00:00+00:00 agent (set_chat_permission): chats[{evil}] send granted"
    )
    assert "\n• fake" not in chat and "‮" not in chat and "\x00" not in chat
    pre = changes.describe(
        "2026-12-17T04:00:00+00:00 agent (update_settings): message_prefix changed", prefix=evil
    )
    assert "\n" not in pre.split("(")[0] and "‮" not in pre
    raw = changes.describe("junk\nmore‮")
    assert "\n" not in raw and "‮" not in raw
