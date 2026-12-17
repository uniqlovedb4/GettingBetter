"""Token handling: normalise, mask, identify, and (Windows only) find locally.

Nothing in this module writes the token anywhere. It lives in memory for the length of the
run and is never logged unmasked.
"""

from __future__ import annotations

import base64
import ctypes
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from .errors import AuthError

if TYPE_CHECKING:
    from .client import DiscordClient

_TOKEN_RE: Final = re.compile(r"^[A-Za-z0-9_\-.]{20,120}$")
_QUOTES: Final = "\"'` \t\r\n"
_DPAPI_PREFIX: Final = b"dQw4w9WgXcQ:"
_B64_RUN: Final = re.compile(rb"dQw4w9WgXcQ:([A-Za-z0-9+/=]{40,})")


def normalize_token(text: str) -> str:
    """Return a bare token, or raise AuthError.

    Accepts what people actually paste: surrounding quotes, a ``Bot `` prefix, a full
    ``Authorization:`` line, newlines. The mimic.py version returned ``(raw, token)``; the
    tuple is the defect this signature removes.
    """
    if not isinstance(text, str):
        raise AuthError("token must be text")

    token = text.strip(_QUOTES)
    if ":" in token and token.lower().startswith("authorization"):
        token = token.split(":", 1)[1].strip(_QUOTES)
    if token.lower().startswith("bot "):
        token = token[4:].strip(_QUOTES)
    token = token.strip(_QUOTES)

    if not token:
        raise AuthError("token is empty")
    if token.count(".") not in (0, 2):
        raise AuthError("token has the wrong shape")
    if not _TOKEN_RE.match(token):
        raise AuthError("token has characters Discord never issues")
    return token


def looks_like_bot_token(token: str) -> bool:
    """Bots always carry a three-part token; users may too, so this is a hint only."""
    return token.count(".") == 2 and token.split(".")[0].isdigit()


def mask_token(token: str) -> str:
    """``ab12cd...9f3e`` - enough to tell two tokens apart, not enough to use one."""
    if len(token) <= 10:
        return "*" * len(token)
    return f"{token[:6]}...{token[-4:]}"


def auth_header(token: str, *, is_bot: bool) -> str:
    return f"Bot {token}" if is_bot else token


@dataclass(frozen=True, slots=True)
class TokenIdentity:
    id: str
    username: str
    is_bot: bool

    @property
    def label(self) -> str:
        return f"{self.username} ({'bot' if self.is_bot else 'user'})"


def identity_from_api(payload: dict[str, Any]) -> TokenIdentity:
    user_id = payload.get("id")
    name = payload.get("global_name") or payload.get("username") or "unknown"
    if not isinstance(user_id, str):
        raise AuthError("identity payload had no id")
    return TokenIdentity(id=user_id, username=str(name), is_bot=bool(payload.get("bot")))


def identify(client: DiscordClient) -> TokenIdentity:
    """Ask Discord who this token is. Also tells us whether to send ``Bot ``."""
    payload = client.get_json("/users/@me")
    return identity_from_api(payload)


def _unprotect(blob: bytes) -> bytes | None:
    """DPAPI decrypt. Returns ``None`` anywhere it cannot work."""

    class _Blob(ctypes.Structure):
        _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_char))]

    if len(blob) < 32:
        return None
    buffer = ctypes.create_string_buffer(blob, len(blob))
    data_in = _Blob(len(blob), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    data_out = _Blob()
    try:
        crypt32 = ctypes.windll.crypt32
        kernel32 = ctypes.windll.kernel32
    except AttributeError:
        return None
    ok = crypt32.CryptUnprotectData(
        ctypes.byref(data_in), None, None, None, None, 0, ctypes.byref(data_out)
    )
    if not ok:
        return None
    try:
        return ctypes.string_at(data_out.pbData, data_out.cbData)
    finally:
        kernel32.LocalFree(data_out.pbData)


def _leveldb_dirs() -> list[Path]:
    roots = [
        Path.home() / "AppData" / "Roaming" / "discord" / "Local Storage" / "leveldb",
        Path.home() / "AppData" / "Roaming" / "discordcanary" / "Local Storage" / "leveldb",
        Path.home() / "AppData" / "Roaming" / "discordptb" / "Local Storage" / "leveldb",
    ]
    return [p for p in roots if p.is_dir()]


def find_local_token() -> str | None:
    """Windows only. Reads the DPAPI-protected token out of a local Discord install.

    Off Windows this is not a failure - there is simply nothing to read - so it returns
    ``None`` and the caller logs one line. mimic.py raised before reaching the log.
    """
    if sys.platform != "win32":
        return None
    for directory in _leveldb_dirs():
        for path in sorted(directory.glob("*"), key=lambda p: p.stat().st_mtime, reverse=True):
            if path.suffix not in {".ldb", ".log"}:
                continue
            try:
                raw = path.read_bytes()
            except OSError:
                continue
            for match in _B64_RUN.finditer(raw):
                try:
                    sealed = base64.b64decode(match.group(1) + b"=" * (-len(match.group(1)) % 4))
                except (ValueError, base64.binascii.Error):  # type: ignore[attr-defined]
                    continue
                plain = _unprotect(sealed)
                if not plain:
                    continue
                try:
                    return normalize_token(plain.decode("utf-8", "ignore"))
                except AuthError:
                    continue
    return None


__all__ = [
    "AuthError",
    "TokenIdentity",
    "auth_header",
    "find_local_token",
    "identify",
    "identity_from_api",
    "looks_like_bot_token",
    "mask_token",
    "normalize_token",
]
