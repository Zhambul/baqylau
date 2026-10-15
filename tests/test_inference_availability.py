# Copyright (c) 2026 Zhambyl Yermagambet
"""Inference provider availability and timeout tests."""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from harness.models.usage import UsageRow, UsageWindow, UsageWindowScope
from inference import (
    contract as inference_contract,
    errors as inference_errors,
    runner,
)
from inference.capacity import remaining_capacity
from tests.harness_names import CLAUDE_CODE_HARNESS, CODEX_HARNESS
from tests.inference_support import Audit, FakeClock, InferenceTerminal, Usage, factory

if TYPE_CHECKING:
    from domain.ids import HarnessName

TEST_SESSION_ID = "session-one"
MODEL_PROMPT = "name this"
ACCOUNT_USED_PERCENT = Decimal(10)
FULL_PERCENT = Decimal(100)
NOW = 1_800_000_000.0
FOUR_ATTEMPTS_SECONDS = 4 * runner.PROVIDER_ATTEMPT_TIMEOUT_SECONDS + 1


def usage_row(harness: HarnessName, used_percent: Decimal) -> UsageRow:
    """Return one usage row.

    Returns:
        One usage row.

    """
    return UsageRow(
        harness=harness,
        account_id=None,
        display_name=str(harness),
        switchable=False,
        default_for_launch=False,
        plan=None,
        windows=(
            UsageWindow(
                key="limit",
                label="limit",
                used_percent=used_percent,
                resets_at=None,
                duration_minutes=None,
                scope=UsageWindowScope.ACCOUNT,
                model_name=None,
            ),
        ),
        scheduling_score=None,
        scheduling_allowed=False,
        limit=None,
        authentication_error=None,
    )


def test_timeout_closes_every_attempted_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify timeout closes each provider window."""
    FakeClock().install(monkeypatch)
    audit = Audit()
    terminal = InferenceTerminal(("", "", "", ""), stays_open=True)
    # Each of the four attempts reaches its own time limit before the call deadline.
    with pytest.raises(inference_errors.ModelUnavailableError):
        factory(terminal, audit=audit, timeout=FOUR_ATTEMPTS_SECONDS).small().send(
            inference_contract.ModelPromptRequest(MODEL_PROMPT, TEST_SESSION_ID),
        )
    assert terminal.closed_tabs == ["model-1", "model-2", "model-3", "model-4"]
    assert len(audit.errors) == 1


def test_expired_call_opens_no_more_providers(monkeypatch: pytest.MonkeyPatch) -> None:
    """All attempts share the call deadline, so no attempt starts after it."""
    FakeClock().install(monkeypatch)
    terminal = InferenceTerminal(("", "", "", ""), stays_open=True)
    with pytest.raises(inference_errors.ModelUnavailableError):
        factory(terminal, timeout=runner.PROVIDER_ATTEMPT_TIMEOUT_SECONDS).small().send(
            inference_contract.ModelPromptRequest(MODEL_PROMPT, TEST_SESSION_ID),
        )
    assert terminal.closed_tabs == ["model-1"]


def test_exhausted_known_quotas_do_not_open_any() -> None:
    """Verify exhausted quotas do not open a provider."""
    audit = Audit()
    terminal = InferenceTerminal(())
    exhausted = Usage(
        (
            usage_row(CODEX_HARNESS, Decimal(100)),
            usage_row(CLAUDE_CODE_HARNESS, Decimal(100)),
        ),
    )
    with pytest.raises(inference_errors.ModelUnavailableError):
        factory(terminal, exhausted, audit).small().send(
            inference_contract.ModelPromptRequest(MODEL_PROMPT, TEST_SESSION_ID),
        )
    assert not terminal.opened_tabs
    assert len(audit.errors) == 1


def test_large_model_window_keeps_small_model() -> None:
    """Keep Claude for the small model when only a window of a large model is full.

    Claude reports a weekly window for each large model, for example
    `seven_day_sonnet`. That window does not limit the small model.
    """
    row = usage_row(CLAUDE_CODE_HARNESS, ACCOUNT_USED_PERCENT)
    sonnet_week = UsageWindow(
        key="seven_day_sonnet",
        label="7d sonnet",
        used_percent=FULL_PERCENT,
        resets_at=None,
        duration_minutes=None,
        scope=UsageWindowScope.MODEL,
        model_name="sonnet",
    )
    rows = (replace(row, windows=(*row.windows, sonnet_week)),)
    assert remaining_capacity(CLAUDE_CODE_HARNESS, rows, NOW) == FULL_PERCENT - ACCOUNT_USED_PERCENT
