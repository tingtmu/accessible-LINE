"""A soft pastel look matching the icon (blue, white, orange on cream). ttk `clam` is the
built-in theme that honours colours on Windows.

Text size (plan/007): every style points at a Tk named font, so `set_size` re-renders all
open windows at once; it also rescales the Treeview row height and paddings. Rounded
widgets (`rounded.py`) read `px()` and are redrawn by `rounded.refresh_all()`."""

from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

from .strings import ui_is_chinese

_images: list[object] = []  # Tk images and fonts must stay referenced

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
ERROR_DEEP = "#A94E43"
OK = "#5C9C77"

# Base font size in points per level; "medium" is the 1.0 look.
SIZES: dict[str, int] = {"small": 9, "medium": 10, "large": 12, "xlarge": 14}
DEFAULT_SIZE = "medium"
# Named font -> (size at "medium", bold)
_FONTS: dict[str, tuple[int, bool]] = {
    "TkDefaultFont": (10, False),
    "TkTextFont": (10, False),
    "TkMenuFont": (10, False),
    "TkHeadingFont": (10, False),
    "AlTitle": (15, True),
    "AlSection": (11, True),
    "AlHeading": (9, True),
    "AlButton": (10, True),
}
_state = {"size": DEFAULT_SIZE}


def family() -> str:
    return "Microsoft JhengHei UI" if ui_is_chinese() else "Segoe UI"


def scale() -> float:
    return SIZES[_state["size"]] / SIZES[DEFAULT_SIZE]


def px(n: float) -> int:
    """A medium-size pixel distance at the current text size."""
    return max(1, round(n * scale()))


def size() -> str:
    return _state["size"]


def apply(root: tk.Misc, level: str = DEFAULT_SIZE) -> None:
    fam = family()
    for name, (base, bold) in _FONTS.items():
        weight = "bold" if bold else "normal"
        if name.startswith("Tk"):
            tkfont.nametofont(name).configure(family=fam, size=base, weight=weight)
        else:
            # Keep a reference: a Font object deletes its named font when collected.
            _images.append(tkfont.Font(root, name=name, family=fam, size=base, weight=weight))
    root.option_add("*TCombobox*Listbox.font", "TkDefaultFont")
    root.option_add("*TCombobox*Listbox.background", CARD)
    root.option_add("*TCombobox*Listbox.selectBackground", BLUE_SOFT)
    root.option_add("*TCombobox*Listbox.selectForeground", TEXT)
    s = ttk.Style(root)
    s.theme_use("clam")
    s.configure(".", background=CREAM, foreground=TEXT, bordercolor=BORDER, focuscolor=BLUE)
    s.configure("TFrame", background=CREAM)
    s.configure("Card.TFrame", background=CARD)
    s.configure("Review.TFrame", background=ORANGE_SOFT)
    s.configure("TLabel", background=CREAM, foreground=TEXT)
    s.configure("Card.TLabel", background=CARD)
    s.configure("Muted.Card.TLabel", background=CARD, foreground=MUTED)
    s.configure("Title.TLabel", font="AlTitle", foreground=BLUE_DEEP)
    s.configure("Subtitle.TLabel", foreground=MUTED)
    s.configure("Status.TLabel", foreground=MUTED)
    s.configure("Section.Card.TLabel", background=CARD, foreground=BLUE_DEEP, font="AlSection")
    s.configure("Section.Review.TLabel", background=ORANGE_SOFT, foreground=ORANGE_DEEP,
                font="AlSection")  # fmt: skip
    s.configure("Review.TLabel", background=ORANGE_SOFT)
    s.configure("TCheckbutton", background=CARD, foreground=TEXT)
    s.map("TCheckbutton", background=[("active", CARD)])
    s.configure("Header.TCheckbutton", background=CREAM)
    s.map("Header.TCheckbutton", background=[("active", CREAM)])
    s.configure("TEntry", fieldbackground=CARD, bordercolor=BORDER, lightcolor=BORDER,
                darkcolor=BORDER)  # fmt: skip
    s.map("TEntry", bordercolor=[("focus", BLUE)], lightcolor=[("focus", BLUE)])
    s.configure("TCombobox", fieldbackground=CARD, background=CARD, foreground=TEXT,
                bordercolor=BORDER, lightcolor=BORDER, darkcolor=BORDER, arrowcolor=MUTED)  # fmt: skip
    s.map("TCombobox", fieldbackground=[("readonly", CARD)], background=[("active", BLUE_SOFT)],
          selectbackground=[("readonly", CARD)], selectforeground=[("readonly", TEXT)],
          bordercolor=[("focus", BLUE)], lightcolor=[("focus", BLUE)])  # fmt: skip
    s.configure("Treeview", background=CARD, fieldbackground=CARD, foreground=TEXT,
                bordercolor=BORDER)  # fmt: skip
    s.map("Treeview", background=[("selected", BLUE_SOFT)], foreground=[("selected", TEXT)])
    s.configure("Treeview.Heading", background=CREAM, foreground=MUTED, bordercolor=BORDER,
                relief="flat", font="AlHeading")  # fmt: skip
    s.configure("TScrollbar", background=BORDER, troughcolor=CARD, bordercolor=CARD,
                arrowcolor=MUTED)  # fmt: skip
    set_size(root, level)


def set_size(root: tk.Misc, level: str) -> None:
    """Switch the text size of every open window (named fonts + size-bound style values)."""
    if level not in SIZES:
        level = DEFAULT_SIZE
    _state["size"] = level
    k = scale()
    for name, (base, _bold) in _FONTS.items():
        tkfont.nametofont(name).configure(size=round(base * k))
    s = ttk.Style(root)
    linespace = tkfont.nametofont("TkDefaultFont").metrics("linespace")
    s.configure("Treeview", rowheight=linespace + px(10))
    s.configure("TEntry", padding=px(4))
    s.configure("TCombobox", padding=px(3))
    s.configure("TCheckbutton", padding=(px(2), px(3)))
    _checkbox(root, s, level)


def style_listbox(lb: tk.Listbox, background: str = CARD) -> None:
    lb.configure(background=background, foreground=TEXT, selectbackground=BLUE_SOFT,
                 selectforeground=TEXT, relief="flat", highlightthickness=0,
                 borderwidth=0, activestyle="none")  # fmt: skip


def _checkbox(root: tk.Misc, s: ttk.Style, level: str) -> None:
    """clam draws a selected box as a cross, which reads as "off": draw our own tick, one
    element per text size (a ttk element cannot be changed once created)."""
    element = f"Pastel{level}.indicator"
    if element not in s.element_names():
        s.element_create(element, "image", *_tick_images(root), padding=(0, 0, px(8), 0))
    s.layout("TCheckbutton", [("Checkbutton.padding", {"sticky": "nswe", "children": [
        (element, {"side": "left", "sticky": ""}),
        ("Checkbutton.focus", {"side": "left", "sticky": "w", "children": [
            ("Checkbutton.label", {"sticky": "nswe"})]})]})])  # fmt: skip


def _tick_images(root: tk.Misc) -> tuple:
    from PIL import Image, ImageDraw, ImageTk

    size = round(16 * scale() * root.winfo_fpixels("1i") / 96)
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
    return off, ("selected", on)
