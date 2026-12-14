---
title: "Agent 工作流工程化：状态机、幂等与可恢复系统"
stageId: l3-advanced
trackRole: deep-dive
order: 167
difficulty: 进阶
readingTime: 18 分钟
updated: "2026-12"
prerequisites:
  - text: AI 工作流 vs Agent 编排边界
    link: /agent/workflow
  - text: L3-05 Agent 框架选型对比
    link: /learn/l3-advanced/05-frameworks-comparison
outcomes:
  - 掌握 DAG、有环状态图与耐久工作流运行时的选型差异与恢复语义
  - 设计强类型状态契约、NodeResult 判别联合、退避重试、熔断器与 Saga 补偿机制
  - 建立覆盖版本快照、超时预算、人工审批防篡改与全链路 Trace 的上线检查清单
---

# Agent 工作流工程化：状态机、幂等与可恢复系统

> **定位与姊妹页分工**：本文把 AI 工作流当作会调用模型、工具、人工与外部系统的分布式状态机来工程化设计，聚焦强类型契约、重试/熔断、Saga 补偿、超时预算与可观测性。关于五种编排模式选型见 [AI 工作流 vs Agent](/agent/workflow)；关于 Durable Execution 底层 Checkpoint 与重放机制见 [耐久执行与 Checkpoint 工作流](/agent/durable-agent-workflows)；关于 LangGraph 生产部署见 [LangGraph 生产化架构](/engineering/langgraph-production)；关于低代码平台运维治理见 [Dify 与 Coze 工作流生产治理](/agent/dify-coze-workflow-production)。

## 一、问题定义与 2025-2026 现状校准

一个可上线的 AI 工作流不是“画布上连几个 API”，而是由七个强约束对象构成的**含 LLM 节点的分布式状态机**：

```text
触发器 -> 输入契约 -> 任务状态(run_snapshot) -> 节点执行 -> 决策/路由 -> 外部副作用 -> 输出契约
                        |                          |                        |
                    版本 / 权限                 Trace / 指标            审批 / 幂等 / Saga
```

- **触发器**：HTTP、消息队列、定时器或事件流，必须携带 `tenant_id`、调用主体（principal）、幂等键与 `trace_id`，而非一段裸自然语言。
- **输入 / 输出契约**：基于 JSON Schema / Pydantic / DTO 显式定义字段、枚举、边界与数据密级；将**自然语言回复**与**业务动作回执**拆开。
- **任务状态**：包含 `run_id`、当前节点、业务对象版本、已固化的 Prompt/模型/索引/工具版本、重试计数、剩余预算与审批状态。**状态不是聊天记录的同义词**。
- **决策与副作用分离**：权限、金额阈值与提交门禁由代码/策略引擎执行；LLM 仅产出受约束的语义候选；所有写操作必须带幂等键、授权快照与补偿路径。

| 层次 | 控制流决定者 | 典型能力 | 主要风险 | 生产基线策略 |
| --- | --- | --- | --- | --- |
| 传统自动化 | 开发者 / 规则引擎 | 触发、ETL、同步、通知 | 配置漂移、重复执行 | 幂等、重试、死信队列、告警 |
| AI Workflow | 预定义骨架 + LLM 语义节点 | 分类、抽取、RAG、草稿 | 幻觉、格式漂移、成本 | Schema Gate、EDD 评测、回退 |
| Agent | LLM 依观察动态规划 | 探索、多步工具循环、委派 | 死循环、越权、长尾延迟 | 限步/预算、沙箱、人审、Trace |

**2025-2026 现状校准**：生产竞争焦点已从“能否调通模型”转向**六项运行时底座能力**：（1）耐久执行（Durable Execution）成为长任务默认项；（2）人工审批从“末尾弹窗”前移为运行时 `interrupt/resume` 原语；（3）工具互联进入 `Tool Gateway` 治理阶段（身份、最小权限、撤权、审计）；（4）低代码与代码运行时分层共存而非互斥；（5）`EDD`（Eval-Driven Development）进入工作流版本发布门禁；（6）模型输出一律视为**不可信输入**。

## 二、核心机制、架构与选型对比

### 1. DAG vs 有环状态图 vs 耐久事件溯源

| 编排形态 | 代表实现 | 典型最大步数 | 状态持久化开销 (ms) | 支持人工挂起时长 | 重启恢复方式 | 适用场景 |
| --- | --- | ---: | ---: | --- | --- | --- |
| 静态 DAG | Airflow / 轻量画布 | 5 - 30 | 5 - 20 | 分钟 - 小时 | 按节点重跑 | 批处理、固定多步抽取/ETL |
| 有环状态图 | LangGraph / 自研 FSM | 5 - 50 | 10 - 40 | 小时 - 天 | Checkpoint 断点续跑 | 反思循环、受控 Agent、人机审批 |
| 耐久事件溯源 | Temporal / Restate | 10 - 500+ | 15 - 60 | 天 - 月 | 确定性 History Replay | 跨系统长事务、Saga 补偿、高 SLA |

### 2. 强类型节点契约与切分粒度

每个节点（包括 LLM 节点）应返回统一判别联合，禁止吞掉异常后返回“系统繁忙请重试”这类自然语言：

```ts
type NodeResult<T> =
  | { kind: "ok"; data: T; evidence?: EvidenceRef[] }
  | { kind: "retryable_error"; code: string; retry_after_ms?: number }
  | { kind: "business_reject"; code: string; detail: string }
  | { kind: "needs_approval"; proposal: ProposalRef; expires_at: string }
  | { kind: "fallback"; reason: string; next: "human" | "manual_queue" };
```

**节点切分四边界**：不要过粗（重试会重复昂贵或有副作用操作），也不要过细（持久化与调度开销放大）。按 **（1）一个授权边界、（2）一个外部副作用、（3）一类可独立重试的失败、（4）一个可度量质量目标** 拆分。例如“查询客户”与“更新客户等级”必须拆分，前者只读可自动重试，后者写入需审批与幂等。

### 3. 重试、退避、熔断与 Saga 补偿矩阵

| 失败类型 | 是否重试 | 退避策略 | 熔断器动作 | 补偿 / 恢复动作 |
| --- | --- | --- | --- | --- |
| 429 限流 / 503 抖动 / 超时 | 是（2 - 3 次） | 指数退避 + Full Jitter | 计入滑动窗口错误率 | 写操作重试前**先查外部回执** |
| LLM JSON 解析 / Schema 失败 | 是（1 - 2 次） | 立即带错误摘要修复重试 | 单独统计格式漂移率 | 失败后降级强模型或人工队列 |
| 401/403 越权 / 400 参数非法 | 否 | 不重试 | 不触发下游熔断 | 立即 `business_reject` 并记审计 |
| 跨系统步骤 N 失败（前序已提交） | 否（直接转补偿） | 补偿动作本身可退避重试 | 标记事务异常告警 | 逆序执行 Saga 补偿 + 对账任务 |
| 下游连续错误率超阈值（如 50%） | 否（快速失败） | 进入 Half-Open 探活 | Open 状态拒绝流量 | 切备用模型/只读降级/入延迟队列 |

### 4. 可上线工作流 12 项核心检查清单

| 治理域 | 关键问题 | 最小生产实现 |
| --- | --- | --- |
| 版本与隔离 | 谁启动了哪一版？ | 入场固化 `run_snapshot`（DSL/Prompt/模型/索引/工具版本），在途 run 不受热更新影响 |
| 契约与粒度 | 输入验证与单节点重跑？ | 入口 Schema 校验；纯计算、只读、写入三类节点分离，支持按节点重跑 |
| 恢复与事务 | 故障恢复与幂等补偿？ | `idempotency_key = tenant:biz_id:action:ver`；跨系统走 Saga（预留 -> 确认 -> 补偿） |
| 权限与审批 | 哪些由模型决定？人审如何防篡改？ | 策略引擎做门禁；审批卡带 diff/证据/过期时间/签名，恢复时重验权限与对象版本 |
| 预算与凭证 | 预算如何封顶？密钥如何传递？ | 限 token/金额/步数/墙钟时间；凭证存 Secret Manager，短期令牌按节点领取 |
| 观测与评测 | 如何排障、回归与解释争议？ | 贯穿 `trace_id -> run_id -> node_attempt_id -> tool_call_id -> biz_action_id`；确定性单测 + 生成性 `Golden Dataset` |

### 5. 低代码与代码化分层共存

```text
业务入口 / 运营配置
  -> 低代码画布（Dify / n8n / Coze）：表单、FAQ、轻量草稿、通知
  -> Tool Gateway：统一鉴权、限流、Schema 校验、幂等、审计
  -> 代码化编排（LangGraph / Temporal）：长事务、Saga 补偿、强测试、高 SLA
  -> 领域服务：CRM / 订单 / 合同 / 权限 / 财务
```

## 三、可运行代码与超时预算量化算例

下面给出可独立运行的 Python 3.11 状态机执行内核，包含强类型 `NodeResult`、指数退避重试、熔断器、幂等去重表与 Saga 逆序补偿账本：

```python
from dataclasses import dataclass, field
import random
import time
from typing import Any, Callable, Literal

ResultKind = Literal["ok", "retryable_error", "business_reject", "needs_approval", "fallback"]

@dataclass(frozen=True)
class NodeResult:
    kind: ResultKind
    data: Any = None
    code: str = ""

@dataclass
class CircuitBreaker:
    failure_threshold: int = 3
    reset_timeout_s: float = 15.0
    failures: int = 0
    opened_at: float | None = None

    def allow(self) -> bool:
        if self.opened_at is None:
            return True
        if time.monotonic() - self.opened_at >= self.reset_timeout_s:
            return True  # half-open probe
        return False

    def record(self, ok: bool) -> None:
        if ok:
            self.failures = 0
            self.opened_at = None
        else:
            self.failures += 1
            if self.failures >= self.failure_threshold:
                self.opened_at = time.monotonic()

@dataclass
class SagaRunner:
    deadline_monotonic: float
    token_budget: int
    tokens_used: int = 0
    idempotency_store: dict[str, NodeResult] = field(default_factory=dict)
    compensations: list[tuple[str, Callable[[], None]]] = field(default_factory=list)
    breakers: dict[str, CircuitBreaker] = field(default_factory=dict)

    def execute_step(
        self,
        name: str,
        idem_key: str,
        fn: Callable[[], tuple[NodeResult, int]],
        compensate: Callable[[], None] | None = None,
        max_attempts: int = 3,
        base_backoff_s: float = 0.05,
    ) -> NodeResult:
        if idem_key in self.idempotency_store:
            return self.idempotency_store[idem_key]
        breaker = self.breakers.setdefault(name, CircuitBreaker())
        for attempt in range(1, max_attempts + 1):
            if time.monotonic() >= self.deadline_monotonic:
                return NodeResult("fallback", code="deadline_exceeded")
            if self.tokens_used >= self.token_budget:
                return NodeResult("fallback", code="token_budget_exceeded")
            if not breaker.allow():
                return NodeResult("fallback", code="circuit_open")
            res, spent = fn()
            self.tokens_used += spent
            if res.kind == "ok":
                breaker.record(True)
                self.idempotency_store[idem_key] = res
                if compensate is not None:
                    self.compensations.append((name, compensate))
                return res
            if res.kind != "retryable_error":
                return res
            breaker.record(False)
            if attempt < max_attempts:
                sleep_s = min(base_backoff_s * (2 ** (attempt - 1)), 0.5)
                time.sleep(random.uniform(0.0, sleep_s))
        return NodeResult("fallback", code=f"{name}_retries_exhausted")

    def rollback(self) -> list[str]:
        rolled_back: list[str] = []
        while self.compensations:
            step_name, comp_fn = self.compensations.pop()
            comp_fn()
            rolled_back.append(step_name)
        return rolled_back

if __name__ == "__main__":
    log: list[str] = []
    runner = SagaRunner(deadline_monotonic=time.monotonic() + 10.0, token_budget=5000)
    r1 = runner.execute_step(
        "reserve_quota", "t1:ord9:reserve:v1",
        lambda: (NodeResult("ok", {"hold_id": "H-1"}), 0),
        compensate=lambda: log.append("release_H-1"),
    )
    r2 = runner.execute_step(
        "create_ticket", "t1:ord9:ticket:v1",
        lambda: (NodeResult("business_reject", code="policy_denied"), 420),
    )
    if r2.kind != "ok":
        undone = runner.rollback()
        print({"status": "compensated", "r1": r1.kind, "r2": r2.code, "undone": undone, "log": log})
```

### 端到端超时与重试预算账本（假设上游 SLA = 30.0 s）

为避免内部节点重试叠加突破上游网关超时，必须满足 $\sum_{i} (t_i \cdot m_i + b_i) + t_{\text{overhead}} \le T_{\text{SLA}}$：

| 节点 | 单次超时 $t_i$ (s) | 最大尝试 $m_i$ | 退避总上限 $b_i$ (s) | 最坏耗时 (s) | 占 SLA 比例 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1. 输入校验与 RAG 检索 | 2.0 | 2 | 0.5 | 4.5 | 15.0% |
| 2. LLM 结构化抽取与分类 | 6.0 | 2 | 1.0 | 13.0 | 43.3% |
| 3. 只读业务 API 聚合 | 2.5 | 2 | 0.5 | 5.5 | 18.3% |
| 4. 写入提案（经 Tool Gateway） | 3.0 | 2 | 0.5 | 6.5 | 21.7% |
| 编排持久化与网络开销 | - | - | - | 0.5 | 1.7% |
| **合计（硬预算）** | - | - | - | **30.0** | **100.0%** |

## 四、生产踩坑与线上排障清单

| 线上现象 | 根因定位 | 关键观测指标 | 最小修复动作 |
| --- | --- | --- | --- |
| 同一业务事件触发重复建单/扣费 | 仅配置了节点重试，写入 API 未校验 `idempotency_key` | `duplicate_biz_action_total`、`retry_rate` | 生成确定性幂等键，重试前先查外部回执 |
| 在途长任务恢复后行为异常 | 修改画布或 Prompt 后未冻结 `run_snapshot`，恢复时加载了新版 | `snapshot_version_mismatch`、`resume_fail_rate` | 创建 run 时持久化不可变版本快照，灰度仅作用于新 run |
| 批准了旧报价却发出新报价 | 审批恢复存在 TOCTOU 竞态，未校验业务对象版本与过期时间 | `stale_approval_reject_count` | 审批提案绑定 `object_version` + 签名 + TTL，恢复时二次校验 |
| 403/400 错误持续触发重试与告警 | 节点吞掉异常返回通用文本，编排器无法区分可重试错误 | `non_retryable_retry_total` | 统一改为 `NodeResult` 判别联合，仅对 `retryable_error` 重试 |
| 下游抖动时整条链路雪崩超时 | 无熔断器、无 Full Jitter 且各节点超时之和大于网关 SLA | `upstream_504_rate`、`circuit_open_seconds` | 按 SLA 倒推单节点预算，启用 Jitter 与熔断快速失败 |
| 日志平台出现用户手机号或 API Key | 默认序列化完整 state 与工具请求头入日志 | 敏感扫描命中数、`pii_redaction_bypass` | 凭证只存引用 ID，state 正文脱敏/加密或外置对象存储 |

::: details 进阶深挖：系统设计实战——企业异常工单处理工作流与项目讲法
**需求**：监控告警触发后检索 Runbook、查询 CMDB 与指标、生成处理方案；涉及生产变更必须经值班工程师批准；网络波动、人员离线与重复告警不能造成重复建单或越权变更。

```text
Alert API -> 签名/去重 -> Run 创建器(固化 run_snapshot) -> LLM 解析与分类
                                                             |-> 规则路由 -> RAG Runbook
                                                             |-> 只读 CMDB / 指标工具
                                                             |-> 方案草稿 + 风险策略 Gate
                                                             |-> Human Approval (Interrupt + 签名)
                                                             |-> Tool Gateway (action_token + 幂等键) -> ITSM
                                                             -> Trace / 审计 / EDD 评测回流
```

**六个关键设计点**：（1）告警指纹 + 服务 + 时间窗生成去重键，重复告警挂载到已有 run；（2）LLM 只输出分类枚举、候选 Runbook、证据引用与结构化提案；（3）只读与写入工具物理隔离，写入仅接受审批签发的一次性 `action_token`；（4）状态落关系库/耐久存储，敏感正文不进普通日志；（5）重试超限入人工待办队列，恢复前以外部 ITSM 回执为事实源；（6）灰度期仅开放只读建议模式，利用历史告警回放评测分类、检索与恢复正确率。

**面试项目讲法模板**：“我们把告警处理重构为带状态的 `Workflow` 而非自由聊天机器人。入口先做租户鉴权与告警去重并固化 `run_snapshot`；LLM 只负责分类与 Runbook 证据归纳，CMDB 查询全部只读。触发变更单前在运行时 `interrupt`，把参数 diff、风险等级与证据送值班人审批，恢复时重验权限与对象版本，再通过 `Tool Gateway` 带一次性 `action_token` 和幂等键写 ITSM。上线后核心指标为人工接管率、工具成功率、重复副作用为零、P95 时延与单 run 成本。”
:::

## 五、延伸阅读与关联实验

- 编排与耐久执行：[AI 工作流 vs Agent](/agent/workflow) | [耐久执行与 Checkpoint 工作流](/agent/durable-agent-workflows) | [LangGraph 生产化架构](/engineering/langgraph-production)
- 工具与安全边界：[Function Calling 与 MCP](/agent/function-calling-mcp) | [工具调用安全治理](/agent/tool-safety) | [Tool Gateway 安全设计](/interview/tool-gateway-security-design)
- 低代码协同：[Dify 与 Coze 工作流生产治理](/agent/dify-coze-workflow-production) | [n8n AI 工作流生产化](/agent/n8n-ai-workflow-production)
- 专项面试剧本：[事务副作用与补偿剧本](/interview/agent-effect-transaction-compensation-playbook) | [人工审批与异常交接剧本](/interview/llm-human-approval-exception-handoff-playbook) | [L3-05 框架选型对比](/learn/l3-advanced/05-frameworks-comparison)
- 官方文档：[LangGraph Overview](https://docs.langchain.com/oss/python/langgraph/overview) | [LangGraph Interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts) | [Temporal Workflow Execution](https://docs.temporal.io/workflow-execution)

## 六、高频面试追问

**Q1：为什么不能让 LLM 直接决定工作流的所有分支与写操作？**
权限、金额阈值、合规红线和业务状态迁移必须**可解释、可单测、确定性执行**。LLM 擅长语义归纳与候选生成，但其输出是概率性的；工程上必须让模型产出结构化候选，再由确定性代码与策略引擎做门禁裁决。

**Q2：重试（Retry）和幂等（Idempotency）分别解决什么问题？为什么缺一不可？**
重试解决的是瞬时故障（网络抖动、429/503），提高最终成功率；幂等保证同一动作因超时重试或任务重放被多次投递时，外部系统只生效一次。只做重试会导致重复扣款或重复发信；只做幂等则无法跨过临时网络错误。

**Q3：跨系统 AI 工作流为什么不能靠数据库本地事务回滚，而要用 Saga？**
AI 工作流调用的往往是异构外部系统（CRM、邮件、支付、ITSM、第三方 MCP 服务），它们既不在同一个数据库实例内，也不支持两阶段提交（2PC），且中间可能夹杂长达数小时的人工审批。Saga 通过“可撤销预留 + 显式逆向补偿 + 定期对账”实现最终一致性。

**Q4：人工审批节点恢复执行时，最容易忽略的安全漏洞是什么？**
**TOCTOU（Time-of-Check to Time-of-Use）竞态**。从发起审批到人工点通过可能间隔数小时，期间报价金额、库存、客户状态或审批人权限都可能变化。必须在审批提案中锁定 `object_version`、`proposal_hash` 与 `expires_at`，恢复执行前重新校验权限、版本与幂等键。

**Q5：静态 DAG、有环状态图（LangGraph）和耐久工作流（Temporal）怎么选？**
固定前向批处理选 DAG；含反思循环、动态路由与受控 Agent 工具调用选有环状态图；涉及跨天/跨月挂起、强事务 Saga 补偿、进程崩溃零丢状态的高 SLA 业务选 Temporal（或用 Temporal 承载外层长事务，内部单个 Activity 运行 LangGraph）。

**Q6：工作流的超时预算应该如何设计，才能防止重试风暴？**
遵循**自顶向下预算切分**：从上游入口 SLA 扣除序列化开销，按节点历史 P99 分配单次超时、最大尝试次数与指数退避上限，确保最坏总耗时不超过截止时间（`deadline`），并在 context 中透传剩余 deadline；同时结合 Full Jitter 与熔断器避免并发齐步重试。

**Q7：上线一个 AI 工作流后，应该用哪些指标证明它达到生产标准？**
不能只看“主观回答满意度”。需拆成三层指标：业务层（任务完成率、人工节省时长、审批拒绝率）、可靠性层（Schema 合法率、工具成功率、故障恢复成功率、**重复/越权副作用为零**、P95 时延）、经济层（单 run 成本、缓存命中率、每类失败的重试浪费占比）。
