# HANDOVER

Session relay for the next session: only what is needed to pick up the work.
Rewrite it whole at the end of each session (never append), drop anything done or stale,
and keep it under 100 lines.

## State (2027-01-01)
- **2.12.0 is released** (PyPI, tag, GitHub Release, MCP registry): an agent's own Read grant waits for the user's
  approval (`read_pending_review`, plan/034), replies get their `time`, zh-TW replies are recognized (plan/035), and
  LINE 26.7 is `supported`.
- LINE on the dev PC is now 26.7.0.4043 with the zh-TW UI; smoke, Watch and the
  scheduler pass there. Live scripts: `.tmp/t034/` (`watch_live.py <test group>`, `sched_live.py`, `close.py`).
- **Unreleased:** the tray sets its AppUserModelID, so the settings window groups with a pinned shortcut (plan/036, live
  checks pass). Not checked: a tray started by a packaged app, and a real self-update (simulated only).
- Dropped by the user (2027-01-01, ROADMAP "Not planned"): sending stickers, toast clicks while no tray runs.
- `.tmp/private-terms.txt` exists on the dev PC (two real group names).

## Next
1. The user updates and restarts every client **and the tray**: older ones do not hold back an agent's Read grant.
2. Before calling it stable (PyPI classifier Beta -> Stable): a few weeks of real use, and a trial on another PC.
3. Set aside by the user (2026-12-30): separate sender / reply fields, continuous Watch.

## Known limits / not verified
- Not checked live: `@` at a line start in a group (refused, assumed); the welcome toast (plan/025).
- Not checked live, and not to-dos (user's decision, 2026-12-29): look only if a problem is reported.
  - Images: a photo LINE has not downloaded, others' videos. Scripts: `.tmp/t030/`.
  - Search in a chat of thousands of messages: the way back may run out of time (the result says so).
    Scripts: `.tmp/t032/`.
  - A fresh pop-out with more unread messages than fit on the screen (with 1 and 2 it is at the bottom).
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
  Keep Memo's list (a pop-out raises it), or another pop-out does: move them apart, or close the pop-outs with
  `.tmp/t034/close.py` first. In the zh-TW UI pass `--chat Keep筆記`.
- Local models (opencode, Codex with Ollama) report success after a failed call: read the audit log.
  Codex ignores `-c` MCP servers in an untrusted project.
- LINE facts: research/foreground.md, line-behaviors.md, line-uia-tree.md. The search calendar takes the
  foreground: never click it.
- The audit log and `scheduled.json` hold real data: never print them. The real group is read-only for
  masked shape probes. On a private-terms hit, ask the user before acting.
- GUI strings live in `gui/strings.py`; EN and zh-TW parity is tested, toasts stay under 256 characters.
