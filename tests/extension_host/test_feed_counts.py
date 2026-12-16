# Copyright (c) 2026 Zhambyl Yermagambet
"""The host publishes the feed counts of the entry types of enabled packages only."""

from dataclasses import replace

from baqylau_extension_api.manifest.data import EntryTypeDefinition, FeedCount

from extensions.registry_package import RegistryPackage
from extensions.web_contributions import active_feed_counts
from tests.extension_api import service_samples
from tests.extension_host import registry_fixture

COUNT = FeedCount(active="running", done="ran", singular="example row", plural="example rows")


def counting(owner: str, *, count: FeedCount | None = COUNT) -> RegistryPackage:
    """Give an enabled package with one entry type, counted or not.

    Returns:
        The package.

    """
    package = registry_fixture.peer(owner)
    entry = EntryTypeDefinition(
        name=f"{owner}.row", schema_ref=service_samples.schema(owner).reference, scopes=("session",), count=count,
    )
    contributions = package.manifest.contributions.model_copy(update={"entry_types": (entry,)})
    return replace(package, manifest=package.manifest.model_copy(update={"contributions": contributions}))


def test_enabled_counted_types_publish() -> None:
    """A disabled package, and an entry type without a count, give no feed count."""
    enabled = counting(service_samples.ALPHA)
    disabled = registry_fixture.inactive(counting(service_samples.BETA))

    counts = active_feed_counts(registry_fixture.snapshot(enabled, disabled))

    assert [(active.extension_id, active.entry_type, active.count) for active in counts] == [
        (service_samples.ALPHA, f"{service_samples.ALPHA}.row", COUNT),
    ]


def test_a_type_without_a_count_publishes_none() -> None:
    """The feed shows each row of such a type, so the host has no nouns to publish."""
    silent = counting(service_samples.ALPHA, count=None)

    assert active_feed_counts(registry_fixture.snapshot(silent)) == ()
