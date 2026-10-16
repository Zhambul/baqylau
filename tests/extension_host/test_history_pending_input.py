# Copyright (c) 2026 Zhambyl Yermagambet
"""Find the pending input of one session with the session index, with the same result as before.

The check used one OR of the core session and the scope's session. SQLite read
the full raw table for it, at the start of each reprocess and switch.
"""

from dataclasses import replace
from pathlib import Path

import pytest

from domain.ids import SessionId
from repository.impl.sqlite import history_checks
from repository.impl.sqlite.raw_events import SqliteRawEventRepository
from tests import sqlite_test_fixtures as native
from tests.extension_api import samples
from tests.extension_host import observation_fixture as fixtures

# The check before the session index form, as the reference for the result.
FULL_READ_SQL = (
    "SELECT 1 FROM pending_raw_events AS pending JOIN raw_events AS raw ON raw.id=pending.raw_event_row_id "
    "WHERE raw.session_id=? OR json_extract(raw.scope, '$.session_id')=? LIMIT 1"
)
CORE_SESSION = str(native.SESSION)
OTHER_SESSION = "session-other"


@pytest.mark.parametrize("session_id", [CORE_SESSION, samples.SESSION.session_id, OTHER_SESSION, "session-none"])
def test_pending_check_keeps_its_result(tmp_path: Path, session_id: str) -> None:
    """Core input, session-scoped extension input, and the input of another session give the old answers."""
    case = fixtures.installed(tmp_path)
    other = replace(native.a_raw_event("raw-other", "9"), session_id=SessionId(OTHER_SESSION))
    SqliteRawEventRepository(case.store.database).record((native.a_raw_event(), other))
    fixtures.append_in_scope(case, samples.SESSION)
    with case.store.database.read() as connection:
        before = connection.execute(FULL_READ_SQL, (session_id, session_id)).fetchone()
        after = connection.execute(history_checks._PENDING_SQL, (session_id, session_id)).fetchone()  # noqa: SLF001

    assert (after is None) == (before is None)
    assert (after is None) == (session_id == "session-none")
