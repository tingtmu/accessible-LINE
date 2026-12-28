"""The "Scheduled messages" window (Tk main thread only, plan/010).

Shows each Scheduled message as it will be typed (current message prefix + text). Approve and
Cancel are bound to the entry as shown (`schedule.fingerprint`): if the entry changed
meanwhile, nothing is done and the list reloads. The text is shown only here, locally, on the
User's request; never logged.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from datetime import UTC, datetime
from tkinter import ttk

from .. import schedule
from ..audit import AuditLog
from ..config import ConfigStore
from ..errors import LineError
from . import model, theme
from .rounded import RoundButton, RoundCard
from .strings import t

TEXT_MAX_LINES = 20  # a longer message gets a scrollbar and a note


def row_title(e: schedule.ScheduledMessage) -> str:
    when = e.due.astimezone().strftime("%Y-%m-%d %H:%M")
    return t("sched_row", time=when, chat=e.chat, state=t(f"st_{e.state}"))


def shown_text(e: schedule.ScheduledMessage, prefix: str) -> str:
    """What will be typed (the prefix is read again at send time; changing it needs review)."""
    return prefix + e.text if e.text else ""


class ScheduledWindow:
    def __init__(
        self,
        root: tk.Tk,
        store: schedule.ScheduleStore,
        config: ConfigStore,
        audit: AuditLog,
        active: bool,
        on_change: Callable[[], None],
    ) -> None:
        self.store = store
        self.config = config
        self.audit = audit
        self.active = active
        self.on_change = on_change
        self.digest: tuple | None = None
        self.top = tk.Toplevel(root, background=theme.CREAM)
        self.top.title(t("sched_title"))
        self.top.minsize(560, 360)
        outer = ttk.Frame(self.top, padding=(18, 14))
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text=t("sched_hint"), justify="left").pack(anchor="w")
        if not active:
            ttk.Label(outer, text=t("sched_inactive"), style="Status.TLabel").pack(anchor="w")
        # A scrolling column of cards.
        frame = ttk.Frame(outer)
        frame.pack(fill="both", expand=True, pady=(10, 0))
        self.canvas = tk.Canvas(frame, background=theme.CREAM, highlightthickness=0)
        bar = ttk.Scrollbar(frame, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = ttk.Frame(self.canvas)
        self._win = self.canvas.create_window(0, 0, window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda _e: self.canvas.configure(
            scrollregion=self.canvas.bbox("all")))  # fmt: skip
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._win,
                                                                            width=e.width))  # fmt: skip
        self.status = ttk.Label(outer, style="Status.TLabel", justify="left")
        self.status.pack(fill="x", pady=(8, 0))
        self.refresh()

    def refresh(self, force: bool = False) -> None:
        """Rebuild the list if scheduled.json changed (called by the tray's poll)."""
        try:
            loaded = self.store.load()
        except Exception:  # noqa: BLE001 - invalid or unreadable file
            self._rebuild((), False, "")
            self.status.configure(text=t("sched_invalid"), foreground=theme.ERROR)
            self.digest = None
            return
        # The config too: a new message prefix changes what will be typed.
        digest = (loaded.digest, model.file_digest(self.config.path))
        if digest == self.digest and not force:
            return
        self.digest = digest
        try:
            prefix = self.config.load()[0].message_prefix
        except LineError:
            prefix = ""
        self._rebuild(loaded.entries, loaded.writable, prefix)
        if not loaded.writable:
            self.status.configure(text=t("sched_invalid"), foreground=theme.ERROR)

    def _rebuild(self, entries: schedule.Entries, writable: bool, prefix: str) -> None:
        for child in self.inner.winfo_children():
            child.destroy()
        if not entries:
            ttk.Label(self.inner, text=t("sched_empty"), style="Status.TLabel").pack(anchor="w")
            return
        for e in sorted(entries, key=lambda x: (x.state in schedule.FINAL, x.due)):
            self._card(e, writable, prefix).pack(fill="x", pady=(0, 10))

    def _card(self, e: schedule.ScheduledMessage, writable: bool, prefix: str) -> RoundCard:
        card = RoundCard(self.inner, row_title(e))
        body = card.body
        text = shown_text(e, prefix)
        if text:
            # A Text, not a Label: Tk labels wrap only at spaces, not inside CJK runs.
            area = ttk.Frame(body, style="Card.TFrame")
            area.pack(fill="x")
            box = tk.Text(area, height=1, width=1, wrap="char",
                          font="TkDefaultFont", background=theme.CARD, foreground=theme.TEXT,
                          relief="flat", borderwidth=0, highlightthickness=0, padx=4, pady=4,
                          cursor="arrow", takefocus=0)  # fmt: skip
            box.insert("1.0", text)
            box.configure(state="disabled")
            bar = ttk.Scrollbar(area, orient="vertical", command=box.yview)
            box.configure(yscrollcommand=bar.set)
            box.pack(side="left", fill="x", expand=True)
            note = ttk.Label(body, style="Muted.Card.TLabel")
            # The number of displayed lines depends on the width, known only after layout.
            box.bind("<Configure>", lambda _e: self._fit_text(area, box, bar, note))
        if e.attempts:
            ttk.Label(body, text=t("sched_tries", n=e.attempts, code=e.last_code or "-"),
                      style="Muted.Card.TLabel").pack(anchor="w")  # fmt: skip
        if writable and e.state in schedule.WAITING:
            seen = schedule.fingerprint(e)
            row = ttk.Frame(body, style="Card.TFrame")
            row.pack(fill="x", pady=(6, 0))
            if e.state == "pending_approval":
                RoundButton(row, t("sched_approve"),
                            lambda: self._act("approve", e.id, seen)).pack(side="left")  # fmt: skip
            RoundButton(row, t("sched_cancel"), lambda: self._act("cancel", e.id, seen),
                        "soft").pack(side="right")  # fmt: skip
        return card

    @staticmethod
    def _fit_text(area: ttk.Frame, box: tk.Text, bar: ttk.Scrollbar, note: ttk.Label) -> None:
        """Show every line, up to TEXT_MAX_LINES; beyond it a scrollbar and a note say that there
        is more: the User must not approve lines they cannot tell are there."""
        lines = (box.count("1.0", "end", "displaylines") or (1,))[0]
        height = max(1, min(lines, TEXT_MAX_LINES))
        if int(box.cget("height")) != height:
            box.configure(height=height)
        if lines > TEXT_MAX_LINES:
            bar.pack(side="right", fill="y", before=box)
            note.configure(text=t("sched_more", n=lines))
            note.pack(anchor="w", after=area)
        else:
            bar.pack_forget()
            note.pack_forget()

    def _act(self, action: str, entry_id: str, seen: str) -> None:
        now = datetime.now(UTC)
        try:
            if action == "approve":
                changes = self.store.update(lambda es: schedule.approve(es, entry_id, seen, now))
            else:
                changes = self.store.update(
                    lambda es: schedule.cancel(es, entry_id, now, seen=seen)
                )
        except LineError as exc:
            self.refresh(force=True)
            key = {"schedule_busy": "sched_busy"}.get(exc.code, "sched_changed")
            if exc.code == "schedule_invalid":
                key = "sched_invalid"
            self.status.configure(text=t(key), foreground=theme.ERROR)
            return
        for c in changes:
            self.audit.record("schedule_state", actor="human", id=c.id, before=c.before,
                              after=c.after)  # fmt: skip
        self.refresh(force=True)
        done = changes[-1].after if changes else ""
        msg = {"scheduled": "sched_approved", "cancelled": "sched_cancelled"}.get(done)
        self.status.configure(text=t(msg) if msg else t(f"st_{done}") if done else "",
                              foreground=theme.OK)  # fmt: skip
        self.on_change()

    def show(self) -> None:
        self.top.deiconify()
        self.top.lift()
        self.top.focus_force()

    def alive(self) -> bool:
        try:
            return bool(self.top.winfo_exists())
        except tk.TclError:
            return False
