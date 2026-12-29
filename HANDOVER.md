# HANDOVER

Session relay for the next session: only what is needed to pick up the work.
Rewrite it whole at the end of each session (never append), drop anything done or stale,
and keep it under 100 lines.

## State (2026-12-29)
- **2.10.0 is released** (PyPI, tag, GitHub Release, MCP registry): viewing images (plan/030). `view_attachment`,
  and the Images column in the settings app, off per chat. "As built" in the plan has the results.
- `.tmp/private-terms.txt` exists on the dev PC (real group name only).

## Next
1. The user updates and restarts every client (and the tray), then may turn Images on for a chat: servers
   older than 2.9.0 report `config_invalid` once it is on.
2. View images, open checks (plan/030, "Live results"): others' videos, a photo LINE has not downloaded,
   the zh-TW reply form. The user has no second account. Probe scripts: `.tmp/t030/` (`live.py
   <numbers>`, `agents.py`, `other_photo.py`).
3. Done, not released (next release): plan/031 (`may_miss_newest` on reads of a chat that is not at its bottom) and
   plan/033 (such a chat is first scrolled to its bottom when another program covers it; live script `.tmp/t032/cov.py`).
4. plan/032 (`search_messages`, keyword search in one chat) is done and checked live (English and zh-TW UI), not released.
   - Open: a chat of thousands of messages, where the way back may not fit the time budget.
   - Probe scripts: `.tmp/t032/`: `live.py memo|group`; `fresh.py` pops the test group out again and searches history that is not loaded.

## Known limits / not verified
- Not checked live: `@` at a line start in a group (refused, assumed); a fresh pop-out with
  more than 2 unread messages; the welcome toast (plan/025).
- Images: replies and files have no number; `clipped` when the chat window is lower than the picture.
- `read` does not scroll while another LINE window overlaps the chat's list: move them apart.
- Multi-line cleanup: if the user moves the caret to another line mid-send, part of our text stays
  (`input_changed`).
- Read by date: a message that is only a date and has no time looks like LINE's date separator.
- `parse_row`: a row with no badge whose preview starts with a bare number ("3, hi") reads as
  unread 3; a Watch could fire falsely. Not fixable from the row text.
- Watch: a count that drops and rises again within one poll does not fire.
- uvx shortcuts point into uv's cache: dead after `uv cache clean` until the next
  server-started tray repairs them.
- In the zh-TW UI, Keep Memo is shown as `Keep筆記`: allowlist entries use the shown name.

## Gotchas
- `uv sync` and `uv run` fail ("Access denied", os error 32) while any server holds
  `.venv\Scripts\accessible-line-mcp.exe`: use `.venv/Scripts/python.exe` or `uv run --no-sync`, and
  `uv lock --check` in the release checklist. To `uv sync`, end the running servers first (opencode's
  background service respawns one).
- pyright: `.venv/Scripts/pyright --pythonpath .venv/Scripts/python.exe`.
- The full test run takes about 95 s in one process, about 32 s split over the files into five.
- The user's tray runs the editable `.venv` code: Quit it from the tray menu, then start
  `.venv\Scripts\accessible-line-settings.exe` to pick up new code.
- Stop test processes only by explicit PID (the venv `pythonw` is a launcher with a child: kill the
  tree). Test servers: a config with `"start_tray": false` via `ACCESSIBLE_LINE_CONFIG` (and
  `ACCESSIBLE_LINE_AUDIT`). Test trays also need `LOCALAPPDATA` in `.tmp` (`.tmp/run011.ps1`).
- Toast live tests: a test tray uses `AccessibleLine.Tray.Test` and needs a hand-made Start menu link
  written by `shortcut.write_link(..., toast.TEST_AUMID)`; remove it and
  `unregister_hkey(toast.TEST_AUMID)` afterwards.
- GUI tests share one session-scoped Tk `root` fixture (`tests/conftest.py`).
- `uvx accessible-line-mcp --help` starts the stdio server and hangs: pipe an MCP `initialize`.
- Release: `docs/RELEASING.md`. `mcp-publisher` is in `.tmp/mcp-publisher/`; its GitHub login expires, so
  the user runs `login github` right before `publish`. Ask before any tag, release or publish.
- Live tests need LINE in the background and the user idle. `scripts/smoke.py` needs Keep Memo popped
  out, or `--auto-popout --hand-back`; it also fails when the user clicks another window. Its last step
  expects `pending_review`: that is the check, not a failure. It also fails while LINE's main window covers
  Keep Memo's list (a pop-out raises it): move them apart.
- Watch E2E: `.tmp/watch_e2e_send.py <test group>` needs no phone (group popped out, LINE behind).
- Local models (opencode, Codex with Ollama) report success after a failed call: read the audit log.
  Codex ignores `-c` MCP servers in an untrusted project.
- LINE facts: research/foreground.md, line-behaviors.md, line-uia-tree.md. The search calendar takes the
  foreground: never click it.
- The audit log and `scheduled.json` hold real data: never print them. The real group is read-only for
  masked shape probes. On a private-terms hit, ask the user before acting.
- GUI strings live in `gui/strings.py`; EN and zh-TW parity is tested, toasts stay under 256 characters.
