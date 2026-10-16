# Copyright (c) 2026 Zhambyl Yermagambet
"""Make a package's schema set one time, and a new one when its declarations change."""

import pytest
from baqylau_extension_api.errors import ExtensionContractError
from baqylau_extension_api.models.documents import EncodedDocument, SchemaRef

from extensions import package_schemas
from tests.extension_api import samples

INTEGER_SCHEMA = '{"type":"integer"}'


def test_same_declarations_share_one_set() -> None:
    """Each pass of the same package gets the set that the first pass made."""
    definitions = (samples.schema_definition(),)
    first = package_schemas.schema_set(definitions)
    assert package_schemas.schema_set((samples.schema_definition(),)) is first
    first.validate(samples.encoded_document())


def test_changed_declarations_get_a_new_set() -> None:
    """An updated package declares another schema, and its set checks documents with it."""
    text = package_schemas.schema_set((samples.schema_definition(),))
    changed = samples.schema_definition(INTEGER_SCHEMA)
    integer = package_schemas.schema_set((changed,))
    assert integer is not text
    integer.validate(_document(changed.reference, "1"))
    with pytest.raises(ExtensionContractError):
        integer.validate(_document(changed.reference, '"text"'))


def _document(schema_ref: SchemaRef, json_text: str) -> EncodedDocument:
    return EncodedDocument(schema_ref=schema_ref, json_text=json_text)
