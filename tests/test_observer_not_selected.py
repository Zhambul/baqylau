# Copyright (c) 2026 Zhambyl Yermagambet
"""Settle an accepted observer job when the updated observer does not select it.

The update kept the observer but changed its selection. The host could not
build the job's request again, so the job stayed accepted, and the engine
submitted it again after every batch of facts.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from baqylau_extension_api.manifest.observers import ObserverSelection

from domain.extension_jobs import JobState
from extensions.observer_execution import NOT_SELECTED_CODE
from tests import observer_doubles, observer_pass_fixture

if TYPE_CHECKING:
    from pathlib import Path

    from baqylau_extension_api.manifest.package import ExtensionManifest


def _selecting_other_facts(manifest: ExtensionManifest) -> ExtensionManifest:
    processing = tuple(
        selection.model_copy(update={"input_types": ("turn.started",)})
        if isinstance(selection, ObserverSelection) else selection
        for selection in manifest.contributions.processing
    )
    contributions = manifest.contributions.model_copy(update={"processing": processing})
    return manifest.model_copy(update={"contributions": contributions})


def test_job_the_update_does_not_select_fails(tmp_path: Path) -> None:
    """The update keeps the observer, but it does not select the job's fact, so the job fails once."""
    case = observer_pass_fixture.a_case(tmp_path)
    case.accept()
    updated = observer_doubles.an_observer_package(
        case.observer, "runtime-updated", _selecting_other_facts(case.package.manifest),
    )

    case.execute(updated)

    job = case.job()
    assert job.state == JobState.FAILED
    assert job.diagnostic is not None
    assert NOT_SELECTED_CODE in job.diagnostic
    assert not case.observer.requests
