# Copyright (c) 2026 Zhambyl Yermagambet
"""A Claude automatic name holds the session gate only while it types "/rename".

Claude Code names a session itself: the control types the bare "/rename", and
Claude Code asks its own model for the title. The wait for the title record
does not use the terminal, so a Stop or a Send of the session must not wait
for it.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING

import pytest

from domain import ids as domain_ids
from harness.models import controls as control_models
from tests import automatic_naming_claude_support as claude_support

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture(autouse=True)
def _no_clipboard_image(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("harness.impl.claude_code.controls.clipboard_image.has_image", bool)


def test_title_model_runs_after_the_gate(tmp_path: Path) -> None:
    """Free the session gate while Claude Code makes the title, then confirm the title.

    Before, the handler waited up to 30 s for the title record, and the
    control service held the session gate for all that time.
    """
    model = claude_support.TitleModel(tmp_path)

    with ThreadPoolExecutor(max_workers=1) as pool:
        pool.submit(model.answer)
        outcome = model.service().auto_name_session(
            control_models.AutoNameSession(claude_support.SESSION_ID, domain_ids.RequestId("name-1")),
        )

    assert model.gate_was_free
    # The wait for the title record ran after the gate, and it saw the record.
    assert outcome.status == control_models.ControlAcknowledgement.ACKNOWLEDGED
    assert model.typed() == ["/rename"]
