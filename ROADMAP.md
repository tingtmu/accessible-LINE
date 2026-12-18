# Roadmap

Status: **2.0.0 released** (PyPI `accessible-line-mcp`). Read, send (also while LINE is in
the foreground, behind the input guard), scroll for older messages, settings tray app,
auto pop-out with hand-back. Windows only. History: `CHANGELOG.md`, `plan/`.

## Next (2.x)
- [x] `hand_back_focus` on by default; *Restore defaults* in the settings app (plan/009).
- [x] **Scheduled messages**: the user asks for a message to be sent at a later time
  (`plan/010-scheduled-messages.md`: tray-hosted Scheduler, approval by default,
  per-message send window). Unreleased; ships in 2.1.0.
- [x] **Settings app**: select all in "Pick from LINE" (read only or read and send, group
  member counts) and an attention badge: the tray icon turns red with a large count (plan/011).
  Ships in 2.1.0.
- **App icon and shortcut**: a real app icon (.ico) and a Start menu / desktop shortcut that
  can be pinned to the taskbar and opens the settings window, like a click on the tray icon
  (today only `accessible-line-settings.exe` without an icon).
- **Send stickers** (research spike first): the Stickers button is in the UIA tree; open the
  panel with a posted click and dump it. Worth building only if stickers can be told apart
  without pixels (names or stable structure).
- **Structured MCP output**: typed return models so clients get `structuredContent`.
- **Docs**: `README.zh-TW.md`; verify Codex and at least one more agent.
- **Maintenance**: audit-log rotation; pyright and coverage in CI.
- Hand-back restores the foreground but not the z-order (LINE stays above other windows;
  cosmetic, sketch in `research/foreground.md`).

## Later
- Find chats not visible in the chat list (via the search box, without taking focus).
- New-message notifications (UIA events or polling with change detection, token-friendly).
- Wheel scrolling in the main window (only popped-out windows scroll today); confirm the
  zh-TW read-receipt shape (`已讀`).
- Test and document more agents (Gemini CLI, Cursor, VS Code); MCP registry listing.
- macOS support (Accessibility API), if there is demand.

## Not planned
- **Send files**: LINE's file button opens a Windows file dialog (takes the foreground),
  drag and drop is OLE (cannot be posted) and the clipboard is banned; it would also let an
  agent send any local file. Revisit only with a new mechanism and a user-chosen outbox.
- **Calls**: an agent has no audio channel, and starting a call opens the microphone. LINE
  already notifies the user of incoming calls.

## Known limitation (documented in README)
Switching chats in the background is not possible (row Invoke and a posted row click both
bring LINE to the front), so `read_opens_chat` / `switch_main_chat` / `auto_popout` are off
by default. Chats must be popped out or already open in the main window, or the user opts in
to `auto_popout`. Revisit only with a new mechanism.
