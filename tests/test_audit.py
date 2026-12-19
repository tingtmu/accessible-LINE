"""Audit log rotation and bad entries (plan/015). Synthetic only."""

import json
import os
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from accessible_line.audit import AuditLog, entry_time


def ago(**kw) -> str:
    return (datetime.now(UTC) - timedelta(**kw)).isoformat(timespec="seconds")


def write_lines(path, lines) -> None:
    path.write_text("".join(f"{x}\n" for x in lines), encoding="utf-8")


def lines_of(path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]


BAD_LINES = [
    "not json",
    "[1, 2]",
    "42",
    '"text"',
    "null",
    '{"ts": ' + "9" * 5000 + "}",  # int too long: ValueError, not JSONDecodeError
    "[" * 100_000,  # RecursionError
    json.dumps({"event": "send"}),  # no ts
    json.dumps({"ts": 5, "event": "send"}),
    json.dumps({"ts": "yesterday", "event": "send"}),
    json.dumps({"ts": "2026-12-18T10:00:00", "event": "send"}),  # naive
    json.dumps({"ts": "2026-12-18T10:00:00+00:00", "event": "config_change"}),  # old, valid
    json.dumps({"ts": "garbage", "event": "config_change", "actor": "agent"}),
]


def test_entry_time():
    assert entry_time({"ts": "2026-12-18T10:00:00+00:00"}) == datetime(2026, 12, 18, 10, tzinfo=UTC)
    for bad in ({}, {"ts": None}, {"ts": 1}, {"ts": "x"}, {"ts": "2026-12-18T10:00:00"}):
        assert entry_time(bad) is None


def test_bad_entries_are_skipped(tmp_path):
    audit = AuditLog(tmp_path / "audit.jsonl")
    good = json.dumps({"ts": ago(minutes=5), "event": "send", "outcome": "attempt"})
    write_lines(audit.path, [*BAD_LINES, good])
    assert all(isinstance(e, dict) for e in audit.entries())
    assert [e["outcome"] for e in audit.sends_within(3600)] == ["attempt"]
    assert len(audit.send_times()) == 1
    # The newest config_change has a bad ts: the last valid one is reported.
    assert audit.last_config_change() == {
        "ts": "2026-12-18T10:00:00+00:00", "actor": None, "tool": None,
    }  # fmt: skip


def test_bad_entries_do_not_break_rotation(tmp_path):
    audit = AuditLog(tmp_path / "audit.jsonl", max_bytes=10)
    far = json.dumps({"ts": "9999-12-31T23:59:59+00:00", "event": "send"})
    write_lines(audit.path, [*BAD_LINES, far])
    audit.record("read")
    assert (tmp_path / "audit.jsonl.1").exists()
    assert [e.get("event") for e in audit.entries()] == ["config_change", "send", "read"]


def test_invalid_utf8_does_not_break_reads(tmp_path):
    audit = AuditLog(tmp_path / "audit.jsonl")
    audit.path.write_bytes(b'{"ts": "x", "event": "\xff"}\n')
    audit.record("send", outcome="attempt")
    assert len(audit.send_times()) == 1


def test_missing_file_is_empty(tmp_path):
    audit = AuditLog(tmp_path / "nope" / "audit.jsonl")
    assert audit.entries() == [] and audit.sends_within(3600) == []
    assert audit.last_config_change() is None


def test_rotation_keeps_three_files(tmp_path):
    audit = AuditLog(tmp_path / "audit.jsonl", max_bytes=200)
    for i in range(40):
        audit.record("read", n=i)
    names = sorted(p.name for p in tmp_path.iterdir())
    assert names == ["audit.jsonl", "audit.jsonl.1", "audit.jsonl.2", "audit.jsonl.3"]
    assert all(p.stat().st_size < 200 + 100 for p in tmp_path.iterdir())
    # Newest entries are in the current file, then .1, .2, .3; nothing out of order.
    ns = []
    for name in ("audit.jsonl.3", "audit.jsonl.2", "audit.jsonl.1", "audit.jsonl"):
        ns += [e["n"] for e in lines_of(tmp_path / name)]
    assert ns == list(range(40 - len(ns), 40))


def test_rotation_carries_recent_sends_and_the_last_config_change(tmp_path):
    """Every reader (released versions too) needs only audit.jsonl for the rate limit, even
    while an agent pumps entries through many rotations within the hour."""
    audit = AuditLog(tmp_path / "audit.jsonl", max_bytes=300)
    old_send = {"ts": ago(hours=2), "event": "send", "outcome": "attempt"}
    change = {"ts": ago(hours=3), "event": "config_change", "actor": "human", "tool": None}
    write_lines(audit.path, [json.dumps(change), json.dumps(old_send)])
    audit.record("send", outcome="attempt", n=1)
    audit.record("send", outcome="attempt", n=2)
    for _ in range(50):
        audit.record("read")
    assert (tmp_path / "audit.jsonl.3").exists()
    assert len(audit.sends_within(3600)) == 2
    assert len(audit.send_times(strict=True)) == 2
    assert audit.last_config_change() == {"ts": change["ts"], "actor": "human", "tool": None}
    first = lines_of(audit.path)[:3]
    assert [e["event"] for e in first] == ["config_change", "send", "send"]
    assert all(e["carried"] is True for e in first)
    assert set(first[1]) == {"ts", "event", "carried"}  # trimmed: the full entry is in .1
    assert not any(e["ts"] == old_send["ts"] for e in lines_of(audit.path))


def test_last_config_change_is_carried_only_once(tmp_path):
    audit = AuditLog(tmp_path / "audit.jsonl", max_bytes=200)
    audit.record("config_change", actor="agent", tool="update_settings")
    for _ in range(30):
        audit.record("read")
    assert (tmp_path / "audit.jsonl.2").exists()
    changes = [e for e in audit.entries() if e["event"] == "config_change"]
    assert len(changes) == 1 and changes[0]["actor"] == "agent"


def test_failed_rotation_never_pushes_history_out(tmp_path, monkeypatch):
    audit = AuditLog(tmp_path / "audit.jsonl", max_bytes=10)
    for n in (1, 2, 3):
        write_lines(tmp_path / f"audit.jsonl.{n}", [json.dumps({"old": n})])
    write_lines(audit.path, [json.dumps({"ts": ago(hours=3), "event": "read"})])
    real = os.replace
    fails = [2]

    def flaky(src, dst):
        if Path(src).name == "audit.jsonl.tmp" and fails[0]:  # the swap fails
            fails[0] -= 1
            raise PermissionError("held by another program")
        real(src, dst)

    monkeypatch.setattr("accessible_line.audit.os.replace", flaky)
    for _ in range(3):
        audit._retry_at = None  # skip the retry delay
        audit.record("read")

    def first(n):
        return lines_of(tmp_path / f"audit.jsonl.{n}")[0]

    assert first(2) == {"old": 1} and first(3) == {"old": 2}  # only the oldest (.3) was dropped
    assert "old" not in first(1)
    assert not (tmp_path / "audit.jsonl.tmp").exists()


def test_failed_rotation_waits_before_trying_again(tmp_path, monkeypatch):
    audit = AuditLog(tmp_path / "audit.jsonl", max_bytes=10)
    audit.record("read")
    tries = []

    def refuse(src, _dst):
        tries.append(src)
        raise PermissionError("in use")

    monkeypatch.setattr("accessible_line.audit.os.replace", refuse)
    for _ in range(5):
        audit.record("read")
    assert len(tries) == 1  # ROTATE_RETRY must pass before the next try
    assert len(audit.entries()) == 6 and not (tmp_path / "audit.jsonl.1").exists()


def test_strict_read_fails_closed_when_another_process_holds_the_lock(tmp_path, monkeypatch):
    monkeypatch.setattr("accessible_line.audit.WRITE_TIMEOUT", 0.1)
    audit = AuditLog(tmp_path / "audit.jsonl")
    audit.record("send", outcome="attempt")
    other = AuditLog(audit.path)  # its own in-process lock: only the named mutex is shared
    holding, release = threading.Event(), threading.Event()

    def hold():
        with other._held() as ok:
            assert ok
            holding.set()
            release.wait(5)

    th = threading.Thread(target=hold)
    th.start()
    holding.wait(5)
    try:
        with pytest.raises(TimeoutError):
            audit.send_times(strict=True)
        assert len(audit.send_times()) == 1  # status: best effort, reads anyway
    finally:
        release.set()
        th.join()


def test_failed_swap_keeps_the_current_file(tmp_path, monkeypatch):
    """A failure after the old file moved puts it back: recent sends are never lost."""
    audit = AuditLog(tmp_path / "audit.jsonl", max_bytes=100)
    for _ in range(3):
        audit.record("send", outcome="attempt")
    real = os.replace

    def failing_swap(src, dst):
        if Path(src).name == "audit.jsonl.tmp":
            raise OSError("disk full")
        real(src, dst)

    monkeypatch.setattr("accessible_line.audit.os.replace", failing_swap)
    for link_ok in (True, False):  # NTFS hard link, or the rename fallback
        if not link_ok:
            monkeypatch.setattr("accessible_line.audit.os.link", failing_swap_link)
        audit._retry_at = None
        audit.record("read")
        assert len(audit.send_times()) == 3
        assert not (tmp_path / "audit.jsonl.1").exists()
        assert not (tmp_path / "audit.jsonl.tmp").exists()


def failing_swap_link(_src, _dst):
    raise OSError("no hard links here")


def test_rotation_without_hard_links(tmp_path, monkeypatch):
    monkeypatch.setattr("accessible_line.audit.os.link", failing_swap_link)
    audit = AuditLog(tmp_path / "audit.jsonl", max_bytes=100)
    audit.record("send", outcome="attempt")
    for _ in range(5):
        audit.record("read")
    assert (tmp_path / "audit.jsonl.1").exists()
    assert len(audit.send_times()) == 1


def test_a_huge_config_change_cannot_make_every_write_rotate(tmp_path):
    """An agent can put a long chat name into a settings diff: the carry is trimmed."""
    audit = AuditLog(tmp_path / "audit.jsonl", max_bytes=2000)
    audit.record("config_change", actor="agent", tool="set_chat_permission",
                 diff={"chats": {"after": "x" * 5000}})  # fmt: skip
    audit.record("read")
    assert (tmp_path / "audit.jsonl.1").exists()
    for _ in range(5):
        audit.record("read")
    assert not (tmp_path / "audit.jsonl.2").exists()
    assert audit.last_config_change() == {
        "ts": audit.entries()[0]["ts"], "actor": "agent", "tool": "set_chat_permission",
    }  # fmt: skip


def test_lone_surrogates_cannot_break_the_carry(tmp_path):
    audit = AuditLog(tmp_path / "audit.jsonl", max_bytes=100)
    bad = json.dumps({"ts": ago(minutes=1), "event": "send", "actor": "\ud800"})  # escaped
    write_lines(audit.path, [bad, *(json.dumps({"ts": ago(minutes=1)}) for _ in range(3))])
    audit.record("read")
    assert (tmp_path / "audit.jsonl.1").exists()
    assert len(audit.send_times()) == 1
