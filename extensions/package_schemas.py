# Copyright (c) 2026 Zhambyl Yermagambet
"""Make the schema set of one package's declarations one time for the same declarations.

The projection, transformer, and observer passes select their packages on
each engine pass. A new schema set checks each declaration again, which took
30 to 80 microseconds for each package and pass. The set depends only on the
declarations, so the same declarations give the same set. A changed package
has other declarations and gets a new set.
"""

from functools import lru_cache

from baqylau_extension_api.models.documents import SchemaDefinition
from baqylau_extension_api.schemas import SchemaSet

# The package declarations that keep their schema set. A runtime selects a few
# packages, and an update of a package adds one more.
PACKAGE_SCHEMA_SETS = 16


@lru_cache(maxsize=PACKAGE_SCHEMA_SETS)
def schema_set(definitions: tuple[SchemaDefinition, ...]) -> SchemaSet:
    """Make or reuse the schema set of one package's declarations.

    Returns:
        The checked immutable schema set.

    """
    return SchemaSet(definitions)
