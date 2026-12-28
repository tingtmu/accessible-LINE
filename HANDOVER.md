# HANDOVER

Session relay for the next session: only what is needed to pick up the work.
Rewrite it whole at the end of each session (never append), drop anything done or stale,
and keep it under 100 lines.

## State (2026-12-28)
- **Multi-line send (plan/028) and read by date (plan/029) are merged into local main**, not
  pushed, not released. 2.8.0 is the released version (PyPI, tag, GitHub Release, MCP registry).
- Checked live: multi-line `sent` in Keep Memo and the test group (popped out), a 617-character text
  with breaks at the chunk edge, cleanup of 48 breaks after an abort; dated reads in both chats
  (`covered`, empty day, `limit_reached`, `history_start`).
- Not checked live: multi-line send in LINE's main window; `@` at a line start (refused, assumed);
  dated reads in a long chat, a zh-TW UI and a fresh pop-out with unread messages
  (plan/029 "Live checks"). Since 2.7.0: the first-run welcome toast (plan/025).
- `read` does not scroll while another LINE window overlaps the chat's list (seen with two
  pop-outs): move them apart, or a dated read says `not_reached`.
- The search calendar takes the foreground: never click it.
- `scripts/smoke.py` needs Keep Memo popped out; otherwise add `--auto-popout --hand-back`. The
  background check also fails when the user clicks another window during the run.
- Watch E2E: `.tmp/watch_e2e_send.py <test group>` needs no phone: the group popped out and LINE in
  the background; it watches, sends the bot trigger and waits for `replied` (passed 2026-12-22).
- Local models: opencode and Codex both ran the read tools and a send dry run with Ollama
  and a small Gemma 4 model (`docs/AGENT-SETUP.md`). Codex ignores `-c` MCP servers in an
  untrusted project. Small models report success after a failed call: read the audit log.
- `mcp-publisher` is in `.tmp/mcp-publisher/`; the user runs `login github` right before
  `publish` (the token expires). Ask the user before any tag, release or registry publish.
- `.tmp/private-terms.txt` exists on the dev PC (real group name only, user's choice).

## Next
- Ask the user whether to push and release (a minor version: new tool fields).
- Attachment content needs the user's privacy decision first: redaction cannot cover images.
  Suggested: a setting, off by default, that only the user can turn on, for allowlisted chats
  only; a new setting ships read-tolerant one release before it is written (AGENTS.md).
- Then keyword search, or the open checks in ROADMAP. Other ideas: a Start from a toast click while no
  tray runs; someone else's sticker shape and zh-TW video placeholder; stickers probe or park.

## Known limits / not verified
- Multi-line cleanup: if the user moves the caret to another line mid-send, part of our text stays
  (`input_changed`). An older tray shows a short multi-line Scheduled message in one line.
- Read by date: a message that is only a date and has no time looks like LINE's date separator.
- `parse_row`: a row with no badge whose preview starts with a bare number ("3, hi") reads as
  unread 3 (1:1 and group alike); a Watch could fire falsely. Not fixable from the row text.
- Watch (plan/027): `chat_open` only while the user is looking at the chat (verified live for a
  group, popped out and in the main window; 1:1 not run). A count that drops and rises again
  within one poll does not fire.
- The tray's foreground lock is system-wide for a few hundred ms at a background tray start:
  a `hand_back_focus` in that instant fails (low odds).
- uvx shortcuts point into uv's cache: dead after `uv cache clean` until the next
  server-started tray repairs them.
- Restore defaults: an agent write in the instant between reset and reload shows "restored"
  instead of "reloaded" (approval safety unaffected).
- In the zh-TW UI, Keep Memo is shown as `Keep筆記`: allowlist entries use the shown name.

## Gotchas
- `uv sync` and `uv run` fail ("Access denied", os error 32) while any server holds
  `.venv\Scripts\accessible-line-mcp.exe`.
  - Use `.venv/Scripts/python.exe` (or `uv run --no-sync`) and `uv pip install`; in the
    release checklist use `uv lock --check` instead of `uv sync --locked`.
  - pyright: `.venv/Scripts/pyright --pythonpath .venv/Scripts/python.exe`.
  - The repo's MCP configs use `--no-sync` (AGENTS.md). To `uv sync`, end running servers;
    opencode's background service respawns one, so end its tree too.
- The user's tray runs the editable `.venv` code. To pick up new code, Quit it from the tray
  menu, then start `.venv\Scripts\accessible-line-settings.exe`.
- Stop test processes only by explicit PID. The venv `pythonw` is a launcher with a child,
  so kill the tree.
  - Test servers: use a config with `"start_tray": false`.
  - Test trays: `.tmp` config via `ACCESSIBLE_LINE_CONFIG` + `LOCALAPPDATA`
    (`.tmp/run011.ps1`).
  - Toast live tests: a test tray uses `AccessibleLine.Tray.Test` and needs a hand-made
    Start menu link `accessible-LINE Test.lnk` written by `shortcut.write_link(...,
    toast.TEST_AUMID)`; remove it and `unregister_hkey(toast.TEST_AUMID)` afterwards.
    `.tmp/t024/scheduled.json` holds one synthetic entry: reset its state to
    `pending_approval` if it was approved, or no toast is sent.
  - GUI tests share one session-scoped Tk `root` fixture (`tests/conftest.py`): a second
    `tk.Tk()` loses images cached by the first.
  - `uvx accessible-line-mcp --help` runs the stdio server and hangs: pipe an MCP
    `initialize` instead.
- Live tests need LINE in the background and the user idle.
  - `PROBE_CHAT=<name> .tmp/wait_ready.py` waits for that (never ready without it).
  - `scripts/smoke.py --auto-popout --hand-back [--send]` (Keep Memo). Its last step
    expects `pending_review`: that is the check, not a failure.
  - A closing window can raise a transient COMError in UIA walks.
  - LINE's main window was once seen minimized while the user saw it open: check
    `winapi.line_top_windows()` before blaming code.
- LINE facts (research/foreground.md, research/line-behaviors.md):
  - A pop-out jumps twice and itself counts as input.
  - Qt clamps one wheel message to one page.
  - Message items carry no structure: others' messages are `<sender>, <body>, <time>`, own
    are `<body>, <time>[, Read N]`.
  - Posted keys go to Qt's focus widget: click and probe one char first.
  - The search field takes a posted click plus characters in the background (never
    SetValue).
- Private terms come from the LINE allowlist (`get_status`, names only) and the user, not
  from memory. The check never prints matched text; on a hit, ask the user before acting.
- The audit log and `scheduled.json` hold real data: never print them. The real group is
  read-only for masked shape probes.
- GUI strings are literal Unicode in `gui/strings.py`; EN and zh-TW parity is tested, and
  toasts must stay under 256 characters.
