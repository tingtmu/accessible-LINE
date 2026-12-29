"""LINE window logic over the Node abstraction. Runs on the UIA worker thread.

Privacy: functions here may *see* every chat, but only return data for chat
names passed in by the caller (already allowlist-checked).
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, NoReturn, Protocol

from . import capture, dates, parsing, redact
from .dates import DateRange
from .errors import LineError
from .nodes import Node, find_first
from .policy import mention_trigger
from .postinput import Poster, utf16_units
from .results import ChatState, LineState, Message, MessagesRead, SendStatus, Source
from .winapi import LiveDesktop, TopWindow, ZWindow

MAIN_CLASS = "AllInOneWindow"
TYPE_CHUNK = 250  # code points per posted batch (<= 500 UTF-16 units)
_NEWLINES = "\r\n\u2029"
# Posted for "\n": LINE inserts a line break, which reads back as "\n". It ignores a posted LF, and
# Return would send (research/multiline.md).
LINE_SEPARATOR = "\u2028"
IDLE_MS = 1500  # with LINE in front: no user input for this long before typing or scrolling
IDLE_WAIT = 5.0  # how long to wait for that
SCROLL_BURST = 20  # wheel notches per step (one posted message each)
# Seconds (plan/029; all of it plus the LINE mutex wait must fit server.READ_TIMEOUT):
SCROLL_BUDGET = 20.0  # to scroll up for older messages; the same again to scroll back
SCROLL_UP_BY = 26.0  # up ends by this long after the read began (a pop-out may be slow)
SCROLL_BACK_BY = 40.5  # and the way back by this
EDGE_PX = 2
# Viewing an Attachment (plan/030):
NOTCH_PX = 250  # a wheel notch scrolls less than this; a larger one is measured on the way
NEWEST = 10  # messages compared to see that none arrived
CAPTURE_TRIES = 3
SETTLE_WAIT = 2.0  # for a row to stop moving after a scroll
PAINT_WAIT = 0.3  # for LINE to draw it
ALL_ITEMS = 1_000_000
LOAD_WAIT = 2.0  # at the bottom: for LINE to load newer messages, if there are any
HAND_BACK_WAIT = 2.0  # how long LINE may take to activate a new popped-out window
HAND_BACK_SETTLE = 0.3
_POPPED_SOURCES = ("popped_out_window", "popped_out_now")
_MAIN_SOURCES = ("main_window", "main_window_switched")
log = logging.getLogger(__name__)


class Desktop(Protocol):
    """The user's desktop (live: `winapi.LiveDesktop`; tests: a fake)."""

    def foreground_window(self) -> int: ...

    def foreground_pid(self) -> int: ...

    def window_pid(self, hwnd: int) -> int: ...

    def last_input(self) -> int: ...

    def tick(self) -> int: ...

    def keys_down(self) -> bool: ...

    def root_at(self, screen_x: int, screen_y: int) -> int: ...

    def client_rect(self, hwnd: int) -> tuple[int, int, int, int]: ...

    def window_shown(self, hwnd: int) -> bool: ...

    def set_foreground(self, hwnd: int) -> bool: ...

    def zwindow(self, hwnd: int) -> ZWindow | None: ...

    def windows_above(self, hwnd: int) -> list[ZWindow]: ...  # nearest first

    def place_below(self, hwnd: int, after: int) -> bool: ...


class InputGuard:
    """Keeps our posted input away from the user's own (plan/008, research/foreground.md).

    With LINE in the background nothing is required (posted messages only reach LINE's queue).
    With LINE in front, the user's keys land in LINE too and Qt reads modifiers from the real
    keyboard: `begin` waits until the user is idle with no key or mouse button held, and
    `ok` fails as soon as any new input arrives (`GetLastInputInfo` changes) or a key is held.
    `begin` always records the input time, so a user who switches to LINE mid-call is caught.
    """

    def __init__(self, desktop: Desktop, line_in_front: Callable[[], bool]) -> None:
        self._desktop = desktop
        self._front = line_in_front
        self._start: int | None = None

    def begin(self, wait: float | None = None, always: bool = False) -> None:
        """Wait for an idle user when LINE is in front (`always`: also when it is behind,
        for the pop-out jump, which takes the foreground from whatever the user is typing)."""
        d = self._desktop
        wait = IDLE_WAIT if wait is None else wait
        if always or self._front():

            def idle() -> bool:
                t = d.last_input()
                if (d.tick() - t) & 0xFFFFFFFF < IDLE_MS or d.keys_down():
                    return False
                self._start = t
                return True

            if not _wait_until(idle, wait, 0.1):
                raise LineError("line_in_use")
        else:
            self._start = d.last_input()

    def ok(self) -> bool:
        if not self._front():
            return True
        return self._desktop.last_input() == self._start and not self._desktop.keys_down()

    def check(self) -> None:
        if not self.ok():
            raise LineError("line_in_use")

    def check_always(self) -> None:
        """After `begin(always=True)`: no new input and no key held, also with LINE behind."""
        d = self._desktop
        if d.last_input() != self._start or d.keys_down():
            raise LineError("line_in_use")


@dataclass
class Window:
    info: TopWindow
    root: Node | None  # None when minimized/hidden (tree not read)


@dataclass(frozen=True)
class Attachment:
    message: parsing.Message = field(repr=False)
    kind: parsing.AttachmentKind
    source: Source
    shot: capture.Shot
    clipped: bool
    scrolled: bool


WindowsProvider = Callable[[], list[Window]]


def _chat_panel(root: Node) -> Node | None:
    return find_first(root, class_name="ChatMessagePanel")


# Text `_search` typed into a main window's search box that is not cleared yet, by main HWND.
# Module-level: a LineUi lives for one call, and the next call must finish the clear.
_search_left: dict[int, str] = {}


def _main_draft(root: Node) -> str | None:
    """Text in the main window's chat input (None: no chat open there)."""
    panel = _chat_panel(root)
    return None if panel is None else input_edit(panel).value()


def _search_field(root: Node) -> Node | None:
    panel = find_first(root, class_name="MainChatPanel")
    return panel and find_first(panel, control_type="Edit", class_name="LcTextField")


def _is_popout(window: Window) -> bool:
    """A window showing a chat that is not LINE's main window. A window that also holds the
    chat list (`MainChatPanel`, main-window only) is the main window under a changed class
    name: it must not pass as a chat window (fail closed, see `_layout_unrecognized`)."""
    root = window.root
    if root is None or _chat_panel(root) is None:
        return False
    return find_first(root, class_name="MainChatPanel", max_depth=4) is None


def header_names(panel: Node) -> list[str]:
    """Names of Buttons in the chat header row (first child group of the panel)."""
    kids = panel.children()
    if not kids:
        return []
    return [c.name for c in kids[0].children() if c.control_type == "Button" and c.name]


def header_token(panel: Node | None, chat_name: str) -> str | None:
    """How the panel's header names `chat_name`: "" exact (1:1), a member token for a group
    header ("<name>, 3 people"), None if it does not."""
    if panel is None:
        return None
    names = header_names(panel)
    if any(parsing.header_matches(n, chat_name) for n in names):
        return ""
    return next((t for n in names if (t := parsing.header_member_token(n, chat_name))), None)


def shows_chat(root: Node | None, panel: Node | None, chat_name: str, group: bool) -> bool:
    """Does this window show the allowlisted chat `chat_name`?

    A 1:1 entry needs the exact header. A group entry (`group: true` in the config) needs a
    popped-out window whose title is exactly `chat_name` AND whose header is
    "<chat_name>, <member count>". The title is what tells a group from a contact named
    "Family, 4 people" (that window's title is the full name); the chat list cannot, it is
    virtualized. The main window's title is "LINE", so groups are popped-out only.
    """
    if root is None or panel is None:
        return False
    token = header_token(panel, chat_name)
    if not group:
        return token == ""
    return bool(token) and root.class_name != MAIN_CLASS and root.name == chat_name


def _message_list(panel: Node) -> Node:
    view = find_first(panel, class_name="ChatMessageView")
    lst = view and find_first(view, control_type="List")
    if lst is None:
        raise LineError("ui_not_recognized")
    return lst


def _texts(lst: Node) -> list[Node]:
    return [c for c in lst.children() if c.control_type == "Text"]


def message_names(panel: Node) -> list[str]:
    return [c.name for c in _texts(_message_list(panel))]


def chat_rows(main_root: Node) -> list[Node]:
    panel = find_first(main_root, class_name="MainChatPanel")
    lst = panel and find_first(panel, control_type="List", class_name="LcListView")
    if lst is None:
        raise LineError("chat_list_unavailable")
    return [c for c in lst.children() if c.control_type == "Button"]


class LineUi:
    def __init__(
        self,
        windows: WindowsProvider,
        switch_timeout: float = 2.0,
        poster: Poster | None = None,
        desktop: Desktop | None = None,
        hand_back_focus: bool = False,
        grow_wait: float = 2.0,
        grab: Callable[[int], Any] = capture.grab,
    ) -> None:
        self._grab = grab
        self._windows = windows
        self._desktop: Desktop = desktop or LiveDesktop()
        self._switch_timeout = switch_timeout
        self._poster_override = poster
        self._hand_back_focus = hand_back_focus
        self._grow_wait = grow_wait  # at the top of what is loaded: wait this long for more

    @property
    def _poster(self) -> Poster:
        if self._poster_override is None:
            from .postinput import LivePoster

            self._poster_override = LivePoster()
        return self._poster_override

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
    def _layout_unrecognized(others: list[Window]) -> bool:
        """True if a visible, readable Qt window exists that is neither a chat window nor
        LINE's known main window: the main window's layout changed (fail closed)."""
        return any(
            w.info.visible
            and not w.info.iconic
            and w.info.class_name.endswith("QWindowIcon")
            and not _is_popout(w)
            for w in others
        )

    @classmethod
    def _require_main_tree(cls, main: Window | None, others: list[Window]) -> Node:
        if main is None:
            raise LineError(
                "ui_not_recognized" if cls._layout_unrecognized(others) else "line_hidden"
            )
        if main.info.iconic:
            raise LineError("line_minimized")
        if not main.info.visible or main.root is None:
            raise LineError("line_hidden")
        return main.root

    def status(self) -> LineState:
        try:
            main, others = self._snapshot()
        except LineError as exc:
            return LineState(running=False, state=exc.code)
        if main is None and self._layout_unrecognized(others):
            state = "unrecognized"
        elif main is None or not main.info.visible:
            state = "hidden"
        elif main.info.iconic:
            state = "minimized"
        else:
            state = "ok"
        popouts = sum(1 for w in others if _is_popout(w))
        return LineState(running=True, main_window=state, popped_out_chat_windows=popouts)

    # -- tools --------------------------------------------------------------
    def list_chats(
        self, names: list[str], groups: frozenset[str] = frozenset(), redact_text: bool = True
    ) -> list[ChatState]:
        """`redact_text`: previews are redacted (plan/016) unless the user turned it off."""
        main, others = self._snapshot()
        root = self._require_main_tree(main, others)
        rows = [r.name for r in chat_rows(root)]
        popped = [(w.root, _chat_panel(w.root)) for w in others if _is_popout(w)]
        out = []
        for name in names:
            matches = [r for r in rows if parsing.row_matches(r, name)]
            popped_out = any(shows_chat(r, p, name, name in groups) for r, p in popped)
            open_in_main = shows_chat(root, _chat_panel(root), name, name in groups)
            info = parsing.parse_row(matches[0], name) if len(matches) == 1 else None
            status = "ambiguous" if len(matches) > 1 else "visible" if info else "not_visible"
            out.append(
                ChatState(
                    name=name,
                    popped_out=popped_out,
                    open_in_main=open_in_main,
                    list_status=status,
                    unread=info.unread if info else None,
                    untrusted_preview=_clean(info.preview, redact_text) if info else None,
                )
            )
        return out

    def unread_counts(self, names: list[str]) -> dict[str, int | str | None]:
        """Unread count per name (0: no badge), from the main window's chat list only (plan/019).
        None: the row is not shown, or two rows match. "chat_open" (a pause code): no badge and
        the user is in the LINE window showing the chat (it is in the foreground), where LINE
        marks messages read at once, so the count cannot rise. A chat open behind other windows
        still gets a badge (plan/027). Nothing is opened, so nothing is marked read. `names` must be
        allowlisted; only these integers and codes leave this module."""
        main, others = self._snapshot()
        root = self._require_main_tree(main, others)
        rows = [r.name for r in chat_rows(root)]
        fg = self._desktop.foreground_window()
        front = next((w.root for w in (main, *others) if w is not None and w.info.hwnd == fg), None)
        panel = _chat_panel(front) if front is not None else None
        out: dict[str, int | str | None] = {}
        for name in names:
            matches = [r for r in rows if parsing.row_matches(r, name)]
            info = parsing.parse_row(matches[0], name) if len(matches) == 1 else None
            # "<N>, <date>" with no preview is a numeric preview, not a badge: parse_row cannot
            # tell them apart (a real badge always comes with a preview text).
            count = None if info is None else (info.unread or 0) if info.preview else 0
            # Header only, not `shows_chat`: a group in the main window counts too, and a
            # look-alike contact name can only pause the watch.
            is_read = header_token(panel, name) is not None
            out[name] = "chat_open" if count == 0 and is_read else count
        return out

    def pickable_chats(self) -> list[dict]:
        """Names of the chats a user can pick in the settings app: popped-out windows (exact
        titles) and the rows visible in the main window's chat list. Names only, never
        previews. ONLY for the local settings app, on the user's click: never exposed
        through MCP (AGENTS.md)."""
        main, others = self._snapshot()
        out: dict[str, dict] = {}
        for w in others:
            if _is_popout(w) and w.root is not None and w.root.name:
                title = w.root.name
                token = header_token(_chat_panel(w.root), title)
                members = parsing.member_count(token)
                out[title] = {"name": title, "group": bool(token), "members": members,
                              "popped_out": True}  # fmt: skip
        try:
            root = self._require_main_tree(main, others)
            rows = chat_rows(root)
        except LineError:
            if not out:
                raise
            rows = []
        for r in rows:
            name, members = parsing.row_candidate(r.name)
            if name and name not in out:
                out[name] = {"name": name, "group": members is not None, "members": members,
                             "popped_out": False}  # fmt: skip
        return list(out.values())

    def _locate(
        self,
        name: str,
        allow_switch: bool,
        strict: bool,
        group: bool,
        allow_popout: bool = False,
        popout_only: bool = False,
    ) -> tuple[Window, Node, Source]:
        """(window, chat panel, source) for `name`. `strict` (sends) refuses any ambiguity.

        `allow_popout` (`auto_popout`, on by default since plan/020): a chat that is not popped out is popped out
        first, which brings LINE to the front; the call goes on (a send behind its input
        guard). `popout_only` (Attachments): never the main window, whose chat can change.
        """
        main, others = self._snapshot()
        popped = self._popped(others, name, group)
        root = main.root if main is not None and main.root is not None else None
        open_main = _chat_panel(root) if root is not None else None
        if strict:
            shown = len(popped) + (1 if shows_chat(root, open_main, name, group) else 0)
            rows = _rows_or_none(root)
            if shown > 1 or (rows is not None and _count_rows(rows, name) > 1):
                raise LineError("ambiguous")
        if popped:
            return popped[0][0], popped[0][1], "popped_out_window"
        if popout_only:
            if not allow_popout:
                raise LineError("chat_not_popped_out")
            win, panel = self._popout(name, group, strict)
            return win, panel, "popped_out_now"
        # A 1:1 chat already open in the main window is used there: popping it out would
        # bring LINE forward for nothing (root is only read while visible, not minimized).
        if main is not None and not group and shows_chat(root, open_main, name, False):
            return main, open_main, "main_window"  # type: ignore[return-value]
        if allow_popout:
            win, panel = self._popout(name, group, strict)
            return win, panel, "popped_out_now"
        if group:
            raise LineError("group_not_popped_out")

        root = self._require_main_tree(main, others)
        panel = _chat_panel(root)
        if shows_chat(root, panel, name, False):
            return main, panel, "main_window"
        if not allow_switch:
            raise LineError("switch_disabled")
        matches = [r for r in chat_rows(root) if parsing.row_matches(r.name, name)]
        if not matches:
            raise LineError("not_visible")
        if len(matches) > 1:
            raise LineError("ambiguous")
        # The Invoke may bring LINE forward (read_opens_chat): only while the user is idle.
        InputGuard(self._desktop, self._line_in_foreground).begin(always=True)
        matches[0].invoke()
        deadline = time.monotonic() + self._switch_timeout
        while True:
            panel = _chat_panel(root)
            if shows_chat(root, panel, name, False):
                return main, panel, "main_window_switched"
            if time.monotonic() >= deadline:
                raise LineError("switch_failed")
            time.sleep(0.15)

    @staticmethod
    def _popped(others: list[Window], name: str, group: bool) -> list[tuple[Window, Node]]:
        popped = [(w, _chat_panel(w.root)) for w in others if _is_popout(w)]
        return [(w, p) for w, p in popped if shows_chat(w.root, p, name, group)]  # type: ignore[misc]

    def _popout(self, name: str, group: bool, strict: bool = False) -> tuple[Window, Node]:
        """Pop `name` out of the main window: row Invoke (switches the main chat), then the
        header's "open in separate window" Button. Both bring LINE to the front (`auto_popout`,
        research/m2-send-options.md), so first wait for an idle user (plan/020). A minimized or hidden main window is refused (restoring
        windows stays forbidden). `strict` (sends) needs exactly one new matching window.
        With `hand_back_focus`, the window that was in front gets the foreground back."""
        # The jump takes the foreground: never while the user types somewhere else (their next
        # keys would land in a friend's chat input). plan/020.
        main, others = self._snapshot()
        root = self._require_main_tree(main, others)  # first: a minimized LINE fails at once
        guard = InputGuard(self._desktop, self._line_in_foreground)
        guard.begin(always=True)
        prev = self._desktop.foreground_window()
        anchor = self._z_anchor(main.info.hwnd, prev)  # type: ignore[union-attr]
        hwnd = main.info.hwnd  # type: ignore[union-attr]
        if hwnd in _search_left:
            self._clear_search(root, hwnd)
        try:
            return self._switch_and_pop(main, root, name, group, strict, prev, anchor, guard)  # type: ignore[arg-type]
        finally:  # after the hand-back: LINE is behind, the main window shows no chat
            if hwnd in _search_left:
                self._clear_search(root, hwnd)

    def _switch_and_pop(
        self, main: Window, root: Node, name: str, group: bool, strict: bool, prev: int,
        anchor: int, guard: InputGuard,
    ) -> tuple[Window, Node]:  # fmt: skip
        hwnd = main.info.hwnd
        row_invoked = False
        if not self._shows_in_main(root, name, group):
            matches = [r for r in chat_rows(root) if parsing.row_matches(r.name, name)]
            if not matches:
                self._search(root, hwnd, name)
                matches = [r for r in chat_rows(root) if parsing.row_matches(r.name, name)]
            if not matches:
                raise LineError("not_visible")
            if len(matches) > 1:
                raise LineError("ambiguous")
            guard.check_always()  # the search above may have taken seconds
            matches[0].invoke()
            row_invoked = True
            if not _wait_until(
                lambda: self._shows_in_main(root, name, group), self._switch_timeout, 0.15
            ):
                raise LineError("switch_failed")
        panel = _chat_panel(root)
        buttons = [
            b
            for b in (panel.children()[0].children() if panel and panel.children() else [])
            if b.control_type == "Button" and b.name in parsing.POPOUT_BUTTON_NAMES
        ]
        if len(buttons) != 1:
            raise LineError("ui_not_recognized")
        if not row_invoked:  # a row Invoke is itself input: only check when there was none
            guard.check_always()
        buttons[0].invoke()
        found: list[tuple[Window, Node]] = []

        def appeared() -> bool:
            found[:] = self._popped(self._snapshot()[1], name, group)
            return bool(found)

        try:
            if not _wait_until(appeared, max(self._switch_timeout, 3.0), 0.15):
                raise LineError("popout_failed")
            if strict and len(found) > 1:
                raise LineError("ambiguous")
            return found[0]
        finally:  # also when the window did not come
            new_hwnd = found[0][0].info.hwnd if found else 0
            if self._hand_back(prev, new_hwnd) and anchor:
                self._restack(prev, anchor, [hwnd, new_hwnd])

    def _search(self, root: Node, hwnd: int, name: str) -> None:
        """Type `name` into the chat list's search box (posted click + chars, plan/018) so a
        chat that is not in the shown list can be popped out. Only an empty box is used (never
        the user's own search). One character goes first and must show up in the box; if it
        went elsewhere (a chat input in the main window), it is taken out again and nothing
        more is typed. Returns quietly when the box cannot be used: the caller reports
        `not_visible`. What is typed is cleared by `_clear_search`."""
        field = _search_field(root)
        try:
            if field is None or not name or field.value():
                return
            draft = _main_draft(root)
            guard = InputGuard(self._desktop, self._line_in_foreground)
            guard.begin()
            left, top, right, bottom = field.rect()
            self._poster.click(hwnd, (left + right) // 2, (top + bottom) // 2)
            guard.check()
            _search_left[hwnd] = name
            self._poster.chars(hwnd, name[0])
            if not _wait_until(lambda: field.value() == name[0], self._switch_timeout, 0.05):
                _search_left.pop(hwnd, None)
                self._undo_stray(root, hwnd, draft, name[0])
                return
            guard.check()
            self._poster.chars(hwnd, name[1:])

            def filtered() -> bool:
                return field.value() == name and any(
                    parsing.row_matches(r.name, name) for r in chat_rows(root)
                )

            _wait_until(filtered, self._switch_timeout, 0.15)
        except LineError as exc:
            if exc.code == "line_in_use":
                raise
            log.warning("search: %s", exc.code)
        except OSError as exc:
            log.warning("search error: %s", type(exc).__name__)

    def _undo_stray(self, root: Node, hwnd: int, draft: str | None, char: str) -> None:
        """The probe character missed the search box. If it landed at the end of the main
        window's chat input (the only other text box there), take it out; anything else is
        left alone and logged (never delete what may be the user's)."""
        panel = _chat_panel(root)
        if draft is None or panel is None:
            return
        edit = input_edit(panel)
        if edit.value() != draft + char:
            log.warning("search probe went astray")
            return
        self._poster.end(hwnd)
        self._poster.backspace(hwnd, 1)
        if not _wait_until(lambda: edit.value() == draft, self._switch_timeout, 0.05):
            log.warning("search probe not undone")

    def _clear_search(self, root: Node, hwnd: int) -> None:
        """Clear what `_search` typed: click the box, End, Backspace. Only while the box holds
        exactly our text and the main window shows no chat (after the pop-out the chat has
        left it), so no chat input can catch the keys; behind the input guard. Otherwise left
        for the next call. Never raises."""
        query = _search_left.get(hwnd)
        try:
            field = _search_field(root)
            if field is None or not query or field.value() != query:
                # gone, already cleared, or the user typed in it: not ours to wipe
                _search_left.pop(hwnd, None)
                return
            if _chat_panel(root) is not None:
                return
            guard = InputGuard(self._desktop, self._line_in_foreground)
            guard.begin(wait=1.0)
            left, top, right, bottom = field.rect()
            self._poster.click(hwnd, (left + right) // 2, (top + bottom) // 2)
            self._poster.end(hwnd)
            if not guard.ok() or field.value() != query:
                return
            self._poster.backspace(hwnd, len(query) + 2)
            if _wait_until(lambda: field.value() == "", self._switch_timeout, 0.1):
                _search_left.pop(hwnd, None)
        except Exception as exc:  # noqa: BLE001 - retried on the next call
            log.warning("search clear error: %s", type(exc).__name__)

    def _z_anchor(self, main_hwnd: int, prev: int) -> int:
        """The window right above LINE's main window before a pop-out (0: nothing to restore).

        Only an ordinary window qualifies: the first usable (shown, not minimized, not cloaked)
        non-LINE window above. A topmost one means LINE was already at the top of the normal
        band; `prev` itself is restored by the hand-back alone. plan/018, research/foreground.md.
        """
        if not self._hand_back_focus or not prev:
            return 0
        try:
            line_pids = {w.info.pid for w in self._windows()}
            for z in self._desktop.windows_above(main_hwnd):
                if z.pid in line_pids or not z.usable:
                    continue
                return 0 if z.topmost or z.hwnd == prev else z.hwnd
        except Exception as exc:  # noqa: BLE001 - a convenience, never fails the call
            log.warning("z anchor error: %s", type(exc).__name__)
        return 0

    def _restack(self, prev: int, anchor: int, jumped: list[int]) -> None:
        """After a successful hand-back, put the LINE windows that jumped (main window, then
        the new chat window) back right below `anchor`, keeping their order. Never raises a
        window, never touches a topmost (pinned) LINE window, and stops as soon as LINE is in
        front again or the user's window is no longer in front. Best effort."""
        d = self._desktop
        try:
            line_pids = {w.info.pid for w in self._windows()}
            a = d.zwindow(anchor)
            if a is None or not a.usable or a.topmost or a.pid in line_pids:
                return
            moved = 0
            for hwnd in jumped:
                if d.foreground_window() != prev or d.foreground_pid() in line_pids:
                    break
                z = d.zwindow(hwnd)
                if z is None or not z.usable or z.topmost or z.pid not in line_pids:
                    continue
                if hwnd not in {w.hwnd for w in d.windows_above(anchor)}:
                    continue  # not seen above the anchor: never raise a window
                moved += bool(d.place_below(hwnd, anchor))
            log.info("restack: %d requested", moved)
        except Exception as exc:  # noqa: BLE001 - cosmetic, never fails the call
            log.warning("restack error: %s", type(exc).__name__)

    def _hand_back(self, prev: int, new_hwnd: int) -> bool:
        """`hand_back_focus` (human-only, default on): give the foreground back to `prev`, the window that was in
        front before the pop-out, once, if the user is not using the keyboard or mouse right
        now. Failure is ignored (best effort, research/foreground.md)."""
        d = self._desktop
        if not self._hand_back_focus or not prev:
            return False
        try:
            line_pids = {w.info.pid for w in self._windows()}
            # LINE jumps twice (live, 2026-12-17): the row Invoke brings the main window
            # forward, then LINE activates the new chat window a moment after it appears.
            # Handing back before the second jump would only be undone: wait for it.
            _wait_until(lambda: d.foreground_window() == new_hwnd, HAND_BACK_WAIT, 0.05)
            time.sleep(HAND_BACK_SETTLE)
            # LINE's pop-out itself registers as input (live, 2026-12-17), so "no input since
            # the start" cannot be asked; ask for none during the settle and no key held.
            idle = (d.tick() - d.last_input()) & 0xFFFFFFFF
            checks = {
                "prev_not_line": d.window_pid(prev) not in line_pids,
                "prev_shown": d.window_shown(prev),
                "user_idle": idle >= HAND_BACK_SETTLE * 1000,
                "no_key_held": not d.keys_down(),
                "line_in_front": d.foreground_pid() in line_pids,
            }
            done = all(checks.values()) and d.set_foreground(prev)
            log.info("hand back: %s, handed back: %s", checks, done)  # booleans only
            return bool(done)
        except Exception as exc:  # noqa: BLE001 - a convenience, never fails the call
            log.warning("hand back error: %s", type(exc).__name__)
            return False

    @staticmethod
    def _shows_in_main(root: Node, name: str, group: bool) -> bool:
        """The main window's header names `name` (a group by its member token)."""
        token = header_token(_chat_panel(root), name)
        return bool(token) if group else token == ""

    def read(
        self,
        name: str,
        limit: int,
        allow_switch: bool,
        group: bool = False,
        allow_popout: bool = False,
        redact_text: bool = True,
        days: DateRange | None = None,
        attachments: bool = False,
    ) -> MessagesRead:
        """`redact_text`: message text is redacted (plan/016) unless the user turned it off.
        `days`: only messages of these days, before `limit` (plan/029).
        `attachments`: the agent may view this chat's Attachments, so keep their numbers.
        Message text leaves LINE's tree only here, in `view_attachment` and in `chat_search`."""
        started = time.monotonic()
        win, panel, source = self._locate(
            name, allow_switch, strict=False, group=group, allow_popout=allow_popout
        )
        if source in ("popped_out_window", "main_window"):  # a new one may still be loading
            self._covered_to_bottom(win, panel, name, group, started)
        result = self._read_stable(panel, name, limit, source, days)
        more = _wants_older(result, limit)
        if more and source in _POPPED_SOURCES:
            result = self._read_older(win, panel, limit, result, days, started)
        elif more and source in _MAIN_SOURCES and win.root is not None:
            # The main window's chat can change under us (the user clicks another chat): a
            # scroll and the final read only go on while it still shows `name` (plan/018).
            root = win.root
            result = self._read_older(
                win, panel, limit, result, days, started,
                still=lambda: shows_chat(root, _chat_panel(root), name, group),
            )  # fmt: skip
        msgs = [
            m.model_copy(
                update={
                    "untrusted_text": _clean(m.untrusted_text, redact_text),
                    "attachment_number": m.attachment_number if attachments else None,
                }
            )
            for m in result.messages
        ]
        return result.model_copy(update={"messages": msgs})

    def view_attachment(
        self, name: str, number: int, group: bool = False, allow_popout: bool = False
    ) -> Attachment:
        """The Attachment `number` (1: the newest, as numbered by `read`) as an image of its row,
        out of a popped-out window only (plan/030). Scrolls to it and back if needed."""
        started = time.monotonic()
        win, panel, source = self._locate(
            name, False, strict=True, group=group, allow_popout=allow_popout, popout_only=True
        )
        if source not in _POPPED_SOURCES:
            raise LineError("chat_not_popped_out")
        self._read_stable(panel, name, ALL_ITEMS, source)  # a new window may still be loading
        lst = _message_list(panel)
        items = _texts(lst)
        messages = parsing.parse_messages([i.name for i in items])
        message = next((m for m in messages if m.attachment == number), None)
        kind = message and parsing.attachment_kind(message)
        if message is None or kind is None:
            raise LineError("attachment_not_found")
        row = items[message.item]

        def still() -> bool:
            return shows_chat(win.root, _chat_panel(win.root), name, group)  # type: ignore[arg-type]

        newest = _newest(items)
        guard: InputGuard | None = None
        if not _in_view(row, lst):
            guard = self._scroll_guard(win, lst)
            if guard is None:
                raise LineError("attachment_not_in_view")
        try:
            if guard is not None:
                self._scroll_to(win, lst, row, guard, started, still)
            shot, clipped = self._capture_row(win, lst, row, message, guard, still)
            # A message that arrived while the chat was scrolled up may have put a banner with its
            # text over the row.
            if guard is not None and _newest(_texts(lst)) != newest:
                raise LineError("capture_failed")
        finally:
            if guard is not None and _quiet(still):
                left, top, right, bottom = lst.rect()
                cx, cy = (left + right) // 2, (top + bottom) // 2
                self._scroll_back(
                    lst, win.info.hwnd, cx, cy, bottom, guard, started, lambda: _quiet(still)
                )
        return Attachment(message, kind, source, shot, clipped, scrolled=guard is not None)

    def _scroll_to(
        self, win: Window, lst: Node, row: Node, guard: InputGuard, started: float,
        still: Callable[[], bool],
    ) -> None:  # fmt: skip
        """Wheel up from the bottom until the top of `row` is shown, near the top of the list:
        LINE's own overlays (scroll-down button, new-message banner) sit at the bottom. Never
        back down: a row about as high as the list would be missed by a notch each way, so its
        lower end may be cut (`clipped`). Only if that leaves little of it in view, one back."""
        deadline = min(time.monotonic() + SCROLL_BUDGET, started + SCROLL_UP_BY)
        notches, step = (
            1,
            0,
        )  # the first notch measures how far one goes (display scale, mouse settings)
        while (above := lst.rect()[1] - row.rect()[1]) > EDGE_PX:
            if not guard.ok():
                raise LineError("line_in_use")
            if time.monotonic() >= deadline or not still():
                raise LineError("attachment_not_in_view")
            left, top, right, bottom = lst.rect()
            if step:
                notches = max(1, min(SCROLL_BURST, above // step))
            self._poster.wheel(win.info.hwnd, (left + right) // 2, (top + bottom) // 2, notches)
            time.sleep(0.1)
            self._wait_still(row, 0.5)  # a scroll still running would add a needless notch
            step = step or max(NOTCH_PX, above - (lst.rect()[1] - row.rect()[1]))
        if not _mostly_shown(row.rect(), lst.rect()):  # a low window: the last notch passed it
            left, top, right, bottom = lst.rect()
            self._poster.wheel(win.info.hwnd, (left + right) // 2, (top + bottom) // 2, -1)

    def _capture_row(
        self, win: Window, lst: Node, row: Node, message: parsing.Message, guard: InputGuard | None,
        still: Callable[[], bool],
    ) -> tuple[capture.Shot, bool]:  # fmt: skip
        """(image, clipped). The capture counts only if nothing moved or changed around it: the
        same chat, row, list and number of items before and after, and the row still is `message`
        (LINE may give the item another text, e.g. when the message is unsent)."""

        def state() -> tuple:
            return row.rect(), lst.rect(), row.name, len(_texts(lst))

        hwnd = win.info.hwnd
        for _ in range(CAPTURE_TRIES):
            self._wait_still(row, SETTLE_WAIT)
            before = state()
            time.sleep(PAINT_WAIT)  # after `before`: a move from here on means a retry
            now = parsing.parse_messages([before[2]])
            if not now or (now[0].text, now[0].time) != (message.text, message.time):
                raise LineError("attachment_not_found")
            if not _mostly_shown(before[0], before[1]):
                break
            try:
                image = self._grab(hwnd)
            except OSError:
                raise LineError("capture_failed") from None
            client = self._desktop.client_rect(hwnd)
            same = still() and state() == before
            if guard is not None and not guard.ok():
                raise LineError("line_in_use")
            if not same:
                continue
            rect, area = before[0], before[1]
            shot = capture.cut(image, client, area, rect)
            if shot is not None:
                return shot, shot.height < rect[3] - rect[1] - EDGE_PX
        raise LineError("capture_failed")

    @staticmethod
    def _wait_still(row: Node, timeout: float) -> None:
        last: list[tuple[int, int, int, int]] = []

        def stopped() -> bool:
            last.append(row.rect())
            return len(last) > 1 and last[-1] == last[-2]

        _wait_until(stopped, timeout, 0.1)

    def _scroll_guard(self, win: Window, lst: Node) -> InputGuard | None:
        """A begun input guard if this chat's list may be scrolled up now, else None: the user
        has scrolled up to read something (never move their place), another LINE window is under
        the list (Qt would give it the wheel), or the user is busy in LINE."""
        left, top, right, bottom = lst.rect()
        if not _at_bottom(lst):
            return None
        hit = self._desktop.root_at((left + right) // 2, (top + bottom) // 2)
        if hit != win.info.hwnd and hit in {w.info.hwnd for w in self._windows()}:
            return None
        guard = InputGuard(self._desktop, self._line_in_foreground)
        try:
            guard.begin(wait=1.0)
        except LineError:
            return None
        return guard

    def _covered(self, lst: Node) -> bool:
        """LINE is behind and another program's window is over the centre of this list."""
        left, top, right, bottom = lst.rect()
        line_pids = {w.info.pid for w in self._windows()}
        if self._desktop.foreground_pid() in line_pids:
            return False
        hit = self._desktop.root_at((left + right) // 2, (top + bottom) // 2)
        return bool(hit) and self._desktop.window_pid(hit) not in line_pids

    def _covered_to_bottom(
        self, win: Window, panel: Node, name: str, group: bool, started: float
    ) -> None:
        """A chat left scrolled up is brought back to its newest messages, but only while the user
        cannot see it (plan/033). Not reached: the read says so as usual."""
        lst = _message_list(panel)
        if not _texts(lst) or _at_bottom(lst) or not self._covered(lst):
            return

        def hidden() -> bool:
            return _quiet(
                lambda: (
                    self._covered(lst) and shows_chat(win.root, _chat_panel(win.root), name, group)  # type: ignore[arg-type]
                )
            )

        left, top, right, bottom = lst.rect()
        deadline = min(time.monotonic() + SCROLL_BUDGET, started + SCROLL_UP_BY)
        seen, moved = None, time.monotonic()
        try:
            # Until nothing moves any more: after a jump the end of what is loaded looks like the
            # bottom while LINE is still loading the newer messages.
            while time.monotonic() < deadline and hidden():
                items = _texts(lst)
                now = (len(items), items[-1].rect())
                if now != seen:
                    seen, moved = now, time.monotonic()
                elif time.monotonic() - moved >= LOAD_WAIT:
                    break
                notches = 1 if _at_bottom(lst) else SCROLL_BURST
                self._poster.wheel(
                    win.info.hwnd, (left + right) // 2, (top + bottom) // 2, -notches
                )
                time.sleep(0.1)
        except Exception as exc:  # noqa: BLE001 - the read goes on, and says so
            log.error("scroll to bottom error: %s", type(exc).__name__)

    def _read_stable(
        self, panel: Node, name: str, limit: int, source: Source, days: DateRange | None = None
    ) -> MessagesRead:
        if source not in ("main_window_switched", "popped_out_now"):
            names, at_bottom = _loaded(panel)
            return _messages(names, name, limit, source, days, at_bottom)
        # Require two identical reads so a message list that lags behind the header (still
        # showing the previous chat, or still loading in a new window) is never returned.
        # A new window's message view may not be built yet: not ready, not unrecognized.
        # Compared without `days`: two empty filtered results would prove nothing.
        new_window = source == "popped_out_now"
        deadline = time.monotonic() + (
            max(self._switch_timeout, 3.0) if new_window else self._switch_timeout
        )
        previous = None
        while True:
            names: list[str] = []
            at_bottom = False
            try:
                names, at_bottom = _loaded(panel)
                current = _messages(names, name, limit, source, None, at_bottom)
            except LineError as exc:
                if not new_window or exc.code != "ui_not_recognized":
                    raise
                current = None
            if current is not None and current == previous:
                return _messages(names, name, limit, source, days, at_bottom)
            previous = current
            if time.monotonic() >= deadline:
                raise LineError("popout_failed" if new_window else "switch_failed")
            time.sleep(0.15)

    def _read_older(
        self,
        win: Window,
        panel: Node,
        limit: int,
        loaded: MessagesRead,
        days: DateRange | None,
        started: float,
        still: Callable[[], bool] = lambda: True,
    ) -> MessagesRead:
        """Scroll a chat up with posted wheel messages until `limit` messages (with `days`:
        the start of the range, or `limit` messages in it) are loaded, the top is reached or
        the budget runs out (it also counts from `started`, the start of the read); read;
        scroll back to the bottom.

        Skipped (the loaded messages are returned, scrolled false) when `_scroll_guard` refuses.
        research/line-behaviors.md, plan/008.
        """

        def same_chat() -> bool:
            try:
                return still()
            except Exception:  # noqa: BLE001 - a vanished tree: treat as changed
                return False

        lst = _message_list(panel)
        left, top, right, bottom = lst.rect()
        guard = self._scroll_guard(win, lst)
        if guard is None:
            return loaded
        cx, cy, hwnd = (left + right) // 2, (top + bottom) // 2, win.info.hwnd
        up = 0
        reached_top = False

        def current() -> MessagesRead:  # the climb started at the bottom (checked above)
            names = message_names(panel)
            return _messages(names, loaded.chat_name, limit, loaded.source, days, True, reached_top)

        def wheel(notches: int) -> None:
            nonlocal up
            self._poster.wheel(hwnd, cx, cy, notches)
            up += notches

        try:
            deadline = min(time.monotonic() + SCROLL_BUDGET, started + SCROLL_UP_BY)
            while guard.ok() and time.monotonic() < deadline:
                items = _texts(lst)
                if items and items[0].rect()[1] >= top - EDGE_PX:  # top of what is loaded
                    count = len(items)

                    def grew(n: int = count) -> bool:
                        wheel(1)  # LINE loads older history on a scroll at the top
                        return len(_texts(lst)) != n

                    if not _wait_until(grew, self._grow_wait, 0.25):
                        reached_top = True
                        break
                else:
                    wheel(SCROLL_BURST)
                    time.sleep(0.15)
                if not same_chat():
                    break
                if not _wants_older(current(), limit):
                    break
            # The header and the list change at different times when the user clicks another
            # chat: read only while neither the guard nor the header objects, and once more
            # after the read (a click during it may have swapped the list under us).
            result = loaded
            if guard.ok() and same_chat():
                read = current()
                if guard.ok() and same_chat():
                    result = read
        finally:
            if up and same_chat():  # never scroll a chat the user switched to
                self._scroll_back(lst, hwnd, cx, cy, bottom, guard, started, same_chat)
        if days is not None and result is loaded:
            reached_top = False  # what was read at the top was thrown away
        return result.model_copy(update={"scrolled": up > 0, "reached_top": reached_top})

    def _scroll_back(
        self, lst: Node, hwnd: int, cx: int, cy: int, bottom: int, guard: InputGuard,
        started: float, same_chat: Callable[[], bool] = lambda: True,
    ) -> None:  # fmt: skip
        """Back to the bottom (the *current* last item in view: new messages may have come).
        A mere mouse move must not leave the chat parked on old history (later reads would
        take that for the user's own scrolling), so this stops only while LINE is in front
        and a key or mouse button is held. Never raises (runs in a finally)."""
        try:
            deadline = min(time.monotonic() + SCROLL_BUDGET, started + SCROLL_BACK_BY)
            while time.monotonic() < deadline:
                if self.user_in_line():
                    break
                if not same_chat():  # the user switched chats: never scroll their new one
                    return
                items = _texts(lst)
                if not items or items[-1].rect()[3] <= bottom + EDGE_PX:
                    return
                self._poster.wheel(hwnd, cx, cy, -SCROLL_BURST)
                time.sleep(0.1)
            log.warning("scroll back incomplete")
        except Exception as exc:  # noqa: BLE001
            log.error("scroll back error: %s", type(exc).__name__)

    def send(
        self,
        name: str,
        final: str,
        allow_switch: bool,
        abort: threading.Event,
        group: bool = False,
        allow_popout: bool = False,
        on_typing: Callable[[], None] | None = None,
    ) -> tuple[SendStatus, Source]:
        """Type `final` into the chat's input with posted messages and post Return.

        See plan/002-m2-send.md and plan/008. Every step reads back before the next. With LINE
        in front, the input guard keeps the user's own input out (`InputGuard`); the input
        must start empty. `on_typing` runs once right before the first posted input (the
        caller counts the attempt there, plan/010); if it raises, nothing is typed.
        """
        if group and mention_trigger(final):
            # This "@" opens LINE's mention suggestions: Return may pick an entry instead of
            # sending (see policy.mention_trigger).
            raise LineError("mention_text")
        guard = InputGuard(self._desktop, self._line_in_foreground)
        guard.begin()  # never pop out / switch under a user who is busy in LINE
        win, panel, source = self._locate(
            name, allow_switch, strict=True, group=group, allow_popout=allow_popout
        )
        if source in ("main_window_switched", "popped_out_now"):
            guard.begin()  # LINE may be in front now: wait for the user to be idle again
            self._settle(panel, new_window=source == "popped_out_now")
        edit = input_edit(panel)
        if edit.value() != "":
            raise LineError("input_not_empty")
        before = message_names(panel)
        job = _Job(win.info.hwnd, win, name, edit, final, group, guard)
        _check_abort(abort)
        if on_typing is not None:
            on_typing()  # before any posted input; may raise (nothing typed)
        try:
            self._type(job, abort)
        except LineError:
            raise
        except Exception as exc:  # noqa: BLE001 - e.g. PostMessage failed midway
            log.error("send typing error: %s", type(exc).__name__)
            self._fail(job, "input_rejected")
        try:
            self._poster.enter(job.hwnd)  # from here on the message may have been sent
            return self._confirm(job, panel, before, source)
        except LineError:
            raise
        except Exception as exc:  # noqa: BLE001 - never invite a retry after Return
            log.error("send confirm error: %s", type(exc).__name__)
            raise LineError("send_unknown") from None

    def _settle(self, panel: Node, new_window: bool) -> None:
        """After a switch or pop-out: wait until the input and message list exist and read
        the same twice (a draft or history may load after the header), then a short pause
        for a draft that loads late."""
        deadline = time.monotonic() + (max(self._switch_timeout, 3.0) if new_window else 1.0)
        previous = None
        while True:
            try:
                current = (input_edit(panel).value(), tuple(message_names(panel)))
            except LineError as exc:
                if not new_window or exc.code != "ui_not_recognized":
                    raise
                current = None
            if current is not None and current == previous:
                break
            previous = current
            if time.monotonic() >= deadline:
                raise LineError("popout_failed" if new_window else "switch_failed")
            time.sleep(0.15)
        time.sleep(0.3)

    def _post_text(self, hwnd: int, text: str) -> None:
        self._poster.chars(hwnd, text.replace("\n", LINE_SEPARATOR))

    def _type(self, job: _Job, abort: threading.Event) -> None:
        edit, final = job.edit, job.final
        job.guard.check()
        self._focus(job.hwnd, edit)
        self._post_text(job.hwnd, final[0])
        if not _wait_until(lambda: edit.value() == final[0], 1.0):
            if edit.value() == "":
                raise LineError("input_focus_failed")
            self._fail(job, "input_rejected")
        # In chunks, each read back: a bounded number of messages in LINE's queue at a time.
        pos = 1
        while pos < len(final):
            if not job.guard.ok():
                self._fail(job, "line_in_use")
            chunk = final[pos : pos + TYPE_CHUNK]
            pos += len(chunk)
            self._post_text(job.hwnd, chunk)
            typed = self._wait_typed(edit, final[:pos], len(chunk))
            if abort.is_set():
                self._fail(job, "send_unknown")
            if typed != final[:pos]:
                self._fail(job, "input_rejected")
        # TOCTOU: the window must still show this chat, with exactly our text in its input,
        # and the user must not have touched anything while LINE is in front. The caller
        # posts Return right after this, with nothing in between.
        current = _chat_panel(job.win.root)
        if not shows_chat(job.win.root, current, job.name, job.group):
            self._fail(job, "switch_failed")
        if input_edit(current).value() != final:
            self._fail(job, "input_changed")
        if abort.is_set():
            self._fail(job, "send_unknown")
        if not job.guard.ok():
            self._fail(job, "line_in_use")

    def _confirm(
        self, job: _Job, panel: Node, before: list[str], source: Source
    ) -> tuple[SendStatus, Source]:
        """(status "sent" or "unconfirmed", source)."""
        edit, final = job.edit, job.final
        _wait_until(lambda: edit.value() != final, 3.0)
        value = edit.value()
        if value == final:
            self._fail(job, "send_failed")
        if value.rstrip(_NEWLINES) == final:
            self._fail(job, "send_key_not_enter")
        if value != "":  # e.g. Return picked an AutoSuggest entry instead of sending
            self._fail(job, "send_failed")
        confirmed = _wait_until(lambda: _is_new_last(panel, before, final), 3.0)
        return ("sent" if confirmed else "unconfirmed"), source

    def _line_in_foreground(self) -> bool:
        pids = {w.info.pid for w in self._windows()}
        return self._desktop.foreground_pid() in pids

    def user_in_line(self) -> bool:
        """LINE is in front and a key or mouse button is held: post nothing, not even to clean up."""
        return self._line_in_foreground() and self._desktop.keys_down()

    def _focus(self, hwnd: int, edit: Node) -> None:
        left, top, right, bottom = edit.rect()
        if right - left < 4 or bottom - top < 4:
            raise LineError("ui_not_recognized")
        self._poster.click(hwnd, left + min(20, (right - left) // 2), (top + bottom) // 2)

    def _wait_typed(self, edit: Node, target: str, added: int) -> str:
        """Wait until typing settles: the value equals `target`, or stops changing."""
        deadline = time.monotonic() + 2.0 + 0.005 * added
        last, stable = None, 0
        while True:
            value = edit.value()
            if value == target or time.monotonic() >= deadline:
                return value
            stable = stable + 1 if value == last and len(value) >= len(target) else 0
            if stable >= 3:
                return value
            last = value
            time.sleep(0.05)

    def _fail(self, job: _Job, code: str) -> NoReturn:
        """Remove our text from the input, then raise `code`.

        Only text that is ours (a prefix of `final`, or `final` plus a newline) is removed,
        only while the window still shows this chat and no key is held. The guard decides
        whether to abort, never whether to clean up: our text left in the box would be sent
        by the user's next Enter. The caret goes to the end (posted End), then Backspaces in
        batches, each read back (small batches while LINE is in front, where the user may
        start typing). End reaches only the end of the caret's line: enough, as typing left the
        caret at the end of the text, unless the user moved it. Stop when a batch did not
        shrink the value or it stopped being ours. Anything left is reported as input_changed (the user must check LINE).
        """
        edit, final = job.edit, job.final

        def ours(v: str) -> bool:
            return final.startswith(v) or v.rstrip(_NEWLINES) == final

        try:
            value = edit.value()

            def held() -> bool:  # with LINE in front a held Ctrl/Alt changes our Backspace
                return self._line_in_foreground() and self._desktop.keys_down()

            if (
                value
                and ours(value)
                and shows_chat(job.win.root, _chat_panel(job.win.root), job.name, job.group)
                and not held()
            ):
                self._poster.end(job.hwnd)
                while value and ours(value) and not held():
                    batch = 5 if self._line_in_foreground() else 50
                    self._poster.backspace(job.hwnd, min(len(utf16_units(value)), batch))
                    previous = value
                    _wait_until(lambda p=previous: edit.value() != p, 1.0, step=0.02)
                    value = edit.value()
                    if len(value) >= len(previous):
                        break
            clean = edit.value() == ""
        except Exception as exc:  # noqa: BLE001
            log.error("send cleanup error: %s", type(exc).__name__)
            clean = False
        if not clean:
            raise LineError("input_changed")
        raise LineError(code)


@dataclass(frozen=True)
class _Job:
    hwnd: int
    win: Window
    name: str
    edit: Node
    final: str
    group: bool
    guard: InputGuard


def _check_abort(abort: threading.Event) -> None:
    if abort.is_set():
        raise LineError("send_unknown")


def _wait_until(cond: Callable[[], bool], timeout: float, step: float = 0.05) -> bool:
    deadline = time.monotonic() + timeout
    while True:
        if cond():
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(step)


def _rows_or_none(root: Node | None) -> list[Node] | None:
    if root is None:
        return None
    try:
        return chat_rows(root)
    except LineError:
        return None  # chat list not showing: ambiguity cannot be checked there


def _clean(text: str | None, redact_text: bool) -> str | None:
    return redact.redact(text) if redact_text and text is not None else text


def _count_rows(rows: list[Node], name: str) -> int:
    return sum(1 for r in rows if parsing.row_matches(r.name, name))


def input_edit(panel: Node) -> Node:
    box = find_first(panel, class_name="MessageInputPanel")
    edit = box and find_first(box, control_type="Edit", class_name="AutoSuggestTextArea")
    if edit is None:
        raise LineError("ui_not_recognized")
    return edit


def _one_line(text: str) -> str:
    """Whitespace collapsed: LINE's item Name joins lines with spaces and drops empty ones."""
    return " ".join(text.split())


def _is_new_last(panel: Node, before: list[str], final: str) -> bool:
    after = message_names(panel)
    if not after or after == before:
        return False
    msgs = parsing.parse_messages(after[-1:])
    return bool(msgs) and _one_line(msgs[-1].text) == _one_line(final)


def _at_bottom(lst: Node) -> bool:
    left, top, right, bottom = lst.rect()
    items = _texts(lst)
    if right - left < 4 or bottom - top < 4 or not items:  # no usable layout
        return False
    return items[-1].rect()[3] <= bottom + EDGE_PX


def _loaded(panel: Node) -> tuple[list[str], bool]:
    """The loaded items' names, and whether the list was at its bottom both before and after they
    were read: the user may scroll or jump in between. Not at the bottom, the newest messages may
    not even be loaded (after a jump to a search result, plan/031)."""
    lst = _message_list(panel)
    before = _at_bottom(lst)
    names = message_names(panel)
    return names, before and _at_bottom(lst)


def _newest(items: list[Node]) -> list[tuple[str, str | None]]:
    """Text and time of the newest messages (the item names also hold a changing "Read")."""
    messages = parsing.parse_messages([i.name for i in items[-NEWEST:]])
    return [(m.text, m.time) for m in messages]


def _in_view(row: Node, lst: Node) -> bool:
    """The whole row is shown; for a row taller than the list, its top part is."""
    top, bottom = row.rect()[1], row.rect()[3]
    _, first, _, last = lst.rect()
    if top < first - EDGE_PX:
        return False
    if bottom - top <= last - first + 2 * EDGE_PX:
        return bottom <= last + EDGE_PX
    return top <= first + (last - first) // 4


def _mostly_shown(row: capture.Rect, area: capture.Rect) -> bool:
    """At least half of what the list could show of the row is in it."""
    shown = min(row[3], area[3]) - max(row[1], area[1])
    return shown * 2 >= min(row[3] - row[1], area[3] - area[1])


def _quiet(check: Callable[[], bool]) -> bool:
    try:
        return check()
    except Exception:  # noqa: BLE001 - a vanished tree: treat as changed
        return False


def _wants_older(result: MessagesRead, limit: int) -> bool:
    if result.coverage is None:  # no date filter
        return result.count < limit
    return result.coverage == "not_reached"


def _messages(
    items: list[str],
    chat_name: str,
    limit: int,
    source: Source,
    days: DateRange | None,
    at_bottom: bool,
    reached_top: bool = False,
) -> MessagesRead:
    extra: dict[str, Any] = {}
    if days is None:
        msgs = parsing.parse_messages(items)
        picked = msgs[-limit:] if limit > 0 else []
        if items and not at_bottom:
            extra = {"may_miss_newest": True}
    else:
        sel = dates.select(items, limit, days, at_bottom, reached_top)
        picked = sel.picked
        extra = {
            "coverage": sel.coverage,
            "oldest_loaded": sel.oldest.isoformat() if sel.oldest else None,
            "undated": sel.undated or None,
        }
    return MessagesRead(
        chat_name=chat_name,
        source=source,
        count=len(picked),
        messages=[to_message(m) for m in picked],
        **extra,
    )


def to_message(m: parsing.Message) -> Message:
    return Message(
        untrusted_text=m.text,
        time=m.time,
        date=m.date,
        read=m.read,
        media=m.media,
        attachment_number=m.attachment,
    )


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
