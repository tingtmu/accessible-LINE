# HANDOVER

Session relay for the next session: only what is needed to pick up the work.
Rewrite it whole at the end of each session (never append), drop anything done or stale,
and keep it under 100 lines.

## State (2026-12-18)
- **2.2.0 is released** (PyPI, tag `v2.2.0`). Start menu/Desktop shortcut, packaged icon
  (`gui/app.ico`, never under `%LOCALAPPDATA%`: research/windows-shortcut.md), tray never
  takes the foreground.
- **Unreleased on main: structured MCP output** (plan/013, CHANGELOG [Unreleased], meant
  for 2.3.0). `results.py` is the output contract: frozen pydantic models built by
  `line_ui`/`sending`/`compat`, returned by every tool, so each tool publishes an
  `outputSchema` and returns `structuredContent` + the same JSON text. JSON omits `None`
  fields (Python dumps keep them; `DiffEntry` keeps `null`). `server.guarded(Model, fn)`
  refuses any other result type (the SDK logs UI text when it validates a stray result).
  Agent-visible changes: `get_status.settings` holds `chats`/`agent_changes_to_review`
  (no `allowlist` key); dry-run send reports `length` (was `final_length`).
  - Verified: 382 unit tests (tests/test_results.py validates every tool through
    `mcp.Client`), live `scripts/smoke.py --auto-popout --hand-back` OK incl. a scrolled read.
  - Not verified: Claude Code itself on the new schemas. The `line` MCP server was
    `CONNECTION_CLOSED` this session (stale process): restart it and call get_status /
    read_messages. Client notes: research/mcp-structured-output.md.
- `GLOSSARY.md` is the shared vocabulary. Use its terms.
- Competitive note: favour MCP-only features (Windows, fully background, per-chat
  allowlist, review gate, any MCP client).

## Next
1. Verify in Claude Code (above), then release 2.3.0 (bump version, CHANGELOG date, tag).
2. Pre-existing bug (plan/013 diff review): a `send` entry with a bad `ts` in audit.jsonl
   makes the whole `get_status` fail (`audit.send_times` / `sends_within` parse every entry);
   make them skip bad entries like `last_config_change` now does in the server.
3. ROADMAP "Next (2.x)": send stickers (research spike), README.zh-TW, audit rotation,
   pyright + coverage in CI (the result models are ready for pyright). Opus nits:
   winmutex/single_instance duplicate `_k32`; a test that the LINE mutex is released by the
   worker thread after a timeout.
4. Optional: AppUserModelID so a pinned shortcut groups with the window (snippet in
   research/windows-shortcut.md).
5. Not checked: uvx environments created from inside a packaged app could be virtualized
   too. Try a uvx install started from the Claude app if a user reports it.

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
- `scripts/smoke.py` (reads too, not only `--send`) needs `--auto-popout --hand-back` (or Keep
  Memo already popped out) and an idle user; without them reads fail on `switch_disabled`.
  LINE's main window was seen minimized (IsIconic) while the user saw it open, then normal
  again minutes later: check `winapi.line_top_windows()` before blaming code.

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
