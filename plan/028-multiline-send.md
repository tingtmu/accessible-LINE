# 028: Multi-line messages

## Context
`send_message` refuses every line break (`multiline_text`, plan/003). The probe of 2026-12-24
(`research/multiline.md`) showed that a posted `WM_CHAR` U+2028 inserts a line break in LINE's
input, reads back as `\n` and cannot send. A real four-line send to Keep Memo displayed correctly.
LINE's item Name joins the lines with spaces and drops empty lines.

## Decisions
1. **One canonical break.** `policy.normalize_breaks(text)` leaves `\n` as the only line break. CRLF counts as one break. Every other break that was
   recognized until now (CR, VT, FF, U+0085, U+2028, U+2029) also becomes `\n`: Unicode treats
   each as a mandatory break and pasted text carries them. Tabs and other control characters stay
   `invalid_text`.
2. **Edges.** Line breaks at the start and end of `text` are dropped (typically a stray final
   newline). Spaces are kept. So `final` never ends with a break, which keeps "LINE's Return added a
   newline" (`send_key_not_enter`) distinguishable from our own text.
3. **`message_prefix` still refuses a line break**, now as `invalid_text` with detail
   `message_prefix`. Nobody asked for it, the settings field is one line, and the Review list shows
   only the first 40 characters of a prefix, so an agent could add lines the User never sees.
4. **`length` and `max_length`** count `final` with one per break, as `dry_run` shows it.
5. **`multiline_text` is removed**: nothing raises it any more.

## Changes
- `policy.py`: `normalize_breaks`; `final_text` uses it; `mention_trigger` treats a line break before "@"
  like a space (also through zero-width marks). LINE's behaviour at a line start is not probed:
  refusing is the safe assumption.
- `line_ui.py`
  - `_type` posts `\n` as U+2028 (first character and chunks), and compares the read-back with the
    `\n` text. A break is one code point on both sides, so chunk boundaries need nothing special.
  - `_is_new_last` compares with whitespace collapsed on both sides.
  - `_fail` keeps its logic. Posted End goes to the end of the caret's line only, and Ctrl+End
    cannot be posted (Qt reads modifiers from the real keyboard). Our caret is at the end of the text
    already. If the user moved it to another line, only that line's start is removed and the result is
    `input_changed`, as today for wrapped text. Its message now says that part of our text may
    remain and must be cleared. Posted Down keys before End could fix it, but need a live probe.
- `server.py`: `schedule_message` stores the normalized text (no prefix), so `text`, `length` and
  the fingerprint agree with what is sent. Tool descriptions: line breaks allowed; the "@" rule covers
  line starts; `read_messages` shows such a message as one line.
- `gui/scheduled_window.py`: the text box height came from the character count, so lines could be
  cut off unseen while the User approves. Fit it to the displayed lines on `<Configure>` (they depend
  on the real width) up to 20; beyond that, a scrollbar and a note with the number of lines.
- `errors.py`: remove `multiline_text`; `mention_text` says "start of a line".
- Docs: README, README.zh-TW, `docs/AGENT-SETUP.md`, `research/multiline.md` (pointer).
- `scripts/smoke.py`: the real send becomes multi-line and must report `sent`; the "two\nlines" dry run now passes; a tab
  is the refused case; in a group, "@" at a line start is refused.

ROADMAP, HANDOVER and CHANGELOG are updated at merge.

## Mixed versions
An older tray or server refuses the text at send time (`multiline_text`, the Scheduled message ends
`failed`); nothing is sent. No file format changes. Accepted: an older tray shows a short multi-line
Scheduled message in a one-row box; approved there and sent by a newer tray, it could hold lines
the User did not scroll to.

## Tests (synthetic)
- `normalize_breaks` / `final_text`: every break character, CRLF, edges, prefix, blank text, length limit.
- `mention_trigger` at a line start, and with a zero-width mark.
- `FakePoster`: U+2028 becomes `\n`, a posted `\n` is ignored; the item Name joins lines like LINE;
  `end` stops at the end of the caret's line.
- `LineUi.send`: multi-line with an empty line is `sent`; breaks on both sides of a chunk boundary;
  cleanup of many lines; `send_key_not_enter`; a caret moved to another line is `input_changed`.
- Server: send, dry run and schedule with CRLF; the audit log has no text.
- Scheduled window: all lines visible, or a scrollbar and the note, at two widths.

## Live checks (later, one branch at a time)
Keep Memo popped out; a popped-out group; the main window; long text over several chunks; cleanup
of many lines; status `sent` each time. One message checked on a phone. Probe: posted Down + End from
a middle line.

## Changes after review (Opus, 2026-12-28)
Prefix breaks dropped (decision 3); `input_changed` reworded; the fake's `end` made line-based;
the note over the 20-line cap; smoke requires `sent`; the mixed-version limit recorded.

Diff review (Opus): nothing serious; wording fixed. Left for later, both older than this plan: the
Scheduled window's `st_unknown` text does not say to clear our leftover text; smoke accepts any
error code for the refused sends.
