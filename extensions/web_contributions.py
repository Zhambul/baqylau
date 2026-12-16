# Copyright (c) 2026 Zhambyl Yermagambet
"""List the web views and the feed counts of the enabled packages in one published runtime, in a stable order."""

from dataclasses import dataclass

from baqylau_extension_api.manifest.data import FeedCount
from baqylau_extension_api.manifest.views import WebView

from extensions.registry_snapshot import RuntimeSnapshot


@dataclass(frozen=True)
class ActiveWebView:
    """Bind one declared web view to its package identity."""

    extension_id: str
    package_digest: str
    view: WebView


def active_web_views(snapshot: RuntimeSnapshot) -> tuple[ActiveWebView, ...]:
    """Select the views of enabled packages, ordered by slot, order, owner, and view ID.

    Returns:
        The active web views.

    """
    views = (
        ActiveWebView(package.manifest.extension_id, package.entry.extension_info.package_digest, view)
        for package in snapshot.packages if package.entry.state == "enabled"
        for view in package.manifest.contributions.web
    )
    return tuple(sorted(views, key=_order))


@dataclass(frozen=True)
class ActiveFeedCount:
    """Bind the feed count of one entry type to the package that owns the type."""

    extension_id: str
    entry_type: str
    count: FeedCount


def active_feed_counts(snapshot: RuntimeSnapshot) -> tuple[ActiveFeedCount, ...]:
    """Select the counts of the entry types of enabled packages, ordered by owner and entry type.

    Returns:
        The feed counts; an entry type without a count gives none.

    """
    counts = (
        ActiveFeedCount(package.manifest.extension_id, entry.name, entry.count)
        for package in snapshot.packages if package.entry.state == "enabled"
        for entry in package.manifest.contributions.entry_types if entry.count is not None
    )
    return tuple(sorted(counts, key=_count_order))


def _order(active: ActiveWebView) -> tuple[str, int, str, str]:
    return (active.view.slot, active.view.order, active.extension_id, active.view.view_id)


def _count_order(active: ActiveFeedCount) -> tuple[str, str]:
    return (active.extension_id, active.entry_type)
