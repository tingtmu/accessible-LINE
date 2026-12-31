# Windows shortcut, icon and AppUserModelID for the tray app

Date: 2026-12-18. Context: plan/012. Environment: Windows 11, Python 3.12 (uv venv), comtypes 1.5.0,
Pillow 13.0.0, uv 0.13.15. All snippets below were run in the repo `.venv`; test `.lnk`/`.ico`
files were written to `.tmp/` only.

## Summary / recommendations

1. Use **comtypes** (already pulled in by `uiautomation`): `comtypes.shelllink` ships `ShellLink`
   and `IShellLinkW`, `comtypes.persist` ships `IPersistFile`. No raw ctypes COM needed.
2. **AppUserModelID: do it.** comtypes has no `IPropertyStore`, but declaring it is ~15 lines and
   works (tested). Plus one `SetCurrentProcessExplicitAppUserModelID` call before any UI. Cost is
   small; without it, grouping falls back to heuristics keyed on `pythonw.exe`.
3. **Shortcut target** = `Path(sys.executable).with_name("pythonw.exe")`, args `-I -m
   accessible_line.gui.tray`. `pythonw.exe` exists next to `python.exe` in all three install
   modes (checked in a project `.venv`, a `uv tool` env and uvx cache envs). Re-sync target on
   every tray start (see section 3): uvx cache envs are deletable, and the venv launcher
   points at a uv-managed base Python that can move.
4. Known folders via `SHGetKnownFolderPath` + ctypes: works, follows folder redirection.
5. Pillow ICO: pass `sizes=[...]`; sizes larger than the source image are silently dropped, so
   start from 256 px.
6. Start menu `.lnk` in the per-user Programs folder is all Windows search needs. Uninstalling
   leaves shortcuts and the `%LOCALAPPDATA%` data behind; plan a documented/CLI cleanup.

## 1. Create and read a .lnk with comtypes

`comtypes/shelllink.py` defines `IShellLinkA`, `IShellLinkW` (with `GetPath/GetArguments/
GetWorkingDirectory/GetIconLocation/GetDescription` wrappers returning `str`) and the `ShellLink`
CoClass. `comtypes/persist.py` defines `IPersistFile`. Source:
https://github.com/enthought/comtypes/blob/main/comtypes/shelllink.py

Tested snippet (creates, saves, reloads, reads back):

```python
import sys
from pathlib import Path
from comtypes import CoCreateInstance, persist
from comtypes.shelllink import ShellLink, IShellLinkW


def write_lnk(path: Path, target: str, args: str, workdir: str, icon: str, desc: str) -> None:
    link = CoCreateInstance(ShellLink._reg_clsid_, interface=IShellLinkW)
    link.SetPath(target)
    link.SetArguments(args)
    link.SetWorkingDirectory(workdir)
    link.SetDescription(desc)
    link.SetIconLocation(icon, 0)
    link.QueryInterface(persist.IPersistFile).Save(str(path), True)


def read_lnk(path: Path) -> tuple[str, str, str, tuple[str, int]]:
    link = CoCreateInstance(ShellLink._reg_clsid_, interface=IShellLinkW)
    link.QueryInterface(persist.IPersistFile).Load(str(path), 0)
    # SLGP_RAWPATH (4): the default flag (SHORTPATH) may return 8.3 names
    return (
        link.GetPath(4),
        link.GetArguments(),
        link.GetWorkingDirectory(),
        link.GetIconLocation(),
    )
```

Output of the run: target `...\.venv\Scripts\pythonw.exe`, args `-I -m accessible_line.gui.tray`,
workdir and icon path round-tripped exactly, description round-tripped; file size 2255 bytes.

Notes:
- Call `GetPath(4)` (`SLGP_RAWPATH`) for comparisons; the default `SLGP_SHORTPATH` can return
  8.3-mangled paths.
- COM must be initialised on the calling thread. comtypes does `CoInitializeEx` on import
  (apartment of the importing thread). Run it on a thread that has not been initialised with a
  different model (the Tk thread is fine; the UIA worker thread is not the place).
- `Save(path, True)` overwrites; remember `Path.parent.mkdir`.

## 2. AppUserModelID (System.AppUserModel.ID)

Microsoft's rules (https://learn.microsoft.com/en-us/windows/win32/shell/appids):
- If an app uses an explicit AppUserModelID it must apply the same ID to its processes/windows
  **and** its shortcuts; the shortcut property lets the taskbar match the pinned shortcut with
  the running windows. "Multiple shortcuts ... should use one AppUserModelID for all of the
  shortcuts" (so Start menu and Desktop shortcuts share one ID).
- Process-wide ID: `SetCurrentProcessExplicitAppUserModelID`, "during an application's initial
  startup routine before the application presents any UI". A window-level ID overrides it.
- Without an explicit ID the system uses heuristics; the app cannot read them. An explicit ID
  also overrides the exclusion heuristics (names containing words such as "Setup", "Install",
  "Help", "Support" make a shortcut non-pinnable on older Windows; keep the name
  `accessible-LINE`).
- Format: at most 128 chars, no spaces, `Company.Product[.Sub]`, no version if upgrades should
  share it. Suggested: `AccessibleLine.Tray`.
- Set the property when the shortcut is created.

pystray and the Tk window live in the one tray process, so one process-level ID covers both;
no per-window property store is needed. Confirmed live (2027-01-01, plan/036):
- Without the process ID, a tray the MCP server started got its own button beside the pin, and pinning its
  window pinned the base `pythonw.exe` with no arguments and no ID, which opens nothing.
- With it: one button, and pinning the window makes a full copy of the Start menu link (target, arguments, ID and
  toast activator) in `%APPDATA%\Microsoft\Internet Explorer\Quick Launch\User Pinned\TaskBar`.
- A pystray balloon still shows under an explicit ID that no shortcut carries.

Tested snippet. comtypes ships no `IPropertyStore`/`PROPVARIANT`, so declare them. Note
`InitPropVariantFromString` is an inline header function, not exported from `propsys.dll`
(`AttributeError` when tried); fill the `PROPVARIANT` by hand (VT_LPWSTR = 31, string from
`CoTaskMemAlloc`, freed by `PropVariantClear`).

```python
import ctypes
from ctypes import POINTER, Structure, byref, c_void_p, windll, HRESULT
from ctypes import wintypes as w
from comtypes import GUID, COMMETHOD, IUnknown


class PROPERTYKEY(Structure):
    _fields_ = [("fmtid", GUID), ("pid", w.DWORD)]


class PROPVARIANT(Structure):  # 24 bytes on x64; only the pointer arm is used here
    _fields_ = [
        ("vt", w.USHORT),
        ("r1", w.USHORT),
        ("r2", w.USHORT),
        ("r3", w.USHORT),
        ("pwsz", c_void_p),
        ("pad", c_void_p),
    ]


class IPropertyStore(IUnknown):
    _iid_ = GUID("{886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99}")
    _methods_ = [
        COMMETHOD([], HRESULT, "GetCount", (["out"], POINTER(w.DWORD), "c")),
        COMMETHOD(
            [], HRESULT, "GetAt", (["in"], w.DWORD, "i"), (["out"], POINTER(PROPERTYKEY), "k")
        ),
        COMMETHOD(
            [],
            HRESULT,
            "GetValue",
            (["in"], POINTER(PROPERTYKEY), "key"),
            (["out"], POINTER(PROPVARIANT), "pv"),
        ),
        COMMETHOD(
            [],
            HRESULT,
            "SetValue",
            (["in"], POINTER(PROPERTYKEY), "key"),
            (["in"], POINTER(PROPVARIANT), "pv"),
        ),
        COMMETHOD([], HRESULT, "Commit"),
    ]


PKEY_AppUserModel_ID = PROPERTYKEY(GUID("{9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3}"), 5)


def set_aumid(link, aumid: str) -> None:  # link: IShellLinkW, call BEFORE IPersistFile.Save
    ps = link.QueryInterface(IPropertyStore)
    n = (len(aumid) + 1) * 2
    windll.ole32.CoTaskMemAlloc.restype = c_void_p
    windll.ole32.CoTaskMemAlloc.argtypes = [ctypes.c_size_t]
    buf = windll.ole32.CoTaskMemAlloc(n)
    ctypes.memmove(buf, ctypes.create_unicode_buffer(aumid), n)
    pv = PROPVARIANT()
    pv.vt = 31
    pv.pwsz = buf  # VT_LPWSTR
    try:
        ps.SetValue(byref(PKEY_AppUserModel_ID), byref(pv))
        ps.Commit()
    finally:
        windll.ole32.PropVariantClear(byref(pv))


def get_aumid(link) -> str | None:
    pv = link.QueryInterface(IPropertyStore).GetValue(byref(PKEY_AppUserModel_ID))
    return ctypes.wstring_at(pv.pwsz) if pv.vt == 31 and pv.pwsz else None
```

Run result: after `set_aumid` + `Save`, a freshly loaded `.lnk` returned `(31,
'accessible-LINE.Tray')` (the test ID; use the production ID in the app). The PKEY GUID/pid
(`{9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3}`, 5) is from
https://learn.microsoft.com/en-us/windows/win32/properties/props-system-appusermodel-id.

Process side (tested, returns HRESULT 0 and reads back):

```python
windll.shell32.SetCurrentProcessExplicitAppUserModelID(
    "AccessibleLine.Tray"
)  # before any Tk/pystray UI
```

Recommendation: **do it** (about 40 lines in `gui/shortcut.py`, one call at the top of
`tray.main()`); keep it inside the same try/except as the shortcut sync so a COM failure never
stops the tray. Caveat: the process ID must be set before the first window is created, so call it
before `tk.Tk()` and before pystray starts. Updating the property on an existing shortcut works
the same way (Load, set, Commit, Save).

## 3. Where `sys.executable` lives

| Mode | Python env | pythonw.exe next to python.exe |
|---|---|---|
| `uv run` in a project | `<project>\.venv\Scripts\python.exe` | yes (verified in this repo's `.venv`) |
| `uv tool install` | `%APPDATA%\uv\tools\<tool>\Scripts\python.exe` (checked an existing tool; entry exe copied to `~\.local\bin`) | yes (verified) |
| `uvx` / `uv tool run` | `%LOCALAPPDATA%\uv\cache\environments-v2\<name>-<hash>\Scripts\python.exe` | yes (verified in two existing uvx envs) |

(`uv python dir` = `%APPDATA%\uv\python`; the venv `python.exe` is a launcher whose
`pyvenv.cfg` `home` points there. A uv-managed Python upgrade/removal can break the venv.)

uv docs (https://docs.astral.sh/uv/concepts/tools/, https://docs.astral.sh/uv/concepts/cache/):
- `uv tool install` environments persist until the tool is uninstalled.
- `uvx` environments are cached, disposable; "if a cached environment is removed, uv creates a
  new one". The docs state `uv cache clean` deletes them; `uv cache prune` removes unused
  entries (docs do not say explicitly whether that includes uvx environments; treat as yes).
  Windows cache default `%LOCALAPPDATA%\uv\cache`, overridable by `UV_CACHE_DIR`.
- Consequence: a uvx-based shortcut can dangle after `uv cache clean`; and `uvx` may also pick a
  new env hash after an upgrade. The shortcut then does nothing when clicked, so the
  "update existing shortcuts on every tray start" design only helps once the tray runs
  again (it will, at the next agent session). For `uv run` the `.venv` path is project-local
  (the shortcut then only works while that checkout exists).

Recommendation: target `pythonw.exe` beside `sys.executable` (as `launch.tray_argv` does), args
`-I -m accessible_line.gui.tray`, workdir = config folder. Do not try a stable "shim"
(uv tool's `~\.local\bin\*.exe` are console launchers; they would flash a console). In
README, recommend `uv tool install accessible-line-mcp` for a stable Start menu shortcut;
`uvx` works but the shortcut self-repairs only after the next agent-started tray.

## 4. Known folder paths

Tested (output here was this machine's standard locations; no redirection present, but
`SHGetKnownFolderPath` is the API that honours OneDrive Known Folder Move):

```python
import ctypes
from ctypes import wintypes as w, windll, byref, HRESULT
from comtypes import GUID

FOLDERID_Programs = "{A77F5D77-2E2B-44C3-A6A2-ABA601054A51}"  # per-user Start menu\Programs
FOLDERID_Desktop = "{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}"


def known_folder(guid: str) -> str:
    fn = windll.shell32.SHGetKnownFolderPath
    fn.argtypes = [ctypes.POINTER(GUID), w.DWORD, w.HANDLE, ctypes.POINTER(ctypes.c_wchar_p)]
    fn.restype = HRESULT
    out = ctypes.c_wchar_p()
    g = GUID(guid)
    try:
        fn(byref(g), 0, None, byref(out))
        return out.value
    finally:
        windll.ole32.CoTaskMemFree(out)
```

Results: Programs = `%APPDATA%\Microsoft\Windows\Start Menu\Programs`, Desktop =
`C:\Users\<user>\Desktop` here. Use `FOLDERID_Programs` (current user), not
`FOLDERID_CommonPrograms` (needs admin). Docs:
https://learn.microsoft.com/en-us/windows/win32/api/shlobj_core/nf-shlobj_core-shgetknownfolderpath
(the `os.path.expanduser("~/Desktop")` shortcut is wrong when the Desktop is redirected).

## 5. Pillow ICO

Tested with Pillow 13.0.0 from a 256x256 RGBA image:

```python
sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
im.save(path, format="ICO", sizes=sizes)  # im is 256x256 RGBA
```

- Produced a 15 KB file containing all 7 sizes (re-opened: `info["sizes"]` and `ico.sizes()`
  list all seven; each frame is resized from the source by Pillow).
- Gotcha: **sizes larger than the source image are silently dropped.** A 48 px source with the
  same `sizes` list yielded only 16/24/32/48. Always save from the 256 px render.
- Gotcha: transparency is kept with RGBA; draw at 256 px and let Pillow downscale, or render
  each size separately with `icon.image(n)` and use `append_images` if 16 px looks muddy
  (`append_images` is honoured for ICO only in newer Pillow; the `sizes=` path is simpler).
- The 256 px frame is PNG-compressed inside the ICO (fine on Vista and later).
- Docs: https://pillow.readthedocs.io/en/stable/handbook/image-file-formats.html#ico
- `SetIconLocation(str(ico), 0)` accepts a `.ico` path directly (index 0). Docs:
  https://learn.microsoft.com/en-us/windows/win32/api/shobjidl_core/nf-shobjidl_core-ishelllinkw-seticonlocation
  Keep the `.ico` in a stable location, not in a temp or cache folder; the shortcut holds
  only the path. **Not under `%LOCALAPPDATA%`/`%APPDATA%` written at run time**: a server
  started by a packaged app (the Claude desktop app) gets those folders virtualized per
  package (the file's ACL carries a package SID), Explorer cannot see the file and the
  shortcut shows a blank icon (seen 2026-12-18). The `.ico` therefore ships in the package
  (`gui/app.ico`, made by `scripts/make_icon.py`).

## 6. Start menu search, uninstall

- Windows search indexes `.lnk` files under the per-user Start menu `Programs` folder (and the
  all-users one). Nothing beyond placing `accessible-LINE.lnk` there is required; the file name
  is the displayed/searched name. (General Windows behaviour; not found stated explicitly in
  Learn, so treat as "expected": verify by typing the name in Start once.) Optional: put it
  directly in `Programs`, not a subfolder, so it appears in the app list without drilling down.
- An explicit AppUserModelID on the shortcut is also what Windows uses for toast
  notification attribution of desktop apps (the shortcut in Start menu with the ID); relevant
  to the planned welcome toast, though pystray balloon notifications do not need it.
- `uv tool uninstall`, `uv cache clean`, `pip uninstall` do not know about the `.lnk` files,
  the `.ico` or `shortcuts.json`; all stay behind (a dead shortcut). Suggested: document
  "delete the shortcuts and `%LOCALAPPDATA%\accessible-line`" in the README, and/or add
  a `--remove-shortcuts` flag to the tray module (reuses the same known-folder paths).
