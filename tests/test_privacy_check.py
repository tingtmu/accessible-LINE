"""scripts/privacy_check.py (plan/023). Synthetic values are built by concatenation so this
file itself needs no exemption from the check."""

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "privacy_check.py"
spec = importlib.util.spec_from_file_location("privacy_check", SCRIPT)
assert spec is not None
assert spec.loader is not None
pc = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = pc  # dataclasses looks the module up
spec.loader.exec_module(pc)

AT = "@"
EMAIL = "jane.doe" + AT + "corp-mail.com"
USER_PATH = "C:" + "\\Users\\" + "janedoe" + "\\Desktop"
PHONE = "0912" + "-345-" + "678"
GH = "ghp_" + "a1B2" * 9
PEM = "-----BEGIN " + "RSA PRIVATE KEY-----\nAAAA\n-----END " + "RSA PRIVATE KEY-----"


def kinds(text: str, path: str = "docs/x.md") -> list[str]:
    return [f.kind for f in pc.scan_text(path, text)]


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        (f"mail {EMAIL} now", "email"),
        (f"see {USER_PATH}", "user_path"),
        ("see C:/Users/" + "janedoe/x", "user_path"),
        ("see C:\\\\Users\\\\" + "janedoe", "user_path"),
        ("see /c/Users/" + "janedoe/x", "user_path"),
        (f"call {PHONE}", "phone"),
        ("call 0912" + "345678", "phone"),
        ("call +886 912 " + "345 678", "phone"),
        (f"token {GH}", "github_token"),
        (f"key\n{PEM}\n", "private_key"),
    ],
)
def test_rule_hits(text: str, kind: str) -> None:
    assert kinds(text) == [kind]


@pytest.mark.parametrize(
    "text",
    [
        "bot" + AT + "users.noreply.github.com",
        "x" + AT + "example.com",
        "x" + AT + "mail.example",
        "x" + AT + "host.invalid",
        "x" + AT + "foo.test",
        "git" + AT + "github.com:owner/repo.git",
        "pkg" + AT + "1.2.3",
        "C:\\Users\\<name>\\x",
        "C:\\Users\\%USERNAME%\\x",
        "C:\\Users\\{user}\\x",
        "C:\\Users\\$env:USERNAME\\x",
        "C:\\Users\\Public\\x",
        "C:\\Users\\Default",
        "(C:\\Users\\<name>) [C:\\Users\\%USERNAME%]",
        "/c/Users/<name>/x",
        "sha 0123456789" + "abcdef0912345678" + "deadbeef",
        "id 1" + "0912" + "345678" + "9",
        "line 0912" + "345678" + "x",
    ],
)
def test_allowed_or_not_matched(text: str) -> None:
    assert kinds(text) == []


def test_hex_hash_not_phone() -> None:
    assert kinds("a" + "0912" + "345678" + "b ff" + "0912" + "345678" + "x") == []


def test_line_numbers_and_multiline_token() -> None:
    findings = pc.scan_text("a.md", f"ok\nok\n{PEM}\nmail {EMAIL}\n")
    assert [(f.line, f.kind) for f in findings] == [(3, "private_key"), (6, "email")]


def test_marker_skips_pattern_hit() -> None:
    assert kinds(f"{EMAIL}  # privacy-check: allow") == []
    assert kinds(f"{EMAIL}\nnext {EMAIL} privacy-check: allow") == ["email"]


def test_allowed_paths_and_uv_lock_skipped() -> None:
    assert pc.scan_text("tests/test_redact.py", f"{GH} {PHONE}") == []
    assert pc.scan_text("uv.lock", f"{GH}") == []


def test_finding_str_has_no_text() -> None:
    (f,) = pc.scan_text("a.md", f"mail {EMAIL}")
    assert str(f) == "a.md:1 email"


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A throwaway git repo wired into the script; no terms file yet."""
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    monkeypatch.setattr(pc, "ROOT", tmp_path)
    monkeypatch.setattr(pc, "TERMS_FILE", tmp_path / ".tmp" / "private-terms.txt")
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.delenv("CI", raising=False)
    return tmp_path


def write_terms(repo: Path, *terms: str) -> None:
    (repo / ".tmp").mkdir(exist_ok=True)
    (repo / ".tmp" / "private-terms.txt").write_text("\n".join(terms), encoding="utf-8")


def test_missing_terms_fail_locally(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (repo / "a.md").write_text("hello", encoding="utf-8")
    assert pc.main() == 1
    assert "no private terms" in capsys.readouterr().out


def test_empty_terms_fail_locally(repo: Path) -> None:
    (repo / "a.md").write_text("hello", encoding="utf-8")
    write_terms(repo, "# only a comment", "")
    assert pc.main() == 1


def test_github_actions_notice_but_patterns_still_run(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (repo / "a.md").write_text("hello", encoding="utf-8")
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    assert pc.main() == 0
    assert "notice" in capsys.readouterr().out
    (repo / "b.md").write_text(f"mail {EMAIL}", encoding="utf-8")
    assert pc.main() == 1


def test_ci_alone_still_fails(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (repo / "a.md").write_text("hello", encoding="utf-8")
    monkeypatch.setenv("CI", "1")
    assert pc.main() == 1


def test_output_never_shows_matched_text(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    secret_name = "Zorblax" + "Chat"
    (repo / "a.md").write_text(f"{EMAIL} {PHONE} {GH} {USER_PATH} {secret_name}", encoding="utf-8")
    write_terms(repo, secret_name)
    assert pc.main() == 1
    out = capsys.readouterr().out
    for value in (EMAIL, PHONE, GH, "janedoe", secret_name):
        assert value not in out
    assert "a.md:1 email" in out
    assert "private term #1 found in a.md" in out


def test_marker_and_allowed_paths_do_not_exempt_terms(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    term = "Zorblax" + "Chat"
    monkeypatch.setattr(pc, "ALLOWED_PATHS", ("a.md",))
    (repo / "a.md").write_text(f"{term}", encoding="utf-8")
    (repo / "b.md").write_text(f"{term} privacy-check: allow", encoding="utf-8")
    write_terms(repo, term)
    assert pc.main() == 1
    out = capsys.readouterr().out
    assert "found in a.md" in out
    assert "found in b.md" in out


def test_clean_repo_with_terms_passes(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (repo / "a.md").write_text("hello", encoding="utf-8")
    write_terms(repo, "Zorblax" + "Chat")
    assert pc.main() == 0
    assert "privacy check OK" in capsys.readouterr().out


def test_term_in_history_is_found(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    term = "Zorblax" + "Chat"
    (repo / "a.md").write_text(term, encoding="utf-8")
    git = ["git", "-c", "user.name=t", "-c", "user.email=t" + AT + "t.invalid"]
    subprocess.run([*git, "add", "a.md"], cwd=repo, check=True)
    subprocess.run([*git, "commit", "-q", "-m", "c"], cwd=repo, check=True)
    (repo / "a.md").write_text("clean", encoding="utf-8")
    write_terms(repo, term)
    assert pc.main() == 1
    assert "found in git history" in capsys.readouterr().out


def test_user_path_name_stops_at_closing_chars() -> None:
    assert kinds("(C:\\Users\\" + "janedoe)") == ["user_path"]
    assert kinds("C:\\Users\\Public|x") == []


def test_form_feed_does_not_shift_marker_lines() -> None:
    text = "a\x0cb\n" + EMAIL + "\nok " + EMAIL + " privacy-check: allow\n"
    assert [(f.line, f.kind) for f in pc.scan_text("a.md", text)] == [(2, "email")]


def test_utf16_file_with_term_fails(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    term = "Zorblax" + "Chat"
    (repo / "a.txt").write_bytes(f"x {term}".encode("utf-16"))
    write_terms(repo, term)
    assert pc.main() == 1
    assert "private term #1 found in a.txt" in capsys.readouterr().out


def test_non_utf8_file_skips_patterns_only(repo: Path) -> None:
    (repo / "a.bin").write_bytes(b"\xff\xfe\x00" + EMAIL.encode())
    write_terms(repo, "Zorblax" + "Chat")
    assert pc.main() == 0


def test_bom_terms_file_first_term_matches(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    term = "Zorblax" + "Chat"
    (repo / "a.md").write_text(term, encoding="utf-8")
    (repo / ".tmp").mkdir()
    (repo / ".tmp" / "private-terms.txt").write_bytes(b"\xef\xbb\xbf" + term.encode())
    assert pc.main() == 1
    assert "private term #1 found in a.md" in capsys.readouterr().out


def test_unreadable_terms_file_is_a_fixed_message(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (repo / ".tmp").mkdir()
    (repo / ".tmp" / "private-terms.txt").write_bytes(b"\xff\xfe\xfa")
    assert pc.main() == 1
    assert "private terms file is unreadable" in capsys.readouterr().out


def test_git_failure_reports_only_return_code(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fake_run(*args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(args, 128, "", "fatal: secret path")

    monkeypatch.setattr(pc.subprocess, "run", fake_run)
    assert pc.main() == 1
    out = capsys.readouterr().out
    assert "128" in out
    assert "secret" not in out


def test_commit_author_name_alone_is_not_history_hit(repo: Path) -> None:
    author = "Zorblax" + "Person"
    (repo / "a.md").write_text("hello", encoding="utf-8")
    git = ["git", "-c", f"user.name={author}", "-c", "user.email=t" + AT + "t.invalid"]
    subprocess.run([*git, "add", "a.md"], cwd=repo, check=True)
    subprocess.run([*git, "commit", "-q", "-m", "c"], cwd=repo, check=True)
    write_terms(repo, author)
    assert pc.main() == 0
