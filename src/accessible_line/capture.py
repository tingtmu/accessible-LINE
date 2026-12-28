"""Capture LINE's own window and cut out one message row, in memory only (plan/030).

Nothing here writes a file or logs. The full window image is dropped as soon as the row is cut out.
"""

from __future__ import annotations

import io
from dataclasses import dataclass, field

from PIL import Image

from .errors import LineError

Rect = tuple[int, int, int, int]  # screen (left, top, right, bottom)
ROUND_PX = 2  # UIA rects can lie 1 px outside the window at a display scale of 150 % (live)


@dataclass(frozen=True)
class Shot:
    """The visible part of one row. `png` stays out of `repr`, so no traceback or log shows it."""

    png: bytes = field(repr=False)
    width: int
    height: int


def grab(hwnd: int) -> Image.Image:
    """The window's client area, also while it is covered or behind other windows
    (research/mcp-image-results.md). Posts nothing to it and does not activate it."""
    from PIL import ImageGrab

    return ImageGrab.grab(window=hwnd)


def cut(image: Image.Image, client: Rect, area: Rect, row: Rect) -> Shot | None:
    """`row` cut to `area` (the message list), out of an image of the `client` area.
    None: nothing visible, or one single colour (not painted)."""
    size = (client[2] - client[0], client[3] - client[1])
    inside = (
        client[0] - ROUND_PX <= area[0] and client[1] - ROUND_PX <= area[1]
        and area[2] <= client[2] + ROUND_PX and area[3] <= client[3] + ROUND_PX
    )  # fmt: skip
    if image.size != size or not inside:  # e.g. another display scale than expected
        raise LineError("ui_not_recognized")
    left, top = max(row[0], area[0], client[0]), max(row[1], area[1], client[1])
    right, bottom = min(row[2], area[2], client[2]), min(row[3], area[3], client[3])
    if right <= left or bottom <= top:
        return None
    dx, dy = client[0], client[1]
    part = image.crop((left - dx, top - dy, right - dx, bottom - dy)).convert("RGB")
    if part.getcolors(1) is not None:
        return None
    out = io.BytesIO()
    part.save(out, "PNG")
    return Shot(out.getvalue(), part.width, part.height)
