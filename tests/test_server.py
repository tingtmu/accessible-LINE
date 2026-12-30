import json
import logging
import subprocess
import sys
import threading
from datetime import UTC, datetime

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from accessible_line import server
from accessible_line.audit import AuditLog
from accessible_line.config import ChatRule, ConfigStore
from accessible_line.results import ChatPermissions
from accessible_line.schedule import ScheduleStore
from tests.fakes import SECRET_CHAT, FakeLine


@pytest.fixture(autouse=True)
def fixed_line_version(monkeypatch):
    """Hermetic: never read the real LINE's version in unit tests."""
    monkeypatch.setattr(server.winapi, "line_version", lambda: "26.6.0.4004")


@pytest.fixture
def env(tmp_path):
    fake = FakeLine()
    store = ConfigStore(tmp_path / "config.json")
    store.path.write_text(
        json.dumps(
            {
                "send_enabled": False,
                "auto_popout": False,
                "read_opens_chat": True,
                "switch_main_chat": True,
                "chats": [{"name": "Keep Memo"}, {"name": "Family"}],
            }
        )
    )
    app = server.App(
        line_mutex=None,
        schedule=ScheduleStore(tmp_path / "scheduled.json"),
        store=store,
        audit=AuditLog(tmp_path / "audit.jsonl"),
        ui_call=lambda fn: fn(fake.ui()),
    )
    server.set_app(app)
    yield fake, app
    server.set_app(None)


def test_status(env):
    _, _app = env
    out = server.get_status()
    assert out.settings.send_enabled is False
    assert [c.name for c in out.settings.chats] == ["Keep Memo", "Family"]
    assert out.line.running is True
    assert out.send_message_available is True
    assert out.sends_blocked_by_review is False
    assert out.next_send_allowed_in_sec == 0
    assert out.line.version == "26.6.0.4004"
    assert out.line.support == "supported" and out.line.warning is None


def test_status_warns_on_untested_or_unknown_version(env, monkeypatch):
    monkeypatch.setattr(server.winapi, "line_version", lambda: "27.1.0.1")
    line = server.get_status().line
    assert line.running is True and line.support == "untested" and line.warning
    monkeypatch.setattr(server.winapi, "line_version", lambda: None)
    line = server.get_status().line
    assert line.support == "unknown" and line.version is None and line.warning


def test_status_reports_unrecognized_layout(env):
    fake, _app = env
    from accessible_line.line_ui import MAIN_CLASS

    fake.class_aliases = {MAIN_CLASS: "Renamed"}
    assert server.get_status().line.main_window == "unrecognized"


def test_list_never_leaks_other_chats(env):
    out = server.list_allowed_chats()
    text = out.model_dump_json()
    assert SECRET_CHAT not in text and "secret plans" not in text
    assert {c.name for c in out.chats} == {"Keep Memo", "Family"}
    assert out.chats[1].permissions == ChatPermissions(
        read=True, send=False, group=False, attachments=False
    )


def test_read_not_allowed(env):
    with pytest.raises(ToolError) as e:
        server.read_messages(SECRET_CHAT)
    assert str(e.value).startswith("not_allowed")
    assert SECRET_CHAT not in str(e.value)


def test_read_switch_and_audit_has_no_content(env):
    _fake, app = env
    out = server.read_messages("Family", limit=500)
    assert out.source == "main_window_switched"
    assert out.messages[0].untrusted_text == "Mom, dinner at 7?"
    audit = app.audit.path.read_text(encoding="utf-8")
    assert "dinner" not in audit and SECRET_CHAT not in audit


def test_switching_is_off_by_default():
    from accessible_line.config import Settings

    s = Settings()
    assert s.read_opens_chat is False and s.switch_main_chat is False


def test_read_respects_read_opens_chat(env):
    server.update_settings({"read_opens_chat": False})
    with pytest.raises(ToolError) as e:
        server.read_messages("Family")
    assert str(e.value).startswith("switch_disabled")


def test_unexpected_exception_is_scrubbed(env, caplog):
    _, app = env

    def boom(_fn):
        raise KeyError(f"element {SECRET_CHAT} vanished")

    app._ui_call = boom
    with caplog.at_level(logging.DEBUG), pytest.raises(ToolError) as e:
        server.list_allowed_chats()
    assert str(e.value).startswith("internal_error")
    assert SECRET_CHAT not in str(e.value) and SECRET_CHAT not in caplog.text


def test_widening_is_flagged_and_recorded(env):
    _, _app = env
    out = server.update_settings({"send_enabled": True})
    assert out.warning.startswith("⚠️")
    assert out.diff["send_enabled"].before is False and out.diff["send_enabled"].after is True
    s = server.get_status()
    assert any("send_enabled enabled" in x for x in s.settings.agent_changes_to_review)
    assert s.last_config_change.actor == "agent"


def test_narrowing_has_no_warning(env):
    out = server.update_settings({"rate_limit": {"per_hour": 5}})
    assert out.warning is None and out.changed
    assert server.update_settings({"rate_limit": {"per_hour": 5}}).changed is False


def test_agent_cannot_edit_review_list(env):
    with pytest.raises(ToolError) as e:
        server.update_settings({"agent_changes_to_review": []})
    assert str(e.value).startswith("invalid_setting")


def test_set_chat_permission_name_cap(env):
    from accessible_line.config import MAX_CHAT_NAME

    server.set_chat_permission("x" * MAX_CHAT_NAME)  # at the cap: accepted
    with pytest.raises(ToolError) as e:
        server.set_chat_permission("x" * (MAX_CHAT_NAME + 1))
    assert "invalid_setting" in str(e.value)


def test_long_named_chat_can_still_be_narrowed_or_removed(env):
    from accessible_line.config import MAX_CHAT_NAME

    _fake, app = env
    long = "x" * (MAX_CHAT_NAME + 20)
    s, digest, _ = app.store.load()
    app.store.save(
        s.model_copy(update={"chats": [*s.chats, ChatRule(name=long, send=True)]}), digest
    )
    server.set_chat_permission(long, read=True, send=False)
    assert server.get_app().store.load()[0].rule(long).send is False
    server.set_chat_permission(long, remove=True)
    assert server.get_app().store.load()[0].rule(long) is None


def test_update_settings_refuses_redact_messages(env):
    with pytest.raises(ToolError) as e:
        server.update_settings({"redact_messages": False})
    assert "invalid_setting" in str(e.value)
    assert server.get_app().store.load()[0].redact_messages is True


def test_set_chat_permission_add_and_remove(env):
    out = server.set_chat_permission("New Chat", read=True)
    assert out.warning and out.diff["chats[New Chat]"].after == {
        "read": True,
        "send": False,
        "group": False,
        "attachments": False,
    }
    out = server.set_chat_permission("New Chat", remove=True)
    assert out.warning is None
    assert all(c.name != "New Chat" for c in out.settings.chats)


def test_human_edit_is_audited(env):
    _, app = env
    server.get_status()
    data = json.loads(app.store.path.read_text())
    data["switch_main_chat"] = False
    app.store.path.write_text(json.dumps(data))
    s = server.get_status()
    assert s.settings.switch_main_chat is False
    assert s.last_config_change.actor == "human"


def test_server_imports_without_uiautomation():
    code = "import sys; sys.modules['uiautomation'] = None; import accessible_line.server"
    subprocess.run([sys.executable, "-c", code], check=True)


def test_status_survives_invalid_config(env):
    _, app = env
    app.store.path.write_text("{not json")
    out = server.get_status()
    assert out.settings_error.startswith("config_invalid")
    wire = out.model_dump(mode="json")
    assert wire["config_path"] and wire["line"]["running"] is True
    assert not {"settings", "ready_to_send", "sends_blocked_by_review"} & wire.keys()


def test_duplicate_chat_names_rejected(env):
    _, app = env
    app.store.path.write_text(json.dumps({"chats": [{"name": "A"}, {"name": "A"}]}))
    with pytest.raises(ToolError) as e:
        server.list_allowed_chats()
    assert str(e.value).startswith("config_invalid")


def test_own_write_not_audited_as_human(env):
    _, app = env
    server.get_status()
    server.update_settings({"message_prefix": "[bot] "})
    server.get_status()
    actors = [e.get("actor") for e in app.audit.entries() if e["event"] == "config_change"]
    assert actors == ["agent"]


def test_widening_audit_written_only_after_save(env, monkeypatch):
    _, app = env
    from accessible_line.errors import LineError

    def refuse(*_a, **_k):
        raise LineError("config_changed_externally")

    monkeypatch.setattr(app.store, "save", refuse)
    with pytest.raises(ToolError):
        server.update_settings({"send_enabled": True})
    assert not any(e["event"] == "permission_widened" for e in app.audit.entries())


# -- send_message -----------------------------------------------------------------------


@pytest.fixture
def send_env(env):
    fake, app = env
    fake.open_chat = "Keep Memo"
    app.store.path.write_text(
        json.dumps(
            {
                "send_enabled": True,
                "auto_popout": False,
                "message_prefix": "[bot] ",
                "chats": [{"name": "Keep Memo", "send": True}, {"name": "Family"}],
            }
        )
    )
    return fake, app


def audit_events(app):
    return [e for e in app.audit.entries() if e["event"].startswith("send")]


def test_send_message_sends_and_audits_length_only(send_env):
    fake, app = send_env
    out = server.send_message("Keep Memo", "private words")
    assert out.status == "sent" and out.length == len("[bot] private words")
    assert fake.sent == [("Keep Memo", "[bot] private words")]
    events = audit_events(app)
    assert [e["event"] for e in events] == ["send", "send_result"]
    assert events[0]["outcome"] == "attempt" and events[1]["outcome"] == "sent"
    assert "private words" not in app.audit.path.read_text(encoding="utf-8")
    # The rate limit now applies.
    with pytest.raises(ToolError) as e:
        server.send_message("Keep Memo", "again")
    assert str(e.value).startswith("rate_limited")


def test_send_message_dry_run_touches_no_ui(send_env):
    fake, app = send_env
    out = server.send_message("Keep Memo", "hi", dry_run=True)
    assert out.model_dump(mode="json") == {
        "chat_name": "Keep Memo", "dry_run": True, "policy_allows": True,
        "length": 8, "final_text": "[bot] hi",
    }  # fmt: skip
    assert fake.poster.log == [] and audit_events(app) == []


def test_send_message_dry_run_default(send_env):
    _fake, app = send_env
    data = json.loads(app.store.path.read_text())
    app.store.path.write_text(json.dumps({**data, "dry_run_default": True}))
    assert server.send_message("Keep Memo", "hi").dry_run is True
    assert server.send_message("Keep Memo", "hi", dry_run=False).status == "sent"


def test_send_message_refusals_never_log_other_names(send_env):
    fake, app = send_env
    for chat in (SECRET_CHAT, "Family"):
        with pytest.raises(ToolError) as e:
            server.send_message(chat, "hi")
        assert str(e.value).startswith("not_allowed")
    text = app.audit.path.read_text(encoding="utf-8")
    assert SECRET_CHAT not in text
    assert [e["chat"] for e in audit_events(app)] == [None, "Family"]
    assert fake.poster.log == []


def test_send_message_multiline_dry_run_and_send(send_env):
    fake, app = send_env
    text, final = "zq1\r\n\r\nzq2\r\n", "[bot] zq1\n\nzq2"
    out = server.send_message("Keep Memo", text, dry_run=True)
    assert out.final_text == final and out.length == len(final)
    assert fake.poster.log == []
    out = server.send_message("Keep Memo", text)
    assert out.status == "sent" and out.length == len(final)
    assert fake.sent == [("Keep Memo", final)]
    assert "zq1" not in app.audit.path.read_text(encoding="utf-8")  # text never logged


def test_send_message_pending_review_after_self_grant(send_env):
    _, _app = send_env
    server.set_chat_permission("Family", read=True, send=True)
    with pytest.raises(ToolError) as e:
        server.send_message("Family", "hi")
    assert str(e.value).startswith("pending_review")


def test_send_message_timeout_is_unknown(send_env):
    _fake, app = send_env
    from accessible_line.errors import LineError

    def timing_out(fn):
        raise LineError("timeout")

    app._ui_call = timing_out
    with pytest.raises(ToolError) as e:
        server.send_message("Keep Memo", "hi")
    assert str(e.value).startswith("send_unknown")
    events = audit_events(app)
    assert events[-1]["outcome"] == "unknown"
    # The attempt is recorded on the worker right before the first posted input (plan/010):
    # this call never got there, so it does not use up the rate limit.
    assert len(app.audit.sends_within(3600)) == 0


CORRUPT_AUDIT = [
    "not json",
    "[1, 2]",
    "7",
    json.dumps({"event": "send"}),
    json.dumps({"ts": "garbage", "event": "send"}),
    json.dumps({"ts": "2026-12-18T10:00:00", "event": "send"}),  # naive
    json.dumps({"ts": "garbage", "event": "config_change", "actor": "agent"}),
]


def write_audit(app, extra=()):
    lines = [*CORRUPT_AUDIT, *extra]
    app.audit.path.write_text("".join(f"{x}\n" for x in lines), encoding="utf-8")


def test_status_survives_a_corrupt_audit_log(env):
    _, app = env
    recent = datetime.now(UTC).isoformat(timespec="seconds")
    write_audit(app, [json.dumps({"ts": recent, "event": "send", "outcome": "attempt"})])
    out = server.get_status()
    assert out.settings is not None and out.settings_error is None
    assert out.sends_last_hour == 1  # only the valid send counts
    assert out.last_config_change is None


def test_send_survives_a_corrupt_audit_log(send_env):
    fake, app = send_env
    write_audit(app)
    assert server.send_message("Keep Memo", "hi").status == "sent"
    # The valid send just recorded still drives the rate limit.
    with pytest.raises(ToolError) as e:
        server.send_message("Keep Memo", "again")
    assert str(e.value).startswith("rate_limited")
    assert len(fake.sent) == 1


def test_rate_limit_sees_a_send_rotated_by_another_process(send_env):
    fake, app = send_env
    assert server.send_message("Keep Memo", "hi").status == "sent"
    other = AuditLog(app.audit.path, max_bytes=200)  # e.g. the tray's Scheduler
    while not app.audit.path.with_name("audit.jsonl.1").exists():
        other.record("read")
    with pytest.raises(ToolError) as e:
        server.send_message("Keep Memo", "again")
    assert str(e.value).startswith("rate_limited")
    assert len(fake.sent) == 1


def test_send_fails_closed_while_the_audit_log_is_locked(send_env, monkeypatch):
    """The rate check reads under the lock (strict); a busy lock is send_busy, not
    internal_error, even though the refusal itself cannot be recorded."""
    fake, app = send_env
    monkeypatch.setattr("accessible_line.audit.WRITE_TIMEOUT", 0.1)
    other = AuditLog(app.audit.path)  # e.g. the tray: shares only the named mutex
    holding, release = threading.Event(), threading.Event()
    ui_calls = []
    real_ui_call = app._ui_call
    app._ui_call = lambda fn: ui_calls.append(fn) or real_ui_call(fn)

    def hold():
        with other._held() as ok:
            assert ok
            holding.set()
            release.wait(5)

    th = threading.Thread(target=hold)
    th.start()
    holding.wait(5)
    try:
        with pytest.raises(ToolError) as e:
            server.send_message("Keep Memo", "hi")
        assert str(e.value).startswith("send_busy")
    finally:
        release.set()
        th.join()
    assert fake.sent == [] and fake.poster.log == []
    assert ui_calls == []  # refused by the rate check, before any UI call


def test_unrecordable_outcome_keeps_the_real_result(send_env, monkeypatch):
    """A sent message whose result cannot be written is still reported as sent (an
    internal_error might make the agent send it twice); the attempt was recorded."""
    fake, app = send_env
    real = app.audit.record

    def record(event, **fields):
        if event == "send_result":
            raise PermissionError("held by another program")
        return real(event, **fields)

    monkeypatch.setattr(app.audit, "record", record)
    assert server.send_message("Keep Memo", "hi").status == "sent"
    assert [e["event"] for e in app.audit.entries()] == ["send"]
    assert len(fake.sent) == 1


def test_carry_window_covers_the_rate_window():
    from accessible_line.audit import CARRY_WINDOW
    from accessible_line.policy import RATE_WINDOW_SEC

    assert CARRY_WINDOW.total_seconds() >= RATE_WINDOW_SEC


def test_ui_refused_while_timed_out_send_still_runs(send_env):
    _, app = send_env
    app.sending.set()
    with pytest.raises(ToolError) as e:
        server.read_messages("Keep Memo")
    assert str(e.value).startswith("send_busy")
    app.sending.clear()


def test_send_message_never_switches_chats(send_env):
    fake, _app = send_env
    fake.open_chat = "Family"
    with pytest.raises(ToolError) as e:
        server.send_message("Keep Memo", "hi")
    assert str(e.value).startswith("switch_disabled")
    assert fake.invoked == [] and fake.poster.log == []


def test_status_has_no_version_block_when_line_is_not_running(env):
    fake, _app = env
    fake.windows = lambda: []
    line = server.get_status().line
    assert line.model_dump(mode="json") == {"running": False, "state": "line_not_running"}


def test_set_chat_permission_keeps_the_group_flag(env):
    _, app = env
    data = json.loads(app.store.path.read_text())
    data["chats"] = [{"name": "Family", "group": True}]
    app.store.path.write_text(json.dumps(data))
    out = server.set_chat_permission("Family", read=True, send=True)
    assert out.settings.chats[0].group is True


def test_an_agent_can_lose_but_never_regain_attachments(env):
    """plan/030: only the user grants it, so Read off and on again must not bring it back."""
    _, app = env

    def grant(**rule):
        data = json.loads(app.store.path.read_text())
        data["chats"] = [{"name": "Family", "attachments": True, **rule}]
        app.store.path.write_text(json.dumps(data))

    def after(**args):
        out = server.set_chat_permission("Family", **args)
        return bool(out.settings.chats and out.settings.chats[0].attachments)

    grant()
    assert after(read=True, send=True) is True
    assert after(read=False) is False
    assert after(read=True) is False
    grant(read=False)  # the user cut Read off and left this on
    assert after(read=True) is False
    grant()
    assert after(remove=True) is False
    assert after(read=True) is False


def test_read_passes_the_group_flag_to_the_ui(env):
    fake, app = env
    fake.groups = {"Family": "4 people"}
    fake.popped = ["Family"]
    data = json.loads(app.store.path.read_text())
    data["chats"] = [{"name": "Family", "group": True}]
    app.store.path.write_text(json.dumps(data))
    assert server.read_messages("Family").source == "popped_out_window"
    data["chats"] = [{"name": "Family"}]  # as a 1:1 entry the same window must not match
    app.store.path.write_text(json.dumps(data))
    with pytest.raises(ToolError):
        server.read_messages("Family")


@pytest.fixture
def group_env(env):
    fake, app = env
    fake.groups = {"Family": "4 people"}
    fake.popped = ["Family"]
    app.store.path.write_text(
        json.dumps(
            {
                "send_enabled": True,
                "chats": [{"name": "Family", "read": True, "send": True, "group": True}],
            }
        )
    )
    return fake, app


def test_group_send_works_and_a_mention_trigger_is_refused_even_as_a_dry_run(group_env):
    fake, _app = group_env
    assert server.send_message("Family", "mail a@b.example", dry_run=True).policy_allows
    assert server.send_message("Family", "hi all").status == "sent"
    for dry_run in (True, False):
        with pytest.raises(ToolError) as e:
            server.send_message("Family", "hi @Mom", dry_run=dry_run)
        assert str(e.value).startswith("mention_text")
    assert fake.sent == [("Family", "hi all")]


def test_removing_and_readding_a_group_entry_drops_the_flag_and_is_flagged(group_env):
    server.set_chat_permission("Family", remove=True)
    out = server.set_chat_permission("Family", read=True, send=True)
    assert out.settings.chats[0].group is False
    assert out.warning


def _write(app, data):
    app.store.path.write_text(json.dumps(data))


def test_status_ready_to_send_lists_all_blockers(env):
    fake, app = env
    chats = [{"name": "Keep Memo", "send": True}, {"name": "Family", "send": False}]

    def ready() -> dict:
        return server.get_status().model_dump(mode="json")["ready_to_send"]

    _write(app, {"send_enabled": False, "auto_popout": False,
                 "agent_changes_to_review": ["x"], "chats": chats})  # fmt: skip
    assert ready() == {
        "Keep Memo": {"ready": False, "blockers": ["send_disabled", "pending_review", "not_open"]}
    }
    _write(app, {"agent_changes_to_review": ["x"], "chats": chats})  # fmt: skip
    assert ready()["Keep Memo"] == {
        "ready": False,
        "blockers": ["pending_review"],
        "will_pop_out": True,
    }  # new defaults: no send_disabled
    _write(app, {"send_enabled": True, "auto_popout": True,
                 "chats": [{"name": "Keep Memo", "send": True}]})  # fmt: skip
    assert ready()["Keep Memo"] == {"ready": True, "blockers": [], "will_pop_out": True}
    fake.popped.append("Keep Memo")
    assert ready()["Keep Memo"] == {"ready": True, "blockers": []}  # will_pop_out only if true
    assert fake.invoked == []  # status never switches or pops out


def test_send_with_auto_popout_sends_in_one_call(env):
    fake, app = env
    fake.invoke_brings_front = True
    _write(app, {"send_enabled": True, "auto_popout": True,
                 "chats": [{"name": "Keep Memo", "send": True}]})  # fmt: skip
    out = server.send_message("Keep Memo", "hi")
    assert out.status == "sent" and out.source == "popped_out_now"
    assert fake.popped == ["Keep Memo"] and fake.sent == [("Keep Memo", "hi")]


def test_read_limit_capped_at_300_and_scroll_fields(env):
    fake, _app = env
    fake.popped = ["Keep Memo"]
    fake.older["Keep Memo"] = [f"old {i}, 8:00 PM" for i in range(400)]
    out = server.read_messages("Keep Memo", limit=999)
    assert out.count <= 300 and out.scrolled is True
    wire = out.model_dump(mode="json")
    assert wire["messages"][0] == {"untrusted_text": "old 102", "time": "8:00 PM"}
    assert wire["messages"][-1]["date"]  # unknown fields are omitted, known ones kept


def test_read_by_date(env):
    """plan/029: the default Keep Memo holds only December 1, 2026."""
    fake, _app = env
    fake.popped = ["Keep Memo"]
    fake.chats["Keep Memo"] += ["December 3, 2026", "third, 8:00 AM"]
    wire = server.read_messages("Keep Memo", since="2026-12-02").model_dump(mode="json")
    assert [m["untrusted_text"] for m in wire["messages"]] == ["third"]
    assert wire["coverage"] == "covered" and wire["oldest_loaded"] == "2026-12-01"
    assert "undated" not in wire
    empty = server.read_messages("Keep Memo", since="2026-12-02", until="2026-12-02")
    assert empty.count == 0 and empty.coverage == "covered"
    assert "coverage" not in server.read_messages("Keep Memo").model_dump(mode="json")


@pytest.mark.parametrize(
    "args", [{"since": "yesterday"}, {"until": ""}, {"since": "2026-12-02", "until": "2026-12-01"}]
)
def test_bad_dates_are_refused_before_line_is_touched(env, args):
    _fake, app = env
    app._ui_call = lambda fn: pytest.fail("LINE was used")
    with pytest.raises(ToolError) as e:
        server.read_messages("Keep Memo", **args)
    assert str(e.value).startswith("invalid_date_range") and "yesterday" not in str(e.value)
    with pytest.raises(ToolError) as e:
        server.read_messages(SECRET_CHAT, **args)
    assert str(e.value).startswith("not_allowed")


def test_calls_refused_while_a_read_is_still_scrolling(env):
    _fake, app = env
    app.reading.set()  # a timed-out read is still running on the abandoned worker thread
    with pytest.raises(ToolError) as e:
        server.read_messages("Keep Memo")
    assert str(e.value).startswith("line_busy")
    app.reading.clear()
    assert server.read_messages("Keep Memo").count >= 1
    assert not app.reading.is_set()


def test_hand_back_focus_is_human_only(env):
    with pytest.raises(ToolError):
        server.update_settings({"hand_back_focus": True})


def test_read_and_list_follow_redact_messages(env):
    """plan/016: redaction follows the human-only redact_messages (default on)."""
    fake, app = env
    card = "4" + "1" * 15  # synthetic, Luhn-valid test number
    fake.chats["Keep Memo"].append(f"card {card}, 9:07 PM")
    fake.rows[0] = f"Keep Memo, card {card}, December 1, 2026"
    fake.open_chat = "Keep Memo"

    def seen() -> tuple[str, str | None]:
        text = server.read_messages("Keep Memo").messages[-1].untrusted_text
        chats = {c.name: c for c in server.list_allowed_chats().chats}
        return text, chats["Keep Memo"].untrusted_preview

    assert seen() == ("card [REDACTED:card_number]",) * 2
    data = json.loads(app.store.path.read_text())
    app.store.path.write_text(json.dumps({**data, "redact_messages": False}))
    assert seen() == (f"card {card}",) * 2
    assert server.get_status().settings.redact_messages is False
    with pytest.raises(ToolError):
        server.update_settings({"redact_messages": True})


def test_redaction_is_described_to_agents():
    tools = {t.name: t for t in server.mcp._tool_manager.list_tools()}
    for name in ("read_messages", "list_allowed_chats"):
        assert "redact_messages" in tools[name].description
        assert "[REDACTED:<kind>]" in tools[name].description


def _approve(app) -> None:
    settings, digest, _ = app.store.load()
    app.store.save(settings.model_copy(update={"agent_changes_to_review": []}), digest)


def test_self_granted_read_waits_for_the_review(env):
    _, app = env
    server.set_chat_permission("Family", remove=True)
    out = server.set_chat_permission("Family", read=True)
    assert "cannot be read" in out.warning
    for call in (
        lambda: server.read_messages("Family"),
        lambda: server.search_messages("Family", "hi"),
        lambda: server.view_attachment("Family"),
        lambda: server.watch_chat("Family"),
    ):
        with pytest.raises(ToolError, match=r"^read_pending_review"):
            call()
    assert [c.name for c in server.list_allowed_chats().chats] == ["Keep Memo"]
    assert server.read_messages("Keep Memo").count  # the user's other chats still work
    _approve(app)
    assert server.read_messages("Family").count
    assert [c.name for c in server.list_allowed_chats().chats] == ["Keep Memo", "Family"]


def test_read_turned_off_and_on_by_the_agent_waits_again(env):
    server.set_chat_permission("Family", read=False)
    server.set_chat_permission("Family", read=True)
    with pytest.raises(ToolError, match=r"^read_pending_review"):
        server.read_messages("Family")


def test_a_send_grant_does_not_hold_back_reading(env):
    server.set_chat_permission("Family", read=True, send=True)
    assert server.read_messages("Family").count
