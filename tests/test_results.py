"""The typed MCP output contract (plan/013): schemas, structuredContent, privacy."""

import inspect
import json
import logging
from datetime import datetime, timedelta
from types import UnionType
from typing import Any, Union, get_args, get_origin

import anyio
import pytest
from mcp import Client

from accessible_line import results, server
from accessible_line.audit import AuditLog
from accessible_line.config import ConfigStore
from accessible_line.schedule import ScheduleStore
from tests.fakes import SECRET_CHAT, FakeLine

TOOLS = {
    "get_status": results.StatusResult,
    "list_allowed_chats": results.ChatListResult,
    "read_messages": results.ReadMessagesResult,
    "search_messages": results.SearchMessagesResult,
    "send_message": results.SendResult,
    "schedule_message": results.ScheduleCreated,
    "list_scheduled_messages": results.ScheduledList,
    "cancel_scheduled_message": results.CancelResult,
    "watch_chat": results.WatchCreated,
    "list_watches": results.WatchList,
    "cancel_watch": results.WatchCancelled,
    "update_settings": results.SettingsChange,
    "set_chat_permission": results.SettingsChange,
}

# Returns an image, so no structured content (plan/030); covered by tests/test_attachments.py.
IMAGE_TOOL = "view_attachment"


@pytest.fixture
def env(tmp_path):
    fake = FakeLine()
    fake.open_chat = "Keep Memo"
    store = ConfigStore(tmp_path / "config.json")
    store.path.write_text(
        json.dumps(
            {
                "start_tray": False,  # the client runs the lifespan: never spawn a tray
                "send_enabled": True,
                "auto_popout": False,
                "read_opens_chat": True,
                "switch_main_chat": True,
                "chats": [{"name": "Keep Memo", "send": True}, {"name": "Family"}],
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
    server.set_app(app)  # before the client: its lifespan uses get_app()
    yield fake, app
    server.set_app(None)


def run_client(fn):
    async def main():
        async with Client(server.mcp) as client:
            return await fn(client)

    return anyio.run(main)


def text_of(result) -> str:
    return "".join(getattr(c, "text", "") for c in result.content)


def refs(node: Any) -> list[str]:
    if isinstance(node, dict):
        own = [node["$ref"]] if "$ref" in node else []
        return own + [r for v in node.values() for r in refs(v)]
    if isinstance(node, list):
        return [r for v in node for r in refs(v)]
    return []


def nulls(node: Any, path: str = "") -> list[str]:
    """Paths of null values, except inside a diff (DiffEntry keeps null: added/removed)."""
    if isinstance(node, dict):
        if path.endswith(".diff"):
            return []
        return [p for k, v in node.items() for p in nulls(v, f"{path}.{k}")]
    if isinstance(node, list):
        return [p for v in node for p in nulls(v, path)]
    return [path] if node is None else []


def test_every_tool_publishes_a_plain_object_schema(env):
    tools = run_client(lambda c: c.list_tools()).tools
    assert {t.name for t in tools} == {*TOOLS, IMAGE_TOOL}
    for tool in tools:
        if tool.name == IMAGE_TOOL:
            assert tool.output_schema is None
            continue
        schema = tool.output_schema
        assert schema is not None, tool.name
        assert schema["type"] == "object" and schema["properties"], tool.name
        assert "$schema" not in schema, tool.name  # Claude Desktop rejects draft-07
        assert all(r.startswith("#/$defs/") for r in refs(schema)), tool.name


def test_every_tool_returns_valid_structured_content(env):
    soon = (datetime.now() + timedelta(hours=1)).isoformat(timespec="seconds")

    async def calls(client):
        out = {}
        for name, args in [
            ("get_status", {}),
            ("list_allowed_chats", {}),
            ("read_messages", {"chat_name": "Keep Memo", "limit": 5}),
            ("send_message", {"chat_name": "Keep Memo", "text": "hi", "dry_run": True}),
            ("send_message", {"chat_name": "Keep Memo", "text": "hi"}),
            ("schedule_message", {"chat_name": "Keep Memo", "text": "later", "send_at": soon}),
            ("list_scheduled_messages", {}),
            ("watch_chat", {"chat_name": "Family", "hours": 2}),
            ("list_watches", {}),
            ("update_settings", {"changes": {"message_prefix": "[x] "}}),
            ("update_settings", {"changes": {"message_prefix": "[x] "}}),  # unchanged
            ("set_chat_permission", {"chat_name": "New Chat", "read": True}),
        ]:
            # The SDK client validates structuredContent against the tool's outputSchema.
            out.setdefault(name, []).append(await client.call_tool(name, args))
        env[0].popped, env[0].open_chat = ["Keep Memo"], None  # searched only popped out
        found = await client.call_tool(
            "search_messages", {"chat_name": "Keep Memo", "keyword": "second"}
        )
        assert not found.is_error, text_of(found)
        assert found.structured_content["count"] == 1
        out["search_messages"] = [found]
        sched = out["schedule_message"][0].structured_content
        out["cancel_scheduled_message"] = [
            await client.call_tool("cancel_scheduled_message", {"id": sched["id"]})
        ]
        watch_id = out["watch_chat"][0].structured_content["id"]
        out["cancel_watch"] = [await client.call_tool("cancel_watch", {"watch_id": watch_id})]
        return out

    out = run_client(calls)
    assert set(out) == set(TOOLS)
    for name, rs in out.items():
        for r in rs:
            assert not r.is_error, (name, text_of(r))
            assert r.structured_content == json.loads(text_of(r)), name
            assert nulls(r.structured_content) == [], name
    added = out["set_chat_permission"][0].structured_content
    assert added["warning"] and added["diff"]["chats[New Chat]"]["before"] is None
    assert out["send_message"][1].structured_content["status"] == "sent"
    assert out["update_settings"][1].structured_content["changed"] is False


def test_alternate_paths_stay_schema_valid(env):
    """Degraded and optional shapes, validated by the SDK client against each schema."""
    fake, app = env
    fake.popped = ["Keep Memo"]
    fake.older["Keep Memo"] = [f"old {i}, 8:00 PM" for i in range(50)]

    async def calls(client):
        out = {}
        read = await client.call_tool("read_messages", {"chat_name": "Keep Memo", "limit": 40})
        out["scrolled read"] = read
        out["dated read"] = await client.call_tool(
            "read_messages", {"chat_name": "Keep Memo", "since": "2026-12-01", "limit": 1}
        )
        fake.scroll["Keep Memo"] = 1
        out["read after a jump"] = await client.call_tool(
            "read_messages", {"chat_name": "Keep Memo", "limit": 2}
        )
        await client.call_tool("update_settings", {"changes": {"auto_popout": True}})
        out["after a change"] = await client.call_tool("get_status", {})
        app.store.path.write_text("{not json")
        out["bad config"] = await client.call_tool("get_status", {})
        fake.windows = lambda: []
        out["line not running"] = await client.call_tool("get_status", {})
        return out

    out = run_client(calls)
    for name, r in out.items():
        assert not r.is_error and r.structured_content == json.loads(text_of(r)), name
    assert out["scrolled read"].structured_content["scrolled"] is True
    assert "may_miss_newest" not in out["scrolled read"].structured_content
    assert out["dated read"].structured_content["coverage"] == "limit_reached"
    assert out["read after a jump"].structured_content["may_miss_newest"] is True
    status = out["after a change"].structured_content
    assert status["last_config_change"]["actor"] == "agent"
    assert "settings_error" in out["bad config"].structured_content
    assert "settings" not in out["bad config"].structured_content
    assert out["line not running"].structured_content["line"] == {
        "running": False, "state": "line_not_running"
    }  # fmt: skip


def test_error_results_carry_no_structured_content(env):
    r = run_client(lambda c: c.call_tool("read_messages", {"chat_name": SECRET_CHAT}))
    assert r.is_error and r.structured_content is None
    assert "not_allowed:" in text_of(r) and SECRET_CHAT not in text_of(r)


def result_models() -> list[type[results.Result]]:
    found, todo = [], [results.Result]
    while todo:
        cls = todo.pop()
        for sub in cls.__subclasses__():
            found.append(sub)
            todo.append(sub)
    return found


def nullable(annotation: Any) -> bool:
    return get_origin(annotation) in (Union, UnionType) and type(None) in get_args(annotation)


@pytest.mark.parametrize("model", result_models(), ids=lambda m: m.__name__)
def test_result_model_hygiene(model):
    assert model.model_config.get("frozen") and model.model_config.get("extra") == "forbid"
    for name, field in model.model_fields.items():
        if nullable(field.annotation):
            assert not field.is_required(), f"{model.__name__}.{name}: nullable must default"


def test_json_drops_none_python_keeps_it():
    m = results.Message(untrusted_text="x")
    assert m.model_dump(mode="json") == {"untrusted_text": "x"}
    assert m.model_dump()["time"] is None


@pytest.mark.parametrize("name", sorted(TOOLS))
def test_tool_return_annotation_is_its_result_model(name):
    """The annotation drives the published schema. `guarded` enforces the same type at run
    time; test_every_tool_returns_valid_structured_content proves the two agree."""
    fn = getattr(server, name)
    assert inspect.signature(fn, eval_str=True).return_annotation is TOOLS[name]


def test_invalid_ui_data_becomes_internal_error_without_text(env, monkeypatch, caplog):
    secret = "secret ui text 42"

    def bad_list(self, names, groups=frozenset()):
        # A ValidationError carries the input value (UI-derived text) in its message.
        return [results.ChatState(name=secret, popped_out=secret, open_in_main=False,
                                  list_status="visible")]  # fmt: skip

    monkeypatch.setattr(server.LineUi, "list_chats", bad_list)
    caplog.set_level(logging.DEBUG)
    r = run_client(lambda c: c.call_tool("list_allowed_chats", {}))
    assert r.is_error and "internal_error:" in text_of(r)
    assert secret not in text_of(r) and secret not in caplog.text


def test_wrong_result_type_never_reaches_the_sdk(env, monkeypatch, caplog):
    secret = "secret ui text 43"
    monkeypatch.setattr(server.sending, "send", lambda *a, **k: {"leak": secret})
    caplog.set_level(logging.DEBUG)
    r = run_client(lambda c: c.call_tool("send_message", {"chat_name": "Keep Memo", "text": "hi"}))
    assert r.is_error and "internal_error:" in text_of(r)
    assert secret not in text_of(r) and secret not in caplog.text
