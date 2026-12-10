import os
import re

import pytest

from accessible_line import __version__, compat, winapi


@pytest.mark.parametrize("version", ["26.6.0.4004", "26.6", "26.6.9.1"])
def test_supported(version):
    out = compat.assess(version)
    assert out["support"] == "supported" and out["warning"] is None
    assert out["version"] == version and out["tested_series"] == "26.6"


@pytest.mark.parametrize("version", ["26.5.0.1", "26.7.0.1", "25.6.0.1", "27.0.0.0", "126.6.0.0"])
def test_untested(version):
    out = compat.assess(version)
    assert out["support"] == "untested" and out["warning"] and out["version"] == version


@pytest.mark.parametrize("version", [None, "", "26", "abc", "26.x.0.1", "26.6.beta", "٢٦.٦.٠"])
def test_unknown(version):
    out = compat.assess(version)
    assert out["support"] == "unknown" and out["warning"] and out["version"] is None


def test_file_version_reads_a_real_executable():
    # A system DLL always carries a version resource: a.b.c.d with digits only.
    path = os.path.join(os.environ["SystemRoot"], "System32", "kernel32.dll")
    assert re.fullmatch(r"\d+\.\d+\.\d+\.\d+", winapi.file_version(path) or "")


@pytest.mark.parametrize("path", ["", "C:\\no\\such\\file.exe", "C:\\Windows\\win.ini"])
def test_file_version_failure_is_none(path):
    assert winapi.file_version(path) is None


def test_package_version_matches_pyproject():
    import tomllib
    from pathlib import Path

    data = tomllib.loads((Path(__file__).parent.parent / "pyproject.toml").read_text("utf-8"))
    assert data["project"]["version"] == __version__
