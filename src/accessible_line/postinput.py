"""Posted window messages to LINE's own top-level window (the only input we ever produce).

Hard rule (AGENTS.md): no SendInput / keybd_event / mouse_event, no real cursor movement, no
focus or foreground change, no clipboard. PostMessage only puts messages in LINE's queue, so
the user's keyboard, mouse and foreground window are untouched. Verified live in
research/m2-send-options.md. Callers pass only HWNDs owned by LINE.exe.
"""

from __future__ import annotations

import ctypes
import os
import time
from ctypes import wintypes
from typing import Protocol

WM_KEYDOWN, WM_KEYUP, WM_CHAR = 0x0100, 0x0101, 0x0102
WM_MOUSEMOVE, WM_LBUTTONDOWN, WM_LBUTTONUP, MK_LBUTTON = 0x0200, 0x0201, 0x0202, 0x0001
WM_MOUSEWHEEL, WHEEL_DELTA = 0x020A, 120
VK_RETURN, VK_BACK, VK_END, VK_ESCAPE = 0x0D, 0x08, 0x23, 0x1B
# lParam: repeat count 1 + scan code; key-up adds the previous-state and transition bits.
_RETURN_DOWN, _RETURN_UP = 0x001C0001, 0xC01C0001
_BACK_DOWN, _BACK_UP = 0x000E0001, 0xC00E0001
_END_DOWN, _END_UP = 0x014F0001, 0xC14F0001  # extended key
_ESC_DOWN, _ESC_UP = 0x00010001, 0xC0010001


class Poster(Protocol):
    def click(self, hwnd: int, screen_x: int, screen_y: int, step: float = 0) -> None: ...

    def chars(self, hwnd: int, text: str) -> None: ...

    def enter(self, hwnd: int) -> None: ...

    def end(self, hwnd: int) -> None: ...

    def escape(self, hwnd: int) -> None: ...

    def backspace(self, hwnd: int, count: int) -> None: ...

    def wheel(self, hwnd: int, screen_x: int, screen_y: int, notches: int) -> None: ...


def utf16_units(text: str) -> list[int]:
    data = text.encode("utf-16-le", "surrogatepass")
    return [int.from_bytes(data[i : i + 2], "little") for i in range(0, len(data), 2)]


class LivePoster:
    def __init__(self) -> None:
        if os.name != "nt":
            raise OSError("PostMessage is Windows only")
        self._u32 = ctypes.WinDLL("user32", use_last_error=True)
        self._u32.PostMessageW.argtypes = [
            wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
        ]  # fmt: skip
        self._u32.PostMessageW.restype = wintypes.BOOL

    def _post(self, hwnd: int, msg: int, wparam: int, lparam: int) -> None:
        if not self._u32.PostMessageW(hwnd, msg, wparam, lparam):
            # e.g. UIPI (LINE running elevated), a closed window or a full message queue.
            raise OSError("PostMessage failed")

    def click(self, hwnd: int, screen_x: int, screen_y: int, step: float = 0) -> None:
        """`step`: seconds between move, press and release. LINE's text boxes need none, its search
        buttons ignore a click without (research/search-and-capture.md)."""
        pt = wintypes.POINT(screen_x, screen_y)
        if not self._u32.ScreenToClient(wintypes.HWND(hwnd), ctypes.byref(pt)):
            raise OSError("ScreenToClient failed")
        rc = wintypes.RECT()
        self._u32.GetClientRect(wintypes.HWND(hwnd), ctypes.byref(rc))
        if not (0 <= pt.x < rc.right and 0 <= pt.y < rc.bottom):
            raise OSError("click point outside LINE's client area")  # e.g. DPI mismatch
        lparam = ((pt.y & 0xFFFF) << 16) | (pt.x & 0xFFFF)
        self._post(hwnd, WM_MOUSEMOVE, 0, lparam)
        time.sleep(step)
        self._post(hwnd, WM_LBUTTONDOWN, MK_LBUTTON, lparam)
        time.sleep(step)
        self._post(hwnd, WM_LBUTTONUP, 0, lparam)

    def wheel(self, hwnd: int, screen_x: int, screen_y: int, notches: int) -> None:
        """Scroll at a screen point: one WM_MOUSEWHEEL per notch (Qt clamps one message to one
        page), positive = up. lParam holds screen coordinates; Qt maps them itself and never
        reads the real cursor (research/line-behaviors.md). No MK_* flags."""
        rc = wintypes.RECT()
        if not self._u32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(rc)):
            raise OSError("GetWindowRect failed")
        if not (rc.left <= screen_x < rc.right and rc.top <= screen_y < rc.bottom):
            raise OSError("wheel point outside LINE's window")
        delta = (WHEEL_DELTA if notches > 0 else -WHEEL_DELTA) & 0xFFFF
        lparam = ((screen_y & 0xFFFF) << 16) | (screen_x & 0xFFFF)
        for _ in range(abs(notches)):
            self._post(hwnd, WM_MOUSEWHEEL, delta << 16, lparam)

    def chars(self, hwnd: int, text: str) -> None:
        for unit in utf16_units(text):
            self._post(hwnd, WM_CHAR, unit, 1)

    def enter(self, hwnd: int) -> None:
        self._post(hwnd, WM_KEYDOWN, VK_RETURN, _RETURN_DOWN)
        self._post(hwnd, WM_CHAR, VK_RETURN, _RETURN_DOWN)
        self._post(hwnd, WM_KEYUP, VK_RETURN, _RETURN_UP)

    def end(self, hwnd: int) -> None:
        self._post(hwnd, WM_KEYDOWN, VK_END, _END_DOWN)
        self._post(hwnd, WM_KEYUP, VK_END, _END_UP)

    def escape(self, hwnd: int) -> None:
        """Closes an open search bar. Without one it closes a popped-out window: check first."""
        self._post(hwnd, WM_KEYDOWN, VK_ESCAPE, _ESC_DOWN)
        self._post(hwnd, WM_KEYUP, VK_ESCAPE, _ESC_UP)

    def backspace(self, hwnd: int, count: int) -> None:
        for _ in range(count):
            self._post(hwnd, WM_KEYDOWN, VK_BACK, _BACK_DOWN)
            self._post(hwnd, WM_CHAR, VK_BACK, _BACK_DOWN)
            self._post(hwnd, WM_KEYUP, VK_BACK, _BACK_UP)
