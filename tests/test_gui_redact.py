"""The settings window's redaction checkbox and the chat-name cap (plan/021)."""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from accessible_line.config import MAX_CHAT_NAME, ConfigStore
from accessible_line.gui import picker, strings, window
from accessible_line.gui.window import SettingsWindow


@pytest.fixture
def win(root, tmp_path: Path, monkeypatch):
    store = ConfigStore(tmp_path / "config.json")
    store.load()
    asked: list[str] = []
    answer = {"yes": True}

    def fake_ask(parent, title, text, yes, no) -> bool:
        asked.append(text)
        return answer["yes"]

    monkeypatch.setattr(window, "ask_yes_no", fake_ask)
    w = SettingsWindow(root, store, on_saved=lambda: None)
    w.asked, w.answer = asked, answer  # type: ignore[attr-defined]
    yield w, store
    w.top.destroy()


def _file(store: ConfigStore) -> dict:
    return json.loads(store.path.read_text(encoding="utf-8"))


def test_turning_redaction_off_asks_then_saves_false(win) -> None:
    w, store = win
    w.vars["redact_messages"].set(False)
    w.top.update()  # the autosave runs from the event loop
    assert len(w.asked) == 1
    assert _file(store)["redact_messages"] is False
    assert w.snapshot.settings.redact_messages is False
    assert w.snapshot.settings.agent_changes_to_review == []  # a human act: no review entry


def test_declining_keeps_redaction_on_and_writes_nothing(win) -> None:
    w, store = win
    w.answer["yes"] = False
    w.vars["redact_messages"].set(False)
    w.top.update()
    assert w.vars["redact_messages"].get() is True
    assert "redact_messages" not in _file(store)
    assert w.snapshot.settings.redact_messages is True


def test_turning_it_back_on_needs_no_confirmation(win) -> None:
    w, store = win
    w.vars["redact_messages"].set(False)
    w.top.update()
    w.asked.clear()
    w.vars["redact_messages"].set(True)
    w.top.update()
    assert w.asked == []
    assert "redact_messages" not in _file(store)  # default again: omitted
    assert w.snapshot.settings.redact_messages is True


def test_add_chat_refuses_a_too_long_name(win, monkeypatch) -> None:
    w, _store = win
    monkeypatch.setattr(window.simpledialog, "askstring", lambda *a, **k: "x" * (MAX_CHAT_NAME + 1))
    w._add_chat()
    assert w._names() == set()
    assert w.status.cget("text") == strings.t("name_too_long", n=MAX_CHAT_NAME)
    monkeypatch.setattr(window.simpledialog, "askstring", lambda *a, **k: "x" * MAX_CHAT_NAME)
    w._add_chat()
    w.top.update()
    assert w._names() == {"x" * MAX_CHAT_NAME}


def test_existing_long_name_still_loads(tmp_path: Path) -> None:
    store = ConfigStore(tmp_path / "config.json")
    long = "y" * (MAX_CHAT_NAME + 50)
    store.path.write_text(json.dumps({"chats": [{"name": long}]}), encoding="utf-8")
    settings, _, _ = store.load()
    assert settings.chats[0].name == long


def test_pending_edit_while_the_confirm_is_open_never_saves_redaction_off(
    win, root, monkeypatch
) -> None:
    w, store = win

    def pumping_decline(parent, title, text, yes, no) -> bool:
        end = time.time() + 1.0  # a person reading the dialog: the event loop keeps running
        while time.time() < end:
            root.update()
            time.sleep(0.02)
        return False

    monkeypatch.setattr(window, "ask_yes_no", pumping_decline)
    w.vars["message_prefix"].set("P ")  # autosave pending
    w.vars["redact_messages"].set(False)
    root.update()
    assert "redact_messages" not in _file(store)
    assert _file(store)["message_prefix"] == "P "  # the pending edit was kept
    assert w.vars["redact_messages"].get() is True


def test_reload_during_the_confirm_is_stale_and_saves_nothing(win, root, monkeypatch) -> None:
    w, store = win

    def other_writer_then_yes(parent, title, text, yes, no) -> bool:
        other = ConfigStore(store.path)
        s, digest, _ = other.load()
        other.save(s.model_copy(update={"dry_run_default": True}), digest)
        w.reload()  # what the tray's poll does
        return True

    monkeypatch.setattr(window, "ask_yes_no", other_writer_then_yes)
    w.vars["redact_messages"].set(False)
    root.update()
    assert "redact_messages" not in _file(store)
    assert w.vars["redact_messages"].get() is True


def _images(w) -> str:
    (item,) = w.tree.get_children()
    return w.tree.set(item, "attachments")


def _click(w, key: str) -> None:
    """A click on the one chat's `key` cell."""
    w.top.update()
    (item,) = w.tree.get_children()
    x, y, width, height = w.tree.bbox(item, key)
    w.tree.event_generate("<Button-1>", x=x + width // 2, y=y + height // 2)
    w.top.update()


@pytest.fixture
def chat_win(win):
    w, store = win
    w._add_rows([{"name": "A"}])
    w.top.update()
    return w, store


def test_allowing_images_asks_and_turning_it_off_does_not(chat_win) -> None:
    """plan/030: images cannot be redacted, so turning them on is confirmed."""
    w, store = chat_win
    _click(w, "attachments")
    assert w.asked == [strings.t("attachments_confirm", name="A")]
    assert _file(store)["chats"][0]["attachments"] is True
    assert w.snapshot.settings.agent_changes_to_review == []
    _click(w, "attachments")
    assert len(w.asked) == 1
    assert "attachments" not in _file(store)["chats"][0]


def test_declining_images_saves_nothing(chat_win) -> None:
    w, store = chat_win
    w.answer["yes"] = False
    _click(w, "attachments")
    assert len(w.asked) == 1 and _images(w) == window._mark(False)
    assert "attachments" not in _file(store)["chats"][0]


def test_images_need_read(chat_win) -> None:
    w, store = chat_win
    _click(w, "attachments")
    _click(w, "read")  # off: takes images along
    saved = _file(store)["chats"][0]
    assert saved["read"] is False and "attachments" not in saved
    _click(w, "attachments")
    assert len(w.asked) == 1  # refused without asking
    assert w.status.cget("text") == strings.t("attachments_need_read")
    _click(w, "read")
    assert _images(w) == window._mark(False)  # Read back on does not bring images back


def test_reload_during_the_images_question_saves_nothing(chat_win, monkeypatch) -> None:
    w, store = chat_win

    def reload_then_yes(*_a) -> bool:
        w.reload()
        return True

    monkeypatch.setattr(window, "ask_yes_no", reload_then_yes)
    _click(w, "attachments")
    assert "attachments" not in _file(store)["chats"][0]


def test_picker_filter_drops_names_over_the_cap() -> None:
    chats = [{"name": "ok"}, {"name": "z" * (MAX_CHAT_NAME + 1)}, {"name": "z" * MAX_CHAT_NAME}]
    assert [len(c["name"]) for c in picker.addable(chats)] == [2, MAX_CHAT_NAME]
