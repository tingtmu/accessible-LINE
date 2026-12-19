# 025: WinRT toasts, so a click in the notification center reaches the tray

Status: implemented 2026-12-19; plan reviewed; verified live (design amended after the first live run, below).

## Context
plan/024 made a click on the tray's toast do what a left click on the icon does, but only while
the toast is on screen: pystray's legacy balloon sends no callback from the notification center
and often does not stay there (research/winrt-toast.md). Goal: a WinRT toast under our own
AppUserModelID with an activator, so a click on screen or in the notification center does what a
left click on the icon does, while the tray runs. When no tray runs, a click does nothing (the
MCP server starts the tray again; a relaunch command would point into a uvx environment that
moves).

## Changes

### 1. Dependency
`windows-toasts>=1.4,<1.5` (Apache-2.0, pure Python; brings winrt-runtime and six small
`winrt-Windows.*` packages). Chosen over raw pywinrt (we would own the COM activator),
win11toast (heavy, no activator) and winotify (no callback, unmaintained).

### 2. `gui/toast.py` (new, the only module that imports `windows_toasts`)
- `AUMID = "AccessibleLine.Tray"`; `TEST_AUMID = "AccessibleLine.Tray.Test"` when
  `ACCESSIBLE_LINE_CONFIG` is set, so a test tray never takes the real tray's activator or
  rewrites its icon (review).
- `Toaster(aumid, on_click, fallback)`: starts one daemon thread that owns all WinRT state
  (creating the notifier makes its thread MTA; Tk stays untouched; `register_hkey` and
  `CoRegisterClassObject` may block). `import windows_toasts` happens inside that thread's
  `try` (a broken wheel or an unsupported Windows falls back instead of stopping the tray).
  Setup in two steps (review):
  1. Notifier: `register_hkey(aumid, "accessible-LINE", shortcut.ICON_PATH, activator=True)`
     (HKCU only, no `LocalServer32`) and `InteractableWindowsToaster`. If this fails, every
     queued and later toast goes to `fallback(title, text)`.
  2. Activator: `toaster.on_activated = lambda _args: on_click()`. If only this fails, log the
     type and keep WinRT toasts (on-screen clicks still arrive through `Activated`).
  Then loop on a queue: `show_toast(Toast([title, text], tag=tag))`; one failure sends that
  toast to `fallback`.
- `show(title, text, tag=None)`: `queue.put` only; never blocks the Tk thread.
- Tags (review): the scheduled and review-count toasts use fixed tags (`scheduled`, `review`),
  so a new one replaces the stale one in the notification center. Other toasts get none.

### 2b. `gui/shortcut.py` (added after the first live run)
Live, the HKCU key alone was not enough: Windows stored the toasts but showed none, and a click
from the notification center needed `ToastActivatorCLSID` on a Start menu shortcut
(research/winrt-toast.md, "Live results"). So:
- `AUMID` moves here; `write_link` sets `System.AppUserModel.ID` and
  `System.AppUserModel.ToastActivatorCLSID` (= `windows_toasts`' `activator_clsid(AUMID)`) on
  both links, through a small `IPropertyStore` declaration (comtypes ships none);
  `read_toast_identity(path)` reads both back.
- The marker gains `"toast"` (`toast_identity`: AUMID and activator CLSID, so a library change
  of the CLSID rewrites the links too): links from before plan/025 are rewritten once (a
  deleted link still stays deleted); a failed write leaves it empty, so the next start retries
  (diff review).
- `start_menu_link(name)`: the Start menu path the toaster checks.

`gui/toast.py`: `Toaster` takes `can_show`; when the Start menu link is missing or does not
carry our identity (the user deleted it; an older link that a tray started from it never
retargets; a test tray without its hand-made `accessible-LINE Test.lnk`), toasts use the
balloon (diff review). `tray._start_shortcuts(sync)` (was `_sync_shortcuts`) runs the sync when
allowed, then resolves a `Future[bool]` "Start menu link carries our identity" on the same COM
thread; the toast
thread waits for it (`LINK_WAIT_S`) before its setup, so a first run's new link is in place
before the first toast.

### 3. `gui/tray.py`
- `TrayApp.run`, right after `icon.run_detached()` (a click on an older toast may arrive as soon
  as the activator starts): `self.toaster = toast.Toaster(toast.aumid(), self._toast_clicked,
  self._balloon, can_show)`.
- `_toast_clicked()` (activator or WinRT thread): `self.icon()`, the call `TrayIcon._on_notify`
  makes for a balloon click; it only queues a command for Tk. Foreground after a click is
  checked live for both paths (review).
- `_balloon(title, text)`: today's `icon.notify` with its try/except (a plain Win32 call, safe
  off the Tk thread). `TrayIcon` stays for it.
- Module function `notify(icon_, text, title)` becomes `TrayApp.notify(text, tag=None)`; all
  call sites switch.
- Two trays at once (an update keeps the old one up to `NEW_TRAY_WAIT_S`): only one receives
  activator clicks; acceptable. Each start re-registers the key (icon path follows the env).
- Privacy: the Watch toast keeps the chat name although WinRT toasts persist in the notification
  center for days (user decision 2026-12-19: LINE's own notifications already show names and
  text there). Other toasts carry counts only, as before. No `Settings` change, so no
  mixed-versions concern.

### 4. Strings
`toast_scheduled` (EN + zh-TW): back to "click the accessible-LINE tray icon or this
notification" (no "while it is shown").

### 5. Docs
CHANGELOG Unreleased "Fixed"; ROADMAP drops the Open item; README shortcut paragraph adds the
HKCU `Software\Classes\AppUserModelId\AccessibleLine.Tray` and
`Software\Classes\CLSID\{its activator}` keys (`register_hkey_aumid --app_id
AccessibleLine.Tray --remove` removes both) to "remove everything".

## Not doing
- Relaunching the tray from a click when it is not running (`LocalServer32` + `-Embedding`).
- Per-toast actions or buttons.

## Tests
`tests/test_tray_toast.py`: with a fake `windows_toasts` setup (monkeypatched setup function),
`show` delivers to the toaster on the toast thread; a setup failure sends queued and later
toasts to `fallback`; a `show_toast` failure sends that toast to `fallback`; the click callback
calls the icon's default action; importing `gui.tray` imports no `windows_toasts`
(pytest and CI never touch HKCU). No real WinRT in unit tests; no test constructs `TrayApp`.

## Live verification
Test tray from `.tmp/t024` (synthetic pending entry): (a) toast shows with the accessible-LINE
name and icon; (b) click on screen opens Scheduled messages in front; (c) click from the
notification center does the same; (d) after quitting the tray, clicking an old toast does nothing
and nothing errors. Afterwards remove the test key with
`unregister_hkey("AccessibleLine.Tray.Test")`.

## Live result (2026-12-19)
Test tray, synthetic pending entry, hand-made test link written by `shortcut.write_link`:
(a) the toast shows with the accessible-LINE name and icon; (b) a click on screen opens
Scheduled messages in front; (c) a click from the notification center does the same; (d) with
the tray stopped, a click does nothing and nothing errors. Test link, test key and Windows'
`Notifications\Settings\AccessibleLine.Tray.Test` removed afterwards.
Not checked live: the first run, when the welcome toast follows the new Start menu link within
seconds; if Windows has not picked the link up yet, that one toast may not show (accepted).
