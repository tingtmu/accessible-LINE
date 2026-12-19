"""Where accessible-LINE keeps its files (plan/022, research/msix-appdata.md).

Everything lives under one state root, `%USERPROFILE%\\.accessible-line\\`, so every agent
host sees the same files. `%APPDATA%` and `%LOCALAPPDATA%` are not used: a server started by a
packaged app (the Claude desktop app) has both virtualized, so it would read and write its own
private copies. The profile folder comes from Windows, not from the agent-influenced
`USERPROFILE` env. `ACCESSIBLE_LINE_CONFIG` and `ACCESSIBLE_LINE_AUDIT` are the only overrides
(tests, smoke runs).
"""

from __future__ import annotations

import ctypes
import os
import uuid
from pathlib import Path

ENV_CONFIG = "ACCESSIBLE_LINE_CONFIG"
ENV_AUDIT = "ACCESSIBLE_LINE_AUDIT"
ROOT_NAME = ".accessible-line"
STATE_NAME = "state"  # scheduled.json, watches.json, audit.jsonl, tray.log, shortcuts.json
LEGACY_NAME = "accessible-line"  # the folder name under %APPDATA% / %LOCALAPPDATA% up to 2.5.x
# The Claude desktop app's package family: its servers' %APPDATA% copies live in LocalCache.
CLAUDE_PACKAGE = "Claude_pzs8sxrjxfjjc"

FOLDERID_PROFILE = "{5E6C858F-0E22-4760-9AFE-EA3317B67173}"
FOLDERID_ROAMING_APPDATA = "{3EB685DB-65F9-4CF6-A03A-E3EF65729F3D}"
FOLDERID_LOCAL_APPDATA = "{F1B32785-6FBA-4FCF-9D55-7B8E7F157091}"


def known_folder(guid: str) -> Path | None:
    """SHGetKnownFolderPath (follows folder redirection), or None if unavailable."""
    if os.name != "nt":
        return None
    raw = (ctypes.c_byte * 16).from_buffer_copy(uuid.UUID(guid).bytes_le)
    out = ctypes.c_wchar_p()
    shell32 = ctypes.windll.shell32
    shell32.SHGetKnownFolderPath.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p,
                                             ctypes.POINTER(ctypes.c_wchar_p)]  # fmt: skip
    shell32.SHGetKnownFolderPath.restype = ctypes.HRESULT
    try:
        shell32.SHGetKnownFolderPath(ctypes.byref(raw), 0, None, ctypes.byref(out))
        return Path(out.value) if out.value else None
    except OSError:
        return None
    finally:
        ctypes.windll.ole32.CoTaskMemFree(out)


def profile() -> Path:
    """From Windows only: falling back to the USERPROFILE env could split the state again."""
    if os.name != "nt":
        return Path.home()
    found = known_folder(FOLDERID_PROFILE)
    if found is None:
        raise OSError("profile folder unavailable")
    return found


def root() -> Path:
    return profile() / ROOT_NAME


def state_dir() -> Path:
    return root() / STATE_NAME


def overridden() -> bool:
    """A test or smoke run points the config elsewhere: never migrate or touch the real files.
    (An audit-only override still uses the real config, so it still migrates.)"""
    return bool(os.environ.get(ENV_CONFIG))


def display(path: Path) -> str:
    """A path for agents without the username: relative to the state root, else only its name."""
    try:
        rel = path.relative_to(root())
    except ValueError:
        return "<custom>\\" + path.name
    return "%USERPROFILE%\\" + str(Path(ROOT_NAME) / rel)
