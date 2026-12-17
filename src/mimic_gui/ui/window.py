"""The one window: sidebar on the left, active step and the activity log on the right.

Everything network-shaped runs in :class:`mimic_gui.state.Worker`. This module only pumps the
queue, dispatches messages into the step that owns them, and saves geometry on close.
"""

from __future__ import annotations

import queue
import re
from typing import TYPE_CHECKING

import customtkinter as ctk

from .. import __version__
from ..palette import BG, GAP, PAD, PUMP_MS
from ..state import (
    AppConfig,
    AppState,
    DoneMessage,
    FailedMessage,
    GuildsMessage,
    IdentityMessage,
    LogMessage,
    Message,
    PhaseMessage,
    PlanMessage,
    ProgressMessage,
    Worker,
)
from .logview import LogView
from .sidebar import Sidebar
from .views import OptionsView, RunView, ServersView, TokenView

if TYPE_CHECKING:
    pass

GEOMETRY_RE = re.compile(r"^\d{3,4}x\d{3,4}[+-]\d+[+-]\d+$")
DRAIN_LIMIT = 200
IDLE_TICKS = 5


class AppWindow(ctk.CTk):
    """Owns the state, the worker and the four step frames."""

    def __init__(self, config: AppConfig) -> None:
        super().__init__(fg_color=BG)
        self.title(f"Mimic {__version__}")
        self.minsize(900, 620)
        self.geometry(config.geometry or "1000x700")
        self._closing = False
        self._idle = 0
        self._queue: queue.Queue[Message] = queue.Queue()
        self.worker = Worker(self._queue)
        self.app_state = AppState(config=config)
        self.busy = False
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.sidebar = Sidebar(
            self,
            on_select=self.go_to,
            on_reduce_motion=self._set_reduce_motion,
            reduce_motion=self.app_state.reduce_motion,
        )
        self.sidebar.grid(row=0, column=0, sticky="ns", padx=(0, 0))
        self.sidebar.grid_propagate(False)

        main = ctk.CTkFrame(self, fg_color="transparent")
        main.grid(row=0, column=1, sticky="nsew", padx=PAD, pady=PAD)
        main.grid_columnconfigure(0, weight=1)
        main.grid_rowconfigure(0, weight=1)

        self._container = ctk.CTkFrame(main, fg_color="transparent")
        self._container.grid(row=0, column=0, sticky="nsew")
        self._container.grid_columnconfigure(0, weight=1)
        self._container.grid_rowconfigure(0, weight=1)

        self.token = TokenView(self._container, self)
        self.servers = ServersView(self._container, self)
        self.options = OptionsView(self._container, self)
        self.run = RunView(self._container, self)
        self._views = (self.token, self.servers, self.options, self.run)
        for view in self._views:
            view.grid(row=0, column=0, sticky="nsew")

        self.log = LogView(main, height=150)
        self.log.grid(row=1, column=0, sticky="ew", pady=(GAP, 0))

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._apply_step(0, animate=False)
        self.log.append("step", f"Mimic {__version__} ready")
        self.after(PUMP_MS, self._pump)

    # -- navigation ---------------------------------------------------------

    def allowed(self) -> tuple[bool, bool, bool, bool]:
        state = self.app_state
        return (
            True,
            state.identity is not None,
            state.source is not None and state.target is not None,
            state.can_run(),
        )

    def go_to(self, index: int, *, animate: bool = True) -> None:
        if index < 0 or index >= len(self._views):
            return
        if index != self.app_state.step and not self.allowed()[index]:
            return
        if self.busy and index != self.app_state.step:
            return
        self._apply_step(index, animate=animate)
        if index == 1 and not self.app_state.guilds and not self.busy:
            self.servers.reload()

    def _apply_step(self, index: int, *, animate: bool) -> None:
        self.app_state.step = index
        self.sidebar.set_step(index, animate=animate)
        self.sidebar.set_allowed(self.allowed())
        self._views[index].tkraise()
        self.refresh()

    def _set_reduce_motion(self, value: bool) -> None:
        self.app_state.reduce_motion = bool(value)
        self.app_state.config.reduce_motion = bool(value)
        self.app_state.config.save()

    # -- busy ---------------------------------------------------------------

    def set_busy(self, value: bool) -> None:
        self.busy = bool(value)
        self._idle = 0
        self.sidebar.set_allowed(self.allowed())
        self.refresh()

    def refresh(self) -> None:
        if self._closing:
            return
        for view in self._views:
            view.refresh()

    # -- queue --------------------------------------------------------------

    def _pump(self) -> None:
        if self._closing:
            return
        for _ in range(DRAIN_LIMIT):
            try:
                message = self._queue.get_nowait()
            except queue.Empty:
                break
            self._dispatch(message)
        self._watch()
        self.after(PUMP_MS, self._pump)

    def _watch(self) -> None:
        if not self.busy:
            self._idle = 0
            return
        if self.worker.job.running:
            self._idle = 0
            return
        self._idle += 1
        if self._idle < IDLE_TICKS:
            return
        self._idle = 0
        self.set_busy(False)
        if self.app_state.step == 3:
            self.run.show_cancelled()
            self.log.append("warn", "the job stopped before it reported anything")

    def _dispatch(self, message: Message) -> None:
        if isinstance(message, LogMessage):
            self.log.append(message.level, message.text)
        elif isinstance(message, ProgressMessage):
            self.run.apply_progress(message.done, message.total)
        elif isinstance(message, PhaseMessage):
            self.run.set_phase(message.name)
        elif isinstance(message, IdentityMessage):
            self.app_state.identity = message.identity
            self.set_busy(False)
            self.token.show_identity(message.identity)
            self.log.append("ok", f"signed in as {message.identity.label}")
            if self.app_state.step == 0:
                self.go_to(1)
        elif isinstance(message, GuildsMessage):
            self.app_state.guilds = message.guilds
            self.set_busy(False)
            self.servers.apply_guilds()
            self.log.append("info", f"{len(message.guilds)} servers loaded")
        elif isinstance(message, PlanMessage):
            self.set_busy(False)
            self.options.apply_plan(message.rows, message.total_units)
        elif isinstance(message, DoneMessage):
            self.app_state.report = message.report
            self.set_busy(False)
            self.run.show_report(message.report)
            self.refresh()
        elif isinstance(message, FailedMessage):
            self.set_busy(False)
            self._show_failure(message.summary, message.detail)

    def _show_failure(self, summary: str, detail: str) -> None:
        self.log.append("err", summary)
        step = self.app_state.step
        if step == 0:
            self.token.set_error(summary)
        elif step == 1:
            self.servers.refresh_status.bad(summary)
        elif step == 2:
            self.options.apply_failure(summary)
        else:
            self.run.show_failure(summary, detail)

    # -- close --------------------------------------------------------------

    def _save_geometry(self) -> None:
        try:
            if self.wm_state() == "zoomed":
                return
        except Exception:
            pass
        geometry = self.geometry()
        if not GEOMETRY_RE.match(geometry):
            return
        self.app_state.config.geometry = geometry
        self.app_state.config.save()

    def _on_close(self) -> None:
        if self._closing:
            return
        self._closing = True
        self._save_geometry()
        self.worker.shutdown()
        self.destroy()
