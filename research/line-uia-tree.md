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
- Chat row: `name, [unread], [preview], Month D, YYYY`; a group row (live, 2026-12-20):
  `name, N members, [unread], [preview], Month D, YYYY` (badge after the member token). The unread count can
  contain thousands separators (`1,234`). Some rows repeat the name at the end. Names and
  previews may themselves contain ", ".
- Message item: `body, H:MM AM|PM`. Date separators are separate items (`Month D, YYYY`).
  System notices have no time.
- Header title: `name` for a 1:1 chat; a group's header Button is `"<name>, <N person|N people>"`
  (live, 2026-12-10; the chat-list row has the same token). In a popped-out group window the
  UIA root Name is the bare chat name (a 1:1's equals its header): this is what tells a
  group from a contact named `<name>, N people`. Matching: see `plan/004-*.md`.

## Behaviour verified live
- Reading the chat list and the open chat changed neither foreground window, cursor nor
  clipboard (`scripts/smoke.py`).
- uiautomation's logger was silenced, and no `@AutomationLog.txt` was created.

## Send experiment (M2 Step 1, Keep Memo popped-out window, 2026-12-08)
- Keep Memo was a popped-out chat window; the panel structure is the same as in the main window.
- The Edit's Name is the placeholder ("Enter a message"); its Value is `""` when empty.
- `ValuePattern.SetValue` works and reads back exactly (including `\n`, CJK, emoji, `:`, `@`,
  `#`, `/`, URLs), with no focus change and no new window. The read-back was immediate.
- **Reading Value while a human types into the same box returns their keystrokes mixed in**
  (extra prefix characters, wrong length). Read-back equality is therefore a real guard.
- Setting text does **not** add a Send button: `MessageInputPanel` keeps 4 Buttons
  (Send file, Capture screen, Screen capture options, Stickers). Tree unchanged.
- `Invoke` on the Edit returns True but sends nothing (input keeps the text, no new message,
  foreground and z-order unchanged). Every Group in the panel also lists an Invoke pattern
  (Qt exposes `press` everywhere); none of them is a send control.
- `EditControl` has no `GetInvokePattern`; use `GetPattern(PatternId.InvokePattern)`. The
  current `UiaNode.invoke` only works for Button-like controls.
- **Decision gate reached**: neither a Send button nor Edit Invoke sends without keys or focus.

## Popped-out chat windows (live dump, 2026-12-10)
- Win32 class `Qt663QWindowIcon` (same as the main window); UIA root `Window` with class
  `ChatWindow`, Name = the chat title. Main window root class stays `AllInOneWindow`.
- Children: eight `shadow_corner_*` / `shadow_side_*` Panes, `LcTitleBar`, then
  `LcSplitter > LcWidget > ChatMessagePanel` (same panel subtree as in the main window).
  No `MainChatPanel` (chat list) inside. Detection stays structural (`_is_popout`), not by the
  root class name, so a renamed class does not break it. Fixture: `tests/fakes.py:popout_root`.

## zh-TW UI (live dump, 2026-12-10, LINE 26.6.0.4004)
- Same tree and class names as English; only Names differ (e.g. input placeholder `輸入訊息`).
- Group header Button and chat-list row: `<name>, 1人` (token `N人`); row date `2026年12月10日`.
- Message item: `<body>, 下午 9:05`; date separator `2026年12月10日`.
- `parsing.py` needed no change. Smoke (read + real send in a popped-out group) passed.

## Still unknown
- Behaviour when minimized vs. hidden to the tray (the code relies on IsIconic / IsWindowVisible).

## Media items (2026-12-19, English UI, LINE 26.6, plan/022)
Message items stay flat `Text` nodes with only a Name; media add no child or ClassName.
Synthetic examples of the Names (sender, file names and times invented):
- own photo: `Photos, messageImage_1700000000000.jpg, 5:47 PM, Read 1`
- someone else's photo: `Alice, Photos, 9:12 AM`
- file (any type, also an .mp4 sent as a file): `Files, notes.md, 5:48 PM, Read 1`
- someone else's video: `Alice, Video message, Video duration 12 seconds, 9:13 AM`
- own sticker: `, 5:51 PM, Read 1` (empty body)
- someone else's sticker: `Alice, , 9:14 AM` (sender, then an empty body; one group item, 2026-12-28)
- a reply (Keep Memo, a sticker as the reply, 2026-12-28):
  `A reply to <name>'s message. <name>'s original message: <text>. Reply: ., 7:35 PM, `. It ends in
  ", " after the time: an empty read marker, it seems (seen again 2026-12-30, plan/035).
  Once read it ends `, Read N`; someone else's (`A reply from <X> to <Y>'s message. …`) ends with the time. A text reply
  has the same form (groups, 2026-12-30). LINE does not offer a photo as a reply.
  zh-TW: `[<X>]回覆<Y>的訊息。<Y>的原始訊息：<text>。回覆內容：<text>。, 下午 7:35` and the same endings. The row draws the quoted sender's name, picture and
  text above the sticker.
No thumbnail, alt text or content is exposed; reading the media itself would need the
clipboard or saving files (hard rules). `parsing.media_kind` maps these to `media`. zh-TW
UI (checked the same day): own photo `照片, <file name>`, file `檔案, <file name>`,
own sticker empty. The zh-TW video placeholder is not verified yet.
