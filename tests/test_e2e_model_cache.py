# Copyright (c) 2026 Zhambyl Yermagambet
"""Check that the E2E model cache gives a stored reply only to the same conversation of the same harness version."""

from __future__ import annotations

from typing import TYPE_CHECKING

from starlette.testclient import TestClient

from tests import e2e_model_cache_support as support
from tests.e2e.testkit import model_cache_server, model_requests

if TYPE_CHECKING:
    from pathlib import Path

REFUSED = 429
WRITTEN = f"{support.FIRST_RUN}/plans/{support.FIRST_PLAN}.md"
# The model sends the path in two pieces, and the first ends in the run value.
PIECE = 40
PIECES = ("Wrote ", WRITTEN[:PIECE], WRITTEN[PIECE:])
SECOND_WRITTEN = f"{support.SECOND_RUN}/plans/{support.SECOND_PLAN}.md"
DONE = "done"


def test_one_conversation_keeps_its_key() -> None:
    """Ignore the environment, the MCP tools, the time of a subagent and the run values."""
    first = model_requests.keyed_request(support.AGENT, support.model_request(support.FIRST_RUN, support.FIRST_PLAN))
    second = model_requests.keyed_request(support.AGENT, support.model_request(support.SECOND_RUN, support.SECOND_PLAN))

    assert first.key == second.key
    assert second.run_values == (b"pytest-of-me/pytest-12/popen-gw5", b"toolu_second", b"sorted-chasing-marble")


def test_another_prompt_or_version_changes_key() -> None:
    """Give a stored reply only to the same prompt, subagent result and harness version."""
    request = support.model_request(support.FIRST_RUN, support.FIRST_PLAN)
    other_prompt = support.model_request(support.FIRST_RUN, support.FIRST_PLAN, "Read old.txt")
    failed_subagent = support.model_request(support.FIRST_RUN, support.FIRST_PLAN, status="failed")
    keys = {
        model_requests.keyed_request(support.AGENT, request).key,
        model_requests.keyed_request(support.AGENT, other_prompt).key,
        model_requests.keyed_request(support.AGENT, failed_subagent).key,
        model_requests.keyed_request("claude-cli/2.1.313", request).key,
    }

    assert len(keys) == len(("same", "prompt", "subagent result", "version"))


def test_the_sign_in_is_sent_but_not_stored(tmp_path: Path) -> None:
    """Send the sign-in of the harness to the provider, and keep it out of the store."""
    provider = support.FakeProvider(support.stream(DONE))
    cache = support.cache(tmp_path, provider)
    cache.begin("sign-in")
    with TestClient(model_cache_server.application(cache)) as client:
        support.post(client, support.FIRST_RUN, support.FIRST_PLAN)
    stored = [entry.read_text() for entry in tmp_path.rglob("*.json")]

    assert [request.headers["authorization"] for request in provider.requests] == [support.SIGN_IN]
    assert len(stored) == 1
    assert support.SIGN_IN not in stored[0]


def test_a_hit_gets_new_run_values_and_ids(tmp_path: Path) -> None:
    """Fill in the paths of the new run, also when the model sent a path in two pieces."""
    provider = support.FakeProvider(support.stream(*PIECES))
    cache = support.cache(tmp_path, provider)
    cache.begin("first")
    with TestClient(model_cache_server.application(cache)) as client:
        first = support.post(client, support.FIRST_RUN, support.FIRST_PLAN)
        second = support.post(client, support.SECOND_RUN, support.SECOND_PLAN)

    assert len(provider.requests) == 1
    assert support.reply_parts(first.content) == ("msg_01stored", f"Wrote {WRITTEN}")
    assert support.reply_parts(second.content)[0] != "msg_01stored"
    assert support.reply_parts(second.content)[1] == f"Wrote {SECOND_WRITTEN}"


def test_a_failed_test_forgets_its_replies(tmp_path: Path) -> None:
    """Send the next run of a failed scenario to the real model again."""
    provider = support.FakeProvider(support.stream(DONE))
    cache = support.cache(tmp_path, provider)
    cache.begin("failed")
    with TestClient(model_cache_server.application(cache)) as client:
        support.post(client, support.FIRST_RUN, support.FIRST_PLAN)
        cache.fail()
        support.post(client, support.FIRST_RUN, support.FIRST_PLAN, "Read old.txt")
        cache.begin("next")
        support.post(client, support.SECOND_RUN, support.SECOND_PLAN)

    assert len(provider.requests) == len(("failed", "after the failure", "next"))


def test_refused_and_broken_replies_stay_out(tmp_path: Path) -> None:
    """Keep only a complete reply of the provider."""
    provider = support.FakeProvider(support.stream(DONE), status=REFUSED)
    cache = support.cache(tmp_path, provider)
    cache.begin("refused")
    with TestClient(model_cache_server.application(cache)) as client:
        support.post(client, support.FIRST_RUN, support.FIRST_PLAN)
        provider.status = support.SUCCESS
        provider.reply = support.stream(DONE).replace(b"message_stop", b"ping")
        support.post(client, support.FIRST_RUN, support.FIRST_PLAN)

    assert len(provider.requests) == len(("refused", "broken"))
    assert not list(tmp_path.rglob("*.json"))


def test_a_new_version_removes_old_versions(tmp_path: Path) -> None:
    """Keep the replies of the last two versions."""
    cache = support.cache(tmp_path, support.FakeProvider(support.stream(DONE)))
    cache.begin("versions")
    with TestClient(model_cache_server.application(cache)) as client:
        for version in ("2.1.310", "2.1.311", "2.1.312"):
            support.post(client, support.FIRST_RUN, support.FIRST_PLAN, agent=f"claude-cli/{version}")

    kept = (tmp_path / "claude-cli").iterdir()
    assert sorted(version.name for version in kept) == ["2.1.311", "2.1.312"]
