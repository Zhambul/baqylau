# Copyright (c) 2026 Zhambyl Yermagambet
"""Focused checks for live-E2E turn assertions."""

import pytest

from api.sessiondata.models.entry import MessageBodyResponse
from sdk.client import SessionRef
from sdk.state import SessionSnapshot
from tests import sdk_test_support
from tests.e2e.testkit.references import TurnRef
from tests.e2e.testkit.turns import enders, matches_final_answer

NOTIFICATION_TURN_ID = "turn-notification"


@pytest.mark.parametrize(
    ("observed", "matches"),
    [
        ("attachment-marker-731", True),
        ("attachment-marker-731.", True),
        ("Attachment-marker-731.", True),
        ("```\nattachment-marker-731\n```", True),
        ("```text\nattachment-marker-731\n```", True),
        ("Here it is: attachment-marker-731", False),
        ("```\nwrong-marker\n```", False),
        ("```python\nattachment-marker-731\n```", False),
    ],
)
def test_final_answer_matcher_tolerates_only(
    observed: str,
    *,
    matches: bool,
) -> None:
    """Verify final answer matcher tolerates only harmless wrappers."""
    assert matches_final_answer(observed, "attachment-marker-731") is matches


def test_named_answer_survives_late_completion() -> None:
    """Keep the answer that names its turn when a later completion comes first.

    Live e2e (Claude Code 2.1.306): the Stop hook of a notification turn came
    before the transcript opened that turn, so its completion named no turn.
    It also came before the final message of the named turn.
    """
    reference = TurnRef(
        SessionRef(sdk_test_support.SESSION_ID_TEXT),
        "redirect",
        0,
        1,
        actor_id=sdk_test_support.LEAD_ACTOR_ID,
        turn_id=sdk_test_support.FIRST_TURN_ID,
        prompt_cursor=1,
    )
    snapshot = SessionSnapshot(
        sdk_test_support.session_data(6),
        (
            sdk_test_support.prompt_entry(1, "redirect"),
            sdk_test_support.turn_finished_entry(2, sdk_test_support.FIRST_TURN_ID),
            sdk_test_support.turn_finished_entry(3, None),
            sdk_test_support.lead_message_entry(4, "started", turn_id=sdk_test_support.FIRST_TURN_ID),
            sdk_test_support.turn_finished_entry(5, NOTIFICATION_TURN_ID),
            sdk_test_support.lead_message_entry(6, "notified", turn_id=NOTIFICATION_TURN_ID),
        ),
    )

    bodies = [entry.body for entry in enders(snapshot, reference)]

    assert [body.content.text for body in bodies if isinstance(body, MessageBodyResponse)] == ["started"]
