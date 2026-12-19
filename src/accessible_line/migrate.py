"""One-time move of 2.5.x files into the state root (plan/022, research/msix-appdata.md).

Up to 2.5.x, files lived in `%APPDATA%\\accessible-line` (config) and `%LOCALAPPDATA%\\accessible-line`
(state). A server started by the Claude desktop app had both virtualized, so it kept private
copies under `%LOCALAPPDATA%\\Packages\\<package>\\LocalCache`. On the first 2.6 start:
1. the private copy of config.json is stashed, then every private copy is deleted (inside the
   package they shadow the real files, so this comes first);
2. the real files are copied into the state root (temp file + replace), then removed;
3. the stashed private config becomes the config only if there was no real one (the user's
   decision: the real files win, nothing is merged).
Runs before any store is built, under a session-wide mutex, until it completes (a marker).
Only named files are touched, never a tree, and nothing behind a reparse point. Logs are
best effort: a running 2.5.x tray keeps its tray.log open.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path

from . import paths, winmutex
from .config import Settings, atomic_write, dump

log = logging.getLogger(__name__)
MARKER = "migrated.json"
STASH = ".virtual-config.json"
LOCK_TIMEOUT_S = 30
ROAMING_FILES = ("config.json", "update.json")
LOCAL_FILES = ("scheduled.json", "watches.json", "audit.jsonl", "audit.jsonl.1",
               "audit.jsonl.2", "audit.jsonl.3", "shortcuts.json")  # fmt: skip
LOG_FILES = ("tray.log", "tray.log.1")
# The 2.5.x store mutex held while a file is moved (same name: derived from the path).
STORE_MUTEX = {"scheduled.json": "schedule", "watches.json": "watch", "audit.jsonl": "audit"}
# Never left in two places: a 2.5.x Scheduler or Watcher could act on the old copy.
MOVE_OR_NOTHING = ("scheduled.json", "watches.json")


@dataclass(frozen=True)
class Sources:
    """Legacy folders. Each reparse-point check runs from the file up to its known folder."""

    roaming: Path | None = None  # real %APPDATA%\accessible-line
    local: Path | None = None  # real %LOCALAPPDATA%\accessible-line
    virtual_roaming: Path | None = None
    virtual_local: Path | None = None
    roaming_base: Path | None = None  # %APPDATA%
    local_base: Path | None = None  # %LOCALAPPDATA% (also above the package folder)


@dataclass(frozen=True)
class Outcome:
    moved: int = 0
    deleted: int = 0
    kept: int = 0  # could not be moved or deleted (in use, unsafe): retried next start


def default_sources() -> Sources:
    roaming = paths.known_folder(paths.FOLDERID_ROAMING_APPDATA)
    local = paths.known_folder(paths.FOLDERID_LOCAL_APPDATA)
    cache = local / "Packages" / paths.CLAUDE_PACKAGE / "LocalCache" if local else None
    return Sources(
        roaming=roaming / paths.LEGACY_NAME if roaming else None,
        local=local / paths.LEGACY_NAME if local else None,
        virtual_roaming=cache / "Roaming" / paths.LEGACY_NAME if cache else None,
        virtual_local=cache / "Local" / paths.LEGACY_NAME if cache else None,
        roaming_base=roaming,
        local_base=local,
    )


def legacy_present(root: Path, src: Sources) -> bool:
    """A legacy config with settings in it changed after the migration: an older server
    still runs for some agent. A default one (a 2.5.x server just recreated it) is ignored."""
    try:
        done = (root / MARKER).stat().st_mtime
    except OSError:
        return False
    for folder in (src.roaming, src.virtual_roaming):
        if folder is None:
            continue
        path = folder / "config.json"
        try:
            if path.stat().st_mtime > done and not _is_default(path):
                return True
        except OSError:
            continue
    return False


def run() -> Outcome | None:
    """The real migration, for server and tray start-up. None when overridden or done."""
    if paths.overridden():
        return None
    try:
        outcome = migrate(paths.root(), default_sources())
        if outcome is not None and (outcome.moved or outcome.deleted):
            from .audit import AuditLog

            AuditLog().record("state_migrated", moved=outcome.moved, deleted=outcome.deleted)
    except Exception as exc:  # noqa: BLE001 - never stop a start; the old files stay
        log.warning("migration failed: %s", type(exc).__name__)
        return None
    return outcome


def migrate(root: Path, src: Sources) -> Outcome | None:
    if (root / MARKER).exists():
        return None
    with winmutex.held(winmutex.name_for("migrate", root), LOCK_TIMEOUT_S) as ok:
        if not ok or (root / MARKER).exists():
            return None
        outcome = _migrate(root, src)
        if outcome.kept == 0:
            data = {"moved": outcome.moved, "deleted": outcome.deleted}
            (root / MARKER).write_text(json.dumps(data), encoding="utf-8")
        log.info("migration: moved %d, deleted %d, kept %d",
                 outcome.moved, outcome.deleted, outcome.kept)  # fmt: skip
        return outcome


def _migrate(root: Path, src: Sources) -> Outcome:
    state = root / paths.STATE_NAME
    state.mkdir(parents=True, exist_ok=True)
    stash = root / STASH
    virtual = _read(src.virtual_roaming, "config.json", src.local_base)
    if virtual is not None:
        atomic_write(stash, virtual)  # survives a crash between the delete and the use
    d1, k1 = _delete_all(src.virtual_roaming, ROAMING_FILES, src.local_base)
    d2, k2 = _delete_all(src.virtual_local, LOCAL_FILES + LOG_FILES, src.local_base)
    m1 = m2 = k3 = k4 = 0
    # While a private copy remains, the real path shows it (merged view): wait for a rerun.
    if k1 == 0:
        real_config = src.roaming is not None and (src.roaming / "config.json").exists()
        m1, k3 = _move_all(src.roaming, ROAMING_FILES, root, src.roaming_base)
        if stash.exists():
            if not real_config and _replaceable(root / "config.json"):
                os.replace(stash, root / "config.json")
                m1 += 1
            else:
                stash.unlink()
    if k2 == 0:
        m2, k4 = _move_all(src.local, LOCAL_FILES, state, src.local_base)
        _move_all(src.local, LOG_FILES, state, src.local_base)  # best effort, not counted
    return Outcome(moved=m1 + m2, deleted=d1 + d2, kept=k1 + k2 + k3 + k4)


def _is_default(path: Path) -> bool:
    """A config.json with nothing in it but the defaults (ConfigStore.load writes one)."""
    try:
        return json.loads(path.read_bytes()) == dump(Settings.model_validate({}))
    except (OSError, ValueError):
        return False


def _replaceable(target: Path) -> bool:
    """The target is missing, or a default config written before the migration completed."""
    return not target.exists() or (target.name == "config.json" and _is_default(target))


def _safe(path: Path, base: Path | None) -> bool:
    """`base` is an ancestor and no component below it (down to `path`) is a reparse point."""
    if base is None or base not in path.parents:
        return False
    for p in (path, *path.parents):
        if p == base:
            return True
        try:
            st = os.lstat(p)
        except FileNotFoundError:
            continue
        except OSError:
            return False
        if getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            return False
        if stat.S_ISLNK(st.st_mode):
            return False
    return False


def _read(folder: Path | None, name: str, base: Path | None) -> bytes | None:
    if folder is None or not _safe(folder / name, base):
        return None
    try:
        data = (folder / name).read_bytes()
        json.loads(data)
    except (OSError, ValueError):
        return None
    return data


def _delete_all(folder: Path | None, names: tuple[str, ...], base: Path | None) -> tuple[int, int]:
    done = kept = 0
    if folder is None:
        return 0, 0
    for name in names:
        path = folder / name
        if not path.exists():
            continue
        if not _safe(path, base):
            kept += 1
            continue
        try:
            path.unlink()
            done += 1
        except OSError as exc:
            log.warning("could not delete a legacy file: %s", type(exc).__name__)
            if name not in LOG_FILES:
                kept += 1
    return done, kept


def _move_all(
    folder: Path | None, names: tuple[str, ...], dest: Path, base: Path | None
) -> tuple[int, int]:
    done = kept = 0
    if folder is None:
        return 0, 0
    for name in names:
        path = folder / name
        if not path.exists() or not _replaceable(dest / name):
            continue  # nothing to move, or the state root's file wins
        if not _safe(path, base):
            kept += 1
            continue
        kind = STORE_MUTEX.get(name)
        try:
            if kind is None:
                _move(path, dest / name)
            else:
                with winmutex.held(winmutex.name_for(kind, path), LOCK_TIMEOUT_S) as ok:
                    if not ok:
                        raise TimeoutError("store lock")
                    _move(path, dest / name)
            done += 1
        except OSError as exc:
            log.warning("could not move a legacy file: %s", type(exc).__name__)
            kept += 1
    return done, kept


def _move(src: Path, dest: Path) -> None:
    """Copy to a temp file next to `dest`, replace `dest`, then remove `src`. If `src` cannot
    be removed, a config or log copy stays (harmless); a schedule or watch copy is undone."""
    tmp = dest.with_name(f".{dest.name}.migrating")
    shutil.copy2(src, tmp)
    os.replace(tmp, dest)
    try:
        src.unlink()
    except OSError:
        if src.name in MOVE_OR_NOTHING:
            dest.unlink()
            raise
        log.warning("a legacy file stays behind (in use)")
