import io
import sys

import pytest

from accessible_line import inspect_cli


def test_help_survives_a_cp1252_stdout(monkeypatch):
    raw = io.BytesIO()
    out = io.TextIOWrapper(raw, encoding="cp1252")  # a redirected console on Western Windows
    monkeypatch.setattr(sys, "stdout", out)
    with pytest.raises(SystemExit) as e:
        inspect_cli.main(["--help"])
    assert e.value.code == 0
    out.flush()
    assert b"accessible-line-inspect" in raw.getvalue()
