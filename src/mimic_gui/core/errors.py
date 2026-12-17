"""Exception types. Every failure the engine can raise, and nothing else."""

from __future__ import annotations


class MimicError(Exception):
    """Base class for every expected engine failure."""


class AuthError(MimicError):
    """The token is malformed, expired, or lacks access."""


class Cancelled(MimicError):
    """The user pressed Cancel. Raised from any cancellable wait."""


class ApiError(MimicError):
    """Discord returned an error status we cannot recover from."""

    def __init__(self, status: int, message: str, *, path: str = "") -> None:
        self.status = status
        self.message = message
        self.path = path
        super().__init__(f"{status} {message}" + (f" ({path})" if path else ""))


class PlanError(MimicError):
    """The plan cannot be built from the inputs given."""
