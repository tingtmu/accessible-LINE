# Plan 006: settings tray app + opt-in auto pop-out (1.1.0)

## Context
A Haiku session tested the MCP on 2026-12-17 (Keep Memo). It worked, but a common user hit
four walls before one message went out: `send_disabled` → `pending_review` →
`switch_disabled` → manual pop-out. Two causes:
1. Approving `agent_changes_to_review` and reading settings means hand-editing
   `%APPDATA%\accessible-line\config.json`. Users need a tray icon + settings window.
2. Chats must be popped out by hand. The user accepts that LINE briefly comes to the front,
   as an **opt-in** setting (default off).

Decisions made with the user: tkinter + pystray; MCP opt-in auto pop-out; review semantics
unchanged (GUI shows and clears the list); the MCP server auto-starts the tray.
Revised after the Opus adversarial review (findings C1–C2, I1–I7, N1–N6 folded in below).

## Step 0 — save plan, research, review (AGENTS.md workflow)
- Save as `plan/006-settings-tray-and-popout.md` (this text, reviewed).
- Context7: pystray (Win32 backend, `run_detached`, `notify`) and Pillow. Verify: tkinter
  exists in uv-managed Python 3.12; `[project.gui-scripts]` works under `uvx`; `uv_build`
  ships `assets/` in the wheel. Notes → `research/gui-tray.md`.
- **Live spike (Keep Memo / test group only):** the class-based (non-localized) UIA path to
  pop out a chat (row context menu, header button, double-click); whether LINE remembers
  popped-out windows after restart; whether the main window still shows the chat after a
  pop-out (would trip the `ambiguous` check, `line_ui.py:219-222`); whether a tray started
  by the MCP server survives the Claude session ending (job object). Record in
  `research/m2-send-options.md`, no real names. If no non-localized path exists, stop and
  return to the user before Step 3.

## Step 1 — settings tray app (`src/accessible_line/gui/`)
- **Threading (fixed design):** Tk owns the main thread; pystray via `run_detached`.
  pystray callbacks only put items on a `queue.Queue`; Tk drains it with `root.after`.
  Never touch Tk from pystray callbacks. Set per-monitor DPI awareness at start.
- `tray.py`: icon + menu (開啟設定 / 待審變更 (N) / 結束). Polls `config.json` (~2 s).
  When `agent_changes_to_review` goes from empty to non-empty: Windows notification with
  **only** "N 項變更待審核" (entries contain chat names; toasts persist in Action Center /
  lock screen). No badge icon (menu count is enough).
- Single instance: tray takes a `Local\accessible-line-tray-<version>` named mutex at start
  and exits if it is held (helper lives in `gui/`, not in read-only `winapi.py`). After an
  upgrade the old tray keeps running; documented: 「結束」 the tray and it restarts with the
  next MCP server.
- `window.py` (tkinter):
  - Global: `send_enabled`, `dry_run_default`, `message_prefix`, `max_length`, rate limit,
    `auto_popout`, `start_tray`.
  - Chat table: name, read, send, group; add / remove.
  - Review panel lists `agent_changes_to_review`; the user may adjust the table, then
    「核准全部」 clears the list.
  - **Approval bound to what was shown (I1):** the window keeps the hash of the content it
    displays and saves with exactly that hash via `ConfigStore.save`. On
    `config_changed_externally`: never retry; reload, highlight new review entries, and
    require a fresh click. The 2 s poll does not silently refresh an open edit.
  - pydantic errors shown as friendly text.
- Audit: no GUI audit entry; the server already records external changes as
  `actor="human"` (`server.py:77-79`).
- Errors: under `pythonw` stderr is `None` → log exception type + traceback (no UI text, no
  chat names) to `%LOCALAPPDATA%\accessible-line\tray.log`; show a friendly dialog.
- UI strings en + zh-TW chosen from the Windows UI language (small dict).
- Icons: `src/accessible_line/assets/icon.png` + `icon.ico`; window uses `iconbitmap`.
- Entry point `[project.gui-scripts] accessible-line-settings = "accessible_line.gui.tray:main"`.
- Deps: `pystray`, `Pillow` as normal dependencies. The GUI never imports `uiautomation`.

## Step 2 — MCP server auto-starts the tray
- `server.py` `lifespan`: if `start_tray` (default true, human-only, not in
  `UPDATABLE_KEYS`), always spawn the tray and let it exit on a held mutex. Launch safely
  (C2): `Path(sys.executable).with_name("pythonw.exe")` with `-I` (isolated: ignores CWD and
  `PYTHONPATH`), `-m accessible_line.gui.tray`, `cwd` = config folder, stdin/stdout/stderr
  `DEVNULL`, `close_fds=True`, `DETACHED_PROCESS` (+ `CREATE_BREAKAWAY_FROM_JOB`, falling
  back to a plain launch if refused). Never wait on it; any failure → stderr log only.
- No 「登入時啟動」 Run key (uvx cache paths are unstable; YAGNI).

## Step 3 — opt-in auto pop-out (`auto_popout`, default false)
- `config.py`: `auto_popout: bool = False`, in `UPDATABLE_KEYS`;
  `policy.widening_changes`: enabling it is widening (→ review).
- `line_ui.py`: pop-out is **its own step, not part of a send (C1)**: `send` keeps both
  `_require_background()` checks (`line_ui.py:283-285`, the guard against the user's typing
  landing in LINE). When the allowlisted target is not open and `auto_popout` is on: pop it
  out via the Step 0 path (class/structure only), then
  - `send_message` → new fixed code `popped_out_retry` ("opened the chat window; LINE is in
    front, retry when the user has switched away"); nothing typed.
  - `read_messages` → read the new popped-out window and return (`popped_out: true`).
  Groups still require the exact window-title check. Audit the pop-out (no names).
- Refuse pop-out when LINE is hidden to the tray / minimized (existing `line_hidden` /
  `line_minimized`): restoring windows stays forbidden (I3).
- AGENTS.md / README / tool descriptions: state the single exception (opt-in pop-out may
  bring LINE to the front once per chat). `switch_disabled` text mentions `auto_popout`.

## Step 4 — extra friction fixes
- `get_status`: per allowlisted chat `ready_to_send` (send allowed, global send on, no
  pending review, window open — reuse the `list_chats` open state; groups need a popped-out
  window), so the agent reports all blockers at once.
- `pending_review` message points to the tray app 「待審變更」.
- README: residual risk — an agent with UIA/computer-use tools could press 核准全部; no worse
  than editing the JSON (N4).

## Compatibility (I4)
`Settings` is `extra="forbid"`: once 1.1.0 writes `auto_popout`/`start_tray`, a running
1.0.0 server fails with `config_invalid`. CHANGELOG + README: restart all agents / the tray
after upgrading. A long-lived tray holds its uvx env open (HANDOVER "Access denied" gotcha):
document "結束 tray before upgrading". Live-test an upgrade from 1.0.0.

## Critical files
`src/accessible_line/{config.py, policy.py, server.py, line_ui.py, errors.py}`, new
`src/accessible_line/gui/{tray.py, window.py, single_instance.py}`, `assets/`,
`pyproject.toml`, `README.md`, `AGENTS.md`, `ROADMAP.md`, `CHANGELOG.md`, `tests/`.

## Verification
- Unit: GUI model layer (thin tk widgets) — save with displayed hash, refusal on external
  change, review clearing; toast text has no names; `auto_popout` widening; `popped_out_retry`
  path and hidden/minimized refusals on synthetic fixtures; `ready_to_send`; launch argv
  contains `-I`, `pythonw.exe` next to `sys.executable`, DEVNULL.
- Live (Sonnet verifier): two MCP servers → one tray icon; agent enables send → toast
  "1 項變更待審核" → approve → send works. Keep Memo closed + `auto_popout` on → send returns
  `popped_out_retry`, window is open; switch away → retry sends. `auto_popout` off →
  `switch_disabled`, foreground untouched. Tray survives the session ending (or documented).
- ruff, pytest, `scripts/privacy_check.py`; Opus adversarial review of the diff; bump to
  1.1.0 per `docs/RELEASING.md`.

## Refinements after the user's first look (2026-12-17)
1. **Pastel theme** matching the icon (blue / white / orange on cream): ttk `clam` theme,
   white cards on a cream background, pastel blue buttons, orange "approve" accent. Style
   code in `gui/theme.py`.
2. **Chat picker**: users do not remember exact chat names. "Pick from LINE" reads the
   names of the chats in LINE's visible chat list plus popped-out windows (names only, never
   previews), on the UIA worker thread inside the GUI process, only when the user clicks it.
   Names stay in the GUI's memory; nothing is logged. Group candidates (member token in
   the row) are pre-marked `group`. Manual entry stays for chats not visible. AGENTS.md's
   rule "data for non-allowlisted chats never leaves line_ui.py" gets one stated exception:
   this local, user-initiated picker (never reachable through MCP).
   Row names are `name, [unread], [N people], preview, date`: the name is taken up to the
   first ", " (a name that itself contains ", " is shown cut; the user can type it).
3. **Autosave**: every change is saved at once (text fields after a short pause); invalid
   values are shown and not saved. The window reloads by itself when config.json changes
   elsewhere (new review entries marked NEW). Approval stays a separate button whose
   confirmation lists every entry, and it saves with the hash of the file on screen.
