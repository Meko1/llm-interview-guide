"""Shared LLM client, token estimation, SSE parsing, and cost utilities."""

from __future__ import annotations

from .llm_client import (
    DEFAULT_PRICING,
    BaseLLMClient,
    LLMClientError,
    LLMResponse,
    MockLLMClient,
    MockResponseSpec,
    ModelPricing,
    OpenAICompatibleClient,
    RetryableLLMError,
    StreamChunk,
    TokenUsage,
    ToolCall,
    build_client_from_args,
    compute_cost_usd,
    configure_utf8_stdout,
    estimate_messages_tokens,
    estimate_tokens,
    parse_sse_lines,
)

__all__ = [
    "BaseLLMClient",
    "DEFAULT_PRICING",
    "LLMClientError",
    "LLMResponse",
    "MockLLMClient",
    "MockResponseSpec",
    "ModelPricing",
    "OpenAICompatibleClient",
    "RetryableLLMError",
    "StreamChunk",
    "TokenUsage",
    "ToolCall",
    "build_client_from_args",
    "compute_cost_usd",
    "configure_utf8_stdout",
    "estimate_messages_tokens",
    "estimate_tokens",
    "parse_sse_lines",
]
