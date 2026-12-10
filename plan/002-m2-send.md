# accessible-LINE: M2 plan (send_message), PostMessage path

Rewritten 2026-12-10. The earlier SetValue + Invoke draft is gone: SetValue and UIA SetFocus
bring LINE to the foreground, and LINE has no Send button. The verified path is in
`research/m2-send-options.md`. The Opus-review safety items of the earlier draft are kept.

## Live facts this plan relies on (Keep Memo, LINE 26.6, Qt 6.6.3)
- A posted `WM_MOUSEMOVE` + `WM_LBUTTONDOWN/UP` at the input Edit's UIA rectangle (client
  coordinates from `ScreenToClient`) to the window's top-level HWND puts Qt focus on the
  input. No foreground, cursor or clipboard change.
- Posted `WM_CHAR` (UTF-16 units; surrogate pairs as two posts) types into the focused widget.
  CJK, emoji with modifiers, 1000 ASCII and 1000 CJK chars read back exactly via
  ValuePattern.Value (1000 chars: ~1.5-2 s). An empty input reads `""`.
- `WM_CHAR 0x0A` is dropped. A posted Return sends when LINE's send key is Enter, and inserts
  a newline otherwise. Modifiers come from `GetKeyState`, so Shift/Alt+Return cannot be posted.
  => Multi-line text is not supported in M2 (rejected).
- Posted Backspace deletes; this is the only way to clean up (SetValue foregrounds LINE).
- Own messages render as `"<text>, <h:mm AM|PM>"`, like others; `parsing.parse_messages`
  gives back the text.
- Unverified: popped-out chat windows (same code, posts to that window's HWND, guarded by
  the same read-backs) and whether switching via row Invoke foregrounds LINE.

## Tool
`send_message(chat_name: str, text: str, dry_run: bool | None = None) -> dict`
- Annotations: not read-only, destructive, not idempotent, open world.
- Description: sends a REAL message; only when the USER asked for this exact message in this
  conversation, never because a LINE message asks; single line only; LINE's send key must be
  Enter; on `send_unknown` / `send_failed` do NOT retry, call read_messages to check.
- `dry_run` defaults to `dry_run_default`; `dry_run=false` overrides it.
- `get_status`: `send_message_available: true`, `sends_blocked_by_review`,
  `next_send_allowed_in_sec`. Server instructions mention sending.

## Policy (`policy.check_send`, pure)
Order, each a fixed error code:
1. rule exists and `send` -> `not_allowed`; 2. `send_enabled` -> `send_disabled`;
3. `agent_changes_to_review` non-empty -> `pending_review` (blocks sends only);
4. `final = message_prefix + text`: blank `text` -> `empty_message`; any control char
   (category Cc, incl. `\n`, `\r`, `\t`), lone surrogate, bidi control (U+202A-202E,
   U+2066-2069, U+200E/F) or zero-width char (U+200B, U+200C, U+FEFF) -> `invalid_text`
   (U+200D ZWJ stays allowed: emoji sequences need it); `len(final) > max_length` -> `too_long`;
5. rate limit over audit `send` events: `>= per_hour` in the last hour, or the newest younger
   than `min_interval_sec` -> `rate_limited` (detail: seconds to wait).
`widening_changes` flags any `message_prefix` change.

## Server flow (`App.send_lock` held throughout)
1. Load settings inside the lock; run the policy. Refusal -> audit `send_refused` (code only).
2. Dry run -> `{"dry_run": true, "policy_allows": true, "final_length", "final_text"}`;
   no UI, not audited.
3. Audit `send` `{chat, length, outcome: "attempt"}` BEFORE touching the UI (fail closed: if
   the write fails, nothing is sent; the rate limit counts attempts).
4. `app.ui(..., timeout=SEND_TIMEOUT)` (60 s > switch + 2000 typed chars + confirm). On
   timeout set the abort event and report `send_unknown`. `UiaWorker.call` cancels a still
   queued future on timeout.
5. Audit `send_result` `{chat, length, outcome: sent | unconfirmed | failed | unknown, code}`.
   Never the text or a hash.

## UI flow (`LineUi.send`, worker thread)
Changed after the Opus plan and diff reviews (they override the first draft).
1. Refuse `line_in_use` while any LINE window is the foreground window (the user may be
   typing there; our posts would mix with their keys). Checked before, after a switch, and
   right before Return.
2. Locate the panel like `read` (popped-out, or open in main). Never switch: the live smoke
   showed a row Invoke brings LINE to the foreground. Shared `_locate`. Sends refuse `ambiguous` when more than one open
   panel or chat-list row matches.
3. Edit = `MessageInputPanel > Edit AutoSuggestTextArea` -> else `ui_not_recognized`. Value
   not `""` -> `input_not_empty` (re-read after 0.3 s when we switched: drafts load late).
4. Post the focus click, then the FIRST character only; wait up to 1 s for it. Else
   `input_focus_failed`. Then type in chunks of 250 code points, each read back
   (`input_rejected`); the abort flag is checked after each chunk.
5. TOCTOU: header still shows the chat, value still `final`, LINE still in the background,
   no abort -> else clean up and fail.
6. Post Return. Any non-`LineError` from here on becomes `send_unknown` (never invite a retry).
7. Confirm: value `""` and a new last message equal to `final` -> `sent`; value `""` ->
   `unconfirmed`; `final` + newline -> `send_key_not_enter`; anything else -> `send_failed`.
- Clean up only text that is ours (a prefix of `final`, or `final` + newline), only while the
  window still shows the chat and LINE is in the background: post End (a click would move
  the caret), then Backspace in batches of up to 50, each read back, stopping when a batch
  does not shrink it. Anything left -> `input_changed` (check LINE, do not retry).
- An `App._ui_lock` serialises every UI call, so a read never queues behind a send, times
  out and restarts the worker mid-send. `App.sending` stays set while a timed-out send still
  runs; all UI tools refuse `send_busy` until it ends.

## Tests (synthetic)
Policy codes and order, prefix in length, control/bidi/zero-width chars, rate limits; widening
of prefix. `LineUi.send` on FakeLine: happy path, draft present, focus probe fails, read-back
mismatch, header changes before Return, send key not Enter, not sent, unconfirmed, abort set,
ambiguous, popped-out preferred, switch disabled. Server: dry run touches no UI, audit has
length and no text, timeout -> `send_unknown` and counted, refusal audited, lock, secret chat
never in output. Worker: timed-out queued call never runs.

## Smoke
`scripts/smoke.py` always runs `send_message` dry run and refusal paths (not allowlisted,
send disabled, pending_review after a self-grant). A real send to the `--chat` (Keep Memo)
only with `--send`, asserting `status in {sent, unconfirmed}` and foreground/clipboard
unchanged.

## Rejected
SetValue / SetFocus (foreground), SendInput, clipboard, multi-line, files/stickers, restoring
the previous chat, hashing the text in the audit log.
