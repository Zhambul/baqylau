# Copyright (c) 2026 Zhambyl Yermagambet
"""Read a unified diff into the rows that the pane paints.

A removed SQL, Lua or Haskell comment line starts with `--- ` in the diff. The
parser read it as a file header, so the pane did not show it, and each removed
line after it had an old line number that was one too low.
"""

from __future__ import annotations

from tests import test_client_loading

REMOVED = "removed"
ADDED = "added"
CONTEXT = "context"
COMMENT_REMOVED = (
    "--- a/schema.sql\n"
    "+++ b/schema.sql\n"
    "@@ -1,4 +1,3 @@\n"
    " CREATE TABLE t (\n"
    "--- the old id column\n"
    "-  id INT,\n"
    "+  id BIGINT,\n"
    " );\n"
)
INCREMENT_ADDED = (
    "--- a/counter.c\n"
    "+++ b/counter.c\n"
    "@@ -1,1 +1,2 @@\n"
    " int count = 0;\n"
    "+++ count;\n"
)
TWO_FILES = (
    "--- a/one.txt\n"
    "+++ b/one.txt\n"
    "@@ -1 +1 @@\n"
    "-old\n"
    "+new\n"
    "--- a/two.txt\n"
    "+++ b/two.txt\n"
    "@@ -5,1 +5,1 @@\n"
    "-x\n"
    "+y\n"
)


def _rows(unified_diff: str) -> list[tuple[str, int | None, str]]:
    parse = test_client_loading.load_shared("_render_diff_parse")
    return [(row.kind, row.number, row.text) for row in parse._diff_rows(unified_diff)]  # noqa: SLF001 -- Read the parsed rows.


def test_removed_header_like_line() -> None:
    """A removed comment line is a removed row, and the next removed line has its own number."""
    assert _rows(COMMENT_REMOVED) == [
        (CONTEXT, 1, "CREATE TABLE t ("),
        (REMOVED, 2, "-- the old id column"),
        (REMOVED, 3, "  id INT,"),
        (ADDED, 2, "  id BIGINT,"),
        (CONTEXT, 3, ");"),
    ]


def test_added_header_like_line() -> None:
    """An added line that starts with `++ ` is an added row."""
    assert _rows(INCREMENT_ADDED) == [(CONTEXT, 1, "int count = 0;"), (ADDED, 2, "++ count;")]


def test_header_after_a_hunk_starts_a_file() -> None:
    """The headers of a second file are not rows."""
    assert _rows(TWO_FILES) == [
        (REMOVED, 1, "old"),
        (ADDED, 1, "new"),
        ("sep", None, "⋮"),
        (REMOVED, 5, "x"),
        (ADDED, 5, "y"),
    ]
