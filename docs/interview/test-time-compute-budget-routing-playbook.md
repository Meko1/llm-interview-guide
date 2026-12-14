---
title: "Test-Time Compute 预算路由手册：难度估计、安全早停与成本控制面"
stageId: l4-mastery
trackRole: playbook
order: 328
difficulty: 进阶
readingTime: 25 分钟
updated: "2026-12"
prerequisites:
  - text: 推理时算力扩展（Test-Time Scaling）
    link: /inference/test-time-scaling
  - text: 推理模型与慢思考
    link: /advanced/reasoning-models
  - text: LLM FinOps 生产手册
    link: /interview/llm-finops-metering-budget-control-plane
outcomes:
  - 能够将 Test-Time Compute 从“全量开高思考”重构为可计量、可中止、可验证的动态预算控制面
  - 能够设计 S/M/L 三档预算路由与“先低档试探 + 校验失败再升级”的级联（Cascade）策略
  - 能够准确落地四类安全早停条件（确定性/统计/经济/执行取消）并与 FinOps 预扣结算联动
  - 能够用质量-成本帕累托前沿、每成功任务成本与 Shadow 校准证明额外推理算力的边际收益
---

# Test-Time Compute：推理预算、动态路由与早停手册

::: tip 对应主线章节
从全局推理容量规划、模型路由与 FinOps 账本视角串联本手册，请见 **[L4-05 推理优化与容量规划](/learn/l4-mastery/05-inference-and-capacity)** 与 **[L4-06 可靠性、可观测性与 FinOps](/learn/l4-mastery/06-reliability-observability-finops)**。
:::

> **定位与姊妹页分工**：本手册聚焦 **在线生产系统中 Test-Time Compute 的动态预算控制面、级联难度路由、安全早停与成本门禁落地**。底层算法原理（Budget Forcing、BoN、PRM、MCTS、Snell Compute-Optimal 定律）见姊妹页 [推理时算力扩展](/inference/test-time-scaling)；原生推理模型训练机理见 [推理模型与慢思考](/advanced/reasoning-models)；跨模型基础能力路由见 [Agent 模型路由与能力治理手册](/interview/agent-model-routing-capability-playbook)；财务账本见 [LLM FinOps 控制面](/interview/llm-finops-metering-budget-control-plane)。

## 一、2025-2026 现状校准与 30 秒定调

2025–2026 年具备 `reasoning_effort` / `thinking_budget` 与并行采样能力的推理模型全面普及，但许多团队直接把全站默认切到 `high`，结果 **80% 简单查询的 P95 延迟从 1 秒涨到 12 秒、月账单暴涨 5–8 倍，业务准确率却只涨了 1.5%**。

> **30 秒面试定调**：“我把 Test-Time Compute 当作**受预算控制面约束的弹性资源**，而不是全局开关。请求先过合规与能力过滤，再结合任务可验证性、检索充分性与初答校验信号做级联难度路由——绝大多数简单题走低预算快模型（S 档），只有可验证且高价值的复杂题才升级更高 `reasoning_effort`、并行采样或强验证器（M/L 档）。每个 Run 锁死 Token、墙钟时间、采样数、工具步数与美元金额五道硬上限，并发扇出前走 FinOps 原子预扣；验证器一旦确认通过或边际净收益转负立即早停，预算耗尽时返回已验证部分、请求澄清或转人工，并用独立 Holdout 的质量-成本曲线证明每档升级的真实 ROI。”

## 二、适用边界与三档预算控制面

### 2.1 何时值得追加推理算力

| 场景类型 | 追加 Test-Time Compute 收益 | 推荐动作 |
| --- | --- | --- |
| **代码修复 / SQL / 数学 / 约束规划** | **极高**（具备确定性执行/单测验证器） | 允许升级 M/L 档，验证通过即早停 |
| **复杂多跳 RAG（检索证据充分）** | **高**（可逐条核验引用与数值勾稽） | 允许适度思考预算 + 引用校验 |
| **多步骤故障根因定位（可调只读工具）** | **高** | 预算内迭代假设与查日志 |
| **检索空召回 / 缺少事实来源的开放问答** | **低甚至为负**（越想越容易编造“高级幻觉”） | **禁止加思考预算**，改为补检索或向用户澄清 |
| **权限判定 / 资金审批 / 合规硬红线** | **不适用** | 交给确定性策略引擎与 HITL，不靠多想替代规则 |

### 2.2 S / M / L 预算档位与级联架构

```text
Request ──▶ [Policy / Capability Filter] ──▶ [Difficulty & Verifiability Estimator]
                                                    │
             ┌──────────────────────────────────────┼──────────────────────────────────────┐
             ▼                                      ▼                                      ▼
   Tier S (低预算, ~70%流量)             Tier M (中预算, ~22%流量)             Tier L (高预算, ~8%流量)
   非推理/effort=low, K=1                effort=medium 或 K=3~5               effort=high / BoN+Verifier
   硬上限: 2s / 1.5K tok                 硬上限: 10s / 6K tok                 硬上限: 35s / 24K tok
             │                                      │                                      │
      [轻量校验通过?] ──(No, 可验证)──▶ 级联升级 ────┴───▶ [四类安全早停] ──▶ 答复 / 澄清 / 异步 / 转人工
             │ (Yes)
             ▼
         直接返回 (最省最快)
```

| 预算档位 | 典型流量占比 | 模型与推理配置 | 单 Run 硬上限 (Token / Wall / USD) | 典型单次延迟 | 适用场景 |
| --- | ---: | --- | --- | ---: | --- |
| **Tier S（快答）** | 65%–75% | 轻量模型 / `effort=none/low`, `K=1` | `1.5K tok / 3 s / USD 0.003` | 0.5–1.5 s | 简单 FAQ、分类、单表抽取 |
| **Tier M（标准思考）** | 18%–28% | 主力模型 `effort=medium` 或 `K=3` 早停 | `6K tok / 12 s / USD 0.025` | 2–8 s | 多跳 RAG、常规代码生成、SQL |
| **Tier L（深思/验证）** | 3%–8% | 旗舰 `effort=high` / `BoN (N<=8) + Verifier` | `24K tok / 45 s / USD 0.150` | 10–35 s | 复杂 Debug、跨文档法务/财报审计 |
| **Async Batch 池** | 离线任务 | 更大搜索空间 + 独立配额队列 | 按作业审批封顶 | 分钟级 | 离线合成数据、批量代码迁移 |

## 三、四类安全早停与可运行净收益路由器（Python）

把“何时多算、何时立刻停”写成显式经济与确定性规则，杜绝模型无休止自说自话：
1. **确定性早停（Deterministic Stop）**：pytest 单测全绿、SQL 合法且非空、JSON Schema + 原文 `quote` 校验全部通过 -> **立刻返回并 Cancel 其余在途并行分支**。
2. **统计早停（Statistical Stop）**：在并行采样中，当前领跑答案票数已数学上不可被剩余样本反超（前提是候选具备足够独立性且无系统性盲区）。
3. **经济早停（Economic Value-of-Information Stop）**：预测再追加一档算力的**预期边际质量提升 $\Delta p \times V_{\text{task}}$ 小于增量成本 $\Delta C$（或剩余延迟预算不足）** -> 停止升级，交付当前最佳或降级澄清。
4. **执行与安全早停（Execution / Policy Stop）**：触发预算硬顶、安全策略拦截、连续同错 Doom-Loop 或上游熔断 -> 立即中止并记录 partial result（注意：**有写副作用的工具不能靠取消回滚现实，仍走幂等与审批**）。

```python
from dataclasses import dataclass

@dataclass(frozen=True)
class BudgetTier:
    name: str
    effort: str
    max_samples: int
    est_cost_usd: float
    est_p95_ms: int
    est_success_prob: float   # 由离线分层校准模型 + Shadow 流量估计

def route_next_action(
    task_value_usd: float,
    verifiable: bool,
    evidence_sufficient: bool,
    remaining_budget_usd: float,
    remaining_sla_ms: int,
    current_best_prob: float,
    tiers: list[BudgetTier],
) -> tuple[str, str]:
    """基于预期净收益 (EV = delta_p * task_value - cost) 与硬约束选择最优推理预算动作。"""
    if not evidence_sufficient:
        return "CLARIFY_OR_RETRIEVE", "检索证据不足，追加推理思考只会放大幻觉，优先补检索或澄清"

    best_choice: tuple[str, float, str] | None = None
    for t in tiers:
        if t.est_cost_usd > remaining_budget_usd or t.est_p95_ms > remaining_sla_ms:
            continue
        # 不可验证任务禁止盲目开启大并行采样
        if not verifiable and t.max_samples > 1:
            continue
        delta_p = max(0.0, t.est_success_prob - current_best_prob)
        net_ev = delta_p * task_value_usd - t.est_cost_usd
        if net_ev > 0 and (best_choice is None or net_ev > best_choice[1]):
            best_choice = (t.name, net_ev, f"net_EV=+USD {net_ev:.4f} (dp={delta_p:.2f}, cost=USD {t.est_cost_usd:.3f})")

    if best_choice is None:
        return "STOP_AND_DELIVER_OR_ESCALATE", "剩余预算/SLA 下无正净收益升级档位，执行经济早停"
    return best_choice[0], best_choice[2]

tiers = [
    BudgetTier("Tier-S", "low",    1, 0.002,  1200, 0.62),
    BudgetTier("Tier-M", "medium", 3, 0.018,  6500, 0.86),
    BudgetTier("Tier-L", "high",   8, 0.110, 28000, 0.93),
]
# 场景 1: 低价值普通客服问询 (V=USD 0.05) -> 选 Tier-S，绝不浪费钱上 Tier-L
print("Low-value FAQ  :", route_next_action(0.05, True, True, 0.20, 15000, 0.0, tiers))
# 场景 2: 高价值代码修复 (V=USD 2.50, SLA=30s) -> 选 Tier-L，净收益显著为正
print("High-value Code:", route_next_action(2.50, True, True, 0.50, 30000, 0.0, tiers))
# 场景 3: 缺检索证据 -> 拒绝盲加思考预算
print("No evidence    :", route_next_action(2.50, True, False, 0.50, 30000, 0.0, tiers))
```

## 四、Verifier 治理与双层成本门禁

Verifier 本身同样消耗 Token、延迟与金钱，也是被治理对象：
- **必须追踪 Verifier 的 `FPR / FNR / 平均耗时 / 单次费用`**：若 Verifier 误放率（FPR）偏高，增大 `N` 会加剧 **BoN Over-optimization**（挑中最会骗分的高分错答）；
- **防选择偏差（Selection Bias）**：如果上线后所有“难题”永远走 L 档、“简单题”永远走 S 档，路由模型会失去“反事实观测”（不知道简单题上 M 档能涨多少、难题走 S 档到底行不行）。工业界常规做法是保留 **1%–3% 随机探索 / Shadow 对照流量** 持续重校准难度估计器；
- **双层发布与运行时门禁**：
  - **离线门禁**：比较 `Cost per Successful Task`、关键切片质量不退化与 P95/P99 成本置信区间；
  - **运行时熔断**：当 `实际成本 / 预测成本 > 1.8×`、Verifier 故障率飙升、或 L 档排队击穿在线池 KV 水位时，自动暂停 L 档、转为异步作业或限流，**严禁静默把高风险任务降级到无验证的弱模型**。

## 五、常见踩坑与排障表

| 现象 | 常见根因 | 修复方案 |
| --- | --- | --- |
| **并发展开 `K=8` 条采样，预算明明剩 USD 0.10 却花出 USD 0.45** | 扇出前未按 `8 条最大预期消耗` 做原子预扣（Reserve） | 并发分支启动前统一走 [FinOps 双分录预扣](/interview/llm-finops-metering-budget-control-plane)，分支取消/早停后释放差额 |
| **1 条 Tier-L 请求拖垮整个集群的 Tier-S 聊天延迟** | 共享同一套推理池与队列，L 档 8 条长思考瞬间吃满 KV Cache 触发抢占 | **物理或逻辑池化隔离**（交互 S/M 池 vs 高算力 L/异步池），独立并发配额 |
| **简单题总被路由器误判为难题送进 Tier-L** | 仅靠输入字数或粗略关键词判难度（例如粘贴了一段长日志问简单日期） | 改用**级联架构（Cascade）**：先让极便宜的 S 档出初答 + 轻量校验器判定，**仅失败或低置信才升级** |
| **多数投票 `K=7` 把原本偶发对的答案投成了全票错** | 模型存在系统性知识错误（单次正确率 `p < 0.5`）且候选高度同质 | 换用确定性 Verifier / 补 RAG 证据 / 改用**异构多模型投票**，勿对系统性盲区硬堆同模采样 |
| **取消在途并行分支时，写工具已经发出去产生了脏数据** | 把有副作用的写操作放进了投机并行采样分支里 | 并行采样/搜索分支**严格限制只读工具（Read-Only）**；写动作仅在收敛出唯一获胜方案并过审批后执行一次 |

::: details 60 秒系统设计面试收束讲法
“我们把 Test-Time Compute 做成了**动态预算与级联路由控制面**，避免一刀切开高思考导致成本和延迟爆炸。请求先过能力与证据充分性检查——缺证据绝不盲加思考，直接补检索或澄清；具备可验证条件时，按任务价值、SLA 和难度估计路由到 S/M/L 档，或采用‘S 档初答 + 确定性验证失败再升级’的级联策略。每个 Run 在 Token、墙钟、采样数、工具步数和美元金额上锁死硬上限，并发扇出前走 FinOps 原子预扣。运行时用四类早停——单测/Schema 确定性早停、统计早停、预期净收益转负的经济早停和异常熔断，并严格保证并行分支只读无副作用。离线用独立 Holdout 画质量-成本帕累托前沿看 `Cost per Solved Task`，线上靠 2% Shadow 探索持续校准难度模型，把昂贵的慢思考精准花在边际收益最高的 10% 难题上。”
:::

## 六、延伸阅读

- [推理时算力扩展（Test-Time Scaling）](/inference/test-time-scaling)：算法原理、s1 Budget Forcing 与 Snell 论文结论
- [推理部署与成本治理高频问答](/interview/inference-cost-qna)
- [LLM 推理容量与弹性伸缩设计](/interview/llm-inference-capacity-autoscaling-playbook)
- [LLM-as-a-Judge 校准手册](/interview/llm-as-judge-calibration-playbook)
- [LLM FinOps 控制面手册](/interview/llm-finops-metering-budget-control-plane)

## 七、高频面试追问

**Q1：“前置难度分类器路由”和“级联（先跑小模型再视情况升级）”哪个在生产里更好用？**
两者常组合，但**级联（Cascade）在存在快速确定性校验器的场景里准确率更高、开发更快**：前置分类器必须在做题前凭空猜“大模型会不会做错”（特征弱、极易误判）；而级联先用极便宜的 S 档花 `0.5s` 试做一遍，如果单测通过、SQL 跑通、Schema 和引用全合法就直接交付（80% 流量以极低成本结束），只把明确失败或低置信的 20% 升级到 M/L 档。代价是那 20% 难题多了约 0.5s 串行延迟，但全局平均延迟与成本双降。

**Q2：如果用户在界面上主动勾选了“深度思考（Deep Think）”开关，还需要预算控制面吗？**
**更需要。** 用户主动选择高档只是把偏好设为 `Tier-L`，绝不意味着开放无限 Token 与无限时间。服务端仍必须按**租户配额、单次硬上限（如 `32K thinking_tokens / 60s`）、异常循环检测与并发池隔离**做保护，防止单个恶意脚本通过开深度思考发动 **Denial-of-Wallet（钱包拒绝服务攻击）**。

**Q3：为什么说“预期净收益（EV）路由”比固定规则（“字数 > 500 就用高思考”）合理得多？**
业务场景的价值差异极大：同样花 `USD 0.10` 把准确率从 85% 提到 93%（`+8%`），对一条单次价值仅 `USD 0.05` 的闲聊问候来说预期收益仅 `USD 0.004`（严重血亏）；但对一份价值 `USD 50` 的合同风险初审或线上 P1 故障排查来说预期收益高达 `USD 4.00`（ROI 40 倍）。把 `task_value × Δp - Δcost` 纳入路由决策，才能真正对齐企业商业目标。

**Q4：并行采样的 `K` 个分支里，第 1 个分支 3 秒就通过了单元测试，怎么保证立刻省下其余 `K-1` 个分支的费用？**
1）推理网关/客户端必须把统一 `AbortController / CancellationToken` 透传给推理引擎（vLLM/SGLang 收到连接断开或显式 abort 后会在下一个 Decode Step 立刻释放该请求的 KV Cache 块，停止继续生成）；2）FinOps 账本按已实际生成的 settled token 结算并立刻释放剩余 `reserved` 预扣额度。

**Q5：如何避免路由策略上线半年后“越来越不准”？**
业务输入分布与上游模型能力都在漂移。必须做到三点：1）保留 **1%–3% 无偏 Shadow/随机探索流量**，持续采集不同档位在同一批新流量上的真实质量与成本；2）每当基座模型升级、Prompt 改版或厂商调价（Price Card 变更），重算各档 `est_success_prob` 与帕累托前沿；3）在线监控 `Tier-L 占比突增` 与 `级联升级率异常`，及时排查是否是上游检索退化导致的“伪难题暴涨”。
