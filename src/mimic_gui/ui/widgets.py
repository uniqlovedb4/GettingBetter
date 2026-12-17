"""Small shared pieces: cards, buttons, headers, the confirm dialog.

Every colour comes from :mod:`mimic_gui.palette`. Nothing here owns state; the views do.
"""

from __future__ import annotations

import contextlib
from collections.abc import Callable
from typing import Any

import customtkinter as ctk

from ..palette import (
    ACCENT,
    ACCENT_HOVER,
    BG,
    BORDER,
    ERR,
    FONT_FAMILY,
    GAP,
    OK,
    PAD,
    RADIUS,
    SURFACE,
    SURFACE_ALT,
    TEXT,
    TEXT_DIM,
    WARN,
)

TITLE_SIZE = 22
SUBTITLE_SIZE = 12
BODY_SIZE = 12
SMALL_SIZE = 11


def font(size: int = BODY_SIZE, *, weight: str = "normal", mono: bool = False) -> ctk.CTkFont:
    family = "Consolas" if mono else FONT_FAMILY
    return ctk.CTkFont(family=family, size=size, weight=weight)


class Card(ctk.CTkFrame):
    """A bordered surface. The only container the views use for grouped content."""

    def __init__(self, parent: Any, **kwargs: Any) -> None:
        kwargs.setdefault("fg_color", SURFACE)
        kwargs.setdefault("border_color", BORDER)
        kwargs.setdefault("border_width", 1)
        kwargs.setdefault("corner_radius", RADIUS)
        super().__init__(parent, **kwargs)


class PrimaryButton(ctk.CTkButton):
    def __init__(
        self, parent: Any, text: str, command: Callable[[], None] | None = None, **kwargs: Any
    ) -> None:
        kwargs.setdefault("fg_color", ACCENT)
        kwargs.setdefault("hover_color", ACCENT_HOVER)
        kwargs.setdefault("text_color", BG)
        kwargs.setdefault("corner_radius", 8)
        kwargs.setdefault("height", 38)
        kwargs.setdefault("font", font(BODY_SIZE, weight="bold"))
        super().__init__(parent, text=text, command=command, **kwargs)


class GhostButton(ctk.CTkButton):
    def __init__(
        self, parent: Any, text: str, command: Callable[[], None] | None = None, **kwargs: Any
    ) -> None:
        kwargs.setdefault("fg_color", "transparent")
        kwargs.setdefault("hover_color", SURFACE_ALT)
        kwargs.setdefault("text_color", TEXT)
        kwargs.setdefault("border_color", BORDER)
        kwargs.setdefault("border_width", 1)
        kwargs.setdefault("corner_radius", 8)
        kwargs.setdefault("height", 34)
        kwargs.setdefault("font", font(BODY_SIZE))
        super().__init__(parent, text=text, command=command, **kwargs)


class Header(ctk.CTkFrame):
    """Step title, one-line subtitle, and an optional right-hand slot."""

    def __init__(self, parent: Any, title: str, subtitle: str) -> None:
        super().__init__(parent, fg_color="transparent")
        self.grid_columnconfigure(0, weight=1)
        self._title = ctk.CTkLabel(
            self,
            text=title,
            font=font(TITLE_SIZE, weight="bold"),
            text_color=TEXT,
            anchor="w",
        )
        self._title.grid(row=0, column=0, sticky="w")
        self._subtitle = ctk.CTkLabel(
            self,
            text=subtitle,
            font=font(SUBTITLE_SIZE),
            text_color=TEXT_DIM,
            anchor="w",
            justify="left",
        )
        self._subtitle.grid(row=1, column=0, sticky="w", pady=(2, 0))
        self.slot = ctk.CTkFrame(self, fg_color="transparent")
        self.slot.grid(row=0, column=1, rowspan=2, sticky="e")

    def set_subtitle(self, text: str) -> None:
        self._subtitle.configure(text=text)


class StatusLine(ctk.CTkLabel):
    """One line of feedback under a field. Empty text keeps its row height stable."""

    def __init__(self, parent: Any, **kwargs: Any) -> None:
        kwargs.setdefault("text", "")
        kwargs.setdefault("font", font(SMALL_SIZE))
        kwargs.setdefault("anchor", "w")
        kwargs.setdefault("justify", "left")
        kwargs.setdefault("text_color", TEXT_DIM)
        kwargs.setdefault("wraplength", 620)
        super().__init__(parent, **kwargs)

    def info(self, text: str) -> None:
        self.configure(text=text, text_color=TEXT_DIM)

    def good(self, text: str) -> None:
        self.configure(text=text, text_color=OK)

    def warn(self, text: str) -> None:
        self.configure(text=text, text_color=WARN)

    def bad(self, text: str) -> None:
        self.configure(text=text, text_color=ERR)


def labelled(parent: Any, text: str) -> ctk.CTkLabel:
    return ctk.CTkLabel(
        parent, text=text, font=font(SMALL_SIZE, weight="bold"), text_color=TEXT_DIM, anchor="w"
    )


def spacer(parent: Any, height: int = GAP) -> ctk.CTkFrame:
    return ctk.CTkFrame(parent, fg_color="transparent", height=height)


class ConfirmDialog(ctk.CTkToplevel):
    """Modal yes/no. Replaces ``input()``: the run cannot start by accident."""

    def __init__(self, parent: Any, *, title: str, message: str, confirm_text: str) -> None:
        super().__init__(parent, fg_color=BG)
        self.result = False
        self.title(title)
        self.resizable(False, False)
        self.transient(parent)
        outer = ctk.CTkFrame(self, fg_color=BG)
        outer.pack(fill="both", expand=True, padx=PAD, pady=PAD)
        ctk.CTkLabel(
            outer,
            text=title,
            font=font(16, weight="bold"),
            text_color=TEXT,
            anchor="w",
        ).pack(fill="x")
        ctk.CTkLabel(
            outer,
            text=message,
            font=font(BODY_SIZE),
            text_color=TEXT_DIM,
            justify="left",
            wraplength=380,
            anchor="w",
        ).pack(fill="x", pady=(8, 16))
        row = ctk.CTkFrame(outer, fg_color="transparent")
        row.pack(fill="x")
        GhostButton(row, "Cancel", self._cancel, width=110).pack(side="left")
        PrimaryButton(row, confirm_text, self._accept, width=150).pack(side="right")
        self.protocol("WM_DELETE_WINDOW", self._cancel)
        self.bind("<Escape>", lambda _event: self._cancel())
        self.bind("<Return>", lambda _event: self._accept())
        self.update_idletasks()
        self._centre(parent)
        with contextlib.suppress(Exception):
            self.grab_set()
        self.after(60, self._focus)

    def _centre(self, parent: Any) -> None:
        try:
            width = max(420, self.winfo_reqwidth())
            height = max(200, self.winfo_reqheight())
            x = parent.winfo_rootx() + (parent.winfo_width() - width) // 2
            y = parent.winfo_rooty() + (parent.winfo_height() - height) // 3
            self.geometry(f"{width}x{height}+{max(0, x)}+{max(0, y)}")
        except Exception:
            pass

    def _focus(self) -> None:
        with contextlib.suppress(Exception):
            self.focus_force()

    def _accept(self) -> None:
        self.result = True
        self.destroy()

    def _cancel(self) -> None:
        self.result = False
        self.destroy()


def ask_confirm(parent: Any, *, title: str, message: str, confirm_text: str = "Continue") -> bool:
    """Blocking modal. Returns ``True`` only when the confirm button was pressed."""
    dialog = ConfirmDialog(parent, title=title, message=message, confirm_text=confirm_text)
    parent.wait_window(dialog)
    return bool(dialog.result)


def result_card(parent: Any, *, kind: str, title: str, lines: list[str]) -> ctk.CTkFrame:
    """Summary / error / cancelled card. ``kind`` picks the accent colour."""
    colour = {"ok": OK, "warn": WARN, "err": ERR}.get(kind, ACCENT)
    card = ctk.CTkFrame(
        parent, fg_color=SURFACE_ALT, border_color=colour, border_width=1, corner_radius=RADIUS
    )
    ctk.CTkLabel(
        card, text=title, font=font(14, weight="bold"), text_color=colour, anchor="w"
    ).pack(fill="x", padx=PAD, pady=(12, 4))
    for line in lines:
        ctk.CTkLabel(
            card,
            text=line,
            font=font(BODY_SIZE),
            text_color=TEXT,
            anchor="w",
            justify="left",
            wraplength=560,
        ).pack(fill="x", padx=PAD, pady=(0, 2))
    ctk.CTkFrame(card, fg_color="transparent", height=8).pack()
    return card


__all__ = [
    "Card",
    "ConfirmDialog",
    "GhostButton",
    "Header",
    "PrimaryButton",
    "StatusLine",
    "ask_confirm",
    "font",
    "labelled",
    "result_card",
    "spacer",
]
