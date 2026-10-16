# Copyright (c) 2026 Zhambyl Yermagambet
"""Read the complete lifecycle state again only when it changed, and see each change on the next read."""

from pathlib import Path

from extensions.models.cleanup import ShutdownRecord
from extensions.models.lifecycle_state import ManagerClaim
from tests.extension_host import lifecycle_fixture as fixtures

NEXT_MANAGER = "next-manager"


def test_unchanged_state_is_read_once(tmp_path: Path) -> None:
    """Two passes with no lifecycle change get the same state."""
    store = fixtures.claimed_repository(tmp_path)
    first = store.read_extension_lifecycle()
    assert store.read_extension_lifecycle() is first


def test_operation_is_seen_on_the_next_read(tmp_path: Path) -> None:
    """A committed operation changes the state that the next pass reads."""
    store = fixtures.claimed_repository(tmp_path)
    assert store.read_extension_lifecycle().committed_runtime is None
    proposed = fixtures.proposal(store)
    fixtures.commit(store, proposed)
    committed = store.read_extension_lifecycle().committed_runtime
    assert committed is not None
    assert committed.runtime_revision == proposed.candidate.runtime_revision


def test_other_writer_is_seen_on_the_next_read(tmp_path: Path) -> None:
    """A write through another repository object, as from another process, is not hidden."""
    store = fixtures.claimed_repository(tmp_path)
    before = store.read_extension_lifecycle()
    other = fixtures.repository(tmp_path)
    assert other.claim_extension_manager(ManagerClaim(
        manager_id=NEXT_MANAGER, expected_revision=before.revision, claimed_at=fixtures.NOW,
    )).accepted
    assert store.read_extension_lifecycle().manager_id == NEXT_MANAGER


def test_shutdown_record_is_seen_on_the_next_read(tmp_path: Path) -> None:
    """A shutdown record does not change the head revision, and the next read still has it."""
    store = fixtures.claimed_repository(tmp_path)
    assert store.read_extension_lifecycle().last_shutdown is None
    record = ShutdownRecord(
        record_id="clean-stop", manager_id=fixtures.MANAGER, recorded_at=fixtures.NOW, runtimes=(),
    )
    assert store.record_extension_shutdown(record)
    assert store.read_extension_lifecycle().last_shutdown == record
