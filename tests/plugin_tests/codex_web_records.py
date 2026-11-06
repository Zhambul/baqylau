# Copyright (c) 2026 Zhambyl Yermagambet
"""Build the rollout records of a Codex code mode web call (codex-cli 0.156)."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from tests.plugin_tests import vocabulary as fixture
from tests.plugin_tests.tool_translation_support import completed_codex_item

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from tests.plugin_tests.support_values import JsonValue

CALL_ID = "call_85c47058528e4df4bd107ebe049b3f8a"


def web_call(arguments: str, printed: str) -> JsonValue:
    """Return the `exec` call of a script that calls `tools.web__run` and prints one value.

    Returns:
        The response item of the call.

    """
    script = f"const r = await tools.web__run({arguments}); text({printed});"
    return {
        fixture.TYPE_FIELD: fixture.RESPONSE_ITEM,
        fixture.PAYLOAD_FIELD: {
            fixture.TYPE_FIELD: fixture.CUSTOM_TOOL_CALL_ID,
            fixture.NAME_FIELD: fixture.EXEC,
            fixture.CALL_ID_FIELD: CALL_ID,
            fixture.INPUT_FIELD: script,
        },
    }


def search_arguments(*queries: str) -> str:
    """Return the arguments of a web call that searches for each query.

    Returns:
        The JavaScript object of the arguments.

    """
    query_objects = ",".join(f"{{q:{json.dumps(query)}}}" for query in queries)
    return f"{{search_query:[{query_objects}]}}"


def web_item(query: str, action: str, web_results: Iterable[Mapping[str, str]]) -> JsonValue:
    """Return the completed `web.search` item of one web action.

    Returns:
        The event message of the item, with the shape of a real item.

    """
    return completed_codex_item({
        fixture.TYPE_FIELD: "Extension",
        "kind": "web.search",
        fixture.ID_FIELD: f"exec-{action}-{len(query)}",
        fixture.QUERY_FIELD: query,
        "action": {fixture.TYPE_FIELD: action, fixture.QUERY_FIELD: query},
        "results": [{fixture.TYPE_FIELD: "text_result", **web_result} for web_result in web_results],
    })


def web_output(printed: str) -> JsonValue:
    """Return the output of the `exec` call, with the text that the script printed.

    Returns:
        The response item of the output.

    """
    texts = (fixture.SCRIPT_COMPLETED_OUTPUT_TEXT, printed)
    output: list[JsonValue] = [{fixture.TYPE_FIELD: fixture.INPUT_TEXT_ID, fixture.TEXT_FIELD: text} for text in texts]
    return {
        fixture.TYPE_FIELD: fixture.RESPONSE_ITEM,
        fixture.PAYLOAD_FIELD: {
            fixture.TYPE_FIELD: fixture.CUSTOM_TOOL_CALL_OUTPUT_ID,
            fixture.CALL_ID_FIELD: CALL_ID,
            fixture.OUTPUT_FIELD: output,
        },
    }
