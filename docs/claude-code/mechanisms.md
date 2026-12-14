---
title: "Claude Code 核心机制：Agentic Loop、分层压缩与权限模型"
stageId: l3-advanced
trackRole: deep-dive
order: 183
difficulty: 进阶
readingTime: 25 分钟
updated: "2026-12"
prerequisites:
  - text: Claude Code 代码架构
    link: /claude-code/architecture
  - text: 上下文工程专题
    link: /agent/context-engineering
  - text: 提示注入与越狱攻防
    link: /prompt/prompt-injection
outcomes:
  - 能够完整追踪 Agentic Loop 单回合与多回合的状态流转、错误回喂与停止条件
  - 能够拆解三层上下文压缩（外部记忆 / MicroCompact / 自动摘要 Compaction）及有损保真策略
  - 能够基于有效上下文预算公式计算安全触发压缩的水位线与输出预留空间
  - 能够设计多层规则优先级的 Allow / Ask / Deny 权限裁决器与 Plan Mode 切换逻辑
---

# Claude Code 核心机制

::: tip 对应主线章节
从通用 Agent 工程视角深入理解上下文预算与长程运行治理，请见 **[L3-03 上下文工程与记忆系统](/learn/l3-advanced/03-context-and-memory)** 与 **[L3-06 多 Agent 与编程 Harness](/learn/l3-advanced/06-multi-agent-coding-harness)**。
:::

> **定位与姊妹页分工**：本页剖析 **Claude Code 四大核心运行时机制**——Agentic Loop、分层上下文压缩（Compaction）、Token 预算与前缀缓存、多层权限模型与 Plan Mode。静态代码分层见 [代码架构](/claude-code/architecture)；工具详情见 [工具系统](/claude-code/tools)；四大扩展（Hooks / MCP / Skills / 命令）见 [扩展机制](/claude-code/extensibility)；跨产品运行时问答见 [智能体运行时架构高频问答](/interview/agent-runtime-architecture-qna)。

## 一、2025-2026 现状校准：为什么 200K 窗口能干完 2M Token 的活

一个真实的跨模块重构任务，往往累计读取 40 个文件、执行 25 次测试与 `grep`，原始累计 Token 轻松突破 **1M–2M**——远超常见 **200K**（乃至更大）上下文窗口的“高质量注意力区间”。

2025–2026 年的工程实践已经证明：**单靠把窗口盲目拉到 1M 并把全库硬塞进去，既昂贵又会触发 Context Rot（有效召回与指令遵循退化）**。Claude Code 能够长程稳定续航，靠的是四项机制协同：
1. **按需拉取（Agentic Search）**：启动时不预载代码库，用 `Glob`/`Grep` + 分段 `Read` 现查现看；
2. **分层压缩（Tiered Compaction）**：越便宜、越无损的压缩越早触发，全量 LLM 摘要留到高水位线；
3. **前缀缓存守护（Prompt Caching）**：把静态 System Prompt、工具定义与 `CLAUDE.md` 锚定在前缀，单次长会话可节省 60%–85% 输入费用；
4. **确定性权限与只读规划（Plan Mode）**：把不可逆副作用锁在权限策略与人工审批闸门之后。

## 二、Agentic Loop 运行时状态机

```text
用户输入 UserTurn
   │
   ▼
[1. 预算检查] ──(usage >= auto_compact_threshold)──▶ [触发 Compaction 摘要]
   │                                                          │
   ▼ ◀────────────────────────────────────────────────────────┘
[2. 组装上下文] (静态: Tools + System + CLAUDE.md [Cached] | 动态: History + Current)
   │
   ▼
[3. 流式推理 API] ──▶ stop_reason?
                        ├─ "end_turn"    ──▶ 输出最终文本回复，回合结束
                        ├─ "max_tokens"  ──▶ 触发续写 / 提示拆分输出
                        └─ "tool_use"    ──▶ [4. PreHook -> 权限裁决 -> 执行(读并行/写串行) -> PostHook]
                                                    │
                                                    ▼
                                             [5. 截断大输出 -> 回喂 tool_result] ──▶ 回到 [1]
```

**错误即信息（Error-as-Observation）**：当 `Edit` 报 `old_string not unique`、`Bash` 退出码非 0、或参数 Schema 校验失败时，Loop **不会直接崩溃退出**，而是把带 `is_error: true` 的精确诊断文本回喂给模型，让模型在下一拍自主修正。但同时必须配**连续失败/同报错指纹计数**，防止模型陷入无休止的自我重试死循环。

## 三、分层上下文压缩（Compaction）与 Token 预算

### 3.1 Token 预算公式

设模型硬上下文上限为 $W_{\max}$（例如 `200,000` tokens），安全输出预留为 $R_{\text{out}}$（例如 `16,000–32,000` tokens，若开启 Extended Thinking 需覆盖 thinking budget），压缩缓冲区为 $B_{\text{buf}}$（例如 `13,000–20,000` tokens，用于执行摘要生成本身）：

$$T_{\text{available}} = W_{\max} - R_{\text{out}} - B_{\text{buf}}$$

当实测上轮 `input_tokens + cache_read_tokens + output_tokens` 加上本轮新增工具结果超过 $T_{\text{available}}$（常见约占 $W_{\max}$ 的 **75%–85%**）时，自动触发压缩。

### 3.2 四级压缩梯度（由轻到重）

| 压缩层级 | 触发时机 | 是否调 LLM | 信息损失 | 对前缀缓存的影响 | 典型操作 |
| --- | --- | --- | --- | --- | --- |
| **L0 工具输出截断** | 每次工具返回时 | 否 | 低（原文件可再读） | **无破坏** | 超长 `stdout` / 文件只留头尾与行数提示，或落盘给文件路径 |
| **L1 局部微压缩 (MicroCompact)** | 历史累积若干轮后 | 否 | 极低 | 需注意**仅清理旧块后重锚缓存** | 将 N 轮前已过时的巨型 `Read`/`Grep`/`Bash` 返回体替换为轻量占位摘要 |
| **L2 全量自动摘要 (Auto-Compact)** | 逼近 $T_{\text{available}}$ 水位线 | **是** | 中（有损） | 重建历史前缀（静态 System 仍命中） | 生成结构化续跑摘要，替换压缩边界前的原始对话，保留最近少量原文 |
| **L3 外部持久记忆 (Out-of-Context)** | 跨任务/跨会话 | 可选 | **最低（显式可控）** | 稳定静态块可缓存 | 写入 `CLAUDE.md`、`MEMORY.md` 索引或任务笔记文件，按需重读 |

> **高质量 Compaction 摘要必须保留的 6 个结构化槽位**：1）用户的原始目标与成功标准；2）已修改文件的精确路径与核心改动；3）关键技术决策及**被否决方案的原因**（防止压缩后重新踩坑）；4）最近一次测试/构建命令及完整错误片段；5）尚未完成的待办项与下一步动作；6）已确认的硬约束与禁区。压缩后通常还会**自动重新挂载最近活跃的 `CLAUDE.md` 与少量关键文件**。

## 四、分层记忆注入顺序与 Prompt Caching 协同

`CLAUDE.md` 与配置按作用域由宽到窄叠加合并（越贴近当前工作目录越具体）：

```text
1. 企业托管策略层 (/etc/... 或托管路径)     [最高安全约束，不可被下层覆盖]
2. 用户全局层     (~/.claude/CLAUDE.md)     [个人偏好、通用工具习惯]
3. 项目根目录层   (<repo>/CLAUDE.md)        [团队共享，随 Git 提交]
4. 项目本地私有层 (<repo>/CLAUDE.local.md)  [个人本地环境/端口，.gitignore 忽略]
5. 子目录按需层   (<repo>/pkg/a/CLAUDE.md)  [仅在 Agent 读改该子目录文件时懒加载注入]
```

注意：**子目录 `CLAUDE.md` 懒加载**既避免 Monorepo 启动时把 30 个无关子包规约塞进上下文，又不破坏顶层静态前缀缓存。

## 五、多层权限模型、Plan Mode 与可运行裁决器

安全权限采用 **Allow / Ask / Deny 三态裁决**，并遵循严格的**安全优先（Deny 永远胜过 Allow）**与**企业托管策略不可绕过**原则：

```text
规则优先级（高 -> 低）:
  Enterprise Managed Deny > Local/Project/User Deny > Enterprise Allow > CLI Session Allow > Local/Project/User Allow > Default Mode
```

### 常见运行权限模式对比

| 权限模式 | 只读工具 (Read/Grep) | 文件编辑 (Edit/Write) | Shell 命令 (Bash) | 典型适用场景 |
| --- | --- | --- | --- | --- |
| **Default** | Allow | Ask | 仅白名单只读 Allow，其余 Ask | 日常交互式开发默认基线 |
| **Plan Mode** | Allow | **Deny（仅限计划文件）** | 仅安全只读 | 复杂重构/陌生仓库“先看后做” |
| **Accept Edits** | Allow | Allow（限工作区内） | 仍需按规则 Ask / Allow | 方案已批准、聚焦高频改代码 |
| **Auto / Classifier** | Allow | 风险分类器评估 | 低风险自动放行、高风险拦截/Ask | 熟手长任务减少审批疲劳 |
| **Bypass (极高危)** | Allow | Allow | Allow | **仅限断网一次性隔离沙箱/容器** |

### 最小可运行权限裁决器（含通配符匹配与 Deny 优先）

```python
from dataclasses import dataclass
from fnmatch import fnmatch

@dataclass(frozen=True)
class PermRule:
    effect: str      # "deny" | "ask" | "allow"
    tool: str        # e.g. "Bash", "Edit", "Read"
    pattern: str     # e.g. "git push*", "**/.env*", "*"
    scope: str       # "managed" | "cli" | "local" | "project" | "user"

def evaluate_permission(
    tool: str,
    target: str,
    rules: list[PermRule],
    plan_mode: bool = False,
    is_read_only: bool = False,
) -> tuple[str, str]:
    """三态权限裁决：Deny 永远优先于 Ask / Allow，Plan Mode 强制阻断写操作。"""
    matched = [r for r in rules if r.tool == tool and fnmatch(target, r.pattern)]

    # 1. 任何层级的 Deny 规则直接一票否决
    for r in matched:
        if r.effect == "deny":
            return "deny", f"Matched deny rule ({r.scope}: {r.tool}:{r.pattern})"

    # 2. Plan Mode 下禁止一切非只读副作用
    if plan_mode and not is_read_only:
        return "deny", "Plan Mode active: mutating tools are blocked until approval"

    # 3. Ask 优先于 Allow（确保显式敏感动作不会被宽泛 Allow 吞掉）
    for r in matched:
        if r.effect == "ask":
            return "ask", f"Matched ask rule ({r.scope}: {r.tool}:{r.pattern})"

    # 4. 命中 Allow 则放行
    for r in matched:
        if r.effect == "allow":
            return "allow", f"Matched allow rule ({r.scope}: {r.tool}:{r.pattern})"

    # 5. 默认兜底：只读放行，其余人工确认
    return ("allow", "Default read-only allow") if is_read_only else ("ask", "Default ask")

sample_rules = [
    PermRule("allow", "Bash", "git *", "project"),
    PermRule("deny", "Bash", "git push --force*", "managed"),
    PermRule("ask", "Bash", "git push*", "project"),
    PermRule("deny", "Read", "**/.env*", "project"),
]
print(evaluate_permission("Bash", "git status", sample_rules))
print(evaluate_permission("Bash", "git push origin main", sample_rules))
print(evaluate_permission("Bash", "git push --force origin main", sample_rules))
```

## 六、常见踩坑与排障表

| 现象 | 常见根因 | 修复方案 |
| --- | --- | --- |
| **自动压缩后，Agent 忘了 20 轮前口头交代的规范** | 口头指令仅存在对话历史里，被有损 Compaction 摘要压掉了 | 持久化硬约束写入 `CLAUDE.md`，必须 100% 执行的规则挂到 `PreToolUse` Hook |
| **压缩后 Agent 反复重做刚失败过的方案** | 摘要只写了“当前要做什么”，没保留“已试过且失败的路径与报错” | 自定义压缩提示（`/compact 保留 XXX 报错与已否决方案`）或把进度记到任务文件 |
| **长会话每轮都触发全量重新 Prefill，账单暴涨** | 频繁手工编辑动态前缀、TTL 过期（如空闲超 5 分钟）、或每次过早修改早期消息 | 稳定前缀；集中时段推进任务；避免每轮修改历史消息正文 |
| **配了 `Bash(git *)` Allow，结果把 `git push --force` 也放行了** | 宽泛前缀白名单缺少配套 `deny`/`ask` 规则 | 始终坚持 **`deny > ask > allow`**，且对复合命令（`git status && rm -rf /`）做 AST 拆分校验 |
| **开启 Extended Thinking 后更早触发上下文溢出** | 忽略了 thinking budget 占用输出预留与同轮工具调用上下文 | 在预算公式中显式扣减 `thinking_budget`，并在跨用户回合时剥离过期 thinking 块 |

## 七、延伸阅读

- [Claude Code 工具系统详解](/claude-code/tools)：Bash AST 拆分与文件去重缓存
- [Claude Code 扩展机制](/claude-code/extensibility)：Hooks / MCP / Skills 协同
- [Claude Code 子 Agent 与多 Agent](/claude-code/subagents)：用上下文隔离减少压缩频率
- [上下文工程专题](/agent/context-engineering)：Write / Select / Compress / Isolate 通用理论
- [上下文预算与记忆治理手册](/interview/context-engineering-budget-memory-playbook)：企业级预算账本设计

## 八、高频面试追问

**Q1：上下文压缩（Compaction）和直接丢弃最早的 N 条消息（Sliding Window）有什么区别？**
简单滑动窗口会直接把最初的用户需求、早期读取的架构约束和关键修改记录一刀切丢掉，Agent 立刻“失忆”并偏离目标；Compaction 先用结构化摘要把“目标、决策、已改文件、失败教训、待办”提炼成几千 Token 的高密度状态节点，再释放十几万 Token 的原始中间日志，既保连续性又腾出工作内存。

**Q2：为什么说 `MicroCompact`（清理旧工具输出）比频繁触发全量 LLM 摘要更划算？**
编程 Agent 对话中 **70%–85% 的 Token 来自历史 `Read`、`Grep` 和测试日志**，而模型自己的推理与最终决策其实很短。30 轮前读过的一次 800 行文件旧内容往往已被后续修改覆盖，不调 LLM 直接替换为轻量占位指针（保留文件路径以便需要时重读），既零摘要 API 成本、零摘要幻觉，又显著延后了有损全量压缩的到来。

**Q3：权限系统里为什么必须让 `Deny` 和 `Ask` 优先于 `Allow`，而不是“谁更具体谁赢”？**
“按规则顺序或字符串长度匹配”极易在多人协作合并配置时引入隐蔽绕过（例如项目级写了更长的 `allow` 覆盖了企业级安全 `deny`）。采用单调的 **`Deny > Ask > Allow`** 格结构（Lattice）能保证安全边界只收紧不放松，审计人员只需核对 `deny` 集合就能给出确定性的安全保证。

**Q4：单靠字符串前缀 `fnmatch("git *", cmd)` 拦截 Bash 命令有什么致命漏洞？**
至少四种绕过：1）命令拼接 `git status && rm -rf /` 或管道 `;` / `|`；2）命令替换 `` git commit -m "$(cat ~/.ssh/id_rsa)" ``；3）环境变量或别名劫持；4）子命令危险参数（如 `git diff --no-index /etc/passwd` 或 `git -c core.sshCommand=...`）。因此生产级 Bash 工具必须做 **AST 语法树解析拆分** + **OS 级沙箱（Seatbelt / Bubblewrap / 容器）** 兜底。

**Q5：什么时候应该手动触发 `/compact` 或直接 `/clear` 新开会话，而不是等自动压缩？**
当**同一大任务进入下一个清晰阶段**（例如“需求调研已完成，准备开始编码”）时，适合带定向指令手动 `/compact`（把调研噪声压成精炼结论）；当**切换到完全无关的新任务**时，直接 `/clear` 新开会话——旧任务残留的摘要对新任务百害无一利，只会浪费 Token 并引入干扰。
