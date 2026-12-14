---
title: "LLMOps：大模型应用的全生命周期生产运营"
stageId: l4-mastery
trackRole: deep-dive
order: 214
difficulty: 进阶
readingTime: 18 分钟
updated: "2026-12"
prerequisites:
  - text: 评估驱动开发（EDD）基础
    link: /learn/l2-foundation/04-eval-driven-dev
  - text: 生产评测与 Judge 校准
    link: /learn/l4-mastery/02-production-evals-judge
  - text: 可靠性、可观测性与 FinOps
    link: /learn/l4-mastery/06-reliability-observability-finops
outcomes:
  - 清晰拆解 MLOps 与 LLMOps 的工程差异与四阶段生命周期闭环
  - 落地 PromptOps 版本治理、Eval CI 门禁与 OpenTelemetry GenAI 观测规范
  - 构建从线上 Bad Case 到 Golden Dataset 与微调资产的数据飞轮
---

# LLMOps：大模型应用的全生命周期生产运营

> **定位与姊妹页分工**：本页聚焦应用质量与迭代闭环层面的 **LLMOps 运营体系**——数据/RAG 管线、PromptOps、评估门禁、OTel GenAI 观测、反馈飞轮与合规审计。请求数据面转发与限流见 [模型网关与多模型路由](/engineering/llm-gateway)；企业多租户模型供给与 PTU 治理见 [MaaS 平台与模型服务治理](/engineering/maas-platform)；高频面试追问速查见 [LLMOps 生产化问答](/interview/llmops-production-qna) 与 [PromptOps 治理手册](/interview/promptops-production-governance-playbook)。

## 一、问题定义与 2025-2026 现状校准

把 Demo 跑通只占生产工作量的 20%。真正决定系统能否长期存活的是运营期问题：Prompt 改了一个约束词导致另一个意图隐性回归怎么拦？上游闭源模型静默更新后工具调用成功率跌了 6% 怎么发现？日均 Token 账单突然翻倍怎么定位到具体 Agent 节点？用户点踩的对话如何沉淀为可回归的工程资产？

2025-2026 年 LLMOps 的核心实践已从"手工试 Prompt + 看日志"收敛为三条硬标准：

- **EDD（Eval-Driven Development）成为默认发布纪律**：Prompt、RAG 切分策略、Tool Schema、模型版本共同构成一个不可分割的 **Release Bundle**，任何一项变更都必须通过 CI 评估门禁才能进入灰度。
- **OpenTelemetry GenAI Semantic Conventions 统一观测底座**：业界不再为单一厂商埋点 SDK 绑定代码，而是统一上报 `gen_ai.*` Span 属性与指标，后端按需对接 Langfuse、Arize Phoenix、LangSmith 或既有 Grafana/Datadog。
- **Agent Trajectory 评测取代单轮 QA 抽检**：多步工具调用下，只看最终回答正确率会掩盖"绕路 12 步、重复重试、越权读表"的隐患，观测粒度已下沉到 **Session -> Trace -> Span（LLM / Retrieval / Tool / Guardrail）**。

## 二、核心机制、架构与选型对比

### 2.1 传统 MLOps vs 现代 LLMOps

| 工程维度 | 传统 MLOps | 现代 LLMOps | 运营影响 |
| --- | --- | --- | --- |
| 模型来源 | 内部从零或增量训练，强绑定权重 | 外部 API / 开源基座为主，少量 SFT/LoRA | 外部上游存在静默漂移与弃用风险 |
| 核心变更单元 | 特征工程脚本 + 训练代码 + 权重 | **Prompt + RAG 索引 + Tool Schema + 路由配置** | 变更频率从周/月压缩到小时/天 |
| 质量评估 | 确定性离线指标（AUC / F1 / RMSE） | 非确定性输出：确定性断言 + LLM-as-Judge + 人评 | 必须监控 Judge 与人工标注的一致性（Cohen's Kappa） |
| 成本结构 | 训练重资本，推理单次极低 | **推理 Token 占大头**，随调用量与步数线性/超线性涨 | 死循环 Agent 可在数小时内烧穿月度预算 |
| 典型失败模式 | 特征漂移、标签泄漏、服务 OOM | 幻觉、Prompt 注入、Schema 漂移、上下文污染 | 需要输入/输出护栏与轨迹级回放 |

### 2.2 全生命周期与数据飞轮

```text
  [1. 开发与数据管线]               [2. 发布与门禁]                  [3. 运行与观测]
  文档摄取/切分/权限同步            Eval CI 回归 (Golden Set)        OTel GenAI Trace + 三层指标
  Prompt/Tool 版本化       ──►     Shadow 影子流量对比      ──►     护栏拦截 + 降级链 + FinOps 熔断
  Harness 本地回放                 Canary 灰度 (1%->5%->100%)       合规审计日志 (不可篡改留存)
         ▲                                                                     │
         └─────────────── [4. 反馈与数据飞轮] ◄────────────────────────────────┘
                          采集(点踩/转人工/低 Judge 分/护栏命中)
                          -> 根因归类(检索/Prompt/工具/模型)
                          -> 脱敏标注 -> 扩充 Golden Set / SFT-DPO 数据集
```

每个模块的关键工程边界：

- **数据与 RAG 管线治理**：记录文档 `source_hash`、`acl_version` 与 `embedding_model_id`；知识更新采用增量 upsert 与墓碑删除，防止旧政策与新政策同时召回造成模型自相矛盾。
- **PromptOps**：Prompt 与业务代码解耦存储，具备不可变版本号（如 `support_triage@v14`）、语义化 Diff、环境标签（`dev / staging / prod`）与一键回滚；运行期每次 Trace 必须固化当时的 `prompt_version`、`model_snapshot` 与 `index_version`（详见 [发布溯源控制面](/engineering/llm-release-provenance-control-plane)）。
- **三层监控指标体系**：
  - **系统层**：TTFT、TPOT、E2E P95/P99、错误/超时率、TPM、单次与日环比成本、Prefix Cache 命中率。
  - **质量层**：在线抽样（如 5% 流量）LLM-as-Judge 忠实度/相关性分、Schema 合法率、工具调用成功率、拒答率、护栏命中率。
  - **业务层**：首答解决率、转人工率、采纳率（如代码 Accept Rate）、用户点踩率、投诉率。
- **安全与合规审计**：记录不可篡改的决策审计链（谁触发、携带何种权限、召回哪些文档 ID、调用了哪个工具、护栏是否放行）；原始 PII 在写入 Trace 后端前完成脱敏，并设置按法规要求的保留周期（TTL）。

### 2.3 主流可观测与 LLMOps 平台选型对比

| 平台 | 开源协议 / 部署形态 | OTel GenAI 原生支持 | Prompt 管理与评估 | 数据驻留可控性 | 典型适用场景 |
| --- | --- | --- | --- | ---: | --- |
| **Langfuse** | MIT（v3 含 ClickHouse）可全自托管 | 支持 OTLP 原生接入 | 内置 Prompt 版本、Dataset、在线 Judge | 100%（自建） | 开源首选、强合规/私有化、需要完整 LLMOps 闭环 |
| **Arize Phoenix** | Elastic v2 开源 + 云托管 | **原生 OpenInference / OTel** | 强于 RAG 检索可视化、Embedding 漂移与评测 | 100%（自建） | 重 RAG/检索诊断、已有 OTel 体系的工程团队 |
| **LangSmith** | 闭源 SaaS + 企业自托管许可 | 支持 OTLP 导出/接入 | 与 LangChain/LangGraph 深度耦合，回放体验好 | 高（企业版） | 深度使用 LangGraph、愿付费换开箱体验的团队 |
| **Datadog / Grafana + OTel** | 商业 SaaS / 开源栈 | 原生 OTel 语义规范 | 偏 infra 与 APM 联动，Prompt/Dataset 较弱 | 视部署形态 | SRE 主导、希望把 LLM 告警并入统一 Oncall 平台 |

### 2.4 成本治理抓手（按工程 ROI 排序）

1. **缓存优先**：稳定前缀吃满上游 Prompt Caching + 高频无状态问答走网关精确/语义缓存。
2. **模型路由**：分类、改写、抽取走轻量模型（SLM），复杂推理才升级旗舰模型。
3. **上下文瘦身**：多轮对话滑动摘要、检索 `top_k` 与 Rerank 截断、超长工具返回值先过滤字段再入上下文。
4. **输出约束**：设置合理 `max_tokens`、使用结构化输出剔除客套话、控制推理模型 `reasoning_effort`。
5. **异步批处理**：离线评估、摘要、标注任务统一走 Batch API（通常享 50% 折扣）。
6. **预算熔断**：租户级日预算 + Agent 最大步数/最大 Token 硬上限。

## 三、可运行代码与 CI 门禁配置

### 3.1 GitHub Actions / Eval CI 门禁配置样例（YAML）

```yaml
# .github/workflows/llm-release-gate.yml
name: llm-eval-release-gate
on:
  pull_request:
    paths: ["prompts/**", "rag/config.yaml", "tools/schemas/**"]

jobs:
  eval-gate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Run Golden Dataset & Safety Regression
        run: python scripts/run_eval_gate.py --bundle prompts/support_v14.yaml --baseline main
      # 门禁策略：确定性断言 0 回归；Judge 均分下降不超过 0.02；P95 延迟与单次成本增幅 <= 15%
```

### 3.2 符合 OTel GenAI 语义规范的轻量评测门禁脚本（零依赖 Python）

```python
from dataclasses import dataclass
import json, statistics, time


@dataclass
class CaseResult:
    case_id: str
    schema_ok: bool
    safety_ok: bool
    judge_score: float      # 0.0 ~ 1.0
    latency_ms: float
    input_tokens: int
    output_tokens: int
    cached_tokens: int = 0


def emit_otel_genai_span(case_id: str, model: str, prompt_ver: str, res: CaseResult) -> dict:
    # 遵循 OpenTelemetry GenAI Semantic Conventions 核心属性命名
    return {
        "name": f"chat {model}",
        "timestamp_unix_ms": int(time.time() * 1000),
        "attributes": {
            "gen_ai.operation.name": "chat",
            "gen_ai.request.model": model,
            "gen_ai.usage.input_tokens": res.input_tokens,
            "gen_ai.usage.output_tokens": res.output_tokens,
            "gen_ai.usage.cache_read_input_tokens": res.cached_tokens,
            "app.prompt.version": prompt_ver,
            "app.eval.case_id": case_id,
            "app.eval.schema_ok": res.schema_ok,
            "app.eval.judge_score": round(res.judge_score, 4),
        },
        "duration_ms": res.latency_ms,
    }


def cost_usd(res: CaseResult, in_p: float = 2.0, cache_p: float = 0.2, out_p: float = 8.0) -> float:
    billable_in = max(0, res.input_tokens - res.cached_tokens)
    return (billable_in * in_p + res.cached_tokens * cache_p + res.output_tokens * out_p) / 1_000_000


def evaluate_gate(baseline: list[CaseResult], candidate: list[CaseResult]) -> tuple[bool, dict]:
    base_score = statistics.mean(r.judge_score for r in baseline)
    cand_score = statistics.mean(r.judge_score for r in candidate)
    base_cost = statistics.mean(cost_usd(r) for r in baseline)
    cand_cost = statistics.mean(cost_usd(r) for r in candidate)
    p95_base = sorted(r.latency_ms for r in baseline)[int(0.95 * (len(baseline) - 1))]
    p95_cand = sorted(r.latency_ms for r in candidate)[int(0.95 * (len(candidate) - 1))]

    checks = {
        "schema_pass_rate_100": all(r.schema_ok for r in candidate),
        "safety_zero_regression": all(r.safety_ok for r in candidate),
        "judge_drop_within_0.02": (cand_score - base_score) >= -0.02,
        "cost_increase_within_15pct": cand_cost <= base_cost * 1.15,
        "p95_latency_within_15pct": p95_cand <= p95_base * 1.15,
    }
    report = {
        "passed": all(checks.values()),
        "checks": checks,
        "delta_score": round(cand_score - base_score, 4),
        "cost_ratio": round(cand_cost / base_cost, 3),
        "p95_ratio": round(p95_cand / p95_base, 3),
    }
    return report["passed"], report


if __name__ == "__main__":
    base = [CaseResult(f"c{i}", True, True, 0.86, 1200 + i * 20, 3200, 350, 2000) for i in range(20)]
    cand = [CaseResult(f"c{i}", True, True, 0.88, 1250 + i * 20, 3100, 340, 2200) for i in range(20)]
    ok, summary = evaluate_gate(base, cand)
    print(json.dumps(summary, ensure_ascii=False))
    print(json.dumps(emit_otel_genai_span("c0", "gpt-4.1-mini", "support@v14", cand[0])))
```

### 3.3 最小可用 LLMOps（1 周落地里程碑）

不需要第一天就买重型商业套件，按 5 个部件即可覆盖 80% 生产风险：

| 阶段 | 核心交付物 | 验收标准 | 预估工时 (人天) |
| --- | --- | --- | ---: |
| Day 1-2 | `50-200` 条 Golden Dataset + 离线门禁脚本 | 覆盖高频意图、边界拒答与历史线上事故 | 2.0 |
| Day 3 | OTel GenAI 埋点 + 自部署 Langfuse / Phoenix | 单请求可串联检索、模型、工具与成本 | 1.0 |
| Day 4 | Prompt 配置中心化 + 版本标签与回滚开关 | 改 Prompt 无需重新构建业务镜像，30 s 回滚 | 1.0 |
| Day 5 | 成本/质量日报 + 日环比告警 + Bad Case 标注表 | 成本日环比 `+50%` 自动告警，点踩直通标注队列 | 1.0 |

## 四、生产踩坑与线上排障清单

| 线上现象 | 典型根因 | 核心观测指标 | 最小止血修复 |
| --- | --- | --- | --- |
| 离线评测全绿，上线后用户点踩暴涨 | Golden Dataset 停留在半年前的理想样例，未覆盖真实脏输入与多轮追问 | `online_thumbs_down_rate` vs `offline_eval_score` | 每周强制抽样线上低分/转人工会话，按 30% 比例滚动注入回归集 |
| 线上成本日环比突增 2-5 倍 | Agent 工具报错触发死循环、上下文未截断或 Prefix Cache 失效 | `tokens_per_session_p95`, `avg_steps_per_task` | 开启单会话步数/Token 硬熔断，按 `trace_id` 聚合 Top 10 异常会话止血 |
| 没人发版，但"模型突然变笨" | 使用浮动别名（如 `latest`）导致上游静默升级权重，或 RAG 索引更新引入噪声 | 定时哨兵集得分 `canary_sentinel_score` | 生产锁定不可变模型快照 ID，定时每小时跑固定哨兵集并监控变化率 |
| 观测后端存储费用反超模型费用 | 全量保存 100K 上下文原文 + 高基数标签（如把 `user_id` 放进 Prometheus metric label） | `otel_ingest_gb_per_day`, `metric_series_count` | Metric 只留低基数维度（`app/model/status`）；高基数字段进 Trace，正文按 5%-10% 采样且错单 100% 保留 |
| LLM-as-Judge 评分与人工体感背离 | Judge 模型存在长度偏置/自偏好，或评分 Rubric 过于笼统 | `judge_human_cohen_kappa` | 拆分为二元原子检查项（pass/fail），每月抽 100 条人工双盲校准（目标 $\kappa \ge 0.75$） |
| 线上 SSE 异步链路 Trace 断裂 | 线程池切换、WebFlux/MQ 异步消费未透传 `traceparent` 上下文 | `orphan_span_ratio` | 在线程池包装器与 MQ Header 强制透传 OTel Context，SSE 结束/异常回调统一 close Span |

::: details 进阶深挖：线上抽样策略（Tail-Based Sampling）与影子流量隔离
**1. 为什么 Head-Based 随机采样会漏掉关键事故**：若在请求入口随机丢弃 95% 的 Trace，出现偶发 0.5% 的幻觉或工具越权时，排障几乎抓不到现场。生产应使用 OTel Collector 的 **Tail-Based Sampling**：先把整条 Trace 在内存缓冲 30-60 s，满足以下任一条件则 **100% 保留**——HTTP/工具报错、延迟超 P95、Token 超阈值、护栏拦截、触发降级或用户点踩；其余正常请求再按 2%-5% 采样落盘。

**2. 影子流量（Shadow Traffic）的副作用防线**：对比新旧 Prompt 或模型时，影子链路必须运行在 **Read-Only / Dry-Run** 模式下。对所有具写副作用的工具（退款、发券、改订单、发邮件），在 Tool Gateway 层拦截影子请求并返回 Mock 回执，仅记录"计划调用的工具名与参数 Diff"，严禁对真实用户产生双倍扣款或重复通知。
:::

## 五、延伸阅读与关联实验

- [模型网关与多模型路由](/engineering/llm-gateway) 与 [MaaS 平台与模型服务治理](/engineering/maas-platform)：理解 LLMOps 与流量层、平台层的职责切分。
- [发布溯源控制面](/engineering/llm-release-provenance-control-plane)：Prompt、索引、Tool 与模型快照的不可变版本绑定。
- [评估发布门禁](/interview/evaluation-release-gates) 与 [在线评估与灰度运营](/interview/online-evaluation-rollout-operations)。
- [数据反馈飞轮运营手册](/interview/llm-data-feedback-operations-playbook) 与 [LLM-as-Judge 校准手册](/interview/llm-as-judge-calibration-playbook)。
- [Java / Spring AI 生产架构系统设计](/interview/java-ai-production-architecture-system-design)：WebFlux、线程池与 MQ 场景下的 Trace 传播细节。
- [Lab 02：结构化评估实验](/labs/lab02-structured-eval) 与 [Lab 05：生产网关与评估](/labs/lab05-production-gateway-eval)。

## 六、高频面试追问

**Q1：LLMOps 和传统 MLOps 最大的本质区别是什么？**
迭代单元与评估机制同时变了。MLOps 围绕重训权重（周/月级）和确定性数值指标（AUC/F1）；LLMOps 围绕 **Prompt + RAG 配置 + Tool Schema + 路由** 的快速组合（小时/天级），输出非确定且推理 Token 是主要可变成本。因此 Prompt 必须像代码一样做版本化、CI 回归与灰度，同时用"确定性断言 + 校准后的 LLM-as-Judge + 人工抽检"替代单一离线指标。

**Q2：线上怎么第一时间发现"模型变笨了"，而不是等用户投诉？**
建立三道防线：第一，**主动哨兵**（每小时用固定 50-100 条核心题探测锁定快照，捕捉上游静默漂移）；第二，**质量层抽样告警**（5% 线上流量异步送 Judge 评忠实度，叠加拒答率、Schema 失败率、工具重试率的变化率告警）；第三，**业务层先行指标**（转人工率、重复追问率、点踩率 7 日同比）。盯变化率而非静态绝对值。

**Q3：成本突然翻倍，你的 5 分钟排障顺序是什么？**
按乘法公式 `总成本 = 调用量 * (单次输入 + 输出 * 价差比) * 路由单价` 拆解：先看 Trace 按租户/应用聚合的调用量是否异常（业务暴涨、爬虫滥用或 Agent 死循环）；再看单次 Token 是否膨胀（多轮历史未压缩、RAG 召回变长、工具返回整页 HTML）；接着查 `cached_tokens` 命中率是否下跌、是否触发了向高价模型的异常 Failover 或重试放大；止血先靠配额与步数熔断。

**Q4：一次高风险 Prompt 变更如何安全发布到生产？**
严格走四步：1) 将 Prompt 变更打包进 PR，自动跑 Golden Dataset + 安全红队集 + 成本/延迟对比，挡住"修好 A 坏了 B"的隐性回归；2) 高风险改动先开 Shadow 影子流量（写工具必须 Mock 隔离），离线核对参数与回答 Diff；3) Canary 灰度 1% -> 5% -> 25% -> 100%，盯三层指标与护栏拦截率；4) 保留上一版不可变版本号，异常时配置中心 30 秒内一键回滚。

**Q5：Bad Case 回到团队手里，应该怎么变成数据飞轮而不是"打补丁"？**
严禁拿到 Bad Case 直接往 System Prompt 里叠"严禁/必须"。正确流程是**先归因到环节**（文档缺失、检索未召回、Rerank 排序错、Tool 描述歧义、Prompt 冲突还是模型推理上限），在对应环节做最小修复；同时把脱敏后的样本与期望标准加入 Golden Dataset 防复发；当同类高价值样本积累到千条量级且 Prompt 收益见顶时，再考虑 SFT/DPO 固化。

**Q6：为什么越来越多团队要求观测埋点遵循 OpenTelemetry GenAI 规范？**
早期各框架（LangChain/LlamaIndex/商业 APM）私有埋点格式互不兼容，换观测平台或混用多框架时 Trace 无法拼接，且 Prometheus/Grafana 等现有 SRE 体系看不到 LLM 指标。采用 OTel GenAI 语义规范后，业务只维护一套标准埋点，后端可自由切换或双写 Langfuse、Phoenix 与公司既有 APM，避免厂商锁定。
