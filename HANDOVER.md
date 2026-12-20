# HANDOVER

Session relay for the next session: only what is needed to pick up the work.
Rewrite it whole at the end of each session (never append), drop anything done or stale,
and keep it under 100 lines.

## State (2026-12-20)
- **2.6.0 is released** (PyPI, tag `v2.6.0`, GitHub Release, MCP registry; plan/022). One
  state root `%USERPROFILE%\.accessible-line\` (`paths.py`, `migrate.py`).
- **On `main`, unreleased (CHANGELOG Unreleased), CI green:**
  - plan/023: `privacy_check.py` reinforced (dev tooling).
  - plan/024: a click on a tray toast does what a left click on the icon does.
  - plan/025: WinRT toasts (`gui/toast.py`, new dependency `windows-toasts>=1.4,<1.5`): a
    click also works from the notification center while the tray runs. Windows shows them
    only if the **Start menu** link carries `System.AppUserModel.ID` = `AccessibleLine.Tray`
    and `ToastActivatorCLSID`; `shortcut.write_link` writes both, the marker key `"toast"`
    makes existing installs rewrite once. Without such a link the tray keeps the balloon.
    Verified live with a test tray (on screen, notification center, tray stopped).
  - plan/026: settings window batch remove (○ tick column, Select all/Clear, "Remove (n)",
    confirm for 2+ or Delete, Space ticks, keyboard-focus row highlight). GUI-only.
- `redact_messages` is still written only when it is off (`READ_ONLY_KEYS`).
- `mcp-publisher` 1.8.38 is in `.tmp/mcp-publisher/`; the user runs `login github` right
  before `publish`. Ask the user before any tag, release or registry publish.
- `.tmp/private-terms.txt` exists on the dev PC (real group name only, user's choice).

## Next: release 2.7.0
Minor bump: new dependency, toast behaviour, batch remove (plan/026). Follow `docs/RELEASING.md`, plus:
1. Before tagging, check plan/025 on the real tray: Quit the user's tray, let the MCP server
   start it (`--background`, so it syncs): `accessible-LINE.lnk` in the Start menu should
   then carry the ID (`shortcut.read_toast_identity`), and a real toast should show as
   "accessible-LINE". Not yet checked live: the first-run welcome toast right after the link
   is created (accepted risk, plan/025).
2. Wheel check in a clean venv: `windows-toasts` and its 6 `winrt-*` deps install (Windows
   wheels only; CI and the build job are fine).
3. Bump `pyproject.toml` and `server.json` (two `version` fields), `uv lock`, CHANGELOG.
Later: a Start from a toast click while no tray runs (ROADMAP Open item); someone else's
sticker shape and zh-TW video placeholder; a positive Watch E2E; stickers send probe or park.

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
  - Toast live tests: a test tray uses `AccessibleLine.Tray.Test` and needs a hand-made
    Start menu link `accessible-LINE Test.lnk` written by `shortcut.write_link(...,
    toast.TEST_AUMID)`; remove it and `unregister_hkey(toast.TEST_AUMID)` afterwards.
    `.tmp/t024/scheduled.json` holds one synthetic entry: reset its state to
    `pending_approval` if it was approved, or no toast is sent.
  - GUI tests share one session-scoped Tk `root` fixture (`tests/conftest.py`): a second
    `tk.Tk()` loses images cached by the first.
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
