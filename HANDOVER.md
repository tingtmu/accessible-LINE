# HANDOVER

Session relay for the next session: only what is needed to pick up the work.
Rewrite it whole at the end of each session (never append), drop anything done or stale,
and keep it under 100 lines.

## State (2026-12-18)
- **2.1.0 is released** (PyPI `accessible-line-mcp`): scheduled messages, Restore defaults,
  attention badge, select all in Pick from LINE.
- **Unreleased on main (plan/012, commit c94cd7f):** the first tray the MCP server starts
  (`--background`, `ACCESSIBLE_LINE_CONFIG` unset) creates `accessible-LINE.lnk` in the
  Start menu and on the Desktop (`gui/shortcut.py`, comtypes, `%LOCALAPPDATA%\accessible-line\
  shortcuts.json` marker + `app.ico`). Deleted links stay deleted; an older version never
  retargets a newer live one. New users (no marker, empty allowlist) get the settings window
  once without focus + a welcome toast. Version in the tray menu and under the window title.
  `comtypes` is now a declared dependency. Research: `research/windows-shortcut.md`.
- `GLOSSARY.md` is the shared vocabulary. Use its terms.
- Competitive note: favour MCP-only features (Windows, fully background, per-chat
  allowlist, review gate, any MCP client).

## Next
1. **Bug (pre-existing, found by the verifier):** at every tray start Tk's withdrawn,
   invisible root window (`tk.Tk()` + `withdraw()` in `tray.main`) becomes the foreground
   window, so the user's keyboard focus moves to an invisible window whenever an agent
   session starts. Fix so a `--background` tray never takes the foreground; verify with
   `GetForegroundWindow` before/after (harness idea in `.tmp/v012/step4h.py`).
2. User check of plan/012 on the real machine: first run creates both shortcuts (search
   "accessible-LINE" in Start), pinning works. Not verified: the version label text
   (Tk labels have no UIA text) and the welcome toast. Optional later: AppUserModelID so a
   pinned shortcut groups with the window (snippet in research/windows-shortcut.md).
3. Release 2.2.0 when the above is done (CHANGELOG [Unreleased] is filled).
4. ROADMAP "Next (2.x)": send stickers (research spike), structured MCP output,
   README.zh-TW, audit rotation, pyright + coverage in CI. Opus nits: winmutex/single_instance
   duplicate `_k32`; a test that the LINE mutex is released by the worker thread after a
   timeout.

## Known limits / not verified
- `hand_back_focus` restores keyboard focus, not the z-order (cosmetic,
  research/foreground.md).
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
- Scheduled-message tests: `.tmp/sched_e2e.py send|approval` (own `.tmp` config, Keep Memo
  open). `scheduled.json` lives in `%LOCALAPPDATA%\accessible-line\` and holds message text
  until final: never print it. Test trays: `.tmp` config + `LOCALAPPDATA` (see
  `.tmp/run011.ps1`), stopped by PID; never stop the user's own tray.
- LINE facts (research/foreground.md, research/line-behaviors.md): a pop-out jumps twice and
  itself counts as input; Qt clamps one wheel message to one page; message items carry no
  structure. Posted keys go to Qt's focus widget: click the input and probe one char first.
- Never print real chat names or messages (the audit log holds real names); keep the test
  group and bot names (in Claude's memory) out of repo files. `uiautomation` only on worker
  threads. Smoke config sets `start_tray: false`.
- GUI strings are literal Unicode in `gui/strings.py` (EN and zh-TW parity is tested).
- Talk to the user in Traditional Chinese, with English for technical terms. Repo files are
  in English.
