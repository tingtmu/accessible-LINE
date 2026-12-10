"""Minimal read-only Win32 helpers (ctypes). No input, focus or window changes."""

from __future__ import annotations

import ctypes
import os
from ctypes import wintypes
from dataclasses import dataclass

LINE_EXE = "line.exe"

_user32 = ctypes.WinDLL("user32", use_last_error=True) if os.name == "nt" else None
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True) if os.name == "nt" else None

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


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


def line_version() -> str | None:
    """LINE version from the install folder name (…\\LINE\\bin\\<version>\\LINE.exe)."""
    if _user32 is None:
        return None
    for w in line_top_windows():
        path = _process_image(w.pid)
        if path:
            return os.path.basename(os.path.dirname(path)) or None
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
