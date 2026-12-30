# HANDOVER

Session relay for the next session: only what is needed to pick up the work.
Rewrite it whole at the end of each session (never append), drop anything done or stale,
and keep it under 100 lines.

## State (2026-12-30)
- **2.11.0 is released** (PyPI, tag, GitHub Release, MCP registry): keyword search (`search_messages`, plan/032),
  `may_miss_newest` (plan/031), and a covered chat is scrolled to its bottom before a read (plan/033). "As built" /
  "Live results" in the plans have the results.
- On `main`, **not released**: an agent's own Read grant waits for the user's approval (plan/034), and replies get
  their `time` (plan/035).
- LINE 26.7.0.4043 is already downloaded on the dev PC (`%LOCALAPPDATA%\LINE\bin`); 26.6 still runs. After LINE
  updates itself, run the inspector and `scripts/smoke.py`, then update `compat.py`.
- `.tmp/private-terms.txt` exists on the dev PC (real group name only).

## Next
1. The user updates and restarts every client (and the tray), then may turn Images on for a chat: servers
   older than 2.9.0 report `config_invalid` once it is on.
2. Ask the user about releasing plan/034 and 035 (2.12.0): every agent and the tray must restart to be protected.
3. Replies work in the English UI (plan/035). Still unseen: the zh-TW wording. Once the user switches LINE to zh-TW,
   run `.tmp/t034/replies.py` (masked; the test group has two replies), then add the wording to `_REPLY`.
4. Set aside by the user (2026-12-30): separate sender / reply fields, continuous Watch.

## Known limits / not verified
- Not checked live: `@` at a line start in a group (refused, assumed); the welcome toast (plan/025).
- Not checked live, and not to-dos (user's decision, 2026-12-29): look only if a problem is reported.
  - Images: a photo LINE has not downloaded, others' videos, the zh-TW reply form. Scripts: `.tmp/t030/`.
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
  Keep Memo's list (a pop-out raises it): move them apart.
- Watch E2E: `.tmp/watch_e2e_send.py <test group>` needs no phone (group popped out, LINE behind).
- Local models (opencode, Codex with Ollama) report success after a failed call: read the audit log.
  Codex ignores `-c` MCP servers in an untrusted project.
- LINE facts: research/foreground.md, line-behaviors.md, line-uia-tree.md. The search calendar takes the
  foreground: never click it.
- The audit log and `scheduled.json` hold real data: never print them. The real group is read-only for
  masked shape probes. On a private-terms hit, ask the user before acting.
- GUI strings live in `gui/strings.py`; EN and zh-TW parity is tested, toasts stay under 256 characters.
