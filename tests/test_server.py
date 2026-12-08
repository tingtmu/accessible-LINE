import json
import logging
import subprocess
import sys

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from accessible_line import server
from accessible_line.audit import AuditLog
from accessible_line.config import ConfigStore
from tests.fakes import SECRET_CHAT, FakeLine


@pytest.fixture
def env(tmp_path):
    fake = FakeLine()
    store = ConfigStore(tmp_path / "config.json")
    store.path.write_text(json.dumps({"chats": [{"name": "Keep Memo"}, {"name": "Family"}]}))
    app = server.App(
        store=store, audit=AuditLog(tmp_path / "audit.jsonl"), ui_call=lambda fn: fn(fake.ui())
    )
    server.set_app(app)
    yield fake, app
    server.set_app(None)


def test_status(env):
    _, _app = env
    out = server.get_status()
    assert out["settings"]["send_enabled"] is False
    assert [c["name"] for c in out["allowlist"]] == ["Keep Memo", "Family"]
    assert out["line"]["running"] is True
    assert out["send_message_available"] is False


def test_list_never_leaks_other_chats(env):
    out = server.list_allowed_chats()
    text = json.dumps(out)
    assert SECRET_CHAT not in text and "secret plans" not in text
    assert {c["name"] for c in out["chats"]} == {"Keep Memo", "Family"}
    assert out["chats"][1]["permissions"] == {"read": True, "send": False}


def test_read_not_allowed(env):
    with pytest.raises(ToolError) as e:
        server.read_messages(SECRET_CHAT)
    assert str(e.value).startswith("not_allowed")
    assert SECRET_CHAT not in str(e.value)


def test_read_switch_and_audit_has_no_content(env):
    _fake, app = env
    out = server.read_messages("Family", limit=500)
    assert out["source"] == "main_window_switched"
    assert out["messages"][0]["untrusted_text"] == "Mom, dinner at 7?"
    audit = app.audit.path.read_text(encoding="utf-8")
    assert "dinner" not in audit and SECRET_CHAT not in audit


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
    assert out["warning"].startswith("⚠️")
    assert out["diff"]["send_enabled"] == {"before": False, "after": True}
    s = server.get_status()
    assert any("send_enabled enabled" in x for x in s["agent_changes_to_review"])
    assert s["last_config_change"]["actor"] == "agent"


def test_narrowing_has_no_warning(env):
    out = server.update_settings({"rate_limit": {"per_hour": 5}})
    assert "warning" not in out and out["changed"]
    assert server.update_settings({"rate_limit": {"per_hour": 5}})["changed"] is False


def test_agent_cannot_edit_review_list(env):
    with pytest.raises(ToolError) as e:
        server.update_settings({"agent_changes_to_review": []})
    assert str(e.value).startswith("invalid_setting")


def test_set_chat_permission_add_and_remove(env):
    out = server.set_chat_permission("New Chat", read=True)
    assert "warning" in out and out["diff"]["chats[New Chat]"]["after"] == {
        "read": True,
        "send": False,
    }
    out = server.set_chat_permission("New Chat", remove=True)
    assert "warning" not in out
    assert all(c["name"] != "New Chat" for c in out["settings"]["chats"])


def test_human_edit_is_audited(env):
    _, app = env
    server.get_status()
    data = json.loads(app.store.path.read_text())
    data["switch_main_chat"] = False
    app.store.path.write_text(json.dumps(data))
    s = server.get_status()
    assert s["settings"]["switch_main_chat"] is False
    assert s["last_config_change"]["actor"] == "human"


def test_server_imports_without_uiautomation():
    code = "import sys; sys.modules['uiautomation'] = None; import accessible_line.server"
    subprocess.run([sys.executable, "-c", code], check=True)


def test_status_survives_invalid_config(env):
    _, app = env
    app.store.path.write_text("{not json")
    out = server.get_status()
    assert out["settings_error"].startswith("config_invalid")
    assert "config_path" in out and "line" in out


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
