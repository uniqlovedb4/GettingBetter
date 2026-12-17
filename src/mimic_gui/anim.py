"""Tiny animation helpers. No dependency beyond the Tk clock.

Everything here takes an ``after``-capable widget so a destroyed window cannot leave a
callback running. Reduce-motion collapses every helper to its end state.
"""

from __future__ import annotations

import contextlib
from collections.abc import Callable
from typing import Any

from .palette import FADE_MS


def ease_out_cubic(t: float) -> float:
    """0 -> 1 with no overshoot and a soft landing."""
    clamped = min(1.0, max(0.0, t))
    return 1.0 - (1.0 - clamped) ** 3


def ease_in_out(t: float) -> float:
    clamped = min(1.0, max(0.0, t))
    return clamped * clamped * (3.0 - 2.0 * clamped)


class Tween:
    """A cancellable animation clock.

    ``on_frame`` receives the eased value in ``0..1``. One instance per animation; call
    :meth:`cancel` before starting another from the same owner.
    """

    __slots__ = ("_after_id", "_done", "_duration", "_on_frame", "_widget")

    def __init__(
        self,
        widget: Any,
        duration_ms: int,
        on_frame: Callable[[float], None],
        *,
        on_done: Callable[[], None] | None = None,
    ) -> None:
        self._widget = widget
        self._duration = max(1, duration_ms)
        self._on_frame = on_frame
        self._done = on_done
        self._after_id: str | None = widget.after(0, self._start)

    def _start(self) -> None:
        self._after_id = None
        self._tick(self._now())

    def _now(self) -> int:
        return int(self._widget.tk.call("clock", "milliseconds"))

    def _tick(self, start: int) -> None:
        raw = (self._now() - start) / self._duration
        try:
            self._on_frame(ease_out_cubic(raw))
        except Exception:
            self.cancel()
            return
        if raw >= 1.0:
            if self._done is not None:
                self._done()
            return
        self._after_id = self._widget.after(16, self._tick, start)

    def cancel(self) -> None:
        if self._after_id is not None:
            with contextlib.suppress(Exception):
                self._widget.after_cancel(self._after_id)
            self._after_id = None


def fade_in(window: Any, *, duration_ms: int = FADE_MS, reduce_motion: bool = False) -> None:
    """Alpha from 0 to 1. Tk on some Linux WMs ignores ``-alpha``; treat that as instant."""
    if reduce_motion:
        with contextlib.suppress(Exception):
            window.attributes("-alpha", 1.0)
        return
    try:
        window.attributes("-alpha", 0.0)
    except Exception:
        return

    def frame(value: float) -> None:
        window.attributes("-alpha", value)

    try:
        Tween(window, duration_ms, frame)
    except Exception:
        with contextlib.suppress(Exception):
            window.attributes("-alpha", 1.0)


def slide(
    widget: Any,
    *,
    place: Callable[[int], None],
    start: int,
    end: int,
    duration_ms: int,
    reduce_motion: bool = False,
) -> Tween | None:
    """Animate an integer coordinate through ``place``."""
    place(end if reduce_motion else start)
    if reduce_motion or start == end:
        return None
    return Tween(widget, duration_ms, lambda t: place(round(start + (end - start) * t)))


__all__ = ["Tween", "ease_in_out", "ease_out_cubic", "fade_in", "slide"]
