# Copyright (c) 2026 Zhambyl Yermagambet
"""Check the two Cursor limits and the Grok total."""

from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from harness.impl.grok import usage
from harness.models.runtime import HarnessRuntimeConfig

TOTAL = usage.Limit.model_validate_json(
    '{"plan":"Team","period":"monthly","usedPercent":7.968,"resetsAt":"2027-01-10T12:06:45Z"}',
)


def test_cursor_limits(tmp_path: Path) -> None:
    """Keep zero usage and the exact percentage for the second group."""
    (tmp_path / "auth.json").write_text(
        '{"cursor::session":{"api_origin":"https://api2.cursor.sh","key":"test"}}',
    )
    reader = usage.GrokUsage(HarnessRuntimeConfig("grok", tmp_path))
    with patch.object(reader, "_limit", return_value=TOTAL), patch.object(usage, "HTTPSConnection") as client:
        response = client.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = (
            b'{"billingCycleEnd":"1799582805000","planUsage":'
            b'{"autoPercentUsed":0,"apiPercentUsed":49.8,"totalPercentUsed":7.968}}'
        )
        row, = reader.read()
    assert [(item.label, item.used_percent) for item in row.windows] == [
        ("Grok Models", Decimal(0)), ("Other Models", Decimal("49.8")),
    ]
    assert all(item.resets_at == TOTAL.reset.timestamp() for item in row.windows)


def test_total_without_cursor(tmp_path: Path) -> None:
    """Use the total when the Grok home has no Cursor login."""
    reader = usage.GrokUsage(HarnessRuntimeConfig("grok", tmp_path))
    with patch.object(reader, "_limit", return_value=TOTAL):
        row, = reader.read()
    window, = row.windows
    assert window.label == "monthly total"
    assert window.used_percent == TOTAL.percent
