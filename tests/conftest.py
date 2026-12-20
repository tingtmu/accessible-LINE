"""Shared fixtures: no test may touch the developer's real state root (plan/022)."""

import os
import tkinter as tk

import pytest

from accessible_line import paths


@pytest.fixture(autouse=True)
def _fake_profile(monkeypatch, tmp_path_factory):
    profile = tmp_path_factory.mktemp("profile")
    monkeypatch.setattr(paths, "profile", lambda: profile)
    # Every known folder (AppData, LocalAppData) points into the test tree, so nothing,
    # migration and get_status's legacy check included, reaches the real profile.
    monkeypatch.setattr(paths, "known_folder", lambda guid: profile / "known" / guid.strip("{}"))
    return profile


@pytest.fixture(scope="session")
def root():
    """One Tk for every GUI test: a second Tk() cannot use images cached by the first."""
    from accessible_line.gui import theme

    try:
        r = tk.Tk()
    except tk.TclError:
        if os.environ.get("CI"):
            raise
        pytest.skip("no display")
    r.withdraw()
    theme.apply(r)
    yield r
    r.destroy()
