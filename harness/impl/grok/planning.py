# Copyright (c) 2026 Zhambyl Yermagambet
"""Read task lists and control native Grok plans."""

from domain import event_work, ids, outcomes, work_state
from domain.content import TextContent
from domain.event_base import EventPayload
from harness.impl.grok import composer, records
from harness.models import controls
from harness.services.terminal_driver import TerminalDriver

ACK = controls.ControlAcknowledgement.ACKNOWLEDGED
REJECT = controls.ControlAcknowledgement.REJECTED
PLAN_WAIT = 15
APPROVE = "a"
CHOICES = (
    controls.PlanChoice(APPROVE, "Approve"),
    controls.PlanChoice("feedback", "Request changes", feedback=True),
)


def payloads(activity: records.Activity, actor_id: ids.ActorId) -> tuple[EventPayload, ...]:
    """Report only the plan or task list that Grok saved.

    Returns:
        The proposed plan or the ordered native task list.

    """
    if activity.hook_event_name != "PostToolUse" or not activity.tool_input:
        return ()
    response = activity.tool_response
    if not isinstance(response, records.ToolResult) or not response.success:
        return ()
    if activity.tool_name == "CreatePlan" and activity.tool_input.plan and activity.tool_use_id:
        plan = TextContent(activity.tool_input.plan)
        return (event_work.PlanProposed(ids.AttentionId(activity.tool_use_id), plan),)
    if activity.tool_name == "todo_write":
        return _tasks(response.success, actor_id)
    return ()


def _tasks(success: records.Success, actor_id: ids.ActorId) -> tuple[EventPayload, ...]:
    tasks: list[event_work.TaskChanged] = []
    for todo in success.todos:
        status = todo.status.removeprefix("TODO_STATUS_").lower()
        if status in work_state.TaskState:
            key = ids.TaskId(f"{actor_id}:{todo.id}")
            state = work_state.TaskState(status)
            tasks.append(event_work.TaskChanged(key, todo.content, None, state, actor_id))
    return (*tasks, _membership(actor_id, tasks))


def _membership(actor_id: ids.ActorId, tasks: list[event_work.TaskChanged]) -> event_work.TaskListChanged:
    members = tuple(task.task_id for task in tasks)
    return event_work.TaskListChanged(ids.TaskListId(actor_id), members)


def plan(request: controls.ControlRequest, control_context: controls.ControlContext) -> controls.ControlResult:
    """Check the pending plan and the current dialog before any key press.

    Returns:
        The available choices or a confirmed native decision.

    """
    pending = control_context.pending_attention
    window = control_context.terminal_window_id
    refused = controls.ControlResult(request.request_id, REJECT, "Grok has no matching plan")
    if not window:
        return refused
    # Grok has a fixed menu. A browser can read it while a decision is in progress.
    if isinstance(request, controls.ReadPlanChoices):
        return controls.PlanChoicesResult(request.request_id, ACK, choices=CHOICES)
    if (
        not isinstance(pending, event_work.PlanProposed)
        or not isinstance(request, controls.DecidePlan)
        or request.attention_id != pending.attention_id
    ):
        return refused
    driver = TerminalDriver(control_context.terminal)
    visible = composer.wait(
        lambda: "a:approve" in (driver.read_text(window) or ""), PLAN_WAIT,
    )
    if not visible:
        return refused
    return _decide(request, driver, window)


def _decide(
    decide_plan: controls.DecidePlan,
    terminal_driver: TerminalDriver,
    window_id: ids.WindowId,
) -> controls.ControlResult:
    decision = decide_plan.decision
    refused = controls.ControlResult(decide_plan.request_id, REJECT, "Grok did not accept the plan decision")
    if decision == "feedback" and decide_plan.feedback:
        state = outcomes.PlanState.CHANGES_REQUESTED
        sent = _feedback(terminal_driver, window_id, decide_plan.feedback)
    elif decision in {APPROVE, "dismiss"}:
        state = outcomes.PlanState.APPROVED if decision == APPROVE else outcomes.PlanState.REJECTED
        sent = terminal_driver.insert_text(window_id, APPROVE if decision == APPROVE else "q", paste=False)
    else:
        return refused
    closed = sent and composer.wait(lambda: _closed(terminal_driver, window_id))
    if not closed:
        return refused
    return controls.PlanDecisionResult(decide_plan.request_id, ACK, state=state, feedback=decide_plan.feedback)


def _closed(terminal_driver: TerminalDriver, window_id: ids.WindowId) -> bool:
    screen = terminal_driver.read_text(window_id)
    return bool(screen and "a:approve" not in screen)


def _feedback(terminal_driver: TerminalDriver, window_id: ids.WindowId, feedback: str) -> bool:
    if not terminal_driver.insert_text(window_id, "s", paste=False):
        return False
    if not composer.wait(lambda: composer.empty(terminal_driver.read_text(window_id))):
        return False
    return terminal_driver.paste_text(window_id, feedback)
