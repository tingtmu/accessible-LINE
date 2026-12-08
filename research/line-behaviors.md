# LINE PC behaviours relevant to automation (2026-12-08)

- **Screen reader support** in LINE PC 26.6.0+ (Windows Narrator, macOS VoiceOver, NVDA). Source:
  sogi.com.tw (2026-11). The UIA tree is available without a screen reader running.
- **Read receipts**: opening a chat (main window or a popped-out window) marks its messages as
  read. The chat-list preview does not. Source: general consensus; not officially documented.
- **Keep Memo**: a self-only chat that cannot be deleted or renamed. English "Keep Memo",
  zh-TW "Keep筆記" (media reports; confirm in the UI), ja "Keepメモ". Source:
  help.line.me contentId=20017696.
- **Separate windows**: setting 聊天室檢視選項 -> 個別視窗 / 單一視窗. Chats can also be dragged
  out of the list into their own window.
- **Send key**: Enter by default. Alt+Enter is the alternative, and Shift+Enter makes a newline.
- **Terms of Use** §15(5) prohibit operating the service "by using BOT, cheat tools or other
  technical means". §17 allows suspension without notice. The Messaging API serves Official
  Accounts only; there is no personal-account API.
