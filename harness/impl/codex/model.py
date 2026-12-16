# Copyright (c) 2026 Zhambyl Yermagambet
"""The Codex models that the launch picker offers, and the closed Codex vocabularies."""

from enum import StrEnum


class CodexModel(StrEnum):
    """Represent a model that the launch picker offers.

    A rollout can name another model, so a record keeps its model as text.
    """

    GPT_SIX_TWO_SOL = "gpt-6.2-sol"
    GPT_SIX_THREE_ASTRA = "gpt-6.3-astra"
    GPT_SIX_TWO_ASTRA = "gpt-6.2-astra"
    GPT_SIX_ONE_TERRA = "gpt-6.1-terra"
    GPT_SIX_ONE_SOL = "gpt-6.1-sol"
    GPT_SIX_ASTRA = "gpt-6-astra"
    GPT_SIX_SOL = "gpt-6-sol"
    GPT_SIX_LUNA = "gpt-6-luna"
    GPT_FIVE_SIX_LUNA = "gpt-5.6-luna"


CODEX_MODELS = tuple(CodexModel)


class CodexEffort(StrEnum):
    """Represent codex effort."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    XHIGH = "xhigh"
    MAX = "max"
    ULTRA = "ultra"


class BaseInstructionsSourceType(StrEnum):
    """Represent base instructions source type."""

    MODEL = "model"
