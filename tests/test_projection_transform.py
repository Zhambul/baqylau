# Copyright (c) 2026 Zhambyl Yermagambet
"""Apply enabled projection transforms to a complete proposal."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from baqylau_extension_api.schemas import SchemaSet

from domain.ids import SessionId
from extensions import pass_health
from extensions.models.registry import RuntimeSettings
from extensions.transformer_packages import ProjectionTransformerPackage
from tests import (
    projection_pass_fixture as fixture,
    projection_transform_fixture as transform_fixture,
    sqlite_repository_dependencies as repository_dependencies,
    sqlite_test_dependencies as test_dependencies,
)
from tests.projection_pass_case import NO_HEALTH, RUNTIME_REVISION, build_pass, package

if TYPE_CHECKING:
    from baqylau_extension_api.contracts import projection

OTHER = "test.other"

EXPECTED_ENTRY_COUNT = 2
TRANSFORMED_ENTRY_COUNT = 3


def transformer(transform: projection.ExtensionProjectionTransformer) -> ProjectionTransformerPackage:
    """Build one transform package for the fixture owner.

    Returns:
        The complete transform package.

    """
    return ProjectionTransformerPackage(
        extension_id=fixture.OWNER,
        runtime_revision=RUNTIME_REVISION,
        settings=RuntimeSettings(),
        manifest=fixture.TRANSFORM_MANIFEST,
        schemas=SchemaSet(fixture.TRANSFORM_MANIFEST.schemas),
        transformer=transform,
    )


def test_projection_transform_drops_a_record(main: repository_dependencies.SqliteDatabase) -> None:
    """An enabled transform can drop the proposed record and keep its entries."""
    pass_ = build_pass(main)
    transformers = (transformer(transform_fixture.DropRecordTransformer()),)
    assert pass_.run(package(), fixture.SCOPE, NO_HEALTH, transformers) == 1

    session_store = test_dependencies.SqliteSessionDataRepository(main)
    entries = session_store.entries_page(SessionId(fixture.SCOPE.session_id), limit=10).entries
    assert len(entries) == EXPECTED_ENTRY_COUNT


def test_projection_transform_adds_an_entry(main: repository_dependencies.SqliteDatabase) -> None:
    """An enabled transform can add one derived entry to the same commit."""
    pass_ = build_pass(main)
    transformers = (transformer(transform_fixture.AddEntryTransformer()),)
    assert pass_.run(package(), fixture.SCOPE, NO_HEALTH, transformers) == 1

    session_store = test_dependencies.SqliteSessionDataRepository(main)
    entries = session_store.entries_page(SessionId(fixture.SCOPE.session_id), limit=10).entries
    assert len(entries) == TRANSFORMED_ENTRY_COUNT
    assert [entry.summary for entry in entries] == ["Card summary", "Card extra", "Card detail"]


def other_failing_transformer() -> ProjectionTransformerPackage:
    """Build another extension's transform, which times out.

    Returns:
        The transform package of the other extension.

    """
    timed_out = transformer(transform_fixture.TimedOutTransformer())
    return replace(timed_out, extension_id=OTHER)


def test_failed_transform_counts_for_its_owner(main: repository_dependencies.SqliteDatabase) -> None:
    """The failure of another extension's transform counts for that extension; the projection commits without it."""
    failures: list[str] = []
    health = pass_health.AuditOnlyHealth(failures.append)
    transformers = (other_failing_transformer(),)

    assert build_pass(main).run(package(), fixture.SCOPE, health, transformers) == 1

    assert failures == [OTHER]
    session_store = test_dependencies.SqliteSessionDataRepository(main)
    entries = session_store.entries_page(SessionId(fixture.SCOPE.session_id), limit=10).entries
    assert len(entries) == EXPECTED_ENTRY_COUNT
