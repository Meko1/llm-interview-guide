---
title: "大模型学习路线与分岗位面试冲刺指南"
stageId: l1-starter
trackRole: playbook
order: 308
difficulty: 入门
readingTime: 14 分钟
updated: "2026-12"
prerequisites:
  - text: 四阶段学习总纲
    link: /learn/
  - text: 第一性原理与心智模型
    link: /learn/l1-starter/01-mental-model
outcomes:
  - 按自身工程或算法背景选定 L1-L4 起点，制定可量化的周度推进与关卡验收计划
  - 区分 App Dev、RAG/Agent、Infra/Serving、算法/后训练四条岗位轨道的考察权重
  - 将 5 套零依赖 Python 实验与 4 周冲刺节奏组合为可验证的求职交付清单
---

# 大模型学习路线

::: tip 已与新版 L1-L4 学习图主线对齐
本页为面试与求职视角的大模型学习路线总表。查看带前置依赖、交互式关卡自测与完整章节索引的新版主线，请访问 **[四阶段学习总纲（/learn/）](/learn/)**。
:::

> **定位与姊妹页分工**：本页回答“不同背景的人按什么顺序学、对应哪条岗位轨道、面试前 4 周如何冲刺”。具体项目作品集阶梯与简历写法请看 [大模型应用实战路线图](/interview/application-practice-roadmap)；按层速查的问答卡请看 [高频面试题速记](/interview/high-frequency)；完整课程与论文清单见 [学习资源汇总](/interview/resources)。

![大模型应用开发四阶段学习地图](/diagrams/mastery-roadmap-l1-l4.svg)

## 一、问题定义与 2025-2026 面试考察风向校准

2023-2024 年求职市场上，“调通过 API + 搭过 Naive RAG Demo”就能进入终面。进入 2025-2026 年，招聘方对 LLM 岗位的筛选重心已全面转向**可验证的工程闭环与成本安全治理**，单纯背诵框架 API 或模型八卦不再构成区分度。

学习路线的核心矛盾不是“资料不够”，而是“输入顺序错乱”。常见失败路径是跳过 Token 账本、结构化契约和评测基线（EDD），直接堆叠多 Agent 框架或盲目跑 LoRA，导致面试被追问指标口径、失败回退和成本边界时无法自洽。

| 考察维度 | 2024 年常见要求 | 2025-2026 年生产级要求 | 对应站内主线 |
| :--- | :--- | :--- | :--- |
| 接口与输出 | 手写自然语言 Prompt | 六槽位 `Prompt Contract` + `Output Contract` + Schema 校验重试 | L1 / L2-02 |
| 知识检索 | 单路向量 Top-K 演示 | ACL 预过滤 + Hybrid RAG（BM25 / 向量 / RRF）+ 精排 + 溯源校验 | L2-03 / L3-01 |
| 编排与工具 | 自由 ReAct 循环 | `Workflow` vs `Agent` 边界、`Tool Gateway`、MCP / A2A、幂等与审批 | L3-02 / L3-04 |
| 质量保障 | 人工肉眼试几条样例 | `EDD` 回归、`Golden Dataset`、Judge 偏差校准、线上 Trace 回流 | L2-04 / L4-02 |
| 安全与成本 | 靠 Prompt 声明“不要泄露” | `Lethal Trifecta` 防御、三级缓存区分、路由降级与 FinOps 账本 | L4-03 / L4-06 |

## 二、核心机制、架构与选型对比

### 1. 按当前背景选择起点

| 当前背景 | 可快速略过 | 重点投入模块 | 建议周期（周） | 推荐入口 |
| :--- | :--- | :--- | ---: | :--- |
| 后端（Java / Go / Python） | 常规 HTTP / 并发常识 | L2 契约与 RAG + L3 MCP / 框架 + L4 网关 / 安全 / FinOps | 8-12 | [L1-02 Token 与成本](/learn/l1-starter/02-token-context-cost) |
| 在校生 / 应届 / 零基础 | 无 | L1-L4 全链路 + 5 套实验 + `basics/` 底层 + 手撕代码 | 16-24 | [L1-01 第一性原理](/learn/l1-starter/01-mental-model) |
| 前端 / 全栈开发者 | 基础 SSE / UI 流式渲染 | L1 流式 + L2 结构化输出 + L3 上下文工程与编排 | 6-10 | [L1-03 首次调通 API](/learn/l1-starter/03-first-api-streaming) |
| 算法 / 研究背景 | 基础矩阵与注意力推导 | L2 EDD + L3 `Harness` / MCP + L4 持续进化 / 网关 / 安全 | 4-8 | [L2-04 评测驱动开发](/learn/l2-foundation/04-eval-driven-dev) |
| 面试突击（已有基础） | 入门术语 | 岗位能力地图 + 高频速记 + 系统设计 + 排障演练 | 4 | [2026 岗位能力地图](/interview/job-market-2026) |

### 2. 四大目标岗位轨道权重对比

| 能力模块 | App Dev（应用开发） | RAG & Agent 工程 | Infra & Serving | 算法 / 后训练 |
| :--- | ---: | ---: | ---: | ---: |
| 底层架构与数学 | 10% | 15% | 25% | 35% |
| Prompt / 结构化 / 服务化 | 35% | 20% | 10% | 5% |
| RAG / Context / Agent / MCP | 25% | 40% | 5% | 15% |
| 评测 / 安全 / 治理（EDD） | 20% | 20% | 15% | 15% |
| 训练 / 对齐 / 推理容量 | 10% | 5% | 45% | 30% |
| 必刷专属问答页 | [框架与工作流问答](/interview/framework-workflow-qna) | [高频题速记](/interview/high-frequency) | [推理与成本问答](/interview/inference-cost-qna) | [微调与平台问答](/interview/finetuning-platform-qna) |

### 3. 四阶段主线与 5 套零依赖 Python 实验映射

| 阶段 | 建议耗时（周） | 核心主线章节（`/learn/`） | 配套实验（`/labs/`） | 硬性出师验收门槛 |
| :--- | ---: | :--- | :--- | :--- |
| L1 入门 | 1-2 | [L1-01](/learn/l1-starter/01-mental-model) -> [L1-05 关卡](/learn/l1-starter/05-stage-gate-and-project) | [Lab 01 API 与 Prompt 契约](/labs/lab01-api-and-prompt) | 算清多轮 Token 账本；SSE 流式断线可恢复；六槽位 Prompt 含拒答边界 |
| L2 基础 | 3-4 | [L2-01](/learn/l2-foundation/01-internals-for-app-devs) -> [L2-06 关卡](/learn/l2-foundation/06-stage-gate-and-project) | [Lab 02](/labs/lab02-structured-eval) / [Lab 03](/labs/lab03-hybrid-rag) | ACL 预过滤 Hybrid RAG；Golden Dataset 跑出 Recall@K / MRR / nDCG 回归报告 |
| L3 进阶 | 4-6 | [L3-02](/learn/l3-advanced/02-workflows-vs-agents) -> [L3-07 关卡](/learn/l3-advanced/07-stage-gate-and-project) | [Lab 04 Agent 与 MCP 循环](/labs/lab04-agent-mcp-loop) | 用复合误差 $p^n$ 解释选型；手写带预算、死循环检测、审批与幂等键的循环 |
| L4 精通 | 8-12 | [L4-02](/learn/l4-mastery/02-production-evals-judge) -> [L4-07 关卡](/learn/l4-mastery/07-enterprise-architecture-capstones) | [Lab 05 网关与 Judge 校准](/labs/lab05-production-gateway-eval) | 输出企业 ADR；算清 KV 显存、Rogan-Gladen 偏差修正与网关容灾方案 |

### 4. 四阶段逐章主线索引（`/learn/`）

- **L1 入门**：[01 第一性原理](/learn/l1-starter/01-mental-model) -> [02 Token 与成本](/learn/l1-starter/02-token-context-cost) -> [03 首次调通 API 与 SSE](/learn/l1-starter/03-first-api-streaming) -> [04 Prompt 契约](/learn/l1-starter/04-prompt-as-contract) -> [05 L1 关卡验收](/learn/l1-starter/05-stage-gate-and-project)。
- **L2 基础**：[01 应用视角模型底层](/learn/l2-foundation/01-internals-for-app-devs) -> [02 结构化输出](/learn/l2-foundation/02-structured-outputs) -> [03 RAG 核心链路](/learn/l2-foundation/03-rag-fundamentals) -> [04 评测驱动开发](/learn/l2-foundation/04-eval-driven-dev) -> [05 异步流式服务](/learn/l2-foundation/05-service-architecture) -> [06 L2 关卡验收](/learn/l2-foundation/06-stage-gate-and-project)。
- **L3 进阶**：[01 进阶 RAG 与 RAGAS](/learn/l3-advanced/01-advanced-rag) -> [02 Workflow vs Agent](/learn/l3-advanced/02-workflows-vs-agents) -> [03 上下文与记忆](/learn/l3-advanced/03-context-and-memory) -> [04 工具、MCP 与 A2A](/learn/l3-advanced/04-tools-mcp-a2a) -> [05 主流框架选型](/learn/l3-advanced/05-frameworks-comparison) -> [06 多 Agent 与 Coding Harness](/learn/l3-advanced/06-multi-agent-coding-harness) -> [07 L3 关卡验收](/learn/l3-advanced/07-stage-gate-and-project)。
- **L4 精通**：[01 Harness 与持续进化](/learn/l4-mastery/01-harness-and-evolution) -> [02 生产评测与 Judge 校准](/learn/l4-mastery/02-production-evals-judge) -> [03 OWASP 安全治理](/learn/l4-mastery/03-security-owasp-governance) -> [04 微调与后训练决策](/learn/l4-mastery/04-finetuning-and-adaptation) -> [05 推理优化与容量规划](/learn/l4-mastery/05-inference-and-capacity) -> [06 高可用网关与 FinOps](/learn/l4-mastery/06-reliability-observability-finops) -> [07 企业系统设计](/learn/l4-mastery/07-enterprise-architecture-capstones)。

### 5. 四条岗位轨道的 30 / 60 / 90 天交付里程碑

| 岗位轨道 | 第 30 天（能跑通） | 第 60 天（可验证） | 第 90 天（可上线） | 对应专题加厚入口 |
| :--- | :--- | :--- | :--- | :--- |
| App Dev | SSE 流式服务 + JSON Schema 校验重试 | 接入 `Golden Dataset` 回归与断线清理 | 多模型降级、审计日志与单次成本统计 | [应用开发实战](/engineering/llm-app-dev) |
| RAG & Agent | Hybrid RAG + ACL 预过滤 | 状态图编排 + MCP `Tool Gateway` | 幂等写操作、HITL 审批与注入对抗集 | [MCP 深入](/agent/mcp) / [LangGraph](/engineering/langgraph-production) |
| Infra & Serving | 本地/云端跑通 vLLM 或 SGLang | 输出完整 TTFT / TPOT / Goodput 曲线 | 量化门禁、`Prefix Cache` 调优与 TCO 模型 | [推理优化](/inference/inference-optimization) |
| 算法 / 后训练 | 跑通 LoRA / QLoRA 与模板校验 | 完成基座 vs Prompt vs SFT/DPO 消融 | 构建 RLVR/GRPO 验证器与遗忘回归门禁 | [LoRA](/finetuning/lora) / [DeepSeek](/models/deepseek) |

### 6. 5 套零依赖 Python 实验能力覆盖矩阵

| 实验编号 | 离线 Mock | 核心手写逻辑 | 对应高频面试题 |
| :--- | :---: | :--- | :--- |
| [Lab 01](/labs/lab01-api-and-prompt) | 支持 | SSE 增量解析、六槽位 Prompt、Token 计费器 | 多轮上下文费用为何呈平方级增长？ |
| [Lab 02](/labs/lab02-structured-eval) | 支持 | JSON Schema 校验、错误回注重试、EDD Diff | 如何把 Prompt 变更纳入 CI 回归？ |
| [Lab 03](/labs/lab03-hybrid-rag) | 支持 | BM25 + 向量 + RRF + ACL 预过滤 + Recall/MRR | RAG 召回差怎么按层定位？ |
| [Lab 04](/labs/lab04-agent-mcp-loop) | 支持 | Agent 循环预算、死循环检测、审批与 MCP Server | 写操作如何防重复执行与提示注入？ |
| [Lab 05](/labs/lab05-production-gateway-eval) | 支持 | 网关限流/路由/熔断、Rogan-Gladen Judge 校准 | LLM-as-a-Judge 偏差如何量化修正？ |

## 三、可运行代码 / 量化算例与答题框架

下面这段零依赖 Python 脚本根据你的目标岗位轨道、每周可用小时数与当前阶段，输出分阶段工时分配与 4 周冲刺排期检查表，避免“理论学 80% 却零实验交付”的失衡。

```python
from dataclasses import dataclass

@dataclass(frozen=True)
class TrackProfile:
    name: str
    hours_by_stage: dict[str, int]
    required_labs: tuple[str, ...]

TRACKS = {
    "app_dev": TrackProfile(
        "App Dev", {"L1": 12, "L2": 36, "L3": 42, "L4": 24},
        ("Lab01", "Lab02", "Lab03", "Lab04"),
    ),
    "rag_agent": TrackProfile(
        "RAG & Agent", {"L1": 10, "L2": 40, "L3": 60, "L4": 34},
        ("Lab01", "Lab02", "Lab03", "Lab04", "Lab05"),
    ),
    "infra": TrackProfile(
        "Infra & Serving", {"L1": 8, "L2": 24, "L3": 20, "L4": 76},
        ("Lab01", "Lab02", "Lab05"),
    ),
    "post_train": TrackProfile(
        "Algorithm & Post-training", {"L1": 6, "L2": 28, "L3": 24, "L4": 82},
        ("Lab02", "Lab05"),
    ),
}

def plan_schedule(track_key: str, weekly_hours: int, start_stage: str = "L1") -> None:
    profile = TRACKS[track_key]
    order = ["L1", "L2", "L3", "L4"]
    active = order[order.index(start_stage):]
    total_hours = sum(profile.hours_by_stage[s] for s in active)
    # 预留 25% 缓冲用于实验调试、Bad Case 分析与模拟面试
    effective_hours = round(total_hours * 1.25)
    print(f"Track={profile.name} | Start={start_stage} | Weekly={weekly_hours}h")
    for stage in active:
        h = profile.hours_by_stage[stage]
        weeks = h / weekly_hours
        print(f"  {stage}: {h:>3}h ({weeks:>4.1f} weeks)")
    print(f"Total(+25% buffer)={effective_hours}h -> {effective_hours / weekly_hours:.1f} weeks")
    print(f"Required labs: {', '.join(profile.required_labs)}")

if __name__ == "__main__":
    plan_schedule("rag_agent", weekly_hours=12, start_stage="L2")
```

运行输出样例（以有后端基础、从 L2 起步、每周投入 12 小时冲刺 RAG & Agent 岗为例）：

```text
Track=RAG & Agent | Start=L2 | Weekly=12h
  L2:  40h ( 3.3 weeks)
  L3:  60h ( 5.0 weeks)
  L4:  34h ( 2.8 weeks)
Total(+25% buffer)=168h -> 14.0 weeks
Required labs: Lab01, Lab02, Lab03, Lab04, Lab05
```

若每周可投入 20 小时（离职/校招全职冲刺），上述路径可压缩至 **8.4 周**；若仅做 4 周面试突击，则跳过章节通读，直接按下方冲刺表执行。

### 面试前 4 周冲刺时间表（已有工程基础）

| 周次 | 核心任务 | 对应站内材料 | 量化验收标准 |
| :--- | :--- | :--- | :--- |
| 第 1 周 | 定岗摸底与核心概念扫盲 | [2026 岗位能力地图](/interview/job-market-2026)、[高频面试题速记](/interview/high-frequency) | 错题率记录在册，每道错题回溯到 `/learn/` 对应章节 |
| 第 2 周 | 手撕代码与简历项目量化 | [手撕代码题解集](/interview/coding-problems)、[AI 项目实战案例](/engineering/projects) | 独立默写 Attention / RRF / Self-Consistency；每项目备齐 3 组指标 |
| 第 3 周 | 系统设计与线上排障演练 | [应用系统设计](/interview/application-system-design)、[线上排障手册](/interview/application-troubleshooting-playbook) | 20 分钟白板画出 6 层架构，覆盖安全、成本与降级分支 |
| 第 4 周 | 分岗位真题与模拟复盘 | [分岗位真题](/interview/real-questions)、[基础篇问答](/interview/foundation-qna) | 完成 2-3 次计时模拟，单题主回答控制在 90 秒内 |

### 外部经典体系与本站对照

| 外部课程 / 书籍 | 核心侧重 | 本站对应模块 |
| :--- | :--- | :--- |
| Datawhale `llm-universe` / `all-in-rag` | 入门应用与全栈 RAG 实战 | L1 + L2 + L3-01 + Lab 01 / Lab 03 |
| Datawhale `hello-agents` / `happy-llm` | 原生 Agent 与从零构建 LLM | L3 + L4-01 / L4-04 + `basics/` + Lab 04 |
| Maxime Labonne `llm-course` | Fundamentals / Scientist / Engineer | [LLM Course 中文路线图](/interview/llm-course-roadmap) |
| Chip Huyen *AI Engineering* | 选型、评测、RAG/Agent、微调、推理与反馈 | L1-L4 全主线 + `interview/` 生产手册 |
| Anthropic / OpenAI Agent 工程指南 | Workflow 模式、Context Engineering、Harness | L3-02 / L3-03 / L3-04 / L3-06 + L4-01 / L4-02 |

## 四、生产踩坑与面试红线排障清单

| 常见备考/面试症状 | 根本原因 | 可观测信号 / 面试表现 | 最小修正动作 |
| :--- | :--- | :--- | :--- |
| 刷完 50 小时视频仍写不出服务 | 只做被动输入，缺少端到端交付与报错反馈 | 无法手写 SSE 断线重试或 JSON Schema 校验 | 暂停视频，按顺序跑通 `/labs/` 中至少 3 套实验 |
| 简历堆满框架名却无量化指标 | 把 Demo 当项目，未建立 `Golden Dataset` | 被问“召回率多少”“单次请求多少钱”时沉默 | 抽 50-100 条真实样本补跑离线基准与 Latency 分布 |
| 岗位轨道错配（面 Infra 却只讲 Prompt） | 未按目标 JD 拆解能力权重 | 显存账本、Goodput、PD 分离连续答空 | 用上表权重重新分配 60% 时间至核心短板 |
| 一上来微调或堆多 Agent | 忽略 KISS 与基线对照原则 | 说不清为什么不用 Prompt / RAG / 单 `Workflow` | 补一张基线对比表（Prompt vs RAG vs LoRA 成本与效果） |
| 答题冗长发散、抓不住重点 | 缺乏固定答题骨架 | 讲 5 分钟还在铺垫背景，面试官频繁打断 | 强制套用“结论 -> 机制 -> 量化取舍 -> 风险兜底”四步法 |

::: details 进阶深挖：60 秒模拟面试自我介绍与转岗叙事模板
**适用场景**：传统后端 / 算法工程师向 LLM 应用或平台岗位转型，开场 60 秒建立工程可信度。

- **第 0-15 秒（定位与基线）**：“我有 X 年 Java/Python 分布式后端（或 NLP/推荐算法）经验，过去半年专注将 LLM 工程化落地到生产链路，核心覆盖 Hybrid RAG、受控 Agent 与模型网关治理。”
- **第 15-35 秒（代表项目与量化收益）**：“在最近的 Y 项目中，我负责把 PoC 迁入生产：引入 ACL 预过滤与 BM25+向量+RRF 混合检索，将 120 条 Golden Dataset 的 Recall@5 从 0.68 提升到 0.91；通过分级路由与 Prefix Cache 复用，把 P95 TTFT 压到 850 ms 内、单次会话成本降低 42%。”
- **第 35-50 秒（稳定性与安全意识）**：“针对写操作与间接提示注入，我在 `Tool Gateway` 层落地了 Schema 校验、幂等键与人工审批中断，上线后越权执行与重复写入保持为 0。”
- **第 50-60 秒（衔接岗位）**：“今天很期待结合贵司的业务场景，重点交流 RAG 精度治理、Agent 可控性或成本优化相关的问题。”
:::

## 五、延伸阅读与关联实验

- **主线课程**：[四阶段学习总纲](/learn/) | [L1 关卡验收](/learn/l1-starter/05-stage-gate-and-project) | [L2 关卡验收](/learn/l2-foundation/06-stage-gate-and-project) | [L3 关卡验收](/learn/l3-advanced/07-stage-gate-and-project) | [L4 企业系统设计](/learn/l4-mastery/07-enterprise-architecture-capstones)
- **可运行实验**：[实验总览](/labs/) | [Lab 01](/labs/lab01-api-and-prompt) | [Lab 02](/labs/lab02-structured-eval) | [Lab 03](/labs/lab03-hybrid-rag) | [Lab 04](/labs/lab04-agent-mcp-loop) | [Lab 05](/labs/lab05-production-gateway-eval)
- **姊妹面试指南**：[应用实战路线图](/interview/application-practice-roadmap) | [高频面试题速记](/interview/high-frequency) | [2026 岗位能力地图](/interview/job-market-2026) | [学习资源汇总](/interview/resources)
- **入门辅助**：[从零到能做项目手册](/beginner/llm-first-practice-handbook) | [术语速查表](/beginner/glossary) | [必备数学基础](/beginner/math-basics)

## 六、高频面试追问

**Q1：后端工程师转 LLM 应用开发，是否必须先系统推导完反向传播与分布式训练？**  
不需要前置学完。优先掌握 `L1` 到 `L3` 的 Token 成本、SSE 流式治理、结构化输出、Hybrid RAG、权限隔离、`Tool Gateway` 与 `EDD` 回归，先拿到能独立交付生产服务的岗位门槛；底层训练原理在面试 App Dev / RAG 岗时只需达到能解释 KV Cache、量化、LoRA 边界与 Prefill/Decode 延迟差异的程度（见 [L2-01 应用视角模型底层](/learn/l2-foundation/01-internals-for-app-devs)）。

**Q2：算法背景转 Agent / 应用工程，面试官最常质疑什么？**  
最常质疑三点：一是把评测停留在离线静态榜单，缺少线上 Trace 与 Bad Case 闭环；二是忽视权限、幂等、超时、熔断与审计等后端基本功；三是过度倾向“训模型解决一切”，未先做 Prompt / RAG / `Workflow` 基线对照。准备时应重点补齐 `Lab 04` 与 `Lab 05` 的工程证据。

**Q3：没有公司真实的大模型生产项目，如何证明自己不是“纯 Demo 选手”？**  
用“真实约束”替代“虚拟规模”。选一个垂直场景（如企业制度问答或代码 PR 审查），补齐四件套：100 条以上带难度分层的 `Golden Dataset`、可复现的基线与优化后 Diff 报告、压测脚本给出的 TTFT / TPOT / P95 曲线、以及完整的 ACL / 幂等 / 注入拦截测试用例。面试官判断的是工程习惯是否真实，而非 QPS 数字是否夸张。

**Q4：四条岗位轨道里，哪一条在 2026 年竞争相对最理性、最容易体现复利？**  
具备强系统工程能力的 **RAG & Agent 工程**（带权限、评测与 `Harness` 治理）以及 **Infra & Serving**（压测、容量规划、网关与 FinOps）壁垒最稳。纯“套壳调 API + 写 Prompt”的初级岗位已被 AI 编程工具高度压缩；纯后训练算法岗则对数据工程、RLVR 实验算力与顶会/实战履历要求更高。

**Q5：为什么路线图强调用 5 套零依赖 Python 实验，而不是直接上手某一个热门框架？**  
框架 API 每 6-12 个月就会出现破坏性变更，但底层的 SSE 解析、RRF 融合、JSON Schema 重试、Agent 循环状态机、Rogan-Gladen Judge 校准和网关熔断逻辑长期不变。手写一遍最小闭环后，再切到 LangGraph、PydanticAI、Spring AI 或 SGLang 只需几天即可上手，且排查框架黑盒 Bug 时心里有底。

**Q6：只有 2 周突发面试，如何压缩 4 周冲刺计划？**  
砍掉所有泛读，只保留三条高 ROI 主线：前 4 天精修简历上的 1-2 个核心项目，确保每条架构决策都有指标、替代方案与故障复盘；中间 6 天集中刷目标轨道的 1 份高频问答页 + 5 道必考手撕题（Attention、RoPE、RRF、Sliding Window / Rate Limiter、Self-Consistency）；最后 4 天做 2 套系统设计白板演练与 2 次录音自评。

**Q7：自学者如何避免“资料焦虑”，判断自己已经达到可以投简历的门槛？**  
不要等“把所有论文和框架学完”再投递，采用**三项可验证投递门槛**：第一，独立跑通并能口述 `Lab 01` 到 `Lab 04`（Infra 岗加 `Lab 05`）的核心代码；第二，简历上至少有 1 个含 `Golden Dataset` 回归报告、ACL/幂等防护与 TTFT/成本数据的纵深项目；第三，从目标岗位的高频问答页随机抽 10 题，至少 7 题能在 90 秒内给出结构化回答。达标后应边投边面，用真实面试录音反推补漏优先级。

**Q8：新模型和开源框架几乎每周发布，如何维持低噪音的长期跟踪习惯？**  
把信息源分层：日常工作与备考只盯“慢变量”——注意力/KV 显存物理约束、检索评测指标、状态机恢复语义、安全边界与 FinOps 账本；对“快变量”（新模型榜单、新 SDK）每两周花 1 小时读一手技术报告或 Release Notes，只问三个问题：是否改变架构边界、是否显著拉低单位 Goodput 成本、是否需要更新自己的评测基准。
