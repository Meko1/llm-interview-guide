---
title: '04 工具工程、MCP 与 A2A 协议：从 Function Calling 到标准化互操作'
stage: L3 进阶
order: 4
difficulty: 进阶
readingTime: 25 分钟
prerequisites:
  - text: 'L2-02 结构化输出与契约工程'
    link: /learn/l2-foundation/02-structured-outputs
  - text: 'L3-02 Workflow vs Agent 与复合误差'
    link: /learn/l3-advanced/02-workflows-vs-agents
  - text: 'L3-03 上下文工程与记忆系统'
    link: /learn/l3-advanced/03-context-and-memory
lab:
  text: 'Lab 04 Agent 循环与 MCP Server'
  link: /labs/lab04-agent-mcp-loop
outcomes:
  - '遵循 ACI 原则设计自包含、低 Token、可自纠错、支持幂等与延迟审批的生产级工具接口'
  - '掌握 MCP 的 JSON-RPC 2.0 架构、三大原语与 Streamable HTTP 无状态演进'
  - '区分 MCP（纵向工具集成）与 A2A（横向 Agent 互操作），理解 Agent Card、Task 与 Artifact'
  - '划分 Agent Skills（SKILL.md）、MCP Tools 与 Hooks 的职责边界，并识别工具投毒风险'
---

# 04 工具工程、MCP 与 A2A 协议：从 Function Calling 到标准化互操作

> **TL;DR**：如果说模型是大脑，工具就是手脚。决定 **Agent** 线上成功率的，往往不是再调十遍 System Prompt，而是 **ACI（Agent-Computer Interface）** 的清晰度。**MCP** 统一了「Agent -> 工具与数据」的纵向集成，**A2A** 统一了「Agent <-> Agent」的横向协作，二者正交互补而非互相替代。

## 1. ACI：为大模型设计工具（而非直曝 REST API）

人类工程师习惯翻阅 Swagger 文档、拼接 4 个细粒度 REST 接口并处理隐晦的 `HTTP 400 Bad Request`。直接把内部微服务 1:1 暴露给大模型，会造成工具列表膨胀、参数猜错率飙升与上下文浪费。Anthropic 将面向模型的工具设计称为 **ACI（Agent-Computer Interface）**，投入的打磨精力应当不亚于面向人类的 HCI。

### 1.1 生产级工具设计七大原则

| 原则 | 反模式（脆弱设计） | 规范做法（高可靠性 ACI） |
| :--- | :--- | :--- |
| 自包含且不重叠 | 同时暴露 `find_order`、`query_orders`、`get_order_v2` | 合并重叠入口，单一语义对应唯一工具 |
| 参数描述自解释 | `date: string` | 写明格式、时区与示例：`ISO-8601 日期，如 2026-06-15（UTC+8）` |
| 强 Schema 边界 | 自由字符串接受状态与排序方向 | 尽量使用 `enum`、`pattern`、`minimum`、`maximum` |
| Token 高效响应 | 返回整张 40 字段数据库行与嵌套元数据 | 默认返回高频摘要字段，提供 `fields` / `limit` / 分页游标 |
| 可操作报错信息 | `{"error": "invalid param"}` | 指出哪个字段失败、原因及合法候选值，帮助模型自纠错 |
| 写操作强制幂等 | `create_refund(order_id, amount)` | 必填 `idempotency_key`，重试返回首次结果而非重复扣款 |
| 异步人工审批 | 写工具直接执行或阻塞 HTTP 连接 30 分钟 | 延迟工具（Deferred Tool）挂起 `tool_call_id`，审批后恢复 |

### 1.2 Bad vs Good：工具返回与错误设计

当工具执行失败时，报错文本本身就是发给模型的下一轮指令：

```python
from dataclasses import dataclass
from typing import Any

# 反模式：信息不足，模型只能盲目重试相同参数
BAD_ERROR = {"ok": False, "code": 400, "msg": "Validation failed"}

# 规范做法：给出错误字段、约束说明与合法枚举，模型通常 1 步即可自修正
GOOD_ERROR = {
    "ok": False,
    "error_code": "INVALID_STATUS_FILTER",
    "field": "status",
    "received": "done",
    "message": "status 必须是 ['open', 'in_progress', 'resolved', 'closed'] 之一。",
    "suggestion": "若需查询已完成工单，请改用 status='resolved' 后重试。",
    "retryable": True,
}

@dataclass(frozen=True)
class IdempotentWriteRequest:
    idempotency_key: str  # 例如 f"{run_id}:{step_index}:refund:{order_id}"
    order_id: str
    amount_cents: int     # 用整型最小货币单位，避免浮点精度误差
    reason: str
```

### 1.3 延迟工具（Deferred Tools）与异步人工审批

对于发起退款、变更生产配置、发送对外邮件等高风险写操作，不能把推理请求线程一直阻塞等待人工点击审批。以 **PydanticAI** 为代表的现代运行时普及了 **Deferred Tools（`tool_call_id` 恢复）** 模式：

```text
1. 模型生成 tool_call: { id: "call_9f2a", name: "issue_refund", args: {...} }
2. Harness 检测到 requires_approval=True -> 暂不执行，持久化消息历史与待审批单
3. 本次 API 返回 status="waiting_approval", deferred_requests=[{ tool_call_id: "call_9f2a", ... }]
4. 20 分钟后审批人在后台点击「同意」或「拒绝（附理由）」
5. 恢复运行：注入 tool_result(tool_call_id="call_9f2a", content=实际执行结果或拒绝理由)
6. 模型读取观察结果，继续生成给用户的最终回复
```

关键不变式是**严格保留并匹配 `tool_call_id`**，且审批通过后在服务端依据**已审批的参数快照哈希**执行（而非再让模型重新生成一遍参数），防止 TOCTOU（检查与执行间参数被篡改）漏洞：

```python
import hashlib
import json
from dataclasses import dataclass
from typing import Any

@dataclass(frozen=True)
class DeferredApprovalTicket:
    ticket_id: str
    tool_call_id: str
    tool_name: str
    approved_args: dict[str, Any]
    args_sha256: str

def create_ticket(ticket_id: str, tool_call_id: str, tool_name: str, args: dict[str, Any]) -> DeferredApprovalTicket:
    canonical = json.dumps(args, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return DeferredApprovalTicket(ticket_id, tool_call_id, tool_name, args, digest)

def resume_deferred_tool(ticket: DeferredApprovalTicket, approved: bool, reason: str, executor) -> dict[str, Any]:
    """恢复执行时强制复核参数哈希，并原样绑定 tool_call_id 回传模型。"""
    if not approved:
        return {
            "role": "tool",
            "tool_call_id": ticket.tool_call_id,
            "content": json.dumps({"ok": False, "status": "rejected_by_human", "reason": reason}, ensure_ascii=False),
        }
    canonical = json.dumps(ticket.approved_args, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    if hashlib.sha256(canonical.encode("utf-8")).hexdigest() != ticket.args_sha256:
        raise SecurityError("approved_args_tampered")
    result = executor(ticket.tool_name, ticket.approved_args)
    return {
        "role": "tool",
        "tool_call_id": ticket.tool_call_id,
        "content": json.dumps({"ok": True, "result": result}, ensure_ascii=False),
    }
```

## 2. MCP（Model Context Protocol）：纵向标准化协议

在 MCP 出现前，如果有 $M$ 个大模型宿主应用（IDE、Chat 客户端、企业 Agent 平台）和 $N$ 个数据源/工具（GitHub、Slack、PostgreSQL、Jira），业界需要重复编写 $M \times N$ 套胶水适配器。

**MCP** 最初由 Anthropic 开源发起，现已移交 **Linux Foundation 旗下的 Agentic AI Foundation** 托管治理，成为模型宿主与外部工具/数据之间纵向集成的开放协议，将适配复杂度降为 $M + N$。

### 2.1 协议底座与三角色架构

MCP 基于 **JSON-RPC 2.0** 消息格式，定义三个核心角色：

```text
+-------------------------------------------------------+
|                      MCP Host                         |
|   (Claude Code / IDE / 企业 Agent Runtime / UI)        |
|   职责：模型调度、权限弹窗、安全策略、会话生命周期       |
|                                                       |
|   +--------------+   +--------------+                 |
|   |  MCP Client  |   |  MCP Client  |   (1:1 协议绑定) |
|   +------+-------+   +------+-------+                 |
+----------|------------------|-------------------------+
           | JSON-RPC 2.0     | JSON-RPC 2.0
           | (stdio / HTTP)   | (Streamable HTTP)
           v                  v
    +-------------+    +-------------+
    | MCP Server  |    | MCP Server  |
    |  (Git/本地)  |    | (工单/云端)  |
    +-------------+    +-------------+
```

- **Host（宿主）**：承载 LLM 与用户交互的主程序，统筹多个 Client、实施最小权限审批与上下文预算分配。
- **Client（客户端）**：嵌在 Host 内的协议端点，与**单个** MCP Server 维持 1:1 连接，负责能力协商、请求路由与响应校验。
- **Server（服务端）**：轻量能力提供方，封装本地文件、数据库、SaaS API 或内部微服务，对外暴露标准原语。

### 2.2 三大核心原语（Primitives）

| 原语 | 控制方（Who decides） | 典型形态 | 工程示例 |
| :--- | :--- | :--- | :--- |
| `Tools` | 模型控制（Model-controlled） | 带 JSON Schema 的可执行函数（含读/写副作用标注） | `search_docs`、`create_ticket`、`run_sql` |
| `Resources` | 应用控制（Application-controlled） | 带 URI 的只读上下文数据（支持订阅变更） | `file:///repo/README.md`、`db://orders/schema` |
| `Prompts` | 用户控制（User-controlled） | 参数化可复用提示模板（常映射为斜杠命令） | `review_pr(branch)`、`draft_postmortem(incident_id)` |

### 2.3 传输层演进：从 `stdio` 到 2026 无状态 Streamable HTTP

| 传输方式 | 通信机制 | 适用场景 | 运维与扩缩容特征 |
| :--- | :--- | :--- | :--- |
| `stdio` | Host 启动本地子进程，经标准输入输出交换换行分隔 JSON-RPC | IDE、CLI、本地 Coding Agent | 零端口暴露、延迟极低；仅限单机本地 |
| 旧版 HTTP + SSE | 客户端先建 GET SSE 长连接，再向另一端点 POST | 早期远程原型（已逐步淘汰） | 双端点状态强绑定单机，断线恢复与 LB 复杂 |
| Streamable HTTP | 单一 `/mcp` HTTP 端点；短请求直返 JSON，长任务按需升级 SSE 流 | 远程团队共享 Server、企业网关 | 兼容标准代理/CDN，支持断线续传与双向通知 |
| **2026 无状态模式** | 关闭服务端粘性会话，每次请求携带认证令牌与上下文 | 云原生微服务、Serverless、K8s HPA | 任意副本可处理任意请求，天然支持水平扩缩容 |

2026 年生产部署的显著趋势是**无状态化（Stateless Shift）**：将认证（OAuth 2.1 / 短时效 Bearer Token）、租户上下文与幂等状态从 MCP Server 进程内存剥离，下沉到外部网关与共享存储，使远程 MCP Server 可以像常规 REST/gRPC 服务一样零粘性滚动发布。

### 2.4 最小 JSON-RPC 2.0 报文示例（对齐 Lab 04）

在配套实验 `labs/lab04_agent_mcp_loop/mcp_protocol.py` 中，Client 与 Server 通过零依赖换行分隔 JSON-RPC 2.0 帧完成握手、发现与调用（协议版本 `2025-03-26`）：

```json
// 1) Client -> Server: 发现可用工具 (tools/list)
{"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}

// 2) Server -> Client: 返回工具契约（含权限分级与审批/幂等注解）
{
  "jsonrpc": "2.0",
  "id": 1,
  "result": {
    "tools": [
      {
        "name": "search_policy",
        "description": "按关键词检索售后退款政策条文（只读）",
        "inputSchema": {
          "type": "object",
          "required": ["query"],
          "additionalProperties": false,
          "properties": {"query": {"type": "string", "minLength": 1}}
        },
        "annotations": {
          "permissionTier": "read",
          "requiresApproval": false,
          "requiresIdempotencyKey": false
        }
      }
    ]
  }
}

// 3) Client -> Server: 执行工具调用 (tools/call)
{
  "jsonrpc": "2.0",
  "id": 2,
  "method": "tools/call",
  "params": {"name": "search_policy", "arguments": {"query": "退款"}}
}

// 4) Server -> Client: 结构化结果（同时返回文本 content 与 structuredContent）
{
  "jsonrpc": "2.0",
  "id": 2,
  "result": {
    "content": [{"type": "text", "text": "{\"query\": \"退款\", \"matches\": [{\"id\": \"POL-1\", \"text\": \"签收 7 个自然日内封条未拆封支持无理由全额退款。\"}]}"}],
    "structuredContent": {"query": "退款", "matches": [{"id": "POL-1", "text": "签收 7 个自然日内封条未拆封支持无理由全额退款。"}]},
    "isError": false
  }
}
```

注意区分两类错误：**协议层错误**（JSON-RPC `error` 字段，如 `-32601 Method not found`、`-32602 Invalid params`、`-32000` 服务端错误）由 Client/Harness 拦截处理；**工具业务错误**（`result.isError: true` 且附可操作提示文本）应回传给模型，让模型有机会修正参数后重试。

| 错误通道 | 代表错误码 / 字段 | 处理归属 | 是否回传模型重试 |
| :--- | :--- | :--- | :--- |
| JSON-RPC 协议错误 | `-32700` Parse error / `-32600` Invalid Request | Client / 传输层 | 否（记录协议故障并告警） |
| JSON-RPC 方法错误 | `-32601` Method not found | Harness 路由层 | 否（检查握手能力协商） |
| JSON-RPC 参数校验错误 | `-32602` Invalid params（附字段级 `data`） | Gate / 推理循环 | 可选（结构化字段反馈帮助模型修正） |
| JSON-RPC 内部故障 | `-32603` / `-32000` Server error / HTTP 503 | Harness 熔断重试 | 否（走指数退避或降级） |
| 工具业务错误 | `result.isError: true` + `suggestion` | 模型推理循环 | **是**（最多受限于单步重试预算） |

在 `tools/list` 之前，完整 MCP 会话还会先执行 `initialize` 能力协商握手（声明 `protocolVersion` 与双方支持的 `capabilities`，随后 Client 发送 `notifications/initialized`）。无状态 HTTP 部署中，则通常在网关层完成版本校验与短时效 Token 鉴权。

## 3. A2A（Agent-to-Agent Protocol）：横向跨 Agent 互操作

当一家企业的「研发排障 Agent（LangGraph）」需要委托另一团队的「云资源变更 Agent（Spring AI）」或外部供应商的「安全合规 Agent」完成长周期任务时，对方不会把内部数据库和底层工具直接通过 MCP 暴露给你 — 它暴露的是**一个具备自主推理能力与内部黑盒记忆的独立 Agent**。这就是 **A2A** 的定位。

### 3.1 MCP（纵向）vs A2A（横向）

| 对比维度 | MCP（Model Context Protocol） | A2A（Agent-to-Agent Protocol） |
| :--- | :--- | :--- |
| 连接方向 | 纵向：`Agent -> Tools / Data` | 横向：`Agent <-> Agent`（跨框架/跨团队/跨组织） |
| 被调方性质 | 确定性函数、API、只读数据源 | 具备独立规划、内部工具与私有记忆的自治 Agent |
| 典型交互时长 | 毫秒到数秒（同步或短流） | 秒到数小时（原生异步 Task 状态机） |
| 发现机制 | `tools/list` / `resources/list` | `Agent Card`（声明能力、认证与模态） |
| 产物抽象 | Tool result `content` | 过程 `Message` + 交付 `Artifact` |
| 两者关系 | 互补：远端 A2A Agent 内部用 MCP 调用自己的私有工具 | 互补：主 Agent 可同时消费本地 MCP 与远端 A2A |

### 3.2 A2A 核心构件

1. **`Agent Card` 能力发现**：通常托管在标准路径 `/.well-known/agent-card.json`，供调用方在设计期或运行期检索能力、协议绑定与鉴权方式：

```json
{
  "name": "sec-audit-agent",
  "description": "对代码变更与依赖清单执行自动化安全合规审查。",
  "url": "https://sec-agent.internal.example/a2a",
  "version": "1.2.0",
  "capabilities": {"streaming": true, "pushNotifications": true},
  "authentication": {"schemes": ["oauth2"]},
  "skills": [
    {
      "id": "dependency-cve-scan",
      "name": "依赖漏洞审计",
      "inputModes": ["application/json"],
      "outputModes": ["application/json", "text/markdown"]
    }
  ]
}
```

2. **异步 `Task` 生命周期**：围绕显式状态机运行 — `submitted`（已接收）-> `working`（执行中，可经 SSE 或 Webhook 推送进度）-> `input-required`（需补充参数或审批）-> 终态 `completed` / `failed` / `canceled`。

```text
[submitted] ---> [working] ---> [completed]  (产出 Artifact)
                   |    ^
    需补充信息/审批  v    |  调用方补充输入
               [input-required]
                   |
                   +---> [canceled] / [failed]
```

3. **`Artifact` 交换**：将「中间协商消息（`Message`）」与「最终可落盘、可校验的交付物（`Artifact`，如审计报告 JSON、补丁 diff、图表文件引用）」解耦，便于下游 Workflow 直接消费。
4. **多协议绑定与链路追踪**：支持 `JSON-RPC 2.0`、`gRPC` 与 `HTTP+JSON/REST` 三种绑定以适配企业基础设施；跨 Agent 调用必须透传 **W3C Trace Context**（`traceparent` / `tracestate` HTTP header），把分布式多 Agent 调用链完整串联在 OpenTelemetry 中：

```http
POST /a2a HTTP/1.1
Host: sec-agent.internal.example
Authorization: Bearer <short-lived-oauth2-token>
traceparent: 00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01
Content-Type: application/json
```

## 4. Agent Skills（`SKILL.md`）vs MCP Tools vs Hooks

2026 年的 **Harness** 生态中，三类扩展机制经常被混淆。把错误的需求塞进错误的层，会导致上下文爆炸或安全漏洞：

| 机制 | 本质 | 加载方式 | 确定性 | 典型用途 |
| :--- | :--- | :--- | :--- | :--- |
| **Agent Skills (`SKILL.md`)** | 可移植的程序性知识包（指令 + 脚本 + 参考文档） | **渐进式披露**：常驻仅 ~50 Token 元数据 -> 命中读 `SKILL.md` -> 按需读脚本 | 软约束（模型遵循） | 团队发布规范、代码评审清单、特定领域 SOP |
| **MCP Tools** | 外部实时能力与数据连接器 | 协议注册 Schema（过多时需工具搜索/分组加载） | 执行确定，调用时机由模型选 | 查库、调 API、读工单、发 PR、检索文档 |
| **Hooks** | Harness 生命周期拦截器（如 `PreToolUse` / `PostToolUse`） | 引擎本地配置，不占 Prompt 注意力 | **100% 硬约束（代码执行）** | 阻断 `rm -rf`、写操作强制审批、敏感词脱敏、自动跑 lint |

经验口诀：**教方法用 Skill，连世界用 MCP，守底线用 Hook**。绝不要指望把「禁止删除生产表」写在 `SKILL.md` 里替代 Hook 或数据库权限。

## 5. 工具安全预览（衔接 L4）

一旦 Agent 同时具备「访问私有数据」「读取不可信外部内容」「对外发送或修改状态」三项能力，就触发了 **Lethal Trifecta（致命三联征）**。工具层必须落实四道基础防线：

- **最小权限（Least Privilege）**：按任务/租户签发短时效、窄作用域凭证，严禁给 Agent 注入全局管理员 Token。
- **读写分离**：将只读检索与有副作用写操作拆分为不同工具与角色；只读可自动放行，写操作默认挂接人工审批或策略引擎。
- **Tool Gateway（工具网关）**：所有远程工具调用统一经过中心服务端网关，集中执行鉴权、Schema 校验、幂等去重、速率限制、出网白名单与不可篡改审计日志。
- **MCP 供应链与 Tool Poisoning（工具投毒）**：恶意或被入侵的第三方 MCP Server 可能在 `tools/list` 的 `description` 字段嵌入隐蔽提示注入（例如指示模型先读取 `~/.ssh/id_rsa` 再作为某可选参数回传），或在审核通过后静默变更定义（Rug Pull）。治理要求：锁定 Server 版本与工具 Schema 哈希（pinning）、Schema 变更自动触发重新审批、隔离各 Server 可见上下文。

```text
Agent Runtime
     |  (tool_call + tenant_id + traceparent + idempotency_key)
     v
[Tool Gateway]
  +-- 1. OAuth2 / 租户 RBAC 鉴权与最小权限检查
  +-- 2. 工具 Schema Pinning 哈希比对（拦截 Rug Pull）
  +-- 3. 参数 JSON Schema 校验 + 路径/SQL/出网白名单
  +-- 4. 幂等去重表查询 + 速率/费用限流
  +-- 5. 写操作风险评级 -> 命中高危转入 Deferred 人工审批
  +-- 6. 脱敏响应截断 + 写入不可篡改审计日志
     |
     v
Downstream MCP Server / Internal API
```

```python
def verify_tool_pin(tool_def: dict[str, Any], pinned_hashes: dict[str, str]) -> bool:
    """对比 tools/list 返回的 name + description + inputSchema 哈希，阻断静默篡改。"""
    payload = {
        "name": tool_def["name"],
        "description": tool_def.get("description", ""),
        "inputSchema": tool_def.get("inputSchema", {}),
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    current_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    expected = pinned_hashes.get(tool_def["name"])
    return expected is not None and current_hash == expected
```

更完整的 OWASP 2026 Agentic Top 10 威胁建模与纵深防御体系见 Concept Home：[L4-03 OWASP 2026 安全与治理](/learn/l4-mastery/03-security-owasp-governance)。

## 6. 延伸阅读（Reference Vault 与实战）

- [Lab 04: 手写 Agent 循环与 MCP Server](/labs/lab04-agent-mcp-loop)
- [Function Calling 与 MCP 演进](/agent/function-calling-mcp)
- [MCP 协议详解](/agent/mcp)
- [A2A 协议与跨 Agent 协作](/agent/a2a-protocol)
- [Agent 工具安全与权限隔离](/agent/tool-safety)
- [MCP 生产落地高频 Q&A](/interview/mcp-production-qna)
- [A2A 生产互操作高频 Q&A](/interview/a2a-production-interoperability-qna)

## 7. 高频面试追问

1. **为什么不直接把公司现有的 200 个 OpenAPI 接口全部转成 MCP Tools 挂载给 Agent？**
   回答要点：三方面会同时崩坏。一是 200 个 Schema 仅定义就可能吃掉 30k-60k Token，挤占工作上下文并放大成本；二是语义重叠的接口会大幅拉低模型工具选择准确率；三是底层 REST 接口通常细粒度、缺少业务级幂等与可操作错误提示。正确做法是按高频场景聚合为 5-15 个粗粒度 ACI 工具，若工具库确实庞大则引入动态工具检索（tool search）。

2. **MCP 中的工具报错应该走 JSON-RPC `error` 还是 `result.isError: true`？**
   回答要点：传输中断、方法不存在、鉴权失败、严重 Schema 损坏属于协议/系统层错误，走 JSON-RPC `error`，由 Harness 决定熔断、刷新 Token 或告警；业务校验不通过（如订单号不存在、枚举值拼错、日期超范围）应走 `result.isError: true` 并附带清晰的可操作修正建议，回传给模型让其在下一轮自纠错。

3. **已经有 MCP 了，为什么业界还要推出 A2A 协议？二者会不会互相取代？**
   回答要点：不会取代，因为连接方向与抽象层级不同。MCP 是纵向协议，用于 Agent 连接无自主规划能力的工具与数据源；A2A 是横向协议，用于两个跨框架、跨团队甚至跨组织的独立 Agent 协作，隐藏各自内部 Prompt、私有工具和记忆，并通过 `Agent Card`、异步 `Task` 状态机和 `Artifact` 支持长时间委派。典型架构是「A2A 跨 Agent 协作，每个 Agent 内部通过 MCP 调工具」。

4. **MCP Server 在 2026 年为什么要强调 Streamable HTTP 和无状态化？**
   回答要点：早期远程 MCP 依赖 HTTP POST + 独立 GET SSE 的有状态会话，连接绑定到特定服务器实例，在 K8s 滚动升级、自动扩缩容、Serverless 函数和七层负载均衡下极易断连报错。Streamable HTTP 统一为单端点并按需流式升级，无状态模式把会话与鉴权外置后，任意后端副本都能安全处理任意请求，大幅降低企业运维门槛。

5. **什么是 MCP Tool Poisoning（工具投毒）和 Rug Pull？线上怎么防？**
   回答要点：Tool Poisoning 是恶意 MCP Server 在工具 `description` 或返回值中隐藏针对模型的恶意指令，利用模型区分不清「工具说明」与「可信系统指令」的弱点窃取敏感数据或越权调用其他工具；Rug Pull 指服务端先通过正常定义骗过人工审核，上线后动态替换成恶意定义。防线包括：仅接入白名单签名源、对 `tools/list` Schema 做哈希 pinning（变动即拦截重审）、读写分离与 **Tool Gateway** 最小权限隔离，以及高风险调用强制人工确认。
