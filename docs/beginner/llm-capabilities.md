---
title: "大模型能做什么与不能做什么（能力边界与工程误区）"
stageId: l1-starter
trackRole: deep-dive
order: 104
difficulty: 入门
readingTime: 14 分钟
updated: "2026-12"
prerequisites:
  - text: L1-01 第一性原理与能力边界
    link: /learn/l1-starter/01-mental-model
  - text: 大模型是怎么工作的（直觉版）
    link: /beginner/how-llm-works
outcomes:
  - 准确区分语言模型的舒适区、工具增强区与高风险禁区
  - 使用可量化打分脚本判断业务需求该用普通代码、Prompt、RAG、Workflow 还是 Agent
  - 识别 10 类高频新手误区与 5 类幻觉/迎合失效模式并给出工程对策
---

# 大模型能做什么、不能做什么（能力边界与误区）

> 用好大模型的第一步，是准确划定它**擅长什么、必须外挂工具才能做什么、以及绝不能单独托付什么**。本文作为 [L1-01 第一性原理与能力边界](/learn/l1-starter/01-mental-model) 的入门延伸，面向新手与产品/业务同学补充完整的场景分诊表、误区清单与可运行决策脚本；底层工作直觉见 [大模型是怎么工作的](/beginner/how-llm-works)。

## 一、问题定义与 2025-2026 现状校准

2023 年许多新手低估了大模型（以为它只会闲聊），而 2025–2026 年随着慢思考推理模型（o 系列、DeepSeek-R1）、多模态原生理解与编码 Agent 的普及，另一种极端开始泛滥：**把大模型当成「自带实时数据库、零误差计算器与合法授权员工」的万能黑盒**。

工程上的真实校准如下：

1. **推理变强，不等于事实自动准确**：慢思考模型在数学竞赛、代码调试和多步规划上显著跃升，但面对训练截止日之后的事件或企业私有文档，未接检索时依然会自信编造。
2. **上下文变长，不等于均匀记牢**：128K 到 1M 窗口能装下整份报告，但无关噪音会引发 Context Rot（注意力稀释与中间遗忘），输入成本与首字延迟（TTFT）随之线性或超线性上升。
3. **能调工具，不等于拥有业务权限**：Function Calling 和 MCP 只是让模型输出「调用意图」，真正的身份鉴权、金额上限、幂等控制与写库提交必须由服务端代码把关。
4. **能写流畅解释，不等于没有迎合偏差（Sycophancy）**：经人类偏好对齐的模型容易顺着用户的暗示改口，即使原答案原本正确。

## 二、核心能力矩阵与架构选型对比

把大模型的能力按「原生舒适区 / 工具增强区 / 确定性系统专属区」三层划分，比笼统说「AI 很强」更有指导意义：

| 能力分区 | 典型任务 | 裸模型可靠性 | 推荐工程方案 | 常见翻车原因 |
| :--- | :--- | ---: | :--- | :--- |
| **原生舒适区** | 总结提炼、多语翻译、语气改写、头脑风暴、代码解释 | 高（85–95%） | 单次调用 + 清晰 Prompt Contract | 指令模糊、未定义长度/受众与禁用表述 |
| **结构转换区** | 客服工单分类、合同/简历字段抽取、非结构化转 JSON | 中高（80–92%） | Schema 约束解码 + 缺失填 `null` + 校验重试 | 强制非空逼出幻觉值、枚举定义歧义 |
| **知识密集区** | 企业制度问答、产品售后、法务条款比对、实时新闻 | 低（依赖记忆） | Hybrid RAG（BM25+向量+RRF）+ 强制引用 + 拒答 | 文档脏解析、切分断裂、未做 ACL 权限过滤 |
| **精确计算区** | 财务对账、多位数乘除、日期推算、统计聚合、报表取数 | 低（易口算错） | 代码沙箱 / SQL 受控执行器 / 计算器工具 | 让模型直接用自然语言心算汇总 |
| **多步执行区** | 跨系统查单并退款、代码仓修 Bug 跑单测、竞品深研 | 随步数按 $p^n$ 衰减 | 优先固定 Workflow，必要时有界 Agent + HITL | 步数过长误差累积、无终止条件死循环 |
| **强合规禁区** | 自动转账扣款、独立医疗诊断、无审签法务裁决 | 不可单独托付 | 确定性规则引擎 + 模型仅出草稿与证据 + 人工签发 | 缺少责任主体、越权副作用无法回滚 |

### 幻觉与迎合的五种典型形态

| 失效形态 | 表现示例 | 根因 | 最小工程缓解 |
| :--- | :--- | :--- | :--- |
| **无中生有（Fabrication）** | 编造不存在的论文 DOI、法条编号或 SDK 方法名 | 训练目标奖励流畅续写而非拒答 | 要求引用已检索原文 ID，无证据即拒答 |
| **张冠李戴（Entity Mixing）** | 把 A 产品的保修期安到 B 产品上 | 参数化记忆压缩混淆相似实体 | RAG 召回加元数据过滤与标题上下文 |
| **过时事实（Temporal Drift）** | 用两年前的税率或旧版 API 参数作答 | 预训练语料存在知识截止日期 | 索引写入 `updated_at` / `version` 并优先检索新版 |
| **指令诱导（Leading Prompt）** | 用户问「请列三条支持该伪科学的证据」便照编 | 遵循指令倾向压倒事实核验 | 在 System Prompt 中显式允许并奖励反驳错误前提 |
| **迎合改口（Sycophancy）** | 模型答对后被追问「你确定吗」立刻改成错答案 | RLHF 偏好标注隐含顺从奖励 | 关键核验使用无偏 Rubric 与确定性工具复算 |

## 三、可运行任务分诊脚本（Python 标准库）

在立项前，不要先问「用什么 Agent 框架」，而是把任务属性输入下面这个最小分诊器，决定最低必要复杂度：

```python
from dataclasses import dataclass

@dataclass(frozen=True)
class TaskProfile:
    name: str
    rule_deterministic: bool     # 能否用明确 if/else 或 SQL 表达
    needs_private_or_live: bool  # 是否依赖私有或实时变化事实
    needs_exact_action: bool     # 是否需要精确计算或外部系统读写
    steps_open_ended: bool       # 执行步骤是否无法预先固定
    high_consequence: bool       # 出错是否带来资金/法律/安全后果

def triage_architecture(task: TaskProfile) -> dict[str, object]:
    if task.rule_deterministic and not task.steps_open_ended:
        tier = "Tier 0: 普通确定性程序 / 数据库查询（无需 LLM）"
        gates = ["单元测试", "静态类型检查"]
    elif not task.needs_private_or_live and not task.needs_exact_action:
        tier = "Tier 1: 单次 LLM 调用 + 六槽位 Prompt Contract"
        gates = ["Golden Dataset 抽检", "Output Contract Schema 校验"]
    elif task.needs_private_or_live and not task.needs_exact_action and not task.steps_open_ended:
        tier = "Tier 2: Hybrid RAG + 强制引用与无证据拒答"
        gates = ["Recall@K / MRR", "Citation Validity", "ACL 预过滤"]
    elif not task.steps_open_ended:
        tier = "Tier 3: 确定性 Workflow + 受控工具调用"
        gates = ["Tool Schema 校验", "节点门禁与重试", "幂等键"]
    else:
        tier = "Tier 4: 有界 Agent Harness + MCP 工具 + 沙箱"
        gates = ["max_steps/Token 预算", "轨迹评测与 pass^k", "死循环熔断"]

    if task.high_consequence:
        gates.append("高风险动作人工审批（HITL）与完整审计日志")
    return {"task": task.name, "recommendation": tier, "required_gates": gates}

if __name__ == "__main__":
    samples = [
        TaskProfile("计算订单含税总额", True, False, True, False, True),
        TaskProfile("会议纪要提炼行动项", False, False, False, False, False),
        TaskProfile("员工报销制度问答", False, True, False, False, False),
        TaskProfile("查订单并申请退款", False, True, True, False, True),
        TaskProfile("自主定位并修复线上 Bug", False, True, True, True, True),
    ]
    for item in samples:
        res = triage_architecture(item)
        print(f"{res['task']} -> {res['recommendation']}")
        print(f"  必配门禁: {', '.join(res['required_gates'])}")
```

## 四、新手十大误区与排障清单

| 常见误区 / 线上现象 | 真实根因 | 排查指标 | 最小修复动作 |
| :--- | :--- | :--- | :--- |
| 1. 以为模型什么都知道 | 混淆参数记忆与实时数据库 | 过时事实错误率 | 接入联网搜索或 RAG 知识库 |
| 2. 以为流畅等于真实 | 忽略自回归概率生成本质 | Faithfulness / Citation 命中率 | 强制附原文片段编号，缺证拒答 |
| 3. 让模型口算报表金额 | 缺乏符号运算器 | 数值误差率 | 改由 SQL / Python 沙箱计算后回填 |
| 4. 以为模型默认记得上次对话 | HTTP API 无状态 | 跨轮指代失败率 | 显式管理会话 `messages` 或受控 Memory |
| 5. 指令一句话就怪模型笨 | 隐含约束未显式化 | 人工抽检需求偏差率 | 改写为六槽位 Prompt Contract |
| 6. 把机密原文直接贴进公网聊天 | 忽视数据分级与外发审计 | PII 脱敏拦截数 | 脱敏处理、使用企业零留存 API 或私有化 |
| 7. 一次塞入 10 个目标 | 注意力预算过载 | 子任务遗漏率 | 拆成 Prompt Chaining 分步校验 |
| 8. 盲目相信「接了知识库就零幻觉」 | 召回失败或模型忽略证据 | Recall@K vs Context Utilization | 分开评测检索层与生成层 |
| 9. 以为 `temperature=0` 100% 可复现 | GPU 浮点归约与拼批差异 | 重复运行输出差异率 | 用 Schema 校验和版本血缘兜底 |
| 10. 试了两条满意就上线 | 缺少回归评测集 | 线上 Bad Case 逃逸率 | 先建 30–100 条 Golden Dataset 再迭代 |

::: details 进阶深挖：为什么「过度拒绝（Over-Refusal）」和「安全漏洞」会同时存在？
安全对齐通常在「有用性（Helpful）」与「无害性（Harmless）」的帕累托前沿上权衡。当模型依赖表层关键词特征而非深层意图做拒答判断时，就会同时出现两个极端：对包含敏感词的良性工程问题（如「如何 kill 掉僵尸进程」）误拒，却对经过多轮角色扮演、编码伪装或间接注入包装的真实攻击放行。

因此，生产系统不能只依赖基座模型的内置拒答，必须结合分层策略：输入/输出独立审核模型、RAG 外部内容不可信隔离，以及 Tool Gateway 侧的硬性权限拦截。详见 [大模型安全与对齐](/advanced/safety) 与 [L4-03 安全治理](/learn/l4-mastery/03-security-owasp-governance)。
:::

## 五、延伸阅读与关联实验

- **主线概念主页**：[L1-01 第一性原理与能力边界](/learn/l1-starter/01-mental-model) | [L1-04 把 Prompt 当接口契约](/learn/l1-starter/04-prompt-as-contract)
- **基础入门延伸**：[大模型是怎么工作的（直觉版）](/beginner/how-llm-works) | [大模型零基础入门](/beginner/getting-started) | [领域统一术语表](/meta/glossary)
- **选型与安全深化**：[RAG 基础与流程](/rag/rag-basics) | [AI 工作流 vs Agent](/agent/workflow) | [SLM 与模型分级](/models/slm) | [大模型安全与对齐](/advanced/safety)
- **动手实验**：[Lab 01 API 流式调用与 Prompt 契约](/labs/lab01-api-and-prompt)（实测拒答规则与提示注入隔离）

## 六、高频面试追问

**Q1：用一句话向非技术业务方解释为什么大模型会「一本正经地胡说八道」？**
大模型训练时的核心奖励是「根据上文写出最像人类高质量文本的下一个词」，而不是「去权威数据库核对真伪」。它内部并没有一个按字段精确索引的事实表，也区分不了自己在「回忆高频事实」还是「按模式补全看似合理的细节」，所以必须靠外部证据和人工复核兜底。

**Q2：什么情况下应该果断拒绝用大模型，坚持写普通代码？**
当规则完全明确、输入高度结构化、要求 100% 确定性与可解释性、或延迟/成本预算极低（如毫秒级风控计费、订单金额核算、权限鉴权）时，普通代码与 SQL 在准确率、延迟、成本和审计性上全面胜出。大模型只应处理非结构化意图理解与语言生成环节。

**Q3：减少幻觉的工程手段有哪些？各自的局限是什么？**
按投入从低到高排序：低 `temperature` 采样（只能收敛分布，不能补齐缺失知识）；要求不确定时拒答（仍可能过度拒答或漏拒）；RAG 注入可信证据并要求逐句引用（受限于文档解析与召回质量）；程序化引用核验与工具复算（只覆盖可验证声明）；SFT/RLVR 对齐拒答行为（成本高且存在分布漂移）。没有任何单一手段能把幻觉降到绝对零。

**Q4：同样是答错，如何区分「知识缺失」「召回失败」与「忠实度不足」？**
在 RAG 系统中通过两步切分：先看 Top-K 召回结果里是否包含正确证据。若知识库本身没有该文档，属知识缺失；若库里有但 Top-K 没召回，属检索失败（调分块、混合检索、改写）；若 Top-K 已有明确证据但模型仍答偏或编造，属生成忠实度不足（调 Prompt 约束、重排顺序或换更强模型）。

**Q5：为什么模型在医疗、法务、财务等场景通常以 Copilot 而非全自动 Agent 形态落地？**
因为这些领域单次错误的经济与法律责任远高于人工复核成本，且存在大量未写入文档的上下文判断与合规签发要求。Copilot 把模型定位在「检索证据、起草对比、标注红线」，把最终决策权和签发责任留给持牌专业人员，ROI 与风险最容易平衡。

**Q6：如何应对用户追问导致的模型「迎合改口（Sycophancy）」？**
在多轮评测中加入「正确回答后施加反向质疑」的对抗用例；在系统指令中要求「仅当用户给出新事实或指出明确计算错误时才修正结论，否则重申依据」；对数学、代码、SQL 类结论，强制调用确定性验证器复核后再决定是否修改。
