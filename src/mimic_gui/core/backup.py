"""Reading a source guild into a snapshot. No writes, ever."""

from __future__ import annotations

from collections.abc import Callable

from .client import DiscordClient
from .models import Channel, CloneOptions, Emoji, GuildSnapshot, Message, Role, Sticker

Progress = Callable[[int], None]


def _rows(payload: object) -> list[dict[str, object]]:
    if not isinstance(payload, list):
        return []
    return [row for row in payload if isinstance(row, dict)]


def fetch_roles(client: DiscordClient, guild_id: str) -> tuple[Role, ...]:
    payload = client.get_json(f"/guilds/{guild_id}")
    return tuple(Role.from_api(row) for row in _rows(payload.get("roles")))


def fetch_channels(client: DiscordClient, guild_id: str) -> tuple[Channel, ...]:
    rows = _rows(client.request("GET", f"/guilds/{guild_id}/channels"))
    return tuple(ch for ch in (Channel.from_api(row) for row in rows) if ch is not None)


def fetch_emojis(client: DiscordClient, guild_id: str) -> tuple[Emoji, ...]:
    rows = _rows(client.request("GET", f"/guilds/{guild_id}/emojis"))
    return tuple(Emoji.from_api(row) for row in rows if row.get("id"))


def fetch_stickers(client: DiscordClient, guild_id: str) -> tuple[Sticker, ...]:
    rows = _rows(client.request("GET", f"/guilds/{guild_id}/stickers", allow_404=True))
    return tuple(Sticker.from_api(row) for row in rows if row.get("id"))


def collect_messages(
    client: DiscordClient,
    channel_id: str,
    *,
    limit: int,
    budget: int | None = None,
    page_size: int = 100,
) -> tuple[Message, ...]:
    """Newest-first paging turned into oldest-first order.

    ``limit`` is per channel; ``budget`` caps the whole run (``None`` = unlimited). mimic.py
    stopped at a hard 100 with no way to ask for more or fewer.
    """
    if limit <= 0:
        return ()
    ceiling = limit if budget is None else min(limit, budget)
    if ceiling <= 0:
        return ()
    collected: list[Message] = []
    for page in client.fetch_pages(
        f"/channels/{channel_id}/messages", params={}, page_size=page_size
    ):
        for row in page:
            collected.append(Message.from_api(row))
            if len(collected) >= ceiling:
                break
        if len(collected) >= ceiling:
            break
    collected.sort(key=lambda m: int(m.id))
    return tuple(collected)


def read_source_guild(
    client: DiscordClient,
    guild_id: str,
    options: CloneOptions,
    *,
    progress: Progress | None = None,
) -> GuildSnapshot:
    payload = client.get_json(f"/guilds/{guild_id}")
    name = payload.get("name")
    icon = payload.get("icon")
    roles = tuple(Role.from_api(row) for row in _rows(payload.get("roles")))
    channels = fetch_channels(client, guild_id)

    emojis = fetch_emojis(client, guild_id) if options.clone_emojis else ()
    stickers = fetch_stickers(client, guild_id) if options.clone_stickers else ()

    messages: dict[str, tuple[Message, ...]] = {}
    if options.clone_messages:
        remaining: int | None = options.messages_total_limit or None
        for channel in channels:
            if channel.kind == 4 or not options.wants(channel):
                continue
            if remaining is not None and remaining <= 0:
                break
            batch = collect_messages(
                client, channel.id, limit=options.messages_limit, budget=remaining
            )
            if batch:
                messages[channel.id] = batch
                if remaining is not None:
                    remaining -= len(batch)
            if progress is not None:
                progress(1)

    return GuildSnapshot(
        id=guild_id,
        name=name if isinstance(name, str) else "server",
        icon=icon if isinstance(icon, str) else None,
        roles=roles,
        channels=channels,
        emojis=emojis,
        stickers=stickers,
        messages=messages,
    )


__all__ = [
    "collect_messages",
    "fetch_channels",
    "fetch_emojis",
    "fetch_roles",
    "fetch_stickers",
    "read_source_guild",
]
