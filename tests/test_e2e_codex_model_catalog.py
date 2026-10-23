# Copyright (c) 2026 Zhambyl Yermagambet
"""Check the model catalog that a Codex test profile gets from the source profile."""

from __future__ import annotations

import json
import tomllib
from typing import TYPE_CHECKING

from tests.e2e import e2e_codex_models, e2e_fixture_journeys

if TYPE_CHECKING:
    from pathlib import Path

MODELS = ({"slug": "model-one"}, {"slug": "model-two"})
WORKSPACE = "/work"


def test_catalog_keeps_the_cached_models(tmp_path: Path) -> None:
    """Write the models of the source cache to a catalog that the configuration names."""
    source, destination = _profiles(tmp_path)
    cache = {"fetched_at": "2026-10-24T00:00:00Z", "client_version": "1.0.0", "models": MODELS}
    (source / e2e_codex_models.MODEL_CACHE).write_text(json.dumps(cache))

    config = _config(source, destination)

    catalog = destination / e2e_codex_models.MODEL_CATALOG
    assert config["model_catalog_json"] == str(catalog)
    assert json.loads(catalog.read_text()) == {"models": list(MODELS)}


def test_no_cache_keeps_the_online_model_list(tmp_path: Path) -> None:
    """Name no catalog when the source profile has no model cache, so Codex reads the list of the server."""
    source, destination = _profiles(tmp_path)

    config = _config(source, destination)

    assert "model_catalog_json" not in config
    assert not (destination / e2e_codex_models.MODEL_CATALOG).exists()


def _profiles(tmp_path: Path) -> tuple[Path, Path]:
    source, destination = tmp_path / "source", tmp_path / "destination"
    source.mkdir()
    destination.mkdir()
    return source, destination


def _config(source: Path, destination: Path) -> dict[str, object]:
    catalog_lines = e2e_codex_models.model_catalog_lines(source, destination)
    return tomllib.loads(e2e_fixture_journeys.isolated_codex_config(WORKSPACE, [], catalog_lines))
