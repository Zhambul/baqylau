# Copyright (c) 2026 Zhambyl Yermagambet
"""Give a failed read, not a lost call, when the feature's query code fails."""

import asyncio
from pathlib import Path

from baqylau_extension_api.runtime.queries import RemoteQueries

from tests.extension_api import operation_process, operation_samples


def test_query_code_failure_is_a_failed_read(tmp_path: Path) -> None:
    """A query whose code raises gives a failed read, and the worker stays ready.

    The host shows a lost call as a busy worker, so a bug in the query must not
    look like a lost call.
    """
    asyncio.run(_failed_query(tmp_path))


async def _failed_query(directory: Path) -> None:
    async with operation_process.running_operations(directory) as caller:
        response = await asyncio.to_thread(RemoteQueries(caller).query, operation_samples.query_request('"crash"'))
        assert response.status == "failed"
        assert "KeyError" in response.diagnostic.message
        assert await operation_process.read_counts(caller) == "executions:0;active:0;peers:1"
