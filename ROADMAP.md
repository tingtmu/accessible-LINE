# Roadmap

Status: **2.5.1 released** (PyPI `accessible-line-mcp`). Read, send (also while LINE is in
the foreground, behind the input guard), scroll for older messages, settings tray app,
auto pop-out with hand-back. Windows only. History: `CHANGELOG.md`, `plan/`.

## Next (2.x)
- [x] `hand_back_focus` on by default; *Restore defaults* in the settings app (plan/009).
- [x] **Scheduled messages**: the user asks for a message to be sent at a later time
  (`plan/010-scheduled-messages.md`: tray-hosted Scheduler, approval by default,
  per-message send window). Released in 2.1.0.
- [x] **Settings app**: select all in "Pick from LINE" (read only or read and send, group
  member counts) and an attention badge: the tray icon turns red with a large count (plan/011).
  Released in 2.1.0.
- [x] **App icon and shortcut** (plan/012, released in 2.2.0): Start menu and Desktop shortcuts with
  an app icon, made by the first tray the MCP server starts; a welcome for new users; the
  version in the tray menu and settings window. Open: taskbar grouping of a pinned shortcut
  (AppUserModelID, research/windows-shortcut.md) if the user wants it.
- **Send stickers** (spike done, research/stickers.md): the panel is a separate
  `StickerWindow` that takes the foreground, and owned-pack tabs are unnamed. Gate not met.
  One probe left (select a pack: do sticker cells carry names?); park it if not.
- [x] **Update from the tray** (plan/014): daily PyPI check, one-click update for uvx,
  the command to run for other installs.
- [x] **Structured MCP output** (plan/013): typed result models, so every tool publishes an
  `outputSchema` and returns `structuredContent`.
- [x] **Docs**: `README.zh-TW.md`; Codex verified headless (`codex exec`, plan/017,
  `scripts/codex_e2e.py`).
- [x] **MCP registry**: listed as `io.github.tingtmu/accessible-line-mcp` since 2.5.0
  (plan/017, `docs/RELEASING.md` step 12).
- [x] **Maintenance** (plan/015): audit-log rotation (5 MB, three older files); pyright
  (basic) and coverage in CI.
- [x] **Redact sensitive info in LINE messages** (plan/016): likely secrets in message text
  and previews become `[REDACTED:<kind>]`; human-only `redact_messages`, on by default. The
  settings-app toggle added (plan/021).
- [x] **z-order after hand-back** (plan/018): LINE's windows that jumped go back below the
  window that was above them (`SetWindowPos`, no activation).

## Later
- [x] **Find chats not visible in the chat list** (plan/018): `auto_popout` types the name into
  the search box with posted input (LINE stays in the background until the row opens).
- [x] **Monitor and notify new messages** (plan/019): `watch_chat` waits for the next incoming
  message in a chat; the tray's Watcher polls the chat list's unread counts and toasts.
- [x] **Wheel scrolling in the main window** and the zh-TW read mark `已讀` (plan/018).
- Test and document more agents (Gemini CLI, Cursor, VS Code).
- **Agent-shared settings (to discuss)**: two agents on one PC can read different
  `config.json` files, so the allowlist differs per agent. Seen 2026-12-19: Claude Desktop is an
  MSIX app, so its `%APPDATA%` is virtualised
  (`%LOCALAPPDATA%\Packages\Claude_*\LocalCache\Roaming\accessible-line\config.json`) while Codex and the
  settings app use the real `%APPDATA%\accessible-line\config.json`; a chat allowed in one was
  invisible in the other. Decide: one shared path for all agents (resolve the real roaming
  folder, ignore the virtualised one), or an explicit per-agent profile. Also: `get_status`
  should show an expanded absolute `config_path`, and warn when a second config exists.
- **README and agent setup doc (to discuss)**: move Install and "how to use" near the top of
  `README.md` (and `README.zh-TW.md`). Add a doc written for AI agents (for example
  `docs/AGENT-SETUP.md`: install, register in each client, allowlist, verify with
  `get_status`, known limits) and one line in the README the user can paste to their
  agent, such as "read docs/AGENT-SETUP.md, then set up accessible-line-mcp by following it".
- **Photos and videos (to discuss)**: `read_messages` returns only text; an image or video
  shows as a placeholder such as "sent a photo" (Codex reported the same). Check what UIA
  exposes (alt text, file name, duration) and whether anything beyond a placeholder is
  possible without the clipboard or saving files (hard rules); redaction and the
  untrusted-input rule would apply to any new field. Document the limit in the tool
  descriptions and README meanwhile.
- macOS support (Accessibility API), if there is demand.
- [x] **Track replies** (plan/019): the same Watch (`watch_chat`, `list_watches`,
  `cancel_watch`).
- [x] **Settings GUI** (plan/020): defaults that work out of the box (`send_enabled`,
  `auto_popout` on; per-chat `send` still off), a "Watching" column, Advanced card regrouped.

## Not planned
- **Send files**: LINE's file button opens a Windows file dialog (takes the foreground),
  drag and drop is OLE (cannot be posted) and the clipboard is banned; it would also let an
  agent send any local file. Revisit only with a new mechanism and a user-chosen outbox.
- **Calls**: an agent has no audio channel, and starting a call opens the microphone. LINE
  already notifies the user of incoming calls.

## Known limitation (documented in README)
Switching chats in the background is not possible (row Invoke and a posted row click both
bring LINE to the front), so `read_opens_chat` / `switch_main_chat` are off by default and
`auto_popout` (on by default since plan/020) brings LINE forward once per chat, after the
user is idle. Otherwise chats must be popped out or already open in the main window.
Revisit only with a new mechanism.
