# Copyright (c) 2026 Zhambyl Yermagambet
"""Check the default session view mode and saved choices."""

from http import HTTPStatus
from pathlib import Path

from repository.impl.sqlite.databases import main_database
from tests import http_test_assets, http_test_controls, http_test_server_runtime
from tests.sqlite_schema_fixture import baseline_database

FOCUS = "focus"


def test_session_view_mode_defaults_to_focus() -> None:
    """Start in focus mode and read back each saved choice."""
    path = "/api/sessions/session-one/application"
    with http_test_assets.running_server(http_test_server_runtime.application()) as server:
        assert http_test_controls.get(server, path).body.json["preferences"]["view_mode"] == FOCUS
        for mode in ("standard", "verbose", FOCUS):
            saved = http_test_controls.post(server, f"{path}/view-mode", {"view_mode": mode})
            assert saved.status == HTTPStatus.OK
            assert http_test_controls.get(server, path).body.json["preferences"]["view_mode"] == mode


def test_upgrade_keeps_saved_view_modes(tmp_path: Path) -> None:
    """Change only the name of the old default mode."""
    previous = baseline_database(str(tmp_path / "main.db"))
    with previous.write() as connection:
        connection.executemany(
            "INSERT INTO session_view_modes(session_id, view_mode) VALUES(?, ?)",
            (("one", "default"), ("two", "verbose"), ("three", FOCUS)),
        )

    with main_database(previous.path).read() as connection:
        modes = dict(connection.execute("SELECT session_id, view_mode FROM session_view_modes"))

    assert modes == {"one": "standard", "two": "verbose", "three": FOCUS}
