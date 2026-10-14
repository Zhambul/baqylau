# Copyright (c) 2026 Zhambyl Yermagambet
"""Steps that check session token use."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pytest_bdd import parsers, then

from tests.e2e.testkit import claude_usage
from tests.e2e.testkit.scoreboard import ScoreWait

if TYPE_CHECKING:
    from pathlib import Path

    from sdk.client import BaqylauClient
    from tests.e2e.testkit.policy import WaitPolicy
    from tests.e2e.testkit.references import Sessions


@then(parsers.parse('session "{name}" has positive input token usage'))
def input_usage(
    client: BaqylauClient, sessions: Sessions, wait_policy: WaitPolicy, name: str,
) -> None:
    """Wait for positive input token use."""
    ScoreWait(client, sessions, wait_policy, name).until(
        f"session {name!r} to have positive input token usage",
        lambda snapshot: sum(
            actor.usage.tokens.input_tokens or 0 for actor in snapshot.session_data.actors
        ) > 0,
    )


@then(parsers.parse('session "{name}" has positive output token usage'))
def output_usage(
    client: BaqylauClient, sessions: Sessions, wait_policy: WaitPolicy, name: str,
) -> None:
    """Wait for positive output token use."""
    ScoreWait(client, sessions, wait_policy, name).until(
        f"session {name!r} to have positive output token usage",
        lambda snapshot: sum(
            actor.usage.tokens.output_tokens or 0 for actor in snapshot.session_data.actors
        ) > 0,
    )


@then(parsers.parse('the lead of session "{name}" has the token usage of its Claude Code transcript'))
def transcript_usage(
    client: BaqylauClient,
    sessions: Sessions,
    wait_policy: WaitPolicy,
    isolated_claude_home: Path,
    name: str,
) -> None:
    """Wait until the lead counts each reply and each advisor call once."""
    session_id = sessions.get(name).session_id
    ScoreWait(client, sessions, wait_policy, name).until(
        f"the lead of session {name!r} to have the token usage of its Claude Code transcript",
        lambda snapshot: (
            snapshot.lead().usage.tokens.input_tokens or 0,
            snapshot.lead().usage.tokens.output_tokens or 0,
        ) == claude_usage.transcript_tokens(isolated_claude_home, session_id),
    )
