"""Update check and one-click update for the tray (plan/014, research/self-update.md).

- Check: one HTTPS GET to PyPI's JSON API at tray start, at most once a day, opt-out in
  `update.json` (next to config.json; never in config.json: `Settings` forbids unknown keys,
  so a new key would break every older server still running after an update).
- Update: only a `uvx` install is updated automatically. uv builds the new version into a
  new environment and leaves the one in use alone, so nothing locked is touched. Every other
  install (uv tool, dev clone, pip) gets the command to run with the agents closed: an
  in-place upgrade under loaded `.pyd` files can leave a half-replaced environment.
- Safety (like launch.py): the tray's environment comes from the MCP server, which an agent
  may influence. uv is only uv's standalone install in the user's profile (found through the
  Windows known-folder API, never PATH, `$UV` or env vars); it runs with `--no-config`,
  `--cache-dir` = the cache this tray runs from (so a later plain `uvx` finds the new env),
  an allowlisted environment and `cwd` = the config folder, and every version that reaches
  argv matches VERSION_RE.

No Tk here: the tray calls these from a worker thread and posts results to its queue.
"""

from __future__ import annotations

import enum
import json
import logging
import os
import re
import subprocess
import sys
import time
import tomllib
import urllib.request
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path

from pydantic import BaseModel, ConfigDict, ValidationError

from .. import __version__
from ..config import atomic_write
from .shortcut import version_key

log = logging.getLogger("accessible_line.tray")

PACKAGE = "accessible-line-mcp"
PYPI_URL = f"https://pypi.org/pypi/{PACKAGE}/json"
STATE_FILE = "update.json"
CHECK_EVERY_S = 24 * 3600
HTTP_TIMEOUT_S = 5
MAX_RESPONSE = 4_000_000
VERSION_RE = re.compile(r"\d+(?:\.\d+){1,3}")
CREATE_NO_WINDOW = 0x08000000
# What uv may see from the tray's environment: Windows basics and proxies. Never UV_*,
# PIP_*, SSL_CERT_*, PYTHON* (index, config, cache or interpreter redirection).
ENV_KEEP = (
    "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PATHEXT", "USERPROFILE",
    "HOMEDRIVE", "HOMEPATH", "APPDATA", "LOCALAPPDATA", "PROGRAMDATA", "TEMP", "TMP",
    "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY",
    "http_proxy", "https_proxy", "all_proxy", "no_proxy",
)  # fmt: skip
FOLDERID_PROFILE = "{5E6C858F-0E22-4760-9AFE-EA3317B67173}"
# Printed by the new environment's own python: its prefix and the version its tray uses in
# its single-instance mutex (`accessible_line.__version__`, not the dist metadata).
_PROBE = "import sys,json,accessible_line as a;print(json.dumps([sys.prefix, a.__version__]))"


class Mode(enum.StrEnum):
    UVX = "uvx"  # automatic update
    TOOL = "tool"  # `uv tool install`, unpinned
    TOOL_PINNED = "tool_pinned"
    DEV = "dev"  # editable install (a clone)
    OTHER = "other"


class UpdateState(BaseModel):
    model_config = ConfigDict(extra="ignore")

    check: bool = True
    last_check: float | None = None  # None: never checked
    latest: str | None = None


def state_path(config_dir: Path) -> Path:
    return config_dir / STATE_FILE


def load_state(config_dir: Path) -> UpdateState:
    try:
        return UpdateState.model_validate_json(state_path(config_dir).read_bytes())
    except (OSError, ValidationError):
        return UpdateState()  # missing or corrupt: defaults (check on)


def save_state(config_dir: Path, state: UpdateState) -> None:
    config_dir.mkdir(parents=True, exist_ok=True)
    atomic_write(state_path(config_dir), state.model_dump_json().encode())


def due(state: UpdateState, now: float) -> bool:
    """Check at most once a day; a clock set back counts as due."""
    if not state.check:
        return False
    return state.last_check is None or not (0 <= now - state.last_check < CHECK_EVERY_S)


def valid_version(v: object) -> str | None:
    return v if isinstance(v, str) and VERSION_RE.fullmatch(v) else None


def newer(latest: str | None, current: str = __version__) -> bool:
    return valid_version(latest) is not None and version_key(latest) > version_key(current)


# -- PyPI --------------------------------------------------------------------------------
class _Info(BaseModel):
    version: str
    yanked: bool = False


class _Release(BaseModel):
    info: _Info


def parse_pypi(body: bytes) -> str | None:
    """The latest stable, not yanked version from PyPI's JSON, or None."""
    try:
        info = _Release.model_validate_json(body).info
    except ValidationError:
        return None
    return None if info.yanked else valid_version(info.version)


def fetch_latest(opener: Callable[..., object] = urllib.request.urlopen) -> str | None:
    """One GET; no data about the user is sent (generic User-Agent). None on any error."""
    req = urllib.request.Request(PYPI_URL, headers={"User-Agent": f"{PACKAGE}/{__version__}"})
    try:
        with opener(req, timeout=HTTP_TIMEOUT_S) as resp:  # type: ignore[attr-defined]
            return parse_pypi(resp.read(MAX_RESPONSE))
    except Exception as exc:  # noqa: BLE001 - offline, proxy, TLS: just no update shown
        log.info("update check failed: %s", type(exc).__name__)
        return None


def check(config_dir: Path, now: float | None = None, fetch=fetch_latest) -> str | None:
    """At tray start: fetch if due, remember the answer. The newer version, or None."""
    state = load_state(config_dir)
    now = time.time() if now is None else now
    if due(state, now):
        latest = fetch()
        # Re-read: the user may have unticked "check" during the fetch; keep their choice.
        state = load_state(config_dir)
        state = state.model_copy(update={"last_check": now, "latest": latest or state.latest})
        try:
            save_state(config_dir, state)
        except OSError as exc:
            log.info("update state not saved: %s", type(exc).__name__)
    return state.latest if state.check and newer(state.latest) else None


# -- install mode and uv -----------------------------------------------------------------
def _editable() -> bool:
    try:
        text = metadata.distribution(PACKAGE).read_text("direct_url.json")
    except metadata.PackageNotFoundError:
        return False
    try:
        return bool(json.loads(text or "{}").get("dir_info", {}).get("editable"))
    except ValueError:
        return False


def install_mode(prefix: Path | None = None, editable: bool | None = None) -> Mode:
    prefix = Path(sys.prefix) if prefix is None else prefix
    if _editable() if editable is None else editable:
        return Mode.DEV
    receipt = prefix / "uv-receipt.toml"
    if receipt.is_file():
        return Mode.TOOL_PINNED if _pinned(receipt) else Mode.TOOL
    if "archive-v0" in (p.lower() for p in prefix.parts):
        return Mode.UVX
    return Mode.OTHER


def _pinned(receipt: Path) -> bool:
    try:
        reqs = tomllib.loads(receipt.read_text(encoding="utf-8"))["tool"]["requirements"]
    except (OSError, ValueError, KeyError, TypeError):
        return True  # unknown receipt: do not suggest a plain upgrade
    return any(r.get("name") == PACKAGE and r.get("specifier") for r in reqs)


def _profile() -> Path | None:
    """The user's profile folder from Windows itself (USERPROFILE is agent-influenced env)."""
    if os.name != "nt":
        return None
    import ctypes

    guid = (ctypes.c_byte * 16).from_buffer_copy(uuid.UUID(FOLDERID_PROFILE).bytes_le)
    out = ctypes.c_wchar_p()
    shell32 = ctypes.windll.shell32
    shell32.SHGetKnownFolderPath.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p,
                                             ctypes.POINTER(ctypes.c_wchar_p)]  # fmt: skip
    shell32.SHGetKnownFolderPath.restype = ctypes.HRESULT
    try:
        shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(out))
        return Path(out.value) if out.value else None
    except OSError:
        return None
    finally:
        ctypes.windll.ole32.CoTaskMemFree(out)


def find_uv(profile: Path | None = None) -> Path | None:
    """uv's standalone install (`~\\.local\\bin\\uv.exe`) or None. PATH, `$UV` and the
    UV_INSTALL_DIR / XDG variables are ignored: all come from an agent-influenced env.
    Without it the user gets the command to run instead."""
    profile = _profile() if profile is None else profile
    if profile is None:
        return None
    exe = profile / ".local" / "bin" / "uv.exe"
    return exe if exe.is_file() else None


def uv_env(env: Mapping[str, str] | None = None) -> dict[str, str]:
    env = os.environ if env is None else env
    out = {k: env[k] for k in ENV_KEEP if k in env}
    root = env.get("SYSTEMROOT", r"C:\Windows")
    out["PATH"] = os.pathsep.join([str(Path(root) / "System32"), root])
    return out


def cache_root(prefix: Path | None = None) -> Path | None:
    """The uv cache a uvx environment lives in (the parent of `archive-v0`)."""
    prefix = Path(sys.prefix) if prefix is None else prefix
    parts = [p.lower() for p in prefix.parts]
    if "archive-v0" not in parts:
        return None
    return Path(*prefix.parts[: parts.index("archive-v0")])


def manual_command(mode: Mode, version: str) -> str | None:
    """What the user runs themselves (agents and tray closed) when we do not update. None
    for uvx: restarting the agents is enough (uvx resolves the newest version)."""
    v = valid_version(version) or ""
    return {
        Mode.UVX: None,
        Mode.TOOL: f"uv tool upgrade {PACKAGE}",
        Mode.TOOL_PINNED: f"uv tool install {PACKAGE}=={v}",
        Mode.DEV: "git pull && uv sync",
        Mode.OTHER: f"pip install -U {PACKAGE}",
    }[mode]


# -- the uvx update ----------------------------------------------------------------------
@dataclass(frozen=True)
class Built:
    pythonw: Path
    version: str


Runner = Callable[..., subprocess.CompletedProcess]


def build_uvx_env(uv: Path, version: str, config_dir: Path, cache: Path,
                  run: Runner = subprocess.run,
                  env: Mapping[str, str] | None = None) -> Built | None:  # fmt: skip
    """Make uv build (or find) the environment for `version` in `cache` (the cache this tray
    runs from, so a later plain `uvx` uses it) and return its pythonw. No timeout: uv is
    never killed mid-install (the caller waits on a worker thread). None if it did not work
    (logged: exit code and the end of uv's stderr, which holds no chat or config data)."""
    v = valid_version(version)
    if v is None:
        return None
    argv = [str(uv), "--no-config", "--cache-dir", str(cache), "tool", "run",
            "--refresh-package", PACKAGE, "--from", f"{PACKAGE}=={v}",
            "python", "-I", "-c", _PROBE]  # fmt: skip
    try:
        res = run(argv, cwd=config_dir, env=uv_env(env), capture_output=True, text=True,
                  errors="replace", stdin=subprocess.DEVNULL,
                  creationflags=CREATE_NO_WINDOW)  # fmt: skip
    except OSError as exc:
        log.warning("update: uv did not start: %s", type(exc).__name__)
        return None
    if res.returncode != 0:
        tail = " | ".join((res.stderr or "").strip().splitlines()[-3:])
        log.warning("update: uv exited %s: %s", res.returncode, tail[:500])
        return None
    return _parse_probe(res.stdout, v, cache)


def _parse_probe(stdout: str, wanted: str, cache: Path) -> Built | None:
    try:
        prefix, installed = json.loads(stdout.strip().splitlines()[-1])
        prefix = Path(prefix)
    except (ValueError, IndexError, TypeError):
        log.warning("update: unexpected probe output")
        return None
    pythonw = prefix / "Scripts" / "pythonw.exe"
    root = cache_root(prefix)
    if (
        root is None
        or os.path.normcase(root) != os.path.normcase(cache)
        or not pythonw.is_file()
        or valid_version(installed) is None
        or version_key(installed) < version_key(wanted)
    ):
        log.warning("update: new environment not as expected")
        return None
    return Built(pythonw, installed)
