# MSIX AppData virtualization and a server started by the Claude desktop app (2026-12-19)

## Problem
The Claude desktop app is an MSIX package (`Claude_pzs8sxrjxfjjc`). An MCP server it starts
writes `%APPDATA%\accessible-line\config.json`, and the file lands in
`%LOCALAPPDATA%\Packages\Claude_pzs8sxrjxfjjc\LocalCache\Roaming\accessible-line\`. Codex,
the settings app started from a shortcut, and other agents use the real `%APPDATA%`. The
same applies to `%LOCALAPPDATA%` (audit log, `scheduled.json`, `tray.log` land in
`LocalCache\Local`). Result: two allowlists, two audit logs, two schedules.

## Documented semantics (Windows 10 1903+ / Windows 11)
Sources: https://learn.microsoft.com/en-us/windows/msix/desktop/desktop-to-uwp-behind-the-scenes,
https://learn.microsoft.com/en-us/windows/msix/desktop/flexible-virtualization
- Redirected roots: `AppData\Local`, `AppData\Roaming` (and their `Microsoft` subtrees).
- **New** files and folders there go to the private per-package location.
- On open, the private copy is tried first; if absent, the real file is used and modified
  in place. A private copy therefore shadows the real one.
- Writes anywhere else the user can write ("including other parts of `%userprofile%`")
  are real.
- Opt-outs (`desktop6:FileSystemWriteVirtualization`, `virtualization:ExcludedDirectory`)
  are the package author's manifest choice and need a restricted capability. A child
  cannot change them.
- Child processes break away by default
  (https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-updateprocthreadattribute),
  but the parent decides; the Claude app evidently keeps its children inside.
- `SHGetKnownFolderPath(KF_FLAG_NO_PACKAGE_REDIRECTION)` changes only the returned path for
  shell-redirected folders; the file system filter still applies to full-trust apps
  (https://learn.microsoft.com/en-us/windows/win32/api/shlobj_core/ne-shlobj_core-known_folder_flag).
  No documented API lets a child bypass the filter.

## Live checks on the dev PC (Windows 11, from a shell started by the Claude desktop app)
- A new file written to `%APPDATA%` appeared under `...\LocalCache\Roaming\`: virtualized.
- `GetCurrentPackageFullName` returned 15700 (`APPMODEL_ERROR_NO_PACKAGE`) in the same
  process. **Package identity does not reveal virtualization**: detect stray copies by
  their path, not by identity.
- A folder written to `%USERPROFILE%\.<name>` did not appear under `LocalCache`: real.

## Consequences for accessible-LINE
- Keeping `%APPDATA%` (escaping virtualization) is not possible from the child. Deleting
  the private copy would help only until the next new file: `config.atomic_write` writes a
  new temp file and renames it, which recreates the private copy.
- Chosen (plan/022): state moves to `%USERPROFILE%\.accessible-line\`, which every process
  sees the same way. It does not roam (fine for a per-machine allowlist) and is not
  covered by OneDrive Known Folder Move.
