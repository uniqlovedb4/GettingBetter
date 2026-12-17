"""Step 4: start the clone, watch it move, read the result."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import customtkinter as ctk

from ...anim import Tween
from ...palette import GAP, PAD, SURFACE_ALT, TEXT, TEXT_DIM
from ..widgets import (
    Card,
    GhostButton,
    Header,
    PrimaryButton,
    StatusLine,
    ask_confirm,
    font,
    result_card,
)

if TYPE_CHECKING:
    from ...core.engine import CloneReport
    from ..window import AppWindow

BAR_MS = 190
PHASE_LABELS = {
    "snapshot": "Reading the source server",
    "wipe": "Clearing the destination",
    "roles": "Copying roles",
    "emojis": "Copying emojis and stickers",
    "channels": "Copying channels",
    "messages": "Copying messages",
    "finish": "Verifying the copy",
}


class RunView(ctk.CTkFrame):
    def __init__(self, parent: Any, app: AppWindow) -> None:
        super().__init__(parent, fg_color="transparent")
        self.app = app
        self._tween: Tween | None = None
        self._fraction = 0.0
        self._total = 0
        self._done = 0
        self._result: ctk.CTkFrame | None = None
        self.grid_columnconfigure(0, weight=1)

        self.header = Header(self, "Run", "Nothing touches the destination until you press Start.")
        self.header.grid(row=0, column=0, sticky="ew", pady=(0, PAD))

        self.card = Card(self)
        self.card.grid(row=1, column=0, sticky="ew")
        self.card.grid_columnconfigure(0, weight=1)

        self.phase = ctk.CTkLabel(
            self.card,
            text="Ready",
            font=font(13, weight="bold"),
            text_color=TEXT,
            anchor="w",
        )
        self.phase.grid(row=0, column=0, sticky="w", padx=PAD, pady=(PAD, 2))

        self.detail = ctk.CTkLabel(
            self.card,
            text="Press Start to copy the selected server.",
            font=font(11),
            text_color=TEXT_DIM,
            anchor="w",
        )
        self.detail.grid(row=1, column=0, sticky="w", padx=PAD, pady=(0, 10))

        self.bar = ctk.CTkProgressBar(
            self.card,
            height=10,
            corner_radius=5,
            border_width=0,
            progress_color=TEXT,
            fg_color=SURFACE_ALT,
        )
        self.bar.set(0.0)
        self.bar.grid(row=2, column=0, sticky="ew", padx=PAD)

        self.percent = ctk.CTkLabel(
            self.card,
            text="0%",
            font=font(11, mono=True),
            text_color=TEXT_DIM,
            anchor="e",
        )
        self.percent.grid(row=3, column=0, sticky="e", padx=PAD, pady=(4, 0))

        self.status = StatusLine(self.card)
        self.status.grid(row=4, column=0, sticky="ew", padx=PAD, pady=(6, 0))

        row = ctk.CTkFrame(self.card, fg_color="transparent")
        row.grid(row=5, column=0, sticky="ew", padx=PAD, pady=(12, PAD))
        self.start_button = PrimaryButton(row, "Start", self._confirm_and_start, width=150)
        self.start_button.pack(side="left")
        self.cancel_button = GhostButton(row, "Cancel", self._cancel, width=120)
        self.cancel_button.pack(side="left", padx=(GAP, 0))
        self.back_button = GhostButton(row, "Back", lambda: self.app.go_to(2), width=110)
        self.back_button.pack(side="right")

        self.result_host = ctk.CTkFrame(self, fg_color="transparent")
        self.result_host.grid(row=2, column=0, sticky="ew", pady=(PAD, 0))
        self.result_host.grid_columnconfigure(0, weight=1)

        self.refresh()

    # -- start / cancel ----------------------------------------------------

    def _confirm_and_start(self) -> None:
        if self.app.busy:
            return
        state = self.app.app_state
        if not state.can_run():
            self.status.bad("finish the earlier steps first")
            return
        assert state.source is not None and state.target is not None
        source_name = state.source[1]
        target_name = state.target[1]
        if state.options.wipe_target:
            ok = ask_confirm(
                self.app,
                title="Clear the destination",
                message=(
                    f"All channels, roles, emojis and stickers in {target_name} are deleted "
                    f"before anything from {source_name} is copied.\n\n"
                    "This cannot be undone."
                ),
                confirm_text="Clear and copy",
            )
            if not ok:
                self.status.info("cancelled before anything changed")
                return
        self._start(source_name, target_name)

    def _start(self, source_name: str, target_name: str) -> None:
        state = self.app.app_state
        assert state.identity is not None
        assert state.source is not None and state.target is not None
        self._clear_result()
        self.reset_progress()
        self.status.info(f"copying {source_name} into {target_name}")
        started = self.app.worker.start_clone(
            token=state.token,
            is_bot=state.identity.is_bot,
            dest_token=state.dest_token if state.use_dest_token else None,
            source_ref=state.source[0],
            target_ref=state.target[0],
            options=state.options,
        )
        if not started:
            self.status.bad("a job is already running")
            return
        self.app.set_busy(True)
        self.refresh()

    def _cancel(self) -> None:
        if not self.app.busy:
            self.status.info("nothing to cancel")
            return
        self.status.warn("cancelling — stopping after the current request")
        self.app.worker.job.request_cancel()

    # -- progress ----------------------------------------------------------

    def reset_progress(self) -> None:
        self._cancel_tween()
        self._fraction = 0.0
        self._done = 0
        self._total = 0
        self.bar.set(0.0)
        self.percent.configure(text="0%", text_color=TEXT_DIM)
        self.phase.configure(text="Starting", text_color=TEXT)
        self.detail.configure(text="Working...")

    def set_phase(self, name: str) -> None:
        self.phase.configure(text=PHASE_LABELS.get(name, name.capitalize()))
        if not self._total:
            self.detail.configure(text="Counting the work to do...")

    def apply_progress(self, done: int, total: int) -> None:
        self._done = max(0, done)
        self._total = max(0, total)
        if not self._total:
            self.detail.configure(text="Counting the work to do...")
            return
        target = min(1.0, self._done / self._total)
        self.detail.configure(text=f"{self._done} of {self._total} units")
        self._tween_to(target)

    def _tween_to(self, target: float) -> None:
        self._cancel_tween()
        if self.app.app_state.reduce_motion:
            self._paint(target)
            return
        start = self._fraction
        span = target - start

        def frame(value: float) -> None:
            self._paint(start + span * value)

        self._tween = Tween(self.bar, BAR_MS, frame, on_done=lambda: setattr(self, "_tween", None))

    def _paint(self, value: float) -> None:
        self._fraction = min(1.0, max(0.0, value))
        self.bar.set(self._fraction)
        self.percent.configure(text=f"{round(self._fraction * 100)}%")

    def _cancel_tween(self) -> None:
        if self._tween is not None:
            self._tween.cancel()
            self._tween = None

    # -- results -----------------------------------------------------------

    def show_report(self, report: CloneReport) -> None:
        self._paint(1.0)
        self.phase.configure(text="Cancelled" if report.cancelled else "Done", text_color=TEXT)
        self.detail.configure(text=f"{report.duration_seconds:.1f}s")
        counters = report.counters
        lines = [
            f"{report.source_name}  ->  {report.target_name}",
            f"roles {counters.get('roles', 0)}   channels {counters.get('channels', 0)}   "
            f"emojis {counters.get('emojis', 0)}   stickers {counters.get('stickers', 0)}",
            f"messages {counters.get('messages', 0)}   "
            f"attachments {counters.get('attachments', 0)}",
        ]
        misses = [f"{key} {value}" for key, value in sorted(report.verified.items()) if value]
        if misses:
            lines.append("could not verify: " + ", ".join(misses))
        else:
            lines.append("every copied item was read back")
        if report.cancelled:
            lines.append("stopped on request; what finished stayed in place")
        kind = "warn" if report.cancelled else "ok"
        title = "Stopped early" if report.cancelled else f"Copied {report.copied} items"
        self._show_card(kind, title, lines)
        if report.cancelled:
            self.status.warn("cancelled")
        else:
            self.status.good("copy finished")

    def show_failure(self, summary: str, detail: str = "") -> None:
        self.phase.configure(text="Failed", text_color=TEXT)
        self.detail.configure(text="The run stopped. Nothing further will be sent.")
        lines = [summary]
        if detail:
            lines.append(detail)
        self._show_card("err", "Run failed", lines)
        self.status.bad(summary)

    def show_cancelled(self) -> None:
        self.phase.configure(text="Cancelled", text_color=TEXT)
        self.detail.configure(text="No further requests will be sent.")
        self.status.warn("cancelled")

    def _show_card(self, kind: str, title: str, lines: list[str]) -> None:
        self._clear_result()
        card = result_card(self.result_host, kind=kind, title=title, lines=lines)
        card.grid(row=0, column=0, sticky="ew")
        self._result = card

    def _clear_result(self) -> None:
        if self._result is not None:
            self._result.destroy()
            self._result = None

    # -- state -------------------------------------------------------------

    def refresh(self) -> None:
        busy = self.app.busy
        ready = self.app.app_state.can_run()
        self.start_button.configure(state="disabled" if busy or not ready else "normal")
        self.cancel_button.configure(state="normal" if busy else "disabled")
        self.back_button.configure(state="disabled" if busy else "normal")


__all__ = ["RunView"]
