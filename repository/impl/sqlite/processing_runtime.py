# Copyright (c) 2026 Zhambyl Yermagambet
"""Check one committed runtime for original input, source progress, and interpretation writes."""

import sqlite3
from functools import lru_cache

from baqylau_extension_api.manifest.package import ExtensionManifest
from baqylau_extension_api.models.base import ExtensionId, Identifier
from baqylau_extension_api.schemas import SchemaSet

from extensions.models.lifecycle_selection import RuntimePackageSelection, RuntimeSelection
from extensions.models.processing_package import ProcessingPackage
from repository.impl.sqlite import extension_lifecycle_reads, extension_lifecycle_validation

# The checked packages that stay in memory. A runtime selects a few packages,
# and an update of a package adds one more.
CHECKED_PACKAGES = 16


def require_runtime(
    connection: sqlite3.Connection, manager_id: Identifier, runtime_revision: Identifier,
) -> RuntimeSelection:
    """Reject late output from another manager or runtime under the write lock.

    Returns:
        The complete committed selection.

    Raises:
        ValueError: If the manager or runtime is no longer current.
        TypeError: If the runtime is not a complete ready selection.

    """
    head = connection.execute(
        "SELECT manager_id, committed_runtime FROM extension_lifecycle_head WHERE id=1",
    ).fetchone()
    current = None if head is None else (head["manager_id"], head["committed_runtime"])
    if current != (manager_id, runtime_revision):
        message = "processing runtime is not the committed runtime"
        raise ValueError(message)
    selected = extension_lifecycle_reads.read_runtime(connection, runtime_revision)
    if not isinstance(selected, RuntimeSelection):
        message = "processing runtime is not ready"
        raise TypeError(message)
    return selected


def require_package(
    connection: sqlite3.Connection, runtime: RuntimeSelection, extension_id: ExtensionId,
) -> ProcessingPackage:
    """Select only an active owner from the exact committed runtime.

    Returns:
        Its retained declaration, schemas, and captured settings.

    Raises:
        ValueError: If the source owner is not selected.

    """
    package = next((
        package for package in runtime.packages if package.extension_info.extension_id == extension_id
    ), None)
    if package is None:
        message = "processing owner is not enabled in the committed runtime"
        raise ValueError(message)
    return retained_package(connection, package)


def retained_package(connection: sqlite3.Connection, selected: RuntimePackageSelection) -> ProcessingPackage:
    """Read stored declarations instead of importing an extension or reading mutable source files.

    Each interpretation commit and each source read checks the packages of
    its runtime again. The check of one manifest takes about 1 ms. The checked
    package depends only on the selection and on the stored manifest text, so
    the same pair is checked one time. A changed package has other text or
    another selection, and gets a new check.

    Returns:
        One checked data-only package description.

    """
    stored = extension_lifecycle_validation.retained_manifest_text(connection, selected.extension_info.package_digest)
    return _checked_package(selected, stored)


@lru_cache(maxsize=CHECKED_PACKAGES)
def _checked_package(selected: RuntimePackageSelection, stored_manifest: str) -> ProcessingPackage:
    manifest = ExtensionManifest.model_validate_json(stored_manifest)
    schemas = SchemaSet(manifest.schemas)
    selected.validate_manifest(manifest, schemas)
    return ProcessingPackage(selected, manifest, schemas)
