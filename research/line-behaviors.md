# LINE PC behaviours relevant to automation (2026-12-08)

- **Screen reader support** in LINE PC 26.6.0+ (Windows Narrator, macOS VoiceOver, NVDA). Source:
  sogi.com.tw (2026-11). The UIA tree is available without a screen reader running.
- **Read receipts**: opening a chat (main window or a popped-out window) marks its messages as
  read. The chat-list preview does not. Source: general consensus; not officially documented.
  **New messages in an already open chat stay unread while its LINE window is not focused**
  (popped out, or shown in the main window), and the chat-list badge rises; focusing the main
  window clears it (live, 2026-12-22, group, LINE 26.6, English UI; Appllio reports the same for
  pop-outs). An own message adds no badge. Not verified: a 1:1, a minimized pop-out.
- **Keep Memo**: a self-only chat that cannot be deleted or renamed. English "Keep Memo",
  zh-TW "Keep筆記" (media reports; confirm in the UI), ja "Keepメモ". Source:
  help.line.me contentId=20017696.
- **Separate windows**: setting 聊天室檢視選項 -> 個別視窗 / 單一視窗. Chats can also be dragged
  out of the list into their own window.
- **Send key**: Enter by default. Alt+Enter is the alternative, and Shift+Enter makes a newline.
- **Terms of Use** §15(5) prohibit operating the service "by using BOT, cheat tools or other
  technical means". §17 allows suspension without notice. The Messaging API serves Official
  Accounts only; there is no personal-account API.

# Scrolling and message shapes (probed 2026-12-17, LINE 26.6.0.4004, English UI)

- **No UIA scrolling.** The message `LcListView` exposes only Invoke/LegacyIAccessible/
  Selection/Value; no ScrollPattern, ScrollItemPattern or RangeValue scrollbar. Qt's UIA bridge
  has no scroll provider ([qtbase uiautomation]).
- **A posted `WM_MOUSEWHEEL` to the chat window's top-level HWND scrolls the message list**
  with LINE in the background, even when another app covers the window. Foreground, cursor
  and clipboard unchanged (popped-out windows: test group, Keep Memo, a long group). wParam
  `delta << 16` with no MK flags, lParam = the list centre in screen coordinates.
- **One message per notch.** Qt clamps the scroll of one wheel message to one page: a single
  -3600 delta moved one page only. Post ±120 messages.
- **Scrolling up loads older history** (a group went 65 → 113 items while climbing; loading
  starts before the top of the loaded items is reached). **Loaded items stay in the tree**
  after scrolling back to the bottom.
- Item rects are reliable: "at the bottom" = last item's bottom ≤ list rect bottom;
  "at the top of what is loaded" = first item's top ≥ list rect top.
- Wheel on the main window's chat (probed 2026-12-19): works the same way, with LINE in the
  background, even under another app's window (only a LINE window over the point matters).
- Qt routes a wheel by the Qt window under the point, so a LINE window overlapping the point
  would get it: hit-test the point first (`WindowFromPoint` → `GetAncestor(GA_ROOT)`).
- **Message items have no structure**: no children, empty LegacyIAccessible Description/Value/
  Help. Sender, reply quote ("A reply from <X> to <Y>'s message. <Y>'s original message: …
  Reply: …") and own-vs-other are only in the text, which message bodies can imitate.
- **Own messages carry a read marker after the time**: `<body>, <h:mm AM|PM>, Read <N>` in a
  group, `…, Read` expected in 1:1. This is why `time` used to be null. The marker sits after
  LINE's own time suffix, which a message body cannot reach. zh-TW (2026-12-19):
  `<body>, 下午 6:13, 已讀 1`, dates `2026年12月17日`, group header `<name>, 2人`, Keep Memo
  shown as `Keep筆記`.

[qtbase uiautomation]: https://github.com/qt/qtbase/tree/dev/src/plugins/platforms/windows/uiautomation

# Search box and message shapes (probed 2026-12-19, LINE 26.6, English UI)

- **Search box** (`MainChatPanel` › `Edit LcTextField`): UIA `ValuePattern.SetValue` filters
  the chat list but **brings LINE to the foreground**. Unusable. A **posted click** on the field
  plus **posted `WM_CHAR`** to the main HWND filters with LINE in the background and the
  foreground unchanged. Posted Backspaces clear it. Results come as `Button` rows in the same
  `LcListView`, and a chat result has the normal row shape. A row Invoke on a result still
  brings LINE forward, like any row. Used by `_popout` under `auto_popout` (plan/018).
- **Own vs other messages**: every message item spans the full list width, so rects give no
  alignment cue. AutomationId, HelpText, ItemStatus and ItemType are empty. Own messages are
  marked only once read. An own unread message is `<body>, <time>`. **Others' messages carry
  the sender's display name first: `<sender>, <body>, <time>`** (group, masked probe). A body
  can imitate that prefix. System line: `<name>, <name> joined the group., <time>`.
