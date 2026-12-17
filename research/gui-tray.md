# Settings tray app: libraries and packaging (2026-12-17)

Sources: pystray API reference (github.com/moses-palmer/pystray, `_autodocs/api-reference/icon.md`,
via Context7), local checks in this repo's uv-managed Python.

## pystray
- `Icon.run_detached(setup=None)` prepares the icon for another toolkit's main loop. On
  Windows it starts `run()` in a `threading.Thread`, so Tk can own the main thread.
- `Icon.stop()` ends the icon loop (joins the setup thread with a 5 s timeout).
- `Icon.notify(message, title=None)`: Windows sends `NIM_MODIFY` + `NIF_INFO` (a balloon /
  toast). It stays in Action Center: put no chat names in it.
- Menu callbacks run on pystray's thread. Never touch Tk from them: hand work to Tk through
  a `queue.Queue` drained with `root.after`.
- Menu item text may be a callable; `icon.update_menu()` re-evaluates it (used for the
  pending-review count).
- pystray needs Pillow for the icon image.

## Local checks
- uv-managed CPython 3.12 (Windows x64) ships tkinter (Tk 8.6).
- A uv venv has `pythonw.exe` next to `python.exe` in `Scripts/`, so
  `Path(sys.executable).with_name("pythonw.exe")` finds it.
- `pythonw -I`: isolated mode ignores `PYTHONPATH`, user site-packages and the current
  directory on `sys.path` (a planted module in the agent's project cannot be imported).
- Under `pythonw`, `sys.stdout` / `sys.stderr` are `None`: log to a file instead.
