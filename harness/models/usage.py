# Copyright (c) 2026 Zhambyl Yermagambet
"""What one account's plan limits look like, as one harness reports them."""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from domain.ids import AccountId, HarnessName

MINUTES_PER_HOUR = 60
MINUTES_PER_DAY = 24 * MINUTES_PER_HOUR


class UsageWindowScope(StrEnum):
    """Represent usage window scope.

    What the strip lays a window out by: an `ACCOUNT` window gets its own
        reset column, a `MODEL` one is a cap under the account window of the same
        duration and comes after all account windows.
    """

    ACCOUNT = "account"
    MODEL = "model"


def duration_label(minutes: int) -> str:
    """Name a window duration in its largest whole unit.

    Each harness uses this one rule, so that windows of the same duration get
    the same label in the shared strip column.

    Returns:
        For example "5h", "7d" or "30d".

    """
    days, day_rest = divmod(minutes, MINUTES_PER_DAY)
    if not day_rest:
        return f"{days}d"
    hours, hour_rest = divmod(minutes, MINUTES_PER_HOUR)
    if not hour_rest:
        return f"{hours}h"
    return f"{minutes}m"


@dataclass(frozen=True)
class UsageWindow:
    """Represent usage window."""

    key: str
    label: str
    used_percent: Decimal
    resets_at: float | None
    duration_minutes: int | None
    scope: UsageWindowScope
    model_name: str | None

    def has_reset(self, moment: float) -> bool:
        """Return True when the window resets at or before the wall time of the moment.

        After its reset, the used percent of the window is no longer true.

        Returns:
            True when the reset time is known and not after the moment.

        """
        return self.resets_at is not None and self.resets_at <= moment


@dataclass(frozen=True)
class UsageBlock:
    """Represent usage block."""

    model_name: str | None
    message: str | None
    resets_at: float | None


@dataclass(frozen=True)
class UsageWindowSample:
    """One plan window as a harness last reported it.

    `resets_at` is a field, not a sibling key with a `_reset` name suffix —
    which is how it was carried when the whole snapshot was one JSON blob.
    """

    key: str
    used_percent: Decimal
    resets_at: float | None


@dataclass(frozen=True)
class UsageRow:
    """Represent usage row."""

    harness: HarnessName
    account_id: AccountId | None
    display_name: str
    switchable: bool
    default_for_launch: bool
    plan: str | None
    windows: tuple[UsageWindow, ...]
    scheduling_score: Decimal | None
    scheduling_allowed: bool
    limit: UsageBlock | None
    authentication_error: str | None
    collection_error: str | None = None
