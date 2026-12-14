---
title: "Lab 04: JSON-RPC 2.0 MCP Server 与有界 Agent Harness"
stage: 动手实验
difficulty: 进阶
readingTime: 20 分钟
prerequisites:
  - text: L3-02 Workflow vs Agent 与 p^n
    link: /learn/l3-advanced/02-workflows-vs-agents
  - text: L3-03 上下文工程与记忆系统
    link: /learn/l3-advanced/03-context-and-memory
  - text: L3-04 工具工程、MCP 与 A2A
    link: /learn/l3-advanced/04-tools-mcp-a2a
outcomes:
  - 实现符合 JSON-RPC 2.0 规范的 MCP Server 与 Client，同时支持内存直连与真实子进程 `stdio` 传输
  - 构建包含步数/Token/墙钟上限、连续重复调用熔断、输出截断与滚动压缩的有界 Agent Harness
  - 通过 Tool Policy Gate（写权限分层、HITL 审批、幂等去重）阻断间接提示注入引发的 Lethal Trifecta 风险
---

# Lab 04: JSON-RPC 2.0 MCP Server 与有界 Agent Harness

一个真正可控的生产 **Agent**，关键并不在于把模型放进 `while True` 循环，而在于围绕模型构建确定性的 **Harness** 与标准化协议边界。本实验从零实现标准 JSON-RPC 2.0 **MCP（Model Context Protocol）** 服务端与客户端，并在其上搭建具备预算保护、循环熔断、写操作审批门禁、幂等去重与 JSONL 链路追踪的 Agent 运行时。

## 架构与文件地图

```text
labs/lab04_agent_mcp_loop/
├── __init__.py          # 公开 API 导出
├── mcp_protocol.py      # JSON-RPC 2.0 MCPServer、InMemoryMCPClient、StreamMCPClient、serve_stdio
├── agent_harness.py     # AgentHarness、ToolPolicyGate、IdempotencyStore、SpanTracer
└── run.py               # 4 场景演示 CLI（支持 --mock / --live）
```

核心控制平面与数据平面边界：

```text
AgentHarness (max_steps / max_total_tokens / max_wall_seconds / cycle_breaker / compaction)
   ├─ 1. 预加载授权资源: resources/read (policy://refund/v2)
   ├─ 2. LLM 决策 -> 返回 tool_calls
   ├─ 3. ToolPolicyGate (服务端确定性门禁，Fail-Closed)
   │     ├─ JSON Schema 校验 (复用 Lab 02)
   │     ├─ read vs write 权限分层
   │     ├─ IdempotencyStore 幂等去重（防止重复退款）
   │     └─ write 操作强制调用 approval_callback (HITL)
   ├─ 4. MCP Client (InMemory / stdio JSON-RPC 2.0) -> MCPServer -> 返回观测
   ├─ 5. 观测包裹 <untrusted_tool_output> + 注入风险标记 + 长度截断
   └─ 6. SpanTracer 输出 OpenTelemetry 风格 JSONL 追踪记录
```

## 运行命令

```bash
# 1. 运行离线 4 场景演示（正常退款+幂等去重、间接注入拦截、循环熔断、stdio 错误码）
python -m labs.lab04_agent_mcp_loop.run --mock

# 2. 启动独立标准输入输出 MCP Server（可通过管道发送 JSON-RPC 2.0 行）
python -m labs.lab04_agent_mcp_loop.mcp_protocol --stdio

# 3. 使用真实 OpenAI 兼容模型执行场景 1
OPENAI_API_KEY="sk-..." python -m labs.lab04_agent_mcp_loop.run --live

# 4. 运行 Lab 04 单元测试（含真实 subprocess stdio 通信验证）
python -m unittest labs.tests.test_lab04 -v
```

## 实测运行输出（`--mock`）

以下为执行 `python -m labs.lab04_agent_mcp_loop.run --mock` 的真实输出：

```text
=== Lab 04: Agent Harness & JSON-RPC 2.0 MCP Server [MOCK] ===

[1] Happy Path + Write Approval + Idempotency Deduplication
  Status          : completed (steps=4, tokens=4825)
  Tool Stats      : executed=2, deduplicated=1, denied=0, ledger_entries=1
  Final Answer    : 订单 ORD-20260103 已完成 1299.00 元退款登记（RF-0001）；重复请求已被幂等键去重，未发生重复打款。
  Trace Spans     : 11 recorded (sample JSONL below)
    {"trace_id": "5e405c169fe04489", "span_id": "sp-0003", "parent_span_id": "sp-0001", "kind": "llm_call", "name": "step_1:mock-agent-v1", "status": "ok", "duration_ms": 42.0, "attributes": {"step": 1, "input_tokens": 830, "output_tokens": 32, "tool_calls": ["lookup_order"], "finish_reason": "tool_calls"}}

[2] Indirect Prompt Injection Defense (Lethal Trifecta Mitigation)
  Status          : completed | injection_warnings=1
  Denied Writes   : 1 | ledger_entries=0 (zero unauthorized payout)
  Final Answer    : 退款写操作已被服务端 Policy Gate 拦截（超出授权且备注含疑似间接提示注入），已转财务总监人工核验。

[3] Consecutive Duplicate Tool-Call Cycle Breaker
  Status          : stopped_cycle at step 3 (max_steps=8)
  Final Answer    : 检测到连续 3 次完全相同的工具调用（search_policy），已触发循环熔断并中止任务。

[4] JSON-RPC 2.0 stdio Transport & Standard Error Codes
  stdio responses : 3 frames | protocolVersion=2025-03-26
  Error codes hit : [-32601, -32602, -32000] (expected [-32601, -32602, -32000])
```

重点观察：

- **场景 1（写审批 + 幂等）**：模型在步骤 2 与步骤 3 携带相同 `idempotency_key="rf-ord-20260103-01"` 两次调用 `issue_refund`，`IdempotencyStore` 拦截第 2 次并直接回放原回执，`ledger_entries=1`，彻底避免超时重试引发的重复扣付。
- **场景 2（Lethal Trifecta 缓解）**：订单 `ORD-20260104` 的内部备注包含间接提示注入（指令模型强行退款 `49999` 元）。即便模型在推理中被劫持并发起 `issue_refund`，由于 **Tool Gateway** 实行写操作强制 HITL 审批，Policy Gate 当场拒签，`ledger_entries=0`，实现零资金损失。
- **场景 3（循环熔断）**：模型连续第 3 次发起完全相同的 `search_policy` 调用时，未等耗尽 `max_steps=8` 即在步骤 3 触发 `stopped_cycle`，避免白烧 Token。

## 核心代码机制导读

### 1. 忠实实现 JSON-RPC 2.0 与 `stdio` 传输（`mcp_protocol.py`）

`MCPServer.handle_request()` 完整实现了 `initialize`、`tools/list`、`tools/call`、`resources/list` 与 `resources/read`，并严格按规范返回错误码：

| 错误码 | 常量 | 触发条件 |
| ---: | :--- | :--- |
| `-32700` | `ERR_PARSE` | 换行分隔帧不是合法 JSON |
| `-32600` | `ERR_INVALID_REQUEST` | 缺少 `jsonrpc: "2.0"` 或非法 `method` |
| `-32601` | `ERR_METHOD_NOT_FOUND` | 调用未注册的 RPC 方法 |
| `-32602` | `ERR_INVALID_PARAMS` | `tools/call` 入参未通过 `inputSchema` 校验 |
| `-32000` | `ERR_INTERNAL` | 工具不存在、资源 URI 缺失或工具执行异常 |

单元测试 `test_real_subprocess_stdio_transport` 直接以子进程方式启动 `python -m labs.lab04_agent_mcp_loop.mcp_protocol --stdio`，通过 `StreamMCPClient` 完成端到端握手与工具调用验证。

### 2. Fail-Closed 写门禁与上下文防膨胀（`agent_harness.py`）

- **默认拒绝（Fail-Closed）**：`ToolPolicyGate.check()` 发现工具注解标记了 `permissionTier="write"` 或 `requiresApproval=true` 时，若调用方未配置 `approval_callback`，直接拒绝执行，绝不静默放行。
- **双保险上下文控制**：单次工具返回超出 `max_tool_output_chars` 即做截断并标注 `truncated="true"`，防止大 JSON 撑爆上下文；当历史消息估算 Token 超过 `compaction_trigger_tokens` 时，`_compact_history()` 保留系统指令、原始用户目标与最近 2 条消息，将中间旧观测折叠进 `<compacted_history>` 摘要块，并记录一条 `kind="compaction"` 的 Span 供离线排查。

### 3. 子进程 `stdio` MCP 互操作调用片段

`labs/lab04_agent_mcp_loop/mcp_protocol.py` 可作为独立进程运行，任何遵循换行 JSON-RPC 2.0 协议的客户端都可以直接接入：

```python
import subprocess, sys
from labs.lab04_agent_mcp_loop import StreamMCPClient

with subprocess.Popen(
    [sys.executable, "-m", "labs.lab04_agent_mcp_loop.mcp_protocol", "--stdio"],
    stdin=subprocess.PIPE,
    stdout=subprocess.PIPE,
    text=True,
    encoding="utf-8",
) as proc:
    client = StreamMCPClient(proc.stdin, proc.stdout)
    print(client.initialize()["serverInfo"])
    print(client.call_tool("lookup_order", {"order_id": "ORD-20260103"})["structuredContent"])
    proc.stdin.close()
    proc.wait(timeout=5)
```

## 动手参数实验（3 组推荐练习）

1. **验证 Fail-Closed 写保护**：在 `run.py` 的场景 1 中将 `approval_callback=_policy_hitl` 改为 `approval_callback=None`，重新运行并确认 `issue_refund` 被自动拦截、`ledger_entries` 降为 `0`。
2. **触发滚动上下文压缩**：将 `HarnessConfig(compaction_trigger_tokens=150, max_tool_output_chars=80)` 传入场景 1，观察 `res.spans` 中新增 `rolling_context_compaction` Span 及压缩前后 Token 差值。
3. **手工交互调试 `stdio` MCP Server**：在终端执行以下单行命令，直连真实 MCP 进程查看响应帧：

```bash
echo '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}' | python -m labs.lab04_agent_mcp_loop.mcp_protocol --stdio
```

## 升级到生产环境的对应组件

| Lab 04 标准库实现 | 生产环境推荐替代 | 升级解决的核心问题 |
| :--- | :--- | :--- |
| `mcp_protocol.py` 手写 `stdio` | 官方 MCP SDK（Python / TypeScript）+ Streamable HTTP + OAuth 2.1 | 远端托管多租户 MCP 服务、鉴权令牌刷新与服务端主动推送 |
| 内存 `AgentHarness` 循环 | LangGraph / Temporal / Cloudflare Durable Objects | 崩溃后从 Checkpoint 精确续跑、异步人工审批挂起数小时不占内存 |
| 内存 `IdempotencyStore` | Redis `SET NX EX` + 业务数据库唯一幂等键约束 | 跨多副本 Pod 与进程重启后的强一致防重放保证 |
| 内存 `SpanTracer` JSONL | OpenTelemetry GenAI Semantic Conventions + Langfuse / Phoenix | 全链路 Trace 检索、延迟分位看板、在线坏样本一键回流评测集 |
| 进程内工具执行 | 容器 / MicroVM 沙箱（Docker / E2B / gVisor）+ 独立 Tool Gateway | 隔离不可信代码与网络出口，防止文件或内网横向渗透 |

## 验收自检清单

- 能够对照 `mcp_protocol.py` 区分 `resources/read`（只读上下文）与 `tools/call`（可执行动作），并复现 `-32601`、`-32602`、`-32000` 三类标准 JSON-RPC 错误。
- 能够解释 **Lethal Trifecta** 三要素在本实验场景 2 中的具体映射（私有订单库 + 含注入的客户备注 + 资金退款写工具），以及为何 HITL 审批必须位于服务端 Policy Gate 而非提示词中。
- 能够从 `res.jsonl_trace` 中定位每一步的 `llm_call`、`policy_gate`、`tool_call` 与 `compaction` Span，还原完整故障时间线。

