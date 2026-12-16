# Copyright (c) 2026 Zhambyl Yermagambet
"""A document that does not use an added optional field has the wire form of the earlier SDK.

A worker of the earlier SDK refuses unknown fields, so the host must not send
an added field that has no value.
"""

from baqylau_extension_api.core.shell import ShellOutputLocated
from baqylau_extension_api.manifest.captures import ShellCapture

from tests.extension_api import projection_samples

LOCATION = ShellOutputLocated(
    shell_id="shell/1", source_path="/work/output.log", chunk_source_type="output", delete_source=True,
    initial_size=0, initial_modified_at=0, wait_for_source_change=False, until="shell_finished",
)


def test_unused_added_fields_are_left_out() -> None:
    """A manifest with no capture and no feed count has neither key in its wire form."""
    encoded = projection_samples.manifest().model_dump_json()

    assert '"shell_captures"' not in encoded
    assert '"count"' not in encoded


def test_a_used_added_field_is_kept() -> None:
    """A manifest that captures a program keeps the capture in its wire form."""
    manifest = projection_samples.manifest()
    captures = (ShellCapture(program="adapters"),)
    contributions = manifest.contributions.model_copy(update={"shell_captures": captures})

    assert '"shell_captures"' in manifest.model_copy(update={"contributions": contributions}).model_dump_json()


def test_a_shell_location_has_no_call_offset() -> None:
    """The location of a shell's output has the wire form of the earlier SDK."""
    assert '"call_offset"' not in LOCATION.model_dump_json()
    assert '"call_offset":7' in LOCATION.model_copy(update={"call_offset": 7}).model_dump_json()
