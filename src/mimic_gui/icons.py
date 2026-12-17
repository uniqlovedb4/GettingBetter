"""Sidebar glyphs, drawn with Pillow so the build ships no image files.

Each icon is drawn at 4x and downsampled, which is cheaper than shipping four PNG sets and
keeps the exe to one binary. Colour is baked in, so the active/inactive states use two
cached images.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Final

from PIL import Image, ImageDraw

from .palette import TEXT, TEXT_DIM

_SIZE: Final = 22
_SCALE: Final = 4


def _canvas(size: int) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    return image, ImageDraw.Draw(image)


def _key(colour: str) -> Image.Image:
    n = _SIZE * _SCALE
    image, draw = _canvas(n)
    w = max(1, n // 12)
    draw.ellipse((n * 0.08, n * 0.42, n * 0.42, n * 0.66), outline=colour, width=w)
    draw.line((n * 0.40, n * 0.54, n * 0.88, n * 0.54), fill=colour, width=w)
    draw.line((n * 0.74, n * 0.54, n * 0.74, n * 0.72), fill=colour, width=w)
    draw.line((n * 0.88, n * 0.54, n * 0.88, n * 0.66), fill=colour, width=w)
    return image


def _server(colour: str) -> Image.Image:
    n = _SIZE * _SCALE
    image, draw = _canvas(n)
    w = max(1, n // 12)
    draw.rounded_rectangle(
        (n * 0.10, n * 0.10, n * 0.90, n * 0.90), radius=n * 0.18, outline=colour, width=w
    )
    draw.line((n * 0.34, n * 0.10, n * 0.34, n * 0.90), fill=colour, width=w)
    draw.line((n * 0.34, n * 0.36, n * 0.90, n * 0.36), fill=colour, width=w)
    return image


def _sliders(colour: str) -> Image.Image:
    n = _SIZE * _SCALE
    image, draw = _canvas(n)
    w = max(1, n // 12)
    for fraction in (0.24, 0.50, 0.76):
        y = n * fraction
        draw.line((n * 0.10, y, n * 0.90, y), fill=colour, width=w)
    for x_fraction, y_fraction in ((0.34, 0.24), (0.66, 0.50), (0.42, 0.76)):
        x, y = n * x_fraction, n * y_fraction
        draw.ellipse((x - n * 0.09, y - n * 0.09, x + n * 0.09, y + n * 0.09), fill=colour)
    return image


def _play(colour: str) -> Image.Image:
    n = _SIZE * _SCALE
    image, draw = _canvas(n)
    w = max(1, n // 12)
    draw.ellipse((n * 0.08, n * 0.08, n * 0.92, n * 0.92), outline=colour, width=w)
    draw.polygon(
        ((n * 0.40, n * 0.31), (n * 0.40, n * 0.69), (n * 0.72, n * 0.50)),
        fill=colour,
    )
    return image


_DRAWERS = {"key": _key, "server": _server, "sliders": _sliders, "play": _play}


@lru_cache(maxsize=16)
def icon_image(name: str, *, active: bool) -> Image.Image:
    """A 22 px RGBA glyph. Unknown names fall back to the play glyph."""
    colour = TEXT if active else TEXT_DIM
    drawer = _DRAWERS.get(name, _play)
    big = drawer(colour)
    return big.resize((_SIZE, _SIZE), Image.Resampling.LANCZOS)


__all__ = ["icon_image"]
