# Roadmap

Status: **2.11.0 released** (PyPI `accessible-line-mcp`). Read (also by date), search a chat by keyword, send
(also several lines, and while LINE is in the foreground, behind the input guard), scroll for older messages, view photos, video covers and stickers, settings tray app,
auto pop-out with hand-back. Windows only. Shipped work: `CHANGELOG.md` and `plan/` (not repeated here).

## Open
Checks still open on shipped features:
- **View images** (plan/030, 2.10.0): a photo LINE has not downloaded, others' videos.
- **Search by keyword in a chat** (plan/032, 2.11.0): a chat of thousands of messages, where the way
  back from an old hit may take too long.
- **Read by date** (plan/029, 2.9.0): a fresh pop-out with more unread messages than fit on the screen
  (with 1 and 2 it is at the bottom).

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
- **Full-size photos, file contents**: cannot be saved in the background.
- **Send files**: cannot be done in the background, and would expose local files.
- **Calls**: an agent has no audio.

## Known limitation (documented in README)
Switching chats in the background is not possible (row Invoke and a posted row click both
bring LINE to the front), so `read_opens_chat` / `switch_main_chat` are off by default and
`auto_popout` (on by default since plan/020) brings LINE forward once per chat, after the
user is idle. Otherwise chats must be popped out or already open in the main window.
Revisit only with a new mechanism.
