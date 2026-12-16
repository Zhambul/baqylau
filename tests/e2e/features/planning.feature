Feature: planning tools update the session goal and tasks

  Scenario Outline: a subagent owns the task that it records
    # Harness limit: codex, grok only. Claude Code subagents do not receive task tools.
    Given session configuration "primary" uses <harness> with model <model> and low effort
    When I launch session "primary" and assign work "record child task" to the subagent with prompt
      """
      <task_instruction> Create exactly one task with subject "Child sample".
      Mark it completed. Do not inspect files. Reply only with the word done.
      """
    Then work "record child task" completes
    And work "record child task" has worker type subagent
    When I name the task in session "primary" with subject 'Child sample' "child task"
    Then session "primary" has exactly 1 tasks
    And task "child task" has state completed
    And task "child task" belongs to worker of work "record child task"
    And work "record child task" has final answer 'done'

    Examples:
      | harness | model        | task_instruction                                         |
      | grok | muse-ember-1.1 | Use todo_write to create and update the task list. |
      | codex   | gpt-5.6-luna | Use update_plan with the exact step text "Child sample". |

  Scenario Outline: a task keeps its native description where supported
    # Harness limit: claude_code only. Codex plan steps do not have descriptions.
    # Claude Code clears a task list 5 s after all its tasks are completed, so
    # a second task stays pending and keeps the list.
    Given session configuration "primary" uses <harness> with model <model> and low effort
    When I launch session "primary" and assign work "describe task" to the lead with prompt
      """
      Use TaskCreate to create exactly two tasks: one with subject "Described
      sample" and description "Recorded by the child", and one with subject
      "Open sample". Use TaskUpdate to mark only "Described sample" completed.
      Keep "Open sample" pending. Do not inspect files. Reply only with the
      word done.
      """
    Then work "describe task" completes
    And work "describe task" has worker type lead
    When I name the task in session "primary" with subject 'Described sample' "described task"
    Then task "described task" has state completed
    And task "described task" has description 'Recorded by the child'
    And task "described task" belongs to worker of work "describe task"

    Examples:
      | harness     | model |
      | claude_code | haiku |

  Scenario Outline: task tools update shared session state
    # Harness limit: codex, claude_code, grok only. OpenCode2 0.0.0-beta-19242 has no native task-list tools.
    # Claude Code clears a task list 5 s after all its tasks are completed, so
    # a third task stays pending and keeps the list.
    Given session configuration "primary" uses <harness> with model <model> and low effort
    When I launch session "primary" and assign work "prepare tasks" to the subagent with prompt
      """
      Read these task subjects: "Inspect the sample" and "Finish the sample".
      Do not use tools. Reply only with the word prepared.
      """
    Then work "prepare tasks" completes
    And work "prepare tasks" has worker type subagent
    And work "prepare tasks" has final answer 'prepared'
    And work "prepare tasks" releases the lead
    When I assign work "record tasks" in session "primary" to the lead with prompt
      """
      <task_instruction> Create exactly three tasks with subjects "Inspect the
      sample", "Finish the sample" and "Keep the sample open". Mark the first
      two tasks completed. Keep "Keep the sample open" pending. Do not inspect
      files. Reply only with the word done.
      """
    Then work "record tasks" completes
    And work "record tasks" has worker type lead
    When I name the task in session "primary" with subject 'Inspect the sample' "inspection"
    And I name the task in session "primary" with subject 'Finish the sample' "completion"
    And I name the task in session "primary" with subject 'Keep the sample open' "open task"
    Then session "primary" has exactly 3 tasks
    And task "inspection" has state completed
    And task "completion" has state completed
    And task "open task" has state pending
    And work "record tasks" has final answer 'done'

    Examples:
      | harness     | model        | task_instruction                                              |
      | grok | muse-ember-1.1 | Use todo_write to create and update the task list. |
      | codex       | gpt-5.6-luna | Use update_plan for all task creation and state changes.      |
      | claude_code | haiku        | Use TaskCreate for creation and TaskUpdate for state changes. |

  Scenario Outline: a completed task card can be hidden
    # Harness limit: codex, grok only. Claude Code clears a completed task list 5 s after its last task.
    Given session configuration "primary" uses <harness> with model <model> and low effort
    When I launch session "primary" and assign work "record tasks" to the lead with prompt
      """
      <task_instruction> Create exactly two tasks with subjects "Inspect the
      sample" and "Finish the sample". Mark both tasks completed. Do not inspect
      files. Reply only with the word done.
      """
    Then work "record tasks" completes
    When I name the task in session "primary" with subject 'Inspect the sample' "inspection"
    And I name the task in session "primary" with subject 'Finish the sample' "completion"
    Then session "primary" has exactly 2 tasks
    And task "inspection" has state completed
    And task "completion" has state completed
    When I hide tasks for session "primary"
    Then tasks for session "primary" are hidden

    Examples:
      | harness | model        | task_instruction                                         |
      | grok | muse-ember-1.1 | Use todo_write to create and update the task list. |
      | codex   | gpt-5.6-luna | Use update_plan for all task creation and state changes. |

  Scenario Outline: one task advances through each task state
    # Harness limit: codex, claude_code, grok only. OpenCode2 0.0.0-beta-19242 has no native task-list tools.
    # Claude Code clears a task list 5 s after all its tasks are completed, so
    # its example adds a second task that stays pending and keeps the list.
    Given session configuration "primary" uses <harness> with model <model> and low effort
    When I launch session "primary" and assign work "create tracked task" to the lead with prompt
      """
      <create_instruction> Keep the task pending. Do not inspect files. Reply
      only with TASK_PENDING.
      """
    Then work "create tracked task" completes
    When I name the task in session "primary" with subject 'Tracked state sample' "tracked task"
    Then task "tracked task" has state pending
    When I assign work "start tracked task" in session "primary" to the lead with prompt
      """
      <start_instruction> Do not complete the task. Do not inspect files. Reply
      only with TASK_ACTIVE.
      """
    Then work "start tracked task" completes
    And task "tracked task" has state in_progress
    When I assign work "complete tracked task" in session "primary" to the lead with prompt
      """
      <complete_instruction> Do not inspect files. Reply only with TASK_COMPLETED.
      """
    Then work "complete tracked task" completes
    And task "tracked task" has state completed

    Examples:
      | harness     | model        | create_instruction                                                                  | start_instruction                                                                                               | complete_instruction                                                                                          |
      | grok | muse-ember-1.1 | Use todo_write for one task named "Tracked state sample" with id sample. | Set sample to in_progress using todo_write. | Set sample to completed using todo_write. |
      | codex       | gpt-5.6-luna | Use update_plan exactly once with one step named "Tracked state sample".            | Use update_plan exactly once. Keep the one step named "Tracked state sample" and set its status to in_progress. | Use update_plan exactly once. Keep the one step named "Tracked state sample" and set its status to completed. |
      | claude_code | haiku        | Use TaskCreate exactly twice: first with subject "Tracked state sample" and no description, then with subject "Open state sample" and no description. | Use TaskList to find "Tracked state sample", then use TaskUpdate exactly once to set its status to in_progress. | Use TaskList to find "Tracked state sample", then use TaskUpdate exactly once to set its status to completed. |

  Scenario Outline: goal tools update shared session state
    # Harness limit: codex only. Claude Code does not expose goal tools.
    Given session configuration "primary" uses <harness> with model <model> and low effort
    When I launch session "primary" as turn "record goal" with prompt
      """
      Use create_goal exactly once with objective "Complete the E2E planning sample".
      Then, use update_goal to mark the goal complete. Do not inspect files.
      Reply only with the word done.
      """
    Then turn "record goal" completes
    And session "primary" has goal 'Complete the E2E planning sample'
    And the goal in session "primary" is complete
    And turn "record goal" has final answer 'done'

    Examples:
      | harness | model        |
      | codex   | gpt-5.6-luna |

  Scenario Outline: a native goal command sets the session goal
    # Harness limit: codex only. The /goal command is a Codex TUI command that confirms with a goal event and no prompt echo.
    Given session configuration "primary" uses <harness> with model <model> and low effort
    When I launch session "primary" as turn "goal ready" with prompt
      """
      Do not use tools. Reply only with GOAL_READY.
      """
    Then turn "goal ready" completes
    And turn "goal ready" has final answer 'GOAL_READY'
    When I send native command '/goal Reply only with NATIVE_GOAL_DONE and use no tools' to session "primary" as control "native goal"
    Then control "native goal" response is accepted
    And control "native goal" reports sent delivery
    And session "primary" has goal 'Reply only with NATIVE_GOAL_DONE and use no tools'

    Examples:
      | harness | model        |
      | codex   | gpt-5.6-luna |

  Scenario Outline: a dashboard choice approves a harness plan
    # Harness limit: codex, claude_code, grok only. OpenCode2 has no plan decision control.
    Given session configuration "primary" uses <harness> with model <model> and low effort
    When I launch session "primary" as turn "ready" with prompt
      """
      Do not use tools. Reply only with the word ready.
      """
    Then turn "ready" completes
    And turn "ready" has final answer 'ready'
    When I start plan work "propose plan" in session "primary" with prompt
      """
      Make a plan that contains the exact marker E2E-PLAN-MARKER-731. The only
      implementation step in the plan must be to reply with the exact word
      approved. The plan must not change files or run commands. Wait for the
      person to decide. After approval, implement that one step without tools.
      """
    And I name the pending plan in turn "propose plan" containing 'E2E-PLAN-MARKER-731' "safe plan"
    Then plan "safe plan" contains 'E2E-PLAN-MARKER-731'
    When I read choices for plan "safe plan" as control "plan choices"
    Then control "plan choices" response is accepted
    And control "plan choices" outcome is acknowledged
    And control "plan choices" offers an approval plan option
    When I approve plan "safe plan" from control "plan choices" as control "approve plan"
    Then control "approve plan" response is accepted
    And control "approve plan" outcome is acknowledged
    And plan "safe plan" has state approved
    And plan "safe plan" is followed by final answer 'approved' after control "approve plan"

    Examples:
      | harness     | model        |
      | grok | muse-ember-1.1 |
      | codex       | gpt-5.6-luna |
      | claude_code | haiku        |

  Scenario Outline: dismissing a plan keeps the session usable
    # Harness limit: codex, claude_code, grok only. OpenCode2 has no plan decision control.
    Given session configuration "primary" uses <harness> with model <model> and low effort
    When I launch session "primary" as turn "ready" with prompt
      """
      Do not use tools. Reply only with the word ready.
      """
    Then turn "ready" completes
    When I start plan work "propose plan" in session "primary" with prompt
      """
      Make a plan that contains the exact marker E2E-DISMISS-PLAN-731. The plan
      must not change files or run commands. Wait for the person to decide.
      """
    And I name the pending plan in turn "propose plan" containing 'E2E-DISMISS-PLAN-731' "dismissed plan"
    When I dismiss plan "dismissed plan" as control "dismiss plan"
    Then control "dismiss plan" response is accepted
    And control "dismiss plan" outcome is acknowledged
    # Claude rejects the plan. Codex stays in plan mode and waits for changes.
    And plan "dismissed plan" has state <dismissed state>
    When I send prompt to session "primary" as turn "continue after dismiss"
      """
      Do not use tools. Reply only with the word continued.
      """
    Then turn "continue after dismiss" completes
    And turn "continue after dismiss" has final answer 'continued'
    And plan "dismissed plan" has state <dismissed state>
    And plan "dismissed plan" has one resolution

    Examples:
      | harness     | model        | dismissed state   |
      | grok | muse-ember-1.1 | rejected |
      | codex       | gpt-5.6-luna | changes_requested |
      | claude_code | haiku        | rejected          |

  Scenario Outline: plan feedback records the requested change
    # Harness limit: claude_code, grok only. Codex does not accept text feedback for a plan decision.
    Given session configuration "primary" uses <harness> with model <model> and low effort
    When I launch session "primary" as turn "ready" with prompt
      """
      Do not use tools. Reply only with the word ready.
      """
    Then turn "ready" completes
    When I start plan work "propose plan" in session "primary" with prompt
      """
      Make a plan that contains the exact marker E2E-FEEDBACK-PLAN-731. The plan
      must not change files or run commands. Wait for the person to decide.
      """
    And I name the pending plan in turn "propose plan" containing 'E2E-FEEDBACK-PLAN-731' "changeable plan"
    When I request plan changes 'start with the tests' for plan "changeable plan" as control "change plan"
    Then control "change plan" response is accepted
    And control "change plan" outcome is acknowledged
    And plan "changeable plan" has state changes_requested
    And plan "changeable plan" has feedback 'start with the tests'

    Examples:
      | harness     | model |
      | grok | muse-ember-1.1 |
      | claude_code | haiku |
