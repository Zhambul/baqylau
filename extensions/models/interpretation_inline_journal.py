# Copyright (c) 2026 Zhambyl Yermagambet
"""Keep one normalized journal in one row: its header, its ordered steps, and its own bodies (codec 3).

A codec 2 journal kept each step as a row of `interpretation_journal_steps`,
and each body as a row of `interpretation_bodies` with a link row. These
tables and their indexes were up to seven more B-trees that each commit
wrote, and the digest keys are random, so each body wrote index pages at
random places. In a replay of 1,296 raw events, the commits wrote 23% fewer
WAL pages in one row. The shared table did not share: the last 3,000
journals of the live store had 781 bodies, and no other journal named one
of them. Each was a later rendering of a deduplicated fact, which names its
own raw event. A body that a journal names more than once is still kept
once in it.
"""

from typing import Literal

from extensions.models.interpretation_bodies import BodyRef, BodyStore, StoredBody
from extensions.models.interpretation_normalization import JournalHeader, NormalizedJournal
from extensions.models.interpretation_storage_steps import StoredInterpretationStep

CODEC_VERSION = 3


class InlineBody(BodyRef):
    """Keep one body of a journal with its reference."""

    body: str


class InlineJournal(JournalHeader):
    """Keep a journal header with its ordered steps and its own bodies.

    The steps have their own key: the old `interpretation_steps` view reads
    `$.steps`, and it must give only complete steps, not references.
    """

    codec_version: Literal[3] = 3
    stored_steps: tuple[StoredInterpretationStep, ...] = ()
    bodies: tuple[InlineBody, ...] = ()


def inline_journal(journal: NormalizedJournal, bodies: tuple[StoredBody, ...]) -> InlineJournal:
    """Put the steps and the given bodies of one normalized journal in its header.

    The parts are checked models, so they are not checked again.

    Returns:
        The journal of one row.

    """
    header = journal.header
    return InlineJournal.model_construct(
        binding=header.binding,
        translator_version=header.translator_version,
        decision=header.decision,
        reason=header.reason,
        format_version=header.format_version,
        facts=header.facts,
        stored_steps=journal.steps,
        bodies=tuple(map(_inline_body, bodies)),
    )


def adopt_bodies(journal: InlineJournal, store: BodyStore) -> None:
    """Add the bodies of one journal row to a store, and check each digest and length."""
    for body in journal.bodies:
        ref = BodyRef(kind=body.kind, digest=body.digest, byte_length=body.byte_length)
        store.adopt(ref, body.body.encode("utf-8"))


def _inline_body(body: StoredBody) -> InlineBody:
    ref = body.ref
    text = body.encoded.decode("utf-8")
    return InlineBody.model_construct(
        kind=ref.kind,
        digest=ref.digest,
        byte_length=ref.byte_length,
        body=text,
    )
