---
title: "Claude Code 代码架构：六层解耦、编排与 Loop 分离及横切面"
stageId: l3-advanced
trackRole: deep-dive
order: 182
difficulty: 进阶
readingTime: 24 分钟
updated: "2026-12"
prerequisites:
  - text: Claude Code 功能总览
    link: /claude-code/overview
  - text: L3-06 多 Agent 与编程 Harness
    link: /learn/l3-advanced/06-multi-agent-coding-harness
  - text: LLM 流式输出生产架构
    link: /engineering/llm-streaming-production
outcomes:
  - 能够绘制并拆解生产级终端编程 Agent 的六层分层架构与单向依赖关系
  - 能够清晰解释“会话编排层”与“单步 Agentic Loop”解耦的工程收益
  - 能够设计统一的工具注册表、流式状态机与 JSONL Transcript 持久化格式
  - 能够将权限、Hooks、MCP、配置与遥测以横切中间件方式挂载，避免污染核心循环
---

# Claude Code 代码架构

::: tip 对应主线章节
从通用 Harness 架构视角对照学习状态机、工具注册与多后端通信抽象，请见 **[L3-06 多 Agent 与编程 Harness](/learn/l3-advanced/06-multi-agent-coding-harness)** 与 **[L4-01 Harness 工程与持续演进](/learn/l4-mastery/01-harness-and-evolution)**。
:::

> **定位与姊妹页分工**：本页专注 **Claude Code 的静态分层架构、模块职责边界与可复用工程模式**。横向比较 Claude Code、Codex CLI、OpenClaw、Hermes 的运行时取舍，见 [智能体运行时架构高频问答](/interview/agent-runtime-architecture-qna)；动态运行机制（压缩、预算、权限优先级）见 [核心机制](/claude-code/mechanisms)；工具实现细节见 [工具系统详解](/claude-code/tools)。
>
> **说明**：文中个别内部组件名称（如 `QueryEngine`）来源于公开行为与社区架构分析，随版本可能演进，用于阐明职责划分而非官方承诺 API。

## 一、2025-2026 现状校准：轻量外壳 vs 重型编排框架

许多团队第一次自研编程 Agent 时，习惯引入多层抽象的 DAG 框架、外置向量数据库和 5 个互相聊天的角色 Agent，结果调试极难且失败率叠加。以 Claude Code 为代表的 2025–2026 终端 Agent 展示了相反的架构收敛——**“扁平单循环 + 严格分层解耦 + 确定性横切中间件”**：

1. **核心控制流极简**：底层就是一个 `while (hasToolUse)` 递归/迭代异步生成器（Async Generator），把控制流决策权留给强模型，避免手写脆弱的硬编码状态跳转。
2. **复杂度全部下沉到周边工程**：真正决定生产可用性的，是**回合级 Token 预算与压缩、流式增量渲染、工具并发/取消控制、JSONL 断点持久化、多层权限策略引擎与 Hooks 生命周期拦截**。
3. **同核多端复用**：将 UI（终端 Ink / IDE Webview / 无头 JSON stdout）彻底剥离到最外层，同一套编排引擎与工具注册表可同时驱动 CLI、IDE 插件、CI `-p` 模式与 Agent SDK。

## 二、六层分层架构与数据流

```text
┌──────────────────────────────────────────────────────────────────────┐
│ L1 入口与宿主层 (CLI / IDE / SDK / Headless -p)                        │
│    参数解析、工作目录校验、信号处理 (SIGINT/AbortController)、输出适配   │
├──────────────────────────────────────────────────────────────────────┤
│ L2 交互表现层 (Terminal REPL: React + Ink / Stream JSON Renderer)     │
│    订阅事件流 (text_delta / tool_start / perm_prompt / tool_result)    │
├──────────────────────────────────────────────────────────────────────┤
│ L3 会话编排层 (Session Orchestrator / QueryEngine)                    │
│    回合生命周期、Token 预算、自动 Compaction、JSONL Transcript、费用账本 │
├──────────────────────────────────────────────────────────────────────┤
│ L4 Agentic Loop 核心 (Async Event Generator)                          │
│    组装消息 -> 调流式 API -> 收集 ToolUse -> 并行/串行调度 -> 回喂迭代  │
├──────────────────────────────────────────────────────────────────────┤
│ L5 工具执行层 (Tool Registry + Execution Runtime)                     │
│    统一 Schema 注册、只读/写分类、并发度控制、超时/截断、子 Agent 派生  │
├──────────────────────────────────────────────────────────────────────┤
│ L6 模型通信与适配层 (Transport & Provider Adapter)                     │
│    Anthropic / Bedrock / Vertex 统一封装、SSE 解析、退避重试、缓存头    │
└──────────────────────────────────────────────────────────────────────┘
        ▲                  ▲                  ▲                  ▲
   [权限策略引擎]      [Hooks 中间件]     [MCP Client 池]   [分层配置 & 遥测]
   Allow/Ask/Deny    Pre/PostToolUse    stdio / HTTP      Enterprise>User>Repo
```

### 关键架构边界表

| 层级 | 核心输入 / 输出 | 持有状态 | 绝对不应做的事 |
| --- | --- | --- | --- |
| **L1 入口层** | `argv`, `env`, `stdin` -> 运行时上下文 | 进程级只读配置 | 混入模型 prompt 拼接或工具业务逻辑 |
| **L2 交互层** | 订阅 `AgentEvent` 流 -> 终端/JSON 帧 | UI 焦点、滚动、折叠状态 | 直接执行文件写盘或裁决安全权限 |
| **L3 编排层** | `UserTurn` -> 更新后 `Transcript` + 成本 | 完整消息历史、Token 账本、会话 ID | 关心终端 ANSI 颜色或具体 HTTP 库细节 |
| **L4 Loop 核心** | 当前上下文 + 工具集 -> 产出事件流 | 单回合迭代计数、`AbortSignal` | 硬编码特定供应商鉴权或直接读写磁盘日志 |
| **L5 工具层** | `(tool_name, validated_args)` -> `ToolResult` | 文件已读缓存、子进程句柄、待办表 | 绕过权限引擎或无上限返回 50MB 原始 stdout |
| **L6 通信层** | 标准化 `MessagesRequest` -> SSE 增量块 | 连接池、限流/重试状态 | 解析业务工具语义或吞掉取消信号 |

## 三、核心设计拆解：编排层 vs Loop 与 Transcript 持久化

### 3.1 为什么 L3 编排层必须独立于 L4 Loop

- **L4 Loop 只管“把这一轮用户请求跑完”**：它无状态地接收消息列表和工具定义，不断调用模型并回喂工具结果，直到模型不再返回 `tool_use`、命中 `max_turns` 或收到取消信号。
- **L3 编排层管“整场跨小时/跨重启的会话”**：负责在 Loop 启动前合并 `CLAUDE.md` 与记忆、检查剩余 Token 预算并在必要时插入 **Compaction 摘要边界**、把每条消息追加写入本地 **JSONL Transcript**、汇总 `input / cached / output` 精确费用，以及在异常退出后通过 `--resume <session_id>` 恢复现场。
- **工程收益**：**子 Agent 可以直接复用同一个 L4 Loop**（换一份隔离的 `messages[]`、过滤后的 `tools[]` 与更小的预算上限），而无需复制一套引擎代码。

### 3.2 为什么用 Append-Only JSONL 做会话持久化

相比单一大 JSON 文件覆写，**追加写 JSONL（每行一个带 `uuid`、`parent_uuid`、`timestamp` 的事件对象）**有四个显著优势：
1. **崩溃安全**：进程被 `kill -9` 或断电时，最多只损失最后一行未刷盘记录，不会把整场 50 轮对话文件写坏。
2. **写放大极低**：长会话 200K tokens 时，每轮只 `append` 新增的几 KB，而非全量序列化重写几 MB。
3. **天然支持分支与回溯（Rewind）**：借助 `parent_uuid` 树状指针，撤销/分叉会话无需删除历史行。
4. **易于流式审计与离线评测**：直接用 `jq` / Python 逐行解析即可统计工具失败率、缓存命中率与每步耗时。

## 四、可复用架构骨架（Python 异步事件流参考实现）

```python
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Callable, Awaitable
import asyncio
import json
import time

@dataclass
class ToolSpec:
    name: str
    description: str
    input_schema: dict[str, Any]
    read_only: bool
    handler: Callable[[dict[str, Any]], Awaitable[str]]
    timeout_sec: float = 30.0
    max_output_chars: int = 12_000

@dataclass
class AgentEvent:
    kind: str  # "text_delta" | "tool_start" | "tool_end" | "turn_done" | "error"
    payload: dict[str, Any]
    ts: float = field(default_factory=time.time)

class ToolMiddlewarePipeline:
    """横切中间件：统一串联 参数校验 -> PreHook -> 权限裁决 -> 超时截断执行 -> PostHook。"""

    def __init__(self, registry: dict[str, ToolSpec], check_perm, run_hook) -> None:
        self.registry = registry
        self.check_perm = check_perm
        self.run_hook = run_hook

    async def execute_one(self, call_id: str, name: str, args: dict[str, Any]) -> dict[str, Any]:
        spec = self.registry.get(name)
        if not spec:
            return {"call_id": call_id, "is_error": True, "content": f"Unknown tool: {name}"}

        # 1. PreToolUse Hook（确定性拦截）
        hook_ok, hook_msg = await self.run_hook("PreToolUse", name, args)
        if not hook_ok:
            return {"call_id": call_id, "is_error": True, "content": f"Blocked by hook: {hook_msg}"}

        # 2. 权限裁决（Allow / Ask / Deny）
        decision = await self.check_perm(spec, args)
        if decision != "allow":
            return {"call_id": call_id, "is_error": True, "content": f"Permission {decision}"}

        # 3. 带超时与体积截断的执行
        try:
            raw = await asyncio.wait_for(spec.handler(args), timeout=spec.timeout_sec)
            if len(raw) > spec.max_output_chars:
                raw = raw[: spec.max_output_chars] + f"\n...[已截断，原始长度 {len(raw)} 字符]"
            is_error = False
        except Exception as exc:
            raw, is_error = f"Tool execution failed: {exc}", True

        # 4. PostToolUse Hook（格式化 / 审计日志）
        await self.run_hook("PostToolUse", name, {"args": args, "is_error": is_error})
        return {"call_id": call_id, "is_error": is_error, "content": raw}

async def dispatch_tool_batch(
    pipeline: ToolMiddlewarePipeline,
    calls: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """只读工具并发执行提速；含副作用写工具按顺序串行执行防竞态。"""
    all_read_only = all(
        pipeline.registry.get(c["name"]) and pipeline.registry[c["name"]].read_only
        for c in calls
    )
    if all_read_only and len(calls) > 1:
        return list(await asyncio.gather(*(pipeline.execute_one(c["id"], c["name"], c["args"]) for c in calls)))
    results = []
    for c in calls:
        results.append(await pipeline.execute_one(c["id"], c["name"], c["args"]))
    return results

def append_transcript_jsonl(path: str, record: dict[str, Any]) -> None:
    """Append-only 持久化：崩溃最多影响最后一条未刷盘记录。"""
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
```

> **并发调度细节**：模型单轮同时吐出 5 个 `Read`/`Grep` 调用时可安全并行（节省 4 个 RTT/IO 等待）；但如果模型同时吐出 2 个修改同一文件的 `Edit` 或 `Bash` 命令，盲目并发会导致文件竞态与非确定性失败。按 `read_only` 元数据自动分批（只读并行、写操作串行）是生产级 Agent 必备细节。

## 五、常见架构反模式与排障表

| 架构反模式 / 故障 | 根因 | 修复方案 |
| --- | --- | --- |
| **把权限判断写死在每个工具函数内部** | 新增第 30 个工具或接入 MCP 工具时极易漏写鉴权，形成越权后门 | 抽成统一 `ToolMiddlewarePipeline`，所有内置与 MCP 工具必须经过同一入口 |
| **用户按 `Ctrl+C` 后后台子进程与 API 流仍在跑** | 未贯穿传递 `AbortSignal` / `CancellationToken` 到 HTTP 与 `Bash` 进程组 | 全链路透传取消信号，中断时向子进程组（PGID）发 `SIGTERM` -> `SIGKILL` |
| **IDE / CLI / CI 各写一套 Loop 逻辑** | 表现层与核心编排强耦合，修一个 bug 要改三处 | Loop 仅产出平台无关的 `AgentEvent` 异步事件流，外层挂不同 Renderer |
| **写工具并发修改同一文件引发损坏** | `Promise.all` / `asyncio.gather` 无脑并发所有 `tool_use` | 工具注册时声明 `concurrencySafe / readOnly`，写工具强制串行或按路径加锁 |
| **动态增删 MCP 工具列表导致缓存全失** | 工具定义排在消息前缀中，顺序漂移或每轮增删都会击穿 Prompt Caching | 保持工具定义**按名称稳定排序**；大量工具改用延迟加载/工具搜索模式 |

::: details 为什么终端 UI 选择 React + Ink（声明式渲染）？
传统 CLI 只需 `print()` 顺序输出，但交互式编程 Agent 要在同一个终端窗口里**同时处理**：流式 Markdown 增量渲染、多个并发工具的实时 Spinner 状态、突然弹出的交互式权限确认菜单、底部输入框草稿编辑与终端窗口缩放（SIGWINCH）。手写 ANSI 光标回退码极易花屏；Ink 把 Flexbox 布局（Yoga）与 React 状态树映射到终端差异刷新，虽然在超长历史滚动时需要做虚拟化/静态块分离以防重绘闪烁，但工程可维护性远高于命令式拼接。
:::

## 六、延伸阅读

- [Claude Code 核心机制](/claude-code/mechanisms)：Agentic Loop、分层压缩与多层权限规则
- [Claude Code 工具系统详解](/claude-code/tools)：文件去重、ripgrep 与 Bash AST 检测
- [智能体运行时架构高频问答](/interview/agent-runtime-architecture-qna)：横向对比 Claude Code / Codex / OpenClaw / Hermes
- [LLM 流式输出生产架构](/engineering/llm-streaming-production)：SSE 增量解析、取消与断线恢复
- [MCP 协议深入](/agent/mcp)：MCP Client 传输层与工具发现缓存

## 七、高频面试追问

**Q1：如果让你从零设计一个类似 Claude Code 的编程 Agent，最小分层架构怎么画？**
我会划 6 层加 1 条横切中间件总线：入口适配层（CLI/SDK）-> 表现渲染层（订阅 `AgentEvent`）-> 会话编排层（预算/压缩/JSONL 持久化/计费）-> Agentic Loop 核心（极简异步事件生成器）-> 工具执行层（注册表 + 只读并行/写串行调度）-> 多后端流式通信层；把权限引擎、Hooks、MCP 与遥测作为统一中间件插在工具调用与模型调用边界上。

**Q2：为什么工具调用要同时做“只读并发”与“写操作串行”？**
调研阶段（`Grep`、`Glob`、`Read`）占比常达总调用数的 60%–75%，且彼此无副作用，并发执行可把 IO 等待压缩为最慢单个调用；而 `Edit`、`Write`、`Bash` 会改变文件系统或 Git 索引状态，若同一批 `Edit` 并发修改同一文件，`old_string` 行号与内容会互相覆盖。按工具元数据的 `read_only` 属性自动分片，兼顾速度与安全。

**Q3：为什么把工具定义顺序排稳对架构成本影响这么大？**
主流模型 API（Anthropic / OpenAI / DeepSeek / vLLM）的 **Prompt Caching** 按 `[tools, system, messages]` 字节/Token 精确前缀匹配。如果多台 MCP Server 异步连上后按完成先后顺序把工具塞进数组，每次会话甚至每轮重连工具数组顺序都会变，导致整个系统前缀缓存命中率归零。架构层必须对工具注册表做**确定性排序**。

**Q4：流式输出中途用户按下中断（Ctrl+C），会话 Transcript 应该怎么处理才不会破坏下一轮 API 调用？**
模型 API 协议通常严格要求**每个 `assistant(tool_use id=X)` 后面必须紧跟一条对应的 `user(tool_result tool_use_id=X)`**。如果中断发生在工具执行一半，直接把半截 `tool_use` 留在历史里，下一轮发请求必报 `400 invalid_request_error`。编排层必须在中断清理钩子里，为所有已发出但未完成的 `tool_use_id` 补写一条合成的 `tool_result(is_error=true, content="Interrupted by user")`。

**Q5：为什么多后端适配层（Anthropic / Bedrock / Vertex）不能只是换一个 Base URL？**
虽然底层模型一致，但不同云平台的**鉴权协议（API Key vs AWS SigV4 vs GCP OAuth2）、模型 ID 命名、Prompt Caching 字段格式、Streaming 分帧编码（SSE vs AWS EventStream 二进制帧）、限流错误码与 Beta header 支持度**各不相同。在 L6 通信层把这些差异收敛为统一的内部流式 `Chunk` 接口，才能保证上层 Loop 与编排层零分支污染。
