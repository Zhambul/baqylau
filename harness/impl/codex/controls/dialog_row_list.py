# Copyright (c) 2026 Zhambyl Yermagambet
"""Find the rows of the Codex dialog list that has the cursor."""

from harness.impl.codex.controls.dialog_models import OptionRow


def cursor_list(option_rows: list[OptionRow]) -> list[OptionRow]:
    """Return the rows around the last cursor row whose numbers go up by one.

    Returns:
        The rows of the list that has the cursor, or of the last list.

    """
    cursor = _cursor_index(option_rows)
    return option_rows[_list_start(option_rows, cursor) : _list_end(option_rows, cursor) + 1]


def _cursor_index(option_rows: list[OptionRow]) -> int:
    cursor_indexes = [index for index, option_row in enumerate(option_rows) if option_row.cursor]
    return cursor_indexes[-1] if cursor_indexes else len(option_rows) - 1


def _list_start(option_rows: list[OptionRow], index: int) -> int:
    while index > 0 and _next_number_follows(option_rows, index - 1):
        index -= 1
    return index


def _list_end(option_rows: list[OptionRow], index: int) -> int:
    while index + 1 < len(option_rows) and _next_number_follows(option_rows, index):
        index += 1
    return index


def _next_number_follows(option_rows: list[OptionRow], index: int) -> bool:
    number = int(option_rows[index].num)
    return int(option_rows[index + 1].num) == number + 1
