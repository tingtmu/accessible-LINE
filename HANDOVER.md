# HANDOVER

Session relay for the next session: only what is needed to pick up the work.
Rewrite it whole at the end of each session (never append), drop anything done or stale,
and keep it under 100 lines.

## State (2026-12-17)
- 1.1.0 is released (PyPI `accessible-line-mcp`, tag `v1.1.0`).
- plan/008 is implemented and committed on main, **not released** (CHANGELOG `[Unreleased]`,
  breaking: `popped_out_retry` gone, `rendered_only` dropped). It holds:
  - Sends work while LINE is in front, behind `line_ui.InputGuard` (idle 1.5 s, no
    modifier/mouse button held, abort + clean up on new input). A pop-out send sends in the
    same call.
  - `read_messages` scrolls popped-out chats with posted `WM_MOUSEWHEEL` for older history
    (`limit` up to 300, fields `scrolled` / `reached_top`), then scrolls back.
  - `read` field + time fixed for own messages ("<time>, Read N").
  - Human-only `hand_back_focus`: after a pop-out jump, `SetForegroundWindow(prev)`, and if
    refused (always, from a console-less MCP server) one zero-distance `SendInput` mouse move
    (`focusback.py`) and one more try. AGENTS.md hard rules updated accordingly.
- Verified: 275 unit tests; live smoke OK on Keep Memo and the test group, including
  `--auto-popout --hand-back --send` (pop-out, hand-back, scroll, real send). Opus reviewed
  the plan and the diff; all confirmed findings fixed.

## Not verified yet
- Guard with the user at the keyboard (an agent must not inject keys): with LINE in front,
  hold Shift during a send → `line_in_use` and nothing typed; type during a long send →
  `line_in_use` and our text removed. Ask the user to do these by hand.
- The hand-back fixes made after the Opus diff review (wait for LINE's second jump, idle
  criterion, zero-move fallback) were checked live but not re-reviewed by Opus.
- Known limitation: `hand_back_focus` restores keyboard focus, not the z-order; LINE's
  windows stay above other windows (visible on a second monitor). Fix sketched in
  research/foreground.md, not done (cosmetic).
- Wheel scrolling in the main window (only popped-out windows scroll); zh-TW `已讀` marker
  shape (only the English UI was seen).
- The running `line` MCP server in Claude Code still runs the old code until restarted.

## Next
1. Optional manual guard checks above; then release 1.2.0 (version bump, tag, PyPI).
2. Later 1.x: structured MCP output, README.zh-TW, audit rotation, pyright and coverage in CI.

## Waiting on the user
- Real config: `send_enabled` true, Keep Memo and the test group have send, `auto_popout`
  on. `hand_back_focus` is off until the user turns it on in the settings app.
- Several popped-out windows are open (test group, Keep Memo, one read-only group the user
  opened for scroll probes); Keep Memo and the test group hold smoke messages.
- Optionally fill `.tmp/private-terms.txt` for `privacy_check.py`.

## Gotchas
- `uv sync` fails with "Access denied" while the `line` MCP server holds
  `.venv\Scripts\accessible-line-mcp.exe`. Use `uv run --no-sync ...` / `.venv/Scripts/python.exe`
  and `uv pip install`. Stale servers make Claude Code report `CONNECTION_CLOSED`: end the old
  `accessible-line-mcp` processes and restart.
- Live tests: LINE in the background and the user idle. `.tmp/wait_ready.py` (env
  `PROBE_CHAT`) waits for "chat not popped out, LINE in back, user idle 3 s" before a pop-out
  test. A closing window can raise a transient COMError in UIA walks.
- LINE facts (research/foreground.md, research/line-behaviors.md): a pop-out jumps twice
  (main window, then the new window ~1.2 s) and itself counts as input; Qt clamps one wheel
  message to one page (post one per notch); message items carry no structure (sender and
  reply quotes are text only).
- Posted keys go to Qt's focus widget: always click the input and probe one char first.
- Never print real chat names or messages; keep the test group and bot names (in Claude's
  memory) out of repo files. `uiautomation` is imported only on worker threads.
- Smoke config sets `start_tray: false`. Test trays use a .tmp config plus `LOCALAPPDATA` and
  are stopped by PID. Never stop the user's own tray.
- Talk to the user in Traditional Chinese, with English for technical terms. Repo files are
  in English.
