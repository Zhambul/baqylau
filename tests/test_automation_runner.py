# Copyright (c) 2026 Zhambyl Yermagambet
"""Tests for the steps of the automation runner."""

from __future__ import annotations

from dataclasses import dataclass, field

from dashboard import automation_messages as messages
from dashboard.automation_launch import LaunchAnswer
from dashboard.automation_models import Automation, AutomationRun, AutomationState, AutomationStates
from dashboard.automation_runner import AutomationServices, advance, finish
from domain.ids import HarnessName, WindowId

NAME = "update"
EVERY = 60
TIMEOUT = 600
WINDOW = WindowId("w:1")
OLD = "2.1.318"
NEW = "2.1.319"
NEWER = "2.1.320"
AUTOMATION = Automation(
    name=NAME,
    check="true",
    every=EVERY,
    directory="~",
    prompt="/update $previous $current",
    harness=HarnessName("test-harness"),
    timeout=TIMEOUT,
)
COMMAND = "/bin/automations"
FINISH_INSTRUCTION = f'{COMMAND} finish {NAME} "<result>"'
STARTED = LaunchAnswer(status="started", window_id=WINDOW)
REFUSED = LaunchAnswer(status="rejected", reason="no terminal")
START_TIME = 1000.0
HALF_HOUR = 1800


@dataclass
class _Effects:
    outputs: list[str | None]
    answers: list[LaunchAnswer] = field(default_factory=list)
    prompts: list[str] = field(default_factory=list)
    messages: list[str] = field(default_factory=list)
    clock: float = START_TIME

    def steps(self, state: AutomationState, count: int, seconds: float = EVERY) -> None:
        for _ in range(count):
            self.clock += seconds
            advance(AUTOMATION, state, self.services())

    def services(self) -> AutomationServices:
        return AutomationServices(
            check=self._check,
            launch=self._launch,
            notify=self.messages.append,
            now=self._now,
            command=COMMAND,
        )

    def _check(self, automation: Automation) -> str | None:
        assert automation is AUTOMATION
        return self.outputs.pop(0)

    def _launch(self, automation: Automation, prompt: str) -> LaunchAnswer:
        assert automation is AUTOMATION
        self.prompts.append(prompt)
        return self.answers.pop(0)

    def _now(self) -> float:
        return self.clock


def test_the_first_check_only_sets_the_start() -> None:
    """Verify that the first output starts no session, and that a check waits for its interval."""
    effects = _Effects([OLD, OLD, NEW])
    state = AutomationState()

    effects.steps(state, 2)
    effects.steps(state, 1, seconds=10)

    assert not effects.prompts
    assert not effects.messages
    assert state.output == OLD
    assert effects.outputs == [NEW]


def test_a_new_output_starts_one_session() -> None:
    """Verify that a changed output starts one session, and that an open run stops the checks."""
    effects = _Effects([OLD, NEW, NEWER], [STARTED])
    state = AutomationState()

    effects.steps(state, 3)

    assert effects.prompts == [messages.prompt(AUTOMATION, OLD, NEW, COMMAND)]
    assert effects.prompts[0].startswith(f"/update {OLD} {NEW}\n")
    assert FINISH_INSTRUCTION in effects.prompts[0]
    assert state.output == NEW and effects.outputs == [NEWER]
    assert state.run == AutomationRun(window_id=WINDOW, started_at=effects.clock - EVERY)


def test_a_refused_launch_sends_one_message() -> None:
    """Verify that the runner tries a refused launch again, and reports it one time."""
    effects = _Effects([OLD, NEW, NEW, NEW], [REFUSED, REFUSED, STARTED])
    state = AutomationState()

    effects.steps(state, 4)

    assert not effects.answers
    assert effects.messages == [
        messages.refused(AUTOMATION, NEW, "no terminal"),
        messages.started(AUTOMATION, OLD, NEW, WINDOW),
    ]
    assert f"did not start for {NEW}. Reason: no terminal" in effects.messages[0]
    assert state.output == NEW and state.refused_output is None


def test_a_late_run_gets_one_warning() -> None:
    """Verify that a run with no end report gets one warning with the command that ends it."""
    effects = _Effects([OLD, NEW], [STARTED])
    state = AutomationState()
    effects.steps(state, 2)

    effects.steps(state, 1, seconds=TIMEOUT - 1)
    effects.steps(state, 1, seconds=1)
    effects.steps(state, 1, seconds=TIMEOUT)

    assert effects.messages[1:] == [messages.late(AUTOMATION, WINDOW, COMMAND)]
    assert "no end report in 10 minutes" in effects.messages[1]
    assert FINISH_INSTRUCTION in effects.messages[1]


def test_finish_ends_the_run() -> None:
    """Verify that the finish command ends the run and reports its duration."""
    effects = _Effects([])
    effects.clock = START_TIME + HALF_HOUR
    run = AutomationRun(window_id=WINDOW, started_at=START_TIME)
    states = AutomationStates(automations={NAME: AutomationState(output=NEW, run=run)})

    finish(NAME, "fixed and deployed", states, effects.services())
    finish("other", "nothing to do", states, effects.services())

    assert states.automations[NAME].run is None
    assert effects.messages == [
        "Automation update ended after 30 minutes: fixed and deployed",
        "Automation other ended: nothing to do",
    ]
