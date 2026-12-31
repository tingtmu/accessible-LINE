# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Fixed
- The settings window shares one taskbar button with a pinned accessible-LINE shortcut, and pinning the open window
  pins the app (while its Start menu shortcut exists); before, that pinned Python and the pin opened nothing
  (plan/036). Remove such a pin and pin again.

## [2.12.0] - 2026-12-30

### Security
- A chat the agent gives itself Read permission for cannot be read, previewed or watched until you approve
  the change in the settings app (`read_pending_review`, plan/034). Before, only sending waited for your approval.
  A Read permission still waiting for approval when you update stops working until you approve it. Restart
  every agent and the tray: older versions do not check this.

### Changed
- Turning Read on for a chat yourself in the settings app settles the agent's own waiting Read change for it.
- LINE Desktop 26.7 is tested and reported as `supported`; `tested_series` now lists both (`26.6, 26.7`).
- The tray also notifies you when an agent adds a change while others already wait for approval.

### Fixed
- `read_messages` gave some replies no `time` and left it at the end of their text (plan/035).
- In the zh-TW LINE UI, a reply whose text looked like a photo could get an `attachment_number` (plan/035).

## [2.11.0] - 2026-12-29

### Added
- The agent can search one chat by keyword with the new tool `search_messages` (plan/032). It uses LINE's own search bar
  in the chat's popped-out window, in the background, and returns up to 20 hits, newest first, each with the messages
  around it. LINE's search misses some messages, so "no hit" does not mean there is no such message.

### Changed
- `read_messages` scrolls a chat you had scrolled up back to its bottom before reading, if LINE is in the background and
  another program's window covers the middle of the chat (plan/033). You lose your place there. A chat you can
  see is still left alone.

### Fixed
- `read_messages` could return old messages as the latest after you jumped to an old message in that chat
  (LINE then drops the newest ones from its list). It now says `may_miss_newest: true` whenever
  the chat is not at its bottom (plan/031). Reads with `since` or `until` say it through `coverage`.

## [2.10.0] - 2026-12-28

### Added
- The agent can see photos, video covers and stickers with the new tool `view_attachment` (plan/030):
  LINE's thumbnail of one message, captured in the background. It is off for every chat until you turn on
  **Images** for it in the settings app; no agent can. Images are not redacted.
- `read_messages` gives such messages an `attachment_number`, and `list_allowed_chats` lists the
  `attachments` permission.

### Changed
- Servers older than 2.9.0 report `config_invalid` once Images is on for a chat: update and restart
  every client first.
- A file whose name contains "Photos" is no longer reported as a photo, and someone else's sticker
  now has `media: "other"`.

## [2.9.0] - 2026-12-28

### Added
- `send_message` and `schedule_message` accept several lines (plan/028). Line breaks at the
  start and end of the text are dropped. The Scheduled messages window shows every line.
- `read_messages` takes `since` and `until` (`YYYY-MM-DD`, both inclusive) to read the messages of
  certain days (plan/029). `coverage` says whether all of them were read; `undated` counts
  messages whose day is not certain. A bad range is `invalid_date_range`.
- `config.json` may hold `attachments` for a chat, in preparation for viewing images (plan/030). It is
  kept on save and does nothing yet; no agent can set it. Do not set it by hand: servers up to 2.8.0
  then report `config_invalid`.

### Changed
- `read_messages` scrolls up for at most 20 seconds (was 10) to load older messages.
- In a group chat, `@` at the start of any line is refused (`mention_text`).
- A line break in `message_prefix` is refused as `invalid_text`; `multiline_text` is gone.
- The `input_changed` message says to clear our leftover text from LINE's message box.

## [2.8.0] - 2026-12-22

### Changed
- A Watch now works while its chat is open behind other windows, popped out or in LINE's main
  window: LINE keeps new messages unread there until you go to the chat (plan/027). It pauses
  (`chat_open`) only while you are looking at the chat. `list_watches` reports `chat_open` also
  when it happened during the wait.
- `watch_chat` warns `already_unread` when the chat had unread messages before the watch, so an
  answer that came before it is not overlooked.

## [2.7.1] - 2026-12-20

### Fixed
- Group chats: `list_allowed_chats` now reports their unread count, and a Watch on a group
  fires when a new message arrives. LINE shows a group row's unread badge after its member
  count, which was read as part of the last-message preview, so the count was missing.

## [2.7.0] - 2026-12-20

### Added
- Settings window: remove several chats at once (plan/026). Tick chats by clicking their
  name or the new ○ column (or Space on the focused row), use Select all / Clear, then
  "Remove (n)". Removing
  two or more chats, or pressing Delete, asks first.

### Fixed
- Clicking the tray's toast (e.g. "scheduled, waiting for approval") now does what a left
  click on the tray icon does: it opens Scheduled messages while some wait for approval
  (plan/024). The tray now shows Windows (WinRT) toasts, so the same click also works later
  from the notification center while the tray runs (plan/025). This needs the Start menu
  shortcut: the tray adds its AppUserModelID and toast activator to the shortcuts once, and
  without a Start menu shortcut it keeps the old tray balloon. New dependency:
  `windows-toasts`.

### Changed
- `scripts/privacy_check.py` (plan/023, development tooling) now fails locally when
  `.tmp/private-terms.txt` is missing or empty (GitHub Actions only prints a notice), and scans
  current files for emails, `C:\Users\<name>` paths, Taiwan mobile numbers and token formats.
  Output shows `path:line kind`, never the matched text.
- `docs/AGENT-SETUP.md`: opencode registration and a short local-model (Ollama, llama.cpp) note;
  opencode and Codex were checked with a small Gemma 4 model on the read tools and a send dry run.

## [2.6.0] - 2026-12-19

### Changed
- **One shared state root** (plan/022): all state moved to `%USERPROFILE%\.accessible-line\`
  (`config.json` and `update.json` at the root; `state\` holds `audit.jsonl`,
  `scheduled.json`, `watches.json`, `tray.log`, `shortcuts.json`). The Claude desktop app is an
  MSIX package, so a server it started had `%APPDATA%` and `%LOCALAPPDATA%` virtualized and kept
  private copies; agents saw different allowlists, audit logs and rate limits. Now every agent
  on the PC shares one config, audit log (one rate limit), scheduled messages and watches.
  `ACCESSIBLE_LINE_CONFIG` and `ACCESSIBLE_LINE_AUDIT` still override.
- `get_status` shows `config_path` and `audit_log_path` as `%USERPROFILE%\.accessible-line\...`
  (or `<custom>\<name>` for overrides).

### Added
- **Migration:** the first 2.6 start moves the real 2.5.x files from `%APPDATA%\accessible-line`
  and `%LOCALAPPDATA%\accessible-line` once (marker `migrated.json`). The Claude desktop app's
  virtualized copies are deleted (its `config.json` is used only if there is no real one), so
  the rate limit forgets sends recorded in a deleted audit log once (at most one hour). One
  audit event, `state_migrated`, records counts.
- `get_status` `config_warning: "legacy_config_present"` when a 2.5.x config reappears (an
  older server still runs for some agent).
- `read_messages` messages carry an optional `media` field (`photo`, `video`, `file`, `other`
  for an empty-text message, e.g. your own sticker). LINE exposes only placeholder text, so the
  content cannot be read. English and zh-TW LINE UI verified (zh-TW video not yet); parsed from text, so a message can imitate it.

### Upgrade notes
- **Restart every agent after updating** so all run 2.6.0.
- uvx environments are per host (the Claude desktop app's uv cache is virtualized too), so the
  tray's one-click update updates only the environment of the host that started it.

### Docs
- README and README.zh-TW: Install and Connect your agent moved to the top, with a line to paste
  to an agent; new paths; notes on the shared config and on photos, videos and stickers.
- New `docs/AGENT-SETUP.md`, written for AI agents.
- ROADMAP: the three "to discuss" items are done.

## [2.5.1] - 2026-12-19

### Added
- Settings app: a "Hide likely secrets in messages from the AI agent" checkbox in the General
  card (`redact_messages`, human-only). Turning it off asks for confirmation; Restore defaults
  turns it back on. Turning redaction off writes `redact_messages: false`, and servers older
  than 2.5.0 then report `config_invalid`: update them. While it is on, the key is not written.

### Changed
- Chat names longer than 100 characters are refused when added (`set_chat_permission`, the
  settings app's Add) and skipped by "Pick from LINE". Names already in a config still load.

### Docs
- README: the audit log rotates at 5 MB and keeps three older files.

## [2.5.0] - 2026-12-19

### Added
- **Watch** (plan/019): `watch_chat`, `list_watches(wait_seconds)` and `cancel_watch` wait for
  the next incoming message in an allowlisted chat. The tray's Watcher reads the chat list's
  unread counts every ~20 s (nothing is opened or marked read) and shows a toast with the chat
  name only. State in `watches.json`; no new setting.
- **Redaction** (plan/016): likely secrets in message text and chat-list previews (private
  keys, API keys and tokens, card numbers, Taiwan national IDs, the value after keywords such
  as `password`/`密碼`/`PIN`/`OTP`/`驗證碼`) are replaced by `[REDACTED:<kind>]` before they
  reach the agent. Human-only setting `redact_messages`, on by default; this release only
  reads it (a saved default config omits it, so 2.4.0 servers keep working).
- `README.zh-TW.md`, a Traditional Chinese README (a unit test keeps its code blocks and
  sections in step with the English one).
- MCP registry metadata (plan/017): `server.json` (`io.github.tingtmu/accessible-line-mcp`, PyPI,
  stdio) and its `mcp-name` line in the README; publishing steps in `docs/RELEASING.md`.
- `scripts/codex_e2e.py`: live check of the tools through headless Codex (`codex exec`).

### Changed
- Main-window chats scroll for older messages too (plan/018), with a re-check that the main
  window still shows the chat (the user may click another one): input from the user or a
  chat switch discards the final read and stops the scroll back.
- After a hand-back, LINE's windows are put back below the window the user was using
  (z-order restore), instead of staying on top (plan/018).
- A chat that is not in the chat list (scrolled out, or hidden by the list's own filter) is
  found through LINE's search box before popping it out; the box is cleared again (plan/018).
- Reading a chat marks messages read in zh-TW LINE as well (confirmed live, plan/018).
- **New installs start usable:** `send_enabled` and `auto_popout` default to on. A chat still
  needs its own `send` permission, so nothing can be sent until you allow a chat. An existing
  `config.json` keeps its saved values; a hand-written one that lacks these keys now gets them
  on. "Restore defaults" never turns either on.
- **Pop-outs wait for you to be idle** (also for users who already had `auto_popout` on): the
  row Invoke that takes the foreground waits until there has been no input for 1.5 s and no
  key or button is held, otherwise the call returns `line_in_use` (retry). Your next keys no
  longer land in a friend's chat input.
- Settings window: a read-only "Watching" column (until when, paused, replied) in the chats
  table; every setting that brings LINE to the front is grouped in the Advanced card.
- `.codex/config.toml` forwards `ACCESSIBLE_LINE_CONFIG` / `ACCESSIBLE_LINE_AUDIT` (Codex passes
  only a fixed set of environment variables to MCP servers) and allows 120 s per tool call.
- README: the client examples run the PyPI release with `uvx`; Codex notes (tested with
  codex-cli 0.179.0, approval of `send_message` in `codex exec`, `env_vars`, timeouts).
- The audit log rotates (plan/015): at 5 MB `audit.jsonl` becomes `audit.jsonl.1`, keeping
  three older files (`.1` to `.3`). The new file starts with trimmed copies (`"carried": true`) of
  the last hour's sends and the last settings change, so rate limits (also of older
  versions still running after an update) and `get_status` need only `audit.jsonl`.
- A send whose rate check cannot read the audit log (locked by the other process) is refused
  with `send_busy`; a refusal or send result the audit log cannot record no longer turns
  into `internal_error`.
- CI runs pyright (basic mode) and reports test coverage.

### Fixed
- A hand-edited or damaged `audit.jsonl` entry (no or bad `ts`, a timestamp without a time
  zone, a line that is not a JSON object, invalid UTF-8) no longer makes `get_status` and
  every send fail with `internal_error`: such entries are skipped.
- `accessible-line-inspect --help` no longer crashes when its output goes to a non-UTF-8
  console or pipe.

## [2.4.0] - 2026-12-18

### Added
- **Update from the tray** (plan/014): a daily PyPI check at tray start (opt-out in the
  settings window, stored in `update.json` next to `config.json`) and *Update to X.Y.Z…* in
  the tray menu and the settings window. `uvx` installs update in one click and the tray
  restarts as the new version; other installs show the command to run.

## [2.3.0] - 2026-12-18

### Added
- **Structured MCP output** (plan/013): every tool publishes an `outputSchema` and returns
  `structuredContent` (plus the same JSON as text), built from typed result models.

### Changed
- Result fields that are unknown or do not apply are omitted instead of `null` (settings diffs
  keep `null` for an added or removed chat).
- `get_status`: the allowlist and the agent changes awaiting review are now inside `settings`
  (`settings.chats`, `settings.agent_changes_to_review`), as `update_settings` returns them;
  the separate `allowlist` key is gone.
- A dry-run `send_message` reports `length` (was `final_length`), like a real send.
- `pydantic` is a declared dependency (it was already installed through `mcp`).

## [2.2.0] - 2026-12-18

### Added
- **Start menu and Desktop shortcut** (plan/012): the first tray the MCP server starts adds an
  `accessible-LINE` shortcut with an app icon (shipped in the package, so it also shows
  when the server runs inside a packaged app), so the settings app can be found after
  quitting the tray. A deleted shortcut is not recreated; an older version never retargets a
  newer one's shortcut. New users (no chat allowed yet) see the settings window once,
  without a focus grab, and a welcome notification.
- The version is shown in the tray menu and under the settings window title.

### Fixed
- A tray started by the MCP server no longer makes its invisible window the foreground
  window (the user's typing went nowhere whenever an agent session started).

### Changed
- The `not_allowed` error now points to the settings app (tray icon or Start menu).
- `comtypes` is a declared dependency (it was already installed through `uiautomation`).

## [2.1.0] - 2026-12-18

### Changed
- The rate limit counts a send once it starts typing; sends refused before that (chat not
  open, user busy in LINE, draft in the box) no longer use it up.
- The MCP server and the tray app never drive LINE at the same time (a session-wide lock).
- `hand_back_focus` is on by default (plan/009). It still acts only after an `auto_popout`
  jump, and `auto_popout` stays off by default. Existing config.json files keep their value.

### Added
- **Scheduled messages** (plan/010): `schedule_message`, `list_scheduled_messages`,
  `cancel_scheduled_message`. The tray app sends them at their time (retries within a send
  window). New human-only setting `approve_scheduled` (default on): a scheduled message
  waits for your approval in the tray's *Scheduled messages* window. `get_status` shows the
  PC's local time and UTC offset.
- Settings app: a *Restore defaults* button. Every setting goes back to its default; the
  chat list and the agent changes awaiting review are kept.
- Settings app (plan/011): while scheduled messages wait for approval or agent changes wait
  for review, the tray icon turns red and shows the count (the tooltip too); a
  left click on the icon then opens *Scheduled messages*. *Pick from LINE* gets *Select all*
  (follows the search), asks once on Add whether to allow read only or read and send, and
  shows a group's member count, `name (3)`, as LINE does.

## [2.0.0] - 2026-12-17

### Changed
- `send_message` works while LINE is the active window (plan/008): it waits until the user
  has not touched the keyboard or mouse for 1.5 s with no modifier key or mouse button
  held, and stops (removing its text) as soon as they do (`line_in_use`). A send that pops
  the chat out (`auto_popout`) now sends in the same call. **Breaking:** the error code
  `popped_out_retry` is gone.
- `read_messages` scrolls a popped-out chat up in the background (posted mouse wheel) when
  fewer than `limit` messages are loaded, then scrolls back; `limit` now goes up to 300.
  **Breaking:** the output drops `rendered_only` and adds `scrolled` and `reached_top`.
- Messages report `time` for own messages LINE marks as read (the "Read N" marker after
  the time used to hide it) and a new `read` field.

### Added
- Human-only setting `hand_back_focus` (default `false`, settings app): after `auto_popout`
  brings LINE to the front, give the foreground back to the window the user was using, if
  they are idle (best effort). Windows refuses this to a console-less MCP server, so it may
  make one zero-distance mouse move first (`SendInput`; the cursor does not move).
- Error code `line_busy`: a timed-out read is still scrolling.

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

