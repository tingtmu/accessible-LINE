# M2 send options without the foreground (surveyed 2026-12-10)

Problem: `SetValue` fills the input with no focus change, but LINE sends on Enter, and has no
Send button. `SendInput` needs LINE in the foreground and mixes with the user's own typing.
Sources are primary (qtbase/qtdeclarative `dev`, Microsoft Learn) unless marked anecdotal.

## Ranked options

### 1. PostMessage Return to LINE's top-level HWND (no focus, no input queue)
- Qt source: `QWindowsContext::windowsProc` hands WM_KEYDOWN/WM_CHAR to
  `translateKeyEvent` for the QWindow that owns the HWND. It has no foreground or activation
  check ([qwindowscontext.cpp], [qwindowskeymapper.cpp]).
- Modifiers come from `GetKeyState`, which is thread queue state, so a posted Return is not
  read as Shift+Return. `QWidgetWindow::handleKeyEvent` delivers to `focusObject()` without an
  active-window check.
- Unknown: whether the input keeps Qt focus while the window is inactive. For Qt Quick, a key
  with no `activeFocusItem` is dropped.
- UIA `SetFocus` on a Qt Quick text item calls `forceActiveFocus()` and does not activate the
  window, so calling it first may help. Verify the foreground is unchanged.
- Field reports on Qt are mixed and anecdotal. ControlSend fails mostly because Qt has no
  child HWNDs; posting to the top-level HWND avoids that.
- Messages go only to LINE's own message queue. They never touch the user's keyboard, focus,
  mouse or clipboard, so no clash with typing.
- Messages to send: `WM_KEYDOWN 0x0D lParam 0x001C0001`, `WM_CHAR 0x0D`, `WM_KEYUP lParam 0xC01C0001`.
- The user approved a hard-rule change on 2026-12-10: PostMessage to LINE's own window is
  allowed; SendInput, the real cursor, focus and the clipboard stay off limits (AGENTS.md).
- Watch for a UIPI integrity mismatch, which makes PostMessage fail silently.

### 2. Change LINE's send key setting and look for a Send button (tested: no)
- Tested 2026-12-10 with Alt+Enter: no Send button appears after text is set; tree unchanged.
- LINE PC Settings > Chats > send method: Enter or a modifier combo. Secondary sources
  disagree between Alt+Enter and Ctrl+Enter.
- One business article says a send button can then be clicked. This is unverified in LINE docs.
- Test: change the setting, `SetValue` text in Keep Memo, run `accessible-line-inspect`, and
  look for a new Button in `MessageInputPanel`. If it has Invoke, this fits every hard rule.
- Downside: the user's own sending habit changes, to a modifier+Enter combo.

### 3. Opt-in brief foreground (save foreground, activate LINE, SendInput Enter, restore)
- `SetForegroundWindow` is blocked by the foreground lock unless the caller has the
  last input, and tricks to bypass the lock are fragile ([MS Learn SetForegroundWindow]).
- Mitigations: wait for idle with `GetLastInputInfo` (e.g. 2 s), and use a very short
  `BlockInput` around the keypress. `BlockInput` is released if the thread exits.
- Still visibly disruptive. It breaks the hard rules, so it needs an explicit opt-in plan.
- dtwang/line-desktop-mcp forks use this pattern, gated on idle.

### 4. Separate session: Power Automate / UFO2 Picture-in-Picture (RDP child session)
- Win32 Child Sessions: a real second session, so SendInput works there without touching
  the user's desktop ([MS Learn run-desktop-flows-pip]).
- Needs Pro/Enterprise/Education and admin to enable. Needs a second LINE instance and login,
  which LINE may not allow next to the main one. Heavy.

### Ruled out
- Windows 11 virtual desktops: windows there are hidden, and SendInput still targets the
  input desktop.
- CreateDesktop: LINE would have to be started on it, and only the input desktop gets
  physical input.
- LINE Notify (ended 2025-03-31) and the Messaging API (bots/official accounts only).
- URL schemes: they only prefill text, and never send.
- UIA Invoke/Value/Text patterns on the Edit: Qt maps Invoke to `press`, which text items do
  not have. Nothing fires accept or return.

## Live results (Keep Memo open in the main window, LINE Qt 6.6.3, 2026-12-10)
- **`ValuePattern.SetValue` brings LINE to the foreground** when the chat is in the main
  window. Qt's `QWindowsUiaValueProvider::SetValue` only calls `setText` (no focus action),
  so LINE's own code reacts to the text change. On 12-08, with Keep Memo popped out, it did
  not. Do not use SetValue to write.
- With LINE in the background, a posted `WM_CHAR` to the top-level `Qt663QWindowIcon` HWND
  reaches the input. A 32-char ASCII string typed char by char read back exactly. Foreground
  and clipboard were unchanged, and posted Backspace removes it.
- A posted Return inserts a newline (`WM_KEYDOWN`/`WM_CHAR`/`WM_KEYUP`), at the caret.
- A posted Alt+Return (`WM_SYSKEYDOWN`, context bit 29) is also read as a plain Return.
  Qt takes modifiers from `GetKeyState`, which posted messages do not change. So "Alt+Enter
  to send" cannot be driven this way; only the "Enter sends" setting can.
- **With "Enter sends", typed chars + a posted Return send the message** (Keep Memo,
  verified in the chat list). No SendInput, mouse or clipboard.
- Posted keys go to Qt's internal focus widget. After the user had clicked around in LINE
  (settings), the input was no longer the focus widget, and 0/32 chars arrived. Guard: read
  back the typed text, and never post Return unless it matches exactly.
- UIA `SetFocus` on the Edit restores Qt focus, but **also brings LINE to the foreground**
  (via UIA or LINE, not Qt's `doAction`). Not usable for background sends.
- **A posted `WM_MOUSEMOVE` + `WM_LBUTTONDOWN/UP` at the Edit's UIA rectangle puts Qt focus
  back on the input, with no foreground change.** Steps of the test:
  1. The user clicked the chat list in LINE, then switched away.
  2. The click was posted, using client coords from `ScreenToClient`.
  3. A one-char probe `'x'` landed in the input.
  4. A full line was typed, and the read-back matched.
  5. A posted Return sent it.

  Foreground and clipboard were unchanged. The real cursor is never moved: the cursor
  difference seen was the user's own mouse.

  The user confirmed that focus had left the input before the click.
- Probes on 2026-12-10 (Keep Memo, no Return posted): posted `WM_CHAR` of CJK, emoji with a
  skin-tone modifier (surrogate pairs as two posts), 1000 ASCII and 1000 CJK chars all read
  back exactly through ValuePattern.Value; 1000 chars settle in ~1.5-2 s. `WM_CHAR 0x0A` is
  dropped (no newline, no send). Posted Backspace cleared each probe. Foreground and
  clipboard unchanged.
- **Switching chats cannot be done in the background (2026-12-10).**
  - UIA Invoke on a chat-list row switches the chat, but brings LINE to the foreground
    (seen in the live smoke).
  - A posted `WM_MOUSEMOVE` + `WM_LBUTTONDOWN/UP` at the row's centre (inside the list's
    rect, client coords) does NOT switch the chat, and LINE comes to the foreground too.
    This is LINE's reaction to a click on the list; a posted click on the input does not
    do this.
  - So only chats already open in the main window, or popped out, can be read or sent to
    without touching the foreground.
- **Popped-out window verified (2026-12-10):** with Keep Memo popped out and LINE in the
  background, `scripts/smoke.py --send` read from and sent to the popped-out window
  (source `popped_out_window`, status `sent`); foreground and clipboard unchanged on every call.
- Still to test: a non-Keep-Memo chat; AutoSuggest (`@`) in a group.
- **Popping a chat out (2026-12-17, LINE 26.6.0.4004, English UI; plan/006).**
  - A posted double-click (`WM_LBUTTONDOWN/UP/DBLCLK/UP`) on a chat-list row does nothing
    except bring LINE to the front.
  - The chat header (first `LcWidget` of `ChatMessagePanel`) has a Button named
    `Open in separate window` (class `LcButton`; the 3rd Button child, for both a 1:1 chat
    and a group; the other Buttons include call / search / more, so never pick by position
    alone). UIA Invoke on it opens a top-level window with UIA root class `ChatWindow`,
    Name = the bare chat name, in ~0.7 s; it becomes the foreground window, and the main
    window then shows no `ChatMessagePanel` (no `ambiguous` match).
  - So pop-out = row Invoke (switches the main chat, brings LINE forward) → wait for the
    header to show the chat → Invoke that header button → wait for the `ChatWindow`.
    The button is matched by its localized Name: `Open in separate window` (English UI),
    `以個別視窗開啟` (繁體中文 UI, live 2026-12-17; same position, same neighbours).
  - Not checked: whether LINE reopens popped-out windows after a restart.
- **Chat-list row names for the settings picker (2026-12-17, zh-TW UI, ~100 rows).** An
  unnamed group's name joins members with `、` (one segment), so the member token always
  follows the name directly: `name, [unread,] N人, preview, date`. No row had the token
  later. The picker takes the name up to the first ", " (never later segments, which could
  be preview text). Same result with the English UI (same account, ~100 rows, 30 group
  rows detected in both): the unnamed group's name still joins members with `、`, and no
  row had the member token later.

## Prior art (send path)
- No project found sends to a Qt messenger truly in the background.
- KakaoTalk bots: `WM_SETTEXT` plus a posted Enter to a real Win32 `RichEdit` child HWND.
  This works because RichEdit is a true child window. It is anecdotal.
- wxauto: WeChat 3.9 must be visible. WeChat 4.x (Qt Quick) broke UIA tools.
- WeChatFerry: DLL injection. Rejected: ToS risk and fragile.
- dtwang/line-desktop-mcp, CursorTouch Windows-MCP: foreground and mouse.

## Safety notes for any send path
- If the send step fails, `SetValue("")` the input. Otherwise the user's next Enter in LINE
  sends our text.
- After any key experiment, verify that `GetForegroundWindow`, the cursor position and the
  clipboard sequence are unchanged.

[qwindowscontext.cpp]: https://github.com/qt/qtbase/blob/dev/src/plugins/platforms/windows/qwindowscontext.cpp
[qwindowskeymapper.cpp]: https://github.com/qt/qtbase/blob/dev/src/plugins/platforms/windows/qwindowskeymapper.cpp
[MS Learn SetForegroundWindow]: https://learn.microsoft.com/windows/win32/api/winuser/nf-winuser-setforegroundwindow
[MS Learn run-desktop-flows-pip]: https://learn.microsoft.com/power-automate/desktop-flows/run-desktop-flows-pip
