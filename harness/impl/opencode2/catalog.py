# Copyright (c) 2026 Zhambyl Yermagambet
"""Supply the native commands supported by the dashboard."""

import threading
import time

from harness.contract import HarnessCatalog
from harness.impl.opencode2 import definition, model_catalog
from harness.models.catalog import CommandOption, HarnessCatalogSnapshot, ModelOption, QueryContext
from harness.runtime import HarnessRuntimeConfig

COMMANDS = (
    CommandOption("compact", "Compact the session context", 1),
    CommandOption("variants", "Select the model effort", 0),
)
# The native model read starts an OpenCode server: about 1.4 s of CPU, and 2
# to 8 s, or more than 15 s on a busy computer. So only the first read waits
# for it. A later read gives the last models at once, and when they are older
# than this time, one read in the background replaces them.
REFRESH_SECONDS = 60
REFRESH_THREAD = "opencode2-catalog"


class OpenCodeCatalog(HarnessCatalog):
    """Read native models and the OpenCode2 command menu."""

    def __init__(self, harness_runtime_config: HarnessRuntimeConfig | None = None) -> None:
        """Keep native discovery outside module import."""
        self.runtime = harness_runtime_config or definition.default_runtime_config()
        self.snapshot: HarnessCatalogSnapshot | None = None
        self.read_at: float = 0
        self.refreshing = False
        self.lock = threading.Lock()

    def read(self, query_context: QueryContext) -> HarnessCatalogSnapshot:  # noqa: ARG002 -- Native controls do not depend on the directory.
        """Return commands that do not depend on the working directory.

        Returns:
            The command menu.

        """
        with self.lock:
            if self.snapshot is None:
                return self._store(model_catalog.read(self.runtime))
            if not self.refreshing and time.monotonic() - self.read_at >= REFRESH_SECONDS:
                self.refreshing = True
                threading.Thread(target=self._refresh, name=REFRESH_THREAD, daemon=True).start()
            return self.snapshot

    def _refresh(self) -> None:
        try:
            models = model_catalog.read(self.runtime)
        except Exception:  # noqa: BLE001 -- A failed background read keeps the last models, and the next request reads again.
            models = None
        with self.lock:
            self.refreshing = False
            if models is not None:
                self._store(models)

    def _store(self, models: tuple[ModelOption, ...]) -> HarnessCatalogSnapshot:
        self.snapshot = HarnessCatalogSnapshot(commands=COMMANDS, models=models)
        self.read_at = time.monotonic()
        return self.snapshot
