# HANDOVER

Session relay for the next session: only what is needed to pick up the work.
Rewrite it whole at the end of each session (never append), drop anything done or stale,
and keep it under 100 lines.

## State (2026-12-18)
- **2.2.0 is released** (PyPI `accessible-line-mcp`, tag `v2.2.0`, GitHub Release made;
  `uvx accessible-line-mcp` verified from PyPI). Nothing unreleased on main.
  - The first tray the MCP server starts (`--background`, `ACCESSIBLE_LINE_CONFIG` unset)
    creates `accessible-LINE.lnk` in the Start menu and on the Desktop (`gui/shortcut.py`,
    comtypes; marker `shortcuts.json` in `%LOCALAPPDATA%\accessible-line\` records version,
    target and icon, so a moved icon retargets the links). Deleted links stay deleted.
    New users get the settings window once without focus + a welcome toast. Verified on the
    real machine: both shortcuts appear and the icon shows.
  - The icon ships as package data (`gui/app.ico`, made by `scripts/make_icon.py`; a test
    fails if it drifts from `gui/icon.py`). Never write it under `%LOCALAPPDATA%`: a server
    started by a packaged app (Claude desktop) gets that folder virtualized per package, so
    Explorer shows a blank icon (research/windows-shortcut.md).
  - Tray started by the server no longer takes the foreground (`tray._hidden_root`).
  - CI actions on Node 24; `release.yml` ran green for the first time with 2.2.0.
- `GLOSSARY.md` is the shared vocabulary. Use its terms.
- Competitive note: favour MCP-only features (Windows, fully background, per-chat
  allowlist, review gate, any MCP client).

## Next
1. ROADMAP "Next (2.x)": send stickers (research spike), structured MCP output,
   README.zh-TW, audit rotation, pyright + coverage in CI. Opus nits: winmutex/single_instance
   duplicate `_k32`; a test that the LINE mutex is released by the worker thread after a
   timeout.
2. Optional: AppUserModelID so a pinned shortcut groups with the window (snippet in
   research/windows-shortcut.md).
3. Not checked: uvx environments created from inside a packaged app could be virtualized
   too (then both `pythonw.exe` and `app.ico` are invisible to Explorer). Not the case on the
   user's machine; try a uvx install started from the Claude app if a user reports it.

## Known limits / not verified
- `hand_back_focus` restores keyboard focus, not the z-order (cosmetic).
- The tray's foreground lock is system-wide for a few hundred ms at a background tray start:
  a `hand_back_focus` in that instant fails (low odds).
- uvx shortcuts point into uv's cache: dead after `uv cache clean` until the next
  server-started tray repairs them (`uv tool install` is stable; README says so).
- Wheel scrolling in the main window (only popped-out windows scroll); zh-TW `已讀` marker
  shape (only the English UI was seen).
- Restore defaults: an agent write in the instant between reset and reload shows "restored"
  instead of "reloaded" (approval safety unaffected).
- `scripts/smoke.py --send` needs `--auto-popout --hand-back` (or Keep Memo already popped
  out) and an idle user; a run without them fails on `switch_disabled`.

## Waiting on the user
- Optionally fill `.tmp/private-terms.txt` for `privacy_check.py`.

## Gotchas
- `uv sync` fails with "Access denied" while the `line` MCP server holds
  `.venv\Scripts\accessible-line-mcp.exe`. Use `uv run --no-sync ...` / `.venv/Scripts/python.exe`
  and `uv pip install`; `uv lock --check` instead of `uv sync --locked` in the release
  checklist. Stale servers make Claude Code report `CONNECTION_CLOSED`: end the old
  `accessible-line-mcp` processes and restart.
- The user's tray runs the editable `.venv` code: Quit it from the tray menu, then start
  `.venv\Scripts\accessible-line-settings.exe` to pick up new code.
- Stop test processes only by explicit PID, never by a command-line pattern (a broad match
  can hit the user's tray or your own shell). Test servers: use a config with
  `"start_tray": false` or they leave trays behind. `uvx accessible-line-mcp --help` runs the
  stdio server and hangs: pipe an MCP `initialize` instead.
- Live tests: LINE in the background and the user idle. `.tmp/wait_ready.py` (env
  `PROBE_CHAT`) waits for "chat not popped out, LINE in back, user idle 3 s". A closing
  window can raise a transient COMError in UIA walks.
- Test trays: `.tmp` config via `ACCESSIBLE_LINE_CONFIG` + `LOCALAPPDATA` (see
  `.tmp/run011.ps1`), stopped by PID (the venv `pythonw` is a launcher with a child: kill
  the tree); never stop the user's own tray. With `ACCESSIBLE_LINE_CONFIG` set no shortcut
  is written. Foreground probe: `.tmp/fg/tray_probe.py [--background|welcome]`. Killing a
  probe process can hand the foreground to the next window (LINE): keep probes few.
- Scheduled-message tests: `.tmp/sched_e2e.py send|approval` (own `.tmp` config, Keep Memo
  open). `scheduled.json` holds message text until final: never print it.
- LINE facts (research/foreground.md, research/line-behaviors.md): a pop-out jumps twice and
  itself counts as input; Qt clamps one wheel message to one page; message items carry no
  structure. Posted keys go to Qt's focus widget: click the input and probe one char first.
- Never print real chat names or messages (the audit log holds real names); keep the test
  group and bot names (in Claude's memory) out of repo files. `uiautomation` only on worker
  threads; comtypes for shortcuts only on its own thread. Smoke config sets `start_tray: false`.
- GUI strings are literal Unicode in `gui/strings.py` (EN and zh-TW parity is tested).
- Talk to the user in Traditional Chinese, with English for technical terms. Repo files are
  in English.
