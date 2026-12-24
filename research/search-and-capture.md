# Read by date, in-chat search and background capture (probed 2026-12-24)

Popped-out Keep Memo, LINE 26.6, English UI. The window was fully covered by other windows and
LINE was in the background; the foreground window never changed.

## Read by date
- `LineUi.read(..., limit=300)`: 47 messages in 3.6 s, start of chat reached. All 47 had a
  `date` (17 distinct, spanning about seven months); 33 had a `time`.
- So a date filter needs no new UI work within what scrolling can load (10 s budget, 300 cap).

## In-chat search
- Header `LcButton` "Search chat". The usual `LivePoster.click` did **nothing**; move, down and
  up posted 0.3 s apart worked. Same for the buttons inside the bar.
- The bar has an `Edit LcTextField`, "Calendar" and "Close search bar". A posted click on the
  field plus `WM_CHAR` filled it; the composer stayed empty.
- Posted Return ran the search: an `LcText` counter ("1/1"), "Previous", "Next" and
  "Open search result" appeared.
- "Calendar" opens a separate `MessageCalendarWindow` whose day cells are `DataItem`s named
  `YYYY-MM-DD`. A posted Escape closed it.
- "Close search bar" failed once right after the calendar closed and worked on a retry.

## Background capture
- `PIL.ImageGrab.grab(window=hwnd)` (Pillow 13.0, `PrintWindow`) captured the covered window at
  full size. A crop to our message item's UIA rect showed the text and line breaks correctly.
- Only that crop was saved (`.tmp/capture_ours.png`); the rest was dropped in memory.

## Photo and file bubbles (test items in Keep Memo)
- A photo's thumbnail is captured, but small (about 225x95 px in a 375 px wide window): large
  shapes are visible, small text is barely readable.
- A file bubble shows name, size and expiry only, never its content.

## Calendar date jump
- A posted click on a day cell scrolled the list to that date (visible dates went from the latest
  day to the chosen one and its neighbours). The calendar window stayed open; posted Escape
  closed it. Posted wheel messages returned to the bottom.
- Every Keep Memo message was already loaded (66 items before and after), so loading unloaded
  history by a jump is **not** tested.
- The first search or calendar click is sometimes ignored: check the result and retry.
- **The calendar takes the foreground: do not use it.** A run that started with LINE in the
  background logged it after each click: unchanged through "Search chat", then LINE was the
  foreground window right after the posted click on "Calendar" (no user input for over 20 s),
  and stayed there to the end. This breaks the never-take-focus rule.

## Search result jump (usable)
Script `.tmp/search_jump.py`: search bar, keyword, posted Return, then "Previous". The
foreground never changed to LINE.
- Keep Memo: counter "24/24", each "Previous" moved one result and scrolled the list to it
  (December 24 back to December 18 over eight steps). All of it was already loaded.
- Test group: the jump **loaded older history** (35 to 48 items, oldest date December 17 to
  December 10). Loaded items stayed after closing the bar and returning to the bottom.
- The first "Previous" click was ignored both times: check that the counter moved.
- Not known: which visible message is the matched one (compare the text with the keyword).

## Why no calendar is needed
Read messages carry dates, so "by date" is a filter. The calendar is only a shortcut past
unloaded history. Today's per-call limits are our own constants, not LINE's: `MAX_LIMIT = 300`
(server.py) and `SCROLL_BUDGET = 10.0` s (line_ui.py), chosen in plan/008. A date filter should
apply before the 300 cap; how far repeated or longer scrolling reaches is not measured.

## Scroll speed (a real group, read-only with the user's approval; popped out, LINE behind)
`.tmp/speed_probe.py`; counts, dates and seconds only. Default 10 s budget, `limit` uncapped.

| Pass | Messages before → after | Up | Back | Total | Reached top |
|---|---|---|---|---|---|
| first | 31 → 103 (40 → 131 items) | 8.4 s | 3.2 s | 11.6 s | yes |
| again, all loaded | 103 → 103 | 8.5 s | 3.2 s | 11.8 s | yes |

- "Up" includes the 2 s wait that decides the top is reached. So about 6.4 s for 103 messages,
  roughly **16 messages/s**, loaded or not: scrolling is the cost, not loading. A second read
  climbs from the bottom again and does not get farther.
- Estimate (linear, not measured): 10 s reaches about 160 messages, so the budget binds before
  the 300 cap; 300 messages need about 20 s. Reading the list's names took 0.03 s at 40 items
  and 0.09 s at 131, and every scroll step does it, so long histories will be slower.
- This group's whole reachable history (103 messages, back to November 4) fits today's limits.
  Not known whether that is its first message or what this PC holds.
- The freshly popped-out window was **not at the bottom**, and `read` then does not scroll at
  all (`scrolled: false`). The cause (unread marker, or the user's own scrolling) is not
  verified; the probe posted wheel-down first.

## Not verified
- A long chat; more than a few results in a group; read marks after a jump; zh-TW labels.
- Capture of a sticker; a minimized window; items outside the viewport.
- A captured image cannot go through `redact.py`: decide consent and default before building.

Probe scripts (gitignored): `.tmp/date_probe.py`, `search_probe.py`, `search2_probe.py`,
`cal_probe.py`, `capture_probe.py`.
