"""Colour-tagged activity log.

The textbox is a plain ``CTkTextbox`` with Tk tags. Lines are capped at
:data:`mimic_gui.state.MAX_LOG_LINES` so a long message copy cannot grow the process without
bound. Everything here must be called from the UI thread.
"""

from __future__ import annotations

import time
from typing import Any

import customtkinter as ctk

from ..palette import BORDER, FONT_MONO, LOG_COLOURS, RADIUS, SURFACE, TEXT_DIM
from ..state import MAX_LOG_LINES
from .widgets import GhostButton, font


class LogView(ctk.CTkFrame):
    def __init__(self, parent: Any, *, height: int = 168) -> None:
        super().__init__(parent, fg_color="transparent")
        self.grid_columnconfigure(0, weight=1)
        bar = ctk.CTkFrame(self, fg_color="transparent", height=24)
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        ctk.CTkLabel(
            bar,
            text="Activity",
            font=font(11, weight="bold"),
            text_color=TEXT_DIM,
            anchor="w",
        ).pack(side="left")
        GhostButton(bar, "Clear", self.clear, width=64, height=24).pack(side="right")

        self._box = ctk.CTkTextbox(
            self,
            height=height,
            fg_color=SURFACE,
            text_color=TEXT_DIM,
            border_color=BORDER,
            border_width=1,
            corner_radius=RADIUS,
            font=ctk.CTkFont(family=FONT_MONO, size=11),
            wrap="word",
            activate_scrollbars=True,
        )
        self._box.grid(row=1, column=0, sticky="nsew")
        self.grid_rowconfigure(1, weight=1)
        self._configure_tags()
        self._box.configure(state="disabled")

    # -- tags --------------------------------------------------------------

    def _configure_tags(self) -> None:
        self._box.tag_config("dim", foreground=TEXT_DIM)
        for level, colour in LOG_COLOURS.items():
            self._box.tag_config(level, foreground=colour)

    # -- public ------------------------------------------------------------

    def append(self, level: str, text: str) -> None:
        tag = level if level in LOG_COLOURS else "info"
        stamp = time.strftime("%H:%M:%S")
        self._box.configure(state="normal")
        self._box.insert("end", f"{stamp}  ", "dim")
        self._box.insert("end", f"{text.rstrip()}\n", tag)
        self._trim()
        self._box.configure(state="disabled")
        self._box.see("end")

    def clear(self) -> None:
        self._box.configure(state="normal")
        self._box.delete("1.0", "end")
        self._box.configure(state="disabled")

    # -- internals ---------------------------------------------------------

    def _trim(self) -> None:
        lines = int(self._box.index("end-1c").split(".")[0])
        if lines > MAX_LOG_LINES:
            self._box.delete("1.0", f"{lines - MAX_LOG_LINES + 1}.0")


__all__ = ["LogView"]
