# Copyright (c) 2026 Zhambyl Yermagambet
"""One fact's changes in a page of facts that commits in one transaction."""

from __future__ import annotations

from dataclasses import dataclass

from domain.ids import SessionId
from repository.contract.session_data import SessionDataChanges


@dataclass(frozen=True)
class FactChanges:
    """One fact's changes, with the session and the cursor of that fact.

    Each fact of a page keeps its own cursor as the revision of the rows that
    it changes, so a reader gets the same rows as from one transaction for each
    fact.
    """

    session_id: SessionId
    canonical_cursor: int
    changes: SessionDataChanges
