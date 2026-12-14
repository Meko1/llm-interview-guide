---
title: "AI 工作流 vs Agent：五种编排模式与选型边界"
stageId: l3-advanced
trackRole: deep-dive
order: 166
difficulty: 进阶
readingTime: 16 分钟
updated: "2026-12"
prerequisites:
  - text: L3-02 Workflow vs Agent 主线课
    link: /learn/l3-advanced/02-workflows-vs-agents
  - text: Agent 基础与 ReAct 循环
    link: /agent/agent-basics
outcomes:
  - 准确界定 Workflow 与自主 Agent 的控制流分界线及成本/延迟方差来源
  - 掌握 Anthropic 五种 Augmented-LLM 工作流模式的适用条件、组合方式与护栏设计
  - 能结合复合成功率与单请求账本，给出可量化的编排选型与 Gate 校验方案
---

# AI 工作流 vs Agent：五种编排模式与选型边界

> **定位与姊妹页分工**：本文聚焦 Anthropic 提出的五种 `Workflow` 编排模式与开放式 `Agent` 的选型边界、成本/延迟可预测性及程序化 Gate 设计。若需交互式 `p^n` 复合成功率计算器与主线导学，见 [L3-02 Workflow vs Agent](/learn/l3-advanced/02-workflows-vs-agents)；若需状态机、幂等、Saga 补偿与审批恢复，见 [Agent 工作流工程化](/agent/workflow-engineering)；若需多 Agent 协作拓扑，见 [多 Agent 架构与进阶规划范式](/agent/multi-agent)；若需低代码平台实操与生产治理，分别见 [Dify 与低代码智能工作流](/engineering/dify-workflow) 与 [Dify 与 Coze 工作流生产治理](/agent/dify-coze-workflow-production)。

## 一、问题定义与 2025-2026 现状校准

Anthropic 在《Building Effective Agents》中提出的基础构件是 **Augmented LLM**（挂载检索、工具与记忆的增强模型），并据此划出工程界最核心的分水岭：

- **Workflow（工作流）**：LLM 与工具通过**预定义代码路径**编排，控制流由开发者在部署前写死，模型只在固定节点承担语义理解、分类、抽取或生成。
- **Agent（智能体）**：LLM 在循环中**自主决定**调用哪些工具、执行多少步以及何时停止，控制流由运行时环境反馈动态生成。

一句话概括：`Workflow` 的剧本由开发者预先编写，`Agent` 的剧本由模型在运行时即兴生成。**自主性**是能力上限的来源，也是成本失控、尾延迟膨胀和审计困难的根源。

| 维度 | Workflow（预定义路径） | Autonomous Agent（自主循环） |
| --- | --- | --- |
| 控制流决定者 | 开发者代码 / 规则 / 状态图 | LLM 根据 Observation 动态规划 |
| 成本可预测性 | 高（调用次数与 token 上界可预算） | 低（步数可变，上下文随轮次累积） |
| 延迟分布 | 窄（P95/P50 比值通常可控） | 宽（长尾任务易出现高倍延迟） |
| 调试与回归 | 逐节点单测 + Golden Dataset 回归 | 需全轨迹回放（trace replay）与环境模拟 |
| 典型失败模式 | 单节点抽取/分类错、格式漂移 | 跑偏、死循环、重复工具调用、越权副作用 |
| 适用场景 | 规则明确、强合规、可拆固定步骤 | 路径依赖运行时反馈（如修 Bug、开放调研） |

**2025-2026 工程现状校准**：行业已完成从“万物皆 Agent”向**务实混合架构**的回调。一方面，推理模型（Test-Time Compute）提升了单步规划能力，但思考 token 显著拉高了成本与首字延迟；另一方面，企业核心链路普遍采用 **“确定性 Workflow 外壳 + 局部受预算约束的 Agent 节点”**，将权限、金额阈值、数据脱敏与写操作锁定在代码与 `Tool Gateway` 中，只把真正无法枚举路径的探索步骤交给 Agent。

## 二、核心机制、架构与选型对比

### 1. 五种 Augmented-LLM 工作流模式与自主 Agent

1. **Prompt Chaining（提示串联）**：将任务拆成固定顺序子步骤，每步之间插入**程序化校验门（Gate）**（如 JSON Schema、字段完整性、引用存在性检查），把错误拦截在早期。
   ```text
   输入 -> LLM1 提纲 -> [Gate: 字段与长度校验] -> LLM2 撰写 -> [Gate: 引用核验] -> LLM3 润色 -> 输出
   ```
2. **Routing（分级路由）**：先用轻量分类器（规则 / SLM / 小模型）识别意图或难度，将请求分流至专用 `Prompt Contract` 与差异化模型档位（配合 [SLM 分级路由](/models/slm) 压降简单流量成本）。
   ```text
   输入 -> 分类器(SLM/规则) -+-> 退款审批 Workflow（专用 Prompt + 只读工具）
                             +-> 技术排查 Workflow（RAG + 诊断工具）
                             +-> 常规咨询（小模型直答 + Prefix Cache）
   ```
3. **Parallelization（并行化）**：分为 **Sectioning（分片）**（将长文档拆为独立子块并行处理再汇总，换取端到端延迟下降）与 **Voting（投票）**（同一任务以多视角或多种子并行执行取多数/最优，换取高风险判断的准确率提升）。
4. **Orchestrator-Workers（编排者-工人）**：中心 LLM 在运行时**动态决定**拆解哪些子任务、分派给哪些 worker，并汇总结果。与 Parallelization 的区别在于子任务数量和内容**无法在编码期写死**，是 Workflow 迈向多 Agent Supervisor 拓扑的过渡形态。
5. **Evaluator-Optimizer（评估-优化循环）**：生成模型产出草稿，评估模型依据显式 rubric（或确定性单测/编译器）输出结构化反馈并触发改写。必须同时配置**最大轮数**与**收敛阈值**，防止成本线性上涨而质量停滞。
   ```text
   生成 LLM -> 草稿 -> 评估器(规则/异源 LLM) -> 通过? -> 输出
      ^                                          | 否（带结构化缺陷列表）
      +------------------------------------------+（受 max_rounds 约束）
   ```
6. **Autonomous Agent（自主循环）**：在 `Thought -> Action -> Observation` 闭环中持续调用工具直至满足终止条件，必须配合步数上限、token 预算、沙箱执行、高危动作人工确认与完整 trace 观测。

### 2. 六类模式量化特征对比

| 模式 | 典型 LLM 调用次数 | 关键路径延迟倍增 | 成本方差 | 路径确定性 | 核心工程护栏 |
| --- | ---: | ---: | --- | --- | --- |
| Prompt Chaining | 2 - 5 | 2.0x - 5.0x | 低 | 高 | 步骤间 Schema / 业务 Gate |
| Routing | 2 | 1.2x - 1.5x | 低 | 高 | 置信度阈值 + 兜底默认分支 |
| Parallelization (Sectioning) | 3 - 8 | 1.1x - 1.4x | 低 | 高 | 并发限流 + 分片失败降级 |
| Parallelization (Voting) | 3 - 5 | 1.1x - 1.3x | 低 | 高 | 异构视角 + 明确仲裁规则 |
| Orchestrator-Workers | 4 - 15 | 2.0x - 3.5x | 中 | 中 | 最大子任务数 + Worker 超时 |
| Evaluator-Optimizer | 2 - 8 | 2.0x - 8.0x | 中 | 中 | 客观 Rubric + `max_rounds` |
| Autonomous Agent | 5 - 30+ | 5.0x - 30.0x | 高 | 低 | 步数/费用预算 + 沙箱 + 人审 |

### 3. 选型决策树与实现载体对比

```text
任务流程能否在编码期预先确定？
├── 能，且单次 LLM 调用 + 清晰 Prompt Contract 达标 -> 单次调用（无需编排）
├── 能，多步固定 -> Workflow（按需嵌套 Chaining / Routing / Parallelization / Evaluator）
├── 骨架固定，但子任务数量依赖输入 -> Orchestrator-Workers
└── 路径完全依赖工具与环境实时反馈 -> Autonomous Agent（+ 预算 / 沙箱 / 人审 / Trace）
```

| 维度 | 低代码（Dify / Coze / n8n） | 代码框架（LangGraph / Spring AI） | 原生代码直写 |
| --- | --- | --- | --- |
| 适用阶段 | 业务 PoC、轻量运营流程 | 复杂有环状态机、长任务、强审计 | 逻辑简洁或延迟极度敏感 |
| 核心优势 | 可视化、内置 RAG 与渠道 | 版本可控、可单测、支持回放与审批 | 零框架抽象泄漏、完全可控 |
| 主要风险 | 隐式变量耦合、平台锁定 | 学习成本、框架升级兼容 | 需自建 checkpoint 与观测 |

### 4. 四类程序化 Gate 清单

生产 Workflow 的可靠性主要来自模型节点之间的确定性 Gate，而非更长的系统提示词：

- **输入 Gate**：鉴权、租户识别、必填参数校验、文件 MIME/大小限制、Prompt Injection 启发式检查。
- **中间 Validator**：`Output Contract`（JSON Schema）、引用文档 ID 存在性、SQL 只读 AST 校验、空检索拦截。
- **输出 Gate**：PII 脱敏、敏感词与合规策略、风险免责声明、业务动作字段二次核验。
- **回退路径**：指数退避重试、升级更大模型、改写检索查询、向用户追问澄清、转人工队列或返回部分结果。

## 三、可运行代码与成本/延迟量化算例

下面给出一个零外部依赖的 Python 3.11 样例，演示 **Routing + Prompt Chaining + Gate + 有界 Evaluator-Optimizer** 的组合编排：

```python
from dataclasses import dataclass, field
from typing import Callable, Literal

Route = Literal["faq_slm", "refund_workflow", "escalate_human"]

@dataclass(frozen=True)
class DraftResult:
    answer: str
    citations: list[str]
    score: float
    issues: list[str] = field(default_factory=list)

def route_ticket(text: str) -> tuple[Route, float]:
    lower = text.lower()
    if any(k in lower for k in ("退款", "refund", "扣款")):
        return "refund_workflow", 0.94
    if any(k in lower for k in ("发票", "登录", "密码")):
        return "faq_slm", 0.91
    return "escalate_human", 0.52

def deterministic_gate(draft: DraftResult, allowed_docs: set[str]) -> list[str]:
    errors: list[str] = []
    if not draft.answer.strip():
        errors.append("empty_answer")
    invalid = [c for c in draft.citations if c not in allowed_docs]
    if invalid:
        errors.append(f"hallucinated_citations:{invalid}")
    if len(draft.answer) > 600:
        errors.append("exceeds_max_length")
    return errors

def run_eval_optimize(
    query: str,
    allowed_docs: set[str],
    generator: Callable[[str, list[str]], DraftResult],
    max_rounds: int = 3,
    pass_score: float = 0.85,
) -> dict:
    feedback: list[str] = []
    last_draft: DraftResult | None = None
    for round_idx in range(1, max_rounds + 1):
        draft = generator(query, feedback)
        last_draft = draft
        gate_errors = deterministic_gate(draft, allowed_docs)
        if not gate_errors and draft.score >= pass_score:
            return {"status": "ok", "rounds": round_idx, "answer": draft.answer, "citations": draft.citations}
        feedback = gate_errors + draft.issues
    return {"status": "fallback_human", "rounds": max_rounds, "reason": feedback, "draft": last_draft}

if __name__ == "__main__":
    route, conf = route_ticket("订单重复扣款了，请协助退款")
    if conf < 0.70 or route == "escalate_human":
        print({"status": "handoff_human", "route": route, "confidence": conf})
    else:
        def stub_gen(_q: str, prev_err: list[str]) -> DraftResult:
            if not prev_err:
                return DraftResult("请提交凭证，预计 3 日退回。", ["DOC-999"], 0.80, ["missing_sla"])
            return DraftResult("重复扣款可按政策原路退回，审核周期 1-3 个工作日。", ["DOC-102"], 0.92)
        print(run_eval_optimize("重复扣款退款", {"DOC-102", "DOC-105"}, stub_gen))
```

### 单请求成本与复合成功率量化账本（示例假设）

假设业务单价基线为：**小模型（SLM）** 输入 `USD 0.15` / 输出 `USD 0.60`（每 1M tokens），**大模型（Frontier）** 输入 `USD 2.50` / 输出 `USD 10.00`（每 1M tokens）；暂不计 `Prefix Cache` 折扣，单步模型逻辑正确率假设 $p = 0.95$。

| 编排方案 | LLM 调用结构（输入/输出 tokens） | 估算单次成本 (USD) | 估算 P95 延迟 (s) | 公式推导成功率 |
| --- | --- | ---: | ---: | ---: |
| 大模型单步直答 | 1 次 Frontier (2,500 / 500) | 0.01125 | 3.2 | 95.0% |
| Routing + Chaining (70% 简单流量) | 1 SLM 路由 (800/200) + 70% SLM (1,200/300) + 30% 2x Frontier (2,500/500) | 0.00724 | 4.5 | 88.9% |
| Evaluator-Optimizer (平均 2.2 轮) | 2.2x 生成 (2,500/500) + 2.2x 评估 (1,500/150) | 0.03630 | 11.8 | 98.8% |
| 10 步自主 Agent (上下文线性累积) | 10 次 Frontier (均值 8,000 / 400) | 0.24000 | 28.0 | 59.9% |

注：Routing + Chaining 无 Gate 成功率按 $0.95 \times (0.7 \times 0.95 + 0.3 \times 0.95^2) \approx 0.889$（$88.9$%）估算；Evaluator-Optimizer 按缺陷检出率 $d=0.80$ 且重生成 1 次独立正确估算 $0.95 + 0.05 \times 0.80 \times 0.95 = 0.988$（$98.8$%）；10 步 Agent 按独立串联下界 $0.95^{10} \approx 0.599$（$59.9$%）估算。可见 **10 步自由 Agent 的成本约为 Routing + Chaining 的 33 倍**，而无校验串联成功率显著下降。

## 四、生产踩坑与线上排障清单

| 线上现象 | 根因定位 | 关键观测指标 | 最小修复动作 |
| --- | --- | --- | --- |
| 下游节点频繁报字段缺失或类型错 | 仅靠自然语言要求“输出 JSON”，缺少强约束 `Output Contract` | `schema_valid_rate`、`parse_retry_count` | 启用 Structured Outputs + Pydantic/JSON Schema 校验与失败分支 |
| Evaluator-Optimizer 总是跑满最大轮数 | 评估 Rubric 模糊（如“更专业”）或无收敛阈值，导致无限挑刺 | `avg_eval_rounds`、`max_round_hit_rate` | 改为二元可验证检查项 + 客观代码校验 + `delta_score` 提前终止 |
| 评估器给错误答案打高分 | 生成者与评估者使用同源模型且共享偏见（自我确认偏差） | 抽检人工一致率（Cohen kappa）、`false_pass_rate` | 确定性检查前置（单测/引用核验）+ 异源模型评审 |
| Routing 上线后简单问题反而变差 | 分类器置信度低时强行路由到弱模型，且缺少兜底分支 | `route_confusion_matrix`、`fallback_rate` | 低置信度区间（如 `< 0.75`）默认升级强模型或人工 |
| Voting 并行成本翻 3 倍但质量无提升 | 多次调用温度过低或 Prompt 相同，输出高度同质 | `vote_disagreement_rate`、单请求成本 | 仅在高风险分支启用，注入异构视角或直接换单次强模型 |
| 自由 Agent 误触发重复写操作 | 将有副作用 API 暴露给开放循环，且未隔离幂等与审批 | `duplicate_action_count`、`tool_call_per_run` | 写入动作移出自由循环，改由 Workflow 尾部的审批 + `Tool Gateway` 执行 |

::: details 进阶深挖：复合成功率与确定性 Gate 的数学杠杆 + 面试场景速查
假设一条 $n$ 步串联链路每步基础正确率为 $p$。若在第 $i$ 步后放置一个程序化 Gate，其对错误的检出率为 $d$（$0 \le d \le 1$），检出后最多重试 1 次且重试正确率仍为 $p$，则单步有效正确率提升为：

$$p_{\text{eff}} = p + (1 - p) \cdot d \cdot p$$

代入 $p = 0.95, d = 0.85$，单步有效正确率升至 $p_{\text{eff}} = 0.95 + 0.05 \times 0.85 \times 0.95 \approx 0.9904$。对 $n = 10$ 步链路，端到端成功率从 $0.95^{10} \approx 0.599$（$59.9$%）跃升至 $0.9904^{10} \approx 0.908$（$90.8$%）。这解释了为何**在关键节点补确定性 Gate，ROI 往往远高于盲目更换更贵的大模型**。

常见业务场景选型映射：

| 业务场景 | 推荐编排 | 关键原因 |
| --- | --- | --- |
| FAQ / 制度问答 | RAG + Routing + 固定 Chaining | 流程稳定，核心在检索 ACL 与引用核验 |
| 退款 / 报销审批 | 确定性 Workflow + 少量 LLM 抽取节点 | 强规则、强审计、含资金副作用 |
| 多数据源调研报告 | Orchestrator-Workers | 子主题与来源数量在运行时决定 |
| 复杂代码缺陷修复 | Bounded Agent（Harness 沙箱） | 需根据编译与测试反馈动态探索文件 |

面试一句话模板：“我不会默认上 Agent。先按路径确定性、副作用风险、成本方差和合规审计四个约束做判断：能预定义路径的优先用 `Workflow` 并在节点间放程序化 Gate；只有子任务或路径必须依赖运行时反馈时，才升级到 `Orchestrator-Workers` 或受预算约束的 `Agent`。”
:::

## 五、延伸阅读与关联实验

- 主线课程与交互计算器：[L3-02 Workflow vs Agent](/learn/l3-advanced/02-workflows-vs-agents)
- 工程化状态机与补偿：[Agent 工作流工程化](/agent/workflow-engineering) | [耐久执行与 Checkpoint 工作流](/agent/durable-agent-workflows)
- 多 Agent 与框架对比：[多 Agent 架构与进阶规划范式](/agent/multi-agent) | [L3-05 框架选型对比](/learn/l3-advanced/05-frameworks-comparison)
- 低代码与分级路由：[Dify 与低代码智能工作流](/engineering/dify-workflow) | [Dify 与 Coze 工作流生产治理](/agent/dify-coze-workflow-production) | [SLM 分级路由](/models/slm)
- 动手实验与面试题库：[Lab 04 Agent 与 MCP 工具循环](/labs/lab04-agent-mcp-loop) | [框架与工作流高频问答](/interview/framework-workflow-qna)
- 官方参考：[Anthropic: Building Effective Agents](https://www.anthropic.com/engineering/building-effective-agents)

## 六、高频面试追问

**Q1：Workflow 和 Agent 的本质区别是什么？能否用“有没有调用工具”来区分？**
不能。调用工具是 Augmented LLM 的基础能力，Workflow 同样可以调用数据库、RAG 和外部 API。本质分界线在于**控制流由谁决定**：Workflow 的执行图在部署前由代码确定，Agent 则由模型在运行时根据工具返回动态决定下一步行动与终止时机。

**Q2：什么条件下才应该从 Workflow 升级为自主 Agent？**
需同时满足三个条件：第一，任务路径无法在编码期穷举（如跨仓库修 Bug、开放式根因定位）；第二，环境能提供可验证反馈（测试结果、状态码、日志）；第三，业务能接受较高的成本与延迟方差，并已配齐步数/费用预算、沙箱隔离、人工确认和轨迹观测。

**Q3：Anthropic 五种工作流模式怎么记忆？实际项目中如何嵌套？**
按解决的工程矛盾记忆：拆步骤用 Chaining、分流量用 Routing、降延迟或提稳健用 Parallelization、动态派活儿用 Orchestrator-Workers、按标准迭代改稿用 Evaluator-Optimizer。生产中常嵌套使用：外层 Routing 按意图分流，复杂分支内跑 Chaining，高风险校验节点用 Voting，最终文本再过 2 轮 Evaluator-Optimizer。

**Q4：Evaluator-Optimizer 循环最常见的三个失败模式是什么？怎么防？**
一是标准模糊导致永不收敛，需改成可量化 rubric 并强制设 `max_rounds`；二是生成者与评估者同源导致“自己夸自己”，需优先使用代码/单测校验或异源模型；三是边际收益递减而成本线性飙升，需加早停阈值（如连续两轮缺陷数未下降则直接转人工）。

**Q5：Orchestrator-Workers 和多 Agent 里的 Supervisor 模式有什么区别？**
两者在控制拓扑上同构，都是中心节点动态拆解任务、分派并汇总。工程区别在于 worker 的自治度与上下文隔离：Orchestrator-Workers 的 worker 通常是单步无状态 LLM/工具调用；Supervisor 多 Agent 的 worker 往往具备独立的多步循环、专用工具集和局部 `Context Window`。

**Q6：为什么说 Workflow 里最体现工程能力的是 Gate，而不是 LLM 节点？**
因为 LLM 输出天然具有概率性，仅靠调 Prompt 很难把 10 步串联成功率推高到生产 SLA。输入 Gate、中间 Validator 与输出 Gate 把不确定性拦截在局部节点，把自然语言错误转为结构化错误码，配合重试与降级将单步有效准确率拉升到 99% 以上。

**Q7：2026 年推理模型越来越强，是否意味着 Workflow 会被纯 Agent 彻底取代？**
不会。强推理模型降低了局部规划的失败率，但无法消除**审计确定性、SLA 尾延迟、单位请求成本和最小权限隔离**这四类企业硬约束。即便模型能自主完成 20 步推理，只要流程本身固定（如报销审批、标准 ETL、制度检索），用 Workflow 固化的成本更低、回归更稳、追责更清晰。
