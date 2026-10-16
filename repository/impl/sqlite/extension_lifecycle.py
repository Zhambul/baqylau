# Copyright (c) 2026 Zhambyl Yermagambet
"""Store complete extension lifecycle changes through the public repository contract."""

import sqlite3
from dataclasses import dataclass, field

from baqylau_extension_api.models.base import Identifier
from pydantic import TypeAdapter

from extensions.models.cleanup import ShutdownRecord
from extensions.models.lifecycle_operations import LifecycleCompletion, LifecycleOperation, LifecycleProposal, Timestamp
from extensions.models.lifecycle_state import LifecycleAdmission, LifecycleState, LifecycleWrite, ManagerClaim
from repository.contract.extension_lifecycle import ExtensionLifecycleRepository
from repository.impl.sqlite import (
    extension_lifecycle_accept as admission,
    extension_lifecycle_claim as claims,
    extension_lifecycle_finish as outcomes,
    extension_lifecycle_reads as reads,
    extension_shutdown,
)
from repository.impl.sqlite.connection import SqliteDatabase

# A change of the head, the intents, the settings, or the committed runtime is
# in a transaction that also writes the next head revision. A shutdown record
# does not change the revision, so the key also holds the last record.
_HEAD_REVISION_SQL = "SELECT revision FROM extension_lifecycle_head WHERE id=1"


@dataclass(frozen=True)
class LifecycleStateKey:
    """Name the two stored values that change with each stored lifecycle change."""

    revision: int | None
    last_shutdown: ShutdownRecord | None


@dataclass(frozen=True)
class KeyedLifecycleState:
    """Keep one complete state read with the key that it was read at."""

    key: LifecycleStateKey
    state: LifecycleState


class LastLifecycleRead:
    """Hold the last complete state read of one repository."""

    entry: KeyedLifecycleState | None = None


@dataclass(frozen=True)
class SqliteExtensionLifecycleRepository(ExtensionLifecycleRepository):
    """Own all transaction boundaries; no operation here calls extension code."""

    database: SqliteDatabase
    last_read: LastLifecycleRead = field(default_factory=LastLifecycleRead, compare=False, repr=False)

    def read_extension_lifecycle(self) -> LifecycleState:
        """Read current stored state without claiming that a process is ready.

        Each engine pass and each job reads the state. A complete read takes
        about 70 microseconds, and the state changes only with an operation or
        a shutdown record. So the read first compares the key of the stored
        state, which also sees a write by another process, and reads the
        complete state only when the key changed.

        Returns:
            One complete lifecycle and settings snapshot.

        """
        with self.database.read() as connection:
            key = _state_key(connection)
            last = self.last_read.entry
            if last is not None and last.key == key:
                return last.state
            state = reads.read_state(connection)
        self.last_read.entry = KeyedLifecycleState(key, state)
        return state

    def claim_extension_manager(self, claim: ManagerClaim) -> LifecycleWrite:
        """Fence old completions after exclusive daemon startup.

        Returns:
            New manager state or the unchanged state on revision conflict.

        """
        checked = ManagerClaim.model_validate(claim)
        with self.database.write() as connection:
            return claims.claim_manager(connection, checked)

    def accept_extension_operation(self, proposal: LifecycleProposal, created_at: float) -> LifecycleAdmission:
        """Reserve immutable candidate bytes and requested state together.

        Returns:
            Explicit accepted, replayed, stale, or busy admission.

        """
        checked = LifecycleProposal.model_validate(proposal)
        timestamp = TypeAdapter(Timestamp).validate_python(created_at)
        with self.database.write() as connection:
            return admission.accept_operation(connection, checked, timestamp)

    def finish_extension_operation(self, completion: LifecycleCompletion) -> LifecycleWrite:
        """Commit the exact reserved candidate or preserve the prior runtime on failure.

        Returns:
            The persisted outcome, or unchanged state for a stale completion.

        """
        checked = LifecycleCompletion.model_validate(completion)
        with self.database.write() as connection:
            return outcomes.finish_operation(connection, checked)

    def read_extension_operation(self, operation_id: Identifier) -> LifecycleOperation | None:
        """Read an operation without mutating its state or checking package files.

        Returns:
            The retained request and outcome, if present.

        """
        with self.database.read() as connection:
            return reads.read_operation(connection, operation_id)

    def record_extension_shutdown(self, record: ShutdownRecord) -> bool:
        """Commit uncertainty before the manager releases native process ownership.

        Returns:
            False if this manager has no stored claim or accepted operation.

        """
        checked = ShutdownRecord.model_validate(record)
        with self.database.write() as connection:
            return extension_shutdown.append_record(connection, checked)


def _state_key(connection: sqlite3.Connection) -> LifecycleStateKey:
    """Read the head revision and the last shutdown record, which change with each stored lifecycle change.

    The record comes from the same reader as in the complete read, so a store
    that an upgrade has not finished reads only the tables that it has. Both
    reads take about 5 microseconds; the complete read takes about 70.

    Returns:
        The head revision and the last shutdown record, or no key parts before the first head.

    """
    head = connection.execute(_HEAD_REVISION_SQL).fetchone()
    if head is None:
        return LifecycleStateKey(revision=None, last_shutdown=None)
    return LifecycleStateKey(revision=int(head["revision"]), last_shutdown=reads.latest_record(connection))
