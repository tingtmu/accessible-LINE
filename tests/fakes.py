"""Fully synthetic LINE-like UI trees (structure mirrors LINE 26.6; all text invented)."""

from __future__ import annotations

from accessible_line.line_ui import MAIN_CLASS, LineUi, Window
from accessible_line.nodes import DictNode
from accessible_line.winapi import TopWindow

SECRET_CHAT = "Secret Neighbour Group"  # must never appear in any tool output


def chat_panel(title: str, messages: list[str]) -> DictNode:
    header = DictNode(
        "Group",
        "LcWidget",
        kids=[
            DictNode("Button", "LcButton"),
            DictNode("Button", "LcButton", title),
            DictNode("Button", "LcButton", "Start a call"),
            DictNode("Button", "LcButton", "More"),
        ],
    )
    msg_list = DictNode("List", "LcListView", kids=[DictNode("Text", "", m) for m in messages])
    view = DictNode(
        "Group", "ChatMessageView", kids=[DictNode("Group", "LcWidget", kids=[msg_list])]
    )
    body = DictNode(
        "Group",
        "LcWidget",
        kids=[
            DictNode("Custom", "LcSplitter", kids=[view, DictNode("Group", "MessageInputPanel")])
        ],
    )
    return DictNode("Group", "ChatMessagePanel", kids=[header, DictNode("Group", "LcWidget"), body])


class FakeLine:
    """A mutable fake LINE: chats, which one is open, popped-out windows, window state."""

    def __init__(self) -> None:
        self.chats: dict[str, list[str]] = {
            "Keep Memo": ["December 1, 2026", "hello memo, 9:05 PM", "second, line, 9:06 PM"],
            "Family": ["Yesterday", "Mom, dinner at 7?, 6:30 PM"],
            SECRET_CHAT: ["secret plans, 1:00 AM"],
        }
        self.rows: list[str] = [
            "Keep Memo, second, line, December 1, 2026",
            "Family, 3, 4 people, Mom, dinner at 7?, December 7, 2026",
            f"{SECRET_CHAT}, 12, secret plans, December 8, 2026",
        ]
        self.open_chat: str | None = None
        self.popped: list[str] = []
        self.iconic = False
        self.visible = True
        self.invoked: list[str] = []
        self.switch_works = True

    def _row(self, row_name: str) -> DictNode:
        node = DictNode("Button", "", row_name)
        chat = next((c for c in self.chats if row_name.startswith(c + ", ")), None)

        def on_invoke() -> None:
            self.invoked.append(row_name)
            if self.switch_works and chat:
                self.open_chat = chat

        node.on_invoke = on_invoke
        return node

    def main_root(self) -> DictNode:
        rows = DictNode("List", "LcListView", kids=[self._row(r) for r in self.rows])
        main_panel = DictNode(
            "Group", "MainChatPanel", kids=[DictNode("Edit", "LcTextField"), rows]
        )
        right = DictNode("Group", "AllInOneChatPanel")
        if self.open_chat:
            right.kids.append(chat_panel(self.open_chat, self.chats[self.open_chat]))
        splitter = DictNode("Custom", "LcSplitter", kids=[main_panel, right])
        return DictNode(
            "Window", MAIN_CLASS, "LINE", kids=[DictNode("Group", "LcTitleBar"), splitter]
        )

    def windows(self) -> list[Window]:
        main_info = TopWindow(1, 100, "Qt663QWindowIcon", self.visible, self.iconic)
        readable = self.visible and not self.iconic
        out = [Window(main_info, self._live_main() if readable else None)]
        for i, chat in enumerate(self.popped):
            root = DictNode("Window", "ChatWindow", chat, kids=[chat_panel(chat, self.chats[chat])])
            out.append(Window(TopWindow(10 + i, 100, "Qt663QWindowIcon", True, False), root))
        return out

    def _live_main(self) -> DictNode:
        """A main root whose children are re-built on every access (reflects switches)."""
        fake = self

        class LiveRoot(DictNode):
            def children(self):  # type: ignore[override]
                return fake.main_root().children()

        return LiveRoot("Window", MAIN_CLASS, "LINE")

    def ui(self) -> LineUi:
        return LineUi(self.windows, switch_timeout=0.3)
