"""Command line front end. The GUI never imports this module.

Two reasons it exists at all: ``--diag`` needs a place to run without a window, and the
release gate checks ``python -m mimic_gui --help`` exits zero. Everything printed here is
ASCII, so a frozen build on a cp1252 console does not raise on a box-drawing character.
"""

from __future__ import annotations

import argparse
import threading
from collections.abc import Sequence
from typing import Final

from . import APP_NAME, __version__
from .core.auth import identify, looks_like_bot_token, mask_token, normalize_token
from .core.client import DiscordClient, GuildResolver, format_discord_error
from .core.engine import run_clone
from .core.errors import ApiError, AuthError, Cancelled, MimicError, PlanError
from .core.models import CloneOptions

_LEVEL_TAG: Final = {"info": "info", "ok": " ok ", "warn": "warn", "err": "err "}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=APP_NAME,
        description="Copy roles, channels, emojis and messages into another server.",
        add_help=True,
    )
    parser.add_argument("--version", action="version", version=f"{APP_NAME} {__version__}")
    parser.add_argument(
        "--diag", action="store_true", help="check the token and connection, then exit"
    )
    parser.add_argument("--source", help="source server id or invite")
    parser.add_argument("--target", help="destination server id or invite")
    parser.add_argument("--token", help="user token for both sides (or set MIMIC_TOKEN)")
    parser.add_argument("--dest-token", help="separate bot token for the destination")
    parser.add_argument("--messages", type=int, default=0, help="messages to replay per channel")
    parser.add_argument("--no-wipe", action="store_true", help="keep what the target already has")
    parser.add_argument("--yes", action="store_true", help="skip the confirmation prompt")
    return parser


def _make_client(token: str, *, cancel: threading.Event) -> DiscordClient:
    """Identify first, so the header carries ``Bot `` only when Discord agrees.

    A bot token sent raw is a 401, so the hint decides which header to probe with; the
    ``/users/@me`` reply decides which header the real client keeps.
    """
    bare = normalize_token(token)
    hint = looks_like_bot_token(bare)
    probe = DiscordClient(bare, is_bot=hint, cancel=cancel)
    try:
        identity = identify(probe)
    finally:
        probe.close()
    if identity.is_bot == hint:
        return DiscordClient(bare, is_bot=hint, cancel=cancel)
    return DiscordClient(bare, is_bot=identity.is_bot, cancel=cancel)


def _print_log(level: str, text: str) -> None:
    print(f"[{_LEVEL_TAG.get(level, level)}] {text}")


def _diag(token: str) -> int:
    cancel = threading.Event()
    try:
        client = _make_client(token, cancel=cancel)
    except (AuthError, ApiError) as exc:
        print(f"token rejected: {exc}")
        return 2

    try:
        identity = identify(client)
        print(f"token      : {mask_token(token)}")
        print(f"account    : {identity.username} ({identity.id})")
        print(f"kind       : {'bot' if identity.is_bot else 'user'}")
        guilds = client.get_list("/users/@me/guilds")
        print(f"servers    : {len(guilds)} visible")
        for row in guilds[:10]:
            if isinstance(row, dict):
                print(f"  - {row.get('name', '?')} ({row.get('id', '?')})")
        if len(guilds) > 10:
            print(f"  ... {len(guilds) - 10} more")
    except (AuthError, ApiError) as exc:
        print(f"diagnostic failed: {exc}")
        return 3
    finally:
        client.close()
    print("diagnostic ok")
    return 0


def _confirm(options: CloneOptions, source: str, target: str) -> bool:
    print("")
    print(f"source     : {source}")
    print(f"target     : {target}")
    print(f"wipe target: {'yes' if options.wipe_target else 'no'}")
    print(f"messages   : {options.messages_limit if options.clone_messages else 0} per channel")
    print("")
    try:
        answer = input("type 'clone' to start: ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        return False
    return answer == "clone"


def _run(args: argparse.Namespace) -> int:
    import os

    token = args.token or os.environ.get("MIMIC_TOKEN", "")
    if not token:
        print("no token: pass --token or set MIMIC_TOKEN")
        return 2
    if not args.source or not args.target:
        print("both --source and --target are required")
        return 2

    options = CloneOptions(
        clone_messages=args.messages > 0,
        messages_limit=max(0, args.messages),
        wipe_target=not args.no_wipe,
    )

    cancel = threading.Event()
    source_client: DiscordClient | None = None
    target_client: DiscordClient | None = None
    try:
        source_client = _make_client(token, cancel=cancel)
        if args.dest_token:
            target_client = _make_client(args.dest_token, cancel=cancel)
            if not target_client.is_bot:
                print("--dest-token is not a bot token; pass a bot token or omit it")
                return 2
        else:
            target_client = source_client

        source_id = GuildResolver(source_client).resolve(args.source)
        target_id = GuildResolver(target_client).resolve(args.target)

        if not args.yes and not _confirm(options, source_id, target_id):
            print("aborted")
            return 1

        report = run_clone(
            source_client,
            target_client,
            source_id,
            target_id,
            options,
            log=_print_log,
            progress=lambda done, total: None,
            on_phase=lambda name: print(f"-- {name}"),
        )
    except Cancelled:
        print("cancelled")
        return 130
    except MimicError as exc:
        print(f"failed: {exc}")
        return 4
    except KeyboardInterrupt:
        print("cancelled")
        return 130
    finally:
        if target_client is not None and target_client is not source_client:
            target_client.close()
        if source_client is not None:
            source_client.close()

    print("")
    print(f"source     : {report.source_name}")
    print(f"target     : {report.target_name}")
    for key, value in report.counters.items():
        if value:
            print(f"  {key:<14}{value}")
    print(f"verified   : {report.verified}")
    print(f"duration   : {report.duration_seconds:.1f}s")
    if report.cancelled:
        print("stopped early - the target is part-built")
        return 130
    print("done")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    import os

    if args.diag:
        token = args.token or os.environ.get("MIMIC_TOKEN", "")
        if not token:
            print("no token: pass --token or set MIMIC_TOKEN")
            return 2
        return _diag(token)

    if args.source or args.target:
        return _run(args)

    parser.print_help()
    return 0


def report_error(exc: BaseException) -> str:
    """One line for the error card and ``mimic_error.log``."""
    if isinstance(exc, ApiError):
        return format_discord_error(exc.status, {"message": exc.message, "code": 0})
    if isinstance(exc, (AuthError, PlanError, MimicError)):
        return str(exc)
    return f"{type(exc).__name__}: {exc}"


__all__ = ["build_parser", "main", "report_error"]
