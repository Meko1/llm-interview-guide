---
title: '02 Workflow 还是 Agent：五大编排模式与复合误差数学'
stage: L3 进阶
order: 2
difficulty: 进阶
readingTime: 22 分钟
prerequisites:
  - text: 'L3-01 进阶 RAG 与 RAGAS 评估'
    link: /learn/l3-advanced/01-advanced-rag
  - text: 'L2-02 结构化输出与契约工程'
    link: /learn/l2-foundation/02-structured-outputs
  - text: 'L2-04 评测驱动开发（EDD）'
    link: /learn/l2-foundation/04-eval-driven-dev
lab:
  text: 'Lab 04 Agent 循环与 MCP Server'
  link: /labs/lab04-agent-mcp-loop
outcomes:
  - '准确区分 Workflow（预定义代码路径）与 Agent（模型动态控制流）的工程边界'
  - '熟练运用 Anthropic 五大可组合 Workflow 模式并写出最小 Python 骨架'
  - '推导串行复合误差 p^n、反向单步准确率 r^(1/n) 以及 pass@k 与 pass^k 的差异'
  - '依据 SLA、可审计性与长尾复杂度在五档架构之间做出克制的选型决策'
---

# 02 Workflow 还是 Agent：五大编排模式与复合误差数学

> **TL;DR**：生产系统里最昂贵的架构错误，是用开放式 **Agent** 去跑本可以用确定性代码或 **Workflow** 解决的固定流程。按串行复合误差 $R = p^n$ 计算，单步准确率 90% 的 10 步链路端到端成功率仅 34.9%。先从满足 SLA 的最简方案起步，只有在任务步骤无法提前穷举时才把控制权交给模型。

## 1. 核心分界：Workflow 与 Agent

按照 Anthropic《*Building Effective Agents*》提出的规范定义，所有基于大模型的代理式系统（Agentic Systems）应严格区分为两类：

- **Workflow（工作流）**：模型调用与工具执行沿着**开发者预定义的代码路径**编排。分支条件、循环上限、数据转换与异常处理都显式写在代码中，模型只负责在既定节点内完成语义理解、抽取或生成。
- **Agent（智能体）**：模型在**有界执行循环**内动态主导控制流与工具选择。它根据上一步工具返回的观察结果（Observation）决定下一步调用什么工具、是否需要补充查询、何时结束任务，直到触发停止条件、校验器通过或预算耗尽。

两者的本质差别不在「有没有调用工具」，而在**谁掌握控制流（Control Flow）的决策权**：

```text
Workflow:  Code 决定 Step 1 -> LLM/Tool -> Code 校验与分支 -> Step 2 -> Output
Agent:     LLM 决策 Action -> Tool 执行 -> Observation 回传 LLM -> (循环直到 Stop/Budget)
```

**工程第一原则（最小复杂度）**：如果正则表达式或 SQL 能完成，就不要调 LLM；如果单次增强调用（Retrieval + Tools + **Output Contract**）能达标，就不要拆多步链；如果固定 Workflow 能覆盖 95% 流量，就只把剩余 5% 的长尾例外路由给有界 Agent。

## 2. Anthropic 五大可组合 Workflow 模式

绝大多数企业级应用并不需要沉重框架，而是由以下 5 种基础模式像积木一样组合而成。

### 2.1 Prompt Chaining（提示链 + 程序化 Gate）

将复杂任务拆成有序子步骤，每一步消费上一步的产物。关键工程点在于**步骤间插入确定性 Gate**（Schema 校验、正则检查、业务规则断言、预算检查），在错误向后扩散前尽早拦截或局部重试。

```text
[Input] -> [LLM Step 1: 抽取] -> (Gate: Schema/金额校验) --通过--> [LLM Step 2: 撰写] -> [Output]
                                        |--失败--> [局部重试 / 人工兜底]
```

**适用场景**：文档大纲生成 -> 校验覆盖要点 -> 扩写正文；合同条款抽取 -> 规则校验 -> 多语言翻译。

```python
from typing import Callable

def prompt_chain(
    raw_input: str,
    steps: list[tuple[Callable[[str], str], Callable[[str], bool]]],
    max_retries: int = 2,
) -> str:
    state = raw_input
    for idx, (fn, gate) in enumerate(steps):
        for attempt in range(max_retries + 1):
            candidate = fn(state)
            if gate(candidate):
                state = candidate
                break
            if attempt == max_retries:
                raise RuntimeError(f"step_{idx}_gate_failed")
    return state
```

### 2.2 Routing（意图路由）

先用轻量快速模型或分类器识别输入类别，再分发到专用的 **Prompt Contract**、工具集或不同价位的模型，并保留明确的 `fallback` 分支处理低置信度请求。

```text
                      +--> [账单退款 -> 轻量模型 + 订单 API]
[Input] -> [Router] --+--> [技术排障 -> 强推理模型 + 文档 RAG]
                      +--> [未知/低置信 -> 澄清追问 / 人工转接]
```

**适用场景**：客服多业务线分流、简单/困难查询的模型分级路由（降低推理成本与 P95 延迟）。避免把 10 类互斥规则塞进同一个巨型 System Prompt，防止指令互相干扰。

```python
def route_request(query: str, classify: Callable[[str], tuple[str, float]], handlers: dict[str, Callable[[str], str]]) -> str:
    intent, confidence = classify(query)
    if confidence < 0.75 or intent not in handlers:
        return handlers["fallback"](query)
    return handlers[intent](query)
```

### 2.3 Parallelization（并行化：Sectioning 与 Voting）

并行化有两种截然不同的工程用途：
- **Sectioning（分片并行）**：把互不依赖的子任务拆开并发执行，显著压低端到端延迟，并隔离各自关注点。典型案例如「主模型生成业务回答」与「轻量安全模型并发做合规护栏检测」。
- **Voting（投票 / Self-Consistency）**：同一高风险任务并发跑 $k$ 次（不同视角 Prompt 或采样温度），通过多数表决或阈值聚合提升准确率与召回率。典型案例如代码漏洞审计、内容风控复核。

```python
import asyncio
from collections import Counter

async def parallel_vote(prompt: str, run_once: Callable[[str], object], k: int = 3) -> str:
    """并发执行 k 次独立评审，返回多数一致结论。"""
    results = await asyncio.gather(*(run_once(prompt) for _ in range(k)))
    winner, count = Counter(results).most_common(1)[0]
    return winner if count > k // 2 else "ESCALATE_HUMAN"
```

### 2.4 Orchestrator-Workers（编排者-执行者）

当子任务列表**无法在编码期静态写死**（例如一次 PR 改造需要修改哪些文件取决于代码仓检索结果），由中心 Orchestrator 动态拆解子任务，派发给多个无状态 Worker 并发执行，最后由 Synthesizer 汇总结果。

```text
[Task] -> [Orchestrator] --+--> [Worker 1: 模块 A] --+
                           +--> [Worker 2: 模块 B] --+--> [Synthesizer] -> [Output]
                           +--> [Worker 3: 测试 C] --+
```

与 Parallelization 的区别在于：Sectioning 的子任务数量与类型是静态预知的；Orchestrator-Workers 的子任务集合由模型在运行时根据输入动态决定，但整体控制拓扑仍受限于「拆解 -> 执行 -> 汇总」三段式代码骨架，因此比自由多 Agent 更容易控预算与排查故障。

```python
async def orchestrate(task: str, plan_fn, worker_fn, synth_fn, max_workers: int = 6):
    subtasks = plan_fn(task)[:max_workers]
    partials = await asyncio.gather(*(worker_fn(st) for st in subtasks))
    return synth_fn(task, subtasks, partials)
```

### 2.5 Evaluator-Optimizer（评估者-优化者循环）

一个模型（Generator）负责产出初稿，另一个独立角色或确定性校验器（Evaluator）依据显式 Rubric 给出结构化缺陷反馈，驱动 Generator 迭代改进，直到通过阈值或达到 `max_rounds`。

```text
[Input] -> [Generator] -> [Draft] -> [Evaluator (Rubric / Test)]
               ^                           |              |
               +------ 修改建议 (round<N) --+          PASS --> [Output]
```

**前置成立条件**（缺一不可）：
1. 存在**清晰、可判定的评估标准**（最好是单元测试、编译器、SQL 执行器或细粒度 Rubric）。
2. 迭代反馈确实能带来可测量的分数上升，而不是在两种措辞间来回震荡。
3. 强制设置 `max_rounds`（通常 2-4 轮）与分数退化保护（若第 $t$ 轮评分低于第 $t-1$ 轮则保留历史最优版本）。

```python
def evaluate_optimize(brief: str, generate, evaluate, max_rounds: int = 3) -> dict:
    feedback = ""
    best = {"score": -1.0, "draft": ""}
    for _ in range(max_rounds):
        draft = generate(brief, feedback)
        score, passed, feedback = evaluate(draft)
        if score > best["score"]:
            best = {"score": score, "draft": draft}
        if passed:
            return {"status": "passed", **best}
    return {"status": "budget_exhausted", **best}
```

### 2.6 五大模式工程账本与必配护栏速查

| 模式 | 典型 LLM 调用数 | 延迟相对单次 | Token 成本倍数 | 最易踩的坑 | 必配工程护栏 |
| :--- | ---: | ---: | ---: | :--- | :--- |
| Prompt Chaining | 2-5 | 2.0x-4.5x | 2.0x-4.0x | 中间步幻觉静默传到末尾 | 步骤间确定性 Gate + 局部重试上限 |
| Routing | 2（分类+执行） | 1.1x-1.3x | 1.1x-1.5x | 边界样本错分且无救济 | 置信度阈值 + `fallback` 兜底分支 |
| Parallel Sectioning | $k$（并发） | 1.0x-1.2x | $k\times$ | 忘记设单分支超时拖垮整组 | `asyncio.wait_for` + 部分降级策略 |
| Parallel Voting | $k$（并发） | 1.0x-1.2x | $k\times$ | 同质 Prompt 犯完全相同的错 | 多视角 Prompt / 校验器 + 平票转人工 |
| Orchestrator-Workers | $1 + m + 1$ | 2.0x-3.0x | $(m+2)\times$ | 拆出 20 个碎片子任务炸预算 | `max_workers` 硬上限 + 去重 |
| Evaluator-Optimizer | $2r$（$r$ 轮） | $2r\times$ | $2r\times$ | 同源模型迎合批评改坏初稿 | 客观 Rubric + `max_rounds` + 保留最优 |

### 2.7 对照：最小有界 Agent 循环长什么样

当步骤确实无法在编码期写死时，才将控制权交给有界 Agent 循环。注意与 Workflow 不同，它必须显式维护**终止原因（`stop_reason`）**、步数与 Token 预算、重复调用检测：

```python
from dataclasses import dataclass
from typing import Literal

StopReason = Literal["completed", "max_steps", "token_budget", "cycle_detected", "approval_required"]

@dataclass(frozen=True)
class LoopResult:
    stop_reason: StopReason
    steps_used: int
    tokens_used: int
    answer: str

def run_bounded_agent(
    goal: str,
    step_model,
    exec_tool,
    max_steps: int = 8,
    max_tokens: int = 24000,
) -> LoopResult:
    history = [{"role": "user", "content": goal}]
    seen_calls: set[tuple[str, str]] = set()
    tokens_used = 0

    for step in range(1, max_steps + 1):
        reply, used = step_model(history)
        tokens_used += used
        if tokens_used > max_tokens:
            return LoopResult("token_budget", step, tokens_used, "超出预算，已停止并返回当前进展。")
        if not reply.tool_call:
            return LoopResult("completed", step, tokens_used, reply.text)

        sig = (reply.tool_call.name, reply.tool_call.canonical_args)
        if sig in seen_calls:
            return LoopResult("cycle_detected", step, tokens_used, "检测到重复工具调用，已中止以防死循环。")
        seen_calls.add(sig)

        if reply.tool_call.is_write:
            return LoopResult("approval_required", step, tokens_used, f"待审批动作：{reply.tool_call.name}")

        obs = exec_tool(reply.tool_call)
        history.append({"role": "tool", "content": obs})

    return LoopResult("max_steps", max_steps, tokens_used, "达到最大步数上限。")
```

## 3. 复合误差数学（Compound Error Math）

很多团队在单步评测准确率达到 90% 时就贸然上线 15 步自主 Agent，结果线上成功率惨不忍睹。原因在于无纠错的串行多步链路遵循指数衰减规律。

假设串行流程包含 $n$ 个相互独立的步骤，每步成功概率为 $p$，则端到端一次成功的概率为：

$$R = p^n$$

反过来，如果业务 SLA 要求端到端成功率至少达到 $r$，那么单步必须达到的最低成功率为：

$$p_{\text{req} } = r^{1/n}$$

### 3.1 串行步数与单步准确率对照表

| 单步准确率 $p$ | $n = 1$ | $n = 3$ | $n = 5$ | $n = 10$ | $n = 20$ |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 85.0% | 85.0% | 61.4% | 44.4% | 19.7% | 3.9% |
| 90.0% | 90.0% | 72.9% | 59.0% | 34.9% | 12.2% |
| 95.0% | 95.0% | 85.7% | 77.4% | 59.9% | 35.8% |
| 99.0% | 99.0% | 97.0% | 95.1% | 90.4% | 81.8% |

反推 SLA：若要求 10 步流程端到端达到 $r = 90$%，单步准确率必须达到 $0.90^{1/10} \approx 98.95$%；若链路拉长到 20 步，单步必须达到 $0.90^{1/20} \approx 99.47$%，这已经远超多数开放式 LLM 推理步骤的自然水平。

### 3.2 `pass@k` 与 `pass^k`：离线演示与生产一致性的鸿沟

假设单次端到端成功率为 $R = p^n$，对同一任务独立重复执行 $k$ 次：

- **$\text{pass@}k = 1 - (1 - R)^k$**：至少成功 1 次的概率。衡量**能力上限**（例如给程序员生成 5 个候选补丁，跑单元测试挑出通过的那个）。
- **$\text{pass}^k = R^k$**：连续 $k$ 次**全部成功**的概率。衡量**生产一致性**（例如客服退款流程面对同一类请求连续服务 5 位客户都零差错）。

当 $R = 0.70, k = 5$ 时，$\text{pass@}5 = 1 - 0.30^5 \approx 99.8$%（录 Demo 看起来完美无缺），但 $\text{pass}^5 = 0.70^5 \approx 16.8$%（上线后 83% 的连续批次都会出事故）。

### 3.3 扭转指数衰减的三个工程杠杆

1. **确定性 Gate + 单步独立重试**：若某一步具备可可靠检测失败的程序化校验器（Schema、SQL 语法、单测），且最多允许执行 $m$ 次独立尝试，则该步有效成功率跃升为：

$$p_{\text{eff} } = 1 - (1 - p)^m$$

   例如 $p = 0.85$ 的单步在 $m = 3$ 次独立校验重试后（假设失败独立且校验器零漏报），$p_{\text{eff}} = 1 - 0.15^3 \approx 99.66$%，10 步端到端成功率从 **19.7%** 跃升至 **96.7%**。注意：若失败是系统性缺陷（如 Prompt 歧义或模型知识盲区），原样重试无效，必须把具体报错信息反馈给模型后再试。
2. **缩短模型决策视野 $n$**：把格式清洗、排序、分页、权限检查、金额汇总全部收归确定性代码，把 12 步模型调用压缩成 3 步高价值推理。
3. **检查点与幂等恢复**：长链路必须在节点边界持久化状态（Durable Checkpoint），失败时从第 $i$ 步续跑而非重头执行前 $i-1$ 步，避免重复扣费与写副作用放大。

3. **检查点与幂等恢复**：长链路必须在节点边界持久化状态（Durable Checkpoint），失败时从第 $i$ 步续跑而非重头执行前 $i-1$ 步，避免重复扣费与写副作用放大。

下表对比 $n = 10$ 步链路在「无重试」「独立重试 $m = 3$」「校验器存在漏报 $\epsilon$」三种现实条件下的端到端成功率（单步原始准确率 $p = 0.85$）：

| 治理配置 | 单步有效准确率 | 10 步端到端成功率 | 工程含义 |
| :--- | ---: | ---: | :--- |
| 无 Gate / 无重试 | 85.0% | 19.7% | 不可上线 |
| 盲目重跑（无报错反馈，高度相关） | ~87.0% | 24.8% | 系统性错误原样复现，收益极低 |
| 完美确定性 Gate + $m = 3$ 独立重试 | 99.7% | 96.7% | 单测/编译器/JSON Schema 的理想上界 |
| 弱校验器（漏报率 $\epsilon = 20$%）+ $m = 3$ | 96.4% | 69.5% | 漏报的错误会直接穿透到下游放大 |
| 压缩步数 $n: 10 \to 3$ + 确定性 Gate（$m = 2$） | 97.8% | 93.4% | **性价比最高**：同时压低延迟与费用 |

### 3.4 交互式复合误差计算器

调整下方单步准确率、串联步数与重复次数 $k$，观察端到端成功率、$\text{pass@}k$、$\text{pass}^k$ 以及达成 90% SLA 所需的单步门槛变化：

<LlmCalculators default-tab="compound" />

## 4. 五档架构选型决策矩阵

面对具体需求时，先从左向右评估，停在第一个能满足业务目标的档位：

| 评估维度 | 确定性脚本 / 规则 | 单次增强调用 | Workflow（五大模式） | 有界 Agent | 开放式多 Agent |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 控制流归属 | 100% 代码 | 100% 代码 | 开发者预定义代码 | 模型在预算内动态决策 | 多角色协同动态决策 |
| 可预测性 | 极高 | 高 | 中高 | 中低 | 低 |
| P95 延迟 | 1-50 ms | 1-4 s | 3-15 s | 10-60 s | 30 s - 数分钟 |
| Token 成本倍数 | 0x | 1x | 2x-5x | 4x-12x | 8x-25x |
| 可审计性与回放 | 极易 | 易 | 易（节点快照清晰） | 中（需完整 Trace） | 难（状态空间爆炸） |
| 长尾边缘适应力 | 差 | 中 | 中 | 高 | 极高 |
| 典型落地场景 | 校验、对账、ETL | 摘要、单跳问答 | 工单分类、研报流水线 | Coding、排障、深度搜索 | 跨部门长周期研究 |

## 5. 渐进演化路线与回退信号

成熟团队通常按「三阶段」演进，而不是一步到位堆砌多 Agent：

1. **基线阶段**：单次 LLM 调用 + 严格 **Output Contract** + 20-50 条 **Golden Dataset**，先跑出准确率、延迟与成本基线。
2. **编排阶段**：按失败聚类拆出 Workflow（高频错分加 Router，长文档漏检加 Prompt Chaining + Gate，高敏校验加 Parallel Sectioning）。
3. **代理阶段**：仅对「路径高度依赖运行时反馈」的子环节引入有界 Agent，封装在 Workflow 的单个节点内，配齐 `max_steps`、只读/写审批门禁与降级分支。

**应当把 Agent 降级回 Workflow 的 3 个明确信号**：
- 线上 Trace 统计显示，80% 以上请求的实际工具调用序列完全一致（说明路径本就静态，白白多付了规划 Token 与延迟）。
- 模型频繁在两个工具之间循环试探，主要靠 `max_steps` 硬截断退出。
- 合规或财务审计要求每个分支必须具备事前可证明的执行顺序。

### 5.1 实战案例：电商售后退款的混合编排改造

某团队最初用单一开放式 Agent 处理全部售后退款请求（平均 8.4 步、P95 延迟 21 s、端到端一次准确率 74.2%）。基于 Trace 聚类后改造成「Router + 确定性 Workflow + 长尾有界 Agent」：

```text
                        +-- [70% 标准7天无理由] -> 纯规则代码 + 订单 API (0 次 LLM, 80 ms)
[售后请求] -> [Router] --+-- [25% 破损/缺件理赔] -> Prompt Chain (图审 -> 政策核验 -> 赔付建议)
                        +-- [ 5% 跨单/物流纠纷] -> 有界 Agent (max_steps=6 + 人工审批门禁)
```

| 指标 | 全量开放 Agent（改造前） | 混合编排（改造后） | 变化 |
| :--- | ---: | ---: | ---: |
| 端到端一次准确率 | 74.2% | 95.8% | +21.6 pp |
| P95 响应延迟 | 21.0 s | 3.4 s | -83.8% |
| 单千单 LLM 成本（USD） | 42.0 USD | 5.8 USD | -86.2% |
| 高敏退款越权事故 | 偶发 | 0（审批门禁硬拦截） | 根除 |

## 6. 延伸阅读（Reference Vault）

- [Workflow 基础与模式详解](/agent/workflow)
- [Workflow 工程化与状态编排](/agent/workflow-engineering)
- [Agent 核心架构与执行循环](/agent/agent-basics)
- [Durable Agent Workflows 持久化执行](/agent/durable-agent-workflows)

## 7. 高频面试追问

1. **面试官：给我讲清楚 Workflow 和 Agent 的本质区别，带 Function Calling 的代码就是 Agent 吗？**
   回答要点：不是。区分标准是控制流归属。如果代码写死了「先调查询订单工具、再调退款策略 RAG、最后让模型生成回复」，哪怕用了 Function Calling，它依然是 Workflow；只有当模型根据每一步工具返回的 Observation 动态决定「下一步调哪个工具、是否继续追查、何时停止」时，才构成 Agent。

2. **如果一个 10 步 Agent 链路要求端到端成功率达到 90%，单步需要多高准确率？模型本身做不到怎么办？**
   回答要点：按 $p = 0.90^{1/10} \approx 98.95$%。单靠换更强模型通常很难让每一步都稳超 99%。工程解法有三：用确定性代码替换可程序化的步骤缩短 $n$；在每步后挂接可验证的 Gate（Schema/编译器/单测）配合带错误反馈的局部重试，将有效单步成功率推向 $1 - (1-p)^m$；对不可逆写操作加入人工审批门禁。

3. **为什么离线评测用 `pass@5` 看起来 99%，上线后用户还是大量投诉不稳定？**
   回答要点：`pass@k` 衡量 $k$ 次里至少对 1 次的能力上限，适合有自动筛选器（如单测）的场景；而线上每个用户请求只看 1 次返回，批量 SLA 更接近 `pass^k`（连续 $k$ 次全对）。当单次成功率仅 70% 时，`pass@5` 高达 99.8%，但 `pass^5` 只有 16.8%。生产发布门禁必须看 `pass@1` 与 `pass^k`，不能拿 `pass@k` 替代。

4. **Orchestrator-Workers 和开放式 Multi-Agent 相比有什么工程优势？**
   回答要点：Orchestrator-Workers 虽然允许运行时动态拆解子任务，但整体拓扑固定为「规划 -> 并行无状态执行 -> 汇总」三层，不存在 Worker 间任意网状对话和循环踢皮球。它能直接复用 `asyncio.gather` 或队列并发，上限由 `max_workers` 硬控，延迟、Token 预算与 Trace 回放都远比开放式 Multi-Agent 可控。

5. **什么时候 Evaluator-Optimizer 循环不仅不能提分，反而会让输出变差？**
   回答要点：两类情况最常见。一是缺少客观 Rubric（让同源模型泛泛「请检查并优化」），模型会过度迎合批评把原本正确的答案改错，即 Sycophancy 漂移；二是未保留历史最高分快照，导致第 3 轮退化结果覆盖了第 1 轮优质稿。解法是优先用确定性校验器当 Evaluator，写死细粒度打分项，限制 `max_rounds <= 3` 并输出历史最优版本。
