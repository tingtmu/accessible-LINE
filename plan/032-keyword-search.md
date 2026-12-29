# 032: Search by keyword in one chat

## Context
Spike of 2026-12-29 (research/search-and-capture.md): LINE's in-chat search works with posted messages, LINE behind.
Return jumps to the newest hit, "Previous" to the next older one. The hit is centred in the list, except where the list
cannot scroll that far. LINE's search misses some messages. A jump to an old hit leaves a slice of history loaded.

Probed for this plan (Keep Memo and the test group, popped out, `.tmp/t032/`):
- The bar is a child Group of `ChatMessageView` holding an `LcTextField`. Its last direct Button is "Close" (the one
  before it is "Calendar"). The counter (`LcText`, "n/m") sits in a Group with exactly two Buttons: Previous, Next.
- The opener is the `LcButton` right before the header's only Group child, in both headers. "Start a call" comes after
  that Group and is an `LcImage`. So nothing needs a localized name.
- The first click on each newly shown button is ignored, every time and at every timing tried; the second works, and
  later ones on the same button too (44 of 44 "Previous", each under 0.4 s, the hit centred 0.2 s later). A second
  click on the opener does not close the bar.
- Opening the bar puts the caret in its field. The counter appears 0.4 s after Return. A posted Escape closes the bar
  at once, also after "Previous". Where "Close" was, the list is shown again: a late click there could open a photo.
- No hit: no counter, nothing else to tell it by.

## Decision
A new tool `search_messages(chat_name, keyword, limit=5, context=2)`, for chats with **Read permission**. Not a parameter of
`read_messages`: result, limits and failure modes differ, and that tool's text is long already.

- **Popped-out windows only** (as `view_attachment`; `auto_popout` pops the chat out first). In the main window the user
  can switch chats under an open search bar. So the main window needs no probe.
- **Hits**: newest first, `limit` 1-20, each with the `context` messages (0-5) before and after it. `total_hits` is LINE's counter.
  For more context the agent reads that date with `read_messages(since, until)`.
- **"No hit" is never "no such message"**: said in the tool text and in the result's `note`.
- Keyword: one line, 1-50 characters after trimming, no control characters (`invalid_keyword`).
- Refused before anything is clicked (`search_unavailable`): `_scroll_guard` says no (the user has scrolled up, is using
  LINE, or another LINE window overlaps), or a search bar is open. A draft in the message box: `input_not_empty`, so
  our Return can never send anything.
- Text and context are redacted as in `read`. No `attachment_number`: it counts from the end of what is loaded.
- A hit whose keyword is only inside redacted text is dropped and not counted, else an agent could guess a secret
  letter by letter. Residual: hits beyond `limit` still count. If all hits are dropped the result is the same as for no hit.
- Audit: chat, source and count; never the keyword.

## Steps (`chat_search.search`)
1. Locate, settle a new window, checks above; remember the newest messages (text, time, date).
2. Click the opener (again after 0.6 s, a last time after 2 s) until the bar is there. Type one character; it must show in
   the field, else it is taken out of the message box (`_undo_stray`). Type the rest, then require at once: same
   chat, field exactly the keyword, message box empty, guard ok. Then Return. If the rest went into the message box, only
   text that is a prefix of ours is removed; otherwise `input_changed`.
3. No counter within 3 s: no hits.
4. Per hit, with the counter the same before and after and the list still: find the message.
   - Not at an end of the list: the centred item, if it contains the keyword (NFKC, case folded).
   - At the bottom (top): the newest item in the lower (upper) half that contains it; at both ends, anywhere. It must be
     older than the last hit, if that is still loaded.
   - Otherwise `not_located` counts it. In a Group the text includes the sender's name, so a name can match there.
5. "Previous": first click again after 0.6 s, later ones wait 2 s; the counter must go to exactly n-1. Stop at `limit`, at 1,
   when the guard objects, on any other counter, or 26 s after the start (`stopped_early`). Never "Next", "Calendar"
   or "Open search result".
6. Always, also after an error: one Escape while the bar still holds our text (again only if the bar is there 2 s later;
   Escape without a bar closes the window). Then wheel down until the list is at its bottom **and** the remembered
   newest messages are there in a row. If the user has taken over the bar, or this is not reached 40.5 s after the
   start: `chat_not_restored: true`, or the error `search_not_restored` when the search failed.

Fits `READ_TIMEOUT` (45 s), with `line_lock` and `app.reading` as for `read`.

Limit: about 14 s are left for the way back. That is enough for a few hundred messages (3.2 s for 103); a hit thousands of
messages back may leave the chat in old history. No long chat was available to measure.

## Not done
- Paging past 20 hits: use a longer keyword.
- Closing a search bar left open by an earlier call that failed: the user closes it.
- Return for the next hit: it steps only while "Previous" has the focus.
- Search over several chats; sender or date filters.
- A setting: this reads nothing that `read_messages` may not read.

## Tests
- Unit (`tests/fakes.py` gets a search bar that ignores first clicks, jumps and slices): order, context, limit; the hit
  at the bottom, at the top and centred; no hit; ignored clicks; refused states; stray first character; user input
  mid-search; error mid-search: bar closed and at the bottom; "Calendar", "Next" and "Start a call" never clicked;
  redaction and the dropped hit; permission; the result through the MCP client.
- Live, LINE behind, foreground watched: Keep Memo and the test group: recent, old (not loaded), absent and Chinese
  keywords, limit 20. zh-TW UI if the user switches the language.

## Files
`postinput.py` (Escape), `line_ui.py` (small hooks), new `chat_search.py` (bar and matching), `results.py`, `errors.py`, `server.py`, docs, tests.

## Review of the plan (Opus)
Taken: late clicks (Close replaced by Escape, longer waits, exact counter), checks right before Return, text check on the
centred item, both ends at once, stricter "restored", no cross-call recovery, dropped hits leave no trace, the long-chat limit.

## Review of the diff (Opus)
Fixed: a Latin keyword matched inside words near the ends of the list; the way back gave up 3 s after the first stop although
LINE was still loading; a click in LINE at that moment stopped the cleanup; a failed cleanup after an error was silent; error
texts; a chat named like the button. Left as they are:
- Near an end, a message that LINE's search missed can be taken for the hit. It does contain the keyword.
- Own Group messages that start alike before a comma can become `not_located` there.
- A hit inside a secret answers faster than no hit, so patient timing can still confirm a guess.

## As built (live, 2026-12-29, English UI, LINE behind, foreground unchanged)
- Keep Memo: 3 of 7 hits 5.2 s, all 7 in 7.5 s, no hit 5.9 s. Test group: 5 of 45 hits 6.4 s.
- Fresh pop-out with 31 messages loaded: 16 of 16 and 15 of 15 hits, 100 messages loaded on the way, about 15 s with the
  pop-out; the newest messages were back. Every hit held the keyword.
- zh-TW UI, Keep Memo and the test group: the same results without a change; 20 of 45 hits in 13.1 s.
- A click needs a pause between move, press and release (`click(step=...)`); posted at once, LINE's search buttons ignore it.
