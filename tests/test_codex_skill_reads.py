# Copyright (c) 2026 Zhambyl Yermagambet
"""Find a direct read of a Codex skill file in each shell spelling of its path."""

import pytest

from harness.impl.codex.canonical.translator_tool_paths import read_skill_name

SKILL = "my-skill"


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("cat ~/.agents/skills/my-skill/SKILL.md", SKILL),
        ("cat '/x/.agents/skills/my-skill/SKILL.md'", SKILL),
        ('cat "/x/.agents/skills/my-skill/SK"IL\'L\'.md', SKILL),
        (r"cat /x/.agents/skills/my-skill/SKILL\.md", SKILL),
        ("c'at' /x/.agents/skills/my-skill/SKILL.md/.", SKILL),
        ("cat /x/.agents/skills/my-skill/SKILL.mdx", None),
        ("cat /x/.agents/skills/my-skill/README.md", None),
        ("cat '/x/.agents/skills/my-skill/SKILL.md", None),
        ("sed -n 1p /x/.agents/skills/my-skill/SKILL.md", None),
    ],
)
def test_a_quoted_skill_path_is_a_skill_read(command: str, expected: str | None) -> None:
    """Give the skill name after the shell takes out quotes and backslashes, and no name for another command."""
    assert read_skill_name(command) == expected
