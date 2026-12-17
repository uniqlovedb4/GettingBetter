"""Colours, fonts and spacing. One place to change the look.

The palette is deliberately narrow: one accent, one warm warning, one error red, and three
greys. Anything that is not in here belongs in a widget's own file.
"""

from __future__ import annotations

from typing import Final

BG: Final = "#0B0D12"
SURFACE: Final = "#12151D"
SURFACE_ALT: Final = "#171B25"
BORDER: Final = "#232836"
TEXT: Final = "#E7EAF2"
TEXT_DIM: Final = "#8A92A6"
ACCENT: Final = "#6C8CFF"
ACCENT_HOVER: Final = "#7F9BFF"
OK: Final = "#3FCF8E"
WARN: Final = "#E8B24A"
ERR: Final = "#FF6B6B"
PILL: Final = "#1D2433"

LOG_COLOURS: Final = {
    "info": TEXT_DIM,
    "ok": OK,
    "warn": WARN,
    "err": ERR,
    "step": ACCENT,
}

FONT_FAMILY: Final = "Segoe UI"
FONT_MONO: Final = "Consolas"

FADE_MS: Final = 260
PUMP_MS: Final = 40
SIDEBAR_WIDTH: Final = 220
WINDOW_SIZE: Final = (1000, 700)
WINDOW_MIN: Final = (900, 620)
PAD: Final = 18
GAP: Final = 10
RADIUS: Final = 10

__all__ = [
    "ACCENT",
    "ACCENT_HOVER",
    "BG",
    "BORDER",
    "ERR",
    "FADE_MS",
    "FONT_FAMILY",
    "FONT_MONO",
    "GAP",
    "LOG_COLOURS",
    "OK",
    "PAD",
    "PILL",
    "PUMP_MS",
    "RADIUS",
    "SIDEBAR_WIDTH",
    "SURFACE",
    "SURFACE_ALT",
    "TEXT",
    "TEXT_DIM",
    "WARN",
    "WINDOW_MIN",
    "WINDOW_SIZE",
]
