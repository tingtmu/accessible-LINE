# HANDOVER

Session relay for the next session: only what is needed to pick up the work.
Rewrite it whole at the end of each session (never append), drop anything done or stale,
and keep it under 100 lines.

## State (2026-12-18)
- **2.1.0 is released** (PyPI `accessible-line-mcp`, GitHub Release v2.1.0): scheduled
  messages (plan/010), Restore defaults + `hand_back_focus` default on (plan/009), and the
  settings-app items of plan/011:
  - Attention badge: while scheduled messages wait for approval or agent changes wait for
    review, the whole tray icon becomes a red square with a large white count (1-9, "9+";
    a corner dot was unreadable at 16 px). Tooltip has the count. A left click (pystray's
    default item; there is no double-click) opens Scheduled messages while approvals wait.
    The settings window's Scheduled messages button turns red with the count.
  - Pick from LINE: Select all / Clear (only rows shown under the search, not yet added),
    "Add (N)", one dialog on Add: Read only / Read and send / Cancel (keeps picks). Groups
    show `name (N)` (display only; config keeps the bare name, the settings table has no
    count).
  - `parsing.row_candidate` returns `(name, members)` and reads the member token only right
    after the name or the unread count (preview text must never become a count). Residual:
    a 1:1 row whose preview right after the unread count is exactly "3人" reads as a group.
- `GLOSSARY.md` is the shared vocabulary (Read receipt vs Mark as read, Foreground, User,
  Scheduler). Use its terms.
- Competitive note: favour MCP-only features (Windows, fully background, per-chat
  allowlist, review gate, any MCP client).

## Next (ROADMAP "Next (2.x)", in order)
1. **App icon and shortcut** (user request): a real .ico and a Start menu / desktop shortcut
   (pinnable to the taskbar) that opens the settings window like a tray click. Today only
   `accessible-line-settings.exe` exists, without an icon. Research how to create the
   shortcut from a pip/uvx install first (`research/`).
2. Send stickers (research spike), structured MCP output, README.zh-TW, audit rotation,
   pyright + coverage in CI. Opus nits left: winmutex/single_instance duplicate `_k32`; a
   test that the LINE mutex is released by the worker thread after a timeout.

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
