"""Date filter of `read_messages` (plan/029). Pure: no UI, no clock.

A message's day comes only from LINE's date separator above it (`parsing.parse_messages`). A
separator that does not name one certain day leaves its messages undated: they are counted,
never guessed. A message without a time that is only a date ("December 1, 2026") looks like a
separator too, so days that do not fit the chat's order are not trusted either.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from . import parsing
from .errors import LineError
from .parsing import Message
from .results import Coverage

_ISO = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
# Searched in text that already matched `parsing.DATE_RE` as a whole. A day without a year or in
# an ambiguous order (10/12/2026) matches neither.
_MONTH_NAME = re.compile(r"([A-Z][a-z]{2})[a-z]*\.? ([0-9]{1,2}), ([0-9]{4})$")
_YEAR_FIRST = re.compile(r"([0-9]{4})[年/.-]([0-9]{1,2})[月/.-]([0-9]{1,2})(?![0-9])")


@dataclass(frozen=True)
class DateRange:
    """Inclusive local days. A separator later than `today` is not trusted."""

    since: date | None
    until: date | None
    today: date


@dataclass(frozen=True)
class Selection:
    picked: list[Message]
    coverage: Coverage
    undated: int  # left out: the date is unknown but may be in the range
    oldest: date | None  # the oldest dated message loaded


def parse_range(since: str | None, until: str | None, today: date) -> DateRange | None:
    """The filter of a call, None without one. Raises `invalid_date_range`."""
    if since is None and until is None:
        return None
    first, last = _parse_day("since", since), _parse_day("until", until)
    if first and last and first > last:
        raise LineError("invalid_date_range", "since is later than until")
    return DateRange(first, last, today)


def _parse_day(key: str, value: str | None) -> date | None:
    if value is None:
        return None
    try:
        if not _ISO.fullmatch(value):  # fromisoformat also takes 20261210 and 2026-W50-4
            raise ValueError
        return date.fromisoformat(value)
    except ValueError:
        raise LineError("invalid_date_range", f"{key} must be a real day as YYYY-MM-DD") from None


def separator_day(text: str) -> date | None:
    """The day a date separator names, or None when it is not certain. "Yesterday" and the like
    are not: LINE was never seen to use them here, but a message can be that one word."""
    try:
        if m := _MONTH_NAME.search(text):
            return date(int(m[3]), _MONTHS.index(m[1].lower()) + 1, int(m[2]))
        if m := _YEAR_FIRST.match(text):
            return date(int(m[1]), int(m[2]), int(m[3]))
    except ValueError:  # e.g. February 30
        pass
    return None


def message_days(items: Sequence[str], today: date) -> list[date | None]:
    """The day of each message in the list's item names (the same split as
    `parsing.parse_messages`), None when not certain. Separators run from old to new, so only
    those in every longest such run count; a date typed as a message falls out of it. Two in a
    row with no message between them both count."""
    named: list[date | None] = [None]  # above the first separator
    sizes = [0]
    for raw in items:
        if parsing.DATE_RE.fullmatch(raw.strip()):
            named.append(separator_day(raw.strip()))
            sizes.append(0)
        else:
            sizes[-1] += 1
    at = [i for i, d in enumerate(named) if d and d <= today]
    seq = [d for d in named if d and d <= today]
    n = len(seq)
    left, right = [1] * n, [1] * n  # longest run ending / starting at each separator
    for i in range(n):
        left[i] += max((left[j] for j in range(i) if seq[j] <= seq[i]), default=0)
    for i in reversed(range(n)):
        right[i] += max((right[j] for j in range(i + 1, n) if seq[j] >= seq[i]), default=0)
    best = max((a + b for a, b in zip(left, right, strict=True)), default=0)
    ranks = [a for a, b in zip(left, right, strict=True) if a + b == best]
    sure = {
        at[i]: seq[i] for i in range(n) if left[i] + right[i] == best and ranks.count(left[i]) == 1
    }
    return [sure.get(i) for i, size in enumerate(sizes) for _ in range(size)]


def select(
    items: Sequence[str],
    limit: int,
    days: DateRange,
    at_bottom: bool,
    reached_top: bool = False,
) -> Selection:
    """The newest `limit` messages in the range, and how much of the range `items`
    (the message list's item names) proves.
    `at_bottom`: the list was seen at its bottom, so nothing newer waits to be loaded."""
    msgs = parsing.parse_messages(list(items))
    known = message_days(items, days.today)
    matches = [
        m
        for m, d in zip(msgs, known, strict=True)
        if d and not (days.since and d < days.since) and not (days.until and d > days.until)
    ]
    past_until = days.until and any(d and d > days.until for d in known)
    coverage: Coverage
    if not at_bottom and not past_until:
        coverage = "not_reached"  # newer messages may not be loaded
    elif len(matches) > limit:
        coverage = "limit_reached"
    elif _covers_since(known, days.since):
        coverage = "covered"
    elif reached_top:
        coverage = "history_start"
    elif len(matches) == limit:
        coverage = "limit_reached"
    else:
        coverage = "not_reached"
    return Selection(
        picked=matches[-limit:],
        coverage=coverage,
        undated=_undated_in_range(known, days),
        oldest=next((d for d in known if d), None),
    )


def _covers_since(known: list[date | None], since: date | None) -> bool:
    """Every message from `since` on is loaded: an older one is. The separator of day `since`
    alone is no proof: the list may start inside that day, or it may be a typed date."""
    return since is not None and any(d and d < since for d in known)


def _undated_in_range(known: list[date | None], days: DateRange) -> int:
    """Undated messages the range cannot be ruled out for: they lie between the known days
    around them, both included, since what looked like a separator may have been a message."""
    count = 0
    after: date | None = None  # the next known day below
    upper: list[date | None] = []
    for d in reversed(known):
        after = d or after
        upper.append(after)
    before: date | None = None
    for d, hi in zip(known, reversed(upper), strict=True):
        before = d or before
        if d is None:
            too_old = days.since and hi and hi < days.since
            too_new = days.until and before and before > days.until
            count += not (too_old or too_new)
    return count
