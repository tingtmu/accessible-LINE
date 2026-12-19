# Roadmap

Status: **2.6.0 released** (PyPI `accessible-line-mcp`). Read, send (also while LINE is in
the foreground, behind the input guard), scroll for older messages, settings tray app,
auto pop-out with hand-back. Windows only. Shipped work: `CHANGELOG.md` and `plan/` (not repeated here).

## Open
- **Clicking the "scheduled, waiting for approval" toast does nothing.** The tray shows it
  with `icon.notify()` (`gui/tray.py` `_poll_schedule`), which registers no click handler,
  and pystray's `_on_notify` (`_win32.py`) only handles clicks on the icon itself
  (`WM_LBUTTONUP`/`WM_RBUTTONUP`). The balloon click (`NIN_BALLOONUSERCLICK`, 0x405) is
  dropped, so the user must find the tray icon (often in Windows 11's hidden overflow) and
  left-click it to reach Scheduled messages. Proposed fix: handle `NIN_BALLOONUSERCLICK`
  in the tray (subclass or small patch of pystray's `_on_notify`) and
  `commands.put("scheduled")`, only for the scheduled toast. Approval stays in the
  Scheduled window; the toast still carries a count only. Add a unit test for the
  handler; verify live once. Skip WinRT toasts (new dependency, over-engineering).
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
