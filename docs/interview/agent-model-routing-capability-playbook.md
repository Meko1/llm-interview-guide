---
title: "Agent 模型路由、降级与能力契约实战手册"
stageId: l4-mastery
trackRole: playbook
order: 302
difficulty: 进阶
readingTime: 18 分钟
updated: "2026-12"
prerequisites:
  - text: Workflow 与 Agent 边界决策
    link: /learn/l3-advanced/02-workflows-vs-agents
  - text: 可靠性、可观测与 FinOps 治理
    link: /learn/l4-mastery/06-reliability-observability-finops
outcomes:
  - 将模型配置从松散字符串升级为包含工具、Schema、区域与数据策略的 Capability Contract
  - 设计“先凭证轮换、再兼容降级、遇弱能力 fail-closed”的四层路由与状态机
  - 构建主模型、辅助 slot 与子 Agent 的角色分工矩阵，并量化降级与路由成本收益
---

# Agent 模型路由、降级与能力契约：Claude Code / Codex / OpenClaw / Hermes

> **定位与姊妹页分工**：通用 MaaS 网关解决“HTTP 请求发给哪个推理节点”，本手册聚焦 Agent Runtime 内部的 session、子 Agent、规划、工具循环、压缩、视觉与审批各自选谁，以及主模型故障时能否切换、切换后是否仍有资格执行写动作。通用 MaaS 计费与供应商治理见 [MaaS 平台生产化高频问答](/interview/maas-production-qna)，发布评测门禁见 [LLM 评测与发布门禁实战](/interview/evaluation-release-gates)，后台并发与任务预算见 [Agent 自动化与后台编排生产设计](/interview/agent-automation-orchestration-playbook)。

## 一、问题定义与 2025-2026 现状校准

只把备用 URL 写进网关配置，会把一个 provider 可用性抖动放大为质量、成本与安全事故。2025-2026 年的 Agent 运行时普遍采用“强模型规划 + 专用编码/视觉模型 + 低价小模型辅助”的混合拓扑，同一条模型别名在不同 provider 上的 `tool_calling`、`json_schema`、reasoning effort 与数据留存策略往往并不等价。

因此“Fallback 成功”必须拆分为 **Provider HTTP 成功** 与 **业务 Contract 成功** 两个口径，并受以下生产 SLO 约束：

| 路由与降级指标 | 生产目标阈值 | 告警红线 | 统计口径 |
| --- | ---: | ---: | --- |
| 路由后 Schema 校验通过率 | `>= 99.2%` | `< 97.5%` | 发生 fallback 后满足严格 Output Contract 的请求占比 |
| 非法静默降级次数（Strict Violation） | `0` | `> 0` | 用户 pin、高敏跨域或写操作被自动切换弱模型的次数 |
| Prefix Cache 命中率（同 Session） | `>= 72%` | `< 50%` | 因保持同 provider/profile 粘性而复用的输入 token 占比 |
| 凭证轮换恢复耗时 P95 | `<= 1.5 s` | `> 5.0 s` | 触发 429 后完成同 provider auth profile 切换并首包返回 |
| 辅助任务分流节省率 | `>= 38%` | `< 20%` | 压缩 / 分类 / 摘要切小模型后相对全主模型的费用降幅 |
| 安全拒绝跨模型绕过次数 | `0` | `> 0` | 因 safety refusal 触发弱模型重试的次数 |

## 二、核心机制、架构与选型对比

### 2.1 模型路由的四个层次

| 层次 | 决策对象 | 典型场景 | 常见错误做法 |
| --- | --- | --- | --- |
| 网关层 | provider / region / endpoint | 同模型跨可用区、限流、合规路由 | 只按单价或 TTFT 排序 |
| Runtime 主循环 | 本次 session 或 run 主模型 | coding、research、operations | 每个 turn 随机切换破坏 Prefix Cache |
| 子任务 / 辅助 slot | 压缩、视觉、审批、检索摘要 | 小模型做 title/摘要，大模型做计划 | 所有节点复用同一高价推理模型 |
| 故障恢复层 | profile rotation、fallback、strict fail | 429 先换同 provider key，再换模型 | 用户显式指定模型却静默替换 |

### 2.2 Capability Contract 维度与失效安全动作

| 能力维度 | Agent 强依赖原因 | 降级缺失时的安全动作 |
| --- | --- | --- |
| `tool_calling` | 决定计划能否转为受约束 tool call | 禁止写工具，重新规划或转人工 |
| `json_schema` | 下游 parser、审批单与状态机依赖 | 校验失败即阻断，禁用正则/自然语言猜测 |
| `vision_pdf` | 浏览器截图、UI 操作与文档解析 | 降级纯文本时显式声明视觉信息损失 |
| `context_window` | 仓库代码、工具结果与证据装填 | 触发分层检索或压缩，禁止静默截断 |
| `reasoning_effort` | 复杂规划质量与成本/时延平衡 | 提高 effort 或走 verifier，不无限重试 |
| `region_data_policy` | 合规、主权与零训练留存要求 | 严禁跨区域 fallback |
| `safety_refusal` | 高风险动作拒绝与内容边界 | 转人工复核，禁止换弱模型绕过拒绝 |

### 2.3 选择与 Fallback 状态机

```text
admission -> selected(primary, auth_profile) -> running
  -> [429 / quota] -> rotate_profile (same tenant/provider, cooldown) -> running
  -> [5xx / overload / timeout] -> fallback_candidate -> capability_recheck -> running
  -> [strict / pinned / safety_refusal / schema_mismatch] -> fail_closed | human_review | read_only
```

关键边界矩阵：

| 任务场景 | 允许自动 Fallback | 约束说明 |
| --- | --- | --- |
| 普通摘要 / 只读研究 | 是（需能力相容） | 记录 `route_reason` 与 `capability_diff` |
| 用户显式 pin 模型 / profile | 默认否 | 返回明确错误或请求用户确认改选 |
| Cron / 后台批处理 | 按 job 单独声明 | 配置 `fallbacks: []` 表示 strict |
| 结构化写工具（改库 / 部署） | 仅完全 schema/tool 等价 | 能力变弱时旧 plan 失效，改出草稿或转人工 |
| 高敏数据 / 区域限制 | 仅同政策域候选 | 绝不因 5xx 跨越数据边界 |
| Context Overflow | 否（换小模型更差） | 先执行压缩、检索裁剪、拆任务或 checkpoint |
| Safety Refusal | 否 | 禁止把安全拒绝当网络错误做 failover |

### 2.4 主模型、辅助模型与四类 Runtime 映射

| 角色 / Runtime | 核心策略与官方文档依据 | 生产必做控制 |
| --- | --- | --- |
| Planner / Reviewer | 强推理模型、高 effort、可叠加独立 verifier | 固定 snapshot，不依赖 floating alias |
| Compressor / Classifier | 低价小模型或本地模型、严格输出 schema | 辅助输出仍为不可信输入，不可改审批状态 |
| Claude Code | [Model config](https://code.claude.com/docs/en/model-config) 支持 session `/model`、CLI、env 优先级及 Skill/Subagent effort 覆盖 | 自定义 Bedrock ARN 需显式声明 thinking/effort capability |
| Codex | [Codex Plan](https://help.openai.com/en/articles/11369540-using-codex-with-your-chatgpt-plan) 与 [GPT-5.2-Codex](https://developers.openai.com/api/docs/models/gpt-5.2-codex) 支持 snapshot 与 reasoning effort | 将 snapshot、effort、sandbox 与 `AGENTS.md` 写入同一证据 |
| OpenClaw | [Model failover](https://docs.openclaw.ai/model-failover) 先 auth rotation 再 fallback；[Cron](https://docs.openclaw.ai/cli/cron) 支持独立 `--fallbacks` | 显式 `/model` 为 strict；自动 fallback 持久化防并发回跳 |
| Hermes | [Configuring Models](https://hermes-agent.nousresearch.com/docs/user-guide/configuring-models) 拆分 main 与 auxiliary slot；[Provider Routing](https://hermes-agent.nousresearch.com/docs/user-guide/features/provider-routing) 支持参数校验 | 开启 `require_parameters: true` 与零 data collection，尊重 429 `Retry-After` |

## 三、可运行代码与量化算例

### 3.1 零依赖 Python Capability Router 与降级决策器

```python
from dataclasses import dataclass
from typing import List, Set, Dict, Any

@dataclass(frozen=True)
class ModelCandidate:
    model_id: str
    provider: str
    region: str
    context_k: int
    capabilities: Set[str]
    zero_data_retention: bool
    input_usd_per_1m: float
    output_usd_per_1m: float

NON_FALLBACK_ERRORS = {"safety_refusal", "context_overflow", "invalid_schema_input"}

def select_route(
    task: Dict[str, Any],
    registry: List[ModelCandidate],
    failure_class: str = "",
    same_provider_profiles_left: int = 0,
) -> Dict[str, Any]:
    # 1. 同 provider 限流优先轮换同租户合法 auth profile，保留缓存与语义一致
    if failure_class == "rate_limit_429" and same_provider_profiles_left > 0:
        return {"action": "ROTATE_PROFILE", "target": task["primary"], "reason": "429_same_provider"}

    # 2. 安全拒绝与上下文溢出绝不通过换弱模型绕过
    if failure_class in NON_FALLBACK_ERRORS:
        action = "COMPRESS_OR_SPLIT" if failure_class == "context_overflow" else "HUMAN_REVIEW"
        return {"action": action, "target": None, "reason": failure_class}

    # 3. 显式用户 pin 默认 strict
    if failure_class and task.get("selection_source") == "user_pinned":
        return {"action": "STRICT_FAIL", "target": None, "reason": "user_pinned_no_silent_fallback"}

    required = set(task["required_caps"])
    by_id = {c.model_id: c for c in registry}
    order = [task["primary"]] if not failure_class else task["fallbacks"]

    for cid in order:
        cand = by_id.get(cid)
        if not cand:
            continue
        if cand.region not in task["allowed_regions"]:
            continue
        if task.get("require_zdr") and not cand.zero_data_retention:
            continue
        if cand.context_k < task["min_context_k"]:
            continue
        missing = required - cand.capabilities
        if missing:
            if task.get("has_write_tools"):
                continue  # 写操作必须能力完全等价
            return {
                "action": "READ_ONLY_DEGRADE",
                "target": cand.model_id,
                "reason": f"missing_caps={sorted(missing)}",
            }
        return {
            "action": "ROUTE_FALLBACK" if failure_class else "ROUTE_PRIMARY",
            "target": cand.model_id,
            "invalidate_prior_plan": bool(failure_class and task.get("has_write_tools")),
            "reason": failure_class or "primary_admission",
        }

    return {"action": "FAIL_CLOSED", "target": None, "reason": "no_compatible_candidate"}

if __name__ == "__main__":
    reg = [
        ModelCandidate("pa/code-2026-07-01", "pa", "eu-west", 200,
                       {"tool_calling", "json_schema", "reasoning"}, True, 3.0, 15.0),
        ModelCandidate("pa/code-mini-2026-07", "pa", "eu-west", 128,
                       {"tool_calling", "json_schema"}, True, 0.4, 1.6),
        ModelCandidate("pb/code-pro-2026-06", "pb", "us-east", 200,
                       {"tool_calling", "json_schema", "reasoning"}, True, 2.5, 12.0),
    ]
    write_task = {
        "primary": "pa/code-2026-07-01",
        "fallbacks": ["pb/code-pro-2026-06", "pa/code-mini-2026-07"],
        "selection_source": "policy_default",
        "allowed_regions": {"eu-west"},
        "require_zdr": True,
        "min_context_k": 128,
        "required_caps": ["tool_calling", "json_schema", "reasoning"],
        "has_write_tools": True,
    }
    print("429 with spare key:", select_route(write_task, reg, "rate_limit_429", 2))
    print("5xx overload:", select_route(write_task, reg, "provider_5xx", 0))
    print("safety refusal:", select_route(write_task, reg, "safety_refusal", 0))
```

### 3.2 `model_selection_record` 契约与月度 FinOps 量化账本

```json
{
  "run_id": "r_1024",
  "role": "planner",
  "selection_source": "policy_default",
  "primary": "provider-a/coding-2026-07-01",
  "fallbacks": ["provider-a/coding-mini-2026-07", "provider-b/coding-pro-2026-06"],
  "required": ["tool_calling", "json_schema", "context>=128k"],
  "forbidden": ["cross_region", "training_data_collection"],
  "effort": "high",
  "policy_digest": "sha256:41ab90d3"
}
```

**量化算例（月均 50,000 次 Coding Agent 运行）**：
假设每次运行平均包含规划与编码主循环（输入 40k、输出 4k）与辅助操作（压缩、标题、风险预检、网页抽取，输入 30k、输出 2k）：

| 路由方案 | 主循环单价 (in/out) | 辅助单价 (in/out) | 单次运行成本 | 月度总成本 | 相对全主模型降幅 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 全量主模型（无分流） | USD 3.00 / 15.00 | USD 3.00 / 15.00 | USD 0.300 | USD 15,000 | 0.0% |
| 角色分流（辅助切小模型） | USD 3.00 / 15.00 | USD 0.30 / 1.20 | USD 0.191 | USD 9,570 | 36.2% |
| 角色分流 + 75% Prefix Cache | USD 0.75 命中 / 3.00 | USD 0.30 / 1.20 | USD 0.124 | USD 6,195 | 58.7% |

> 注：Prefix Cache 命中后输入按 0.25x 计费（`40k * (0.75 * 0.75 + 0.25 * 3.00) / 1M = USD 0.0525`，加上输出 `USD 0.060` 与辅助 `USD 0.0114` 合计 `USD 0.1239`）。若每 turn 随机切换 provider 导致缓存命中归零，月度将多支出 USD 3,375。

## 四、生产踩坑与线上排障清单

| 线上现象 | 根因定位 | 关键观测指标 | 最小侵入修复 |
| --- | --- | --- | --- |
| 主模型 429 后工具调用突然报 JSON 解析失败 | Fallback 路由到不支持 strict `json_schema` 的底层节点 | `fallback_schema_error_rate` | 在 provider routing 启用 `require_parameters: true` 与能力准入测试 |
| 费用飙升 2 倍但请求量未变 | 网关按实时延迟逐 turn 切 provider，Prefix Cache 全失 | `prefix_cache_hit_ratio`、`cost_per_run` | Session 级 sticky routing，仅在硬失败或冷却后切换 |
| 欧洲客户数据在主节点 5xx 时流入美区 | 备用列表未继承租户 `allowed_regions` 与 ZDR 约束 | `cross_region_route_violation` | Registry 强制按数据域预过滤候选，无可用节点时 fail-closed |
| 别名更新后未发版却出现大量工具幻觉 | 配置使用 floating alias 而非固定 date snapshot | `tool_call_error_by_snapshot` | 生产环境锁定 `model_snapshot`，升级走 Golden Dataset 门禁 |
| 自定义 Bedrock ARN 未开启 thinking 能力 | Runtime 内建表无法识别自定义部署名，静默降级 | `reasoning_tokens_zero_ratio` | 在 settings 中显式声明 effort、thinking 与 inter-tool capability |
| 429 切换了其他租户的 API Key 导致计费串账 | Auth profile rotation 池未按 tenant / principal 隔离 | `cross_tenant_credential_use` | Profile 池强绑定 `(tenant_id, principal_scope)`，禁止借用 |

**验收检查表**：
- [ ] 每个 Agent 角色均定义主模型、允许候选、必需能力、数据域、effort 与预算，禁用全局 floating alias。
- [ ] `selection_source`、snapshot、provider、region、profile 引用写入不可变 run manifest。
- [ ] 明确区分 429、5xx、timeout、billing、context overflow、schema failure 与 safety refusal。
- [ ] 用户 pin、写动作、高敏数据与不兼容 schema 默认 strict；fallback 后旧写计划失效并重验。
- [ ] 按 candidate bucket 监控 contract 成功率、tool error、cost、TTFT，异常自动摘除。

::: details 进阶深挖：60 秒面试辩护脚本与追问话术
**30 秒总答法**：我把模型路由从字符串 URL 配置升级为 Capability Contract。任务 admission 时按角色、风险、数据域、上下文长度、tool/JSON/视觉能力和预算，选定主模型 snapshot、辅助 slot 与兼容 fallback 链。故障恢复分两阶段：先做同租户、同 provider 的 auth profile rotation，再按失败分类决定是否 fallback。显式用户 pin、生产写操作、高敏数据域与 safety refusal 默认 strict，不静默降级。每次切换把 `selection_source`、失败分类、能力 diff 写入 manifest；只要能力变弱，就废止旧的高风险计划，退回只读、重规划或人工确认。

**加分延展（后 30 秒）**：在 FinOps 侧，把压缩、分类、摘要等辅助任务切给小模型可省约 36% 费用，而保持 session 级 sticky routing 守住 70% 以上 Prefix Cache 命中率，还能再省约 22%。观测上坚持区分 HTTP 200 与业务 Contract 成功率，任何候选模型的 schema 通过率或工具成功率跌破阈值就自动从 Capability Registry 摘除。
:::

## 五、延伸阅读与关联实验

- 内部学习路径：[Workflow 与 Agent 边界决策](/learn/l3-advanced/02-workflows-vs-agents)、[生产评测与 Judge 体系](/learn/l4-mastery/02-production-evals-judge)、[可靠性、可观测与 FinOps 治理](/learn/l4-mastery/06-reliability-observability-finops)
- 关联实战手册：[MaaS 平台生产化高频问答](/interview/maas-production-qna)、[LLM 评测与发布门禁实战](/interview/evaluation-release-gates)、[Agent 自动化与后台编排生产设计](/interview/agent-automation-orchestration-playbook)
- 官方外部参考：[Claude Code Model Config](https://code.claude.com/docs/en/model-config)、[OpenClaw Model Failover](https://docs.openclaw.ai/model-failover)、[Hermes Fallback Providers](https://hermes-agent.nousresearch.com/docs/user-guide/features/fallback-providers/)、[Hermes Provider Routing](https://hermes-agent.nousresearch.com/docs/user-guide/features/provider-routing)

## 六、高频面试追问

**Q1：为什么 `context_overflow` 不应该触发自动 fallback？**
多数 fallback 链是从大/强模型切向小/备用模型，窗口通常相等或更小，切换只会连续报错并浪费重试延迟。正确动作是进入确定性压缩瀑布（去重工具输出、结构化摘要、拆分任务或外部 checkpoint），只有当主模型本身窗口受限且备选为显式大窗口长上下文模型时才可路由升级。

**Q2：OpenRouter / 聚合网关按价格自动选底层 provider 有什么隐患？**
不同底层托管商对同一开源权重可能采用不同量化精度、截断 `tool_choice` 参数、关闭 strict JSON grammar，甚至开启请求数据留存。必须配置 `require_parameters: true`、显式 allowlist/denylist 与零数据留存策略，并按 `(model, provider)` 细粒度跑 contract test。

**Q3：为什么切换 fallback 模型后不能沿用原模型已经生成的写操作 plan？**
工具参数构造、边界条件校验与错误恢复策略高度依赖模型推理能力。弱模型按强模型的抽象计划执行时，容易遗漏前置校验或误填破坏性参数。涉及写库、发版或外发时，fallback 必须使旧 plan 失效，重新执行 prepare、policy check 与审批。

**Q4：如何在“主模型 429 突发”时避免多租户互相拖垮？**
建立三层配额隔离：同 provider 下按租户绑定独立 auth profile 与 token bucket；对后台 cron 与交互式用户流量分离队列与 priority class；429 响应严格尊重 `Retry-After` 并加随机抖动（jitter）进入冷却，避免惊群重试打穿备用模型。

**Q5：为什么不能用自然语言写“请多思考一下”替代 `reasoning_effort` 参数？**
自然语言提示对思考 token 消耗无硬上限且跨版本不可控，容易导致简单查询耗时暴涨或账单失控。把 `effort` 作为显式路由参数（如 `low`/`medium`/`high`），才能与任务角色、SLO、预算配额及离线评测分桶一一对应。

**Q6：怎么验证厂商宣传的“兼容 OpenAI Tool Calling”是不是真的可用？**
上线前在 Capability Registry 跑自动化 contract suite：覆盖嵌套 JSON Schema、必填字段缺失、并行多工具调用、长上下文（如 100k）下工具名保真、空结果/错误栈恢复、流式 chunk 拼接、拒绝响应与精确 token 计数；全部通过才签发 `verified` 状态进入生产路由。
