# HANDOVER

Session relay for the next session: only what is needed to pick up the work.
Rewrite it whole at the end of each session (never append), drop anything done or stale,
and keep it under 100 lines.

## State (2026-12-18)
- **2.1.0 is released** (PyPI `accessible-line-mcp`). **main is ahead with unreleased work**
  (CHANGELOG [Unreleased] is filled), all pushed, CI green:
  - plan/012: the first tray the MCP server starts (`--background`, `ACCESSIBLE_LINE_CONFIG`
    unset) creates `accessible-LINE.lnk` in the Start menu and on the Desktop
    (`gui/shortcut.py`, comtypes; marker `shortcuts.json` in
    `%LOCALAPPDATA%\accessible-line\`; icon shipped as `gui/app.ico`, never written at run
    time). Deleted links stay deleted; an older version never
    retargets a newer live one. New users (no marker, empty allowlist) get the settings
    window once without focus + a welcome toast. Version in the tray menu and under the
    window title. Research: `research/windows-shortcut.md`.
  - Fix: a `--background` tray sets up its Tk root under `LockSetForegroundWindow`, so it no
    longer makes an invisible window the foreground at every agent session start
    (`tray._hidden_root`, research/foreground.md).
  - CI actions on Node 24: checkout v7, setup-uv pinned to `v10.4.2` (immutable releases
    since v8: there is no moving `v10` tag), upload-artifact v7, download-artifact v8.
    `release.yml` is not exercised until the next tag: watch its first run.
- `GLOSSARY.md` is the shared vocabulary. Use its terms.
- Competitive note: favour MCP-only features (Windows, fully background, per-chat
  allowlist, review gate, any MCP client).

## Next
1. User check of plan/012 on the real machine (after restarting the tray, see Gotchas):
   first run creates both shortcuts, "accessible-LINE" is found in Start, pinning works, the
   version label and welcome toast look right (not verifiable by UIA: Tk labels have no UIA
   text). Optional later: AppUserModelID so a pinned shortcut groups with the window
   (snippet in research/windows-shortcut.md).
2. Release 2.2.0 (bump version, CHANGELOG date, tag; watch the release workflow).
3. ROADMAP "Next (2.x)": send stickers (research spike), structured MCP output,
   README.zh-TW, audit rotation, pyright + coverage in CI. Opus nits: winmutex/single_instance
   duplicate `_k32`; a test that the LINE mutex is released by the worker thread after a
   timeout.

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

## Waiting on the user
- Real config was reset by an earlier Restore defaults test: the user turns `send_enabled`,
  `auto_popout` and `switch_main_chat` back on if wanted.
- Optionally fill `.tmp/private-terms.txt` for `privacy_check.py`.

## Gotchas
- `uv sync` fails with "Access denied" while the `line` MCP server holds
  `.venv\Scripts\accessible-line-mcp.exe`. Use `uv run --no-sync ...` / `.venv/Scripts/python.exe`
  and `uv pip install`; `uv lock --check` instead of `uv sync --locked` in the release
  checklist. Stale servers make Claude Code report `CONNECTION_CLOSED`: end the old
  `accessible-line-mcp` processes and restart.
- The user's tray runs the editable `.venv` code: Quit it from the tray menu, then start
  `.venv\Scripts\accessible-line-settings.exe` to pick up new code.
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
