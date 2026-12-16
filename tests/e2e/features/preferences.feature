Feature: browser-owned preferences round trip through the application

  Scenario Outline: new-session form state returns the last saved values
    When I save new-session choices for <harness> model <model> and low effort
    And I save new-session draft 'continue the E2E work'
    Then global new-session choices are <harness> model <model> and low effort
    And global new-session draft is 'continue the E2E work'

    Examples:
      | harness     | model                           |
      | grok | muse-ember-1.1 |
      | codex       | gpt-5.6-luna                    |
      | claude_code | haiku                           |
      | opencode2   | opencode-go/deepseek-v4.1-flash |

  Scenario Outline: session display and composer state return the last saved values
    Given session configuration "primary" uses <harness> with model <model> and low effort
    When I launch session "primary" and assign work "prepare preferences" to the subagent with prompt
      """
      Reply with the exact marker PREFERENCES_PREPARED and no other text.
      """
    Then work "prepare preferences" completes
    And work "prepare preferences" has worker type subagent
    And work "prepare preferences" releases the lead
    When I assign work "open preferences" in session "primary" to the lead with prompt
      """
      Reply only with the word ready.
      """
    Then work "open preferences" completes
    And work "open preferences" has worker type lead
    And view mode for session "primary" is focus
    When I save composer draft 'unsent detail' for session "primary"
    And I set view mode standard for session "primary"
    And I mute notifications for session "primary"
    Then composer draft for session "primary" is 'unsent detail'
    And view mode for session "primary" is standard
    And notifications for session "primary" are muted

    Examples:
      | harness     | model                           |
      | grok | muse-ember-1.1 |
      | codex       | gpt-5.6-luna                    |
      | claude_code | haiku                           |
      | opencode2   | opencode-go/deepseek-v4.1-flash |
