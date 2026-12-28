"""The date filter of read_messages (plan/029): pure logic, synthetic messages."""

from __future__ import annotations

from datetime import date

import pytest

from accessible_line import dates, parsing
from accessible_line.errors import LineError

TODAY = date(2026, 12, 20)


def msgs(*items: str) -> list[str]:
    return list(items)


def days(since: str | None = None, until: str | None = None) -> dates.DateRange:
    r = dates.parse_range(since, until, TODAY)
    assert r is not None
    return r


def pick(items: list[str], since=None, until=None, limit=300, top=False, bottom=True):
    s = dates.select(items, limit, days(since, until), bottom, top)
    return [m.text for m in s.picked], s.coverage, s.undated


THREE_DAYS = msgs(
    "December 8, 2026", "a, 9:00 AM", "b, 9:01 AM",
    "December 10, 2026", "c, 9:00 AM", "notice without a time",
    "December 12, 2026", "d, 9:00 AM",
)  # fmt: skip


# -- the arguments ------------------------------------------------------------


def test_no_bounds_is_no_filter():
    assert dates.parse_range(None, None, TODAY) is None


@pytest.mark.parametrize(
    "bad",
    ["", " ", "today", "20261210", "2026-W50-4", "2026-12-10T09:00", "2026-1-2", "2026/12/10",
     "2026-02-30", "0000-01-01", "2026-12-10\n", "２０２６-12-10"],
)  # fmt: skip
@pytest.mark.parametrize("key", ["since", "until"])
def test_bad_day_is_refused_without_repeating_it(key, bad):
    with pytest.raises(LineError) as e:
        dates.parse_range(**{"since": None, "until": None, key: bad}, today=TODAY)
    assert e.value.code == "invalid_date_range" and e.value.detail.startswith(key)
    if bad.strip():
        assert bad not in str(e.value)


def test_since_after_until_is_refused_and_one_day_is_not():
    with pytest.raises(LineError) as e:
        days("2026-12-11", "2026-12-10")
    assert e.value.code == "invalid_date_range"
    assert days("2026-12-10", "2026-12-10").since == date(2026, 12, 10)


# -- separators ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "day"),
    [
        ("December 10, 2026", date(2026, 12, 10)),
        ("Thu, Dec 10, 2026", date(2026, 12, 10)),
        ("Thursday, Dec. 10, 2026", date(2026, 12, 10)),
        ("Sept 1, 2026", date(2026, 9, 1)),
        ("May 3, 2026", date(2026, 5, 3)),
        ("2026年12月10日", date(2026, 12, 10)),
        ("2026年12月10日 (星期四)", date(2026, 12, 10)),
        ("2026年12月10日（四）", None),  # not a separator shape DATE_RE knows
        ("2026/1/2", date(2026, 1, 2)),
        ("2026-12-10", date(2026, 12, 10)),
        # Not certain: never guessed.
        ("Today", None),
        ("今天", None),
        ("Yesterday", None),
        ("昨天", None),
        ("12/10", None),
        ("12月10日", None),
        ("10/12/2026", None),
        ("12/10/26", None),
        ("February 30, 2026", None),
        ("2026年13月1日", None),
    ],
)
def test_separator_day(text, day):
    is_separator = parsing.DATE_RE.fullmatch(text) is not None
    assert (dates.separator_day(text) if is_separator else None) == day


def test_every_month_name():
    names = ("January February March April May June July August September October November "
             "December").split()  # fmt: skip
    for i, name in enumerate(names, 1):
        assert dates.separator_day(f"{name} 1, 2026") == date(2026, i, 1)


# -- the filter ---------------------------------------------------------------


def test_bounds_are_inclusive():
    assert pick(THREE_DAYS, "2026-12-10", "2026-12-12") == (
        ["c", "notice without a time", "d"], "covered", 0
    )  # fmt: skip
    assert pick(THREE_DAYS, "2026-12-10", "2026-12-10")[0] == ["c", "notice without a time"]


def test_empty_day_is_covered_and_unreached_day_is_not():
    assert pick(THREE_DAYS, "2026-12-11", "2026-12-11") == ([], "covered", 0)
    assert pick(THREE_DAYS, "2026-12-01", "2026-12-02") == ([], "not_reached", 0)
    assert pick(THREE_DAYS, "2026-12-01", "2026-12-02", top=True) == ([], "history_start", 0)


def test_a_list_that_starts_with_day_since_may_lack_its_top():
    assert pick(THREE_DAYS, "2026-12-08", "2026-12-08") == (["a", "b"], "not_reached", 0)
    above = msgs("earlier, 8:00 AM", "December 8, 2026", "a, 9:00 AM")
    assert pick(above, "2026-12-08") == (["a"], "not_reached", 1)


def test_future_day_is_covered_and_empty():
    assert pick(THREE_DAYS, "2027-01-01") == ([], "covered", 0)


def test_newer_messages_may_be_unloaded_when_not_at_the_bottom():
    assert pick(THREE_DAYS, "2026-12-20", bottom=False) == ([], "not_reached", 0)
    assert pick(THREE_DAYS, "2026-12-12", "2026-12-12", bottom=False)[1] == "not_reached"
    assert pick(THREE_DAYS, "2026-12-08", limit=1, bottom=False)[1] == "not_reached"
    # A later message is loaded, so the range's newest end is there.
    assert pick(THREE_DAYS, "2026-12-10", "2026-12-10", bottom=False)[1] == "covered"


def test_only_until_needs_the_start_of_the_history():
    assert pick(THREE_DAYS, until="2026-12-08")[1] == "not_reached"
    assert pick(THREE_DAYS, until="2026-12-08", top=True) == (["a", "b"], "history_start", 0)


def test_limit_applies_after_the_filter_and_is_visible():
    assert pick(THREE_DAYS, "2026-12-09", "2026-12-10", limit=1) == (
        ["notice without a time"], "limit_reached", 0
    )  # fmt: skip
    assert pick(THREE_DAYS, "2026-12-09", "2026-12-10", limit=2)[1] == "covered"  # exactly all
    assert pick(THREE_DAYS, "2026-12-08", limit=5)[1] == "limit_reached"  # maybe more above
    assert pick(THREE_DAYS, "2026-12-08", limit=5, top=True)[1] == "history_start"
    assert pick(THREE_DAYS, "2026-12-08", limit=4, top=True)[1] == "limit_reached"


def test_undated_messages_are_counted_when_they_may_match():
    top = msgs("x, 8:00 AM", "y, 8:01 AM", "December 10, 2026", "c, 9:00 AM")
    assert pick(top, "2026-12-01", "2026-12-05") == ([], "not_reached", 2)
    assert pick(top, "2026-12-10") == (["c"], "not_reached", 2)
    assert pick(top, "2026-12-11") == ([], "covered", 0)  # they are not after December 10
    assert pick(msgs("x, 8:00 AM"), "2026-12-01") == ([], "not_reached", 1)


def test_an_unknown_separator_never_inherits_a_neighbours_day():
    mixed = msgs("December 8, 2026", "a, 9:00 AM", "12/9", "z, 9:00 AM", "December 12, 2026",
                 "d, 9:00 AM")  # fmt: skip
    # "12/9" may be a message sent on December 8.
    assert pick(mixed, "2026-12-08", "2026-12-08", top=True) == (["a"], "history_start", 1)
    assert pick(mixed, "2026-12-01", "2026-12-07", top=True) == ([], "history_start", 0)
    assert pick(mixed, "2026-12-09", "2026-12-10") == ([], "covered", 1)
    assert pick(mixed, "2026-12-12") == (["d"], "covered", 1)


def test_todays_date_typed_below_a_partly_loaded_day_is_no_proof():
    items = msgs("x, 9:00 AM", "y, 9:00 AM", "December 20, 2026", "c, 9:00 AM")
    assert pick(items, "2026-12-20", "2026-12-20") == (["c"], "not_reached", 2)
    full = ["December 19, 2026", "a, 9:00 AM", "December 20, 2026", *items]
    assert pick(full, "2026-12-20", "2026-12-20") == (["x", "y", "c"], "covered", 0)


def test_a_date_typed_right_below_a_separator_does_not_replace_it():
    items = msgs("December 18, 2026", "z, 9:00 AM", "December 19, 2026", "a, 9:00 AM",
                 "December 20, 2026", "December 19, 2026", "b, 9:00 AM")  # fmt: skip
    assert pick(items, "2026-12-20", "2026-12-20") == ([], "covered", 1)


@pytest.mark.parametrize("typed", ["昨天", "Yesterday", "12/10", "December 1, 2026", "2027/1/5"])
def test_a_message_that_looks_like_a_date_hides_nothing(typed):
    items = msgs("December 18, 2026", "z, 9:00 AM", "December 19, 2026", "a, 9:00 AM",
                 "December 20, 2026", "q, 9:00 AM", typed, "b, 9:00 AM", "c, 9:00 AM")  # fmt: skip
    picked, coverage, undated = pick(items, "2026-12-20", "2026-12-20")
    assert picked == ["q"] and coverage == "covered" and undated == 2


def test_a_typed_past_date_does_not_misdate_the_days_after_it():
    items = msgs("December 8, 2026", "a, 9:00 AM", "December 15, 2026", "b, 9:00 AM",
                 "December 9, 2026", "c, 9:00 AM", "December 10, 2026", "d, 9:00 AM")  # fmt: skip
    assert pick(items, "2026-12-09", "2026-12-10") == (["c", "d"], "covered", 1)
    assert pick(items, "2026-12-15", "2026-12-15") == ([], "covered", 0)
    assert pick(items, "2026-12-08", "2026-12-08", top=True)[2] == 1


def test_yesterdays_date_typed_today_leaves_both_uncertain():
    items = msgs("December 18, 2026", "z, 9:00 AM", "December 19, 2026", "a, 9:00 AM",
                 "December 20, 2026", "q, 9:00 AM", "December 19, 2026", "b, 9:00 AM")  # fmt: skip
    assert pick(items, "2026-12-20", "2026-12-20") == ([], "covered", 2)
    assert pick(items, "2026-12-19", "2026-12-19") == (["a"], "covered", 2)


def test_conflicting_dates_prove_nothing():
    """One real separator and one typed date: no telling which is which."""
    items = msgs("December 20, 2026", "q, 9:00 AM", "December 1, 2026", "b, 9:00 AM")
    assert pick(items, "2026-12-10", "2026-12-15") == ([], "not_reached", 2)


def test_oldest_and_empty_list():
    s = dates.select(THREE_DAYS, 5, days("2026-12-01"), True)
    assert s.oldest == date(2026, 12, 8)
    empty = dates.select([], 5, days("2026-12-01"), True)
    assert (empty.picked, empty.coverage, empty.oldest) == ([], "not_reached", None)
