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

from ..errors import LineError
from . import theme
from .rounded import RoundButton, RoundCard
from .strings import t

log = logging.getLogger("accessible_line.tray")
READ_TIMEOUT = 20.0


def read_line_chats() -> list[dict]:
    """[{name, group, popped_out}] from LINE, or LineError. Blocking (call off the Tk thread)."""
    from ..line_ui import LineUi, live_windows
    from ..worker import UiaWorker

    worker = UiaWorker()
    try:
        return worker.call(lambda: LineUi(live_windows).pickable_chats(), timeout=READ_TIMEOUT)
    finally:
        worker.close()


class PickerDialog:
    def __init__(
        self,
        parent: tk.Toplevel,
        existing: set[str],
        on_add: Callable[[list[dict]], None],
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
        """Show the chats whose name contains the search text (case-insensitive)."""
        q = self.query.get().strip().casefold()
        self.tree.delete(*self.tree.get_children())
        for c in self.chats:
            name = c["name"]
            if q and q not in name.casefold():
                continue
            known = name in self.existing
            mark = "✓" if known else ("●" if name in self.picked else "○")
            kind = t("already") if known else (t("col_group") if c["group"] else "")
            self.tree.insert("", "end", iid=name, values=(mark, name, kind))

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
        self.add_btn.set_enabled(bool(self.picked))

    def _add(self) -> None:
        self.on_add([c for c in self.chats if c["name"] in self.picked])
        self.top.destroy()
