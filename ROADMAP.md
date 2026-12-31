# Roadmap

Status: **2.12.0 released** (PyPI `accessible-line-mcp`). Read (also by date), search a chat by keyword, send
(also several lines, and while LINE is in the foreground, behind the input guard), scroll for older messages, view photos, video covers and stickers, settings tray app,
auto pop-out with hand-back. Windows only. Shipped work: `CHANGELOG.md` and `plan/` (not repeated here).

## Open
- Test and document more agents (Gemini CLI, Cursor, VS Code).
- macOS support (Accessibility API), if there is demand.

## Not planned
- **Full-size photos, file contents**: cannot be saved in the background.
- **Send files**: cannot be done in the background, and would expose local files.
- **Send stickers**: takes the foreground (research/stickers.md).
- **Calls**: an agent has no audio.
- **Toast clicks while no tray runs**: rare, and the start command would break when uvx moves (research/winrt-toast.md).

## Known limitation (documented in README)
Switching chats in the background is not possible (row Invoke and a posted row click both
bring LINE to the front), so `read_opens_chat` / `switch_main_chat` are off by default and
`auto_popout` (on by default since plan/020) brings LINE forward once per chat, after the
user is idle. Otherwise chats must be popped out or already open in the main window.
Revisit only with a new mechanism.
