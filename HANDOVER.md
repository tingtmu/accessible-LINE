# HANDOVER

Session relay for the next session: only what is needed to pick up the work.
Rewrite it whole at the end of each session (never append), drop anything done or stale,
and keep it under 100 lines.

## State (2026-12-17)
- **2.0.0 is released** (PyPI `accessible-line-mcp`). `main` is ahead of it with unreleased
  work (CHANGELOG `[Unreleased]`), all pushed:
  - `GLOSSARY.md`: shared vocabulary for the user and agents. Use its terms; challenge
    conflicting ones. Key split: **Read permission** / **Read receipt** (zh-TW 我被已讀:
    others read our message) / **Mark as read** (zh-TW 我已讀對方: LINE marks others'
    messages read once the chat is popped out or shown in the main window; the sender sees
    it). Also Foreground (not "front"), User (not "human", except Human-only setting).
  - plan/009: `hand_back_focus` default on (human-only; acts only after an `auto_popout`
    jump; an agent can turn `auto_popout` on, recorded for review). Existing configs keep
    their stored value. Settings app *Restore defaults* button: resets every setting, keeps
    the chat list and the review list, hash-checked. Plan and diff reviewed by Opus;
    findings fixed.
- Hand-back verified live this session: after an auto pop-out the foreground returned to
  the user's window.
- Verified: 278 unit tests, ruff, privacy check. **Not verified:** the Restore defaults
  button in the real tray app (only exercised headless).
- `ROADMAP.md` rewritten for 2.x. Next big item: **scheduled messages** (open design
  points listed there). Sticker sending needs a UIA dump of the sticker panel first.
  Send files and calls are "Not planned" (reasons in ROADMAP): do not re-propose.
- Competitive note: OpenAI "Skydive" (2026-12-14) is ChatGPT-Mac-only, foreground,
  Pro plans; OpenAI computer use on Windows is foreground-only. Windows versions are
  announced as "soon". Our edge: Windows, fully background, per-chat allowlist, review
  gate, any MCP client. Favour MCP-only features (e.g. scheduling).

## Known limits / not verified
- `hand_back_focus` restores keyboard focus, not the z-order (LINE stays above other
  windows; cosmetic, sketch in research/foreground.md).
- Wheel scrolling in the main window (only popped-out windows scroll); zh-TW `已讀` marker
  shape (only the English UI was seen).
- Restore defaults: if an agent writes in the instant between the reset write and the
  reload, the status says "restored" instead of "reloaded" (approval safety unaffected).

## Next
1. User checks Restore defaults in the tray app (needs a tray restart to load the new code).
2. Plan scheduled messages (plan/010), probably in a fresh session.
3. Later 2.x: structured MCP output, README.zh-TW, audit rotation, pyright and coverage.
4. Release 2.1.0 when a user-visible feature lands (docs/RELEASING.md).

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
