"""The app icon, drawn at runtime (no asset files to package): a blue rounded square with a
white speech bubble and a small shield. Deliberately not LINE's green or logo."""

from __future__ import annotations

from PIL import Image, ImageDraw

BLUE = (47, 111, 222, 255)
WHITE = (255, 255, 255, 255)
AMBER = (245, 166, 35, 255)


def image(size: int = 64) -> Image.Image:
    s = size / 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((2 * s, 2 * s, 62 * s, 62 * s), radius=14 * s, fill=BLUE)
    d.ellipse((11 * s, 13 * s, 53 * s, 43 * s), fill=WHITE)
    d.polygon([(20 * s, 38 * s), (16 * s, 52 * s), (31 * s, 41 * s)], fill=WHITE)
    # shield: the allowlist
    d.polygon(
        [(32 * s, 19 * s), (42 * s, 22 * s), (41 * s, 31 * s), (32 * s, 37 * s),
         (23 * s, 31 * s), (22 * s, 22 * s)],
        fill=AMBER,
    )  # fmt: skip
    return img
