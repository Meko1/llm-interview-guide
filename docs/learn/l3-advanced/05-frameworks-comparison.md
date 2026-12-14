---
title: '05 2026 主流大模型应用开发框架全景选型'
stage: L3 进阶
order: 5
difficulty: 进阶
readingTime: 24 分钟
prerequisites:
  - text: 'L2-05 从脚本到异步流式服务'
    link: /learn/l2-foundation/05-service-architecture
  - text: 'L3-02 Workflow vs Agent 与复合误差'
    link: /learn/l3-advanced/02-workflows-vs-agents
  - text: 'L3-04 工具工程、MCP 与 A2A'
    link: /learn/l3-advanced/04-tools-mcp-a2a
lab:
  text: 'Lab 04 Agent 循环与 MCP Server'
  link: /labs/lab04-agent-mcp-loop
outcomes:
  - '判断何时坚持 100 行手写原生循环，何时引入编排框架或持久化执行引擎'
  - '从语言生态、状态持久化、流式体验与锁定风险多维对比 9 类主流方案'
  - '理解 Temporal Worker Versioning（Pinned vs Auto-Upgrade）在长周期 Agent 中的作用'
  - '应用 Ports & Adapters 边界降低框架升级与迁移带来的重写成本'
---

# 05 2026 主流大模型应用开发框架全景选型

> **TL;DR**：不要在第一天就为了「看起来专业」引入重型 Agent 框架。一个清晰的 **100 行手写原生循环** 在可调试性、**Prefix Cache** 稳定性和零抽象税上往往优于包装过度的 SDK。只有在确实需要**跨小时断点续跑、流式 UI 断线恢复、既有 Java/Go 微服务治理或非工程师协作**时，才引入对应的编排运行时。

## 1. 手写 100 行原生循环 vs 引入框架

LLM API 本身已经高度收敛（Messages + Tools + Structured Outputs + SSE）。在决定是否引入第三方编排框架前，先核对两边的真实工程账本：

| 维度 | 手写原生 API 循环（~100 行） | 编排框架 / 运行时 |
| :--- | :--- | :--- |
| 请求透明度 | 100% 可见，直接打印真实 JSON 负载 | 易被隐式模板、默认重试与中间件掩盖 |
| **Prefix Cache** 控制 | 精确到字节级排序与缓存断点 | 部分框架动态注入元数据导致缓存失效 |
| 依赖与升级税 | 极低，仅跟随官方 HTTP/SDK | 大版本 API 变更频繁，排障需读框架源码 |
| 持久化与 HITL | 需自行设计状态表、锁与恢复逻辑 | 原生提供 Checkpointer、挂起与时间旅行 |
| 流式前端协议 | 需手写 SSE 事件协议与断线续传 | 提供开箱可用的前后端 Hook 与状态同步 |
| 跨团队协作 | 依赖团队内部约定与公共库 | 统一抽象便于多人维护与新人上手 |

**引入框架的 4 个硬触发条件**（满足任一再引入）：
1. 任务跨越数十分钟至数天，需要进程重启后**断点续跑**或异步人工审批恢复。
2. 面向终端用户的富交互应用，需要**工具调用进度流、多模态渲染与断线流恢复（Stream Resume）**。
3. 组织主力栈是 Java 或 Go，必须无缝复用既有 Spring/Go 依赖注入、追踪、熔断与网关体系。
4. 运营、产品或业务分析师需要直接参与低风险流程的**可视化编排与快速试错**。

## 2. 2026 九大主流方案全景对比矩阵

下表覆盖当前生产环境最常见的 9 类技术路线（含多语言框架、低代码平台与持久化执行引擎）：

| 方案 | 主力语言 | 核心抽象 | 状态持久化 / HITL | 流式 UI 支持 | MCP / 协议生态 | 锁定风险 | 最佳落点 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **1. 手写原生循环** | Python / TS | `while` + OpenAI/Anthropic API | 自建 DB / JSONL | 自建 SSE | 直接接 MCP SDK | 极低 | 核心差异化产品、追求极致可控与低延迟 |
| **2. LangGraph** | Python / TS | 有环状态图（State / Node / Edge） | 强（Checkpointer / `interrupt` / Time-travel） | 中（事件流） | 丰富 | 中 | 复杂分支、审批挂起、需状态回放的多步图 |
| **3. PydanticAI** | Python | 强类型 Agent + 依赖注入（DI） | 中（Deferred Tools `tool_call_id` 恢复） | 中 | 原生 MCP | 低 | 强类型 Python 后端、校验优先的业务服务 |
| **4. OpenAI Agents SDK** | Python / TS | 轻量 Runner + Handoffs + Guardrails | 弱到中（会话存储扩展） | 中 | 原生 MCP | 中 | 快速构建轻量多角色交接原型与中小型循环 |
| **5. Google ADK** | Python / Java / Go / Kotlin / TS | 多语言 Agent 树 + Session/Artifact | 中高（Session / Runner / Vertex 托管） | 强（双向多模态流） | 原生 MCP + A2A | 中 | 跨语言大型企业、音视频实时交互、A2A 协同 |
| **6. Vercel AI SDK** | TypeScript | 统一 Model Provider + 流式 UI Hook | 中（支持 Stream Resume） | **极强**（React/Next.js） | 支持 MCP | 低到中 | 全栈 Web/SaaS AI 应用与生成式 UI |
| **7. Spring AI** | Java | Spring Boot PSA + `ChatClient` + Advisor | 依托 Spring 生态持久化 | 中（WebFlux SSE） | 原生 MCP Client/Server | 低 | 金融/政企/大型 Java 微服务团队 |
| **8. Eino（字节开源）** | Go | 强类型 Graph / Chain / Workflow + 切面 | 支持 CheckPoint / Interrupt | 强（原生流式拼接转换） | 支持扩展 MCP | 低 | 高并发、低延迟、内存敏感的 Go 网关与平台 |
| **9. Dify / Coze / n8n + Temporal** | 可视化 / 多语言 | 节点画布 / 确定性事件重放引擎 | **极强**（Temporal 原生跨天/月） | 平台内置（Dify/Coze） | 丰富插件/MCP | 中到高 | 业务侧快速交付（低代码）+ 关键长任务（Temporal） |

### 2.1 低代码平台内部分化：Dify vs Coze vs n8n

| 维度 | Dify | Coze | n8n |
| :--- | :--- | :--- | :--- |
| 部署形态 | 开源可自托管（主流）+ 云版 | 云端 SaaS 为主（生态分发强） | 开源可自托管 + 云版 |
| 核心强项 | LLM Workflow、内置 RAG 知识库、Prompt 管理与发布 API | 渠道分发（IM/小程序）、插件市场、极低上手门槛 | 400+ 传统 SaaS/Webhook/定时自动化集成 + AI 节点 |
| 工程治理短板 | 复杂循环与单测弱于纯代码、YAML diff 可读性一般 | 私有数据与深度定制受平台边界约束 | 非专职 LLM 评测平台，复杂上下文治理需外挂代码 |
| 生产推荐模式 | 内部知识库与快速验证，核心业务逻辑下沉为 HTTP/MCP 工具 | 轻量化营销/客服机器人、渠道触达 | 跨系统事件触发（如工单 -> AI 分类 -> Slack/Jira） |

### 2.2 持久化执行引擎：Temporal 与 Worker Versioning

当一个审批型 Agent 或批量代码迁移任务需要持续运行 6 小时甚至 7 天时，普通 Pod 内存里的 `while` 循环会在一次 K8s 滚动升级、OOM 或网络抖动中全部丢失。**Temporal** 通过事件溯源（Event Sourcing）彻底拆分两类代码：

- **Workflow 代码（必须确定性）**：只负责编排顺序、分支与状态推进，禁止直接做随机数、当前时间或网络 I/O；进程崩溃后通过重放历史事件精确恢复内存状态。
- **Activity 代码（允许非确定性）**：承载 LLM 推理调用与外部 MCP 工具执行，带独立超时、退避重试与心跳；结果落盘为事件后，重放时直接复用历史结果，**不会重复扣费或重复下单**。

上线新代码时，**Temporal Worker Versioning** 提供两种核心演进策略：

| 版本策略 | 运行机制 | 优势 | 代价与适用场景 |
| :--- | :--- | :--- | :--- |
| **`Pinned`（固定版本）** | 既有运行中任务锁定在启动时的 Build ID Worker 上跑完；新任务路由到新 Build ID | 彻底免写复杂历史兼容 `patch` 分支，杜绝重放非确定性错误 | 过渡期需同时保留少量旧版本 Worker 副本；适合几分钟到几天内结束的 Agent 任务 |
| **`Auto-Upgrade`（自动升级）** | 正在运行的任务在下次调度时自动切换到最新 Build ID Worker 继续重放 | 无需长期维护多套旧 Worker，缺陷修复立即惠及存量任务 | 开发者必须严格保持 Workflow 代码向后兼容（使用 `patched` 保护）；适合持续数周/月的实体工作流 |

```python
# Temporal 概念骨架：Workflow 管确定性编排，Activity 管非确定性 LLM 与 MCP 调用
from datetime import timedelta

async def refund_agent_workflow(order_id: str, workflow_ctx) -> dict:
    # 1. Activity 结果会持久化到事件历史；Pod 重启重放时直接复用结果，不重复调模型
    evidence = await workflow_ctx.execute_activity(
        "fetch_order_via_mcp",
        order_id,
        start_to_close_timeout=timedelta(seconds=15),
    )
    decision = await workflow_ctx.execute_activity(
        "llm_risk_assessment",
        evidence,
        start_to_close_timeout=timedelta(seconds=30),
    )
    # 2. 若需人工审批，Workflow 零计算资源挂起等待 Signal（可跨越数天）
    if decision["amount_cents"] > 50000:
        approval = await workflow_ctx.wait_signal("human_approval", timeout=timedelta(hours=48))
        if not approval["approved"]:
            return {"status": "rejected", "reason": approval["reason"]}

    # 3. 写操作强制携带稳定幂等键（run_id 派生），防止 Activity 超时重试重复退款
    idem_key = f"{workflow_ctx.info.workflow_id}:refund:{order_id}"
    return await workflow_ctx.execute_activity(
        "execute_refund_tool",
        {"order_id": order_id, "idempotency_key": idem_key},
        start_to_close_timeout=timedelta(seconds=20),
    )
```

## 3. 同题代码风格横向对比

为了直观感受抽象层级差异，下面用同一需求 —「查询订单状态并输出结构化风控建议」— 对比三种典型风格。

### 3.1 手写原生 Python 循环（最小可控基线）

```python
import json

def run_native_agent(client, model: str, user_msg: str, tools: dict, schemas: list, max_steps: int = 5) -> str:
    messages = [
        {"role": "system", "content": "你是订单风控助手。只依据工具返回的事实做判断。"},
        {"role": "user", "content": user_msg},
    ]
    for _ in range(max_steps):
        resp = client.chat.completions.create(model=model, messages=messages, tools=schemas, temperature=0)
        msg = resp.choices[0].message
        messages.append(msg.model_dump(exclude_none=True))
        if not msg.tool_calls:
            return msg.content or ""
        for call in msg.tool_calls:
            fn = tools[call.function.name]
            args = json.loads(call.function.arguments)
            result = fn(**args)
            messages.append({"role": "tool", "tool_call_id": call.id, "content": json.dumps(result, ensure_ascii=False)})
    return "STOPPED: max_steps_reached"
```

### 3.2 LangGraph 有环状态图（显式状态 + 持久化检查点）

```python
from typing import Annotated, TypedDict
from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages
from langgraph.checkpoint.memory import MemorySaver

class OrderState(TypedDict):
    messages: Annotated[list, add_messages]
    steps: int
    requires_approval: bool

def plan_node(state: OrderState) -> dict:
    reply = llm_with_tools.invoke(state["messages"])
    return {"messages": [reply], "steps": state["steps"] + 1}

def route_next(state: OrderState) -> str:
    if state["steps"] >= 5:
        return END
    last = state["messages"][-1]
    return "tools" if getattr(last, "tool_calls", None) else END

graph = StateGraph(OrderState)
graph.add_node("plan", plan_node)
graph.add_node("tools", tool_node)
graph.set_entry_point("plan")
graph.add_conditional_edges("plan", route_next)
graph.add_edge("tools", "plan")
app = graph.compile(checkpointer=MemorySaver())  # 生产替换为 PostgresSaver
```

### 3.3 Spring AI Java 服务边界（声明式企业集成）

```java
@Service
public class OrderRiskService {
    private final ChatClient chatClient;

    public OrderRiskService(ChatClient.Builder builder, OrderTools orderTools) {
        this.chatClient = builder
            .defaultSystem("你是订单风控助手。只依据工具返回的事实做判断。")
            .defaultTools(orderTools)
            .build();
    }

    public RiskAssessment assess(String orderId) {
        return chatClient.prompt()
            .user("评估订单 " + orderId + " 的退款风险")
            .call()
            .entity(RiskAssessment.class); // 自动绑定 Java record 输出契约
    }
}
```

### 3.4 其余三大工程框架的惯用特征与极简片段

| 框架 | 代表性编码习惯 | 开发体验亮点 |
| :--- | :--- | :--- |
| **PydanticAI** | `Agent(model, deps_type=AppDeps, output_type=RiskAssessment)` | IDE 静态类型检查与 FastAPI 风格 DI，单测直接注入 mock `deps` |
| **Vercel AI SDK** | `streamText({ model, tools, stopWhen: stepCountIs(5) })` + `useChat()` | 前后端 TypeScript 类型打通，天然支持断线流恢复与工具卡片渲染 |
| **Eino (Go)** | `compose.NewGraph[Req, Resp]()` + `AddChatModelNode` / `AddToolsNode` | 编译期校验节点输入输出类型，自动处理流式与非流式节点拼接 |

```python
# PydanticAI (Python): 强类型依赖注入 + 校验优先
from dataclasses import dataclass
from pydantic import BaseModel
from pydantic_ai import Agent, RunContext

@dataclass
class AppDeps:
    order_repo: object
    tenant_id: str

class RiskAssessment(BaseModel):
    risk_level: str
    reason: str
    requires_human_approval: bool

risk_agent = Agent("openai:gpt-4.1-mini", deps_type=AppDeps, output_type=RiskAssessment)

@risk_agent.tool
async def lookup_order(ctx: RunContext[AppDeps], order_id: str) -> dict:
    return await ctx.deps.order_repo.get(tenant_id=ctx.deps.tenant_id, order_id=order_id)
```

```typescript
// Vercel AI SDK (TypeScript): 统一 Provider + 全栈流式响应
import { streamText, tool, stepCountIs } from 'ai'
import { z } from 'zod'

export async function POST(req: Request) {
  const { messages } = await req.json()
  const result = streamText({
    model: provider('default-chat-model'),
    system: '你是订单风控助手。只依据工具返回的事实做判断。',
    messages,
    stopWhen: stepCountIs(5),
    tools: {
      lookupOrder: tool({
        description: '按订单号查询状态与金额',
        inputSchema: z.object({ orderId: z.string().min(6) }),
        execute: async ({ orderId }) => fetchOrder(orderId),
      }),
    },
  })
  return result.toUIMessageStreamResponse()
}
```

```go
// Eino (Go): 强类型有向图编排（概念骨架）
g := compose.NewGraph[[]*schema.Message, []*schema.Message]()
_ = g.AddChatModelNode("model", chatModel)
_ = g.AddToolsNode("tools", toolsNode)
_ = g.AddEdge(compose.START, "model")
_ = g.AddBranch("model", hasToolCallsBranch) // 有工具调用走 tools，否则走 END
_ = g.AddEdge("tools", "model")
runnable, err := g.Compile(ctx)
```

## 4. 团队选型决策树

```text
1. 谁来维护与修改流程？
   +-- 运营 / PM 为主，低风险快速试错 --> Dify / n8n（复杂写逻辑封装为内部 API/MCP）
   +-- 研发团队为主 --> 进入第 2 步

2. 任务是否跨小时/天，或绝对不能因发版重启丢状态？
   +-- 是 --> Temporal（Pinned/Auto-Upgrade）+ 内部轻量循环/LangGraph
   +-- 否 --> 进入第 3 步

3. 团队主力语言与部署环境是什么？
   +-- Java / Spring Boot 体系 ------> Spring AI（跨多语言选 Google ADK）
   +-- Go 高并发微服务 --------------> Eino（或原生 HTTP 客户端）
   +-- TypeScript 全栈 Web/UI -------> Vercel AI SDK（复杂图加 LangGraph.js）
   +-- Python -----------------------> 进入第 4 步

4. 控制流是否包含复杂分支、多轮人工挂起审批与状态回放？
   +-- 是 --> LangGraph（配 PostgresSaver 检查点）
   +-- 否 --> 强类型/DI 偏好选 PydanticAI；极致透明与零依赖选 100 行手写原生循环；
              极简多角色交接可选 OpenAI Agents SDK；多模态/A2A 生态可选 Google ADK
```

**选型加权核查表（评审会防踩坑）**：

| 评估维度 | 提问清单 | 危险信号 |
| :--- | :--- | :--- |
| 主力语言匹配 | 现有团队是否有资深维护者？ | 全员 Java 团队强上 Python 框架并维护双套网关与 CI |
| 延迟与并发 | 单机需要扛多少并发流连接？ | 把高 QPS 同步链路塞进重型低代码平台画布 |
| 模型可替换性 | 30 分钟内能否从模型 A 切到模型 B？ | 业务代码深度耦合单一厂商私有 Thread/Assistant API |
| 调试与评测 | 能否脱离框架独立跑通离线 **Golden Dataset**？ | Prompt 散落在平台数据库里，无法 Git PR review 与 CI 门禁 |
| 退出成本 | 12 个月后弃用该框架需重写多少代码？ | 领域逻辑与框架回调、私有状态类强耦合 |

## 5. 反锁死架构原则（Ports & Adapters）

大模型框架的半衰期远短于企业业务系统。无论选中哪家框架，都应将**易变的编排胶水**与**长期资产**解耦：

1. **核心资产外置与版本化**：**Prompt Contract**（YAML/Markdown）、**Output Contract**（JSON Schema/Pydantic/Java record）与 **Golden Dataset** 独立存放在 Git 仓库，不锁死在任何低代码平台黑盒库中。
2. **工具能力通过 MCP / 纯函数暴露**：业务逻辑写在与框架无关的 service 层，框架节点只做薄包装调用。
3. **观测标准化**：统一输出 OpenTelemetry Trace + 结构化 JSONL 日志，而不是仅依赖单一框架的付费观测 SaaS。
4. **模型调用经由网关抽象**：统一接入 OpenAI 兼容或内部模型网关，保留路由、降级与预算控制权。

推荐的最小反锁死目录划分（更换编排框架时仅重写 `runtime/` 约 10%-15% 的胶水代码）：

```text
service-root/
+-- prompts/          # 版本化 Prompt Contract（Markdown/YAML，独立 PR 评审）
+-- schemas/          # Output Contract（JSON Schema / Pydantic / Protobuf）
+-- domain/           # 纯业务逻辑与确定性 Gate（零 LLM SDK 依赖，毫秒级单测）
+-- tools_mcp/        # 标准 MCP Server 与幂等工具实现（跨框架复用）
+-- evals/            # Golden Dataset + Grader（独立于框架跑 CI Evaluation Gate）
+-- runtime/          # 可替换编排适配层（Native Loop / LangGraph / Spring AI / Temporal）
```

**不同团队规模的务实组合建议**：

| 团队阶段 | 研发人数 | 推荐起点 | 暂缓引入项 |
| :--- | ---: | :--- | :--- |
| 0 -> 1 业务验证 | 1-3 人 | 原生循环 / PydanticAI / Vercel AI SDK（或 Dify 原型） | 自建分布式多 Agent 平台 |
| 成长型产品线 | 4-15 人 | 主力语言框架（LangGraph / Spring AI / Eino）+ MCP + CI 评测 | 过早引入跨组织 A2A 网格 |
| 大型企业平台 | 15+ 人 | 统一 Model/Tool Gateway + Temporal 长任务 + 多框架经 A2A/MCP 互通 | 强制全公司重写到单一语言 |

## 6. 延伸阅读（Reference Vault）

- [LangChain 架构演进与取舍](/engineering/langchain)
- [LangGraph 核心概念与状态图](/engineering/langgraph)
- [LangGraph 生产部署与 Checkpointer](/engineering/langgraph-production)
- [Spring AI 企业级 Java 集成](/engineering/spring-ai)
- [Dify Workflow 设计与实践](/engineering/dify-workflow)
- [Dify 与 Coze 工作流生产落地](/agent/dify-coze-workflow-production)
- [n8n AI 工作流生产实践](/agent/n8n-ai-workflow-production)
- [Durable Agent Workflows 持久化执行](/agent/durable-agent-workflows)
- [Agent 与 Workflow 平台选型面试 Q&A](/interview/agent-workflow-platform-qna)

## 7. 高频面试追问

1. **你们项目为什么最终选择了手写 Agent 循环（或为什么引入 LangGraph），而不是全栈 LangChain？**
   回答要点：先给场景约束再给量化理由。若链路以单循环或简单 Workflow 为主，手写 100 行循环能完全掌控发送给模型的 JSON 报文、**Prefix Cache** 前缀稳定性和错误重试策略，排障无需穿透多层抽象。若业务确实存在「多分支回环 + 异步人工审批挂起 + 失败从第 $i$ 步时间旅行恢复」，则引入 LangGraph（配合 PostgreSQL Checkpointer）避免团队重复造脆弱的状态机轮子。

2. **Java 为主的传统金融团队想做 AI Agent，是招人写 Python 服务好，还是直接用 Spring AI？**
   回答要点：区分「应用编排层」与「算法模型层」。若任务主要是对接内部 Spring Cloud 微服务、权限体系、事务审计与 OpenAI 兼容网关，优先用 **Spring AI**（原生 PSA、Micrometer、现有运维/安全合规零额外门槛）；若涉及复杂离线评测、定制多模态解析或前沿科研算法实验，可将这部分抽成独立 Python 微服务，通过 HTTP/gRPC 或 MCP 与 Java 主应用协作。

3. **业务团队用 Dify 搭了一个 Demo 效果不错，准备直接承接日均 50 万次生产流量，你会提哪些风险与改造方案？**
   回答要点：四个核心风险 — 复杂编排的 Git 版本管理与 CI **Evaluation Gate** 缺失、高并发下的吞吐与数据库/队列瓶颈、多租户细粒度权限审计不足、以及核心 Prompt/业务规则散落在画布中难以单测。改造方案采用「混合分层」：保留 Dify 做低频探索与 Prompt 试验，把高频核心路径中的写操作、复杂检索与计费抽离为受控代码服务（API/MCP），对流量最大且稳定的链路逐步迁移至代码运行时。

4. **Temporal 的 `Pinned` 和 `Auto-Upgrade` 两种 Worker Versioning 策略应该怎么选？**
   回答要点：Temporal 重放历史事件要求 Workflow 代码严格确定性。如果新版本删改了步骤顺序，正在运行的老任务用新代码重放会直接触发非确定性异常。对生命周期在几分钟到数天内的 Agent 任务，推荐 `Pinned`：老任务继续在旧 Build ID Worker 上安全跑完，新任务走新版本，零 patch 心智负担；对持续数月以上的常驻实体工作流，旧 Worker 无法无限保留，需用 `Auto-Upgrade` 并配合严格的版本 `patched` 分支测试。

5. **PydanticAI 和 LangGraph 在 Python 生态中如何取舍？能否组合使用？**
   回答要点：二者定位不同。PydanticAI 强在「单个 Agent 节点内部」的类型安全、依赖注入、Schema 自动校验重试与 Deferred Tools；LangGraph 强在「跨节点宏观编排」的有环状态图、持久化 Checkpointer 与时间旅行调试。轻量线性/单循环服务单用 PydanticAI 即可；复杂长流程完全可以用 **LangGraph 管外层状态图，每个节点内部用 PydanticAI（或原生 SDK）执行强类型模型调用**。
