Feature: shell work reaches the session feed

  Scenario Outline: a command the model runs becomes a shell block
    Given session configuration "primary" uses <harness> with model <model> and <effort> effort
    When I launch session "primary" and assign work "run hello" to the <worker> with prompt
      """
      Use the shell execution tool exactly once. Run the exact command
      `echo hello world`. Wait for the tool result. Then, reply with exactly
      these four lowercase letters and no other text: done
      """
    Then work "run hello" completes
    And work "run hello" has worker type <worker>
    When I name the only shell command in work "run hello" containing 'echo hello world' "hello command"
    Then command "hello command" has state succeeded
    And command "hello command" has output containing 'hello world'
    And session "primary" has at least 1 shell command
    And work "run hello" has final answer 'done'

    Examples:
      | harness     | model                           | effort | worker   |
      | grok | muse-ember-1.1 | low | lead |
      | codex       | gpt-5.6-luna                    | low    | lead     |
      | codex       | gpt-5.6-luna                    | low    | subagent |
      | claude_code | haiku                           | low    | lead     |
      | opencode2   | opencode-go/deepseek-v4.1-flash | low    | lead     |
      | claude_code | haiku                           | low    | subagent |
      | opencode2   | opencode-go/deepseek-v4.1-flash | low    | subagent |

  Scenario Outline: a command after an advisor call becomes a shell block
    # Harness limit: claude_code only. Only Claude Code has the advisor tool, and haiku cannot use it.
    # The advisor call and the command are in one model reply, so a refused advisor record loses the command too.
    Given session configuration "primary" uses <harness> with model <model> and low effort
    When I launch session "primary" and assign work "advised command" to the lead with prompt
      """
      Call the advisor tool once before you do anything else. Then use the
      shell execution tool exactly once. Run the exact command `echo advised`.
      Wait for the tool result. Then reply with exactly this text and no
      other text: ADVISED_DONE
      """
    Then work "advised command" completes
    When I name the only shell command in work "advised command" containing 'echo advised' "advised command"
    Then command "advised command" has state succeeded
    And work "advised command" has final answer 'ADVISED_DONE'
    And the lead of session "primary" has the token usage of its Claude Code transcript

    Examples:
      | harness     | model  |
      | claude_code | sonnet |

  Scenario Outline: input continues the same interactive command
    # Harness limit: codex only. Only Codex exposes native input for a yielded command.
    Given session configuration "primary" uses <harness> with model <model> and low effort
    When I launch session "primary" and assign work "answer interactive command" to the <worker> with prompt
      """
      Start the shell command below with a 250 ms yield time so it waits for
      input:

      python3 -c 'value=input(); print("received:" + value)'

      After the command yields a running process, use the process input tool on
      that same process. Send interactive-marker-417 followed by a newline.
      Wait for the process to finish. Then reply with the exact marker
      INTERACTIVE_DONE and no other text.
      """
    Then work "answer interactive command" completes
    And work "answer interactive command" has worker type <worker>
    When I name the successful shell command in work "answer interactive command" containing 'value=input' "interactive command"
    Then command "interactive command" has output containing 'received:interactive-marker-417'
    And command "interactive command" has state succeeded
    And command "interactive command" has exit code 0
    And work "answer interactive command" has final answer 'INTERACTIVE_DONE'

    Examples:
      | harness | model        | worker   |
      | codex   | gpt-5.6-luna | lead     |
      | codex   | gpt-5.6-luna | subagent |
