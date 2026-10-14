# Copyright (c) 2026 Zhambyl Yermagambet
"""Read the answer from provider terminal output."""

from __future__ import annotations

from itertools import chain
from typing import TYPE_CHECKING

from inference.output_decoders import provider_answers
from inference.provider_errors import ProviderAnswerMissingError, ProviderAvailabilityError

if TYPE_CHECKING:
    from inference.contract import AnswerFormat

UNAVAILABLE_MARKERS = (
    "rate limit",
    "rate_limit",
    "usage limit",
    "quota",
    "model is not available",
    "model unavailable",
    "authentication_error",
    "not logged in",
)


def answer_from_output(output: str, answer_format: AnswerFormat | None) -> str:
    """Return the answer from one provider output stream.

    A request with an answer format reads each provider answer, and then each
    document of the output, with the read function of that format.

    Returns:
        The last plain answer, or the first answer of the requested format.

    Raises:
        ProviderAvailabilityError: If a provider is not available.
        ProviderAnswerMissingError: If a provider gave no usable answer.

    """
    documents = _document_candidates(output)
    answers = tuple(chain.from_iterable(map(provider_answers, documents)))
    if answer_format is None:
        answer = next(iter(answers), None)
    else:
        candidates = (*answers, *documents)
        answer = next(filter(None, map(answer_format.read, candidates)), None)
    if answer:
        return answer
    lowered_output = output.lower()
    if any(marker in lowered_output for marker in UNAVAILABLE_MARKERS):
        raise ProviderAvailabilityError
    raise ProviderAnswerMissingError


def _document_candidates(output: str) -> tuple[str, ...]:
    lines = output.splitlines()
    return *reversed(lines), "".join(lines)
