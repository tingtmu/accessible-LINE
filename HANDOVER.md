# HANDOVER

Session relay for the next session: only what is needed to pick up the work.
Rewrite it whole at the end of each session (never append), drop anything done or stale,
and keep it under 100 lines.

## State (2026-12-17)
- **2.0.0 is released** (PyPI `accessible-line-mcp`). `main` is ahead of it with unreleased
  work (CHANGELOG `[Unreleased]`):
  - `GLOSSARY.md`: shared vocabulary. Use its terms; challenge conflicting ones. Key split:
    **Read receipt** (zh-TW 我被已讀) / **Mark as read** (zh-TW 我已讀對方). Also Foreground
    (not "front"), User (not "human", except Human-only setting), Scheduler (not "sender").
  - plan/009: `hand_back_focus` default on; settings app *Restore defaults*.
  - **plan/010 scheduled messages** (implemented, Opus plan + diff reviews applied):
    `schedule_message` / `list_scheduled_messages` / `cancel_scheduled_message`; the tray's
    Scheduler (`gui/scheduler.py`) sends due ones via `sending.py` on its own UIA worker
    thread; `scheduled.json` in LocalAppData (`schedule.py`, store mutex); Human-only
    `approve_scheduled` (default on) with a *Scheduled messages* window; session-wide LINE
    mutex (`winmutex.py`) for send/read across processes; rate limit now counts a send only
    once typing starts.
- Verified: 316 unit tests, ruff, privacy check; live Scheduler E2E to Keep Memo (sent on
  time, foreground unchanged, no text in audit). **Not verified:** the tray's *Scheduled
  messages* window and approve flow in the real tray; sending while the session is locked;
  the Restore defaults button in the real tray.
- Competitive note: OpenAI "Skydive" (2026-12-14) is Mac-only, foreground; OpenAI computer use
  on Windows is foreground-only. Our edge: Windows, fully background, per-chat allowlist,
  review gate, any MCP client. Favour MCP-only features.

## Known limits / not verified
- `hand_back_focus` restores keyboard focus, not the z-order (LINE stays above other
  windows; cosmetic, sketch in research/foreground.md).
- Wheel scrolling in the main window (only popped-out windows scroll); zh-TW `已讀` marker
  shape (only the English UI was seen).
- Restore defaults: if an agent writes in the instant between the reset write and the
  reload, the status says "restored" instead of "reloaded" (approval safety unaffected).

## Next
1. User checks in the real tray (restart it to load new code): *Scheduled messages* window
   (approve / cancel), `approve_scheduled` checkbox, Restore defaults.
2. Live check: a scheduled send while Windows is locked; document the result in README.
3. Release 2.1.0 (docs/RELEASING.md): scheduled messages are the user-visible feature.
4. Later 2.x: structured MCP output, README.zh-TW, audit rotation, pyright and coverage.

## Waiting on the user
- Real config: `send_enabled` true, Keep Memo and the test group have send, `auto_popout`
  and `hand_back_focus` on.
- The running `line` MCP server and the user's tray still run 2.0.0 code until restarted.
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
- Never print real chat names or messages (the audit log holds real names: don't tail it
  to the console); keep the test group and bot names (in Claude's memory) out of repo files.
  `uiautomation` is imported only on worker threads.
- Smoke config sets `start_tray: false`. Test trays use a .tmp config plus `LOCALAPPDATA` and
  are stopped by PID. Never stop the user's own tray.
- GUI strings are literal Unicode in `gui/strings.py` (EN and zh-TW parity is tested).
- Talk to the user in Traditional Chinese, with English for technical terms. Repo files are
  in English.
