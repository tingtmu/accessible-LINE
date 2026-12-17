"""A Tk yes/no dialog that follows the app's text size and theme (the native message box
does not). Focus starts on "no": a stray Enter never approves."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from . import theme
from .rounded import RoundButton

TEXT_WIDTH_CHARS = 68
MAX_TEXT_LINES = 22


def ask_yes_no(parent: tk.Misc, title: str, text: str, yes: str, no: str) -> bool:
    answer = {"yes": False}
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

    def done(value: bool) -> None:
        answer["yes"] = value
        top.destroy()

    RoundButton(row, yes, lambda: done(True), "accent", theme.CREAM).pack(side="right")
    no_btn = RoundButton(row, no, lambda: done(False), "soft", theme.CREAM)
    no_btn.pack(side="right", padx=theme.px(8))
    top.bind("<Escape>", lambda _e: done(False))
    top.protocol("WM_DELETE_WINDOW", lambda: done(False))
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
    return answer["yes"]
