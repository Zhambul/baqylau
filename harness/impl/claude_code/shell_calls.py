# Copyright (c) 2026 Zhambyl Yermagambet
"""Find the calls of captured programs in one shell command.

tree-sitter-bash parses the command; it does not run it. A call is a simple
command whose program, after its wrappers (call_nodes.py), is a captured
program. Its offset is the index of the first character of the simple
command, and the package that captures the program names the call by the same
index.

A call whose first argument is not a plain word, or is a skipped word, is not
wrapped, because its output can show secrets. A call with a here-document, or
in text that is not bash, is not wrapped either.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import tree_sitter_bash
from tree_sitter import Language, Node, Parser

from harness.impl.claude_code.call_nodes import char_index, command_nodes, node_text, program_name, program_parts

if TYPE_CHECKING:
    from harness.models.hooks import ShellCapture

PARSER = Parser(Language(tree_sitter_bash.language()))
FIRST_ARGUMENT = 1


@dataclass(frozen=True)
class CapturedCall:
    """One call to wrap: its offset, and the start and end of the statement that the wrap encloses."""

    offset: int
    start: int
    end: int


def captured_calls(command: str, captures: tuple[ShellCapture, ...]) -> tuple[CapturedCall, ...]:
    """Find the calls of the captured programs that can be wrapped.

    Returns:
        The calls, in the order of their offsets.

    """
    if not captures:
        return ()
    source = command.encode()
    nodes = command_nodes(PARSER.parse(source).root_node)
    found = filter(None, (_call(node, source, captures) for node in nodes))
    return tuple(sorted(found, key=lambda call: call.offset))


def _call(command: Node, source: bytes, captures: tuple[ShellCapture, ...]) -> CapturedCall | None:
    parts = program_parts(command)
    program = program_name(parts[0]) if parts else None
    capture = next((entry for entry in captures if entry.program == program), None)
    statement = _statement(command)
    if capture is None:
        return None
    if not (_wrappable(statement) and _allowed(parts, capture.skipped)):
        return None
    return CapturedCall(
        offset=char_index(source, command.start_byte), start=char_index(source, statement.start_byte),
        end=char_index(source, statement.end_byte),
    )


def _statement(command: Node) -> Node:
    parent = command.parent
    if parent is None or parent.type != "redirected_statement":
        return command
    return parent if parent.child_by_field_name("body") == command else command


def _wrappable(statement: Node) -> bool:
    here_documents = (child for child in statement.children if child.type == "heredoc_redirect")
    return not statement.has_error and next(here_documents, None) is None


def _allowed(parts: list[Node], skipped: frozenset[str]) -> bool:
    # Only a literal word is known before the shell runs; an expansion can name a skipped group.
    if len(parts) <= FIRST_ARGUMENT:
        return True
    argument = parts[FIRST_ARGUMENT]
    text = node_text(argument)
    return argument.type == "word" and not text.startswith("-") and text not in skipped
