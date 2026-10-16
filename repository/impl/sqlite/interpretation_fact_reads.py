# Copyright (c) 2026 Zhambyl Yermagambet
"""Read accepted mixed facts and history heads, each in its own read transaction."""

from dataclasses import dataclass

from baqylau_extension_api.models.scopes import ExtensionScope
from pydantic import TypeAdapter

from domain.ids import CanonicalEventId
from extensions.models.interpretation_reads import CanonicalPage
from extensions.models.interpretations import StoredCanonicalFact
from repository.impl.sqlite import interpretation_reads as reads, interpretation_selection
from repository.impl.sqlite.connection import SqliteDatabase
from repository.impl.sqlite.history_checks import DEFAULT_HISTORY

# A new adapter compiles its validator again. That takes about 150 microseconds for each scope page.
_SCOPE = TypeAdapter[ExtensionScope](ExtensionScope)


@dataclass
class SqliteFactReads:
    """Read the facts of one history for interpretation and for the live stream."""

    database: SqliteDatabase

    def current_head(self) -> CanonicalPage:
        """Read only the accepted boundary that a new live proposal binds to.

        A page of facts also reads and decodes its first fact.

        Returns:
            The head of the default history, with no facts.

        """
        with self.database.read() as connection:
            head = interpretation_selection.canonical_head(connection, DEFAULT_HISTORY)
        return CanonicalPage(history_revision=DEFAULT_HISTORY, head=head, facts=())

    def find_fact(self, history_revision: str, event_id: CanonicalEventId) -> StoredCanonicalFact | None:
        """Read one accepted core or extension fact from an exact history.

        Returns:
            The original stored body, or no matching identity.

        """
        reads.validate_page(history_revision, 0, 1)
        with self.database.read() as connection:
            return reads.read_fact(connection, history_revision, event_id)

    def facts_for_scope(
        self, history_revision: str, scope: ExtensionScope, after_cursor: int, limit: int,
    ) -> CanonicalPage:
        """Select the complete scope, including repository worktree identity.

        Returns:
            A bounded ordered page and the selected history head.

        """
        reads.validate_page(history_revision, after_cursor, limit)
        selected = _SCOPE.validate_python(scope)
        with self.database.read() as connection:
            return reads.read_page(connection, history_revision, after_cursor, limit, selected.model_dump_json())

    def current_fact_page(self, after_cursor: int, limit: int) -> CanonicalPage:
        """Keep candidate histories outside the single ordered live dispatch stream.

        Returns:
            Both fact branches from the current default history.

        """
        reads.validate_page(DEFAULT_HISTORY, after_cursor, limit)
        with self.database.read() as connection:
            return reads.read_page(connection, DEFAULT_HISTORY, after_cursor, limit)
