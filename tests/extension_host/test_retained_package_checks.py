# Copyright (c) 2026 Zhambyl Yermagambet
"""Check a retained package one time, and again when its package or stored declaration changes."""

from pathlib import Path

import pytest
from baqylau_extension_api.errors import ExtensionContractError
from baqylau_extension_api.manifest.package import ExtensionManifest
from baqylau_extension_api.models.lifecycle import ExtensionInfo
from baqylau_extension_api.versions import API_VERSION

from extensions.models.lifecycle_selection import RuntimePackageSelection
from repository.impl.sqlite import databases, processing_runtime
from repository.impl.sqlite.connection import SqliteDatabase
from tests.extension_api import manifest_samples
from tests.extension_api.samples import DIGEST_LENGTH

FIRST_DIGEST = "1" * DIGEST_LENGTH
SECOND_DIGEST = "2" * DIGEST_LENGTH
CHANGED_VERSION = "1.0.1"


def test_same_package_is_checked_once(tmp_path: Path) -> None:
    """A second read of the same selection and stored text gives the first checked package."""
    database = _database(tmp_path)
    manifest = manifest_samples.backend_manifest()
    _retain(database, FIRST_DIGEST, manifest)
    selected = _selection(manifest, FIRST_DIGEST)
    with database.read() as connection:
        first = processing_runtime.retained_package(connection, selected)
        assert processing_runtime.retained_package(connection, selected) is first
    assert first.manifest == manifest


def test_changed_package_is_checked_again(tmp_path: Path) -> None:
    """An updated package has a new digest and declaration, and its check uses the new declaration."""
    database = _database(tmp_path)
    manifest = manifest_samples.backend_manifest()
    _retain(database, FIRST_DIGEST, manifest)
    with database.read() as connection:
        processing_runtime.retained_package(connection, _selection(manifest, FIRST_DIGEST))
    changed = manifest.model_copy(update={"package_version": CHANGED_VERSION})
    _retain(database, SECOND_DIGEST, changed)
    with database.read() as connection:
        updated = processing_runtime.retained_package(connection, _selection(changed, SECOND_DIGEST))
        with pytest.raises(ExtensionContractError, match="identity"):
            processing_runtime.retained_package(connection, _selection(manifest, SECOND_DIGEST))
    assert updated.manifest == changed


def test_changed_stored_text_is_checked_again(tmp_path: Path) -> None:
    """Other stored text for the same digest is not taken from the earlier check."""
    database = _database(tmp_path)
    manifest = manifest_samples.backend_manifest()
    _retain(database, FIRST_DIGEST, manifest)
    selected = _selection(manifest, FIRST_DIGEST)
    with database.read() as connection:
        processing_runtime.retained_package(connection, selected)
    changed = manifest.model_copy(update={"package_version": CHANGED_VERSION})
    with database.write() as connection:
        connection.execute(
            "UPDATE extension_package_manifests SET manifest=? WHERE package_digest=?",
            (changed.model_dump_json(), FIRST_DIGEST),
        )
    with database.read() as connection, pytest.raises(ExtensionContractError, match="identity"):
        processing_runtime.retained_package(connection, selected)


def _database(directory: Path) -> SqliteDatabase:
    return databases.main_database(str(directory / "main.db"))


def _retain(database: SqliteDatabase, digest: str, manifest: ExtensionManifest) -> None:
    with database.write() as connection:
        connection.execute(
            "INSERT INTO extension_package_manifests(package_digest, manifest) VALUES(?, ?)",
            (digest, manifest.model_dump_json()),
        )


def _selection(manifest: ExtensionManifest, digest: str) -> RuntimePackageSelection:
    return RuntimePackageSelection(extension_info=ExtensionInfo(
        extension_id=manifest.extension_id, package_version=manifest.package_version,
        api_version=API_VERSION, package_digest=digest,
    ))
