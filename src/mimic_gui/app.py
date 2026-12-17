"""Start the window. No console, no argv handling - that lives in ``__main__`` and ``cli``."""

from __future__ import annotations

from .anim import fade_in
from .state import AppConfig
from .ui.window import AppWindow


def run() -> int:
    """Build the window, fade it in, and block on Tk until the user closes it.

    Returns 0 on a normal close and 130 on Ctrl-C so the frozen build exits the way a
    console program would if someone had wired one up.
    """
    config = AppConfig.load()
    window = AppWindow(config)
    fade_in(window, reduce_motion=config.reduce_motion)
    try:
        window.mainloop()
    except KeyboardInterrupt:
        return 130
    return 0


__all__ = ["run"]
