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
- `PIL.ImageGrab.grab(window=hwnd)` (Pillow 13.0, a `BitBlt` of the client area, research/mcp-image-results.md) captured the covered window at
  full size. A crop to our message item's UIA rect showed the text and line breaks correctly.
- Only that crop was saved (`.tmp/capture_ours.png`); the rest was dropped in memory.

## Photo and file bubbles (test items in Keep Memo)
- A photo's thumbnail is captured, but small (about 225x95 px in a 375 px wide window): large
  shapes are visible, small text is barely readable.
- A file bubble shows name, size and expiry only, never its content.

## Photos, a video and stickers (Keep Memo, 2026-12-28)
`.tmp/t030/probe.py`, with the user's approval: three synthetic photos, a short video and two
stickers, all sent by the user; LINE in the background at 96 DPI. The foreground never changed.

| Item | Row height, list 375x273 | Row height, list 620x699 | Shown at |
|---|---|---|---|
| portrait 1080x1440 | 384 | 384 | about 254x338 |
| landscape 1440x1080 | 236 | 245 | about 255x190, 266x199 |
| tall 1080x2340 | 384 | 384 | about 155x338 |
| video, 5 s | 214 | 221 | about 256x158, 267x166 |
| stickers | 170, 180 | 170, 180 | clear at both sizes |

- LINE caps the thumbnail at about 267x338, so a wider window gains nothing. A **taller** one
  matters: a list lower than the row (384) cuts a portrait photo.
- Text 32 px high in a 1080 px wide photo was still readable. The earlier "barely readable" came
  from one very wide screenshot.
- A video shows a darkened cover frame with a play mark and its length, never its content.
- Names: `Video message, Video duration 5 seconds, <file name>, <time>` for an own video; an own
  sticker has an empty body, still or animated alike.
- Rows touch (gap 0) and do not overlap. LINE draws over them: a round scroll-down button at the
  lower right while scrolled up, and a date chip at the top that fades out.
- Scrolling with posted wheel messages brought every item into view (10 to 15 notches), then the
  list went back to the bottom. One capture took 2 to 8 ms.
- Two captures 0.4 s apart were identical for some items and not for others (the overlays, or a
  scroll still moving), so equal captures cannot be the test for "ready".

### A reply (Keep Memo, a sticker as the reply, 2026-12-28)
The crop shows the quoted sender's name, picture and text above the sticker, so an image of a reply can carry
text that redaction never saw. Its Name differs (research/line-uia-tree.md): replies get no number.

### Someone else's photo (2026-12-28)
One photo in a popped-out group at 150 %, read-only at the user's request; the image was deleted.
- `<sender>, Photos, <time>`, no file name. The crop shows the sender's picture and name, the photo and LINE's
  Save / Share / Send to Keep Memo labels.
- UIA rects can lie 1 px outside the window at 150 % (list left 931, client left 932): allow for it.

### Several photos sent together (Keep Memo, 2026-12-28)
Three photos sent at once are **one** list item, `Photos, <one file name>, <time>` (nothing says there are more),
drawn as a collage: each is cropped to its tile (one wide on top, two below; 375 px high at 150 %).

### Display scale 150 % (2026-12-28)
At 144 DPI rows are 1.5 times as high in pixels (photo 576, video 321, stickers 270 and 255) and
thumbnails have more pixels: the 267x338 cap is for 100 %. Capture and crop work unchanged. In a list only
369 px high, a photo row does not fit and is captured in part.

### Someone else's sticker (2026-12-28)
One group item, read-only at the user's request; masked shapes only, the crop was deleted.
- Name `<sender>, , <time>`: an empty body after the sender, so it can be told from text.
- The row was 339 px high (a large sticker). The crop shows the sender's picture and name, the sticker,
  clearly, and LINE's reaction button.
- The last row ended 1 px below the list while at the bottom: "fully in view" needs the `EDGE_PX` tolerance.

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
- Which visible message is the match: see the next section.

## Matching a result to its message (test group, popped out, LINE behind, English UI, 2026-12-29)
Scripts `.tmp/t031/`. About 95 messages, own synthetic texts plus fixed bot replies. LINE never took the
foreground during a search (a pop-out does, with hand-back).
- **The match is centred**: its middle was exactly on the middle of the message list, also for a 619 px message
  in a 311 px list. **Not near the bottom**, where the list cannot scroll that far (the newest messages): there the
  text has to decide. The top end was not tested.
- The counter counts from the oldest ("43/43" is the newest). Rank by text only works on the body: a sender name in
  an item's text also contained the keyword and gave two false hits.
- LINE's rules: case-insensitive; Latin words match from the start of a word ("Search" finds "SearchProbe",
  "archPro" does not); Chinese matches inside a run; a phrase with a space works. No hit: no counter appears.
- Not every message is found: a word in 1 of 9 own messages tried gave no result (cause unknown; an emoji precedes it).
- Return jumps to the newest result. The first "Previous" click is often ignored (again seen). "Next" is disabled at the
  newest result; clicking it there once made the counter and buttons vanish (not reproduced): do not click it.
- Time: about 4 s from opening the bar to the first result, about 1.5 s per "Previous", with the probe's own waits.

### The bar by structure, and how it takes input (2026-12-29, plan/032)
Keep Memo and the test group, popped out, English UI; the zh-TW UI works the same. Scripts `.tmp/t032/`.
- Bar: a child Group of `ChatMessageView` with `Group > Edit LcTextField`; its direct Buttons are, in order, "Open search
  result" (only with a result), "Calendar", "Close". In the inner Group a Group holds the counter (`LcText`) and the Buttons
  Previous and Next (disabled at the newest). The list's top moves down while the bar is open.
- Opener: the `LcButton` right before the header's only Group; "Start a call" (`LcImage`) and the rest come after it.
- **The first click on each newly shown button is ignored**, at 0.05 to 0.3 s between move, press and release, also after
  hovering or a cancelled press. The second works within 0.2 s, and so do later ones on that button. With no pause between
  the three messages no click worked at all.
- Opening the bar puts the caret in its field. Counter 0.4 s after Return; hit centred 0.2 s after a step. 44 "Previous" in
  a row: no miss, at most 0.4 s each.
- Return steps to the next older hit only after a click on "Previous"; else it stays on the same one.
- A posted Escape closes the bar at once, also after "Previous". Without a bar it closes the window.
- With no hit nothing appears.
- Misses are whole messages, not words: of 13 words tried, all 8 not found were in two messages (one holds an emoji).

### A jump leaves a detached slice of history
- A jump to a result that is not loaded **replaces** the list by a slice around it: 41 messages, numbers 22 to 62 of 95,
  without the newest. It stays so after the bar is closed.
- Way back: wheel down to the bottom loads the rest (1.7 s here); or close and reopen the window.
- `read(limit=5)` in this state returns five old messages; since plan/031 it adds `may_miss_newest`. A user's own search in a popped-out chat leads there too.
- Scrolling down, LINE loads the next part about 1,650 px before the end. A send brings the list back to the bottom.

### Closing a popped-out window
A posted Escape closes it in the background (tried with an empty input and no search bar), and the
chat's unread badge drops to 0 about 2 s later.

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
- Capture of a minimized window; someone else's photo or video; photos sent together; a
  thumbnail LINE has not downloaded.
- A captured image cannot go through `redact.py`: decide consent and default before building.

Probe scripts (gitignored): `.tmp/date_probe.py`, `search_probe.py`, `search2_probe.py`,
`cal_probe.py`, `capture_probe.py`.
