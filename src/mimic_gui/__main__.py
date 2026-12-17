"""Package entry point: ``python -m mimic_gui`` and the frozen exe both land here.

The GUI is started by default; the command line flags only exist for ``--diag``, ``--version``
and the release smoke test. No console window is ever attached in the frozen build, so any
startup failure is shown as a dialog and written to ``mimic_error.log`` next to the exe.
"""

from __future__ import annotations

import sys
import traceback
from pathlib import Path


def _error_log_path() -> Path:
    base = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
    return base / "mimic_error.log"


def _show_fatal(message: str) -> None:
    try:
        log = _error_log_path()
        log.write_text(message, encoding="utf-8")
    except OSError:
        pass
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.user32.MessageBoxW(None, message, "Mimic", 0x10)
            return
        except Exception:
            pass
    print(message, file=sys.stderr)


def _attach_console() -> None:
    """Give a windowed build somewhere to write when it is called from a shell.

    The frozen exe is built for the GUI subsystem, so Windows gives it no console
    and PyInstaller leaves ``sys.stdout`` as ``None``. ``--version`` and ``--diag``
    still have to print, so borrow the console of the process that launched us.
    Explorer launches have no parent console, the call fails, and nothing changes.
    """
    if sys.platform != "win32":
        return
    try:
        import ctypes

        if not ctypes.windll.kernel32.AttachConsole(-1):
            return
        # These handles must outlive this function; a context manager would close them.
        sys.stdout = open("CONOUT$", "w", encoding="utf-8", buffering=1)  # noqa: SIM115
        sys.stderr = open("CONOUT$", "w", encoding="utf-8", buffering=1)  # noqa: SIM115
    except Exception:
        pass


def main() -> int:
    # Absolute imports, not relative: PyInstaller executes this file as the
    # top-level ``__main__`` module, where a relative import has no parent
    # package to resolve against and dies with ImportError.
    argv = sys.argv[1:]
    if argv:
        _attach_console()
    if any(arg in {"--diag", "--version", "--help", "-h"} for arg in argv):
        from mimic_gui.cli import main as cli_main

        return cli_main(argv)
    if argv:
        from mimic_gui.cli import main as cli_main

        return cli_main(argv)

    try:
        from mimic_gui.app import run

        return run()
    except Exception as exc:
        _show_fatal(
            "Mimic could not start.\n\n"
            f"{type(exc).__name__}: {exc}\n\n"
            f"Details were written to {_error_log_path()}\n\n" + traceback.format_exc()
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
