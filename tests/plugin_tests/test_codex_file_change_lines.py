# Copyright (c) 2026 Zhambyl Yermagambet
"""Count the changed lines of a Codex file change from its unified diff.

A removed SQL, Lua or Haskell comment line starts with `--- ` in the diff. The
count read it as a file header, so the file showed one removed line less.
"""

from harness.impl.codex.canonical import event_file_changes, record_file_items

COMMENT_REMOVED = (
    "@@ -1,4 +1,4 @@\n CREATE TABLE t (\n--- the old id column\n-  id INT,\n+++ count;\n+  id BIGINT,\n );\n"
)
WITH_HEADERS = "--- a/schema.sql\n+++ b/schema.sql\n@@ -1 +1 @@\n-old\n+new\n"


def _lines(unified_diff: str) -> tuple[int, int]:
    file_change_item = record_file_items.FileChangeItem.model_validate({
        "type": "FileChange",
        "status": "completed",
        "changes": {"schema.sql": {"type": "update", "unified_diff": unified_diff}},
    })
    patch_file = event_file_changes.file_change(file_change_item).files[0]
    return patch_file.added, patch_file.removed


def test_header_like_changed_lines_count() -> None:
    """A removed `--- ` line and an added `+++ ` line inside a hunk are changed lines."""
    assert _lines(COMMENT_REMOVED) == (2, 2)


def test_file_headers_do_not_count() -> None:
    """The file headers before the hunk are not changed lines."""
    assert _lines(WITH_HEADERS) == (1, 1)
