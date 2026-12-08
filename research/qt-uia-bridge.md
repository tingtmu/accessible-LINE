# Qt UIA bridge and the `uiautomation` package

Sources: qtbase `src/plugins/platforms/windows/uiautomation/*.cpp` (dev branch),
`src/widgets/accessible/*`, and yinkaisheng/Python-UIAutomation-for-Windows 2.0.29 (read locally).

## Qt
- `ValuePattern.SetValue` calls `QAccessible::setText(Value)`. There is no focus check. It
  replaces the whole text and fires `textChanged` but no key events. It returns S_OK even
  when the edit is read-only, so **always read the value back**.
- `InvokePattern.Invoke` calls `doAction(pressAction)`. There is no focus or raise in Qt itself
  (LINE's own slots could still do it: test). For buttons it emits `clicked()` without
  mouse movement.
- When a window is hidden (`!isVisible`), Navigate skips its children and rects are empty. A
  window covered by others is fine. Minimized is likely still visible to Qt (unverified),
  but we refuse via `IsIconic` anyway.
- Accessibility turns on when the first UIA client connects. The first call may be slower.

## uiautomation 2.0.29
- Threads: create `UIAutomationInitializerInThread()` once per thread and keep it alive. Never
  share Controls across threads.
- **Logger**: it writes `@AutomationLog.txt` in the CWD and prints to stdout; messages can include
  element Names. We disable it with `Logger.SetLogFile("")` and a no-op `Logger.Write`
  (see `worker.init_uiautomation`).
- `Invoke(waitTime=...)` and `SetValue(..., waitTime=...)` sleep after the call by default.
  Pass `waitTime=0`.
- There is no CacheRequest support. Each property read is a cross-process COM call, so read
  little.
- Python classifiers stop at 3.12, but it works on 3.12/3.13 (CI matrix).
