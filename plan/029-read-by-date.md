# 029: Read messages by date (`since` / `until`)

## Context
`read_messages` returns only the latest `limit` messages (max 300), so an Agent asked "what did
we agree on December 10?" cannot get there. Live probes (2026-12-24,
`research/search-and-capture.md`): read messages already carry the date of LINE's date separator,
and scrolling loads older history at about 16 messages/s, so this is a filter plus a stop
condition, not a new UI mechanism. LINE's search calendar takes the foreground: never used.

Out of scope: in-chat keyword search, the calendar, image capture.

## Interface
`read_messages(chat_name, limit=20, since=None, until=None)`

- **Format**: `YYYY-MM-DD` only, the PC's local calendar days. No times (a separator is a day; the
  message time is best effort), no "today": the description points to `get_status.local_time`.
  `date.fromisoformat` also takes `20261210` and `2026-W50-4`, so a regex checks the shape first.
- **Inclusive** on both ends; one day is `since == until`; either may be left out.
- Bad format, impossible date or `since > until`: new fixed code `invalid_date_range` with a
  developer-written detail that never repeats the input. Checked after the read permission,
  before any UI call. A future date is valid and simply matches nothing.
- `limit` applies **after** the filter: the newest `limit` messages in the range. The default
  stays 20 (small results by default); the description says to pass 300 for a whole day.

New `MessagesRead` fields (so also in `ReadMessagesResult`), only present when `since` or `until` was given:

| Field | Meaning |
|---|---|
| `coverage: "covered"` | Everything in the range was loaded and returned: count 0 means no messages |
| `coverage: "history_start"` | Scrolled to the oldest message LINE shows on this PC; the range starts before it (or has no `since`) |
| `coverage: "limit_reached"` | More (or possibly more) than `limit` match; the newest are returned |
| `coverage: "not_reached"` | An end of the range is not proved loaded: messages may be missing |
| `oldest_loaded` | ISO date of the oldest dated message loaded: how far back the read got |
| `undated` | Number of messages left out because their date is unknown but may be in the range |

`scrolled` / `reached_top` do not suffice: `reached_top: false` is also the normal result of a
successful date read, and neither shows that `limit` cut the range. `reached_top` is best effort
(2 s without growth, and maybe only what this PC holds), so it gives `history_start`, never `covered`.

## Dates (`dates.py`, new, pure)
`parsing.parse_messages` stays as it is: `date` is the separator text, unchanged on the wire.
`separator_day(text)` turns that text into a day:
- Full dates: `December 10, 2026` / `Thu, Dec 10, 2026` (live en), `2026年12月10日` (live zh-TW),
  `2026/12/10`, `2026-12-10`, `2026.12.10`, each with an optional weekday.
- Everything else is **unknown**, not guessed: no year (`12/10`, `12月10日`), an ambiguous order
  (`10/12/2026`), an impossible date, a day after today, and `Today` / `Yesterday` / `今天` / `昨天`
  (`DATE_RE` allows them, but they were never seen in LINE 26.6's message list).

**A message can look like a separator** (diff review): `parse_messages` takes any item that is only
a date, and some items carry no time (14 of 47 in Keep Memo), so a message "昨天" or
"December 1, 2026" would re-date everything below it. So a separator is trusted only if it is part
of every longest old-to-new run of separators; the messages below any other become undated.
Left over: a typed past date that fits the order, or several that outvote the real ones, is still
believed (it cannot be told apart), and
the date-like message itself is not returned at all, with or without a filter (existing
`parse_messages` behaviour, a follow-up).

A message is undated when no separator precedes it in the loaded items (top of a partly
loaded day) or its separator is unknown. It is never dated from its neighbours. The neighbours only
bound it, both ends included: what looks like a separator may be a message of the same day. If that rules the range out it is ignored; otherwise it is
left out and counted in `undated`. Reading again without dates returns it.

`covered` needs proof in the loaded items: a message dated before `since`. The separator of day
`since` itself proves nothing (LINE may show one above a partly loaded day, or it is a typed date);
the cost is at most one more scroll step, or `history_start` instead.
The newest end needs proof too (review finding 1): the list is at its bottom when read, or a
message dated after `until` is loaded. Otherwise `not_reached`, whatever else holds: LINE may
have opened the chat at an unread marker with newer messages not loaded yet.
`undated > 0` does not change `coverage`; the description says to read both.

## Scrolling (`line_ui.py`)
- `read(..., days: DateRange | None = None)`. Scroll while `coverage` would be `not_reached`,
  instead of `count < limit`. So it stops at `since`, or once `limit` matches are loaded (older
  ones would not be returned). Nothing else changes: same guard, hit-test, "user scrolled up", main-window
  chat checks and scroll-back. If scrolling is skipped or aborted, the loaded messages are
  filtered and `coverage` says `not_reached` unless they prove more.
- The two-identical-reads check of a new window still compares **unfiltered** messages: two
  empty filtered results would look stable while the list is still loading.
- The filtered result is built from the item names already read, without reading the list twice; the
  guard and header re-check around the final read stay.
- `reached_top` of a dated read is false when the read at the top was thrown away (user input or
  another chat). Without dates the old behaviour stays: it is then still true with only the
  first messages returned (existing bug, a follow-up).

### Budget
| | now | new |
|---|---|---|
| `SCROLL_BUDGET` (up) | 10 s | 20 s |
| Back | 10 s (same constant) | 20 s (same constant) |
| `SCROLL_UP_BY` (up ends by this long after the read began) | - | 26 s |
| `SCROLL_BACK_BY` (the way back ends by) | - | 40.5 s |
| `READ_TIMEOUT` | 45 s | 45 s |

- 20 s is about 300 messages by linear estimate (probably fewer: each step re-reads the list), so
  the existing cap comes within reach. It applies to calls without
  dates too: only those that ask for more than about 160 messages and did not get them today.
- Back took half as long as the climb (3.2 s for 6.4 s), so a full climb needs about 11 s back;
  it gets about 18 s normally and at least 12 s after a slow pop-out.
  A budget too short here would park the chat in old history, which later reads take for the
  user's own scrolling.
- Worst case: LINE mutex 3 s + up ends by 26 s + one last step (2 s wait for growth plus reading) +
  back 12 s = about 43.5 s < 45 s. A slow pop-out (idle wait 5 s, search, switch, window,
  hand-back, settling: up to about 25 s) eats into the climb, not into the way back.
- A longer read holds the LINE mutex longer: a Scheduled message due meanwhile is retried a
  minute later, so one with a 1-minute Send window could be missed (possible before, now likelier).
- Codex's default `tool_timeout_sec` is 60 s, so `READ_TIMEOUT` must not grow much.

## A freshly popped-out window that is not at the bottom
`_read_older` returns at once when the last item's bottom is below the list (`items[-1].rect()[3] >
bottom + EDGE_PX`), taken as "the user scrolled up". From the code, three causes fit the probe:
1. LINE opens a chat with unread messages at its unread marker, not at the bottom.
2. Layout: `_read_stable` compares names only, never rects, and the scroll check reads the rects
   once. A list still being laid out or still jumping to the bottom looks scrolled up.
3. The user really scrolled (the probe's window was not opened by the same call).

The code cannot tell them apart and the fixes differ (scroll down for 1, wait for 2, nothing
for 3), so **no behaviour change here**: the result says `not_reached` with `scrolled: false`, and the
description says to ask the user to scroll. Live check 4 decides the follow-up. A second useful
fact: loaded items stay in the tree, so if the user scrolls the chat up to the wanted date, the
next read covers it without scrolling.

## Files
`dates.py` (new), `errors.py`, `results.py`, `line_ui.py` (read half), `server.py`
(`read_messages`), README.md / README.zh-TW.md (tool table, "Older messages"), `scripts/smoke.py` (one
dated read, one invalid), tests: `test_dates.py` (new), `test_scroll.py`, `test_server.py`,
`test_results.py`. The send path is not touched (plan/028 runs in parallel).

## Live checks (one LINE, when scheduled)
1. `scripts/smoke.py` (Keep Memo): the dated read returns only that day, `coverage: covered`,
   background unchanged; `limit: 150` still scrolls and returns to the bottom.
2. Keep Memo, a day known to have none between two days that do: count 0, `covered`. A day before the first
   message: count 0, `history_start`, `oldest_loaded` right.
3. First, because it decides whether `undated` matters: scroll a busy day partly loaded; does
   the top of the loaded items carry a separator? If not, a `since` = today read of a busy
   group returns count 0 with a large `undated`, and the design needs another look.
   Then a long chat, `since` further back than 20 s of scrolling: `not_reached`, total time under 45 s,
   chat back at the bottom, time of the way back.
4. Pop a chat out with and without unread messages; log the last item's bottom against the list's at 0, 0.5, 1,
   2, 3 s with no user input: settles by itself → cause 2, stays → cause 1.
   Also whether the item count or the newest date grows when scrolling down.
5. Which items have no time (plain text among them, or only media)? Masked shapes only.
6. zh-TW UI: one dated read. A message sent today and yesterday: is the separator a full date?

## Live results (2026-12-28, LINE 26.6)
Read-only; counts, dates and seconds only. The foreground never changed during a dated read.
- Keep Memo, the test group and a real group: one day, an empty day and `limit_reached` as expected.
  Check 3: the loaded items always began with a separator, `undated` was 0 everywhere.
- Real group, `since` far back: 31 loaded messages grew to 109, `history_start`, 12.3 s, back at the
  bottom. With the budget cut to 3 s in the test process: `not_reached`, 5.5 s, back at the bottom.
- Check 4, without unread messages: at the bottom at 0, 0.5, 1, 2 and 3 s after the pop-out.
- Check 5: 5 of 109 messages had no time, none of them recognized as media.
- Check 6, zh-TW UI: separators are full dates (`2026年12月28日` for today); 53 messages,
  `covered`, empty day and `history_start` right. A "yesterday" separator was not seen.
- With another LINE window over the list, `read` does not scroll (`not_reached`); the tool
  description now says so.
- Pop-out with 1 and with 2 unread messages (2026-12-29, test group): at the bottom from 0 to 5 s, `read` scrolls.
- Open: a climb that uses the whole 20 s; a pop-out with more unread messages than fit on the screen.
