---
title: "A2A 协议与跨 Agent 互操作"
stageId: l3-advanced
trackRole: deep-dive
order: 161
difficulty: 进阶
readingTime: 18 分钟
updated: "2026-12"
prerequisites:
  - text: L3-04 工具调用、MCP 与 A2A 协议
    link: /learn/l3-advanced/04-tools-mcp-a2a
  - text: MCP 协议深入
    link: /agent/mcp
outcomes:
  - 掌握 A2A 协议的 Agent Card 发现、Task 状态机、SSE 流式与 Artifact 模型
  - 厘清 A2A 与 MCP 的横向/纵向互补分层及选型边界
  - 能独立排查跨 Agent 互操作中的回调验签、状态死锁与提示注入风险
---

# A2A 协议与跨 Agent 互操作

> **定位与姊妹页分工**：本页聚焦 A2A（Agent2Agent）协议模型本身，包括 Agent Card 发现路径、Task 生命周期、Message/Part/Artifact 结构、SSE 流式与鉴权机制，以及 A2A 与 MCP 的互补分层。阶段主线概览见 [L3-04 工具调用、MCP 与 A2A 协议](/learn/l3-advanced/04-tools-mcp-a2a)；纵向工具接入见 [MCP 协议深入](/agent/mcp)；单应用内多智能体编排见 [多 Agent 与进阶范式](/agent/multi-agent)；若面试追问可信发现、身份委托、异步回调验签、跨租户审计与事故止血，请转 [A2A 跨 Agent 互操作生产设计面试题](/interview/a2a-production-interoperability-qna)。

## 一、问题定义与 2025-2026 现状校准

企业级 AI 系统从单 Agent 接工具演进到多团队、跨厂商 Agent 协作时，面临典型的网状集成复杂度问题。若有 $N$ 个独立 Agent 两两维护私有接口，集成边数达到 $N(N-1)/2$，呈现 $O(N^2)$ 扩张。引入统一互操作协议后，每个 Agent 仅需实现一套标准适配层，集成复杂度降至 $O(N)$。

A2A 的核心约束是**不透明边界（Opaque Agent Execution）**：Client Agent 无需感知 Remote Agent 内部使用的模型版本、Prompt Contract、私有记忆或 MCP 工具链，双方只围绕结构化任务（Task）与产物（Artifact）交互。这一原则同时保护了商业知识产权与企业内部数据隔离面。

2025-2026 年协议演进的关键校准点如下：

- **中立治理**：Google 于 2025 年 4 月发布 A2A，2025 年 6 月捐赠给 Linux Foundation，进入多厂商中立治理阶段。
- **发现路径迁移**：早期 v0.2 规范将能力名片置于 `/.well-known/agent.json`；后续 v0.3 及以上版本统一推荐 `/.well-known/agent-card.json`（生产客户端通常同时兼容两者回退，并在网关侧保留 301/双路径映射）。
- **传输底座**：默认基于 HTTP(S) + JSON-RPC 2.0，流式增量采用 SSE（Server-Sent Events），跨分钟/小时长任务通过 Webhook Push Notification 异步回推；高吞吐内网场景亦支持 gRPC 与 HTTP+JSON/REST 绑定。
- **落地现实**：2026 年主流共识是「跨组织/跨运行时再用 A2A」。单体仓库内的子 Agent 协作优先使用框架内状态图与函数调用，避免把进程内调用强行改造成分布式 RPC。

![MCP + A2A 双协议协同架构（2025-2026 生产蓝图）](/diagrams/mcp-a2a-architecture.svg)

## 二、核心机制、架构与选型对比

### 2.1 角色与核心对象模型

1. **Client Agent 与 Remote (Server) Agent**：Client 负责发现、委托与消费结果；Remote 暴露标准端点并管理任务执行。同一个服务在多跳委托链中可同时扮演两种角色。
2. **Agent Card（能力名片）**：位于 `/.well-known/agent.json`（或新版 `/.well-known/agent-card.json`）的 JSON 元数据，声明服务身份、endpoint URL、协议版本、`skills` 列表、`capabilities`（`streaming` / `pushNotifications` / `stateTransitionHistory`）、支持模态（`defaultInputModes` / `defaultOutputModes`）以及 `securitySchemes`（OAuth2 / OIDC / Bearer / API Key / mTLS）。
3. **Task（有状态任务）**：以全局唯一 `id` 与会话级 `contextId` 标识。核心状态机支持暂停追问与鉴权中断，而非单纯的一问一答：

```text
submitted -> working -> completed
                |  ^
                v  |
         input-required / auth-required
                |
                +----> failed | canceled | rejected
```

4. **Message / Part / Artifact**：`Message` 携带 `role`（`user` / `agent`）与多模态 `Part` 数组，最小单元包括 `TextPart`（纯文本）、`FilePart`（字节流或 URI 引用）与 `DataPart`（遵循 Output Contract 的结构化 JSON）。`Artifact` 是任务阶段性或最终产出物，支持按 `artifactId` 与 `append` 标志流式增量拼接。

### 2.2 典型委托交互时序

```text
Client Agent                                Remote Agent
  |--- GET /.well-known/agent.json ------------->|  1. 能力发现与鉴权协商
  |<-- 200 OK (Agent Card: skills, auth) --------|
  |--- POST /a2a (message/stream, JSON-RPC) ---->|  2. 发起任务 (附 idempotency_key)
  |<-- SSE: TaskStatusUpdateEvent (working) -----|  3. 持续推送状态与增量 Artifact
  |<-- SSE: TaskStatusUpdateEvent (input-req) ---|  4. 信息不足, 挂起等待补充
  |--- POST /a2a (message/send, same taskId) --->|  5. 补发结构化 DataPart
  |<-- SSE: TaskArtifactUpdateEvent (final) -----|  6. 返回最终 Artifact 并置 completed
```

### 2.3 A2A vs MCP vs 进程内编排对比

A2A 与 MCP 并非替代关系，而是纵向与横向的互补分层：MCP 连接 Agent 与工具/数据源（Model-to-Context），A2A 连接 Agent 与 Agent（Agent-to-Agent）。

| 维度 | MCP（工具协议） | A2A（智能体协议） | 进程内多 Agent 框架 |
| --- | --- | --- | --- |
| 连接方向与对象 | 纵向：Agent 到工具/资源 | 横向：Agent 到独立 Agent | 内部：主 Agent 到子 Agent |
| 对端透明度 | 显式 Schema、确定性契约 | 不透明黑盒、自主规划 | 共享代码库与状态对象 |
| 交互形态 | 函数调用式（无状态为主） | 任务式（多轮、流式、异步） | 内存态图流转/消息队列 |
| 典型单跳网络开销 (ms) | `5 - 40` | `30 - 180` | `0 - 2` |
| 状态保留跨度 (s) | `1 - 60` | `10 - 604800` | `1 - 86400` |
| 跨组织安全边界 | 需经 Tool Gateway 代理 | 原生 OAuth2/OIDC/mTLS | 弱（通常同信任域） |
| 适用场景 | 查库、读文档、调外部 API | 跨部门/跨厂商委托协作 | 同服务内分治与并行检索 |

## 三、可运行代码 / 配置样例或量化算例

### 3.1 标准 Agent Card 配置样例

以下 JSON 可同时挂载于 `/.well-known/agent.json` 与 `/.well-known/agent-card.json`，声明技能、流式能力与 OAuth2 鉴权要求：

```json
{
  "name": "enterprise-travel-agent",
  "description": "负责合规差旅机票与酒店预订的远端 Agent",
  "url": "https://travel-agent.example.com/a2a",
  "version": "1.2.0",
  "protocolVersion": "0.3.0",
  "capabilities": {
    "streaming": true,
    "pushNotifications": true,
    "stateTransitionHistory": true
  },
  "defaultInputModes": ["text/plain", "application/json"],
  "defaultOutputModes": ["application/json", "text/markdown"],
  "securitySchemes": {
    "oauth2": {
      "type": "oauth2",
      "flows": {
        "clientCredentials": {
          "tokenUrl": "https://auth.example.com/oauth/token",
          "scopes": {
            "travel:book": "提交合规差旅预订任务",
            "travel:read": "查询任务状态与产物"
          }
        }
      }
    }
  },
  "security": [{ "oauth2": ["travel:book"] }],
  "skills": [
    {
      "id": "book-flight",
      "name": "机票预订",
      "description": "按员工差旅标准检索并锁定往返机票",
      "tags": ["travel", "flight", "booking"],
      "examples": ["为下周二北京飞上海的研发出差锁定经济舱"]
    }
  ]
}
```

### 3.2 零依赖 Python：A2A Task 状态机与 JSON-RPC / SSE 模拟器

```python
from dataclasses import dataclass, field
import json
import uuid

ALLOWED_TRANSITIONS = {
    "submitted": {"working", "rejected", "canceled"},
    "working": {"input-required", "auth-required", "completed", "failed", "canceled"},
    "input-required": {"working", "canceled", "failed"},
    "auth-required": {"working", "canceled", "failed"},
    "completed": set(),
    "failed": set(),
    "canceled": set(),
    "rejected": set(),
}


@dataclass
class A2ATask:
    task_id: str
    context_id: str
    state: str = "submitted"
    artifacts: list[dict] = field(default_factory=list)
    history: list[str] = field(default_factory=lambda: ["submitted"])

    def transition(self, next_state: str) -> str:
        if next_state not in ALLOWED_TRANSITIONS[self.state]:
            raise ValueError(f"Illegal transition: {self.state} -> {next_state}")
        self.state = next_state
        self.history.append(next_state)
        payload = {"taskId": self.task_id, "status": {"state": next_state}}
        return f"event: status-update\ndata: {json.dumps(payload, ensure_ascii=False)}\n"


class A2ARouter:
    def __init__(self) -> None:
        self.tasks: dict[str, A2ATask] = {}
        self.idempotency: dict[str, str] = {}

    def handle_jsonrpc(self, req: dict) -> dict:
        req_id = req["id"]
        method = req["method"]
        params = req.get("params", {})
        if method == "message/send":
            idem_key = params.get("idempotencyKey")
            if idem_key and idem_key in self.idempotency:
                task = self.tasks[self.idempotency[idem_key]]
                return {"jsonrpc": "2.0", "id": req_id, "result": {"taskId": task.task_id, "state": task.state, "dedup": True}}
            task_id = params.get("taskId") or f"task_{uuid.uuid4().hex[:8]}"
            task = self.tasks.get(task_id) or A2ATask(task_id=task_id, context_id=params.get("contextId", "ctx_default"))
            self.tasks[task_id] = task
            if idem_key:
                self.idempotency[idem_key] = task_id
            events = [task.transition("working")]
            parts = params["message"]["parts"]
            data = next((p["data"] for p in parts if p.get("kind") == "data"), {})
            if "cost_center" not in data:
                events.append(task.transition("input-required"))
            else:
                task.artifacts.append({"artifactId": "art_booking", "parts": [{"kind": "data", "data": {"pnr": "CA981-OK", "cost_center": data["cost_center"]}}]})
                events.append(task.transition("completed"))
            return {"jsonrpc": "2.0", "id": req_id, "result": {"taskId": task_id, "state": task.state, "sse": events, "artifacts": task.artifacts}}
        if method == "tasks/get":
            task = self.tasks[params["taskId"]]
            return {"jsonrpc": "2.0", "id": req_id, "result": {"taskId": task.task_id, "state": task.state, "history": task.history}}
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": "Method not found"}}


if __name__ == "__main__":
    router = A2ARouter()
    r1 = router.handle_jsonrpc({"jsonrpc": "2.0", "id": "1", "method": "message/send", "params": {"idempotencyKey": "k-100", "message": {"role": "user", "parts": [{"kind": "data", "data": {"route": "PEK-SHA"}}]}}})
    tid = r1["result"]["taskId"]
    r2 = router.handle_jsonrpc({"jsonrpc": "2.0", "id": "2", "method": "message/send", "params": {"taskId": tid, "message": {"role": "user", "parts": [{"kind": "data", "data": {"route": "PEK-SHA", "cost_center": "RD-42"}}]}}})
    print("Round1:", r1["result"]["state"], "| Round2:", r2["result"]["state"], "| Artifacts:", r2["result"]["artifacts"])
```

## 四、生产踩坑与线上排障清单

| 线上现象 | 根因定位 | 观测指标 | 最小可行修复 |
| --- | --- | --- | --- |
| 能力发现返回 404 | 服务端仅挂 `agent-card.json`，旧客户端只请求 `agent.json` | `discovery_http_404_rate` | 网关双路径暴露并提供兼容重定向，客户端按新到旧顺序探测 |
| 跨 Agent 委派后触发越权动作 | Remote 返回的 `Artifact` 夹带间接提示注入，被 Client 直接拼接进 System 指令 | `policy_violation_blocks` | 将对端 `TextPart` 视为不可信数据，优先用 `DataPart` 强校验 Schema |
| SSE 断连导致产物截断 | 代理层空闲超时断开长连接，客户端未支持断线续订 | `sse_disconnect_before_terminal` | 发送心跳注释帧，断线后调 `tasks/resubscribe` 或 `tasks/get` 补齐状态 |
| 大量任务滞留 `input-required` | Client 进程重启丢失回调上下文，未设挂起 TTL | `tasks_stuck_input_required_count` | 为 `input-required` 配置截止时间与超时自动转 `canceled` 或转人工 |
| Webhook 回调遭伪造或重放 | 接收端未校验 HMAC 签名与时间戳窗口，导致状态被篡改 | `webhook_sig_failure_total` | 强制校验 HMAC-SHA256 / JWT 签名、5 分钟时间窗与 `event_id` 去重 |
| 重复预订或重复扣款 | Client 超时重试未带 `idempotencyKey`，Remote 每次新建 Task | `duplicate_task_execution_rate` | 在 `message/send` 透传业务幂等键，服务端持久化键到 `taskId` 映射 |
| 端到端延迟暴涨 | 单体应用内把本可内存调用的子 Agent 强行拆成多跳 A2A | `a2a_hop_p95_latency_ms` | 合并同信任域子 Agent 为进程内图节点，仅在组织/运行时边界保留 A2A |

::: details 进阶深挖：A2A + MCP 双层协同与跨边界身份委托链
以「新员工入职差旅与设备申领」为例：HR Agent 作为 Orchestrator，通过 **A2A** 横向把机票预订委托给 Travel Agent，把笔记本采购委托给 IT Agent；Travel Agent 内部再通过 **MCP** 纵向连接航司查询 API、企业差旅制度 RAG 与财务预算库。整个过程 HR Agent 看不到航司 API 密钥，Travel Agent 也看不到 HR 薪酬库。

跨边界调用的难点在于防止「混淆代理人（Confused Deputy）」问题：若 Travel Agent 仅凭 HR Agent 的服务账号行事，可能替普通员工预订高管舱位。生产做法是采用 **OAuth 2.0 Token Exchange（RFC 8693）**，签发作用域收窄（downscoped）的短时令牌，在 JWT 中同时携带发起人 `sub`（员工身份）与委托链 `act`（HR Agent 身份）。同时，敏感技能不应公开在匿名 Agent Card 中，而应通过认证后的 Extended Agent Card 接口按调用方权限动态下发；全链路需透传 W3C `traceparent` 与 `task_id`，以便在分布式追踪中串联跨组织调用树。
:::

## 五、延伸阅读与关联实验

- [L3-04 工具调用、MCP 与 A2A 协议](/learn/l3-advanced/04-tools-mcp-a2a)：四阶段主线对工具协议与互操作标准的系统梳理
- [MCP 协议深入](/agent/mcp)：纵向工具/资源/提示协议细节与传输机制
- [Function Calling 与 MCP](/agent/function-calling-mcp)：从模型函数调用到标准化协议的演进
- [多 Agent 与进阶范式](/agent/multi-agent)：单信任域内的编排模式与任务分治
- [工具安全与 Tool Gateway](/agent/tool-safety)：跨边界调用的最小权限与策略拦截
- [Agent 评估与可靠性工程](/agent/agent-evaluation)：跨 Agent 轨迹追踪与端到端评测
- [A2A 跨 Agent 互操作生产设计面试题](/interview/a2a-production-interoperability-qna)：可信发现、委托审计与事故止血专题问答
- [多 Agent 委派与交接 Playbook](/interview/multi-agent-delegation-handoff-playbook)：交接契约与失败回退设计
- [Lab 04 Agent 工具循环与轨迹追踪](/labs/lab04-agent-mcp-loop)：动手验证工具调用与链路追踪

## 六、高频面试追问

**Q1：A2A 解决的核心痛点是什么？为什么不能直接写 REST API 互调？**
直接写私有 REST API 在多厂商、多框架协作下会产生 $O(N^2)$ 适配成本，且缺乏统一的能力发现、多轮挂起追问（`input-required`）、流式产物增量与长任务异步推送语义。A2A 用 Agent Card + Task 状态机 + JSON-RPC/SSE 将这些共性模式标准化，使新接入 Agent 的集成成本降为 $O(1)$。

**Q2：A2A 和 MCP 的区别与协作方式是什么？**
二者是互补而非竞争。MCP 是纵向协议（Agent 连接确定性的工具、API 与数据源）；A2A 是横向协议（Agent 连接自主、不透明的另一个 Agent）。一次任务中，主 Agent 通过 A2A 委派子任务给远端专家 Agent，后者再通过 MCP 调用本地数据库和外部 API 完成执行。

**Q3：为什么 A2A 强调把远端 Agent 当作「不透明黑盒」？这会带来什么代价？**
不透明边界保护了各方模型选型、Prompt Contract、私有数据与工具实现，降低系统耦合与凭据泄露面。代价是调用方丧失内部过程可见性，排障更依赖标准化的状态历史、W3C `traceparent` 与 Artifact 校验，且不能假设对端推理天然可信，必须在边界做 Output Contract 校验。

**Q4：Agent Card 放在 `/.well-known/agent.json` 还是 `/.well-known/agent-card.json`？如果技能本身敏感怎么办？**
早期 v0.2 使用 `/.well-known/agent.json`，后续 v0.3+ 推荐 `/.well-known/agent-card.json`，生产上建议网关兼容双路径。对于内部敏感技能，公开名片只放基础身份与鉴权入口，调用方完成 OAuth2/mTLS 认证后再拉取受保护的 Extended Agent Card。

**Q5：Task 的 `input-required` 与 `auth-required` 状态有什么工程价值？**
真实跨部门任务很少一次凑齐全部参数或授权。这两个状态允许 Remote Agent 在中途挂起并释放工作线程，显式向 Client 请求补充结构化字段或二次用户授权（例如 OAuth 同意页），随后基于同一 `taskId` 恢复执行，避免把任务直接判失败后从头重试。

**Q6：如何防止跨 Agent 委派链路中的重复执行与提示注入传播？**
防重复依赖 `message/send` 携带业务幂等键并在服务端做持久化去重；Webhook 回调则校验签名、时间戳与 `event_id`。防提示注入需将对端返回内容严格隔离在数据平面，优先使用带 JSON Schema 约束的 `DataPart`，绝不把远端 `TextPart` 直接拼接进系统指令，写操作前经由独立策略网关审批。

**Q7：所有多 Agent 系统都应该上 A2A 吗？什么时候不该用？**
不应该。如果多个子 Agent 归属同一团队、运行在同一进程或同一信任域内，强行引入 A2A 会平白增加序列化、网络跳数、分布式追踪与版本兼容成本。此时应优先使用进程内编排（如状态图或轻量子 Agent 调用），仅在跨团队、跨框架、跨组织或需独立扩缩容的边界引入 A2A。
