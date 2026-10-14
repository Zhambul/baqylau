# Copyright (c) 2026 Zhambyl Yermagambet
"""Replay a Codex turn that ends with an error."""

from domain.event_conversation import TurnFinished
from domain.ids import SessionId
from tests import http_test_assets, http_test_controls, storage_reads
from tests.e2e_replay.audit_replay_support import replay
from tests.harness_names import CODEX_HARNESS

SESSION = SessionId("session-one")
ERROR_TEXT = "The model is not supported when you use Codex with this account."


# Harness limit: codex only. The error is in a Codex task_complete record.
def test_turn_with_an_error_fails_and_shows_why() -> None:
    """Show a turn that ended with an error as failed, with the error text."""
    application = replay("audit_codex_failed_turn.jsonl", CODEX_HARNESS, "rollout")

    finished = [
        event.payload for event in storage_reads.page_from(application.canonical_events, 0, 100)
        if isinstance(event.payload, TurnFinished)
    ]
    assert [payload.outcome for payload in finished] == ["failed"]
    with http_test_assets.running_server(application) as server:
        response = http_test_controls.get(server, f"/sessionData/{SESSION}/entries")
        assert ERROR_TEXT in response.body.raw.decode()
