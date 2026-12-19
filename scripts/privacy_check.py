"""Fail if private data appears in the working tree or (private terms) in git history.

Two layers (plan/023):
- Private terms: real chat/contact names, one per line, in .tmp/private-terms.txt (gitignored,
  never committed). Required locally; checked in current files and in git history.
- Pattern rules on current files: emails, `C:\\Users\\<name>` paths, Taiwan mobile numbers and
  token formats (from `accessible_line.redact`).

Not scanned: merge-commit diffs and annotated tag messages.

Output never shows matched text: `path:line kind` for patterns, `#N` for terms.
A line with `privacy-check: allow` skips the pattern rules (never the private terms).

Run before every commit and push, through uv so `accessible_line` is importable:

    uv run python scripts/privacy_check.py
"""

from __future__ import annotations

import codecs
import io
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from accessible_line.redact import RULES

ROOT = Path(__file__).resolve().parent.parent
TERMS_FILE = ROOT / ".tmp" / "private-terms.txt"
FORBIDDEN_FILES = ("@AutomationLog.txt",)

MARKER = "privacy-check: allow"
# Deliberate synthetic data (fake tokens, phones) lives here; private terms are still checked.
ALLOWED_PATHS = ("tests/test_redact.py", "plan/016-redaction.md")
SKIP_NAMES = ("uv.lock",)

TOKEN_KINDS = frozenset(
    {"private_key", "aws_key", "github_token", "slack_token", "google_api_key", "api_key", "jwt"}
)

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@((?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,})")
EMAIL_OK_DOMAINS = frozenset({"example.com", "example.org", "example.net"})
EMAIL_OK_SUFFIXES = (".example", ".invalid", ".test", ".noreply.github.com")

_SEP = r"(?:\\\\|\\|/)"
USER_PATH = re.compile(
    rf"(?i)(?:\b[a-z]:{_SEP}|(?<![\w/])/[a-z]/)users{_SEP}([^\\/\s\"'`,;)\]>|]+)"
)
USER_OK_NAMES = frozenset({"public", "default", "username", "user", "name", "someone", "example"})
USER_OK_PREFIXES = ("<", "{", "%", "$", "*", "...")

PHONE = re.compile(
    r"(?<![0-9A-Za-z])(?:09\d{2}[- ]?\d{3}[- ]?\d{3}|\+886[- ]?9\d{2}[- ]?\d{3}[- ]?\d{3})"
    r"(?![0-9A-Za-z])"
)

TOKEN_RULES = tuple(r for r in RULES if r.kind in TOKEN_KINDS)


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    kind: str

    def __str__(self) -> str:
        return f"{self.path}:{self.line} {self.kind}"


def _email_ok(match: re.Match[str]) -> bool:
    domain = match.group(1).lower()
    local = match.group(0).split("@", 1)[0].lower()
    return (
        local == "git"
        or "noreply" in local
        or domain in EMAIL_OK_DOMAINS
        or domain.endswith(EMAIL_OK_SUFFIXES)
        or "noreply" in domain
    )


def _user_ok(match: re.Match[str]) -> bool:
    name = match.group(1)
    return name.lower() in USER_OK_NAMES or name.startswith(USER_OK_PREFIXES)


def scan_text(path: str, text: str) -> list[Finding]:
    """Pattern-rule findings for one file's text (no private terms)."""
    if path in ALLOWED_PATHS or Path(path).name in SKIP_NAMES:
        return []
    skipped = {i for i, ln in enumerate(text.split("\n"), 1) if MARKER in ln}
    hits: set[Finding] = set()

    def line_of(offset: int) -> int:
        return text.count("\n", 0, offset) + 1

    def add(kind: str, offset: int) -> None:
        line = line_of(offset)
        if line not in skipped:
            hits.add(Finding(path, line, kind))

    for m in EMAIL.finditer(text):
        if not _email_ok(m):
            add("email", m.start())
    for m in USER_PATH.finditer(text):
        if not _user_ok(m):
            add("user_path", m.start())
    for m in PHONE.finditer(text):
        add("phone", m.start())
    for rule in TOKEN_RULES:
        for m in rule.pattern.finditer(text):
            if rule.check is None or rule.check(m.group(0)):
                add(rule.kind, m.start())
    return sorted(hits, key=lambda f: (f.line, f.kind))


class GitError(Exception):
    """A git command failed; carries only the return code (stderr may hold paths)."""


def git(*args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if result.returncode != 0:
        raise GitError(result.returncode)
    return result.stdout


def load_terms() -> list[str]:
    """Non-comment terms; empty when the file is missing or has none.

    Raises UnicodeDecodeError/OSError when the file cannot be read."""
    if not TERMS_FILE.is_file():
        return []
    lines = [t.strip() for t in TERMS_FILE.read_text(encoding="utf-8-sig").splitlines()]
    return [t for t in lines if t and not t.startswith("#")]


def decode_for_terms(data: bytes) -> str:
    """Lossy decode so terms are found even in UTF-16 or broken UTF-8 files."""
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return data.decode("utf-16", errors="replace")
    return data.decode("utf-8-sig", errors="replace")


def scan_file(path: str, terms: list[str]) -> list[str]:
    """Problems for one working-tree file: pattern rules (UTF-8 only) and private terms."""
    try:
        data = (ROOT / path).read_bytes()
    except OSError:
        return []
    problems: list[str] = []
    try:
        problems += [str(f) for f in scan_text(path, data.decode("utf-8"))]
    except UnicodeDecodeError:
        pass  # binary or non-UTF-8: pattern rules do not apply
    text = decode_for_terms(data)
    problems += [f"private term #{i} found in {path}" for i, t in enumerate(terms, 1) if t in text]
    return problems


def collect_problems() -> tuple[list[str], int, int]:
    """(problems, file count, term count). Raises GitError."""
    problems: list[str] = []
    files = sorted(set(git("ls-files", "--cached", "--others", "--exclude-standard").splitlines()))
    problems += [f"forbidden file tracked: {f}" for f in files if Path(f).name in FORBIDDEN_FILES]

    terms: list[str] = []
    try:
        terms = load_terms()
    except (UnicodeDecodeError, OSError):
        problems.append("private terms file is unreadable (expected UTF-8)")
    else:
        if not terms:
            rel = TERMS_FILE.relative_to(ROOT).as_posix()
            if os.environ.get("GITHUB_ACTIONS") == "true":
                print(f"notice: {rel} not available in CI; private terms were not checked.")
            else:
                problems.append(
                    f"no private terms: create {rel} with real chat/contact names, one per line"
                )

    for path in files:
        if (ROOT / path) != TERMS_FILE and (ROOT / path).is_file():
            problems += scan_file(path, terms)

    if terms:
        history = git("log", "-p", "--all", "--format=%B")
        problems += [
            f"private term #{i} found in git history"
            for i, t in enumerate(terms, 1)
            if t in history
        ]
    return problems, len(files), len(terms)


def main() -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        problems, n_files, n_terms = collect_problems()
    except GitError as e:
        print(f"PRIVACY CHECK FAILED: git exited with code {e.args[0]}")
        return 1
    if problems:
        print("PRIVACY CHECK FAILED (matched text is never shown):")
        for p in problems:
            print("  -", p)
        return 1
    print(f"privacy check OK ({n_files} files, {n_terms} terms)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
