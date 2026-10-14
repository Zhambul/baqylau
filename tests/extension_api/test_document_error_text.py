# Copyright (c) 2026 Zhambyl Yermagambet
"""Keep the data of a document that fails its schema check out of the host error.

The host checks the documents of a worker against their schemas. The audit
stores the whole exception chain, so the error must hold no document value.
"""

from __future__ import annotations

import traceback

import pytest
from baqylau_extension_api.errors import ExtensionContractError
from baqylau_extension_api.models.documents import EncodedDocument
from baqylau_extension_api.schemas import SchemaSet

from tests.extension_api import samples

PRIVATE_TEXT = "sk-live-0123456789"
SHORT_TEXT_SCHEMA = '{"type":"string","maxLength":3}'
DOCUMENTS = (
    pytest.param(f'"{PRIVATE_TEXT}"', id="too long"),
    pytest.param(f'"{PRIVATE_TEXT}', id="not JSON"),
)


@pytest.mark.parametrize("encoded", DOCUMENTS)
def test_document_error_has_no_document_data(encoded: str) -> None:
    """The error names the failed rule and its place, not the value."""
    definition = samples.schema_definition(SHORT_TEXT_SCHEMA)
    document = EncodedDocument(schema_ref=definition.reference, json_text=encoded)

    with pytest.raises(ExtensionContractError) as caught:
        SchemaSet((definition,)).validate(document)

    assert PRIVATE_TEXT not in "".join(traceback.format_exception(caught.value))
