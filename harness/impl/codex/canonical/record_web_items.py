# Copyright (c) 2026 Zhambyl Yermagambet
"""Own the models of a completed Codex web action item."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, Field

from harness.impl.codex.canonical.record_config import OPEN_FOREIGN


class WebAction(BaseModel):
    """The web action of an item (corpus: search, openPage, findInPage, other)."""

    model_config = OPEN_FOREIGN
    type: str | None = None


class WebResult(BaseModel):
    """One result of a web action."""

    model_config = OPEN_FOREIGN
    title: str | None = None
    url: str | None = None
    snippet: str | None = None


class WebActionItem(BaseModel):
    """A completed Codex item that can record one web action.

    Codex writes a `WebSearch` item for each web action (codex-cli 0.142.5 to
    0.147), and an `Extension` item of kind `web.search` (codex-cli 0.156). An
    `Extension` item of another kind records other work (corpus: `clock.sleep`,
    with no results).

    The item of a search has the results that the search returned, also when
    the code mode script prints none of them (e2e, 2026-11-06: the script
    printed only "searched"). The record of the call gives the search fact. This
    item gives its results.
    """

    model_config = OPEN_FOREIGN
    type: Literal["Extension", "WebSearch"]
    kind: str | None = None
    query: str | None = None
    action: WebAction | None = None
    web_results: Annotated[list[WebResult] | None, Field(alias="results")] = None
