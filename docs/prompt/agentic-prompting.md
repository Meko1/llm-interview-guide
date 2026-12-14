---
title: "从提示工程到上下文与循环工程：Prompt -> Context -> Loop 演进"
stageId: l3-advanced
trackRole: deep-dive
order: 124
difficulty: 进阶
readingTime: 24 分钟
updated: "2026-12"
prerequisites:
  - text: Prompt 工程总览
    link: /prompt/prompt-engineering
  - text: 上下文工程专题
    link: /agent/context-engineering
  - text: L3-03 上下文工程与记忆系统
    link: /learn/l3-advanced/03-context-and-memory
outcomes:
  - 能够用“Prompt -> Context -> Loop”三层包裹模型清晰回答“提示工程在 Agent 时代的演进”
  - 能够准确区分已确立工程概念（Context Engineering / Harness）与社区实践术语（Loop Engineering / Hermes 式循环），避免概念夸大
  - 能够拆解 ACE（Agentic Context Engineering）的三角色增量 Playbook 机制及其防止上下文塌缩的原理
  - 能够为自改进/自驱循环设计验证信号、预算护栏与防经验投毒（Memory Poisoning）门禁
---

# 从提示工程到上下文/循环工程

::: tip 对应主线章节
系统掌握多步有状态 Agent 的窗口预算、记忆分层与压缩隔离工程实现，请见 **[L3-03 上下文工程与记忆系统](/learn/l3-advanced/03-context-and-memory)** 与 **[L3-06 多 Agent 与编程 Harness](/learn/l3-advanced/06-multi-agent-coding-harness)** 与 **[L4-01 Harness 工程与持续演进](/learn/l4-mastery/01-harness-and-evolution)**。
:::

> **定位与姊妹页分工**：本页从 **Prompt 工程演化视角** 梳理 `Prompt -> Context -> Loop -> Self-Improving Playbook` 的范式跃迁，并对 **ACE、Loop Engineering、Harness Engineering、Hermes 式技能循环** 做成熟度标注与术语消歧。关于 **Write / Select / Compress / Isolate 四大底层操作、Token 预算分配与上下文退化诊断**，详见姊妹页 **[上下文工程（Agent 视角）](/agent/context-engineering)** 与 **[上下文预算与记忆治理手册](/interview/context-engineering-budget-memory-playbook)**。

::: warning 证据边界与术语成熟度说明
本页涉及的部分新词源自 2025–2026 工程博客与最新论文，尚未全部形成统一学术定义。下文统一标注成熟度：**[已确立]**（行业广泛共识）/ **[前沿论文]**（单篇或多篇论文提出，仍在验证）/ **[社区实践词]**（工程博客提法，无严格统一标准）。面试中主动交代成熟度边界是重要加分项。
:::

## 一、2025-2026 演进主线：三层同心圆

2023 年的应用以单轮问答为主，瓶颈在于“怎么写好一段 Prompt”；2025–2026 年当 Coding Agent、Deep Research 与长程工作流成为主流后，系统成败取决于**每一步给模型看什么（Context）**以及**模型如何在外部环境与护栏中持续迭代直到验收集通过（Loop / Harness）**。

```text
┌──────────────────────────────────────────────────────────────────────┐
│  L3: Loop / Harness Engineering（自驱循环、停止条件、验证器、沙箱护栏）   │
│   ┌──────────────────────────────────────────────────────────────┐   │
│   │  L2: Context Engineering（跨轮状态、检索/工具结果、压缩与隔离）  │   │
│   │   ┌──────────────────────────────────────────────────────┐   │   │
│   │   │  L1: Prompt Engineering（局部指令、约束、输出契约）     │   │   │
│   │   └──────────────────────────────────────────────────────┘   │   │
│   └──────────────────────────────────────────────────────────────┘   │
└──────────────────────────────────────────────────────────────────────┘
```

三者**不是替代关系，而是层层包裹**：
- **Prompt Engineering [已确立]**：优化单次调用内的指令清晰度与输出契约（静态、单步）。
- **Context Engineering [已确立]**：把整个上下文窗口视为稀缺工作内存（RAM），在正确时机动态拼入最小充分信息（有状态、跨步）。
- **Loop / Harness Engineering [社区实践词 -> 快速确立中]**：围绕模型构建“目标 -> 执行 -> 外部验证 -> 纠错 -> 终止”的运行时外壳（Anthropic / OpenAI 2025–2026 工程实践的核心关注点）。

## 二、ACE：把上下文当作可进化的 Playbook [前沿论文]

2025 年 Stanford / SambaNova 等提出的 **ACE（Agentic Context Engineering，arXiv:2510.04618）** 针对两个现实痛点：1）传统 Agent 跑完 100 次同类任务仍从零犯同样的错；2）直接让 LLM “总结并重写整份系统提示”会导致 **Brevity Bias（过度简略）** 与 **Context Collapse（上下文塌缩——反复重写后高价值领域细节被抹平成空洞套话）**。

ACE 用三个职责分离的角色维护一份结构化 **Delta Playbook（增量经验手册）**：

```text
任务输入 + 当前 Playbook
   │
   ▼
Generator（执行者）：基于 Playbook 生成解法与工具轨迹
   │  (轨迹 + 外部执行反馈/单测结果)
   ▼
Reflector（反思者）：对比成败原因，提炼原子化策略条目（不直接改全文）
   │  (候选增量条目 delta_items)
   ▼
Curator（策展者）：执行确定性去重、计数（helpful / harmful）与增量合并 ──▶ 更新 Playbook
```

| 维护方式 | 优点 | 核心风险 | 适用场景 |
| --- | --- | --- | --- |
| **人工手改 Prompt** | 可控、可审计 | 慢、难覆盖长尾边界 | 核心安全规则与基础角色 |
| **LLM 全文重写 Prompt** | 实现简单 | **上下文塌缩**（细节在几轮后丢失） | 仅适合一次性离线草稿重构 |
| **ACE 增量条目（Delta Updates）** | 保留细粒度反例、支持按条计数淘汰、可 diff 回滚 | 条目膨胀需定期去重与剪枝 | 垂直领域 Agent（财报/SQL/代码库规约） |

> **关键工程本质**：ACE 并没有修改模型权重（属于**推理期/上下文空间的持续学习**），它把 [Reflexion](/prompt/cot-reasoning) 的临时反思升级为带 `helpful_count` / `harmful_count` 元数据的**结构化增量知识库**，在很多高频变化的业务规约上比反复跑 SFT 更轻量、可解释且可秒级回滚。

## 三、Loop Engineering 与 Harness Engineering [社区实践词]

社区常将“不再由人手写每一步 Prompt，而是给目标与验证标准让 Agent 自驱推进”称为 **Loop Engineering** 或 **Harness Engineering**（如 Coding Agent 反复“改代码 -> 跑单测 -> 读报错 -> 再改 -> 直到绿灯或耗尽预算”）。它与经典 ReAct 同源，但工程重心从“模型输出 `Thought:`”转移到**循环外壳的确定性设计**：

1. **目标与可验证 Done Definition**：明确什么算完成（如 `pytest` 退出码为 0、Schema 校验通过、所有引用可溯源），绝不只靠模型嘴上说“我完成了”。
2. **反空转检测（Doom-Loop Guard）**：当连续 2–3 轮调用相同工具与相同参数、或同一报错指纹重复出现时，强制注入策略切换提示、降级或转人工。
3. **硬预算天花板**：同时锁死 `max_steps`、`max_total_tokens`、`max_wall_time_sec` 与 `max_cost_usd` 四道熔断器。
4. **外置状态与进度文件**：长程循环不依赖对话历史记住全局进度，而是将计划、已完成项与失败记录落盘（类似 `progress.md` / `git diff` / Checkpoint DB），支持跨会话断点续跑。
5. **反馈压缩（Backpressure）**：工具返回 5,000 行全量构建日志会瞬间污染上下文；Harness 应先截断/提取关键报错栈，只喂给模型最相关的 40 行，把完整日志路径留作按需读取。

## 四、Hermes 式自改进技能循环与术语消歧 [社区实践词]

::: tip 面试必做消歧义
在 LLM 生态里 **“Hermes”** 有两个容易混淆的指代：
1. **Hermes 模型系列**：NousResearch 开源的指令微调与 Function Calling 模型家族（如 Hermes 3 / Hermes 4，基于 Llama 等基座训练）。
2. **Hermes 式 Agent 技能循环**：社区描述的一种自改进 Agent 架构（以及同名开源 Agent 实践），核心是把**成功且非平凡的任务轨迹提炼为命名 Skill（`SKILL.md` / 结构化模板）**，后续按情境按需加载并在出现更优解法时迭代更新。
:::

```text
非平凡任务执行成功 (且通过外部验收)
  ├─▶ 提炼触发条件 (When to use) + 确定性步骤 + 避坑清单 ──▶ 写入命名 Skill 草案
  ├─▶ [人工/离线回归门禁] 防止把偶发巧合或危险命令固化为 Skill
  └─▶ 下次命中相似情境 ──▶ 按需注入该 Skill（Progressive Disclosure 渐进披露）
```

这一思想与 Claude Code / Agent Skills 生态的**渐进披露（Progressive Disclosure）**高度一致：启动时只在上下文放极简的“技能名称 + 一句话描述”目录（省 Token、降工具混淆），命中后再按需读入完整指令文件。

## 五、最小可运行示例：带增量计数与防投毒门禁的 Playbook 策展器

```python
from dataclasses import dataclass

@dataclass
class PlaybookRule:
    rule_id: str
    trigger: str
    guidance: str
    helpful: int = 0
    harmful: int = 0
    verified: bool = False  # 必须经外部验证或人工审核才对生产生效

class DeltaPlaybook:
    """最小 ACE 风格增量 Playbook：只做原子增删改，禁止全文重写塌缩。"""

    def __init__(self, max_active_rules: int = 40) -> None:
        self.rules: dict[str, PlaybookRule] = {}
        self.max_active_rules = max_active_rules

    def propose_delta(self, rule_id: str, trigger: str, guidance: str) -> None:
        """Reflector 提出候选增量规则，默认处于未审核隔离态。"""
        if rule_id in self.rules:
            return
        self.rules[rule_id] = PlaybookRule(rule_id, trigger, guidance, verified=False)

    def record_outcome(self, rule_id: str, passed_verifier: bool) -> None:
        rule = self.rules.get(rule_id)
        if not rule:
            return
        if passed_verifier:
            rule.helpful += 1
        else:
            rule.harmful += 1
            # 自动熔断：负面反馈显著高于正面时下线该规则，防错误经验污染
            if rule.harmful >= 3 and rule.harmful > rule.helpful:
                rule.verified = False

    def render_active(self) -> str:
        active = [r for r in self.rules.values() if r.verified]
        active.sort(key=lambda r: (r.helpful - r.harmful), reverse=True)
        lines = [f"- [{r.rule_id}] 当「{r.trigger}」时：{r.guidance}" for r in active[: self.max_active_rules]]
        return "\n".join(lines)
```

## 六、概念全景对照与高频踩坑表

| 概念 | 一句话本质 | 成熟度 | 修改对象 | 核心风险 |
| --- | --- | --- | --- | --- |
| **Prompt Engineering** | 写清单步指令、约束与契约 | [已确立] | 单次调用文本 | 模糊不可测、脆弱易回归 |
| **Context Engineering** | 动态组装与裁剪有限工作内存 | [已确立] | 整窗 Token 分布 | 信息过载、Context Rot、缓存失效 |
| **ACE** | 三角色增量维护可进化攻略 | [前沿论文] | 外部 Playbook 条目 | 条目膨胀、无验证时经验投毒 |
| **Loop / Harness** | 目标 + 工具 + 验证器 + 熔断外壳 | [社区实践词] | 执行控制流 | 死循环烧钱、副作用失控 |
| **Hermes 式技能循环** | 成功轨迹固化为按需加载 Skill | [社区实践词] | 命名技能库 | 固化偶发/危险偏方、版本漂移 |

| 生产踩坑现象 | 根因诊断 | 修复与防护手段 |
| --- | --- | --- |
| **自改进几周后 Agent 反而变笨** | 缺少外部验证器，Reflector 把“歪打正着”或“幻觉归因”写进 Playbook（**Experience Poisoning**） | 所有自动提炼的规则/Skill 默认 `staging` 隔离，**必须过回归集或人工审批**才能 promote |
| **Playbook 越攒越长，Token 账单翻倍** | 只增不删、缺少去重与低效淘汰机制 | 为每条规则维护 `helpful / harmful / last_used` 计数，超上限按效用淘汰或语义聚类合并 |
| **Agent 在自驱循环里反复修同一行报错 15 轮** | 没有 Doom-Loop 指纹检测，模型陷入局部盲区 | 记录 `(tool_name, args_hash, error_hash)`，重复 >= 2 次强制暂停并切换思路或上报 |
| **一次加载 60 个 Skill 全文导致指令互相打架** | 把所有技能塞进常驻 System Prompt | 采用**渐进披露**：常驻仅放标题+触发词，命中后再动态读入对应 `SKILL.md` |

## 七、延伸阅读

- [上下文工程专题](/agent/context-engineering)：Write / Select / Compress / Isolate 四大原语与退化模式
- [上下文预算与记忆治理手册](/interview/context-engineering-budget-memory-playbook)：生产级 Token 分配账本
- [自动化提示优化](/prompt/prompt-optimization)：DSPy / TextGrad 离线编译优化 vs ACE 在线增量演进
- [Agent 记忆系统](/agent/agent-memory)：情景记忆、语义记忆与程序记忆分层
- [工作流 vs Agent](/agent/workflow)：何时用确定性编排，何时开放自驱循环
- [Claude Code 架构与机制](/claude-code/architecture)：工业级 Agent Harness 与渐进披露参考实现

## 八、高频面试追问

**Q1：ACE 的增量 Playbook 更新与 DSPy 自动提示优化有什么区别？**
两者都在免改权重的前提下让系统更强，但机制与时态不同：**DSPy** 是**离线编译期**优化，给定固定训练集与打分指标，搜索最优指令措辞与 Few-shot 组合；**ACE** 强调**运行期/持续迭代的增量积累**，把具体成败轨迹拆成原子策略条目追加/修订进 Playbook，避免全文重写导致的细节塌缩。工程上二者互补：用 DSPy 调基础骨架，用 ACE/Skill 沉淀长尾领域规约。

**Q2：既然有了长上下文（1M–2M tokens），为什么还需要渐进披露和上下文工程？**
窗口“装得下”不等于“注意力用得好”。实测表明随着无关 Token 堆积，模型会出现 **Context Rot（有效召回与推理精度随干扰度下降）**、工具选择混淆、TTFT 延迟上升与账单膨胀。上下文工程追求的是**“高信噪比的最小充分上下文”**，而不是把硬盘全部塞进内存。

**Q3：如果让你给企业客服/研发 Agent 上一套“自动沉淀经验”机制，你怎么防止投毒？**
绝对不允许未经校验的在线自修改直接生效。我会做四道闸门：1）**只从通过确定性验证（单测绿灯/用户确认解决/人工审核）的轨迹提炼**；2）**Prompt 注入清洗**，禁止把外部网页/工单里的原文指令抄进 Playbook；3）**Shadow / 离线回归门禁**，新规则必须在不伤害 golden 集前提下生效；4）**每条规则带版本、来源 trace ID 与 `harmful` 自动熔断开关**，支持一键回滚。

**Q4：怎么区分一个任务该用固定 Workflow 还是开放式 Agentic Loop？**
看两个维度：**路径确定性**与**外部可验证性**。步骤固定、合规要求严格、不容自由发挥的任务（如报销审批、标准 ETL）一律用确定性 Workflow；路径高度依赖中间观察（如排查陌生代码库 bug、跨多源深研）且具备可靠进展/验证信号的任务，才开放受护栏约束的 Agentic Loop。

**Q5：为什么“让 LLM 反复总结并重写整段 System Prompt”容易越写越空洞？**
这就是 ACE 论文强调的 **Brevity Bias 与 Context Collapse**：LLM 在做压缩重写时天生偏好“简洁、通用、听起来正确”的抽象表达（如“注意检查边界条件、保证输出准确”），会迅速丢弃真正救命的**具体反例、特定 API 怪癖与数值阈值**。改用“原子条目列表 + 增量 diff 更新”才能守住长尾细节。

**Q6：面试官追问“Loop Engineering / Hermes Engineering 是新算法吗”，怎么得体回答？**
坦诚定位：**它们不是提出新数学公式的独立算法，而是 2025–2026 工程社区对既有思想的系统化命名与实践总结**——Loop Engineering 是把 ReAct 循环补齐停止条件、验证器与熔断护栏的产品化设计；Hermes 式循环（需与 NousResearch 的 Hermes 开源模型区分）是把 Reflexion / 程序记忆固化为可检索、可更新的命名 Skill。指出边界比神化新词更体现工程判断力。
