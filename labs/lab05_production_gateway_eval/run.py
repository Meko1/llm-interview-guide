"""CLI entry point for Lab 05: Production LLM Gateway & Judge Calibration.

Run offline:
    python -m labs.lab05_production_gateway_eval.run --mock

Run with a live primary fast-tier provider wrapped inside the gateway:
    OPENAI_API_KEY=... python -m labs.lab05_production_gateway_eval.run --live
"""

from __future__ import annotations

import argparse
from typing import Sequence

from labs.common.llm_client import (
    DEFAULT_PRICING,
    MockLLMClient,
    MockResponseSpec,
    OpenAICompatibleClient,
    configure_utf8_stdout,
)
from labs.lab05_production_gateway_eval.gateway import (
    BudgetExceededError,
    CircuitBreaker,
    ComplexityRouter,
    GatewayRequest,
    MultiTenantCache,
    PrefixCacheTracker,
    ProductionLLMGateway,
    ProviderEndpoint,
    TenantBudgetLedger,
    TokenBucketRateLimiter,
)
from labs.lab05_production_gateway_eval.judge_calibration import (
    cohens_kappa,
    confusion_from_labels,
    pass_at_k_exact,
    pass_at_k_independent,
    pass_hat_k_exact,
    pass_hat_k_independent,
    rogan_gladen_adjust,
)


def _run_gateway_demo(live: bool) -> None:
    fake_now = [100.0]

    def clock() -> float:
        return fake_now[0]

    fast_primary_client = (
        OpenAICompatibleClient()
        if live
        else MockLLMClient(
            model="fast-primary-mini",
            responses=[
                MockResponseSpec(content="签收 7 个自然日内且外箱封条完整可申请全额无理由退款。"),
                MockResponseSpec(content="Tenant B 定制集群可用性目标为 99.98%。"),
                MockResponseSpec(content="生产 API Key 建议每 90 天轮换一次，支持 48 小时双活过渡。"),
            ],
        )
    )
    fast_backup_client = MockLLMClient(
        model="fast-secondary-backup",
        responses=[MockResponseSpec(content="[备援节点] 已通过二级厂商完成降级响应。")],
    )
    # Frontier primary fails twice (503) to trip its circuit breaker and trigger automatic failover!
    frontier_primary_client = MockLLMClient(
        model="frontier-primary-pro",
        fail_codes=[503, 503],
        responses=[MockResponseSpec(content="[主节点恢复] 半开探测通过，恢复服务。")],
    )
    frontier_backup_client = MockLLMClient(
        model="frontier-backup-pro",
        responses=[
            MockResponseSpec(
                content="[备援 Frontier] 根因分析：上游连接池未启用 keep-alive，建议先限流并开启连接复用。"
            ),
            MockResponseSpec(
                content="[备援 Frontier] 架构设计评审：主备网关已开启熔断摘除，当前直接命中备援节点。"
            ),
        ],
    )

    fast_primary_cb = CircuitBreaker(failure_threshold=2, cooldown_s=30.0, clock_fn=clock)
    frontier_primary_cb = CircuitBreaker(failure_threshold=2, cooldown_s=30.0, clock_fn=clock)

    gateway = ProductionLLMGateway(
        providers=[
            ProviderEndpoint(
                name="fast-primary",
                tier="fast",
                client=fast_primary_client,
                pricing=DEFAULT_PRICING["fast-tier"],
                breaker=fast_primary_cb,
            ),
            ProviderEndpoint(
                name="fast-backup",
                tier="fast",
                client=fast_backup_client,
                pricing=DEFAULT_PRICING["fast-tier"],
                breaker=CircuitBreaker(failure_threshold=2, cooldown_s=30.0, clock_fn=clock),
            ),
            ProviderEndpoint(
                name="frontier-primary",
                tier="frontier",
                client=frontier_primary_client,
                pricing=DEFAULT_PRICING["frontier-tier"],
                breaker=frontier_primary_cb,
            ),
            ProviderEndpoint(
                name="frontier-backup",
                tier="frontier",
                client=frontier_backup_client,
                pricing=DEFAULT_PRICING["frontier-tier"],
                breaker=CircuitBreaker(failure_threshold=2, cooldown_s=30.0, clock_fn=clock),
            ),
        ],
        rate_limiter=TokenBucketRateLimiter(capacity=20, refill_per_sec=5, clock_fn=clock),
        budget_ledger=TenantBudgetLedger(
            limits_usd={"tenant_a": 0.05, "tenant_b": 0.05, "tenant_tiny": 0.00001}
        ),
        cache=MultiTenantCache(similarity_threshold=0.75, ttl_seconds=60.0, clock_fn=clock),
        prefix_tracker=PrefixCacheTracker(),
        router=ComplexityRouter(token_threshold=240),
    )

    sys_prompt = "你是企业级技术支持助手，仅依据授权知识作答，语言简洁克制。"

    print("[1] Gateway Caching, Tenant Isolation, Prefix Cache & Failover")
    # Req 1: Tenant A miss -> fast-primary
    r1 = gateway.handle(
        GatewayRequest(
            tenant_id="tenant_a",
            acl_group="support",
            prompt_version="v2",
            messages=[
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": "硬件签收后几天内可以申请无理由全额退款？"},
            ],
        )
    )
    print(f"  Req 1 (tenant_a cold)     : provider={r1.provider_name:<15} cache={r1.cache_status:<8} cost={r1.cost_usd:.6f} USD")

    # Req 2: Tenant A semantic paraphrase -> semantic cache HIT!
    r2 = gateway.handle(
        GatewayRequest(
            tenant_id="tenant_a",
            acl_group="support",
            prompt_version="v2",
            messages=[
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": "硬件签收几天内可以申请无理由退款？"},
            ],
        )
    )
    print(
        f"  Req 2 (tenant_a semantic) : provider={r2.provider_name:<15} cache={r2.cache_status:<8} "
        f"sim={r2.cache_similarity:.3f} cost={r2.cost_usd:.6f} USD"
    )

    # Req 3: Tenant B asks identical question -> MUST MISS cache (strict tenant partition!)
    r3 = gateway.handle(
        GatewayRequest(
            tenant_id="tenant_b",
            acl_group="support",
            prompt_version="v2",
            messages=[
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": "硬件签收后几天内可以申请无理由全额退款？"},
            ],
        )
    )
    print(
        f"  Req 3 (tenant_b isolated) : provider={r3.provider_name:<15} cache={r3.cache_status:<8} "
        f"prefix_hit={r3.prefix_cache_hit} (no cross-tenant leak)"
    )

    # Req 4: Tenant A different question -> Prefix Cache HIT on shared system prompt
    r4 = gateway.handle(
        GatewayRequest(
            tenant_id="tenant_a",
            acl_group="support",
            prompt_version="v2",
            messages=[
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": "生产环境 API Key 轮换周期和双活过渡期多久？"},
            ],
        )
    )
    print(
        f"  Req 4 (prefix cache hit)  : provider={r4.provider_name:<15} prefix_hit={r4.prefix_cache_hit} "
        f"cached_in={r4.usage.cached_input_tokens}/{r4.usage.input_tokens}"
    )

    # Req 5 & 6: Complex query routes to frontier -> primary fails twice -> OPEN circuit -> failover
    r5 = gateway.handle(
        GatewayRequest(
            tenant_id="tenant_a",
            acl_group="engineering",
            prompt_version="v2",
            messages=[
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": "请对 ERR-4209 连接耗尽故障做根因分析并给出排障步骤。"},
            ],
        )
    )
    cb_after_r5 = frontier_primary_cb.state.value
    r6 = gateway.handle(
        GatewayRequest(
            tenant_id="tenant_a",
            acl_group="engineering",
            prompt_version="v2",
            messages=[
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": "请评审高并发网关架构设计的熔断与降级策略。"},
            ],
            bypass_cache=True,
        )
    )
    cb_after_r6 = frontier_primary_cb.state.value
    print(
        f"  Req 5 (frontier failover) : tier={r5.tier:<8} provider={r5.provider_name:<15} "
        f"failovers={r5.failover_attempts} primary_cb={cb_after_r5}"
    )
    print(
        f"  Req 6 (cb tripped -> OPEN): tier={r6.tier:<8} provider={r6.provider_name:<15} "
        f"failovers={r6.failover_attempts} primary_cb={cb_after_r6}"
    )

    # Req 7: Over-budget tenant rejected BEFORE upstream call
    try:
        gateway.handle(
            GatewayRequest(
                tenant_id="tenant_tiny",
                acl_group="support",
                prompt_version="v2",
                messages=[{"role": "user", "content": "请帮忙做一次复杂系统架构设计评审。"}],
                max_output_tokens=1000,
            )
        )
        budget_msg = "UNEXPECTED_ALLOW"
    except BudgetExceededError as exc:
        budget_msg = f"BLOCKED ({exc})"
    print(f"  Req 7 (atomic budget cap) : {budget_msg}")
    print()

    print("[2] FinOps Cost Ledger (Grouped by Tenant & Tier)")
    print(f"  {'Tenant':<10} | {'Tier':<8} | {'Reqs':>4} | {'CacheHit':>8} | {'InTok':>6} | {'CachedIn':>8} | {'OutTok':>6} | {'Cost USD':>10}")
    print(f"  {'-'*10}-+-{'-'*8}-+-{'-'*4}-+-{'-'*8}-+-{'-'*6}-+-{'-'*8}-+-{'-'*6}-+-{'-'*10}")
    for row in gateway.finops_summary():
        print(
            f"  {row['tenant_id']:<10} | {row['tier']:<8} | {row['requests']:>4d} | {row['cache_hits']:>8d} | "
            f"{row['input_tokens']:>6d} | {row['cached_input_tokens']:>8d} | {row['output_tokens']:>6d} | {row['cost_usd']:>10.6f}"
        )
    print()


def _run_judge_calibration_demo() -> None:
    print("[3] LLM-as-a-Judge Statistical Calibration (Rogan-Gladen & Cohen's Kappa)")
    # 50 human-labeled calibration samples: 35 true pass, 15 true fail
    # Lenient judge misses 5 failures (FP=5, TN=10 -> TNR=66.7%) and catches 32 passes (TP=32, FN=3 -> TPR=91.4%)
    human = [1] * 35 + [0] * 15
    judge = [1] * 32 + [0] * 3 + [1] * 5 + [0] * 10
    cm = confusion_from_labels(human, judge)
    kappa = cohens_kappa(human, judge)

    # Online production judge observes 72.0% raw pass rate over N=1000 traces
    rg = rogan_gladen_adjust(
        p_obs=0.72,
        tpr=cm.tpr,
        tnr=cm.tnr,
        n_prod=1000,
        n_cal_pos=cm.tp + cm.fn,
        n_cal_neg=cm.tn + cm.fp,
    )
    print(
        f"  Calibration (N={cm.total}) : TP={cm.tp}, FP={cm.fp}, TN={cm.tn}, FN={cm.fn} | "
        f"TPR={cm.tpr:.3f}, TNR={cm.tnr:.3f}, F1={cm.f1:.3f}, Kappa={kappa:.3f}"
    )
    print(
        f"  Online Raw p_obs     : {rg.p_observed:.3f} (72.0% raw Judge pass rate over N=1000)"
    )
    print(
        f"  Rogan-Gladen theta   : {rg.theta_hat:.3f} (true pass rate = {rg.theta_hat*100:.1f}%, "
        f"95% CI [{rg.ci_low:.3f}, {rg.ci_high:.3f}], bias={(rg.p_observed - rg.theta_hat)*100:+.1f} pp)"
    )
    degenerate = rogan_gladen_adjust(p_obs=0.70, tpr=0.60, tnr=0.40)
    print(f"  Degenerate Check     : degenerate={degenerate.degenerate} | {degenerate.warning}")
    print()

    print("[4] Agent Reliability: pass@k (Any Success) vs pass^k (All Consistent)")
    p = 0.80
    n_samples, c_pass = 10, 8
    print(f"  Single-trial success p={p:.2f} (combinatorial sample: n={n_samples}, c={c_pass})")
    print(
        f"  {'k':>3} | {'pass@k (indep)':>14} | {'pass@k (exact)':>14} | {'pass^k (indep)':>14} | {'pass^k (exact)':>14}"
    )
    print(f"  {'-'*3}-+-{'-'*14}-+-{'-'*14}-+-{'-'*14}-+-{'-'*14}")
    for k in (1, 3, 5, 8):
        print(
            f"  {k:>3d} | {pass_at_k_independent(p, k):>14.4f} | {pass_at_k_exact(n_samples, c_pass, k):>14.4f} | "
            f"{pass_hat_k_independent(p, k):>14.4f} | {pass_hat_k_exact(n_samples, c_pass, k):>14.4f}"
        )


def main(argv: Sequence[str] | None = None) -> int:
    configure_utf8_stdout()
    parser = argparse.ArgumentParser(description="Lab 05: Production LLM Gateway & Judge Calibration")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--mock", action="store_true", help="Run deterministic offline mock mode (default)")
    mode.add_argument("--live", action="store_true", help="Use live OpenAI-compatible API as fast-primary")
    args = parser.parse_args(argv)

    mode_label = "LIVE (fast-primary) + MOCK (fallback/eval)" if args.live else "MOCK"
    print(f"=== Lab 05: Production Gateway, FinOps & Judge Calibration [{mode_label}] ===")
    print()
    _run_gateway_demo(live=args.live)
    _run_judge_calibration_demo()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
