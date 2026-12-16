Feature: web activity stays on the work that requested it

  Scenario Outline: tool discovery keeps the loaded tools in the result
    # Harness limit: claude_code only. Only Claude Code exposes the ToolSearch tool.
    Given session configuration "primary" uses <harness> with model <model> and low effort
    When I launch session "primary" and assign work "tool discovery" to the lead with prompt
      """
      Your first tool call must be ToolSearch with the exact query
      select:Monitor,TaskStop and max_results 2. After it returns, reply with
      the exact marker TOOL_DISCOVERY_DONE and no other text.
      """
    Then work "tool discovery" completes
    And work "tool discovery" has final answer 'TOOL_DISCOVERY_DONE'
    When I name the search in work "tool discovery" with query containing 'select:Monitor,TaskStop' "tool search"
    Then search "tool search" has result containing '→ loaded tool: Monitor'
    And search "tool search" has result containing '→ loaded tool: TaskStop'

    Examples:
      | harness     | model |
      | claude_code | haiku |

  Scenario Outline: a real web search belongs to one worker
    Given session configuration "primary" uses <harness> with model <model> and low effort
    When I launch session "primary" and assign work "search example" to the <worker> with prompt
      """
      Use the web search tool. Search with the exact query
      "IANA Example Domain reserved". Use the search result. When the work is
      complete, reply with the exact marker WEB_SEARCH_DONE and no other text.
      """
    Then work "search example" completes
    And work "search example" has worker type <worker>
    And work "search example" has final answer containing 'WEB_SEARCH_DONE'
    When I name the search in work "search example" with query containing 'IANA Example Domain reserved' "example search"
    Then search "example search" has state succeeded
    # A source address of the result, not a word of the query. The search
    # engines change the pages that they give: since 2026-10-24 OpenCode2 gives
    # IANA pages with no "Example Domain" text, and Claude Code can give no
    # IANA page.
    And search "example search" has result containing 'https://'

    Examples:
      | harness     | model                           | worker   |
      | grok | muse-ember-1.1 | lead |
      | codex       | gpt-5.6-luna                    | lead     |
      | codex       | gpt-5.6-luna                    | subagent |
      | claude_code | haiku                           | lead     |
      | opencode2   | opencode-go/deepseek-v4.1-flash | lead     |
      | claude_code | haiku                           | subagent |
      | opencode2   | opencode-go/deepseek-v4.1-flash | subagent |

  Scenario Outline: a real page fetch belongs to one worker
    Given session configuration "primary" uses <harness> with model <model> and low effort
    When I launch session "primary" and assign work "fetch example" to the <worker> with prompt
      """
      Use the web page fetch tool. Fetch the exact URL
      https://example.com without a web search. Make sure that the result of
      the tool shows the text of the page, and read that text. When the work is
      complete, reply with the exact marker EXAMPLE_PAGE_READ and no other text.
      """
    Then work "fetch example" completes
    And work "fetch example" has worker type <worker>
    And work "fetch example" has final answer 'EXAMPLE_PAGE_READ'
    When I name the web fetch in work "fetch example" for URL 'https://example.com' "example page"
    Then web fetch "example page" has state succeeded
    # Since 2026-10 the "Example Domain" heading is only in the HTML title, and
    # OpenCode2 returns the body text only. Claude Code returns a summary of the
    # body, so the check uses one word that the body and each summary keep.
    And web fetch "example page" has result containing 'documentation'

    Examples:
      | harness     | model                           | worker   |
      | grok | muse-ember-1.1 | lead |
      | codex       | gpt-5.6-luna                    | lead     |
      | codex       | gpt-5.6-luna                    | subagent |
      | claude_code | haiku                           | lead     |
      | opencode2   | opencode-go/deepseek-v4.1-flash | lead     |
      | claude_code | haiku                           | subagent |
      | opencode2   | opencode-go/deepseek-v4.1-flash | subagent |
