# Roadmap

Status: **2.0.0 released** (PyPI `accessible-line-mcp`). Read, send (also while LINE is in
the foreground, behind the input guard), scroll for older messages, settings tray app,
auto pop-out with hand-back. Windows only. History: `CHANGELOG.md`, `plan/`.

## Next (2.x)
- [x] `hand_back_focus` on by default; *Restore defaults* in the settings app (plan/009).
- **Scheduled messages**: the user asks for a message to be sent at a later time.
  Open design points: who sends when no MCP client is running (the tray app is long-lived
  but never imports `uiautomation`; a one-shot send process or Windows Task Scheduler);
  permissions, rate limit and review are checked at send time, not when scheduling; the
  tray app lists pending scheduled messages and lets the user cancel them; a send the input
  guard blocks is retried within a window, so delivery time is best effort.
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
