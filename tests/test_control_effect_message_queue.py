# Copyright (c) 2026 Zhambyl Yermagambet
"""Test control effect message queue."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from domain import (
    content as domain_content,
    event_conversation,
)
from engine.interpret import translators as interpret_translators
from harness.models import controls as control_models
from tests import control_effect_recording as recording, control_effect_values as control_values

if TYPE_CHECKING:
    from tests import control_effect_record_model as record_model


ATTACHMENT = control_models.AttachmentReference("/test-data/input.txt", "input.txt")


def _queued(
    text: str, attachments: tuple[control_models.AttachmentReference, ...],
) -> record_model.ControlEffectFixture:
    control_fixture = recording.control_effect_fixture()
    request = control_models.SendText(
        control_values.TEST_SESSION_ID,
        control_values.TEST_REQUEST_ID,
        text=text,
        attachments=attachments,
    )
    control_fixture.recorder.message_queued(control_fixture.session, request)
    return control_fixture


@pytest.mark.parametrize("attachments", [(), (ATTACHMENT,)])
def test_accepted_mid_turn_send_is_saved(attachments: tuple[control_models.AttachmentReference, ...]) -> None:
    """Verify an accepted mid turn send is saved by request identity, with only its text.

    Each harness puts the files of a prompt before its text in its own form,
    so the delivered prompt ends only with the text.
    """
    control_fixture = _queued(control_values.NEXT_PROMPT, attachments)

    assert len(control_fixture.raw_events.events) == 1
    translated = interpret_translators.ControlTranslator().translate(control_fixture.raw_events.events[0])
    assert translated.canonical_events[0].payload == event_conversation.MessageQueued(
        control_values.TEST_REQUEST_ID,
        domain_content.TextContent(control_values.NEXT_PROMPT),
    )


def test_send_of_files_only_has_no_queue_item() -> None:
    """Verify a queued send with no text has no queue item that its delivery cannot remove."""
    assert not _queued("", (ATTACHMENT,)).raw_events.events
