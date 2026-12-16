# Copyright (c) 2026 Zhambyl Yermagambet
"""Read the Grok plan and its Cursor model limits."""

import calendar
import os
import subprocess  # noqa: S404 -- Run the native usage command.
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from http import HTTPStatus
from http.client import HTTPException, HTTPSConnection
from typing import Literal

from pydantic import BaseModel, Field, SecretStr, ValidationError

from harness.contract import HarnessUsage
from harness.impl.grok.definition import HARNESS
from harness.models.runtime import HarnessRuntimeConfig
from harness.models.usage import MINUTES_PER_DAY, UsageRow, UsageWindow, UsageWindowScope

TIMEOUT_SECONDS = 20


class CursorSession(BaseModel):
    """Use the current Grok login only with the Cursor API."""

    origin: Literal["https://api2.cursor.sh"] = Field(alias="api_origin")
    key: SecretStr


class Login(BaseModel):
    """Read only the Cursor session from the selected Grok home."""

    session: CursorSession | None = Field(None, alias="cursor::session")


class ModelLimits(BaseModel):
    """Read the two percentages that Cursor shows for the plan."""

    grok: Decimal = Field(alias="autoPercentUsed")
    other: Decimal = Field(alias="apiPercentUsed")


class BillingCycle(BaseModel):
    """Keep the reset time with the limits from the same response."""

    reset: datetime = Field(alias="billingCycleEnd")
    usage: ModelLimits = Field(alias="planUsage")

    def windows(self, minutes: int | None) -> tuple[UsageWindow, ...]:
        """Build the two model windows.

        Returns:
            One window for each model group.

        """
        return tuple(
            UsageWindow(key, label, percent, self.reset.timestamp(), minutes, UsageWindowScope.MODEL, key)
            for key, label, percent in (
                ("grok", "Grok Models", self.usage.grok),
                ("other", "Other Models", self.usage.other),
            )
        )


class Limit(BaseModel):
    """Read the fields from grok usage --json."""

    plan: str
    period: str
    percent: Decimal = Field(alias="usedPercent")
    reset: datetime = Field(alias="resetsAt")

    def minutes(self) -> int | None:
        """Get the period length.

        Returns:
            The length in minutes for known periods.

        """
        if self.period == "monthly":
            previous = self.reset.replace(day=1) - timedelta(days=1)
            return calendar.monthrange(previous.year, previous.month)[1] * MINUTES_PER_DAY
        if self.period == "weekly":
            return 7 * MINUTES_PER_DAY
        if self.period == "daily":
            return MINUTES_PER_DAY
        return None


@dataclass
class GrokUsage(HarnessUsage):
    """Use the selected Grok home for plan usage."""

    runtime: HarnessRuntimeConfig

    def read(self) -> tuple[UsageRow, ...]:
        """Get the plan and the available model limits.

        Returns:
            The active plan or an explicit collection error.

        """
        try:
            limit = self._limit()
        except (OSError, subprocess.SubprocessError, ValidationError):
            return (_row(None, (), "Grok usage is unavailable"),)
        try:
            cycle = self._cycle()
        except (OSError, HTTPException, ValueError):
            cycle = None
        if cycle is not None:
            return (_row(limit.plan, cycle.windows(limit.minutes()), None),)
        window = UsageWindow(
            limit.period,
            f"{limit.period} total",
            limit.percent,
            limit.reset.timestamp(),
            limit.minutes(),
            UsageWindowScope.ACCOUNT,
            None,
        )
        return (_row(limit.plan, (window,), None),)

    def _cycle(self) -> BillingCycle | None:
        login = Login.model_validate_json((self.runtime.configuration_directory / "auth.json").read_bytes())
        if login.session is None:
            return None
        connection = HTTPSConnection("api2.cursor.sh", timeout=5)
        try:
            connection.request(
                "POST",
                "/aiserver.v1.DashboardService/GetCurrentPeriodUsage",
                b"{}",
                {
                    "Authorization": f"Bearer {login.session.key.get_secret_value()}",
                    "Content-Type": "application/json",
                    "Connect-Protocol-Version": "1",
                },
            )
            response = connection.getresponse()
            if response.status != HTTPStatus.OK:
                return None
            return BillingCycle.model_validate_json(response.read())
        finally:
            connection.close()

    def _limit(self) -> Limit:
        environment = os.environ.copy()
        environment["GROK_HOME"] = str(self.runtime.configuration_directory)
        response = subprocess.run(  # noqa: S603 -- Fixed arguments for the native executable.
            (self.runtime.executable, "usage", "--json"),
            env=environment,
            capture_output=True,
            check=True,
            timeout=TIMEOUT_SECONDS,
        )
        return Limit.model_validate_json(response.stdout)


def _row(
    plan: str | None,
    windows: tuple[UsageWindow, ...],
    error: str | None,
) -> UsageRow:
    return UsageRow(
        HARNESS,
        None,
        "Grok",
        switchable=False,
        default_for_launch=False,
        plan=plan,
        windows=windows,
        scheduling_score=None,
        scheduling_allowed=False,
        limit=None,
        authentication_error=None,
        collection_error=error,
    )
