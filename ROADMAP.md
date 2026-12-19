# Roadmap

Status: **2.5.1 released** (PyPI `accessible-line-mcp`). Read, send (also while LINE is in
the foreground, behind the input guard), scroll for older messages, settings tray app,
auto pop-out with hand-back. Windows only. Shipped work: `CHANGELOG.md` and `plan/` (not repeated here).

## Open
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
- **Send stickers** (spike done, research/stickers.md): the panel is a separate
  `StickerWindow` that takes the foreground, and owned-pack tabs are unnamed. Gate not met.
  One probe left (select a pack: do sticker cells carry names?); park it if not.
- **Taskbar grouping** of a pinned shortcut (AppUserModelID, research/windows-shortcut.md),
  if the user wants it.
- Test and document more agents (Gemini CLI, Cursor, VS Code).
- macOS support (Accessibility API), if there is demand.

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
