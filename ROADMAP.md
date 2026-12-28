# Roadmap

Status: **2.8.0 released** (PyPI `accessible-line-mcp`). Read, send (also while LINE is in
the foreground, behind the input guard), scroll for older messages, settings tray app,
auto pop-out with hand-back. Windows only. Shipped work: `CHANGELOG.md` and `plan/` (not repeated here).

## Open
On `main`, not released: multi-line send (plan/028) and read by date (plan/029).

Wanted by the user:
- **Attachment content** (photos, video covers, stickers): planned and reviewed in plan/030, not
  implemented. A thumbnail of at most about 267x338 px, per chat, off by default, only the user can turn
  it on; redaction cannot cover images. Two releases: first the config key is only read, then the
  feature. File contents stay out: LINE shows only name, size and expiry.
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
