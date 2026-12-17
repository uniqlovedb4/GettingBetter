"""Clearing a destination guild before it is rebuilt.

Order matters: channels first (a role delete fails while it is still referenced by an
overwrite), then roles. ``@everyone`` and managed roles are never touched - they cannot be
deleted and trying only produces noise.
"""

from __future__ import annotations

from collections.abc import Callable

from .client import DiscordClient
from .models import Channel, Role

Log = Callable[[str, str], None]
Progress = Callable[[int], None]


def wipe_channels(
    client: DiscordClient,
    guild_id: str,
    *,
    log: Log | None = None,
    progress: Progress | None = None,
) -> int:
    log = log or (lambda level, text: None)
    rows = client.request("GET", f"/guilds/{guild_id}/channels")
    if not isinstance(rows, list):
        return 0
    removed = 0
    for row in rows:
        if not isinstance(row, dict):
            continue
        channel = Channel.from_api(row)
        if channel is None:
            continue
        client.delete(f"/channels/{channel.id}", reason="Mimic: clear target", allow_404=True)
        removed += 1
        if progress is not None:
            progress(1)
    if removed:
        log("info", f"removed {removed} channels")
    return removed


def wipe_roles(
    client: DiscordClient,
    guild_id: str,
    *,
    log: Log | None = None,
    progress: Progress | None = None,
) -> int:
    log = log or (lambda level, text: None)
    payload = client.get_json(f"/guilds/{guild_id}")
    roles = [Role.from_api(row) for row in (payload.get("roles") or []) if isinstance(row, dict)]
    removed = 0
    for role in sorted(roles, key=lambda r: r.position, reverse=True):
        if role.is_everyone or role.managed:
            continue
        client.delete(
            f"/guilds/{guild_id}/roles/{role.id}", reason="Mimic: clear target", allow_404=True
        )
        removed += 1
        if progress is not None:
            progress(1)
    if removed:
        log("info", f"removed {removed} roles")
    return removed


def wipe_guild(
    client: DiscordClient,
    guild_id: str,
    *,
    log: Log | None = None,
    progress: Progress | None = None,
) -> tuple[int, int]:
    channels = wipe_channels(client, guild_id, log=log, progress=progress)
    roles = wipe_roles(client, guild_id, log=log, progress=progress)
    return channels, roles


__all__ = ["wipe_channels", "wipe_guild", "wipe_roles"]
