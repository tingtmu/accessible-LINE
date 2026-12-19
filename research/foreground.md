# LINE and the foreground window (researched + probed 2026-12-17, LINE 26.6.0.4004, Qt 6.6.3)

Question: after `auto_popout` pops a chat out, LINE takes the foreground. Can that be
prevented, undone, or made harmless? Sources are primary unless marked.

## Why LINE gets the foreground
- Windows only lets a process take the foreground if it is the foreground process, was
  started by it, received the last input, the lock timed out, or rights were handed over with
  `AllowSetForegroundWindow` ([SetForegroundWindow], [AllowSetForegroundWindow]). On this PC
  `SPI_GETFOREGROUNDLOCKTIMEOUT` is 0x7FFFFFFF (never expires).
- A **posted** row click (no UIA, no rights to pass on) also brings LINE forward, so LINE's
  own code activates its window. Qt 6.6.3 has a path that ignores the lock:
  `requestActivateWindow` with `AlwaysActivateWindow` does `AttachThreadInput` →
  `BringWindowToTop` → `SetActiveWindow` ([qwindowswindow.cpp v6.6.3]). LINE's `qwindows.dll`
  imports those three APIs (LINE.exe is packed, so not confirmed statically).
- So the jump cannot be stopped from outside LINE: `WA_ShowWithoutActivating` lives in LINE's
  process, and `LockSetForegroundWindow` (foreground process only) does not block the
  `SetActiveWindow` route ([LockSetForegroundWindow]).

## Handing the foreground back
| Call | Result |
|---|---|
| `SetForegroundWindow(prev)` from our process, no input | Works from a process with a console (3/3 trials from a shell), but **fails (FALSE) from a console-less process** (`CREATE_NO_WINDOW` + piped stdio, i.e. how MCP clients start servers): checked through `scripts/smoke.py` and a direct no-console probe. |
| one `SendInput` zero-distance relative mouse move (`MOUSEEVENTF_MOVE`, 0 x 0), then `SetForegroundWindow` | **Works from the console-less process**: SendInput accepted, foreground back on `prev`, cursor unchanged, LINE did not retake it within 2 s. Shipped as the fallback (`focusback.py`). |
| `SetWindowPos(HWND_BOTTOM, SWP_NOACTIVATE)` | Harmful: LINE stays active, so the user's typing goes into a hidden LINE. |
| `ShowWindow(SW_MINIMIZE)` on LINE | Activates the next window, but a minimized chat cannot be read; restoring is forbidden. |
| `AttachThreadInput`, simulated Alt | Hacks; `AttachThreadInput` can hang both threads ([Chen]). Banned. |

Timing (live): LINE jumps **twice** during a pop-out — the row Invoke brings the main window
forward (~0.3 s), then LINE activates the new chat window (~1.2 s). Handing back before the
second jump is undone, so the hand-back waits for the new window to be in front, then 0.3 s.
**The pop-out itself registers as input** (`GetLastInputInfo` changes ~0.6 s in with the user
idle), so "no input since the start" cannot tell the user apart; the hand-back asks for no
input during the 0.3 s settle and no key or mouse button held instead.

Shipped as `hand_back_focus` (plan/008; default on since plan/009, acting only after an
`auto_popout` jump): only to the exact window that was in
front before the pop-out, only while the user is idle, once (plus the one zero-move retry),
failures ignored.

Known limitation (live, 2026-12-17): the hand-back restores the **foreground** (keyboard
focus) only, not the **z-order**. LINE's jump raised its main window and the new chat window
above every other window; afterwards the user's window is on top again, but both LINE windows
stay above everything else. Not a keyboard/mouse conflict (typing goes to the user's window,
the cursor never moves); it is visible where the user's window does not cover LINE (another
monitor, a non-maximized window).

Fix (plan/018, 2026-12-19): before the pop-out, record the first shown, non-minimized,
non-cloaked, non-LINE window above LINE's main window (none if it is topmost or is the
window in front). After a successful hand-back, each LINE window that jumped (main window,
then the new chat window) goes right below it with `SetWindowPos(anchor, SWP_NOSIZE |
SWP_NOMOVE | SWP_NOACTIVATE | SWP_NOOWNERZORDER | SWP_ASYNCWINDOWPOS)`. It skips a topmost
(pinned) LINE window and a window already below the anchor, and stops if LINE is in front
again. Live probe: the calls succeeded and the foreground stayed on the user's window. Rules
kept: a window placed above a topmost one becomes topmost, and a topmost one placed below a
normal one loses topmost, so neither is ever done. `HWND_BOTTOM` is still never used. The
async flag means a hung LINE thread cannot block the worker.

## Sending while LINE is in front
- Qt reads modifiers with `GetKeyState` on LINE's thread ([qwindowskeymapper.cpp]); with LINE
  in front that is the real keyboard: a held Shift turns a posted Return into a newline, a held
  Ctrl can turn a posted character into a shortcut. The user's own keys land in LINE's input.
- A thread delivers posted messages before hardware input ([GetMessage]).
- Guard (plan/008): with LINE in front, wait for ≥1.5 s of no input (`GetLastInputInfo`,
  session-wide, compared with `!=`), no modifier or mouse button down (`GetAsyncKeyState`,
  secondary: it returns 0 on failure), and abort if `dwTime` changes during the send. Cleanup
  of our own text still runs after an abort.

## The tray's own Tk root (probed 2026-12-18)
- A tray the MCP server starts inherits the right to take the foreground (it descends from
  the agent app the user is typing in). Tk's first `update()` then made the withdrawn,
  invisible root (`TkTopLevel`) the foreground window: the user's keys went nowhere at every
  agent session start.
- Fix (`gui/tray._hidden_root`): for a `--background` tray only, `Tk()` + `withdraw()` +
  `update()` run between [LockSetForegroundWindow] `LSFW_LOCK` and `LSFW_UNLOCK`. Probed:
  foreground unchanged; the first-run welcome window (`show(focus=False)`) appears without
  taking it either.
- The lock is system-wide while held (a few hundred ms): any process's
  `SetForegroundWindow`, including a concurrent `hand_back_focus`, fails then (low odds;
  the docs say Alt or a click also releases it). It fails harmlessly without a foreground
  right.
- Observed, not documented: with the lock applied, a user-started tray's settings window
  also stayed behind, as if the right was used up. So a tray the user starts (Start menu)
  skips the lock; there the root briefly takes the foreground and the settings window
  follows, as before.

[SetForegroundWindow]: https://learn.microsoft.com/windows/win32/api/winuser/nf-winuser-setforegroundwindow
[AllowSetForegroundWindow]: https://learn.microsoft.com/windows/win32/api/winuser/nf-winuser-allowsetforegroundwindow
[LockSetForegroundWindow]: https://learn.microsoft.com/windows/win32/api/winuser/nf-winuser-locksetforegroundwindow
[GetMessage]: https://learn.microsoft.com/windows/win32/api/winuser/nf-winuser-getmessage
[qwindowswindow.cpp v6.6.3]: https://github.com/qt/qtbase/blob/v6.6.3/src/plugins/platforms/windows/qwindowswindow.cpp
[qwindowskeymapper.cpp]: https://github.com/qt/qtbase/blob/v6.6.3/src/plugins/platforms/windows/qwindowskeymapper.cpp
[Chen]: https://devblogs.microsoft.com/oldnewthing/20080801-00/?p=21393
