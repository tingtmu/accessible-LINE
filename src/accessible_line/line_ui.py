"""LINE window logic over the Node abstraction. Runs on the UIA worker thread.

Privacy: functions here may *see* every chat, but only return data for chat
names passed in by the caller (already allowlist-checked).
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import NoReturn

from . import parsing
from .errors import LineError
from .nodes import Node, find_first
from .policy import mention_trigger
from .postinput import Poster, utf16_units
from .winapi import TopWindow, foreground_pid

MAIN_CLASS = "AllInOneWindow"
TYPE_CHUNK = 250  # code points per posted batch (<= 500 UTF-16 units)
_NEWLINES = "\r\n\u2029"
log = logging.getLogger(__name__)


@dataclass
class Window:
    info: TopWindow
    root: Node | None  # None when minimized/hidden (tree not read)


WindowsProvider = Callable[[], list[Window]]


def _chat_panel(root: Node) -> Node | None:
    return find_first(root, class_name="ChatMessagePanel")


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
    def __init__(
        self,
        windows: WindowsProvider,
        switch_timeout: float = 2.0,
        poster: Poster | None = None,
        foreground_pid: Callable[[], int] = foreground_pid,
    ) -> None:
        self._windows = windows
        self._foreground_pid = foreground_pid
        self._switch_timeout = switch_timeout
        self._poster_override = poster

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

    def status(self) -> dict:
        try:
            main, others = self._snapshot()
        except LineError as exc:
            return {"running": False, "state": exc.code}
        if main is None and self._layout_unrecognized(others):
            state = "unrecognized"
        elif main is None or not main.info.visible:
            state = "hidden"
        elif main.info.iconic:
            state = "minimized"
        else:
            state = "ok"
        popouts = sum(1 for w in others if _is_popout(w))
        return {"running": True, "main_window": state, "popped_out_chat_windows": popouts}

    # -- tools --------------------------------------------------------------
    def list_chats(self, names: list[str], groups: frozenset[str] = frozenset()) -> list[dict]:
        main, others = self._snapshot()
        root = self._require_main_tree(main, others)
        rows = [r.name for r in chat_rows(root)]
        popped = [(w.root, _chat_panel(w.root)) for w in others if _is_popout(w)]
        out = []
        for name in names:
            matches = [r for r in rows if parsing.row_matches(r, name)]
            entry: dict = {
                "name": name,
                "popped_out": any(shows_chat(r, p, name, name in groups) for r, p in popped),
                "open_in_main": shows_chat(root, _chat_panel(root), name, name in groups),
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
                group = bool(header_token(_chat_panel(w.root), title))
                out[title] = {"name": title, "group": group, "popped_out": True}
        try:
            root = self._require_main_tree(main, others)
            rows = chat_rows(root)
        except LineError:
            if not out:
                raise
            rows = []
        for r in rows:
            name, group = parsing.row_candidate(r.name)
            if name and name not in out:
                out[name] = {"name": name, "group": group, "popped_out": False}
        return list(out.values())

    def _locate(
        self, name: str, allow_switch: bool, strict: bool, group: bool, allow_popout: bool = False
    ) -> tuple[Window, Node, str]:
        """(window, chat panel, source) for `name`. `strict` (sends) refuses any ambiguity.

        `allow_popout` (opt-in `auto_popout`): a chat that is not popped out is popped out
        first, which brings LINE to the front. A send (`strict`) then stops with
        `popped_out_retry` (LINE must be in the background to type); a read goes on.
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
        # A 1:1 chat already open in the main window is used there: popping it out would
        # bring LINE forward for nothing (root is only read while visible, not minimized).
        if main is not None and not group and shows_chat(root, open_main, name, False):
            return main, open_main, "main_window"  # type: ignore[return-value]
        if allow_popout:
            win, panel = self._popout(name, group)
            if strict:
                raise LineError("popped_out_retry")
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

    def _popout(self, name: str, group: bool) -> tuple[Window, Node]:
        """Pop `name` out of the main window: row Invoke (switches the main chat), then the
        header's "open in separate window" Button. Both bring LINE to the front (opt-in only,
        research/m2-send-options.md). A minimized or hidden main window is refused (restoring
        windows stays forbidden)."""
        main, others = self._snapshot()
        root = self._require_main_tree(main, others)
        if not self._shows_in_main(root, name, group):
            matches = [r for r in chat_rows(root) if parsing.row_matches(r.name, name)]
            if not matches:
                raise LineError("not_visible")
            if len(matches) > 1:
                raise LineError("ambiguous")
            matches[0].invoke()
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
        buttons[0].invoke()
        found: list[tuple[Window, Node]] = []

        def appeared() -> bool:
            found[:] = self._popped(self._snapshot()[1], name, group)
            return bool(found)

        if not _wait_until(appeared, max(self._switch_timeout, 3.0), 0.15):
            raise LineError("popout_failed")
        return found[0]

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
    ) -> dict:
        _, panel, source = self._locate(
            name, allow_switch, strict=False, group=group, allow_popout=allow_popout
        )
        if source not in ("main_window_switched", "popped_out_now"):
            return _messages(panel, limit, source=source)
        # Require two identical reads so a message list that lags behind the header (still
        # showing the previous chat, or still loading in a new window) is never returned.
        # A new window's message view may not be built yet: not ready, not unrecognized.
        new_window = source == "popped_out_now"
        deadline = time.monotonic() + (
            max(self._switch_timeout, 3.0) if new_window else self._switch_timeout
        )
        previous = None
        while True:
            try:
                current = _messages(panel, limit, source=source)
            except LineError as exc:
                if not new_window or exc.code != "ui_not_recognized":
                    raise
                current = None
            if current is not None and current == previous:
                return current
            previous = current
            if time.monotonic() >= deadline:
                raise LineError("popout_failed" if new_window else "switch_failed")
            time.sleep(0.15)

    def send(
        self,
        name: str,
        final: str,
        allow_switch: bool,
        abort: threading.Event,
        group: bool = False,
        allow_popout: bool = False,
    ) -> dict:
        """Type `final` into the chat's input with posted messages and post Return.

        See plan/002-m2-send.md. Every step reads back before the next. LINE must stay in
        the background (so the user cannot be typing in it); the input must start empty.
        """
        if group and mention_trigger(final):
            # This "@" opens LINE's mention suggestions: Return may pick an entry instead of
            # sending (see policy.mention_trigger).
            raise LineError("mention_text")
        self._require_background()
        win, panel, source = self._locate(
            name, allow_switch, strict=True, group=group, allow_popout=allow_popout
        )
        self._require_background()  # a switch must not have brought LINE forward
        edit = input_edit(panel)
        if edit.value() != "":
            raise LineError("input_not_empty")
        if source == "main_window_switched":  # a draft may load after the header
            time.sleep(0.3)
            if edit.value() != "":
                raise LineError("input_not_empty")
        before = message_names(panel)
        job = _Job(win.info.hwnd, win, name, edit, final, group)
        _check_abort(abort)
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

    def _type(self, job: _Job, abort: threading.Event) -> None:
        edit, final = job.edit, job.final
        self._focus(job.hwnd, edit)
        self._poster.chars(job.hwnd, final[0])
        if not _wait_until(lambda: edit.value() == final[0], 1.0):
            if edit.value() == "":
                raise LineError("input_focus_failed")
            self._fail(job, "input_rejected")
        # In chunks, each read back: a bounded number of messages in LINE's queue at a time.
        pos = 1
        while pos < len(final):
            chunk = final[pos : pos + TYPE_CHUNK]
            pos += len(chunk)
            self._poster.chars(job.hwnd, chunk)
            typed = self._wait_typed(edit, final[:pos], len(chunk))
            if abort.is_set():
                self._fail(job, "send_unknown")
            if typed != final[:pos]:
                self._fail(job, "input_rejected")
        # TOCTOU: the window must still show this chat, with exactly our text in its input,
        # and LINE must still be in the background.
        current = _chat_panel(job.win.root)
        if not shows_chat(job.win.root, current, job.name, job.group):
            self._fail(job, "switch_failed")
        if input_edit(current).value() != final:
            self._fail(job, "input_changed")
        if self._line_in_foreground():
            self._fail(job, "line_in_use")
        if abort.is_set():
            self._fail(job, "send_unknown")

    def _confirm(self, job: _Job, panel: Node, before: list[str], source: str) -> dict:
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
        return {"status": "sent" if confirmed else "unconfirmed", "source": source}

    def _line_in_foreground(self) -> bool:
        pids = {w.info.pid for w in self._windows()}
        return self._foreground_pid() in pids

    def _require_background(self) -> None:
        if self._line_in_foreground():
            raise LineError("line_in_use")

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
        only while the window still shows this chat and LINE is in the background (else the
        user may be typing). The caret goes to the end (posted End), then Backspaces in
        batches, each read back; stop when a batch did not shrink the value. Anything left
        is reported as input_changed (the user must check LINE).
        """
        edit, final = job.edit, job.final

        def ours(v: str) -> bool:
            return final.startswith(v) or v.rstrip(_NEWLINES) == final

        try:
            value = edit.value()
            if (
                value
                and ours(value)
                and shows_chat(job.win.root, _chat_panel(job.win.root), job.name, job.group)
                and not self._line_in_foreground()
            ):
                self._poster.end(job.hwnd)
                while value and ours(value):
                    self._poster.backspace(job.hwnd, min(len(utf16_units(value)), 50))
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


def _count_rows(rows: list[Node], name: str) -> int:
    return sum(1 for r in rows if parsing.row_matches(r.name, name))


def input_edit(panel: Node) -> Node:
    box = find_first(panel, class_name="MessageInputPanel")
    edit = box and find_first(box, control_type="Edit", class_name="AutoSuggestTextArea")
    if edit is None:
        raise LineError("ui_not_recognized")
    return edit


def _is_new_last(panel: Node, before: list[str], final: str) -> bool:
    after = message_names(panel)
    if not after or after == before:
        return False
    msgs = parsing.parse_messages(after[-1:])
    return bool(msgs) and msgs[-1].text == final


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
