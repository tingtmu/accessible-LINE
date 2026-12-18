"""Start menu and Desktop shortcuts to the settings app (plan/012, research/windows-shortcut.md).

Users could not find the tray again after quitting it. The first tray the MCP server starts
creates `accessible-LINE.lnk` in the Start menu and on the Desktop; later ones only retarget
the shortcuts that still exist (a deleted one stays deleted). `shortcuts.json` remembers the
version and target: an older tray never retargets a newer tray's shortcuts (the trays'
mutexes are per version, so an old one would run beside the new one).

The target is `pythonw.exe -I -m accessible_line.gui.tray` in this environment: isolated
mode, like `launch.tray_argv`, and never the `Scripts\\*.exe` launcher (which loses `-I`).
"""

from __future__ import annotations

import ctypes
import json
import logging
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from . import icon
from .launch import tray_argv

log = logging.getLogger("accessible_line.tray")

LINK_NAME = "accessible-LINE.lnk"
MARKER = "shortcuts.json"
# Shipped inside the package, never written at run time: a server started by a packaged app
# (the Claude desktop app) has %LOCALAPPDATA% virtualized, so Explorer cannot see a file
# written there and the shortcuts would show a blank icon.
ICON_PATH = Path(__file__).with_name("app.ico")
ICON_SIZES = [16, 24, 32, 48, 64, 128, 256]
FOLDERID_PROGRAMS = "{A77F5D77-2E2B-44C3-A6A2-ABA601054A51}"  # per-user Start menu\Programs
FOLDERID_DESKTOP = "{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}"


@dataclass(frozen=True)
class Target:
    path: str
    args: str
    workdir: str
    icon: str


Writer = Callable[[Path, Target], None]


def make_target(config_dir: Path, icon_path: Path) -> Target:
    argv = [a for a in tray_argv() if a != "--background"]
    return Target(argv[0], subprocess.list2cmdline(argv[1:]), str(config_dir), str(icon_path))


def version_key(version: str) -> tuple[int, ...]:
    """'2.10.0' > '2.9.1'; anything unparsable sorts lowest."""
    try:
        return tuple(int(p) for p in version.split("."))
    except ValueError:
        return ()


def _read_marker(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def sync(
    link_dirs: list[Path], marker_dir: Path, version: str, target: Target, write: Writer
) -> bool:
    """Create (first run) or retarget the shortcuts. True on the first run (no marker yet).
    Each link is tried on its own (e.g. Controlled Folder Access may block the Desktop) and
    the marker is written anyway, so a failing folder never makes every start a first run."""
    marker_path = marker_dir / MARKER
    marker = _read_marker(marker_path)
    first_run = marker is None
    if marker is not None:
        owner = str(marker.get("target", ""))
        newer = version_key(version) < version_key(str(marker.get("version", "")))
        if newer and owner and Path(owner).exists():
            return False  # a newer tray owns the shortcuts (unless its environment is gone)
        if (
            marker.get("version") == version
            and owner == target.path
            and marker.get("icon") == target.icon
        ):
            return False  # nothing changed
    for folder in link_dirs:
        link = folder / LINK_NAME
        if not first_run and not link.exists():
            continue  # the user deleted it: keep it deleted
        try:
            folder.mkdir(parents=True, exist_ok=True)
            write(link, target)
        except Exception as exc:  # noqa: BLE001 - one folder must not block the other
            log.warning("shortcut not written: %s", type(exc).__name__)
    marker_dir.mkdir(parents=True, exist_ok=True)
    marker_path.write_text(json.dumps({"version": version, "target": target.path, "icon": target.icon}),
                           encoding="utf-8")  # fmt: skip
    return first_run


def write_ico(path: Path) -> None:
    """Draw the shortcut icon. Run by `scripts/make_icon.py` to refresh the packaged
    `app.ico`; a test checks the packaged file still matches the drawing."""
    icon.image(256).save(path, format="ICO", sizes=[(s, s) for s in ICON_SIZES])


# -- Windows ------------------------------------------------------------------------------
def known_folder(guid: str) -> Path:
    """SHGetKnownFolderPath: follows folder redirection (e.g. a OneDrive Desktop)."""
    from comtypes import GUID

    fn = ctypes.windll.shell32.SHGetKnownFolderPath
    fn.argtypes = [ctypes.POINTER(GUID), ctypes.c_uint32, ctypes.c_void_p,
                   ctypes.POINTER(ctypes.c_wchar_p)]  # fmt: skip
    fn.restype = ctypes.HRESULT
    out = ctypes.c_wchar_p()
    try:
        fn(ctypes.byref(GUID(guid)), 0, None, ctypes.byref(out))
        if not out.value:
            raise OSError("known folder unavailable")
        return Path(out.value)
    finally:
        ctypes.windll.ole32.CoTaskMemFree(out)


def write_link(path: Path, target: Target) -> None:
    from comtypes import CoCreateInstance, persist
    from comtypes.shelllink import IShellLinkW, ShellLink

    link = CoCreateInstance(ShellLink._reg_clsid_, interface=IShellLinkW)
    link.SetPath(target.path)
    link.SetArguments(target.args)
    link.SetWorkingDirectory(target.workdir)
    link.SetDescription("accessible-LINE settings")
    link.SetIconLocation(target.icon, 0)
    link.QueryInterface(persist.IPersistFile).Save(str(path), True)


def sync_default(config_dir: Path, data_dir: Path, version: str) -> bool:
    """The real Start menu and Desktop. Call it on a thread that initialised COM
    (`tray._sync_shortcuts`), never the Tk thread."""
    target = make_target(config_dir, ICON_PATH)
    folders = []
    for guid in (FOLDERID_PROGRAMS, FOLDERID_DESKTOP):
        try:
            folders.append(known_folder(guid))
        except OSError as exc:
            log.warning("known folder not found: %s", type(exc).__name__)
    return sync(folders, data_dir, version, target, write_link)
