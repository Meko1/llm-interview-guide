"""Production LLM Gateway simulator with rate limit, atomic budget, caching, routing, and failover."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from enum import Enum
import hashlib
import math
import re
import threading
import time
from typing import Any, Callable, Sequence

from labs.common.llm_client import (
    DEFAULT_PRICING,
    BaseLLMClient,
    LLMClientError,
    ModelPricing,
    TokenUsage,
    compute_cost_usd,
    estimate_messages_tokens,
    estimate_tokens,
)


class RateLimitExceededError(RuntimeError):
    """Raised when a tenant exhausts its token bucket."""


class BudgetExceededError(RuntimeError):
    """Raised when pre-reservation would breach a tenant's USD budget cap."""


class AllProvidersUnavailableError(RuntimeError):
    """Raised when every provider in the routed tier fails or has an OPEN circuit."""


class TokenBucketRateLimiter:
    """Thread-safe per-tenant token bucket rate limiter."""

    def __init__(
        self,
        capacity: float = 5.0,
        refill_per_sec: float = 1.0,
        *,
        clock_fn: Callable[[], float] = time.monotonic,
    ) -> None:
        self.capacity = capacity
        self.refill_per_sec = refill_per_sec
        self._clock = clock_fn
        self._lock = threading.Lock()
        self._buckets: dict[str, tuple[float, float]] = {}

    def allow(self, tenant_id: str, tokens: float = 1.0) -> bool:
        now = self._clock()
        with self._lock:
            avail, last_ts = self._buckets.get(tenant_id, (self.capacity, now))
            elapsed = max(0.0, now - last_ts)
            avail = min(self.capacity, avail + elapsed * self.refill_per_sec)
            if avail < tokens:
                self._buckets[tenant_id] = (avail, now)
                return False
            self._buckets[tenant_id] = (avail - tokens, now)
            return True


@dataclass(slots=True)
class _TenantBudgetState:
    limit_usd: float
    spent_usd: float = 0.0
    reserved_usd: float = 0.0


class TenantBudgetLedger:
    """Atomic per-tenant USD budget pre-reservation and post-call actual settlement."""

    def __init__(self, limits_usd: dict[str, float] | None = None, default_limit_usd: float = 1.0) -> None:
        self._lock = threading.Lock()
        self.default_limit_usd = default_limit_usd
        self._tenants: dict[str, _TenantBudgetState] = {
            tid: _TenantBudgetState(limit_usd=lim) for tid, lim in (limits_usd or {}).items()
        }
        self._reservations: dict[str, tuple[str, float]] = {}
        self._seq = 0

    def set_limit(self, tenant_id: str, limit_usd: float) -> None:
        with self._lock:
            state = self._tenants.get(tenant_id)
            if state is None:
                self._tenants[tenant_id] = _TenantBudgetState(limit_usd=limit_usd)
            else:
                state.limit_usd = limit_usd

    def pre_reserve(self, tenant_id: str, estimated_usd: float) -> str:
        """Atomically hold `estimated_usd` before forwarding a request to an upstream LLM."""
        with self._lock:
            state = self._tenants.setdefault(
                tenant_id, _TenantBudgetState(limit_usd=self.default_limit_usd)
            )
            remaining = state.limit_usd - (state.spent_usd + state.reserved_usd)
            if estimated_usd > remaining + 1e-12:
                raise BudgetExceededError(
                    f"Tenant '{tenant_id}' budget exceeded: need {estimated_usd:.6f} USD, "
                    f"remaining {remaining:.6f} USD"
                )
            state.reserved_usd += estimated_usd
            self._seq += 1
            res_id = f"res-{self._seq:05d}"
            self._reservations[res_id] = (tenant_id, estimated_usd)
            return res_id

    def settle(self, reservation_id: str, actual_usd: float) -> float:
        """Release the reservation, record `actual_usd`, and return refunded delta."""
        with self._lock:
            entry = self._reservations.pop(reservation_id, None)
            if entry is None:
                raise KeyError(f"Unknown or already settled reservation: {reservation_id}")
            tenant_id, reserved = entry
            state = self._tenants[tenant_id]
            state.reserved_usd = max(0.0, state.reserved_usd - reserved)
            state.spent_usd += actual_usd
            return round(reserved - actual_usd, 8)

    def snapshot(self, tenant_id: str) -> dict[str, float]:
        with self._lock:
            state = self._tenants.get(
                tenant_id, _TenantBudgetState(limit_usd=self.default_limit_usd)
            )
            return {
                "limit_usd": round(state.limit_usd, 8),
                "spent_usd": round(state.spent_usd, 8),
                "reserved_usd": round(state.reserved_usd, 8),
                "remaining_usd": round(
                    max(0.0, state.limit_usd - state.spent_usd - state.reserved_usd), 8
                ),
            }


@dataclass(frozen=True, slots=True)
class CachePartitionKey:
    """Strict security & freshness partition key preventing cross-tenant/ACL cache leaks."""

    tenant_id: str
    acl_group: str
    prompt_version: str
    model_tier: str


@dataclass(slots=True)
class _CacheEntry:
    exact_hash: str
    query_text: str
    vector: dict[str, float]
    response_text: str
    model: str
    expires_at: float


_CJK_RE = re.compile(r"[\u4e00-\u9fff]+")
_WORD_RE = re.compile(r"[A-Za-z0-9]+(?:[-_.][A-Za-z0-9]+)*")


def _embed_text_unit(text: str) -> dict[str, float]:
    """Zero-dependency normalized char-bigram + word vector for semantic cache similarity."""
    counts: dict[str, float] = defaultdict(float)
    lowered = text.lower().strip()
    for w in _WORD_RE.findall(lowered):
        counts[f"w:{w}"] += 1.2
    for run in _CJK_RE.findall(text):
        for i in range(len(run)):
            counts[f"c1:{run[i]}"] += 0.5
            if i + 1 < len(run):
                counts[f"c2:{run[i:i+2]}"] += 1.0
    norm = math.sqrt(sum(v * v for v in counts.values()))
    if norm <= 0.0:
        return {}
    return {k: v / norm for k, v in counts.items()}


def _cosine(a: dict[str, float], b: dict[str, float]) -> float:
    if len(a) > len(b):
        a, b = b, a
    return sum(v * b[k] for k, v in a.items() if k in b)


class MultiTenantCache:
    """Exact + cosine Semantic Cache strictly partitioned by `(tenant, acl, prompt_ver, tier)`."""

    def __init__(
        self,
        *,
        similarity_threshold: float = 0.82,
        ttl_seconds: float = 300.0,
        clock_fn: Callable[[], float] = time.monotonic,
    ) -> None:
        self.similarity_threshold = similarity_threshold
        self.ttl_seconds = ttl_seconds
        self._clock = clock_fn
        self._exact: dict[tuple[CachePartitionKey, str], _CacheEntry] = {}
        self._partitions: dict[CachePartitionKey, list[_CacheEntry]] = defaultdict(list)

    @staticmethod
    def _hash_query(query_text: str) -> str:
        norm = " ".join(query_text.strip().split())
        return hashlib.sha256(norm.encode("utf-8")).hexdigest()

    def _evict_expired(self, partition: CachePartitionKey, now: float) -> None:
        entries = self._partitions.get(partition)
        if not entries:
            return
        alive: list[_CacheEntry] = []
        for entry in entries:
            if entry.expires_at > now:
                alive.append(entry)
            else:
                self._exact.pop((partition, entry.exact_hash), None)
        self._partitions[partition] = alive

    def lookup(
        self, partition: CachePartitionKey, query_text: str
    ) -> tuple[str | None, str | None, float]:
        """Return `(cache_hit_type, cached_text, similarity)` where hit_type is `exact|semantic|None`."""
        now = self._clock()
        self._evict_expired(partition, now)

        q_hash = self._hash_query(query_text)
        exact = self._exact.get((partition, q_hash))
        if exact is not None and exact.expires_at > now:
            return "exact", exact.response_text, 1.0

        q_vec = _embed_text_unit(query_text)
        if not q_vec:
            return None, None, 0.0

        best_sim = 0.0
        best_entry: _CacheEntry | None = None
        for entry in self._partitions.get(partition, ()):
            sim = _cosine(q_vec, entry.vector)
            if sim > best_sim:
                best_sim = sim
                best_entry = entry

        if best_entry is not None and best_sim >= self.similarity_threshold:
            return "semantic", best_entry.response_text, round(best_sim, 4)
        return None, None, round(best_sim, 4)

    def put(
        self,
        partition: CachePartitionKey,
        query_text: str,
        response_text: str,
        model: str,
        *,
        ttl_seconds: float | None = None,
    ) -> None:
        now = self._clock()
        ttl = self.ttl_seconds if ttl_seconds is None else ttl_seconds
        q_hash = self._hash_query(query_text)
        entry = _CacheEntry(
            exact_hash=q_hash,
            query_text=query_text,
            vector=_embed_text_unit(query_text),
            response_text=response_text,
            model=model,
            expires_at=now + ttl,
        )
        self._exact[(partition, q_hash)] = entry
        self._partitions[partition].append(entry)


class PrefixCacheTracker:
    """Tracks shared leading system-message prefixes per `(provider, model)`."""

    def __init__(self) -> None:
        self._seen_prefixes: set[tuple[str, str]] = set()
        self.hits: int = 0
        self.misses: int = 0

    def evaluate_prefix(
        self, provider_key: str, messages: Sequence[dict[str, Any]]
    ) -> tuple[bool, int]:
        """Return `(prefix_hit, cached_prefix_tokens)` for leading system instructions."""
        if not messages or messages[0].get("role") != "system":
            self.misses += 1
            return False, 0
        sys_text = str(messages[0].get("content", ""))
        if not sys_text:
            self.misses += 1
            return False, 0
        digest = hashlib.sha256(sys_text.encode("utf-8")).hexdigest()[:24]
        key = (provider_key, digest)
        prefix_tokens = estimate_tokens(sys_text) + 4
        if key in self._seen_prefixes:
            self.hits += 1
            return True, prefix_tokens
        self._seen_prefixes.add(key)
        self.misses += 1
        return False, 0


class ComplexityRouter:
    """Routes incoming requests to `fast` vs `frontier` model tier."""

    _COMPLEX_KEYWORDS: tuple[str, ...] = (
        "架构设计",
        "根因分析",
        "多步推理",
        "合同审查",
        "代码重构",
        "sql",
        "architecture",
        "root cause",
        "proof",
    )

    def __init__(self, *, token_threshold: int = 240) -> None:
        self.token_threshold = token_threshold

    def route(
        self,
        messages: Sequence[dict[str, Any]],
        *,
        explicit_tier: str | None = None,
        tool_count: int = 0,
    ) -> tuple[str, str]:
        if explicit_tier in ("fast", "frontier"):
            return explicit_tier, "explicit_override"
        in_tokens = estimate_messages_tokens(messages)
        user_text = " ".join(
            str(m.get("content", "")) for m in messages if m.get("role") == "user"
        ).lower()
        if tool_count >= 3:
            return "frontier", f"tool_count={tool_count}>=3"
        if in_tokens >= self.token_threshold:
            return "frontier", f"input_tokens={in_tokens}>={self.token_threshold}"
        for kw in self._COMPLEX_KEYWORDS:
            if kw in user_text:
                return "frontier", f"complexity_keyword='{kw}'"
        return "fast", f"lightweight_request(tokens={in_tokens})"


class CircuitState(str, Enum):
    CLOSED = "CLOSED"
    OPEN = "OPEN"
    HALF_OPEN = "HALF_OPEN"


class CircuitBreaker:
    """Standard CLOSED -> OPEN -> HALF_OPEN circuit breaker with injectable clock."""

    def __init__(
        self,
        *,
        failure_threshold: int = 2,
        cooldown_s: float = 30.0,
        clock_fn: Callable[[], float] = time.monotonic,
    ) -> None:
        self.failure_threshold = failure_threshold
        self.cooldown_s = cooldown_s
        self._clock = clock_fn
        self._state = CircuitState.CLOSED
        self._consecutive_failures = 0
        self._opened_at = 0.0

    @property
    def state(self) -> CircuitState:
        if self._state == CircuitState.OPEN:
            if self._clock() - self._opened_at >= self.cooldown_s:
                self._state = CircuitState.HALF_OPEN
        return self._state

    def allow_request(self) -> bool:
        st = self.state
        return st in (CircuitState.CLOSED, CircuitState.HALF_OPEN)

    def record_success(self) -> None:
        self._consecutive_failures = 0
        self._state = CircuitState.CLOSED

    def record_failure(self) -> None:
        self._consecutive_failures += 1
        if self._state == CircuitState.HALF_OPEN or self._consecutive_failures >= self.failure_threshold:
            self._state = CircuitState.OPEN
            self._opened_at = self._clock()


@dataclass
class ProviderEndpoint:
    """Named upstream provider paired with its pricing table and circuit breaker."""

    name: str
    tier: str  # "fast" | "frontier"
    client: BaseLLMClient
    pricing: ModelPricing
    breaker: CircuitBreaker


@dataclass(frozen=True, slots=True)
class GatewayRequest:
    """Structured request entering `ProductionLLMGateway`."""

    tenant_id: str
    acl_group: str
    prompt_version: str
    messages: list[dict[str, Any]]
    explicit_tier: str | None = None
    max_output_tokens: int = 256
    tool_count: int = 0
    bypass_cache: bool = False


@dataclass(frozen=True, slots=True)
class GatewayResponse:
    """Normalized gateway response carrying routing, cache, failover, and FinOps metadata."""

    content: str
    tier: str
    route_reason: str
    provider_name: str
    model: str
    cache_status: str  # "exact" | "semantic" | "miss"
    cache_similarity: float
    prefix_cache_hit: bool
    usage: TokenUsage
    cost_usd: float
    refunded_reservation_usd: float
    failover_attempts: int


class ProductionLLMGateway:
    """End-to-end LLM Gateway combining rate limit, atomic budget, caching, routing, and failover."""

    def __init__(
        self,
        providers: Sequence[ProviderEndpoint],
        *,
        rate_limiter: TokenBucketRateLimiter | None = None,
        budget_ledger: TenantBudgetLedger | None = None,
        cache: MultiTenantCache | None = None,
        prefix_tracker: PrefixCacheTracker | None = None,
        router: ComplexityRouter | None = None,
    ) -> None:
        self.providers_by_tier: dict[str, list[ProviderEndpoint]] = defaultdict(list)
        for p in providers:
            self.providers_by_tier[p.tier].append(p)
        self.rate_limiter = rate_limiter or TokenBucketRateLimiter(capacity=20, refill_per_sec=5)
        self.budget_ledger = budget_ledger or TenantBudgetLedger(default_limit_usd=5.0)
        self.cache = cache or MultiTenantCache()
        self.prefix_tracker = prefix_tracker or PrefixCacheTracker()
        self.router = router or ComplexityRouter()
        self.ledger_rows: list[dict[str, Any]] = []

    @staticmethod
    def _extract_user_query(messages: Sequence[dict[str, Any]]) -> str:
        return "\n".join(str(m.get("content", "")) for m in messages if m.get("role") == "user")

    def handle(self, req: GatewayRequest) -> GatewayResponse:
        if not self.rate_limiter.allow(req.tenant_id):
            raise RateLimitExceededError(f"Tenant '{req.tenant_id}' exceeded rate limit")

        tier, route_reason = self.router.route(
            req.messages, explicit_tier=req.explicit_tier, tool_count=req.tool_count
        )
        candidates = self.providers_by_tier.get(tier) or []
        if not candidates:
            raise AllProvidersUnavailableError(f"No providers registered for tier '{tier}'")

        partition = CachePartitionKey(
            tenant_id=req.tenant_id,
            acl_group=req.acl_group,
            prompt_version=req.prompt_version,
            model_tier=tier,
        )
        query_text = self._extract_user_query(req.messages)

        if not req.bypass_cache:
            hit_type, cached_text, sim = self.cache.lookup(partition, query_text)
            if hit_type is not None and cached_text is not None:
                self.ledger_rows.append(
                    {
                        "tenant_id": req.tenant_id,
                        "tier": tier,
                        "provider": "cache",
                        "cache_status": hit_type,
                        "cost_usd": 0.0,
                        "input_tokens": 0,
                        "cached_input_tokens": 0,
                        "output_tokens": 0,
                    }
                )
                return GatewayResponse(
                    content=cached_text,
                    tier=tier,
                    route_reason=route_reason,
                    provider_name="cache",
                    model=f"{tier}-cache",
                    cache_status=hit_type,
                    cache_similarity=sim,
                    prefix_cache_hit=False,
                    usage=TokenUsage(0, 0, 0),
                    cost_usd=0.0,
                    refunded_reservation_usd=0.0,
                    failover_attempts=0,
                )

        # Worst-case atomic budget pre-reservation using primary provider pricing
        est_in = estimate_messages_tokens(req.messages)
        primary_pricing = candidates[0].pricing
        est_cost = compute_cost_usd(
            TokenUsage(input_tokens=est_in, cached_input_tokens=0, output_tokens=req.max_output_tokens),
            primary_pricing,
        )
        reservation_id = self.budget_ledger.pre_reserve(req.tenant_id, est_cost)

        failover_attempts = 0
        last_error: Exception | None = None
        for idx, endpoint in enumerate(candidates):
            if not endpoint.breaker.allow_request():
                failover_attempts += 1
                continue
            try:
                prefix_hit, prefix_tokens = self.prefix_tracker.evaluate_prefix(
                    endpoint.name, req.messages
                )
                llm_resp = endpoint.client.chat(
                    req.messages, temperature=0.0, max_tokens=req.max_output_tokens
                )
                endpoint.breaker.record_success()
                cached_tok = max(
                    llm_resp.usage.cached_input_tokens,
                    min(llm_resp.usage.input_tokens, prefix_tokens if prefix_hit else 0),
                )
                effective_usage = TokenUsage(
                    input_tokens=llm_resp.usage.input_tokens,
                    cached_input_tokens=cached_tok,
                    output_tokens=llm_resp.usage.output_tokens,
                )
                actual_cost = compute_cost_usd(effective_usage, endpoint.pricing)
                refunded = self.budget_ledger.settle(reservation_id, actual_cost)

                if not req.bypass_cache:
                    self.cache.put(partition, query_text, llm_resp.content, llm_resp.model)

                self.ledger_rows.append(
                    {
                        "tenant_id": req.tenant_id,
                        "tier": tier,
                        "provider": endpoint.name,
                        "cache_status": "miss",
                        "cost_usd": actual_cost,
                        "input_tokens": effective_usage.input_tokens,
                        "cached_input_tokens": effective_usage.cached_input_tokens,
                        "output_tokens": effective_usage.output_tokens,
                    }
                )
                return GatewayResponse(
                    content=llm_resp.content,
                    tier=tier,
                    route_reason=route_reason,
                    provider_name=endpoint.name,
                    model=llm_resp.model,
                    cache_status="miss",
                    cache_similarity=0.0,
                    prefix_cache_hit=prefix_hit,
                    usage=effective_usage,
                    cost_usd=actual_cost,
                    refunded_reservation_usd=refunded,
                    failover_attempts=failover_attempts + (1 if idx > 0 and failover_attempts == 0 else 0),
                )
            except (LLMClientError, RuntimeError) as exc:
                endpoint.breaker.record_failure()
                last_error = exc
                failover_attempts += 1

        # All providers failed -> settle actual spend to 0.0 so full reservation is refunded
        self.budget_ledger.settle(reservation_id, 0.0)
        raise AllProvidersUnavailableError(
            f"All providers failed for tier '{tier}': {last_error}"
        ) from last_error

    def finops_summary(self) -> list[dict[str, Any]]:
        """Aggregate requests, cache hits, tokens, and USD spend grouped by `(tenant, tier)`."""
        grouped: dict[tuple[str, str], dict[str, Any]] = {}
        for row in self.ledger_rows:
            key = (row["tenant_id"], row["tier"])
            bucket = grouped.setdefault(
                key,
                {
                    "tenant_id": row["tenant_id"],
                    "tier": row["tier"],
                    "requests": 0,
                    "cache_hits": 0,
                    "input_tokens": 0,
                    "cached_input_tokens": 0,
                    "output_tokens": 0,
                    "cost_usd": 0.0,
                },
            )
            bucket["requests"] += 1
            if row["cache_status"] in ("exact", "semantic"):
                bucket["cache_hits"] += 1
            bucket["input_tokens"] += row["input_tokens"]
            bucket["cached_input_tokens"] += row["cached_input_tokens"]
            bucket["output_tokens"] += row["output_tokens"]
            bucket["cost_usd"] = round(bucket["cost_usd"] + row["cost_usd"], 8)
        return sorted(grouped.values(), key=lambda r: (r["tenant_id"], r["tier"]))
