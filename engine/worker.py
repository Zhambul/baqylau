# Copyright (c) 2026 Zhambyl Yermagambet
"""Run engine stages only after an input notice or a known deadline."""

from contextlib import closing
from functools import partial
from pathlib import Path
from threading import Event

from audit.failures import FailureContext
from core.input_events import InputEvents
from core.input_paths import ResolvedPaths
from core.work_queue import WorkKind, WorkQueue
from engine import (
    extension_services,
    extensions_boundary,
    history_stage,
    mixed_processing,
    observer_stage,
    projection_stage,
    source_processing,
    work_batch,
)
from engine.interpret import loop, output_source
from engine.react.loop import ReactionLoop
from extensions.processing_contract import ExtensionProcessingBatch

# The interpretation journals were the largest part of the store: about 10 KB
# for each raw event, about 1.3 GB on a busy day, and kept forever. They are
# debug data. An exact commit retry reads a journal again within seconds;
# after that, only the audit command reads its steps, to debug a recent
# session. So only the last day stays. SQLite puts the deleted pages on its
# free list and new rows use them again, so the file stops growing for them.
JOURNAL_LIFETIME_SECONDS = 24 * 60 * 60
# One write transaction removes this many journals and holds the write lock
# for about 0.15 s. A batch writes each index page that it changes once, so
# a smaller batch writes more: 26 KB for each journal at 500, 16 KB at 2,000.
JOURNAL_BATCH = 2_000
# A full batch can leave more old journals. The next batch waits this long,
# so the other stages and writers can go between two batches.
BACKLOG_SECONDS = 1.0
RETENTION_INTERVAL_SECONDS = 60 * 60
RETENTION_KEY = "journal retention"


class EngineWorker:
    """Own one ordered worker and its external input subscriptions."""

    def __init__(
        self,
        interpreter: loop.Interpreter,
        reaction_loop: ReactionLoop,
        work_queue: WorkQueue,
        profiles: tuple[Path, ...],
        extensions: extension_services.EngineExtensionServices | None = None,
    ) -> None:
        """Connect input notices to one ordered worker."""
        self.interpreter = interpreter
        self.reaction_loop = reaction_loop
        self.work_queue = work_queue

        self.extension_services = extensions or extension_services.EngineExtensionServices()
        self._batch = work_batch.EngineWorkBatch(work_queue, interpreter.failures)
        self._raw_share = work_batch.RawShare()
        self.extensions = extensions_boundary.EngineExtensionBoundary(
            self.extension_services.runtime, work_queue,
            partial(interpreter.failures.record, "extension lifecycle", FailureContext()),
        )
        self._source_references = ResolvedPaths()
        changed = partial(work_queue.put, WorkKind.SOURCES)
        self.inputs = InputEvents(changed, profiles, partial(work_queue.put, WorkKind.PROCESSES))
        interpreter.puller.watch_files = self.inputs.watch_files
        interpreter.puller.retry = partial(work_queue.schedule, WorkKind.SOURCES, 1.0, key="source retry")

    def run(self, stop_event: Event) -> None:
        """Drain persisted work at startup, then wait for notices."""
        self.inputs.start()
        for kind in WorkKind:
            self.work_queue.put(kind)
        with closing(self.inputs):
            while not stop_event.is_set():
                pending = self.work_queue.take()
                if not pending:
                    return
                self._process(pending, stop_event)

    def stop(self) -> None:
        """Release the worker's idle wait."""
        self.work_queue.close()

    def _process(self, pending: set[WorkKind], stop_event: Event) -> None:
        pending = work_batch.ready_stages(self.extensions.prepare(pending))
        if not pending:
            return
        with self._raw_share.measure_pass():
            try:
                with self.extension_services.capture_batch() as sources:
                    stage = partial(self._stage, stop_event=stop_event, sources=sources)
                    self._batch.run(pending, stop_event.is_set, stage)
            except Exception:  # noqa: BLE001 -- Retain work after a failed runtime capture.
                self._batch.retry(pending, "engine batch")

    def _stage(
        self, work_kind: WorkKind, stop_event: Event, sources: ExtensionProcessingBatch | None,
    ) -> None:
        if work_kind is WorkKind.PROCESSES:
            # A file notice uses the windows of the last second. An exit
            # changes them, so the source read samples them again, and it
            # reads each process again.
            self.interpreter.terminal_snapshots.invalidate()
            self.interpreter.puller.process_probe.exited()
        if work_kind is WorkKind.RETENTION:
            _remove_old_journals(self, raw_waiting=self._raw_share.waiting)
        if work_kind in {WorkKind.EXTENSIONS, WorkKind.PROCESSES, WorkKind.RETENTION}:
            return
        if work_kind is WorkKind.SOURCES:
            self._subscriptions()
            self.interpreter.read_sources()
            self._expiry_deadline()
        if work_kind in {WorkKind.SOURCES, WorkKind.EXTENSION_SOURCES}:
            source_processing.EngineSourceReads(
                self.inputs, self.work_queue, self.interpreter.dependencies.runtime.clock,
            ).read(sources, stop_event.is_set, refresh_plans=work_kind is WorkKind.SOURCES)
            return
        if work_kind is WorkKind.CANONICAL:
            _react(self, stop_event, sources)
            return
        if sources is not None:
            with self._raw_share.measure_raw():
                self._raw_share.waiting = mixed_processing.read_mixed(
                    sources, self.interpreter.translation, self.work_queue, stop_event.is_set,
                    self._raw_share.budget(mixed_processing.MIXED_SECONDS),
                )
            return
        while not stop_event.is_set():
            if not self.interpreter.translation.translate():
                return

    def _subscriptions(self) -> None:
        dependencies = self.interpreter.dependencies
        sessions = dependencies.repositories.sessions.watchable()
        outputs = tuple(
            following
            for session in sessions
            for following in dependencies.repositories.shell_output.find_for_session(session.session_id)
        )
        self.inputs.update(
            {path.parent for path in self._source_references.resolve(session.source_reference for session in sessions)},
            {Path(following.source_path).resolve() for following in outputs},
        )
        process_ids = frozenset(
            session.harness_process_id for session in sessions if session.harness_process_id is not None
        )
        self.inputs.watch_processes(set(process_ids))
        self.interpreter.puller.process_probe.exit_watched = process_ids

    def _expiry_deadline(self) -> None:
        dependencies = self.interpreter.dependencies
        oldest = dependencies.repositories.shell_output.oldest_created_at()
        if oldest is not None:
            delay = oldest + output_source.MAXIMUM_LIFETIME_SECONDS - dependencies.runtime.clock()
            self.work_queue.schedule(WorkKind.SOURCES, delay, key="output expiry")


def _react(engine_worker: EngineWorker, stop_event: Event, sources: ExtensionProcessingBatch | None) -> None:
    """Fold the new facts, then run the extension stages after the drain, in their fixed order."""
    engine_worker.reaction_loop.drain(stop_event.is_set, projection_stage.core_transform(engine_worker, sources))
    projection_stage.project(engine_worker, sources)
    projection_stage.rebuild(engine_worker, sources)
    history_stage.reprocess(engine_worker, sources)
    observer_stage.observe(engine_worker, sources)


def _remove_old_journals(engine_worker: EngineWorker, *, raw_waiting: bool) -> None:
    """Remove one batch of old journals, then set the time of the next batch.

    On a large store one batch holds the engine thread for seconds. So the
    batch waits while raw input waits for its translation.
    """
    journals = engine_worker.extension_services.journals
    if journals is None:
        return
    if raw_waiting:
        engine_worker.work_queue.set_deadline(WorkKind.RETENTION, BACKLOG_SECONDS, RETENTION_KEY)
        return
    now = engine_worker.interpreter.dependencies.runtime.clock()
    removed = journals.remove_journals(now - JOURNAL_LIFETIME_SECONDS, JOURNAL_BATCH)
    delay = BACKLOG_SECONDS if removed >= JOURNAL_BATCH else RETENTION_INTERVAL_SECONDS
    engine_worker.work_queue.set_deadline(WorkKind.RETENTION, delay, RETENTION_KEY)
