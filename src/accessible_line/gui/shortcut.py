"""Start menu and Desktop shortcuts to the settings app (plan/012, research/windows-shortcut.md).

Users could not find the tray again after quitting it. The first tray the MCP server starts
creates `accessible-LINE.lnk` in the Start menu and on the Desktop; later ones only retarget
the shortcuts that still exist (a deleted one stays deleted). `shortcuts.json` remembers the
version and target: an older tray never retargets a newer tray's shortcuts (the trays'
mutexes are per version, so an old one would run beside the new one).

The target is `pythonw.exe -I -m accessible_line.gui.tray` in this environment: isolated
mode, like `launch.tray_argv`, and never the `Scripts\\*.exe` launcher (which loses `-I`).

The links carry the tray's AppUserModelID and toast activator (plan/025): without them on a
Start menu shortcut, Windows stores the tray's toasts but never shows them, and a click in the
notification center reaches no one (research/winrt-toast.md).
"""

from __future__ import annotations

import ctypes
import functools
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
AUMID = "AccessibleLine.Tray"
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
    link_dirs: list[Path],
    marker_dir: Path,
    version: str,
    target: Target,
    write: Writer,
    toast_id: str = "",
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
            and marker.get("toast") == toast_id  # links from before plan/025 get it once
        ):
            return False  # nothing changed
    written = True
    for folder in link_dirs:
        link = folder / LINK_NAME
        if not first_run and not link.exists():
            continue  # the user deleted it: keep it deleted
        try:
            folder.mkdir(parents=True, exist_ok=True)
            write(link, target)
        except Exception as exc:  # noqa: BLE001 - one folder must not block the other
            written = False
            log.warning("shortcut not written: %s", type(exc).__name__)
    marker_dir.mkdir(parents=True, exist_ok=True)
    # A failed write leaves the toast identity unrecorded, so the next start tries again.
    marker = {"version": version, "target": target.path, "icon": target.icon,
              "toast": toast_id if written else ""}  # fmt: skip
    marker_path.write_text(json.dumps(marker), encoding="utf-8")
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


def write_link(path: Path, target: Target, aumid: str = AUMID) -> None:
    from comtypes import CoCreateInstance, persist
    from comtypes.shelllink import IShellLinkW, ShellLink
    from windows_toasts.register_hkey_aumid import activator_clsid

    link = CoCreateInstance(ShellLink._reg_clsid_, interface=IShellLinkW)
    link.SetPath(target.path)
    link.SetArguments(target.args)
    link.SetWorkingDirectory(target.workdir)
    link.SetDescription("accessible-LINE settings")
    link.SetIconLocation(target.icon, 0)
    _set_toast_identity(link, aumid, activator_clsid(aumid).bytes_le)  # = toast_identity
    link.QueryInterface(persist.IPersistFile).Save(str(path), True)


# System.AppUserModel.ID (5) and .ToastActivatorCLSID (26): research/windows-shortcut.md,
# https://learn.microsoft.com/en-us/windows/win32/properties/props-system-appusermodel-toastactivatorclsid
APPUSERMODEL_FMTID = "{9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3}"
PID_ID, PID_TOAST_ACTIVATOR = 5, 26
VT_LPWSTR, VT_CLSID = 31, 72


@functools.cache
def _property_types() -> tuple[type, type, type]:
    """comtypes ships no IPropertyStore or PROPVARIANT: declared here, only the pointer arm."""
    from ctypes import HRESULT, POINTER, Structure, c_void_p
    from ctypes import wintypes as w

    from comtypes import COMMETHOD, GUID, IUnknown

    class PROPERTYKEY(Structure):
        _fields_ = [("fmtid", GUID), ("pid", w.DWORD)]

    class PROPVARIANT(Structure):  # 24 bytes on x64
        _fields_ = [("vt", w.USHORT), ("r1", w.USHORT), ("r2", w.USHORT), ("r3", w.USHORT),
                    ("ptr", c_void_p), ("pad", c_void_p)]  # fmt: skip

    class IPropertyStore(IUnknown):
        _iid_ = GUID("{886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99}")
        _methods_ = [  # noqa: RUF012 - comtypes reads the list (vtable order)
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

    return PROPERTYKEY, PROPVARIANT, IPropertyStore


def _key(pid: int) -> ctypes.Structure:
    from comtypes import GUID

    return _property_types()[0](GUID(APPUSERMODEL_FMTID), pid)


def _set_toast_identity(link: object, aumid: str, clsid_le: bytes) -> None:
    """Each value lives in CoTaskMem that PropVariantClear frees."""
    from ctypes import byref, c_size_t, c_void_p

    _, PROPVARIANT, IPropertyStore = _property_types()
    alloc = ctypes.WinDLL("ole32").CoTaskMemAlloc  # own function object: no global argtypes
    alloc.restype, alloc.argtypes = c_void_p, [c_size_t]
    store = link.QueryInterface(IPropertyStore)  # type: ignore[attr-defined]
    for pid, vt, data in (
        (PID_ID, VT_LPWSTR, (aumid + "\0").encode("utf-16-le")),
        (PID_TOAST_ACTIVATOR, VT_CLSID, clsid_le),
    ):
        ptr = alloc(len(data))
        if not ptr:
            raise MemoryError("CoTaskMemAlloc")
        value = PROPVARIANT(vt=vt, ptr=ptr)
        ctypes.memmove(ptr, data, len(data))
        try:
            store.SetValue(byref(_key(pid)), byref(value))
        finally:
            ctypes.windll.ole32.PropVariantClear(byref(value))
    store.Commit()


def toast_identity(aumid: str) -> str:
    """What a link must carry for Windows to show `aumid`'s toasts and route their clicks to
    the activator `windows_toasts` registers for it (the CLSID comes from that library)."""
    from windows_toasts.register_hkey_aumid import activator_clsid

    return f"{aumid} {activator_clsid(aumid)}"


def read_toast_identity(path: Path) -> str | None:
    """The identity a link carries, in `toast_identity`'s form; None if it carries none. On a
    thread that initialised COM."""
    import uuid
    from ctypes import byref

    from comtypes import CoCreateInstance, persist
    from comtypes.shelllink import IShellLinkW, ShellLink

    _, _, IPropertyStore = _property_types()
    link = CoCreateInstance(ShellLink._reg_clsid_, interface=IShellLinkW)
    link.QueryInterface(persist.IPersistFile).Load(str(path), 0)
    store = link.QueryInterface(IPropertyStore)
    values = []
    for pid, vt in ((PID_ID, VT_LPWSTR), (PID_TOAST_ACTIVATOR, VT_CLSID)):
        value = store.GetValue(byref(_key(pid)))
        try:
            if value.vt != vt or not value.ptr:
                return None
            if vt == VT_LPWSTR:
                values.append(ctypes.wstring_at(value.ptr))
            else:
                values.append(str(uuid.UUID(bytes_le=ctypes.string_at(value.ptr, 16))))
        finally:
            ctypes.windll.ole32.PropVariantClear(byref(value))
    return " ".join(values)


def start_menu_link(name: str = LINK_NAME) -> Path:
    return known_folder(FOLDERID_PROGRAMS) / name


def sync_default(config_dir: Path, data_dir: Path, version: str) -> bool:
    """The real Start menu and Desktop. Call it on a thread that initialised COM
    (`tray._start_shortcuts`), never the Tk thread."""
    target = make_target(config_dir, ICON_PATH)
    folders = []
    for guid in (FOLDERID_PROGRAMS, FOLDERID_DESKTOP):
        try:
            folders.append(known_folder(guid))
        except OSError as exc:
            log.warning("known folder not found: %s", type(exc).__name__)
    return sync(folders, data_dir, version, target, write_link, toast_identity(AUMID))
