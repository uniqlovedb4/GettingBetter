"""Plan construction: order, units, phases, and the expected-count table."""

from __future__ import annotations

from mimic_gui.core.models import (
    CHANNEL_CATEGORY,
    CHANNEL_TEXT,
    CHANNEL_VOICE,
    Channel,
    CloneOptions,
    Emoji,
    GuildSnapshot,
    Message,
    Role,
    Sticker,
)
from mimic_gui.core.plan import (
    Phase,
    build_plan,
    expected_counts,
    sort_for_creation,
)


def role(
    role_id: str,
    name: str,
    *,
    position: int = 0,
    managed: bool = False,
    everyone: bool = False,
) -> Role:
    return Role(
        id=role_id,
        name=name,
        color=0,
        hoist=False,
        mentionable=False,
        permissions=0,
        position=position,
        managed=managed,
        is_everyone=everyone,
    )


def channel(
    channel_id: str,
    name: str,
    kind: int = CHANNEL_TEXT,
    *,
    position: int = 0,
    parent_id: str | None = None,
) -> Channel:
    return Channel(
        id=channel_id,
        name=name,
        kind=kind,
        position=position,
        parent_id=parent_id,
        topic="",
        nsfw=False,
        slowmode=0,
        bitrate=64000,
        user_limit=0,
    )


def message(message_id: str) -> Message:
    return Message(
        id=message_id,
        author_name="oz",
        author_avatar="",
        content="hi",
        timestamp="2026-01-01T00:00:00Z",
    )


def snapshot(
    *,
    roles: tuple[Role, ...] = (),
    channels: tuple[Channel, ...] = (),
    emojis: tuple[Emoji, ...] = (),
    stickers: tuple[Sticker, ...] = (),
    messages: dict[str, tuple[Message, ...]] | None = None,
) -> GuildSnapshot:
    return GuildSnapshot(
        id="src",
        name="Source",
        icon=None,
        roles=roles,
        channels=channels,
        emojis=emojis,
        stickers=stickers,
        messages=messages or {},
    )


class TestSortForCreation:
    def test_categories_come_first(self) -> None:
        guild = snapshot(
            channels=(
                channel("t1", "general", CHANNEL_TEXT, parent_id="c1"),
                channel("c1", "INFO", CHANNEL_CATEGORY),
            )
        )
        assert [ch.id for ch in sort_for_creation(guild.channels)] == ["c1", "t1"]

    def test_categories_are_sorted_by_position_then_name(self) -> None:
        guild = snapshot(
            channels=(
                channel("c2", "zeta", CHANNEL_CATEGORY, position=1),
                channel("c1", "alpha", CHANNEL_CATEGORY, position=0),
                channel("c3", "beta", CHANNEL_CATEGORY, position=0),
            )
        )
        assert [ch.id for ch in sort_for_creation(guild.channels)] == ["c1", "c3", "c2"]

    def test_leaves_follow_their_category_order(self) -> None:
        guild = snapshot(
            channels=(
                channel("c1", "A", CHANNEL_CATEGORY, position=0),
                channel("c2", "B", CHANNEL_CATEGORY, position=1),
                channel("t2", "second", CHANNEL_TEXT, position=0, parent_id="c2"),
                channel("t1", "first", CHANNEL_TEXT, position=0, parent_id="c1"),
            )
        )
        assert [ch.id for ch in sort_for_creation(guild.channels)] == ["c1", "c2", "t1", "t2"]

    def test_orphans_come_after_parented_leaves(self) -> None:
        guild = snapshot(
            channels=(
                channel("c1", "A", CHANNEL_CATEGORY, position=0),
                channel("orphan", "loose", CHANNEL_TEXT, position=0),
                channel("t1", "kid", CHANNEL_TEXT, position=0, parent_id="c1"),
            )
        )
        assert [ch.id for ch in sort_for_creation(guild.channels)] == ["c1", "t1", "orphan"]

    def test_own_position_orders_leaves_within_a_parent(self) -> None:
        guild = snapshot(
            channels=(
                channel("c1", "A", CHANNEL_CATEGORY),
                channel("t2", "b", CHANNEL_TEXT, position=1, parent_id="c1"),
                channel("t1", "a", CHANNEL_TEXT, position=0, parent_id="c1"),
            )
        )
        assert [ch.id for ch in sort_for_creation(guild.channels)] == ["c1", "t1", "t2"]


class TestBuildPlan:
    def test_default_plan_order(self) -> None:
        guild = snapshot(
            roles=(role("r1", "Mods"),),
            channels=(channel("c1", "A", CHANNEL_CATEGORY), channel("t1", "general")),
        )
        plan = build_plan(guild, "Target", CloneOptions())
        titles = [step.title for step in plan.steps]
        assert titles == [
            "Read source",
            "Clear target",
            "Rename target",
            "Create roles",
            "Create channels",
            "Verify",
        ]

    def test_first_step_is_snapshot_and_last_is_finish(self) -> None:
        plan = build_plan(snapshot(), "Target", CloneOptions())
        assert plan.steps[0].phase is Phase.SNAPSHOT
        assert plan.steps[-1].phase is Phase.FINISH

    def test_snapshot_step_costs_nothing(self) -> None:
        plan = build_plan(snapshot(roles=(role("r1", "a"),)), "Target", CloneOptions())
        assert plan.steps[0].units == 0

    def test_total_units_is_the_sum_of_steps(self) -> None:
        guild = snapshot(
            roles=(role("r1", "a"), role("r2", "b")),
            channels=(channel("t1", "general"), channel("t2", "off-topic")),
        )
        plan = build_plan(guild, "Target", CloneOptions())
        assert plan.total_units == sum(step.units for step in plan.steps)

    def test_source_and_target_names_are_recorded(self) -> None:
        plan = build_plan(snapshot(), "New Name", CloneOptions())
        assert plan.source_name == "Source"
        assert plan.target_name == "New Name"

    def test_wipe_can_be_switched_off(self) -> None:
        plan = build_plan(snapshot(), "T", CloneOptions(wipe_target=False))
        assert all(step.phase is not Phase.WIPE for step in plan.steps)

    def test_rename_can_be_switched_off(self) -> None:
        plan = build_plan(snapshot(), "T", CloneOptions(clone_name_icon=False))
        assert all(step.title != "Rename target" for step in plan.steps)

    def test_roles_can_be_switched_off(self) -> None:
        guild = snapshot(roles=(role("r1", "a"),))
        plan = build_plan(guild, "T", CloneOptions(clone_roles=False))
        assert all(step.title != "Create roles" for step in plan.steps)

    def test_everyone_and_managed_roles_are_not_counted(self) -> None:
        guild = snapshot(
            roles=(
                role("e", "@everyone", everyone=True),
                role("m", "bot", managed=True),
                role("r", "Mods"),
            )
        )
        plan = build_plan(guild, "T", CloneOptions())
        create = next(step for step in plan.steps if step.title == "Create roles")
        assert create.units == 1
        assert create.detail == "1 roles"

    def test_zero_roles_still_costs_one_unit(self) -> None:
        plan = build_plan(snapshot(), "T", CloneOptions())
        create = next(step for step in plan.steps if step.title == "Create roles")
        assert create.units == 1

    def test_emojis_and_stickers_only_appear_when_present(self) -> None:
        empty = build_plan(snapshot(), "T", CloneOptions())
        assert all(step.title not in {"Upload emojis", "Upload stickers"} for step in empty.steps)

        full = snapshot(
            emojis=(Emoji(id="1", name="a", animated=False),),
            stickers=(Sticker(id="2", name="s", description="", tags="", format_type=1),),
        )
        plan = build_plan(full, "T", CloneOptions())
        assert any(step.title == "Upload emojis" for step in plan.steps)
        assert any(step.title == "Upload stickers" for step in plan.steps)

    def test_emoji_step_is_skipped_when_disabled(self) -> None:
        guild = snapshot(emojis=(Emoji(id="1", name="a", animated=False),))
        plan = build_plan(guild, "T", CloneOptions(clone_emojis=False))
        assert all(step.title != "Upload emojis" for step in plan.steps)

    def test_disabled_channel_kinds_are_excluded(self) -> None:
        guild = snapshot(
            channels=(
                channel("c1", "A", CHANNEL_CATEGORY),
                channel("t1", "general"),
                channel("v1", "voice", CHANNEL_VOICE),
            )
        )
        plan = build_plan(guild, "T", CloneOptions(clone_voice_channels=False))
        create = next(step for step in plan.steps if step.title == "Create channels")
        assert create.units == 2
        assert create.detail == "2 channels"

    def test_no_channels_means_no_channel_step(self) -> None:
        plan = build_plan(snapshot(), "T", CloneOptions())
        assert all(step.title != "Create channels" for step in plan.steps)

    def test_messages_step_sums_only_wanted_channels(self) -> None:
        guild = snapshot(
            channels=(
                channel("c1", "A", CHANNEL_CATEGORY),
                channel("t1", "general"),
                channel("t2", "off-topic"),
            ),
            messages={"t1": (message("m1"), message("m2")), "t2": (message("m3"),)},
        )
        plan = build_plan(guild, "T", CloneOptions(clone_messages=True, clone_text_channels=False))
        replay = next(step for step in plan.steps if step.title == "Replay messages")
        assert replay.units == 1  # max(1, total) keeps the bar from dividing by zero
        assert replay.detail == "0 messages"

    def test_messages_step_counts_wanted_channels(self) -> None:
        guild = snapshot(
            channels=(channel("t1", "general"),),
            messages={"t1": (message("m1"), message("m2"))},
        )
        plan = build_plan(guild, "T", CloneOptions(clone_messages=True))
        replay = next(step for step in plan.steps if step.title == "Replay messages")
        assert replay.units == 2
        assert replay.detail == "2 messages"

    def test_phases_group_runs_of_the_same_phase(self) -> None:
        plan = build_plan(snapshot(), "T", CloneOptions())
        grouped = plan.phases()
        assert next(phase for phase, _ in grouped) is Phase.SNAPSHOT
        assert all(steps for _, steps in grouped)
        flat = [step for _, steps in grouped for step in steps]
        assert flat == plan.steps


class TestExpectedCounts:
    def test_default_counts(self) -> None:
        guild = snapshot(
            roles=(role("e", "@everyone", everyone=True), role("r", "Mods")),
            channels=(channel("c1", "A", CHANNEL_CATEGORY), channel("t1", "general")),
            emojis=(Emoji(id="1", name="a", animated=False),),
            stickers=(Sticker(id="2", name="s", description="", tags="", format_type=1),),
        )
        assert expected_counts(guild, CloneOptions()) == {
            "roles": 1,
            "channels": 2,
            "emojis": 1,
            "stickers": 1,
            "messages": 0,
        }

    def test_disabled_options_report_zero(self) -> None:
        guild = snapshot(
            roles=(role("r", "Mods"),),
            channels=(channel("t1", "general"),),
            emojis=(Emoji(id="1", name="a", animated=False),),
        )
        options = CloneOptions(
            clone_roles=False,
            clone_categories=False,
            clone_text_channels=False,
            clone_voice_channels=False,
            clone_emojis=False,
            clone_stickers=False,
        )
        counts = expected_counts(guild, options)
        assert counts["roles"] == 0
        assert counts["channels"] == 0
        assert counts["emojis"] == 0
        assert counts["stickers"] == 0

    def test_messages_count_matches_the_snapshot(self) -> None:
        guild = snapshot(
            channels=(channel("t1", "general"),),
            messages={"t1": (message("m1"), message("m2"), message("m3"))},
        )
        assert expected_counts(guild, CloneOptions(clone_messages=True))["messages"] == 3
