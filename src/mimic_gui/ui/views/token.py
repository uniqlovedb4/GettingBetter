"""Step 1: paste a token, optionally a separate destination bot token."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import customtkinter as ctk

from ...core.auth import mask_token, normalize_token
from ...core.errors import AuthError
from ...palette import BORDER, GAP, PAD, SURFACE_ALT, TEXT, TEXT_DIM
from ..widgets import Card, GhostButton, Header, PrimaryButton, StatusLine, font, labelled

if TYPE_CHECKING:
    from ...core.auth import TokenIdentity
    from ..window import AppWindow


class TokenView(ctk.CTkFrame):
    def __init__(self, parent: Any, app: AppWindow) -> None:
        super().__init__(parent, fg_color="transparent")
        self.app = app
        self._note = ""
        self.grid_columnconfigure(0, weight=1)
        header = Header(
            self,
            "Connect",
            "A user token for the source server. It stays in memory and is never written to disk.",
        )
        header.grid(row=0, column=0, sticky="ew", pady=(0, PAD))

        card = Card(self)
        card.grid(row=1, column=0, sticky="ew")
        card.grid_columnconfigure(0, weight=1)
        labelled(card, "USER TOKEN").grid(row=0, column=0, sticky="w", padx=PAD, pady=(PAD, 4))

        self.entry = ctk.CTkEntry(
            card,
            placeholder_text="paste token",
            show="\u2022",
            fg_color=SURFACE_ALT,
            border_color=BORDER,
            text_color=TEXT,
            placeholder_text_color=TEXT_DIM,
            height=36,
            font=font(12),
        )
        self.entry.grid(row=1, column=0, sticky="ew", padx=(PAD, 8), pady=(0, 4))
        self.entry.bind("<Return>", lambda _event: self.continue_())
        self.entry.bind("<KeyRelease>", lambda _event: self._sync())

        GhostButton(card, "Paste", self.paste, width=70, height=36).grid(
            row=1, column=1, sticky="e", padx=(0, PAD), pady=(0, 4)
        )

        self.status = StatusLine(card)
        self.status.grid(row=2, column=0, columnspan=2, sticky="ew", padx=PAD)

        self.advanced = ctk.CTkCheckBox(
            card,
            text="Different token for the destination server (bot)",
            command=self._toggle_advanced,
            font=font(12),
            text_color=TEXT_DIM,
            fg_color=SURFACE_ALT,
            hover_color=BORDER,
            border_color=BORDER,
            checkmark_color=TEXT,
            border_width=2,
            corner_radius=5,
            height=22,
        )
        self.advanced.grid(row=3, column=0, columnspan=2, sticky="w", padx=PAD, pady=(10, 4))

        self.dest_frame = ctk.CTkFrame(card, fg_color="transparent")
        self.dest_frame.grid(row=4, column=0, columnspan=2, sticky="ew")
        self.dest_frame.grid_columnconfigure(0, weight=1)
        labelled(self.dest_frame, "DESTINATION BOT TOKEN").grid(
            row=0, column=0, sticky="w", padx=PAD, pady=(2, 4)
        )
        self.dest_entry = ctk.CTkEntry(
            self.dest_frame,
            placeholder_text="Bot token with Manage Server on the target",
            show="\u2022",
            fg_color=SURFACE_ALT,
            border_color=BORDER,
            text_color=TEXT,
            placeholder_text_color=TEXT_DIM,
            height=36,
            font=font(12),
        )
        self.dest_entry.grid(row=1, column=0, sticky="ew", padx=PAD, pady=(0, 4))
        self.dest_entry.bind("<KeyRelease>", lambda _event: self._sync())
        ctk.CTkLabel(
            self.dest_frame,
            text="Sent as Bot. The target server must already have invited the bot.",
            font=font(11),
            text_color=TEXT_DIM,
            anchor="w",
        ).grid(row=2, column=0, sticky="w", padx=PAD, pady=(0, 4))
        self.dest_frame.grid_remove()

        spacer = ctk.CTkFrame(card, fg_color="transparent", height=6)
        spacer.grid(row=5, column=0, columnspan=2)

        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.grid(row=2, column=0, sticky="ew", pady=(GAP * 2, 0))
        footer.grid_columnconfigure(0, weight=1)
        self.continue_button = PrimaryButton(footer, "Continue", self.continue_, width=150)
        self.continue_button.grid(row=0, column=0, sticky="e")
        self._sync()

    # -- actions -----------------------------------------------------------

    def paste(self) -> None:
        try:
            text = self.clipboard_get()
        except Exception:
            self.status.bad("clipboard is empty")
            return
        self.entry.delete(0, "end")
        self.entry.insert(0, str(text).strip())
        self._sync()

    def _toggle_advanced(self) -> None:
        enabled = bool(self.advanced.get())
        if enabled:
            self.dest_frame.grid()
        else:
            self.dest_frame.grid_remove()
            self.dest_entry.delete(0, "end")
        self.app.app_state.use_dest_token = enabled
        self._sync()

    def _sync(self) -> None:
        busy = self.app.busy
        has_token = bool(self.entry.get().strip())
        self.continue_button.configure(state="normal" if has_token and not busy else "disabled")
        self.continue_button.configure(text="Working..." if busy else "Continue")

    def refresh(self) -> None:
        if self.app.app_state.identity is not None and not self.entry.get():
            self.status.good(self._note or "already connected")
        self._sync()

    def show_identity(self, identity: TokenIdentity) -> None:
        """Drop the raw token out of the widget the moment Discord confirms it."""
        self.entry.delete(0, "end")
        masked = mask_token(self.app.app_state.token)
        self._note = f"signed in as {identity.label} - {masked}"
        self.status.good(self._note)
        self._sync()

    def set_error(self, text: str) -> None:
        self.status.bad(text)
        self._sync()

    def continue_(self) -> None:
        if self.app.busy:
            return
        try:
            token = normalize_token(self.entry.get())
        except AuthError as exc:
            self.status.bad(str(exc))
            return
        dest = ""
        if bool(self.advanced.get()):
            try:
                dest = normalize_token(self.dest_entry.get())
            except AuthError as exc:
                self.status.bad(f"destination token: {exc}")
                return
        state = self.app.app_state
        state.token = token
        state.dest_token = dest
        state.use_dest_token = bool(dest)
        state.identity = None
        state.guilds = ()
        state.source = None
        state.target = None
        self._note = ""
        self.status.info("asking Discord who this token belongs to...")
        started = self.app.worker.start_identify(token)
        if not started:
            self.status.bad("another job is still finishing")
            return
        self.app.set_busy(True)
        self._sync()


__all__ = ["TokenView"]
