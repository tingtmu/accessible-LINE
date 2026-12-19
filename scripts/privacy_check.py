"""Fail if any private term appears in tracked/staged files or git history.

Put real chat names / contact names (one per line) in .tmp/private-terms.txt
(gitignored, never committed). Run before every commit and push:

    uv run python scripts/privacy_check.py
"""

from __future__ import annotations

import io
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TERMS_FILE = ROOT / ".tmp" / "private-terms.txt"
FORBIDDEN_FILES = ("@AutomationLog.txt",)


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=False
    ).stdout


def main() -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    problems: list[str] = []
    files = set(git("ls-files", "--cached", "--others", "--exclude-standard").splitlines())
    problems += [f"forbidden file tracked: {f}" for f in files if Path(f).name in FORBIDDEN_FILES]

    if not TERMS_FILE.exists():
        print(f"note: {TERMS_FILE.relative_to(ROOT)} not found; only structural checks ran.")
        terms: list[str] = []
    else:
        terms = [t.strip() for t in TERMS_FILE.read_text(encoding="utf-8").splitlines()]
        terms = [t for t in terms if t and not t.startswith("#")]

    if terms:
        history = git("log", "-p", "--all")
        for path in sorted(files):
            p = ROOT / path
            if not p.is_file():
                continue
            try:
                text = p.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            for i, term in enumerate(terms, 1):
                if term in text:
                    problems.append(f"private term #{i} found in {path}")
        for i, term in enumerate(terms, 1):
            if term in history:
                problems.append(f"private term #{i} found in git history")

    if problems:
        print("PRIVACY CHECK FAILED (terms shown by number only):")
        for p in problems:
            print("  -", p)
        return 1
    print(f"privacy check OK ({len(files)} files, {len(terms)} terms)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
