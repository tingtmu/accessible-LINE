# 024: Clicking the scheduled toast opens Scheduled messages

Status: implemented 2026-12-19; plan and diff reviewed; verified live.

## Context
The tray shows "scheduled, waiting for approval" with `icon.notify()` (`gui/tray.py`
`_poll_schedule`). pystray 0.19.5 (pinned `<0.20`) registers the icon without
`NOTIFYICON_VERSION_4`, so Windows sends legacy callbacks: `lParam` is the event itself.
Its `_win32.Icon._on_notify` handles only `WM_LBUTTONUP` (activate) and `WM_RBUTTONUP`
(menu); a click on the balloon (`NIN_BALLOONUSERCLICK`, `WM_USER + 5` = 0x405) is dropped.
The user must find the tray icon, often hidden in Windows 11's overflow.

## Changes

### 1. `gui/tray.py`
- `TrayIcon(pystray.Icon)`: overrides `_on_notify(wparam, lparam)`. On
  `lparam == NIN_BALLOONUSERCLICK` it calls `self()`, exactly what a left click on the icon
  does: the default menu item, which is Scheduled messages while some wait for approval
  (`opens_scheduled`) and the settings otherwise. Anything else goes to
  `super()._on_notify`. pystray's `__init__` stores the bound `self._on_notify` in
  `_message_handlers`, so the override is what the window procedure calls (confirmed by a
  probe in review). Runs on pystray's thread like the menu callbacks: only
  `commands.put`, never Tk.
- No per-toast kind (review: it would miss toasts sent from `_drain`, and an older toast
  clicked in Action Center would act on the last one's kind). A click on another toast
  opens what the icon opens: harmless.
- Approval stays in the Scheduled window; the toast carries a count only (unchanged).

### 2. `gui/strings.py`
`toast_scheduled` (EN + zh-TW): "click the accessible-LINE tray icon (or this notification
while it is shown)" / "請點 accessible-LINE 的 tray 圖示（或趁這則通知還在畫面上時點它）"
(diff review: a click in the notification center does nothing). Under 256 chars (existing parity/length tests).

### 3. Tests (`tests/test_tray_toast.py`)
- `TrayIcon._on_notify` called unbound on a stub: `NIN_BALLOONUSERCLICK` activates it;
  other messages go to the base handler (monkeypatched), and do not activate.

### 4. Docs
ROADMAP: remove the Open item; CHANGELOG Unreleased: one line.

## Not doing
- WinRT toasts with activation (new dependency, AppUserModelID; over-engineering).
- Action Center: a click on the archived notification may or may not reach the icon on
  Windows 11; best effort, not relied on.

## Verification
- Unit tests, ruff, pyright, privacy check.
- Live once: a test tray (`.tmp` config), schedule a pending-approval message, click the
  toast: Scheduled messages opens, and note whether it comes to the front with focus
  (a balloon click may not grant foreground rights like an icon click does). If it opens
  behind, accept and record it: no foreground workarounds (hard rules).

### Live result (2026-12-19, Windows 11 26300)
A click on the toast while it is on screen: the callback got `0x402` (NIN_BALLOONSHOW) then
`0x405` (NIN_BALLOONUSERCLICK); Scheduled messages opened in front with focus. A click on
the same notification after it moved to the notification center did nothing (no callback):
the tray icon stays the way in from there.
