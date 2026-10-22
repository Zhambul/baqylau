# Copyright (c) 2026 Zhambyl Yermagambet
"""Wake the canonical stage only after a commit that accepts a new fact.

Each Claude Code hook proposes the start of its session again. Before, each
such commit woke the source and canonical stages, and they found nothing new.
"""

from pathlib import Path
from unittest.mock import Mock, call

from core.work_queue import WorkKind, WorkQueue
from tests.extension_host import (
    interpretation_fixture as fixture,
    interpretation_prior as prior,
    interpretation_snapshot_fixture as snapshots,
    interpretation_transforms as operations,
)


def test_deduplicated_fact_wakes_no_stage(tmp_path: Path) -> None:
    """A new fact puts a canonical notice; a commit that only finds stored facts puts none."""
    case = fixture.installed(tmp_path, operations.manifest())
    notices = Mock(spec=WorkQueue)
    case.store.database.work_queue = notices
    request = prior.proposal(case)
    assert call(WorkKind.CANONICAL) in notices.put.call_args_list
    selected = snapshots.request(case.store, request.proposal.binding.scope)
    request = prior.with_snapshot(request, case.store.capture_prior_state(selected))
    notices.reset_mock()
    outcomes = case.store.record_interpretations((request,))
    assert len(outcomes[0].deduplicated) == 1
    notices.put.assert_not_called()
