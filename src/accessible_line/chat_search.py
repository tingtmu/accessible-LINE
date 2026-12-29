"""Search one popped-out Chat with LINE's own search bar (plan/032). Runs on the UIA worker thread.

Everything is found by class and structure. LINE ignores the first click on a newly shown button, so
buttons are clicked until the change is seen; never "Calendar" (it takes the foreground), "Next" or
"Open search result". Facts: research/search-and-capture.md.
"""

from __future__ import annotations

import logging
import re
import time
import unicodedata
from dataclasses import dataclass

from . import line_ui, parsing
from .errors import LineError
from .line_ui import EDGE_PX, InputGuard, LineUi, Window
from .nodes import Node, find_first
from .redact import redact
from .results import Message, MessagesFound, SearchHit

log = logging.getLogger(__name__)

MAX_KEYWORD = 50
CLICK_STEP = 0.05  # between move, press and release
CLICK_WAITS = (0.6, 2.0, 2.0)  # the first click is usually ignored; a late one must not be doubled
RESULT_WAIT = 4.0  # for the counter after Return: none means no hit
FIND_WAIT = 1.5  # for the list to stand still on a hit
SETTLE = 0.15  # the counter moves before the list does
LOOK_STEP = 0.1  # between two looks
ESCAPE_WAIT = 2.0
RELEASE_WAIT = 2.0  # for a held key or mouse button before cleaning up
NEWEST_RUN = 3  # newest messages that must be back at the end
NEWEST_WAIT = 3.0  # for more to load, at the bottom of what is loaded
_COUNTER = re.compile(r"(\d[\d,]*)\s*/\s*(\d[\d,]*)")


def clean_keyword(raw: str) -> str:
    keyword = raw.strip()
    bad = any(unicodedata.category(c) in ("Cc", "Cs", "Zl", "Zp") for c in keyword)
    if not keyword or len(keyword) > MAX_KEYWORD or bad:
        raise LineError("invalid_keyword")
    return keyword


def contains(text: str, keyword: str) -> bool:
    """As LINE matches: a Latin word only from its start, anything else anywhere."""
    word = _fold(keyword)
    start = r"(?<![a-z0-9])" if re.match("[a-z0-9]", word) else ""
    return re.search(start + re.escape(word), _fold(text)) is not None


def _fold(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


@dataclass(frozen=True)
class _Found:
    """A hit in the messages loaded when it was found."""

    messages: list[parsing.Message]
    index: int

    @property
    def message(self) -> parsing.Message:
        return self.messages[self.index]


def search(
    ui: LineUi,
    name: str,
    keyword: str,
    limit: int,
    context: int,
    group: bool = False,
    allow_popout: bool = False,
    redact_text: bool = True,
) -> MessagesFound:
    """The newest `limit` hits for `keyword` (from `clean_keyword`), each with `context` messages
    around it. The chat must be at its bottom, and is brought back there."""
    started = time.monotonic()
    win, panel, source = ui._locate(
        name, False, strict=True, group=group, allow_popout=allow_popout, popout_only=True
    )
    ui._read_stable(panel, name, line_ui.ALL_ITEMS, source)  # a new window may still be loading
    if line_ui.input_edit(panel).value() != "":
        raise LineError("input_not_empty")  # so that our Return can never send a draft
    lst = line_ui._message_list(panel)
    bar = _Bar(ui, win, panel, name, keyword, group)
    guard = None if bar.node() is not None else ui._scroll_guard(win, lst)
    if guard is None:
        raise LineError("search_unavailable")
    run = _Run(ui, win, lst, bar, guard, keyword, group, started)
    newest = run.messages()[-NEWEST_RUN:]
    try:
        bar.open(guard)
        bar.submit(guard)
        found, total, missed, early = run.collect(limit, redact_text)
    except Exception as exc:
        if run.restore(newest):
            raise
        log.error(
            "search error: %s", exc.code if isinstance(exc, LineError) else type(exc).__name__
        )
        raise LineError("search_not_restored") from None
    restored = run.restore(newest)
    return MessagesFound(
        chat_name=name,
        source=source,
        count=len(found),
        total_hits=total,
        hits=[_hit(f, context, redact_text) for f in found],
        not_located=missed or None,
        stopped_early=early or None,
        chat_not_restored=None if restored else True,
    )


def _hit(found: _Found, context: int, redact_text: bool) -> SearchHit:
    def view(m: parsing.Message) -> Message:
        # No attachment number: it counts from the end of what is loaded, here maybe an old part.
        text = redact(m.text) if redact_text else m.text
        return line_ui.to_message(m).model_copy(
            update={"untrusted_text": text, "attachment_number": None}
        )

    i, messages = found.index, found.messages
    return SearchHit(
        message=view(messages[i]),
        before=[view(m) for m in messages[max(0, i - context) : i]],
        after=[view(m) for m in messages[i + 1 : i + 1 + context]],
    )


class _Bar:
    """The chat's search bar: a Group of the message view that holds a text field."""

    def __init__(
        self, ui: LineUi, win: Window, panel: Node, name: str, keyword: str, group: bool
    ) -> None:
        self._ui, self._win, self._panel = ui, win, panel
        self._name, self._keyword, self._group = name, keyword, group
        self.touched = False  # we clicked the opener: what is open may be ours

    @property
    def _hwnd(self) -> int:
        return self._win.info.hwnd

    def _parts(self) -> tuple[Node, Node] | None:
        """(bar, text field)"""
        view = find_first(self._panel, class_name="ChatMessageView")
        for bar in view.children() if view else []:
            for box in bar.children():
                if box.control_type != "Group":
                    continue  # the message list: do not walk its items
                for n in box.children():
                    if n.control_type == "Edit" and n.class_name == "LcTextField":
                        return bar, n
        return None

    def node(self) -> Node | None:
        parts = self._parts()
        return parts and parts[0]

    def text(self) -> str | None:
        """What the field holds; None: no bar."""
        parts = self._parts()
        return None if parts is None else parts[1].value()

    def still(self) -> bool:
        root = self._win.root
        return line_ui.shows_chat(root, line_ui._chat_panel(root), self._name, self._group)  # type: ignore[arg-type]

    def _opener(self) -> Node:
        """The button right before the header's only Group. "Start a call" comes after it."""
        kids = self._panel.children()
        header = kids[0].children() if kids else []
        groups = [i for i, n in enumerate(header) if n.control_type == "Group"]
        node = header[groups[0] - 1] if len(groups) == 1 and groups[0] > 0 else None
        if (
            node is None
            or (node.control_type, node.class_name) != ("Button", "LcButton")
            or not node.name
            or node.name in parsing.POPOUT_BUTTON_NAMES
            or line_ui.header_token(self._panel, self._name) is None
            or parsing.header_matches(node.name, self._name)
            or parsing.header_member_token(node.name, self._name) is not None
        ):
            raise LineError("ui_not_recognized")
        return node

    def _click(self, node: Node) -> None:
        left, top, right, bottom = node.rect()
        if right - left < 4 or bottom - top < 4:
            raise LineError("ui_not_recognized")
        self._ui._poster.click(self._hwnd, (left + right) // 2, (top + bottom) // 2, CLICK_STEP)

    def open(self, guard: InputGuard) -> None:
        for wait in CLICK_WAITS:
            guard.check()
            opener = self._opener()
            self.touched = True
            self._click(opener)
            if line_ui._wait_until(lambda: self.node() is not None, wait):
                return
        raise LineError("ui_not_recognized")

    def submit(self, guard: InputGuard) -> None:
        """Type the keyword and press Return. LINE put the caret in the field when it opened; one
        character goes first to prove it."""
        poster, keyword = self._ui._poster, self._keyword
        guard.check()
        poster.chars(self._hwnd, keyword[0])
        if not line_ui._wait_until(lambda: self.text() == keyword[0], 1.0):
            self._take_back(keyword[0])
            raise LineError("search_failed")
        if len(keyword) > 1:
            guard.check()
            poster.chars(self._hwnd, keyword[1:])
            if not line_ui._wait_until(lambda: self.text() == keyword, 1.5):
                self._take_back(keyword[1:])
                raise LineError("search_failed")
        # Nothing between these checks and Return.
        if not self.still() or line_ui.input_edit(self._panel).value() != "":
            raise LineError("search_failed")
        if self.text() != keyword:
            raise LineError("search_failed")
        guard.check()
        poster.enter(self._hwnd)

    def _take_back(self, typed: str) -> None:
        """Our text may have gone into the message box, where the user's next Enter would send it."""
        edit = line_ui.input_edit(self._panel)
        value = edit.value()
        if not value:
            return
        if typed.startswith(value) and self.still():
            self._ui._poster.end(self._hwnd)
            self._ui._poster.backspace(self._hwnd, len(line_ui.utf16_units(value)))
            line_ui._wait_until(lambda: edit.value() == "", 1.0)
        if edit.value():
            raise LineError("input_changed")

    def _nav(self) -> list[Node] | None:
        """The counter, "Previous" and "Next"; None before a result."""
        bar = self.node()
        for box in bar.children() if bar else []:
            for part in box.children():
                kids = part.children() if part.control_type == "Group" else []
                if any(k.class_name == "LcText" for k in kids):
                    return kids
        return None

    def counter(self) -> tuple[int, int] | None:
        """(number of the shown hit, counted from the oldest; hits). None: no counter."""
        nav = self._nav()
        if nav is None:
            return None
        text = next(k.name for k in nav if k.class_name == "LcText")
        m = _COUNTER.fullmatch(text.strip())
        if m is None:  # must not pass for "no hit"
            raise LineError("ui_not_recognized")
        return int(m[1].replace(",", "")), int(m[2].replace(",", ""))

    def previous(self, at: tuple[int, int], first: bool, guard: InputGuard) -> bool:
        """Go to the next older hit. False: the counter did not go to exactly that one."""
        for wait in CLICK_WAITS[:2] if first else CLICK_WAITS[1:2]:
            if not guard.ok() or self.counter() != at or self.text() != self._keyword:
                return False
            buttons = [k for k in self._nav() or [] if k.control_type == "Button"]
            if len(buttons) != 2:
                raise LineError("ui_not_recognized")
            self._click(buttons[0])
            if line_ui._wait_until(lambda: self.counter() == (at[0] - 1, at[1]), wait):
                return True
        return False

    def close(self) -> bool:
        """Escape, only while the bar holds our text: without a bar it closes the window. False:
        the bar is still open (the user has taken it over, or LINE did not react)."""
        for _ in range(2):
            text = self.text()
            if text is None:
                return True
            if not self._keyword.startswith(text) or self._ui.user_in_line():
                return False
            self._ui._poster.escape(self._hwnd)
            if line_ui._wait_until(lambda: self.node() is None, ESCAPE_WAIT):
                return True
        return False


class _Run:
    """Walks the hits and brings the chat back."""

    def __init__(
        self, ui: LineUi, win: Window, lst: Node, bar: _Bar, guard: InputGuard, keyword: str,
        group: bool, started: float,
    ) -> None:  # fmt: skip
        self._ui, self._win, self._lst, self._bar = ui, win, lst, bar
        self._guard, self._keyword, self._started = guard, keyword, started
        self._group = group

    def messages(self) -> list[parsing.Message]:
        return parsing.parse_messages([i.name for i in line_ui._texts(self._lst)])

    def collect(self, limit: int, redact_text: bool) -> tuple[list[_Found], int, int, bool]:
        """(hits, LINE's total, hits not located, stopped early)"""
        bar, guard = self._bar, self._guard
        line_ui._wait_until(lambda: bar.counter() is not None, RESULT_WAIT)
        at = bar.counter()
        if at is None:
            return [], 0, 0, False
        total = at[1]
        found: list[_Found] = []
        last: _Found | None = None
        missed = hidden = 0
        early = False
        while True:
            hit = self._find(last)
            if not guard.ok() or bar.counter() != at:
                early = True
                break
            if hit is None:
                missed += 1
            elif redact_text and not contains(redact(hit.message.text), self._keyword):
                hidden += 1  # only in a secret: do not confirm a guess
            else:
                found.append(hit)
            last = hit or last
            if len(found) + missed >= limit or at[0] <= 1:
                break
            late = time.monotonic() >= self._started + line_ui.SCROLL_UP_BY
            if late or not bar.previous(at, at[0] == total, guard):
                early = True
                break
            at = (at[0] - 1, total)
        if early and not found and not guard.ok():
            raise LineError("line_in_use")
        return found, total - hidden, missed, early

    def _find(self, last: _Found | None) -> _Found | None:
        """The message of the current hit, once two looks in a row agree."""
        deadline = time.monotonic() + FIND_WAIT
        before = None
        time.sleep(SETTLE)
        while True:
            now = self._look(last)
            if now is not None and now == before:
                return now[0]
            before = now
            if time.monotonic() >= deadline:
                return None
            time.sleep(LOOK_STEP)

    def _look(self, last: _Found | None) -> tuple[_Found, tuple[int, int, int, int]] | None:
        """LINE centres the hit, except where the list cannot scroll that far: there it is in the
        half towards that end, and its text decides (the newest that is older than `last`)."""
        items = line_ui._texts(self._lst)
        if not items:
            return None
        messages = parsing.parse_messages([i.name for i in items])
        end = _position(messages, last)
        _, top, _, bottom = self._lst.rect()
        middle = (top + bottom) // 2
        at_top = items[0].rect()[1] >= top - EDGE_PX
        at_bottom = items[-1].rect()[3] <= bottom + EDGE_PX
        for i in reversed(range(end)):
            if not contains(messages[i].text, self._keyword):
                continue
            rect = items[messages[i].item].rect()
            off = (rect[1] + rect[3]) // 2 - middle
            lower = at_bottom and (at_top or off >= -EDGE_PX)
            upper = at_top and (at_bottom or off <= EDGE_PX)
            if lower or upper:  # LINE does not search sender names
                body = _body(messages, i) if self._group else messages[i].text
                if contains(body, self._keyword):
                    return _Found(messages, i), rect
            elif abs(off) <= EDGE_PX and not (at_top or at_bottom):
                return _Found(messages, i), rect
        return None

    def restore(self, newest: list[parsing.Message]) -> bool:
        """Close the bar and go back to the bottom. Never raises (runs in a finally)."""
        try:
            # A click in LINE right now must not leave the bar open and the chat scrolled up.
            line_ui._wait_until(lambda: not self._ui.user_in_line(), RELEASE_WAIT)
            return not self._bar.touched or (self._bar.close() and self._to_bottom(newest))
        except Exception as exc:  # noqa: BLE001
            log.error("search restore error: %s", type(exc).__name__)
            return False

    def _to_bottom(self, newest: list[parsing.Message]) -> bool:
        """At the bottom of a loaded part LINE may still be loading the rest: the newest messages of
        before must be there too. Goes on as long as more is being loaded."""
        ui, lst, hwnd = self._ui, self._lst, self._win.info.hwnd
        give_up, count = 0.0, -1
        while True:
            left, top, right, bottom = lst.rect()  # it grew when the bar closed
            cx, cy = (left + right) // 2, (top + bottom) // 2
            ui._scroll_back(
                lst, hwnd, cx, cy, bottom, self._guard, self._started,
                lambda: line_ui._quiet(self._bar.still),
            )  # fmt: skip
            if not line_ui._at_bottom(lst):
                return False
            messages, now = self.messages(), time.monotonic()
            if _has_run(messages, newest):
                return True
            if len(messages) != count:
                count, give_up = len(messages), now + NEWEST_WAIT
            if (
                now >= min(give_up, self._started + line_ui.SCROLL_BACK_BY)
                or ui.user_in_line()
                or not self._bar.still()
            ):
                return False
            ui._poster.wheel(hwnd, cx, cy, -1)
            time.sleep(0.2)


def _body(messages: list[parsing.Message], i: int) -> str:
    """A Group message without its sender. "<sender>, <body>" looks like an own "<words>, <words>":
    only what starts several loaded messages counts as a sender."""
    head, sep, rest = messages[i].text.partition(", ")
    many = sep and sum(m.text.startswith(head + sep) for m in messages) > 1
    return rest if many else messages[i].text


def _same(a: parsing.Message, b: parsing.Message) -> bool:
    """The same message in two looks: a date can be unknown in one (its separator not loaded)."""
    return (a.text, a.time) == (b.text, b.time) and (a.date == b.date or not (a.date and b.date))


def _run_at(messages: list[parsing.Message], run: list[parsing.Message]) -> int | None:
    """Where `run` last starts in `messages`."""
    for i in reversed(range(len(messages) - len(run) + 1)):
        if all(_same(m, r) for m, r in zip(messages[i:], run, strict=False)):
            return i
    return None


def _has_run(messages: list[parsing.Message], run: list[parsing.Message]) -> bool:
    return _run_at(messages, run) is not None


def _position(messages: list[parsing.Message], last: _Found | None) -> int:
    """Index of the hit `last` in `messages`, else their number: it is no longer loaded."""
    if last is None:
        return len(messages)
    if len(messages) == len(last.messages) and _has_run(messages, last.messages):
        return last.index
    first = max(0, last.index - 1)
    at = _run_at(messages, last.messages[first : last.index + 2])
    return len(messages) if at is None else at + last.index - first
