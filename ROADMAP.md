# Roadmap

Status: **2.8.0 released** (PyPI `accessible-line-mcp`). Read, send (also while LINE is in
the foreground, behind the input guard), scroll for older messages, settings tray app,
auto pop-out with hand-back. Windows only. Shipped work: `CHANGELOG.md` and `plan/` (not repeated here).

## Open
Wanted by the user (2026-12-24), in this order:
- **Multi-line send**: proven feasible (research/multiline.md: posted U+2028). Needs a plan:
  today `send_message` refuses it (`multiline_text`).
- **Search / read by date**: `read_messages` only returns the latest `limit` (max 300). Probed
  (research/search-and-capture.md): read messages carry dates, and LINE's in-chat search bar
  and its result jumps work in the background and load older history; the calendar takes the
  foreground, so it is out.
  Next: `since` / `until` on `read_messages` (stop scrolling at `since`, filter before the 300
  cap) and say in the tool description how to find messages of a date. About 16 messages/s:
  a 20 s scroll budget would match the 300 cap (check the 45 s read timeout). Also check why a
  fresh pop-out may not be at the bottom, where `read` does not scroll.
- **Attachment content** (photos, files, stickers): UIA exposes placeholders only
  (research/line-uia-tree.md, "Media items"). Background capture of a covered window works on
  text, photo (small thumbnail) and file (name, size and expiry only) bubbles
  (research/search-and-capture.md). Redaction cannot cover
  images, so decide that first.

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
