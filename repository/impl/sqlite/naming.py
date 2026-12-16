# Copyright (c) 2026 Zhambyl Yermagambet
"""SQLite automatic-title job queue."""

from __future__ import annotations

from typing import TYPE_CHECKING

from domain.ids import SessionId
from domain.naming import CONVERSATION_JOB_KEY_PREFIX, INITIAL_JOB_KEY_PREFIX, NamingJob, NamingJobState

if TYPE_CHECKING:
    import sqlite3

    from repository.impl.sqlite.connection import SqliteDatabase


class SqliteNamingJobRepository:
    """Represent sqlite naming job repository."""

    def __init__(self, sqlite_database: SqliteDatabase) -> None:
        """Initialize the object."""
        self.database = sqlite_database

    def enqueue(self, naming_job: NamingJob) -> bool:
        """Return the enqueue.

        Returns:
            Enqueue.

        """
        with self.database.write() as connection:
            cursor = connection.execute(
                "INSERT OR IGNORE INTO naming_jobs(job_key, session_id, prompt, state) VALUES(?, ?, ?, 'pending')",
                (naming_job.key, str(naming_job.session_id), naming_job.prompt),
            )
        return cursor.rowcount == 1

    def register_running(self, naming_job: NamingJob) -> tuple[NamingJob, bool]:
        """Register running.

        Returns:
            Result items.

        Raises:
            RuntimeError: If the operation cannot continue.

        """
        with self.database.write() as connection:
            inserted = connection.execute(
                "INSERT OR IGNORE INTO naming_jobs(job_key, session_id, prompt, state) VALUES(?, ?, ?, 'running')",
                (naming_job.key, str(naming_job.session_id), naming_job.prompt),
            )
            row = connection.execute(
                "SELECT * FROM naming_jobs WHERE job_key=?",
                (naming_job.key,),
            ).fetchone()
        if row is None:
            message = "naming job disappeared after insert"
            raise RuntimeError(message)
        return _job(row), inserted.rowcount == 1

    def claim_next(self) -> NamingJob | None:
        """Claim the oldest queued job that has no final state.

        One worker runs the queued jobs, one at a time. So when it claims the
        next job, a running queued job is one that a stopped run left: the
        daemon stopped during the model call, or a storage error stopped the
        run. A job of a request is not queued, because its request runs it.

        Each commit to the main database wakes the worker, and the queue is
        almost always empty. So the claim takes the write lock only when it
        found a job: an empty queue must not wait for the engine's writes.

        Returns:
            The claimed job, or None when the queue is empty.

        """
        with self.database.read() as connection:
            if _next_job(connection) is None:
                return None
        with self.database.write() as connection:
            row = _next_job(connection)
            if row is None:
                return None
            connection.execute(
                "UPDATE naming_jobs SET state='running' WHERE job_key=?",
                (row["job_key"],),
            )
        return _job(row, naming_job_state=NamingJobState.RUNNING)

    def complete(self, key: str, title: str) -> None:
        """Return the complete."""
        with self.database.write() as connection:
            connection.execute(
                "UPDATE naming_jobs SET state='completed', title=?, error=NULL WHERE job_key=?",
                (title, key),
            )

    def fail(self, key: str, reason: str) -> None:
        """Return the fail."""
        with self.database.write() as connection:
            connection.execute(
                "UPDATE naming_jobs SET state='failed', error=? WHERE job_key=?",
                (reason, key),
            )

    def find(self, key: str) -> NamingJob | None:
        """Return find.

        Returns:
            Find.

        """
        with self.database.read() as connection:
            row = connection.execute(
                "SELECT * FROM naming_jobs WHERE job_key=?",
                (key,),
            ).fetchone()
        return None if row is None else _job(row)


def _next_job(connection: sqlite3.Connection) -> sqlite3.Row | None:
    row: sqlite3.Row | None = connection.execute(
        "SELECT * FROM naming_jobs WHERE state='pending' "
        "OR (state='running' AND (job_key GLOB ? OR job_key GLOB ?)) ORDER BY id LIMIT 1",
        (f"{INITIAL_JOB_KEY_PREFIX}*", f"{CONVERSATION_JOB_KEY_PREFIX}*"),
    ).fetchone()
    return row


def _job(
    row: sqlite3.Row,
    *,
    naming_job_state: NamingJobState | None = None,
) -> NamingJob:
    return NamingJob(
        key=str(row["job_key"]),
        session_id=SessionId(str(row["session_id"])),
        prompt=str(row["prompt"]),
        state=naming_job_state or NamingJobState(str(row["state"])),
        title=None if row["title"] is None else str(row["title"]),
        error=None if row["error"] is None else str(row["error"]),
    )
