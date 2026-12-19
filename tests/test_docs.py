"""Docs and registry metadata stay in step with the code (no LINE needed)."""

import json
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).parent.parent
FENCE = re.compile(r"^ *```[^\n]*\n.*?^ *```$", re.MULTILINE | re.DOTALL)
HEADING = re.compile(r"^#{2,3} ", re.MULTILINE)


def _read(name: str) -> str:
    return (ROOT / name).read_text("utf-8")


def test_zh_tw_readme_has_the_same_code_blocks_and_sections():
    # A changed command or config shape must reach the translation too.
    en, zh = _read("README.md"), _read("README.zh-TW.md")
    blocks = FENCE.findall(en)
    assert len(blocks) >= 5  # the pattern still finds them
    assert FENCE.findall(zh) == blocks
    assert len(HEADING.findall(zh)) == len(HEADING.findall(en))


def test_server_json_matches_the_package():
    server = json.loads(_read("server.json"))
    project = tomllib.loads(_read("pyproject.toml"))["project"]
    (package,) = server["packages"]
    assert server["version"] == package["version"] == project["version"]
    assert package["registryType"] == "pypi"
    assert package["identifier"] == project["name"]
    assert len(server["description"]) <= 100  # registry schema limit


def test_readme_carries_the_registry_ownership_line():
    # The registry checks the PyPI long description (README.md) for this exact line.
    name = json.loads(_read("server.json"))["name"]
    assert f"<!-- mcp-name: {name} -->" in _read("README.md")
