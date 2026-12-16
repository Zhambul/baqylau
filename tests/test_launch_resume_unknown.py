# Copyright (c) 2026 Zhambyl Yermagambet
"""Refuse a resume of an unknown session before a launcher opens a tab."""

from __future__ import annotations

from http import HTTPStatus
from typing import TYPE_CHECKING, cast
from unittest.mock import Mock

import pytest
from fastapi import Response

from api.controls import launch_route
from api.controls.models.launch_session_request import LaunchSessionRequest
from harness.models.launch import LaunchResult, LaunchStatus
from tests import (
    control_effect_sessions as control_sessions,
    control_effect_stores as stores,
    control_effect_values as control_values,
)

if TYPE_CHECKING:
    from harness.registry import HarnessRegistry
    from repository.contract.sessions import SessionRepository


@pytest.mark.parametrize(
    ("resume_session_id", "launched"),
    [("not-a-session", False), (str(control_values.TEST_SESSION_ID), True)],
)
def test_resume_needs_a_known_session(resume_session_id: str, *, launched: bool) -> None:
    """Refuse the resume of a session that the store does not know.

    The launcher records the resume only after it opened the tab. For an
    unknown session that record failed: the request got a 500, and the tab
    stayed open.
    """
    launcher = Mock()
    launcher.launch.return_value = LaunchResult(LaunchStatus.STARTED)
    harnesses = Mock()
    harnesses.plugin.return_value.launcher = launcher
    response = Response()

    launch_response = launch_route.launch(
        LaunchSessionRequest(
            harness="claude_code", working_directory="/test-data", resume_session_id=resume_session_id,
        ),
        cast("HarnessRegistry", harnesses),
        cast("SessionRepository", stores.Sessions(control_sessions.codex_session())),
        response,
        Mock(hidden_harnesses=Mock(return_value=())),
    )

    assert launcher.launch.called is launched
    if not launched:
        assert (response.status_code, launch_response.reason) == (HTTPStatus.CONFLICT, "unknown session")
