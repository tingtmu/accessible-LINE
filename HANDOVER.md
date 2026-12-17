# HANDOVER

Session relay for the next session: only what is needed to pick up the work.
Rewrite it whole at the end of each session (never append), drop anything done or stale,
and keep it under 100 lines.

## State (2026-12-17)
- 1.0.0 is released (PyPI `accessible-line-mcp`, tag `v1.0.0`). Main now holds the unreleased
  1.1 work from plan/006 (CHANGELOG `[Unreleased]`); the version is still 1.0.0.
- plan/006 is done (plan, two Opus reviews, Sonnet live verification, fixes):
  - Settings tray app `accessible-line-settings` (src/accessible_line/gui/): pastel theme,
    autosave, auto-reload on external change, "Approve all" with a confirm dialog listing
    every entry. It is bound to the file on screen, and nothing is approved if the file
    changed while the dialog was open.
  - "Pick from LINE" in the app: chat names only, with a search box and group detection.
    This is the one stated exception to the "non-allowlisted data never leaves line_ui"
    rule (AGENTS.md).
  - The MCP server spawns the tray (`pythonw -I`, `--background`), one per config file
    (named mutex). `start_tray` is a human-only setting.
  - Opt-in `auto_popout`: row Invoke plus the header Button `Open in separate window` /
    `以個別視窗開啟`, which brings LINE forward. A send then returns `popped_out_retry`.
  - `get_status.ready_to_send` lists all blockers at once.
- Live findings are in research/m2-send-options.md (pop-out button, picker row shapes in
  en and zh-TW).
- The user has NOT tried the new GUI with their real config yet. They plan to test next
  session.

## Next
1. **User test session:** restart Claude Code so the `line` MCP server runs the new code
   and starts the tray. Then try:
   - the tray icon and the settings window on the real config
   - Pick from LINE
   - an agent change, then the Windows notification, then Approve all
   - auto_popout on a chat that is not popped out
   Fix what they report.
2. Open question: does Claude Code's MCP client kill the tray when the session ends? The
   Python `mcp` stdio client kills its child tree even with `CREATE_BREAKAWAY_FROM_JOB`.
   If Claude Code does too, the tray simply reappears with the next server. Document the
   behaviour either way.
3. Release 1.1.0 when the user is happy: bump the version in pyproject.toml and
   `__init__.py`, date the CHANGELOG, follow docs/RELEASING.md. The CHANGELOG already
   carries an upgrade note (a 1.0.x server cannot read the new config keys; quit the old
   tray).
4. Later 1.x: structured MCP output, README.zh-TW, verifying one more agent, audit
   rotation, pyright and coverage in CI.

## Waiting on the user
- LINE UI is currently English (switch back if wanted). `claude-test-group` is popped
  out and holds smoke test messages; close it or delete them if wanted.
- Real config: `send_enabled` is true and Keep Memo has send (from the Haiku test).
- Optionally fill `.tmp/private-terms.txt` for `privacy_check.py`.

## Gotchas
- `uv sync` / `uv add` fail with "Access denied" while the `line` MCP server (started by
  Claude Code) holds `.venv\Scripts\accessible-line-mcp.exe` open.
  - Install packages with `uv pip install ...`.
  - Run with `uv run --no-sync ...` or `.venv/Scripts/python.exe`.
  - The new `accessible-line-settings` exe only appears after a real `uv sync`. Until
    then use `.venv\Scripts\pythonw.exe -I -m accessible_line.gui.tray`.
- Tk wraps text only at spaces, not between CJK characters: UI strings carry explicit `\n`.
- A transient dialog whose parent is withdrawn is invisible (only relevant to test
  scripts).
- Live tests must start with LINE in the background (`winapi.foreground_pid()` must not
  be LINE's pid).
- The smoke config sets `start_tray: false`. Test trays should use a .tmp config plus
  `LOCALAPPDATA`, and must be stopped by PID afterwards.
- Switching chats in the background is impossible. `read_opens_chat` /
  `switch_main_chat` / `auto_popout` are all opt-in because they bring LINE forward.
- Posted keys go to Qt's focus widget: always click the input and probe one char first.
- Never print real chat names or messages. Keep the test group and bot names (in Claude's
  memory, not here) out of repo files. Use the shape-redacted helpers.
- `uiautomation` is imported only on worker threads (UiaWorker), including the picker's.
- Talk to the user in Traditional Chinese, with English for technical terms. Repo files are
  in English.
