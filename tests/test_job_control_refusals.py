# Copyright (c) 2026 Zhambyl Yermagambet
"""Answer a job control whose worker call fails as an unavailable worker, not as an internal error."""

from __future__ import annotations

from dataclasses import dataclass
from http import HTTPStatus
from typing import TYPE_CHECKING, Self, cast

import pytest
from baqylau_extension_api.runtime.models import ExtensionTransportError
from fastapi import HTTPException

from api.extensions import job_control_service

if TYPE_CHECKING:
    from app.provider_extension_runtime import RuntimeManager
    from extensions.job_control import JobControl
    from extensions.observer_models import ObserverStores
    from extensions.registry_contract import ExtensionRegistry


@dataclass(frozen=True)
class _Directory:
    runtime_revision: str = "runtime-1"


@dataclass(frozen=True)
class _Snapshot:
    packages: tuple[object, ...] = ()
    directory: _Directory = _Directory()


class _Read:
    """Borrow an empty registry snapshot."""

    snapshot = _Snapshot()

    def __enter__(self) -> Self:
        """Borrow the snapshot.

        Returns:
            This read.

        """
        return self

    def __exit__(self, *_details: object) -> None:
        """Return the snapshot."""

    def read_snapshot(self) -> Self:
        """Act as the registry, which gives this read.

        Returns:
            This read.

        """
        return self


@dataclass(frozen=True)
class _NoManager:
    manager: None = None


def _worker_call_fails(_control: JobControl) -> None:
    message = "extension RPC call failed or timed out (RuntimeError)"
    raise ExtensionTransportError(message)


def test_failed_worker_call_is_unavailable() -> None:
    """A cancel or a reconcile whose worker call fails is 503, and the answer names no worker text."""
    services = job_control_service.JobControlServices(
        registry=cast("ExtensionRegistry", _Read()),
        stores=cast("ObserverStores", None),
        runtime=cast("RuntimeManager", _NoManager()),
    )

    with pytest.raises(HTTPException) as refused:
        job_control_service.control(services, _worker_call_fails)

    assert (refused.value.status_code, refused.value.detail) == (
        HTTPStatus.SERVICE_UNAVAILABLE, job_control_service.WORKER_UNAVAILABLE,
    )
