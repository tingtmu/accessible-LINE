"""One tray per config file and version: a named mutex in the session (`Local\\`).

A second start (e.g. from the Start menu) signals a named event instead, and the running
tray opens its settings window."""

from __future__ import annotations

import ctypes
import hashlib
from ctypes import wintypes
from pathlib import Path

from .. import __version__

ERROR_ALREADY_EXISTS = 183


WAIT_OBJECT_0 = 0
INFINITE = 0xFFFFFFFF
EVENT_MODIFY_STATE = 0x0002
SYNCHRONIZE = 0x00100000


def mutex_name(config_path: Path, kind: str = "tray", version: str = __version__) -> str:
    key = hashlib.sha256(str(config_path.resolve()).lower().encode()).hexdigest()[:12]
    return f"Local\\accessible-line-{kind}-{version}-{key}"


def _k32() -> ctypes.WinDLL:
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    k32.CreateMutexW.restype = wintypes.HANDLE
    k32.CreateEventW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
    k32.CreateEventW.restype = wintypes.HANDLE
    k32.OpenEventW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
    k32.OpenEventW.restype = wintypes.HANDLE
    k32.OpenMutexW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
    k32.OpenMutexW.restype = wintypes.HANDLE
    k32.SetEvent.argtypes = [wintypes.HANDLE]
    k32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    k32.WaitForSingleObject.restype = wintypes.DWORD
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    return k32


def acquire(config_path: Path) -> int | None:
    """The mutex handle (keep it for the process lifetime), or None if another tray for
    this config file already runs."""
    k32 = _k32()
    handle = k32.CreateMutexW(None, False, mutex_name(config_path))
    if not handle:
        raise OSError(ctypes.get_last_error(), "CreateMutexW failed")
    if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
        k32.CloseHandle(handle)
        return None
    return handle


def open_event(config_path: Path) -> int:
    """The auto-reset event a second start sets to ask this tray to open its window."""
    handle = _k32().CreateEventW(None, False, False, mutex_name(config_path, "open"))
    if not handle:
        raise OSError(ctypes.get_last_error(), "CreateEventW failed")
    return handle


def wait(handle: int) -> bool:
    return _k32().WaitForSingleObject(handle, INFINITE) == WAIT_OBJECT_0


def signal_open(config_path: Path) -> bool:
    """Ask the running tray to open its window. False if it could not be reached."""
    k32 = _k32()
    handle = k32.OpenEventW(EVENT_MODIFY_STATE, False, mutex_name(config_path, "open"))
    if not handle:
        return False
    try:
        return bool(k32.SetEvent(handle))
    finally:
        k32.CloseHandle(handle)


def running(config_path: Path, version: str) -> bool:
    """True if a tray of `version` for this config file runs (its mutex exists)."""
    k32 = _k32()
    handle = k32.OpenMutexW(SYNCHRONIZE, False, mutex_name(config_path, version=version))
    if not handle:
        return False
    k32.CloseHandle(handle)
    return True
