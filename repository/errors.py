# Copyright (c) 2026 Zhambyl Yermagambet
"""What the storage layer raises."""

from __future__ import annotations


class RepositoryError(RuntimeError):
    """Base for every failure this layer reports."""


class SchemaVersionMismatchError(RepositoryError):
    """The file on disk was written by a different schema than this build."""


class EventIdentityConflictError(RepositoryError):
    """A raw event id was reused for DIFFERENT bytes.

    Re-recording an identical observation is a no-op by design (sources re-read
    their last record on resume). This is the other case: corruption, not
    convergence.
    """


class StoreBusyError(RepositoryError):
    """Another writer held the store for longer than the wait limit.

    The write did not occur. A later try of the same write can succeed.
    """
