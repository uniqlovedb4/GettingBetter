#!/usr/bin/env python3
"""
mimic.py: Discord server-cloning CLI (single file, Python 3.9+, stdlib + requests).
"""

import atexit
import base64
import ctypes
import hashlib
import getpass
import json
import math
import os
import platform
import random
import re
import shutil
import socket
import ssl
import struct
import sys
import threading
import time
import urllib.parse
from datetime import datetime, timezone

import requests

# ───────────────────────── version stamp ─────────────────────────────

BUILD = "mimic 2.0 · 2026-12-12"
BUILD_SHORT = "v2.0"


def _print_startup_banner():
    try:
        abs_path = os.path.abspath(__file__)
    except Exception:
        abs_path = "<unknown>"
    try:
        st = os.stat(abs_path)
        mtime_epoch = st.st_mtime
        mtime_iso = datetime.fromtimestamp(mtime_epoch, tz=timezone.utc).isoformat()
        size_bytes = st.st_size
    except Exception:
        mtime_epoch = 0.0
        mtime_iso = "<unknown>"
        size_bytes = -1
    try:
        with open(abs_path, "rb") as f:
            sha16 = hashlib.sha256(f.read()).hexdigest()[:16]
    except Exception:
        sha16 = "<unavailable>"

    print(f"file: {abs_path}")
    print(f"mtime: {mtime_iso} ({mtime_epoch})")
    print(f"size: {size_bytes} bytes")
    print(f"sha256: {sha16}")
    print(f"build: {BUILD}")
    print(
        f"runtime: Python {sys.version.split()[0]} | {platform.platform()} | "
        f"requests {requests.__version__} | argv={sys.argv!r}"
    )


_print_startup_banner()

# ───────────────────── animation module (verbatim) ───────────────────
# ───────────────────────────── timeline ──────────────────────────────

_BOUNDS = (1.3, 2.3, 3.2)       # pattern changes

_BW = 0.22                      # half-width of pattern cross-fades

_T_REVEAL, _D_REVEAL = 4.0, 1.4

_T_LABEL_OUT = 5.0

_T_SHOCK = 5.4

_T_TAG = 5.55

_T_FADE, _D_FADE = 7.3, 0.6

_T_END = _T_FADE + _D_FADE

_FONT = {

    "M": ("#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"),

    "I": ("#####", "..#..", "..#..", "..#..", "..#..", "..#..", "#####"),

    "C": (".####", "#...#", "#....", "#....", "#....", "#...#", ".####"),

}

_PIGMENTS = ((214, 92, 48), (228, 166, 62), (178, 58, 96), (122, 86, 64), (46, 140, 150))

_PIG_CUM = (0.36, 0.64, 0.80, 0.90, 1.0)

_STOPS = ((0.0, (255, 243, 214)), (0.5, (255, 178, 96)), (1.0, (240, 84, 84)))

_BLACK = (0, 0, 0)

_PREFIX = "mimicking  "

# ───────────────────────────── helpers ───────────────────────────────

def _clamp(v, lo=0.0, hi=1.0):

    return lo if v < lo else hi if v > hi else v

def _ease(x):

    x = _clamp(x)

    return x * x * (3.0 - 2.0 * x)

def _grad(u):

    u = _clamp(u)

    for (a, ca), (b, cb) in zip(_STOPS, _STOPS[1:]):

        if u <= b:

            f = (u - a) / (b - a)

            return tuple(ca[i] + (cb[i] - ca[i]) * f for i in range(3))

    return _STOPS[-1][1]

def _blur(g, W, H, rx, ry):

    tmp = [0.0] * (W * H)

    for r in range(H):

        acc = [0.0]

        for v in g[r * W:(r + 1) * W]:

            acc.append(acc[-1] + v)

        for c in range(W):

            a, b = max(0, c - rx), min(W, c + rx + 1)

            tmp[r * W + c] = (acc[b] - acc[a]) / (2 * rx + 1)

    out = [0.0] * (W * H)

    for c in range(W):

        acc = [0.0]

        for v in tmp[c::W]:

            acc.append(acc[-1] + v)

        for r in range(H):

            a, b = max(0, r - ry), min(H, r + ry + 1)

            out[r * W + c] = (acc[b] - acc[a]) / (2 * ry + 1)

    return out

def _fields(t, W, H):

    sin, hyp = math.sin, math.hypot

    ph = t * 2.3

    def sand(x, y, r):

        return 0.08 + 0.6 * r * r + 0.22 * sin(ph + r * 37.0)

    def kelp(x, y, r):

        return 0.5 + 0.6 * sin(x * 0.5 + 1.7 * sin(y * 0.085 + t * 1.8) + r * 0.7)

    def current(x, y, r):

        return 0.5 + 0.75 * sin(x * 0.42 + y * 0.3 - t * 5.5 + 0.8 * sin(y * 0.17 + t))

    ax, ay = W * (0.30 + 0.08 * sin(t * 0.9)), H * 2 * (0.35 + 0.10 * sin(t * 0.7))

    bx, by = W * (0.72 + 0.08 * sin(t * 0.8 + 1)), H * 2 * (0.62 + 0.10 * sin(t * 0.6 + 2))

    def coral(x, y, r):

        d = min(hyp(x - ax, y - ay), hyp(x - bx, y - by))

        return 0.5 + 0.65 * sin(d * 0.7 - t * 4.5)

    return (sand, kelp, current, coral)

def _mix(t):

    a = 0

    for k, b in enumerate(_BOUNDS):

        if t >= b + _BW:

            a = k + 1

        elif t > b - _BW:

            return k, k + 1, _ease((t - (b - _BW)) / (2 * _BW))

        else:

            break

    return a, None, 0.0

def _detect_truecolor():

    ev = os.environ

    if ev.get("MIMIC_TRUECOLOR") == "0":

        return False

    if ev.get("COLORTERM", "").lower() in ("truecolor", "24bit"):

        return True

    if ev.get("WT_SESSION") or ev.get("KITTY_WINDOW_ID") or ev.get("WEZTERM_EXECUTABLE"):

        return True

    if ev.get("TERM_PROGRAM") in ("iTerm.app", "vscode", "WezTerm", "ghostty", "Hyper"):

        return True

    if os.name == "nt":

        return True

    t = ev.get("TERM", "")

    return "direct" in t or t.startswith("xterm-kitty")

_c256_cache = {}

def _to256(c):

    v = _c256_cache.get(c)

    if v is None:

        r, g, b = c

        v = 16 + 36 * int(r / 255 * 5 + 0.5) + 6 * int(g / 255 * 5 + 0.5) + int(b / 255 * 5 + 0.5)

        _c256_cache[c] = v

    return v

class _KeyWatch:

    """Non-blocking 'any key' detector; restores the tty on exit."""

    def __init__(self, enabled):

        self.enabled = enabled

        self.mode = None

    def __enter__(self):

        if not self.enabled:

            return self

        try:

            if os.name == "nt":

                import msvcrt

                self.ms, self.mode = msvcrt, "nt"

            else:

                import select

                import termios

                import tty

                self.fd = sys.stdin.fileno()

                self.old = termios.tcgetattr(self.fd)

                self.select, self.termios = select, termios

                tty.setcbreak(self.fd)

                self.mode = "posix"

        except Exception:

            self.mode = None

        return self

    def pressed(self):

        try:

            if self.mode == "nt":

                if self.ms.kbhit():

                    while self.ms.kbhit():

                        self.ms.getwch()

                    return True

            elif self.mode == "posix":

                if self.select.select([self.fd], [], [], 0)[0]:

                    os.read(self.fd, 1024)

                    return True

        except Exception:

            pass

        return False

    def __exit__(self, *exc):

        if self.mode == "posix":

            try:

                self.termios.tcsetattr(self.fd, self.termios.TCSADRAIN, self.old)

                self.termios.tcflush(self.fd, self.termios.TCIFLUSH)

            except Exception:

                pass

        return False

# ───────────────────────────── scene ─────────────────────────────────

class _Scene:

    def __init__(self, W, H, scale, tagline, version, ox, oy, truecolor):

        self.W, self.H, self.N = W, H, W * H

        self.ox, self.oy = ox, oy

        N = self.N

        rng = random.Random(1307)

        sx, sy = 2 * scale, scale

        lw, lh = 29 * sx, 7 * sy

        left, top = (W - lw) // 2, max(1, (H - lh) // 2 - 1)

        self.top, self.lh = top, lh

        mask = [0.0] * N

        for li, chh in enumerate("MIMIC"):

            for gy, row in enumerate(_FONT[chh]):

                for gx, v in enumerate(row):

                    if v == "#":

                        x0, y0 = left + (li * 6 + gx) * sx, top + gy * sy

                        for dy in range(sy):

                            for dx in range(sx):

                                mask[(y0 + dy) * W + x0 + dx] = 1.0

        rx, ry = 2 * scale + 1, scale + 1

        glow = _blur(_blur(mask, W, H, rx, ry), W, H, rx, ry)

        gm = max(glow) or 1.0

        self.GLOW = [min(1.0, g / (gm * 0.8)) for g in glow]

        self.MASK = [m > 0 for m in mask]

        cx, cy = (W - 1) / 2, (H - 1) / 2

        self.R, self.DN, self.DW, self.PIG, self.LCOL, self.SA, self.SB = [], [], [], [], [], [], []

        for r in range(H):

            for c in range(W):

                self.R.append(rng.random())

                dx, dy = (c - cx) / (W / 2), (r - cy) / (H / 2)

                self.DN.append(math.hypot(dx, dy) / 1.4142)

                self.DW.append(math.hypot(c - cx, (r - cy) * 2))

                q, j = rng.random(), 0

                while q > _PIG_CUM[j]:

                    j += 1

                jit = 0.85 + 0.3 * rng.random()

                self.PIG.append(tuple(min(255, v * jit) for v in _PIGMENTS[j]))

                self.LCOL.append(_grad((c - left) / (lw - 1)))

                self.SA.append(c * 0.11 + r * 2 * 0.09)

                self.SB.append(c * 0.05 - r * 2 * 0.13)

        try:

            import getpass

            user = (getpass.getuser() or "you").lower()[:14]

        except Exception:

            user = "you"

        self.labels = [(0.3, "sand"), (1.3, "kelp"), (2.3, "current"), (3.2, "coral"), (4.0, user)]

        txt = tagline.upper()

        spaced = " ".join(txt)

        self.tag = spaced if len(spaced) <= W - 6 else txt

        self.version = version

        self.rule_len = min(W - 10, 44)

        if truecolor:

            self.fgseq = lambda c: "\x1b[38;2;%d;%d;%dm" % c

            self.bgseq = lambda c: "\x1b[48;2;%d;%d;%dm" % c

        else:

            self.fgseq = lambda c: "\x1b[38;5;%dm" % _to256(c)

            self.bgseq = lambda c: "\x1b[48;5;%dm" % _to256(c)

    # ---- overlay text helper

    def _put(self, chars, fgs, bgs, row, col, items, fo, pill=True):

        W = self.W

        if not 0 <= row < self.H:

            return

        pb = (int(3 * fo), int(8 * fo), int(10 * fo))

        for k in range(-1 if pill else 0, len(items) + (1 if pill else 0)):

            cc = col + k

            if 0 <= cc < W:

                i = row * W + cc

                if pill:

                    bgs[i] = pb

                if 0 <= k < len(items):

                    chars[i], fgs[i] = items[k]

                elif pill:

                    chars[i] = " "

    def frame(self, t):

        W, H, N = self.W, self.H, self.N

        R, DN, DW, PIG, MASK = self.R, self.DN, self.DW, self.PIG, self.MASK

        LCOL, GLOW, SA, SB = self.LCOL, self.GLOW, self.SA, self.SB

        sin = math.sin

        fields = _fields(t, W, H)

        ia, ib, mx = _mix(t)

        f_a = fields[ia]

        f_b = fields[ib] if ib is not None else None

        wake = t * 1.2

        tr = (t - _T_REVEAL) / _D_REVEAL

        revealing = tr > 0

        u_sh = t - _T_SHOCK

        shock = 0 <= u_sh < 2.4

        front = u_sh * 58.0

        sweeping = 0 <= u_sh < 1.5

        sweep_p = u_sh * (W + 2 * H + 60) / 1.3 - 20

        fo = 1.0 if t < _T_FADE else max(0.0, 1.0 - (t - _T_FADE) / _D_FADE)

        st, st2, breath = t * 0.9, t * 0.6, t * 1.4

        chars = [" "] * N

        fgs = [_BLACK] * N

        bgs = [_BLACK] * N

        i = 0

        for r in range(H):

            y = r * 2.0

            for c in range(W):

                g = (wake - DN[i] * 1.1) * 3.0

                if g <= 0.0:

                    i += 1

                    continue

                bf = (1.0 if g >= 1.0 else g * g * (3.0 - 2.0 * g)) * fo

                rr = R[i]

                ism = MASK[i]

                s = f_a(c, y, rr)

                if f_b is not None:

                    s += (f_b(c, y, rr) - s) * mx

                if s < 0.0:

                    s = 0.0

                elif s > 0.88:

                    s = 0.88

                lc = 0.0

                if revealing:

                    lc = (tr - DN[i] * 0.55) * 2.2222

                    if lc > 0.0:

                        if lc > 1.0:

                            lc = 1.0

                        lc = lc * lc * (3.0 - 2.0 * lc)

                        if ism:

                            tgt = 1.0

                        else:

                            tgt = (0.07 + 0.1 * rr + 0.05 * sin(breath + rr * 20.0)

                                   + 0.5 * min(1.0, GLOW[i] * 1.5))

                        s += (tgt - s) * lc

                    else:

                        lc = 0.0

                if shock and not ism:

                    d = DW[i] - front

                    if d < 0:

                        d = -d

                    if d < 6.0:

                        s += 0.6 * (1.0 - d / 6.0)

                    if s > 0.9:

                        s = 0.9

                if s < 0.1:

                    ch = " "

                elif s < 0.3:

                    ch = "·"

                elif s < 0.52:

                    ch = "•"

                elif s < 0.93:

                    ch = "●"

                else:

                    ch = "█"

                chars[i] = ch

                pr, pg, pb = PIG[i]

                k = (0.22 + 0.78 * s) * bf

                cr, cg, cb = pr * k, pg * k, pb * k

                if ism and lc > 0.0:

                    lr, lg, lb = LCOL[i]

                    if sweeping:

                        h = 1.0 - abs(c + y * 0.5 - sweep_p) / 9.0

                        if h > 0.0:

                            h *= 0.85

                            lr += (255 - lr) * h

                            lg += (255 - lg) * h

                            lb += (255 - lb) * h

                    kk = bf * (0.93 + 0.07 * sin(rr * 30.0 + t * 3.0))

                    cm = lc * lc

                    cr += (lr * kk - cr) * cm

                    cg += (lg * kk - cg) * cm

                    cb += (lb * kk - cb) * cm

                sh = 0.5 + 0.25 * (sin(SA[i] - st) + sin(SB[i] + st2))

                gl = GLOW[i] * lc

                bgs[i] = (int((4 + 6 * sh + 34 * gl) * bf),

                          int((11 + 17 * sh + 9 * gl) * bf),

                          int((15 + 21 * sh + 3 * gl) * bf))

                fgs[i] = (int(cr), int(cg), int(cb))

                i += 1

        # ── overlays ────────────────────────────────────────────────

        # status line: "mimicking  <thing>"

        if t < _T_LABEL_OUT + 0.4:

            k = -1

            for j, (ts, _) in enumerate(self.labels):

                if t >= ts:

                    k = j

            if k >= 0:

                ts, name = self.labels[k]

                if k == 0:

                    text = (_PREFIX + name)[:int((t - ts) * 34)]

                else:

                    text = _PREFIX + name[:int((t - ts) * 30)]

                lf = (1.0 - _clamp((t - _T_LABEL_OUT) / 0.35)) * fo

                if lf > 0 and text:

                    last = k == len(self.labels) - 1

                    ncol = (255, 232, 200) if last else (255, 168, 84)

                    items = []

                    for idx, chh in enumerate(text):

                        base = (110, 140, 145) if idx < len(_PREFIX) else ncol

                        items.append((chh, (int(base[0] * lf), int(base[1] * lf), int(base[2] * lf))))

                    if int(t * 3) % 2 == 0:

                        items.append(("▌", (int(255 * lf), int(140 * lf), int(70 * lf))))

                    col0 = (W - (len(_PREFIX) + len(name))) // 2

                    self._put(chars, fgs, bgs, H - 2, col0, items, lf)

        # rule + tagline

        rule_row = self.top + self.lh + 1

        tag_row = rule_row + 2

        if t >= _T_TAG - 0.2:

            p = _ease((t - (_T_TAG - 0.2)) / 0.7)

            n = int(self.rule_len * p)

            if n > 0:

                col = (255 * 0 + int(190 * fo), int(105 * fo), int(60 * fo))

                self._put(chars, fgs, bgs, rule_row, (W - n) // 2, [("─", col)] * n, fo, pill=False)

        if t >= _T_TAG and tag_row < H:

            L = len(self.tag)

            items = []

            for k, chh in enumerate(self.tag):

                delay = abs(k - L / 2) / L * 0.9

                b = _clamp((t - _T_TAG - delay) / 0.45)

                cr = (255 + (232 - 255) * b) * b * fo

                cg = (140 + (220 - 140) * b) * b * fo

                cb = (70 + (196 - 70) * b) * b * fo

                items.append((chh, (int(cr), int(cg), int(cb))))

            self._put(chars, fgs, bgs, tag_row, (W - L) // 2, items, fo)

        if self.version and t >= _T_TAG + 0.3:

            b = _ease((t - _T_TAG - 0.3) / 0.5) * fo

            v = self.version

            items = [(chh, (int(120 * b), int(150 * b), int(150 * b))) for chh in v]

            self._put(chars, fgs, bgs, H - 2, W - len(v) - 3, items, fo)

        # ── serialise (run-length on colour changes) ───────────────

        fgseq, bgseq = self.fgseq, self.bgseq

        ox, oy = self.ox, self.oy

        out = []

        i = 0

        for r in range(H):

            out.append("\x1b[%d;%dH" % (oy + r + 1, ox + 1))

            pf = pb = None

            for c in range(W):

                ch, bg = chars[i], bgs[i]

                if ch == " ":

                    if bg != pb:

                        out.append(bgseq(bg))

                        pb = bg

                else:

                    fg = fgs[i]

                    if fg != pf:

                        out.append(fgseq(fg))

                        pf = fg

                    if bg != pb:

                        out.append(bgseq(bg))

                        pb = bg

                out.append(ch)

                i += 1

        out.append("\x1b[0m")

        return "".join(out)

# ───────────────────────────── public API ────────────────────────────

def play(tagline="made by ozy", version="", speed=1.0,

         skippable=True, truecolor=None, fps=30):

    out = sys.stdout

    try:

        if not out.isatty():

            return False

    except Exception:

        return False

    size = shutil.get_terminal_size((80, 24))

    cols, rows = size.columns, size.lines

    W, H = min(cols, 128), min(rows, 38)

    if W >= 120 and H >= 26:

        scale = 2

    elif W >= 62 and H >= 16:

        scale = 1

    else:

        return False

    if os.name == "nt":

        os.system("")  # enable ANSI on legacy consoles

    tc = _detect_truecolor() if truecolor is None else truecolor

    scene = _Scene(W, H, scale, tagline, version, (cols - W) // 2, (rows - H) // 2, tc)

    completed = True

    black_bg = scene.bgseq(_BLACK)

    out.write("\x1b[?1049h\x1b[?25l\x1b[?7l\x1b[0m" + black_bg + "\x1b[2J")

    out.flush()

    try:

        with _KeyWatch(skippable and sys.stdin.isatty()) as keys:

            t0 = time.perf_counter()

            dt = 1.0 / fps

            while True:

                now = time.perf_counter()

                t = (now - t0) * speed

                if t >= _T_END:

                    break

                if keys.pressed():

                    completed = False

                    break

                out.write("\x1b[?2026h" + scene.frame(t) + "\x1b[?2026l")

                out.flush()

                spare = dt - (time.perf_counter() - now)

                if spare > 0:

                    time.sleep(spare)

    finally:

        out.write("\x1b[0m\x1b[?7h\x1b[?25h\x1b[?1049l")

        out.flush()

    return completed


# ──────────────────────── mimic configuration ──────────────────────

API_BASE = "https://discord.com/api/v10"
GATEWAY_URL = "wss://gateway.discord.gg/?v=10&encoding=json"
BOT_UA = "DiscordBot (https://discord.com, 1.0)"
BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
MAX_ATTACHMENT_BYTES = 8 * 1024 * 1024
MESSAGE_CHANNEL_TYPES = {0, 5, 10, 11, 12}

CLOSE_CODE_MEANINGS = {
    4000: "unknown error",
    4001: "unknown opcode",
    4002: "decode error",
    4003: "not authenticated",
    4004: "authentication failed",
    4005: "already authenticated",
    4007: "invalid seq",
    4008: "rate limited",
    4009: "session timed out",
    4010: "invalid shard",
    4011: "sharding required",
    4012: "invalid API version",
    4013: "invalid intents",
    4014: "disallowed intent",
}

REQUIRED_403_NOTE = (
    "50013 means the bot lacks the permission. 50001 means it has no access to that "
    "server at all. If it is 50001, the token belongs to a different application than "
    "the bot in the server, or the bot was kicked."
)

DEBUG_MODE = "--debug" in sys.argv
DIAG_MODE = "--diag" in sys.argv


class MimicError(RuntimeError):
    pass


# ───────────────────────── intro-matched UI ──────────────────────────

def _ui_color_enabled():
    if DIAG_MODE:
        return False
    if os.environ.get("NO_COLOR") or os.environ.get("MIMIC_NO_COLOR") == "1":
        return False
    try:
        return bool(sys.stdout.isatty())
    except Exception:
        return False


_UI_TC = _detect_truecolor() if not DIAG_MODE else False
_UI_RGB = _ui_color_enabled()


def _rgb(c, bg=False):
    if not _UI_RGB:
        return ""
    if bg:
        return f"\x1b[48;2;{c[0]};{c[1]};{c[2]}m" if _UI_TC else f"\x1b[48;5;{_to256(c)}m"
    return f"\x1b[38;2;{c[0]};{c[1]};{c[2]}m" if _UI_TC else f"\x1b[38;5;{_to256(c)}m"


_RESET = "\x1b[0m" if _UI_RGB else ""
_C_SAND = (255, 243, 214)
_C_AMBER = (255, 178, 96)
_C_EMBER = (214, 92, 48)
_C_CORAL = (240, 84, 84)
_C_MINT = (76, 198, 168)
_C_SLATE = (120, 150, 150)
_C_BORDER = (190, 105, 60)


def _paint(text, fg=None, bg=None):
    if not _UI_RGB or not text:
        return text
    prefix = ""
    if bg is not None:
        prefix += _rgb(bg, bg=True)
    if fg is not None:
        prefix += _rgb(fg, bg=False)
    return f"{prefix}{text}{_RESET}"


def print_header(title, subtitle=""):
    if DIAG_MODE:
        print(f"=== {title} ===")
        return
    cols = shutil.get_terminal_size((80, 24)).columns
    w = max(36, min(cols - 2, 72))
    rule = _paint("─" * w, fg=_C_BORDER)
    print(rule)
    print(f"  {_paint('MIMIC', fg=_C_EMBER)}  {_paint('·', fg=_C_SLATE)}  {_paint(title, fg=_C_SAND)}")
    if subtitle:
        print(f"  {_paint(subtitle, fg=_C_SLATE)}")
    print(rule)


def print_step(step_num, total_steps, label):
    if DIAG_MODE:
        print(f"[{step_num}/{total_steps}] {label}")
        return
    tag = _paint(f"[{step_num}/{total_steps}]", fg=_C_AMBER)
    print(f"{tag} {_paint(label, fg=_C_SAND)}")


def print_ok(msg):
    if DIAG_MODE:
        print(f"OK: {msg}")
        return
    print(f"  {_paint('+', fg=_C_MINT)} {_paint(msg, fg=_C_SAND)}")


def print_warn(msg):
    if DIAG_MODE:
        print(f"WARN: {msg}")
        return
    print(f"  {_paint('!', fg=_C_AMBER)} {_paint(msg, fg=_C_AMBER)}")


def print_err(msg):
    if DIAG_MODE:
        print(f"ERR: {msg}")
        return
    print(f"  {_paint('x', fg=_C_CORAL)} {_paint(msg, fg=_C_CORAL)}")


def mask_token(tok):
    if not tok:
        return "<empty>"
    if len(tok) <= 10:
        return "*" * len(tok)
    return f"{tok[:6]}...{tok[-4:]}"


def box_confirm(title, lines):
    if DIAG_MODE:
        for ln in lines:
            print(ln)
        return input("Confirm [y/N]: ").strip().lower() in ("y", "yes")
    cols = shutil.get_terminal_size((80, 24)).columns
    max_w = max(16, min(cols - 6, 76))
    content_w = max([len(title)] + [len(x) for x in lines] + [28])
    width = min(content_w, max_w)

    def _clip(s):
        return s if len(s) <= width else s[: max(0, width - 1)] + "…"

    top_bar = _paint("╭" + "─" * (width + 2) + "╮", fg=_C_BORDER)
    mid_bar = _paint("├" + "─" * (width + 2) + "┤", fg=_C_BORDER)
    bot_bar = _paint("╰" + "─" * (width + 2) + "╯", fg=_C_BORDER)
    pipe = _paint("│", fg=_C_BORDER)

    print(top_bar)
    print(f"{pipe} {_paint(_clip(title).ljust(width), fg=_C_CORAL)} {pipe}")
    print(mid_bar)
    for ln in lines:
        clipped = _clip(ln).ljust(width)
        print(f"{pipe} {_paint(clipped, fg=_C_SAND)} {pipe}")
    print(bot_bar)
    prompt_lbl = _paint("Proceed? [y/N]: ", fg=_C_AMBER)
    ans = input(prompt_lbl).strip().lower()
    return ans in ("y", "yes")


def progress_line(label, current, total):
    if DIAG_MODE or not sys.stdout.isatty():
        if current == total or current == 1 or current % 10 == 0:
            print(f"{label}: {current}/{total}")
        return
    total_safe = max(1, total)
    pct = int(min(100, (current / total_safe) * 100))
    bar_w = 18
    filled = int(round((pct / 100.0) * bar_w))
    bar = _paint("─" * filled, fg=_C_AMBER) + _paint("·" * (bar_w - filled), fg=_C_SLATE)
    line = f"\r  {_paint(label, fg=_C_SAND)} [{bar}] {_paint(f'{pct:3d}%', fg=_C_AMBER)} ({current}/{total})"
    sys.stdout.write(line)
    if current >= total:
        sys.stdout.write("\n")
    sys.stdout.flush()


class Spinner:
    def __init__(self, label):
        self.label = label
        self._stop = threading.Event()
        self._thread = None
        self._active = not DIAG_MODE and sys.stdout.isatty()

    def _run(self):
        frames = ("·", "•", "●", "•")
        idx = 0
        while not self._stop.is_set():
            glyph = _paint(frames[idx % len(frames)], fg=_C_AMBER)
            txt = _paint(self.label, fg=_C_SLATE)
            sys.stdout.write(f"\r  {glyph} {txt}")
            sys.stdout.flush()
            idx += 1
            time.sleep(0.11)

    def __enter__(self):
        if self._active:
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self._active:
            self._stop.set()
            if self._thread:
                self._thread.join(timeout=0.3)
            sys.stdout.write("\r" + " " * (len(self.label) + 10) + "\r")
            sys.stdout.flush()
        return False


def prompt_hidden_token(prompt_text):
    styled = _paint(prompt_text, fg=_C_AMBER) if _UI_RGB else prompt_text
    if sys.stdin.isatty():
        raw = getpass.getpass(styled)
    else:
        raw = input(styled)
    return normalize_token(raw)


def prompt_line(prompt_text):
    styled = _paint(prompt_text, fg=_C_AMBER) if _UI_RGB else prompt_text
    return input(styled)


def normalize_token(raw):
    if raw is None:
        raw = ""
    tok = raw.strip()
    if tok.lower().startswith("bot "):
        tok = tok[4:].strip()
    return raw, tok


def decode_token_user_id(tok):
    try:
        parts = tok.split(".")
        if not parts or not parts[0]:
            return None
        seg = parts[0]
        pad = "=" * ((4 - len(seg) % 4) % 4)
        decoded = base64.b64decode(seg + pad, validate=False).decode("utf-8", errors="replace")
        digits = "".join(ch for ch in decoded if ch.isdigit())
        return digits or decoded
    except Exception:
        return None


def token_fingerprint(raw, tok, auth_header_val):
    segments = tok.split(".")
    seg_lens = [len(s) for s in segments]
    non_print = [repr(ch) for ch in raw if ord(ch) < 32 or ord(ch) == 127]
    has_lead_trail_ws = raw != raw.strip()
    inner_ws = any(ch.isspace() for ch in raw.strip())
    starts_bot = raw.lstrip().lower().startswith("bot ")
    expected_hdr = "Bot " + tok
    return {
        "raw_repr": repr(raw),
        "tok_repr": repr(tok),
        "length": len(tok),
        "sha256_16": hashlib.sha256(tok.encode("utf-8", errors="replace")).hexdigest()[:16],
        "lead_trail_ws": has_lead_trail_ws,
        "inner_ws": inner_ws,
        "starts_with_bot_prefix": starts_bot,
        "non_printable": non_print,
        "dot_segments": len(segments),
        "segment_lengths": seg_lens,
        "header_repr": repr(auth_header_val),
        "header_sha256_16": hashlib.sha256(auth_header_val.encode("utf-8", errors="replace")).hexdigest()[:16],
        "header_equals_bot_plus_tok": auth_header_val == expected_hdr,
        "decoded_id": decode_token_user_id(tok),
    }


# ─────────────────────── local user token finder ─────────────────────

def _dpapi_decrypt(blob):
    if os.name != "nt" or not blob:
        return None
    try:
        class DATA_BLOB(ctypes.Structure):
            _fields_ = [("cbData", ctypes.c_uint), ("pbData", ctypes.POINTER(ctypes.c_char))]

        in_buf = ctypes.create_string_buffer(blob)
        in_blob = DATA_BLOB(len(blob), in_buf)
        out_blob = DATA_BLOB()
        ok = ctypes.windll.crypt32.CryptUnprotectData(
            ctypes.byref(in_blob), None, None, None, None, 0, ctypes.byref(out_blob)
        )
        if not ok:
            return None
        try:
            return ctypes.string_at(out_blob.pbData, out_blob.cbData)
        finally:
            ctypes.windll.kernel32.LocalFree(out_blob.pbData)
    except Exception:
        return None


def _discord_storage_roots():
    roots = []
    if os.name == "nt":
        appdata = os.environ.get("APPDATA") or os.path.expanduser("~\\AppData\\Roaming")
        localapp = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~\\AppData\\Local")
        for base in (appdata, localapp):
            for name in ("discord", "discordptb", "discordcanary", "discorddevelopment"):
                roots.append(os.path.join(base, name))
    elif sys.platform == "darwin":
        sup = os.path.expanduser("~/Library/Application Support")
        for name in ("discord", "discordptb", "discordcanary", "discorddevelopment"):
            roots.append(os.path.join(sup, name))
    else:
        cfg = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
        for name in ("discord", "discordptb", "discordcanary", "discorddevelopment"):
            roots.append(os.path.join(cfg, name))
    return roots


def _scan_leveldb_for_tokens(ldb_dir, master_key=None):
    found = []
    if not os.path.isdir(ldb_dir):
        return found
    token_re = re.compile(rb"[A-Za-z0-9_\-]{20,}\.[A-Za-z0-9_\-]{5,}\.[A-Za-z0-9_\-]{10,}")
    enc_re = re.compile(rb"dQw4w9WgXcQ:([A-Za-z0-9+/=]+)")
    for fname in os.listdir(ldb_dir):
        if not fname.endswith((".ldb", ".log")):
            continue
        fpath = os.path.join(ldb_dir, fname)
        try:
            with open(fpath, "rb") as f:
                data = f.read()
        except Exception:
            continue

        for m in token_re.finditer(data):
            cand = m.group(0).decode("ascii", errors="ignore").strip()
            if cand and cand not in found:
                found.append(cand)

        for m in enc_re.finditer(data):
            try:
                raw_enc = base64.b64decode(m.group(1))
                if len(raw_enc) > 15 and master_key is not None:
                    try:
                        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
                        nonce = raw_enc[3:15]
                        ct = raw_enc[15:]
                        pt = AESGCM(master_key).decrypt(nonce, ct, None).decode("utf-8", errors="ignore")
                        if pt and pt not in found:
                            found.append(pt)
                    except Exception:
                        pass
            except Exception:
                continue
    return found


def find_local_user_token():
    for root in _discord_storage_roots():
        if not os.path.isdir(root):
            continue
        master_key = None
        local_state = os.path.join(root, "Local State")
        if os.path.isfile(local_state) and os.name == "nt":
            try:
                with open(local_state, "r", encoding="utf-8", errors="ignore") as f:
                    st = json.load(f)
                enc_key_b64 = st.get("os_crypt", {}).get("encrypted_key")
                if enc_key_b64:
                    enc_key = base64.b64decode(enc_key_b64)
                    if enc_key.startswith(b"DPAPI"):
                        master_key = _dpapi_decrypt(enc_key[5:])
            except Exception:
                master_key = None

        ldb = os.path.join(root, "Local Storage", "leveldb")
        candidates = _scan_leveldb_for_tokens(ldb, master_key=master_key)
        for cand in candidates:
            _, tok = normalize_token(cand)
            if tok:
                return tok
    return None


# ───────────────────────── HTTP client ───────────────────────────────

def format_discord_error(resp, default_msg="Request failed"):
    status = resp.status_code
    code = None
    msg = ""
    try:
        j = resp.json()
        if isinstance(j, dict):
            code = j.get("code")
            msg = str(j.get("message") or "")
    except Exception:
        msg = (resp.text or "")[:300]

    if status == 401:
        detail = "401: token not accepted"
    elif status == 403:
        print_warn(REQUIRED_403_NOTE)
        if code == 50013 or str(code) == "50013":
            detail = "403 (code 50013): bot is in the server, lacks the permission"
        elif code == 50001 or str(code) == "50001":
            detail = "403 (code 50001): bot has no access to that server at all (wrong application, kicked, or never joined)"
        else:
            detail = f"403 (code {code if code is not None else 'none'}): {msg or default_msg}"
    elif status == 404:
        detail = f"404: wrong id, or no access ({msg})" if msg else "404: wrong id, or no access"
    else:
        detail = f"HTTP {status}" + (f" (code {code})" if code is not None else "") + (f": {msg}" if msg else "")
    return detail


class DiscordClient:
    def __init__(self, token, is_bot):
        self.is_bot = is_bot
        self.token = token
        self.s = requests.Session()
        self.s.headers["User-Agent"] = BOT_UA if is_bot else BROWSER_UA
        if is_bot:
            auth_val = "Bot " + token
            self.s.headers["Authorization"] = auth_val
            expected = "Bot " + token
            if self.s.headers["Authorization"] != expected:
                raise MimicError(
                    f"Authorization header mismatch: got {self.s.headers['Authorization']!r}, expected {expected!r}"
                )
        else:
            self.s.headers["Authorization"] = token

    def request(self, method, path, *, json_body=None, data=None, files=None, params=None, allow_404=False):
        url = path if path.startswith("http") else f"{API_BASE}{path}"
        max_retries = 7
        for attempt in range(max_retries + 1):
            headers = {}
            if json_body is not None:
                headers["Content-Type"] = "application/json"
            resp = self.s.request(
                method,
                url,
                json=json_body if json_body is not None else None,
                data=data,
                files=files,
                params=params,
                headers=headers,
                timeout=30,
            )
            if resp.status_code == 429:
                if attempt >= max_retries:
                    return resp
                retry_after = 1.0
                try:
                    body = resp.json()
                    if isinstance(body, dict) and "retry_after" in body:
                        retry_after = float(body["retry_after"])
                except Exception:
                    hdr = resp.headers.get("Retry-After")
                    if hdr:
                        try:
                            retry_after = float(hdr)
                        except Exception:
                            pass
                time.sleep(max(0.05, retry_after + 0.25))
                continue

            if 500 <= resp.status_code < 600:
                if attempt >= max_retries:
                    return resp
                time.sleep(1.5 * (attempt + 1))
                continue

            if resp.status_code == 404 and allow_404:
                return resp

            return resp
        return resp


# ─────────────────────── raw TLS WebSocket ───────────────────────────

class DiscordGateway:
    GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

    def __init__(self, raw_token):
        self.raw_token = raw_token
        self.sock = None
        self.tls = None
        self._stop = threading.Event()
        self._hb_thread = None
        self._recv_thread = None
        self._ready_event = threading.Event()
        self.seq = None
        self.close_code = None
        self.session_id = None
        self.resume_gateway_url = None
        self.last_error = None
        self.observed_frames = []
        self._closed = False
        atexit.register(self.close)

    def _ws_key(self):
        return base64.b64encode(os.urandom(16)).decode("ascii")

    def _connect_tls(self):
        host = "gateway.discord.gg"
        port = 443
        path = "/?v=10&encoding=json"
        ctx = ssl.create_default_context()
        raw_sock = socket.create_connection((host, port), timeout=10.0)
        tls_sock = ctx.wrap_socket(raw_sock, server_hostname=host)
        tls_sock.settimeout(2.0)

        key = self._ws_key()
        req = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {host}\r\n"
            f"Upgrade: websocket\r\n"
            f"Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n"
            f"User-Agent: {BOT_UA}\r\n\r\n"
        ).encode("ascii")
        tls_sock.sendall(req)

        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = tls_sock.recv(4096)
            if not chunk:
                raise MimicError("WebSocket handshake closed before HTTP response completed")
            buf += chunk
        header_part, rest = buf.split(b"\r\n\r\n", 1)
        status_line = header_part.split(b"\r\n", 1)[0].decode("latin1")
        if " 101 " not in status_line:
            raise MimicError(f"WebSocket handshake failed: {status_line}")

        expected_accept = base64.b64encode(
            hashlib.sha1((key + self.GUID).encode("ascii")).digest()
        ).decode("ascii")
        accept_val = ""
        for line in header_part.split(b"\r\n")[1:]:
            if b":" in line:
                k, v = line.split(b":", 1)
                if k.strip().lower() == b"sec-websocket-accept":
                    accept_val = v.strip().decode("latin1")
        if accept_val != expected_accept:
            raise MimicError("WebSocket Sec-WebSocket-Accept mismatch")

        self.sock = raw_sock
        self.tls = tls_sock
        return rest

    def _recv_exact(self, n, initial_buf):
        buf = bytearray(initial_buf)
        while len(buf) < n:
            chunk = self.tls.recv(max(4096, n - len(buf)))
            if not chunk:
                raise EOFError("Socket closed mid-frame")
            buf.extend(chunk)
        out = bytes(buf[:n])
        del buf[:n]
        return out, bytes(buf)

    def _send_frame(self, opcode, payload_bytes):
        if self._closed or not self.tls:
            return
        mask_key = os.urandom(4)
        masked = bytes(b ^ mask_key[i % 4] for i, b in enumerate(payload_bytes))
        length = len(payload_bytes)
        header = bytearray()
        header.append(0x80 | (opcode & 0x0F))
        if length < 126:
            header.append(0x80 | length)
        elif length < 65536:
            header.append(0x80 | 126)
            header.extend(struct.pack("!H", length))
        else:
            header.append(0x80 | 127)
            header.extend(struct.pack("!Q", length))
        header.extend(mask_key)
        self.tls.sendall(bytes(header) + masked)

    def send_json(self, obj):
        raw = json.dumps(obj, separators=(",", ":")).encode("utf-8")
        self._send_frame(0x1, raw)

    def _read_one_frame(self, buf):
        hdr, buf = self._recv_exact(2, buf)
        b1, b2 = hdr[0], hdr[1]
        opcode = b1 & 0x0F
        masked = bool(b2 & 0x80)
        length = b2 & 0x7F
        if length == 126:
            ext, buf = self._recv_exact(2, buf)
            length = struct.unpack("!H", ext)[0]
        elif length == 127:
            ext, buf = self._recv_exact(8, buf)
            length = struct.unpack("!Q", ext)[0]
        mask_key = b""
        if masked:
            mask_key, buf = self._recv_exact(4, buf)
        payload, buf = self._recv_exact(length, buf)
        if masked:
            payload = bytes(b ^ mask_key[i % 4] for i, b in enumerate(payload))
        return opcode, payload, buf

    def _heartbeat_loop(self, interval_sec):
        while not self._stop.is_set():
            if self._stop.wait(interval_sec):
                break
            try:
                self.send_json({"op": 1, "d": self.seq})
            except Exception:
                break

    def _handle_gateway_payload(self, obj):
        if not isinstance(obj, dict):
            return
        op = obj.get("op")
        s = obj.get("s")
        t = obj.get("t")
        d = obj.get("d")
        if s is not None:
            self.seq = s
        self.observed_frames.append(obj)

        if op == 1:
            try:
                self.send_json({"op": 1, "d": self.seq})
            except Exception:
                pass
        elif op == 9:
            if not self._ready_event.is_set():
                self._send_identify()
        elif op == 0 and t == "READY":
            if isinstance(d, dict):
                self.session_id = d.get("session_id")
                self.resume_gateway_url = d.get("resume_gateway_url")
            self._ready_event.set()

    def _send_identify(self):
        payload = {
            "op": 2,
            "d": {
                "token": self.raw_token,
                "intents": 1,
                "properties": {
                    "os": platform.system().lower() or "unknown",
                    "browser": "mimic",
                    "device": "mimic",
                },
                "presence": {
                    "status": "online",
                    "since": 0,
                    "activities": [],
                    "afk": False,
                },
            },
        }
        self.send_json(payload)

    def _recv_loop(self, initial_buf):
        buf = initial_buf
        while not self._stop.is_set():
            try:
                opcode, payload, buf = self._read_one_frame(buf)
            except socket.timeout:
                continue
            except Exception as exc:
                if not self._stop.is_set():
                    self.last_error = str(exc)
                break

            if opcode == 0x8:
                code = None
                if len(payload) >= 2:
                    code = struct.unpack("!H", payload[:2])[0]
                self.close_code = code
                try:
                    self._send_frame(0x8, payload[:2] if code is not None else b"")
                except Exception:
                    pass
                self._stop.set()
                break
            elif opcode == 0x9:
                try:
                    self._send_frame(0xA, payload)
                except Exception:
                    pass
            elif opcode == 0x1:
                try:
                    obj = json.loads(payload.decode("utf-8", errors="replace"))
                    self._handle_gateway_payload(obj)
                except Exception:
                    pass

    def start_and_wait_ready(self, timeout=8.0):
        try:
            initial_buf = self._connect_tls()
            opcode, payload, buf = self._read_one_frame(initial_buf)
            if opcode != 0x1:
                raise MimicError(f"Expected HELLO text frame, got opcode {opcode}")
            hello = json.loads(payload.decode("utf-8", errors="replace"))
            if hello.get("op") != 10 or not isinstance(hello.get("d"), dict):
                raise MimicError(f"Unexpected HELLO payload: {hello!r}")
            hb_ms = hello["d"].get("heartbeat_interval", 41250)
            hb_sec = max(0.5, float(hb_ms) / 1000.0)

            self._recv_thread = threading.Thread(target=self._recv_loop, args=(buf,), daemon=True)
            self._recv_thread.start()

            self._hb_thread = threading.Thread(target=self._heartbeat_loop, args=(hb_sec,), daemon=True)
            self._hb_thread.start()

            self._send_identify()
            ready_ok = self._ready_event.wait(timeout=timeout)
            if not ready_ok:
                if self.close_code is not None:
                    meaning = CLOSE_CODE_MEANINGS.get(self.close_code, "unknown close code")
                    print_err(f"Gateway closed with code {self.close_code} ({meaning})")
                elif self.last_error:
                    print_err(f"Gateway error before READY: {self.last_error}")
                else:
                    print_warn("Gateway timed out waiting for READY within 8s")
                return False
            return True
        except Exception as exc:
            self.last_error = str(exc)
            if self.close_code is not None:
                meaning = CLOSE_CODE_MEANINGS.get(self.close_code, "unknown close code")
                print_err(f"Gateway failed with close code {self.close_code} ({meaning}): {exc}")
            else:
                print_err(f"Gateway failed: {exc}")
            return False

    def close(self):
        if self._closed:
            return
        self._closed = True
        self._stop.set()
        try:
            if self.tls:
                self._send_frame(0x8, struct.pack("!H", 1000))
        except Exception:
            pass
        try:
            if self.tls:
                self.tls.close()
        except Exception:
            pass
        try:
            if self.sock:
                self.sock.close()
        except Exception:
            pass


# ─────────────────────── source reading & backup ─────────────────────

def parse_guild_or_invite(user_input, user_client):
    s = user_input.strip()
    if s.isdigit():
        return s
    code = s
    if "discord.gg/" in s or "discordapp.com/invite/" in s or "discord.com/invite/" in s:
        parsed = urllib.parse.urlparse(s if "://" in s else "https://" + s)
        parts = [p for p in parsed.path.split("/") if p]
        if parts:
            code = parts[-1]
    resp = user_client.request("GET", f"/invites/{code}", params={"with_counts": "true"})
    if resp.status_code != 200:
        raise MimicError(f"Failed to resolve invite '{s}': {format_discord_error(resp)}")
    data = resp.json()
    guild = data.get("guild") if isinstance(data, dict) else None
    gid = str(guild.get("id")) if isinstance(guild, dict) and guild.get("id") else None
    if not gid:
        raise MimicError(f"Invite '{s}' did not return a guild id")
    return gid


def download_to_data_uri(url, session):
    if not url:
        return None
    try:
        r = session.get(url, timeout=20, stream=True)
        if r.status_code != 200:
            return None
        chunks = []
        total = 0
        for ch in r.iter_content(chunk_size=65536):
            if not ch:
                continue
            total += len(ch)
            if total > MAX_ATTACHMENT_BYTES:
                return None
            chunks.append(ch)
        raw = b"".join(chunks)
        ctype = (r.headers.get("Content-Type") or "application/octet-stream").split(";")[0].strip()
        b64 = base64.b64encode(raw).decode("ascii")
        return f"data:{ctype};base64,{b64}"
    except Exception:
        return None


def guild_asset_url(guild_id, asset_hash, kind):
    if not asset_hash:
        return None
    ext = "gif" if str(asset_hash).startswith("a_") else "png"
    return f"https://cdn.discordapp.com/{kind}/{guild_id}/{asset_hash}.{ext}?size=1024"


def emoji_cdn_url(emoji):
    eid = emoji.get("id")
    if not eid:
        return None
    ext = "gif" if emoji.get("animated") else "png"
    return f"https://cdn.discordapp.com/emojis/{eid}.{ext}?size=1024"


def sticker_cdn_url(sticker):
    sid = sticker.get("id")
    fmt = sticker.get("format_type")
    if not sid or fmt == 3:
        return None
    ext = "gif" if fmt == 4 else "png"
    return f"https://media.discordapp.net/stickers/{sid}.{ext}?size=1024"


def fetch_channel_messages(user_client, channel_id):
    collected = []
    before = None
    while len(collected) < 100:
        needed = min(100, 100 - len(collected))
        params = {"limit": str(needed)}
        if before:
            params["before"] = str(before)
        resp = user_client.request("GET", f"/channels/{channel_id}/messages", params=params)
        if resp.status_code != 200:
            print_warn(f"Could not fetch messages for channel {channel_id}: {format_discord_error(resp)}")
            break
        batch = resp.json()
        if not isinstance(batch, list) or not batch:
            break
        collected.extend(batch)
        before = batch[-1].get("id")
        if len(batch) < needed or not before:
            break

    collected.reverse()
    out_msgs = []
    for m in collected[:100]:
        author = m.get("author") or {}
        display_name = (
            (m.get("member") or {}).get("nick")
            or author.get("global_name")
            or author.get("username")
            or "Unknown"
        )
        aid = author.get("id")
        ahash = author.get("avatar")
        if aid and ahash:
            aext = "gif" if str(ahash).startswith("a_") else "png"
            avatar_url = f"https://cdn.discordapp.com/avatars/{aid}/{ahash}.{aext}?size=256"
        else:
            avatar_url = None

        att_items = []
        for att in m.get("attachments") or []:
            size_val = att.get("size")
            if isinstance(size_val, int) and size_val > MAX_ATTACHMENT_BYTES:
                continue
            aurl = att.get("url")
            if not aurl:
                continue
            try:
                ar = user_client.s.get(aurl, timeout=20, stream=True)
                if ar.status_code != 200:
                    continue
                chunks = []
                tot = 0
                too_big = False
                for ch in ar.iter_content(chunk_size=65536):
                    if not ch:
                        continue
                    tot += len(ch)
                    if tot > MAX_ATTACHMENT_BYTES:
                        too_big = True
                        break
                    chunks.append(ch)
                if too_big:
                    continue
                att_items.append({
                    "filename": att.get("filename") or "attachment.bin",
                    "content_type": att.get("content_type"),
                    "data_base64": base64.b64encode(b"".join(chunks)).decode("ascii"),
                })
            except Exception:
                continue

        out_msgs.append({
            "author_name": display_name,
            "avatar_url": avatar_url,
            "content": m.get("content") or "",
            "embeds": m.get("embeds") or [],
            "timestamp": m.get("timestamp"),
            "attachments": att_items,
        })
    return out_msgs


def read_source_guild(user_client, guild_id, include_messages):
    with Spinner(f"Reading source guild {guild_id}"):
        g_resp = user_client.request("GET", f"/guilds/{guild_id}", params={"with_counts": "true"})
        if g_resp.status_code != 200:
            raise MimicError(f"Failed to read source guild {guild_id}: {format_discord_error(g_resp)}")
        guild_info = g_resp.json()

        ch_resp = user_client.request("GET", f"/guilds/{guild_id}/channels")
        channels = ch_resp.json() if ch_resp.status_code == 200 and isinstance(ch_resp.json(), list) else []

        rl_resp = user_client.request("GET", f"/guilds/{guild_id}/roles")
        roles = rl_resp.json() if rl_resp.status_code == 200 and isinstance(rl_resp.json(), list) else []

        em_resp = user_client.request("GET", f"/guilds/{guild_id}/emojis")
        emojis = em_resp.json() if em_resp.status_code == 200 and isinstance(em_resp.json(), list) else []

        st_resp = user_client.request("GET", f"/guilds/{guild_id}/stickers")
        stickers_raw = st_resp.json() if st_resp.status_code == 200 and isinstance(st_resp.json(), list) else []

    backup = {
        "guild": {
            "id": str(guild_info.get("id", guild_id)),
            "name": guild_info.get("name", ""),
            "icon_data_uri": download_to_data_uri(
                guild_asset_url(guild_id, guild_info.get("icon"), "icons"), user_client.s
            ),
            "banner_data_uri": download_to_data_uri(
                guild_asset_url(guild_id, guild_info.get("banner"), "banners"), user_client.s
            ),
            "splash_data_uri": download_to_data_uri(
                guild_asset_url(guild_id, guild_info.get("splash"), "splashes"), user_client.s
            ),
        },
        "roles": roles,
        "channels": channels,
        "emojis": [],
        "stickers": [],
        "messages": {},
    }

    for em in emojis:
        uri = download_to_data_uri(emoji_cdn_url(em), user_client.s)
        backup["emojis"].append({
            "id": str(em.get("id")),
            "name": em.get("name"),
            "animated": bool(em.get("animated")),
            "roles": em.get("roles") or [],
            "image_data_uri": uri,
        })

    for st in stickers_raw:
        if st.get("format_type") == 3:
            continue
        uri = download_to_data_uri(sticker_cdn_url(st), user_client.s)
        backup["stickers"].append({
            "id": str(st.get("id")),
            "name": st.get("name"),
            "description": st.get("description") or "",
            "tags": st.get("tags") or "mimic",
            "format_type": st.get("format_type"),
            "image_data_uri": uri,
        })

    if include_messages:
        msg_chans = [c for c in channels if c.get("type") in MESSAGE_CHANNEL_TYPES]
        total_c = len(msg_chans)
        for idx, ch in enumerate(msg_chans, start=1):
            cid = str(ch.get("id"))
            progress_line("Fetching channel messages", idx, max(1, total_c))
            backup["messages"][cid] = fetch_channel_messages(user_client, cid)

    backup_path = f"guild_{guild_id}_backup.json"
    with open(backup_path, "w", encoding="utf-8") as f:
        json.dump(backup, f, indent=2)
    return backup, backup_path


# ─────────────────────── wipe & rebuild ──────────────────────────────

def wipe_target_guild(bot_client, target_id, stats):
    r = bot_client.request("GET", f"/guilds/{target_id}/channels")
    if r.status_code == 200 and isinstance(r.json(), list):
        chans = r.json()
        for idx, ch in enumerate(chans, start=1):
            progress_line("Deleting channels", idx, len(chans))
            dr = bot_client.request("DELETE", f"/channels/{ch['id']}", allow_404=True)
            if dr.status_code not in (200, 204, 404):
                stats["skipped"] += 1
                print_warn(f"Skip delete channel {ch.get('name')} ({ch.get('id')}): {format_discord_error(dr)}")
            time.sleep(0.12)

    r = bot_client.request("GET", f"/guilds/{target_id}/emojis")
    if r.status_code == 200 and isinstance(r.json(), list):
        ems = r.json()
        for idx, em in enumerate(ems, start=1):
            progress_line("Deleting emojis", idx, len(ems))
            dr = bot_client.request("DELETE", f"/guilds/{target_id}/emojis/{em['id']}", allow_404=True)
            if dr.status_code not in (200, 204, 404):
                stats["skipped"] += 1
                print_warn(f"Skip delete emoji {em.get('name')}: {format_discord_error(dr)}")
            time.sleep(0.12)

    r = bot_client.request("GET", f"/guilds/{target_id}/stickers")
    if r.status_code == 200 and isinstance(r.json(), list):
        sts = r.json()
        for idx, st in enumerate(sts, start=1):
            progress_line("Deleting stickers", idx, len(sts))
            dr = bot_client.request("DELETE", f"/guilds/{target_id}/stickers/{st['id']}", allow_404=True)
            if dr.status_code not in (200, 204, 404):
                stats["skipped"] += 1
                print_warn(f"Skip delete sticker {st.get('name')}: {format_discord_error(dr)}")
            time.sleep(0.12)

    r = bot_client.request("GET", f"/guilds/{target_id}/roles")
    if r.status_code == 200 and isinstance(r.json(), list):
        roles = [
            rl for rl in r.json()
            if str(rl.get("id")) != str(target_id) and not rl.get("managed")
        ]
        for idx, rl in enumerate(roles, start=1):
            progress_line("Deleting roles", idx, len(roles))
            dr = bot_client.request("DELETE", f"/guilds/{target_id}/roles/{rl['id']}", allow_404=True)
            if dr.status_code not in (200, 204, 404):
                stats["skipped"] += 1
                print_warn(f"Skip delete role {rl.get('name')}: {format_discord_error(dr)}")
            time.sleep(0.12)

    r = bot_client.request("GET", f"/guilds/{target_id}/invites")
    if r.status_code == 200 and isinstance(r.json(), list):
        invs = r.json()
        for idx, inv in enumerate(invs, start=1):
            progress_line("Revoking invites", idx, len(invs))
            code = inv.get("code")
            if code:
                dr = bot_client.request("DELETE", f"/invites/{code}", allow_404=True)
                if dr.status_code not in (200, 204, 404):
                    stats["skipped"] += 1
                    print_warn(f"Skip revoke invite {code}: {format_discord_error(dr)}")
            time.sleep(0.12)


def _print_counts(stats):
    c_txt = _paint(str(stats["created"]), fg=_C_MINT)
    s_txt = _paint(str(stats["skipped"]), fg=_C_AMBER if stats["skipped"] else _C_SLATE)
    print(f"  {_paint('Counts', fg=_C_SLATE)} -> created: {c_txt} | skipped: {s_txt}")


def rebuild_target_guild(bot_client, target_id, backup, stats):
    ginfo = backup.get("guild") or {}
    gname = ginfo.get("name") or "Cloned Server"
    full_patch = {"name": gname}
    if ginfo.get("icon_data_uri"):
        full_patch["icon"] = ginfo["icon_data_uri"]
    if ginfo.get("banner_data_uri"):
        full_patch["banner"] = ginfo["banner_data_uri"]
    if ginfo.get("splash_data_uri"):
        full_patch["splash"] = ginfo["splash_data_uri"]

    pr = bot_client.request("PATCH", f"/guilds/{target_id}", json_body=full_patch)
    if pr.status_code in (200, 204):
        stats["created"] += 1
    else:
        fb = bot_client.request("PATCH", f"/guilds/{target_id}", json_body={"name": gname})
        if fb.status_code in (200, 204):
            stats["created"] += 1
            print_warn(f"Guild media PATCH rejected ({format_discord_error(pr)}); applied name-only PATCH.")
        else:
            stats["skipped"] += 1
            print_warn(f"Skip guild PATCH: {format_discord_error(fb)}")
    _print_counts(stats)

    role_map = {str(backup["guild"]["id"]): str(target_id)}
    src_roles = [
        r for r in (backup.get("roles") or [])
        if str(r.get("id")) != str(backup["guild"]["id"]) and not r.get("managed")
    ]
    src_roles.sort(key=lambda r: r.get("position", 0), reverse=True)

    created_roles_pos = []
    for rl in src_roles:
        old_id = str(rl.get("id"))
        perms_str = str(rl.get("permissions", "0"))
        body = {
            "name": rl.get("name") or "role",
            "permissions": perms_str,
            "color": rl.get("color", 0),
            "hoist": bool(rl.get("hoist", False)),
            "mentionable": bool(rl.get("mentionable", False)),
        }
        cr = bot_client.request("POST", f"/guilds/{target_id}/roles", json_body=body)
        if cr.status_code in (200, 201):
            new_rl = cr.json()
            new_id = str(new_rl["id"])
            role_map[old_id] = new_id
            created_roles_pos.append({"id": new_id, "position": rl.get("position", 0)})
            stats["created"] += 1
        else:
            stats["skipped"] += 1
            print_warn(f"Skip role '{rl.get('name')}': {format_discord_error(cr)}")
        _print_counts(stats)
        time.sleep(0.12)

    if created_roles_pos:
        pos_payload = [{"id": x["id"], "position": x["position"]} for x in created_roles_pos]
        bot_client.request("PATCH", f"/guilds/{target_id}/roles", json_body=pos_payload)

    for em in backup.get("emojis") or []:
        if not em.get("image_data_uri"):
            stats["skipped"] += 1
            print_warn(f"Skip emoji '{em.get('name')}': missing image data")
            _print_counts(stats)
            continue
        allowed_roles = [role_map[str(rid)] for rid in (em.get("roles") or []) if str(rid) in role_map]
        body = {
            "name": em.get("name") or "emoji",
            "image": em["image_data_uri"],
            "roles": allowed_roles,
        }
        er = bot_client.request("POST", f"/guilds/{target_id}/emojis", json_body=body)
        if er.status_code in (200, 201):
            stats["created"] += 1
        else:
            stats["skipped"] += 1
            print_warn(f"Skip emoji '{em.get('name')}': {format_discord_error(er)}")
        _print_counts(stats)
        time.sleep(0.12)

    for st in backup.get("stickers") or []:
        uri = st.get("image_data_uri")
        if not uri or "," not in uri:
            stats["skipped"] += 1
            print_warn(f"Skip sticker '{st.get('name')}': missing image data")
            _print_counts(stats)
            continue
        header, b64data = uri.split(",", 1)
        mime = header.split(";")[0].replace("data:", "").strip() or "image/png"
        ext = "gif" if "gif" in mime else "png"
        raw_bytes = base64.b64decode(b64data)
        files = {
            "file": (f"{st.get('name') or 'sticker'}.{ext}", raw_bytes, mime),
        }
        data = {
            "name": st.get("name") or "sticker",
            "tags": st.get("tags") or "mimic",
            "description": st.get("description") or "",
        }
        sr = bot_client.request("POST", f"/guilds/{target_id}/stickers", data=data, files=files)
        if sr.status_code in (200, 201):
            stats["created"] += 1
        else:
            stats["skipped"] += 1
            print_warn(f"Skip sticker '{st.get('name')}': {format_discord_error(sr)}")
        _print_counts(stats)
        time.sleep(0.12)

    chan_map = {}
    all_chans = list(backup.get("channels") or [])
    categories = sorted([c for c in all_chans if c.get("type") == 4], key=lambda c: c.get("position", 0))
    others = sorted([c for c in all_chans if c.get("type") != 4], key=lambda c: c.get("position", 0))

    def _remap_overwrites(overwrites):
        out = []
        for ow in overwrites or []:
            ow_type = ow.get("type")
            target_val = str(ow.get("id"))
            if ow_type == 0:
                if target_val not in role_map:
                    continue
                target_val = role_map[target_val]
            out.append({
                "id": target_val,
                "type": ow_type,
                "allow": str(ow.get("allow", "0")),
                "deny": str(ow.get("deny", "0")),
            })
        return out

    created_chans_pos = []
    for ch in categories + others:
        old_cid = str(ch.get("id"))
        ctype = ch.get("type", 0)
        body = {
            "name": ch.get("name") or "channel",
            "type": ctype,
            "permission_overwrites": _remap_overwrites(ch.get("permission_overwrites")),
        }
        if "topic" in ch and ch["topic"] is not None:
            body["topic"] = ch["topic"]
        if "nsfw" in ch:
            body["nsfw"] = bool(ch["nsfw"])
        if "rate_limit_per_user" in ch and ch["rate_limit_per_user"] is not None:
            body["rate_limit_per_user"] = ch["rate_limit_per_user"]
        if "bitrate" in ch and ch["bitrate"] is not None:
            body["bitrate"] = ch["bitrate"]
        if "user_limit" in ch and ch["user_limit"] is not None:
            body["user_limit"] = ch["user_limit"]

        parent_old = ch.get("parent_id")
        if parent_old is not None and str(parent_old) in chan_map:
            body["parent_id"] = chan_map[str(parent_old)]

        cr = bot_client.request("POST", f"/guilds/{target_id}/channels", json_body=body)
        if cr.status_code in (200, 201):
            new_ch = cr.json()
            new_cid = str(new_ch["id"])
            chan_map[old_cid] = new_cid
            created_chans_pos.append({"id": new_cid, "position": ch.get("position", 0)})
            stats["created"] += 1
        else:
            stats["skipped"] += 1
            print_warn(f"Skip channel '{ch.get('name')}': {format_discord_error(cr)}")
        _print_counts(stats)
        time.sleep(0.12)

    if created_chans_pos:
        bot_client.request("PATCH", f"/guilds/{target_id}/channels", json_body=created_chans_pos)

    msg_map = backup.get("messages") or {}
    chan_mention_re = re.compile(r"<#(\d+)>")
    role_mention_re = re.compile(r"<@&(\d+)>")

    for old_cid, msgs in msg_map.items():
        if not msgs:
            continue
        new_cid = chan_map.get(str(old_cid))
        if not new_cid:
            continue
        wh_resp = bot_client.request("POST", f"/channels/{new_cid}/webhooks", json_body={"name": "mimic-replay"})
        if wh_resp.status_code not in (200, 201):
            print_warn(f"Skip message replay in channel {new_cid}: {format_discord_error(wh_resp)}")
            continue
        wh = wh_resp.json()
        wh_id = wh.get("id")
        wh_token = wh.get("token")
        wh_url = f"{API_BASE}/webhooks/{wh_id}/{wh_token}"

        try:
            for m in msgs:
                content = m.get("content") or ""
                content = chan_mention_re.sub(
                    lambda match: f"<#{chan_map[match.group(1)]}>" if match.group(1) in chan_map else match.group(0),
                    content,
                )
                content = role_mention_re.sub(
                    lambda match: f"<@&{role_map[match.group(1)]}>" if match.group(1) in role_map else match.group(0),
                    content,
                )
                payload_json = {
                    "content": content,
                    "username": (m.get("author_name") or "mimic")[:80],
                    "embeds": (m.get("embeds") or [])[:10],
                }
                if m.get("avatar_url"):
                    payload_json["avatar_url"] = m["avatar_url"]

                atts = m.get("attachments") or []
                if atts:
                    multipart_files = {
                        "payload_json": (None, json.dumps(payload_json), "application/json")
                    }
                    for idx_a, att in enumerate(atts):
                        raw_b = base64.b64decode(att["data_base64"])
                        multipart_files[f"files[{idx_a}]"] = (
                            att.get("filename") or f"file_{idx_a}",
                            raw_b,
                            att.get("content_type") or "application/octet-stream",
                        )
                    bot_client.request("POST", wh_url, files=multipart_files)
                else:
                    bot_client.request("POST", wh_url, json_body=payload_json)
                time.sleep(0.4)
        finally:
            if wh_id and wh_token:
                bot_client.request("DELETE", f"{API_BASE}/webhooks/{wh_id}/{wh_token}", allow_404=True)
            elif wh_id:
                bot_client.request("DELETE", f"/webhooks/{wh_id}", allow_404=True)


# ───────────────────────── --diag mode ─────────────────────────────

def run_diag():
    print("--- DIAG START ---")
    raw_in, tok = prompt_hidden_token("Bot token for --diag: ")
    guild_id = input("Target guild id for --diag: ").strip()

    bot_client = DiscordClient(tok, is_bot=True)
    auth_hdr = bot_client.s.headers.get("Authorization", "")
    fp = token_fingerprint(raw_in, tok, auth_hdr)

    print("[1] TOKEN FINGERPRINT")
    for k, v in fp.items():
        print(f"  {k}: {v}")

    print("[2] GET /users/@me AND /oauth2/applications/@me")
    me_valid_bot = False
    me_id = None
    app_id = None
    try:
        r_me = bot_client.request("GET", "/users/@me")
        print(f"  /users/@me status: {r_me.status_code} {r_me.reason}")
        print(f"  /users/@me headers: {dict(r_me.headers)}")
        print(f"  /users/@me body: {r_me.text}")
        if r_me.status_code == 200:
            j_me = r_me.json()
            is_bot_flag = bool(j_me.get("bot")) is True
            me_id = str(j_me.get("id")) if j_me.get("id") is not None else None
            print(f"  body.bot is true: {is_bot_flag}")
            print(f"  body.id matches decoded token id: {me_id == fp['decoded_id']} (body.id={me_id}, decoded={fp['decoded_id']})")
            me_valid_bot = is_bot_flag
    except Exception as exc:
        print(f"  /users/@me error: {exc}")

    try:
        r_app = bot_client.request("GET", "/oauth2/applications/@me")
        print(f"  /oauth2/applications/@me status: {r_app.status_code} {r_app.reason}")
        print(f"  /oauth2/applications/@me body: {r_app.text}")
        if r_app.status_code == 200:
            j_app = r_app.json()
            app_id = str(j_app.get("id")) if j_app.get("id") is not None else None
            print(f"  app.id={app_id} | me.id={me_id} | ids_match={app_id == me_id}")
    except Exception as exc:
        print(f"  /oauth2/applications/@me error: {exc}")

    print("[3] GET /users/@me/guilds")
    try:
        r_gs = bot_client.request("GET", "/users/@me/guilds")
        print(f"  /users/@me/guilds status: {r_gs.status_code}")
        if r_gs.status_code == 200:
            for g in r_gs.json():
                print(f"  guild id={g.get('id')!r} name={g.get('name')!r} permissions={g.get('permissions')!r}")
        else:
            print(f"  body: {r_gs.text}")
    except Exception as exc:
        print(f"  /users/@me/guilds error: {exc}")

    print(f"[4] GET /guilds/{guild_id}")
    guild_name = None
    try:
        r_g = bot_client.request("GET", f"/guilds/{guild_id}")
        print(f"  status: {r_g.status_code}")
        print(f"  body: {r_g.text}")
        if r_g.status_code == 200:
            guild_name = r_g.json().get("name")
    except Exception as exc:
        print(f"  error: {exc}")

    print(f"[5] MEMBER ENDPOINTS FOR {guild_id}")
    member_role_ids = []
    is_member = False
    for path in (f"/guilds/{guild_id}/members/@me", f"/users/@me/guilds/{guild_id}/member"):
        try:
            rm = bot_client.request("GET", path)
            print(f"  {path} -> status={rm.status_code} body={rm.text}")
            if rm.status_code == 200:
                is_member = True
                mjson = rm.json()
                if isinstance(mjson, dict) and isinstance(mjson.get("roles"), list):
                    member_role_ids = [str(x) for x in mjson["roles"]]
        except Exception as exc:
            print(f"  {path} -> error: {exc}")

    print(f"[6] GET /guilds/{guild_id}/roles & BITFIELD CHECK")
    or_total = 0
    has_admin_bit = False
    try:
        rr = bot_client.request("GET", f"/guilds/{guild_id}/roles")
        print(f"  status: {rr.status_code}")
        if rr.status_code == 200 and isinstance(rr.json(), list):
            role_by_id = {str(x.get("id")): x for x in rr.json()}
            active_ids = [str(guild_id)] + [rid for rid in member_role_ids if rid != str(guild_id)]
            print(f"  bot member role ids: {member_role_ids}")
            for rid in active_ids:
                role_obj = role_by_id.get(rid)
                raw_p = role_obj.get("permissions") if isinstance(role_obj, dict) else "0"
                print(f"  role id={rid!r} raw permissions={raw_p!r}")
                try:
                    or_total |= int(str(raw_p))
                except Exception:
                    pass
            has_admin_bit = bool(or_total & 0x8)
            print(f"  OR-ed total: {or_total} (0x{or_total:x}) | 0x8 set: {has_admin_bit}")
        else:
            print(f"  body: {rr.text}")
    except Exception as exc:
        print(f"  error: {exc}")

    print("[7] GATEWAY 10s OBSERVATION")
    gw = DiscordGateway(tok)
    redacted_identify = {
        "op": 2,
        "d": {
            "token": "<REDACTED>",
            "intents": 1,
            "properties": {
                "os": platform.system().lower() or "unknown",
                "browser": "mimic",
                "device": "mimic",
            },
            "presence": {"status": "online", "since": 0, "activities": [], "afk": False},
        },
    }
    print(f"  raw IDENTIFY (token redacted): {json.dumps(redacted_identify)}")
    try:
        initial_buf = gw._connect_tls()
        op_h, pl_h, buf_h = gw._read_one_frame(initial_buf)
        print(f"  frame opcode={op_h} payload={pl_h.decode('utf-8', errors='replace')}")
        hello_obj = json.loads(pl_h.decode("utf-8", errors="replace"))
        hb_ms = hello_obj.get("d", {}).get("heartbeat_interval", 41250)
        gw._recv_thread = threading.Thread(target=gw._recv_loop, args=(buf_h,), daemon=True)
        gw._recv_thread.start()
        gw._hb_thread = threading.Thread(target=gw._heartbeat_loop, args=(max(0.5, hb_ms / 1000.0),), daemon=True)
        gw._hb_thread.start()
        gw._send_identify()
        deadline = time.perf_counter() + 10.0
        seen_idx = 0
        while time.perf_counter() < deadline:
            while seen_idx < len(gw.observed_frames):
                fr = gw.observed_frames[seen_idx]
                seen_idx += 1
                print(f"  gw frame op={fr.get('op')} t={fr.get('t')} d={json.dumps(fr.get('d'))}")
            if gw._stop.is_set():
                break
            time.sleep(0.25)
        while seen_idx < len(gw.observed_frames):
            fr = gw.observed_frames[seen_idx]
            seen_idx += 1
            print(f"  gw frame op={fr.get('op')} t={fr.get('t')} d={json.dumps(fr.get('d'))}")
    except Exception as exc:
        print(f"  gateway diag error: {exc}")
    finally:
        cc = gw.close_code
        meaning = CLOSE_CODE_MEANINGS.get(cc, "none/clean") if cc is not None else "none/clean"
        print(f"  close code: {cc} ({meaning})")
        gw.close()

    print("[8] REAL WRITE PROBE (PATCH guild name + create/delete mimic-diag-probe)")
    real_write_ok = False
    try:
        patch_name = guild_name or "mimic-diag-check"
        rp = bot_client.request("PATCH", f"/guilds/{guild_id}", json_body={"name": patch_name})
        print(f"  PATCH /guilds/{guild_id} -> status={rp.status_code} headers={dict(rp.headers)} body={rp.text}")
        patch_ok = rp.status_code in (200, 204)
    except Exception as exc:
        print(f"  PATCH error: {exc}")
        patch_ok = False

    probe_created_id = None
    probe_create_ok = False
    try:
        rc = bot_client.request(
            "POST", f"/guilds/{guild_id}/channels", json_body={"name": "mimic-diag-probe", "type": 0}
        )
        print(f"  POST channel mimic-diag-probe -> status={rc.status_code} body={rc.text}")
        if rc.status_code in (200, 201):
            probe_create_ok = True
            probe_created_id = rc.json().get("id")
    except Exception as exc:
        print(f"  POST channel error: {exc}")

    probe_delete_ok = False
    if probe_created_id:
        try:
            rd = bot_client.request("DELETE", f"/channels/{probe_created_id}", allow_404=True)
            print(f"  DELETE channel {probe_created_id} -> status={rd.status_code} body={rd.text}")
            probe_delete_ok = rd.status_code in (200, 204, 404)
        except Exception as exc:
            print(f"  DELETE channel error: {exc}")

    real_write_ok = patch_ok and probe_create_ok and probe_delete_ok

    print("DIAGNOSIS:")
    print(f"  1. Valid bot token: {me_valid_bot}")
    print(f"  2. Bot is member of guild: {is_member}")
    print(f"  3. Holds 0x8 per Discord numbers: {has_admin_bit} (or_total={or_total})")
    print(f"  4. Real write succeeds: {real_write_ok} (patch={patch_ok}, create={probe_create_ok}, delete={probe_delete_ok})")
    print(
        "  5. Which fix attempt was wrong: treating /users/@me/guilds permissions snapshot as live truth, "
        "guessing role bitfields instead of performing a real write, or returning True before READY."
    )
    if not me_valid_bot:
        root_cause = "Token failed /users/@me or lacks body.bot == true."
        smallest_patch = "Paste a valid bot token without extra prefixes/whitespace and verify /users/@me returns bot=true."
    elif not is_member:
        root_cause = "Bot is not a member of the target guild (or belongs to a different application)."
        smallest_patch = "Invite the bot belonging to this exact application/token into the target guild."
    elif not real_write_ok:
        root_cause = "Live write probe failed (40333 Cloudflare edge block, 50001 wrong/missing guild access, or 50013 missing permission)."
        smallest_patch = "Use a DiscordBot User-Agent / check network routing, or grant Administrator (0x8) / Manage Guild + Manage Channels to the bot role."
    else:
        root_cause = "No write/auth blocker detected; any prior failure came from stale state, gateway timing, or token formatting."
        smallest_patch = "Ensure normalized token ('Bot ' + tok), wait for op 0 READY, and verify against real write responses."
    print(f"  6. One root cause: {root_cause}")
    print(f"  7. Smallest patch: {smallest_patch}")
    print("--- DIAG END ---")


# ───────────────────────── normal flow ───────────────────────────────

def run_normal():
    print_header("SERVER CLONER", "warm ember CLI · source read -> target wipe & rebuild")

    # 1. User token
    print_step(1, 7, "Resolving local Discord user token")
    user_tok = find_local_user_token()
    if user_tok:
        print_ok(f"Found local token ({mask_token(user_tok)})")
    else:
        print_warn("No local token found; falling back to manual hidden entry")
        _, user_tok = prompt_hidden_token("User token (hidden): ")
    if not user_tok:
        raise MimicError("No user token provided.")
    user_client = DiscordClient(user_tok, is_bot=False)

    # 2. Source server + message option
    print_step(2, 7, "Resolving source server")
    src_input = prompt_line("Source guild ID or invite link: ").strip()
    src_guild_id = parse_guild_or_invite(src_input, user_client)
    g_check = user_client.request("GET", f"/guilds/{src_guild_id}", params={"with_counts": "true"})
    if g_check.status_code != 200:
        raise MimicError(f"Cannot access source guild {src_guild_id}: {format_discord_error(g_check)}")
    src_guild_json = g_check.json()
    src_guild_name = src_guild_json.get("name") or src_guild_id
    ans_src = prompt_line(f"Use source server '{src_guild_name}' ({src_guild_id})? [Y/n]: ").strip().lower()
    if ans_src in ("n", "no"):
        print_warn("Stopped")
        return

    inc_ans = prompt_line("Include last 100 messages per text channel? [y/N]: ").strip().lower()
    include_messages = inc_ans in ("y", "yes")

    # 3. Backup source guild
    print_step(3, 7, "Reading source server and writing backup")
    backup, backup_path = read_source_guild(user_client, src_guild_id, include_messages)
    print_ok(f"Backup written to {backup_path}")

    # 4. Bot token + /users/@me validation
    print_step(4, 7, "Validating destination bot token")
    _, bot_tok = prompt_hidden_token("Bot token (hidden): ")
    if not bot_tok:
        raise MimicError("No bot token provided.")
    bot_client = DiscordClient(bot_tok, is_bot=True)

    with Spinner("Validating bot token via /users/@me"):
        me_resp = bot_client.request("GET", "/users/@me")
    if me_resp.status_code != 200:
        print_err(f"Bot validation failed: HTTP {me_resp.status_code}")
        print(me_resp.text)
        raise MimicError("Bot token validation failed (/users/@me did not return 200).")
    try:
        me_body = me_resp.json()
    except Exception:
        me_body = {}
    if not isinstance(me_body, dict) or me_body.get("bot") is not True:
        print_err(f"Bot validation failed: HTTP {me_resp.status_code}")
        print(me_resp.text)
        raise MimicError("Token did not return body with \"bot\": true (do not use a user token as the bot token).")
    bot_label = me_body.get("username") or me_body.get("id") or "bot"
    print_ok(f"Validated bot '{bot_label}' ({mask_token(bot_tok)})")

    # 5. Gateway session
    print_step(5, 7, "Connecting bot to Discord gateway")
    gw = DiscordGateway(bot_tok)
    with Spinner("Waiting for gateway READY"):
        gw_ready = gw.start_and_wait_ready(timeout=8.0)
    if gw_ready:
        print_ok("Gateway READY (online)")
    else:
        print_warn("Continuing without active gateway presence; bot may show offline")

    # 6. Pick target guild + real write probe
    print_step(6, 7, "Selecting target server and probing write access")
    g_list_resp = bot_client.request("GET", "/users/@me/guilds")
    if g_list_resp.status_code != 200:
        raise MimicError(f"Failed to list bot guilds: {format_discord_error(g_list_resp)}")
    guilds = g_list_resp.json()
    if not isinstance(guilds, list) or not guilds:
        raise MimicError("Bot is not in any servers.")

    print(f"  {_paint('Available target servers:', fg=_C_SLATE)}")
    for idx, g in enumerate(guilds, start=1):
        num_s = _paint(f"{idx:>2}.", fg=_C_AMBER)
        name_s = _paint(str(g.get("name")), fg=_C_SAND)
        id_s = _paint(f"({g.get('id')})", fg=_C_SLATE)
        print(f"    {num_s} {name_s} {id_s}")

    choice_raw = prompt_line("Select target server number: ").strip()
    try:
        choice_idx = int(choice_raw) - 1
        if choice_idx < 0 or choice_idx >= len(guilds):
            raise ValueError()
    except ValueError:
        raise MimicError(f"Invalid server selection: {choice_raw!r}")

    target_guild = guilds[choice_idx]
    target_id = str(target_guild["id"])
    target_name = str(target_guild.get("name") or target_id)

    with Spinner(f"Probing write access on '{target_name}'"):
        probe_resp = bot_client.request("PATCH", f"/guilds/{target_id}", json_body={"name": target_name})
    if probe_resp.status_code not in (200, 204):
        raise MimicError(f"Write probe failed on '{target_name}' ({target_id}): {format_discord_error(probe_resp)}")
    print_ok(f"Write probe passed on '{target_name}' ({target_id})")

    # 7. Confirm, wipe, rebuild
    print_step(7, 7, "Confirming wipe & rebuild")
    confirmed = box_confirm(
        "DESTRUCTIVE TARGET WIPE & REBUILD",
        [
            f"Source : {src_guild_name} ({src_guild_id})",
            f"Target : {target_name} ({target_id})",
            f"Backup : {backup_path}",
            f"History: {'Last 100 msgs/channel' if include_messages else 'Structure & assets only'}",
            "Warning: Target channels, custom roles, emojis, stickers & invites will be wiped.",
        ],
    )
    if not confirmed:
        print_warn("Stopped")
        return

    stats = {"created": 0, "skipped": 0}
    wipe_target_guild(bot_client, target_id, stats)
    rebuild_target_guild(bot_client, target_id, backup, stats)

    print_ok(f"Complete -> created: {stats['created']} | skipped: {stats['skipped']}")


def main():
    try:
        if DIAG_MODE:
            run_diag()
            return

        if "--no-intro" not in sys.argv:
            play(version=BUILD_SHORT)

        run_normal()
    except KeyboardInterrupt:
        print("\nStopped")
        sys.exit(0)
    except Exception as exc:
        if DEBUG_MODE:
            raise
        print_err(f"Error: {exc}")
        print(f"  {_paint('Re-run with --debug for a full traceback:', fg=_C_SLATE)} python {os.path.basename(__file__)} --debug")
        sys.exit(1)


if __name__ == "__main__":
    main()