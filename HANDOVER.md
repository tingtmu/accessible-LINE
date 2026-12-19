# HANDOVER

Session relay for the next session: only what is needed to pick up the work.
Rewrite it whole at the end of each session (never append), drop anything done or stale,
and keep it under 100 lines.

## State (2026-12-19)
- **2.5.0 is released**: PyPI, tag `v2.5.0`, GitHub Release, and the MCP registry
  (`io.github.tingtmu/accessible-line-mcp`). It includes Watch (plan/019), Redaction
  (plan/016, read-only key this release), plan/018 (z-order restore, search box, main-window
  scrolling, zh-TW read mark), plan/020 (defaults, idle gate before pop-outs, Watching
  column), maintenance and docs (plan/015, plan/017).
- `mcp-publisher` 1.8.38 is in `.tmp/mcp-publisher/`. The user's GitHub login token may
  expire: they run `login github` again.
- Ask the user before any tag, release or registry publish.

## Next
1. The real uvx click-through update from a 2.4.0 tray to 2.5.0 is not verified yet: the
   user's own tray runs the `.venv` code.
2. Follow-up release (2.5.1/2.6.0):
   - add `redact_messages` to `tests/fixtures/settings_keys_released.json`, let saves write
     it, and add the GUI toggle (human-only);
   - pyright ignores left in `config.py`, `line_ui.py` and several gui files;
   - a cap on chat-name length;
   - mention audit rotation in the README.
3. Not done live: a positive Watch E2E. It needs a message from someone else; your own
   messages never raise the unread count. The negative check passed: no false fire.
4. Stickers: one last probe (are sticker cells named?) or park it.
5. Optional: AppUserModelID for pinned shortcut grouping (research/windows-shortcut.md).

## Known limits / not verified
- Watch v1 pauses while the chat is open or popped out (`chat_open`): the agent asks the
  user to close the window. With `auto_popout` on, an agent's first read pops the chat out,
  so a Watch on a chat the agent just read pauses until the window is closed.
- The tray's foreground lock is system-wide for a few hundred ms at a background tray start:
  a `hand_back_focus` in that instant fails (low odds).
- uvx shortcuts point into uv's cache: dead after `uv cache clean` until the next
  server-started tray repairs them.
- Restore defaults: an agent write in the instant between reset and reload shows "restored"
  instead of "reloaded" (approval safety unaffected).
- In the zh-TW UI, Keep Memo is shown as `Keep筆記`: allowlist entries use the shown name.

## Gotchas
- `uv sync` fails with "Access denied" while the `line` MCP server holds
  `.venv\Scripts\accessible-line-mcp.exe`.
  - Use `.venv/Scripts/python.exe` (or `uv run --no-sync`) and `uv pip install`.
  - In the release checklist, use `uv lock --check` instead of `uv sync --locked`.
  - pyright: `.venv/Scripts/pyright --pythonpath .venv/Scripts/python.exe`.
  - Stale servers make Claude Code report `CONNECTION_CLOSED`: end them and restart.
- The user's tray runs the editable `.venv` code. To pick up new code, Quit it from the tray
  menu, then start `.venv\Scripts\accessible-line-settings.exe`.
- Stop test processes only by explicit PID. The venv `pythonw` is a launcher with a child,
  so kill the tree.
  - Test servers: use a config with `"start_tray": false`.
  - Test trays: `.tmp` config via `ACCESSIBLE_LINE_CONFIG` + `LOCALAPPDATA`
    (`.tmp/run011.ps1`).
  - `uvx accessible-line-mcp --help` runs the stdio server and hangs: pipe an MCP
    `initialize` instead.
- Live tests need LINE in the background and the user idle.
  - `PROBE_CHAT=<name> .tmp/wait_ready.py` waits for that. Without `PROBE_CHAT` it never
    reports ready.
  - `scripts/smoke.py --auto-popout --hand-back [--send]` (Keep Memo).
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
- Never print real chat names or messages; the audit log and `scheduled.json` hold real
  data. Keep the test group, bot and real group names (in Claude's memory) out of repo files.
  The real group is read-only for masked shape probes.
- `uiautomation` only on worker threads. GUI strings are literal Unicode in `gui/strings.py`;
  EN and zh-TW parity is tested, and toasts must stay under 256 characters.
- Talk to the user in Traditional Chinese, with English for technical terms. Repo files are
  in English.
