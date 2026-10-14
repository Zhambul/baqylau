# Copyright (c) 2026 Zhambyl Yermagambet
"""Stand for one RPC bridge in tests that compare which bridge a proxy got."""

from typing import NoReturn


class Caller:
    """Refuse every call; a test compares the identity of the caller only."""

    def invoke_typed(self, rpc_method: str, rpc_request: object, rpc_response_adapter: object) -> NoReturn:
        """Refuse the call.

        Raises:
            AssertionError: Always, because the test makes no call.

        """
        message = f"unexpected call of {rpc_method} with {rpc_request!r} and {rpc_response_adapter!r}"
        raise AssertionError(message)
