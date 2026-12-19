# HANDOVER

Session relay for the next session: only what is needed to pick up the work.
Rewrite it whole at the end of each session (never append), drop anything done or stale,
and keep it under 100 lines.

## State (2026-12-19)
- **2.6.0 is released**: PyPI, tag `v2.6.0`, GitHub Release, MCP registry (plan/022).
  - One state root `%USERPROFILE%\.accessible-line\` for all agents (`paths.py`), one-time
    migration from 2.5.x paths incl. deleting the Claude desktop app's virtualized copies
    (`migrate.py`, research/msix-appdata.md), `get_status.config_warning`, `media` on
    messages (en + zh-TW), README restructure + `docs/AGENT-SETUP.md`.
  - The dev PC is migrated (real config won). Old 2.5.1 servers recreate a default config in
    the old paths until their agents restart (no warning: default content is ignored).
- `redact_messages` is still written only when it is off (`READ_ONLY_KEYS`).
- `mcp-publisher` 1.8.38 is in `.tmp/mcp-publisher/`; the user runs `login github` right
  before `publish`. Ask the user before any tag, release or registry publish.
- `privacy_check.py` reinforced (plan/023, unreleased dev tooling, in CHANGELOG Unreleased):
  fails locally without `.tmp/private-terms.txt`; that file now exists on the dev PC with the
  real group name only (user's choice: the test group name is already in public history and
  is not private; no contact names). gitleaks not adopted (GitHub secret scanning + push
  protection are on; research/gitleaks.md).

## Next
1. Check `get_status` from Claude Desktop and Codex (after a restart) shows the same
   config and allowlist; `uvx` users get 2.6.0 via the tray's update.
2. Unverified: someone else's sticker shape (media `other`?) and the zh-TW video
   placeholder (need a message from someone else); a positive Watch E2E.
3. Stickers send probe or park; optional AppUserModelID (research/windows-shortcut.md).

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
- Private terms come from the LINE allowlist (`get_status`, names only) and the user, not
  from memory. The check never prints matched text; on a hit, ask the user before acting.
- Never print real chat names or messages; the audit log and `scheduled.json` hold real
  data. Keep the test group, bot and real group names (in Claude's memory) out of repo files.
  The real group is read-only for masked shape probes.
- `uiautomation` only on worker threads. GUI strings are literal Unicode in `gui/strings.py`;
  EN and zh-TW parity is tested, and toasts must stay under 256 characters.
- Talk to the user in Traditional Chinese, with English for technical terms. Repo files are
  in English.
