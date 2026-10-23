# Copyright (c) 2026 Zhambyl Yermagambet
"""Give a Codex test profile the model list that the source profile keeps.

At start, Codex reads its model list from the server unless its profile has a
recent cache for the same Codex version. A test profile has no cache. Under
load that read took more than its time limit of about 4 s, and then Codex did
not start its session, so the scenario waited 300 s for it. The list of the
server is the same for each Codex version, so a catalog from the source cache
lets Codex start with no read of the server.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

MODEL_CACHE = "models_cache.json"
MODEL_CATALOG = "model-catalog.json"
TEXT_ENCODING = "utf-8"


def model_catalog_lines(source: Path, destination: Path) -> list[str]:
    """Write the cached models of the source profile to a catalog in the test profile.

    Returns:
        The TOML line that names the catalog, or no line when the source profile has no model cache.

    """
    cache = source / MODEL_CACHE
    if not cache.is_file():
        return []
    models = json.loads(cache.read_text(encoding=TEXT_ENCODING))["models"]
    catalog = destination / MODEL_CATALOG
    catalog.write_text(json.dumps({"models": models}), encoding=TEXT_ENCODING)
    return [f"model_catalog_json = {json.dumps(str(catalog))}"]
