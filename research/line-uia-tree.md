# LINE Desktop UIA tree (LINE 26.6.0.4004, Windows 11, English UI)

Probed read-only on 2026-12-08 with `accessible-line-inspect` (shape-redacted).
No real names or content are recorded here.

## Windows
- The main top-level HWND has class `Qt663QWindowIcon` (the number is the Qt version, so it
  changes between builds). Its UIA root is `Window` with ClassName `AllInOneWindow` and
  FrameworkId `Qt`. Match on `AllInOneWindow`.
- Eight `shadow_side_*` / `shadow_corner_*` Win32 windows are decorative. Skip them.
- **There are no child HWNDs.** Every Qt widget is windowless, so PostMessage / WM_* input
  cannot target the input box. Use UIA patterns.
- The tree is populated **without** a screen reader running (`SPI_GETSCREENREADER` = false).
- AutomationIds are empty everywhere.

## Structure (relevant parts)
```
Window AllInOneWindow
  Group LcTitleBar > Button(minimize) CheckBox(maximize) Button(close)
  Group TabBar > TabItem x5 (All / Friends / Groups / OpenChats / Official accounts)
  Group LcWidget (left rail) > TabItems (Friends, Chats + unread, Add friends), Buttons
  Custom LcSplitter
    Group MainChatPanel
      Edit LcTextField (search; Value/Text/Invoke)
      List LcListView > Button (one per chat row; Invoke)      <- chat list (virtualized)
    Group AllInOneChatPanel > Group ChatMessagePanel
      Group LcWidget > Button x5 (unnamed, chat title, call, notes, more)   <- header
      ... Group ChatMessageView > Group LcWidget > List LcListView > Text   <- messages
      Group MessageInputPanel
        Edit AutoSuggestTextArea (Value/Text/Invoke, not read-only)        <- input
        Group LcWidget > Button x4 (send file, emoji, ...)                 <- no "Send" seen
```

## String formats (shapes)
- Chat row: `name, [unread], [N people], [preview], Month D, YYYY`. The unread count can
  contain thousands separators (`1,234`). Some rows repeat the name at the end. Names and
  previews may themselves contain ", ".
- Message item: `body, H:MM AM|PM`. Date separators are separate items (`Month D, YYYY`).
  System notices have no time.
- Header title: `name`. Group chats may add ` (N)`; not yet confirmed, so the matcher
  accepts exact names only (a `(N)` rule would also match a chat literally named `X (2025)`).

## Behaviour verified live
- Reading the chat list and the open chat changed neither foreground window, cursor nor
  clipboard (`scripts/smoke.py`).
- uiautomation's logger was silenced, and no `@AutomationLog.txt` was created.

## Still unknown
- The window class of popped-out chat windows (needs a chat popped out once).
- zh-TW UI strings (needs one dump with LINE in 繁體中文).
- Whether a Send button appears once the input has text (M2).
- Behaviour when minimized vs. hidden to the tray (the code relies on IsIconic / IsWindowVisible).
