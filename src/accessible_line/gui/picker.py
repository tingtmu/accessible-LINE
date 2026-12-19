""" "Pick from LINE": choose allowlist entries from the chats LINE shows right now.

Reads chat NAMES only (never previews) through the UIA worker thread, only when the user
clicks, and keeps them in this window's memory: nothing is logged or written except the
names the user adds (AGENTS.md, plan/006). Tk is touched only on the Tk thread: the read
runs on a helper thread and hands its result over through `after` polling."""

from __future__ import annotations

import logging
import queue
import threading
import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from ..config import MAX_CHAT_NAME
from ..errors import LineError
from . import theme
from .dialogs import ask_choice
from .rounded import RoundButton, RoundCard
from .strings import t

log = logging.getLogger("accessible_line.tray")
READ_TIMEOUT = 20.0


def label(chat: dict) -> str:
    """How the picker shows a chat: a group with a known member count as LINE does,
    "name (3)". Display only: the stored name stays the bare name."""
    members = chat.get("members")
    return f"{chat['name']} ({members})" if members is not None else chat["name"]


def visible(chats: list[dict], query: str) -> list[dict]:
    """The chats whose name contains the search text (case-insensitive)."""
    q = query.strip().casefold()
    return [c for c in chats if not q or q in c["name"].casefold()]


def selectable(chats: list[dict], query: str, existing: set[str]) -> list[str]:
    """Names "Select all" picks: shown under the search, not already in the allowlist."""
    return [c["name"] for c in visible(chats, query) if c["name"] not in existing]


def addable(chats: list[dict]) -> list[dict]:
    """Chats whose name is short enough to add (plan/021)."""
    return [c for c in chats if len(c["name"]) <= MAX_CHAT_NAME]


def read_line_chats() -> list[dict]:
    """[{name, group, members, popped_out}] from LINE, or LineError. Blocking (call off the Tk thread)."""
    from ..line_ui import LineUi, live_windows
    from ..worker import UiaWorker

    worker = UiaWorker()
    try:
        chats = worker.call(lambda: LineUi(live_windows).pickable_chats(), timeout=READ_TIMEOUT)
        return addable(chats)
    finally:
        worker.close()


class PickerDialog:
    def __init__(
        self,
        parent: tk.Toplevel,
        existing: set[str],
        on_add: Callable[[list[dict], bool], None],
        reader: Callable[[], list[dict]] = read_line_chats,
    ) -> None:
        self.existing = existing
        self.on_add = on_add
        self.chats: list[dict] = []
        self.picked: set[str] = set()
        self.result: queue.Queue = queue.Queue()
        self.top = tk.Toplevel(parent, background=theme.CREAM)
        self.top.title(t("picker_title"))
        self.top.transient(parent)
        self.top.minsize(420, 420)
        f = ttk.Frame(self.top, padding=16)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text=t("picker_hint"), justify="left").pack(anchor="w")
        search = ttk.Frame(f)
        search.pack(fill="x", pady=(10, 0))
        ttk.Label(search, text=t("search")).pack(side="left", padx=(0, 8))
        self.query = tk.StringVar()
        entry = ttk.Entry(search, textvariable=self.query)
        entry.pack(side="left", fill="x", expand=True)
        entry.focus_set()
        self.query.trace_add("write", lambda *_a: self._fill())
        card = RoundCard(f)
        card.pack(fill="both", expand=True, pady=10)
        self.tree = ttk.Treeview(card.body, columns=("pick", "name", "kind"), show="headings")
        self.tree.heading("pick", text="")
        self.tree.column("pick", width=theme.px(36), anchor="center", stretch=False)
        self.tree.heading("name", text=t("col_name"), anchor="w")
        self.tree.column("name", width=theme.px(240), anchor="w")
        self.tree.heading("kind", text="")
        self.tree.column("kind", width=theme.px(110), anchor="w", stretch=False)
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<Button-1>", self._toggle)
        self.status = ttk.Label(f, text=t("picker_loading"), style="Status.TLabel")
        self.status.pack(anchor="w")
        row = ttk.Frame(f)
        row.pack(fill="x", pady=(10, 0))
        self.add_btn = RoundButton(row, t("picker_add"), self._add, background=theme.CREAM)
        self.add_btn.pack(side="right")
        self.add_btn.set_enabled(False)
        cancel = RoundButton(row, t("cancel"), self.top.destroy, "soft", theme.CREAM)
        cancel.pack(side="right", padx=6)
        self.all_btn = RoundButton(row, t("picker_select_all"), self._select_all, "soft",
                                   theme.CREAM)  # fmt: skip
        self.all_btn.pack(side="left")
        self.all_btn.set_enabled(False)
        threading.Thread(target=self._read, args=(reader,), daemon=True).start()
        self.top.after(100, self._wait)

    def _read(self, reader: Callable[[], list[dict]]) -> None:
        try:
            self.result.put(reader())
        except LineError as exc:
            self.result.put(exc)
        except Exception as exc:  # noqa: BLE001 - shown as a fixed message, type logged
            log.error("picker read failed: %s", type(exc).__name__)
            self.result.put(LineError("internal_error"))

    def _wait(self) -> None:
        if not self.top.winfo_exists():
            return
        try:
            res = self.result.get_nowait()
        except queue.Empty:
            self.top.after(100, self._wait)
            return
        if isinstance(res, LineError):
            self.status.configure(text=t("picker_error"), foreground=theme.ERROR)
            return
        self.chats = res
        self._fill()
        self.status.configure(text=t("picker_count", n=len(res)) if res else t("picker_empty"))

    def _fill(self) -> None:
        self.tree.delete(*self.tree.get_children())
        for c in visible(self.chats, self.query.get()):
            name = c["name"]
            known = name in self.existing
            mark = "✓" if known else ("●" if name in self.picked else "○")
            kind = t("already") if known else ""
            self.tree.insert("", "end", iid=name, values=(mark, label(c), kind))
        self._update_buttons()

    def _update_buttons(self) -> None:
        """Select all reads "Clear" when every selectable row is picked. Add shows the
        total picked, hidden rows included, so the confirm's count is never a surprise."""
        names = selectable(self.chats, self.query.get(), self.existing)
        self.all_btn.set_enabled(bool(names))
        all_picked = bool(names) and all(n in self.picked for n in names)
        self.all_btn.set_text(t("picker_clear" if all_picked else "picker_select_all"))
        n = len(self.picked)
        self.add_btn.set_text(t("picker_add_n", n=n) if n else t("picker_add"))
        self.add_btn.set_enabled(bool(n))

    def _select_all(self) -> None:
        names = selectable(self.chats, self.query.get(), self.existing)
        if all(n in self.picked for n in names):
            self.picked.difference_update(names)
        else:
            self.picked.update(names)
        self._fill()

    def _toggle(self, event: tk.Event) -> None:
        name = self.tree.identify_row(event.y)
        if not name or name in self.existing:
            return
        if name in self.picked:
            self.picked.discard(name)
            self.tree.set(name, "pick", "○")
        else:
            self.picked.add(name)
            self.tree.set(name, "pick", "●")
        self._update_buttons()

    def _add(self) -> None:
        """One question for every Add: read only, or read and send. Cancel keeps the picks."""
        choice = ask_choice(
            self.top, t("picker_title"), t("picker_confirm", n=len(self.picked)),
            [(t("picker_read_only"), "accent"), (t("picker_read_send"), "soft")], t("cancel"),
        )  # fmt: skip
        if choice is None:
            return
        self.on_add([c for c in self.chats if c["name"] in self.picked], choice == 1)
        self.top.destroy()
