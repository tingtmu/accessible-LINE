"""Minimal Win32 helpers (ctypes). Read-only, except two `hand_back_focus` steps after an
auto_popout jump (AGENTS.md, research/foreground.md): `LiveDesktop.set_foreground`, which may
use the one zero-distance mouse move in `focusback.py`, and `LiveDesktop.place_below`, which
puts LINE's own windows that just jumped back below the window that was above them
(`SetWindowPos` with SWP_NOACTIVATE, plan/018). No cursor moves, no other window changes."""

from __future__ import annotations

import ctypes
import os
from ctypes import wintypes
from dataclasses import dataclass

LINE_EXE = "line.exe"

_user32 = ctypes.WinDLL("user32", use_last_error=True) if os.name == "nt" else None
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True) if os.name == "nt" else None
_version_dll = ctypes.WinDLL("version", use_last_error=True) if os.name == "nt" else None
_dwmapi = ctypes.WinDLL("dwmapi") if os.name == "nt" else None

if _user32 is not None:
    _user32.GetForegroundWindow.restype = wintypes.HWND
    _user32.WindowFromPoint.argtypes = [wintypes.POINT]
    _user32.WindowFromPoint.restype = wintypes.HWND
    _user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    _user32.GetAncestor.restype = wintypes.HWND
    _user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    _user32.SetForegroundWindow.restype = wintypes.BOOL
    _user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
    _user32.GetAsyncKeyState.restype = ctypes.c_short
    _user32.IsWindow.argtypes = [wintypes.HWND]
    _user32.IsWindowVisible.argtypes = [wintypes.HWND]
    _user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    _user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
    _user32.GetWindow.restype = wintypes.HWND
    _user32.IsIconic.argtypes = [wintypes.HWND]
    _user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    _user32.GetWindowLongW.restype = ctypes.c_long
    _user32.SetWindowPos.argtypes = [
        wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        wintypes.UINT,
    ]  # fmt: skip
    _user32.SetWindowPos.restype = wintypes.BOOL
if _kernel32 is not None:
    _kernel32.GetTickCount.restype = wintypes.DWORD
if _kernel32 is not None:  # 64-bit safe: a HANDLE must not go through the default c_int
    _kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _kernel32.OpenProcess.restype = wintypes.HANDLE
    _kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    _kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, wintypes.PDWORD,
    ]  # fmt: skip
    _kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
if _version_dll is not None:
    _version_dll.GetFileVersionInfoSizeW.argtypes = [wintypes.LPCWSTR, wintypes.LPDWORD]
    _version_dll.GetFileVersionInfoSizeW.restype = wintypes.DWORD
    _version_dll.GetFileVersionInfoW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
    ]  # fmt: skip
    _version_dll.GetFileVersionInfoW.restype = wintypes.BOOL
    _version_dll.VerQueryValueW.argtypes = [
        wintypes.LPCVOID, wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(wintypes.UINT),
    ]  # fmt: skip
    _version_dll.VerQueryValueW.restype = wintypes.BOOL

_FIXED_FILE_INFO_SIGNATURE = 0xFEEF04BD

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


class _FixedFileInfo(ctypes.Structure):
    """VS_FIXEDFILEINFO."""

    _fields_ = [
        ("signature", wintypes.DWORD),
        ("struc_version", wintypes.DWORD),
        ("file_version_ms", wintypes.DWORD),
        ("file_version_ls", wintypes.DWORD),
        ("product_version_ms", wintypes.DWORD),
        ("product_version_ls", wintypes.DWORD),
        ("file_flags_mask", wintypes.DWORD),
        ("file_flags", wintypes.DWORD),
        ("file_os", wintypes.DWORD),
        ("file_type", wintypes.DWORD),
        ("file_subtype", wintypes.DWORD),
        ("file_date_ms", wintypes.DWORD),
        ("file_date_ls", wintypes.DWORD),
    ]


@dataclass(frozen=True)
class TopWindow:
    hwnd: int
    pid: int
    class_name: str
    visible: bool
    iconic: bool


def _class_name(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(256)
    _user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def _process_image(pid: int) -> str:
    handle = _kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return ""
    try:
        size = wintypes.DWORD(1024)
        buf = ctypes.create_unicode_buffer(size.value)
        if _kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return buf.value
        return ""
    finally:
        _kernel32.CloseHandle(handle)


def line_top_windows() -> list[TopWindow]:
    """All top-level windows owned by a LINE.exe process (any class)."""
    if _user32 is None:
        return []
    found: list[TopWindow] = []
    image_cache: dict[int, bool] = {}

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def _cb(hwnd, _lparam):
        pid = wintypes.DWORD()
        _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        p = pid.value
        if p not in image_cache:
            image_cache[p] = os.path.basename(_process_image(p)).lower() == LINE_EXE
        if image_cache[p]:
            found.append(
                TopWindow(
                    hwnd=int(hwnd),
                    pid=p,
                    class_name=_class_name(hwnd),
                    visible=bool(_user32.IsWindowVisible(hwnd)),
                    iconic=bool(_user32.IsIconic(hwnd)),
                )
            )
        return True

    _user32.EnumWindows(_cb, 0)
    return found


def file_version(path: str) -> str | None:
    """File version `a.b.c.d` from an executable's version resource (None if unreadable).
    Read-only; the path is never logged (it contains the user name)."""
    if _version_dll is None or not path:
        return None
    try:
        ignored = wintypes.DWORD()
        size = _version_dll.GetFileVersionInfoSizeW(path, ctypes.byref(ignored))
        if not size:
            return None
        buf = ctypes.create_string_buffer(size)
        if not _version_dll.GetFileVersionInfoW(path, 0, size, buf):
            return None
        ptr = ctypes.c_void_p()
        length = wintypes.UINT()
        if not _version_dll.VerQueryValueW(buf, "\\", ctypes.byref(ptr), ctypes.byref(length)):
            return None
        if not ptr.value or length.value < ctypes.sizeof(_FixedFileInfo):
            return None
        info = ctypes.cast(ptr, ctypes.POINTER(_FixedFileInfo)).contents
        if info.signature != _FIXED_FILE_INFO_SIGNATURE:
            return None
        ms, ls = info.file_version_ms, info.file_version_ls
        return f"{ms >> 16}.{ms & 0xFFFF}.{ls >> 16}.{ls & 0xFFFF}"
    except (OSError, ValueError):
        return None


def line_version() -> str | None:
    """File version of the running LINE.exe (e.g. `26.6.0.4004`), or None."""
    if _user32 is None:
        return None
    for w in line_top_windows():
        version = file_version(_process_image(w.pid))
        if version:
            return version
    return None


def foreground_window() -> int:
    return int(_user32.GetForegroundWindow() or 0) if _user32 else 0


def foreground_pid() -> int:
    """Process id owning the foreground window (0 if none)."""
    hwnd = foreground_window()
    if not hwnd:
        return 0
    pid = wintypes.DWORD()
    _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(pid.value)


def cursor_pos() -> tuple[int, int]:
    if _user32 is None:
        return (0, 0)
    pt = wintypes.POINT()
    _user32.GetCursorPos(ctypes.byref(pt))
    return (pt.x, pt.y)


def clipboard_sequence() -> int:
    return int(_user32.GetClipboardSequenceNumber()) if _user32 else 0


def window_pid(hwnd: int) -> int:
    if not hwnd or _user32 is None:
        return 0
    pid = wintypes.DWORD()
    _user32.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid))
    return int(pid.value)


GW_HWNDPREV = 3
GWL_EXSTYLE = -20
WS_EX_TOPMOST = 0x00000008
DWMWA_CLOAKED = 14
# No move, no size, no activation, owner order untouched, and asynchronous: a hung LINE
# thread must not block the worker while it holds the LINE mutex.
_PLACE_FLAGS = 0x0001 | 0x0002 | 0x0010 | 0x0200 | 0x4000
_ABOVE_LIMIT = 200  # top-level windows walked above one window


@dataclass(frozen=True)
class ZWindow:
    """A top-level window in the z-order. `usable`: visible, not minimized, not cloaked."""

    hwnd: int
    pid: int
    topmost: bool
    usable: bool


def _cloaked(hwnd: int) -> bool:
    if _dwmapi is None:
        return False
    value = wintypes.DWORD()
    hr = _dwmapi.DwmGetWindowAttribute(
        wintypes.HWND(hwnd), DWMWA_CLOAKED, ctypes.byref(value), ctypes.sizeof(value)
    )
    return hr == 0 and value.value != 0


def zwindow(hwnd: int) -> ZWindow | None:
    if not hwnd or _user32 is None or not _user32.IsWindow(hwnd):
        return None
    usable = bool(_user32.IsWindowVisible(hwnd)) and not _user32.IsIconic(hwnd)
    return ZWindow(
        hwnd=hwnd,
        pid=window_pid(hwnd),
        topmost=bool(_user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & WS_EX_TOPMOST),
        usable=usable and not _cloaked(hwnd),
    )


class _LastInputInfo(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


GA_ROOT = 2
# Shift, Ctrl, Alt, LWin, RWin, left and right mouse buttons: held, they change what a posted
# key means to LINE (Qt reads modifiers from the real keyboard when LINE is in front), or show
# that the user is mid-drag (an idle test alone passes a held, unmoving button).
_GUARD_KEYS = (0x10, 0x11, 0x12, 0x5B, 0x5C, 0x01, 0x02)


def client_rect(hwnd: int) -> tuple[int, int, int, int]:
    """The window's client area in screen coordinates (all 0 if the window is gone)."""
    rc, pt = wintypes.RECT(), wintypes.POINT(0, 0)
    if (
        _user32 is None
        or not _user32.GetClientRect(wintypes.HWND(hwnd), ctypes.byref(rc))
        or not _user32.ClientToScreen(wintypes.HWND(hwnd), ctypes.byref(pt))
    ):
        return (0, 0, 0, 0)
    return (pt.x, pt.y, pt.x + rc.right, pt.y + rc.bottom)


class LiveDesktop:
    """The user's desktop as `line_ui` sees it (worker thread). See `line_ui.Desktop`."""

    def foreground_window(self) -> int:
        return foreground_window()

    def foreground_pid(self) -> int:
        return foreground_pid()

    def window_pid(self, hwnd: int) -> int:
        return window_pid(hwnd)

    def last_input(self) -> int:
        """`GetLastInputInfo().dwTime`: session-wide, not monotonic (compare with !=)."""
        info = _LastInputInfo(ctypes.sizeof(_LastInputInfo), 0)
        if not _user32.GetLastInputInfo(ctypes.byref(info)):
            raise OSError("GetLastInputInfo failed")
        return int(info.dwTime)

    def tick(self) -> int:
        return int(_kernel32.GetTickCount())

    def keys_down(self) -> bool:
        """Secondary signal only: GetAsyncKeyState returns 0 when it fails (e.g. UIPI)."""
        return any(_user32.GetAsyncKeyState(vk) & 0x8000 for vk in _GUARD_KEYS)

    def root_at(self, screen_x: int, screen_y: int) -> int:
        """Top-level window under a screen point (0 if none)."""
        hwnd = _user32.WindowFromPoint(wintypes.POINT(screen_x, screen_y))
        return int(_user32.GetAncestor(hwnd, GA_ROOT) or 0) if hwnd else 0

    def client_rect(self, hwnd: int) -> tuple[int, int, int, int]:
        return client_rect(hwnd)

    def window_shown(self, hwnd: int) -> bool:
        return bool(_user32.IsWindow(hwnd) and _user32.IsWindowVisible(hwnd))

    def set_foreground(self, hwnd: int) -> bool:
        """Hand the foreground to `hwnd` (`hand_back_focus` only, after an auto_popout jump). A process without a
        console (an MCP server) is refused by the foreground lock: then one zero-distance
        mouse move (`focusback`) and one more try (research/foreground.md)."""
        if _user32.SetForegroundWindow(hwnd):
            return True
        from .focusback import zero_mouse_move

        return zero_mouse_move() and bool(_user32.SetForegroundWindow(hwnd))

    def zwindow(self, hwnd: int) -> ZWindow | None:
        return zwindow(hwnd)

    def windows_above(self, hwnd: int) -> list[ZWindow]:
        """Top-level windows above `hwnd`, nearest first."""
        out: list[ZWindow] = []
        h = _user32.GetWindow(hwnd, GW_HWNDPREV) if hwnd else None
        while h and len(out) < _ABOVE_LIMIT:
            z = zwindow(int(h))
            if z is not None:
                out.append(z)
            h = _user32.GetWindow(h, GW_HWNDPREV)
        return out

    def place_below(self, hwnd: int, after: int) -> bool:
        """Put LINE's `hwnd` right below `after` (`hand_back_focus` only, plan/018)."""
        return bool(_user32.SetWindowPos(hwnd, after, 0, 0, 0, 0, _PLACE_FLAGS))
