# Copyright (c) 2026 Zhambyl Yermagambet
"""Group dependencies for application insight collection."""

from dataclasses import dataclass

from core.repository import RepositoryQueries
from domain.preferences import HiddenHarnesses
from repository.contract.audit import AuditReadRepository
from repository.contract.session_data import SessionDataRepository
from terminal.adapter import TerminalAdapter


@dataclass(frozen=True)
class ApplicationInsightResources:
    """Hold all readers used to collect application insights."""

    session_data_repository: SessionDataRepository
    terminal_adapter: TerminalAdapter
    audit_read_repository: AuditReadRepository
    repository_queries: RepositoryQueries
    top_project_count: int
    hidden_harnesses: HiddenHarnesses = tuple
