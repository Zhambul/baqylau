# Copyright (c) 2026 Zhambyl Yermagambet
"""Name each usage window duration with one rule for all harnesses."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from harness.impl.codex import usage as codex_usage
from harness.impl.codex.usage_models import NormalizedRateLimits, NormalizedRateLimitWindow, RateLimitsCollection
from harness.impl.codex.usage_rows import CodexUsage
from harness.impl.opencode2 import usage_windows
from harness.models.usage import duration_label
from harness.runtime import HarnessRuntimeConfig
from tests.plugin_tests import vocabulary as fixture

FIVE_HOURS = 300
SEVEN_DAYS = 10080
MONTH_MINUTES = 43200
ODD_MINUTES = 90
MONTH_LABEL = "30d"
USED_PERCENT = 59
RESET = datetime.fromtimestamp(0, tz=UTC)


@pytest.mark.parametrize(
    ("minutes", "label"),
    [(FIVE_HOURS, "5h"), (SEVEN_DAYS, "7d"), (MONTH_MINUTES, MONTH_LABEL), (ODD_MINUTES, "90m")],
)
def test_label_uses_the_largest_whole_unit(minutes: int, label: str) -> None:
    """Name a duration in days, then hours, then minutes."""
    assert duration_label(minutes) == label


def test_codex_and_opencode_month_labels_match(monkeypatch: pytest.MonkeyPatch) -> None:
    """Give the month window of Codex and of OpenCode2 the same label.

    The strip column takes the label of its first row. Before, Codex named
    the window "43200m", so the OpenCode2 row in that column showed it too.
    """
    month = NormalizedRateLimitWindow(used_percent=USED_PERCENT, duration_minutes=MONTH_MINUTES, resets_at=None)
    collection = RateLimitsCollection(NormalizedRateLimits(plan="pro", windows=(month,)), None)
    monkeypatch.setattr(codex_usage, "collect_rate_limits", lambda _runtime: collection)
    codex_row = CodexUsage(
        HarnessRuntimeConfig(fixture.CODEX_HARNESS, Path(fixture.WORK_CODEX_HOME_PATH)),
    ).read()[0]
    native = usage_windows.NativeUsageWindow(percent=Decimal(1), resetsAt=RESET)
    opencode_windows = usage_windows.windows(
        usage_windows.NativeUsageWindows(rolling=native, weekly=native, monthly=native),
    )

    assert [window.label for window in codex_row.windows] == [MONTH_LABEL]
    assert [window.label for window in opencode_windows] == ["5h", "7d", MONTH_LABEL]
