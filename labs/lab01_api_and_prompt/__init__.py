"""Lab 01: OpenAI-compatible API streaming, Prompt Contract, and multi-turn token cost."""

from __future__ import annotations

from .prompt_contract import (
    ConversationWindow,
    FewShotExample,
    InjectionFinding,
    InjectionReport,
    PromptContract,
    TurnTokenSnapshot,
    build_default_support_contract,
    inspect_injection_risk,
    simulate_multiturn_growth,
    summarize_prefix_reuse,
)

__all__ = [
    "ConversationWindow",
    "FewShotExample",
    "InjectionFinding",
    "InjectionReport",
    "PromptContract",
    "TurnTokenSnapshot",
    "build_default_support_contract",
    "inspect_injection_risk",
    "simulate_multiturn_growth",
    "summarize_prefix_reuse",
]
