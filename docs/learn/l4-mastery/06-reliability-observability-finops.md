---
title: 高可用模型网关、OpenTelemetry 可观测性与 FinOps 成本治理
stage: L4 精通
difficulty: 精通
readingTime: 40 分钟
prerequisites:
  - text: L4-02 生产评测与 Judge 校准
    link: /learn/l4-mastery/02-production-evals-judge
  - text: L4-03 OWASP 2026 安全与治理
    link: /learn/l4-mastery/03-security-owasp-governance
  - text: L4-05 推理优化与容量规划
    link: /learn/l4-mastery/05-inference-and-capacity
lab:
  text: Lab 05 模型网关与 Judge 校准
  link: /labs/lab05-production-gateway-eval
outcomes:
  - 能够设计多模型能力契约路由、三态熔断状态机与跨供应商防漂移容灾体系
  - 能够精准区分 Exact Cache、Semantic Cache 与 Prefix Cache，并堵住语义缓存误命中红线
  - 能够实现并发流式请求的原子预扣与流后结算准入控制，以及离线 Batch API 的 custom_id 对账流水线
  - 能够基于 OpenTelemetry GenAI 语义约定打通跨 MCP/A2A 追踪并核算单位业务经济账（FinOps）
---

# 06 高可用模型网关、OpenTelemetry 可观测性与 FinOps 成本治理

> 当公司里只有 1 个 AI 功能调用 1 个 API Key 时，业务代码直连 SDK 足够应付。一旦演进到数十个场景、多租户隔离、多供应商容灾、Agent 多跳编排与审计合规，**没有统一的模型网关（AI Gateway）与可观测控制面，系统会在第一次上游限流或月底账单暴走中瞬间失明**。

模型网关是生产级 LLM 基础设施的流量咽喉：向下屏蔽各家商业 API 与私有推理集群的异构故障、限额与协议差异，向上提供稳定的能力契约、确定性准入控制、全链路 Trace 与精细化 FinOps 账本。

![生产级 LLM 模型网关、容灾与 FinOps 控制面](/diagrams/gateway-reliability-flow.svg)

## 1. 多模型路由与能力契约（Capability Contracts）

在生产环境中，让所有请求无脑打给最贵的前沿推理模型会造成巨额浪费；但未经校验的粗暴降级切换，又会导致结构化输出大面积崩溃或安全线漂移。网关路由必须建立在**显式能力契约**之上，而不是硬编码裸模型名。

### 1.1 四层路由与测试时算力（Test-Time Compute）分级

| 路由层级 | 典型业务负载 | 延迟与单价特征 | 路由触发方式 |
| --- | --- | --- | --- |
| **Fast Tier（高速轻量层）** | 意图分类、PII 检测、字段抽取、简单改写、初筛护栏 | TTFT < 250 ms；单价最低 | 规则 / 轻量分类器直接指派 |
| **Frontier Tier（主力全能层）** | 复杂多轮 RAG、常规工具编排、长文档起草、客服主循环 | 均衡延迟与指令遵循率 | 标准业务默认路径 |
| **Reasoning Tier（深度推理层）** | 疑难代码修复、架构规划、法务/财务核对、复杂多步规划 | 动态 **Test-Time Compute**（`reasoning_effort: low/med/high`） | 复杂度评分路由或低置信度级联升级（Cascading Escalation） |
| **Private / Sovereign Tier** | 机密/受限数据、信创合规租户、专属 Multi-LoRA 任务 | 私有 GPU 集群，零数据出境 | 数据密级标签与租户合规策略**硬绑定，不可降级出网** |

### 1.2 防止容灾切换时的"静默能力跌落"

跨供应商 Failover 最隐蔽的线上事故不是 `502` 报错，而是**静默能力跌落（Silent Capability Drop）**：主模型支持 Strict JSON Schema、128K 上下文与并行工具调用，切到备模型后 HTTP 依然返回 `200 OK`，但备模型悄悄截断了输入、不支持严格 Schema 导致下游反序列化雪崩，或者对同一套 Prompt 的拒答口径完全不同。

因此，网关每条路由必须声明**机器可校验的能力契约**，只允许认证通过的快照加入备选池：

```json
{
  "route_id": "support-agent-prod",
  "required_capabilities": {
    "min_context_window": 65536,
    "structured_output_strict": true,
    "parallel_tool_calls": true,
    "zero_data_retention": true,
    "data_residency": "cn-east"
  },
  "primary": {
    "endpoint": "provider-a/frontier@2026-02-01",
    "timeout_ttft_ms": 3500
  },
  "fallbacks": [
    {
      "endpoint": "provider-b/frontier@2026-01-15",
      "prompt_adapter": "support-v2.3-provider-b-calibrated",
      "eval_certified_theta": 0.91,
      "certified_at": "2026-03-20"
    }
  ]
}
```

## 2. 三态熔断状态机、跨供应商容灾与多区域连续性

上游模型 API 与私有推理集群面临四类典型故障：突发 `429` 限流、`502/503` 服务中断、TTFT 拖慢至 20 秒的**灰故障（Gray Failure）**以及区域级网络抖动。

```text
               失败率或慢调用率超阈值 (如 60s 内 >= 30% 或 P95 TTFT > 5s)
         +-----------------------------------------------------------------+
         |                                                                 v
   +------------+                                                   +------------+
   |   CLOSED   |                                                   |    OPEN    |
   | (正常放行)  |                                                   | (快速熔断)  |
   +------------+                                                   +------------+
         ^                                                                 |
         | 连续 N 次探针成功且延迟达标                     冷却窗口结束      | (如 30s)
         |                                                                 v
         |                                                          +------------+
         +----------------------------------------------------------| HALF-OPEN  |
                                任意探针失败立刻弹回 OPEN ---------->| (限量试探)  |
                                                                    +------------+
```

### 2.1 错误分类与流式中断契约

| 上游异常类型 | 是否计入熔断 | 首字前（TTFT 前）动作 | 首字后（流中途）动作 |
| --- | :---: | --- | --- |
| `400` / `422` 客户端参数非法 | **否** | 立即透传错误，不重试 | 不适用 |
| `401` / `403` 密钥或权限错误 | 是（凭据告警） | 切换健康密钥或备端点 | 中止并告警 |
| `429` 限流（Rate Limit） | **按端点计入** | 遵循 `Retry-After` 或立刻切换备端点 | 极少发生；记录中断帧 |
| `5xx` / 连接重置 / TTFT 超时 | **是** | **无感切换备端点重试** | **严禁拼接另一模型后半句**；下发 `stream_interrupted` 帧由客户端或 Harness Checkpoint 续跑 |
| 慢调用（TTFT > 阈值） | **是（慢比例）** | 对 P0 业务可触发 Hedged Request 备份请求 | 降低该端点健康权重 |

### 2.2 多区域容灾与有状态会话连续性

多轮对话与长周期 **Agent** 绝不能把状态锁死在某家供应商的专有服务器端 Thread/Response ID 上——一旦该区域或供应商故障，整个会话历史将不可迁移。正确做法是：
- **自有持久层做状态真源**：完整消息序列、工具回执与压缩摘要保存在业务可控的多区域数据库中。
- **跨供应商 Prompt/Schema 漂移巡检**：定时任务每周对所有备选端点回放 **Golden Dataset**，发现格式或质量漂移超过 1% 自动标灰并告警，杜绝"平时不测、救火时切不过去"。详见 [LLM 多供应商容灾切换手册](/interview/llm-multi-provider-failover-playbook)。

## 3. 严禁混淆的三层缓存体系

在系统设计评审中，把 **Exact Cache**、**Semantic Cache** 与 **Prefix Cache** 混为一谈是最常见的架构失分点。请求进入网关后的完整缓存决策链如下：

```text
Request -> [1. Exact Cache] --miss--> [2. Semantic Cache] --miss--> [3. Upstream Prefix Cache (KV)]
               (网关 Redis)          (分区 + 实体守卫 + 高阈值)          (推理引擎 HBM / 供应商侧)
```

| 维度 | 1. Exact Cache（精确缓存） | 2. Semantic Cache（语义缓存） | 3. Prefix Cache（前缀 KV 缓存） |
| --- | --- | --- | --- |
| **所在层级** | 模型网关 / Redis | 模型网关 / 向量索引 | 推理引擎 GPU HBM / 上游服务端 |
| **匹配条件** | 规范化请求全文 + 版本 + 租户/ACL 指纹全等 | Query Embedding 余弦相似度 $\ge \tau$ | 从位置 0 起**逐 Token 严格一致**的前缀 |
| **性能与成本收益** | 毫秒级返回，省 100% 费用 | 命中省 100% 费用 | 省去前缀 Prefill 耗时与 **50%–90%** 缓存输入费 |
| **正确性风险** | 极低（限低温度请求） | **极高（极易张冠李戴或跨权泄露）** | **零语义失真**（物理 KV 数学等价） |
| **适用范围** | 高重复静态抽取、测试回归、固定摘要 | 仅限**静态公共 FAQ / 概念解释** | **所有业务默认必开**（静态指令 + 工具 Schema 置顶） |

### 3.1 Semantic Cache 的五条正确性红线与对抗案例

以下四组查询的 Embedding 余弦相似度通常都在 `0.95–0.98` 之间，但答案**完全不能复用**：

| 查询 A（已缓存） | 查询 B（新请求） | 典型余弦相似度 | 误命中后果 | 确定性拦截手段 |
| --- | --- | ---: | --- | --- |
| 查询订单 `#10086` 物流 | 查询订单 `#10087` 物流 | 0.98 | 泄露他人订单信息 | 实体/编号提取不一致 -> 绕过 |
| 2025 年差旅报销标准 | 2026 年差旅报销标准 | 0.96 | 返回过期财务政策 | 年份/日期守卫 + 知识版本号键 |
| 研发部能看薪资报表吗 | 财务部能看薪资报表吗 | 0.95 | 越权泄露权限口径 | 硬分区键 `acl_group_hash` 隔离 |
| 请帮我取消这次退款 | 请帮我确认这次退款 | 0.94 | **极性反转事故** | 写操作/工具意图**永久禁用语义缓存** |

因此，生产 Semantic Cache 必须同时具备：**硬分区键** `(tenant_id, acl_group_hash, app_version, kb_snapshot_id, locale)`、**实体/日期/数字精确实体守卫**、**仅限只读静态意图白名单**、**基于对抗集标定的高阈值（常见 $\tau \ge 0.96$ + 轻量 Cross-Encoder 复核）**以及**文档更新级联失效**。详见 [LLM 缓存正确性与语义缓存手册](/interview/llm-cache-correctness-semantic-cache-playbook) 与 [Prompt 前缀缓存生产实践](/interview/llm-prompt-prefix-cache-production-playbook)。

```python
import re

ENTITY_RE = re.compile(r"(#\d+|\b\d{4}\b|\bORD-[A-Z0-9]+\b|\b\d+(?:\.\d+)?%\b)")

def semantic_cache_lookup(
    query: str,
    partition_key: str,           # f"{tenant_id}:{acl_hash}:{app_ver}:{kb_snap}"
    intent_class: str,
    vector_store,
    threshold: float = 0.96,
) -> str | None:
    # 1. 仅放行静态只读意图白名单，写/工具/个人态意图直接绕过
    if intent_class not in {"static_faq", "policy_definition"}:
        return None
    # 2. 硬分区内检索最近邻，杜绝跨租户与跨知识版本污染
    hit = vector_store.search_top1(partition=partition_key, query=query)
    if not hit or hit.cosine_sim < threshold:
        return None
    # 3. 实体/年份/编号强一致守卫：防止 #10086 命中 #10087 或 2025 命中 2026
    if set(ENTITY_RE.findall(query)) != set(ENTITY_RE.findall(hit.cached_query)):
        return None
    return hit.cached_answer
```

## 4. 准入控制、原子预扣与离线 Batch 对账

传统 HTTP 网关按 QPS 限流，但 LLM 场景下 1 条 64K 请求消耗的算力是 500 Token 请求的 **100 倍**，必须同时按 **RPM + TPM + 租户金额预算**三维限流。

### 4.1 并发流式请求的原子预扣与流后结算（Envoy AI Gateway 模式）

SSE 流式请求在发起瞬间无法预知最终输出多少 `output_tokens`。若等流结束才扣配额，并发洪峰可在 1 秒内同时塞进数百条长流打穿配额与预算。生产网关必须采用 **Pre-Reservation + Post-Stream Settlement（原子预扣 + 流后多退少补）**：

```lua
-- Redis Lua 原子预扣核心逻辑（示意）
-- KEYS[1]: tenant_tpm_bucket, KEYS[2]: tenant_budget_cents, KEYS[3]: lease_key
-- ARGV[1]: reserve_tokens, ARGV[2]: reserve_cost_cents, ARGV[3]: lease_ttl_sec
local cur_tokens = tonumber(redis.call("GET", KEYS[1]) or "0")
local cur_budget = tonumber(redis.call("GET", KEYS[2]) or "0")
if cur_tokens < tonumber(ARGV[1]) then return {0, "TPM_EXCEEDED"} end
if cur_budget < tonumber(ARGV[2]) then return {0, "BUDGET_EXCEEDED"} end

redis.call("DECRBY", KEYS[1], ARGV[1])
redis.call("DECRBY", KEYS[2], ARGV[2])
-- 写入带 TTL 的租约，防止网关 Pod 崩溃导致预扣额度永久泄漏
redis.call("SET", KEYS[3], ARGV[1] .. ":" .. ARGV[2], "EX", ARGV[3])
return {1, "RESERVED"}
```

流结束后执行原子结算：
1. 正常结束拿到真实 `prompt_tokens`、`cached_tokens` 与 `completion_tokens`，计算差额 `refund = reserve - actual` 原路退还令牌桶与余额，并删除租约键。
2. 客户端中途断流或上游异常未返回 `usage` 时，按已下发内容本地 tokenizer 估算真实消耗做保守结算，打标 `reconciliation_needed = true` 异步核对。
3. 若网关实例崩溃未结算，后台扫描过期租约或依赖自然 TTL 回收，杜绝死锁配额。

### 4.2 优先级队列、过载卸载与离线 Batch API 对账

1. **三级优先级与 Load Shedding**：划分 `P0`（在线交互核心用户）、`P1`（内部办公）、`P2`（离线文档批处理 / 评测）。上游触发 `429` 或队列积压时主动丢弃/延迟 `P2`，死保 `P0` 的 TTFT。
2. **离线 Batch API 与 `custom_id` 完备性对账**：非实时任务切走供应商异步 Batch API（通常享 **50% 成本折扣** 且不挤占在线 TPM）。每条 JSONL 记录绑定幂等 `custom_id`（如 `batch-20260412:doc-88412:v2`），回收后必须执行四桶对账：

| 对账分桶 | 判定条件 | 自动处置策略 |
| --- | --- | --- |
| `succeeded` | 返回合法结果且通过 **Output Contract** 校验 | 幂等写入下游表，标记完成 |
| `failed` | 上游返回显式错误或 Schema 校验失败 | 区分可重试错误进入下一批重跑；不可重试进人工队列 |
| `expired` | 超过 24 小时 SLA 窗口未完成 | 自动拆分小批次补提交（或按 SLA 切在线低优池） |
| `missing` | 提交清单中有该 `custom_id`，但回执文件中缺失 | 触发缺失告警并按原 `custom_id` 幂等补跑 |

详见 [LLM 流量准入与过载控制手册](/interview/llm-traffic-admission-overload-control-playbook)。

## 5. OpenTelemetry GenAI 语义约定与统一可观测性

传统 APM 只能看到一个 14 秒的 HTTP 请求，无法看透 Agent 内部跑了 7 轮思考、哪一步把 30K 原始 HTML 塞进了上下文、或哪个 MCP 工具超时了。生产可观测性应全面遵循 **OpenTelemetry GenAI Semantic Conventions**，并通过 **W3C `traceparent`** 贯穿 `HTTP -> Agent -> LLM Gateway -> MCP Tool -> A2A Sub-Agent`。

```json
{
  "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736",
  "span_id": "00f067aa0ba902b7",
  "name": "gen_ai.chat frontier-v2",
  "attributes": {
    "gen_ai.system": "provider_a",
    "gen_ai.request.model": "frontier-v2@2026-02-01",
    "gen_ai.response.finish_reasons": ["tool_calls"],
    "gen_ai.usage.input_tokens": 5120,
    "gen_ai.usage.cached_tokens": 3980,
    "gen_ai.usage.output_tokens": 240,
    "gen_ai.usage.reasoning_tokens": 110,
    "gen_ai.server.time_to_first_token_ms": 540,
    "gen_ai.server.time_per_output_token_ms": 22.5,
    "app.tenant_id": "tenant_019",
    "app.feature_id": "support_refund_agent",
    "app.prompt_version": "v2.4.1",
    "gateway.failover_used": false,
    "privacy.pii_mask_status": "masked_fail_closed"
  }
}
```

面向运维与研发的黄金监控看板至少需要五组高信噪比告警：
1. **质量与安全侧**：Schema 解析失败率突增、`content_filter` / 拒答率飙升、脱敏器 Fail-Closed 触发计数 > 0。
2. **延迟与可用性侧**：分模型/分路由 P95 TTFT、P99 ITL、熔断器状态变更（`CLOSED -> OPEN`）。
3. **缓存健康度**：**Prefix Cache 命中率骤降**（通常意味着某次发布不小心在 Prompt 顶部加了动态字段）。
4. **Agent 行为漂移**：单次任务平均步数、平均 `reasoning_tokens`、工具失败率或最大步数撞墙率突增。
5. **成本异常**：按租户/特性分摊的小时消耗环比突增超过 $3\sigma$。

## 6. FinOps：从 Token 单价升级为单位业务经济账

只盯着"每百万 Token 2.00 USD"是伪 FinOps。一个便宜小模型如果因为理解偏差反复重试 4 步且最终仍有 35% 转交人工坐席，其真实业务单件成本反而远高于一步到位的分层方案。

### 6.1 单位经济公式与实战对比算例

$$\text{Cost per Resolved Unit} = \frac{\sum(\text{Model} + \text{Retrieval/Tool} + \text{Guardrail/Judge} + \text{Retry Waste}) + \text{Human Escalation Cost}}{\text{Successfully Resolved Business Units}}$$

以 **每月 100,000 张客服工单**（人工坐席处理单均成本 `3.50 USD`）为例对比三种架构：

| 架构方案 | 单工单平均 AI 费用 (USD) | AI 一次解决率 | 转人工比例 | 综合单均总成本 (USD) | 月总开销 (USD) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 朴素便宜小模型（高频重试） | 0.018 | 52.0% | 48.0% | 1.698 | 169,800 |
| 全量无缓存直连前沿大模型 | 0.145 | 81.0% | 19.0% | 0.810 | 81,000 |
| **分层路由 + 80% 前缀缓存 + 观察掩码** | **0.042** | **83.0%** | **17.0%** | **0.637** | **63,700** |

数据清晰揭示两个 L4 经济规律：
- **准确率提升 1% 的商业价值往往远大于省 20% Token 费**（减少 1% 转人工即省下 `0.035 USD/单`，接近整张工单的全部 AI 成本）。
- 通过分层路由、前缀缓存与上下文观察掩码，可以在**不掉甚至提升解决率**的前提下把 AI 直接成本压降 70% 以上。

### 6.2 计费分摊账本与分级硬预算帽

- **多维分摊账本（Chargeback Ledger）**：每笔流后结算记录强制写入 `tenant_id`、`business_unit`、`feature_id`、`capability_bundle_version`、`model_snapshot`、`raw_cost_usd`、`prefix_cache_savings_usd`，支持财务月度对账与精准归因。
- **三层硬预算帽**：同时在**单 Run（防死循环）**、**单租户日额度**与**总平台月预算**设硬上限；触达 `80%` 告警、`95%` 自动将非核心路由降级至 Fast Tier、`100%` 硬熔断或优雅转人工。详见 [LLM FinOps 计量与预算控制面](/interview/llm-finops-metering-budget-control-plane)。

典型 FinOps 结算流水记录与三类高信噪比异常告警规则：

```json
{
  "ledger_id": "ldg_20260412_8821a",
  "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736",
  "tenant_id": "tenant_019",
  "feature_id": "support_refund_agent",
  "bundle_version": "v2.4.1",
  "model_snapshot": "provider-a/frontier@2026-02-01",
  "usage": {
    "input_tokens": 5120,
    "cached_tokens": 3980,
    "output_tokens": 240,
    "reasoning_tokens": 110
  },
  "cost_breakdown_usd": {
    "raw_without_cache": 0.0172,
    "actual_billed": 0.0086,
    "prefix_cache_savings": 0.0086
  },
  "settlement_status": "reconciled"
}
```

| 告警名称 | 触发条件 | 常见根因 | 自动化初诊动作 |
| --- | --- | --- | --- |
| `PrefixCacheHitCliff` | 某 `feature_id` 前缀命中率 15 分钟内骤降 > 25 pp | 新发布在前缀顶部注入动态字段或乱序工具 Schema | 对比最新 `bundle_version` 前缀 Diff 并触发回滚提示 |
| `TenantBurnRateSpike` | 单租户小时消费超 7 日同小时基线 $3\sigma$ 且 > 50 USD | Agent 工具重试死循环、被刷量或误路由到 Reasoning Tier | 自动切入限流观察并导出 Top-10 高耗 `run_id` Trace |
| `ReasoningTokenDrift` | 单请求 `reasoning_tokens / output_tokens` 连续 1 小时翻倍 | 简单分类意图误入深度思考档位或复杂提示词歧义 | 检查路由分布与 `reasoning_effort` 参数配置 |

## 7. 深入阅读与动手实验

- 动手实验：[Lab 05 模型网关与 Judge 校准](/labs/lab05-production-gateway-eval)（离线实测复杂度路由、三态熔断与 Failover、多租户精确/语义缓存隔离、前缀缓存统计、令牌桶限流与 FinOps 账本）
- [LLM 模型网关架构](/engineering/llm-gateway) 与 [LLMOps 运维体系](/engineering/llmops)
- [MaaS 平台架构](/engineering/maas-platform) 与 [多租户身份隔离](/engineering/llm-multi-tenant-identity-isolation)
- [LLM 缓存正确性与语义缓存手册](/interview/llm-cache-correctness-semantic-cache-playbook)
- [Prompt 前缀缓存生产实践](/interview/llm-prompt-prefix-cache-production-playbook)
- [LLM 多供应商容灾切换手册](/interview/llm-multi-provider-failover-playbook)
- [LLM 流量准入与过载控制手册](/interview/llm-traffic-admission-overload-control-playbook)
- [LLM FinOps 计量与预算控制面](/interview/llm-finops-metering-budget-control-plane)
- 下一章：[07 精通篇收官：企业级系统设计、9 大行业 Copilot 与 L4 验收](/learn/l4-mastery/07-enterprise-architecture-capstones)

## 8. 面试高频追问（5 题）

**Q1：主供应商故障后网关自动 Failover 到备供应商，接口全部返回 200 OK，但业务线却集体告警。最可能是什么原因？**
- **核心结论**：发生了**静默能力跌落（Silent Capability Drop）**或**跨供应商 Prompt 漂移**。
- **展开要点**：常见根因包括备模型不支持 Strict JSON Schema 导致下游反序列化报错、备模型上下文窗口更小发生静默截断、工具调用参数风格不同或内容安全审查线更严引发大面积误拒。根治方式是在网关强制声明 **Capability Contract**，只纳入契约认证的备选快照，每个备端点绑定专属 `prompt_adapter` 并定期通过 **Golden Dataset** 回归巡检。

**Q2：请从作用层级、命中条件与正确性风险三个维度，严格区分 Exact Cache、Semantic Cache 和 Prefix Cache。**
- **核心结论**：三者处于完全不同的架构层，**Prefix Cache 风险最低且最普适，Semantic Cache 正确性风险最高**。
- **展开要点**：Exact Cache 在网关层按规范化全文与租户/版本哈希全等匹配，零误差但命中率低；Semantic Cache 在网关层按向量相似度复用完整答案，极易因订单号/年份/极性差异或跨权限酿成 P0 事故，必须加硬分区键、实体守卫、高阈值与仅限静态只读白名单；Prefix Cache 在推理引擎 GPU 显存侧复用逐 Token 相同前缀的 KV Block，省 50%–90% 输入费与 TTFT 且零语义失真。

**Q3：高并发流式（SSE）请求如何防止瞬间打穿租户 TPM 限额和预算上限？**
- **核心结论**：必须实施**原子预扣（Pre-Reservation）+ 带 TTL 租约 + 流后结算（Post-Stream Settlement）**。
- **展开要点**：流式发起时未知最终输出长度，绝不能等流结束再扣费。请求进入网关时，按 `input_tokens + min(max_tokens, cap)` 用 Redis Lua 脚本原子校验并预扣额度同时写租约；流结束后按真实 `usage` 把多扣部分退回令牌桶与预算池；若流中断无 `usage`，按已下发内容保守估扣并打标对账，若网关实例崩溃则靠租约 TTL 防止额度永久泄漏。

**Q4：一次多 Agent 请求线上耗时 14 秒且账单异常高，OpenTelemetry 埋点怎么帮你在 1 分钟内定位根因？**
- **核心结论**：通过 **W3C `traceparent`** 串联网关、MCP 工具与 A2A 子调用的瀑布流，按 Span 拆解时间与 Token。
- **展开要点**：先看顶层时间分配是卡在 LLM 还是外部工具；再展开各 `gen_ai.chat` Span 核对 `ttft`、`tpot`、`input_tokens`、`cached_tokens` 与 `reasoning_tokens`——立刻能区分是第 3 步某工具吐出 35K 原始 JSON 撑爆输入、某次发布误加动态时间导致 `cached_tokens` 归零、备选供应商慢调用，还是简单意图被错路由给了高思考预算的 Reasoning Tier。

**Q5：公司月度 LLM 账单从 2 万 USD 飙升到 8 万 USD，要求一周内在不降低核心业务指标的前提下压降 50%，你的优先级顺序是什么？**
- **核心结论**：严格按**零质量损失的止血项优先 -> 分层降本 -> 架构长期优化**五步推进。
- **展开要点**：(1) 先查 FinOps 账本与 OTel Trace 止血异常（干掉死循环、无限重试、失控 `reasoning_tokens` 与冗长未截断工具输出，常立刻省 20%–35%）；(2) 修复前缀稳定性打满 **Prefix Cache** 并启用上下文观察掩码；(3) 实施分层路由，把意图识别、护栏、摘要与分类下沉到 Fast Tier（过回归门禁）；(4) 把夜间批处理、离线评测与文档预处理切到 50% 折扣的 **Batch API**；(5) 为高流量稳态场景立项蒸馏小模型或私有 FP8 部署，并全量挂上三级硬预算帽。
