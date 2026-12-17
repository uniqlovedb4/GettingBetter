"""Cancellation: a set Event stops every cancellable wait, quickly."""

from __future__ import annotations

import threading
import time

import pytest

from mimic_gui.core.client import DiscordClient
from mimic_gui.core.errors import Cancelled


def make_client(cancel: threading.Event) -> DiscordClient:
    # No request is ever made here, so the session is never touched.
    return DiscordClient("a" * 32, is_bot=False, cancel=cancel)


class TestPreCancelled:
    def test_check_cancel_raises_at_once(self) -> None:
        cancel = threading.Event()
        cancel.set()
        client = make_client(cancel)
        with pytest.raises(Cancelled):
            client.check_cancel()

    def test_sleep_raises_before_sleeping(self) -> None:
        cancel = threading.Event()
        cancel.set()
        client = make_client(cancel)
        started = time.monotonic()
        with pytest.raises(Cancelled):
            client.sleep(5.0)
        assert time.monotonic() - started < 0.5

    def test_cancelled_property_reports_the_event(self) -> None:
        cancel = threading.Event()
        client = make_client(cancel)
        assert client.cancelled is False
        cancel.set()
        assert client.cancelled is True

    def test_zero_second_sleep_still_checks_cancel(self) -> None:
        cancel = threading.Event()
        cancel.set()
        client = make_client(cancel)
        with pytest.raises(Cancelled):
            client.sleep(0.0)

    def test_negative_sleep_is_clamped_and_still_checks(self) -> None:
        cancel = threading.Event()
        cancel.set()
        client = make_client(cancel)
        with pytest.raises(Cancelled):
            client.sleep(-3.0)


class TestLiveCancel:
    def test_cancel_lands_inside_a_long_sleep(self) -> None:
        cancel = threading.Event()
        client = make_client(cancel)
        threading.Timer(0.1, cancel.set).start()
        started = time.monotonic()
        with pytest.raises(Cancelled):
            client.sleep(30.0)
        elapsed = time.monotonic() - started
        # One 50 ms slice plus scheduling slack - far under the one-second budget.
        assert elapsed < 1.0

    def test_sleep_returns_normally_when_never_cancelled(self) -> None:
        cancel = threading.Event()
        client = make_client(cancel)
        started = time.monotonic()
        client.sleep(0.12)
        assert time.monotonic() - started >= 0.10

    def test_check_cancel_is_silent_while_the_event_is_clear(self) -> None:
        cancel = threading.Event()
        client = make_client(cancel)
        client.check_cancel()
        client.check_cancel()

    def test_clearing_the_event_rearms_the_client(self) -> None:
        cancel = threading.Event()
        cancel.set()
        client = make_client(cancel)
        with pytest.raises(Cancelled):
            client.check_cancel()
        cancel.clear()
        client.check_cancel()
