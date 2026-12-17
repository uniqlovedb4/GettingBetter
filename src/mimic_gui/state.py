"""Application state, the worker thread, and the queue the UI pumps.

Rules this file enforces:

* Every network call runs on a worker thread. Widgets are touched only from the UI thread.
* The worker never calls a widget; it posts small frozen messages into a ``queue.Queue``.
* ``cancel`` is a ``threading.Event`` shared with both clients, so Cancel lands inside a
  sleep, a backoff, or between two API calls.
* ``config.json`` holds geometry and option flags. Never the token.
"""

from __future__ import annotations

import json
import queue
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from .core.auth import TokenIdentity, identify, looks_like_bot_token, normalize_token
from .core.client import DiscordClient, GuildResolver
from .core.engine import CloneReport, dry_run, run_clone
from .core.errors import AuthError, Cancelled, MimicError
from .core.models import CloneOptions

if TYPE_CHECKING:
    pass

CONFIG_NAME: Final = "config.json"
MAX_LOG_LINES: Final = 2000


def _config_dir() -> Path:
    """Beside the exe when frozen, beside the package when running from source."""
    import sys

    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path.home() / ".mimic"


def config_path() -> Path:
    return _config_dir() / CONFIG_NAME


def _bool(payload: dict[str, Any], key: str, default: bool) -> bool:
    value = payload.get(key)
    return value if isinstance(value, bool) else default


def _int(payload: dict[str, Any], key: str, default: int) -> int:
    value = payload.get(key)
    if isinstance(value, bool):
        return default
    return value if isinstance(value, int) else default


@dataclass(slots=True)
class AppConfig:
    """What survives a restart. No token, ever."""

    geometry: str = ""
    reduce_motion: bool = False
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

    @classmethod
    def load(cls, path: Path | None = None) -> AppConfig:
        target = path or config_path()
        try:
            raw = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        if not isinstance(raw, dict):
            return cls()
        geometry = raw.get("geometry")
        return cls(
            geometry=geometry if isinstance(geometry, str) else "",
            reduce_motion=_bool(raw, "reduce_motion", False),
            clone_roles=_bool(raw, "clone_roles", True),
            clone_categories=_bool(raw, "clone_categories", True),
            clone_text_channels=_bool(raw, "clone_text_channels", True),
            clone_voice_channels=_bool(raw, "clone_voice_channels", True),
            clone_emojis=_bool(raw, "clone_emojis", True),
            clone_stickers=_bool(raw, "clone_stickers", True),
            clone_messages=_bool(raw, "clone_messages", False),
            clone_name_icon=_bool(raw, "clone_name_icon", True),
            wipe_target=_bool(raw, "wipe_target", True),
            skip_attachments=_bool(raw, "skip_attachments", False),
            messages_limit=_int(raw, "messages_limit", 50),
            messages_total_limit=_int(raw, "messages_total_limit", 0),
        )

    def save(self, path: Path | None = None) -> None:
        target = path or config_path()
        payload = {
            "geometry": self.geometry,
            "reduce_motion": self.reduce_motion,
            "clone_roles": self.clone_roles,
            "clone_categories": self.clone_categories,
            "clone_text_channels": self.clone_text_channels,
            "clone_voice_channels": self.clone_voice_channels,
            "clone_emojis": self.clone_emojis,
            "clone_stickers": self.clone_stickers,
            "clone_messages": self.clone_messages,
            "clone_name_icon": self.clone_name_icon,
            "wipe_target": self.wipe_target,
            "skip_attachments": self.skip_attachments,
            "messages_limit": self.messages_limit,
            "messages_total_limit": self.messages_total_limit,
        }
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        except OSError:
            return

    def clone_options(self) -> CloneOptions:
        return CloneOptions(
            clone_roles=self.clone_roles,
            clone_categories=self.clone_categories,
            clone_text_channels=self.clone_text_channels,
            clone_voice_channels=self.clone_voice_channels,
            clone_emojis=self.clone_emojis,
            clone_stickers=self.clone_stickers,
            clone_messages=self.clone_messages,
            clone_name_icon=self.clone_name_icon,
            wipe_target=self.wipe_target,
            skip_attachments=self.skip_attachments,
            messages_limit=max(0, self.messages_limit),
            messages_total_limit=max(0, self.messages_total_limit),
        )

    def absorb(self, options: CloneOptions) -> None:
        self.clone_roles = options.clone_roles
        self.clone_categories = options.clone_categories
        self.clone_text_channels = options.clone_text_channels
        self.clone_voice_channels = options.clone_voice_channels
        self.clone_emojis = options.clone_emojis
        self.clone_stickers = options.clone_stickers
        self.clone_messages = options.clone_messages
        self.clone_name_icon = options.clone_name_icon
        self.wipe_target = options.wipe_target
        self.skip_attachments = options.skip_attachments
        self.messages_limit = options.messages_limit
        self.messages_total_limit = options.messages_total_limit


# -- worker messages ------------------------------------------------------


@dataclass(frozen=True, slots=True)
class LogMessage:
    level: str
    text: str


@dataclass(frozen=True, slots=True)
class ProgressMessage:
    done: int
    total: int


@dataclass(frozen=True, slots=True)
class PhaseMessage:
    name: str


@dataclass(frozen=True, slots=True)
class IdentityMessage:
    identity: TokenIdentity


@dataclass(frozen=True, slots=True)
class GuildsMessage:
    guilds: tuple[tuple[str, str], ...]


@dataclass(frozen=True, slots=True)
class PlanMessage:
    """One row per planned unit of work, plus the total the progress bar divides by."""

    rows: tuple[tuple[str, str], ...]
    total_units: int


@dataclass(frozen=True, slots=True)
class DoneMessage:
    report: CloneReport


@dataclass(frozen=True, slots=True)
class FailedMessage:
    summary: str
    detail: str = ""


Message = (
    LogMessage
    | ProgressMessage
    | PhaseMessage
    | IdentityMessage
    | GuildsMessage
    | PlanMessage
    | DoneMessage
    | FailedMessage
)


@dataclass(slots=True)
class Job:
    """One worker thread plus the cancel switch it watches."""

    cancel: threading.Event = field(default_factory=threading.Event)
    _thread: threading.Thread | None = None

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self, target: Callable[[], None], *, name: str = "mimic-worker") -> bool:
        """Start a task unless one is already running. Returns whether it started."""
        if self.running:
            return False
        self.cancel = threading.Event()
        thread = threading.Thread(target=self._wrap, args=(target,), name=name, daemon=True)
        self._thread = thread
        thread.start()
        return True

    def _wrap(self, target: Callable[[], None]) -> None:
        try:
            target()
        except Cancelled:
            return
        except BaseException as exc:
            if not isinstance(exc, Exception):
                raise
            self.cancel.set()

    def request_cancel(self) -> None:
        self.cancel.set()

    def join(self, timeout: float | None = None) -> None:
        thread = self._thread
        if thread is not None:
            thread.join(timeout)
            if not thread.is_alive():
                self._thread = None


LogFn = Callable[[str, str], None]


class Worker:
    """Builds clients, runs one task, and posts everything into one queue."""

    def __init__(self, outgoing: queue.Queue[Message]) -> None:
        self._queue = outgoing
        self.job = Job()

    # -- posting -----------------------------------------------------------

    def post(self, message: Message) -> None:
        self._queue.put(message)

    def log(self, level: str, text: str) -> None:
        self.post(LogMessage(level, text))

    # -- tasks -------------------------------------------------------------

    def start_identify(self, token: str) -> bool:
        def task() -> None:
            try:
                bare = normalize_token(token)
            except AuthError as exc:
                self.post(FailedMessage(str(exc)))
                return
            client = DiscordClient(
                bare,
                is_bot=looks_like_bot_token(bare),
                cancel=self.job.cancel,
                log=self.log,
            )
            try:
                identity = identify(client)
                if client.is_bot != identity.is_bot:
                    client.close()
                    client = DiscordClient(
                        bare, is_bot=identity.is_bot, cancel=self.job.cancel, log=self.log
                    )
                self.post(IdentityMessage(identity))
            except MimicError as exc:
                self.post(FailedMessage(str(exc)))
            finally:
                client.close()

        return self.job.start(task)

    def start_guilds(self, token: str, is_bot: bool) -> bool:
        def task() -> None:
            client = DiscordClient(token, is_bot=is_bot, cancel=self.job.cancel, log=self.log)
            try:
                rows = client.get_list("/users/@me/guilds")
                guilds: list[tuple[str, str]] = []
                for row in rows:
                    if not isinstance(row, dict):
                        continue
                    gid = row.get("id")
                    name = row.get("name")
                    if isinstance(gid, str) and isinstance(name, str):
                        guilds.append((gid, name))
                guilds.sort(key=lambda pair: pair[1].lower())
                self.post(GuildsMessage(tuple(guilds)))
            except MimicError as exc:
                self.post(FailedMessage(str(exc)))
            finally:
                client.close()

        return self.job.start(task)

    def start_plan(
        self,
        *,
        token: str,
        is_bot: bool,
        source_ref: str,
        target_name: str,
        options: CloneOptions,
    ) -> bool:
        """Read the source and post the ordered work list. Never touches the target."""

        def task() -> None:
            client: DiscordClient | None = None
            try:
                client = DiscordClient(token, is_bot=is_bot, cancel=self.job.cancel, log=self.log)
                source_id = GuildResolver(client).resolve(source_ref)
                plan = dry_run(client, source_id, target_name or "target", options)
                rows = tuple((step.title, step.detail) for step in plan.steps)
                self.post(PlanMessage(rows, plan.total_units))
            except Cancelled:
                self.job.cancel.set()
            except MimicError as exc:
                self.post(FailedMessage(str(exc)))
            except Exception as exc:
                self.post(FailedMessage(f"{type(exc).__name__}: {exc}"))
            finally:
                if client is not None:
                    client.close()

        return self.job.start(task)

    def start_clone(
        self,
        *,
        token: str,
        is_bot: bool,
        dest_token: str | None,
        source_ref: str,
        target_ref: str,
        options: CloneOptions,
    ) -> bool:
        def task() -> None:
            source_client: DiscordClient | None = None
            target_client: DiscordClient | None = None
            try:
                source_client = DiscordClient(
                    token, is_bot=is_bot, cancel=self.job.cancel, log=self.log
                )
                if dest_token:
                    bare_dest = normalize_token(dest_token)
                    target_client = DiscordClient(
                        bare_dest,
                        is_bot=looks_like_bot_token(bare_dest),
                        cancel=self.job.cancel,
                        log=self.log,
                    )
                    identity = identify(target_client)
                    if not identity.is_bot:
                        raise AuthError("the destination token is not a bot token")
                else:
                    target_client = source_client

                source_id = GuildResolver(source_client).resolve(source_ref)
                target_id = GuildResolver(target_client).resolve(target_ref)
                self.post(LogMessage("step", "resolved both servers"))
                report = run_clone(
                    source_client,
                    target_client,
                    source_id,
                    target_id,
                    options,
                    log=self.log,
                    progress=lambda done, total: self.post(ProgressMessage(done, total)),
                    on_phase=lambda name: self.post(PhaseMessage(name)),
                )
                self.post(DoneMessage(report))
            except Cancelled:
                self.job.cancel.set()
            except MimicError as exc:
                self.post(FailedMessage(str(exc)))
            except Exception as exc:
                self.post(FailedMessage(f"{type(exc).__name__}: {exc}"))
            finally:
                if target_client is not None and target_client is not source_client:
                    target_client.close()
                if source_client is not None:
                    source_client.close()

        return self.job.start(task)

    def shutdown(self) -> None:
        self.job.request_cancel()
        self.job.join(1.0)


@dataclass(slots=True)
class AppState:
    """What the views read and write. Passed by reference; no copying."""

    config: AppConfig = field(default_factory=AppConfig)
    token: str = ""
    identity: TokenIdentity | None = None
    guilds: tuple[tuple[str, str], ...] = ()
    source: tuple[str, str] | None = None
    target: tuple[str, str] | None = None
    use_dest_token: bool = False
    dest_token: str = ""
    options: CloneOptions = field(default_factory=CloneOptions)
    reduce_motion: bool = False
    step: int = 0
    report: CloneReport | None = None

    def guild_name(self, guild_id: str) -> str:
        for gid, name in self.guilds:
            if gid == guild_id:
                return name
        return guild_id

    def can_identify(self) -> bool:
        return bool(self.token.strip())

    def can_choose_servers(self) -> bool:
        return self.identity is not None and bool(self.source) and bool(self.target)

    def can_run(self) -> bool:
        return (
            self.identity is not None
            and self.source is not None
            and self.target is not None
            and (not self.use_dest_token or bool(self.dest_token.strip()))
        )

    def reset_run(self) -> None:
        self.report = None


__all__ = [
    "MAX_LOG_LINES",
    "AppConfig",
    "AppState",
    "DoneMessage",
    "FailedMessage",
    "GuildsMessage",
    "IdentityMessage",
    "Job",
    "LogMessage",
    "Message",
    "PhaseMessage",
    "ProgressMessage",
    "Worker",
    "config_path",
]
