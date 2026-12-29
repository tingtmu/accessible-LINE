# 031: Say when a read may not include the newest messages

## Context
Jumping to an old message in LINE (a search result; probably also a tapped quote) replaces the
loaded history by a slice around it, without the newest messages (research/search-and-capture.md,
"A jump leaves a detached slice of history"). `read_messages` then returns the end of that slice as "the
latest messages" and says nothing. An agent answers from old messages.

The accessibility tree shows no known difference between "scrolled up a little, newest loaded" and "a slice
without the newest". Both have one visible sign: the last loaded item is below the list's lower edge
(`_at_bottom` is false). Dated reads already use it (`coverage: not_reached`, plan/029); plain reads do not.

## Decision
Tell, do not move. The hard rule of plan/008 stays: never scroll a chat the user has scrolled.

- New optional field `may_miss_newest: true` on `MessagesRead`, only for a read without dates, only when the
  list has items and was not at its bottom. Absent otherwise (like `undated`), so ordinary results do not change.
- Not for dated reads: `coverage` says it, and a range that lies inside the slice is truly `covered`.
- `_loaded` reads the names and checks the bottom **before and after**: the user may jump away or come back in between.
  Dated reads use it too (they checked only after).
- `_read_older` climbs only from the bottom, so its results carry no flag.
- Tool text: these may not be the latest messages; do not present them as such; ask the user to scroll that chat
  to the bottom, then read again. `attachment_number` 1 is then the newest *loaded* one.

## Not done
- Scrolling down for the user: it loses their place. (Changed by plan/033 for a chat covered by another program.)
- A new error code: the messages are real and may be what the user is looking at.
- `view_attachment` in code: its tool text now says that 1 is the newest *loaded* one and to read first.
- A second look after a short wait before setting the field: no false sample was seen live (below).
- The end of a slice would look like the bottom (a dated read would say `covered`). Not seen live (below); dragging
  the scrollbar to the end was not tried.

## Tests
- Unit: scrolled up → flag, no wheel, also with enough messages loaded; at the bottom, after a climb, an empty
  chat and a dated read → no flag; through the MCP client against the output schema.
- Live, test group, LINE behind: at the bottom no flag; after a search jump the flag; after scrolling down
  no flag and the newest message is there. Send in the jumped state: `sent`, not `unconfirmed` (observe only).

## Live checks before the change (test group, 2026-12-29)
- Going down from a jumped slice, one notch every 0.7 s: LINE loaded more about 1,650 px before the end, twice, and
  no sample was at the bottom without the newest message.
- Two replies arriving in a popped-out window behind other windows: the list was at its bottom in every sample.
- A send in the jumped state: `sent` in 0.8 s; LINE went back to the bottom with the newest messages.

## Live results after the change
At the bottom and after a climb: no field. After a jump: `true`, nothing scrolled. Scrolled down again: no field, newest
message there. `scripts/smoke.py`: OK. Not checked: `main_window_switched`, and a new window with more unread
messages than fit; if LINE is still scrolling there, the field may appear for nothing (safe side).

## Files
`results.py`, `line_ui.py`, `server.py` (tool text), `README.md`, `README.zh-TW.md`, `CHANGELOG.md`, tests.
