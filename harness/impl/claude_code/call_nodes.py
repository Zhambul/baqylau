# Copyright (c) 2026 Zhambyl Yermagambet
"""Read the program of one tree-sitter bash command node: its words after the wrappers, as the shell runs them."""

from __future__ import annotations

from enum import StrEnum
from pathlib import PurePosixPath
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator

    from tree_sitter import Node


class ProgramWrapper(StrEnum):
    """Name the programs that run the program after them, so that a call's program comes after them."""

    COMMAND = "command"
    ENV = "env"
    NOHUP = "nohup"
    TIME = "time"
    TIMEOUT = "timeout"


def command_nodes(root: Node) -> Iterator[Node]:
    """Give every simple command under a node, also in substitutions, loops, and functions.

    Yields:
        The command nodes.

    """
    pending = [root]
    while pending:
        node = pending.pop()
        if node.type == "command":
            yield node
        pending.extend(node.named_children)


def program_parts(command: Node) -> list[Node]:
    """Give the command's program and its arguments, after its wrappers and their options.

    Returns:
        The word nodes; none for a command that has no name.

    """
    name = command.child_by_field_name("name")
    parts = [] if name is None else [name, *command.children_by_field_name("argument")]
    while parts and program_name(parts[0]) in ProgramWrapper:
        wrapper, parts = program_name(parts[0]), parts[1:]
        while parts and _is_option(node_text(parts[0])):
            parts = parts[1:]
        if wrapper == ProgramWrapper.TIMEOUT and parts:
            # The first operand of timeout is its duration.
            parts = parts[1:]
    return parts


def program_name(node: Node) -> str:
    """Give the last part of a program word, such as `adapters` for `~/.local/bin/adapters`.

    Returns:
        The name.

    """
    return PurePosixPath(node_text(node)).name


def node_text(node: Node) -> str:
    """Give the source text of a node.

    Returns:
        The text.

    """
    return (node.text or b"").decode()


def char_index(source: bytes, byte_offset: int) -> int:
    """Give the character index of a byte offset of the UTF-8 source.

    Returns:
        The index.

    """
    return len(source[:byte_offset].decode())


def _is_option(word: str) -> bool:
    # A wrapper's options and environment assignments come before the program.
    return word.startswith("-") or "=" in word
