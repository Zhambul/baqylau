Feature: a lead is released by a background subagent

  Scenario Outline: the work a background subagent does is attributed to that subagent
    Given session configuration "primary" uses <harness> with model <model> and low effort
    When I launch session "primary" and assign work "ticker work" to the background subagent with prompt
      """
      Run the shell command `echo from-the-subagent` and then reply only with
      the word gathered.
      """
    Then work "ticker work" completes
    And work "ticker work" has worker type subagent
    When I name the only shell command in work "ticker work" containing 'echo from-the-subagent' "ticker command"
    Then subagent work "ticker work" has assignment state succeeded
    And subagent work "ticker work" has assignment result containing 'gathered'
    And work "ticker work" releases the lead
    And command "ticker command" has state succeeded
    And command "ticker command" has output containing 'from-the-subagent'
    And the lead actor in session "primary" has no command containing 'echo from-the-subagent'
    When I assign work "confirm delegation" in session "primary" to the lead with prompt
      """
      The assigned subagent completed. Reply only with the word delegated.
      """
    Then work "confirm delegation" completes
    And work "confirm delegation" has worker type lead
    And work "confirm delegation" has final answer 'delegated'

    Examples:
      | harness     | model                           |
      | codex       | gpt-5.6-luna                    |
      | claude_code | haiku                           |
      | opencode2   | opencode-go/deepseek-v4.1-flash |

  Scenario Outline: a lead is free while a background subagent runs
    Given session configuration "primary" uses <harness> with model <model> and low effort
    When I launch session "primary" and assign work "color work" to the background subagent with prompt
      """
      Run the exact foreground shell command `sleep 20`. After it finishes,
      reply only with COLOR_WORK_DONE.
      """
    Then subagent work "color work" is running while its lead has status awaiting_background
    And work "color work" completes
    And work "color work" has final answer 'COLOR_WORK_DONE'
    And work "color work" releases the lead

    Examples:
      | harness     | model                           |
      | codex       | gpt-5.6-luna                    |
      | claude_code | haiku                           |
      | opencode2   | opencode-go/deepseek-v4.1-flash |

  Scenario Outline: a lead waits in the background for a subagent that it resumed
    # Harness limit: claude_code only. The scenario resumes a finished subagent with the SendMessage tool of Claude Code.
    Given session configuration "primary" uses <harness> with model <model> and low effort
    When I launch session "primary" and assign work "first pass" to the background subagent with prompt
      """
      Reply only with FIRST_PASS_DONE.
      """
    Then work "first pass" completes
    And work "first pass" has final answer 'FIRST_PASS_DONE'
    And work "first pass" releases the lead
    When I resume the worker of work "first pass" in session "primary" as work "second pass" with prompt
      """
      Run the exact foreground shell command `sleep 20`. After it finishes,
      reply only with SECOND_PASS_DONE.
      """
    Then subagent work "second pass" is running while its lead has status awaiting_background
    And work "second pass" completes
    And work "second pass" has final answer 'SECOND_PASS_DONE'
    And work "second pass" releases the lead

    Examples:
      | harness     | model |
      | claude_code | haiku |
