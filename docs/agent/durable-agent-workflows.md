---
title: "耐久化 Agent 工作流：Temporal、LangGraph、Restate 与 DBOS"
stageId: l3-advanced
trackRole: deep-dive
order: 165
difficulty: 进阶
readingTime: 20 分钟
updated: "2026-12"
prerequisites:
  - text: L3-05 Agent 框架与编排对比
    link: /learn/l3-advanced/05-frameworks-comparison
  - text: 工作流工程实践
    link: /agent/workflow-engineering
outcomes:
  - 理解确定性重放（Deterministic Replay）与非确定性 LLM Activity 的隔离边界
  - 能对比 Temporal、LangGraph Checkpointer、Restate 与 DBOS 并设计双层组合架构
  - 掌握幂等键、跨日 HITL 暂停/恢复、四层容错补偿与状态 Schema 版本演进
---

# 耐久化 Agent 工作流：Temporal、LangGraph、Restate 与 DBOS

> **定位与姊妹页分工**：工作流一旦跨越分钟、小时甚至多日人工审批周期，核心矛盾就从「模型答得准不准」变为「进程崩溃、网络超时、消息重投、版本发布后能否正确继续且不重复扣款/发信」。本页系统梳理 **Temporal / LangGraph Checkpointer / Restate / DBOS** 的耐久执行原理、重放边界、幂等键、HITL 恢复与版本演进。LangGraph 专项部署见 [LangGraph 生产化与系统设计](/engineering/langgraph-production)；恢复与人工 Steer 面试问答见 [长运行 Agent 检查点、恢复与人工 Steer](/interview/long-running-agent-recovery-playbook)；副作用补偿见 [Agent 副作用事务与补偿 Playbook](/interview/agent-effect-transaction-compensation-playbook)；审批交接见 [人工审批与异常交接 Playbook](/interview/llm-human-approval-exception-handoff-playbook)。

## 一、问题定义与 2025-2026 现状校准

耐久执行（Durable Execution）不是「把聊天记录存进 MySQL」。一套合格的耐久运行时至少满足六项契约：

1. **稳定执行身份**：每次运行绑定全局唯一 `workflow_id` / `thread_id` / `run_id`。
2. **进程外持久化进度**：节点状态与步骤结果落在外部持久日志或数据库，Pod 重启不丢进度。
3. **可追溯事件历史**：能还原已完成哪些步骤、输入快照、路由依据与关联外部回执。
4. **重放与副作用隔离**：恢复时识别已完成步骤并跳过重复调用，外部写操作受幂等键保护。
5. **零常驻算力等待**：等待人工审批、定时器或异步 Webhook 时释放计算 Worker。
6. **版本兼容演进**：发版后，等待数日的旧运行仍能按旧语义完成或经显式迁移安全继续。

2025-2026 年的工程校准有两条底线认知：

- **Checkpoint 不等于恰好一次外部副作用**：检查点只保证工作流自身状态不丢；发邮件、扣款、下单发生在外部业务世界，仍可能因「下游已执行但回执前进程崩溃」触发重放。**外部副作用必须依赖业务幂等键 + 回执查询 + 补偿（Saga）**。
- **双栈融合成为主流**：单纯用 Temporal 手写多轮上下文与流式体验较重，单纯用轻量 Agent 框架扛跨日长事务、定时器与严格版本治理又缺基础设施。生产普遍在 Temporal/Restate/DBOS 中选型承载外层业务生命周期，或在数据库直连轻量栈与 LangGraph 状态图之间做明确分工。

## 二、核心机制、架构与选型对比

### 2.1 确定性重放 vs 非确定性 LLM Activity

事件溯源型耐久引擎（Temporal / Restate / DBOS）的核心原理是**将编排代码与副作用/非确定性操作严格分层**：

```text
Workflow / Orchestrator（必须确定性 Deterministic）
  - 允许：纯函数分支、状态机流转、读取持久化事件历史
  - 禁止：直接调 LLM、直接 HTTP/DB 写入、raw time.now()、raw random()/uuid4()
        |
        | 首次运行：执行 Activity 并把结果写入 Event Journal
        | 崩溃重放：命中 Journal 直接返回历史结果，不再重新调 LLM / 工具
        v
Activity / Step（允许非确定性 Non-Deterministic）
  - LLM 推理、RAG 检索、外部 API、MCP 工具调用
  - 写操作必须携带由 workflow_id + step_seq 派生的确定性 idempotency_key
```

LangGraph 的 Checkpointer 机制略有不同：它按图节点的 **Superstep 边界**保存状态快照。使用 `interrupt()` 暂停等待人工审批时，恢复会**从当前节点开头重新执行**，因此节点设计必须遵守三条铁律：（1）**单一职责**——纯计算、审批、外部写入拆分到不同节点；（2）**可重入**——`interrupt()` 之前禁止放非幂等写操作；（3）**结构化路由**——返回明确状态增量与错误码，不用自然语言驱动边跳转。

### 2.2 四大耐久执行运行时对比

| 维度 | Temporal | LangGraph Checkpointer | Restate | DBOS |
| --- | --- | --- | --- | --- |
| 持久化模型 | 独立 Server + 事件溯源历史 | Postgres/Redis Superstep 快照 | 分布式日志（自带单二进制服务） | 直连现有 Postgres 系统表 |
| 重放粒度 | 逐 Activity / Timer / Signal | 逐图节点（Node / Superstep） | 逐 `ctx.run` / Durable Promise | 逐 `@DBOS.step` 函数 |
| 典型等待跨度 (days) | `1 - 365` | `0.01 - 30` | `1 - 180` | `1 - 180` |
| HITL 暂停原语 | Signal / Update + Timer | `interrupt()` + `Command(resume)` | Awakeable / Promise | `recv()` / Event |
| Agent 图与流式原生度 | 低（需在 Activity 封装） | 高（原生图/子图/Token 流） | 中（SDK 简洁，流式需外接） | 中（Python/TS 装饰器轻量） |
| 运维底座复杂度 | 高（Cluster + 历史库 + Worker） | 低（仅需 Postgres） | 中（Restate Server） | 极低（复用 Postgres） |
| 最优定位 | 关键业务长事务、多服务 Saga | 交互式 Agent 循环与人工 Steer | 事件驱动微服务、Webhook 编排 | 中小团队轻量耐久 Python/TS 服务 |

### 2.3 五层状态分离与四层容错体系

不要把几十 MB PDF 或无限聊天记录塞进 Checkpoint，应按变更频率与权威源分层：

| 状态层 | 存放内容 | 权威源 / 存储介质 |
| --- | --- | --- |
| 控制状态 | 当前节点、重试计数、剩余预算、审批状态、`workflow_version` | Workflow Journal / Checkpoint DB |
| 业务事实 | 订单状态、案件版本号、外部支付回执 ID | 领域业务数据库 |
| 运行证据 | Prompt/模型/Schema 版本、工具摘要、引文 ID | 脱敏审计日志库 |
| 大对象 | 原始文档、截图、完整 HTML 与 Trace | 对象存储（状态仅存 URI + Hash） |
| 会话记忆 | 用户偏好、跨会话摘要 | 独立记忆库（不可替代业务事实） |

容错按四层分别处置，切忌把模型错误直接包装成业务失败或上下两层同时重试：
1. **模型级**：JSON Schema 非法、超窗、限流 -> 局部修复/缩窗/模型降级（有限重试）。
2. **工具级**：网络抖动/429/5xx -> 指数退避 + 抖动；4xx 参数/权限错不重试；超时先查下游回执。
3. **工作流级**：按错误类型显式路由（回退修复、切换备选工具、挂起转人工、终止）。
4. **业务级（Saga 补偿）**：跨系统写操作中途失败时执行**同样幂等**的逆向动作（释放额度、取消草稿），补偿失败则进入人工工单队列。

## 三、可运行代码 / 配置样例或量化算例

以下零依赖 Python 脚本实现一个最小可用的确定性重放引擎，演示：（1）LLM Activity 仅执行一次、崩溃恢复后直接命中 Journal；（2）HITL 暂停与跨重启恢复；（3）写操作幂等键去重；（4）`workflow_version` 兼容性校验。

```python
from dataclasses import dataclass, field
import hashlib


class PauseForHuman(Exception):
    def __init__(self, prompt: str) -> None:
        self.prompt = prompt


@dataclass
class DurableJournal:
    records: dict[str, dict] = field(default_factory=dict)
    signals: dict[str, dict] = field(default_factory=dict)
    external_ledger: dict[str, str] = field(default_factory=dict)  # 模拟下游幂等表


class DurableContext:
    def __init__(self, run_id: str, workflow_version: str, journal: DurableJournal) -> None:
        self.run_id = run_id
        self.workflow_version = workflow_version
        self.journal = journal
        self.seq = 0

    def step(self, name: str, fn):
        self.seq += 1
        key = f"{self.run_id}:{self.seq}:{name}"
        if key in self.journal.records:
            return self.journal.records[key]["value"]  # 确定性重放：跳过真实调用
        val = fn()
        self.journal.records[key] = {"version": self.workflow_version, "value": val}
        return val

    def wait_approval(self, gate_id: str, summary: str) -> dict:
        key = f"{self.run_id}:signal:{gate_id}"
        if key not in self.journal.signals:
            raise PauseForHuman(f"[{gate_id}] awaiting approval: {summary}")
        return self.journal.signals[key]

    def idempotency_key(self, action: str) -> str:
        raw = f"{self.run_id}:{self.workflow_version}:{action}"
        return hashlib.sha256(raw.encode()).hexdigest()[:16]


def run_refund_workflow(ctx: DurableContext, order_id: str, amount_usd: float, counters: dict) -> str:
    # 1. 非确定性 LLM Activity（仅首次执行，重放命中日志）
    def llm_draft():
        counters["llm_calls"] += 1
        return {"order_id": order_id, "amount": amount_usd, "reason": "damaged_in_transit", "case_ver": 3}

    proposal = ctx.step("draft_refund_proposal", llm_draft)

    # 2. 跨小时/跨日 HITL 暂停（注意：此前无任何外部写操作）
    decision = ctx.wait_approval("finance_gate", f"order={order_id} amount=USD {amount_usd}")
    if not decision.get("approved") or decision.get("case_ver") != proposal["case_ver"]:
        return "ABORTED_OR_STALE_APPROVAL"

    # 3. 独立写节点：带确定性幂等键提交下游
    idem_key = ctx.idempotency_key(f"refund:{order_id}")

    def execute_refund():
        if idem_key in ctx.journal.external_ledger:
            return ctx.journal.external_ledger[idem_key]
        counters["bank_writes"] += 1
        receipt = f"rcpt_{order_id}_{idem_key[:6]}"
        ctx.journal.external_ledger[idem_key] = receipt
        return receipt

    receipt = ctx.step("execute_bank_refund", execute_refund)
    return f"SUCCEEDED:{receipt}"


if __name__ == "__main__":
    journal = DurableJournal()
    counters = {"llm_calls": 0, "bank_writes": 0}

    # 第 1 次运行：生成提案后在审批点暂停（模拟释放 Worker 进程）
    try:
        run_refund_workflow(DurableContext("run-42", "v1.2", journal), "ORD-9", 120.0, counters)
    except PauseForHuman as e:
        print("Paused ->", e.prompt, "| counters:", counters)

    # 18 小时后：财务人员批准，新 Worker 进程加载同一 journal 恢复
    journal.signals["run-42:signal:finance_gate"] = {"approved": True, "case_ver": 3}
    res1 = run_refund_workflow(DurableContext("run-42", "v1.2", journal), "ORD-9", 120.0, counters)
    # 模拟重复投递恢复消息（验证不会重复调 LLM 也不会重复退款）
    res2 = run_refund_workflow(DurableContext("run-42", "v1.2", journal), "ORD-9", 120.0, counters)
    print("Resumed ->", res1, "| Replay ->", res2, "| counters:", counters)
```

## 四、生产踩坑与线上排障清单

| 线上现象 | 根因定位 | 观测指标 | 最小可行修复 |
| --- | --- | --- | --- |
| 审批恢复后重复下单/发邮件 | 在 `interrupt()` 之前执行了非幂等写操作，恢复时节点从头重跑 | `duplicate_side_effect_total` | 将写操作移至审批恢复后的独立节点，并强制附带确定性 `idempotency_key` |
| Temporal 报 `NonDeterminismError` | Workflow 主体直接调 `datetime.now()`、`uuid4()` 或发版改动了未加版本守卫的分支顺序 | `workflow_task_failed_nondet` | 将时间/随机/LLM 全部收敛进 Activity，发版使用 Worker Versioning 或 `patched()` |
| 下游被打爆且账单成倍放大 | Temporal Activity 重试 + LangGraph 节点重试 + HTTP SDK 重试三层叠加 | `effective_retry_multiplier` | 只指定一个权威重试层，其余层将重试次数设为 `0` 并透传错误类别 |
| Checkpoint 写入超时、DB 膨胀 | 原始 PDF、整张截图、长网页正文直接存入图 State | `checkpoint_payload_bytes_p95` | 践行五层状态分离，大对象落对象存储，State 仅保留 URI、SHA-256 与摘要 |
| 等待 3 天的旧任务恢复崩溃 | 新版 Prompt/图/State Schema 删除或重命名了旧字段 | `resume_deserialization_errors` | 每个 run 钉住 `workflow_version`；旧 run 由旧 Worker 排空或经带审计的迁移函数升级 |
| `interrupt()` 未生效直接走异常分支 | 节点内宽泛的 `try/except Exception` 吞掉了框架抛出的暂停控制异常 | `missed_interrupt_count` | 精确捕获业务异常，或在 `except` 中显式放行框架中断异常类 |
| 用户点「取消」后仍发生外部扣款 | 仅杀掉编排进程，未查询正在飞行的下游请求回执也未触发补偿 | `orphan_external_effects` | 区分「已停止调度」与「副作用已撤销」，取消后先查回执再按需走 Saga 补偿 |

::: details 进阶深挖：跨日投研/尽调 Agent 架构与状态 Schema 版本演进
**典型双层编排（跨日企业尽调场景）**：
```text
Case Workflow (Temporal / Restate 外层耐久协调)
  -> 创建案件与只读授权快照 (冻结 tenant / acl_version)
  -> Activity: LangGraph Research 子图 (受步数与 Token 硬预算限制)
       -> 规划 -> 受控检索 -> 证据归档(对象存储) -> 冲突检测 -> 报告草稿
  -> 确定性规则与数据出境 Gate (校验无未授权内部资料外发)
  -> 人工审核 Signal / Interrupt (附草稿不可变版本号与 72h 超时提醒)
  -> 独立发布 Activity (校验审批令牌 + 案件版本未变更 + 幂等发布)
```

**版本演进四条铁律**：（1）新 run 默认走新版本，in-flight 旧 run 通过 Temporal Worker Versioning（Build ID 路由）或蓝绿 Worker 组继续由兼容代码排空；（2）若必须迁移长尾旧 run，编写纯函数 `migrate_v1_to_v2(state)` 并校验不变量与保留审计快照；（3）Tool API 遵循向后兼容，新增字段给默认值，删字段先双读双写；（4）审批页展示提案精确哈希，若等待期间标的案件版本或合规政策已更新，旧批准自动失效并要求重审。

**面试项目讲法模板**：我们将长任务拆为两层：外层耐久引擎负责案件生命周期、跨日等待、定时器、版本与 Saga 补偿；内层 LangGraph 负责动态检索与工具循环，且只产出结构化提案。State 仅存事实、证据引用与预算，大对象落对象存储。所有写操作拆成独立节点并带确定性幂等键，审批恢复前二次校验案件版本与授权快照，确保服务重启与跨天等待既不丢进度也不重复发布。
:::

## 五、延伸阅读与关联实验

- [L3-05 Agent 框架与编排对比](/learn/l3-advanced/05-frameworks-comparison)：框架层选型坐标系
- [工作流（Workflow）基础](/agent/workflow)：确定性编排模式
- [工作流工程实践](/agent/workflow-engineering)：状态建模与错误处理
- [LangGraph 基础](/engineering/langgraph)：State、Node、Edge 与子图模型
- [LangGraph 生产化与系统设计](/engineering/langgraph-production)：Checkpointer、并发与部署治理
- [长运行 Agent 检查点、恢复与人工 Steer](/interview/long-running-agent-recovery-playbook)：恢复与人工介入高频面试题
- [Agent 副作用事务与补偿 Playbook](/interview/agent-effect-transaction-compensation-playbook)：幂等、回执对账与 Saga 补偿
- [人工审批与异常交接 Playbook](/interview/llm-human-approval-exception-handoff-playbook)：HITL 审批流与超时升级
- [Agent 运行时升级与回滚 Playbook](/interview/agent-runtime-upgrade-rollback-playbook)：在途任务版本迁移策略
- [Lab 04 Agent 工具循环与轨迹追踪](/labs/lab04-agent-mcp-loop)：轨迹与状态检查点实操
- 官方参考：[LangGraph 容错与恢复](https://docs.langchain.com/oss/python/langgraph/fault-tolerance) | [Temporal Workflow Execution](https://docs.temporal.io/workflow-execution)

## 六、高频面试追问

**Q1：Checkpoint 能解决什么问题？不能解决什么问题？**
Checkpoint 能持久化执行进度、支持进程重启后定位恢复点、实现人工暂停（HITL）与离线回放排障；它**不能**自动保证外部写操作恰好一次（exactly-once），也不能自动完成跨服务分布式事务。外部世界仍需业务幂等键、回执查询对账与 Saga 补偿。

**Q2：为什么 Temporal 等引擎禁止在 Workflow 主体里直接调用 LLM 或 `datetime.now()`？**
因为事件溯源引擎在 Worker 崩溃后通过「从头重放 Workflow 代码并比对 Event History」来重建内存状态。如果主逻辑直接读系统时间、生成随机数或调用非确定性的 LLM，重放时走出的分支或生成的参数会与历史日志不一致，立刻触发 `NonDeterminismError`。所有非确定性操作必须包在 Activity/Step 中，由日志记录其首次返回值并在重放时直接复用。

**Q3：LangGraph 的 `interrupt()` 之前为什么不建议做外部写操作？**
LangGraph 在 `interrupt()` 恢复时会从该节点的开头重新执行，直到再次抵达 `interrupt()` 注入人工输入。若暂停前包含发邮件或创建订单等非幂等动作，恢复时会被重复执行一次。更安全的结构是：提案节点（纯计算）-> 审批节点（`interrupt()` + 校验版本）-> 独立写节点（带幂等键执行）。

**Q4：Temporal、LangGraph Checkpointer、Restate 与 DBOS 应该怎么选？**
若团队已有 Postgres 且追求极低运维成本的轻量耐久函数，选 DBOS；若核心难点是交互式多轮 Agent 状态图、子图与 Token 流式体验，选 LangGraph；若偏事件驱动微服务与 Webhook 编排，Restate 很轻快；若核心难点是跨服务多日长事务、严格 SLA、定时器、Saga 补偿与版本排空，选 Temporal——且常与 LangGraph 组合成「外层 Temporal + 内层 LangGraph Activity」。

**Q5：外层用 Temporal、内层用 LangGraph 时，最大的工程陷阱是什么？**
**双重重试与双重权威状态**。如果 Temporal Activity 配 3 次重试、LangGraph 节点配 3 次重试、HTTP 客户端再配 3 次，一次下游抖动会被放大成 27 次调用。必须明确只由一层负责重试并统一维护最终业务状态，内层 Agent 仅返回结构化提案，由外层单一协调者提交业务写操作。

**Q6：一个审批任务等了 3 天，期间团队发版改了图结构、Prompt 和 Tool Schema，恢复时怎么处理？**
每个 run 创建时钉住 `workflow_version`、`prompt_version`、`tool_schema_version` 与策略版本。默认采用 Worker Versioning 让旧 run 由兼容处理器排空、新 run 走新版本；如必须升级旧 run，通过带审计的纯函数迁移 State 并校验不变量。同时，审批恢复时校验标的案件版本与政策版本是否变化，变化则旧批准失效需重审。

**Q7：长任务执行到一半用户点击「取消」，后端应该如何正确实现？**
不能简单 `kill` 进程就向前端展示「已撤销」。标准流程是：先向运行时写入取消令牌阻止调度后续新节点；对正在执行中的外部 Activity 等待其安全退出或主动查询下游业务回执；若下游已完成写操作，按业务规则触发幂等补偿（或转人工处置）；状态机明确区分 `cancelling`、`stopped`（未继续）与 `compensated`（副作用已回滚）。
