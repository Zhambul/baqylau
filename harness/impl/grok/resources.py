# Copyright (c) 2026 Zhambyl Yermagambet
"""Read search results and fetched pages from Grok."""

from domain import event_resource, outcomes
from domain.content import TextContent
from domain.event_base import EventPayload
from harness.impl.grok import records


def web(activity: records.Activity, outcome: outcomes.Outcome) -> tuple[EventPayload, ...]:
    """Keep the text supplied by the native tool.

    Returns:
        One search or fetch event.

    """
    arguments = activity.tool_input
    response = activity.tool_response
    success = response.success if isinstance(response, records.ToolResult) else None
    if not arguments:
        return ()
    if activity.tool_name == "web_search" and arguments.query:
        text = _references(success) or activity.error
        return (
            event_resource.SearchPerformed(
                activity.tool_name,
                TextContent(arguments.query),
                TextContent(text) if text else None,
                outcome,
            ),
        )
    if activity.tool_name == "web_fetch":
        text = success.markdown if success else activity.error
        return (event_resource.WebFetched(arguments.url, TextContent(text) if text else None, outcome),)
    return ()


def _references(success: records.Success | None) -> str | None:
    if success:
        return "\n".join(reference.chunk for reference in success.references)
    return None
