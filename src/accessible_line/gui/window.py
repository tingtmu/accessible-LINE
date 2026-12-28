"""The settings window (Tk main thread only). Logic lives in `model.py`.

Every change is saved at once (text fields after a short pause). When config.json changes
elsewhere the window reloads itself and marks new review entries; approval stays a
separate, confirmed action bound to the file on screen (plan/006)."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from datetime import UTC, datetime
from tkinter import simpledialog, ttk

from PIL import ImageTk

from .. import __version__, watch
from ..config import MAX_CHAT_NAME, ConfigStore, Settings
from ..errors import LineError
from . import changes, icon, model, rounded, theme
from .chats_table import watch_cells
from .dialogs import ask_yes_no
from .picker import PickerDialog
from .rounded import RoundButton, RoundCard
from .strings import t

_BOOL_KEYS = (
    "send_enabled",
    "dry_run_default",
    "approve_scheduled",
    "start_tray",
    "redact_messages",
)
# Everything that brings LINE to the front, grouped in one card (plan/020).
_ADVANCED_KEYS = ("auto_popout", "hand_back_focus", "read_opens_chat", "switch_main_chat")
_TEXT_KEYS = ("message_prefix", "max_length", "min_interval", "per_hour")
_CHAT_COLS = (
    "read",
    "send",
    "group",
    "attachments",
)  # the permission columns: the user toggles these
_WATCH_COL = "watch"  # read-only: who is being watched right now (watches.json)
_PICK_COL = "pick"  # view-only tick for batch Remove (plan/026): never saved
_TREE_COLS = (_PICK_COL, "name", *_CHAT_COLS, _WATCH_COL)
_UNPICKED, _PICKED = "○", "●"  # as in the "Pick from LINE" dialog
TEXT_SAVE_DELAY_MS = 700
REVIEW_MAX_LINES = 8


def row_values(chat: dict, send: bool) -> tuple[str, ...]:
    """Settings-table row for a newly added chat: read on, send as the user chose, images off."""
    return (chat["name"], _mark(True), _mark(send), _mark(chat.get("group", False)), _mark(False))


class SettingsWindow:
    def __init__(
        self,
        root: tk.Tk,
        store: ConfigStore,
        on_saved: Callable[[], None],
        on_scheduled: Callable[[], None] | None = None,
        on_update: Callable[[], None] | None = None,
        update_check: tuple[bool, Callable[[bool], None]] | None = None,
    ) -> None:
        self.store = store
        self.on_saved = on_saved
        self.on_scheduled = on_scheduled
        self.on_update = on_update
        self.update_check = update_check  # (checked, on_toggle); None: no update checks
        self.snapshot: model.Snapshot | None = None
        self.seen_review: set[str] | None = None  # None until the first load
        self._watch_cells: dict[str, str] = {}
        self._loading = False
        self._pending: str | None = None
        self.top = tk.Toplevel(root, background=theme.CREAM)
        self.top.title(t("app_title"))
        self._icon = ImageTk.PhotoImage(icon.image(64))
        self._logo = ImageTk.PhotoImage(icon.image(44))
        self.top.iconphoto(True, self._icon)  # also for dialogs
        self.top.protocol("WM_DELETE_WINDOW", self.close)
        self.top.minsize(860, 560)
        self.vars: dict[str, tk.Variable] = {}
        self._build()
        self.reload()
        for key, var in self.vars.items():
            if key == "redact_messages":
                continue  # its own handler: turning it off asks first
            instant = isinstance(var, tk.BooleanVar) or key == "font_size"
            delay = 0 if instant else TEXT_SAVE_DELAY_MS
            var.trace_add("write", lambda *_a, d=delay: self._schedule(d))
        self.vars["font_size"].trace_add("write", lambda *_a: self._apply_size(self._level()))
        self.vars["redact_messages"].trace_add("write", lambda *_a: self._redact_changed())

    # -- layout -------------------------------------------------------------
    def _build(self) -> None:
        f = ttk.Frame(self.top, padding=(18, 14))
        f.pack(fill="both", expand=True)

        head = ttk.Frame(f)
        head.pack(fill="x", pady=(0, 12))
        ttk.Label(head, image=self._logo).pack(side="left", padx=(0, 10))
        titles = ttk.Frame(head)
        titles.pack(side="left")
        ttk.Label(titles, text="accessible-LINE", style="Title.TLabel").pack(anchor="w")
        ttk.Label(titles, text=t("subtitle"), style="Subtitle.TLabel").pack(anchor="w")
        ver = ttk.Frame(titles)
        ver.pack(anchor="w")
        ttk.Label(ver, text=t("version", v=__version__),
                  style="Subtitle.TLabel").pack(side="left")  # fmt: skip
        # The update line: shown by set_update when a newer version is known (plan/014).
        self.update_label = ttk.Label(ver, style="Subtitle.TLabel")
        self.update_btn: RoundButton | None = None
        if self.on_update is not None:
            self.update_btn = RoundButton(
                ver, t("update_button"), self.on_update, "accent", theme.CREAM
            )
        if self.update_check is not None:
            checked, on_toggle = self.update_check
            self.check_var = tk.BooleanVar(value=checked)  # update.json, not config.json
            ttk.Checkbutton(titles, text=t("update_check"), variable=self.check_var,
                            style="Header.TCheckbutton",
                            command=lambda: on_toggle(self.check_var.get())).pack(anchor="w")  # fmt: skip
        self._build_size_picker(head)

        self.review = RoundCard(f, t("review_title"), review=True)
        body = self.review.body
        # No wraplength: Tk wraps only at spaces, not between CJK characters, so the
        # strings carry their own line breaks.
        ttk.Label(body, text=t("review_hint"), style="Review.TLabel",
                  justify="left").pack(anchor="w")  # fmt: skip
        # A Text, not a Listbox: plain-language entries are long and must wrap (at spaces;
        # Tk breaks a longer run, e.g. CJK, anywhere).
        review_box = tk.Frame(body, background=theme.CARD)
        review_box.pack(fill="x", pady=(8, 0))
        self.review_text = tk.Text(review_box, height=3, font="TkDefaultFont",
                                   wrap="word",
                                   background=theme.CARD, foreground=theme.TEXT,
                                   relief="flat", borderwidth=0, highlightthickness=0,
                                   padx=8, pady=6, cursor="arrow", takefocus=0)  # fmt: skip
        self.review_text.tag_configure("new", foreground=theme.ERROR)
        self.review_text.pack(side="left", fill="x", expand=True)
        self._review_bar = ttk.Scrollbar(
            review_box, orient="vertical", command=self.review_text.yview
        )
        self.review_text.configure(yscrollcommand=self._review_bar.set)
        self.review_text.bind("<Configure>", lambda _e: self._fit_review())
        self.approve_btn = RoundButton(body, t("approve_all"), self.approve, "accent",
                                       theme.ORANGE_SOFT)  # fmt: skip
        self.approve_btn.pack(anchor="e", pady=(8, 0))
        self._review_anchor = ttk.Frame(f)
        self._review_anchor.pack(fill="x")

        cols = ttk.Frame(f)
        cols.pack(fill="both", expand=True)
        cols.columnconfigure(0, weight=3, uniform="c")
        cols.columnconfigure(1, weight=2, uniform="c")
        cols.rowconfigure(0, weight=1)
        self._build_chats(cols).grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        right = ttk.Frame(cols)
        right.grid(row=0, column=1, sticky="nsew")
        self._build_general(right).pack(fill="x")
        self._build_advanced(right).pack(fill="x", pady=(12, 0))

        self.status = ttk.Label(f, style="Status.TLabel", justify="left")
        self.status.pack(fill="x", pady=(10, 0))

    def _build_size_picker(self, head: ttk.Frame) -> None:
        """Text size: human-only setting, applied at once (plan/007)."""
        self._size_labels = {t(f"size_{k}"): k for k in theme.SIZES}
        self.vars["font_size"] = tk.StringVar()
        box = ttk.Combobox(head, textvariable=self.vars["font_size"], state="readonly",
                           values=list(self._size_labels), width=10)  # fmt: skip
        box.pack(side="right", anchor="n")
        ttk.Label(head, text=t("text_size")).pack(side="right", anchor="n", padx=(0, 8), pady=3)

    def _build_chats(self, parent: ttk.Frame) -> RoundCard:
        card = RoundCard(parent, t("chats_title"))
        box = card.body
        ttk.Label(box, text=t("chats_hint"), style="Muted.Card.TLabel").pack(anchor="w")
        self.tree = ttk.Treeview(box, columns=_TREE_COLS, show="headings", height=8,
                                 selectmode="none")  # fmt: skip
        self.tree.heading(_PICK_COL, text="")
        self.tree.heading("name", text=t("col_name"), anchor="w")
        self.tree.heading(_WATCH_COL, text=t("col_watch"), anchor="w")
        for col in _CHAT_COLS:
            self.tree.heading(col, text=t(f"col_{col}"))
        self._size_columns()
        self.tree.pack(fill="both", expand=True, pady=(6, 0))
        self.tree.bind("<Button-1>", self._toggle_cell)
        self.tree.bind("<space>", self._toggle_focused)
        # selectmode="none" draws no row for the keyboard focus: tag it while keys move it
        self.tree.tag_configure("kbfocus", background=theme.BLUE_SOFT)
        self.tree.bind("<FocusIn>", self._focus_first, add="+")
        self.tree.bind("<KeyRelease>", lambda _e: self._mark_focus(True), add="+")
        self.tree.bind("<FocusOut>", lambda _e: self._mark_focus(False), add="+")
        self.tree.bind("<Delete>", lambda _e: self._remove_chat(always_confirm=True))
        row = ttk.Frame(box, style="Card.TFrame")
        row.pack(fill="x", pady=(10, 0))
        RoundButton(row, t("pick_from_line"), self._pick).pack(side="left")
        RoundButton(row, t("add"), self._add_chat, "soft").pack(side="left", padx=6)
        self.remove_btn = RoundButton(row, t("remove"), self._remove_chat, "soft")
        self.remove_btn.pack(side="right")
        self.pick_all_btn = RoundButton(row, t("picker_select_all"), self._select_all, "soft")
        self.pick_all_btn.pack(side="right", padx=6)
        self._update_remove_buttons()
        return card

    def _size_columns(self) -> None:
        self.tree.column(_PICK_COL, width=theme.px(36), minwidth=theme.px(30), anchor="center",
                         stretch=False)  # fmt: skip
        self.tree.column("name", width=theme.px(200), minwidth=theme.px(90), anchor="w")
        for col in _CHAT_COLS:
            self.tree.column(col, width=theme.px(62), minwidth=theme.px(44), anchor="center",
                             stretch=False)  # fmt: skip
        self.tree.column(_WATCH_COL, width=theme.px(120), minwidth=theme.px(60), anchor="w")

    def _build_general(self, parent: ttk.Frame) -> RoundCard:
        card = RoundCard(parent, t("general_title"))
        gen = card.body
        for key in _BOOL_KEYS:
            self.vars[key] = tk.BooleanVar()
            ttk.Checkbutton(gen, text=t(key), variable=self.vars[key]).pack(anchor="w")
        grid = ttk.Frame(gen, style="Card.TFrame")
        grid.pack(fill="x", pady=(8, 0))
        grid.columnconfigure(1, weight=1)
        for row, key in enumerate(_TEXT_KEYS):
            self.vars[key] = tk.StringVar()
            ttk.Label(grid, text=t(key), style="Card.TLabel").grid(
                row=row, column=0, sticky="w", padx=(0, 10), pady=3
            )
            ttk.Entry(grid, textvariable=self.vars[key], width=12).grid(
                row=row, column=1, sticky="ew", pady=3
            )
        row = ttk.Frame(gen, style="Card.TFrame")
        row.pack(fill="x", pady=(10, 0))
        self.sched_btn: RoundButton | None = None
        if self.on_scheduled is not None:
            self.sched_btn = RoundButton(row, t("sched_open"), self.on_scheduled, "soft")
            self.sched_btn.pack(side="left")
        RoundButton(row, t("reset"), self.restore_defaults, "soft").pack(side="right")
        return card

    def _build_advanced(self, parent: ttk.Frame) -> RoundCard:
        card = RoundCard(parent, t("advanced_title"))
        ttk.Label(card.body, text=t("advanced_hint"), style="Muted.Card.TLabel",
                  justify="left").pack(anchor="w", pady=(0, 2))  # fmt: skip
        for key in _ADVANCED_KEYS:
            self.vars[key] = tk.BooleanVar()
            ttk.Checkbutton(card.body, text=t(key), variable=self.vars[key]).pack(anchor="w")
        return card

    def _apply_size(self, level: str) -> None:
        if level == theme.size():
            return
        theme.set_size(self.top, level)
        self._size_columns()
        rounded.refresh_all()
        self._fit_review()

    # -- data -----------------------------------------------------------------
    def reload(self) -> None:
        try:
            snap = model.load(self.store)
        except LineError:
            self.snapshot = None
            self._update_remove_buttons()
            self._set_status(t("config_invalid"), "error")
            return
        self.snapshot = snap
        s = snap.settings
        self._loading = True
        try:
            for key in (*_BOOL_KEYS, *_ADVANCED_KEYS):
                self.vars[key].set(getattr(s, key))
            self.vars["message_prefix"].set(s.message_prefix)
            self.vars["max_length"].set(str(s.max_length))
            self.vars["min_interval"].set(f"{s.rate_limit.min_interval_sec:g}")
            self.vars["per_hour"].set(str(s.rate_limit.per_hour))
            self.vars["font_size"].set(t(f"size_{s.font_size}"))
            self.tree.delete(*self.tree.get_children())
            for c in s.chats:
                values = (c.name, *(_mark(getattr(c, k)) for k in _CHAT_COLS))
                watching = self._watch_cells.get(c.name, "")
                self.tree.insert("", "end", values=(_UNPICKED, *values, watching))
        finally:
            self._loading = False
        self._update_remove_buttons()
        self._apply_size(s.font_size)
        self._show_review(s.agent_changes_to_review)
        self._set_status("")

    def _show_review(self, entries: list[str]) -> None:
        """Entries not shown before are marked as new: approval needs a fresh look."""
        text = self.review_text
        text.configure(state="normal")
        text.delete("1.0", "end")
        for i, e in enumerate(entries):
            new = self.seen_review is not None and e not in self.seen_review
            line = "• " + (t("new_mark") if new else "") + self._describe(e)
            text.insert("end", ("\n" if i else "") + line, ("new",) if new else ())
        text.configure(state="disabled")
        self.seen_review = set(entries)
        if entries:
            self.review.pack(fill="x", pady=(0, 12), before=self._review_anchor)
            self._fit_review()
        else:
            self.review.pack_forget()

    def _fit_review(self) -> None:
        """Show every review line (wrapped), up to REVIEW_MAX_LINES; the rest scrolls."""
        lines = (self.review_text.count("1.0", "end", "displaylines") or (1,))[0]
        height = max(1, min(lines, REVIEW_MAX_LINES))
        if int(self.review_text.cget("height")) != height:
            self.review_text.configure(height=height)
        if lines > REVIEW_MAX_LINES:  # never hide part of what is being approved
            self._review_bar.pack(side="right", fill="y", before=self.review_text)
        else:
            self._review_bar.pack_forget()

    def _describe(self, entry: str) -> str:
        prefix = self.snapshot.settings.message_prefix if self.snapshot else ""
        return changes.describe(entry, prefix)

    def _level(self) -> str:
        return self._size_labels.get(self.vars["font_size"].get(), theme.DEFAULT_SIZE)

    def file_changed(self, digest: str | None) -> None:
        """Called by the tray's poll when config.json changed on disk."""
        if self.snapshot is not None and digest == self.snapshot.digest:
            return
        if self._pending is not None:  # the user's last edit goes first, on the old file:
            self.top.after_cancel(self._pending)  # it fails as stale and the window reloads
            self._pending = None
            self._autosave()
            return
        self.reload()
        self._set_status(t("reloaded"))

    def _form(self) -> dict:
        def num(key: str, cast: type) -> object:
            raw = self.vars[key].get().strip()
            try:
                return cast(raw)
            except ValueError:
                return raw  # pydantic reports the key

        chats = []
        for item in self.tree.get_children():
            row = dict(zip(_TREE_COLS, self.tree.item(item, "values"), strict=True))
            perms = {k: row[k] == _mark(True) for k in _CHAT_COLS}
            chats.append({"name": row["name"], **perms})
        return {
            **{k: bool(self.vars[k].get()) for k in (*_BOOL_KEYS, *_ADVANCED_KEYS)},
            "message_prefix": self.vars["message_prefix"].get(),
            "font_size": self._level(),
            "max_length": num("max_length", int),
            "rate_limit": {"min_interval_sec": num("min_interval", float),
                           "per_hour": num("per_hour", int)},
            "chats": chats,
        }  # fmt: skip

    def _redact_changed(self) -> None:
        """Turning redaction off is confirmed (it sends real message text to the agent); turning
        it on is not. Declining puts the box back without saving (plan/021)."""
        if self._loading or self.snapshot is None:
            return
        if not self.vars["redact_messages"].get() and self.snapshot.settings.redact_messages:
            self._confirm_redaction_off()
            return
        self._schedule(0)

    def _set_redact_box(self, value: bool) -> None:
        self._loading = True
        try:
            self.vars["redact_messages"].set(value)
        finally:
            self._loading = False

    def _confirm_redaction_off(self) -> None:
        """The dialog runs Tk's event loop, so a pending or file-change autosave can fire while
        it is open: keep the box on (what is saved) until the user says yes, and save any
        pending edit first, with redaction still on."""
        self._set_redact_box(True)
        if self._pending is not None:
            self.top.after_cancel(self._pending)
            self._autosave()
        if self.snapshot is None:
            return
        shown = self.snapshot
        if not ask_yes_no(self.top, t("app_title"), t("redact_off_confirm"),
                          t("redact_off_yes"), t("cancel")):  # fmt: skip
            return
        if self.snapshot is not shown:  # the window reloaded while the dialog was open
            self._set_status(t("stale"), "error")
            return
        self._set_redact_box(False)
        self._schedule(0)

    def _schedule(self, delay: int) -> None:
        if self._loading or self.snapshot is None:
            return
        if self._pending is not None:
            self.top.after_cancel(self._pending)
        self._pending = self.top.after(delay, self._autosave)

    def _autosave(self) -> None:
        self._pending = None
        self._save(approve=False)

    def _save(self, approve: bool) -> bool:
        if self.snapshot is None:
            return False
        try:
            new = model.build(self.snapshot.settings, self._form())
        except LineError as exc:
            self._set_status(t("invalid", keys=exc.detail or ""), "error")
            return False
        if new == self.snapshot.settings and not approve:
            return True
        return self._write(new, approve)

    def _write(self, new: Settings, approve: bool) -> bool:
        """Save `new` over exactly the file on screen (hash-checked)."""
        assert self.snapshot is not None
        try:
            self.snapshot = model.save(self.store, self.snapshot, new, approve)
        except LineError as exc:
            if exc.code != "config_changed_externally":
                self._set_status(t("config_invalid"), "error")
                return False
            self.reload()  # an agent wrote meanwhile: show its file; the edit is not applied
            self._set_status(t("stale"), "error")
            return False
        self._show_review(self.snapshot.settings.agent_changes_to_review)
        self._set_status(t("approved") if approve else t("saved"), "ok")
        self.on_saved()
        return True

    def approve(self) -> None:
        if self.snapshot is None:
            return
        shown = self.snapshot
        entries = shown.settings.agent_changes_to_review
        if not entries:
            return
        listing = "\n".join(f"• {self._describe(e)}" for e in entries)
        text = t("approve_confirm", n=len(entries), items=listing)
        if not ask_yes_no(self.top, t("app_title"), text, t("approve_yes"), t("approve_no")):
            return
        if self.snapshot is None:  # config.json became invalid; reload() said so
            return
        # The tray keeps polling while the dialog is open: if the file changed meanwhile, the
        # window reloaded and the new entries were never in the dialog. Approve nothing.
        if self.snapshot is not shown:
            self._set_status(t("approve_stale"), "error")
            return
        self._save(approve=True)

    def restore_defaults(self) -> None:
        """Every setting back to its default; chats and the review list stay (plan/009)."""
        if self._pending is not None:  # save a typed edit still waiting (kept on Cancel); it
            self.top.after_cancel(self._pending)  # must not fire inside the dialog
            self._autosave()
        if self.snapshot is None:
            return
        shown = self.snapshot
        if not ask_yes_no(self.top, t("app_title"), t("reset_confirm"), t("reset_yes"),
                          t("cancel")):  # fmt: skip
            return
        if self.snapshot is None:  # config.json became invalid; reload() said so
            return
        if self.snapshot is not shown:  # reloaded while the dialog was open
            self._set_status(t("stale"), "error")
            return
        if self._write(model.reset(shown.settings), approve=False):
            self.reload()
            self._set_status(t("reset_done"), "ok")

    # -- chat table -------------------------------------------------------------
    def _toggle_cell(self, event: tk.Event) -> None:
        self._mark_focus(False)  # the mouse is in use: no keyboard-focus highlight
        if self.tree.identify_region(event.x, event.y) != "cell":
            return
        item = self.tree.identify_row(event.y)
        col = self.tree.identify_column(event.x)  # "#N": 1-based, in `_TREE_COLS` order
        if not item or not col:
            return
        key = _TREE_COLS[int(col[1:]) - 1]
        if key in (_PICK_COL, "name"):  # the name is the larger target for the same tick
            self._toggle_pick(item)
            return
        if key not in _CHAT_COLS:  # the Watching column is never toggled
            return
        on = self.tree.set(item, key) != _mark(True)
        if key == "attachments" and on:
            self._allow_attachments(item)
            return
        self.tree.set(item, key, _mark(on))
        if key == "read" and not on:  # images need Read; turning Read on again asks anew
            self.tree.set(item, "attachments", _mark(False))
        self._schedule(0)

    def _allow_attachments(self, item: str) -> None:
        """Images cannot be redacted, so this is confirmed (plan/030). As in
        `_confirm_redaction_off`, the cell stays off and a pending edit is saved first."""
        if self.snapshot is None:
            return
        if self.tree.set(item, "read") != _mark(True):
            self._set_status(t("attachments_need_read"), "error")
            return
        if self._pending is not None:
            self.top.after_cancel(self._pending)
            self._autosave()
        # The save may have found a changed file and reloaded the table, or an invalid one.
        if self.snapshot is None or not self.tree.exists(item):
            return
        shown = self.snapshot
        text = t("attachments_confirm", name=self.tree.set(item, "name"))
        if not ask_yes_no(self.top, t("app_title"), text, t("attachments_yes"), t("cancel")):
            return
        if self.snapshot is not shown or not self.tree.exists(item):
            self._set_status(t("stale"), "error")
            return
        self.tree.set(item, "attachments", _mark(True))
        self._schedule(0)

    def set_watching(self, entries: tuple[watch.Watch, ...]) -> None:
        """Fill the Watching column from the tray's last read of watches.json (Tk thread).
        Cells are set in place, only where the text changed (no row rebuild, no selection loss);
        called every poll, so "until" times follow midnight."""
        if not self.alive():
            return
        self._watch_cells = watch_cells(entries, datetime.now(UTC), t)
        for item in self.tree.get_children():
            text = self._watch_cells.get(self.tree.set(item, "name"), "")
            if self.tree.set(item, _WATCH_COL) != text:
                self.tree.set(item, _WATCH_COL, text)

    def _names(self) -> set[str]:
        return {self.tree.set(i, "name") for i in self.tree.get_children()}

    def set_pending(self, n: int) -> None:
        """Show how many Scheduled messages wait for approval (a count only)."""
        if self.sched_btn is None or not self.alive():
            return
        if n:
            self.sched_btn.set_text(t("sched_open_pending", n=n), "alert")
        else:
            self.sched_btn.set_text(t("sched_open"), "soft")

    def set_update(self, latest: str | None, updating: bool = False) -> None:
        """Show a newer version and the Update button; "Updating…" while it runs."""
        if not self.alive():
            return
        self.update_label.pack_forget()
        if self.update_btn is not None:
            self.update_btn.pack_forget()
        if latest is None:
            return
        text = t("updating") if updating else t("update_available", v=latest)
        self.update_label.configure(text=text)
        self.update_label.pack(side="left", padx=(12, 6))
        if self.update_btn is not None and not updating:
            self.update_btn.pack(side="left")

    def _add_rows(self, chats: list[dict], send: bool = False) -> None:
        names = self._names()
        for c in chats:
            if c["name"] not in names:
                values = (*row_values(c, send), self._watch_cells.get(c["name"], ""))
                self.tree.insert("", "end", values=(_UNPICKED, *values))
        self._update_remove_buttons()
        self._schedule(0)

    def _pick(self) -> None:
        PickerDialog(self.top, self._names(), self._add_rows)

    def _add_chat(self) -> None:
        name = simpledialog.askstring(t("app_title"), t("add_prompt"), parent=self.top)
        name = (name or "").strip()
        if not name:
            return
        if len(name) > MAX_CHAT_NAME:
            self._set_status(t("name_too_long", n=MAX_CHAT_NAME), "error")
            return
        if name in self._names():
            self._set_status(t("duplicate"), "error")
            return
        self._add_rows([{"name": name}])

    # -- batch remove (plan/026): ticks are view state, never saved -------------------
    def _toggle_pick(self, item: str) -> None:
        picked = self.tree.set(item, _PICK_COL) == _PICKED
        self.tree.set(item, _PICK_COL, _UNPICKED if picked else _PICKED)
        self._update_remove_buttons()

    def _focus_first(self, _event: tk.Event) -> None:
        """Tab into the table: give arrows and Space a row to start from."""
        rows = self.tree.get_children()
        if rows and not self.tree.focus():
            self.tree.focus(rows[0])

    def _mark_focus(self, on: bool) -> None:
        focus = self.tree.focus()
        for i in self.tree.tag_has("kbfocus"):
            if not on or i != focus:
                self.tree.item(i, tags=())
        if on and focus:
            self.tree.item(focus, tags=("kbfocus",))

    def _toggle_focused(self, _event: tk.Event) -> str:
        item = self.tree.focus()
        if item:
            self._toggle_pick(item)
        return "break"

    def _picked_names(self) -> set[str]:
        return {
            self.tree.set(i, "name")
            for i in self.tree.get_children()
            if self.tree.set(i, _PICK_COL) == _PICKED
        }

    def _select_all(self) -> None:
        items = self.tree.get_children()
        mark = _UNPICKED if len(self._picked_names()) == len(items) else _PICKED
        for i in items:
            self.tree.set(i, _PICK_COL, mark)
        self._update_remove_buttons()

    def _update_remove_buttons(self) -> None:
        """Select all reads "Clear" when every row is ticked; Remove shows the count and is
        off at 0 and while config.json is invalid (a removal could not be saved)."""
        total = len(self.tree.get_children())
        n = len(self._picked_names())
        self.pick_all_btn.set_enabled(bool(total))
        all_picked = bool(total) and n == total
        self.pick_all_btn.set_text(t("picker_clear" if all_picked else "picker_select_all"))
        self.remove_btn.set_text(t("remove_n", n=n) if n else t("remove"))
        self.remove_btn.set_enabled(bool(n) and self.snapshot is not None)

    def _remove_chat(self, always_confirm: bool = False) -> None:
        """Remove the ticked chats. Two or more, or the Delete key (a ticked row may be out
        of sight), ask first; the dialog keeps the event loop running, so a reload meanwhile
        makes the removal stale, as in `restore_defaults`."""
        if self._pending is not None:  # a pending edit must not fire inside the dialog
            self.top.after_cancel(self._pending)
            self._pending = None
            if not self._save(approve=False):  # stale (reloaded) or invalid: its status stays
                return
        if self.snapshot is None:
            return
        names = self._picked_names()
        if not names:
            self._set_status(t("remove_none"))
            return
        if always_confirm or len(names) > 1:
            shown = self.snapshot
            text = t("remove_confirm", n=len(names))
            if not ask_yes_no(self.top, t("app_title"), text, t("remove"), t("cancel")):
                return
            if self.snapshot is None:  # config.json became invalid; reload() said so
                return
            if self.snapshot is not shown:  # reloaded while the dialog was open
                self._set_status(t("stale"), "error")
                return
        for item in self.tree.get_children():
            if self.tree.set(item, "name") in names:
                self.tree.delete(item)
        self._update_remove_buttons()
        self._schedule(0)

    # -- helpers ------------------------------------------------------------------
    def _set_status(self, text: str, kind: str = "") -> None:
        color = {"error": theme.ERROR, "ok": theme.OK}.get(kind, theme.MUTED)
        self.status.configure(text=text, foreground=color)

    def show(self, focus: bool = True) -> None:
        """`focus=False` (the first-run welcome, at a moment the user did not choose): show it
        without raising it or taking the keyboard focus."""
        self.top.deiconify()
        if focus:
            self.top.lift()
            self.top.focus_force()

    def close(self) -> None:
        """Save an edit still waiting for its pause before the window goes away."""
        if self._pending is not None:
            self.top.after_cancel(self._pending)
            self._autosave()
        self.top.destroy()

    def alive(self) -> bool:
        return bool(self.top.winfo_exists())


def _mark(flag: bool) -> str:
    return "✓" if flag else ""
