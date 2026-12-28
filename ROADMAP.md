# Roadmap

Status: **2.9.0 released** (PyPI `accessible-line-mcp`). Read (also by date), send
(also several lines, and while LINE is in the foreground, behind the input guard), scroll for older messages, settings tray app,
auto pop-out with hand-back. Windows only. Shipped work: `CHANGELOG.md` and `plan/` (not repeated here).

## Open
Wanted by the user:
- **View images** (photos, video covers, stickers; next up): plan/030, reviewed, not started. The
  agent gets LINE's own thumbnail (at most about 267x338 px), per chat, off by default, only the user
  can turn it on; redaction cannot cover images. 2.9.0 already accepts the config key. Four live
  checks come first. The full-size photo and file contents stay out: saving needs a file
  dialog or the clipboard, and LINE's photo viewer is expected to take the foreground (not tested).
- **Read by date, open checks** (plan/029, "Live checks"): a chat long enough to use the
  whole 20 s climb, and a fresh pop-out with unread messages (is it at the bottom? `read` does
  not scroll if not; without unread messages it was).
- **Search by keyword in a chat**: the search bar and its result jumps work in the background
  (research/search-and-capture.md); not known is which visible message matched. Never the calendar.

Other:
- **Clicking a toast while no tray runs does nothing.** WinRT toasts reach the tray from the
  notification center (plan/025), but only while it runs. Starting the tray from such a click
  needs a `LocalServer32` command, which would point into a uvx environment that moves
  (research/winrt-toast.md).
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
