# Copyright (c) 2026 Zhambyl Yermagambet
"""Replay the Claude Code 2.1.296 tool shapes from the October audit."""

from domain.ids import SessionId
from tests import http_test_assets, http_test_controls, http_test_pane_models
from tests.e2e_replay.audit_replay_support import replay
from tests.harness_names import CLAUDE_CODE_HARNESS
from tests.provider_graph import ProviderGraph

REFUSED_DECISIONS = frozenset(("translation_failed", "ignored_unknown"))
# The usage of the advised reply in audit_claude_advisor.jsonl.
REPLY_INPUT_TOKENS = 4
REPLY_OUTPUT_TOKENS = 363
REPLY_CACHE_READ_TOKENS = 260749
ADVISOR_INPUT_TOKENS = 127075
ADVISOR_OUTPUT_TOKENS = 7459


# Harness limit: claude_code only. Only Claude Code has the advisor tool.
def test_advisor_reply_keeps_its_command() -> None:
    """Show the command of a reply that has an advisor call."""
    application = replay("audit_claude_advisor.jsonl", CLAUDE_CODE_HARNESS, "transcript")
    _assert_known_verdicts(application)
    with http_test_assets.running_server(application) as server:
        response = http_test_controls.get(server, "/sessionData/session-one/entries")
        assert "cat alert-rule.yaml" in response.body.raw.decode()


# Harness limit: claude_code only. Only Claude Code has the advisor tool.
def test_reply_usage_counts_once_with_its_advisor() -> None:
    """Count the usage of one reply once, and add the tokens of its advisor.

    Claude Code writes one record for each content block of a reply, and each
    record repeats the usage of the whole reply. That usage lists the advisor
    call as a separate iteration, which the totals of the reply do not include.
    """
    application = replay("audit_claude_advisor.jsonl", CLAUDE_CODE_HARNESS, "transcript")
    state = application.session_data.read(SessionId("session-one"))
    assert state is not None
    tokens = state.actors[0].usage.tokens
    assert tokens.input_tokens == REPLY_INPUT_TOKENS + ADVISOR_INPUT_TOKENS
    assert tokens.output_tokens == REPLY_OUTPUT_TOKENS + ADVISOR_OUTPUT_TOKENS
    assert tokens.cache_read_tokens == REPLY_CACHE_READ_TOKENS


# Harness limit: claude_code only. Only Claude Code has the SendFeedback tool.
def test_send_feedback_call_is_known() -> None:
    """Give the feedback tool of Claude Code a known verdict."""
    application = replay("audit_claude_send_feedback.jsonl", CLAUDE_CODE_HARNESS, "transcript")
    _assert_known_verdicts(application)
    with http_test_assets.running_server(application) as server:
        response = http_test_controls.get(server, "/sessionData/session-one/entries")
        assert "The idea is noted." in response.body.raw.decode()


def _assert_known_verdicts(application: ProviderGraph) -> None:
    for audit in http_test_pane_models.raw_event_audits(application).audits_for_session(SessionId("session-one")):
        assert audit.interpretation is not None
        assert audit.interpretation.decision not in REFUSED_DECISIONS
