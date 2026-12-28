# Multi-line messages with posted input (probed 2026-12-24, popped-out Keep Memo, LINE in background)

Method: type "a", post the candidate, type "b", read the input back (synthetic text only).

| Posted | Input reads back | Result |
|---|---|---|
| `WM_CHAR` U+2028 | `a\nb` | newline |
| `WM_CHAR` U+2029 | `a\nb` | newline |
| `WM_CHAR` U+000A | `ab` | ignored |

Posted Shift+Return was not tried: U+2028 works and cannot send by accident.

One real send to Keep Memo of four lines (the third empty), then posted Return:
- The input read back with `\n` for every U+2028, and was empty after Return.
- Foreground unchanged.
- The sent item's UIA Name has the lines joined by **spaces** (the two breaks around the empty
  line became one space). `parsing.parse_messages` therefore returns one line.

The user confirmed (2026-12-24) that the sent message shows its line breaks, the empty line
included.

Probe scripts (gitignored, dev PC): `.tmp/multiline_probe.py` (input only, no send) and
`.tmp/multiline_send.py` (one real send to Keep Memo); both need Keep Memo popped out.

Verified live 2026-12-28 (plan/028): a popped-out group; long multi-line text across `TYPE_CHUNK`
chunks; `End` + Backspace cleanup of 48 line breaks. The main window too (send
and cleanup of 40 breaks).

Implications for `send_message` (implemented in plan/028):
- Type U+2028 for each `\n`; compare the input read-back with `\n`.
- `_is_new_last` must compare with whitespace collapsed, or every multi-line send is `unconfirmed`.
- `policy.mention_trigger` must treat a line start like a space.
- `read_messages` cannot restore line breaks from the Name (incoming messages: not checked).
