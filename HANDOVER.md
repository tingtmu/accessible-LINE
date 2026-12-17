# HANDOVER

Session relay for the next session: only what is needed to pick up the work.
Rewrite it whole at the end of each session (never append), drop anything done or stale,
and keep it under 100 lines.

## State (2026-12-17)
- 1.0.0 is released (PyPI `accessible-line-mcp`, tag `v1.0.0`). Main holds the unreleased
  1.1 work (CHANGELOG `[Unreleased]`); the version is still 1.0.0.
- plan/006 (settings tray app, Pick from LINE, opt-in `auto_popout`, `ready_to_send`) was
  live-tested by the user on the real config: auto_popout + send to a popped-out group,
  read_messages, agent change flagged for review, Approve all, narrowing not flagged. All OK.
- The tray survives the end of the Claude Code session and stays usable (user-confirmed), so
  the open question about the MCP client killing it is closed. Worth one line in the docs.
- plan/007 (commit `f950d10`, one Opus plan+implement, one Opus review, findings fixed):
  - Rounded Canvas-drawn cards and buttons (`gui/rounded.py`), keyboard accessible.
  - Human-only `font_size` (small / medium / large / xlarge), applied live; agents cannot
    set it (not in `UPDATABLE_KEYS`).
  - Review entries in plain language, en and zh-TW (`gui/changes.py`); `policy.py` records
    old -> new numbers in the entry string. Agent-written chat names and prefixes are
    sanitised before display. Confirm dialog (`gui/dialogs.py`) focuses "Not now".
  - Redrawn, smoother shield icon.
- The user approved the result after looking at it. Known cosmetic gaps: chat-name column
  and picker columns do not follow DPI or a live size change; GUI logic has no automated
  Tk tests (the reviewer checked focus, stale approval and size switching by hand).

## Next
1. Release 1.1.0: bump the version in pyproject.toml and `__init__.py`, date the CHANGELOG,
   follow docs/RELEASING.md. The CHANGELOG already has the upgrade note (a 1.0.x server
   cannot read the new config keys, e.g. `font_size`; quit the old tray and restart agents).
2. Optional before release: document that the tray outlives the agent session; a small Tk
   test for the confirm dialog and `font_size` round trip.
3. Later 1.x: structured MCP output, README.zh-TW, verifying one more agent, audit
   rotation, pyright and coverage in CI.

## Waiting on the user
- LINE UI is currently English (switch back if wanted). `claude-test-group` is popped
  out and holds smoke test messages; close it or delete them if wanted.
- Real config: `send_enabled` is true, Keep Memo and the test group have send, `auto_popout`
  is on.
- Optionally fill `.tmp/private-terms.txt` for `privacy_check.py` (only structural checks
  ran so far).

## Gotchas
- `uv sync` / `uv add` fail with "Access denied" while the `line` MCP server (started by
  Claude Code) holds `.venv\Scripts\accessible-line-mcp.exe` open. A stale server left
  running also makes `uv run accessible-line-mcp` fail, so Claude Code reports the `line`
  server as `CONNECTION_CLOSED`: end the old `accessible-line-mcp` processes and restart.
  - Install packages with `uv pip install ...`.
  - Run with `uv run --no-sync ...` or `.venv/Scripts/python.exe`.
  - The new `accessible-line-settings` exe only appears after a real `uv sync`. Until
    then use `.venv\Scripts\pythonw.exe -I -m accessible_line.gui.tray`.
- A project `.mcp.json` server needs one-time approval in an interactive `claude` session
  (`claude mcp list` shows "Pending approval").
- Tk wraps text only at spaces, not between CJK characters: UI strings carry explicit `\n`.
- A transient dialog whose parent is withdrawn is invisible (only relevant to test
  scripts).
- Live tests must start with LINE in the background (`winapi.foreground_pid()` must not
  be LINE's pid). After `auto_popout` pops a chat out, switch away and retry the send.
- The smoke config sets `start_tray: false`. Test trays should use a .tmp config plus
  `LOCALAPPDATA`, and must be stopped by PID afterwards. Never stop the user's own tray.
- Switching chats in the background is impossible. `read_opens_chat` /
  `switch_main_chat` / `auto_popout` are all opt-in because they bring LINE forward.
- Posted keys go to Qt's focus widget: always click the input and probe one char first.
- Never print real chat names or messages. Keep the test group and bot names (in Claude's
  memory, not here) out of repo files. Use the shape-redacted helpers.
- `uiautomation` is imported only on worker threads (UiaWorker), including the picker's.
- Talk to the user in Traditional Chinese, with English for technical terms. Repo files are
  in English.
