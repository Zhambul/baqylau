# Copyright (c) 2026 Zhambyl Yermagambet
"""Check token counts and cost estimates for projects and each time period."""

from __future__ import annotations

from decimal import Decimal

import pytest

from api.application.mapper.insights import application_insights
from app.services import insight_aggregation, insight_models
from app.services.insight_usage import InsightUsage, actor_usage
from domain import actor_state, ids, usage
from repository.contract.session_summaries import ActorUsageSummary
from tests import canonical_sessiondata_api_values as fixture

MODEL = "gpt-6.3-astra"
MILLION = 1_000_000
NOW = fixture.SESSION_START_TIME
BASE_COST = 48.4
CACHE_COST = 13
WEEK = 7
MONTH = 30
NO_USAGE = InsightUsage(0, None, 0, 0)
ESTIMATE = InsightUsage(MILLION, 8, 8, 0)
REPORTED = InsightUsage(1, 2, 0, 0)
UNPRICED = InsightUsage(5, None, 0, 5)


def test_base_price_for_many_requests() -> None:
    """A large session does not mean that each request had a long context."""
    tokens = usage.TokenUsage(input_tokens=MILLION, output_tokens=MILLION, cache_read_tokens=MILLION)
    actor = ActorUsageSummary(MODEL, actor_state.ActorUsage(tokens))
    assert actor_usage(actor) == InsightUsage(3 * MILLION, BASE_COST, BASE_COST, 0)


def test_separate_cache_write_rates() -> None:
    """The short and long cache writes each have their own rate."""
    tokens = usage.TokenUsage(cache_write_tokens=MILLION, one_hour_cache_write_tokens=MILLION)
    actor = ActorUsageSummary("claude-opus-5-5", actor_state.ActorUsage(tokens))
    assert actor_usage(actor) == InsightUsage(2 * MILLION, CACHE_COST, CACHE_COST, 0)


@pytest.mark.parametrize("price", [Decimal(0), Decimal("0.12")])
def test_reported_cost_takes_priority(price: Decimal) -> None:
    """Keep a reported cost even when it is zero."""
    actor = ActorUsageSummary(MODEL, actor_state.ActorUsage(usage.TokenUsage(input_tokens=MILLION), price))
    assert actor_usage(actor) == InsightUsage(MILLION, float(price), 0, 0)


@pytest.mark.parametrize("model", [None, "unknown-model"])
def test_missing_price_is_not_zero(model: str | None) -> None:
    """Keep the tokens when the model or the price is unknown."""
    actor = ActorUsageSummary(model, actor_state.ActorUsage(usage.TokenUsage(input_tokens=MILLION)))
    assert actor_usage(actor) == InsightUsage(MILLION, None, 0, MILLION)


def test_usage_in_each_period_and_project() -> None:
    """Include the start boundary and count only sessions with tokens in the coverage number."""
    rows = (
        _session(WEEK, ESTIMATE),
        _session(WEEK + 1, NO_USAGE),
        _session(MONTH, REPORTED),
        _session(MONTH + 1, UNPRICED),
    )
    result = application_insights(insight_aggregation.InsightAggregator(5).aggregate(rows, NOW))
    periods = (result.last_seven_days, result.last_thirty_days, result.all_time)
    counts = [(row.session_count, row.sessions_with_tokens) for row in periods]
    assert counts == [(1, 1), (3, 2), (4, 3)]
    expected_tokens = [MILLION, MILLION + 1, MILLION + 6]
    assert [row.token_count for row in periods] == expected_tokens
    assert [row.cost_in_usd for row in periods] == [8, 10, 10]
    assert [row.estimated_cost_in_usd for row in periods] == [8, 8, 8]
    assert [row.unpriced_token_count for row in periods] == [0, 0, 5]


def test_project_includes_each_type_of_cost() -> None:
    """A project can have a reported cost, an estimate and tokens without a price."""
    rows = (
        _session(1, ESTIMATE),
        _session(2, REPORTED),
        _session(3, UNPRICED),
    )
    result = application_insights(insight_aggregation.InsightAggregator(5).aggregate(rows, NOW))
    project = result.projects[0]
    assert project.token_count == MILLION + 6
    assert (project.cost_in_usd, project.estimated_cost_in_usd, project.unpriced_token_count) == (10, 8, 5)


def _session(days_ago: int, totals: InsightUsage) -> insight_models.SessionInsight:
    return insight_models.SessionInsight(
        session_id=ids.SessionId(str(days_ago)),
        working_directory=fixture.WORKING_DIRECTORY,
        started_at=NOW - days_ago * insight_aggregation.SECONDS_PER_DAY,
        finished=True,
        active=False,
        usage=totals,
        error_count=0,
    )
