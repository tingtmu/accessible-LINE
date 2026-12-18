# plan/012 — App shortcut, icon and About

## Context
HANDOVER "Next" #1 is *App icon and shortcut*. The real problem (user): after quitting the
tray, even the user does not know how to start it again (only `accessible-line-settings.exe`
deep in a venv/uvx cache, no icon). The Windows-native fix is a Start menu entry: search
"accessible-LINE" and click. User decisions: create it **automatically on the first tray
start**, in **Start menu and Desktop**. Also add an **About/version** line (tray + settings).

A second start already works: `single_instance.signal_open` makes the running tray open its
window (`gui/single_instance.py`), so the shortcut only has to start the tray normally.

## New user flow (today vs. after)
Today: user adds the server to the agent config → agent starts `accessible-line-mcp` →
`server.lifespan` → `spawn_tray` (every server start; exits if one already runs) with
`--background` → tray icon only, often hidden in the taskbar overflow (^). The allowlist is
empty, so every read fails until the user finds the settings app — nothing tells them.
After Quit, the tray comes back only at the next agent session.

After this plan:
1. **First run** (no `shortcuts.json` marker yet): the tray creates Start menu + Desktop
   shortcuts and, even when started `--background`, opens the settings window once plus one
   toast: "accessible-LINE is ready: add the chats an agent may read" (zh-TW too).
2. Later server starts stay silent in the tray (unchanged).
3. Quit → reopen any time from the Start menu / Desktop; or it returns at the next session.
4. When a read fails because the allowlist is empty, the existing fixed error code's hint
   points to "the accessible-LINE settings app (Start menu)" (check `errors.py` wording).

## Step 0 — research first (`research/windows-shortcut.md`, Sonnet subagent, primary sources)
1. Create a `.lnk` with no new dependency: `comtypes` (already a dependency of
   `uiautomation`) `IShellLinkW` + `IPersistFile`, vs. raw ctypes COM. Can we set
   `System.AppUserModel.ID` via `IPropertyStore` so the Tk window groups with a pinned
   shortcut on the taskbar (and with `SetCurrentProcessExplicitAppUserModelID` in the tray)?
2. Stable target across install modes: `uv run` (repo `.venv`), `uv tool install`, `uvx`
   (env in the uv cache, may be pruned by `uv cache clean`). Confirm where `sys.executable`
   lives in each.
3. Known folders: `FOLDERID_Programs` / `FOLDERID_Desktop` via `SHGetKnownFolderPath`
   (OneDrive-redirected Desktop).
4. `.ico` from Pillow: `Image.save(format="ICO", sizes=[16..256])` quality.

## Design (adjust after research)
- New `gui/shortcut.py` (small, Windows-only, pure helpers testable):
  - `ensure_icon()` → writes `%LOCALAPPDATA%\accessible-line\app.ico` from `icon.image(256)`
    (runtime-drawn, still no packaged asset; rewritten when the version changes).
  - Target: `pythonw.exe` next to `sys.executable`, args `-I -m accessible_line.gui.tray`
    (same isolation reasoning as `gui/launch.py`'s `tray_argv`; reuse it, minus
    `--background`). Working dir: config folder.
  - `sync_shortcuts()` called once per tray start (off the Tk thread is not needed; it is
    fast, but wrap in try/except → log type only, never fail the tray):
    - First run (marker `shortcuts.json` absent in `%LOCALAPPDATA%\accessible-line\`):
      create Start menu + Desktop `accessible-LINE.lnk`, write the marker.
    - Later runs: only *update* shortcuts that still exist if their target/icon differ
      (self-heals after a uvx cache prune or upgrade); never recreate one the user deleted.
  - Skip when the config path is a test/override config (env override) so test trays never
    touch the real Start menu.
- `tray.py main()`: set the AppUserModelID (if research says yes), call `sync_shortcuts()`;
  it returns `first_run`, and then `run(open_window=True)` + the welcome toast even with
  `--background`.
- **About**: tray menu gets a disabled item `accessible-LINE 2.1.0`; settings window shows
  the version under the logo/title. Strings in `gui/strings.py` (EN + zh-TW parity test).
- Quit: tray menu tooltip/confirm text mentions "Open it again from the Start menu:
  accessible-LINE" (one line in strings; no new dialog if there is none today).
- README "Settings app" section: the Start menu/Desktop shortcut; delete it to opt out.
- ROADMAP: mark the item; CHANGELOG entry.

## Files
- new `src/accessible_line/gui/shortcut.py`, `tests/test_shortcut.py`, `research/windows-shortcut.md`,
  `plan/012-app-shortcut-and-about.md`
- edit `gui/tray.py`, `gui/window.py`, `gui/strings.py`, `gui/launch.py` (share argv),
  `README.md`, `ROADMAP.md`, `CHANGELOG.md`

## Verification
- Unit: target/args built from a fake `sys.executable`; marker logic (first run creates,
  deleted shortcut not recreated, stale target updated) with the COM writer stubbed;
  strings parity.
- Live (verifier agent): test tray with `.tmp` config + `LOCALAPPDATA` override (as
  `.tmp/run011.ps1`) and a temp Start-menu/Desktop dir → `.lnk` created with icon; launch it
  → tray starts, window opens; launch again → existing tray opens window; pin to taskbar
  groups with the window (manual check by user).
- `ruff`, `pytest`, `scripts/privacy_check.py`; Opus adversarial review of plan and diff.

## Review outcome (Opus, plan stage) — supersedes the design above where they differ
1. Only a tray started with `--background` (spawned by the server) creates or retargets
   shortcuts; `shortcuts.json` records the version and a lower version never overwrites a
   higher one (version-keyed mutexes would let an old tray run beside a new one). A tray
   started from the shortcut never writes.
2. Welcome only for genuinely new users: marker absent **and** the allowlist empty. Upgrading
   users get the shortcuts silently. The welcome window is shown without `lift`/`focus_force`
   (no focus grab at an arbitrary moment); the toast is queued until the icon is visible.
3. `sync_shortcuts(programs_dir, desktop_dir, marker_dir, ...)` takes its folders;
   `main()` passes the real known folders only when `ACCESSIBLE_LINE_CONFIG` is unset (a
   `.lnk` cannot carry the env). Live tests call it with temp dirs.
4. The COM write runs in a short-lived worker thread (never on the Tk thread), exception type
   only in the log.
5. `errors.py` hint: "the accessible-LINE settings app (tray icon or Start menu)".
6. Dropped: AppUserModelID/taskbar grouping; rewriting `app.ico` per version (write only if
   missing). README notes how to remove leftovers (shortcuts + `%LOCALAPPDATA%\accessible-line`).

## Review outcome (Opus, diff stage)
- Each link is written on its own; the marker is written even if one folder fails (else
  every start was a "first run" that recreated deleted links). An empty known-folder path
  raises.
- First run (the welcome) is decided from the marker before the sync, which then runs
  unjoined on its own thread with an explicit `CoInitializeEx`/`CoUninitialize`.
- An older tray retargets when the newer marker's target no longer exists (cache cleaned).
