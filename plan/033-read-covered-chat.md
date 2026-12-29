# 033: Bring a covered chat back to its bottom before a read

## Context
A chat that is not at its bottom (the user scrolled up or jumped to an old message, then went on to something else)
gives reads with `may_miss_newest: true` (plan/031) until the user scrolls it down by hand. Often nobody is looking at
that chat: another program's window covers it. The user asked for a small, simple fix.

## Decision
In `read`, before reading: if the list is not at its bottom, LINE is in the background, and the centre of the list is
covered by another program's window, wheel down to the bottom first. Otherwise nothing changes: nothing moves, and
the flag (or `coverage: not_reached`) tells.

- **This relaxes plan/008, "never scroll a chat the user has scrolled up"**, and what plan/031 lists as "Not done". The
  rule is now: never while the user can see it. `search_messages` and `view_attachment` keep refusing.
- Covered: `root_at(centre)` is a window that is not LINE's. 0 (nothing there) is not covered. Checked again before each
  step down, so it stops when the user brings the chat back.
- Goes on until nothing has moved for 2 s (or 26 s after the start): after a jump the end of the loaded part looks like the
  bottom while LINE is still loading. So such a read takes about 2 s longer; one that cannot get down stops there too.
- Dated reads get it too: it is the same line of code, before the names are read.
- Not for a window that was just popped out or switched to: its list may still be loading.
- No new setting, field or timer. If the bottom is not reached, the flag says so as today.

Accepted by the user: they lose their place in a chat they scrolled up and then covered; only the centre is checked, so
a partly covered chat may be scrolled.

## Tests
- Unit: covered → scrolled, no flag, newest message; also after a jump (newer history loads late), dated, and in the main
  window. Visible, LINE in front, another LINE window on top, uncovered midway, bottom not reached → flag; the first
  three without a wheel message.
- Live, test group: scrolled up and covered; after a search jump and covered; visible.

## Live results (test group, 2026-12-29, LINE behind, foreground unchanged)
- Covered and scrolled up: newest message returned, no flag; the same for a dated read.
- After a search jump (71 messages loaded, the newest not among them): visible → flag, not moved. Then covered → LINE loaded the rest:
  108 loaded, the newest message returned.
