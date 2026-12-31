# accessible-LINE

English | [繁體中文](https://github.com/tingtmu/accessible-LINE/blob/main/README.zh-TW.md)

<!-- mcp-name: io.github.tingtmu/accessible-line-mcp -->

A local **MCP server** that lets AI agents (Claude Code, Codex, Gemini CLI, Cursor, VS Code, …)
read and send **LINE Desktop** messages on Windows, through **Windows UI Automation**, the same
accessibility API screen readers use (LINE PC 26.6+).

- **Works in the background**: never moves your mouse, never presses keys on your keyboard,
  never touches your clipboard. Sending posts window messages to LINE's own window only. One
  exception to focus: popping out a chat that is not open (`auto_popout`, on by default)
  brings LINE to the front once (see below).
- **Allowlist**: the agent can only see chats you list in `config.json` (one config shared by
  every agent on the PC). Other chats' names
  and messages never leave the server.
- **Transparent settings**: everything is in one human-readable `config.json`, which you can
  view and edit in a small **settings app with a tray icon** (approve agent changes there);
  `get_status` shows it all; every change (by you or the agent) is audited.

> ⚠️ **Disclaimer.** This is an unofficial tool, not affiliated with LINE. LINE's Terms of Use
> (§15) prohibit operating the service "by using BOT, cheat tools or other technical means";
> automation may put your account at risk. Use it at low volume, on your own account, at your
> own risk.

## Install
**Let your agent set it up.** Paste this line to your AI agent (Claude Code, Codex, ...):

> Read https://github.com/tingtmu/accessible-LINE/blob/main/docs/AGENT-SETUP.md and set up accessible-line-mcp by following it.

It installs and registers the server; you then choose the chats it may see in the settings
app. Or do it by hand:

Requirements: Windows 10/11, LINE Desktop 26.6+ running (its window may be behind others, but
not minimized), [uv](https://docs.astral.sh/uv/).

It is on PyPI as `accessible-line-mcp`: `uvx accessible-line-mcp` runs it without a clone (see
*Connect your agent* below). To work on it, or to run a checkout:

```powershell
git clone https://github.com/tingtmu/accessible-LINE
cd accessible-LINE
uv sync
```

### Supported LINE versions
Tested with LINE Desktop **26.6** and **26.7** (builds 26.6.0.4004 and 26.7.0.4043). `get_status` shows
`line.version` (read from `LINE.exe`'s file version) and `line.support`: `supported`,
`untested` (another version, with a warning) or `unknown`. The version never blocks a tool.
What keeps you safe is the layout check: LINE's windows are found by class names and
structure, and a tool only acts on a window whose expected parts are all found. If they are
not (for example after a LINE update) it **fails closed**: nothing is read or typed, and the
error is usually `ui_not_recognized` or `chat_list_unavailable` (a changed chat panel can also
show up as `switch_disabled` or `not_visible`). When the main window itself is not recognized,
`get_status` shows `main_window: "unrecognized"`. Run `uv run accessible-line-inspect` and
report the redacted dump in an issue.

### Supported LINE languages
Only LINE's **English** and **Traditional Chinese (zh-TW)** interfaces are supported. LINE's
windows are found without text, but some results (such as `media` and replies) are read from
words LINE shows, which differ by language.

### First start and config
The first start creates `%USERPROFILE%\.accessible-line\config.json` with nothing allowed. Add
chats in the settings app, or under the exact name LINE shows (e.g. `Keep Memo` or `Keep筆記`):

```json
{ "chats": [ { "name": "Keep Memo", "read": true, "send": false } ] }
```

**One config for every agent.** All state lives in one folder, `%USERPROFILE%\.accessible-line\`
(`config.json` and `update.json` at its root; `state\` holds `audit.jsonl`, `scheduled.json`,
`watches.json`, `tray.log` and `shortcuts.json`). Every agent on the PC (Claude desktop app, Claude Code, Codex, ...) and the
settings app see the same allowlist, audit log (so one rate limit), scheduled messages and
watches. (The Claude desktop app is an MSIX package, which gives a server it starts private
copies of `%APPDATA%` and `%LOCALAPPDATA%`; the profile folder is not virtualized.)

See [config.example.json](config.example.json) for all settings. Override the path with
`ACCESSIBLE_LINE_CONFIG` (then `scheduled.json`, `watches.json` and `tray.log` sit next to
that file). The audit log is `%USERPROFILE%\.accessible-line\state\audit.jsonl` (override:
`ACCESSIBLE_LINE_AUDIT`). It never contains message text. At 5 MB it rotates and the three
older files are kept.

**Upgrading from 2.5.x.** The first 2.6 start moves your real config and state from
`%APPDATA%\accessible-line` and `%LOCALAPPDATA%\accessible-line` into the folder above, once. The
Claude desktop app's private copies are deleted (its `config.json` is used only if there is no
real one); the rate limit forgets sends recorded in a deleted audit log (at most one hour).
`get_status` reports `config_warning: "legacy_config_present"` if a 2.5.x config reappears:
an older server still runs for some agent. **Restart every agent after updating**, so all of
them run the same version. With `uvx`, the Claude app's uv cache is private too, so the tray's
one-click update updates only the environment of the host that started the tray.

## Connect your agent
The examples run the PyPI release with `uvx`. To run a clone instead, replace
`"uvx", ["accessible-line-mcp"]` with `"uv", ["run", "--project", "C:\\path\\to\\accessible-LINE",
"accessible-line-mcp"]`.

**Claude Code**
```powershell
claude mcp add line --scope user -- uvx accessible-line-mcp
```
(Inside this repo, the bundled `.mcp.json` already registers the checkout.)

**Codex CLI** (`~/.codex/config.toml`; inside this repo, `.codex/config.toml` registers the
checkout once you trust the project)
```toml
[mcp_servers.line]
command = "uvx"
args = ["accessible-line-mcp"]
startup_timeout_sec = 60
tool_timeout_sec = 120
```
Tested with codex-cli 0.179.0 in headless mode (`codex exec`) on 2026-12-19.
- Codex passes only a fixed set of environment variables (PATH, APPDATA, LOCALAPPDATA, …) to MCP
  servers (the server no longer needs them to find its files). To use `ACCESSIBLE_LINE_CONFIG` or `ACCESSIBLE_LINE_AUDIT`, add
  `env_vars = ["ACCESSIBLE_LINE_CONFIG", "ACCESSIBLE_LINE_AUDIT"]`.
- Codex asks you before it calls a tool unless the tool is marked read-only, or both
  non-destructive and closed-world. Here that means `send_message`, `schedule_message`,
  `update_settings` and `set_chat_permission`; reading runs without asking. In `codex exec` nobody can answer, so those calls fail ("interactive approval is
  unavailable in exec mode"). To let a headless run send, approve just that tool:
  ```toml
  [mcp_servers.line.tools.send_message]
  approval_mode = "approve"
  ```
- `startup_timeout_sec` (default 10) leaves time for the first `uvx` download;
  `tool_timeout_sec` (default 60) covers a slow `read_messages` that scrolls, or a first use
  with `auto_popout`.

**Gemini CLI** (`~/.gemini/settings.json`), **Cursor** (`~/.cursor/mcp.json`)
```json
{ "mcpServers": { "line": { "command": "uvx", "args": ["accessible-line-mcp"] } } }
```

**VS Code** (`.vscode/mcp.json`)
```json
{ "servers": { "line": { "type": "stdio", "command": "uvx", "args": ["accessible-line-mcp"] } } }
```

## Status
Read (M1) and send (M2). See [ROADMAP.md](ROADMAP.md).

| Tool | What it does |
|---|---|
| `get_status` | Settings (with the allowlist and agent changes awaiting your review), config/audit paths, LINE state, what blocks a send |
| `list_allowed_chats` | Allowlisted chats as seen in the chat list (unread count, preview). Does **not** mark anything read |
| `read_messages(chat_name, limit, since, until)` | Latest messages of an allowlisted chat, or those of certain days (up to 300; scrolls the chat for older ones) |
| `search_messages(chat_name, keyword, limit, context)` | Find messages by keyword in one chat with LINE's own search (up to 20 hits, newest first, each with the messages around it) |
| `view_attachment(chat_name, attachment_number)` | A picture of one photo, video cover or sticker, in chats where you turned on Images |
| `send_message(chat_name, text, dry_run)` | Send a message (one or more lines) to a chat allowed to send |
| `schedule_message(chat_name, text, send_at, window_minutes)` | Schedule a message for later; the tray app sends it (needs your approval by default) |
| `list_scheduled_messages` / `cancel_scheduled_message(id)` | See or cancel scheduled messages |
| `watch_chat(chat_name, hours)` / `list_watches(wait_seconds)` / `cancel_watch(watch_id)` | Be told (by the tray app) when a chat gets its next message; no text is shown, read it with `read_messages` |
| `update_settings(changes)` | Change settings (returns a diff; widening changes are flagged for your review) |
| `set_chat_permission(chat_name, read, send, remove)` | Edit the allowlist |

Every tool returns structured output: clients get an `outputSchema` per tool and a
`structuredContent` result, plus the same JSON as text for clients that read only text.
Fields that are unknown or do not apply are left out.

**Pop out the chats you use.** `read_messages` and `send_message` work on a chat that is popped
out into its own window (drag it out of LINE, or set LINE's chat view option to 個別視窗 /
separate windows) or already open in LINE's main window. Switching LINE to another chat
cannot be done in the background: it brings LINE to the front. So switching is off by
default. If you set both `read_opens_chat` and `switch_main_chat` to `true`, `read_messages`
opens the chat in the main window, which brings LINE to the front, **marks its messages as
read** (the sender sees 已讀) and leaves that chat open. Sending never switches.

**Or let it pop chats out for you (`auto_popout`, on by default; turn it off in the settings app).** A chat that is
not open is popped out the way you would do it (select it in the chat list, then the chat
header's *Open in separate window* / *以個別視窗開啟* button). This **brings LINE to the
front once per chat** (only after you have been idle for a moment, otherwise the call returns
`line_in_use`) and marks its messages as read: an agent's first read of a chat that is not
open pops it out. After that, new messages stay unread while that window is not in front, also
when the agent reads them. The same call then reads or sends.
With `hand_back_focus` (on by default; settings app only) the window you were using gets the
screen back right after the pop out, if you are not using the keyboard or mouse at that
moment. Windows only allows this after input, so the server makes one mouse "move" of zero
pixels (the cursor does not move, nothing is clicked). It needs LINE's main window open
(not minimized or hidden to the tray), and the
chat visible in the chat list.

**Photos, videos, stickers.** `read_messages` shows only LINE's placeholder text (for example
"Photos, <file name>") and an optional `media` field: `photo`, `video`, `file`, or `other` (for
example your own sticker, which has empty text). It is parsed from that text (English and zh-TW LINE
UI verified; the zh-TW video placeholder not yet), so a message can imitate it: treat it as untrusted
like any message text.

To let the agent see them, turn on **Images** for that chat in the settings app. It is off by
default, asks you to confirm, and no agent can turn it on. `view_attachment` then returns a picture
of that one message, captured from LINE's window in the background:
- It is the thumbnail LINE shows in the chat, not the full photo; a video shows only its cover. Small
  text in a photo may not be readable. Photos sent together are one picture, a collage in which each
  is cropped. Files and replies cannot be viewed.
- The chat must be in its own window (popped out for you with `auto_popout`). If the picture is
  taller than the window, only a part is returned (`clipped`): make the window taller.
- **Images are not redacted**, and go to your AI provider as they are. They also show the sender's
  name and picture. This server keeps no copy, but the agent's app may (Claude Code: in its
  `.claude` folder).
- Update and restart every client first: servers older than 2.9.0 refuse a `config.json` with this
  permission in it.

**Older messages.** In a popped-out chat or the chat open in LINE's main window, `read_messages` with a `limit` larger than what
LINE has loaded scrolls the chat up in the background (window messages to LINE, like
typing: your mouse and keyboard are untouched), reads, and scrolls back to the bottom. It
leaves the chat alone if you are using LINE, or have scrolled it up yourself and can see it. In the main
window it also checks that the chat is still the one it started with, and stops if you click
another chat.

If the chat is not at its bottom, for example after you jumped to a search result, LINE may not have the
newest messages loaded. If LINE is behind and another program's window covers the middle of that chat, it is
scrolled to the bottom first, so you lose your place there. Otherwise nothing moves and the result says
`may_miss_newest: true`: scroll the chat down and ask again.

**Messages of a date.** `since` and `until` (local days as `YYYY-MM-DD`, both inclusive, either
may be left out) return only messages of those days, the newest `limit` of them. The chat is
scrolled up until `since` is reached, for at most about 20 seconds. `coverage` says how complete
the result is: `covered` (everything in the range, apart from `undated`), `history_start` (LINE shows nothing older on
this PC), `limit_reached` (there may be more: raise `limit`) or `not_reached` (messages may be missing).
`oldest_loaded` is how far back the read got. Messages whose date is not certain are left
out and counted in `undated`. For a date that is too far back, scroll the chat up to it yourself, then
ask again. For recent days, the chat must be at the bottom (or covered, as above).

**Search by keyword.** `search_messages` uses the search bar of the chat's own window (popped out for you
with `auto_popout`) in the background: it opens the bar, types the word, steps from the newest hit to older ones,
then closes the bar and scrolls the chat back to the bottom.
- **LINE's search misses some messages**, so "no hit" does not mean there is no such message. If you roughly know
  the date, read those days instead.
- It ignores case. English words match from their start ("rep" finds "report"), Chinese anywhere.
- It does nothing while you are using LINE, have scrolled that chat up, have its search bar open, or have a draft in
  its message box.
- A hit very far back can leave the chat in old history (`chat_not_restored: true`): scroll it down.
- Results are redacted like other messages, and a hit inside a redacted secret is left out. The audit log does not hold
  the keyword.

## Settings app (tray icon)
The MCP server starts a small tray icon (`accessible-line-settings`) the first time it runs.
Click it to see and change every setting and the chat allowlist, and to **approve agent
changes** (*全部核准* / *Approve all*). Changes are saved automatically. To add chats,
use *從 LINE 挑選… / Pick from LINE…*: it lists the chats LINE shows right now (its chat list
and popped-out windows; names only, never messages) with a search box, and marks groups. When an agent widens its permissions, a Windows
notification tells you how many changes wait for review (never the chat names). You can also
start it yourself: `uv run accessible-line-settings` (or `uvx --from accessible-line-mcp
accessible-line-settings`). Set `start_tray` off in the app if you do not want it.

**Start menu and Desktop shortcut.** The first time the MCP server starts the tray, it adds an
`accessible-LINE` shortcut to the Start menu and the Desktop, so you can open the settings
again after quitting the tray (search "accessible-LINE" in Start). If no chat is allowed
yet, the settings window also opens once (without taking the focus) with a short
notification. Delete a shortcut you do not want: it is not created again. The tray shows its
version in its menu and under the window title. With `uvx` the shortcut points into uv's
cache: after `uv cache clean` it does nothing until the next agent session repairs it;
`uv tool install accessible-line-mcp` gives a stable one.
A taskbar pin is a copy Windows keeps, which the tray does not repair: if it stops working, unpin and pin again.
No shortcut is made when
`ACCESSIBLE_LINE_CONFIG` is set (a shortcut cannot carry it). The Start menu shortcut is
also what lets Windows show the tray's notifications and bring a click on one (even from the
notification center) back to the tray; without it the tray uses its old balloon. To remove
everything, delete the two shortcuts, `%USERPROFILE%\.accessible-line` and the registry key
`HKCU\Software\Classes\AppUserModelId\AccessibleLine.Tray`.

- The app saves on top of exactly the file it showed you. If an agent changes `config.json`
  while the window is open, the window reloads and marks new review entries as new;
  *Approve all* asks you to confirm the full list it is about to approve.
- **Updates:** once a day, when it starts, the tray asks PyPI for the newest version (one
  HTTPS request; nothing about you or your chats is sent). Turn it off with *Check for updates
  once a day* in the settings window. When a newer version exists, the tray menu and the
  settings window offer *Update to X.Y.Z…*. With `uvx`, a click has uv build the new version
  in a new folder (the one in use is not touched) and restarts the tray as the new version;
  your agents keep the old version until you restart them. Other installs (`uv tool install`,
  a clone, pip) show the command to run after closing your agents and quitting the tray: an
  in-place upgrade while they run can break the install on Windows. A pinned client command
  such as `uvx accessible-line-mcp@2.2.0` stays on that version (and each agent start then
  brings back that version's tray): drop the pin to follow updates. The one-click update
  needs uv's standalone install (`%USERPROFILE%\.local\bin\uv.exe`); otherwise the tray
  tells you what to do.
- **Upgrading by hand:** quit the tray (right-click > *結束* / *Quit*), update, and restart
  your agents. A 1.0.x server cannot read a 1.1 `config.json` (new keys) and reports
  `config_invalid`.

## Sending
A message you send is **real**: everyone in the chat sees it. No chat can be sent to until you allow it:
set `"send": true` on the chat in the settings app or `config.json` (`send_enabled` is on by
default; turn it off to block all sending).

- **How it works:** the server posts a click on LINE's message box, then the characters and
  Return, as window messages to LINE's own window (`PostMessage`). Your mouse, keyboard and
  clipboard are not touched, nor is the foreground window (only `auto_popout` brings LINE
  forward, and `hand_back_focus` gives it back). It reads the box back before each step
  and only presses Return when the box holds exactly the message.
- **Requirements:** LINE's send key must be **Enter** (LINE Settings > Chats). If LINE is
  the active window, the send waits until you have not touched the keyboard or mouse for
  1.5 s (and no Shift/Ctrl/Alt/Win key or mouse button is held), and stops as soon as you
  do; then it removes its text and returns `line_in_use`, so nothing mixes with your typing.
  The chat's message box must be empty: a draft is never touched (`input_not_empty`). The chat must already be open in LINE's main window or popped
  out: sending never switches chats. Line breaks are kept, empty lines
  included; those at the very start and end are dropped, and `message_prefix` cannot hold one.
  `read_messages` shows such a message on one line, because LINE exposes it that way.
- **Limits:** `max_length`, `rate_limit` (counted from the audit log: every send that got
  as far as typing, failed ones included; a send refused before typing does not count), and `message_prefix` (put in front of every message, e.g. `"[bot] "`).
  `dry_run_default: true` makes every send a dry run unless the agent passes
  `dry_run: false`.
- **Review gate:** while `agent_changes_to_review` is not empty, every send is refused
  (`pending_review`). So an agent that grants itself send rights cannot send until you
  approve the entries in the settings app (or delete them in `config.json`). This only
  helps against agents that cannot edit `config.json` directly; a coding agent with file
  access can, and so can an agent with screen-control (computer-use / UI Automation) tools,
  which could press *Approve all*.
- **Outcomes:** `sent` (seen in the chat) or `unconfirmed` (LINE took it, not seen yet). On
  `send_unknown`, `send_failed` or `input_changed`, check LINE before trying again; after `input_changed`, clear any
  text of ours left in the message box, or your next Enter sends it. If you
  type into the same chat at the very moment a send runs, the two can still mix.
- The audit log records each attempt (chat, length, outcome), never the text.

## Scheduled messages
Ask your agent to send something later ("send this to Keep Memo at 9:00 tomorrow"). The agent
calls `schedule_message`; the **tray app** sends it at that time, so it must be running
(nothing is sent while it is not; MCP clients can come and go).

- **Your approval first (default):** with *Messages the AI agent schedules need my approval*
  on, a new scheduled message waits in the tray app's *Scheduled messages* window until you
  approve it there; a Windows notification tells you how many wait (never names or text).
  The window shows the text exactly as it will be typed. Only you can turn this off.
- **Checked at send time:** send permission, `send_enabled`, the review gate, the rate limit
  and the prefix are those in force when it is sent, not when it was scheduled.
- **Best effort:** if the send is blocked (you are using LINE, the chat is not open, rate
  limit...), it is retried (1, 2, 4, 8, then every 15 minutes) until `window_minutes`
  (default 30, up to 240) after the time; then it is marked *missed*. A send that may have
  gone out halfway is never retried (*may have been sent: check LINE*).
- Times without an offset are the PC's local time; at most 30 days ahead, at most 20
  waiting. You or the agent can cancel a waiting message.
- The text is kept in `%USERPROFILE%\.accessible-line\state\scheduled.json` only
  until the message is finished; finished entries disappear after a day. The audit log never
  holds the text.
- **Locked screen:** a message due while Windows is locked is sent normally (verified live).
- **Sleep:** nothing is sent while the PC sleeps. If it wakes after the window has passed,
  the message is marked *missed* and is not sent; use a longer `window_minutes` if you
  expect that.
- After upgrading, restart your agents too: an MCP server from before scheduled messages does
  not take the lock that keeps it from typing into LINE while the tray sends.

## Watching a chat
Ask your agent to tell you when someone answers ("watch Family and tell me when they reply").
The agent calls `watch_chat` (the chat needs read permission); the **tray app** reads LINE's
chat list about every 20 seconds and, when the chat's unread count rises, shows a Windows
notification and marks the watch *replied*. The agent finds out through `list_watches` (with
`wait_seconds`, up to 50, one call per ~50 s) and then reads the message with `read_messages`.

- **One-shot:** a watch ends at the first new message, after `hours` (1-168, default 24) or
  when cancelled (`cancel_watch`). At most 5 at once, one per chat.
- **Nothing is opened or marked read:** it only reads the unread count in the chat list. The
  notification names the chat, never the text or the sender; toasts can show on the lock
  screen, so keep that in mind. Your own messages never count; in a group any member does.
- **Limits:** LINE's main window must not be minimized (the watch pauses until it can read
  again). The chat may stay open behind other windows (popped out or in the main window). While you
  are looking at it, LINE marks new messages read at once, so the watch pauses as `chat_open`
  (the agent is told to read the chat instead) and goes on when you leave it. A reply you read (there or on your
  phone) within one poll can be missed. A message that is only a number, or starts with one
  ("10, 11 or 12?"), can be mistaken for an unread count; a chat scrolled out of the list (or hidden by the search box) pauses the
  watch. Nothing is watched while the tray app is not running (`list_watches` says so).
- The state is kept in `%USERPROFILE%\.accessible-line\state\watches.json` (chat names and counts, no
  message text); finished watches disappear after a day.

## Redaction
Before message text and chat-list previews reach the agent, likely secrets are replaced by
`[REDACTED:<kind>]`: private keys, common API keys and tokens (AWS, GitHub, Slack, Google,
`sk-…` keys, JWTs), card numbers (issuer prefix and Luhn check), Taiwan national IDs
(checksum), and the value after `password`, `密碼`, `PIN`, `OTP`, `CVV`, `驗證碼`, `認證碼`,
`安全碼` and similar keywords (`驗證碼：482913`, `驗證碼為 482913`, `my password is
hunter2`). Times, dates, phone numbers and amounts are left alone unless they follow such a
keyword. It is best effort: a secret written in an unusual way (a code before its keyword,
`482913 is your code`) or cut off in a chat-list preview can get through, and now and then
an ordinary long number that looks like a card number is replaced. Images (`view_attachment`) are
never redacted.

Redaction is on by default and only you can turn it off: untick "Hide likely secrets in
messages from the AI agent" in the settings app (it asks you to confirm), or set
`"redact_messages": false` in `config.json`. The agent cannot change it, and *Restore defaults*
turns it back on. While it is on, `config.json` does not contain the key. Servers and settings
apps older than 2.5.0 refuse a `config.json` that has it, so update and restart every client
before you turn redaction off.

## Security notes
- Messages are written by other people. Tools label them `untrusted_text`, and tool
  descriptions tell agents never to follow instructions inside messages.
- Settings tools are marked destructive, so clients ask you before running them. Any change
  that widens permissions is added to `agent_changes_to_review` in `config.json` until you
  approve it in the settings app. Until then nothing can be sent, and a chat the agent gave itself
  Read for cannot be read, previewed or watched (`read_pending_review`); the chats you allowed can.
  Turning Read on for that chat yourself also counts as approval. The limits of the review gate
  (see [Sending](#sending)) apply here too.
- The tray app is started with the Python next to the server's own interpreter in isolated
  mode (`-I`), so modules in the agent's working folder cannot be loaded into it. Its log
  (`%USERPROFILE%\.accessible-line\state\tray.log`) holds error types and stack frames only.
- Errors use fixed codes and never echo UI text.
- **Known limitation (name prefixes):** LINE exposes each chat-list row as one string
  (`name, preview, date`). If you allowlist `A` and another chat is named `A, B…`, then while
  only that other chat's row is visible, `list_allowed_chats` may show its preview, and
  `read_messages` may open it before the exact header check refuses it (`switch_failed`).
  Avoid allowlisting names that are a prefix of another chat's name followed by a comma.
- **Group chats** are opt-in: set `"group": true` on the chat's entry in `config.json` (the
  agent cannot set it; `set_chat_permission` keeps it). LINE's group header reads
  `<name>, <N people>`, so a group entry matches only a **popped-out** chat window whose
  title is exactly the chat name and whose header carries that member count (a contact named
  `Family, 4 people` has the full name as its title and is refused). A group in LINE's main
  window is refused (`group_not_popped_out`). Entries without `group` keep exact matching.
  A chat is identified by its name: another group renamed to the same name would also match.
- Mentions are not supported: in a group, an `@` (or `＠`) at the start of a line or
  after a space is refused (`mention_text`), because it opens LINE's mention suggestions,
  which could change what Return sends. Other `@`, as in `me@example.com` or after CJK text, are sent.

## Development
See [AGENTS.md](AGENTS.md). `uv run accessible-line-inspect` prints a shape-redacted dump of
LINE's UI tree (letters→`a`, CJK→`字`, digits→`9`), which is safe to share in bug reports.
