# Copyright (c) 2026 Zhambyl Yermagambet
"""Show no terminal view of an installed extension that is disabled.

The manager publishes each snapshot with the disabled packages too, and they
have no plugin. The pane selector offered their views, and such a pane then
ended at once with 404. A disabled mirror view stopped all mirror sections
with 500 on each poll.
"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

import pytest
from baqylau_extension_api.manifest.views import TerminalView as TerminalContribution

from extensions import presentation_snapshots, terminal_sections, terminal_views
from tests.extension_api import service_samples
from tests.extension_host import registry_fixture
from tests.test_terminal_sections import SCOPE, VIEWPORT, Snapshots, package

if TYPE_CHECKING:
    from extensions.registry_package import RegistryPackage

DISABLED = service_samples.BETA
STATUS_VIEW = f"{DISABLED}.status"


def _disabled_package() -> RegistryPackage:
    base = registry_fixture.peer(DISABLED)
    status = TerminalContribution(view_id=STATUS_VIEW, title="Status", scopes=("session",), pane="mirror")
    contributions = base.manifest.contributions.model_copy(update={"terminal": (status,)})
    return replace(
        base, manifest=base.manifest.model_copy(update={"contributions": contributions}),
        entry=base.entry.model_copy(update={"state": "disabled"}), environment=None, plugin=None,
    )


def test_mirror_skips_a_disabled_extension() -> None:
    """The view of a disabled package is not a section, and the other sections stay."""
    reads = Snapshots()
    snapshots = presentation_snapshots.PresentationSnapshots(reads, reads, registry_fixture.query_authority())

    found = terminal_sections.pane_sections((package(), _disabled_package()), snapshots, "mirror", SCOPE, VIEWPORT)

    assert [section.title for section in found.views] == ["Deploy"]
    assert found.unavailable == ("Broken",)


def test_selector_skips_a_disabled_extension() -> None:
    """The pane selector and the pane open find only the views of enabled packages."""
    packages = (package(), _disabled_package())

    offered = terminal_views.available_views(packages, (SCOPE,))

    assert DISABLED not in {view.extension_id for view in offered}
    with pytest.raises(terminal_views.TerminalViewNotFoundError):
        terminal_views.declaring_view(packages, DISABLED, STATUS_VIEW, "session")
