# Copyright (c) 2026 Zhambyl Yermagambet
"""Count each token once. Use a model price only if the actor has no reported cost."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from math import fsum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable

    from genai_prices.types import ModelPrice

    from domain.usage import TokenUsage
    from repository.contract.session_summaries import ActorUsageSummary

TOKENS_PER_MILLION = 1_000_000


@dataclass(frozen=True)
class InsightUsage:
    """The total cost includes the estimate. Tokens without a price have no cost in the total."""

    token_count: int
    cost_in_usd: float | None
    estimated_cost_in_usd: float
    unpriced_token_count: int


def total_usage(usages: Iterable[InsightUsage]) -> InsightUsage:
    """Add the usage of actors or sessions.

    Returns:
        The totals. A reported zero is different from an unknown cost.

    """
    rows = tuple(usages)
    costs = [row.cost_in_usd for row in rows if row.cost_in_usd is not None]
    return InsightUsage(
        token_count=sum(row.token_count for row in rows),
        cost_in_usd=fsum(costs) if costs else None,
        estimated_cost_in_usd=fsum(row.estimated_cost_in_usd for row in rows),
        unpriced_token_count=sum(row.unpriced_token_count for row in rows),
    )


def actor_usage(actor: ActorUsageSummary) -> InsightUsage:
    """Read the reported cost or estimate it from the token counts of this actor.

    Returns:
        The actor totals and the number of tokens without a price.

    """
    tokens = actor.usage.tokens
    count = (
        tokens.input_tokens
        + tokens.output_tokens
        + tokens.cache_read_tokens
        + tokens.cache_write_tokens
        + tokens.one_hour_cache_write_tokens
    )
    if actor.usage.cost_in_usd is not None:
        return InsightUsage(count, float(actor.usage.cost_in_usd), 0, 0)
    rates = _rates(actor.model_name) if count and actor.model_name else None
    if rates is None:
        return InsightUsage(count, None, 0, count)
    return _estimate(tokens, rates, count)


@lru_cache
def _rates(model_name: str) -> ModelPrice | None:
    # Load the local catalog on the first estimate. No network request is necessary.
    import genai_prices  # noqa: PLC0415

    try:
        return genai_prices.calc_price(genai_prices.Usage(), model_name).model_price
    except LookupError:
        return None


def _estimate(tokens: TokenUsage, rates: ModelPrice, count: int) -> InsightUsage:
    from genai_prices.types import calc_unit_price  # noqa: PLC0415

    parts = (
        (tokens.input_tokens, rates.input_mtok),
        (tokens.output_tokens, rates.output_mtok),
        (tokens.cache_read_tokens, rates.cache_read_mtok),
        (tokens.cache_write_tokens, rates.cache_write_mtok),
        (tokens.one_hour_cache_write_tokens, rates.cache_write_1h_mtok),
    )
    unpriced = sum(amount for amount, rate in parts if rate is None)
    if unpriced == count:
        return InsightUsage(count, None, 0, count)
    # A context limit applies to one request. Use the base rate for a sum of many requests.
    estimate = fsum(
        calc_unit_price(rate, amount, total_input_tokens=0, per=TOKENS_PER_MILLION)
        for amount, rate in parts if amount and rate is not None
    )
    return InsightUsage(count, estimate, estimate, unpriced)
