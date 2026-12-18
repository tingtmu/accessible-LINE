import json
import subprocess
from pathlib import Path

import pytest

from accessible_line.gui import updater
from accessible_line.gui.updater import Mode, UpdateState

PYPI = {"info": {"version": "9.1.0", "yanked": False, "name": "accessible-line-mcp"},
        "releases": {}}  # fmt: skip


# -- versions and PyPI ---------------------------------------------------------------
@pytest.mark.parametrize("v", ["2.4.0", "10.0", "1.2.3.4"])
def test_valid_versions(v):
    assert updater.valid_version(v) == v


@pytest.mark.parametrize("v", [" 9.0", "+9.0", "9_0.1", "2.4.0rc1", "2", "2.4.0;calc", "", None, 3])
def test_invalid_versions_never_offered(v):
    assert updater.valid_version(v) is None
    assert not updater.newer(v, "0.0.1")


def test_newer_compares_numerically():
    assert updater.newer("2.10.0", "2.9.1")
    assert not updater.newer("2.3.0", "2.3.0")
    assert not updater.newer("2.2.0", "2.3.0")


def test_parse_pypi():
    assert updater.parse_pypi(json.dumps(PYPI).encode()) == "9.1.0"


@pytest.mark.parametrize(
    "body",
    [
        b"not json",
        b"{}",
        json.dumps({"info": {"version": "9.1.0", "yanked": True}}).encode(),
        json.dumps({"info": {"version": "9.1.0 && calc"}}).encode(),
        json.dumps({"info": {"version": 9}}).encode(),
    ],
)
def test_parse_pypi_rejects(body):
    assert updater.parse_pypi(body) is None


class _Resp:
    def __init__(self, body: bytes) -> None:
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self, _n: int) -> bytes:
        return self.body


def test_fetch_sends_generic_user_agent_only():
    seen = {}

    def opener(req, timeout):
        seen["ua"] = req.get_header("User-agent")
        seen["url"] = req.full_url
        seen["timeout"] = timeout
        return _Resp(json.dumps(PYPI).encode())

    assert updater.fetch_latest(opener) == "9.1.0"
    assert seen["ua"].startswith("accessible-line-mcp/")
    assert seen["url"] == updater.PYPI_URL
    assert seen["timeout"] == updater.HTTP_TIMEOUT_S


def test_fetch_errors_are_none():
    def opener(req, timeout):
        raise OSError("offline")

    assert updater.fetch_latest(opener) is None


# -- state and the daily check ---------------------------------------------------------
def test_state_round_trip_and_corruption(tmp_path):
    assert updater.load_state(tmp_path) == UpdateState()
    updater.save_state(tmp_path, UpdateState(check=False, last_check=5.0, latest="9.1.0"))
    assert updater.load_state(tmp_path).latest == "9.1.0"
    updater.state_path(tmp_path).write_text("{garbage", encoding="utf-8")
    assert updater.load_state(tmp_path) == UpdateState()


def test_due():
    day = updater.CHECK_EVERY_S
    assert updater.due(UpdateState(), 1000.0)
    assert not updater.due(UpdateState(last_check=1000.0), 1000.0 + day - 1)
    assert updater.due(UpdateState(last_check=1000.0), 1000.0 + day)
    assert updater.due(UpdateState(last_check=5000.0), 1000.0)  # clock set back
    assert not updater.due(UpdateState(check=False), 1000.0)


def test_check_fetches_once_a_day(tmp_path):
    calls = []

    def fetch():
        calls.append(1)
        return "9.1.0"

    assert updater.check(tmp_path, now=1000.0, fetch=fetch) == "9.1.0"
    assert updater.check(tmp_path, now=2000.0, fetch=fetch) == "9.1.0"  # remembered
    assert len(calls) == 1


def test_check_keeps_last_answer_when_offline(tmp_path):
    updater.check(tmp_path, now=1000.0, fetch=lambda: "9.1.0")
    later = 1000.0 + updater.CHECK_EVERY_S
    assert updater.check(tmp_path, now=later, fetch=lambda: None) == "9.1.0"


def test_check_off_never_fetches(tmp_path):
    updater.save_state(tmp_path, UpdateState(check=False, latest="9.1.0"))

    def fetch():
        raise AssertionError("fetched")

    assert updater.check(tmp_path, now=1000.0, fetch=fetch) is None


def test_check_hides_older_or_equal(tmp_path):
    assert updater.check(tmp_path, now=1000.0, fetch=lambda: "0.0.1") is None


# -- install mode ------------------------------------------------------------------------
def _receipt(prefix: Path, spec: str | None) -> None:
    prefix.mkdir(parents=True)
    req = '{ name = "accessible-line-mcp"' + (f', specifier = "{spec}"' if spec else "") + " }"
    (prefix / "uv-receipt.toml").write_text(f"[tool]\nrequirements = [{req}]\n", encoding="utf-8")


def test_modes(tmp_path):
    assert updater.install_mode(tmp_path, editable=True) is Mode.DEV
    uvx = tmp_path / "uv" / "cache" / "archive-v0" / "abc"
    assert updater.install_mode(uvx, editable=False) is Mode.UVX
    assert updater.install_mode(tmp_path / "venv", editable=False) is Mode.OTHER
    _receipt(tmp_path / "tools" / "a", None)
    assert updater.install_mode(tmp_path / "tools" / "a", editable=False) is Mode.TOOL
    _receipt(tmp_path / "tools" / "b", "==2.2.0")
    assert updater.install_mode(tmp_path / "tools" / "b", editable=False) is Mode.TOOL_PINNED


def test_unreadable_receipt_counts_as_pinned(tmp_path):
    (tmp_path / "uv-receipt.toml").write_text("not toml [", encoding="utf-8")
    assert updater.install_mode(tmp_path, editable=False) is Mode.TOOL_PINNED


def test_manual_commands():
    assert updater.manual_command(Mode.UVX, "9.1.0") is None
    assert (
        updater.manual_command(Mode.TOOL_PINNED, "9.1.0")
        == "uv tool install accessible-line-mcp==9.1.0"
    )
    assert updater.manual_command(Mode.TOOL, "9.1.0") == "uv tool upgrade accessible-line-mcp"


# -- finding uv ------------------------------------------------------------------------
def test_find_uv_only_the_standalone_install(tmp_path):
    assert updater.find_uv(tmp_path) is None
    exe = tmp_path / ".local" / "bin" / "uv.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"")
    assert updater.find_uv(tmp_path) == exe


def test_find_uv_ignores_env(tmp_path, monkeypatch):
    """PATH, $UV and USERPROFILE are agent-influenced: only the known-folder profile counts."""
    planted = tmp_path / "planted"
    planted.mkdir()
    (planted / "uv.exe").write_bytes(b"")
    monkeypatch.setenv("PATH", str(planted))
    monkeypatch.setenv("UV", str(planted / "uv.exe"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setattr(updater, "_profile", lambda: tmp_path / "real-profile")
    assert updater.find_uv() is None


def test_uv_env_is_allowlisted():
    env = {"SYSTEMROOT": r"C:\Windows", "UV_INDEX_URL": "http://evil", "UV_CONFIG_FILE": "x",
           "UV_CACHE_DIR": "x", "PYTHONPATH": "x", "HTTPS_PROXY": "http://proxy",
           "PATH": r"C:\proj\.venv\Scripts"}  # fmt: skip
    out = updater.uv_env(env)
    assert out["SYSTEMROOT"] == r"C:\Windows" and out["HTTPS_PROXY"] == "http://proxy"
    assert not {"UV_INDEX_URL", "UV_CONFIG_FILE", "UV_CACHE_DIR", "PYTHONPATH"} & out.keys()
    assert out["PATH"] == r"C:\Windows\System32;C:\Windows"


def test_cache_root():
    assert updater.cache_root(Path(r"C:\u\cache\archive-v0\abc")) == Path(r"C:\u\cache")
    assert updater.cache_root(Path(r"C:\venv")) is None


# -- building the uvx environment -------------------------------------------------------
def _env_dir(tmp_path: Path, name: str = "new") -> Path:
    prefix = tmp_path / "cache" / "archive-v0" / name
    (prefix / "Scripts").mkdir(parents=True)
    (prefix / "Scripts" / "pythonw.exe").write_bytes(b"")
    return prefix


def _runner(out: str, code: int = 0, seen: dict | None = None):
    def run(argv, **kw):
        if seen is not None:
            seen.update(argv=argv, **kw)
        return subprocess.CompletedProcess(argv, code, out, "uv said things")

    return run


def _build(tmp_path, run, version="9.1.0"):
    return updater.build_uvx_env(Path("uv.exe"), version, tmp_path, tmp_path / "cache", run, env={})


def test_build_uvx_env(tmp_path):
    prefix = _env_dir(tmp_path)
    seen: dict = {}
    run = _runner("Resolved 35 packages\n" + json.dumps([str(prefix), "9.1.0"]), seen=seen)
    built = updater.build_uvx_env(
        Path(r"C:\uv\uv.exe"), "9.1.0", tmp_path, tmp_path / "cache", run, env={}
    )
    assert built == updater.Built(prefix / "Scripts" / "pythonw.exe", "9.1.0")
    argv = seen["argv"]
    assert argv[:4] == [r"C:\uv\uv.exe", "--no-config", "--cache-dir", str(tmp_path / "cache")]
    assert "accessible-line-mcp==9.1.0" in argv
    assert seen["cwd"] == tmp_path and "UV_INDEX_URL" not in seen["env"]


def test_build_accepts_a_newer_install(tmp_path):
    prefix = _env_dir(tmp_path)
    assert _build(tmp_path, _runner(json.dumps([str(prefix), "9.2.0"]))).version == "9.2.0"


@pytest.mark.parametrize(
    "case", ["exit", "older", "not_archive", "other_cache", "no_pythonw", "garbage"]
)
def test_build_failures(tmp_path, case):
    prefix = _env_dir(tmp_path)
    other = tmp_path / "elsewhere" / "archive-v0" / "x"
    (other / "Scripts").mkdir(parents=True)
    (other / "Scripts" / "pythonw.exe").write_bytes(b"")
    out = {
        "exit": json.dumps([str(prefix), "9.1.0"]),
        "older": json.dumps([str(prefix), "9.0.0"]),
        "not_archive": json.dumps([str(tmp_path), "9.1.0"]),
        "other_cache": json.dumps([str(other), "9.1.0"]),
        "no_pythonw": json.dumps([str(tmp_path / "cache" / "archive-v0" / "x"), "9.1.0"]),
        "garbage": "Traceback ...",
    }[case]
    assert _build(tmp_path, _runner(out, 1 if case == "exit" else 0)) is None


def test_build_refuses_invalid_version(tmp_path):
    def run(*_a, **_k):
        raise AssertionError("ran uv")

    assert _build(tmp_path, run, "9.1.0 & calc") is None


def test_check_keeps_a_toggle_made_during_the_fetch(tmp_path):
    def fetch():
        updater.save_state(tmp_path, UpdateState(check=False))  # the user unticks meanwhile
        return "9.1.0"

    assert updater.check(tmp_path, now=1000.0, fetch=fetch) is None
    assert updater.load_state(tmp_path).check is False
