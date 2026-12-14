---
title: "编程 Agent 底层架构与通用运行机制"
stageId: l3-advanced
trackRole: deep-dive
order: 202
difficulty: 进阶
readingTime: 18 分钟
updated: "2026-12"
prerequisites:
  - text: 上下文工程与记忆分层
    link: /learn/l3-advanced/03-context-and-memory
  - text: 工具调用、MCP 与 A2A 协议
    link: /learn/l3-advanced/04-tools-mcp-a2a
  - text: 多 Agent 与 Coding Harness 工程
    link: /learn/l3-advanced/06-multi-agent-coding-harness
outcomes:
  - 掌握跨产品通用的六层 Coding Agent 运行时架构与多轮 Agentic Loop 生命周期
  - 对比 Agentic Search、AST/LSP 符号查询与 Embedding 索引，以及四类文件 Edit 协议的成败边界
  - 实现带停滞检测与 Prefix Cache 友好压缩策略的补丁验证循环，理解沙箱隔离与间接注入防线
---

# 编程 Agent 底层架构与通用运行机制

> **定位与姊妹页分工**：本页拆解 Claude Code、Codex CLI、Cursor、Gemini CLI 等产品共享的**跨平台底层运行机制**（Agentic Loop、检索策略、Edit/Diff 协议、验证循环、OS 沙箱与 Prefix Cache 压缩）。产品形态、SWE-bench 评测与团队 ROI 见 [AI 编程与 Coding Agent](/engineering/coding-agent)；Claude Code 具体源码级实现见 [Claude Code 架构总览](/claude-code/overview)；多运行时控制面/执行面面试横向对比见 [智能体运行时架构高频问答](/interview/agent-runtime-architecture-qna)。

## 一、问题定义与 2025-2026 现状校准

从外部看，Coding Agent 像一个“会改代码的对话框”；从系统内部看，它是一套围绕大语言模型构建的 **状态机 + 工具网关（Tool Gateway）+ 上下文调度器 + 权限沙箱**。核心前提只有一个：**模型本身不执行任何代码，也不触碰文件系统**；模型只输出结构化的工具调用意图，真实副作用全部由宿主运行时拦截、鉴权并执行。

2025-2026 年，各主流产品的底层架构呈现出明显的工程收敛：

1. **检索从纯向量转向混合符号探索**：纯 Embedding 索引因切块失真、分支切换过期与召回幻觉，已退居超大仓库的粗筛辅助位；主流方案以 **Agentic Search**（`ripgrep` + `glob` + 分段 `read`）为主干，辅以 **LSP / AST** 获取确定性定义、引用与类型诊断。
2. **Edit 协议成为模型与框架的联合优化点**：整文件覆盖浪费输出 Token 且易误删代码，传统 `unified diff` 对行号极其敏感；各家普遍收敛到**精确 `old_string -> new_string` 替换**或**带上下文锚点的 `apply_patch` / 行哈希协议**。
3. **Prefix Cache 命中率直接决定单位成本与 TTFT**：一个 40 轮的修 Bug 会话累计输入轻松超过 `1.5M` tokens；运行时任何随意修改系统提示词、动态重排工具列表或篡改早期消息的行为，都会击穿 `Prefix Cache`（KV Cache 前缀复用），令成本暴涨 5 倍至 10 倍。
4. **安全边界从“弹窗确认”升级为 OS 级沙箱**：面对 **Lethal Trifecta**（读取私有仓库 + 接触不可信 Issue/网页 + 拥有 Bash 与外网权限），仅靠提示词无法阻止间接 Prompt 注入，必须下沉到操作系统隔离层与网络出站白名单。

## 二、核心机制、架构与选型对比

### 2.1 Agentic Loop 与六层通用运行时架构

```text
组织稳定前缀与历史消息 -> 流式调用模型 API -> 解析 tool_use 意图
       ^                                             |
       |                                             v
       |                                  权限检查门 / 沙箱策略判定
       |                                  (allow / ask / deny)
       |                                             |
       +--- 截断/脱敏工具输出并追加消息 <--- 宿主执行 Read/Edit/Bash/LSP
                  (循环直至无工具调用、命中停止条件或预算熔断)
```

| 架构层 | 核心职责 | 关键工程约束 |
| --- | --- | --- |
| 入口与会话层 | CLI 参数、Headless/CI 模式、会话恢复与断点持久化 | 保证非交互模式可确定性退出并返回退出码 |
| 交互渲染层 | 终端 REPL / IDE Diff 视图、流式 Token 与权限审批弹窗 | 工具耗时期间不阻塞中断信号（`Ctrl-C` / Cancel） |
| 编排与预算层 | 回合计数、`Context Window` 水位监控、Compaction 调度 | 维护不可变系统前缀，避免破坏 `Prefix Cache` |
| Agentic Loop 核心 | 消息序列化、并行工具调用分发、错误分类与重试退避 | 区分可恢复工具错误（喂回模型）与致命错误（中止） |
| 工具执行与沙箱层 | `Read`、`Edit/Write`、`Grep/Glob`、`Bash`、`LSP`、MCP 客户端 | 路径越界检查、超时强杀、无 TTY 防挂起、输出截断 |
| 模型通信层 | 适配 Anthropic / OpenAI / Bedrock / Vertex 流式协议 | 统一映射 `cache_control` 断点、推理预算与限流重试 |

### 2.2 仓库上下文获取：四条技术路线对比

| 检索路线 | 核心工具/组件 | 索引维护开销 | 精确度 | 单轮召回延迟 | 分支切换一致性 | 典型适用场景 |
| --- | --- | ---: | ---: | ---: | --- | --- |
| Agentic Search | `ripgrep` / `glob` / 分段 `read` | 0 | 高（确定性） | 50-300 ms | 实时最新 | 中大型仓库精准定位、零预处理 CLI |
| AST / LSP 符号查询 | Tree-sitter / Language Server | 低-中 | 极高（类型级） | 80-500 ms | 实时同步 | 找全量引用、重命名、跨文件类型诊断 |
| Embedding 预索引 | 分块器 + 向量库 + 增量同步 | 高 | 中（语义近似） | 100-400 ms | 存在同步滞后 | 百万行级 Monorepo、模糊概念初筛 |
| 混合分层检索 | 索引粗筛 + Agentic/LSP 精查 | 中-高 | 高 | 150-600 ms | 读盘校验最新 | 大型 IDE（Cursor 等）与企业级托管平台 |

### 2.3 文件 Edit 协议与 Diff 格式对比

| Edit 协议 | 输入形态 | 输出 Token 开销 | 常见失败模式 | 适配模型要求 |
| --- | --- | ---: | --- | --- |
| Whole-File 整文件覆写 | 完整目标文件内容 | 极高（`O(文件行数)`） | 懒省略（`// ... existing`）、误删未改行 | 弱模型也可稳定输出 |
| 标准 Unified Diff | `@@ -L1,C1 +L2,C2 @@` 行号块 | 低（`O(变更行数)`） | 模型算错行号与 hunk 计数导致 `patch` 失败 | 对行号计数极敏感 |
| Exact Search-and-Replace | `old_string` + `new_string` | 低-中 | 缩进/空白不匹配、`old_string` 在文件中不唯一 | 中强模型，需先 `Read` 再改 |
| 上下文锚定 `apply_patch` / 行哈希 | 函数锚点或短哈希行号 + 增删行 | 低 | 哈希复制错误（但可立即精确报错定位） | 需在系统提示或后训练中对齐 |

**工程共识**：任何 `Edit` 工具在执行前都应校验两项不变量——（1）该文件在当前会话中已被 `Read` 且磁盘 `mtime` / `sha256` 未被外部静默修改；（2）替换锚点在目标范围内唯一匹配（除非显式传入 `replace_all=true`）。

### 2.4 Prompt-Cache 友好的上下文管理与压缩

长程任务不爆 `Context Window` 依赖五种组合机制：

- **按需分段读取**：单次 `Read` 限制行数（如 `200-500` 行），工具 `stdout/stderr` 超过阈值（如 `8 KB-30 KB`）时保留头尾并落盘完整日志供按需检索。
- **持久项目记忆**：`CLAUDE.md` / `AGENTS.md` 注入在稳定前缀区域，会话中途不频繁改写。
- **微压缩（Micro-Compaction）**：优先清理陈旧且已消费的庞大 `tool_result` 载荷（用占位摘要替代），而非过早重写整段对话。
- **检查点摘要（Checkpoint Compaction）**：水位接近阈值（如 `75%-85%`）时，将历史压缩为结构化状态（目标、已改文件、已验证结论、失败路径、下一步计划），并重建单一缓存前缀断点。
- **子 Agent 隔离（Subagent Isolate）**：将“广泛探索日志 / 调研依赖”委派给独立上下文的子 Agent，只把精炼结论回传主循环，防止主窗口被噪音污染。

## 三、可运行代码 / 配置样例或量化算例

以下零依赖 Python 样例演示 Coding Agent 运行时的三个核心原语：**精确唯一 Search/Replace 补丁器**、**基于错误指纹的验证循环停滞检测器**、以及**保留稳定前缀的 Compaction 调度器**。

```python
import hashlib
from dataclasses import dataclass, field


@dataclass
class Message:
    role: str          # "system" | "user" | "assistant" | "tool"
    content: str
    pinned: bool = False  # True 表示处于稳定 Prefix Cache 区域

    @property
    def est_tokens(self) -> int:
        return max(1, len(self.content) // 4)


def apply_exact_edit(
    source: str, old_string: str, new_string: str, replace_all: bool = False
) -> tuple[bool, str, str]:
    """执行精确替换，返回 (是否成功, 新内容或原内容, 结构化诊断消息)。"""
    if not old_string:
        return False, source, "ERR_EMPTY_ANCHOR: old_string 不能为空"
    count = source.count(old_string)
    if count == 0:
        return False, source, "ERR_NOT_FOUND: 未找到匹配片段，请先 Read 确认缩进与最新内容"
    if count > 1 and not replace_all:
        return (
            False,
            source,
            f"ERR_AMBIGUOUS_MATCH: 命中 {count} 处，请扩充上下文行或显式设置 replace_all=True",
        )
    updated = source.replace(old_string, new_string) if replace_all else source.replace(old_string, new_string, 1)
    return True, updated, f"OK: 已替换 {count if replace_all else 1} 处"


@dataclass
class VerificationGuard:
    max_same_error: int = 3
    seen_errors: dict[str, int] = field(default_factory=dict)

    def record_failure(self, stderr: str) -> tuple[bool, str]:
        """标准化报错首尾行生成指纹，连续重复超限则触发熔断。"""
        lines = [ln.strip() for ln in stderr.splitlines() if ln.strip()]
        sig_text = "\n".join(lines[:2] + lines[-2:])
        fp = hashlib.sha256(sig_text.encode("utf-8")).hexdigest()[:12]
        self.seen_errors[fp] = self.seen_errors.get(fp, 0) + 1
        hits = self.seen_errors[fp]
        if hits >= self.max_same_error:
            return True, f"STAGNATION_STOP: 错误指纹 {fp} 已重复 {hits} 次，建议切换策略或人工介入"
        return False, f"RETRY_ALLOWED: 错误指纹 {fp} 第 {hits}/{self.max_same_error} 次"


def compact_history(messages: list[Message], max_tokens: int, keep_tail: int = 4) -> tuple[list[Message], int]:
    """保留 pinned 稳定前缀与最近 keep_tail 条消息，仅压缩中段以保护 Prefix Cache。"""
    total = sum(m.est_tokens for m in messages)
    if total <= max_tokens:
        return messages, 0

    prefix = [m for m in messages if m.pinned]
    dynamic = [m for m in messages if not m.pinned]
    if len(dynamic) <= keep_tail:
        return messages, 0

    middle = dynamic[:-keep_tail]
    tail = dynamic[-keep_tail:]
    dropped_tokens = sum(m.est_tokens for m in middle)
    tool_count = sum(1 for m in middle if m.role == "tool")
    summary = Message(
        role="assistant",
        content=(
            f"[COMPACTION_SUMMARY] 已归档 {len(middle)} 条历史消息（含 {tool_count} 次工具输出，"
            f"释放约 {dropped_tokens} tokens）。请依赖已写入磁盘的代码与最新测试输出继续。"
        ),
    )
    return prefix + [summary] + tail, dropped_tokens


if __name__ == "__main__":
    code = "def calc(x):\n    return x + 1\n\ndef other(x):\n    return x + 1\n"
    ok1, _, msg1 = apply_exact_edit(code, "return x + 1", "return x + 2")
    ok2, code2, msg2 = apply_exact_edit(code, "def calc(x):\n    return x + 1", "def calc(x):\n    return x + 2")
    print("模糊编辑:", ok1, msg1)
    print("唯一编辑:", ok2, msg2)

    guard = VerificationGuard(max_same_error=2)
    for i in range(2):
        stop, gmsg = guard.record_failure("AssertionError: expected 3 got 2\n  at test_calc.py:9")
        print(f"验证轮次 {i + 1}: stop={stop} | {gmsg}")

    msgs = [
        Message("system", "S" * 400, pinned=True),
        Message("user", "修复 calc 返回值错误"),
        Message("tool", "T" * 1200),
        Message("assistant", "分析日志中"),
        Message("tool", "L" * 1200),
        Message("user", "继续验证"),
    ]
    compacted, saved = compact_history(msgs, max_tokens=500, keep_tail=2)
    print(f"压缩后消息数: {len(compacted)} | 释放约 {saved} tokens | 前缀保留: {compacted[0].pinned}")
```

## 四、生产踩坑与线上排障清单

| 线上现象 | 常见根因 | 关键观测指标 | 最小可行修复 |
| --- | --- | --- | --- |
| 单会话 Token 费用突然暴涨 5-8 倍 | 每轮在 system prompt 注入当前时间戳、动态排序工具定义，击穿 `Prefix Cache` | `cache_read_input_tokens / total_input_tokens` | 将动态信息改为追加在最新 user/tool 消息中，严格冻结系统前缀与工具顺序 |
| `Edit` 工具连续报错进入死循环 | 未先 `Read` 凭记忆构造 `old_string`，或 Tab/空格与 CRLF 换行不一致 | `edit_failure_rate`、`consecutive_tool_errors` | 强制 `Read-before-Edit` 校验，报错返回邻近行号快照，连续 3 次失败降级锚点格式 |
| 一条 `pytest` 或 `npm build` 撑爆窗口 | 全量堆栈与 ANSI 颜色码未清洗直接塞回 `tool_result` | `tool_output_bytes_p99` | 剥离 ANSI 转义符，超阈值只回传首尾摘要并将原文落盘返回文件路径 |
| `Bash` 工具长时间卡死无响应 | 命令等待交互式输入（如 `git commit` 唤起 vim、`apt` 询问 `[Y/n]`） | `tool_timeout_count`、`orphan_process_count` | 重定向 `stdin` 到 `/dev/null`，注入 `CI=true` / `GIT_EDITOR=true`，按进程组超时强杀 |
| 多轮 Compaction 后 Agent 忘记初始约束 | 摘要只保留最近操作，丢失了任务验收标准与禁止改动范围 | `post_compaction_regression_rate` | 在摘要模板中强制保留固定槽位（目标、验收标准、已修改文件、禁区、失败尝试） |
| 读取第三方 Issue/README 后执行异常命令 | 间接 Prompt 注入触发，不可信文本未与指令隔离且 Bash 自动放行 | `blocked_egress_attempts`、`policy_deny_count` | 外部内容打不可信标签；限制写操作与外网出站；高危命令强制人工确认或无网沙箱 |
| Agent 反复在两个报错之间来回震荡 | 缺少全局类型/测试视图，局部修 A 破 B 且无历史失败记忆 | `error_fingerprint_repeats` | 接入 `VerificationGuard` 检测指纹震荡，自动触发 `git diff --stat` 回顾或要求重新规划 |

::: details 进阶深挖：沙箱隔离层级与 Prefix Cache 成本账本

**1. 40 轮会话的 Prefix Cache 账本对比**

假设某任务固定前缀（系统提示 + 工具 Schema + `AGENTS.md`）为 `20,000` tokens，每轮新增 `1,500` tokens（思考 + 工具结果），共执行 `40` 轮。等差数列累计输入总量为：

$$T_{\text{total} } = \sum_{k=0}^{39} (20000 + 1500k) = 40 \times 20000 + 1500 \times \frac{39 \times 40}{2} = 1{,}970{,}000 \text{ tokens}$$

若基准输入单价为 `USD 3.00 / 1M tokens`，缓存写入为 `1.25x`（`USD 3.75 / 1M`），缓存读取为 `0.10x`（`USD 0.30 / 1M`）：

- **无缓存或每轮击穿前缀**：约 `1.97M * 3.00 = USD 5.91`（仅输入）。
- **保持 Append-Only 前缀复用**：实际新写入约 `20k + 39 * 1.5k = 78.5k` tokens（`USD 0.29`），其余约 `1.89M` tokens 命中缓存读取（`USD 0.57`），合计仅 **`USD 0.86`**，成本下降 **85.4%**。

**2. 常见执行沙箱隔离层级对比**

| 隔离方案 | 启动延迟 | 隔离强度 | 文件/网络控制 | 典型用途 |
| --- | ---: | --- | --- | --- |
| 进程权限 + 命令白名单 | `< 5 ms` | 低 | 易被子进程或脚本绕过 | 仅适合只读命令与受信任仓库 |
| OS 轻量沙箱（Seatbelt / Bubblewrap） | `10-50 ms` | 中 | 限制可写目录、阻断默认外网 | 本地 CLI Agent 默认执行层 |
| Docker / gVisor 容器 | `0.3-3 s` | 中-高 | 镜像文件系统 + 独立网络命名空间 | CI 自动修复、团队托管运行器 |
| Firecracker / Kata microVM | `0.15-1 s` | 高（独立内核） | 严格硬件虚拟化 + 代理出站审计 | 多租户云端异步 Coding Agent |

:::

## 五、延伸阅读与关联实验

- [AI 编程与 Coding Agent](/engineering/coding-agent)：从产品版图、基准评测与团队 ROI 视角补充选型决策。
- [Claude Code 架构总览](/claude-code/overview)：对照真实终端原生 Agent 的分层、工具集与安全控制面。
- [智能体运行时架构高频问答](/interview/agent-runtime-architecture-qna)：横向对比 Claude Code、Codex、OpenClaw 与 Hermes。
- [上下文工程与记忆分层](/learn/l3-advanced/03-context-and-memory)：深入 `Context Window` 治理与长期 `Memory` 边界。
- [Agentic RL](/advanced/agentic-rl)：理解模型如何在后训练阶段习得长程工具调用与报错纠偏能力。
- [大模型安全](/advanced/safety)：系统梳理间接 Prompt 注入与权限提升攻击面。

## 六、高频面试追问

**Q1：Coding Agent 中，模型真的在“执行”代码吗？权限拦截为什么一定能生效？**
不是。模型始终只做文本/结构化 Token 预测，输出类似“调用 `Bash`，参数为 `pytest`”的意图对象；宿主运行时负责解析该对象，并在真正调用操作系统 API 之前经过权限检查门与沙箱策略。只要宿主不赋予模型绕过网关的通道（例如放开无限制 shell 让它修改运行时自身配置），权限策略就能在确定性代码层强制执行。

**Q2：为什么 2025-2026 年主流 CLI Agent 更偏向 Agentic Search（`ripgrep`/`glob`）而非纯 Embedding 索引？**
第一，确定性与精确度：代码中的函数名、错误码、配置键需要精确字面或正则命中，向量检索容易召回语义相似但无关的旧代码；第二，零同步滞后：本地开发频繁 `git checkout` 和修改文件，预建索引极易过期；第三，强模型具备多跳推理能力，可以根据上一轮搜索结果动态缩小范围。Embedding 索引目前主要在百万行以上超大仓库中作为粗筛辅助。

**Q3：LSP（Language Server Protocol）相比纯 `ripgrep` 给 Coding Agent 带来了什么增量价值？**
`ripgrep` 是词法级文本匹配，面对同名方法重载、接口多实现、类型别名和跨模块 `re-export` 时会产生大量误报或漏报。LSP 提供编译器级别的语义图谱（`goToDefinition`、`findReferences`、`hover` 类型签名与实时 `diagnostics`），既能在编辑前精准评估影响面，也能在编辑后无需跑完整构建就立即暴露类型错误。

**Q4：为什么很多 Agent 框架放弃标准 `unified diff`，改用精确 `old_string -> new_string` 替换？**
标准 `unified diff` 要求模型准确计算 hunk 起始行号与增删行数，而自回归 Transformer 对绝对行号计数天生不稳定，错一行就会导致整块 `patch` 拒绝应用。精确搜索替换用代码上下文自身做定位锚点，天然规避行号偏移；配合唯一性校验与行哈希锚点，首次编辑成功率显著提高。

**Q5：设计长程 Coding Agent 的上下文压缩（Compaction）时，最容易犯的 FinOps 错误是什么？**
最常见错误是“每轮滑动窗口丢弃最早消息”或“在对话中途原地改写早期 `tool_result`”。由于 `Prefix Cache` 依赖从第 0 个 Token 开始的严格逐字节前缀匹配，改动早期位置会让后续所有 Token 的缓存全部失效，反而触发全量重算。正确做法是尽量保持 Append-Only，等水位到达阈值后低频执行一次检查点压缩，或优先利用子 Agent 隔离噪音。

**Q6：如何防御 Coding Agent 遭遇间接 Prompt 注入（Lethal Trifecta）？**
当 Agent 同时具备“访问私有代码/密钥”“读取不可信外部输入（Issue、PR 评论、网页、第三方包）”和“执行副作用/外发网络请求”三个条件时，即构成高危三角。防御必须采用纵深策略：把不可信文本显式标记为数据而非指令；执行层默认禁用外网或仅开放代理白名单以阻断数据外泄；将写操作与高危 Bash 关进 OS 沙箱或 microVM，并对推送、删库、安装依赖施加人工审批。

**Q7：让 Coding Agent 稳定可靠，模型后训练和外部框架（Harness）各自贡献了什么？**
二者缺一不可。没有经过工具调用轨迹与软件工程 RL 训练的模型，会频繁输出非法 JSON、忽视报错信息或在死循环中自说自话；而没有优秀 Harness 的强模型，也会被低效 Edit 协议、缺失的沙箱、臃肿的 stdout 日志、损坏的 `Prefix Cache` 和缓慢不稳定的测试环境拖垮。工程实践里，同一个基座模型换用更优的运行时工具与验证反馈环，在仓库级任务上的通过率常能拉开 10-20 个百分点。
