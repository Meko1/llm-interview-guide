---
title: '06 多 Agent 协作与 Coding Agent 内部架构拆解'
stage: L3 进阶
order: 6
difficulty: 进阶
readingTime: 26 分钟
prerequisites:
  - text: 'L3-02 Workflow vs Agent 与复合误差'
    link: /learn/l3-advanced/02-workflows-vs-agents
  - text: 'L3-03 上下文工程与记忆系统'
    link: /learn/l3-advanced/03-context-and-memory
  - text: 'L3-04 工具工程、MCP 与 A2A'
    link: /learn/l3-advanced/04-tools-mcp-a2a
  - text: 'L3-05 2026 主流多语言框架选型'
    link: /learn/l3-advanced/05-frameworks-comparison
lab:
  text: 'Lab 04 Agent 循环与 MCP Server'
  link: /labs/lab04-agent-mcp-loop
outcomes:
  - '识别多 Agent 真正带来净收益的 4 类条件，避免 3x-15x Token 放大与传话失真'
  - '对比 Supervisor、Hierarchical、Planner-Generator-Evaluator 与 Handoff 四种拓扑'
  - '拆解 Claude Code / Codex 类 Coding Agent Harness 的 7 个核心外围子系统'
  - '掌握 Git worktree 并发隔离、Deep Research 与 Browser Agent 的稳定性守卫模式'
---

# 06 多 Agent 协作与 Coding Agent 内部架构拆解

> **TL;DR**：多 **Agent** 不是「把一个 Prompt 拆成三个角色互相寒暄就能变聪明」。它在**上下文隔离、并行广度搜索、权限分离与模型分层**时价值显著，但盲目拆分往往带来 **3x-15x Token 放大**与传话失真。同理，顶级 Coding Agent（如 Claude Code、Codex）的核心 `while` 循环极为精简，真正拉开代差的是外围 **Harness** 子系统。

![Agent Harness 执行循环、协议边界与持续进化双循环](/diagrams/agent-harness-loop.svg)

## 1. 多 Agent 何时胜出，何时适得其反

引入多个 Agent 的本质是用**更高的 Token 成本与协调复杂度**，换取**上下文纯净度、并发吞吐或安全隔离**。如果这三者都不是瓶颈，单 Agent 配好工具通常更快、更准、更便宜。

### 1.1 四类真正适合多 Agent 的场景

1. **上下文隔离（Context Isolation）**：探索性子任务（如全仓检索 30 个文件、翻阅 15 篇网页）会产生数万 Token 的一次性噪声。独立子窗口消化噪声、只回传紧凑摘要，可显著缓解主线程的 **Context Rot**。
2. **并行广度搜索（Parallel Breadth Search）**：以 Anthropic Deep Research 架构为代表，面对「对比 5 家云厂商 2026 年 GPU 推理定价与 SLA」这类可独立展开的调研任务，主规划器派生多个只读搜索子 Agent 并发阅读，把串行 3 分钟压到 30 秒内。
3. **权限与安全域分离（Privilege Separation）**：将「读取不可信外部网页/邮件」与「操作内部数据库/发送邮件」拆给两个隔离进程与不同凭证，通过受控结构化中间产物传递信息，打破 **Lethal Trifecta**。
4. **工具集与模型成本分层**：把 50 个工具按领域拆给 4 个专职子 Agent（各只看 8-12 个工具）提高选工具准确率；同时用强推理模型做顶层规划与验收，轻量高性价比模型批量执行抽取与改写。

### 1.2 四类常见反噬陷阱

| 反噬现象 | 量化代价 / 表现 | 根因 | 缓解措施 |
| :--- | :--- | :--- | :--- |
| **Token 放大** | 单任务消耗达单 Agent 的 **3x-15x** | 每个子 Agent 重复载入 System Prompt、任务背景并互相转述 | 压缩交接协议、共享静态前缀命中 **Prefix Cache**、只对高扇出步骤派生 |
| **传话失真（Telephone Game）** | 原始约束在 3 层转交后丢失或变形 | 用自然语言自由总结替代结构化中间契约 | 用带引用 ID 的 JSON/Artifact 交接，保留原始硬约束 |
| **循环转交（Ping-Pong）** | A 推给 B，B 推回 A，直到超时 | 角色职责边界重叠、缺少明确的终止与兜底归属 | 显式 `max_handoffs` / `max_depth` 上限与中心裁决 |
| **尾延迟与级联失败** | P95 延迟翻倍，单点错误污染全局 | 同步屏障等待最慢分支；无校验的错误摘要流入下游 | 分支独立超时与降级、产物边界加确定性校验器 |

> **经验基线**：写代码时如果两个子任务**共享大量细粒度隐式状态**（例如同时修改同一份紧密耦合的核心类型定义），单 Agent 往往比多 Agent 更稳；如果任务**天然可分片且接口清晰**（例如并行调研 4 个独立子系统、并行跑 3 组只读代码审查维度），多 Agent 收益立竿见影。

### 1.3 Token 放大与延迟量化账本（示例对比）

以一次「分析 4 个独立服务模块并产出架构改造方案」任务为例（假设模型输入 2.0 USD / 1M Token，输出 8.0 USD / 1M Token，静态前缀 6k Token）：

| 执行架构 | 累计输入 Token | 累计输出 Token | 预估成本（USD） | 端到端耗时 | 主窗口峰值 Token |
| :--- | ---: | ---: | ---: | ---: | ---: |
| 单 Agent 串行调研 | 110,000 | 3,500 | 0.25 USD | 48 s | 42,000（易腐化） |
| 4 角色自由群聊（无隔离） | 540,000 | 14,000 | 1.19 USD | 112 s | 68,000（严重放大） |
| Planner + 4 并行子 Agent（无缓存） | 290,000 | 8,000 | 0.64 USD | 22 s | **11,000**（极干净） |
| Planner + 4 并行子 Agent（命中 80% 缓存） | 290,000 | 8,000 | **0.31 USD** | **19 s** | **11,000**（极干净） |

账本说明：多 Agent 并非必然昂贵失控，**决定性差异在于「独立窗口只回传摘要 + 共享前缀命中 Prefix Cache」还是「全员共享群聊反复转述」**。

## 2. 四大多 Agent 协作拓扑

```text
(1) Supervisor / Router          (2) Hierarchical Planner-Subagent
        [Supervisor]                    [Root Planner]
       /     |      \                    /           \
   [Sub A] [Sub B] [Sub C]        [Sub-Plan 1]    [Sub-Plan 2]
                                   /       \           |
                               [Worker] [Worker]   [Worker]

(3) Planner-Generator-Evaluator  (4) Handoff / Swarm
 [Planner] -> [Generator]          [Triage] ---> [Billing]
                 ^    |                             |
          反馈   |    v                             v
              [Evaluator]                       [Refund]
```

| 拓扑 | 控制流特征 | Token 开销 | 调试难度 | 典型适用场景 |
| :--- | :--- | ---: | :--- | :--- |
| **Supervisor / Router** | 中心主管分发任务、回收结果并决定下一步 | 中（2x-5x） | 低到中 | 多领域客服、企业综合问答助手 |
| **Hierarchical Planner-Subagent** | 顶层规划拆解，子 Agent 拥有独立上下文并只回传结构化摘要 | 中高（3x-10x） | 中 | Deep Research、大型代码仓调研与重构 |
| **Planner-Generator-Evaluator** | 受 GAN 启发的对抗闭环：生成与评审角色/视角分离，按 Rubric 迭代 | 中高（3x-8x） | 低到中 | 前端/代码生成 + 真实浏览器/单测验收、长文精修 |
| **Handoff / Swarm** | 当前活跃 Agent 主动将对话控制权与上下文移交给下一个专职 Agent | 低到中（1.5x-4x） | 高（易环路） | 线性或弱网状状态流转（售前 -> 账单 -> 技术支持） |

**为什么 Planner-Generator-Evaluator 的「独立 Evaluator」有效**：让同一个上下文窗口里的模型评价自己刚写的代码，模型容易延续既有盲区并自我辩护（Self-bias）。将 Evaluator 放在**全新上下文窗口**，仅提供「原始需求 + 最终产物 + 真实运行日志/单测结果 + 苛刻评分标准」，挑出真实缺陷的概率大幅提升。

**多 Agent 全局不变式（缺一不可）**：
- 共享同一 `root_trace_id`（透传 W3C Trace Context）与**全局 Token/费用预算池**（防止 5 个子 Agent 各自跑满预算导致失控）。
- 强制限制派生深度 `max_depth`（生产通常为 1-2 层，禁止子 Agent 无限套娃派生孙 Agent）。
- 优先通过**不可变 Artifact 引用**（文件路径、对象存储 URI、表记录 ID）共享大产物，避免把 20 KB 正文在 Agent 消息里反复拷贝。

最小结构化子 Agent 交接信封（杜绝自由散文引发传话失真）：

```json
{
  "task_id": "sub-auth-audit-02",
  "root_trace_id": "4bf92f3577b34da6",
  "status": "completed",
  "scope_checked": ["src/middleware/auth.py", "src/tokens/verifier.py"],
  "findings": [
    {
      "severity": "high",
      "location": "src/tokens/verifier.py:84-92",
      "summary": "exp 校验缺少 clock skew 容忍与 revoked 列表复核"
    }
  ],
  "artifact_refs": ["artifacts/sub_02_grep.log"],
  "tokens_used": 6420,
  "open_risks": ["未覆盖 gRPC 拦截器路径，建议派发独立只读核查"]
}
```

## 3. 生产级 Coding Agent Harness 内部架构拆解

拆解 Claude Code、Codex CLI 等生产级 Coding Agent 会发现一个反直觉的事实：**最内层的模型执行循环不到 100 行代码**。真正决定它能否连续稳定工作 30 分钟而不把仓库改炸的，是包裹在模型外围的 **7 个 Harness 子系统**。

### 3.1 极简内核 vs 厚重外围

```python
def run_coding_harness(session, max_steps: int = 40) -> dict:
    """核心 while 循环极简；复杂性与安全性全部沉淀在外围子系统。"""
    for step in range(max_steps):
        if session.budget_exceeded():
            return session.finalize("budget_exhausted")

        session.compact_if_over_watermark()              # 1. 上下文压缩与前缀稳定
        msg = session.call_model()                       # 2. 流式推理 + 错误退避重试
        if not msg.tool_calls:
            if session.verifier_gate_passes():           # 3. 确定性校验器兜底（单测/lint）
                return session.finalize("completed", msg.content)
            session.inject_verifier_failures()
            continue

        for call in msg.tool_calls:
            decision = session.policy_check(call)        # 4. 权限分级 / Hook / 人工审批
            if decision == "deny":
                obs = "PERMISSION_DENIED: 请改用只读方案或说明变更理由。"
            else:
                raw = session.sandbox_exec(call)         # 5. 工具注册表 + OS 沙箱执行
                obs = session.externalize_large(raw)     # 6. 超长日志外置为 artifact 指针
            session.append_tool_result(call.id, obs)
            session.save_checkpoint(step)                # 7. 检查点与 Git 快照
    return session.finalize("max_steps_reached")
```

### 3.2 七大核心子系统深度拆解

| 子系统 | 核心职责 | 关键工程细节 |
| :--- | :--- | :--- |
| **1. Tool Registry（代码 ACI）** | 提供贴近工程师工作流的原子工具 | `ripgrep` 极速正则检索、按行范围读取、精确局部 `edit/patch`（比整文件覆写省 80% 输出 Token 且防静默删代码）、受控 Shell、LSP 跳转与诊断 |
| **2. 渐进式记忆与规范** | 把仓库隐性知识低成本注入上下文 | 分层加载 `CLAUDE.md` / `AGENTS.md`（仅放高频构建命令、目录约定、禁忌规则，控制篇幅）；复杂 SOP 放 `SKILL.md` 按需展开 |
| **3. 权限分级与沙箱** | 最小权限拦截破坏性动作 | 三档分级：只读命令（`rg`/`git status`）自动放行 -> 工作区内文件编辑受控放行 -> 危险 Shell / 越界路径 / 出网请求弹窗或阻断；叠加容器、macOS seatbelt / Linux seccomp、只读挂载与网络白名单 |
| **4. 子 Agent 隔离** | 保持主循环上下文干净 | 把「查找所有调用点」「跑全量代码审查」「阅读第三方文档」交给独立只读子 Agent；仅回传带 `file:line` 的紧凑结论 |
| **5. Git Worktree 并发** | 支持多任务安全并行修改同一仓库 | 绝不让两个写 Agent 共享同一工作目录；每个写 Agent 分配独立 `git worktree add` 目录与分支，避免未提交文件与索引锁踩踏 |
| **6. 确定性校验器（Verifiers）** | 把开放推理锚定在客观反馈上 | 编译器、TypeScript/mypy 类型检查、ESLint/Ruff、单元测试与集成测试。正如 L3-02 推导的，带错误反馈的确定性 Gate 能把单步有效成功率推高到 $1 - (1-p)^m$ |
| **7. 长周期检查点与恢复** | 支撑多小时自主执行与安全回滚 | 每次写操作前记录轻量 Git commit/stash 或文件快照；append-only JSONL 事件日志落盘，随时支持中断续跑与一键回退 |

### 3.3 `CLAUDE.md` / `AGENTS.md` 高信噪比编写规范

仓库级指令文件会在每次会话启动时进入上下文，写得越长越容易引发注意稀释与自相矛盾。经验上限控制在 **100-200 行以内**，只放 Agent 无法从单文件代码中秒级猜出的高杠杆事实：

| 应当写入（高信号） | 禁止堆砌（低信号噪声） |
| :--- | :--- |
| 构建、类型检查、单测与 lint 的精确命令及常用 flag | 逐文件罗列整个仓库目录树（`rg`/列表工具可实时查） |
| 非显而易见的架构边界与禁改目录（如生成物、迁移文件） | 通用编程常识（如「请写出干净、可维护的代码」） |
| 团队特有的命名、错误处理、日志脱敏与 PR 门禁要求 | 一次性 Bug 排查流水账或早已废弃的历史方案 |
| 指向细分领域 `SKILL.md` 与文档路径的轻量索引 | 把 800 行完整 API 手册全文粘贴进根规范文件 |

### 3.4 生命周期 Hook 确定性拦截矩阵

Coding Agent 的安全底线不能靠「在 Prompt 里反复强调请小心」，而是通过 Harness 生命周期 Hook 执行确定性代码：

| Hook 时机 | 触发节点 | 典型生产动作 | 失败/拦截行为 |
| :--- | :--- | :--- | :--- |
| `PreToolUse` | 模型发出工具调用、实际执行前 | 拦截 `rm -rf`、`git push --force`、越界路径读写、明文 `.env` 读取 | 直接阻断并返回可操作拒绝理由 |
| `PostToolUse` | 工具执行完毕、回传模型前 | 对输出做 Secret/Token 正则脱敏；超长日志落盘外置；编辑 `.py`/`.ts` 后轻量跑 linter | 返回脱敏截断结果 + 实时静态报错 |
| `PreCompact` | 触发上下文压缩前 | 将关键未提交 diff、已验证测试结果写入结构化账本与检查点 | 保证压缩后核心锚点不丢失 |
| `Stop` | 模型宣称任务完成准备退出前 | 自动检查是否仍有未跑过的受影响单测或未解决类型错误 | 若校验失败则阻止退出并注入报错 |

### 3.5 多 Agent 代码并发与合并队列（Merge Queue）

当 4 个 Coding Agent 同时在独立 `git worktree` 中修复 4 个 Issue 时，各自本地测试都通过，**合并到 `main` 后仍可能因为语义冲突（Semantic Conflict）导致构建失败**（例如 Agent A 修改了函数签名，Agent B 新增了对旧签名的调用）。

标准 worktree 隔离与清理命令骨架：

```bash
# 为任务 A/B 分别分配共享 .git 对象库但工作目录完全独立的 worktree
git worktree add ../wt-issue-101 -b agent/issue-101 origin/main
git worktree add ../wt-issue-102 -b agent/issue-102 origin/main

# Agent 在各自隔离目录完成修改与本地测试后，任务结束务必清理 worktree 防止磁盘堆积
git worktree remove ../wt-issue-101
git worktree prune
```

生产级多 Agent 仓库并发架构必须引入**合并队列（Merge Queue）**：

```text
[Worktree A (branch-a)] --PR/Patch--> +-------------+    1. rebase 到最新 main
[Worktree B (branch-b)] --PR/Patch--> | Merge Queue | -> 2. 串行/推测性跑类型检查与单测
[Worktree C (branch-c)] --PR/Patch--> +-------------+    3. 通过才 fast-forward 合入 main
                                              |          4. 冲突则退回对应 Agent 修复
                                              v
                                           [main]
```

同时，任务分片阶段应尽量**按模块/目录所有权隔离**（文件写入集合 disjoint），并规定对共享契约文件（如 `schema.proto`、`types.ts`、`package-lock.json`）仅允许单一协调者或前置 PR 修改，从源头减少合并冲突率。

### 3.6 多小时运行检查点与失败回滚协议

当 Coding Agent 承担大型迁移或跨 20 个文件的重构任务时，持续时间可能长达 1-4 小时。如果没有显式检查点，第 35 步的一次错误全局替换就可能毁掉前 34 步的正确改动。

| 状态层 | 持久化载体 | 记录频率 | 恢复 / 回滚动作 |
| :--- | :--- | :--- | :--- |
| 文件系统快照 | 轻量 Git 临时 commit / tree object | 每次写工具批次前 | `git checkout` 或重置到上一个全绿测试树 |
| 会话事件日志 | Append-only JSONL（含 `tool_call_id`） | 每条消息 / 每步 | 断电/重启后精确重放状态与审计溯源 |
| 任务进度账本 | 结构化 `progress.json` / checklist | 每个子任务完成 | 跨压缩窗口与新会话交接，防止重复劳动 |
| 校验器证据 | 外部测试日志 artifact + 退出码 | 每次 `verify` 执行 | 区分「已通过」「新引入回归」「既有 flaky 用例」 |

**前进修复（Forward-fix）vs 回滚重来（Rollback）判定规则**：
- 若单测失败集中在刚修改的 1-2 个函数且报错清晰 -> 优先 **Forward-fix**（通常 1-2 步修复）。
- 若连续 **2 轮修补**后失败用例数不降反升，或 diff 膨胀超出原定影响面 -> 立即 **Rollback** 到最近一个全绿检查点，保留「失败原因摘要」（仅 3-5 行，不含失败代码噪声）后开启新思路，避免陷入「补丁叠补丁」的沉没成本陷阱。

```json
{
  "run_id": "coding-20260615-091",
  "base_commit": "e4a91c0",
  "last_green_snapshot": "refs/agent-ckpt/step-18",
  "completed_items": ["extract_token_verifier", "update_auth_middleware"],
  "active_item": "migrate_refresh_endpoint",
  "rejected_approaches": [
    "直接修改共享 UserSession 构造签名导致 14 个旧测试模块编译失败，已回滚至 step-18"
  ],
  "budget": {"steps_used": 21, "max_steps": 60, "tokens_used": 94200, "max_tokens": 300000}
}
```

### 3.7 为什么精确局部 Patch 远优于整文件覆写

在代码编辑工具（ACI）设计中，让模型每次修改 3 行代码就重新输出整个 600 行源文件会同时造成三个严重后果：输出 Token 成本与等待时间暴增 **10x-20x**（输出单价通常为输入的 3-5 倍）、长文件尾部出现 `// ... 其余代码省略` 导致静默删代码、以及并发合并时无谓制造全文件 diff 噪声。生产 Coding Agent 普遍强制要求 `search-and-replace` 唯一锚点块或 Unified Diff 补丁，并在写入前校验目标片段在文件中**精确匹配且唯一出现**。

## 4. Deep Research 与 Computer Use / Browser Agent

除代码仓库外，另外两类代表性长周期 Agent 架构共享相似的 Harness 思想，但感知与校验机制各有侧重。

### 4.1 Deep Research Agent 架构

```text
[Research Brief]
       |
       v
[Lead Planner] --(拆解 3-6 个正交子问题 + 预算配额)-->
   +--> [Searcher 1 (只读)] --(摘录+URL锚点)--> +
   +--> [Searcher 2 (只读)] --(摘录+URL锚点)--> +--> [Cross-Verifier] --缺口?--> 二轮补查
   +--> [Searcher 3 (只读)] --(摘录+URL锚点)--> +          |
                                                      充分且一致
                                                          v
                                            [Citation-Grounded Synthesizer]
```

典型四阶段流水线：
1. **澄清与广度规划**：对模糊问题先补齐范围/时间/口径，生成 3-6 个互补研究子方向。
2. **并行只读检索代理**：每个子 Agent 执行「搜索 -> 挑选高权威源 -> 读取全文/片段 -> 提取带原文锚点的原子事实」。
3. **交叉核验与缺口补查**：汇总层比对来源发布时间与一致性（官方一手文档 > 同行评审论文 > 二手博客），对矛盾数据或覆盖缺口发起第二轮定向补查。
4. **引用可追溯合成**：正文每个关键数字与论断必须绑定具体 `source_id` 与原文摘录，通过后置校验拦截「引用了存在 URL 但内容与正文无关」的伪引用。

**伪引用拦截要点**：生成报告后用独立轻量校验步骤抽查「论断句子 vs 对应 `source_id` 原文片段」，若数值、年份或结论方向不符则标红回退重查，禁止只检查 URL 是否返回 HTTP 200。

### 4.2 Computer Use / Browser Agent 架构

操作网页或桌面 GUI 时，最核心的架构选择是**页面感知表示方式**：

| 感知方式 | Token 消耗 / 步 | 定位精度 | 跨应用通用性 | 主要局限 |
| :--- | ---: | :--- | :--- | :--- |
| **DOM / Accessibility Tree** | 低（500-2,500） | 高（结构化角色与 ref ID） | 仅浏览器 / 支持无障碍树的应用 | 对 Canvas、复杂图表、视觉遮挡与 CSS 样式盲区 |
| **纯屏幕截图 + 坐标点击** | 高（1,500-5,000+） | 中（易受分辨率/DPI 偏移） | **极高**（任意桌面软件、游戏、远程桌面） | 视觉 Token 贵、小按钮点偏、长列表滚动慢 |
| **混合模式（生产主流）** | 中 | **高** | 高（Web 场景最优） | 需维护 A11y ref 与视觉截图的同步刷新 |

**Browser Agent 四大稳定性与安全守卫**：
1. **动作后置验证（Action Verification）**：执行 `click` / `fill` 后绝不假设成功；检查 URL 变化、目标元素状态、网络空闲或截图 diff，失败则给出明确诊断。
2. **循环守卫（Loop Guard）**：记录 `(action_signature, page_state_hash)` 滑动窗口；若连续 2-3 次点击后页面状态哈希未变（例如被弹窗遮挡或按钮禁用），强制触发策略切换或退出。
3. **敏感边界人工接管**：登录认证、支付结账、删除账号、授权同意等高敏操作暂停并移交用户在可见界面亲自完成；严禁绕过 CAPTCHA 或反机器人验证机制。
4. **隔离浏览器上下文**：每次不可信任务使用临时 Profile / 容器，屏蔽无关 Cookie 与本地文件系统访问，防止网页内的间接提示注入窃取用户已登录会话。

```python
import hashlib
from collections import deque

class BrowserLoopGuard:
    """结合动作签名与页面状态哈希检测无进展死循环。"""

    def __init__(self, window_size: int = 6, max_repeat: int = 2) -> None:
        self.recent: deque[tuple[str, str]] = deque(maxlen=window_size)
        self.max_repeat = max_repeat

    def record(self, action_sig: str, url: str, a11y_snapshot: str) -> tuple[bool, str]:
        state_hash = hashlib.sha256(f"{url}\n{a11y_snapshot}".encode("utf-8")).hexdigest()[:12]
        key = (action_sig, state_hash)
        count = sum(1 for item in self.recent if item == key)
        self.recent.append(key)
        if count >= self.max_repeat:
            return False, f"LOOP_DETECTED: action={action_sig} repeated {count + 1} times on unchanged state={state_hash}"
        return True, state_hash
```

### 4.3 多 Agent 架构评审上线前检查单

- 是否已先跑过**单 Agent + 好工具**基线，并证明多 Agent 在准确率或延迟上具有可测量净收益？
- 是否存在全链路共享的 `root_trace_id` 与全局总 Token/费用硬上限（而非每个子 Agent 各自计费）？
- 派生深度 `max_depth` 与单层并发度 `max_workers` 是否硬编码受控？
- 子 Agent 之间是否通过**结构化契约 / Artifact 指针**交接，而非冗长自然语言聊天？
- 写代码/写库任务是否落实了工作区隔离（`git worktree`）、权限分离与确定性校验器兜底？

## 5. 延伸阅读（Reference Vault）

- [多 Agent 系统设计与协作模式](/agent/multi-agent)
- [Deep Research Agent 架构解析](/agent/deep-research)
- [Computer Use 与 Browser Agent 工程实践](/agent/computer-use)
- [Coding Agent 内部原理拆解](/engineering/coding-agent-internals)
- [Claude Code 架构概览](/claude-code/overview)
- [Claude Code 内部架构深度解析](/claude-code/architecture)
- [多 Agent 工作区并发与隔离实战手册](/interview/multi-agent-workspace-concurrency-playbook)
- [Coding Agent 生产落地实战手册](/interview/coding-agent-production-playbook)

## 6. 高频面试追问

1. **团队把一个单 Agent 改造成「产品经理 + 架构师 + 研发 + 测试」四个 Agent 互相聊天后，成本涨了 8 倍，成功率反而降了，根因是什么？**
   回答要点：典型「按人类组织架构硬拆」的反模式。四个角色之间没有信息隔离收益，反而每次发言都重复携带历史前缀造成 3x-15x Token 放大；自由自然语言转述引发传话失真，把原始硬约束丢在中间；缺乏确定性校验器（真实单测/编译），四个同源模型互相礼貌附和。解法是退回单 Agent + 清晰工具链，仅在「需要独立上下文的探索」或「独立窗口的 Evaluator + 真实测试工具」处保留多代理。

2. **Claude Code 这类 Coding Agent 为什么核心循环很小，效果却远超自己随便写的 Function Calling 脚本？**
   回答要点：差距在 **Harness** 而非 `while` 循环本身。关键包括：专为代码打磨的 ACI（`ripgrep`、按行读取、局部精确 patch 而非整文件覆写）、严格的 **Prefix Cache** 稳定布局与超长输出外置压缩、`CLAUDE.md` 与 `SKILL.md` 渐进式披露、子 Agent 只读探索隔离、权限分级与 OS 沙箱、以及把编译器/Linter/单测接入闭环提供高频客观反馈。

3. **多个 Coding Agent 并行修改同一个 Git 仓库时，如何防止互相覆盖代码和破坏主分支？**
   回答要点：三层隔离。工作目录层为每个写 Agent 分配独立 `git worktree` 与独立分支，绝不共享工作区；规划层按模块/文件所有权切分任务，尽量保证写入文件集互不相交；合入层引入 **Merge Queue**，要求每个分支先 rebase 到最新 `main` 并通过类型检查、Lint 与自动化测试后才合入，若出现文本或语义冲突则自动退回对应 Agent 修复。

4. **做 Web 自动化 Browser Agent 时，应该给模型传 DOM / Accessibility Tree 还是屏幕截图？**
   回答要点：生产优先混合方案。以 Accessibility Tree 作为主交互通道（Token 成本低、带语义角色与稳定元素索引、输入点击精确、抗微小像素位移），在遇到视觉布局验证、Canvas/图表理解、遮挡弹窗排查或无障碍标签缺失的页面时按需附带截图核验。同时必须配套动作后置状态检查、页面哈希防死循环守卫与独立沙箱 Profile。

5. **在 Planner-Generator-Evaluator 架构里，为什么 Evaluator 要开一个独立上下文窗口？**
   回答要点：如果在 Generator 的同一历史窗口里让模型「顺便检查一下」，模型会被自己前文的推理路径锚定（确认偏差与自我辩护），且窗口里残留的试错日志会引发 **Context Rot**。把 Evaluator 隔离到全新窗口，只喂入原始需求、显式 Rubric、最终交付物和真实执行结果（如测试报告或渲染截图），才能实现真正客观的缺陷拦截。
