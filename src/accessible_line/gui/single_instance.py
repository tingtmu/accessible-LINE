"""One tray per config file and version: a named mutex in the session (`Local\\`).

A second start (e.g. from the Start menu) signals a named event instead, and the running
tray opens its settings window."""

from __future__ import annotations

import ctypes
from pathlib import Path

from .. import __version__
from ..winmutex import SYNCHRONIZE, path_key
from ..winmutex import kernel32 as _k32

ERROR_ALREADY_EXISTS = 183


WAIT_OBJECT_0 = 0
INFINITE = 0xFFFFFFFF
EVENT_MODIFY_STATE = 0x0002


def mutex_name(config_path: Path, kind: str = "tray", version: str = __version__) -> str:
    return f"Local\\accessible-line-{kind}-{version}-{path_key(config_path)}"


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
