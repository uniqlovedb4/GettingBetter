"""The 220 px rail: brand, four steps with a sliding pill, reduce-motion switch."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

import customtkinter as ctk
from PIL import Image

from .. import __version__
from ..anim import slide
from ..icons import icon_image
from ..palette import BORDER, PILL, SIDEBAR_WIDTH, TEXT, TEXT_DIM
from .widgets import font

STEPS: tuple[tuple[str, str], ...] = (
    ("key", "Token"),
    ("server", "Servers"),
    ("sliders", "Options"),
    ("play", "Run"),
)
ROW_H = 46
DISABLED = "#4A5162"


class Sidebar(ctk.CTkFrame):
    def __init__(
        self,
        parent: Any,
        *,
        on_select: Callable[[int], None],
        on_reduce_motion: Callable[[bool], None],
        reduce_motion: bool,
    ) -> None:
        super().__init__(parent, fg_color="#0E1118", width=SIDEBAR_WIDTH, corner_radius=0)
        self.grid_propagate(False)
        self._on_select = on_select
        self._reduce_motion = reduce_motion
        self._active = 0
        self._allowed: tuple[bool, ...] = (True, False, False, False)
        self._images: dict[tuple[str, bool], ctk.CTkImage] = {}
        self._rows: list[tuple[ctk.CTkFrame, ctk.CTkLabel, ctk.CTkLabel]] = []
        self._tween: Any = None

        brand = ctk.CTkFrame(self, fg_color="transparent")
        brand.pack(fill="x", padx=18, pady=(24, 18))
        ctk.CTkLabel(
            brand,
            text="MIMIC",
            font=font(20, weight="bold"),
            text_color=TEXT,
            anchor="w",
        ).pack(fill="x")
        ctk.CTkLabel(
            brand,
            text="discord server cloner",
            font=font(11),
            text_color=TEXT_DIM,
            anchor="w",
        ).pack(fill="x", pady=(2, 0))

        self._rail = ctk.CTkFrame(self, fg_color="transparent", height=ROW_H * len(STEPS))
        self._rail.pack(fill="x", padx=10)
        self._rail.pack_propagate(False)

        # customtkinter refuses width/height on place(): those belong to the
        # constructor, where the widget can size its internal canvas to match.
        self._pill = ctk.CTkFrame(self._rail, fg_color=PILL, corner_radius=9, height=ROW_H - 8)
        self._pill.place(x=0, y=4, relwidth=1.0)

        for index, (icon_name, label) in enumerate(STEPS):
            row = ctk.CTkFrame(self._rail, fg_color="transparent", height=ROW_H)
            row.place(x=0, y=index * ROW_H, relwidth=1.0)
            icon_label = ctk.CTkLabel(
                row, text="", width=22, image=self._image(icon_name, index == 0)
            )
            icon_label.place(x=14, y=12)
            text_label = ctk.CTkLabel(
                row,
                text=label,
                font=font(13, weight="bold" if index == 0 else "normal"),
                text_color=TEXT if index == 0 else TEXT_DIM,
                anchor="w",
            )
            text_label.place(x=46, y=11)
            for widget in (row, icon_label, text_label):
                widget.bind("<Button-1>", lambda _event, i=index: self._on_select(i))
                widget.bind("<Enter>", lambda _event, i=index: self._hover(i, True))
                widget.bind("<Leave>", lambda _event, i=index: self._hover(i, False))
            self._rows.append((row, icon_label, text_label))

        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.pack(side="bottom", fill="x", padx=18, pady=18)
        self._switch_var = ctk.BooleanVar(value=reduce_motion)
        ctk.CTkSwitch(
            footer,
            text="Reduce motion",
            variable=self._switch_var,
            command=self._toggle_reduce_motion,
            font=font(12),
            text_color=TEXT_DIM,
            fg_color=BORDER,
            progress_color=PILL,
            button_color=TEXT_DIM,
            button_hover_color=TEXT,
            width=36,
        ).pack(anchor="w")
        ctk.CTkLabel(
            footer,
            text=f"Mimic {__version__}",
            font=font(10),
            text_color=DISABLED,
            anchor="w",
        ).pack(anchor="w", pady=(10, 0))

    # -- rendering ---------------------------------------------------------

    def _image(self, name: str, active: bool) -> ctk.CTkImage:
        key = (name, active)
        cached = self._images.get(key)
        if cached is not None:
            return cached
        source: Image.Image = icon_image(name, active=active)
        image = ctk.CTkImage(light_image=source, dark_image=source, size=(22, 22))
        self._images[key] = image
        return image

    def _hover(self, index: int, entering: bool) -> None:
        if index == self._active:
            return
        _row, _icon, text_label = self._rows[index]
        if not self._allowed[index]:
            return
        text_label.configure(text_color=TEXT if entering else TEXT_DIM)

    def set_step(self, index: int, *, animate: bool = True) -> None:
        self._active = index
        for position, (_row, icon_label, text_label) in enumerate(self._rows):
            name = STEPS[position][0]
            active = position == index
            icon_label.configure(image=self._image(name, active))
            colour = TEXT if active else (TEXT_DIM if self._allowed[position] else DISABLED)
            text_label.configure(
                text_color=colour,
                font=font(13, weight="bold" if active else "normal"),
            )
        target = index * ROW_H + 4
        if self._tween is not None:
            self._tween.cancel()
            self._tween = None
        if not animate or self._reduce_motion:
            self._pill.place_configure(y=target)
            return
        self._tween = slide(
            self._pill,
            place=lambda y: self._pill.place_configure(y=y),
            start=int(self._pill.winfo_y() or 4),
            end=target,
            duration_ms=180,
            reduce_motion=False,
        )

    def set_allowed(self, allowed: Sequence[bool]) -> None:
        self._allowed = tuple(allowed)
        self.set_step(self._active, animate=False)

    def set_reduce_motion(self, value: bool) -> None:
        self._reduce_motion = value
        self._switch_var.set(value)

    def _toggle_reduce_motion(self) -> None:
        self._reduce_motion = bool(self._switch_var.get())
        self._on_reduce_motion(self._reduce_motion)


__all__ = ["STEPS", "Sidebar"]
