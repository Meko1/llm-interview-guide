"""Unit and integration tests for Lab 05: Production LLM Gateway & Judge Calibration."""

from __future__ import annotations

import contextlib
import io
import unittest

from labs.common.llm_client import DEFAULT_PRICING, MockLLMClient, MockResponseSpec
from labs.lab05_production_gateway_eval.gateway import (
    AllProvidersUnavailableError,
    BudgetExceededError,
    CachePartitionKey,
    CircuitBreaker,
    CircuitState,
    ComplexityRouter,
    GatewayRequest,
    MultiTenantCache,
    ProductionLLMGateway,
    ProviderEndpoint,
    RateLimitExceededError,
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
from labs.lab05_production_gateway_eval.run import main as lab05_main


class TestProductionGateway(unittest.TestCase):
    def test_rate_limiter_burst_and_refill(self) -> None:
        now = [0.0]
        limiter = TokenBucketRateLimiter(capacity=2, refill_per_sec=1.0, clock_fn=lambda: now[0])
        self.assertTrue(limiter.allow("t1"))
        self.assertTrue(limiter.allow("t1"))
        self.assertFalse(limiter.allow("t1"))
        now[0] += 1.1
        self.assertTrue(limiter.allow("t1"))

    def test_atomic_budget_reserve_settle_and_refund(self) -> None:
        ledger = TenantBudgetLedger(limits_usd={"t1": 0.10})
        res_id = ledger.pre_reserve("t1", 0.08)
        with self.assertRaises(BudgetExceededError):
            ledger.pre_reserve("t1", 0.03)  # only 0.02 remaining while reserved
        refund = ledger.settle(res_id, 0.025)
        self.assertAlmostEqual(refund, 0.055, places=6)
        snap = ledger.snapshot("t1")
        self.assertAlmostEqual(snap["spent_usd"], 0.025, places=6)
        self.assertAlmostEqual(snap["reserved_usd"], 0.0, places=6)
        self.assertAlmostEqual(snap["remaining_usd"], 0.075, places=6)

    def test_multitenant_cache_prevents_cross_tenant_acl_version_and_ttl_leaks(self) -> None:
        now = [10.0]
        cache = MultiTenantCache(similarity_threshold=0.75, ttl_seconds=30.0, clock_fn=lambda: now[0])
        p_a = CachePartitionKey("tenant_a", "support", "v1", "fast")
        p_b = CachePartitionKey("tenant_b", "support", "v1", "fast")
        p_a_admin = CachePartitionKey("tenant_a", "admin", "v1", "fast")
        p_a_v2 = CachePartitionKey("tenant_a", "support", "v2", "fast")

        cache.put(p_a, "硬件签收后几天内可以申请无理由全额退款？", "7天内可退", "fast-m")

        hit_exact, text_exact, _ = cache.lookup(p_a, "硬件签收后几天内可以申请无理由全额退款？")
        self.assertEqual(hit_exact, "exact")
        self.assertEqual(text_exact, "7天内可退")

        hit_sem, text_sem, sim = cache.lookup(p_a, "硬件签收几天内可以申请无理由退款？")
        self.assertEqual(hit_sem, "semantic")
        self.assertEqual(text_sem, "7天内可退")
        self.assertGreaterEqual(sim, 0.75)

        # Different tenant, ACL group, or prompt version MUST NOT hit
        for other in (p_b, p_a_admin, p_a_v2):
            ht, txt, _ = cache.lookup(other, "硬件签收后几天内可以申请无理由全额退款？")
            self.assertIsNone(ht)
            self.assertIsNone(txt)

        # TTL expiration evicts entry
        now[0] += 35.0
        ht_exp, _, _ = cache.lookup(p_a, "硬件签收后几天内可以申请无理由全额退款？")
        self.assertIsNone(ht_exp)

    def test_circuit_breaker_lifecycle_and_gateway_failover(self) -> None:
        now = [0.0]
        cb_primary = CircuitBreaker(failure_threshold=2, cooldown_s=20.0, clock_fn=lambda: now[0])
        cb_backup = CircuitBreaker(failure_threshold=2, cooldown_s=20.0, clock_fn=lambda: now[0])

        primary = MockLLMClient(
            model="p1",
            fail_codes=[503, 503],
            responses=[MockResponseSpec(content="primary-recovered")],
        )
        backup = MockLLMClient(
            model="p2",
            responses=[
                MockResponseSpec(content="from-backup-1"),
                MockResponseSpec(content="from-backup-2"),
                MockResponseSpec(content="from-backup-3"),
            ],
        )
        gw = ProductionLLMGateway(
            providers=[
                ProviderEndpoint("primary", "fast", primary, DEFAULT_PRICING["fast-tier"], cb_primary),
                ProviderEndpoint("backup", "fast", backup, DEFAULT_PRICING["fast-tier"], cb_backup),
            ]
        )

        # Two failures trip primary breaker from CLOSED -> OPEN while serving seamlessly via backup
        r1 = gw.handle(GatewayRequest("t1", "g", "v1", [{"role": "user", "content": "q1"}], bypass_cache=True))
        self.assertEqual(r1.provider_name, "backup")
        self.assertEqual(cb_primary.state, CircuitState.CLOSED)

        r2 = gw.handle(GatewayRequest("t1", "g", "v1", [{"role": "user", "content": "q2"}], bypass_cache=True))
        self.assertEqual(r2.provider_name, "backup")
        self.assertEqual(cb_primary.state, CircuitState.OPEN)

        # While OPEN, primary is skipped immediately (call_count stays 2)
        r3 = gw.handle(GatewayRequest("t1", "g", "v1", [{"role": "user", "content": "q3"}], bypass_cache=True))
        self.assertEqual(r3.provider_name, "backup")
        self.assertEqual(primary.call_count, 2)

        # After cooldown -> HALF_OPEN -> probe succeeds -> CLOSED
        now[0] += 25.0
        self.assertEqual(cb_primary.state, CircuitState.HALF_OPEN)
        r4 = gw.handle(GatewayRequest("t1", "g", "v1", [{"role": "user", "content": "q4"}], bypass_cache=True))
        self.assertEqual(r4.provider_name, "primary")
        self.assertEqual(cb_primary.state, CircuitState.CLOSED)

    def test_gateway_refunds_budget_when_all_providers_fail(self) -> None:
        ledger = TenantBudgetLedger(limits_usd={"t1": 0.50})
        failing = MockLLMClient(fail_codes=[503])
        gw = ProductionLLMGateway(
            providers=[
                ProviderEndpoint("only", "fast", failing, DEFAULT_PRICING["fast-tier"], CircuitBreaker())
            ],
            budget_ledger=ledger,
        )
        with self.assertRaises(AllProvidersUnavailableError):
            gw.handle(GatewayRequest("t1", "g", "v1", [{"role": "user", "content": "hello"}]))
        snap = ledger.snapshot("t1")
        self.assertEqual(snap["spent_usd"], 0.0)
        self.assertEqual(snap["reserved_usd"], 0.0)

    def test_gateway_rate_limit_rejection_and_complexity_router(self) -> None:
        router = ComplexityRouter(token_threshold=100)
        t_fast, _ = router.route([{"role": "user", "content": "你好"}])
        t_front, _ = router.route([{"role": "user", "content": "请做架构设计评审"}])
        self.assertEqual(t_fast, "fast")
        self.assertEqual(t_front, "frontier")

        gw = ProductionLLMGateway(
            providers=[
                ProviderEndpoint("p", "fast", MockLLMClient(), DEFAULT_PRICING["fast-tier"], CircuitBreaker())
            ],
            rate_limiter=TokenBucketRateLimiter(capacity=1, refill_per_sec=0.0),
        )
        gw.handle(GatewayRequest("t1", "g", "v1", [{"role": "user", "content": "hi"}]))
        with self.assertRaises(RateLimitExceededError):
            gw.handle(GatewayRequest("t1", "g", "v1", [{"role": "user", "content": "hi2"}]))


class TestJudgeCalibration(unittest.TestCase):
    def test_confusion_matrix_and_rogan_gladen_exact_math(self) -> None:
        # True prevalence theta = 0.60, TPR = 0.90, TNR = 0.80
        # => p_obs = 0.60 * 0.90 + 0.40 * (1 - 0.80) = 0.54 + 0.08 = 0.62
        rg = rogan_gladen_adjust(p_obs=0.62, tpr=0.90, tnr=0.80, n_prod=1000)
        self.assertFalse(rg.degenerate)
        self.assertAlmostEqual(rg.theta_hat or 0.0, 0.60, places=6)
        self.assertIsNotNone(rg.ci_low)
        self.assertIsNotNone(rg.ci_high)
        assert rg.ci_low is not None and rg.ci_high is not None
        self.assertLess(rg.ci_low, 0.60)
        self.assertGreater(rg.ci_high, 0.60)

        # Clamping outside [0, 1]
        rg_hi = rogan_gladen_adjust(p_obs=0.98, tpr=0.90, tnr=0.80)
        self.assertEqual(rg_hi.theta_hat, 1.0)
        self.assertIsNotNone(rg_hi.warning)

        # Degenerate judge: TPR + TNR <= 1
        rg_deg = rogan_gladen_adjust(p_obs=0.5, tpr=0.55, tnr=0.45)
        self.assertTrue(rg_deg.degenerate)
        self.assertIsNone(rg_deg.theta_hat)
        self.assertIn("Degenerate", rg_deg.warning or "")

        cm = confusion_from_labels([1, 1, 1, 0, 0], [1, 1, 0, 1, 0])
        self.assertEqual((cm.tp, cm.fp, cm.tn, cm.fn), (2, 1, 1, 1))
        self.assertAlmostEqual(cm.tpr, 2 / 3, places=6)
        self.assertAlmostEqual(cm.tnr, 0.5, places=6)

    def test_cohens_kappa(self) -> None:
        self.assertEqual(cohens_kappa([1, 0, 1, 0], [1, 0, 1, 0]), 1.0)
        # Balanced independent agreement: p_o = 0.5, p_e = 0.5 => kappa = 0.0
        self.assertEqual(cohens_kappa([1, 1, 0, 0], [1, 0, 1, 0]), 0.0)
        # Degenerate all-ones identical labels
        self.assertEqual(cohens_kappa([1, 1, 1], [1, 1, 1]), 1.0)

    def test_pass_at_k_and_pass_hat_k(self) -> None:
        # Exact combinatorial: n=5, c=2, k=2 -> C(3,2)/C(5,2) = 3/10 => pass@2 = 0.7
        self.assertAlmostEqual(pass_at_k_exact(5, 2, 2), 0.7, places=6)
        # pass^2 = C(2,2)/C(5,2) = 1/10 = 0.1
        self.assertAlmostEqual(pass_hat_k_exact(5, 2, 2), 0.1, places=6)
        # If n - c < k, at least one success guaranteed
        self.assertEqual(pass_at_k_exact(5, 4, 2), 1.0)
        # If c < k, all-k-success impossible
        self.assertEqual(pass_hat_k_exact(5, 1, 2), 0.0)

        # Independent formulas
        self.assertAlmostEqual(pass_at_k_independent(0.8, 3), 1 - 0.2**3, places=6)
        self.assertAlmostEqual(pass_hat_k_independent(0.8, 3), 0.8**3, places=6)

    def test_cli_mock_runs_cleanly(self) -> None:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = lab05_main(["--mock"])
        self.assertEqual(code, 0)
        self.assertIn("FinOps Cost Ledger", buf.getvalue())
        self.assertIn("Rogan-Gladen", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
