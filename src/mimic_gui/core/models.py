"""Immutable-ish value types shared by the engine.

Discord ids are kept as ``str`` everywhere. They are snowflakes, they survive JSON, and
no arithmetic is ever done on them.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

OverwriteKind = Literal["role", "member"]
CHANNEL_TEXT = 0
CHANNEL_VOICE = 2
CHANNEL_CATEGORY = 4
CHANNEL_ANNOUNCEMENT = 5
CHANNEL_STAGE = 13
CHANNEL_FORUM = 15
GUILD_CHANNEL_TYPES = frozenset(
    {
        CHANNEL_TEXT,
        CHANNEL_VOICE,
        CHANNEL_CATEGORY,
        CHANNEL_ANNOUNCEMENT,
        CHANNEL_STAGE,
        CHANNEL_FORUM,
    }
)


def _str(raw: dict[str, Any], key: str, default: str = "") -> str:
    value = raw.get(key, default)
    return value if isinstance(value, str) else default


def _int(raw: dict[str, Any], key: str, default: int = 0) -> int:
    value = raw.get(key, default)
    if isinstance(value, bool):
        return default
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            return int(value)
        except ValueError:
            return default
    return default


def _bool(raw: dict[str, Any], key: str, default: bool = False) -> bool:
    value = raw.get(key, default)
    return value if isinstance(value, bool) else default


@dataclass(frozen=True, slots=True)
class Overwrite:
    """One permission overwrite, already discriminated by target kind."""

    target_id: str
    target_type: OverwriteKind
    allow: int
    deny: int

    @classmethod
    def from_api(cls, raw: dict[str, Any]) -> Overwrite | None:
        kind_raw = _int(raw, "type", -1)
        if kind_raw == 0:
            kind: OverwriteKind = "role"
        elif kind_raw == 1:
            # Member overwrites are dropped: Discord refuses them on create and the
            # loose int/bool comparison in mimic.py let them through.
            return None
        else:
            return None
        return cls(
            target_id=_str(raw, "id"),
            target_type=kind,
            allow=_int(raw, "allow"),
            deny=_int(raw, "deny"),
        )

    def to_api(self, target_id: str) -> dict[str, Any]:
        return {
            "id": target_id,
            "type": 0,
            "allow": str(self.allow),
            "deny": str(self.deny),
        }


@dataclass(frozen=True, slots=True)
class Role:
    id: str
    name: str
    color: int
    hoist: bool
    mentionable: bool
    permissions: int
    position: int
    managed: bool = False
    is_everyone: bool = False

    @classmethod
    def from_api(cls, raw: dict[str, Any]) -> Role:
        role_id = _str(raw, "id")
        name = _str(raw, "name", "role")
        return cls(
            id=role_id,
            name=name,
            color=_int(raw, "color"),
            hoist=_bool(raw, "hoist"),
            mentionable=_bool(raw, "mentionable"),
            permissions=_int(raw, "permissions"),
            position=_int(raw, "position"),
            managed=_bool(raw, "managed"),
            is_everyone=name == "@everyone",
        )


@dataclass(frozen=True, slots=True)
class Channel:
    id: str
    name: str
    kind: int
    position: int
    parent_id: str | None
    topic: str
    nsfw: bool
    slowmode: int
    bitrate: int
    user_limit: int
    overwrites: tuple[Overwrite, ...] = ()

    @classmethod
    def from_api(cls, raw: dict[str, Any]) -> Channel | None:
        kind = _int(raw, "type", -1)
        if kind not in GUILD_CHANNEL_TYPES:
            return None
        parent = raw.get("parent_id")
        return cls(
            id=_str(raw, "id"),
            name=_str(raw, "name", "channel"),
            kind=kind,
            position=_int(raw, "position"),
            parent_id=parent if isinstance(parent, str) else None,
            topic=_str(raw, "topic"),
            nsfw=_bool(raw, "nsfw"),
            slowmode=_int(raw, "rate_limit_per_user"),
            bitrate=_int(raw, "bitrate", 64000),
            user_limit=_int(raw, "user_limit"),
            overwrites=tuple(
                ow
                for ow in (
                    Overwrite.from_api(item) for item in raw.get("permission_overwrites") or []
                )
                if ow is not None
            ),
        )


@dataclass(frozen=True, slots=True)
class Emoji:
    id: str
    name: str
    animated: bool

    @classmethod
    def from_api(cls, raw: dict[str, Any]) -> Emoji:
        return cls(
            id=_str(raw, "id"), name=_str(raw, "name", "emoji"), animated=_bool(raw, "animated")
        )


@dataclass(frozen=True, slots=True)
class Sticker:
    id: str
    name: str
    description: str
    tags: str
    format_type: int

    @classmethod
    def from_api(cls, raw: dict[str, Any]) -> Sticker:
        return cls(
            id=_str(raw, "id"),
            name=_str(raw, "name", "sticker"),
            description=_str(raw, "description"),
            tags=_str(raw, "tags"),
            format_type=_int(raw, "format_type", 1),
        )


@dataclass(frozen=True, slots=True)
class Attachment:
    url: str
    filename: str
    size: int

    @classmethod
    def from_api(cls, raw: dict[str, Any]) -> Attachment:
        return cls(
            url=_str(raw, "url"),
            filename=_str(raw, "filename", "file"),
            size=_int(raw, "size"),
        )


@dataclass(frozen=True, slots=True)
class Message:
    id: str
    author_name: str
    author_avatar: str
    content: str
    timestamp: str
    attachments: tuple[Attachment, ...] = ()

    @classmethod
    def from_api(cls, raw: dict[str, Any]) -> Message:
        author = raw.get("author")
        author_map: dict[str, Any] = author if isinstance(author, dict) else {}
        return cls(
            id=_str(raw, "id"),
            author_name=_str(author_map, "global_name") or _str(author_map, "username", "user"),
            author_avatar=_str(author_map, "avatar"),
            content=_str(raw, "content"),
            timestamp=_str(raw, "timestamp"),
            attachments=tuple(
                Attachment.from_api(item)
                for item in raw.get("attachments") or []
                if isinstance(item, dict)
            ),
        )


@dataclass(frozen=True, slots=True)
class GuildSnapshot:
    id: str
    name: str
    icon: str | None
    roles: tuple[Role, ...]
    channels: tuple[Channel, ...]
    emojis: tuple[Emoji, ...]
    stickers: tuple[Sticker, ...]
    messages: dict[str, tuple[Message, ...]] = field(default_factory=dict)

    @property
    def categories(self) -> tuple[Channel, ...]:
        return tuple(ch for ch in self.channels if ch.kind == CHANNEL_CATEGORY)

    @property
    def leaves(self) -> tuple[Channel, ...]:
        return tuple(ch for ch in self.channels if ch.kind != CHANNEL_CATEGORY)

    def message_count(self) -> int:
        return sum(len(v) for v in self.messages.values())


@dataclass(slots=True)
class CloneOptions:
    clone_roles: bool = True
    clone_categories: bool = True
    clone_text_channels: bool = True
    clone_voice_channels: bool = True
    clone_emojis: bool = True
    clone_stickers: bool = True
    clone_messages: bool = False
    clone_name_icon: bool = True
    wipe_target: bool = True
    skip_attachments: bool = False
    messages_limit: int = 50
    messages_total_limit: int = 0
    max_attachment_bytes: int = 256 * 1024 * 1024

    def wants(self, channel: Channel) -> bool:
        if channel.kind == CHANNEL_CATEGORY:
            return self.clone_categories
        if channel.kind == CHANNEL_VOICE:
            return self.clone_voice_channels
        return self.clone_text_channels


@dataclass(slots=True)
class Counters:
    roles: int = 0
    channels: int = 0
    emojis: int = 0
    stickers: int = 0
    messages: int = 0
    attachments: int = 0
    overwrites_dropped: int = 0
    bytes_uploaded: int = 0
    skipped: int = 0

    def snapshot(self) -> dict[str, int]:
        return {
            "roles": self.roles,
            "channels": self.channels,
            "emojis": self.emojis,
            "stickers": self.stickers,
            "messages": self.messages,
            "attachments": self.attachments,
            "overwrites_dropped": self.overwrites_dropped,
            "bytes_uploaded": self.bytes_uploaded,
            "skipped": self.skipped,
        }
