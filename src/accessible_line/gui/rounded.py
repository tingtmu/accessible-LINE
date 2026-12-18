"""Rounded cards and buttons, self-drawn on a `tk.Canvas` (ttk cannot round corners).

A rounded box is a 9-slice: four anti-aliased corner images (Pillow, drawn 4x and
downscaled, cached) plus flat canvas rectangles for the edges and the middle, so resizing
never redraws an image. Sizes follow the theme's text size; `refresh_all()` redraws every
live widget after `theme.set_size` (plan/007)."""

from __future__ import annotations

import tkinter as tk
import weakref
from collections.abc import Callable
from tkinter import font as tkfont
from tkinter import ttk

from PIL import Image, ImageDraw, ImageTk

from . import theme

_SUPERSAMPLE = 4
_corner_cache: dict[tuple, tuple] = {}
_live: weakref.WeakSet = weakref.WeakSet()

# variant -> (fill, text, hover fill, hover text)
BUTTON_COLORS = {
    "primary": (theme.BLUE, "white", theme.BLUE_DEEP, "white"),
    "soft": (theme.BLUE_SOFT, theme.BLUE_DEEP, theme.BLUE, "white"),
    "accent": (theme.ORANGE, theme.TEXT, theme.ORANGE_DEEP, theme.TEXT),
    "alert": (theme.ERROR, "white", theme.ERROR_DEEP, "white"),
}
DISABLED = (theme.BORDER, theme.MUTED)
FOCUS_RING = theme.BLUE_DEEP


def refresh_all() -> None:
    for widget in list(_live):
        try:
            widget.refresh()
        except tk.TclError:  # destroyed meanwhile
            _live.discard(widget)


def _corners(master: tk.Misc, r: int, fill: str, border: str, bw: int, outer: str) -> tuple:
    """(nw, ne, sw, se) PhotoImages of an r x r corner with a `bw` wide border."""
    master = master.nametowidget(".")  # images belong to the Tk interpreter
    key = (r, fill, border, bw, outer)
    if key not in _corner_cache:
        k = _SUPERSAMPLE
        n = 2 * r * k
        img = Image.new("RGB", (n, n), outer)
        ImageDraw.Draw(img).rounded_rectangle(
            (0, 0, n - 1, n - 1), radius=r * k, fill=fill, outline=border, width=bw * k
        )
        img = img.resize((2 * r, 2 * r), Image.LANCZOS)
        boxes = ((0, 0, r, r), (r, 0, 2 * r, r), (0, r, r, 2 * r), (r, r, 2 * r, 2 * r))
        _corner_cache[key] = tuple(ImageTk.PhotoImage(img.crop(b), master=master) for b in boxes)
    return _corner_cache[key]


def draw_box(canvas: tk.Canvas, w: int, h: int, r: int, fill: str, border: str, bw: int,
             outer: str) -> None:  # fmt: skip
    """Draw a rounded box filling a w x h canvas (tag "box")."""
    canvas.delete("box")
    r = max(1, min(r, w // 2, h // 2))
    nw, ne, sw, se = _corners(canvas, r, fill, border, bw, outer)
    rect = {"outline": "", "tags": "box"}
    canvas.create_rectangle(r, 0, w - r, h, fill=fill, **rect)
    canvas.create_rectangle(0, r, w, h - r, fill=fill, **rect)
    if bw:
        canvas.create_rectangle(r, 0, w - r, bw, fill=border, **rect)
        canvas.create_rectangle(r, h - bw, w - r, h, fill=border, **rect)
        canvas.create_rectangle(0, r, bw, h - r, fill=border, **rect)
        canvas.create_rectangle(w - bw, r, w, h - r, fill=border, **rect)
    for img, x, y, anchor in ((nw, 0, 0, "nw"), (ne, w, 0, "ne"), (sw, 0, h, "sw"),
                              (se, w, h, "se")):  # fmt: skip
        canvas.create_image(x, y, image=img, anchor=anchor, tags="box")
    canvas.tag_lower("box")


class RoundCard(tk.Frame):
    """A white (or orange, `review=True`) rounded card. Put children in `.body`.

    The background canvas is `place`d behind the padded body, so the card's size still
    comes from `pack`/`grid` propagation of the body."""

    def __init__(self, parent: tk.Misc, title: str = "", review: bool = False) -> None:
        super().__init__(parent, background=theme.CREAM, highlightthickness=0, borderwidth=0)
        self.fill = theme.ORANGE_SOFT if review else theme.CARD
        self.border = theme.ORANGE if review else theme.BORDER
        self.canvas = tk.Canvas(self, background=theme.CREAM, highlightthickness=0, borderwidth=0)
        self.canvas.place(x=0, y=0, relwidth=1, relheight=1)
        self.body = ttk.Frame(self, style="Review.TFrame" if review else "Card.TFrame")
        self.body.pack(fill="both", expand=True)
        if title:
            style = "Section.Review.TLabel" if review else "Section.Card.TLabel"
            ttk.Label(self.body, text=title, style=style).pack(anchor="w", pady=(0, 6))
        self.canvas.bind("<Configure>", lambda _e: self._draw())
        _live.add(self)
        self.refresh()

    def refresh(self) -> None:
        pad = theme.px(14)
        self.body.pack_configure(padx=pad, pady=pad)
        self._draw()

    def _draw(self) -> None:
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        if w > 1 and h > 1:
            draw_box(self.canvas, w, h, theme.px(12), self.fill, self.border, 1, theme.CREAM)


class RoundButton(tk.Canvas):
    """A rounded push button: Tab focus, Space / Return activate, hover and disabled."""

    def __init__(self, parent: tk.Misc, text: str, command: Callable[[], None],
                 variant: str = "primary", background: str = theme.CARD) -> None:  # fmt: skip
        super().__init__(parent, background=background, highlightthickness=0, borderwidth=0,
                         takefocus=1, cursor="hand2")  # fmt: skip
        self.text = text
        self.command = command
        self.colors = BUTTON_COLORS[variant]
        self.outer = background
        self.enabled = True
        self.hover = False
        self.focused = False
        self.font = tkfont.nametofont("AlButton")
        for seq, fn in (("<Enter>", lambda _e: self._hover(True)),
                        ("<Leave>", lambda _e: self._hover(False)),
                        ("<ButtonRelease-1>", self._click),
                        ("<KeyPress-space>", lambda _e: self.invoke()),
                        ("<Return>", lambda _e: self.invoke()),
                        ("<FocusIn>", lambda _e: self._focus(True)),
                        ("<FocusOut>", lambda _e: self._focus(False))):  # fmt: skip
            self.bind(seq, fn)
        _live.add(self)
        self.refresh()

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = enabled
        self.configure(takefocus=1 if enabled else 0, cursor="hand2" if enabled else "")
        self._draw()

    def set_text(self, text: str, variant: str | None = None) -> None:
        """Relabel (and optionally recolour) the button; it resizes to the new text."""
        self.text = text
        if variant is not None:
            self.colors = BUTTON_COLORS[variant]
        self.refresh()

    def invoke(self) -> None:
        if self.enabled:
            self.command()

    def refresh(self) -> None:
        w = self.font.measure(self.text) + 2 * theme.px(16)
        h = self.font.metrics("linespace") + 2 * theme.px(7)
        self.configure(width=w, height=h)
        self._draw(w, h)

    def _hover(self, on: bool) -> None:
        self.hover = on
        self._draw()

    def _focus(self, on: bool) -> None:
        self.focused = on
        self._draw()

    def _click(self, event: tk.Event) -> None:
        inside = 0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height()
        if inside:
            self.invoke()

    def _draw(self, w: int | None = None, h: int | None = None) -> None:
        w = w or int(self.cget("width"))
        h = h or int(self.cget("height"))
        fill, fg, hover_fill, hover_fg = self.colors
        if not self.enabled:
            fill, fg = DISABLED
        elif self.hover:
            fill, fg = hover_fill, hover_fg
        focused = self.enabled and self.focused
        border, bw = (FOCUS_RING, theme.px(2)) if focused else (fill, 0)
        draw_box(self, w, h, theme.px(9), fill, border, bw, self.outer)
        self.delete("label")
        self.create_text(w // 2, h // 2, text=self.text, fill=fg, font=self.font, tags="label")
