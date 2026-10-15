# Copyright (c) 2026 Zhambyl Yermagambet
"""Remove only old debug journals, in bounded batches, and keep all that a reprocess reads.

The journals were the largest part of the store, about 10 KB for each raw
event, and nothing removed them. A reprocess, a rebuild, and the read model
read the raw events, the verdicts, and the facts, never a journal.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from repository.impl.sqlite.databases import main_database
from repository.impl.sqlite.journal_retention import SqliteJournalRetention
from repository.impl.sqlite.schema import MAIN_SCHEMA_VERSION
from tests.extension_host import interpretation_fixture as fixtures, journal_retention_fixture as journals

if TYPE_CHECKING:
    from pathlib import Path

    from extensions.models.interpretations import StoredCanonicalFact
    from repository.impl.sqlite.interpretations import SqliteInterpretationRepository

DATABASE_NAME = "main.db"
BATCH = 500
SMALL_BATCH = 2
FEW_KEPT = 20
MANY_KEPT = 2_000
COST_BATCH = 10
# A batch reads at most its limit of journals, and finds the links of a body
# with an index seek. So 100 times more kept journals cost about the same.
MAXIMUM_GROWTH = 2

type Evidence = tuple[dict[str, int], tuple[StoredCanonicalFact, ...]]


def test_batches_remove_only_old_journals(tmp_path: Path) -> None:
    """Three old journals go in two batches; the young journal and all evidence stay."""
    database = journals.journal_store(tmp_path / DATABASE_NAME, old_count=3, young_count=1)
    evidence = journals.counts(database, journals.EVIDENCE_TABLES)
    retention = SqliteJournalRetention(database)

    removed = [retention.remove_journals(journals.CUTOFF, SMALL_BATCH) for _ in range(3)]

    assert removed == [SMALL_BATCH, 1, 0]
    assert journals.column(database, journals.KEPT_JOURNALS_SQL) == (journals.RAW_EVENT_ID.format(3),)
    assert journals.counts(database, journals.JOURNAL_TABLES) == {
        "interpretation_journals": 1, "interpretation_journal_steps": 1,
        "interpretation_journal_bodies": 2, "interpretation_bodies": 2,
    }
    assert journals.counts(database, journals.EVIDENCE_TABLES) == evidence


def test_shared_body_goes_with_its_last_link(tmp_path: Path) -> None:
    """A body that a young journal also names stays until that journal goes too."""
    database = journals.journal_store(tmp_path / DATABASE_NAME, old_count=1, young_count=1)
    retention = SqliteJournalRetention(database)

    assert retention.remove_journals(journals.CUTOFF, BATCH) == 1
    assert journals.SHARED_DIGEST in journals.column(database, journals.STORED_DIGESTS_SQL)
    assert retention.remove_journals(journals.YOUNG_TIME + 1, BATCH) == 1
    assert set(journals.counts(database, journals.JOURNAL_TABLES).values()) == {0}


def test_batch_cost_ignores_kept_journals(tmp_path: Path) -> None:
    """A batch costs about the same SQLite steps with 20 or 2,000 young journals."""
    few = journals.journal_store(tmp_path / "few.db", old_count=2, young_count=FEW_KEPT)
    many = journals.journal_store(tmp_path / "many.db", old_count=2, young_count=MANY_KEPT)

    few_steps = journals.removal_steps(few, journals.CUTOFF, COST_BATCH)
    many_steps = journals.removal_steps(many, journals.CUTOFF, COST_BATCH)

    assert many_steps / few_steps < MAXIMUM_GROWTH
    assert len(journals.column(many, journals.KEPT_JOURNALS_SQL)) == MANY_KEPT


def test_old_journal_goes_and_its_facts_stay(tmp_path: Path) -> None:
    """A real normalized journal goes completely; its verdict, raw input, and facts stay."""
    case = fixtures.installed(tmp_path)
    request = fixtures.proposal(case)
    case.store.record_interpretation(request)
    before = _evidence(case.store)

    removed = SqliteJournalRetention(case.store.database).remove_journals(request.completed_at + 1, BATCH)

    journal_rows = journals.counts(case.store.database, journals.JOURNAL_TABLES)
    assert (removed, _evidence(case.store)) == (1, before)
    assert before[1]
    assert set(journal_rows.values()) == {0}


def test_young_journal_keeps_an_exact_retry(tmp_path: Path) -> None:
    """A journal inside its lifetime stays, so an exact commit retry still converges."""
    case = fixtures.installed(tmp_path)
    request = fixtures.proposal(case)
    case.store.record_interpretation(request)

    removed = SqliteJournalRetention(case.store.database).remove_journals(request.completed_at, BATCH)

    assert removed == 0
    assert case.store.record_interpretation(request).repeated


def test_link_index_after_upgrade(tmp_path: Path) -> None:
    """A store from before the body link index gets the index when it opens."""
    old_database = main_database(str(tmp_path / DATABASE_NAME))
    old_database.initialize()
    with old_database.write() as connection:
        connection.execute("DROP INDEX index_journal_bodies_digest")
        connection.execute("UPDATE schema_version SET version=version-1 WHERE id=1")

    with main_database(str(tmp_path / DATABASE_NAME)).read() as connection:
        columns = [row["name"] for row in connection.execute("PRAGMA index_info(index_journal_bodies_digest)")]
        version = connection.execute("SELECT version FROM schema_version WHERE id=1").fetchone()["version"]

    assert (columns, version) == (["digest"], MAIN_SCHEMA_VERSION)


def _evidence(store: SqliteInterpretationRepository) -> Evidence:
    tables = journals.counts(store.database, journals.EVIDENCE_TABLES)
    return tables, store.current_fact_page(0, BATCH).facts
