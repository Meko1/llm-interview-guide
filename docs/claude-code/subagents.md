---
title: "Claude Code 子 Agent 与多 Agent 编排：上下文隔离与 Worktree 并发"
stageId: l3-advanced
trackRole: deep-dive
order: 185
difficulty: 进阶
readingTime: 23 分钟
updated: "2026-12"
prerequisites:
  - text: Claude Code 核心机制
    link: /claude-code/mechanisms
  - text: 多 Agent 与进阶范式
    link: /agent/multi-agent
  - text: 上下文工程专题
    link: /agent/context-engineering
outcomes:
  - 能够解释子 Agent 的两大核心动机（上下文隔离优先于并行加速）及其 Token 成本权衡
  - 能够设计子 Agent 派生契约（任务目标、只读/写工具过滤、预算上限、结构化回传格式与防递归）
  - 能够区分 Subagent 树状派发与 Coordinator / Agent Teams（Mailbox + 共享任务板）的适用边界
  - 能够使用 Git worktree 为多个并行写代码 Agent 隔离工作区并设计低冲突合并流程
---

# Claude Code 子 Agent 与多 Agent 编排

::: tip 对应主线章节
从通用多 Agent 拓扑与编程 Harness 全局视角系统学习，请见 **[L3-06 多 Agent 与编程 Harness](/learn/l3-advanced/06-multi-agent-coding-harness)**。
:::

> **定位与姊妹页分工**：本页聚焦 **Claude Code 中的子 Agent（Subagent）上下文隔离、工具过滤、Coordinator / Agent Teams 协作模式与 Git worktree 并行工作区**。通用多 Agent 拓扑与错误放大理论见 [多 Agent 与进阶范式](/agent/multi-agent)；企业级控制面系统设计问答见 [智能体运行时架构高频问答](/interview/agent-runtime-architecture-qna)；多 Agent 工作区锁与合并冲突排障见 [多 Agent 工作区并发控制手册](/interview/multi-agent-workspace-concurrency-playbook)。

## 一、2025-2026 现状校准：隔离价值常大于并行价值

2024 年社区一度热衷于为简单任务硬凑“产品经理 + 架构师 + 程序员 + 测试 + 运维”五个角色 Agent 聊天，结果 Token 消耗翻 5–15 倍、信息在多次转述中严重失真。2025–2026 年的编程 Agent 实战已经回归务实——**绝大多数场景下，子 Agent 的第一价值不是“模拟人类开会”，而是上下文隔离（Context Isolation）**。

单 Agent 处理大仓库时的两个硬瓶颈：
1. **探索噪声污染主窗口**：排查一个 bug 往往需要 `Grep` 10 次、读 15 个无关文件（消耗 60K–100K tokens），真正有用的结论只有 300 字。若全在主窗口做，主线立刻变慢、变贵且更容易遗忘原始目标。
2. **独立子任务被迫串行**：同时为 3 个互不依赖的微服务补单测、或并行调研前端/后端/数据库三处实现时，单线程耗时线性叠加。

```text
主 Agent (主窗口始终保持精简、高信噪比)
  ├─ Subagent A (只读探索型: Explore / 低价快模型)
  │    独立上下文: 读 14 个 auth 文件 (65K tokens) ──▶ 回传 400 tokens 结构化结论
  ├─ Subagent B (只读探索型: Explore / 低价快模型)
  │    独立上下文: 读 11 个 billing 文件 (52K tokens) ──▶ 回传 350 tokens 结构化结论
  └─ 主 Agent 仅消费 ~750 tokens 摘要 + 少量关键行号，精准执行 Edit 与验证
```

## 二、Subagent 派生的五大契约设计

一个生产级子 Agent 派生调用本质是**“带独立内存空间、受限权限与配额的子进程 `spawn`”**，常见 5 项核心约束：

| 契约维度 | 设计要点 | 反模式（极易出故障） |
| --- | --- | --- |
| **1. 任务自包含（Self-Contained Brief）** | 子 Agent **看不到主对话历史**（默认从零启动），Prompt 必须写清目标、范围路径、约束与期望输出格式 | 只写“帮我查一下刚才说的那个报错”（子 Agent 完全不知道“刚才”是什么） |
| **2. 工具白名单过滤** | 按职责裁剪工具：调研/审查子 Agent 仅给 `Read/Grep/Glob`（只读），禁止 `Edit/Bash` | 给所有子 Agent 继承全部高危写与外发权限 |
| **3. 异构模型分层路由** | 简单检索/摘要子 Agent 路由到**快且便宜的小模型（如 Haiku/Flash）**；核心修改与架构决策留给旗舰模型 | 10 个文件 grep 摘要全用最贵高思考模型跑，账单暴涨 |
| **4. 预算与递归深度锁** | 限制 `max_turns`、`timeout`；**默认禁止子 Agent 无限嵌套再派生子 Agent**（或设最大深度） | 允许子 Agent 递归 spawn 引发指数级“Agent 叉炸弹（Fork Bomb）” |
| **5. 结构化精简回传** | 要求只回传结论、精确 `file:line` 锚点、已验证命令输出与未决风险 | 把读过的 3 个完整文件全文粘贴回传，彻底白费隔离 |

### 自定义 Subagent 定义示例（`.claude/agents/security-reviewer.md`）

```markdown
---
name: security-reviewer
description: 审查指定 Git diff 或模块中的鉴权漏洞、SQL 注入、硬编码密钥与 SSRF 风险（只读）。
tools: Read, Grep, Glob, Bash
disallowedTools: Edit, Write
model: sonnet
maxTurns: 12
---

你是只读安全代码审查员，严禁修改任何文件或执行写操作命令。

审查步骤：
1. 优先用 `Grep` / `Read` 定位输入入口、鉴权中间件、数据库查询与外部 HTTP 调用。
2. 对每条疑似漏洞必须给出精确 `file:line`、可复现触发路径、风险等级（High/Medium/Low）与最小修复建议。
3. 未经读码证实的猜测不得报为 High；若无明显漏洞直接说明“未发现高危项”并列出已核查范围。
```

## 三、Subagent vs Coordinator vs Agent Teams（Swarm）对比

| 协作形态 | 通信拓扑 | 上下文共享 | 文件系统隔离 | 适用场景 | 典型 Token 开销倍数 |
| --- | --- | --- | --- | --- | ---: |
| **单 Agent** | 单循环 | 全共享 | 单工作区 | 线性任务、强耦合跨文件修改 | 1.0x |
| **Subagents（树状派发）** | 仅 **父 -> 子 -> 父** | 各自隔离，仅传摘要 | 只读可共享；写操作需分片 | 代码库调研、独立评审、单点测试修复 | 1.5x–3.5x |
| **Coordinator-Workers** | 中心调度拆解 + 多 Worker | 各自隔离 | **按模块/文件严格划分所有权** | 批量迁移（如 10 个模块补测试/改文档） | 2.5x–6.0x |
| **Agent Teams / Swarm** | **共享任务板 + Mailbox 点对点消息** | 各自隔离，可对等辩论/质疑 | **每 Worker 独立 Git worktree** | 复杂多视角排障、竞争假设验证、跨前后端协同 | 4.0x–15.0x |

> **关键权衡**：多 Agent 往往能通过**并行显著缩短端到端墙钟时间（Wall-Clock Time）**，但**总 Token 消耗通常是上升而非下降**（每个新开的 Agent 都要重新支付一笔 System Prompt + 工具定义 + 必要背景读码的启动开销）。如果前缀缓存命中良好，这部分固定开销会大幅摊薄。

## 四、Git Worktree 隔离：多写手真并行的底线

当 2 个以上 Agent 同时修改同一个仓库时，如果共享同一个工作目录，会出现**文件互相覆盖、`git index.lock` 竞争失败、测试跑在另一半未改完的脏状态上**。标准解法是把“上下文隔离”下沉到文件系统层——**Git worktree**（共享同一个 `.git` 对象库，零完整克隆磁盘浪费，但每个 Worker 拥有独立目录与独立分支）：

```bash
# 1. 主协调者为两个并行子任务创建独立 worktree（基于最新 main）
git worktree add ../wt-auth-tests -b agent/auth-tests main
git worktree add ../wt-billing-fix -b agent/billing-fix main

# 2. Worker A 在 ../wt-auth-tests 运行并独立执行单测
#    Worker B 在 ../wt-billing-fix 运行并独立执行单测（互不踩踏）

# 3. 验证通过后，由主协调者顺序合回集成分支并跑全量回归
git checkout main
git merge --no-ff agent/auth-tests
git merge --no-ff agent/billing-fix
npm test

# 4. 清理临时 worktree 与已合并分支
git worktree remove ../wt-auth-tests
git worktree remove ../wt-billing-fix
git branch -d agent/auth-tests agent/billing-fix
```

### 降低合并冲突的三条硬规则

1. **按不相交文件所有权（Disjoint File Ownership）切片**：派发前显式约定 Worker A 只改 `src/auth/**`、Worker B 只改 `src/billing/**`，禁止两个 Worker 同时改同一个共享入口文件（如 `routes.ts`、`package.json`、`lockfile`）。
2. **先定共享契约再并行**：如果前后端 Worker 依赖同一个 API Schema，先由主 Agent 锁定并提交接口类型定义，再并行派生两个实现 Worker。
3. **验证在 merge 后必须重跑**：Worker A 和 Worker B 各自在独立 worktree 里绿灯，**不代表合并后绿灯**（语义冲突不会触发 Git 文本冲突，例如一方改了函数默认值语义）。合并后必须运行一次集成测试。

## 五、常见踩坑与排障表

| 现象 | 常见根因 | 排查方式 | 修复方案 |
| --- | --- | --- | --- |
| **子 Agent 返回结论缺失关键细节或编造行号** | 摘要过度压缩，或回传契约未要求附带 verbatim 证据与 `file:line` | 主 Agent 抽查子 Agent 报告的 2 个关键文件路径 | 在任务 Brief 中要求**显式回传 `file:line` 与关键签名**；修改前主 Agent 仍 `Read` 目标片段 |
| **两个并行写 Agent 触发海量 Git 冲突** | 任务按“抽象功能”而非“文件边界”切分，双方都改了公共工具与配置 | `git diff --name-only` 检查重叠文件列表 | 严格声明可写路径白名单；公共注册文件留给主 Agent 收口统一修改 |
| **开了 5 个并行子 Agent，总耗时没快反而撞 API 429 限流** | 并发 burst 击穿组织 TPM / RPM 配额，全部退避重试 | 统计各子 Agent 429 重试等待占比 | 限制并发槽位（常见 `concurrency = 2–4`），探索型子 Agent 分流到独立配额轻量模型 |
| **worktree 里跑构建/测试失败报“缺少依赖”** | `node_modules` / `.venv` 未被 Git 追踪，新建 worktree 是干净目录 | 检查 worktree 根目录依赖状态 | 用轻量脚本初始化依赖（`pnpm` 硬链接存储 / 共享只读 `.venv` / `npm ci --offline`） |
| **简单 3 步小任务开了多 Agent 反而更慢更贵** | 过度编排：派生启动与摘要汇总开销超过任务本身 | 对比单 Agent vs 多 Agent 的 Token 账单与端到端耗时 | 默认**单 Agent 起步**；仅在上下文探索极重或存在 >= 2 个独立耗时切片时启用子 Agent |

::: details 决策速查：什么时候该派生 Subagent？
- **强烈推荐**：陌生大模块调研（读 > 5 个文件）、独立代码/安全审查（防“自己审自己”的确认偏置）、跑冗长日志排障、3 个以上互不重叠文件的批量改造。
- **不要派生**：只改 1–2 个已知文件、上下游强依赖需要共享全部中间推理细节、或者任务 2 分钟内单 Agent 就能闭环。
- **黄金经验**：**“独立写手 + 独立审查者”**是最划算的 双 Agent 组合——审查子 Agent 看不到写手的辩解过程，只看原始需求和最终 `git diff + 测试结果`，能显著捕捉写手盲区。
:::

## 六、延伸阅读

- [多 Agent 与进阶范式](/agent/multi-agent)：通用拓扑、交接协议与错误放大分析
- [多 Agent 工作区并发控制手册](/interview/multi-agent-workspace-concurrency-playbook)：锁、冲突仲裁与企业级并发治理
- [智能体运行时架构高频问答](/interview/agent-runtime-architecture-qna)：多运行时子 Agent 与控制面对比
- [Claude Code 扩展机制](/claude-code/extensibility)：自定义 Agent、Hooks 与 Skills 协同
- [工作流 vs Agent](/agent/workflow)：Orchestrator-Workers 通用模式详解

## 七、高频面试追问

**Q1：用子 Agent 是更省 Token 还是更费 Token？**
要区分**“主窗口上下文占用”**和**“全局总计费 Token”**。子 Agent 能**大幅节省主窗口峰值 Token**（把 60K 探索噪声挡在外面，避免主会话频繁触发有损压缩与高阶前缀重算）；但在单次任务上，因为每个子 Agent 都有独立的 System Prompt、工具定义与启动上下文，**全局累计 Token 往往会增加 1.5x–3.5x**（若能把探索子 Agent 路由到便宜小模型并命中前缀缓存，实际**美元成本**反而可能更低）。

**Q2：为什么做代码审查时，派生一个“看不到写作过程”的全新子 Agent 比让原 Agent 自查效果好？**
原 Agent 的上下文里充满了自己一步步做出的假设、妥协和“合理化辩解”，自回归模型会受到强烈的**锚定效应与确认偏置**影响，倾向于认定自己刚写的代码没问题。全新子 Agent 只接收“需求规格 + 实际 `git diff` + 测试输出”，以中立第三方视角审视，发现边界漏判和逻辑漏洞的概率明显更高。

**Q3：Git worktree 相比 `git clone` 拷贝多份目录有什么优势？有什么坑？**
优势：所有 worktree 共享同一份 `.git` 对象数据库，创建毫秒级、磁盘占用极小、且分支提交立即可见，合并无需来回 push/fetch。坑点：1）**未追踪的依赖与本地配置**（`node_modules`、`.env`、构建缓存）不会自动复制，需初始化；2）同一分支不能同时在两个 worktree 检出；3）若多个 worktree 并行跑集成测试连**同一个本地数据库/端口**，会发生端口/数据污染，需按 worktree 隔离端口与测试库。

**Q4：两个并行 Agent 改完合并时没有 Git 文本冲突，为什么线上还是挂了？**
存在**语义冲突（Semantic Conflict）**。例如 Worker A 修改了 `formatPrice()` 的返回值单位（元改分），Worker B 在新文件里按旧约定调用 `formatPrice()` 并又乘了一次 100——两处改动在不同文件，Git 自动合并显示零冲突，但组合行为完全错误。所以合并后必须由主 Agent/CI 跑**完整类型检查 + 集成回归测试**。

**Q5：什么时候该把单层 Subagent 升级为支持 Mailbox 通信的 Agent Teams / Swarm？**
只有当子任务**在执行中途需要彼此交换新发现、互相质疑假设**时（例如前端与后端联合排查一个偶发鉴权竞态 bug，或 3 个研究员围绕矛盾证据做竞争性假设验证）。如果子任务彼此独立、只需最后汇总结果，**简单的树状 Subagent / Coordinator-Workers 远比全互联 Swarm 更可控、更省钱、更容易排障**。
