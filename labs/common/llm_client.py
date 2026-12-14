"""Zero-dependency OpenAI-compatible HTTP/SSE client and deterministic mock client.

Uses only the Python 3 standard library (`urllib.request`, `json`, `math`, `re`, `time`).
"""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
import math
import os
import random
import re
import sys
import time
from typing import Any, Callable, Iterable, Iterator, Protocol, Sequence
import urllib.error
import urllib.request

_CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\u3000-\u303f\uff00-\uffef]")
_ASCII_WORD_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_NUMBER_RE = re.compile(r"\d+(?:\.\d+)?")
_JSON_PUNCT_RE = re.compile(r"[{}\[\]:,\"']")
_OTHER_PUNCT_RE = re.compile(r"[^\sA-Za-z0-9_\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\u3000-\u303f\uff00-\uffef{}\[\]:,\"']")


@dataclass(frozen=True, slots=True)
class ModelPricing:
    """Per-million-token pricing table in USD."""

    input_per_1m_usd: float
    cached_input_per_1m_usd: float
    output_per_1m_usd: float


DEFAULT_PRICING: dict[str, ModelPricing] = {
    "gpt-4o-mini": ModelPricing(
        input_per_1m_usd=0.15,
        cached_input_per_1m_usd=0.075,
        output_per_1m_usd=0.60,
    ),
    "deepseek-chat": ModelPricing(
        input_per_1m_usd=0.27,
        cached_input_per_1m_usd=0.07,
        output_per_1m_usd=1.10,
    ),
    "fast-tier": ModelPricing(
        input_per_1m_usd=0.15,
        cached_input_per_1m_usd=0.0375,
        output_per_1m_usd=0.60,
    ),
    "frontier-tier": ModelPricing(
        input_per_1m_usd=2.50,
        cached_input_per_1m_usd=0.625,
        output_per_1m_usd=10.00,
    ),
}


@dataclass(frozen=True, slots=True)
class TokenUsage:
    """Token counts for a single model invocation."""

    input_tokens: int
    cached_input_tokens: int = 0
    output_tokens: int = 0

    @property
    def uncached_input_tokens(self) -> int:
        return max(0, self.input_tokens - self.cached_input_tokens)

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens

    def __add__(self, other: TokenUsage) -> TokenUsage:
        return TokenUsage(
            input_tokens=self.input_tokens + other.input_tokens,
            cached_input_tokens=self.cached_input_tokens + other.cached_input_tokens,
            output_tokens=self.output_tokens + other.output_tokens,
        )


def estimate_tokens(text: str) -> int:
    """Estimate token count using a CJK-, English-, number-, and JSON-aware heuristic.

    Approximation rationale (no external tokenizer required):
    - CJK characters & full-width punctuation: ~1.1 tokens/char (typical BPE split range 0.7-1.5)
    - ASCII words: ~ceil(len(word) / 4.0) subword tokens
    - Numeric sequences: ~ceil(len(digits) / 2.5) tokens
    - JSON structural symbols (`{}[]:,"'`): ~0.85 tokens each
    - Other ASCII punctuation: ~0.65 tokens each
    """
    if not text:
        return 0

    cjk_count = len(_CJK_RE.findall(text))
    ascii_tokens = sum(max(1, math.ceil(len(m.group(0)) / 4.0)) for m in _ASCII_WORD_RE.finditer(text))
    num_tokens = sum(max(1, math.ceil(len(m.group(0)) / 2.5)) for m in _NUMBER_RE.finditer(text))
    json_punct = len(_JSON_PUNCT_RE.findall(text))
    other_punct = len(_OTHER_PUNCT_RE.findall(text))

    estimate = (
        cjk_count * 1.1
        + ascii_tokens
        + num_tokens
        + json_punct * 0.85
        + other_punct * 0.65
    )
    return max(1, int(math.ceil(estimate)))


def estimate_messages_tokens(messages: Sequence[dict[str, Any]]) -> int:
    """Estimate input tokens for a chat completions message array."""
    total = 3  # assistant reply primer overhead
    for msg in messages:
        total += 4  # role + message delimiter overhead
        role = str(msg.get("role", ""))
        total += estimate_tokens(role) if role else 0
        content = msg.get("content")
        if isinstance(content, str) and content:
            total += estimate_tokens(content)
        elif content is not None:
            total += estimate_tokens(json.dumps(content, ensure_ascii=False))
        tool_calls = msg.get("tool_calls")
        if tool_calls:
            total += estimate_tokens(json.dumps(tool_calls, ensure_ascii=False))
    return total


def compute_cost_usd(
    usage: TokenUsage,
    pricing: ModelPricing = DEFAULT_PRICING["gpt-4o-mini"],
) -> float:
    """Compute request cost in USD honoring cached input token discount."""
    cached = min(usage.cached_input_tokens, usage.input_tokens)
    uncached = max(0, usage.input_tokens - cached)
    cost = (
        uncached * pricing.input_per_1m_usd
        + cached * pricing.cached_input_per_1m_usd
        + usage.output_tokens * pricing.output_per_1m_usd
    ) / 1_000_000.0
    return round(cost, 8)


@dataclass(frozen=True, slots=True)
class ToolCall:
    """Structured tool invocation returned by an LLM."""

    id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True, slots=True)
class StreamChunk:
    """One streamed delta emitted by `chat_stream`."""

    delta: str
    finish_reason: str | None = None
    usage: TokenUsage | None = None
    elapsed_ms: float = 0.0


@dataclass(frozen=True, slots=True)
class LLMResponse:
    """Normalized response for non-streaming chat completion calls."""

    content: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    usage: TokenUsage = field(default_factory=lambda: TokenUsage(0, 0, 0))
    ttft_ms: float = 0.0
    total_ms: float = 0.0
    model: str = "mock-model"
    finish_reason: str = "stop"


class LLMClientError(RuntimeError):
    """Non-retryable LLM client error."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class RetryableLLMError(LLMClientError):
    """Transient HTTP 429 / 5xx or network error eligible for backoff retry."""


class BaseLLMClient(Protocol):
    """Minimal protocol satisfied by both OpenAICompatibleClient and MockLLMClient."""

    model: str

    def chat(
        self,
        messages: Sequence[dict[str, Any]],
        *,
        tools: Sequence[dict[str, Any]] | None = None,
        temperature: float = 0.0,
        max_tokens: int | None = None,
        response_format: dict[str, Any] | None = None,
    ) -> LLMResponse: ...

    def chat_stream(
        self,
        messages: Sequence[dict[str, Any]],
        *,
        temperature: float = 0.0,
        max_tokens: int | None = None,
    ) -> Iterator[StreamChunk]: ...


def parse_sse_lines(lines: Iterable[str]) -> Iterator[dict[str, Any]]:
    """Parse Server-Sent Events (SSE) lines into decoded JSON payloads.

    Supports:
    - `data: {...}` single-line or multi-line event frames terminated by blank lines
    - Comment heartbeat lines starting with `:`
    - Termination sentinel `data: [DONE]`
    """
    data_buf: list[str] = []

    def flush() -> dict[str, Any] | None:
        if not data_buf:
            return None
        payload = "\n".join(data_buf).strip()
        data_buf.clear()
        if not payload or payload == "[DONE]":
            return None
        return json.loads(payload)

    for raw_line in lines:
        line = raw_line.rstrip("\r\n")
        if line == "":
            if data_buf:
                joined = "\n".join(data_buf).strip()
                if joined == "[DONE]":
                    data_buf.clear()
                    return
                parsed = flush()
                if parsed is not None:
                    yield parsed
            continue
        if line.startswith(":"):
            continue
        if line.startswith("data:"):
            value = line[5:].lstrip(" ")
            if value == "[DONE]":
                data_buf.clear()
                return
            data_buf.append(value)

    parsed = flush()
    if parsed is not None:
        yield parsed


def _is_retryable_status(code: int) -> bool:
    return code == 429 or 500 <= code < 600


def _compute_backoff_seconds(
    attempt: int,
    base_delay: float,
    max_delay: float,
    rng: random.Random,
) -> float:
    exp = min(max_delay, base_delay * (2**attempt))
    jitter = rng.uniform(0.0, exp * 0.35)
    return exp + jitter


class OpenAICompatibleClient:
    """Standard-library HTTP client for any OpenAI Chat Completions compatible API."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        *,
        timeout_s: float = 30.0,
        max_retries: int = 3,
        base_backoff_s: float = 0.5,
        max_backoff_s: float = 8.0,
        sleep_fn: Callable[[float], None] = time.sleep,
        seed: int | None = None,
    ) -> None:
        self.api_key = api_key if api_key is not None else os.environ.get("OPENAI_API_KEY", "")
        raw_url = base_url if base_url is not None else os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")
        self.base_url = raw_url.rstrip("/")
        self.model = model if model is not None else os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
        self.timeout_s = timeout_s
        self.max_retries = max_retries
        self.base_backoff_s = base_backoff_s
        self.max_backoff_s = max_backoff_s
        self._sleep = sleep_fn
        self._rng = random.Random(seed)

    def _build_request(self, payload: dict[str, Any]) -> urllib.request.Request:
        if not self.api_key:
            raise LLMClientError(
                "OPENAI_API_KEY is not set. Export OPENAI_API_KEY for --live mode or run with --mock."
            )
        url = f"{self.base_url}/chat/completions"
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
            "Accept": "text/event-stream" if payload.get("stream") else "application/json",
        }
        return urllib.request.Request(url=url, data=body, headers=headers, method="POST")

    def _open_with_retry(self, req: urllib.request.Request) -> Any:
        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                return urllib.request.urlopen(req, timeout=self.timeout_s)
            except urllib.error.HTTPError as exc:
                detail = exc.read().decode("utf-8", errors="replace")[:300]
                if _is_retryable_status(exc.code) and attempt < self.max_retries:
                    last_exc = RetryableLLMError(
                        f"HTTP {exc.code}: {detail}", status_code=exc.code
                    )
                    delay = _compute_backoff_seconds(
                        attempt, self.base_backoff_s, self.max_backoff_s, self._rng
                    )
                    self._sleep(delay)
                    continue
                if _is_retryable_status(exc.code):
                    raise RetryableLLMError(
                        f"HTTP {exc.code} after {attempt + 1} attempts: {detail}",
                        status_code=exc.code,
                    ) from exc
                raise LLMClientError(
                    f"HTTP {exc.code}: {detail}", status_code=exc.code
                ) from exc
            except (urllib.error.URLError, TimeoutError) as exc:
                last_exc = RetryableLLMError(f"Network error: {exc}")
                if attempt < self.max_retries:
                    delay = _compute_backoff_seconds(
                        attempt, self.base_backoff_s, self.max_backoff_s, self._rng
                    )
                    self._sleep(delay)
                    continue
                raise last_exc from exc
        assert last_exc is not None
        raise last_exc

    def chat(
        self,
        messages: Sequence[dict[str, Any]],
        *,
        tools: Sequence[dict[str, Any]] | None = None,
        temperature: float = 0.0,
        max_tokens: int | None = None,
        response_format: dict[str, Any] | None = None,
    ) -> LLMResponse:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": list(messages),
            "temperature": temperature,
            "stream": False,
        }
        if tools:
            payload["tools"] = list(tools)
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        if response_format is not None:
            payload["response_format"] = response_format

        req = self._build_request(payload)
        t0 = time.perf_counter()
        with self._open_with_retry(req) as resp:
            raw = resp.read().decode("utf-8")
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        data = json.loads(raw)

        choice = data["choices"][0]
        message = choice.get("message", {})
        content = message.get("content") or ""
        finish_reason = choice.get("finish_reason") or "stop"

        parsed_tools: list[ToolCall] = []
        for tc in message.get("tool_calls") or []:
            fn = tc.get("function", {})
            raw_args = fn.get("arguments", "{}")
            args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
            parsed_tools.append(
                ToolCall(
                    id=str(tc.get("id", f"call_{len(parsed_tools) + 1}")),
                    name=str(fn.get("name", "")),
                    arguments=args,
                )
            )

        raw_usage = data.get("usage") or {}
        prompt_details = raw_usage.get("prompt_tokens_details") or {}
        cached = int(
            prompt_details.get("cached_tokens", raw_usage.get("prompt_cache_hit_tokens", 0)) or 0
        )
        in_tok = int(raw_usage.get("prompt_tokens") or estimate_messages_tokens(messages))
        out_tok = int(raw_usage.get("completion_tokens") or estimate_tokens(content))

        return LLMResponse(
            content=content,
            tool_calls=parsed_tools,
            usage=TokenUsage(
                input_tokens=in_tok,
                cached_input_tokens=cached,
                output_tokens=out_tok,
            ),
            ttft_ms=round(elapsed_ms, 2),
            total_ms=round(elapsed_ms, 2),
            model=str(data.get("model") or self.model),
            finish_reason=finish_reason,
        )

    def chat_stream(
        self,
        messages: Sequence[dict[str, Any]],
        *,
        temperature: float = 0.0,
        max_tokens: int | None = None,
    ) -> Iterator[StreamChunk]:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": list(messages),
            "temperature": temperature,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens

        req = self._build_request(payload)
        t0 = time.perf_counter()
        accumulated: list[str] = []
        seen_usage: TokenUsage | None = None

        with self._open_with_retry(req) as resp:
            line_iter = (raw_line.decode("utf-8", errors="replace") for raw_line in resp)
            for event in parse_sse_lines(line_iter):
                now_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                raw_usage = event.get("usage")
                if raw_usage:
                    details = raw_usage.get("prompt_tokens_details") or {}
                    cached = int(
                        details.get("cached_tokens", raw_usage.get("prompt_cache_hit_tokens", 0))
                        or 0
                    )
                    seen_usage = TokenUsage(
                        input_tokens=int(raw_usage.get("prompt_tokens", 0)),
                        cached_input_tokens=cached,
                        output_tokens=int(raw_usage.get("completion_tokens", 0)),
                    )
                choices = event.get("choices") or []
                if not choices:
                    if seen_usage is not None:
                        yield StreamChunk(
                            delta="",
                            finish_reason="stop",
                            usage=seen_usage,
                            elapsed_ms=now_ms,
                        )
                    continue
                choice = choices[0]
                delta = (choice.get("delta") or {}).get("content") or ""
                finish_reason = choice.get("finish_reason")
                if delta:
                    accumulated.append(delta)
                if delta or finish_reason is not None:
                    yield StreamChunk(
                        delta=delta,
                        finish_reason=finish_reason,
                        usage=seen_usage if finish_reason is not None else None,
                        elapsed_ms=now_ms,
                    )

        if seen_usage is None:
            total_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            yield StreamChunk(
                delta="",
                finish_reason="stop",
                usage=TokenUsage(
                    input_tokens=estimate_messages_tokens(messages),
                    cached_input_tokens=0,
                    output_tokens=estimate_tokens("".join(accumulated)),
                ),
                elapsed_ms=total_ms,
            )


@dataclass(frozen=True, slots=True)
class MockResponseSpec:
    """Scripted response for `MockLLMClient`."""

    content: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    finish_reason: str = "stop"
    ttft_ms: float = 18.0
    total_ms: float = 42.0
    cached_input_tokens: int | None = None
    chunk_size: int = 8
    error: Exception | None = None


MockHandler = Callable[
    [list[dict[str, Any]], list[dict[str, Any]] | None, int],
    MockResponseSpec | LLMResponse | str,
]


class MockLLMClient:
    """Deterministic offline mock client supporting non-streaming, SSE streaming,
    tool calls, automatic system-prefix caching, and failure injection.
    """

    def __init__(
        self,
        model: str = "mock-gpt-4o-mini",
        *,
        responses: Sequence[MockResponseSpec | str] | None = None,
        handler: MockHandler | None = None,
        fail_codes: Sequence[int] | None = None,
        max_retries: int = 0,
        base_backoff_s: float = 0.01,
        sleep_fn: Callable[[float], None] = lambda _: None,
        enable_prefix_cache: bool = True,
        seed: int = 42,
    ) -> None:
        self.model = model
        self._queue: list[MockResponseSpec] = [
            MockResponseSpec(content=item) if isinstance(item, str) else item
            for item in (responses or [])
        ]
        self._handler = handler
        self._fail_queue: list[int] = list(fail_codes or [])
        self.max_retries = max_retries
        self.base_backoff_s = base_backoff_s
        self._sleep = sleep_fn
        self._enable_prefix_cache = enable_prefix_cache
        self._rng = random.Random(seed)
        self._seen_system_hashes: set[str] = set()
        self.call_count: int = 0
        self.retry_count: int = 0
        self.call_log: list[dict[str, Any]] = []

    def _detect_cached_tokens(self, messages: Sequence[dict[str, Any]]) -> int:
        if not self._enable_prefix_cache or not messages:
            return 0
        first = messages[0]
        if first.get("role") != "system" or not isinstance(first.get("content"), str):
            return 0
        prefix = first["content"]
        digest = hashlib.sha256(prefix.encode("utf-8")).hexdigest()
        if digest in self._seen_system_hashes:
            return estimate_tokens(prefix) + 4
        self._seen_system_hashes.add(digest)
        return 0

    def _resolve_spec(
        self,
        messages: Sequence[dict[str, Any]],
        tools: Sequence[dict[str, Any]] | None,
    ) -> LLMResponse:
        msg_list = [dict(m) for m in messages]
        tool_list = [dict(t) for t in tools] if tools else None
        self.call_count += 1
        call_idx = self.call_count
        self.call_log.append({"call_index": call_idx, "messages": msg_list, "tools": tool_list})

        if self._fail_queue:
            code = self._fail_queue.pop(0)
            if _is_retryable_status(code):
                raise RetryableLLMError(f"Simulated HTTP {code}", status_code=code)
            raise LLMClientError(f"Simulated HTTP {code}", status_code=code)

        if self._handler is not None:
            result = self._handler(msg_list, tool_list, call_idx)
        elif self._queue:
            result = self._queue.pop(0)
        else:
            last_user = next(
                (str(m.get("content", "")) for m in reversed(msg_list) if m.get("role") == "user"),
                "",
            )
            preview = last_user.strip().replace("\n", " ")[:48]
            result = MockResponseSpec(content=f"[mock:{self.model}] 已收到请求：{preview}")

        if isinstance(result, LLMResponse):
            return result
        if isinstance(result, str):
            spec = MockResponseSpec(content=result)
        else:
            spec = result

        if spec.error is not None:
            raise spec.error

        in_tokens = estimate_messages_tokens(msg_list)
        if tool_list:
            in_tokens += estimate_tokens(json.dumps(tool_list, ensure_ascii=False))
        cached = (
            spec.cached_input_tokens
            if spec.cached_input_tokens is not None
            else min(in_tokens, self._detect_cached_tokens(msg_list))
        )
        out_text = spec.content
        if spec.tool_calls:
            out_text += json.dumps(
                [{"name": tc.name, "arguments": tc.arguments} for tc in spec.tool_calls],
                ensure_ascii=False,
            )
        out_tokens = estimate_tokens(out_text)
        finish = "tool_calls" if spec.tool_calls and spec.finish_reason == "stop" else spec.finish_reason

        return LLMResponse(
            content=spec.content,
            tool_calls=list(spec.tool_calls),
            usage=TokenUsage(
                input_tokens=in_tokens,
                cached_input_tokens=cached,
                output_tokens=out_tokens,
            ),
            ttft_ms=spec.ttft_ms,
            total_ms=spec.total_ms,
            model=self.model,
            finish_reason=finish,
        )

    def chat(
        self,
        messages: Sequence[dict[str, Any]],
        *,
        tools: Sequence[dict[str, Any]] | None = None,
        temperature: float = 0.0,
        max_tokens: int | None = None,
        response_format: dict[str, Any] | None = None,
    ) -> LLMResponse:
        del temperature, max_tokens, response_format
        for attempt in range(self.max_retries + 1):
            try:
                return self._resolve_spec(messages, tools)
            except RetryableLLMError:
                if attempt >= self.max_retries:
                    raise
                self.retry_count += 1
                delay = _compute_backoff_seconds(attempt, self.base_backoff_s, 1.0, self._rng)
                self._sleep(delay)
        raise AssertionError("unreachable")

    def chat_stream(
        self,
        messages: Sequence[dict[str, Any]],
        *,
        temperature: float = 0.0,
        max_tokens: int | None = None,
    ) -> Iterator[StreamChunk]:
        """Emit synthetic SSE wire lines and parse them via the real `parse_sse_lines`."""
        resp = self.chat(messages, temperature=temperature, max_tokens=max_tokens)
        chunk_size = 10
        text = resp.content
        pieces = [text[i : i + chunk_size] for i in range(0, len(text), chunk_size)] or [""]

        wire_lines: list[str] = [": stream-open\n", "\n"]
        for piece in pieces:
            frame = {"choices": [{"index": 0, "delta": {"content": piece}, "finish_reason": None}]}
            wire_lines.append(f"data: {json.dumps(frame, ensure_ascii=False)}\n")
            wire_lines.append("\n")

        final_frame = {
            "choices": [{"index": 0, "delta": {}, "finish_reason": resp.finish_reason}],
            "usage": {
                "prompt_tokens": resp.usage.input_tokens,
                "prompt_tokens_details": {"cached_tokens": resp.usage.cached_input_tokens},
                "completion_tokens": resp.usage.output_tokens,
            },
        }
        wire_lines.append(f"data: {json.dumps(final_frame, ensure_ascii=False)}\n")
        wire_lines.append("\n")
        wire_lines.append("data: [DONE]\n")
        wire_lines.append("\n")

        step_ms = (resp.total_ms - resp.ttft_ms) / max(1, len(pieces))
        for idx, event in enumerate(parse_sse_lines(wire_lines)):
            choice = event["choices"][0]
            delta = choice["delta"].get("content", "")
            finish = choice["finish_reason"]
            elapsed = resp.ttft_ms + step_ms * idx
            usage_obj = None
            if finish is not None and "usage" in event:
                u = event["usage"]
                usage_obj = TokenUsage(
                    input_tokens=u["prompt_tokens"],
                    cached_input_tokens=u["prompt_tokens_details"]["cached_tokens"],
                    output_tokens=u["completion_tokens"],
                )
                elapsed = resp.total_ms
            yield StreamChunk(
                delta=delta,
                finish_reason=finish,
                usage=usage_obj,
                elapsed_ms=round(elapsed, 2),
            )


def configure_utf8_stdout() -> None:
    """Prevent Windows cp936/GBK encoding errors when printing Chinese or Unicode."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except OSError:
                pass


def build_client_from_args(
    *,
    live: bool,
    mock_client: MockLLMClient,
    model: str | None = None,
) -> BaseLLMClient:
    """Return a live OpenAICompatibleClient when `--live` is passed, else mock_client."""
    if not live:
        return mock_client
    return OpenAICompatibleClient(model=model)
