# HANDOVER

Session relay for the next session: only what is needed to pick up the work.
Rewrite it whole at the end of each session (never append), drop anything done or stale,
and keep it under 100 lines.

## State (2026-12-17)
- **2.0.0 tagged and pushed** (plan/008; major because `popped_out_retry` and `rendered_only`
  were removed). GitHub Release v2.0.0 is created. The Release workflow passed CI + build and
  **waits for the user to approve the `pypi` environment**; after that, verify
  `uvx accessible-line-mcp` and the PyPI page (docs/RELEASING.md steps 9 and 11).
- 2.0.0 holds:
  - Sends work while LINE is in front, behind `line_ui.InputGuard` (idle 1.5 s, no
    modifier/mouse button held, abort + clean up on new input). A pop-out send sends in the
    same call.
  - `read_messages` scrolls popped-out chats with posted `WM_MOUSEWHEEL` for older history
    (`limit` up to 300, fields `scrolled` / `reached_top`), then scrolls back.
  - `read` field + time fixed for own messages ("<time>, Read N").
  - Human-only `hand_back_focus`: after a pop-out jump, `SetForegroundWindow(prev)`, and if
    refused (always, from a console-less MCP server) one zero-distance `SendInput` mouse move
    (`focusback.py`) and one more try.
- Verified: 275 unit tests, wheel handshake (venv + uvx), live smoke incl.
  `--auto-popout --hand-back --send`. Manual guard test by the user: holding Shift →
  `line_in_use`, nothing typed. Typing mid-send → stopped after ~500 chars; the user's
  letters were mixed in, so cleanup left the box as is (`input_changed`, by design: never
  delete the user's text). The user accepted that behaviour.

## Known limits / not verified
- The hand-back fixes made after the Opus diff review (wait for LINE's second jump, idle
  criterion, zero-move fallback) were checked live but not re-reviewed by Opus.
- `hand_back_focus` restores keyboard focus, not the z-order; LINE's windows stay above
  other windows (visible on a second monitor). Fix sketched in research/foreground.md, not
  done (cosmetic).
- Wheel scrolling in the main window (only popped-out windows scroll); zh-TW `已讀` marker
  shape (only the English UI was seen).
- The running `line` MCP server in Claude Code still runs the old code until restarted.

## Next
1. After the PyPI approval: verify the release (above).
2. Later 2.x: structured MCP output, README.zh-TW, audit rotation, pyright and coverage in CI.

## Waiting on the user
- Real config: `send_enabled` true, Keep Memo and the test group have send, `auto_popout`
  on. `hand_back_focus` is off until the user turns it on in the settings app.
- Several popped-out windows are open (test group, Keep Memo, one read-only group the user
  opened for scroll probes); Keep Memo and the test group hold smoke messages. Keep Memo's
  input box holds leftover text from the manual guard test: the user clears it.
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
