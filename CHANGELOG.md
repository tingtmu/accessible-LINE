# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [1.1.0] - 2026-12-17

### Added
- Settings app with a tray icon (`accessible-line-settings`, tkinter + pystray): view and
  edit every setting and the chat allowlist, approve agent changes. Saves only on top of the
  file it showed (an agent's change meanwhile needs a reload). A Windows notification
  reports how many changes wait for review, never their content. UI in English or
  Traditional Chinese, following Windows' language. Pastel theme matching the icon;
  changes save automatically; "Pick from LINE" lists the chats LINE shows (names only) with
  a search box, so users need not type exact names.
- The MCP server starts the tray app (isolated `pythonw -I`, one per config file); new
  human-only setting `start_tray` (default `true`).
- Opt-in `auto_popout` (default `false`, a widening change): a chat that is not open is
  popped out into its own window through the chat header's pop-out Button. This brings LINE
  to the front once per chat. `read_messages` then reads it; `send_message` stops with the
  new code `popped_out_retry` (nothing typed) and the agent retries. New code
  `popout_failed`.
- `get_status` reports `ready_to_send`: every blocker per chat at once (`send_disabled`,
  `pending_review`, `not_open`, `will_pop_out`).
- Settings app polish (plan/007): rounded cards and buttons (keyboard focusable, Space /
  Return activate); a text size picker (small / medium / large / extra large) saved as the
  new human-only setting `font_size` (default `medium`; agents cannot change it); agent
  changes to review are shown in plain language (en / zh-TW, with before and after values
  and the local time), and the approve dialog says what approving means.
- A smoother, better proportioned shield in the app icon, drawn anti-aliased at every size.

### Changed
- `pending_review` and `switch_disabled` messages point to the settings app.
- Review entries for raised or lowered numbers carry their values, e.g.
  `rate_limit.per_hour raised (30 -> 40)` (also in the `update_settings` warning and the
  audit log's `permission_widened`).
- New dependencies: `pystray`, `pillow`.
- Upgrading: a 1.0.x server cannot read a config written by this version (new keys); quit
  the old tray and restart agents after upgrading.

## [1.0.0] - 2026-12-11

### Added
- First feature set (never published before): M0 foundation, M1 read (`list_allowed_chats`,
  `read_messages`) and M2 send (`send_message`) over UI Automation and `PostMessage`, with an
  allowlist, audit log, rate limit and review gate.
- `get_status` reports the LINE version (read from `LINE.exe`'s file version), whether it
  is within the tested series (`supported` / `untested` / `unknown`) and a warning when it
  is not. The version never blocks anything: structural checks fail closed.
- Release tooling: `CHANGELOG.md`, `docs/RELEASING.md`, a tag-triggered release workflow
  (PyPI trusted publishing) and a `uv build` check in CI.
- Group chats can be read and sent to when the chat's config entry has `"group": true`. LINE's
  group header is `<name>, <N people>` (zh-TW `N人`); a group entry matches only a popped-out
  window titled exactly the chat name (new code `group_not_popped_out` otherwise). Entries
  without `group` keep exact header matching, so a renamed group cannot pass as a contact.
- `send_message` refuses, in a group chat, an `@` / `＠` at the start of the message or after
  a space, with the new code `mention_text`: that is where LINE opens its mention suggestions
  (observed live). `@` elsewhere (an email address, after CJK text) is sent.
- `scripts/smoke.py --group` for a group chat.
- Package metadata: classifiers, project URLs and license file.

### Changed
- `send_message` refuses any line break (LF, CR, CRLF, VT, FF, NEL, U+2028/2029, including a
  trailing one, or one in `message_prefix`) with the new error code `multiline_text`
  (it was `invalid_text`). Nothing is posted to LINE.
- If LINE's main window is visible but its layout is not recognized, tools now fail with
  `ui_not_recognized` (it was reported as `line_hidden`), and `get_status` shows
  `main_window: "unrecognized"`.
- The PyPI distribution is named `accessible-line-mcp` (it was `accessible-line`) so that
  `uvx accessible-line-mcp` works. The import package and the command names are unchanged.
  Run `uv sync` again after pulling this change (close any running MCP server first: Windows
  cannot replace its `.exe`).

