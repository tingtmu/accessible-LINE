# WinRT toasts whose clicks reach the tray

Date: 2026-12-19. Context: plan/025 (follows plan/024). Environment: Windows 11, Python 3.12,
windows-toasts 1.4.0, winrt-runtime 4.2.1, winrt-Windows.* 4!10.0.28000.3231.

## Problem
pystray 0.19.5 shows legacy `Shell_NotifyIcon` balloons. A click while the balloon is on screen
sends `NIN_BALLOONUSERCLICK` (plan/024); once it sits in the notification center a click sends
nothing, and in live runs the balloon often did not stay there at all (`NIN_BALLOONTIMEOUT`
after ~7 s). Clicks from the notification center need a WinRT toast under an AppUserModelID
(AUMID) with an activator.

## Package choice: windows-toasts
| Package | Release | Notes |
|---|---|---|
| windows-toasts 1.4.0 | 2026-11-23, Apache-2.0, pure Python, >=3.11 | Ships a COM activator (1.4.0 is the first release with it). Deps: winrt-runtime + 6 small `winrt-Windows.*` packages. |
| winrt-Windows.UI.Notifications (raw pywinrt) | MIT | We would write the COM activator and registry code ourselves. |
| win11toast 0.36.3 | 2026-01-17, MIT | ~12 winrt packages (media, OCR, storage); no activator found. |
| winotify 1.1.0 | 2022-02-07, MIT | Drives PowerShell; cannot call back into Python; unmaintained. |

Sources: https://pypi.org/pypi/windows-toasts/json, https://pypi.org/pypi/win11toast/json,
https://pypi.org/pypi/winotify/json, https://github.com/DatGuy1/Windows-Toasts/releases.

## How windows-toasts delivers clicks (read from the 1.4.0 source)
- `register_hkey(appId, appName, iconPath, activator=True)` (`register_hkey_aumid.py`) writes
  HKCU `Software\Classes\AppUserModelId\<AUMID>`: `DisplayName`, `IconUri` (an `.ico`, resolved
  path), `CustomActivator` = a CLSID derived from the AUMID (uuid5), so re-registering is
  idempotent. With `activator=True` (not a path) it writes **no** `CLSID\{..}\LocalServer32`
  command and deletes one written before: nothing points into a uvx environment that moves.
  Docs: "Don't register from a temporary environment such as those made by uvx or pipx" applies
  to the command form only. https://windows-toasts.readthedocs.io/en/latest/activation.html
- `InteractableWindowsToaster(name, aumid)`; setting `toaster.on_activated` starts the activator:
  `_com_server.ActivatorServer` registers `INotificationActivationCallback` with
  `CoRegisterClassObject(CLSCTX_LOCAL_SERVER, REGCLS_MULTIPLEUSE)` on its own daemon MTA thread
  that lives until exit (`atexit` revokes it). Raises `ValueError` if the AUMID has no activator,
  `OSError` if COM refuses.
- `show_toast` subscribes the toast's `Activated` event too; `activation._ActivationDispatcher`
  drops the second arrival of the same click within 10 s. A toast with no `on_activated` of its
  own goes to the toaster's `on_activated`. Callbacks run on the WinRT or the activator thread,
  never on the caller's: marshal to Tk with a queue.
- Creating the toaster (`ToastNotificationManager.create_toast_notifier`) initialises the
  calling thread's COM apartment as **MTA** (probe: `CoGetApartmentType` before = not
  initialised, after = MTA). Keep it off the Tk thread: one dedicated toast thread.

## Microsoft docs
- `ToastNotification.Activated`: "Apps that are running subscribe to this event."
  https://learn.microsoft.com/en-us/uwp/api/windows.ui.notifications.toastnotification.activated
- Notification center items "can stay around for several days", so an app cannot assume it is
  running; the documented answer is a COM activator (`ToastActivatorCLSID`) plus
  `LocalServer32`. https://learn.microsoft.com/en-us/previous-versions/windows/desktop/win32_tile_badge_notif/respond-to-toast-activations
- The old Win32 how-to requires a Start menu shortcut with the AUMID
  (https://learn.microsoft.com/en-us/windows/win32/shell/enable-desktop-toast-with-appusermodelid);
  the HKCU `AppUserModelId` key is what windows-toasts uses instead (library-evidenced; no current
  Learn page found for its `DisplayName`/`IconUri`/`CustomActivator` values). Verify live.

## Live results (2026-12-19, Windows 11 build 26300)
- **The HKCU key alone is not enough.** With only `register_hkey`, `show_toast` succeeded and
  the toast was in the notification history (`get_action_center_toasts`), but Windows showed
  neither a banner nor an entry in the notification center, and created no
  `...\CurrentVersion\Notifications\Settings\<AUMID>` key. The same call with the library's
  default (Command Prompt) AUMID showed.
- **A Start menu shortcut with `System.AppUserModel.ID` makes it show** (name and icon from the
  key/shortcut); the `Notifications\Settings\<AUMID>` key appeared at once.
- **A click from the notification center needs `System.AppUserModel.ToastActivatorCLSID` on
  that shortcut** (`{9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3}`, pid 26, `VT_CLSID`), set to the
  library's `activator_clsid(aumid)`. With only the ID, the click did nothing; with both, the
  running tray's `on_activated` fired and the window it opened came to the front.
- On-screen click: reaches the tray; the window comes to the front.
- Tray not running, click in the notification center: nothing happens, no error.

## Behaviour to expect
- Tray running: a click on screen or in the notification center reaches `on_activated`.
- Tray not running: without `LocalServer32`, Windows has nothing to start; the click does
  nothing. (With a command, Windows would start it with `-Embedding`.)
- Only one process receives an activator's clicks at a time (docs), e.g. old + new tray.
- Attribution name/icon come from `DisplayName`/`IconUri`. Do Not Disturb suppresses banners;
  items normally still land in the notification center (no primary source found).
