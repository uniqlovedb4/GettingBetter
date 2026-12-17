"""Building the destination guild: roles, emojis, stickers, channels, messages.

Every function takes the id maps produced by the step before it, so an overwrite or a
mention always points at the object that actually exists in the target guild.
"""

from __future__ import annotations

import base64
from collections.abc import Callable
from typing import Any

from .client import DiscordClient, cdn_emoji_url, cdn_icon_url, cdn_sticker_url
from .errors import ApiError
from .models import (
    CHANNEL_ANNOUNCEMENT,
    CHANNEL_CATEGORY,
    CHANNEL_FORUM,
    CHANNEL_STAGE,
    CHANNEL_TEXT,
    CHANNEL_VOICE,
    Channel,
    CloneOptions,
    Counters,
    GuildSnapshot,
    Message,
    Role,
    Sticker,
)
from .plan import remap_mentions, remap_overwrites

Log = Callable[[str, str], None]
Progress = Callable[[int], None]

ROLE_COLOR_MASK = 0xFFFFFF
_MAX_ATTACHMENTS = 5
_MAX_ATTACHMENT_BYTES = 25 * 1024 * 1024


def _noop_log(level: str, text: str) -> None:
    return None


def rename_guild(
    client: DiscordClient,
    guild_id: str,
    source: GuildSnapshot,
    *,
    log: Log | None = None,
) -> None:
    """Set the name, then the icon. Icon failure never fails the rename.

    mimic.py tried one PATCH and gave up; the fallback here is name-first so a missing
    ``MANAGE_GUILD`` on icons does not hide the rename.
    """
    log = log or _noop_log
    try:
        client.patch(f"/guilds/{guild_id}", {"name": source.name}, reason="Mimic: rename")
    except ApiError as exc:
        log("warn", f"could not rename target: {exc.message}")
        return
    log("ok", f"renamed target to {source.name}")
    if not source.icon:
        return
    url = cdn_icon_url(source.id, source.icon, size=1024)
    if not url:
        return
    try:
        blob = client.download(url, max_bytes=8 * 1024 * 1024)
    except ApiError as exc:
        log("warn", f"icon download failed, continuing without it: {exc.message}")
        return
    try:
        # The guild icon is a base64 data URI inside the JSON body, not a multipart upload.
        client.patch(
            f"/guilds/{guild_id}",
            {"icon": _data_uri(blob, "image/png")},
            reason="Mimic: icon",
        )
    except ApiError:
        # The icon is decoration; a failed upload must not stop the clone.
        log("warn", "icon upload failed, continuing without it")


def _data_uri(blob: bytes, mime: str) -> str:
    return f"data:{mime};base64,{base64.b64encode(blob).decode('ascii')}"


def create_roles(
    client: DiscordClient,
    guild_id: str,
    source: GuildSnapshot,
    *,
    log: Log | None = None,
    progress: Progress | None = None,
    counters: Counters | None = None,
) -> dict[str, str]:
    """Create every non-``@everyone``, non-managed role. Returns old-id -> new-id."""
    log = log or _noop_log
    counters = counters or Counters()
    role_map: dict[str, str] = {}
    wanted = sorted(
        (r for r in source.roles if not r.is_everyone and not r.managed),
        key=lambda r: r.position,
        reverse=True,
    )
    for role in wanted:
        payload: dict[str, Any] = {
            "name": role.name,
            "permissions": str(role.permissions),
            "color": role.color & ROLE_COLOR_MASK,
            "hoist": role.hoist,
            "mentionable": role.mentionable,
        }
        try:
            created = client.post(f"/guilds/{guild_id}/roles", payload, reason="Mimic: create role")
        except ApiError as exc:
            counters.skipped += 1
            log("warn", f"role {role.name} skipped: {exc.message}")
            if progress is not None:
                progress(1)
            continue
        new_id = created.get("id")
        if isinstance(new_id, str):
            role_map[role.id] = new_id
        counters.roles += 1
        if progress is not None:
            progress(1)
    if counters.roles:
        log("ok", f"created {counters.roles} roles")

    _reorder_roles(client, guild_id, wanted, role_map, log=log)
    return role_map


def _reorder_roles(
    client: DiscordClient,
    guild_id: str,
    wanted: list[Role],
    role_map: dict[str, str],
    *,
    log: Log,
) -> None:
    """One bulk PATCH positions roles in descending order, highest first."""
    positions: list[dict[str, Any]] = []
    total = len(wanted)
    for index, role in enumerate(wanted):
        new_id = role_map.get(role.id)
        if not new_id:
            continue
        positions.append({"id": new_id, "position": total - index})
    if not positions:
        return
    try:
        client.patch(f"/guilds/{guild_id}/roles", positions, reason="Mimic: order roles")
    except ApiError as exc:
        log("warn", f"role order left as created: {exc.message}")


def create_emojis(
    client: DiscordClient,
    guild_id: str,
    source: GuildSnapshot,
    options: CloneOptions,
    *,
    log: Log | None = None,
    progress: Progress | None = None,
    counters: Counters | None = None,
) -> dict[str, str]:
    log = log or _noop_log
    counters = counters or Counters()
    emoji_map: dict[str, str] = {}
    if not options.clone_emojis:
        return emoji_map

    limit = _guild_limit(client, guild_id, "emoji_limit", default=50)
    existing = _existing_count(client, f"/guilds/{guild_id}/emojis")
    room = max(0, limit - existing)
    if room <= 0:
        log("warn", "emoji slots full, none uploaded")
        return emoji_map

    for emoji in source.emojis[:room]:
        url = cdn_emoji_url(emoji.id, emoji.animated)
        try:
            blob = client.download(url, max_bytes=512 * 1024)
            created = client.upload(
                f"/guilds/{guild_id}/emojis",
                payload={"name": emoji.name},
                filename=f"{emoji.name}.{'gif' if emoji.animated else 'png'}",
                blob=blob,
                field="image",
                content_type="image/gif" if emoji.animated else "image/png",
            )
        except ApiError as exc:
            counters.skipped += 1
            log("warn", f"emoji {emoji.name} skipped: {exc.message}")
            continue
        finally:
            if progress is not None:
                progress(1)
        new_id = created.get("id")
        if isinstance(new_id, str):
            emoji_map[emoji.id] = new_id
        counters.emojis += 1

    if counters.emojis:
        log("ok", f"uploaded {counters.emojis} emojis")
    if len(source.emojis) > room:
        log("warn", f"{len(source.emojis) - room} emojis over the slot limit were not uploaded")
    return emoji_map


def create_stickers(
    client: DiscordClient,
    guild_id: str,
    source: GuildSnapshot,
    options: CloneOptions,
    *,
    log: Log | None = None,
    progress: Progress | None = None,
    counters: Counters | None = None,
) -> dict[str, str]:
    log = log or _noop_log
    counters = counters or Counters()
    sticker_map: dict[str, str] = {}
    if not options.clone_stickers or not source.stickers:
        return sticker_map

    limit = _guild_limit(client, guild_id, "sticker_limit", default=5)
    existing = _existing_count(client, f"/guilds/{guild_id}/stickers")
    room = max(0, limit - existing)
    if room <= 0:
        log("warn", "sticker slots full, none uploaded")
        return sticker_map

    for sticker in source.stickers[:room]:
        try:
            new_id = _upload_sticker(client, guild_id, sticker)
        except ApiError as exc:
            counters.skipped += 1
            log("warn", f"sticker {sticker.name} skipped: {exc.message}")
            continue
        finally:
            if progress is not None:
                progress(1)
        if new_id:
            sticker_map[sticker.id] = new_id
            counters.stickers += 1

    if counters.stickers:
        log("ok", f"uploaded {counters.stickers} stickers")
    if len(source.stickers) > room:
        log("warn", f"{len(source.stickers) - room} stickers over the slot limit were not uploaded")
    return sticker_map


def _upload_sticker(client: DiscordClient, guild_id: str, sticker: Sticker) -> str | None:
    if sticker.format_type == 3:
        raise ApiError(0, "lottie stickers cannot be re-uploaded by a user token")
    url = cdn_sticker_url(sticker.id, sticker.format_type)
    blob = client.download(url, max_bytes=1024 * 1024)
    created = client.upload(
        f"/guilds/{guild_id}/stickers",
        payload={
            "name": sticker.name,
            "description": sticker.description or sticker.name,
            "tags": sticker.tags or "mimic",
        },
        filename=f"{sticker.name}.png",
        blob=blob,
        field="file",
        content_type="image/png",
    )
    new_id = created.get("id")
    return new_id if isinstance(new_id, str) else None


def _guild_limit(client: DiscordClient, guild_id: str, key: str, *, default: int) -> int:
    payload = client.get_json(f"/guilds/{guild_id}")
    value = payload.get(key)
    return value if isinstance(value, int) and not isinstance(value, bool) else default


def _existing_count(client: DiscordClient, path: str) -> int:
    try:
        rows = client.request("GET", path, allow_404=True)
    except ApiError:
        return 0
    return len(rows) if isinstance(rows, list) else 0


def create_channels(
    client: DiscordClient,
    guild_id: str,
    source: GuildSnapshot,
    options: CloneOptions,
    role_map: dict[str, str],
    *,
    log: Log | None = None,
    progress: Progress | None = None,
    counters: Counters | None = None,
) -> dict[str, str]:
    """Categories first, then leaves whose ``parent_id`` is already mapped."""
    log = log or _noop_log
    counters = counters or Counters()
    channel_map: dict[str, str] = {}
    ordered = [ch for ch in _creation_order(source.channels) if options.wants(ch)]

    for channel in ordered:
        parent = channel_map.get(channel.parent_id or "")
        overwrites, dropped = remap_overwrites(channel.overwrites, role_map)
        counters.overwrites_dropped += dropped
        payload: dict[str, Any] = {
            "name": channel.name,
            "type": _channel_type(channel),
            "permission_overwrites": overwrites,
        }
        if institution := _channel_payload_extras(channel, parent):
            payload.update(institution)

        try:
            created = client.post(
                f"/guilds/{guild_id}/channels", payload, reason="Mimic: create channel"
            )
        except ApiError as exc:
            counters.skipped += 1
            log("warn", f"channel {channel.name} skipped: {exc.message}")
            if progress is not None:
                progress(1)
            continue
        new_id = created.get("id")
        if isinstance(new_id, str):
            channel_map[channel.id] = new_id
        counters.channels += 1
        if progress is not None:
            progress(1)

    if counters.channels:
        log("ok", f"created {counters.channels} channels")
    if counters.overwrites_dropped:
        log("info", f"dropped {counters.overwrites_dropped} member overwrites")
    return channel_map


def _creation_order(channels: tuple[Channel, ...]) -> list[Channel]:
    categories = sorted(
        (ch for ch in channels if ch.kind == CHANNEL_CATEGORY), key=lambda c: (c.position, c.name)
    )
    order = {cat.id: index for index, cat in enumerate(categories)}
    leaves = sorted(
        (ch for ch in channels if ch.kind != CHANNEL_CATEGORY),
        key=lambda c: (order.get(c.parent_id or "", len(order)), c.position, c.name),
    )
    return categories + leaves


def _channel_type(channel: Channel) -> int:
    if channel.kind == CHANNEL_ANNOUNCEMENT:
        return CHANNEL_TEXT
    if channel.kind == CHANNEL_STAGE:
        return CHANNEL_VOICE
    if channel.kind == CHANNEL_FORUM:
        # Forum channels need a tag layout the API will not take from a plain create.
        return CHANNEL_TEXT
    return channel.kind


def _channel_payload_extras(channel: Channel, parent: str | None) -> dict[str, Any]:
    extras: dict[str, Any] = {}
    if parent:
        extras["parent_id"] = parent
    if channel.kind in (CHANNEL_TEXT, CHANNEL_ANNOUNCEMENT):
        if channel.topic:
            extras["topic"] = channel.topic
        if channel.nsfw:
            extras["nsfw"] = True
        if channel.slowmode:
            extras["rate_limit_per_user"] = channel.slowmode
    if channel.kind in (CHANNEL_VOICE, 13):
        if channel.bitrate:
            extras["bitrate"] = channel.bitrate
        if channel.user_limit:
            extras["user_limit"] = channel.user_limit
    return extras


def replay_messages(
    client: DiscordClient,
    guild_id: str,
    source: GuildSnapshot,
    options: CloneOptions,
    channel_map: dict[str, str],
    role_map: dict[str, str],
    *,
    log: Log | None = None,
    progress: Progress | None = None,
    counters: Counters | None = None,
) -> None:
    """One webhook per channel, created, used, deleted in a ``finally``."""
    log = log or _noop_log
    counters = counters or Counters()
    if not options.clone_messages:
        return

    channel_by_id = {ch.id: ch for ch in source.channels}
    for old_id, messages in source.messages.items():
        new_id = channel_map.get(old_id)
        if not new_id or not messages:
            continue
        channel = channel_by_id.get(old_id)
        if channel is None or channel.kind == CHANNEL_CATEGORY:
            continue
        try:
            _replay_channel(
                client,
                new_id,
                messages,
                role_map,
                channel_map,
                options,
                counters=counters,
                progress=progress,
            )
        except ApiError as exc:
            log("warn", f"{channel.name}: message replay stopped - {exc.message}")
        except Exception as exc:
            log("warn", f"{channel.name}: message replay stopped - {exc}")

    if counters.messages:
        log("ok", f"replayed {counters.messages} messages")


def _replay_channel(
    client: DiscordClient,
    channel_id: str,
    messages: tuple[Message, ...],
    role_map: dict[str, str],
    channel_map: dict[str, str],
    options: CloneOptions,
    *,
    counters: Counters,
    progress: Progress | None,
) -> None:
    webhook: dict[str, Any] | None = None
    try:
        webhook = client.post(
            f"/channels/{channel_id}/webhooks",
            {"name": "Mimic"},
            reason="Mimic: replay messages",
        )
    except ApiError:
        webhook = None

    webhook_id = webhook.get("id") if isinstance(webhook, dict) else None
    webhook_token = webhook.get("token") if isinstance(webhook, dict) else None
    use_webhook = isinstance(webhook_id, str) and isinstance(webhook_token, str)

    try:
        for message in messages:
            content = remap_mentions(message.content, role_map, channel_map)
            files: list[tuple[str, bytes, str]] = []
            if not options.skip_attachments and options.max_attachment_bytes > 0:
                files = _fetch_attachments(client, message, options, counters)

            payload: dict[str, Any] = {
                "content": content,
                "username": message.author_name or "Mimic",
                "allowed_mentions": {"parse": []},
            }
            if files:
                payload["attachments"] = [{"id": index} for index in range(len(files))]

            try:
                if use_webhook and isinstance(webhook_id, str) and isinstance(webhook_token, str):
                    _send_via_webhook(client, webhook_id, webhook_token, payload, files)
                else:
                    _send_via_channel(client, channel_id, payload, files)
            except ApiError:
                counters.skipped += 1
            else:
                counters.messages += 1
            if progress is not None:
                progress(1)
    finally:
        if use_webhook:
            client.delete(f"/webhooks/{webhook_id}/{webhook_token}", allow_404=True)


def _fetch_attachments(
    client: DiscordClient,
    message: Message,
    options: CloneOptions,
    counters: Counters,
) -> list[tuple[str, bytes, str]]:
    files: list[tuple[str, bytes, str]] = []
    for attachment in message.attachments[:_MAX_ATTACHMENTS]:
        if attachment.size > _MAX_ATTACHMENT_BYTES:
            counters.skipped += 1
            continue
        remaining = options.max_attachment_bytes - counters.bytes_uploaded
        if remaining <= 0:
            counters.skipped += 1
            continue
        try:
            blob = client.download(attachment.url, max_bytes=min(remaining, _MAX_ATTACHMENT_BYTES))
        except ApiError:
            counters.skipped += 1
            continue
        counters.bytes_uploaded += len(blob)
        files.append((attachment.filename, blob, "application/octet-stream"))
    return files


def _send_via_webhook(
    client: DiscordClient,
    webhook_id: str,
    webhook_token: str,
    payload: dict[str, Any],
    files: list[tuple[str, bytes, str]],
) -> None:
    path = f"/webhooks/{webhook_id}/{webhook_token}"
    if files:
        client.upload_many(path, payload=payload, blobs=files)
    else:
        client.post(path, payload)


def _send_via_channel(
    client: DiscordClient,
    channel_id: str,
    payload: dict[str, Any],
    files: list[tuple[str, bytes, str]],
) -> None:
    path = f"/channels/{channel_id}/messages"
    if files:
        client.upload_many(path, payload=payload, blobs=files)
    else:
        client.post(path, payload)


def verify_target(client: DiscordClient, guild_id: str) -> dict[str, int]:
    """Re-read the target and report what is actually there."""
    payload = client.get_json(f"/guilds/{guild_id}")
    roles = payload.get("roles")
    role_count = len(roles) if isinstance(roles, list) else 0
    channels = client.request("GET", f"/guilds/{guild_id}/channels")
    channel_count = len(channels) if isinstance(channels, list) else 0
    return {"roles": role_count, "channels": channel_count}


__all__ = [
    "create_channels",
    "create_emojis",
    "create_roles",
    "create_stickers",
    "rename_guild",
    "replay_messages",
    "verify_target",
]
