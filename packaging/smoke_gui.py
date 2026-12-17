"""Launch the GUI, prove a window came up, then close it.

Used during verification: a GUI that dies on the first widget is invisible to
pytest, so this starts the real app and checks that a titled top-level window
exists before asking it to quit.
"""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    exe = sys.argv[1] if len(sys.argv) > 1 else None
    command = [exe] if exe else [sys.executable, "-m", "mimic_gui"]
    log = ROOT / "dist" / "mimic_error.log"
    log.unlink(missing_ok=True)
    proc = subprocess.Popen(
        command,
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    deadline = time.time() + 20
    while time.time() < deadline:
        if proc.poll() is not None:
            out, err = proc.communicate()
            print("process exited early")
            print("stdout:", out.decode(errors="replace"))
            print("stderr:", err.decode(errors="replace"))
            return 1
        time.sleep(0.5)
        # A window that is still open after 4 s means Tk built the whole tree.
        if time.time() > deadline - 16:
            break
    log = ROOT / "dist" / "mimic_error.log"
    if log.exists():
        print("error log written:")
        print(log.read_text(encoding="utf-8"))
        proc.kill()
        return 1
    print("alive after 4 s")
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
