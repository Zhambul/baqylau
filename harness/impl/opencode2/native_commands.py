# Copyright (c) 2026 Zhambyl Yermagambet
"""Submit one native slash command through the session composer.

The native commands are the same ones a person types. They are used in place
of the key bindings that reach the same commands, because a binding depends on
the leader key and on whatever the person has configured, while the command
name does not. The native list also holds `/models`, `/undo` and `/redo`; each
is named here when a control drives it.

The command goes in as a BRACKETED PASTE. The composer takes a paste as
content, never as keystrokes, so a command cannot be read as a key sequence.

The command goes only into a visible, EMPTY composer. The paste goes in at
the cursor, so a draft "Add a test" becomes "Add a test/compact", and the
native submit sends that text to the model as a prompt. A rewind puts the old
prompt back as a draft, so this case is frequent. The draft is not cleared,
because the person can still need it.

The command goes in only when OpenCode2 does not work. A command that comes
while it works is queued, and it runs only after the work. The turn of a
session ends before the work after it, such as the session title, and on a
busy computer that work took more than the 10 s that a control waits for its
command: "native compaction did not start".
"""

from harness.impl.opencode2 import native_screen
from harness.impl.opencode2.composer import OpenCodeComposer
from harness.models import controls
from harness.services.terminal_driver import TerminalDriver
from terminal.models.input import TextInputMode, TextSubmitRequest
from terminal.models.values import WindowId

COMPACT = "/compact"
VARIANTS = "/variants"
# The line below the composer shows this while OpenCode2 works.
WORKING_HINT = "esc interrupt"
IDLE_SECONDS = 15


def submit(control_context: controls.ControlContext, command: str) -> str | None:
    """Send one native slash command to the owned terminal.

    Returns:
        An error, or None when the terminal took the command.

    """
    window_id = control_context.terminal_window_id
    if window_id is None:
        return "session has no terminal"
    if not native_screen.wait_for(control_context, _idle, IDLE_SECONDS):
        return f"OpenCode2 still works, so {command} was not typed"
    refusal = composer_refusal(control_context, command)
    if refusal is not None:
        return refusal
    sent = control_context.terminal.input.submit_text(
        TextSubmitRequest(WindowId(str(window_id)), command, TextInputMode.PASTE),
    )
    if sent.succeeded:
        return None
    return sent.reason or f"native {command} was not submitted"


def composer_refusal(control_context: controls.ControlContext, typed: str) -> str | None:
    """Return why a control must not type into the composer now.

    The rule is the same for a native command and for other text that a
    control types, for example the discussion of a question.

    Returns:
        The reason, with `typed` as the name of the text, or None when the
        composer is visible and empty.

    """
    window_id = control_context.terminal_window_id
    state = None
    if window_id is not None:
        state = OpenCodeComposer().read(TerminalDriver(control_context.terminal), window_id)
    action = f"{typed} was not typed"
    if state is None:
        return f"the OpenCode2 composer is not visible, so {action}"
    if state.typed_text:
        return f"the OpenCode2 composer has a draft, so {action}. Send or clear the draft, then try again"
    return None


def _idle(screen: str) -> bool:
    return WORKING_HINT not in screen
