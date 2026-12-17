"""A soft pastel look matching the icon (blue, white, orange on cream). ttk `clam` is the
built-in theme that honours colours on Windows."""

from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

from .strings import ui_is_chinese

_images: list[object] = []  # Tk images must stay referenced

CREAM = "#FBF6EE"
CARD = "#FFFFFF"
BORDER = "#ECE3D6"
TEXT = "#3D3B48"
MUTED = "#8C8697"
BLUE = "#8FB3E8"
BLUE_DEEP = "#5B84C9"
BLUE_SOFT = "#E8F0FC"
ORANGE = "#F5C98B"
ORANGE_DEEP = "#E2A65A"
ORANGE_SOFT = "#FDF1DE"
ERROR = "#C8665A"
OK = "#5C9C77"


def family() -> str:
    return "Microsoft JhengHei UI" if ui_is_chinese() else "Segoe UI"


def apply(root: tk.Misc) -> None:
    fam = family()
    for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
        tkfont.nametofont(name).configure(family=fam, size=10)
    s = ttk.Style(root)
    s.theme_use("clam")
    s.configure(".", background=CREAM, foreground=TEXT, bordercolor=BORDER, focuscolor=BLUE)
    s.configure("TFrame", background=CREAM)
    s.configure("Card.TFrame", background=CARD)
    s.configure("TLabel", background=CREAM, foreground=TEXT)
    s.configure("Card.TLabel", background=CARD)
    s.configure("Muted.Card.TLabel", background=CARD, foreground=MUTED)
    s.configure("Title.TLabel", font=(fam, 15, "bold"), foreground=BLUE_DEEP)
    s.configure("Subtitle.TLabel", foreground=MUTED)
    s.configure("Status.TLabel", foreground=MUTED)
    s.configure("TLabelframe", background=CARD, bordercolor=BORDER, relief="solid",
                borderwidth=1, padding=12)  # fmt: skip
    s.configure("TLabelframe.Label", background=CREAM, foreground=BLUE_DEEP,
                font=(fam, 11, "bold"))  # fmt: skip
    s.configure("Review.TLabelframe", background=ORANGE_SOFT, bordercolor=ORANGE)
    s.configure("Review.TLabelframe.Label", background=CREAM, foreground=ORANGE_DEEP)
    s.configure("Review.TLabel", background=ORANGE_SOFT)
    _checkbox(root, s)
    s.configure("TButton", background=BLUE, foreground="white", bordercolor=BLUE,
                lightcolor=BLUE, darkcolor=BLUE, padding=(14, 6), font=(fam, 10, "bold"))  # fmt: skip
    s.map("TButton",
          background=[("disabled", BORDER), ("active", BLUE_DEEP)],
          bordercolor=[("disabled", BORDER), ("active", BLUE_DEEP)],
          foreground=[("disabled", MUTED)])  # fmt: skip
    s.configure("Soft.TButton", background=BLUE_SOFT, foreground=BLUE_DEEP,
                bordercolor=BLUE_SOFT, lightcolor=BLUE_SOFT, darkcolor=BLUE_SOFT)  # fmt: skip
    s.map("Soft.TButton", background=[("active", BLUE)], foreground=[("active", "white")])
    s.configure("Accent.TButton", background=ORANGE, foreground=TEXT, bordercolor=ORANGE,
                lightcolor=ORANGE, darkcolor=ORANGE)  # fmt: skip
    s.map("Accent.TButton",
          background=[("disabled", BORDER), ("active", ORANGE_DEEP)],
          foreground=[("disabled", MUTED)])  # fmt: skip
    s.configure("TEntry", fieldbackground=CARD, bordercolor=BORDER, lightcolor=BORDER,
                darkcolor=BORDER, padding=4)  # fmt: skip
    s.map("TEntry", bordercolor=[("focus", BLUE)], lightcolor=[("focus", BLUE)])
    s.configure("Treeview", background=CARD, fieldbackground=CARD, foreground=TEXT,
                bordercolor=BORDER, rowheight=28)  # fmt: skip
    s.map("Treeview", background=[("selected", BLUE_SOFT)], foreground=[("selected", TEXT)])
    s.configure("Treeview.Heading", background=CREAM, foreground=MUTED, bordercolor=BORDER,
                relief="flat", font=(fam, 9, "bold"))  # fmt: skip
    s.configure("TScrollbar", background=BORDER, troughcolor=CARD, bordercolor=CARD,
                arrowcolor=MUTED)  # fmt: skip


def style_listbox(lb: tk.Listbox, background: str = CARD) -> None:
    lb.configure(background=background, foreground=TEXT, selectbackground=BLUE_SOFT,
                 selectforeground=TEXT, relief="flat", highlightthickness=0,
                 borderwidth=0, activestyle="none")  # fmt: skip


def _checkbox(root: tk.Misc, s: ttk.Style) -> None:
    """clam draws a selected box as a cross, which reads as "off": draw our own tick."""
    from PIL import Image, ImageDraw, ImageTk

    size = round(16 * root.winfo_fpixels("1i") / 96)
    k = 4  # draw large, then downscale for smooth edges

    def draw(on: bool) -> ImageTk.PhotoImage:
        n = size * k
        img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        fill, line = (BLUE_DEEP, BLUE_DEEP) if on else (CARD, "#C9C1B5")
        d.rounded_rectangle((k, k, n - k, n - k), radius=n // 5, fill=fill, outline=line,
                            width=max(k, n // 12))  # fmt: skip
        if on:
            pts = [(n * 0.26, n * 0.52), (n * 0.43, n * 0.69), (n * 0.75, n * 0.33)]
            d.line(pts, fill="white", width=n // 9, joint="curve")
        photo = ImageTk.PhotoImage(img.resize((size, size), Image.LANCZOS), master=root)
        _images.append(photo)
        return photo

    off, on = draw(False), draw(True)
    s.element_create("Pastel.indicator", "image", off, ("selected", on), padding=(0, 0, 8, 0))
    s.layout("TCheckbutton", [("Checkbutton.padding", {"sticky": "nswe", "children": [
        ("Pastel.indicator", {"side": "left", "sticky": ""}),
        ("Checkbutton.focus", {"side": "left", "sticky": "w", "children": [
            ("Checkbutton.label", {"sticky": "nswe"})]})]})])  # fmt: skip
    s.configure("TCheckbutton", background=CARD, foreground=TEXT, padding=(2, 3))
    s.map("TCheckbutton", background=[("active", CARD)])
