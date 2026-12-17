"""Planning: pure transforms plus the ordered step list shown before Start.

Everything here is deterministic and side-effect free, which is why it is the bulk of the
test suite.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Final

from .models import CHANNEL_CATEGORY, Channel, CloneOptions, GuildSnapshot, Overwrite

_MENTION_RES: Final = {
    "role": re.compile(r"<@&(\d+)>"),
    "user": re.compile(r"<@!?(\d+)>"),
    "channel": re.compile(r"<#(\d+)>"),
}


class Phase(StrEnum):
    SNAPSHOT = "snapshot"
    WIPE = "wipe"
    ROLES = "roles"
    EMOJIS = "emojis"
    CHANNELS = "channels"
    MESSAGES = "messages"
    FINISH = "finish"


@dataclass(frozen=True, slots=True)
class PlanStep:
    phase: Phase
    title: str
    detail: str
    units: int = 1


@dataclass(slots=True)
class Plan:
    steps: list[PlanStep] = field(default_factory=list)
    source_name: str = ""
    target_name: str = ""
    total_units: int = 0

    def extend(self, step: PlanStep) -> None:
        self.steps.append(step)
        self.total_units += step.units

    def phases(self) -> list[tuple[Phase, list[PlanStep]]]:
        grouped: list[tuple[Phase, list[PlanStep]]] = []
        for step in self.steps:
            if grouped and grouped[-1][0] is step.phase:
                grouped[-1][1].append(step)
            else:
                grouped.append((step.phase, [step]))
        return grouped


def remap_overwrites(
    overwrites: tuple[Overwrite, ...],
    role_map: dict[str, str],
    channel_map: dict[str, str] | None = None,
) -> tuple[list[dict[str, object]], int]:
    """Rewrite overwrite targets through the id maps.

    Member overwrites (``type`` 1) are dropped here, once, and counted. mimic.py let them
    through because ``True == 1``.
    """
    out: list[dict[str, object]] = []
    dropped = 0
    channel_map = channel_map or {}
    for ow in overwrites:
        if ow.target_type != "role":
            dropped += 1
            continue
        new_id = channel_map.get(ow.target_id) or role_map.get(ow.target_id)
        if not new_id:
            dropped += 1
            continue
        out.append({"id": new_id, "type": 0, "allow": str(ow.allow), "deny": str(ow.deny)})
    return out, dropped


def remap_mentions(
    content: str,
    role_map: dict[str, str],
    channel_map: dict[str, str],
    user_map: dict[str, str] | None = None,
) -> str:
    """Rewrite ``<@&id>``, ``<@id>``, ``<#id>`` to the new snowflakes.

    Unknown ids are left alone rather than stripped: a dangling id renders as nothing, a
    silently deleted sentence reads as a bug.
    """
    user_map = user_map or {}

    def role_sub(match: re.Match[str]) -> str:
        return f"<@&{role_map.get(match.group(1), match.group(1))}>"

    def user_sub(match: re.Match[str]) -> str:
        mapped = user_map.get(match.group(1))
        return f"<@{mapped}>" if mapped else match.group(0)

    def channel_sub(match: re.Match[str]) -> str:
        mapped = channel_map.get(match.group(1))
        return f"<#{mapped}>" if mapped else match.group(0)

    content = _MENTION_RES["role"].sub(role_sub, content)
    content = _MENTION_RES["channel"].sub(channel_sub, content)
    return _MENTION_RES["user"].sub(user_sub, content)


def category_position(channel: Channel) -> int:
    return channel.position


def sort_for_creation(channels: tuple[Channel, ...]) -> tuple[Channel, ...]:
    """Categories first, then leaves ordered by (parent position, own position, name)."""
    categories = sorted(
        (ch for ch in channels if ch.kind == CHANNEL_CATEGORY), key=lambda c: (c.position, c.name)
    )
    order = {cat.id: index for index, cat in enumerate(categories)}
    leaves = sorted(
        (ch for ch in channels if ch.kind != CHANNEL_CATEGORY),
        key=lambda c: (order.get(c.parent_id or "", len(order)), c.position, c.name),
    )
    return tuple(categories) + tuple(leaves)


def build_plan(source: GuildSnapshot, target_name: str, options: CloneOptions) -> Plan:
    """Exact ordered work list. ``units`` is what the progress bar counts."""
    plan = Plan(source_name=source.name, target_name=target_name)
    plan.extend(
        PlanStep(Phase.SNAPSHOT, "Read source", f"{source.name} ({len(source.roles)} roles)", 0)
    )

    if options.wipe_target:
        plan.extend(PlanStep(Phase.WIPE, "Clear target", "delete existing channels and roles", 2))

    if options.clone_name_icon:
        plan.extend(PlanStep(Phase.ROLES, "Rename target", source.name, 1))

    kept_roles = [r for r in source.roles if not r.is_everyone and not r.managed]
    if options.clone_roles:
        plan.extend(
            PlanStep(
                Phase.ROLES, "Create roles", f"{len(kept_roles)} roles", max(1, len(kept_roles))
            )
        )

    if options.clone_emojis and source.emojis:
        plan.extend(
            PlanStep(
                Phase.EMOJIS, "Upload emojis", f"{len(source.emojis)} emojis", len(source.emojis)
            )
        )
    if options.clone_stickers and source.stickers:
        plan.extend(
            PlanStep(
                Phase.EMOJIS,
                "Upload stickers",
                f"{len(source.stickers)} stickers",
                len(source.stickers),
            )
        )

    wanted = [ch for ch in sort_for_creation(source.channels) if options.wants(ch)]
    if wanted:
        plan.extend(
            PlanStep(Phase.CHANNELS, "Create channels", f"{len(wanted)} channels", len(wanted))
        )

    if options.clone_messages:
        total = 0
        for channel in source.channels:
            if channel.kind != CHANNEL_CATEGORY and options.wants(channel):
                total += len(source.messages.get(channel.id, ()))
        plan.extend(PlanStep(Phase.MESSAGES, "Replay messages", f"{total} messages", max(1, total)))

    plan.extend(PlanStep(Phase.FINISH, "Verify", "re-read target", 1))
    return plan


def expected_counts(source: GuildSnapshot, options: CloneOptions) -> dict[str, int]:
    return {
        "roles": len([r for r in source.roles if not r.is_everyone and not r.managed])
        if options.clone_roles
        else 0,
        "channels": len([ch for ch in source.channels if options.wants(ch)]),
        "emojis": len(source.emojis) if options.clone_emojis else 0,
        "stickers": len(source.stickers) if options.clone_stickers else 0,
        "messages": source.message_count() if options.clone_messages else 0,
    }


__all__ = [
    "Phase",
    "Plan",
    "PlanStep",
    "build_plan",
    "category_position",
    "expected_counts",
    "remap_mentions",
    "remap_overwrites",
    "sort_for_creation",
]
