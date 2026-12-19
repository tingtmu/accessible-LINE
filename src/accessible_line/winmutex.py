"""Named Win32 mutexes shared by the MCP server and the tray (plan/010).

A Win32 mutex is owned by the thread that acquired it: acquire and release on the same thread.
An abandoned mutex (its owner died) counts as acquired. Elsewhere than Windows these are
process-local locks (unit tests on other systems only).
"""

from __future__ import annotations

import ctypes
import functools
import hashlib
import logging
import os
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from ctypes import wintypes
from pathlib import Path

log = logging.getLogger(__name__)
WAIT_OBJECT_0 = 0x0
WAIT_ABANDONED = 0x80
WAIT_TIMEOUT = 0x102

# LINE has one input box per Windows session: every UI call of every process takes this.
LINE_MUTEX = "Local\\accessible-line-ui"

_local_locks: dict[str, threading.Lock] = {}
_local_guard = threading.Lock()


def path_key(path: Path) -> str:
    return hashlib.sha256(str(path.resolve()).lower().encode()).hexdigest()[:12]


def name_for(kind: str, path: Path) -> str:
    """Session-wide name for a lock on `path`, without the version (a tray of another version
    may share the file)."""
    return f"Local\\accessible-line-{kind}-{path_key(path)}"


@functools.cache
def kernel32() -> ctypes.WinDLL:
    """kernel32 with the prototypes of the mutex and event functions we call (shared with
    `gui/single_instance.py`). Read errors with `ctypes.get_last_error()`."""
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    k32.CreateMutexW.restype = wintypes.HANDLE
    k32.OpenMutexW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
    k32.OpenMutexW.restype = wintypes.HANDLE
    k32.ReleaseMutex.argtypes = [wintypes.HANDLE]
    k32.ReleaseMutex.restype = wintypes.BOOL
    k32.CreateEventW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
    k32.CreateEventW.restype = wintypes.HANDLE
    k32.OpenEventW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
    k32.OpenEventW.restype = wintypes.HANDLE
    k32.SetEvent.argtypes = [wintypes.HANDLE]
    k32.SetEvent.restype = wintypes.BOOL
    k32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    k32.WaitForSingleObject.restype = wintypes.DWORD
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    k32.CloseHandle.restype = wintypes.BOOL
    return k32


SYNCHRONIZE = 0x00100000


def exists(name: str) -> bool:
    """True if some process holds a handle to this mutex (does not acquire it)."""
    if os.name != "nt":
        return False
    k32 = kernel32()
    handle = k32.OpenMutexW(SYNCHRONIZE, False, name)
    if not handle:
        return False
    k32.CloseHandle(handle)
    return True


class NamedMutex:
    def __init__(self, name: str) -> None:
        self.name = name
        self._handle: int | None = None
        self._local: threading.Lock | None = None

    def acquire(self, timeout: float) -> bool:
        """True if acquired within `timeout` seconds (0: try once)."""
        if os.name != "nt":
            with _local_guard:
                lock = _local_locks.setdefault(self.name, threading.Lock())
            if lock.acquire(timeout=timeout if timeout > 0 else 0):
                self._local = lock
                return True
            return False
        k32 = kernel32()
        handle = k32.CreateMutexW(None, False, self.name)
        if not handle:
            raise OSError(ctypes.get_last_error(), "CreateMutexW failed")
        rc = k32.WaitForSingleObject(handle, int(timeout * 1000))
        if rc in (WAIT_OBJECT_0, WAIT_ABANDONED):
            self._handle = handle
            return True
        k32.CloseHandle(handle)
        if rc == WAIT_TIMEOUT:
            return False
        raise OSError(ctypes.get_last_error(), "WaitForSingleObject failed")

    def release(self) -> None:
        if self._local is not None:
            self._local.release()
            self._local = None
            return
        if self._handle is not None:
            k32 = kernel32()
            if not k32.ReleaseMutex(self._handle):  # not the owning thread: a bug
                log.warning("ReleaseMutex failed: %s", ctypes.get_last_error())
            k32.CloseHandle(self._handle)
            self._handle = None


@contextmanager
def held(name: str, timeout: float) -> Iterator[bool]:
    """Yield whether the mutex was acquired; release it on exit if it was."""
    m = NamedMutex(name)
    ok = m.acquire(timeout)
    try:
        yield ok
    finally:
        if ok:
            m.release()
