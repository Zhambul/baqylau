# Copyright (c) 2026 Zhambyl Yermagambet
"""Show the native forms of OpenCode2 as questions, and their replies as answers."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from domain import attention, event_work, ids as domain_ids
from domain.content import StructuredContent
from harness.impl.opencode2.answer_question import AnswerQuestionHandler
from harness.models import controls
from harness.models.session import Session
from tests.e2e_replay import opencode2_replay_support as replay_support
from tests.fake_terminal import FakeTerminal
from tests.plugin_tests import support_controls

if TYPE_CHECKING:
    from pathlib import Path

GREETING = "audit_opencode2_greeting.jsonl"
IDENTITY = "id"
FORM_ID = "frm_webSearch"
FORM_SESSION = "ses_form"
CONSENT = "Allow OpenCode to search the web for up-to-date information?"
ALLOW = "Allow search via Exa"
# The fixture line before which the form records go: the step of the greeting.
FORM_LINE = 4


def _form(session_id: str, kind: str) -> dict[str, object]:
    return {
        IDENTITY: FORM_ID, "sessionID": session_id, "title": "Web Search", "metadata": {"kind": kind},
        "fields": [{
            "key": "choice", "type": "string", "description": CONSENT, "required": True, "custom": False,
            "options": [{"value": "allow", "label": ALLOW}, {"value": "disable", "label": "Disable web search"}],
        }],
    }


def _form_records(template: str, session_id: str, kind: str) -> list[str]:
    """Write a form start and its reply as the native plugin saves them.

    Returns:
        The two native records.

    """
    form = _form(session_id, kind)
    created = json.loads(template)
    created["event"] = {IDENTITY: "evt_formCreated", "type": "form.created", "data": {"form": form}}
    created["form"] = form
    replied = json.loads(template)
    replied["event"] = {
        IDENTITY: "evt_formReplied", "type": "form.replied",
        "data": {IDENTITY: FORM_ID, "sessionID": session_id, "answer": {"choice": "allow"}},
    }
    replied["form"] = form
    return [json.dumps(created), json.dumps(replied)]


def _replay(tmp_path: Path, session_id: str, kind: str) -> str:
    lines = replay_support.fixture_lines(GREETING, session_id)
    form_records = _form_records(lines[FORM_LINE - 1], session_id, kind)
    head, tail = lines[:FORM_LINE], lines[FORM_LINE:]
    with_form = [*head, *form_records, *tail]
    return replay_support.replay(tmp_path, session_id, with_form).entries


def _pending_form() -> event_work.QuestionAsked:
    choices = (attention.AttentionChoice(ALLOW), attention.AttentionChoice("Disable web search"))
    prompt = attention.AttentionPrompt(
        domain_ids.QuestionId(f"{FORM_ID}:choice"), "Web Search", CONSENT, multiple=False, choices=choices,
        free_text=False,
    )
    return event_work.QuestionAsked(domain_ids.AttentionId(FORM_ID), (prompt,))


# Harness limit: opencode2 only. Only OpenCode2 asks for web search consent and MCP input with a native form.
def test_form_shows_as_question_with_answer(tmp_path: Path) -> None:
    """Show a web search consent form, and the choice that the person made in the terminal."""
    entries = _replay(tmp_path, "ses_webSearchForm", "websearch.provider")

    assert '"type":"question_asked"' in entries
    assert CONSENT in entries
    assert '"type":"question_answered"' in entries
    assert f'"labels":["{ALLOW}"]' in entries


# Harness limit: opencode2 only. The OpenCode2 question tool asks with a native form.
def test_question_tool_form_is_not_shown_twice(tmp_path: Path) -> None:
    """Show no question for the form of the question tool, because its call shows the question."""
    entries = _replay(tmp_path, "ses_questionToolForm", "question")

    assert '"type":"question_asked"' not in entries
    assert '"type":"question_answered"' not in entries


def test_form_answer_from_dashboard_is_refused() -> None:
    """Refuse a dashboard answer to a form, because the question steps do not know its dialog."""
    session = Session(
        domain_ids.SessionId(FORM_SESSION), domain_ids.ActorId(f"{FORM_SESSION}:lead"),
        f"/work/{FORM_SESSION}.jsonl", "/work",
    )
    terminal = FakeTerminal()
    request = controls.AnswerQuestion(
        session_id=session.session_id, request_id=domain_ids.RequestId("answer-form"),
        attention_id=domain_ids.AttentionId(FORM_ID), decision=controls.AnswerDecision.ANSWER,
        answers=StructuredContent(json.dumps([{"selected": [ALLOW]}])),
    )

    result = AnswerQuestionHandler()(
        request, support_controls.control_context(session, terminal.plugin(), _pending_form()),
    )

    assert result.status == controls.ControlAcknowledgement.REJECTED
    assert terminal.submitted == []
    assert terminal.keys == []
