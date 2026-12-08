"""LINE window logic over the Node abstraction. Runs on the UIA worker thread.

Privacy: functions here may *see* every chat, but only return data for chat
names passed in by the caller (already allowlist-checked).
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass

from . import parsing
from .errors import LineError
from .nodes import Node, find_first
from .winapi import TopWindow

MAIN_CLASS = "AllInOneWindow"


@dataclass
class Window:
    info: TopWindow
    root: Node | None  # None when minimized/hidden (tree not read)


WindowsProvider = Callable[[], list[Window]]


def _chat_panel(root: Node) -> Node | None:
    return find_first(root, class_name="ChatMessagePanel")


def header_names(panel: Node) -> list[str]:
    """Names of Buttons in the chat header row (first child group of the panel)."""
    kids = panel.children()
    if not kids:
        return []
    return [c.name for c in kids[0].children() if c.control_type == "Button" and c.name]


def panel_shows(panel: Node | None, chat_name: str) -> bool:
    return panel is not None and any(
        parsing.header_matches(n, chat_name) for n in header_names(panel)
    )


def message_names(panel: Node) -> list[str]:
    view = find_first(panel, class_name="ChatMessageView")
    lst = view and find_first(view, control_type="List")
    if lst is None:
        raise LineError("ui_not_recognized")
    return [c.name for c in lst.children() if c.control_type == "Text"]


def chat_rows(main_root: Node) -> list[Node]:
    panel = find_first(main_root, class_name="MainChatPanel")
    lst = panel and find_first(panel, control_type="List", class_name="LcListView")
    if lst is None:
        raise LineError("chat_list_unavailable")
    return [c for c in lst.children() if c.control_type == "Button"]


class LineUi:
    def __init__(self, windows: WindowsProvider, switch_timeout: float = 2.0) -> None:
        self._windows = windows
        self._switch_timeout = switch_timeout

    # -- window discovery -------------------------------------------------
    def _snapshot(self) -> tuple[Window | None, list[Window]]:
        """(main window, other LINE windows with a readable tree)."""
        wins = self._windows()
        if not wins:
            raise LineError("line_not_running")
        main = next(
            (w for w in wins if w.root is not None and w.root.class_name == MAIN_CLASS), None
        )
        if main is None:
            # Main window minimized/hidden: its tree was not read (root is None).
            main = next(
                (w for w in wins if w.root is None and w.info.class_name.endswith("QWindowIcon")),
                None,
            )
        others = [w for w in wins if w is not main and w.root is not None]
        return main, others

    @staticmethod
    def _require_main_tree(main: Window | None) -> Node:
        if main is None:
            raise LineError("line_hidden")
        if main.info.iconic:
            raise LineError("line_minimized")
        if not main.info.visible or main.root is None:
            raise LineError("line_hidden")
        return main.root

    def status(self) -> dict:
        try:
            main, others = self._snapshot()
        except LineError as exc:
            return {"running": False, "state": exc.code}
        if main is None or not main.info.visible:
            state = "hidden"
        elif main.info.iconic:
            state = "minimized"
        else:
            state = "ok"
        popouts = sum(1 for w in others if _chat_panel(w.root) is not None)
        return {"running": True, "main_window": state, "popped_out_chat_windows": popouts}

    # -- tools --------------------------------------------------------------
    def list_chats(self, names: list[str]) -> list[dict]:
        main, others = self._snapshot()
        root = self._require_main_tree(main)
        rows = [r.name for r in chat_rows(root)]
        popped = [_chat_panel(w.root) for w in others]
        out = []
        for name in names:
            matches = [r for r in rows if parsing.row_matches(r, name)]
            entry: dict = {
                "name": name,
                "popped_out": any(panel_shows(p, name) for p in popped),
                "open_in_main": panel_shows(_chat_panel(root), name),
            }
            if len(matches) > 1:
                entry["list_status"] = "ambiguous"
            elif matches:
                info = parsing.parse_row(matches[0], name)
                entry.update(
                    list_status="visible", unread=info.unread, untrusted_preview=info.preview
                )
            else:
                entry["list_status"] = "not_visible"
            out.append(entry)
        return out

    def read(self, name: str, limit: int, allow_switch: bool) -> dict:
        main, others = self._snapshot()
        for w in others:
            panel = _chat_panel(w.root)
            if panel_shows(panel, name):
                return _messages(panel, limit, source="popped_out_window")

        root = self._require_main_tree(main)
        panel = _chat_panel(root)
        if panel_shows(panel, name):
            return _messages(panel, limit, source="main_window")
        if not allow_switch:
            raise LineError("switch_disabled")

        matches = [r for r in chat_rows(root) if parsing.row_matches(r.name, name)]
        if not matches:
            raise LineError("not_visible")
        if len(matches) > 1:
            raise LineError("ambiguous")
        matches[0].invoke()
        deadline = time.monotonic() + self._switch_timeout
        previous: dict | None = None
        while True:
            panel = _chat_panel(root)
            if panel_shows(panel, name):
                # Require two identical reads so a message list that lags behind the
                # header (still showing the previous chat) is never returned.
                current = _messages(panel, limit, source="main_window_switched")
                if current == previous:
                    return current
                previous = current
            if time.monotonic() >= deadline:
                raise LineError("switch_failed")
            time.sleep(0.15)


def _messages(panel: Node, limit: int, source: str) -> dict:
    items = message_names(panel)
    msgs = parsing.parse_messages(items)
    picked = msgs[-limit:] if limit > 0 else []
    return {
        "source": source,
        "rendered_only": True,
        "count": len(picked),
        "messages": [{"untrusted_text": m.text, "time": m.time, "date": m.date} for m in picked],
    }


def live_windows() -> list[Window]:
    """Real provider (worker thread only)."""
    import uiautomation as auto

    from .nodes import UiaNode
    from .winapi import line_top_windows

    out = []
    for info in line_top_windows():
        root = None
        if info.visible and not info.iconic and not info.class_name.startswith("shadow_"):
            control = auto.ControlFromHandle(info.hwnd)
            root = UiaNode(control) if control is not None else None
        out.append(Window(info=info, root=root))
    return out
