---
title: "推理类提示工程（CoT 全家桶）：原理、搜索变体与推理模型范式转变"
stageId: l2-foundation
trackRole: deep-dive
order: 123
difficulty: 基础
readingTime: 25 分钟
updated: "2026-12"
prerequisites:
  - text: Prompt 工程总览
    link: /prompt/prompt-engineering
  - text: 解码与采样策略
    link: /basics/decoding
  - text: 推理模型与慢思考
    link: /advanced/reasoning-models
outcomes:
  - 能够从固定深度 Transformer 计算图角度解释 CoT 用串行 Token 换有效计算深度的本质
  - 能够准确区分 Zero/Few-shot CoT、Self-Consistency、ToT/GoT、Least-to-Most、Step-Back 与 Self-Refine 的边界与成本
  - 能够解释“无外部反馈的纯自我纠错为何常常失效”以及外部验证器的核心作用
  - 能够在推理模型（o3/R1/Qwen3-Thinking）时代正确调整提示写法与 reasoning_effort 预算
---

# 推理类提示工程（CoT 全家桶）

::: tip 对应主线章节
理解如何将推理提示转化为生产级成本与质量路由策略，请见 **[L2-05 服务架构与路由](/learn/l2-foundation/05-service-architecture)** 与 **[L4-02 生产评测与 Judge 校准](/learn/l4-mastery/02-production-evals-judge)**。
:::

> **定位与姊妹页分工**：本页聚焦 **推理类提示方法的机制、模板、成本算例与推理模型时代的提示范式迁移**。常规结构化提示与 Few-shot 偏置见 [高级提示模式](/prompt/advanced-patterns)；推理模型背后的 RLVR 训练机制见 [推理模型与慢思考](/advanced/reasoning-models)；服务侧 Best-of-N / PRM / MCTS 算力扩展见 [推理时算力扩展](/inference/test-time-scaling)。

## 一、2025-2026 现状校准与第一性原理

### 1.1 为什么“把思考过程写出来”能提升正确率

标准 Decoder-Only Transformer 是一个**固定层数（固定深度 $L$）**的前馈计算图：每吐出 1 个 Token，只执行一次 $O(L)$ 串行计算。让模型读完一道多步算术或代码题后**直接吐出答案**，相当于强迫它在固定电路深度内一次完成任意步数的状态转移（理论研究表明这受限于 $\text{TC}^0$ 复杂度类）。

**Chain-of-Thought（CoT）的本质是把计算深度展开到时间/序列维度**：每生成一个中间推理 Token $z_t$，模型不仅消耗了一次额外前向计算，还把中间状态显式写入 KV Cache（相当于图灵机的外部纸带/草稿纸），供后续所有 Token 注意力读取。

- **推论 1（何时有效）**：只对**需要多步中间状态组合**的任务（数学、逻辑、多跳问答、代码调试、复杂规则核对）有效；对单步事实记忆查询无效，甚至因过度发散引入错误。
- **推论 2（何时无效）**：在参数量过小（未做推理蒸馏）的模型上，中间步骤错误率高，一步错步步错，反而比直接猜答案更差。
- **推论 3（CoT 忠实度警示）**：研究表明模型生成的 CoT 文本**未必 100% 忠实反映其真实内部决策路径**（可能先受偏置影响选定答案，再编造看似合理的推理过程），高风险审计不能把 CoT 当作绝对可信的因果证明。

### 1.2 2025-2026 范式转变：外挂 CoT -> 内化长思考

o1/o3/o4、DeepSeek-R1、Claude Extended Thinking 与 Qwen3-Thinking 通过大规模 [RLVR](/finetuning/frontier-alignment) 把长思维链、回溯、验算与分支切换内化为原生能力，还普遍提供了 **`reasoning_effort`（low / medium / high）或 `thinking_budget`** API 旋钮。因此，提示工程重心已从**“教模型每一步怎么想”**转向**“写清目标、约束、验证标准并控好思考预算”**。

## 二、CoT 全家桶四大分支与对比矩阵

```text
推理类提示方法谱系
 ├── 1. 线性展开 ──▶ Zero-shot CoT / Few-shot CoT / Auto-CoT
 ├── 2. 采样搜索 ──▶ Self-Consistency / Universal SC / ToT (BFS/DFS) / GoT
 ├── 3. 问题分解 ──▶ Least-to-Most / Plan-and-Solve / Step-Back Prompting
 └── 4. 反馈迭代 ──▶ Self-Refine (单回合) / Reflexion (跨回合语言记忆)
```

| 方法 | 核心机制 | 相对 Direct Token 成本 | 串行延迟 | 需外部验证器 | 2026 生产使用频率 | 典型失效场景 |
| --- | --- | ---: | --- | --- | --- | --- |
| **Zero-shot CoT** | 末尾加“逐步推理”触发语 | 2x–4x | 中 | 否 | 中（仅非推理模型） | 简单题过度思考；小模型胡编步骤 |
| **Few-shot CoT** | 给 2–5 条带完整草稿的示例 | 3x–6x | 中 | 否 | 中（非推理复杂规则） | 推理模型上可能干扰原生思维链 |
| **Self-Consistency** | 温度采样 $N$ 条 CoT + 答案多数投票 | $N \times$（常 5x–16x） | 低（可并行） | 否（需可归一） | **高（离线/高价值）** | 开放长文无法精确投票；系统性错觉全票错 |
| **ToT（思维树）** | 每步分支 + 自评打分 + BFS/DFS 回溯 | 15x–50x | 极高 | 强烈建议 | 低（研究/离线规划） | 自评打分不准导致剪掉正确分支 |
| **Least-to-Most** | 先拆由易到难子问题，再递进求解 | 3x–6x | 高（串行） | 否 | 中（组合泛化） | 第一步拆解遗漏关键依赖 |
| **Step-Back** | 先抽象高层物理/业务原理，再解细节 | 2x–3x | 中 | 否 | **高（知识密集题）** | 原理本身选错则全盘跑偏 |
| **Self-Refine** | 生成 -> 批评 -> 修订循环 | 3x–8x | 高 | **决定成败** | **高（代码/SQL）** | 无外部信号时常把对的改错 |
| **Reflexion** | 失败轨迹总结为语言反思写入跨回合记忆 | 4x–12x | 很高 | **必需** | 中（Agent 重试） | 反思归纳错误导致“错误记忆固化” |

### 2.1 三类极易考错的核心机制

- **Step-Back Prompting（退一步提示）**：遇到细节繁杂的领域题（如税收政策计算、物理定律推导、复杂权限判定），先问一句“解决该问题依赖哪些通用原则/条款”，再基于抽出的原则求解，可大幅降低“一头扎进细节丢掉前提”的概率。
- **Universal Self-Consistency（USC）**：传统 Self-Consistency 只能对数字、选择题等可精确归一化的答案投票；USC 把采样出的 $N$ 条开放式回答一起交给裁判 LLM 选出“共识度最高”的一条，扩展到了摘要与代码解释场景。
- **Self-Refine 与“纯自我纠错幻觉”**：Huang et al.（ICLR 2024 *Large Language Models Cannot Self-Correct Reasoning Yet*）明确指出——**在没有外部可验证信号（单测结果、编译器报错、数据库执行结果、工具检索、精确规则校验）时，纯靠同一模型“你确定吗？再检查一遍”往往收益为负**，模型经常在质疑提示下把原本正确的答案改成错的（谄媚/动摇）。一旦接入确定性外部反馈，Self-Refine / Reflexion 收益立竿见影。

## 三、常规模型 vs 推理模型提示写法对照

| 维度 | 常规非推理模型（Chat / Flash） | 推理模型（o3 / DeepSeek-R1 / Qwen3-Thinking） |
| --- | --- | --- |
| **推理引导** | 需要显式“先分析步骤再给结论”或 `reasoning` 字段 | **不要**手写“一步步思考”或强行规定中间草稿格式 |
| **Few-shot 示例** | 2–5 条带 CoT 示例通常显著提分 | 优先 **Zero-shot**；仅在输出格式/业务口径极特殊时给 1–2 条精简例 |
| **输入信息重心** | 既要给目标，也要帮它拆解子步骤 | 聚焦**目标、硬约束、边界条件、评判标准**，把拆解权交还模型 |
| **解码参数** | 低温度 `0.0–0.2` 稳住推理 | 遵循官方建议（部分闭源 API 锁定温度；R1 推荐 `temperature=0.6` 防复读） |
| **成本/延迟控制** | 靠 `max_tokens` 与 Prompt 简洁度 | 靠 **`reasoning_effort` / `thinking_budget`** 动态按题分流 |
| **多轮历史拼接** | 保留完整助手回复即可 | 多数厂商建议**剥离历史轮次的内部 thinking 块**，仅保留最终答复（Tool Use 同轮内除外） |

## 四、可运行算例：Self-Consistency + 置信度早停（Adaptive Consistency）

朴素 Self-Consistency 对简单题和难题一律采样 $N=15$ 次，浪费 60% 以上算力。工程上常用 **Adaptive Consistency（早停多数投票）**：每采样 1 条检查当前领跑答案是否已达到绝对领先（如前 3 条全一致直接返回），平均成本可砍半而准确率几乎无损。

```python
from collections import Counter
from typing import Callable

def adaptive_self_consistency(
    sample_fn: Callable[[], str],
    normalize_fn: Callable[[str], str],
    min_samples: int = 3,
    max_samples: int = 11,
    consensus_ratio: float = 0.75,
) -> dict:
    """带早停机制的 Self-Consistency 采样投票。"""
    votes: Counter[str] = Counter()
    raw_answers: list[str] = []

    for step in range(1, max_samples + 1):
        raw = sample_fn()
        norm = normalize_fn(raw)
        raw_answers.append(raw)
        votes[norm] += 1

        top_ans, top_cnt = votes.most_common(1)[0]
        remaining = max_samples - step
        second_cnt = votes.most_common(2)[1][1] if len(votes) > 1 else 0

        # 早停条件 1：达到最小采样数且高一致性；条件 2：数学上已不可能被反超
        if (step >= min_samples and top_cnt / step >= consensus_ratio) or (
            step >= min_samples and top_cnt > second_cnt + remaining
        ):
            return {
                "answer": top_ans,
                "samples_used": step,
                "confidence": round(top_cnt / step, 3),
                "early_stopped": step < max_samples,
            }

    top_ans, top_cnt = votes.most_common(1)[0]
    return {
        "answer": top_ans,
        "samples_used": max_samples,
        "confidence": round(top_cnt / max_samples, 3),
        "early_stopped": False,
    }
```

## 五、常见踩坑与排障表

| 现象 | 常见根因 | 排查定位方式 | 修复方案 |
| --- | --- | --- | --- |
| **简单分类加了 CoT 后准确率反降 3%** | 模型过度解读字面含义，给简单直觉题强行附会例外条件 | 对比 Direct vs CoT 在“简单/困难”两档切片得分 | 按复杂度路由：简单题 Direct + 小模型，多步题再开 CoT |
| **推理模型 `max_tokens` 耗尽，输出为空** | `max_tokens` / `max_completion_tokens` 同时包含 thinking token 与正文，思考把额度吃光 | 检查响应 `finish_reason == "length"` 与 `reasoning_tokens` | 调大总输出上限，并显式设置 `thinking_budget` / `reasoning_effort` |
| **Self-Consistency 采样 10 次全是一模一样的错答** | `temperature` 设成 `0.0`（退化为重复贪心）或存在系统性知识盲区 | 检查 $N$ 条路径的唯一文本占比 | 调高 `temperature=0.6–0.8` 保证路径多样性；若是知识盲区则改上 RAG/工具 |
| **纯 LLM Self-Refine 越改越差（Flip Rate 高）** | 缺少外部验证器，“再检查一遍”诱导模型怀疑正确初稿 | 分别统计 `错->对` 与 `对->错` 翻转次数 | 接入代码执行/SQL/SymPy/规则校验器；无外部信号时取消盲目二次反思 |
| **ToT 搜索延迟 40 秒、单题账单飙升** | 分支因子 $b$ 与深度 $d$ 呈 $b^d$ 指数膨胀且节点评估串行 | 打印每层扩展节点数与 Token 账单 | 线上严禁裸跑 ToT；改用**原生推理模型**或 **Best-of-N + 轻验证器** |
| **DeepSeek-R1 类开源推理模型陷入中英文循环复读** | 温度过低（0.0）、重复惩罚设错或塞入了复杂 System Prompt 干扰 | 复现样例查看 `<think>` 内首次重复位置 | 按官方建议设 `temperature=0.6, top_p=0.95`，指令精简放 `user` 段 |

::: details 隐藏 CoT（Scratchpad）与用户可见体验平衡
在面向终端用户的产品中，把 500 字杂乱中间草稿直接吐在主对话框会拉低可读性，且可能暴露内部业务规则。常见工程做法是：1）用 `<scratchpad>...</scratchpad>` 与 `<answer>...</answer>` 分段，流式阶段仅把 `<scratchpad>` 渲染到可折叠的“思考过程”状态条，或服务端过滤后只推 `<answer>`；2）用 Structured Output 把 `reasoning` 字段留作内部审计日志，前端只呈现 `result`。注意：**流式过滤时首字可见延迟（有效 TTFT）会变长**，需配阶段进度提示。
:::

## 六、延伸阅读

- [推理模型与慢思考](/advanced/reasoning-models)：o1/o3/R1 如何通过 RLVR 内化长思维链
- [推理时算力扩展（Test-Time Scaling）](/inference/test-time-scaling)：Best-of-N、PRM、ORM 与服务侧路由
- [高级提示模式与工程技巧](/prompt/advanced-patterns)：JSON 字段顺序、Few-shot 偏置与防幻觉
- [Agent 记忆系统](/agent/agent-memory)：Reflexion 反思记忆如何沉淀为长期经验
- [Test-Time Compute 预算路由手册](/interview/test-time-compute-budget-routing-playbook)：按题难易动态分配思考预算

## 七、高频面试追问

**Q1：用第一性原理讲清 CoT 为什么有效？为什么对简单事实题没用？**
Transformer 层数固定，单次前向计算深度有限。CoT 通过生成中间推理 Token，把原本必须在一次前向里硬算完的多步状态转移展开成多次串行前向，并用 KV Cache 充当可读写的外部草稿纸。简单事实查询（如“法国首都是哪”）本质是参数化键值查找，不需要多步中间计算，强行展开反而引入额外噪声与漂移机会。

**Q2：CoT 输出的推理过程完全可信吗？能不能拿来做合规审计证据？**
不能单独作为因果证明。多项可解释性研究发现，CoT 存在**不忠实（Unfaithful CoT）**现象：当输入被植入隐蔽暗示（例如选项顺序偏置或权威诱导）时，模型实际按暗示选了答案，却在 CoT 中只字不提该暗示，反而编造一套逻辑自洽的合理化解释。合规审计必须依赖**可核验的外部引用摘录与确定性工具执行日志**。

**Q3：为什么“无外部反馈的自我纠错（Self-Refine）”在推理任务上经常适得其反？**
因为“发现自己算错了”和“一开始就算对”往往需要同等级别的推理能力。当 prompt 反复追问“请找出错误并修改”时，经过偏好对齐（偏向顺从用户）的模型倾向于假设初稿有错，从而把原本正确的答案改错（`对->错` 翻转率超过 `错->对`）。只有引入**信息不对称的外部验证器**（单测、编译器、检索、计算器）时，迭代修正才稳定为正收益。

**Q4：Self-Consistency 成本太高，线上怎么优化？**
三条常用手段：1）**Adaptive Consistency（早停）**——前 3 次全票一致直接返回，把高采样留给分歧大的难题；2）**难度路由**——先由轻量分类器或首轮生成熵/置信度判断是否需要触发多采样；3）**KV Cache 前缀复用**——同 prompt 的 $N$ 条采样通过 `n=N` 参数在单次 Prefill 后并行 Decode，只付 1 份输入计算成本。

**Q5：为什么不建议把推理模型上一轮的内部 thinking token 全量拼回下一轮对话？**
首先，thinking 块通常比最终答复长 3–10 倍，多轮累积会迅速撑爆上下文并放大成本；其次，thinking 中包含大量被模型自己否决的错误尝试与死胡同，带入下一轮容易造成上下文干扰（Distraction）。例外是在**单轮连续多步 Tool Calling 期间**，保留同轮 thinking 有助于维持连贯规划（如 Claude interleaved thinking / DeepSeek 规范）。

**Q6：面对一道“模型做不对的复杂业务规则题”，你按什么顺序选用 CoT 变体？**
先排查是否缺少知识/规则歧义（补全规则 + `evidence` 前置）；若是非推理模型且多步算错，先试 **Zero-shot / 2-shot CoT**；若在高层原则上频繁跑偏，加 **Step-Back**；若有明确代码/公式/规则校验器，接 **工具执行 + Self-Refine**；若属于高价值离线批处理且答案可归一化，叠 **Adaptive Self-Consistency**；线上高频难题则直接评估升级到**带 `reasoning_effort` 预算控制的推理模型**。
