"""Tk yes/no and multiple-choice dialogs that follow the app's text size and theme (the native
message box does not). Focus starts on "no" / Cancel: a stray Enter never approves."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from . import theme
from .rounded import RoundButton

TEXT_WIDTH_CHARS = 68
MAX_TEXT_LINES = 22


def ask_yes_no(parent: tk.Misc, title: str, text: str, yes: str, no: str) -> bool:
    return ask_choice(parent, title, text, [(yes, "accent")], no) == 0


def ask_choice(
    parent: tk.Misc, title: str, text: str, choices: list[tuple[str, str]], cancel: str
) -> int | None:
    """Buttons `choices` [(label, RoundButton variant)], first one rightmost, plus `cancel`.
    Returns the chosen index, or None for Cancel / Escape / close (focus starts on Cancel)."""
    answer: dict[str, int | None] = {"i": None}
    top = tk.Toplevel(parent, background=theme.CREAM)
    top.title(title)
    top.transient(parent)
    top.resizable(False, False)
    f = ttk.Frame(top, padding=theme.px(18))
    f.pack(fill="both", expand=True)
    # A Text, not a Label: it wraps at spaces and breaks a run longer than a line (CJK).
    body = tk.Text(f, wrap="word", width=TEXT_WIDTH_CHARS,
                   height=1, font="TkDefaultFont", background=theme.CREAM,
                   foreground=theme.TEXT, relief="flat", borderwidth=0,
                   highlightthickness=0, cursor="arrow", takefocus=0)  # fmt: skip
    body.insert("1.0", text)
    body.configure(state="disabled")
    body.pack(fill="both", expand=True)
    row = ttk.Frame(f)
    row.pack(fill="x", pady=(theme.px(14), 0))

    def done(value: int | None) -> None:
        answer["i"] = value
        top.destroy()

    for i, (label, variant) in enumerate(choices):
        btn = RoundButton(row, label, lambda i=i: done(i), variant, theme.CREAM)
        btn.pack(side="right", padx=(0, theme.px(8)) if i else 0)
    no_btn = RoundButton(row, cancel, lambda: done(None), "soft", theme.CREAM)
    no_btn.pack(side="right", padx=theme.px(8))
    top.bind("<Escape>", lambda _e: done(None))
    top.protocol("WM_DELETE_WINDOW", lambda: done(None))
    top.update()  # lay the text out at its real width before counting wrapped lines
    lines = (body.count("1.0", "end", "displaylines") or (1,))[0]
    body.configure(height=min(MAX_TEXT_LINES, lines))
    if lines > MAX_TEXT_LINES:  # never hide part of what is being approved
        bar = ttk.Scrollbar(f, orient="vertical", command=body.yview)
        body.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y", before=body)
    no_btn.focus_set()
    top.grab_set()
    top.wait_window()
    return answer["i"]
