"""Start the tray app from the MCP server (plan/006 step 2).

Safety (adversarial review C2): the MCP server's working directory is the agent's project,
which may hold a planted `accessible_line/`, `pystray.py` or `PIL/`. The tray can clear
`agent_changes_to_review`, so it must never import from there: run the interpreter next to
`sys.executable` in isolated mode (`-I`: no current directory, PYTHONPATH or user site on
sys.path), from the config folder, with no inherited stdio (the MCP stdio pipe stays ours).
The tray exits by itself if one already runs (single_instance).
"""

from __future__ import annotations

import logging
import os
import subprocess
import sys
from pathlib import Path

log = logging.getLogger(__name__)

DETACHED_PROCESS = 0x00000008
CREATE_NEW_PROCESS_GROUP = 0x00000200
CREATE_BREAKAWAY_FROM_JOB = 0x01000000


def tray_argv(exe: Path | None = None) -> list[str]:
    """`exe`: another environment's pythonw.exe (a tray restarting as a new version)."""
    exe = exe or Path(sys.executable).with_name("pythonw.exe")
    return [str(exe), "-I", "-m", "accessible_line.gui.tray", "--background"]


def spawn_tray(config_dir: Path, exe: Path | None = None, extra: tuple[str, ...] = ()) -> bool:
    """Start the tray detached; never wait on it. False (logged) if it could not start."""
    if os.name != "nt":
        return False
    argv = tray_argv(exe) + list(extra)
    if not Path(argv[0]).is_file():
        log.warning("tray not started: pythonw.exe not found")
        return False
    config_dir.mkdir(parents=True, exist_ok=True)
    base = DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    # Breakaway keeps the tray alive when the agent's job object ends; a job that forbids
    # it makes CreateProcess fail, so retry without.
    for flags in (base | CREATE_BREAKAWAY_FROM_JOB, base):
        try:
            subprocess.Popen(  # noqa: S603 - argv built above, no shell
                argv,
                cwd=config_dir,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                close_fds=True,
                creationflags=flags,
            )
            return True
        except OSError as exc:
            last = exc
    log.warning("tray not started: %s", type(last).__name__)
    return False
