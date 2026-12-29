"""Fully synthetic LINE-like UI trees (structure mirrors LINE 26.6; all text invented)."""

from __future__ import annotations

import re
import zlib
from collections.abc import Callable

from PIL import Image

from accessible_line.line_ui import MAIN_CLASS, LineUi, Window
from accessible_line.nodes import DictNode
from accessible_line.winapi import TopWindow, ZWindow

SECRET_CHAT = "Secret Neighbour Group"  # must never appear in any tool output
POPOUT_CLASS = "ChatWindow"  # root UIA class of a popped-out chat window (live dump, 2026-12-10)
LINE_PID = 100
POPOUT_BUTTON = "Open in separate window"
MAIN_HWND = 1
EDIT_RECT = (400, 700, 900, 740)
SEARCH_RECT = (10, 40, 300, 60)  # the chat list's search field (main window)
SEARCH = "<search>"  # FakeLine.focus value: the search field has Qt focus
LIST_RECT = (400, 100, 900, 200)  # shows 10 message items of ITEM_H
ITEM_H = 10
CLIENT_RECT = (390, 50, 910, 760)  # a popped-out window's client area on the screen
BAR = "<bar>"  # FakeLine.focus value: a chat's search bar has Qt focus
# Buttons of the header and the search bar, above the list. LINE ignores the first click on each.
BAR_BUTTONS = {
    "opener": (800, 60, 820, 80),
    "call": (840, 60, 860, 80),
    "previous": (700, 82, 720, 98),
    "next": (725, 82, 745, 98),
    "open_result": (750, 82, 770, 98),
    "calendar": (800, 82, 820, 98),
    "close": (850, 82, 870, 98),
}
LOAD_PAGE = 5  # older items LINE loads per scroll at the top


class LiveNode(DictNode):
    """A node whose children / value are computed on every access (like a live UIA element)."""

    def __init__(self, control_type: str, class_name: str = "", **live) -> None:
        super().__init__(control_type, class_name)
        self._kids_fn: Callable[[], list] | None = live.get("kids_fn")
        self._value_fn: Callable[[], str] | None = live.get("value_fn")

    def children(self):  # type: ignore[override]
        return self._kids_fn() if self._kids_fn else list(self.kids)

    def value(self) -> str:
        return self._value_fn() if self._value_fn else super().value()


class Row(DictNode):
    """A message item whose rect follows the list as it scrolls, like a live UIA element. It
    keeps its place from the bottom when older items load, and is found by name after new ones."""

    def __init__(self, fake: FakeLine, title: str, name: str, from_end: int) -> None:
        super().__init__("Text", "", name)
        self._at = (fake, title, from_end)

    def rect(self) -> tuple[int, int, int, int]:
        fake, title, from_end = self._at
        msgs = fake.chats[title]
        if msgs[-1 - from_end] != self.name:
            from_end = len(msgs) - 1 - msgs.index(self.name)
        left, _, right, bottom = LIST_RECT
        h = fake.item_h
        b = bottom + (fake.scroll.get(title, 0) - from_end) * h
        return (left, int(b - h), right, int(b))


class Aliased:
    """Wraps a node and renames its class names: simulates a LINE update that changed the
    window structure. Children are wrapped lazily, so live nodes stay live."""

    def __init__(self, node, aliases: dict[str, str]) -> None:
        self._node = node
        self._aliases = aliases

    control_type = property(lambda self: self._node.control_type)
    name = property(lambda self: self._node.name)
    class_name = property(
        lambda self: self._aliases.get(self._node.class_name, self._node.class_name)
    )

    def children(self):
        return [Aliased(c, self._aliases) for c in self._node.children()]

    def value(self) -> str:
        return self._node.value()

    def rect(self):
        return self._node.rect()

    def invoke(self) -> bool:
        return self._node.invoke()


def chat_panel(fake: FakeLine, title: str) -> DictNode:
    shown = f"{title}, {fake.groups[title]}" if title in fake.groups else title
    header = DictNode(
        "Group",
        "LcWidget",
        kids=[
            DictNode("Button", "LcButton"),
            DictNode("Button", "LcButton", shown),
            bar_button("opener", fake.opener_name),
            DictNode("Group", "LcWidget"),
            bar_button("call", "Start a voice call", "LcImage"),
            DictNode("Button", "LcButton", POPOUT_BUTTON, on_invoke=lambda: fake.pop_out(title)),
            DictNode("Button", "LcButton", "Start a call", on_invoke=fake.call_started),
            DictNode("Button", "LcButton", "More"),
        ],
    )

    def items() -> list[DictNode]:
        msgs = fake.chats[title]
        return [Row(fake, title, m, len(msgs) - 1 - i) for i, m in enumerate(msgs)]

    msg_list = LiveNode("List", "LcListView", kids_fn=items)
    msg_list.bounds = LIST_RECT
    messages = DictNode("Group", "LcWidget", kids=[msg_list])
    view = LiveNode(
        "Group", "ChatMessageView", kids_fn=lambda: [messages, *search_bar(fake, title)]
    )
    edit = LiveNode("Edit", "AutoSuggestTextArea", value_fn=lambda: fake.inputs.get(title, ""))
    edit.bounds = EDIT_RECT
    decoys = [DictNode("Button", "LcButton", f"tool {i}") for i in range(4)]
    input_panel = DictNode(
        "Group", "MessageInputPanel", kids=[DictNode("Group", "LcWidget", kids=decoys), edit]
    )
    body = DictNode(
        "Group",
        "LcWidget",
        kids=[DictNode("Custom", "LcSplitter", kids=[view, input_panel])],
    )
    return DictNode("Group", "ChatMessagePanel", kids=[header, DictNode("Group", "LcWidget"), body])


def bar_button(key: str, name: str, class_name: str = "LcButton") -> DictNode:
    return DictNode("Button", class_name, name, bounds=BAR_BUTTONS[key])


def search_bar(fake: FakeLine, title: str) -> list[DictNode]:
    """The bar as probed (plan/032): text field, counter with two buttons after a result, then
    "Open search result" (after a result), "Calendar" and "Close"."""
    if fake.bar_chat != title:
        return []
    nav = DictNode("Group", "LcWidget")
    extra = []
    if fake.bar_hits:
        text = fake.counter_text or f"{fake.bar_at}/{len(fake.bar_hits)}"
        nav.kids = [
            DictNode("Text", "LcText", text), bar_button("previous", "x1"), bar_button("next", "x2"),
        ]  # fmt: skip
        extra = [bar_button("open_result", "x3")]
    field = DictNode("Edit", "LcTextField", text=fake.bar_text)
    box = DictNode("Group", "LcWidget", kids=[field, nav])
    buttons = [*extra, bar_button("calendar", "x4"), bar_button("close", "x5")]
    return [DictNode("Group", "LcWidget", kids=[box, *buttons]), DictNode("Group", "LcWidget")]


def popout_root(fake: FakeLine, title: str) -> DictNode:
    """A popped-out chat window shaped like the live dump: Qt shadow panes, a title bar, then
    LcSplitter > LcWidget > ChatMessagePanel. It has no chat list (`MainChatPanel`)."""
    shadows = [
        DictNode("Pane", f"shadow_{kind}_{i}") for kind in ("corner", "side") for i in range(4)
    ]
    title_bar = DictNode(
        "Group",
        "LcTitleBar",
        kids=[DictNode("Group", "LcWidget", kids=[DictNode("Button", "LcButton", "Pin")])],
    )
    body = DictNode(
        "Custom", "LcSplitter", kids=[DictNode("Group", "LcWidget", kids=[chat_panel(fake, title)])]
    )
    return DictNode("Window", POPOUT_CLASS, title, kids=[*shadows, title_bar, body])


class FakePoster:
    """Simulates LINE's reaction to posted messages: Qt focus, caret, typing, Return,
    End, Backspace. A click puts the caret near the start (as a real click at the left edge
    of a text box would), so code that clicks again before deleting is caught."""

    def __init__(self, fake: FakeLine) -> None:
        self.fake = fake
        self.log: list[str] = []
        self.caret = 0
        self.fail_chars_after: int | None = None  # raise OSError after N chars() calls
        self.backspaces: list[int] = []  # batch sizes

    def _chat_for(self, hwnd: int) -> str | None:
        if hwnd == MAIN_HWND:
            return self.fake.open_chat
        i = hwnd - 10
        return self.fake.popped[i] if 0 <= i < len(self.fake.popped) else None

    def click(self, hwnd: int, screen_x: int, screen_y: int, step: float = 0) -> None:
        self.log.append("click")
        left, top, right, bottom = EDIT_RECT
        inside = left <= screen_x < right and top <= screen_y < bottom
        for key, (bl, bt, br, bb) in BAR_BUTTONS.items():
            if hwnd != MAIN_HWND and bl <= screen_x < br and bt <= screen_y < bb:
                if step:  # live: these buttons ignore a click posted all at once
                    self.fake.bar_click(key, self._chat_for(hwnd))
                return
        sl, st, sr, sb = SEARCH_RECT
        if hwnd == MAIN_HWND and sl <= screen_x < sr and st <= screen_y < sb:
            if self.fake.search_works:  # else focus stays where it was
                self.fake.focus = SEARCH
                self.caret = len(self.fake.search) // 2  # a click mid-field: caret mid-text
            return
        if self.fake.click_focuses and inside:
            self.fake.focus = self._chat_for(hwnd)
            self.caret = min(1, len(self.fake.inputs.get(self.fake.focus or "", "")))

    def chars(self, hwnd: int, text: str) -> None:
        self.log.append("chars")
        if self.fail_chars_after is not None:
            if self.fail_chars_after == 0:
                raise OSError("PostMessage failed")
            self.fail_chars_after -= 1
        # Live (research/multiline.md): U+2028 inserts a line break, a posted LF is ignored.
        text = text.replace("\n", "").replace("\u2028", "\n")
        chat = self.fake.focus
        if chat == SEARCH and hwnd == MAIN_HWND:
            f = self.fake
            f.search = f.search[: self.caret] + text + f.search[self.caret :]
            self.caret += len(text)
            return
        if chat == BAR:
            self.fake.bar_text += text
            if self.fake.after_chars:
                self.fake.after_chars()
            return
        if chat is None or self._chat_for(hwnd) != chat:
            self.fake.stray += text
            return
        value = self.fake.inputs.get(chat, "")
        typed = self.fake.typing_filter(text)
        self.fake.inputs[chat] = value[: self.caret] + typed + value[self.caret :]
        self.caret += len(typed)
        if self.fake.after_chars:
            self.fake.after_chars()

    def enter(self, hwnd: int) -> None:
        self.log.append("enter")
        chat = self.fake.focus
        if chat is None:
            return
        if chat == BAR:
            self.fake.bar_search()
            return
        value = self.fake.inputs.get(chat, "")
        if not self.fake.send_key_enter:
            self.fake.inputs[chat] = value + "\n"
            self.caret = len(value) + 1
        elif value and self.fake.enter_sends:
            shown = re.sub(r"\n+", " ", value)  # LINE's item Name joins lines with a space
            self.fake.chats[chat].append(f"{shown}, 9:10 PM")
            self.fake.sent.append((chat, value))
            self.fake.inputs[chat] = ""
            self.caret = 0

    def wheel(self, hwnd: int, screen_x: int, screen_y: int, notches: int) -> None:
        """One notch scrolls one item; at the top, LINE loads LOAD_PAGE older items."""
        self.log.append("wheel")
        chat = self._chat_for(hwnd)
        if chat is None:
            return
        f = self.fake
        for _ in range(abs(notches)):
            top = max(0, len(f.chats[chat]) - (LIST_RECT[3] - LIST_RECT[1]) // f.item_h)
            s = f.scroll.get(chat, 0)
            if notches > 0 and s >= top and f.older.get(chat):
                page = f.older[chat][-LOAD_PAGE:]
                f.older[chat] = f.older[chat][: -len(page)]
                f.chats[chat] = page + f.chats[chat]
            elif notches > 0:
                f.scroll[chat] = min(top, s + f.items_per_notch)
            elif s <= 0 and f.newer.get(chat) and f.newer_lag > 0:
                f.newer_lag -= 1  # LINE is still loading: this looks like the bottom
            elif s <= 0 and f.newer.get(chat):
                f.newer_lag = f.newer_lag_each
                page, f.newer[chat] = f.newer[chat][:LOAD_PAGE], f.newer[chat][LOAD_PAGE:]
                f.chats[chat] = f.chats[chat] + page
                f.scroll[chat] = len(page)
            else:
                f.scroll[chat] = max(0, s - 1)
            f.wheel_total += 1 if notches > 0 else -1

    def escape(self, hwnd: int) -> None:
        self.log.append("escape")
        f = self.fake
        if f.bar_chat is None:
            f.popped.remove(self._chat_for(hwnd))  # live: Escape closes the window
        elif f.escape_works:
            f.bar_chat, f.bar_hits, f.focus = None, [], None

    def end(self, hwnd: int) -> None:
        self.log.append("end")
        f = self.fake
        if f.focus == SEARCH:
            self.caret = len(f.search)
            return
        value = f.inputs.get(f.focus or "", "")
        stop = value.find("\n", self.caret)  # Qt: End stops at the end of the caret's line
        self.caret = len(value) if stop < 0 else stop

    def backspace(self, hwnd: int, count: int) -> None:
        self.log.append("backspace")
        self.backspaces.append(count)
        chat = self.fake.focus
        if chat == SEARCH and hwnd == MAIN_HWND:
            cut = max(0, self.caret - count)
            self.fake.search = self.fake.search[:cut] + self.fake.search[self.caret :]
            self.caret = cut
            return
        if chat is not None:
            value = self.fake.inputs.get(chat, "")
            cut = max(0, self.caret - count)
            self.fake.inputs[chat] = value[:cut] + value[self.caret :]
            self.caret = cut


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
            "Family, 4 people, 3, Mom, dinner at 7?, December 7, 2026",  # live group order
            f"{SECRET_CHAT}, 12, secret plans, December 8, 2026",
        ]
        self.groups: dict[str, str] = {}  # chat -> member token its header shows ("4 people")
        self.search = ""  # the chat list's search field
        self.search_works = True
        self.offlist: list[str] = []  # rows not in the shown list, found by the search box
        self.open_chat: str | None = None
        self.popped: list[str] = []
        self.iconic = False
        self.visible = True
        self.invoked: list[str] = []
        self.switch_works = True
        # send simulation
        self.inputs: dict[str, str] = {}
        self.focus: str | None = None  # chat whose input has Qt focus
        self.click_focuses = True
        self.send_key_enter = True
        self.enter_sends = True
        self.stray = ""  # chars that went to a non-input widget
        self.sent: list[tuple[str, str]] = []
        self.fg_pid = 999  # some other app is in the foreground
        self.fg_hwnd: int | None = None  # with LINE in front: which window (None: the newest)
        self.input_time = 1000  # GetLastInputInfo().dwTime
        self.idle_ms = 60_000  # time since that input
        self.keys_held = False
        self.on_input_poll: Callable[[], None] | None = None
        self.root_at = 0  # top-level window under a point (0: none / not LINE)
        self.handed_back: list[int] = []
        self.hand_back_works = True
        # scrolling: older items not loaded yet, notches scrolled up from the bottom
        self.older: dict[str, list[str]] = {}
        self.scroll: dict[str, int] = {}
        self.wheel_total = 0
        # searching in a chat: the bar's state, and newer items a jump unloaded
        self.newer: dict[str, list[str]] = {}
        self.newer_lag = self.newer_lag_each = 0  # notches before each part of `newer` loads
        self.opener_name = "Search chat"
        self.bar_chat: str | None = None
        self.bar_text = ""
        self.bar_hits: list[str] = []
        self.bar_at = 0
        self.bar_clicks: list[str] = []
        self.bar_focuses = True  # opening the bar puts the caret in its field
        self.escape_works = True
        self.counter_text: str | None = None
        self.search_misses: set[str] = set()  # items LINE's search does not find
        self.on_jump: Callable[[], None] | None = None
        self.item_h = ITEM_H
        self.items_per_notch = 1  # up; one item a notch down
        self.captures: list[int] = []  # captured window handles
        self.on_capture: Callable[[], None] | None = None  # runs after each capture
        self.client = CLIENT_RECT
        self.blank = False  # LINE has not painted the window
        self.typing_filter: Callable[[str], str] = lambda t: t
        self.after_chars: Callable[[], None] | None = None
        self.poster = FakePoster(self)
        self.class_aliases: dict[str, str] = {}  # real class name -> renamed (structure change)
        self.calls = 0  # "Start a call" presses: must stay 0
        self.popout_works = True
        self.invoke_brings_front = False
        # z-order, top first (only windows the tests care about) and per-window flags
        self.z: list[int] = [PREV_HWND, MAIN_HWND]
        self.topmost: set[int] = set()
        self.unusable: set[int] = set()  # hidden, minimized or cloaked
        self.placed: list[tuple[int, int]] = []

    def raise_(self, hwnd: int) -> None:
        """Bring `hwnd` to the top of the normal band (below topmost windows)."""
        if hwnd in self.z:
            self.z.remove(hwnd)
        top = sum(1 for h in self.z if h in self.topmost)
        self.z.insert(top, hwnd)

    def pop_out(self, title: str) -> None:
        """The header's "open in separate window": like LINE, the chat leaves the main window
        and its new window comes to the front."""
        self.fg_pid = LINE_PID
        self.raise_(MAIN_HWND)
        if self.popout_works and title not in self.popped:
            self.popped.append(title)
            if self.open_chat == title:
                self.open_chat = None
            self.raise_(10 + len(self.popped) - 1)

    def bar_click(self, key: str, chat: str | None) -> None:
        first = key not in self.bar_clicks
        self.bar_clicks.append(key)
        if first or (self.bar_chat is None and key not in ("opener", "call")):
            return
        if key == "opener" and self.bar_chat is None:
            self.bar_chat, self.bar_text = chat, ""
            if self.bar_focuses:
                self.focus = BAR
        elif key == "previous" and self.bar_at > 1:
            self.bar_at -= 1
            self._jump()

    def bar_search(self) -> None:
        chat = self.bar_chat or ""
        items = self.older.get(chat, []) + self.chats[chat] + self.newer.get(chat, [])
        self.bar_hits = [
            i for i in items  # live: a Latin word only from its start
            if re.search(r"(?<![a-z0-9])" + re.escape(self.bar_text.casefold()), i.casefold())
            and i not in self.search_misses
        ]  # fmt: skip
        self.bar_at = len(self.bar_hits)
        if self.bar_hits:
            self._jump()

    def _jump(self) -> None:
        """Centre the hit, as far as the list can scroll. A hit that is not loaded replaces the list
        by a part of the history around it."""
        chat = self.bar_chat or ""
        item = self.bar_hits[self.bar_at - 1]
        if item not in self.chats[chat]:
            items = self.older.get(chat, []) + self.chats[chat] + self.newer.get(chat, [])
            i = items.index(item)
            a, b = max(0, i - 12), i + 12
            self.older[chat], self.chats[chat], self.newer[chat] = items[:a], items[a:b], items[b:]
        msgs = self.chats[chat]
        same = self.bar_hits[self.bar_at - 1 :].count(item)  # of equal items: which one
        at = [i for i, m in enumerate(msgs) if m == item][-same]
        rows = (LIST_RECT[3] - LIST_RECT[1]) / self.item_h
        top = max(0, len(msgs) - rows)
        want = len(msgs) - 1 - at - rows / 2 + 0.5
        self.scroll[chat] = min(top, max(0, want))  # type: ignore[assignment]
        if self.on_jump:
            self.on_jump()

    def call_started(self) -> None:
        self.calls += 1

    def _row(self, row_name: str) -> DictNode:
        node = DictNode("Button", "", row_name)
        chat = next((c for c in self.chats if row_name.startswith(c + ", ")), None)

        def on_invoke() -> None:
            self.invoked.append(row_name)
            if self.invoke_brings_front:  # live: a row Invoke brings LINE to the front
                self.fg_pid = LINE_PID
                self.raise_(MAIN_HWND)
            if self.switch_works and chat:
                self.open_chat = chat
                self.focus = chat  # live: the opened chat's input takes Qt focus

        node.on_invoke = on_invoke
        return node

    def main_root(self) -> DictNode:
        shown = (
            [r for r in self.rows + self.offlist if self.search.lower() in r.lower()]
            if self.search
            else self.rows
        )
        rows = DictNode("List", "LcListView", kids=[self._row(r) for r in shown])
        search = LiveNode("Edit", "LcTextField", value_fn=lambda: self.search)
        search.bounds = SEARCH_RECT
        main_panel = DictNode("Group", "MainChatPanel", kids=[search, rows])
        right = DictNode("Group", "AllInOneChatPanel")
        if self.open_chat:
            right.kids.append(chat_panel(self, self.open_chat))
        splitter = DictNode("Custom", "LcSplitter", kids=[main_panel, right])
        return DictNode(
            "Window", MAIN_CLASS, "LINE", kids=[DictNode("Group", "LcTitleBar"), splitter]
        )

    def windows(self) -> list[Window]:
        main_info = TopWindow(MAIN_HWND, LINE_PID, "Qt663QWindowIcon", self.visible, self.iconic)
        readable = self.visible and not self.iconic
        out = [Window(main_info, self._live_main() if readable else None)]
        for i, chat in enumerate(self.popped):
            root = popout_root(self, chat)
            out.append(Window(TopWindow(10 + i, LINE_PID, "Qt663QWindowIcon", True, False), root))
        if self.class_aliases:
            out = [Window(w.info, w.root and Aliased(w.root, self.class_aliases)) for w in out]
        return out

    def _live_main(self) -> DictNode:
        """A main root whose children are re-built on every access (reflects switches)."""
        return LiveNode("Window", MAIN_CLASS, kids_fn=lambda: self.main_root().children())

    def capture(self, hwnd: int) -> Image.Image:
        """The client area: white, each message row in `row_color`."""
        self.captures.append(hwnd)
        x, y, right, bottom = CLIENT_RECT
        im = Image.new("RGB", (right - x, bottom - y), "white")
        chat = self.popped[hwnd - 10]
        n = len(self.chats[chat])
        for i, name in enumerate(self.chats[chat]):
            left, t, r, b = Row(self, chat, name, n - 1 - i).rect()
            if not self.blank and b > LIST_RECT[1] and t < LIST_RECT[3]:
                im.paste(row_color(name), (left - x, t - y, r - x, b - y))
                im.putpixel((left - x, max(t, LIST_RECT[1]) - y), (0, 0, 0))  # not one colour
        if self.on_capture:
            self.on_capture()
        return im

    def ui(self, hand_back_focus: bool = False) -> LineUi:
        return LineUi(
            self.windows,
            switch_timeout=0.3,
            poster=self.poster,
            desktop=FakeDesktop(self),
            hand_back_focus=hand_back_focus,
            grow_wait=0.1,
            grab=self.capture,
        )


def row_color(name: str) -> tuple[int, int, int]:
    n = zlib.crc32(name.encode())
    return (n & 0x7F, n >> 8 & 0x7F, 128 + (n >> 16 & 0x7F))


PREV_HWND = 777  # the user's own window, in front before LINE jumped


class FakeDesktop:
    """The user's desktop: `fake.fg_pid` says who is in front; `fake.input_time` /
    `fake.idle_ms` / `fake.keys_held` simulate the user's input."""

    def __init__(self, fake: FakeLine) -> None:
        self.f = fake

    def foreground_window(self) -> int:
        if self.f.fg_pid != LINE_PID:
            return PREV_HWND
        if self.f.fg_hwnd is not None:
            return self.f.fg_hwnd
        return 10 + len(self.f.popped) - 1 if self.f.popped else MAIN_HWND  # newest window

    def foreground_pid(self) -> int:
        return self.f.fg_pid

    def window_pid(self, hwnd: int) -> int:
        return LINE_PID if hwnd == MAIN_HWND or 10 <= hwnd < 100 else 999

    def last_input(self) -> int:
        if self.f.on_input_poll:
            self.f.on_input_poll()
        return self.f.input_time

    def tick(self) -> int:
        return (self.f.input_time + self.f.idle_ms) & 0xFFFFFFFF

    def keys_down(self) -> bool:
        return self.f.keys_held

    def root_at(self, screen_x: int, screen_y: int) -> int:
        return self.f.root_at

    def client_rect(self, hwnd: int) -> tuple[int, int, int, int]:
        return self.f.client

    def window_shown(self, hwnd: int) -> bool:
        return True

    def set_foreground(self, hwnd: int) -> bool:
        self.f.handed_back.append(hwnd)
        if self.f.hand_back_works:
            self.f.fg_pid = 999
            self.f.raise_(hwnd)
        return self.f.hand_back_works

    def zwindow(self, hwnd: int) -> ZWindow | None:
        if hwnd not in self.f.z:
            return None
        return ZWindow(
            hwnd, self.window_pid(hwnd), hwnd in self.f.topmost, hwnd not in self.f.unusable
        )

    def windows_above(self, hwnd: int) -> list[ZWindow]:
        if hwnd not in self.f.z:
            return []
        above = self.f.z[: self.f.z.index(hwnd)]
        return [z for h in reversed(above) if (z := self.zwindow(h)) is not None]

    def place_below(self, hwnd: int, after: int) -> bool:
        self.f.placed.append((hwnd, after))
        self.f.z.remove(hwnd)
        self.f.z.insert(self.f.z.index(after) + 1, hwnd)
        return True
