"""HTTP transport. One session, one token, cancellable waits."""

from __future__ import annotations

import io
import re
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any, Final, Literal
from urllib.parse import quote

import requests

from .auth import auth_header
from .errors import ApiError, AuthError, Cancelled, PlanError

API: Final = "https://discord.com/api/v10"
USER_AGENT: Final = "Mimic/1.0 (https://github.com/)"
_SLEEP_SLICE: Final = 0.05
_RETRY_STATUS: Final = frozenset({500, 502, 503, 504})

ResponseBody = dict[str, Any] | list[Any]


def format_discord_error(status: int, body: Any) -> str:
    """Turn a Discord error payload into one readable sentence.

    Pure by design: mimic.py printed from inside the formatter, which made it unusable from
    a GUI and untestable.
    """
    if isinstance(body, dict):
        message = body.get("message")
        code = body.get("code")
        detail = ""
        errors = body.get("errors")
        if isinstance(errors, dict) and errors:
            first_key = next(iter(errors))
            nested = errors[first_key]
            if isinstance(nested, dict):
                inner = nested.get("_errors")
                if isinstance(inner, list) and inner and isinstance(inner[0], dict):
                    inner_message = inner[0].get("message")
                    if isinstance(inner_message, str):
                        detail = f" - {first_key}: {inner_message}"
            if not detail:
                detail = f" - {first_key}"
        if isinstance(message, str) and message:
            suffix = f" (code {code})" if isinstance(code, int) else ""
            return f"{message}{detail}{suffix}"
    return f"request failed with status {status}"


class DiscordClient:
    """Thin, synchronous Discord REST client.

    ``cancel`` is checked between requests and inside every sleep, so Cancel lands within
    one second even mid-backoff.
    """

    def __init__(
        self,
        token: str,
        *,
        is_bot: bool,
        cancel: Any,
        log: Callable[[str, str], None] | None = None,
        session: requests.Session | None = None,
        timeout: float = 30.0,
    ) -> None:
        self._token = token
        self._is_bot = is_bot
        self._cancel = cancel
        self._log = log or (lambda level, text: None)
        self._session = session or requests.Session()
        self._timeout = timeout
        self.calls = 0

    # -- lifecycle ---------------------------------------------------------

    def close(self) -> None:
        self._session.close()

    def __enter__(self) -> DiscordClient:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    # -- cancellation ------------------------------------------------------

    @property
    def is_bot(self) -> bool:
        return self._is_bot

    @property
    def cancelled(self) -> bool:
        return bool(self._cancel.is_set())

    def check_cancel(self) -> None:
        if self._cancel.is_set():
            raise Cancelled("cancelled")

    def sleep(self, seconds: float) -> None:
        """Sleep in slices so a cancel is observed almost immediately."""
        deadline = time.monotonic() + max(0.0, seconds)
        while True:
            self.check_cancel()
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return
            time.sleep(min(_SLEEP_SLICE, remaining))

    # -- headers -----------------------------------------------------------

    def _headers(self, *, json_body: bool, reason: str | None) -> dict[str, str]:
        headers = {
            "Authorization": auth_header(self._token, is_bot=self._is_bot),
            "User-Agent": USER_AGENT,
        }
        if json_body:
            headers["Content-Type"] = "application/json"
        if reason:
            headers["X-Audit-Log-Reason"] = quote(reason[:512])
        return headers

    # -- core request ------------------------------------------------------

    def request(
        self,
        method: str,
        path: str,
        *,
        json: Any = None,
        data: dict[str, Any] | None = None,
        files: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
        reason: str | None = None,
        allow_404: bool = False,
        max_retries: int = 4,
    ) -> ResponseBody:
        url = path if path.startswith("http") else f"{API}{path}"
        multipart = files is not None
        attempt = 0
        last: requests.Response | None = None

        while attempt <= max_retries:
            self.check_cancel()
            try:
                response = self._session.request(
                    method,
                    url,
                    json=json if not multipart else None,
                    data=data if multipart else None,
                    files=files,
                    params=params,
                    headers=self._headers(json_body=json is not None, reason=reason),
                    timeout=self._timeout,
                )
            except requests.RequestException as exc:
                last = None
                if attempt >= max_retries:
                    raise ApiError(0, f"network error: {exc}", path=path) from exc
                self._log("warn", f"network error, retrying ({attempt + 1}/{max_retries})")
                self.sleep(1.5 * (attempt + 1))
                attempt += 1
                continue

            self.calls += 1
            last = response
            status = response.status_code

            if status == 429:
                retry_after = self._retry_after(response)
                self._log("warn", f"rate limited, waiting {retry_after:.1f}s")
                self.sleep(retry_after + 0.25)
                attempt += 1
                continue

            if status in _RETRY_STATUS:
                if attempt >= max_retries:
                    raise ApiError(
                        status, format_discord_error(status, self._body(response)), path=path
                    )
                self.sleep(1.5 * (attempt + 1))
                attempt += 1
                continue

            if status == 401:
                raise AuthError("token rejected - expired, revoked, or wrong account")
            if status == 403:
                raise ApiError(403, format_discord_error(403, self._body(response)), path=path)
            if status == 404 and allow_404:
                return {}
            if status >= 400:
                raise ApiError(
                    status, format_discord_error(status, self._body(response)), path=path
                )
            return self._body(response)

        if last is not None:
            raise ApiError(
                last.status_code,
                format_discord_error(last.status_code, self._body(last)),
                path=path,
            )
        raise ApiError(0, "request exhausted without a response", path=path)

    @staticmethod
    def _body(response: requests.Response) -> ResponseBody:
        if not response.content:
            return {}
        try:
            parsed = response.json()
        except ValueError:
            return {"message": response.text[:300]}
        if isinstance(parsed, dict):
            return parsed
        if isinstance(parsed, list):
            return parsed
        return {"message": str(parsed)[:300]}

    @staticmethod
    def _retry_after(response: requests.Response) -> float:
        try:
            payload = response.json()
            if isinstance(payload, dict):
                value = payload.get("retry_after")
                if isinstance(value, (int, float)):
                    return float(value)
        except ValueError:
            pass
        header = response.headers.get("Retry-After")
        if header:
            try:
                return float(header)
            except ValueError:
                pass
        return 1.0

    # -- typed helpers -----------------------------------------------------

    def get_json(
        self, path: str, *, params: dict[str, Any] | None = None, allow_404: bool = False
    ) -> dict[str, Any]:
        body = self.request("GET", path, params=params, allow_404=allow_404)
        if isinstance(body, dict):
            return body
        raise ApiError(0, "expected an object", path=path)

    def get_list(self, path: str, *, params: dict[str, Any] | None = None) -> list[Any]:
        body = self.request("GET", path, params=params)
        if isinstance(body, list):
            return body
        raise ApiError(0, "expected a list", path=path)

    def post(self, path: str, payload: Any, *, reason: str | None = None) -> dict[str, Any]:
        body = self.request("POST", path, json=payload, reason=reason)
        return body if isinstance(body, dict) else {}

    def patch(self, path: str, payload: Any, *, reason: str | None = None) -> dict[str, Any]:
        body = self.request("PATCH", path, json=payload, reason=reason)
        return body if isinstance(body, dict) else {}

    def delete(self, path: str, *, reason: str | None = None, allow_404: bool = False) -> None:
        self.request("DELETE", path, reason=reason, allow_404=allow_404)

    def upload(
        self,
        path: str,
        *,
        payload: dict[str, Any],
        filename: str,
        blob: bytes,
        field: str = "files[0]",
        content_type: str = "application/octet-stream",
    ) -> dict[str, Any]:
        body = self.request(
            "POST",
            path,
            data={"payload_json": _json_text(payload)},
            files={field: (filename, io.BytesIO(blob), content_type)},
        )
        return body if isinstance(body, dict) else {}

    def upload_many(
        self,
        path: str,
        *,
        payload: dict[str, Any],
        blobs: list[tuple[str, bytes, str]],
    ) -> dict[str, Any]:
        """Multipart with several files, each in its own ``files[i]`` slot."""
        files = {
            f"files[{index}]": (name, io.BytesIO(blob), ctype)
            for index, (name, blob, ctype) in enumerate(blobs)
        }
        body = self.request("POST", path, data={"payload_json": _json_text(payload)}, files=files)
        return body if isinstance(body, dict) else {}

    def download(self, url: str, *, max_bytes: int) -> bytes:
        """Stream one asset with a hard ceiling. CDN, so no auth header is sent."""
        self.check_cancel()
        try:
            response = self._session.get(url, timeout=self._timeout, stream=True)
        except requests.RequestException as exc:
            raise ApiError(0, f"download failed: {exc}") from exc
        if response.status_code != 200:
            raise ApiError(response.status_code, "asset unavailable", path=url)
        buffer = io.BytesIO()
        for chunk in response.iter_content(65536):
            self.check_cancel()
            buffer.write(chunk)
            if buffer.tell() > max_bytes:
                response.close()
                raise ApiError(0, f"asset over the {max_bytes // 1024 // 1024} MiB cap", path=url)
        return buffer.getvalue()

    def fetch_pages(
        self, path: str, *, params: dict[str, Any], page_size: int = 100
    ) -> Iterator[list[dict[str, Any]]]:
        """Yield pages until Discord returns fewer than requested."""
        cursor: str | None = None
        while True:
            query = dict(params)
            query["limit"] = page_size
            if cursor:
                query["before"] = cursor
            rows = self.get_list(path, params=query)
            page = [row for row in rows if isinstance(row, dict)]
            if not page:
                return
            yield page
            if len(page) < page_size:
                return
            cursor = str(page[-1].get("id", ""))
            if not cursor:
                return


def _json_text(payload: dict[str, Any]) -> str:
    import json

    return json.dumps(payload, separators=(",", ":"), ensure_ascii=False)


@dataclass(frozen=True, slots=True)
class GuildRef:
    kind: Literal["id", "invite"]
    value: str


_INVITE_RE: Final = re.compile(r"(?:discord(?:app)?\.com/invite|discord\.gg)/([A-Za-z0-9-]{2,64})")
_ID_RE: Final = re.compile(r"\d{17,20}")


def parse_guild_ref(text: str) -> GuildRef:
    """Accept an id, a channel/guild URL, an invite URL, or a bare invite code."""
    raw = text.strip()
    if not raw:
        raise PlanError("enter a server id or invite")
    invite = _INVITE_RE.search(raw)
    if invite:
        return GuildRef("invite", invite.group(1))
    id_match = _ID_RE.search(raw)
    if id_match:
        return GuildRef("id", id_match.group(0))
    if re.fullmatch(r"[A-Za-z0-9-]{2,64}", raw):
        return GuildRef("invite", raw)
    raise PlanError("could not read a server id or invite from that text")


class GuildResolver:
    """Resolve a reference to a guild id, adding the caller to the guild when joining."""

    def __init__(self, client: DiscordClient) -> None:
        self._client = client

    def resolve(self, text: str) -> str:
        ref = parse_guild_ref(text)
        if ref.kind == "id":
            self._client.get_json(f"/guilds/{ref.value}")
            return ref.value
        payload = self._client.get_json(
            f"/invites/{ref.value}", params={"with_counts": "true", "with_expiration": "true"}
        )
        guild = payload.get("guild")
        guild_id = guild.get("id") if isinstance(guild, dict) else None
        if not isinstance(guild_id, str):
            raise PlanError("that invite does not point at a server")
        try:
            self._client.post(f"/invites/{ref.value}", {})
        except ApiError as exc:
            if exc.status not in (400, 403, 405, 409):
                raise
        return guild_id


__all__ = [
    "API",
    "DiscordClient",
    "GuildRef",
    "GuildResolver",
    "format_discord_error",
    "parse_guild_ref",
]


def cdn_icon_url(guild_id: str, icon: str | None, size: int = 128) -> str | None:
    if not icon:
        return None
    ext = "gif" if icon.startswith("a_") else "png"
    return f"https://cdn.discordapp.com/icons/{guild_id}/{icon}.{ext}?size={size}"


def cdn_avatar_url(user_id: str, avatar: str | None, size: int = 64) -> str | None:
    if not avatar:
        return None
    ext = "gif" if avatar.startswith("a_") else "png"
    return f"https://cdn.discordapp.com/avatars/{user_id}/{avatar}.{ext}?size={size}"


def cdn_emoji_url(emoji_id: str, animated: bool) -> str:
    return f"https://cdn.discordapp.com/emojis/{emoji_id}.{'gif' if animated else 'png'}"


def cdn_sticker_url(sticker_id: str, format_type: int) -> str:
    ext = {1: "png", 2: "apng", 3: "json", 4: "gif"}.get(format_type, "png")
    return f"https://media.discordapp.net/stickers/{sticker_id}.{ext}"
