"""Step 3: what to copy, and a read-only preview of the ordered work list."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import customtkinter as ctk

from ...palette import BORDER, GAP, PAD, SURFACE_ALT, TEXT, TEXT_DIM
from ..widgets import Card, GhostButton, Header, PrimaryButton, StatusLine, font, labelled

if TYPE_CHECKING:
    from ..window import AppWindow

TOGGLES: tuple[tuple[str, str], ...] = (
    ("clone_roles", "Roles"),
    ("clone_categories", "Categories"),
    ("clone_text_channels", "Text channels"),
    ("clone_voice_channels", "Voice channels"),
    ("clone_emojis", "Emojis"),
    ("clone_stickers", "Stickers"),
    ("clone_name_icon", "Server name and icon"),
    ("wipe_target", "Clear the destination first"),
    ("clone_messages", "Copy messages"),
)


class OptionsView(ctk.CTkFrame):
    def __init__(self, parent: Any, app: AppWindow) -> None:
        super().__init__(parent, fg_color="transparent")
        self.app = app
        self._switches: dict[str, ctk.BooleanVar] = {}
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self.header = Header(
            self,
            "Options",
            "Pick what crosses over. Clear first is destructive and cannot be undone.",
        )
        self.header.grid(row=0, column=0, sticky="ew", pady=(0, PAD))

        body = ctk.CTkFrame(self, fg_color="transparent")
        body.grid(row=1, column=0, sticky="nsew")
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(0, weight=1)
        body.grid_columnconfigure(1, weight=0)

        choices = Card(body)
        choices.grid(row=0, column=0, sticky="nsew", padx=(0, GAP))
        choices.grid_columnconfigure(0, weight=1)
        labelled(choices, "WHAT TO COPY").grid(row=0, column=0, sticky="w", padx=PAD, pady=(PAD, 6))

        grid = ctk.CTkFrame(choices, fg_color="transparent")
        grid.grid(row=1, column=0, sticky="ew", padx=PAD)
        grid.grid_columnconfigure(0, weight=1)
        grid.grid_columnconfigure(1, weight=1)
        for index, (key, label) in enumerate(TOGGLES):
            variable = ctk.BooleanVar(value=bool(getattr(app.app_state.options, key)))
            self._switches[key] = variable
            switch = ctk.CTkSwitch(
                grid,
                text=label,
                variable=variable,
                command=lambda k=key: self._changed(k),
                font=font(12),
                text_color=TEXT,
                fg_color=SURFACE_ALT,
                progress_color="#3A4560",
                button_color=TEXT,
                button_hover_color=TEXT,
                width=36,
                height=24,
            )
            switch.grid(row=index % 5, column=index // 5, sticky="w", pady=4, padx=(0, 12))

        limits = ctk.CTkFrame(choices, fg_color="transparent")
        limits.grid(row=2, column=0, sticky="ew", padx=PAD, pady=(12, 0))
        limits.grid_columnconfigure(3, weight=1)
        labelled(limits, "MESSAGES PER CHANNEL").grid(row=0, column=0, sticky="w", pady=(0, 4))
        labelled(limits, "TOTAL MESSAGES (0 = NO CAP)").grid(
            row=0, column=2, sticky="w", padx=(14, 0), pady=(0, 4)
        )
        self._per_channel = ctk.CTkEntry(
            limits,
            width=80,
            height=32,
            fg_color=SURFACE_ALT,
            border_color=BORDER,
            text_color=TEXT,
            font=font(12),
        )
        self._per_channel.grid(row=1, column=0, sticky="w")
        self._per_channel.insert(0, str(app.app_state.config.messages_limit))
        self._per_channel.bind("<FocusOut>", lambda _event: self._changed("messages_limit"))
        self._total = ctk.CTkEntry(
            limits,
            width=80,
            height=32,
            fg_color=SURFACE_ALT,
            border_color=BORDER,
            text_color=TEXT,
            font=font(12),
        )
        self._total.grid(row=1, column=2, sticky="w", padx=(14, 0))
        self._total.insert(0, str(app.app_state.config.messages_total_limit))
        self._total.bind("<FocusOut>", lambda _event: self._changed("messages_total_limit"))

        self.attachments = ctk.BooleanVar(value=app.app_state.config.skip_attachments)
        ctk.CTkSwitch(
            limits,
            text="Skip attachments when copying messages",
            variable=self.attachments,
            command=lambda: self._changed("skip_attachments"),
            font=font(12),
            text_color=TEXT_DIM,
            fg_color=SURFACE_ALT,
            progress_color="#3A4560",
            button_color=TEXT,
            button_hover_color=TEXT,
            width=36,
            height=22,
        ).grid(row=2, column=0, columnspan=4, sticky="w", pady=(10, 0))

        self.status = StatusLine(choices)
        self.status.grid(row=3, column=0, sticky="ew", padx=PAD, pady=(8, PAD))

        preview = Card(body)
        preview.grid(row=0, column=1, sticky="nsew")
        preview.grid_columnconfigure(0, weight=1)
        preview.grid_rowconfigure(1, weight=1)
        top = ctk.CTkFrame(preview, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", padx=PAD, pady=(PAD, 6))
        top.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            top, text="PLAN", font=font(11, weight="bold"), text_color=TEXT_DIM, anchor="w"
        ).grid(row=0, column=0, sticky="w")
        self.preview_button = GhostButton(top, "Preview", self.preview, width=80, height=26)
        self.preview_button.grid(row=0, column=1, sticky="e")
        self.plan_box = ctk.CTkTextbox(
            preview,
            width=280,
            height=300,
            fg_color=SURFACE_ALT,
            text_color=TEXT_DIM,
            border_color=BORDER,
            border_width=1,
            corner_radius=8,
            font=font(11, mono=True),
            wrap="word",
        )
        self.plan_box.grid(row=1, column=0, sticky="nsew", padx=PAD, pady=(0, PAD))
        self.plan_box.insert(
            "1.0", "Nothing runs until Start.\nPreview reads the source and lists every step."
        )
        self.plan_box.configure(state="disabled")

        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.grid(row=2, column=0, sticky="ew", pady=(GAP * 2, 0))
        footer.grid_columnconfigure(1, weight=1)
        GhostButton(footer, "Back", lambda: app.go_to(1), width=90).grid(
            row=0, column=0, sticky="w"
        )
        self.continue_button = PrimaryButton(footer, "Continue", self.continue_, width=150)
        self.continue_button.grid(row=0, column=2, sticky="e")

    # -- changes -----------------------------------------------------------

    def _changed(self, key: str) -> None:
        options = self.app.app_state.options
        if key in self._switches:
            setattr(options, key, bool(self._switches[key].get()))
        elif key == "messages_limit":
            options.messages_limit = self._read_int(self._per_channel.get(), 50, 1, 100)
            self._per_channel.delete(0, "end")
            self._per_channel.insert(0, str(options.messages_limit))
        elif key == "messages_total_limit":
            options.messages_total_limit = self._read_int(self._total.get(), 0, 0, 1_000_000)
            self._total.delete(0, "end")
            self._total.insert(0, str(options.messages_total_limit))
        elif key == "skip_attachments":
            options.skip_attachments = bool(self.attachments.get())
        self.app.app_state.config.absorb(options)
        if key == "wipe_target":
            self._warn_wipe(options.wipe_target)

    @staticmethod
    def _read_int(text: str, default: int, low: int, high: int) -> int:
        try:
            value = int(text.strip())
        except (TypeError, ValueError):
            return default
        return max(low, min(high, value))

    def _warn_wipe(self, enabled: bool) -> None:
        if enabled:
            self.status.warn("Clear first deletes every channel and role in the destination.")
        else:
            self.status.info("The destination keeps what it already has; copied items are added.")

    # -- preview -----------------------------------------------------------

    def preview(self) -> None:
        if self.app.busy:
            return
        state = self.app.app_state
        if state.source is None or state.target is None or not state.token:
            self.status.bad("pick both servers first")
            return
        self.plan_box.configure(state="normal")
        self.plan_box.delete("1.0", "end")
        self.plan_box.insert("1.0", "reading source...\n")
        self.plan_box.configure(state="disabled")
        started = self.app.worker.start_plan(
            token=state.token,
            is_bot=bool(state.identity and state.identity.is_bot),
            source_ref=state.source[0],
            target_name=state.target[1],
            options=state.options,
        )
        if not started:
            self.status.bad("another job is still finishing")
            return
        self.app.set_busy(True)
        self.status.info("reading the source; the destination is not touched")

    def apply_plan(self, rows: tuple[tuple[str, str], ...], total_units: int) -> None:
        self.plan_box.configure(state="normal")
        self.plan_box.delete("1.0", "end")
        if not rows:
            self.plan_box.insert("1.0", "nothing to copy with these options\n")
        for title, detail in rows:
            self.plan_box.insert("end", f"{title}\n")
            self.plan_box.insert("end", f"    {detail}\n")
        self.plan_box.insert("end", f"\n{total_units} units counted by the progress bar\n")
        self.plan_box.configure(state="disabled")
        self.status.good(f"{len(rows)} steps planned")

    def apply_failure(self, summary: str) -> None:
        self.plan_box.configure(state="normal")
        self.plan_box.delete("1.0", "end")
        self.plan_box.insert("1.0", f"preview failed\n\n{summary}\n")
        self.plan_box.configure(state="disabled")
        self.status.bad(summary)

    # -- navigation --------------------------------------------------------

    def continue_(self) -> None:
        if self.app.busy:
            return
        if self.app.app_state.source is None or self.app.app_state.target is None:
            self.status.bad("pick both servers first")
            return
        self.app.go_to(3)

    def refresh(self) -> None:
        self.preview_button.configure(state="disabled" if self.app.busy else "normal")


__all__ = ["OptionsView"]
