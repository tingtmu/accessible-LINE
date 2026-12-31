# 036: One taskbar button for the pinned shortcut and the settings window

Status: reviewed (Opus, plan stage: go with changes, applied below). Step 0 done: go. Step 1 implemented; live checks pass.

## Context
The Start menu and Desktop shortcuts carry the AppUserModelID `AccessibleLine.Tray` (plan/025), but the tray
process never declares it. Microsoft's rule is that both must carry the same ID
(research/windows-shortcut.md, section 2). Expected effect, inferred and not yet seen live:
- A tray started by the MCP server or by an update has no link to take the ID from, so its window may show as a
  second button beside a pinned shortcut. This is the main case.
- A tray started from the shortcut may already group: Windows can take the ID from the launching link.
- Pinning the running window may pin a bare `pythonw.exe`, which opens nothing.

## Goal
One button, with our icon and name, however the tray was started; and a pin that opens the settings window.

## Step 0: probe and baseline, before any code in `src/`
1. **Balloon probe.** pystray's balloon is what shows when the Start menu link is missing. With an explicit ID that
   no shortcut carries, Windows might not show it, as with WinRT toasts (research/winrt-toast.md); no source found
   either way. Scratch script in `.tmp/`, test ID, each with and without the process ID:
   - ID never registered in HKCU, no link;
   - ID registered, link deleted afterwards.

   Record whether a banner shows. A balloon missing from the notification center is not a regression: that already
   happens today.
   **Result (2027-01-01, Windows 11 build 26300): not lost.** With the ID the banner showed in all 5 runs (4 never
   registered, 1 registered with the link deleted), as in 5 controls without it. In the repeat (6 runs, alternating)
   it stayed about 7 s either way. In the first round one ID run was seen about 10 s late; the repeat did not show that.
2. **Baseline.** Run the live checks below on the current code.

   **Result (2027-01-01, tray started by the MCP server): 2 and 4 fail**, 3 passes. 2: two buttons. 4: the pin is
   named Python, points at the base `pythonw.exe` with no arguments and no ID, and opens nothing. 1 and 5 not run.

**Stop rules**
- Balloon lost with the ID: do not ship this design; re-plan.
- Checks 1 to 5 all pass at baseline: nothing to fix; the item moves to Not planned.

## Step 1: change
1. `gui/tray.py`: `_set_app_id()` calls `SetCurrentProcessExplicitAppUserModelID(toast.aumid())`.
   - `toast.aumid()`, so a test tray (overridden config) uses `AccessibleLine.Tray.Test` and never groups with the
     real one.
   - Explicit `argtypes` / `restype` on an own `ctypes.WinDLL("shell32")` object. A failure is logged (type or
     HRESULT only) and never stops the tray.
2. `main()` calls it once, after the single-instance check and before `_start_shortcuts`, Tk, pystray and the toast
   thread: the ID must be set before the process shows any UI. All windows are in this process, so no per-window
   property is needed. A self-updated tray runs `main()` too.

No new setting, dependency or GUI string.

### Tests
- `main()` order: the ID is set before `_start_shortcuts` and the Tk root, and not at all when another tray runs.
- `_set_app_id()` passes `toast.aumid()` for a normal and for an overridden config.
- A failing HRESULT or a missing function does not raise.

## Live checks
Start menu link present, except in 8. The user pins and unpins by hand; nothing automates the taskbar.

| # | Case | Expected after |
|---|---|---|
| 1 | Pinned, tray started from the shortcut | one button |
| 2 | Pinned, tray started by the MCP server, window opened from the tray icon | one button |
| 3 | Not pinned, window open | our icon and name, not Python's |
| 4 | Pin from the running window's button, quit the tray, click the pin | the settings window opens |
| 5 | Pinned, tray restarted by a self-update | one button |
| 6 | Pinned, tray started by the Claude desktop app (packaged) | one button; if only this fails, ship and document it |
| 7 | Toast on screen and from the notification center | shown; a click opens the window |
| 8 | Start menu link missing | the balloon still shows |

**Results (2027-01-01, the user, new code):** 1 to 4 pass. The pin made from the window is a full copy of the Start
menu link. 8 passed as the probe in step 0. 5 passes, simulated with `spawn_tray(..., --updated)` after quitting the tray,
and so does 7 (the toast showed and its click opened the window). 6 not covered: here the desktop app's server chain has no package identity.

Check 5 may need a real update: if it cannot be run before the release, simulate it with `spawn_tray(..., --updated)`
and say so in the results.

## Not done
- **Retargeting a pinned copy.** Windows keeps its own copy of a pinned link (confirmed), which `shortcut.sync` does not update. With `uvx` such a pin may stop working after an update: unpin
  and pin again, or use `uv tool install`. One README line says so.
- Pinning from the window while the Start menu link is missing: Windows has no shortcut to take the command from.
- During an update an older tray may show a second button until it quits.

## Files
`src/accessible_line/gui/tray.py`, a test file, `CHANGELOG.md`, `ROADMAP.md` (remove the item),
`research/windows-shortcut.md` (live results), `README.md` (the pin limit).
