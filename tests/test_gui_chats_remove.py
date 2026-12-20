"""Batch remove in the settings window's chat table (plan/026). Synthetic names only."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from accessible_line.config import ConfigStore
from accessible_line.gui import window
from accessible_line.gui.strings import t
from accessible_line.gui.window import SettingsWindow

CHATS = ["chat-a", "chat-b", "chat-c", "chat-d"]


@pytest.fixture
def win(root, tmp_path: Path, monkeypatch):
    path = tmp_path / "config.json"
    chats = [{"name": n, "send": n == "chat-b"} for n in CHATS]
    path.write_text(json.dumps({"chats": chats}), encoding="utf-8")
    store = ConfigStore(path)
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


def _saved_names(store: ConfigStore) -> list[str]:
    return [c["name"] for c in json.loads(store.path.read_text(encoding="utf-8"))["chats"]]


def _tick(w: SettingsWindow, *names: str) -> None:
    for item in w.tree.get_children():
        if w.tree.set(item, "name") in names:
            w._toggle_pick(item)


def test_names_and_form_ignore_the_pick_column(win) -> None:
    w, store = win
    _tick(w, "chat-a")
    assert w._names() == set(CHATS)
    w.vars["message_prefix"].set("P ")
    assert w._save(approve=False)  # `_form` zips every column, `pick` included
    data = json.loads(store.path.read_text(encoding="utf-8"))
    assert data["message_prefix"] == "P "
    assert [c["name"] for c in data["chats"]] == CHATS
    assert data["chats"][1]["send"] is True
    assert w._picked_names() == {"chat-a"}  # an own save keeps the ticks


def test_remove_button_counts_and_is_off_at_zero(win) -> None:
    w, _ = win
    assert w.remove_btn.text == t("remove") and not w.remove_btn.enabled
    _tick(w, "chat-a", "chat-c")
    assert w.remove_btn.text == t("remove_n", n=2) and w.remove_btn.enabled


def test_one_ticked_row_is_removed_and_saved_without_asking(win) -> None:
    w, store = win
    _tick(w, "chat-b")
    w._remove_chat()
    w.top.update()
    assert w.asked == []
    assert _saved_names(store) == ["chat-a", "chat-c", "chat-d"]
    assert not w.remove_btn.enabled


def test_several_rows_ask_once_then_save(win) -> None:
    w, store = win
    _tick(w, "chat-a", "chat-c", "chat-d")
    w._remove_chat()
    w.top.update()
    assert w.asked == [t("remove_confirm", n=3)]
    assert _saved_names(store) == ["chat-b"]


def test_cancel_keeps_every_row(win) -> None:
    w, store = win
    w.answer["yes"] = False
    _tick(w, "chat-a", "chat-b")
    w._remove_chat()
    w.top.update()
    assert w._names() == set(CHATS)
    assert _saved_names(store) == CHATS
    assert w._picked_names() == {"chat-a", "chat-b"}


def test_delete_key_always_asks(win) -> None:
    w, store = win
    _tick(w, "chat-d")
    w._remove_chat(always_confirm=True)
    w.top.update()
    assert w.asked == [t("remove_confirm", n=1)]
    assert _saved_names(store) == ["chat-a", "chat-b", "chat-c"]


def test_nothing_ticked_only_hints(win) -> None:
    w, store = win
    w._remove_chat(always_confirm=True)
    assert w.asked == []
    assert w.status.cget("text") == t("remove_none")
    assert _saved_names(store) == CHATS


def test_reload_during_the_confirm_is_stale_and_removes_nothing(win, monkeypatch) -> None:
    w, store = win

    def other_writer_then_yes(parent, title, text, yes, no) -> bool:
        other = ConfigStore(store.path)
        s, digest, _ = other.load()
        other.save(s.model_copy(update={"dry_run_default": True}), digest)
        w.reload()  # what the tray's poll does
        return True

    monkeypatch.setattr(window, "ask_yes_no", other_writer_then_yes)
    _tick(w, "chat-a", "chat-b")
    w._remove_chat()
    w.top.update()
    assert _saved_names(store) == CHATS
    assert w._names() == set(CHATS)
    assert w.status.cget("text") == t("stale")


def test_select_all_then_clear(win) -> None:
    w, _ = win
    w._select_all()
    assert w._picked_names() == set(CHATS)
    assert w.pick_all_btn.text == t("picker_clear")
    w._select_all()
    assert w._picked_names() == set()
    assert w.pick_all_btn.text == t("picker_select_all")


def test_space_toggles_the_focused_row(win) -> None:
    w, _ = win
    first = w.tree.get_children()[0]
    w.tree.focus(first)
    w._toggle_focused(None)
    assert w._picked_names() == {"chat-a"}


def test_failed_flush_of_a_pending_edit_removes_nothing(win) -> None:
    w, store = win
    _tick(w, "chat-a")
    w.vars["max_length"].set("abc")  # invalid: the pending autosave cannot save
    assert w._pending is not None
    w._remove_chat()
    assert w._names() == set(CHATS)
    assert _saved_names(store) == CHATS
    assert w.status.cget("text") != t("remove_none")


def test_stale_flush_of_a_pending_edit_removes_nothing(win) -> None:
    w, store = win
    _tick(w, "chat-a")
    w.vars["message_prefix"].set("P ")
    assert w._pending is not None
    other = ConfigStore(store.path)
    s, digest, _ = other.load()
    other.save(s.model_copy(update={"dry_run_default": True}), digest)
    w._remove_chat()
    assert _saved_names(store) == CHATS
    assert w.status.cget("text") == t("stale")


def test_bindings_reach_the_handlers(win) -> None:
    w, store = win
    w.show()
    w.tree.focus_force()
    w.tree.focus(w.tree.get_children()[0])
    w.top.update()
    w.tree.event_generate("<space>", when="now")
    assert w._picked_names() == {"chat-a"}
    w.tree.event_generate("<Delete>", when="now")
    w.top.update()
    assert w.asked == [t("remove_confirm", n=1)]
    assert _saved_names(store) == ["chat-b", "chat-c", "chat-d"]


def test_keyboard_focus_row_is_highlighted_until_the_mouse_is_used(win) -> None:
    w, _ = win
    first = w.tree.get_children()[0]
    w._focus_first(None)
    assert w.tree.focus() == first
    w._mark_focus(True)
    assert w.tree.tag_has("kbfocus") == (first,)
    w._mark_focus(False)
    assert w.tree.tag_has("kbfocus") == ()


def _click(w: SettingsWindow, item: str, col: str) -> None:
    x, y, cw, ch = w.tree.bbox(item, col)
    w._toggle_cell(type("E", (), {"x": x + cw // 2, "y": y + ch // 2})())


def test_clicking_the_name_or_the_mark_ticks_but_watching_does_not(win) -> None:
    w, store = win
    w.show()
    w.top.update()
    a, b, c = w.tree.get_children()[:3]
    _click(w, a, "name")
    _click(w, b, "pick")
    _click(w, c, "watch")
    assert w._picked_names() == {"chat-a", "chat-b"}
    _click(w, a, "name")
    assert w._picked_names() == {"chat-b"}
    w.top.update()
    assert _saved_names(store) == CHATS  # ticking never saves
