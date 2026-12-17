"""Permission overwrite remapping: the member-overwrite defect, once, here."""

from __future__ import annotations

from mimic_gui.core.models import Overwrite
from mimic_gui.core.plan import remap_overwrites


def ow(target_id: str, *, kind: str = "role", allow: int = 0, deny: int = 0) -> Overwrite:
    return Overwrite(target_id=target_id, target_type=kind, allow=allow, deny=deny)  # type: ignore[arg-type]


class TestFromApi:
    def test_role_overwrite_is_kept(self) -> None:
        parsed = Overwrite.from_api({"id": "1", "type": 0, "allow": "1024", "deny": "0"})
        assert parsed is not None
        assert parsed.target_type == "role"
        assert parsed.allow == 1024
        assert parsed.deny == 0

    def test_member_overwrite_is_dropped(self) -> None:
        assert Overwrite.from_api({"id": "1", "type": 1, "allow": "0", "deny": "0"}) is None

    def test_boolean_true_does_not_slip_through_as_a_role(self) -> None:
        # True == 1 in Python; mimic.py let this create a member overwrite.
        assert Overwrite.from_api({"id": "1", "type": True, "allow": "0", "deny": "0"}) is None

    def test_unknown_type_is_dropped(self) -> None:
        assert Overwrite.from_api({"id": "1", "type": 2, "allow": "0", "deny": "0"}) is None

    def test_missing_type_is_dropped(self) -> None:
        assert Overwrite.from_api({"id": "1"}) is None

    def test_permission_bits_stay_int(self) -> None:
        parsed = Overwrite.from_api({"id": "1", "type": 0, "allow": 8, "deny": 2048})
        assert parsed is not None
        assert parsed.allow == 8
        assert parsed.deny == 2048

    def test_to_api_uses_the_new_id_and_role_type(self) -> None:
        parsed = Overwrite.from_api({"id": "old", "type": 0, "allow": "16", "deny": "32"})
        assert parsed is not None
        assert parsed.to_api("new") == {
            "id": "new",
            "type": 0,
            "allow": "16",
            "deny": "32",
        }


class TestRemapOverwrites:
    def test_role_ids_are_rewritten(self) -> None:
        rows, dropped = remap_overwrites((ow("old-role"),), {"old-role": "new-role"})
        assert dropped == 0
        assert rows == [{"id": "new-role", "type": 0, "allow": "0", "deny": "0"}]

    def test_unmapped_role_is_dropped_and_counted(self) -> None:
        rows, dropped = remap_overwrites((ow("old-role"),), {})
        assert rows == []
        assert dropped == 1

    def test_member_overwrite_is_dropped_and_counted(self) -> None:
        rows, dropped = remap_overwrites((ow("user-1", kind="member"),), {"user-1": "user-2"})
        assert rows == []
        assert dropped == 1

    def test_channel_map_takes_precedence_over_role_map(self) -> None:
        rows, dropped = remap_overwrites(
            (ow("shared"),), {"shared": "role-target"}, {"shared": "channel-target"}
        )
        assert dropped == 0
        assert rows[0]["id"] == "channel-target"

    def test_mixed_batch_counts_only_the_drops(self) -> None:
        batch = (
            ow("r1"),
            ow("r2"),
            ow("u1", kind="member"),
            ow("gone"),
            ow("r3", allow=64, deny=2),
        )
        rows, dropped = remap_overwrites(batch, {"r1": "n1", "r2": "n2", "r3": "n3"})
        assert dropped == 2
        assert [row["id"] for row in rows] == ["n1", "n2", "n3"]
        assert rows[2]["allow"] == "64"
        assert rows[2]["deny"] == "2"

    def test_empty_input_is_an_empty_plan(self) -> None:
        assert remap_overwrites((), {"r": "n"}) == ([], 0)

    def test_every_emitted_row_is_type_zero(self) -> None:
        rows, _ = remap_overwrites((ow("a"), ow("b")), {"a": "x", "b": "y"})
        assert all(row["type"] == 0 for row in rows)
