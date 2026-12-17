"""The job: read source, optionally clear target, rebuild it, verify.

Layering is deliberate. ``run_clone`` knows the order of the phases and nothing about
widgets, queues, or threads; the UI worker in :mod:`mimic_gui.state` pumps the callbacks
it hands in. That keeps this file testable and keeps every widget on the UI thread.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass

from .backup import read_source_guild
from .client import DiscordClient
from .errors import Cancelled
from .models import CloneOptions, Counters
from .plan import Phase, Plan, build_plan
from .rebuild import (
    create_channels,
    create_emojis,
    create_roles,
    create_stickers,
    rename_guild,
    replay_messages,
    verify_target,
)
from .wipe import wipe_guild

Log = Callable[[str, str], None]
Progress = Callable[[int, int], None]
PhaseCallback = Callable[[str], None]


@dataclass(frozen=True, slots=True)
class CloneReport:
    """Everything the summary card needs, with no live objects in it."""

    source_name: str
    target_name: str
    counters: dict[str, int]
    verified: dict[str, int]
    duration_seconds: float
    cancelled: bool = False

    @property
    def copied(self) -> int:
        return sum(
            self.counters.get(key, 0)
            for key in ("roles", "channels", "emojis", "stickers", "messages")
        )


def _noop_log(level: str, text: str) -> None:
    return None


def _noop_progress(done: int, total: int) -> None:
    return None


def _noop_phase(name: str) -> None:
    return None


def run_clone(
    source_client: DiscordClient,
    target_client: DiscordClient,
    source_guild_id: str,
    target_guild_id: str,
    options: CloneOptions,
    *,
    log: Log | None = None,
    progress: Progress | None = None,
    on_phase: PhaseCallback | None = None,
) -> CloneReport:
    """Run every phase in order and return a report.

    Cancellation lives on the clients; both raise :class:`Cancelled` between units. The
    target may be half-built at that point, which is why the plan is shown before Start.
    """
    log = log or _noop_log
    progress = progress or _noop_progress
    on_phase = on_phase or _noop_phase
    counters = Counters()
    started = time.monotonic()

    def check() -> None:
        source_client.check_cancel()
        if target_client is not source_client:
            target_client.check_cancel()

    check()
    on_phase(Phase.SNAPSHOT.value)
    log("info", f"reading source {source_guild_id}")
    snapshot = read_source_guild(source_client, source_guild_id, options)
    log(
        "ok",
        f"source read: {len(snapshot.roles)} roles, {len(snapshot.channels)} channels, "
        f"{snapshot.message_count()} messages",
    )

    target_name = _target_name(target_client, target_guild_id)
    plan = build_plan(snapshot, target_name, options)
    total = max(1, plan.total_units)
    done = 0

    def step() -> None:
        nonlocal done
        done = min(total, done + 1)
        progress(done, total)

    try:
        if options.wipe_target:
            on_phase(Phase.WIPE.value)
            log("info", f"clearing {target_name}")
            channels_removed, roles_removed = wipe_guild(target_client, target_guild_id, log=log)
            log("ok", f"cleared {channels_removed} channels and {roles_removed} roles")

        on_phase(Phase.ROLES.value)
        if options.clone_name_icon:
            check()
            rename_guild(target_client, target_guild_id, snapshot, log=log)

        role_map: dict[str, str] = {}
        if options.clone_roles:
            check()
            role_map = create_roles(
                target_client,
                target_guild_id,
                snapshot,
                log=log,
                progress=lambda _n: step(),
                counters=counters,
            )

        on_phase(Phase.EMOJIS.value)
        if options.clone_emojis:
            check()
            create_emojis(
                target_client,
                target_guild_id,
                snapshot,
                options,
                log=log,
                progress=lambda _n: step(),
                counters=counters,
            )
        if options.clone_stickers:
            check()
            create_stickers(
                target_client,
                target_guild_id,
                snapshot,
                options,
                log=log,
                progress=lambda _n: step(),
                counters=counters,
            )

        on_phase(Phase.CHANNELS.value)
        check()
        channel_map = create_channels(
            target_client,
            target_guild_id,
            snapshot,
            options,
            role_map,
            log=log,
            progress=lambda _n: step(),
            counters=counters,
        )

        on_phase(Phase.MESSAGES.value)
        if options.clone_messages:
            check()
            replay_messages(
                target_client,
                target_guild_id,
                snapshot,
                options,
                channel_map,
                role_map,
                log=log,
                progress=lambda _n: step(),
                counters=counters,
            )

        on_phase(Phase.FINISH.value)
        check()
        verified = verify_target(target_client, target_guild_id)
        step()
        log("ok", "verify: target now reports its own counts")
    except Cancelled:
        log("warn", "cancelled - the target is part-built")
        return CloneReport(
            source_name=snapshot.name,
            target_name=target_name,
            counters=counters.snapshot(),
            verified={},
            duration_seconds=time.monotonic() - started,
            cancelled=True,
        )

    return CloneReport(
        source_name=snapshot.name,
        target_name=target_name,
        counters=counters.snapshot(),
        verified=verified,
        duration_seconds=time.monotonic() - started,
    )


def _target_name(client: DiscordClient, guild_id: str) -> str:
    payload = client.get_json(f"/guilds/{guild_id}")
    name = payload.get("name")
    return name if isinstance(name, str) and name else guild_id


def dry_run(
    source_client: DiscordClient,
    source_guild_id: str,
    target_name: str,
    options: CloneOptions,
) -> Plan:
    """Read the source and return the plan without touching the target."""
    snapshot = read_source_guild(source_client, source_guild_id, options)
    return build_plan(snapshot, target_name, options)


__all__ = ["CloneReport", "dry_run", "run_clone"]
