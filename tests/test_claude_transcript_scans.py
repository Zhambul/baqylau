# Copyright (c) 2026 Zhambyl Yermagambet
"""Find a far record in a Claude transcript with a bounded search, with the result of a full scan."""

from __future__ import annotations

from typing import TYPE_CHECKING

from harness import file_blocks
from harness.impl.claude_code.canonical import transcript
from harness.impl.claude_code.canonical.transcript_model_notifications import AncestryLine
from harness.impl.claude_code.ids import ClaudeCodeCallId, ClaudeCodePromptId

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

SMALL_BLOCK_BYTES = 97
CHAIN_LENGTH = 20
TEAMMATE = "builder"
FAR_CALL = ClaudeCodeCallId("call-far")
NEW_PROMPT_ID = "p-new"
OLD_PROMPT_ID = "p-old"
CHAIN_END = f"a{CHAIN_LENGTH}"
PROMPT = (
    '{"type":"user","uuid":"%s","parentUuid":null,"promptId":"prompt-%s",'
    '"message":{"role":"user","content":"hello"}}\n'
)
ANSWER = (
    '{"type":"assistant","uuid":"%s","parentUuid":"%s","message":{"role":"assistant",'
    '"content":[{"type":"text","text":"A long answer that fills more than one read block."}]}}\n'
)
NOT_VALID = '{"type":"assistant","uuid":"%s","parentUuid":"%s","message":5}\n'
SPAWN = (
    '{"type":"user","uuid":"spawn-%s","message":{"role":"user","content":[{"type":"tool_result",'
    '"tool_use_id":"call-%s","content":"Spawned."}]},"toolUseResult":{"status":"teammate_spawned",'
    '"agentId":"%s","name":"builder"}}\n'
)
REQUEST = (
    '{"type":"assistant","uuid":"request","message":{"role":"assistant","content":[{"type":"tool_use",'
    '"id":"call-far","name":"Bash","input":{"command":"ls"}}]}}\n'
)
FIRST_SPAWN = SPAWN % ("aone", "aone", "aone")
SECOND_AGENT = "atwo"
SECOND_SPAWN = SPAWN % (SECOND_AGENT, SECOND_AGENT, SECOND_AGENT)
LATER_SPAWN = SPAWN % ("athree", "athree", "athree")
MENTION = '{"type":"user","uuid":"mention","message":{"role":"user","content":"Look at call-far again."}}\n'
FILLER_NAMES = tuple(f"f{index}" for index in range(CHAIN_LENGTH))
FILLER = tuple(ANSWER % (name, "request") for name in FILLER_NAMES)
OLD_PROMPT = AncestryLine(OLD_PROMPT_ID, None, is_prompt=True, prompt_id=ClaudeCodePromptId("prompt-p-old"))
NEW_PROMPT = AncestryLine(NEW_PROMPT_ID, None, is_prompt=True, prompt_id=ClaudeCodePromptId("prompt-p-new"))


def _write(path: Path, *lines: str) -> list[str]:
    """Write the lines.

    Returns:
        The position where each line starts.

    """
    positions: list[str] = []
    with path.open("w", encoding="utf-8") as sink:
        for line in lines:
            positions.append(str(sink.tell()))
            sink.write(line)
    return positions


def _turn_lines() -> tuple[str, ...]:
    """Give a chain of answers, and a later copy of one answer that has the old prompt as parent.

    The copy is after the whole chain. A record of the same answer that does
    not validate comes after the copy.

    Returns:
        The lines, with the answer that names the turn last.

    """
    chain: list[str] = []
    parent = NEW_PROMPT_ID
    for index in range(1, CHAIN_LENGTH + 1):
        chain.append(ANSWER % (f"a{index}", parent))
        parent = f"a{index}"
    prompts = (PROMPT % (OLD_PROMPT_ID, OLD_PROMPT_ID), PROMPT % (NEW_PROMPT_ID, NEW_PROMPT_ID))
    copies = (ANSWER % ("a5", OLD_PROMPT_ID), NOT_VALID % ("a5", NEW_PROMPT_ID))
    return (*prompts, *chain, *copies, ANSWER % ("response", CHAIN_END))


def test_prompt_walk_uses_the_last_record(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Walk to the prompt from the end backwards, with the last valid record of each identity.

    The copy of an answer after its children names the old prompt, so the
    walk ends there. Before the copy, the walk ends at the new prompt.
    """
    monkeypatch.setattr(file_blocks, "BLOCK_BYTES", SMALL_BLOCK_BYTES)
    path = tmp_path / "lead.jsonl"
    positions = _write(path, *_turn_lines())
    response = positions[-1]
    before_copies = positions[-3]
    name = str(path)

    assert transcript.prompt_turn_before(name, response, CHAIN_END) == OLD_PROMPT
    assert transcript.prompt_turn_before(name, before_copies, CHAIN_END) == NEW_PROMPT
    assert transcript.prompt_turn_before(name, response, "missing") is None


def test_idle_notice_gets_the_last_spawn(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Give an idle notice to the last teammate that took the name before the notice."""
    monkeypatch.setattr(file_blocks, "BLOCK_BYTES", SMALL_BLOCK_BYTES)
    path = tmp_path / "lead.jsonl"
    positions = _write(path, FIRST_SPAWN, *FILLER, SECOND_SPAWN, *FILLER, MENTION, LATER_SPAWN)
    notice = positions[-2]

    assert transcript.idle_teammate_actor_id(str(path), notice, TEAMMATE) == SECOND_AGENT


def test_tool_request_is_found_far_back(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Find the request of a result far back, and not a later line that only names the call."""
    monkeypatch.setattr(file_blocks, "BLOCK_BYTES", SMALL_BLOCK_BYTES)
    path = tmp_path / "lead.jsonl"
    positions = _write(path, REQUEST, *FILLER, MENTION, ANSWER % ("result", "request"))
    name = str(path)

    found = transcript.tool_call_before(name, positions[-1], FAR_CALL)

    assert found is not None
    assert (found[0], found[1].command) == ("Bash", "ls")
    assert transcript.tool_call_before(name, positions[0], FAR_CALL) is None
