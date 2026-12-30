"""Which LINE versions this server was tested against (one constant, one function).

The version only produces a warning in get_status. It is NOT a gate: the checks that keep
reads and sends safe are structural and fail closed (see `line_ui.py`).
"""

from __future__ import annotations

from .results import VersionSupport

# (major, minor) of the LINE Desktop series verified live. Builds: 26.6.0.4004, 26.7.0.4043.
TESTED_SERIES = ((26, 6), (26, 7))

_WARNING = (
    "This LINE version has not been tested with this server. Reads and sends still fail "
    "closed if LINE's window layout differs (ui_not_recognized); report it with "
    "accessible-line-inspect."
)


def assess(version: str | None) -> VersionSupport:
    """Whether `version` is in the tested series (supported, untested or unknown)."""
    series = ", ".join(f"{major}.{minor}" for major, minor in TESTED_SERIES)
    parts = version.split(".") if version else []
    if len(parts) < 2 or not all(p.isascii() and p.isdigit() for p in parts):
        return VersionSupport(support="unknown", tested_series=series, warning=_WARNING)
    ok = tuple(int(p) for p in parts[:2]) in TESTED_SERIES
    return VersionSupport(
        version=version,
        support="supported" if ok else "untested",
        tested_series=series,
        warning=None if ok else _WARNING,
    )
