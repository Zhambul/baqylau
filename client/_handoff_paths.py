# Copyright (c) 2026 Zhambyl Yermagambet
"""Build private temporary paths for pane handoff files.

The scoreboard program imports this module, and it imports only the standard
library. It does not import `pathlib`: in that small process, `pathlib` used
about 1 MB.
"""

from __future__ import annotations

import os
import re
import tempfile

PATH_COMPONENT_LIMIT = 120
# macOS takes at most 103 bytes in the path of a Unix socket, and its temporary
# directory takes 49 of them.
SOCKET_PATH_LIMIT = 103
SOCKET_SUFFIX = ".sock"


class HandoffPaths:
    """Build paths for the private handoff files."""

    def pane_path(self, session_id: str, kind: str) -> str:
        """Return the pane document path.

        Returns:
            The pane document path.

        """
        return self._path("baqylau-pane-%d-%s-%s.json", session_id, kind)

    def view_path(self, session_id: str, kind: str) -> str:
        """Return the view document path.

        Returns:
            The view document path.

        """
        return self._path("baqylau-view-%d-%s-%s.json", session_id, kind)

    def lock_path(self, session_id: str, kind: str) -> str:
        """Return the pane lock path.

        Returns:
            The pane lock path.

        """
        return self._path("baqylau-pane-%d-%s-%s.lock", session_id, kind)

    def socket_path(self, session_id: str) -> str:
        """Return the socket path where the pane process of the session gets its scoreboard terminals.

        The path cuts the session part, so that it fits in a socket address.

        Returns:
            The socket path.

        """
        prefix = os.path.join(  # noqa: PTH118 -- The scoreboard program does not import pathlib.
            tempfile.gettempdir(), f"baqylau-pane-{os.getuid()}-",
        )
        room = SOCKET_PATH_LIMIT - len(os.fsencode(prefix)) - len(SOCKET_SUFFIX)
        return prefix + self._safe(session_id)[:room] + SOCKET_SUFFIX

    def _path(self, template: str, session_id: str, kind: str) -> str:
        user_id = os.getuid()
        safe_session_id = self._safe(session_id)
        safe_kind = self._safe(kind)
        filename = template % (user_id, safe_session_id, safe_kind)
        return os.path.join(tempfile.gettempdir(), filename)  # noqa: PTH118 -- The scoreboard program does not import pathlib.

    def _safe(self, path_component: str) -> str:
        safe_component = re.sub(r"[^A-Za-z0-9_-]", "_", path_component)[:PATH_COMPONENT_LIMIT]
        return safe_component or "unnamed"


handoff_paths = HandoffPaths()
