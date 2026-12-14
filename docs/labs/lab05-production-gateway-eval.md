---
title: "Lab 05: 生产模型网关、FinOps 治理与 Judge 统计校准"
stage: 动手实验
difficulty: 精通
readingTime: 22 分钟
prerequisites:
  - text: L4-02 生产评测与 Judge 校准
    link: /learn/l4-mastery/02-production-evals-judge
  - text: L4-03 OWASP 2026 安全与治理
    link: /learn/l4-mastery/03-security-owasp-governance
  - text: L4-06 高可用网关、观测与 FinOps
    link: /learn/l4-mastery/06-reliability-observability-finops
outcomes:
  - 掌握多租户 LLM 网关 7 层防线：令牌桶限流、原子预算预占结算、严格分区缓存、Prefix Cache、复杂度路由与熔断故障转移
  - 使用 Rogan-Gladen 患病率校正与 Cohen's kappa 识别宽松或退化 LLM-as-a-Judge 造成的指标虚高
  - 用组合精确公式与独立假设公式对比 `pass@k` 与 `pass^k`，为生产 SLA 选型提供数学依据
---

# Lab 05: 生产模型网关、FinOps 治理与 Judge 统计校准

把单次调用变成企业级生产系统，需要同时解决两类高阶工程问题：第一，**线上服务治理与 FinOps**——如何在多租户并发下兼顾缓存降本、预算不穿仓、跨租户零泄露以及上游故障无感切换；第二，**统计严谨的在线评测**——当用 **LLM-as-a-Judge** 替代人工抽检时，如何校正裁判自身误差，并区分 Agent 的“偶发成功”与“持续稳定”。

## 架构与文件地图

```text
labs/lab05_production_gateway_eval/
├── __init__.py            # 公开 API 导出
├── gateway.py             # 限流、原子预算账本、分区 Exact/Semantic Cache、Prefix Cache、路由、熔断器、网关
├── judge_calibration.py   # ConfusionMatrix、Rogan-Gladen 校正、Cohen's kappa、pass@k 与 pass^k
└── run.py                 # CLI 入口（支持 --mock / --live）
```

网关单次请求处理管线：

```text
GatewayRequest(tenant_id, acl_group, prompt_version, messages)
  1. TokenBucketRateLimiter.allow(tenant_id)               # 突发限流
  2. ComplexityRouter.route() -> fast | frontier           # 按长度/关键词/工具数分层
  3. MultiTenantCache.lookup(CachePartitionKey)            # 按 (tenant, acl, prompt_ver, tier) 严格分区
     └─ Exact 或 Semantic 命中 -> 0 USD 立即返回
  4. TenantBudgetLedger.pre_reserve(tenant_id, worst_usd)  # 原子预占预算，防并发穿仓
  5. 遍历当前 tier 候选厂商：CircuitBreaker(CLOSED/HALF_OPEN) + PrefixCacheTracker
     └─ 主节点 5xx 异常 -> 记录失败 -> 自动 Failover 至备援节点（全失败则全额退还预占预算）
  6. TenantBudgetLedger.settle(res_id, actual_usd)         # 按真实账单结算并即时退还差额
```

## 运行命令

```bash
# 1. 运行离线网关 + FinOps + Judge 统计校准完整演示
python -m labs.lab05_production_gateway_eval.run --mock

# 2. 将 fast-primary 接入真实 OpenAI 兼容模型（其余故障转移与统计校准保持确定性）
OPENAI_API_KEY="sk-..." python -m labs.lab05_production_gateway_eval.run --live

# 3. 运行 Lab 05 单元测试
python -m unittest labs.tests.test_lab05 -v
```

## 实测运行输出（`--mock`）

以下为执行 `python -m labs.lab05_production_gateway_eval.run --mock` 的真实输出：

```text
=== Lab 05: Production Gateway, FinOps & Judge Calibration [MOCK] ===

[1] Gateway Caching, Tenant Isolation, Prefix Cache & Failover
  Req 1 (tenant_a cold)     : provider=fast-primary    cache=miss     cost=0.000028 USD
  Req 2 (tenant_a semantic) : provider=cache           cache=semantic sim=0.818 cost=0.000000 USD
  Req 3 (tenant_b isolated) : provider=fast-primary    cache=miss     prefix_hit=True (no cross-tenant leak)
  Req 4 (prefix cache hit)  : provider=fast-primary    prefix_hit=True cached_in=36/67
  Req 5 (frontier failover) : tier=frontier provider=frontier-backup failovers=1 primary_cb=CLOSED
  Req 6 (cb tripped -> OPEN): tier=frontier provider=frontier-backup failovers=1 primary_cb=OPEN
  Req 7 (atomic budget cap) : BLOCKED (Tenant 'tenant_tiny' budget exceeded: need 0.010068 USD, remaining 0.000010 USD)

[2] FinOps Cost Ledger (Grouped by Tenant & Tier)
  Tenant     | Tier     | Reqs | CacheHit |  InTok | CachedIn | OutTok |   Cost USD
  -----------+----------+------+----------+--------+----------+--------+-----------
  tenant_a   | fast     |    3 |        1 |    135 |       36 |     55 |   0.000049
  tenant_a   | frontier |    2 |        0 |    143 |       36 |     79 |   0.001080
  tenant_b   | fast     |    1 |        0 |     68 |       36 |     19 |   0.000018

[3] LLM-as-a-Judge Statistical Calibration (Rogan-Gladen & Cohen's Kappa)
  Calibration (N=50) : TP=32, FP=5, TN=10, FN=3 | TPR=0.914, TNR=0.667, F1=0.889, Kappa=0.604
  Online Raw p_obs     : 0.720 (72.0% raw Judge pass rate over N=1000)
  Rogan-Gladen theta   : 0.666 (true pass rate = 66.6%, 95% CI [0.485, 0.846], bias=+5.4 pp)
  Degenerate Check     : degenerate=True | Degenerate judge: TPR + TNR = 1.000 <= 1.0 (Youden J <= 0). Judge performs no better than random; recalibrate rubric before trusting estimates.

[4] Agent Reliability: pass@k (Any Success) vs pass^k (All Consistent)
  Single-trial success p=0.80 (combinatorial sample: n=10, c=8)
    k | pass@k (indep) | pass@k (exact) | pass^k (indep) | pass^k (exact)
  ----+----------------+----------------+----------------+---------------
    1 |         0.8000 |         0.8000 |         0.8000 |         0.8000
    3 |         0.9920 |         1.0000 |         0.5120 |         0.4667
    5 |         0.9997 |         1.0000 |         0.3277 |         0.2222
    8 |         1.0000 |         1.0000 |         0.1678 |         0.0222
```

核心工程洞察：

- **缓存分区隔离零泄露**：`Req 2` 为 `tenant_a` 语义改写问题，命中 **Semantic Cache**（相似度 `0.818`、费用 `0.000000 USD`）；`Req 3` 由 `tenant_b` 提出完全一致的问题，因 `CachePartitionKey` 隔离而强制未命中缓存，杜绝跨租户数据串读。
- **熔断器状态机**：`frontier-primary` 连续两次 `503` 后，熔断器从 `CLOSED` 跃迁至 `OPEN`（`Req 5 -> Req 6`），后续请求在冷却窗口内不再探测故障主节点，直接路由至 `frontier-backup`。
- **原子预算防穿仓**：`tenant_tiny` 仅剩 `0.000010 USD`，请求在进入上游厂商前就被 `pre_reserve` 拦截，避免高并发场景下“事后扣费导致账单超支数倍”。

## 核心代码机制导读

### 1. Rogan-Gladen 患病率校正（`rogan_gladen_adjust`）

假设线上真实通过率为 $\theta$，但 **LLM-as-a-Judge** 在人工校准集上的真阳率（灵敏度）为 $\text{TPR}$、真阴率（特异度）为 $\text{TNR}$，则线上观测通过率满足 $p_{\text{obs}} = \theta \cdot \text{TPR} + (1 - \theta)(1 - \text{TNR})$。反解可得无偏估计：

$$
\hat{\theta} = \frac{p_{\text{obs}} + \text{TNR} - 1}{\text{TPR} + \text{TNR} - 1}
$$

在实测样本中，宽松裁判漏掉了 1/3 的失败样本（$\text{TNR} = 0.667$），使得线上 `72.0%` 的原始表观通过率实际高估了 `+5.4 pp`（真实通过率仅 `66.6%`）。当 $\text{TPR} + \text{TNR} \le 1$（Youden $J \le 0$）时，裁判表现不优于随机猜测，函数显式置位 `degenerate=True` 并发出警告。

### 2. `pass@k` 与 `pass^k` 的本质差异（`judge_calibration.py`）

- **`pass@k`（至少成功一次）**：衡量离线探索或带自动单测筛选的代码生成上限。无偏组合估计为 $1 - \frac{\binom{n-c}{k}}{\binom{n}{k}}$；当单次成功率 $p = 0.80$ 时，尝试 5 次几乎必能成功一次（`0.9997`）。
- **`pass^k`（连续 $k$ 次全部成功）**：衡量面向客户的在线 Agent 稳定性。组合估计为 $\frac{\binom{c}{k}}{\binom{n}{k}}$（独立假设为 $p^k$）；即便单次成功率高达 `0.80`，连续 5 次全对的概率也跌至 `0.3277`，连续 8 次仅剩 `0.1678`。这解释了为何高可靠性生产流程优先采用确定性 Workflow，仅在必要环节引入受控 Agent。

### 3. 预算原子预占与统计校准调用片段

```python
from labs.lab05_production_gateway_eval import (
    TenantBudgetLedger,
    cohens_kappa,
    pass_at_k_exact,
    pass_hat_k_exact,
    rogan_gladen_adjust,
)

# 1. 原子预占 + 真实结算退还差额
ledger = TenantBudgetLedger(limits_usd={"tenant_a": 0.10})
res_id = ledger.pre_reserve("tenant_a", estimated_usd=0.04)
refunded = ledger.settle(res_id, actual_usd=0.012)
assert round(refunded, 4) == 0.028

# 2. 校正有偏 Judge 并计算 Agent 可靠性指标
rg = rogan_gladen_adjust(p_obs=0.72, tpr=0.914, tnr=0.667, n_prod=1000)
print(f"theta_hat={rg.theta_hat:.3f}, 95% CI=[{rg.ci_low:.3f}, {rg.ci_high:.3f}]")
print(f"pass@5={pass_at_k_exact(10, 8, 5):.4f}, pass^5={pass_hat_k_exact(10, 8, 5):.4f}")
print(f"kappa={cohens_kappa([1, 1, 0, 0], [1, 1, 0, 1]):.3f}")
```

## 动手参数实验（3 组推荐练习）

1. **验证熔断器半开恢复（`HALF_OPEN -> CLOSED`）**：在 `run.py` 的 `Req 6` 后将模拟时钟推进 `fake_now[0] += 35.0` 并再发一条 `frontier` 请求，观察 `frontier-primary` 进入 `HALF_OPEN` 探活并在成功后自动回到 `CLOSED`。
2. **观察语义缓存阈值与 TTL 权衡**：将 `MultiTenantCache(similarity_threshold=0.90)` 调高至 `0.90`，重新运行并观察 `Req 2`（相似度 `0.818`）由 `semantic` 命中退化为 `miss`，体会误命中风险与命中率的拉锯。
3. **测试高偏差裁判下的置信区间扩张**：使用交互式 Python 调用 `rogan_gladen_adjust(p_obs=0.72, tpr=0.70, tnr=0.45, n_prod=500, n_cal_pos=35, n_cal_neg=15)`，观察当 Youden $J = 0.15 < 0.25$ 时，95% 置信区间宽度如何剧烈膨胀并触发低区分度告警。

## 升级到生产环境的对应组件

| Lab 05 标准库实现 | 生产环境推荐替代 | 升级解决的核心问题 |
| :--- | :--- | :--- |
| 进程内 `ProductionLLMGateway` | LiteLLM Proxy / Envoy AI Gateway / Higress / Kong AI | 多区域统一鉴权、流式透传、跨语言接入与零停机热配置 |
| 单机锁 `TokenBucket` / `TenantBudgetLedger` | Redis Lua 原子脚本（预扣 + 异步结算对账） | 多网关实例共享精确配额与毫秒级并发预算锁 |
| 内存 `MultiTenantCache` | Redis Stack / Qdrant 分区缓存 + Embedding 服务 | 跨节点共享缓存、LRU 淘汰与文档版本变更按标签批量失效 |
| 单测内 `judge_calibration.py` | 定时校准任务 + BI 看板（每两周抽样 100-200 条人工复核） | 持续监测裁判模型漂移，用带置信区间的 $\hat{\theta}$ 驱动发布门禁 |
| 内存 `finops_summary()` | OpenTelemetry Metrics + ClickHouse / Prometheus + Grafana | 按租户、业务线、模型层级实时分摊成本与异常突增告警 |

## 验收自检清单

- 能够说明 `CachePartitionKey` 为何必须同时包含 `tenant_id`、`acl_group`、`prompt_version` 与 `model_tier`，缺一不可。
- 能够手算给定 `(TPR, TNR, p_obs)` 下的 Rogan-Gladen 真实通过率，并解释 `TPR + TNR <= 1` 时为何必须拒绝采信裁判输出。
- 能够根据业务场景决定线上验收采用 `pass@k`（离线代码生成/多候选重排）还是 `pass^k`（面向用户的多轮事务型 Agent）。

