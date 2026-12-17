"""The one SendInput in this project: a zero-distance mouse move for `hand_back_focus`.

An MCP server runs without a console, and Windows then refuses its `SetForegroundWindow`
(foreground lock). One relative mouse move of 0 x 0 pixels, with no button and no key,
counts as input from this process, after which `SetForegroundWindow` may hand the foreground
back to the user's window. The cursor does not move (verified live, research/foreground.md).
Used only by `winapi.LiveDesktop.set_foreground`, only with `hand_back_focus` (human-only, default on)
(AGENTS.md hard rules).
"""

from __future__ import annotations

import ctypes
import os
from ctypes import wintypes

INPUT_MOUSE = 0
MOUSEEVENTF_MOVE = 0x0001  # relative: dx = dy = 0 moves nothing


class _MouseInput(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _Input(ctypes.Structure):
    class _Union(ctypes.Union):
        # MOUSEINPUT is the largest member of the INPUT union on 32- and 64-bit Windows.
        _fields_ = [("mi", _MouseInput)]

    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _Union)]


def zero_mouse_move() -> bool:
    """Post one 0 x 0 relative mouse move. True if Windows accepted it."""
    if os.name != "nt":
        return False
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(_Input), ctypes.c_int]
    user32.SendInput.restype = wintypes.UINT
    event = _Input(type=INPUT_MOUSE)
    event.mi = _MouseInput(0, 0, 0, MOUSEEVENTF_MOVE, 0, 0)
    return user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(_Input)) == 1
