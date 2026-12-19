# 020: New-install defaults, "Watching" column, settings-window refine

Status: planned. User decisions (2026-12-19): the settings window is fine overall, but should
not get worse as features are added. Make it work out of the box with the user's own
settings, show who is being watched, and otherwise optimize and refine. No mockup round.

## 1. Defaults that work out of the box
- `Settings.send_enabled` and `Settings.auto_popout` default to `True` (`config.py`). Per-chat
  `send` stays `False`, so nothing can be sent until the user allows a chat.
  `read_opens_chat` and `switch_main_chat` stay off: they switch the main window on every
  call. `hand_back_focus` is already on.
- Who is affected:
  - Only new installs, and keys missing from a hand-written `config.json`.
  - A saved `config.json` holds every key explicitly, so existing users keep their values.
  - No new key, so the mixed-version rule is not touched.
  - "Restore defaults" now restores these new defaults. Its confirmation text says so.
- Text updates:
  - AGENTS.md hard rule: "the opt-in `auto_popout` setting (default off)" becomes "default
    on since plan/020; the user can turn it off".
  - README / README.zh-TW: "off by default" wording for `auto_popout`, and the send setup
    section (`send_enabled` is on, only the per-chat `send` is needed).
  - The welcome text, if it mentions these.
  - Tool descriptions in `server.py` that say "off by default" for `auto_popout`.
- Policy: an agent turning `auto_popout` or `send_enabled` *on* is still recorded for review.
  With the new defaults that happens only after the user turned them off.
- Tests: defaults, Restore defaults, the docs test (READMEs in parity), the policy tests
  still valid.

## 2. "Watching" column in the chats table
- `gui/window.py` chats `Treeview` gets a column `watch` (EN "Watching", zh-TW "監看中"),
  fed from `watches.json` (`watch.WatchStore`, read-only in the GUI).
- It is refreshed on the window's existing poll, only when the file digest changes, like
  the config.
- Cell values:
  - `until 18:30` (local time, today) or `until 12/21 18:30`
  - `paused` when the last poll paused (e.g. the chat window is open)
  - `✓ new message` for a `replied` entry until it is pruned
  - empty otherwise
- Strings in EN and zh-TW (parity test).
- Optional: a right-click or button "Stop watching" calls `watch.cancel` and writes the
  audit as actor `human`. Only if it fits the existing context-menu pattern; otherwise
  skip it.

## 3. Refine pass (keep it small)
- Take a screenshot of the window, EN and zh-TW, at medium and xlarge text, with
  `.tmp/shot_gui.py` or similar, using a `.tmp` config and synthetic chat names only.
- Fix what crowds or truncates:
  - the new column's width
  - the Advanced card's order (group foreground-related settings together, with a one-line
    hint)
  - wording that no longer matches the new defaults
- `window.py` is 491 lines: if the column and refine push it past ~550, move the chats-table
  code into `gui/chats_table.py`.
- No new settings in the window in this release. The redaction toggle ships in the
  follow-up release (mixed-version rule).

## Verification
- pytest, ruff, pyright, privacy_check.
- Screenshot check before and after, attached in `.tmp/` and not committed.
- A live tray started from `.venv` with a `.tmp` config (`ACCESSIBLE_LINE_CONFIG`,
  `LOCALAPPDATA` set, see `.tmp/run011.ps1`), stopped by PID. Never touch the user's own tray.

## Review 1 (Opus) folded in
- **Idle gate before every pop-out (HIGH, applies to opt-in users today too).** `_popout` on
  both the read and send paths waits for the user to be idle (no input for `IDLE_MS`, no key
  or button held: the `InputGuard.begin` idle test, also while LINE is in the background)
  before the row Invoke, and otherwise fails `line_in_use` (retryable). Otherwise a pop-out
  while the user types in another app takes the foreground, and their next keys land in a
  friend's chat input. Unit tests on both paths, plus a live check.
- **Read receipts** are stated where the default turns on: the `auto_popout` label hint, the
  welcome text and both READMEs ("an agent's first read of a chat that is not open pops it
  out and marks its messages read; while the window stays open, new messages are read as
  they arrive, and a Watch on it pauses").
- **Restore defaults never widens.** `model.reset` keeps the current `send_enabled` and
  `auto_popout` values (the review list records nothing for a human reset). `reset_confirm`
  text adjusted.
- **Watching column:**
  - `_form` / `row_values` / `_toggle_cell` read permissions by column id, and the `watch`
    column is never toggled.
  - The cell is set with `tree.set(item, "watch", …)`, without rebuilding rows.
  - The data reuses the entries `Watcher.tick` already loaded on the Tk thread. Catch
    `watch_busy` / `watch_invalid` so the config part of `_poll` still runs.
  - Per chat, an active `watching` entry wins; otherwise the latest final one shows.
  - Cell text: `until HH:MM` (or `until M/D HH:MM`), the pause reason (e.g. `chat window
    open`, `LINE minimized`), or `replied HH:MM`.
  - Times use `astimezone()` (local); compare dates in local time and re-render after
    midnight.
- **Hand-edited configs:** CHANGELOG/README upgrade note. A `config.json` missing
  `send_enabled`/`auto_popout` now gets them on.
- **Text sweep:** `config.py` comments, `line_ui.py` docstrings, `server.py`
  `read_messages` description, README.zh-TW. Tests that assumed False defaults get explicit
  fixtures. "Stop watching" in the GUI is skipped (no context-menu pattern).
