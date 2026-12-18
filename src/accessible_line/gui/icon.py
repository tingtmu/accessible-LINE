"""The app icon, drawn at runtime (the shortcuts use the packaged `app.ico` made from it by
`scripts/make_icon.py`): a blue rounded square with a white speech bubble and a small
shield. Deliberately not LINE's green or logo.

Drawn 4x and downscaled (plan/007), so the curves stay smooth at 16-64 px."""

from __future__ import annotations

from PIL import Image, ImageDraw, ImageFont

BLUE = (47, 111, 222, 255)
WHITE = (255, 255, 255, 255)
AMBER = (245, 166, 35, 255)
RED = (220, 38, 38, 255)
_SUPERSAMPLE = 4
_STEPS = 16  # points per Bezier segment

Point = tuple[float, float]

# Right half of the shield in 64-unit coordinates, as cubic Bezier segments from the top
# centre to the tip: a gentle crest, rounded shoulder, near-straight side, curved point.
_SHIELD_RIGHT: list[tuple[Point, Point, Point, Point]] = [
    ((32.0, 18.5), (35.5, 18.5), (38.5, 20.0), (41.2, 21.4)),
    ((41.2, 21.4), (41.9, 21.8), (42.0, 22.4), (42.0, 23.2)),
    ((42.0, 23.2), (42.0, 26.5), (41.6, 29.5), (40.6, 31.6)),
    ((40.6, 31.6), (39.0, 34.8), (35.8, 37.0), (32.0, 38.6)),
]


def _bezier(p0: Point, p1: Point, p2: Point, p3: Point) -> list[Point]:
    out = []
    for i in range(_STEPS + 1):
        t = i / _STEPS
        u = 1 - t
        out.append(
            (
                u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0],
                u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1],
            )
        )
    return out


def shield_outline() -> list[Point]:
    """Closed, left-right symmetric outline (64-unit coordinates)."""
    right: list[Point] = []
    for seg in _SHIELD_RIGHT:
        right.extend(_bezier(*seg)[1:] if right else _bezier(*seg))
    left = [(64 - x, y) for x, y in reversed(right[1:-1])]
    return right + left


def image(size: int = 64, badge: int = 0) -> Image.Image:
    """The icon. While `badge` > 0 things wait for the user (plan/011), the whole icon becomes
    a red square with the count in large white type ("9+" above 9): a corner dot is
    unreadable at tray size (16-24 px). The tooltip has the exact count."""
    n = size * _SUPERSAMPLE
    s = n / 64
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if badge > 0:
        _draw_count(d, s, badge)
        return img.resize((size, size), Image.LANCZOS)
    d.rounded_rectangle((2 * s, 2 * s, 62 * s, 62 * s), radius=14 * s, fill=BLUE)
    d.ellipse((11 * s, 13 * s, 53 * s, 43 * s), fill=WHITE)
    d.polygon([(20 * s, 38 * s), (16 * s, 52 * s), (31 * s, 41 * s)], fill=WHITE)
    # shield: the allowlist
    d.polygon([(x * s, y * s) for x, y in shield_outline()], fill=AMBER)
    return img.resize((size, size), Image.LANCZOS)


def _draw_count(d: ImageDraw.ImageDraw, s: float, count: int) -> None:
    d.rounded_rectangle((2 * s, 2 * s, 62 * s, 62 * s), radius=14 * s, fill=RED)
    text = str(count) if count <= 9 else "9+"
    # Embedded TrueType font (FreeType); without FreeType Pillow ignores `size`. A stroke in
    # the text colour makes the strokes thick enough to survive downscaling to 16 px.
    font = ImageFont.load_default(size=(54 if len(text) == 1 else 38) * s)
    d.text((32 * s, 33 * s), text, fill=WHITE, font=font, anchor="mm",
           stroke_width=round(2.5 * s), stroke_fill=WHITE)  # fmt: skip
