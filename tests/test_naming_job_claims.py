# Copyright (c) 2026 Zhambyl Yermagambet
"""Check that a claimed naming job that did not finish runs again."""

from __future__ import annotations

import sqlite3
import typing
from contextlib import closing
from dataclasses import replace

from domain import naming as naming_models
from naming.jobs import NamingJobWorker
from tests.automatic_naming_models_one import Audit, FixedModels, RawEvents, Sessions
from tests.automatic_naming_namer_helper import namer
from tests.automatic_naming_session_helper import session
from tests.automatic_naming_values import SESSION_ID

if typing.TYPE_CHECKING:
    from repository.impl.sqlite.naming import SqliteNamingJobRepository

TITLE = "Durable generated session title"
SHORT_BUSY_MILLISECONDS = 100


def _state(jobs: SqliteNamingJobRepository, key: str) -> naming_models.NamingJobState | None:
    stored = jobs.find(key)
    return None if stored is None else stored.state


def test_unfinished_claimed_job_runs_again(naming_jobs: SqliteNamingJobRepository) -> None:
    """Run a claimed job again when its run stopped before a final state.

    The daemon can stop during the model call, or a storage error can stop
    the run. The job stayed `running`, and the reaction cannot enqueue the
    same job again, so the session never got its title.
    """
    initial_key = f"{naming_models.INITIAL_JOB_KEY_PREFIX}{SESSION_ID}"
    queued = naming_models.NamingJob(initial_key, SESSION_ID, "Name this session")
    requested = naming_models.NamingJob(f"requested:{SESSION_ID}:one", SESSION_ID, "")
    naming_jobs.enqueue(queued)
    naming_jobs.claim_next()
    naming_jobs.register_running(requested)
    worker = NamingJobWorker(
        naming_jobs,
        typing.cast("typing.Any", Sessions(session())),
        namer(FixedModels((TITLE,)), naming_jobs, RawEvents(), audit=Audit()),
        typing.cast("typing.Any", Audit()),
    )

    assert worker.tick()
    assert _state(naming_jobs, queued.key) == naming_models.NamingJobState.COMPLETED
    # A requested job runs in its request, so the worker does not take it.
    assert _state(naming_jobs, requested.key) == naming_models.NamingJobState.RUNNING


def test_empty_queue_claim_takes_no_write_lock(naming_jobs: SqliteNamingJobRepository) -> None:
    """Find an empty queue while another writer holds the write lock.

    Each commit to the main database wakes the worker, and the queue is
    almost always empty. A claim that took the write lock for an empty queue
    waited for each engine commit, and failed with "database is locked".
    """
    database = naming_jobs.database
    database.sqlite_pragmas = replace(
        database.sqlite_pragmas,
        busy_timeout_milliseconds=SHORT_BUSY_MILLISECONDS,
        timeout_seconds=SHORT_BUSY_MILLISECONDS / 1000,
    )
    database.initialize()
    with closing(sqlite3.connect(database.path, timeout=SHORT_BUSY_MILLISECONDS / 1000)) as other_writer:
        other_writer.execute("BEGIN IMMEDIATE")
        assert naming_jobs.claim_next() is None
