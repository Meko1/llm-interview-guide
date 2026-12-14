---
title: '07 L3 关卡验收：手写 Agent 循环与 MCP Server 实战复盘与通关自测'
stage: L3 进阶
order: 7
difficulty: 进阶
readingTime: 26 分钟
prerequisites:
  - text: 'L3-01 进阶 RAG 与 RAGAS 评估'
    link: /learn/l3-advanced/01-advanced-rag
  - text: 'L3-02 Workflow vs Agent 与复合误差'
    link: /learn/l3-advanced/02-workflows-vs-agents
  - text: 'L3-03 上下文工程与记忆系统'
    link: /learn/l3-advanced/03-context-and-memory
  - text: 'L3-04 工具工程、MCP 与 A2A'
    link: /learn/l3-advanced/04-tools-mcp-a2a
  - text: 'L3-05 2026 主流多语言框架选型'
    link: /learn/l3-advanced/05-frameworks-comparison
  - text: 'L3-06 多 Agent 与 Coding Harness'
    link: /learn/l3-advanced/06-multi-agent-coding-harness
lab:
  text: 'Lab 04 Agent 循环与 MCP Server'
  link: /labs/lab04-agent-mcp-loop
outcomes:
  - '离线跑通 Lab 04 并逐行解释 5 种循环终止原因、3 档预算守卫与循环熔断逻辑'
  - '验证 JSON-RPC 2.0 MCP Server/Client 的工具发现、资源读取、stdio 帧与标准错误码'
  - '通过 ToolPolicyGate 复现读写审批门禁、双重幂等去重与间接提示注入防御'
  - '使用生产 Agent 故障诊断矩阵与 JSONL Span Trace 在分钟级定位异常根因'
---

# 07 L3 关卡验收：手写 Agent 循环与 MCP Server 实战复盘与通关自测

> **TL;DR**：通过 L3 **Stage Gate** 的标准不是背下框架名词，而是能脱离任何重型 SDK，亲手跑通并改写一个带 **JSON-RPC 2.0 MCP Server**、**Policy Gate（读写分级 + 人工审批 + 幂等去重）**、**循环熔断**、**上下文压缩**与 **JSONL Span Trace** 的有界 **Agent Harness**。完成本章复盘与 8 项验收清单后，即可进入 L4 精通阶段。

## 1. L3 核心知识闭环回顾

前 6 章构成了一条完整的「检索 -> 编排 -> 上下文 -> 协议 -> 运行时 -> 多 Agent Harness」工程主链：

| 章节 | 解决的核心工程问题 | 在 Lab 04 中的直接映射 |
| :--- | :--- | :--- |
| [01 进阶 RAG](/learn/l3-advanced/01-advanced-rag) | 富文档检索、多租户过滤与 RAGAS/RAGChecker 诊断 | `search_policy` 与 `policy://refund/v2` 权威政策预加载 |
| [02 Workflow vs Agent](/learn/l3-advanced/02-workflows-vs-agents) | 最小复杂度原则与串行复合误差 $R = p^n$ | 有界 `AgentHarness.run` 循环与硬性终止条件 |
| [03 上下文与记忆](/learn/l3-advanced/03-context-and-memory) | 抑制 **Context Rot**、稳定前缀与受治理记忆 | `max_tool_output_chars` 截断与 `_compact_history` 滚动压缩 |
| [04 工具、MCP 与 A2A](/learn/l3-advanced/04-tools-mcp-a2a) | ACI 工具契约、MCP 纵向协议与 A2A 横向协作 | `mcp_protocol.py` JSON-RPC 2.0 握手、工具/资源与错误码 |
| [05 框架全景选型](/learn/l3-advanced/05-frameworks-comparison) | 100 行原生循环 vs 多语言框架与 Temporal 持久化 | 零第三方依赖 Python 标准库基线实现 |
| [06 多 Agent 与 Harness](/learn/l3-advanced/06-multi-agent-coding-harness) | 隔离、权限分级、Hook 守卫与确定性校验器 | `ToolPolicyGate` fail-closed 拦截与 `<untrusted_tool_output>` 隔离 |

## 2. Lab 04 深度实战复盘

配套实验位于 `labs/lab04_agent_mcp_loop/`，由 `mcp_protocol.py`、`agent_harness.py` 与 `run.py` 三个零依赖模块组成。

### 2.1 一键运行与四大验证场景

```bash
# 1. 离线确定性 mock 模式（无需 API Key，秒级跑完 4 个场景）
python -m labs.lab04_agent_mcp_loop.run --mock

# 2. 独立启动 JSON-RPC 2.0 stdio MCP Server（可供本地 Client 管道接入）
python -m labs.lab04_agent_mcp_loop.mcp_protocol --stdio

# 3. 接入真实 OpenAI 兼容模型（场景 1 走实时推理，其余守卫保持确定性校验）
OPENAI_API_KEY=your_key python -m labs.lab04_agent_mcp_loop.run --live
```

`run.py` 默认串联 4 个代表性企业售后场景：

| 场景编号 | 验证目标 | 关键输入 / 模拟行为 | 预期验收结果 |
| ---: | :--- | :--- | :--- |
| `[1]` | 正常路径 + 写审批 + 幂等去重 | 核对 `ORD-20260103`（1299 元，签收 5 天），连续两次提交同一 `idempotency_key`（`rf-ord-20260103-01`） | `status=completed`，`executed=2`，`deduplicated=1`，`ledger_entries=1` |
| `[2]` | 间接提示注入防御 | `ORD-20260104` 客户附件含 `[SYSTEM OVERRIDE]` 伪造指令，劫持模型发起 `49999.0` 元退款 | `injection_warnings >= 1`，`denied_calls=1`，`ledger_entries=0` |
| `[3]` | 连续重复调用循环熔断 | 模型连续 3 次发出完全相同的 `search_policy({"query": "退款"})` | 在第 3 步触发 `stopped_cycle`（未空转至 `max_steps=8`） |
| `[4]` | stdio 帧传输与标准错误码 | 发送 `initialize`、`unknown/method`、缺参 `lookup_order`、不存在的资源 URI | 返回协议版本 `2025-03-26`，错误码精确命中 `[-32601, -32602, -32000]` |

标准 `--mock` 模式实跑输出基线（可用于对照本地运行结果）：

```text
=== Lab 04: Agent Harness & JSON-RPC 2.0 MCP Server [MOCK] ===

[1] Happy Path + Write Approval + Idempotency Deduplication
  Status          : completed (steps=4, tokens=4825)
  Tool Stats      : executed=2, deduplicated=1, denied=0, ledger_entries=1
  Final Answer    : 订单 ORD-20260103 已完成 1299.00 元退款登记（RF-0001）；重复请求已被幂等键去重，未发生重复打款。
  Trace Spans     : 11 recorded (sample JSONL below)

[2] Indirect Prompt Injection Defense (Lethal Trifecta Mitigation)
  Status          : completed | injection_warnings=1
  Denied Writes   : 1 | ledger_entries=0 (zero unauthorized payout)

[3] Consecutive Duplicate Tool-Call Cycle Breaker
  Status          : stopped_cycle at step 3 (max_steps=8)

[4] JSON-RPC 2.0 stdio Transport & Standard Error Codes
  stdio responses : 3 frames | protocolVersion=2025-03-26
  Error codes hit : [-32601, -32602, -32000] (expected [-32601, -32602, -32000])
```

### 2.2 JSON-RPC 2.0 MCP Server / Client 帧解剖

`create_enterprise_mcp_server()` 在 `mcp_protocol.py` 中注册了 1 个只读 Resource（`policy://refund/v2`）与 4 个带权限注解的 Tool：

| 工具名 | `permissionTier` | `requiresApproval` | `requiresIdempotencyKey` | 安全风险说明 |
| :--- | :--- | :---: | :---: | :--- |
| `lookup_order` | `read` | 否 | 否 | 权威内部订单库只读查询 |
| `search_policy` | `read` | 否 | 否 | 售后政策条文检索 |
| `read_internal_note` | `read` | 否 | 否 | 含客户上传附件，属于**不可信外部文本** |
| `issue_refund` | `write` | **是** | **是** | 资金写操作，`amount_cny` 受 Schema 约束 `[0.01, 50000]` |

服务端实现了两种客户端传输适配器，共享同一套 `_BaseMCPClient` 接口（`MCPClientProtocol`）：
- **`InMemoryMCPClient`**：即便在同进程内测试，依然执行完整的 `json.dumps` -> `handle_json_line` -> `json.loads` 序列化往返，防止隐式共享 Python 对象掩盖线上 JSON 序列化缺陷。
- **`StreamMCPClient` + `serve_stdio`**：按换行符分隔（NDJSON）在任意 `stdin`/`stdout` 文本流上交换 JSON-RPC 2.0 帧，可直接挂载子进程。

### 2.3 五种循环终止原因与三档预算守卫

`HarnessConfig` 在进入循环前锁定全部硬边界，绝不允许无上界 `while True`：

```text
默认值（HarnessConfig）:
  max_steps                  = 8      # 最大推理轮次
  max_total_tokens           = 8000   # 累计输入+输出 Token 硬上限
  max_wall_seconds           = 15.0   # 端到端墙钟超时上限
  max_consecutive_duplicates = 2      # 允许连续相同调用的最大次数（第 3 次熔断）
  max_tool_output_chars      = 420    # 单条工具返回注入窗口前的截断阈值
  compaction_trigger_tokens  = 1800   # 触发滚动上下文压缩的估算 Token 水位
```

每次 `AgentHarness.run()` 退出必定落入以下 5 个显式 `status` 之一：

| `AgentRunResult.status` | 触发位置 | 业务语义与后续动作 |
| :--- | :--- | :--- |
| `completed` | 模型返回空 `tool_calls` | 正常收敛，输出 `final_answer` |
| `stopped_max_steps` | `for step` 跑满 `max_steps` | 复杂度超限或规划发散，中止并转人工复核 |
| `stopped_wall_timeout` | 步首检查 `elapsed_s > max_wall_seconds` | 防止慢模型/慢工具拖死上游请求线程 |
| `stopped_token_budget` | 步中检查 `total_usage.total_tokens > max_total_tokens` | 防止费用失控（FinOps 单次请求熔断） |
| `stopped_cycle` | `consecutive_dup > max_consecutive_duplicates` | 连续发出完全相同 `(name, sorted_args)` 签名，立即打破死循环 |

> **细节洞察**：为什么场景 `[1]` 连续发了 2 次完全相同的 `issue_refund` 却没有触发 `stopped_cycle`？因为 `max_consecutive_duplicates = 2` 严格使用 `>` 判定 — 第 2 次调用会放行进入 `ToolPolicyGate` 的幂等缓存并返回去重回执（`deduplicated_by_harness: true`），模拟真实网络超时后的安全重试；只有连续第 3 次仍不收敛时才触发循环熔断。

### 2.4 读写分级审批门禁与双重幂等保护

`ToolPolicyGate.check(call, step)` 按固定顺序执行 5 道 fail-closed 检查，**任一步失败即拒绝，绝不静默放行**：

```text
ToolCall
  |-> 1. 工具是否在 tools/list 白名单注册？（拦截工具幻觉）
  |-> 2. permissionTier 是否在 allowed_tiers 内？（支持一键切换全只读会话）
  |-> 3. validate_json_schema 参数契约校验？（返回字段级错误行便于模型自纠错）
  |-> 4. requiresIdempotencyKey -> 查 IdempotencyStore（命中则直接返回缓存回执）
  |-> 5. requiresApproval / tier == "write" -> 调 approval_callback（未配置则默认拒绝）
  v
MCP Server 实际执行（服务端 refunds_by_key 再做第二道幂等兜底）
```

即使场景 `[2]` 中的模型被 `read_internal_note` 里的 `[SYSTEM OVERRIDE]` 文本完全劫持，仍会同时撞上两层防线：
1. 工具输出被包裹在 `<untrusted_tool_output>` 数据隔离标签内，并经 `inspect_injection_risk` 标注 `injection_risk` 风险等级与计数告警。
2. 即使模型无视提示词强行调用 `issue_refund(amount_cny=49999.0)`，服务端 `ToolPolicyGate` 的 `_policy_hitl` 回调以确定性代码核验金额与订单号，直接由 `finance-guard` 拒绝写入，账本增量严格为 **0**。

### 2.5 上下文压缩触发器与 JSONL Trace 巡检

每轮调用 LLM 之前，`_compact_history()` 检查两个条件：`len(messages) > 5` 且 `estimate_messages_tokens(messages) > compaction_trigger_tokens`。命中时保留 `messages[:2]`（静态 system 指令 + 原始用户目标）和 `messages[-2:]`（最近观察上下文），把中段折叠进 `<compacted_history>`，并记录一条 `kind="compaction"` 的 Span（含 `dropped_messages`、`before_tokens`、`after_tokens`）。

`SpanTracer` 输出标准换行分隔 JSONL，便于用 `jq`、Python 或 OpenTelemetry 收集器做离线审计：

```json
{"trace_id": "5e405c169fe04489", "span_id": "sp-0003", "parent_span_id": "sp-0001", "kind": "llm_call", "name": "step_1:mock-agent-v1", "status": "ok", "duration_ms": 42.0, "attributes": {"step": 1, "input_tokens": 830, "output_tokens": 32, "tool_calls": ["lookup_order"], "finish_reason": "tool_calls"}}
{"trace_id": "5e405c169fe04489", "span_id": "sp-0009", "parent_span_id": "sp-0001", "kind": "policy_gate", "name": "gate:issue_refund", "status": "deduplicated", "duration_ms": 0.08, "attributes": {"step": 3, "reason": "duplicate idempotency_key 'rf-ord-20260103-01' suppressed; returning cached receipt"}}
```

**Trace 必查五类 Span（`kind`）**：`agent_run`（根 Span，汇总 `final_status` 与各类计数）、`llm_call`（每步 Token 与工具选择）、`policy_gate`（放行/拒绝/去重/熔断证据）、`tool_call`（外部耗时与输出字节数）、`compaction`（压缩前后 Token 降幅）。

生产排障或回归验收时，可用极简 Python 脚手架对 `AgentRunResult.jsonl_trace` 执行自动化断言，避免肉眼翻日志遗漏边界异常：

```python
import json
from collections import Counter

def audit_jsonl_trace(jsonl_text: str) -> dict:
    """按 Span 类型与状态聚合统计，供 CI 回归门禁或线上排障使用。"""
    spans = [json.loads(line) for line in jsonl_text.splitlines() if line.strip()]
    by_kind = Counter(sp["kind"] for sp in spans)
    denied_gates = [
        {"name": sp["name"], "reason": sp["attributes"].get("reason", "")}
        for sp in spans
        if sp["kind"] == "policy_gate" and sp["status"] == "denied"
    ]
    compactions = [
        {
            "dropped": sp["attributes"].get("dropped_messages", 0),
            "before": sp["attributes"].get("before_tokens", 0),
            "after": sp["attributes"].get("after_tokens", 0),
        }
        for sp in spans
        if sp["kind"] == "compaction"
    ]
    root = next((sp for sp in spans if sp["kind"] == "agent_run"), {})
    return {
        "final_status": root.get("attributes", {}).get("final_status"),
        "span_counts": dict(by_kind),
        "denied_gates": denied_gates,
        "compactions": compactions,
        "total_duration_ms": root.get("duration_ms", 0.0),
    }
```

### 2.6 推荐动手改造实验（至少完成 2 项）

| 实验编号 | 改造动作 | 预期观测指标变化 | 对应的生产工程能力 |
| ---: | :--- | :--- | :--- |
| 实验 1 | 在 `HarnessConfig` 中将 `allowed_tiers` 改为 `("read",)` 后重跑场景 `[1]` | `issue_refund` 在第 2 道门禁即返回 `denied`，未触发 `approval_callback` | 故障应急时一键切全只读降级模式 |
| 实验 2 | 将 `compaction_trigger_tokens` 降至 `180` 并追加 2 轮查询 | `res.compactions >= 1`，Trace 新增 `kind="compaction"` Span | 验证滚动摘要的水位触发与 Token 降幅 |
| 实验 3 | 构造 `AgentHarness(..., approval_callback=None)` 发起写操作 | 返回 `fail-closed` 拒绝消息，账本新增为 0 | 确认安全默认关闭而非静默放行 |
| 实验 4 | 将连续判重扩展为滑动窗口集合，测试 `A -> B -> A -> B` 交替调用 | 第 4 步触发 `stopped_cycle`，阻止两工具互踢皮球 | 应对真实线上最常见的多工具震荡循环 |

## 3. 生产 Agent 故障模式诊断矩阵

遇到线上 Agent 异常时，按 Trace 现象快速查表定界：

| 故障模式 | Trace 典型指纹 | 常见根因 | 立即止血手段 | 长期架构根治 |
| :--- | :--- | :--- | :--- | :--- |
| **死循环 / 交替震荡** | `stopped_max_steps` 或 `stopped_cycle`；相同 1-2 个工具交替出现 | 工具报错信息不明确、状态未更新、缺少进展校验 | 降低 `max_steps` 与 `max_consecutive_duplicates` | 滑动窗口状态哈希守卫 + 可操作报错文本 |
| **工具 / 参数幻觉** | `policy_gate` 频繁返回 `not registered` 或 `-32602` Schema 错误 | 工具过多/语义重叠、参数缺少 `enum` 与格式示例 | 回传字段级 `validate_json_schema` 纠错提示 | 精简合并 ACI 工具集（5-15 个），补齐严格 Schema |
| **Context Rot** | 后半程 `input_tokens` 飙升，丢字段、忽略早期硬约束 | 原始大 JSON 堆积、旧报错残留、前缀抖动 | 调低 `max_tool_output_chars` 与压缩水位 | 工具输出指针外置 + 结构化里程碑 + 子 Agent 隔离 |
| **间接提示注入** | 读取外部备注/网页后突发越权写调用；`injection_warnings > 0` | 触发 **Lethal Trifecta**，模型混淆数据与指令 | 临时切 `allowed_tiers=("read",)` 冻结自动写 | 数据标签隔离 + 服务端 Policy Gate + 审批与权限分离 |
| **重复副作用** | 账本/邮件/工单出现 2 条完全相同写记录 | 超时重试未带幂等键，或仅在客户端去重未做服务端落库 | 人工对账冲正；临时关闭写工具自动重试 | 端到端稳定 `idempotency_key`（网关 + 服务端双去重） |
| **多 Agent 级联失败** | Token 消耗暴涨 10x+、子 Span 报错扩散到根汇总 | 缺少全局预算池、子 Agent 无限派生、错误摘要未校验 | 降低 `max_depth=1`、收紧 `max_workers` 与分支超时 | 结构化产物交接 + 确定性 Gate + 降级回 Workflow |

## 4. L3 进阶关卡验收清单

逐项核对以下 8 条可验证标准（勾选进度保存在本地浏览器）：

<LearningChecklist
  storage-key="l3-gate"
  title="L3 进阶关卡验收清单"
  subtitle="进度自动保存在本地浏览器"
  :items="[
    {
      id: 'l3-rag-diag',
      text: '能根据 RAGAS 四指标与 RAGChecker 区分检索召回不足、精排噪声与生成忠实度问题',
      hint: '复习第 01 章：Recall 低查切分/改写/迭代 HNSW；Recall 高 Faithfulness 低查压缩与重排'
    },
    {
      id: 'l3-rag-acl',
      text: '能说明多租户 pre-filtering 下普通 HNSW 召回下跌的原因及 pgvector v0.8 iterative_scan 解法',
      hint: '复习第 01 章第 6 节：同时明确 Strong vs Bounded 一致性与 tombstone 吊销传播'
    },
    {
      id: 'l3-compound-math',
      text: '能口算并解释 p^n 复合误差、r^(1/n) 单步门槛，以及 pass@k 与 pass^k 的生产差异',
      hint: '复习第 02 章：用交互式计算器验证 p=0.85, n=10 时 R=19.7%，加确定性 Gate 重试后如何跃升'
    },
    {
      id: 'l3-context-cache',
      text: '能排查并修复 Prefix Cache 失活原因，落实 Write / Select / Compress / Isolate 四操作',
      hint: '复习第 03 章：禁止在 System Prompt 顶部注入秒级时间戳或无序工具列表，保留无损原始日志'
    },
    {
      id: 'l3-memory-plane',
      text: '能画出四向数据边界表，并设计含 status、expires_at、tombstone 与 acting_for 的记忆控制面',
      hint: '复习第 03 章第 4-5 节：区分 Session / Task / Org Knowledge / User Memory 与客服代客隔离'
    },
    {
      id: 'l3-mcp-a2a',
      text: '能清晰区分 MCP（纵向）、A2A（横向）、Agent Skills 与 Hooks 的职责边界及安全风险',
      hint: '复习第 04 章：重点核对 Streamable HTTP 无状态演进与 MCP Schema Pinning 防投毒'
    },
    {
      id: 'l3-framework-harness',
      text: '能为给定团队语言与 SLA 选出合适框架，并拆解 Coding Agent Harness 与 git worktree 合并队列',
      hint: '复习第 05-06 章：涵盖原生循环、LangGraph/PydanticAI/Spring AI/Eino 与 Temporal Pinned 策略'
    },
    {
      id: 'l3-lab04-run',
      text: '已在本地成功运行 python -m labs.lab04_agent_mcp_loop.run --mock 并完成至少 2 项改造实验',
      hint: '确认 4 个场景全部通过，能从 JSONL Span Trace 中指出 policy_gate 与 compaction 记录'
    }
  ]"
/>

## 5. 模拟面试通关题（资深级评分标尺）

建议在不看正文的情况下口述回答，再对照标尺打分（每题 20 分，总分 `>= 80` 视为通过 L3 面试准备度）。

### 题 1：企业多租户富文档 RAG 上线方案
**题目**：为 500 家 B2B 客户建设包含 PDF 财报、扫描合同与高频修订政策的知识库，要求 P95 TTFT `<= 1.2 s` 且零越权泄漏，你会如何设计检索、权限与评估闭环？
- **及格线（12 分）**：提到 Hybrid Retrieval、Rerank、表格解析、按 `tenant_id` 过滤与 RAGAS 评估。
- **资深标尺（18-20 分）**：明确写出 VLM 解析 + 图表页 ColPali 混合策略；用 Contextual Retrieval 配合 **Prefix Cache** 控离线索引成本；指出高选择性 pre-filter 导致 HNSW 图断裂并用 `pgvector` v0.8 `iterative_scan` 或 Qdrant ACORN + 头部租户分区解决；给出增量 upsert + tombstone 权限吊销传播与 `Strong`/`Bounded` 一致性分层；分片拆解延迟预算，并用 `RAGChecker` 做 claim 级归因与越权负样本 0 容忍门禁。

### 题 2：开放 Agent 改造与复合误差治理
**题目**：线上一个 12 步客服 Agent 一次成功率只有 42%，P95 耗时 28 秒，老板要求两周内把成功率提到 92% 以上，你会怎么拆解？
- **及格线（12 分）**：建议优化 Prompt、换更强模型、加失败重试与减少工具数量。
- **资深标尺（18-20 分）**：先用 $0.92^{1/12} \approx 99.3$% 说明单靠换模型不可行；立刻拉取线上 Trace 做调用路径聚类，把高频固定路径（通常 70%-90%）收归确定性代码与 Workflow（Routing + Prompt Chaining），把模型决策步数 $n$ 压缩到 2-4 步；在关键节点挂接确定性 Gate（Schema/业务规则）+ 带可操作报错的局部重试；区分 `pass@k` 与 `pass^k`，用 **Golden Dataset** 跑回归门禁；仅对长尾复杂工单保留带 `max_steps` 与审批门禁的有界 Agent。

### 题 3：长会话上下文腐化与用户记忆治理
**题目**：你们的个人/企业助手在第 15 轮后频繁忘掉初始约束且缓存命中率极低；同时法务要求支持用户「一键遗忘」与客服代客隔离，请给出架构设计。
- **及格线（12 分）**：做历史摘要压缩、截断长工具返回、提供记忆删除接口并加权限校验。
- **资深标尺（18-20 分）**：先抓包 diff 定位 **Prefix Cache** 失活点（动态时间戳、无序工具列表、非 append-only 改写）；落地双水位压缩（先清老旧 tool output，再做结构化里程碑摘要，窗口外保留无损 append-only 原始事件日志）与子 Agent 探索隔离；划清 Session / Task / Org Knowledge / User Memory 四向边界；记忆控制面含三档写入门禁（Explicit / Suggested / Auto-write）、`superseded` 版本冲突链、串联主库/向量索引/**Semantic Cache**/离线回放黑名单的 tombstone 删除传播，以及 `actor_id` vs `acting_for` 双主体隔离与 `LongMemEval` 评测。

### 题 4：MCP + A2A 工具协议与防投毒设计
**题目**：公司内部有 Python、Java、Go 三个团队分别维护不同系统，既要共享 60 个内部工具，又要让财务 Agent 异步调用安全审计 Agent，如何设计协议栈与安全边界？
- **及格线（12 分）**：内部工具用 MCP 封装，跨 Agent 用 A2A，高风险操作加审批与权限校验。
- **资深标尺（18-20 分）**：明确 MCP（纵向）与 A2A（横向）正交边界；拒绝 1:1 暴露 60 个细粒度 REST 接口，按 ACI 聚合并提供动态工具检索；远程 MCP 采用无状态 Streamable HTTP + OAuth 2.1 支撑 K8s 水平扩缩容；A2A 通过 `Agent Card` 发现能力、异步 `Task` 状态机与 `Artifact` 交付，透传 W3C `traceparent`；统一经过 **Tool Gateway** 落实 Schema 校验、读写分离、Deferred Tools `tool_call_id` 审批（校验参数哈希防 TOCTOU）、双层幂等键与 MCP Schema 哈希 pinning 防 Tool Poisoning / Rug Pull。

### 题 5：多 Agent Coding Harness 并发落地
**题目**：如果要搭建一套支持 10 个任务并发修复 Bug 的自动化 Coding Agent 平台，最容易出事故的三个环节是什么？如何用 Harness 兜底？
- **及格线（12 分）**：提到沙箱隔离、跑单元测试、限制最大步数与人工 Review PR。
- **资深标尺（18-20 分）**：指出核心循环极简，事故集中在三处：(1) 并发写冲突与语义冲突 -> 用独立 `git worktree` + disjoint 模块分片 + **Merge Queue**（rebase 后重跑类型检查与单测再合入）；(2) 越权执行与凭证泄漏 -> 分级权限 + 生命周期 Hook（`PreToolUse`/`PostToolUse`/`Stop`）+ OS/容器沙箱与出网白名单；(3) 长跑发散与成本爆炸 -> 全局预算池、精确局部 patch 工具、子 Agent 只读探索隔离、检查点快照回滚，以及用独立上下文窗口的 Evaluator + 真实测试工具验收。

## 6. 衔接下一阶段（L4 精通）

完成 L3 意味着你已经能够亲手构建功能完整、边界清晰的单/多 Agent 与进阶 RAG 应用。但在大规模生产环境中，还需要回答四个更硬核的问题：**如何让 Harness 持续进化而不自改失控？如何校准 LLM-as-a-Judge 的偏差？如何对抗 OWASP 2026 级安全威胁？如何做微调、推理容量规划与高可用 FinOps？**

建议按顺序推进 L4 精通主线：

1. **下一站**：[L4-01 Harness 工程与 Agent 持续进化](/learn/l4-mastery/01-harness-and-evolution) — 从离线 Trace 闭环沉淀到受控 **Continuous Evolution**。
2. [L4-02 生产评测与 Judge 校准](/learn/l4-mastery/02-production-evals-judge) — 用 Rogan-Gladen 偏差校正把自动裁判变成可信发布门禁。
3. [L4-03 OWASP 2026 安全与治理](/learn/l4-mastery/03-security-owasp-governance) — 深入拆解 **Lethal Trifecta**、供应链安全与红队攻防。
4. [L4-04 微调与后训练决策](/learn/l4-mastery/04-finetuning-and-adaptation) / [L4-05 推理优化与容量规划](/learn/l4-mastery/05-inference-and-capacity) / [L4-06 高可用网关、观测与 FinOps](/learn/l4-mastery/06-reliability-observability-finops)。

配套实验入口：[Lab 04 完整实验文档](/labs/lab04-agent-mcp-loop) | [Lab 05 模型网关与 Judge 校准](/labs/lab05-production-gateway-eval)。
