"""Mention rewriting: role, channel and user ids, unknown ids left alone."""

from __future__ import annotations

from mimic_gui.core.plan import remap_mentions


class TestRoleMentions:
    def test_role_id_is_rewritten(self) -> None:
        assert remap_mentions("<@&111>", {"111": "999"}, {}) == "<@&999>"

    def test_unknown_role_keeps_its_id(self) -> None:
        assert remap_mentions("<@&111>", {}, {}) == "<@&111>"

    def test_several_roles_in_one_line(self) -> None:
        content = "ping <@&1> and <@&2>, not <@&3>"
        out = remap_mentions(content, {"1": "a", "2": "b"}, {})
        assert out == "ping <@&a> and <@&b>, not <@&3>"


class TestChannelMentions:
    def test_channel_id_is_rewritten(self) -> None:
        assert remap_mentions("<#222>", {}, {"222": "888"}) == "<#888>"

    def test_unknown_channel_keeps_its_id(self) -> None:
        assert remap_mentions("<#222>", {}, {}) == "<#222>"

    def test_channel_and_role_maps_do_not_cross(self) -> None:
        out = remap_mentions("<#5> <@&5>", {"5": "role"}, {"5": "channel"})
        assert out == "<#channel> <@&role>"


class TestUserMentions:
    def test_user_id_is_rewritten_when_mapped(self) -> None:
        assert remap_mentions("<@333>", {}, {}, {"333": "777"}) == "<@777>"

    def test_nickname_form_is_rewritten(self) -> None:
        assert remap_mentions("<@!333>", {}, {}, {"333": "777"}) == "<@777>"

    def test_unknown_user_is_left_byte_for_byte(self) -> None:
        assert remap_mentions("<@!333>", {}, {}, {}) == "<@!333>"
        assert remap_mentions("<@333>", {}, {}) == "<@333>"

    def test_user_map_defaults_to_empty(self) -> None:
        assert remap_mentions("<@333>", {}, {}) == "<@333>"


class TestMixedContent:
    def test_all_three_kinds_in_one_message(self) -> None:
        content = "hey <@42>, see <#7> in <@&9>"
        out = remap_mentions(content, {"9": "90"}, {"7": "70"}, {"42": "420"})
        assert out == "hey <@420>, see <#70> in <@&90>"

    def test_text_without_mentions_is_untouched(self) -> None:
        content = "no mentions here, just <angle brackets> and 1234"
        assert remap_mentions(content, {"1": "2"}, {"3": "4"}, {"5": "6"}) == content

    def test_empty_content_stays_empty(self) -> None:
        assert remap_mentions("", {"1": "2"}, {"3": "4"}) == ""

    def test_ids_are_not_partially_matched(self) -> None:
        out = remap_mentions("<@&1234>", {"123": "x"}, {})
        assert out == "<@&1234>"

    def test_repeated_mention_is_rewritten_every_time(self) -> None:
        assert remap_mentions("<@&1> <@&1>", {"1": "2"}, {}) == "<@&2> <@&2>"

    def test_rewritten_output_is_not_rescanned(self) -> None:
        # The mapped id must not itself be looked up again.
        assert remap_mentions("<@&1>", {"1": "2", "2": "3"}, {}) == "<@&2>"
