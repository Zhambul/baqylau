# Copyright (c) 2026 Zhambyl Yermagambet
"""Provide the presence module."""

# notify/presence.py — "do you need alerting" presence signals.
#
# The ephemeral, in-memory signals the deferred alert consults to decide whether
# to nag you: whether the session ended, whether you're composing an unsent
# reply, whether a browser is viewing it, and which device you most recently
# used (for on-device push routing). Live-only: no audit rows of their own — the
# SUPPRESS they drive is what lands a notify-suppress row.
#
# One object per application, injected by `provider_notifications.presence`.
# module dicts. The truth it holds is still process-wide — the request thread
# that records a beat and the notifier thread that reads it are the same
# application — but it is now a singleton with an owner rather than a global with
# a comment, so a second application in one interpreter (the next test) does not
# inherit the first one's beats.
from __future__ import annotations

import time
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Final, TypedDict

from core import env as environment

if TYPE_CHECKING:
    from domain.ids import SessionId

# Per-session "a browser is LOOKING AT this session right now" presence. The
# page POSTs /api/session/<session_id>/viewing on a heartbeat, but ONLY while it is
# visible + focused + showing that session (presence.ts). So the
# mere arrival of a recent beat IS the "you're watching the dashboard" signal
# the deferred Telegram alert suppresses on — the web analog of the terminal
# tab being frontmost. In-memory + TTL'd: this is ephemeral live-only presence
# (like the SSE connection, it earns NO per-beat audit row — the SUPPRESS it
# drives is what lands a notify-suppress row).
# A plain dict get/set is atomic enough for the 1 s watcher read vs the
# request-thread writes (no torn state, worst case a beat lands a tick late).
#
# VIEW_LIFETIME_SECONDS is served to the page in the global application snapshot: the
# beat cadence is derived from this, so the knob must reach the browser — a
# matching literal there silently broke suppression whenever this was lowered.
DEFAULT_VIEW_LIFETIME_SECONDS = 20
VIEW_LIFETIME_SECONDS = environment.env_float(
    "BAQYLAU_DASHBOARD_VIEW_LIFETIME_SECONDS",
    DEFAULT_VIEW_LIFETIME_SECONDS,
)


# Per-DEVICE presence (`Presence.seen_at`): the last monotonic time each device
# reported itself in use. A BROWSER reports for itself — a stable device id minted
# in localStorage (app.js DEVICE_ID) POSTed on the /api/presence beat while the
# page is visible + focused (ANY view, not just a session — so it records "you
# were on this device" even from the list). The TERMINAL cannot report for itself, so it
# would have to be POLLED under the reserved id below — nothing does that today,
# and the terminal contract offers no such read until this lands. Once stamped
# it is just another device here, and that is the whole point: ONE map,
# one most-recently-seen pick, and the alert goes wherever you last were.
# This is how an alert routes to the ONE
# device you most recently used rather than fanning out to all: `route()` picks
# the device with the newest beat. Never TTL-expired for that choice (we want the
# LAST device you used even if a while ago); it's a monotonic-max pick, not a
# freshness gate — `device_active` is the separate freshness question.
#
# So this one can't be swept the way `viewing` is — no entry is ever "dead" — and
# it is CAPPED instead (BoundedLRU, recency refreshed on write = on beat). It is
# a dict of every browser that ever beat at this server, and while that is
# normally a handful, nothing bounds it: a private window mints a fresh
# DEVICE_ID per session, so a phone/laptop pair is the happy case, not the
# guarantee. Eviction is safe by construction: the LRU drops the
# least-recently-BEATEN device, which is by definition not the MRU target this
# map exists to pick — and an evicted device that beats again is simply re-added
# (a subscription that outlived its presence just reads `age_s: None`, the same
# as a device that hasn't beaten this run).
DEVICE_SEEN_CAP = 64
NEVER_SEEN = float("-inf")
DEVICE_FIELD: Final = "device"
LABEL_FIELD: Final = "label"


class SubscriptionKeys(TypedDict):
    """The byte form of one subscription's key material (RFC 8291 names)."""

    p256dh: str
    auth: str


class RoutedSubscription(TypedDict):
    """Represent routed subscription.

    One push subscription as `route()` hands it to a channel: the JSON
        a push service accepts, plus the device identity the audit rows name.
    """

    endpoint: str
    device: str
    label: str | None
    keys: SubscriptionKeys


@dataclass(frozen=True, kw_only=True)
class RouteCandidate:
    """Represent route candidate.

    One device `route()` weighed, for the `notify-route` audit row: which
        device, its human label (None for a browser that never sent one), and how
        long ago it last beat — None for a subscribed device that never beat this
        run.
    """

    device: str
    label: str | None
    age_s: float | None


@dataclass(frozen=True, kw_only=True)
class RouteDecision:
    """Represent route decision.

    The `notify-route` audit row's own shape: the winner, EVERY candidate
        weighed to reach it (so "why did the iPad and not my Mac buzz" is
        answerable from the DB), and how many subscriptions existed at all.
    """

    target: str | None
    target_label: str | None
    subscription_count: int
    candidates: list[RouteCandidate] = field(default_factory=list)


class RecentTimes(OrderedDict[str, float]):
    """Keep the last time of each key, for the DEVICE_SEEN_CAP keys that changed last."""

    def __setitem__(self, key: str, seen_at: float) -> None:
        """Set the selected item."""
        super().__setitem__(key, seen_at)
        self.move_to_end(key)
        while len(self) > DEVICE_SEEN_CAP:
            self.popitem(last=False)


# The devices that have reported themselves AWAY (`mark_away`) since their last
# beat (`Presence.away`) — a separate set rather than an eviction from `seen_at`
# precisely because those two answer different questions: "are you here now"
# (`device_active`) and "where were you last" (`route`). Going away must end the
# first without touching the second.

# The reserved device id the TERMINAL is stamped under. A browser's DEVICE_ID is
# a random base36 string, so a collision needs a client to CLAIM this name —
# which `mark_device` refuses, because a device that can impersonate the
# terminal could route every alert to Telegram.
TERMINAL = "terminal"


class Presence:
    """The live presence signals, as one object per application.

    Three pieces of state, and the reason they are one object: they answer
    three different questions about the same moment — which session a browser
    is looking at, when each device last beat, and which devices have said they
    are away — and a decision that consults one consults the others.
    """

    def __init__(self) -> None:
        # session_id -> monotonic deadline (last beat + TTL)
        """Initialize the object."""
        self.viewing: dict[str, float] = {}
        # device_id -> monotonic last-seen, capped (see RecentTimes above)
        self.seen_at = RecentTimes()
        self.away: set[str] = set()
        # session_id -> monotonic time of the last look, capped: a viewing beat
        # of a page, or a notifier scan that found the terminal tab of the
        # session in front. A look stays known after the user goes away, so
        # that a later alert of the session knows that the user saw it.
        self.viewed_at = RecentTimes()

    def mark_viewing(self, session_id: SessionId) -> None:
        """Record a viewing heartbeat for `session_id` — presence is fresh for VIEW_LIFETIME_SECONDS.

        Also SWEEPS the expired entries, which is what keeps this dict bounded in a
        days-long singleton: `web_viewing` only ever drops the ONE key it was asked
        about, and the notifier only asks about ARMED sessions, so every session you
        ever opened and never got an alert for used to sit here for the life of the
        process — the same key-set leak `read/cache.py` bounds its memos with
        API.BoundedLRU for. A sweep (not an LRU) because the bound here can be
        EXACT: an entry past its deadline is dead by definition, so nothing live is
        ever dropped, and what remains is one key per session actually being
        watched. O(n) over that handful, on a per-device heartbeat.
        """
        if not session_id:
            return
        now = time.monotonic()
        expired_sessions = [
            viewed_session_id for viewed_session_id, deadline in list(self.viewing.items()) if deadline <= now
        ]
        for expired_session_id in expired_sessions:
            self.viewing.pop(expired_session_id, None)
        self.viewing[session_id] = now + VIEW_LIFETIME_SECONDS
        self.viewed_at[session_id] = now

    def web_viewing(self, session_id: SessionId) -> bool:
        """Return the web viewing.

        True when a browser reported viewing `session_id` within the last VIEW_LIFETIME_SECONDS
                (visible + focused + on that session). Read-only; also GC's the stale key.

        Returns:
            Web viewing.

        """
        if not session_id:
            return False
        deadline = self.viewing.get(session_id)
        if deadline is None:
            return False
        if deadline <= time.monotonic():
            self.viewing.pop(session_id, None)
            return False
        return True

    def mark_device(self, device: str) -> None:
        """Mark device.

        Record a presence beat from `device` (a browser's stable id). A beat is
                the opposite of `mark_away`, so it clears the away flag: the page only beats
                while visible + focused.
        """
        if device and device != TERMINAL:
            self.seen_at[device] = time.monotonic()
            self.away.discard(device)

    def mark_away(self, device: str, session_id: SessionId | None = None) -> None:
        """Mark away.

        The page reports it has STOPPED being present — it lost focus or was
                hidden. The explicit end of a beat, and the fix for a gap the TTL cannot
                close on its own.

                A beat says "I was here within the last VIEW_LIFETIME_SECONDS", which the alert path
                reads as "you are here NOW". Those differ by up to the whole TTL, and the
                page's own gate is INSTANT: it stops toasting the moment `document.hasFocus`
                goes false. So for the 20 s after you clicked away from the dashboard, the
                server suppressed the off-device alert ("a focused page already toasted
                you") while the page refused to toast ("I'm not focused") — measured
                2026-07-29: 20 of 99 suppressed `done` alerts had a `notify.recv` beacon
                from that very device reading `shown:false, focus:false`, i.e. they reached
                the user through NO channel at all. Halving the TTL would only halve the
                window; only the page knows the instant it ends, so the page now says so.

                Clears the two "right now" facts and DELIBERATELY not the third: `self.viewing`
                (you are no longer watching that session) and the device's ACTIVE flag (no
                longer a browser in your hands), but never `self.seen_at`, which is the
                monotonic-max ROUTING pick — where you last were is still true after you
                look away, and forgetting it would send the next alert to a staler device.
        """
        if device and device != TERMINAL and device in self.seen_at:
            # bounded by construction: only a device already in the (capped) seen
            # map can be marked away, and an entry the LRU evicted is pruned here
            self.away.add(device)
            self.away.intersection_update(set(self.seen_at.keys()))
        if session_id:
            self.viewing.pop(session_id, None)

    def device_active(self) -> bool:
        """Return the device active.

        True when a BROWSER reported itself visible + focused within VIEW_LIFETIME_SECONDS —
                "you are on a browser RIGHT NOW", whichever view it shows.

                The freshness question `device_seen`'s monotonic-max deliberately isn't, and
                the web half of "don't alert me about a device I'm holding": a focused page
                shows the in-page toast for EVERY session, so an off-device push would be a
                second copy of a notification you just got. The terminal is excluded because
                its analog is NOT symmetric — the terminal being frontmost tells you nothing about
                the tab you're not on, so at the terminal only `tab_focused` (this session's
                tab, in front of you) counts as seeing it.

                A device that reported itself AWAY is excluded even while its last beat is
                still inside the TTL — that report is strictly newer information than the
                beat, and honouring the beat over it is what silently swallowed alerts
                through no channel at all (see `mark_away`).

        Returns:
            Device active.

        """
        now = time.monotonic()
        return any(
            device_id != TERMINAL and device_id not in self.away and now - seen <= VIEW_LIFETIME_SECONDS
            for device_id, seen in list(self.seen_at.items())
        )

    def last_seen(self, device: str | None) -> float:
        """Return the last seen.

        The last-seen monotonic for `device`, or -inf (never seen / no id).

        Returns:
            Last seen.

        """
        if not device:
            return NEVER_SEEN
        return self.seen_at.get(device, NEVER_SEEN)
