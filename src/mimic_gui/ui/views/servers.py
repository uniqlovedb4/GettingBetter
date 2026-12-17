"""Step 2: pick the source and destination servers."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import customtkinter as ctk

from ...palette import BORDER, GAP, PAD, SURFACE_ALT, TEXT, TEXT_DIM
from ..widgets import Card, GhostButton, Header, PrimaryButton, StatusLine, font, labelled

if TYPE_CHECKING:
    from ..window import AppWindow

PICK = "Select a server"


class ServersView(ctk.CTkFrame):
    def __init__(self, parent: Any, app: AppWindow) -> None:
        super().__init__(parent, fg_color="transparent")
        self.app = app
        self._names: dict[str, str] = {}
        self.grid_columnconfigure(0, weight=1)
        self.header = Header(self, "Servers", "Reading the servers this token can see...")
        self.header.grid(row=0, column=0, sticky="ew", pady=(0, PAD))

        card = Card(self)
        card.grid(row=1, column=0, sticky="ew")
        card.grid_columnconfigure(0, weight=1)
        card.grid_columnconfigure(1, weight=1)

        labelled(card, "SOURCE").grid(row=0, column=0, sticky="w", padx=(PAD, 8), pady=(PAD, 4))
        labelled(card, "DESTINATION").grid(
            row=0, column=1, sticky="w", padx=(8, PAD), pady=(PAD, 4)
        )

        self.source_menu = self._menu(card)
        self.source_menu.grid(row=1, column=0, sticky="ew", padx=(PAD, 8))
        self.target_menu = self._menu(card)
        self.target_menu.grid(row=1, column=1, sticky="ew", padx=(8, PAD))

        self.source_status = StatusLine(card)
        self.source_status.grid(row=2, column=0, sticky="ew", padx=(PAD, 8), pady=(4, 0))
        self.target_status = StatusLine(card)
        self.target_status.grid(row=2, column=1, sticky="ew", padx=(8, PAD), pady=(4, 0))

        arrow = ctk.CTkLabel(
            card,
            text="copied into the destination; the source is only read",
            font=font(11),
            text_color=TEXT_DIM,
            anchor="w",
        )
        arrow.grid(row=3, column=0, columnspan=2, sticky="w", padx=PAD, pady=(10, PAD))

        self.refresh_status = StatusLine(self)
        self.refresh_status.grid(row=2, column=0, sticky="ew", pady=(GAP, 0))

        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.grid(row=3, column=0, sticky="ew", pady=(GAP * 2, 0))
        footer.grid_columnconfigure(1, weight=1)
        GhostButton(footer, "Back", lambda: app.go_to(0), width=90).grid(
            row=0, column=0, sticky="w"
        )
        GhostButton(footer, "Refresh", self.reload, width=90).grid(
            row=0, column=2, sticky="e", padx=(0, 8)
        )
        self.continue_button = PrimaryButton(footer, "Continue", self.continue_, width=150)
        self.continue_button.grid(row=0, column=3, sticky="e")
        self._sync()

    def _menu(self, parent: Any) -> ctk.CTkOptionMenu:
        return ctk.CTkOptionMenu(
            parent,
            values=[PICK],
            command=lambda _value: self._sync(),
            fg_color=SURFACE_ALT,
            button_color="#1E2431",
            button_hover_color=BORDER,
            dropdown_fg_color="#141924",
            dropdown_hover_color=BORDER,
            dropdown_text_color=TEXT,
            text_color=TEXT,
            font=font(12),
            dropdown_font=font(12),
            height=36,
            corner_radius=8,
            anchor="w",
        )

    # -- data --------------------------------------------------------------

    def reload(self) -> None:
        if self.app.busy:
            return
        self.app.set_busy(True)
        started = self.app.worker.start_guilds(self.app.app_state.token, self._is_bot())
        if not started:
            self.app.set_busy(False)
            self.refresh_status.bad("another job is still finishing")
            return
        self.refresh_status.info("loading servers...")
        self._sync()

    def _is_bot(self) -> bool:
        identity = self.app.app_state.identity
        return bool(identity and identity.is_bot)

    def apply_guilds(self) -> None:
        guilds = self.app.app_state.guilds
        self._names = {}
        values = [PICK]
        for guild_id, name in guilds:
            label = name
            if label in self._names:
                label = f"{name} ({guild_id[-4:]})"
            self._names[label] = guild_id
            values.append(label)
        self.source_menu.configure(values=values)
        self.target_menu.configure(values=values)
        state = self.app.app_state
        self.source_menu.set(self._label_for(state.source))
        self.target_menu.set(self._label_for(state.target))
        count = len(guilds)
        self.header.set_subtitle(
            f"{count} servers available to this token"
            if count
            else "No servers visible to this token."
        )
        self._sync()

    def _label_for(self, chosen: tuple[str, str] | None) -> str:
        if chosen is None:
            return PICK
        for label, guild_id in self._names.items():
            if guild_id == chosen[0]:
                return label
        return PICK

    # -- selection ---------------------------------------------------------

    def _selected(self, menu: ctk.CTkOptionMenu) -> tuple[str, str] | None:
        label = menu.get()
        guild_id = self._names.get(label)
        if guild_id is None:
            return None
        return (guild_id, label)

    def _sync(self) -> None:
        state = self.app.app_state
        source = self._selected(self.source_menu)
        target = self._selected(self.target_menu)
        state.source = source
        state.target = target
        if source is not None:
            self.source_status.good(source[1])
        else:
            self.source_status.info("where everything is copied from")
        if target is None:
            self.target_status.info("where everything is copied to")
        elif source is not None and target[0] == source[0]:
            self.target_status.bad("destination must differ from the source")
            state.target = None
        else:
            self.target_status.good(target[1])
        ready = state.source is not None and state.target is not None and not self.app.busy
        self.continue_button.configure(state="normal" if ready else "disabled")

    def continue_(self) -> None:
        if self.app.busy or self.app.app_state.source is None or self.app.app_state.target is None:
            return
        self.app.go_to(2)

    def refresh(self) -> None:
        self._sync()


__all__ = ["ServersView"]
