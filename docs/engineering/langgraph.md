---
title: "LangGraph 与显式状态图 Agent"
stageId: l3-advanced
trackRole: deep-dive
order: 208
difficulty: 进阶
readingTime: 18 分钟
updated: "2026-12"
prerequisites:
  - text: L3-02 Workflow 与 Agent 边界
    link: /learn/l3-advanced/02-workflows-vs-agents
  - text: LangChain 与应用开发框架
    link: /engineering/langchain
outcomes:
  - 掌握 LangGraph 显式循环状态图、TypedDict/Pydantic State 与 Reducer 合并语义
  - 能够基于 Checkpointer 与 interrupt() 设计可暂停、可恢复、可时间旅行回放的 HITL Agent
  - 清晰区分 StateGraph 与 Functional API、Subgraph 状态隔离及五种流式模式
---

# LangGraph 与显式状态图 Agent

> **定位与姊妹页分工**：本页聚焦 LangGraph 的核心图模型、State 与 Reducer 设计、Checkpointer 持久化、`interrupt()` 人工确认（HITL）、时间旅行回放、Subgraph、流式模式，以及 `StateGraph` 与 Functional API 的选型。分布式集群部署、高并发恢复与企业级故障演练请看姊妹页 [LangGraph 生产化与系统设计](/engineering/langgraph-production)；通用持久化工作流原理请看 [持久化 Agent 工作流](/agent/durable-agent-workflows)。

## 一、问题定义与 2025-2026 现状校准

线性 Chain 和传统 DAG（有向无环图）只能表达固定顺序的步骤，而真实 `Agent` 的核心特征是**带状态的循环与动态分支**：工具失败后修参数重试、信息不足时追问用户、高风险写操作前暂停等人审批、评估未通过时回退到修正节点。

LangGraph 的本质不是“又一个黑盒 Agent 封装”，而是**用确定性的有向循环状态机（基于 Google Pregel / BSP Superstep 模型）包住 LLM 的不确定性**。模型只在节点内部做推理和决策，系统允许走哪些边、最多循环几步、何时持久化、何时触发人工介入，全部由工程代码显式定义。

2025 至 2026 年，LangGraph 进入 0.3/1.0 成熟期，四项能力成为生产标配：

1. **`interrupt()` 与 `Command(resume=...)` 成为 HITL 一等公民**：取代早期依赖静态 `interrupt_before` 断点的粗糙做法，可在节点内部按运行时风险动态暂停，并把审批负载安全传回调用方。
2. **`Command(update=..., goto=...)` 合并状态更新与路由**：简化多 Agent 交接（Handoff）场景，不必为每次跳转都额外拆分一个条件边函数。
3. **双编程范式并存**：除显式构图的 **Graph API（`StateGraph`）** 外，引入基于 `@entrypoint` 与 `@task` 的 **Functional API**，允许在常规 Python 控制流（`if`/`for`）中直接复用 Checkpointer 与 `interrupt()`。
4. **原生 MCP 与多模式流式**：通过适配器接入 MCP 工具，并提供 `values`/`updates`/`messages`/`custom`/`debug` 五种可组合的流式输出通道。

```text
用户任务
  -> classify_intent
  -> plan_task (限制 max_steps 与可用工具白名单)
  -> need_tool?
       -> yes: call_tool -> validate_result -> continue_or_fix (条件循环)
       -> no:  draft_answer
  -> risk_gate
       -> high_risk: interrupt() 等待人工审批 -> resume -> execute_write (幂等键)
       -> safe:      final_answer
```

## 二、核心机制、架构与选型对比

### 2.1 State、Reducer 与四类字段划分

生产中 State 最容易失控成“往一个字典里塞所有历史和巨型 JSON”。推荐按 **持久化业务态、临时运行态、控制态、审计态** 四类拆分，并用 `TypedDict`（高性能默认）或 `Pydantic BaseModel`（需入口强校验）声明：

| 字段分类 | 典型字段 | Reducer 策略 | 设计原则 |
| --- | --- | --- | --- |
| **持久化业务态** | `task_id`、`tenant_id`、`order_id`、`doc_refs` | 覆盖（Last-Write-Wins） | 稳定、可 JSON/msgpack 序列化，大文档只存 URI/ID 引用 |
| **消息与证据流** | `messages`、`citations`、`tool_outputs` | `add_messages` / `operator.add` | 追加式合并，支持按消息 ID 更新或裁剪 `Context Window` |
| **控制态** | `step_count`、`retry_count`、`risk_level`、`next_node` | 累加或覆盖 | 驱动条件边、防死循环、触发降级与人审闸门 |
| **审计态** | `model_version`、`prompt_version`、`idempotency_key`、`approval_by` | 追加列表或不可变 | 与 Trace / 合规日志对齐，支撑事后回放与定责 |

### 2.2 编排方案横向对比

| 维度 | 自由 ReAct 循环 | 旧版 AgentExecutor | LangGraph StateGraph | LangGraph Functional API | Temporal 持久化工作流 |
| --- | --- | --- | --- | --- | --- |
| 控制流表达 | 隐式 Prompt 循环 | 框架黑盒循环 | 显式节点与条件边 | 原生 Python `if`/`for` | 确定性 Workflow 代码 |
| 持久化与续跑 | 手写 | 极弱 | 内置 Checkpointer | 内置 Checkpointer | 事件溯源（工业级） |
| 典型单步调度开销 (ms) | 0.5 - 1.5 | 1.5 - 4.0 | 3.0 - 12.0 | 2.5 - 10.0 | 8.0 - 30.0 |
| 图可视化与静态校验 | 无 | 无 | 原生支持 | 弱于 StateGraph | 历史时间线视图 |
| 时间旅行分叉回放 | 无 | 无 | 原生 `update_state` | 支持 Checkpoint 恢复 | 仅支持确定性重放 |
| 最优适用场景 | 单轮工具探索 | 仅限历史遗留 | 多分支/多 Agent/团队协作 | 线性为主但需 HITL 续跑 | 跨天跨微服务金融级长任务 |

### 2.3 五种流式模式与 Subgraph 隔离

LangGraph 支持在 `.stream()` / `.astream()` 中通过 `stream_mode=[...]` 同时订阅多种事件：

| `stream_mode` | 推送内容 | 带宽/体积开销 | 典型用途 |
| --- | --- | ---: | --- |
| `values` | 每个 Superstep 后的完整 State 快照 | 高 | 小状态调试、状态面板全量同步 |
| `updates` | 仅当前节点返回的增量 State 变更 | 低 | 生产前端进度条、节点状态机追踪 |
| `messages` | 节点内 LLM 生成的 token tuple `(chunk, metadata)` | 中 | 聊天正文打字机流式输出（可按 `langgraph_node` 过滤） |
| `custom` | 节点内通过 `get_stream_writer()` 主动发出的事件 | 极低 | 推送工具耗时进度（如“已检索 12 份公告”） |
| `debug` | 全量 task 调度、checkpoint 与错误堆栈 | 极高 | 仅限本地/灰度排障，禁止直接透传给浏览器 |

当图规模超过 8 至 10 个节点，应拆分为 **Subgraph**：若子图与父图共享消息主线，可直接编译子图作为节点挂载（共享 key 自动映射）；若子图是独立领域团队维护（如“投研检索子图”），应在父节点中用薄封装函数显式转换输入/输出 schema，避免私有临时字段污染父图 Checkpoint。

## 三、可运行代码样例：HITL 审批与时间旅行

下面演示一个完整的 LangGraph 状态图：使用 `TypedDict` + 自定义追加 Reducer、`Command` 动态路由、`interrupt()` 暂停等待人工审批，以及带 `idempotency_key` 的写操作防重入执行。同时展示 `get_state_history()` 时间旅行分叉回放（依赖 `langgraph>=0.3`）。

```python
from __future__ import annotations

import operator
from typing import Annotated, Literal, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt


class RefundState(TypedDict):
    task_id: str
    order_id: str
    amount_usd: float
    idempotency_key: str
    step_count: int
    audit_log: Annotated[list[str], operator.add]
    status: Literal["pending", "approved", "rejected", "executed"]


# 模拟外部支付网关幂等表，防止恢复时重复退款
EXECUTED_KEYS: dict[str, str] = {}


def assess_risk(state: RefundState) -> Command[Literal["human_approval", "execute_refund"]]:
    if state["step_count"] >= 5:
        raise RuntimeError("Exceeded workflow step budget")
    entry = f"assess_risk: order={state['order_id']} amount={state['amount_usd']}"
    if state["amount_usd"] > 100.0:
        return Command(update={"step_count": state["step_count"] + 1, "audit_log": [entry]}, goto="human_approval")
    return Command(
        update={"step_count": state["step_count"] + 1, "status": "approved", "audit_log": [entry]},
        goto="execute_refund",
    )


def human_approval(state: RefundState) -> Command[Literal["execute_refund", "__end__"]]:
    # 注意：interrupt() 之前不要放置非幂等副作用；resume 时本节点会从头重入
    decision = interrupt({
        "reason": "高额退款需人工复核",
        "order_id": state["order_id"],
        "amount_usd": state["amount_usd"],
        "idempotency_key": state["idempotency_key"],
    })
    if decision.get("approved"):
        approver = decision.get("approver", "unknown")
        return Command(
            update={"status": "approved", "audit_log": [f"approved_by:{approver}"]},
            goto="execute_refund",
        )
    return Command(update={"status": "rejected", "audit_log": ["rejected_by_reviewer"]}, goto=END)


def execute_refund(state: RefundState) -> dict:
    key = state["idempotency_key"]
    if key in EXECUTED_KEYS:
        return {"status": "executed", "audit_log": [f"idempotent_hit:{EXECUTED_KEYS[key]}"]}
    receipt = f"rcpt_{state['order_id']}_001"
    EXECUTED_KEYS[key] = receipt
    return {"status": "executed", "audit_log": [f"refund_committed:{receipt}"]}


def build_graph():
    builder = StateGraph(RefundState)
    builder.add_node("assess_risk", assess_risk)
    builder.add_node("human_approval", human_approval)
    builder.add_node("execute_refund", execute_refund)
    builder.add_edge(START, "assess_risk")
    builder.add_edge("execute_refund", END)
    # 生产环境替换为 AsyncPostgresSaver(pool)
    return builder.compile(checkpointer=InMemorySaver())


if __name__ == "__main__":
    graph = build_graph()
    cfg = {"configurable": {"thread_id": "refund_t_42"}, "recursion_limit": 12}

    # 1. 首次执行：命中高额阈值并暂停
    paused = graph.invoke(
        {
            "task_id": "t_42",
            "order_id": "ord_889",
            "amount_usd": 240.0,
            "idempotency_key": "idem_ord_889_v1",
            "step_count": 0,
            "audit_log": [],
            "status": "pending",
        },
        config=cfg,
    )
    print("PAUSED INTERRUPT:", paused.get("__interrupt__"))

    # 2. 人工确认后恢复执行
    final = graph.invoke(Command(resume={"approved": True, "approver": "ops_lin"}), config=cfg)
    print("FINAL STATUS:", final["status"], "LOG:", final["audit_log"])

    # 3. 时间旅行：列出历史 checkpoint 数量并支持指定 checkpoint_id 分叉重放
    history = list(graph.get_state_history(cfg))
    print("CHECKPOINT COUNT:", len(history), "LATEST NEXT:", history[0].next)
```

## 四、生产踩坑与线上排障清单

| 线上现象 | 常见根因 | 关键观测指标 | 最小侵入修复 |
| --- | --- | --- | --- |
| `resume` 时发出了两封邮件或两次外部 API 调用 | 把副作用代码写在 `interrupt()` 之前；恢复时整个节点从第一行重入 | `tool.duplicate_call_count`、`idempotency.hit_rate` | 将 `interrupt()` 独立成纯审批节点，所有写操作后置并强制携带 `idempotency_key` |
| Postgres Checkpoint 表几天内膨胀数十 GB | 将完整 PDF 原文、base64 图片或 Top-50 检索原文直接写入 State | `checkpoint.payload_bytes_p95`、`db.wal_bytes_sec` | State 只存对象存储 URI / `doc_id` 引用；配置定期 TTL 归档与消息裁剪 |
| Agent 陷入死循环直到账单告警 | 缺少条件边终止分支，或把 `recursion_limit` 调得过大且无重复工具检测 | `graph.supersteps_p95`、`agent.tokens_per_run` | State 维护 `step_count` 与 `recent_tool_sigs`；显式设置 `recursion_limit` 和预算熔断 |
| 并行分支（Fan-out）互相覆盖导致结果丢失 | 并行节点更新同一个未配置 Reducer 的 State 字段，触发 `InvalidUpdateError` 或覆盖 | `graph.invalid_update_errors` | 对并行写入字段声明 `Annotated[list[T], operator.add]` 或自定义按 ID 合并的 Reducer |
| 多个 `interrupt()` 在同一节点中恢复错位 | 在 `if` 分支里动态改变 `interrupt()` 调用顺序，导致按索引匹配 resume 值失败 | `hitl.resume_mismatch_count` | 一个节点尽量只保留一个 `interrupt()`，且保持调用顺序严格确定 |
| 前端流式输出把内部规划/评分节点文字也渲染出来 | 使用 `stream_mode="messages"` 但未按节点名过滤 metadata | `ui.leaked_internal_prompt_reports` | 仅消费 `metadata["langgraph_node"] == "final_answer"` 的 token chunk |

::: details 进阶深挖：Pregel Superstep 执行语义与时间旅行分叉原理
1. **BSP Superstep 三阶段**：LangGraph 每次执行循环都对应一个 Superstep，分为 **Plan**（找出本轮待激活节点）、**Execution**（同层可并行节点并发运行，互不可见彼此未提交的变更）、**Update**（通过 Reducer 将各节点返回值原子合并到 State 并写入一条新 Checkpoint）。若同层某个节点抛错，已成功节点的写入在启用 Checkpointer 的 `pending_writes` 机制下会被记录，重跑该 Superstep 时避免重复调用已成功的昂贵节点。
2. **为什么 `interrupt()` 会重入节点**：Python 协程无法跨进程序列化栈帧保存到 Postgres。因此 `interrupt()` 的实现是抛出内部控制异常中止当前节点、保存节点入口前的 Checkpoint；调用 `Command(resume=val)` 时，运行时重新执行该节点，当再次走到第 `i` 个 `interrupt()` 时直接返回第 `i` 个 resume 值。这就是严禁在 `interrupt()` 前做非幂等写操作的根本原因。
3. **时间旅行（Time-Travel）的本质是 Fork 而非原地覆写**：调用 `graph.update_state(past_config, values, as_node="plan_task")` 会在旧 `checkpoint_id` 之上生成一条新的分支 Checkpoint，保留原始线上故障轨迹不变，便于对照“修改检索结果或修正计划后，Agent 是否能通过 `EDD` 断言”。
:::

## 五、延伸阅读与关联实验

- [LangGraph 生产化与系统设计](/engineering/langgraph-production)：分布式 Postgres Checkpointer、高并发恢复与故障演练
- [L3-02 Workflow 与 Agent 边界](/learn/l3-advanced/02-workflows-vs-agents)：判断何时不需要图编排、何时必须上状态机
- [L3-05 2026 主流框架选型](/learn/l3-advanced/05-frameworks-comparison)：与 PydanticAI / OpenAI Agents SDK / Spring AI 对比
- [持久化 Agent 工作流](/agent/durable-agent-workflows)：长任务耐久性、补偿事务与断点恢复
- [Agent 基础与框架](/agent/agent-basics)：ReAct、Plan-and-Execute 等核心循环范式
- [多 Agent 与进阶范式](/agent/multi-agent)：Supervisor、Handoff 与 Swarm 拓扑设计
- [Agent 评估与可靠性工程](/agent/agent-evaluation)：轨迹级评估与节点级归因

## 六、高频面试追问

**Q1：LangGraph 相比普通 LangChain Chain 和旧版 AgentExecutor 改进了什么？**
Chain 仅擅长线性或无环流程，难以表达失败回退与多轮循环；旧版 `AgentExecutor` 虽然能循环，但循环逻辑、状态与重试全部藏在框架内部。LangGraph 把 State、Node、Edge、Conditional Edge 显式化，提供 Superstep 级持久化、动态 `interrupt()` 审批与时间旅行回放，核心价值是用状态机的确定性约束 LLM 的不确定性。

**Q2：`StateGraph` 和 Functional API 应该怎么选？**
如果团队需要清晰的架构图可视化、多人协作维护不同节点、存在复杂的多分支循环与多 Agent 拓扑，优先选 `StateGraph`。如果业务逻辑本身已经是一段清晰的 Python `async` 过程代码，只有少量分支和 1 至 2 个需要暂停等待人工确认的步骤，用 `@entrypoint` + `@task` 的 Functional API 改造成本更低。

**Q3：为什么在 `interrupt()` 节点里强调“不能在前面写副作用”？**
因为 LangGraph 的恢复机制不是操作系统级内存快照，而是重新从头执行被中断的节点，直到再次命中 `interrupt()` 才注入外部 `resume` 值。如果在 `interrupt()` 前调用了发邮件、扣款或写库逻辑，人工审批恢复后会再次执行一遍，造成重复副作用。正确做法是把审批独立为纯节点，或把副作用包裹在独立的 `@task` / 后置幂等节点中。

**Q4：Checkpoint 恢复后，如何防止外部写操作重复执行？**
按分布式后端事务思维处理：第一，在进入写节点前生成稳定的 `idempotency_key` 存入 State；第二，工具侧通过唯一约束或外部幂等 API 保证同 key 只生效一次；第三，先落库 `pending` 动作并记录外部单号，恢复时先查外部状态再决定跳过、重试还是补偿；第四，高危写操作节点默认串行，禁用并行 Tool Calls。

**Q5：如何防止 LangGraph Agent 陷入死循环或刷爆 Token 预算？**
需要三层硬护栏，不能只靠 Prompt 提醒“请尽快结束”：配置运行时 `recursion_limit` 作为全局硬顶；在 State 中维护 `step_count`、`retry_count` 和累计 Token 账单，条件边必须包含到达阈值后的降级或转人工终止分支；记录最近 3 次工具调用签名 `(tool_name, args_hash)`，检测到连续重复直接中断并切换策略。

**Q6：线上投研/客服 Agent 失败了，如何结合 Checkpoint 与 Trace 复盘？**
Trace 负责回答“发生了什么、耗时与 Token 花在哪一步”，Checkpoint 负责把当时的完整 State 冻结下来。排障时先按 `trace_id` 定位失败节点（区分检索漏召回、工具参数错、权限拒答还是模型幻觉），再拉取该步对应的 `checkpoint_id` 在隔离环境 `fork` 重放，验证修复后的 Prompt 或工具 Schema 能否顺利走到正确分支。

**Q7：多 Agent 协作下，Subgraph 的状态该共享还是隔离？**
默认**最小共享、内部隔离**。只把任务目标、最终产物引用和必要的租户/权限上下文映射到父子图边界，子图内部的多次检索尝试、草稿和报错重试保留在私有 State 中。这既能防止子图污染主对话的 `Context Window` 引发注意力稀释，也能显著降低父图 Checkpoint 的存储体积。
