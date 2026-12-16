# Copyright (c) 2026 Zhambyl Yermagambet
"""Plan limits: the service that reads the rows of every harness.

Two tiers, because reading is expensive and displaying is constant: this
service asks each harness for its rows when they are old, and the state above
it (``usage_state``) holds the last answer so a request never waits on a
harness's own reader.
"""

import fcntl
import os
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from pydantic import TypeAdapter, ValidationError

from domain.preferences import HiddenHarnesses
from harness.models.usage import (
    UsageRow,
)
from harness.registry import HarnessRegistry
from harness.services.usage_readings import HarnessUsageReader, RunningHarnesses, UsageSource

USAGE_SHARED_CACHE_VARIABLE = "BAQYLAU_USAGE_SHARED_CACHE"
USAGE_SHARED_CACHE_SECONDS_VARIABLE = "BAQYLAU_USAGE_SHARED_CACHE_SECONDS"
USAGE_SHARED_CACHE_SECONDS = 60.0
USAGE_FAILED_CACHE_SECONDS = 5.0


def configured_seconds(name: str, default: float) -> float:
    """Return a time from the environment, or the default for a value that is not a number.

    Returns:
        The time in seconds.

    """
    try:
        return max(0, float(os.environ.get(name, str(default))))
    except ValueError:
        return default


@dataclass(frozen=True)
class UsageCacheDocument:
    """Represent usage cache document."""

    captured_at: float
    rows: tuple[UsageRow, ...]


USAGE_CACHE_DOCUMENT = TypeAdapter(UsageCacheDocument)


class SharedUsageCache:
    """One run-scoped usage probe shared by concurrent application processes."""

    def __init__(self, path: Path, max_age_seconds: float = USAGE_SHARED_CACHE_SECONDS) -> None:
        """Initialize the object."""
        self.path = path
        self.max_age_seconds = max_age_seconds

    def read(self, usage_source: UsageSource) -> tuple[UsageRow, ...]:
        """Return read.

        Returns:
            Read.

        """
        self.path.parent.mkdir(parents=True, exist_ok=True)
        cache_name = self.path.name
        lock_path = self.path.with_name(f"{cache_name}.lock")
        with lock_path.open("a+b") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            cached = self._fresh()
            if cached is not None:
                return cached.rows
            rows = usage_source.read()
            self._write(UsageCacheDocument(time.time(), rows))
            return rows

    def _fresh(self) -> UsageCacheDocument | None:
        try:
            document = USAGE_CACHE_DOCUMENT.validate_json(self.path.read_bytes())
        except (OSError, ValidationError):
            return None
        age = time.time() - document.captured_at
        max_age = (
            min(self.max_age_seconds, USAGE_FAILED_CACHE_SECONDS)
            if any(row.collection_error or row.authentication_error for row in document.rows)
            else self.max_age_seconds
        )
        return document if 0 <= age < max_age else None

    def _write(self, usage_cache_document: UsageCacheDocument) -> None:
        cache_filename = self.path.name
        with tempfile.TemporaryDirectory(
            dir=self.path.parent,
            prefix=f".{cache_filename}.",
        ) as temporary_directory:
            temporary_path = Path(temporary_directory) / cache_filename
            with temporary_path.open("wb") as target:
                target.write(USAGE_CACHE_DOCUMENT.dump_json(usage_cache_document))
                target.flush()
                os.fsync(target.fileno())
            temporary_path.replace(self.path)


class HarnessUsageService(UsageSource):
    """Read the rows of each harness when they are old.

    ``running_harnesses`` names the harnesses that have a running session.
    """

    def __init__(
        self,
        harness_registry: HarnessRegistry,
        running_harnesses: RunningHarnesses,
        clock: Callable[[], float] = time.time,
        hidden_harnesses: HiddenHarnesses = tuple,
    ) -> None:
        """Initialize the object."""
        self.reader = HarnessUsageReader(harness_registry, running_harnesses, clock, hidden_harnesses)
        shared_path = os.environ.get(USAGE_SHARED_CACHE_VARIABLE)
        self.shared_cache = (
            SharedUsageCache(
                Path(shared_path),
                configured_seconds(
                    USAGE_SHARED_CACHE_SECONDS_VARIABLE,
                    USAGE_SHARED_CACHE_SECONDS,
                ),
            )
            if shared_path
            else None
        )

    def read(self) -> tuple[UsageRow, ...]:
        """Return read.

        Returns:
            Read.

        """
        if self.shared_cache is not None:
            return self.shared_cache.read(self.reader)
        return self.reader.read()
