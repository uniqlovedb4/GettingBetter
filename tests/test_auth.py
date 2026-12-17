"""Token handling: normalise, mask, header, identity. Pure functions only."""

from __future__ import annotations

import pytest

from mimic_gui.core.auth import (
    TokenIdentity,
    auth_header,
    identity_from_api,
    looks_like_bot_token,
    mask_token,
    normalize_token,
)
from mimic_gui.core.errors import AuthError

USER_TOKEN = "abcdefghijklmnopqrstuvwxyz012345"
BOT_TOKEN = "123456789012345678.abcdefghij.ABCDEFGHIJKLMNOPQRSTUVWX"


class TestNormalizeToken:
    def test_bare_token_passes_through(self) -> None:
        assert normalize_token(USER_TOKEN) == USER_TOKEN

    def test_surrounding_quotes_are_stripped(self) -> None:
        assert normalize_token(f'"{USER_TOKEN}"') == USER_TOKEN
        assert normalize_token(f"'{USER_TOKEN}'") == USER_TOKEN
        assert normalize_token(f"`{USER_TOKEN}`") == USER_TOKEN

    def test_whitespace_and_newlines_are_stripped(self) -> None:
        assert normalize_token(f"  \r\n{USER_TOKEN}\n\t ") == USER_TOKEN

    def test_bot_prefix_is_stripped(self) -> None:
        assert normalize_token(f"Bot {BOT_TOKEN}") == BOT_TOKEN
        assert normalize_token(f"bot {BOT_TOKEN}") == BOT_TOKEN

    def test_full_authorization_line_is_stripped(self) -> None:
        assert normalize_token(f"Authorization: {USER_TOKEN}") == USER_TOKEN
        assert normalize_token(f"authorization: Bot {BOT_TOKEN}") == BOT_TOKEN

    def test_returns_str_not_tuple(self) -> None:
        # The mimic.py signature returned (raw, token); this build returns the token only.
        result = normalize_token(USER_TOKEN)
        assert isinstance(result, str)

    @pytest.mark.parametrize("text", ["", "   ", '""', "\n\n"])
    def test_empty_input_raises(self, text: str) -> None:
        with pytest.raises(AuthError):
            normalize_token(text)

    def test_wrong_dot_count_raises(self) -> None:
        with pytest.raises(AuthError):
            normalize_token("mfa.abcdefghijklmnopqrstuvwxyz012345")

    def test_too_short_raises(self) -> None:
        with pytest.raises(AuthError):
            normalize_token("abc123")

    def test_too_long_raises(self) -> None:
        with pytest.raises(AuthError):
            normalize_token("a" * 121)

    def test_illegal_characters_raise(self) -> None:
        with pytest.raises(AuthError):
            normalize_token("abc def ghi jkl mno pqr stu vwx")

    def test_non_string_raises(self) -> None:
        with pytest.raises(AuthError):
            normalize_token(None)  # type: ignore[arg-type]


class TestLooksLikeBotToken:
    def test_three_part_numeric_prefix_is_a_bot_hint(self) -> None:
        assert looks_like_bot_token(BOT_TOKEN) is True

    def test_user_token_with_no_dots_is_not(self) -> None:
        assert looks_like_bot_token(USER_TOKEN) is False

    def test_three_part_non_numeric_prefix_is_not(self) -> None:
        assert looks_like_bot_token("MTA0.abcdefghij.ABCDEFGHIJKLMNOPQRSTUVWX") is False


class TestMaskToken:
    def test_long_token_keeps_ends_only(self) -> None:
        masked = mask_token(USER_TOKEN)
        assert masked == f"{USER_TOKEN[:6]}...{USER_TOKEN[-4:]}"
        assert masked.count(".") == 3

    def test_short_token_is_fully_masked(self) -> None:
        assert mask_token("abc") == "***"
        assert mask_token("abcdefghij") == "**********"

    def test_mask_never_contains_the_middle(self) -> None:
        token = "AAAAAAAAAAsecretsecretBBBBBBBBBB"
        masked = mask_token(token)
        assert "secret" not in masked
        assert masked.startswith("AAAAAA")
        assert masked.endswith("BBBB")


class TestAuthHeader:
    def test_user_header_is_the_bare_token(self) -> None:
        assert auth_header(USER_TOKEN, is_bot=False) == USER_TOKEN

    def test_bot_header_is_prefixed(self) -> None:
        assert auth_header(BOT_TOKEN, is_bot=True) == f"Bot {BOT_TOKEN}"


class TestIdentity:
    def test_label_names_the_kind(self) -> None:
        assert TokenIdentity(id="1", username="oz", is_bot=False).label == "oz (user)"
        assert TokenIdentity(id="2", username="oz", is_bot=True).label == "oz (bot)"

    def test_identity_from_api_reads_global_name(self) -> None:
        identity = identity_from_api({"id": "42", "global_name": "killy", "username": "kw"})
        assert identity == TokenIdentity(id="42", username="killy", is_bot=False)

    def test_identity_from_api_falls_back_to_username(self) -> None:
        identity = identity_from_api({"id": "42", "username": "kw"})
        assert identity.username == "kw"

    def test_identity_from_api_reads_bot_flag(self) -> None:
        assert identity_from_api({"id": "42", "username": "kw", "bot": True}).is_bot is True

    def test_identity_from_api_requires_an_id(self) -> None:
        with pytest.raises(AuthError):
            identity_from_api({"username": "kw"})
