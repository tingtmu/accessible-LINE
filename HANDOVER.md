# HANDOVER

Session relay for the next session: only what is needed to pick up the work.
Rewrite it whole at the end of each session (never append), drop anything done or stale,
and keep it under 100 lines.

## State (2026-12-28)
- **Multi-line send (plan/028) and read by date (plan/029) are on GitHub `main`**, CI green, not
  released: PyPI, tag, GitHub Release and MCP registry are at 2.8.0. The changelog is under Unreleased.
- Checked live: results in plan/029 "Live results" and research/multiline.md; the scripts are in
  `.tmp/t028-029/` (run with `PYTHONUTF8=1`; `live_long.py` and `live_budget.py` take a chat name).
- Not checked live: `@` at a line start in a group (refused, assumed); a dated read that uses the
  whole 20 s climb; a fresh pop-out with unread messages; the welcome toast (plan/025).
- `read` does not scroll while another LINE window overlaps the chat's list: move them apart.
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
1. **Plan attachment content (plan/030), plan only.** Settle these with the user before writing it:
   - Consent: suggested a setting, off by default, that only the user can turn on (never through MCP),
     for chats that allow reading. Redaction cannot cover images: say so where it is turned on.
   - Scope: photos only? A capture gives a small thumbnail (about 225x95 px), a file bubble only
     name, size and expiry, never the content. Is that useful enough to build?
   - Known: research/search-and-capture.md "Background capture" (`PIL.ImageGrab.grab(window=hwnd)`
     works on a covered window; crop to the item's rect, keep it in memory only) and
     research/line-uia-tree.md "Media items".
   - Not known: stickers, a minimized window, items outside the viewport (needs scrolling), how to
     return an image through MCP and which agents show it.
   - A new setting ships read-tolerant one release before it is written (AGENTS.md, plan/014).
2. Release 2.9.0 when the user asks.
3. Then keyword search or the open checks in ROADMAP.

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
