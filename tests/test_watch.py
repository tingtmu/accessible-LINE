"""Watches (plan/019): store, transitions, unread_counts, Watcher, MCP tools (synthetic data)."""

import json
import threading
import time
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from accessible_line import server, watch
from accessible_line.audit import AuditLog
from accessible_line.config import ConfigStore
from accessible_line.errors import LineError
from accessible_line.gui.watcher import Watcher
from accessible_line.schedule import ScheduleStore
from accessible_line.watch import WatchStore
from tests.fakes import LINE_PID, MAIN_HWND, SECRET_CHAT, FakeLine

T0 = datetime(2026, 12, 19, 1, 0, tzinfo=UTC)
FAMILY = "Family, {n}, 4 people, Mom, dinner at 7?, December 7, 2026"
NO_BADGE = "Family, 4 people, Mom, dinner at 7?, December 7, 2026"


def make(entries=(), chat="Family", hours=24, baseline=None, paused=None):
    return watch.create(tuple(entries), chat, hours, T0, baseline, paused)


def mins(n):
    return T0 + timedelta(minutes=n)


# -- transitions -------------------------------------------------------------------------


def test_first_read_is_the_baseline_and_does_not_fire():
    _, w = make()
    w = watch.apply_poll(w, 3, mins(1))
    assert w.state == "watching" and w.last_unread == 3 and w.paused is None


def test_rise_fires_equal_or_drop_does_not():
    _, w = make(baseline=2)
    assert watch.apply_poll(w, 2, mins(1)).state == "watching"
    dropped = watch.apply_poll(w, 0, mins(1))
    assert dropped.state == "watching" and dropped.last_unread == 0
    fired = watch.apply_poll(w, 3, mins(1))
    assert fired.state == "replied" and fired.finished == mins(1)


def test_drop_then_rise_fires():
    _, w = make(baseline=4)
    w = watch.apply_poll(w, 0, mins(1))  # the user read it on the phone
    assert watch.apply_poll(w, 1, mins(2)).state == "replied"


@pytest.mark.parametrize("code", ["line_minimized", "chat_list_unavailable", "weird_code", None])
def test_codes_pause_and_resume_without_losing_the_baseline(code):
    _, w = make(baseline=2)
    paused = watch.apply_poll(w, code, mins(1))
    assert paused.state == "watching" and paused.last_unread == 2
    assert paused.paused == (code or "not_visible")
    resumed = watch.apply_poll(paused, 2, mins(2))
    assert resumed.paused is None and resumed.state == "watching"
    assert watch.apply_poll(paused, 3, mins(2)).state == "replied"  # rose while paused


def test_expiry_at_until_and_ended_watches_never_change():
    _, w = make(hours=1)
    assert watch.apply_poll(w, 9, w.until).state == "expired"
    entries, w = make(baseline=0)
    entries, _ = watch.cancel(entries, w.id, mins(1))
    assert watch.apply_poll(entries[0], 9, mins(2)).state == "cancelled"


def test_claim_after_cancel_cancel_wins():
    entries, w = make(baseline=0)
    entries, changes = watch.cancel(entries, w.id, mins(1))
    assert changes[0].after == "cancelled"
    entries, fired = watch.apply_polls(entries, {w.id: 5}, mins(2))
    assert fired == [] and entries[0].state == "cancelled"
    assert watch.cancel(entries, w.id, mins(3))[1] == []  # idempotent
    with pytest.raises(LineError) as err:
        watch.cancel(entries, "nope", mins(3))
    assert err.value.code == "watch_not_found"


def test_apply_polls_only_touches_polled_chats():
    entries, _ = make(chat="Family", baseline=0)
    entries, _ = make(entries, chat="Keep Memo", baseline=0)
    ids = {e.chat: e.id for e in entries}
    entries, fired = watch.apply_polls(entries, {ids["Family"]: 1}, mins(1))
    assert [w.chat for w in fired] == ["Family"]
    assert {w.chat: w.state for w in entries} == {"Family": "replied", "Keep Memo": "watching"}


def test_create_rules():
    entries: tuple = ()
    for h in (0, 169):
        with pytest.raises(LineError) as err:
            make(hours=h)
        assert err.value.code == "invalid_setting"
    for i in range(watch.MAX_ACTIVE):
        entries, _ = make(entries, chat=f"Chat {i}")
    with pytest.raises(LineError) as err:
        make(entries, chat="One more")
    assert err.value.code == "too_many_watches"
    with pytest.raises(LineError) as err:
        make(entries, chat="Chat 0")
    assert err.value.code == "already_watching"
    # An ended watch frees its slot and its chat.
    entries, _ = watch.cancel(entries, entries[0].id, T0)
    entries, _ = make(entries, chat="Chat 0")
    assert sum(e.state == "watching" for e in entries) == watch.MAX_ACTIVE


def test_housekeep_expires_and_prunes():
    entries, a = make(chat="A", hours=1)
    entries, b = make(entries, chat="B", hours=48)
    late = T0 + timedelta(hours=2)
    entries, changes = watch.housekeep(entries, late)
    assert [(c.id, c.after) for c in changes] == [(a.id, "expired")]
    assert watch.needs_housekeeping(entries, late + watch.KEEP_FINAL + timedelta(minutes=1))
    entries, _ = watch.housekeep(entries, late + watch.KEEP_FINAL + timedelta(minutes=1))
    assert [e.id for e in entries] == [b.id]


# -- store -----------------------------------------------------------------------------------


def test_store_roundtrip_newer_version_and_invalid(tmp_path):
    store = WatchStore(tmp_path / "watches.json")
    assert store.load().entries == ()
    w = store.update(lambda es: make(es))
    assert store.load().entries == (w,)
    doc = json.loads(store.path.read_text(encoding="utf-8"))
    assert doc["schema_version"] == watch.SCHEMA_VERSION
    doc["schema_version"] = 99
    doc["entries"][0]["future_field"] = 1
    store.path.write_text(json.dumps(doc), encoding="utf-8")
    assert not store.load().writable and store.load().entries[0].id == w.id
    with pytest.raises(LineError) as err:
        store.update(lambda es: (es, None))
    assert err.value.code == "watch_invalid"
    store.path.write_text("{not json", encoding="utf-8")
    with pytest.raises(LineError) as err:
        store.load()
    assert err.value.code == "watch_invalid"


def test_store_concurrent_writers_all_land_and_cap_holds(tmp_path):
    store = WatchStore(tmp_path / "watches.json")
    errors = []

    def add(i):
        try:
            store.update(lambda es: make(es, chat=f"Chat {i}"))
        except LineError as exc:
            errors.append(exc.code)

    threads = [threading.Thread(target=add, args=(i,)) for i in range(8)]
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    assert len(store.load().entries) == watch.MAX_ACTIVE
    assert errors == ["too_many_watches"] * 3


def test_default_path_is_next_to_scheduled_json(monkeypatch, tmp_path):
    monkeypatch.setenv("ACCESSIBLE_LINE_CONFIG", str(tmp_path / "config.json"))
    assert watch.default_watch_path() == tmp_path / "watches.json"


# -- unread_counts -----------------------------------------------------------------------------


def test_unread_counts_badge_no_badge_missing_and_ambiguous():
    fake = FakeLine()
    fake.rows[1] = FAMILY.format(n=3)
    fake.rows.append("Twin, 2, hi, December 8, 2026")
    fake.rows.append("Twin, 5, hello, December 8, 2026")
    out = fake.ui().unread_counts(["Keep Memo", "Family", "Absent", "Twin"])
    assert out == {"Keep Memo": 0, "Family": 3, "Absent": None, "Twin": None}


def test_unread_counts_never_returns_other_chats():
    fake = FakeLine()
    out = fake.ui().unread_counts(["Family"])
    assert list(out) == ["Family"] and SECRET_CHAT not in json.dumps(out)


def test_unread_counts_window_states():
    fake = FakeLine()
    fake.iconic = True
    with pytest.raises(LineError) as err:
        fake.ui().unread_counts(["Family"])
    assert err.value.code == "line_minimized"
    fake.iconic, fake.visible = False, False
    with pytest.raises(LineError) as err:
        fake.ui().unread_counts(["Family"])
    assert err.value.code == "line_hidden"


def test_unread_counts_search_hides_rows():
    fake = FakeLine()
    fake.search = "Keep"  # the chat list is filtered by the search box
    assert fake.ui().unread_counts(["Keep Memo", "Family"]) == {"Keep Memo": 0, "Family": None}


# -- the Watcher ------------------------------------------------------------------------------


@pytest.fixture
def env(tmp_path):
    fake = FakeLine()
    fake.rows[1] = FAMILY.format(n=1)
    store = ConfigStore(tmp_path / "config.json")
    store.path.write_text(json.dumps({
        "start_tray": False,
        "chats": [{"name": "Keep Memo"}, {"name": "Family"}, {"name": "Sendonly", "read": False,
                                                              "send": True}],
    }))  # fmt: skip
    app = server.App(
        line_mutex=None, store=store, audit=AuditLog(tmp_path / "audit.jsonl"),
        schedule=ScheduleStore(tmp_path / "scheduled.json"),
        ui_call=lambda fn: fn(fake.ui()),
    )  # fmt: skip
    server.set_app(app)
    yield fake, app
    server.set_app(None)


def watcher_for(app, clock, interval=0.0):
    return Watcher(app.store, app.watches, app.audit, make_app=lambda: app, clock=clock,
                   interval=interval)  # fmt: skip


def run_pass(w):
    w.tick()
    if w._thread is not None:
        w._thread.join(10)


def audit_events(app, name):
    return [e for e in app.audit.entries() if e["event"] == name]


def test_watcher_fires_once_and_toasts_the_chat_name_only(env):
    fake, app = env
    server.watch_chat("Family")  # baseline 1
    now = [T0]
    w = watcher_for(app, lambda: now[0])
    run_pass(w)  # no change
    assert w.take_replied() == [] and app.watches.load().entries[0].state == "watching"
    fake.rows[1] = FAMILY.format(n=2)
    now[0] = mins(1)
    run_pass(w)
    assert w.take_replied() == ["Family"] and w.take_replied() == []
    assert app.watches.load().entries[0].state == "replied"
    fake.rows[1] = FAMILY.format(n=9)
    now[0] = mins(2)
    run_pass(w)  # one-shot
    assert w.take_replied() == []
    (ev,) = audit_events(app, "watch_replied")
    assert ev["chat"] == "Family" and ev["actor"] == "watcher"
    assert set(ev) == {"ts", "event", "actor", "chat", "id"}  # no text, no sender


def test_watcher_keeps_the_entries_it_read_for_the_window(env):
    _fake, app = env
    server.watch_chat("Family")
    w = watcher_for(app, lambda: T0)
    assert w.entries == ()
    w.tick()
    assert [e.chat for e in w.entries] == ["Family"]


def test_watcher_polls_at_its_interval_and_only_while_active(env):
    fake, app = env
    now = [T0]
    polls = []
    real = fake.ui

    def counting(*a, **k):
        polls.append(1)
        return real(*a, **k)

    fake.ui = counting  # type: ignore[method-assign]
    w = watcher_for(app, lambda: now[0], interval=20.0)
    run_pass(w)
    assert polls == []  # nothing watched: LINE is not touched
    server.watch_chat("Family")
    polls.clear()
    run_pass(w)
    run_pass(w)  # within 20 s: skipped
    assert len(polls) == 1
    now[0] = T0 + timedelta(seconds=21)
    run_pass(w)
    assert len(polls) == 2


def test_watcher_pauses_on_codes_and_resumes(env):
    fake, app = env
    server.watch_chat("Family")
    w = watcher_for(app, lambda: T0)
    fake.iconic = True
    run_pass(w)
    e = app.watches.load().entries[0]
    assert e.state == "watching" and e.paused == "line_minimized" and e.last_unread == 1
    fake.iconic = False
    fake.rows[1] = FAMILY.format(n=2)  # rose while paused
    run_pass(w)
    assert app.watches.load().entries[0].state == "replied"
    assert w.take_replied() == ["Family"]


def test_numeric_preview_is_not_a_badge(env):
    fake, app = env
    # "<N>, <date>" with no preview text: a message that is just "88", not 88 unread.
    fake.rows.append("Alice, 88, December 8, 2026")
    assert fake.ui().unread_counts(["Alice"]) == {"Alice": 0}
    fake.rows[-1] = "Alice, 88, hi there, December 8, 2026"  # a real badge has a preview
    assert fake.ui().unread_counts(["Alice"]) == {"Alice": 88}
    # Both directions: a numeric preview must not hide a real reply nor fake one.
    fake.rows[-1] = "Alice, 88, December 8, 2026"
    server.set_app(app)
    app.store.path.write_text(json.dumps({"start_tray": False, "chats": [{"name": "Alice"}]}))
    server.watch_chat("Alice")  # baseline 0
    w = watcher_for(app, lambda: T0)
    run_pass(w)
    assert app.watches.load().entries[0].state == "watching"  # no false fire
    fake.rows[-1] = "Alice, 1, 99, December 8, 2026"  # unread 1 with the preview "99"
    run_pass(w)
    assert app.watches.load().entries[0].state == "replied"  # no missed reply


def enter(fake, hwnd):
    """The user goes to a LINE window (popped-out windows are 10, 11...)."""
    fake.fg_pid, fake.fg_hwnd = LINE_PID, hwnd


def leave(fake):
    fake.fg_pid, fake.fg_hwnd = 999, None


@pytest.mark.parametrize("group", [False, True])
def test_unread_counts_popped_out_pauses_only_while_the_user_is_in_it(env, group):
    fake, _ = env
    if group:
        fake.groups["Family"] = "4 people"
    fake.popped += ["Keep Memo", "Family"]
    names = ["Keep Memo", "Family"]
    fake.rows[1] = NO_BADGE
    assert fake.ui().unread_counts(names) == {"Keep Memo": 0, "Family": 0}  # behind (plan/027)
    enter(fake, 11)
    assert fake.ui().unread_counts(names) == {"Keep Memo": 0, "Family": "chat_open"}
    fake.rows[1] = FAMILY.format(n=2)  # in front but still unread: the count is right
    assert fake.ui().unread_counts(names) == {"Keep Memo": 0, "Family": 2}


@pytest.mark.parametrize("group", [False, True])
def test_unread_counts_shown_in_main_pauses_only_while_the_user_is_in_it(env, group):
    fake, _ = env
    if group:
        fake.groups["Family"] = "4 people"
    fake.rows[1] = NO_BADGE
    fake.open_chat = "Family"
    assert fake.ui().unread_counts(["Family"]) == {"Family": 0}
    enter(fake, MAIN_HWND)
    assert fake.ui().unread_counts(["Family"]) == {"Family": "chat_open"}
    fake.rows[1] = FAMILY.format(n=1)
    assert fake.ui().unread_counts(["Family"]) == {"Family": 1}
    fake.rows[1] = NO_BADGE
    fake.open_chat = "Keep Memo"  # the user is in LINE, in another chat
    assert fake.ui().unread_counts(["Family"]) == {"Family": 0}


def test_watcher_fires_while_the_chat_is_popped_out_behind_other_windows(env):
    fake, app = env
    fake.popped.append("Family")
    fake.rows[1] = NO_BADGE
    out = server.watch_chat("Family")
    assert out.paused is None and "already_unread" not in out.warnings
    w = watcher_for(app, lambda: T0)
    run_pass(w)
    fake.rows[1] = FAMILY.format(n=1)
    run_pass(w)
    run_pass(w)
    assert app.watches.load().entries[0].state == "replied"
    assert w.take_replied() == ["Family"]


def test_watch_chat_warns_about_messages_that_are_already_unread(env):
    _fake, app = env  # Family has 1 unread
    assert "already_unread" in server.watch_chat("Family").warnings
    run_pass(watcher_for(app, lambda: T0))
    assert app.watches.load().entries[0].state == "watching"  # they do not fire it


def test_list_watches_reports_chat_open_seen_during_the_wait(env, monkeypatch):
    """The user came and left within one wait: a reply they saw never fires the watch."""
    fake, app = env
    fake.popped.append("Family")
    fake.rows[1] = NO_BADGE
    server.watch_chat("Family")
    w = watcher_for(app, lambda: T0)
    clock = [0.0]

    def sleep(d):
        clock[0] += d
        if clock[0] == 10:
            enter(fake, 10)
            run_pass(w)
        elif clock[0] == 20:
            leave(fake)
            run_pass(w)

    monkeypatch.setattr(server, "time", SimpleNamespace(monotonic=lambda: clock[0], sleep=sleep))
    listed = server.list_watches(wait_seconds=30)
    assert listed.watches[0].paused is None and listed.warnings == ["chat_open"]
    assert server.list_watches().warnings == []


def test_watcher_row_not_shown_pauses(env):
    fake, app = env
    server.watch_chat("Family")
    fake.rows.pop(1)
    run_pass(watcher_for(app, lambda: T0))
    assert app.watches.load().entries[0].paused == "not_visible"


def test_watch_created_while_the_user_is_in_the_chat_fires_after_they_leave(env):
    fake, app = env
    fake.popped.append("Family")
    fake.rows[1] = NO_BADGE
    enter(fake, 10)
    out = server.watch_chat("Family")
    assert "chat_open" in out.warnings and app.watches.load().entries[0].last_unread == 0
    leave(fake)
    fake.rows[1] = FAMILY.format(n=1)  # before the first poll
    run_pass(watcher_for(app, lambda: T0))
    assert app.watches.load().entries[0].state == "replied"


def test_watcher_pauses_while_the_user_is_in_the_chat_then_resumes_from_zero(env):
    fake, app = env
    fake.rows[1] = FAMILY.format(n=3)
    server.watch_chat("Family")  # baseline 3
    w = watcher_for(app, lambda: T0)
    fake.open_chat = "Family"  # shown in the main window
    enter(fake, MAIN_HWND)
    fake.rows[1] = NO_BADGE  # LINE marked them read
    run_pass(w)
    e = app.watches.load().entries[0]
    assert e.paused == "chat_open" and e.last_unread == 0
    leave(fake)
    fake.rows[1] = FAMILY.format(n=1)  # below the old baseline
    run_pass(w)
    assert app.watches.load().entries[0].state == "replied"


def test_watch_chat_fails_when_line_cannot_be_read_at_all(env):
    fake, app = env
    fake.iconic = True
    with pytest.raises(ToolError) as err:
        server.watch_chat("Family")
    assert str(err.value).startswith("line_minimized")
    fake.iconic, fake.visible = False, False
    with pytest.raises(ToolError) as err:
        server.watch_chat("Family")
    assert str(err.value).startswith("line_hidden")
    assert app.watches.load().entries == ()


def test_stale_poll_never_touches_a_recreated_watch(env):
    fake, app = env
    first = server.watch_chat("Family")  # baseline 1
    w = watcher_for(app, lambda: T0)
    real = app.unread

    def unread_then_swap(names):
        app.unread = real  # type: ignore[method-assign]
        out = real(names)  # the read: Family has 1 unread
        server.cancel_watch(first.id)  # meanwhile: cancelled and watched again...
        fake.rows[1] = NO_BADGE
        server.watch_chat("Family")  # ...with a new baseline of 0
        return {**out, "Family": 5}  # the stale result must not fire the new watch

    app.unread = unread_then_swap  # type: ignore[method-assign]
    run_pass(w)
    app.unread = real  # type: ignore[method-assign]
    states = [(e.id == first.id, e.state) for e in app.watches.load().entries]
    assert states == [(True, "cancelled"), (False, "watching")]
    assert w.take_replied() == []


def test_many_replies_make_one_toast():
    from accessible_line.gui.tray import watch_toast

    assert "Family" in watch_toast(["Family"])
    many = watch_toast(["A", "B", "C"])
    assert "3" in many and "A" not in many


def test_tray_poll_drains_watch_toasts_once():
    from accessible_line.gui.tray import TrayApp

    sent = []
    tray = SimpleNamespace(
        root=SimpleNamespace(after=lambda *a: None),
        scheduler=SimpleNamespace(tick=lambda: None),
        watcher=SimpleNamespace(tick=lambda: None, take_replied=lambda: ["A", "B"]),
        icon=SimpleNamespace(visible=True),
        notify=lambda *a, **_k: sent.append(a),
        welcome=False, updated=False, _poll=lambda: None, window=None,
        _poll_schedule=lambda: None, _update_badge=lambda: None,
        store=SimpleNamespace(path=None), digest=None, count=0,
    )  # fmt: skip
    import accessible_line.gui.tray as tray_mod

    orig = tray_mod.model.file_digest
    tray_mod.model.file_digest = lambda _p: None  # same as tray.digest: nothing else to do
    try:
        TrayApp._poll(tray)  # type: ignore[arg-type]
    finally:
        tray_mod.model.file_digest = orig
    assert len(sent) == 1 and "2" in sent[0][0]


def test_watcher_cancels_a_watch_whose_chat_lost_read(env):
    _, app = env
    server.watch_chat("Family")
    server.watch_chat("Keep Memo")
    data = json.loads(app.store.path.read_text())
    data["chats"] = [c for c in data["chats"] if c["name"] != "Family"]
    app.store.path.write_text(json.dumps(data))
    run_pass(watcher_for(app, lambda: T0))
    states = {e.chat: e.state for e in app.watches.load().entries}
    assert states == {"Family": "cancelled", "Keep Memo": "watching"}
    (ev,) = audit_events(app, "watch_cancelled")
    assert ev["actor"] == "watcher" and ev["chat"] == "Family"


def test_watcher_cancels_a_watch_whose_read_awaits_the_review(env):
    _, app = env
    server.watch_chat("Family")
    server.set_chat_permission("Family", read=False)
    server.set_chat_permission("Family", read=True)
    run_pass(watcher_for(app, lambda: T0))
    assert [e.state for e in app.watches.load().entries] == ["cancelled"]


def test_second_watcher_is_inactive_until_the_first_quits(env):
    _, app = env
    first = watcher_for(app, lambda: T0)
    assert first.active
    seen = []
    th = threading.Thread(target=lambda: seen.append(watcher_for(app, lambda: T0).active))
    th.start()
    th.join()
    assert seen == [False]
    assert server._watcher_running(app)


def test_watcher_expires_watches_and_never_raises(env):
    _, app = env
    server.watch_chat("Family", hours=1)
    w = watcher_for(app, lambda: datetime.now(UTC) + timedelta(hours=2))
    w.tick()
    assert app.watches.load().entries[0].state == "expired"
    app.watches.path.write_text("{bad", encoding="utf-8")
    w.tick()  # watch_invalid: logged, not raised


def test_watcher_and_store_import_without_uiautomation():
    import subprocess
    import sys

    code = (
        "import sys; sys.modules['uiautomation'] = None; "
        "import accessible_line.gui.tray, accessible_line.gui.watcher, accessible_line.watch"
    )
    subprocess.run([sys.executable, "-c", code], check=True)


# -- MCP tools -----------------------------------------------------------------------------------


def test_watch_chat_permissions(env):
    _, app = env
    for name in (SECRET_CHAT, "Sendonly"):
        with pytest.raises(ToolError) as e:
            server.watch_chat(name)
        assert str(e.value).startswith("not_allowed")
    with pytest.raises(ToolError) as e:
        server.watch_chat("Family", hours=0)
    assert str(e.value).startswith("invalid_setting")
    assert app.watches.load().entries == ()


def test_watch_chat_creates_with_baseline_audit_and_tray_warning(env):
    _, app = env
    out = server.watch_chat("Family", hours=2)
    assert out.state == "watching" and out.warnings == ["already_unread", "tray_not_running"]
    e = app.watches.load().entries[0]
    assert e.last_unread == 1 and e.until - e.created == timedelta(hours=2)
    (ev,) = audit_events(app, "watch_created")
    assert ev["chat"] == "Family" and ev["actor"] == "agent"
    with pytest.raises(ToolError) as err:
        server.watch_chat("Family")
    assert str(err.value).startswith("already_watching")


def test_watch_chat_caps_and_warns_not_visible(env):
    fake, app = env
    fake.rows.pop(1)
    assert "not_visible" in server.watch_chat("Family").warnings
    assert app.watches.load().entries[0].last_unread == 0  # LINE readable, no badge: baseline 0
    for i in range(4):
        data = json.loads(app.store.path.read_text())
        data["chats"].append({"name": f"Extra {i}"})
        app.store.path.write_text(json.dumps(data))
        server.watch_chat(f"Extra {i}")
    with pytest.raises(ToolError) as err:
        server.watch_chat("Keep Memo")
    assert str(err.value).startswith("too_many_watches")


def test_list_watches_never_touches_line(env):
    _, app = env
    out = server.watch_chat("Family")
    app._ui_call = lambda fn: pytest.fail("list_watches touched LINE")
    listed = server.list_watches()
    assert [w.id for w in listed.watches] == [out.id]
    assert listed.watcher_running is False and listed.warnings == ["tray_not_running"]
    assert "text" not in listed.model_dump_json()


def test_list_watches_reports_pause_codes_and_running_tray(env):
    fake, app = env
    server.watch_chat("Family")
    watcher = watcher_for(app, lambda: T0)
    fake.iconic = True
    run_pass(watcher)
    listed = server.list_watches()
    assert listed.watcher_running is True
    assert listed.warnings == ["line_minimized"] and listed.watches[0].paused == "line_minimized"


def test_list_watches_wait_is_capped_and_skipped_when_idle(env, monkeypatch):
    _, _app = env
    clock = [0.0]
    monkeypatch.setattr(server, "time", SimpleNamespace(
        monotonic=lambda: clock[0], sleep=lambda d: clock.__setitem__(0, clock[0] + d),
    ))  # fmt: skip
    server.list_watches(wait_seconds=999)
    assert clock[0] == 0  # nothing active: no waiting
    server.watch_chat("Family")
    server.list_watches(wait_seconds=999)
    assert clock[0] == 0  # no Watcher running: answers at once
    _w = watcher_for(_app, lambda: T0)
    server.list_watches(wait_seconds=999)
    assert server.WAIT_MAX <= clock[0] <= server.WAIT_MAX + server.WAIT_STEP
    clock[0] = 0
    server.list_watches(wait_seconds=-5)
    assert clock[0] == 0


def test_list_watches_wait_returns_when_a_watch_changes(env):
    _, app = env
    out = server.watch_chat("Family")
    _w = watcher_for(app, lambda: T0)
    timer = threading.Timer(0.6, lambda: app.watches.update(
        lambda es: watch.cancel(es, out.id, datetime.now(UTC))))  # fmt: skip
    timer.start()
    start = time.monotonic()
    listed = server.list_watches(wait_seconds=30)
    timer.join()
    assert time.monotonic() - start < 10
    assert listed.watches[0].state == "cancelled"


def test_cancel_watch(env):
    _, app = env
    out = server.watch_chat("Family")
    res = server.cancel_watch(out.id)
    assert res.state == "cancelled"
    assert server.cancel_watch(out.id).state == "cancelled"  # idempotent
    assert len(audit_events(app, "watch_cancelled")) == 1  # written from the update's own result
    with pytest.raises(ToolError) as err:
        server.cancel_watch("nope")
    assert str(err.value).startswith("watch_not_found")


def test_watch_tool_description_carries_the_notes():
    assert server.UNTRUSTED_NOTE in server.WATCH_DESCRIPTION
    assert "not its text" in server.WATCH_DESCRIPTION or "never its text" in (
        server.WATCH_DESCRIPTION
    )


def test_list_watches_wait_survives_a_busy_store(env, monkeypatch):
    _, app = env
    server.watch_chat("Family")
    _w = watcher_for(app, lambda: T0)
    calls = [0]
    real = server._load_watches

    def flaky(a):
        calls[0] += 1
        if calls[0] == 2:
            raise LineError("watch_busy")
        return real(a)

    monkeypatch.setattr(server, "_load_watches", flaky)
    clock = [0.0]
    monkeypatch.setattr(server, "time", SimpleNamespace(
        monotonic=lambda: clock[0], sleep=lambda d: clock.__setitem__(0, clock[0] + d),
    ))  # fmt: skip
    assert server.list_watches(wait_seconds=2).watcher_running is True
    assert calls[0] > 2
