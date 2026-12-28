"""Scheduled messages (plan/010): store, transitions, Scheduler, MCP tools, mutexes."""

import json
import threading
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from accessible_line import schedule, server, winmutex
from accessible_line.audit import AuditLog
from accessible_line.config import ConfigStore, Settings, apply_updates
from accessible_line.errors import LineError
from accessible_line.gui import model
from accessible_line.gui.scheduler import Scheduler
from accessible_line.schedule import ScheduleStore
from accessible_line.worker import UiaWorker
from tests.fakes import FakeLine

T0 = datetime(2026, 12, 18, 1, 0, tzinfo=UTC)


def make(entries=(), due=T0 + timedelta(hours=1), approval=False, window=30, text="hello"):
    return schedule.create(tuple(entries), "Keep Memo", text, due, window, T0, approval)


# -- transitions -------------------------------------------------------------------------


def test_create_validates_time_window_and_cap():
    for due, window, detail in (
        (T0, 30, "future"),
        (T0 + timedelta(days=31), 30, "30 days"),
        (T0 + timedelta(hours=1), 0, "window"),
        (T0 + timedelta(hours=1), 241, "window"),
    ):
        with pytest.raises(LineError) as e:
            make(due=due, window=window)
        assert e.value.code == "invalid_schedule" and detail in (e.value.detail or "")
    entries: tuple = ()
    for _ in range(schedule.MAX_ACTIVE):
        entries, _e = make(entries)
    with pytest.raises(LineError):
        make(entries)


def test_create_state_depends_on_approval():
    _, e = make(approval=True)
    assert e.state == "pending_approval"
    _, e = make(approval=False)
    assert e.state == "scheduled" and e.due.tzinfo is UTC


def test_approve_bound_to_what_was_shown():
    entries, e = make(approval=True)
    seen = schedule.fingerprint(e)
    with pytest.raises(LineError) as err:
        schedule.approve(entries, e.id, "stale", T0)
    assert err.value.code == "schedule_changed"
    entries, changes = schedule.approve(entries, e.id, seen, T0)
    assert entries[0].state == "scheduled" and changes[0].after == "scheduled"


def test_approve_after_window_is_missed():
    entries, e = make(approval=True)
    late = e.window_end
    entries, _changes = schedule.approve(entries, e.id, schedule.fingerprint(e), late)
    assert entries[0].state == "missed" and entries[0].text == ""


def test_cancel_only_waiting():
    entries, e = make()
    entries, _ = schedule.cancel(entries, e.id, T0)
    assert entries[0].state == "cancelled" and entries[0].text == ""
    with pytest.raises(LineError) as err:
        schedule.cancel(entries, e.id, T0)
    assert err.value.code == "schedule_not_cancellable"
    with pytest.raises(LineError) as err:
        schedule.cancel(entries, "nope", T0)
    assert err.value.code == "schedule_not_found"


def test_due_claim_finish_sent():
    entries, e = make()
    assert schedule.due(entries, T0) == []
    at = e.due
    assert [x.id for x in schedule.due(entries, at)] == [e.id]
    entries, claimed = schedule.claim(entries, e.id, at)
    assert claimed is not None and claimed.state == "sending"
    assert schedule.claim(entries, e.id, at)[1] is None  # not twice
    entries, _changes = schedule.finish(entries, e.id, None, at)
    assert entries[0].state == "sent" and entries[0].text == "" and entries[0].finished == at


def test_claim_after_cancel_is_none():
    entries, e = make()
    entries, _ = schedule.cancel(entries, e.id, T0)
    assert schedule.claim(entries, e.id, e.due)[1] is None


@pytest.mark.parametrize(
    ("code", "state"),
    [("line_in_use", "scheduled"), ("config_invalid", "scheduled"), ("send_unknown", "unknown"),
     ("internal_error", "unknown"), ("not_allowed", "failed"), ("too_long", "failed")],
)  # fmt: skip
def test_finish_maps_codes(code, state):
    entries, e = make()
    entries, _ = schedule.claim(entries, e.id, e.due)
    entries, changes = schedule.finish(entries, e.id, code, e.due)
    assert entries[0].state == state and changes[0].after == state
    assert entries[0].last_code == code
    if state == "scheduled":
        assert entries[0].next_try == e.due + timedelta(minutes=1)
        assert entries[0].text == "hello"


def test_backoff_grows_and_caps():
    entries, e = make(window=240)
    now = e.due
    delays = []
    for _ in range(7):
        entries, _ = schedule.claim(entries, e.id, now)
        entries, _ = schedule.finish(entries, e.id, "line_in_use", now)
        nxt = entries[0].next_try
        delays.append(int((nxt - now).total_seconds() // 60))
        assert schedule.due(entries, now) == []  # not before next_try
        now = nxt
    assert delays == [1, 2, 4, 8, 15, 15, 15]


def test_housekeep_expires_prunes_and_orphans():
    entries, a = make(approval=True)
    entries, b = make(entries)
    entries, _ = schedule.claim(entries, b.id, b.due)
    late = a.window_end
    assert schedule.needs_housekeeping(entries, late)
    out, _changes = schedule.housekeep(entries, late, orphans=True)
    states = {e.id: e.state for e in out}
    assert states == {a.id: "missed", b.id: "unknown"}
    assert all(e.text == "" for e in out)
    pruned, _ = schedule.housekeep(out, late + schedule.KEEP_FINAL + timedelta(seconds=1))
    assert pruned == ()


# -- store -------------------------------------------------------------------------------


def test_store_roundtrip_and_update(tmp_path):
    store = ScheduleStore(tmp_path / "scheduled.json")
    assert store.load().entries == ()
    e = store.update(lambda es: make(es))
    loaded = store.load()
    assert loaded.writable and loaded.entries == (e,)
    doc = json.loads(store.path.read_text(encoding="utf-8"))
    assert doc["schema_version"] == schedule.SCHEMA_VERSION


def test_store_newer_version_is_read_only(tmp_path):
    store = ScheduleStore(tmp_path / "scheduled.json")
    e = store.update(lambda es: make(es))
    doc = json.loads(store.path.read_text(encoding="utf-8"))
    doc["schema_version"] = 99
    doc["entries"][0]["future_field"] = 1
    store.path.write_text(json.dumps(doc), encoding="utf-8")
    loaded = store.load()
    assert not loaded.writable and loaded.entries[0].id == e.id
    with pytest.raises(LineError) as err:
        store.update(lambda es: (es, None))
    assert err.value.code == "schedule_invalid"


def test_store_invalid_file(tmp_path):
    store = ScheduleStore(tmp_path / "scheduled.json")
    store.path.write_text("{not json", encoding="utf-8")
    with pytest.raises(LineError) as err:
        store.load()
    assert err.value.code == "schedule_invalid"


def test_store_concurrent_updates_all_land(tmp_path):
    store = ScheduleStore(tmp_path / "scheduled.json")
    errors = []

    def add():
        try:
            store.update(lambda es: make(es))
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=add) for _ in range(8)]
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    assert not errors and len(store.load().entries) == 8


def test_default_path_is_in_the_state_root(monkeypatch, _fake_profile):
    monkeypatch.delenv("ACCESSIBLE_LINE_CONFIG", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", "ignored")
    expected = _fake_profile / ".accessible-line" / "state" / "scheduled.json"
    assert schedule.default_schedule_path() == expected


# -- mutexes -----------------------------------------------------------------------------


def test_named_mutex_excludes_other_threads():
    name = f"Local\\accessible-line-test-{uuid.uuid4().hex}"
    held_by_other = threading.Event()
    release = threading.Event()

    def other():
        with winmutex.held(name, 1) as ok:
            assert ok
            held_by_other.set()
            release.wait(5)

    th = threading.Thread(target=other)
    th.start()
    held_by_other.wait(5)
    with winmutex.held(name, 0.1) as ok:
        assert not ok
    release.set()
    th.join()
    with winmutex.held(name, 1) as ok:
        assert ok


def test_line_mutex_busy_codes(tmp_path):
    name = f"Local\\accessible-line-test-{uuid.uuid4().hex}"
    fake = FakeLine()
    app = server.App(store=ConfigStore(tmp_path / "c.json"), audit=AuditLog(tmp_path / "a.jsonl"),
                     ui_call=lambda fn: fn(fake.ui()), line_mutex=name,
                     schedule=ScheduleStore(tmp_path / "s.json"))  # fmt: skip
    got = threading.Event()
    release = threading.Event()

    def other():
        with winmutex.held(name, 1):
            got.set()
            release.wait(10)

    th = threading.Thread(target=other)
    th.start()
    got.wait(5)
    try:
        for code in ("line_busy", "send_busy"):
            with pytest.raises(LineError) as err:
                app.ui(lambda ui: ui.status(), busy_code=code, line_lock=True)
            assert err.value.code == code
        # A pure read does not wait for the other process.
        assert app.ui(lambda ui: ui.status()).running is True
    finally:
        release.set()
        th.join()
    assert app.ui(lambda ui: ui.status()).running is True


def test_timed_out_call_keeps_then_releases_the_line_mutex(tmp_path):
    name = f"Local\\accessible-line-test-{uuid.uuid4().hex}"
    app = server.App(store=ConfigStore(tmp_path / "c.json"), audit=AuditLog(tmp_path / "a.jsonl"),
                     line_mutex=name, schedule=ScheduleStore(tmp_path / "s.json"))  # fmt: skip
    app._worker = UiaWorker(init=lambda: None)  # a real worker thread, without COM
    started, finish = threading.Event(), threading.Event()
    threads: list[str] = []

    def stuck(_ui):
        threads.append(threading.current_thread().name)
        started.set()
        finish.wait(10)

    def free_from_other_thread(timeout: float) -> bool:
        got: list[bool] = []

        def probe():
            with winmutex.held(name, timeout) as ok:
                got.append(ok)

        th = threading.Thread(target=probe)
        th.start()
        th.join()
        return got[0]

    app.ui(lambda _ui: None, line_lock=True)  # warm: the thread is up and taking calls
    try:
        with pytest.raises(LineError) as err:
            app.ui(stuck, timeout=1.0, line_lock=True)
        assert err.value.code == "timeout" and started.is_set()
        # The abandoned worker thread still runs the call: it still holds the LINE mutex.
        assert not free_from_other_thread(0.1)
    finally:
        finish.set()
    # Once that call returns, its own thread releases it (a Win32 mutex is thread-owned).
    assert free_from_other_thread(5)
    # The replacement worker thread takes and releases it as usual.
    assert app.ui(lambda _ui: threading.current_thread().name, line_lock=True) == "uia-worker"
    assert free_from_other_thread(1)
    assert threads == ["uia-worker"]
    app.close()


# -- MCP tools and the Scheduler ----------------------------------------------------------


@pytest.fixture
def senv(tmp_path):
    fake = FakeLine()
    fake.open_chat = "Keep Memo"
    store = ConfigStore(tmp_path / "config.json")
    store.path.write_text(json.dumps({
        "send_enabled": True, "auto_popout": False, "message_prefix": "[bot] ",
        "start_tray": False,
        "rate_limit": {"min_interval_sec": 0},
        "chats": [{"name": "Keep Memo", "send": True}, {"name": "Family"}],
    }))  # fmt: skip
    app = server.App(store=store, audit=AuditLog(tmp_path / "audit.jsonl"),
                     ui_call=lambda fn: fn(fake.ui()), line_mutex=None,
                     schedule=ScheduleStore(tmp_path / "scheduled.json"))  # fmt: skip
    server.set_app(app)
    yield fake, app
    server.set_app(None)


def soon(minutes=5):
    return (datetime.now(UTC) + timedelta(minutes=minutes)).isoformat()


def scheduler_for(app, clock):
    return Scheduler(app.store, app.schedule, app.audit, make_app=lambda: app, clock=clock)


def run_pass(sched):
    sched.tick()
    if sched._thread is not None:
        sched._thread.join(10)


def test_schedule_message_needs_approval_by_default(senv):
    _, app = senv
    out = server.schedule_message("Keep Memo", "see you", soon())
    assert out.state == "pending_approval" and out.text == "see you"
    assert out.local_time and out.utc_offset
    events = [e for e in app.audit.entries() if e["event"] == "schedule_created"]
    assert events and events[0]["length"] == len("see you")
    assert "see you" not in app.audit.path.read_text(encoding="utf-8")


def test_schedule_message_refusals(senv):
    with pytest.raises(ToolError) as e:
        server.schedule_message("Family", "hi", soon())
    assert str(e.value).startswith("not_allowed")
    with pytest.raises(ToolError) as e:
        server.schedule_message("Keep Memo", "two\tcells", soon())
    assert str(e.value).startswith("invalid_text")
    with pytest.raises(ToolError) as e:
        server.schedule_message("Keep Memo", "hi", "tomorrow at nine")
    assert str(e.value).startswith("invalid_schedule")


def test_schedule_message_stores_normalized_line_breaks(senv):
    _, app = senv
    out = server.schedule_message("Keep Memo", "\r\ntwo\r\nlines\r\n", soon())
    assert out.text == "two\nlines" and out.length == 9
    assert app.schedule.load().entries[0].text == "two\nlines"
    events = [e for e in app.audit.entries() if e["event"] == "schedule_created"]
    assert events[0]["length"] == 9


def test_naive_send_at_is_local_time(senv):
    local = (datetime.now() + timedelta(minutes=10)).replace(microsecond=0)
    out = server.schedule_message("Keep Memo", "hi", local.isoformat())
    assert datetime.fromisoformat(out.send_at_utc) == local.astimezone(UTC)


def test_approve_scheduled_is_human_only():
    with pytest.raises(LineError):
        apply_updates(Settings(), {"approve_scheduled": False})
    assert model.reset(Settings(approve_scheduled=False)).approve_scheduled is True


def test_list_and_cancel(senv):
    out = server.schedule_message("Keep Memo", "bye", soon())
    listed = server.list_scheduled_messages().scheduled
    assert [x.id for x in listed] == [out.id]
    server.cancel_scheduled_message(out.id)
    listed = server.list_scheduled_messages().scheduled
    assert listed[0].state == "cancelled" and listed[0].text is None
    with pytest.raises(ToolError) as e:
        server.cancel_scheduled_message(out.id)
    assert str(e.value).startswith("schedule_not_cancellable")


def test_scheduler_sends_approved_with_send_time_settings(senv):
    fake, app = senv
    out = server.schedule_message("Keep Memo", "at nine", soon())
    entry = app.schedule.load().entries[0]
    app.schedule.update(lambda es: schedule.approve(es, out.id, schedule.fingerprint(entry),
                                                    datetime.now(UTC)))  # fmt: skip
    # The prefix changes after scheduling: the send uses the settings at send time.
    s, digest, _ = app.store.load()
    app.store.save(s.model_copy(update={"message_prefix": "[later] "}), digest)
    due = entry.due
    sched = scheduler_for(app, lambda: due)
    run_pass(sched)
    assert fake.sent == [("Keep Memo", "[later] at nine")]
    e = app.schedule.load().entries[0]
    assert e.state == "sent" and e.text == ""
    sends = [x for x in app.audit.entries() if x["event"] == "send"]
    assert sends[0]["actor"] == "scheduled" and sends[0]["id"] == out.id


def test_scheduler_skips_pending_and_retries_blocked(senv):
    fake, app = senv
    s, digest, _ = app.store.load()
    app.store.save(s.model_copy(update={"approve_scheduled": False}), digest)
    out = server.schedule_message("Keep Memo", "later", soon())
    assert out.state == "scheduled"
    due = app.schedule.load().entries[0].due
    fake.open_chat = None  # the chat is not open: switch_disabled, retryable
    run_pass(scheduler_for(app, lambda: due))
    e = app.schedule.load().entries[0]
    assert e.state == "scheduled" and e.attempts == 1 and e.last_code == "switch_disabled"
    assert not [x for x in app.audit.entries() if x["event"] == "send"]  # rate not used up
    fake.open_chat = "Keep Memo"
    run_pass(scheduler_for(app, lambda: e.next_try))
    assert app.schedule.load().entries[0].state == "sent"


def test_scheduler_permission_revoked_fails(senv):
    fake, app = senv
    s, digest, _ = app.store.load()
    app.store.save(s.model_copy(update={"approve_scheduled": False}), digest)
    server.schedule_message("Keep Memo", "x", soon())
    s, digest, _ = app.store.load()
    app.store.save(s.model_copy(update={"send_enabled": False}), digest)
    due = app.schedule.load().entries[0].due
    run_pass(scheduler_for(app, lambda: due))
    e = app.schedule.load().entries[0]
    assert e.state == "failed" and e.last_code == "send_disabled" and fake.sent == []


def test_scheduler_start_marks_orphans_unknown(senv):
    _, app = senv
    app.schedule.update(lambda es: make(es))
    e = app.schedule.load().entries[0]
    app.schedule.update(lambda es: schedule.claim(es, e.id, e.due))
    scheduler_for(app, lambda: e.due)
    assert app.schedule.load().entries[0].state == "unknown"


def test_second_scheduler_is_inactive(senv):
    _, app = senv
    first = scheduler_for(app, lambda: T0)
    assert first.active
    second_active = []
    th = threading.Thread(
        target=lambda: second_active.append(scheduler_for(app, lambda: T0).active)
    )
    th.start()
    th.join()
    assert second_active == [False]


def test_tool_descriptions_carry_untrusted_note():
    assert server.UNTRUSTED_NOTE in server.SCHEDULE_DESCRIPTION


def test_tray_and_scheduler_import_without_uiautomation():
    import subprocess
    import sys

    code = (
        "import sys; sys.modules['uiautomation'] = None; "
        "import accessible_line.gui.tray, accessible_line.gui.scheduler, accessible_line.sending"
    )
    subprocess.run([sys.executable, "-c", code], check=True)


def test_naive_timestamps_in_file_are_invalid(tmp_path):
    store = ScheduleStore(tmp_path / "scheduled.json")
    store.update(lambda es: make(es))
    doc = json.loads(store.path.read_text(encoding="utf-8"))
    doc["entries"][0]["due"] = "2026-12-18T09:00:00"
    store.path.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(LineError) as err:
        store.load()
    assert err.value.code == "schedule_invalid"


def test_scheduler_takes_over_when_first_quits(senv):
    _, app = senv
    name = schedule.scheduler_mutex(app.schedule.path)
    holder = winmutex.NamedMutex(name)
    got, release = threading.Event(), threading.Event()

    def other():
        assert holder.acquire(1)
        got.set()
        release.wait(10)
        holder.release()

    th = threading.Thread(target=other)
    th.start()
    got.wait(5)
    sched = scheduler_for(app, lambda: T0)
    assert not sched.active
    release.set()
    th.join()
    sched.tick()
    assert sched.active


def test_scheduler_stop_starts_nothing_new(senv):
    fake, app = senv
    s, digest, _ = app.store.load()
    app.store.save(s.model_copy(update={"approve_scheduled": False}), digest)
    server.schedule_message("Keep Memo", "x", soon())
    due = app.schedule.load().entries[0].due
    sched = scheduler_for(app, lambda: due)
    sched.stop(timeout=1)
    run_pass(sched)
    assert fake.sent == [] and app.schedule.load().entries[0].state == "scheduled"


def test_unwritten_outcome_is_applied_next_tick(senv, monkeypatch):
    fake, app = senv
    s, digest, _ = app.store.load()
    app.store.save(s.model_copy(update={"approve_scheduled": False}), digest)
    server.schedule_message("Keep Memo", "x", soon())
    due = app.schedule.load().entries[0].due
    sched = scheduler_for(app, lambda: due)
    real = schedule.finish
    monkeypatch.setattr("accessible_line.gui.scheduler.time.sleep", lambda _s: None)

    def busy(*_a, **_k):
        raise LineError("schedule_busy")

    monkeypatch.setattr(schedule, "finish", busy)
    run_pass(sched)
    assert fake.sent and app.schedule.load().entries[0].state == "sending"
    monkeypatch.setattr(schedule, "finish", real)
    sched.tick()
    assert app.schedule.load().entries[0].state == "sent"
