"""Draw the application icon and write a multi-size Windows ``.ico``.

Run from the repository root::

    python packaging/make_icon.py

The icon is drawn at 1024 px and downsampled with LANCZOS for every size Windows
asks for. Downsampling once from a big master beats drawing each size by hand:
the 16 px entry stays legible because the shape is two rectangles and a gap, not
a monogram.

Only Pillow is used, so this runs anywhere the app runs.
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw

MASTER = 1024
SIZES = (16, 24, 32, 48, 64, 128, 256)

BACKGROUND = (18, 21, 29, 255)  # palette surface
ACCENT = (108, 140, 255, 255)  # palette accent
ACCENT_DIM = (63, 84, 163, 255)  # the copy sitting behind the original
EDGE = (35, 40, 54, 255)  # palette border


def draw_master() -> Image.Image:
    """Two offset panels: the thing being copied, and the copy in front of it."""
    image = Image.new("RGBA", (MASTER, MASTER), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    margin = MASTER // 12
    draw.rounded_rectangle(
        (margin, margin, MASTER - margin, MASTER - margin),
        radius=MASTER // 5,
        fill=BACKGROUND,
        outline=EDGE,
        width=MASTER // 64,
    )

    # Back panel, offset up and left, dimmed so it reads as "behind".
    back = MASTER * 0.17
    back_size = MASTER * 0.44
    draw.rounded_rectangle(
        (back, back, back + back_size, back + back_size),
        radius=MASTER // 14,
        fill=ACCENT_DIM,
    )

    # Front panel, offset down and right, full accent, with a dark seam that
    # keeps the two shapes apart at small sizes.
    front = MASTER * 0.30
    front_size = MASTER * 0.50
    seam = MASTER // 48
    draw.rounded_rectangle(
        (front - seam, front - seam, front + front_size + seam, front + front_size + seam),
        radius=MASTER // 12,
        fill=BACKGROUND,
    )
    draw.rounded_rectangle(
        (front, front, front + front_size, front + front_size),
        radius=MASTER // 14,
        fill=ACCENT,
    )

    # Three slots in the front panel: the content that gets carried across.
    slot_x0 = front + front_size * 0.20
    slot_x1 = front + front_size * 0.80
    slot_h = front_size * 0.10
    for index in range(3):
        top = front + front_size * (0.26 + index * 0.22)
        draw.rounded_rectangle(
            (slot_x0, top, slot_x1, top + slot_h),
            radius=slot_h / 2,
            fill=BACKGROUND,
        )

    return image


def build_icon(target: Path) -> Path:
    master = draw_master()
    target.parent.mkdir(parents=True, exist_ok=True)
    # Pillow writes every requested size from the master it is handed; passing the
    # largest frame as the source is what keeps the small frames clean.
    master.save(target, format="ICO", sizes=[(size, size) for size in SIZES])
    return target


def main(argv: list[str]) -> int:
    out = Path(argv[1]) if len(argv) > 1 else Path(__file__).with_name("mimic.ico")
    icon = build_icon(out)
    print(f"wrote {icon} ({', '.join(str(size) for size in SIZES)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
