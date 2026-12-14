---
title: "微调范式（SFT / PEFT）：方法选型、数据工程与排障"
stageId: l4-mastery
trackRole: deep-dive
order: 131
difficulty: 进阶
readingTime: 26 分钟
updated: "2026-12"
prerequisites:
  - text: L4-04 微调与后训练决策
    link: /learn/l4-mastery/04-finetuning-and-adaptation
  - text: 自回归训练与 Causal LM
    link: /basics/autoregressive-training
  - text: 预训练全流程
    link: /pretraining/pretrain
outcomes:
  - 能够准确区分全参微调、LoRA、QLoRA、DoRA 与 Prefix-Tuning 的显存开销、表达上限与推理特性
  - 能够按照 LIMA 原则治理 SFT 数据多样性、格式一致性与 Chat Template，杜绝模板错位故障
  - 能够正确实现多轮对话的 Assistant-Only Loss Masking 与带块对角掩码的序列打包
  - 能够识别不应微调的反模式场景，并按五层排障法定位微调失效根因
---

# 微调范式（SFT / PEFT）

::: tip 对应四阶段主线
从应用架构师视角评估「何时该微调，何时该留在 Prompt / RAG」，并打通 SFT / LoRA / DPO / GRPO / RLVR 全景，请见 **[L4-04 微调与后训练决策](/learn/l4-mastery/04-finetuning-and-adaptation)**。
:::

> **定位与姊妹页分工**：本页是 **SFT（监督微调）与 PEFT（参数高效微调）方法总纲**的 Concept Home，覆盖全参 vs PEFT 选型、LIMA 数据质量原则、Assistant-Only Loss Masking、对话模板坑与微调边界。LoRA 矩阵推导与 `aLoRA` 细节见 [LoRA / QLoRA 详解](/finetuning/lora)；偏好对齐与在线 RL 见 [偏好优化方法全景](/finetuning/preference-optimization) 与 [前沿对齐技术](/finetuning/frontier-alignment)；工具链与显存核算见 [微调训练工具链实战](/finetuning/training-frameworks)。

## 一、2025-2026 现状与核心问题

在现代大模型生命周期中，[预训练](/pretraining/pretrain) 产出只会做下一 Token 续写的 Base 模型，**SFT 是把基座塑造成指令遵循、结构化输出与工具调用执行体的核心阶段**。同时，理解以下正交关系是避免概念混淆的前提：

- **SFT（Supervised Fine-Tuning）定义"训什么目标"**：用 `(指令/多轮上下文, 期望回复)` 样本做有监督交叉熵训练。
- **Full FT vs PEFT 定义"动哪些参数"**：SFT 既可以用全参微调执行，也可以用 LoRA、QLoRA、DoRA 等 PEFT 方法执行。

2025-2026 年生产实践中，真正决定微调成败的早已不是"能不能把训练脚本跑通"，而是三个高频工程问题：**何时根本不该微调**、**SFT 数据与 Chat Template 是否被隐蔽污染**，以及**如何只对助手回复算 Loss 并在多轮打包时避免跨样本注意力泄漏**。

## 二、Full Fine-Tuning vs PEFT 全景对比

| 方法 | 核心机制 | 可训练参数占比 | 7B 训练显存 (BF16) | 推理额外延迟 | 灾难性遗忘风险 | 2026 生产选型建议 |
| --- | --- | ---: | ---: | ---: | --- | --- |
| **Full FT（全参微调）** | 更新全部权重参数 | 100.00% | ~115–130 GiB | 0 ms | 高 | 数据 >= 数万条、跨分布 CPT/深度行为重塑、算力充足 |
| **LoRA** | 冻结主权重，全线性层加低秩旁路 $BA$ | 0.20%–1.50% | ~18–24 GiB | 0 ms（可合并） | 低 | **绝大多数业务微调的默认首选**，支持多租户热加载 |
| **QLoRA** | 4-bit NF4 冻结基座 + BF16 LoRA 旁路 | 0.20%–1.50% | ~10–14 GiB | 0 ms（反量化合并后） | 低 | 单卡显存受限、快速 PoC 验证或 32B/70B 低成本微调 |
| **DoRA** | 分解权重为幅值向量 + 方向低秩更新 | 0.22%–1.60% | ~20–28 GiB | 0 ms（可合并） | 低 | 低秩下标准 LoRA 欠拟合、希望逼近 Full FT 表达力时 |
| **Prefix-Tuning** | 每层注意力前拼接可学习虚拟 KV 前缀 | 0.05%–0.50% | ~16–22 GiB | 占有效上下文长度 | 极低 | 历史意义大于生产，因挤压有效 Context 且收敛逊于 LoRA |
| **Adapter（串行瓶颈）** | Transformer 层间串联小型降维/升维 MLP | 0.50%–3.00% | ~20–26 GiB | +5%–15% 串行开销 | 低 | 无法数学合并进主权重，生产基本已被 LoRA 取代 |

> **关键演进**：2025-2026 年生产界几乎已收敛为三条主力路径——**高预算大规模数据用 Full FT，绝大多数企业定制与多租户用 LoRA / DoRA，低显存起步用 QLoRA**；Prefix-Tuning、P-Tuning v2 与串行 Adapter 已退居特定研究或存量维护场景。

## 三、SFT 数据工程：LIMA 原则、格式一致性与模板排雷

### 3.1 LIMA 假说与"多样性 vs 体量"

LIMA（*Less Is More for Alignment*）提出的**浅层对齐假说（Superficial Alignment Hypothesis）**指出：大模型绝大部分事实知识与基础推理能力已在预训练阶段获得，SFT 的本质不是往权重里硬灌新百科，而是**激发并校准模型在特定风格、格式与任务范式下的表达分布**。

生产数据配方的三条量化经验：
1. **质量与多样性优先于盲目堆量**：1,000–5,000 条覆盖真实边界、经专家核验的多样化轨迹，效果常显著优于 100,000 条同质化低质爬取样本。
2. **格式强一致性（Schema Consistency）**：若目标业务需要严格 JSON、固定章节模板或确定性 Function Calling 参数，训练集内部必须 **100% 统一字段命名、空值约定与拒答话术**。只要混入 5%–10% 格式飘移的脏样本，线上解析失败率就会成倍放大。
3. **混入通用与拒答回放**：纯窄域业务数据训练极易破坏底座指令遵循，建议固定混入 **10%–30% 通用指令与安全拒答 Replay 样本**。

### 3.2 对话模板（Chat Template）四大隐蔽故障

Chat Template 是 SFT 线上翻车的头号元凶，本质在于训练与推理的特殊 Control Token 不一致：

- **模板错配**：例如用 Llama-3 的 `<|start_header_id|>` 模板去训 Qwen2.5（期望 `<|im_start|>`），导致模型无法识别角色切换边界。
- **EOS / EOT 缺失或误掩码**：对话结束符（如 `<|im_end|>` 或 `<|eot_id|>`）若未纳入 Loss 计算，模型上线后无法学会何时停止生成，出现无限续写甚至自己扮演下一轮 `user` 提问。
- **System Prompt 与思考标签不一致**：推理模型（含 `<think>` / `</think>` 区间）若训练样本把思考标签写错位置或直接丢弃，会破坏模型推理切换机制。
- **多轮工具调用角色漂移**：`tool` 返回的 JSON 观察结果若错误标成 `assistant` 角色，模型会学会"自己伪造工具返回值"而不是等待外部执行。

### 3.3 Assistant-Only Loss Masking 与序列打包

在多轮对话 SFT 中，标准交叉熵损失必须**仅在 `assistant` 生成的回复 Token（含对应的轮次结束符）上计算**，将 `system`、`user` 及 `tool` 返回的标签全部置为 `-100`（PyTorch `CrossEntropyLoss(ignore_index=-100)` 的默认忽略值）。若对用户输入算 Loss，模型会把宝贵容量浪费在拟合用户提问的口语噪声甚至复读 Prompt 上。

以下给出一个可直接运行的 Python 示例，演示多轮对话的精确 Assistant-Only Loss Masking 逻辑与边界校验：

```python
from typing import List, Dict, Tuple

IGNORE_INDEX = -100

def build_assistant_only_labels(
    turns: List[Dict[str, str]],
    encode_fn,
    role_prefix_ids: Dict[str, List[int]],
    turn_end_ids: List[int],
) -> Tuple[List[int], List[int]]:
    """构造多轮对话的 input_ids 与 labels，仅对 assistant 回复与结束符计算 Loss。"""
    input_ids: List[int] = []
    labels: List[int] = []

    for turn in turns:
        role = turn["role"]
        prefix = role_prefix_ids[role]
        content_ids = encode_fn(turn["content"])

        # 1. 角色前缀 token 永远不计算 Loss
        input_ids.extend(prefix)
        labels.extend([IGNORE_INDEX] * len(prefix))

        # 2. 正文与轮次结束符：仅 assistant 轮次保留真实标签，确保学会生成与停止
        turn_body = content_ids + turn_end_ids
        input_ids.extend(turn_body)
        if role == "assistant":
            labels.extend(turn_body)
        else:
            labels.extend([IGNORE_INDEX] * len(turn_body))

    assert len(input_ids) == len(labels), "input_ids 与 labels 长度必须严格一致"
    assert any(x != IGNORE_INDEX for x in labels), "样本缺少有效监督信号，全为 -100 会导致 NaN"
    return input_ids, labels

# 简易词表与自测验证
vocab = {"<sys>": 1, "<usr>": 2, "<ast>": 3, "<tool>": 4, "<end>": 5}
def mock_encode(text: str) -> List[int]:
    return [100 + (ord(ch) % 50) for ch in text]

sample_turns = [
    {"role": "system", "content": "严守JSON格式"},
    {"role": "user", "content": "查北京天气"},
    {"role": "tool", "content": '{"temp":22}'},
    {"role": "assistant", "content": '{"city":"北京","temp":22}'},
]
prefixes = {"system": [1], "user": [2], "tool": [4], "assistant": [3]}
ids, lbls = build_assistant_only_labels(sample_turns, mock_encode, prefixes, [5])
supervised_tokens = sum(1 for x in lbls if x != IGNORE_INDEX)
print(f"total_tokens={len(ids)}, supervised_assistant_tokens={supervised_tokens}")
```

> **多样本打包（Sequence Packing）强制约束**：为了把短样本拼满 `4096/8192` 上下文以提升 GPU 利用率，启用 Packing 时必须使用**块对角注意力掩码（Block-Diagonal Attention Mask）并重置每条样本的 `position_ids`**（如 FlashAttention `varlen` 机制）。朴素拼接会让后一条样本跨边界看到前一条对话，引入严重交叉污染。

## 四、何时绝对不要微调

盲目微调是企业 AI 项目最常见的沉没成本来源。完整的 ROI 评估框架、五条准入门禁与月度 TCO 算账请直接查阅 **[L4-04 微调与后训练决策](/learn/l4-mastery/04-finetuning-and-adaptation)**。出现以下五种信号时，应立刻放弃微调：

1. **短板是高频变动的事实或私有权限文档**：例如每日变动的价目表、库存、法条修订或按部门隔离的内部制度——这属于 [RAG 检索增强](/rag/rag-basics) 职责，微调无法追溯来源且无法做行级权限隔离。
2. **还没有建立 Golden Dataset 与基线**：未用前沿模型 + [Prompt 工程](/prompt/prompt-engineering) + RAG 跑出可量化 Baseline 就开训，根本无法判断微调究竟是提效还是倒退。
3. **业务需求仍在周级剧烈变化**：每改一次产品定义就要重洗数据、重训与全量回归，微调迭代周期会拖垮产品节奏。
4. **调用量极低导致运维税倒挂**：日均仅数千次请求时，商用 API 配合前缀缓存的总费用远低于自建 GPU 推理集群、重训与 MLOps 人力摊销。
5. **需要确定的数学计算或外部状态校验**：精确财务核算、日期校验、库存扣减应交给代码沙箱与工具调用，而非靠 SFT 让模型死记算术结果。

## 五、五层排障清单（数据 -> 模板 -> 训练 -> 评估 -> 上线）

当微调结果不如预期时，严禁盲目乱调学习率，应严格按自上而下五层定位：

| 故障现象 | 所属排查层 | 高频根因 | 验证与修复动作 |
| --- | --- | --- | --- |
| **输出复读 Prompt 或停不下来** | 模板与掩码层 | 训练推理 Chat Template 不一致，或 `<end>` 结束符被错误置为 `-100` | 打印一条解码后的 `labels != -100` 文本，核验是否精准覆盖回复 + 结束符 |
| **Train Loss 正常降但业务无提升** | 数据层 | 样本同质化、蒸馏答案冗长跑偏，或样本分布偏离线上真实查询 | 人工抽检 100 条高 Loss 与低 Loss 样本；清洗低信噪比语料并补足难例 |
| **Eval Loss 先降后升** | 训练超参层 | Epoch 过多（>3 轮）、学习率过大、LoRA Rank 过高导致过拟合 | 立刻 Early Stop；下调 LR 与 Epoch；加 `dropout = 0.05` 并扩充验证集 |
| **JSON 或工具参数偶发漂移** | 数据 + 上线层 | 训练集内多套 Schema 混用，或 `tool` 返回内容未做 Loss Mask | 统一清洗数据 Schema；上线叠加结构化约束解码与校验重试（见 [结构化输出](/engineering/structured-output)） |
| **专有任务达标但通用能力崩塌** | 数据配比层 | 纯业务数据训练缺少 Replay，引发灾难性遗忘 | 混入 10%–30% 通用指令与安全样本；切回 LoRA 并强制执行通用能力门禁 |
| **Loss 突然飙升或变为 NaN** | 训练算子层 | 误用 `fp16` 溢出、单条超长脏样本全被截断致 `labels` 全为 `-100` | 切换 `bf16`；过滤截断后无监督 Token 的样本；设置 `max_grad_norm = 1.0` |

::: details 深度拆解：为什么"截断导致全 -100 标签"会直接引爆 NaN Loss
在设置了 `cutoff_len = 2048` 的 SFT 流水线中，如果某条长文档样本的 `system + user` 提示词本身就已经达到 2,200 Token，朴素右截断会直接把整段 `assistant` 回复全部切掉。此时该样本送入模型后的 `labels` 向量全部为 `-100`。

在部分分布式训练框架中，若某个 Micro-Batch 恰好只包含这类全忽略样本，有效 Token 计数分母为 `0`，交叉熵均值计算产生 `0 / 0 = NaN`，随后反向传播在一次 All-Reduce 中瞬间污染全部权重或触发连续梯度跳过。

**生产级预防清单**：
1. 在数据预处理阶段直接统计每条样本的 `len(prompt_ids)` 与 `len(response_ids)`，对超长样本做智能裁剪或单独路由至长上下文分桶，绝不静默右截断回复区。
2. 在 DataLoader 侧强制断言 `valid_label_tokens > 0`，将异常样本记入死信日志并剔除。
3. 若必须启用多样本 Packing，务必启用框架原生的 `neat_packing` / FlashAttention `cu_seqlens` 变长掩码，避免手工拼接破坏注意力隔离。
:::

## 六、延伸阅读

- [L4-04 微调与后训练决策](/learn/l4-mastery/04-finetuning-and-adaptation)：何时不该微调的完整决策树与回本测算
- [LoRA / QLoRA 详解](/finetuning/lora)：低秩矩阵数学、DoRA、`aLoRA` 与多适配器部署
- [偏好优化方法全景](/finetuning/preference-optimization)：SFT 之后如何用 DPO / IPO / KTO / ORPO / SimPO 对齐偏好
- [微调训练工具链实战](/finetuning/training-frameworks)：LLaMA-Factory、Unsloth、TRL 实操配置与显存估算
- [垂直领域专家模型实战](/finetuning/domain-expert-model)：医疗/金融/法律/代码四大行业端到端配方
- [注意力掩码与 Padding](/basics/masks-padding)：块对角掩码与变长序列计算机制

## 高频追问

**Q1：SFT 和 PEFT 是并列概念吗？面试时如何精准表述两者关系？**
不是并列关系，而是完全正交的两个维度。SFT 指训练范式与目标，即使用 `(指令, 期望回答)` 数据通过监督学习让模型学会遵循指令；PEFT 指参数更新策略，即冻结绝大部分基座权重、仅训练极少量新增或选定参数（如 LoRA、DoRA）。因此 SFT 既可以采用 Full FT 全参执行，也可以采用 LoRA 等 PEFT 执行。

**Q2：为什么 SFT 阶段必须做 Assistant-Only Loss Masking，而不能整条对话一起算 Loss？**
因为训练目标是学习条件分布 $P(\text{assistant} \mid \text{system}, \text{user}, \text{tool})$，而非让模型预测用户下一句会怎么提问或伪造工具返回。若对 `user` 与 `tool` 区间算 Loss，不仅会浪费梯度容量拟合口语噪声、降低指令遵循质量，还会让模型在多轮对话中学会自问自答或臆造工具输出。同时注意 `assistant` 轮次末尾的结束符必须保留在 Loss 中，否则模型学不会停止生成。

**Q3：LIMA 假说说明"数据少也能对齐"，这是否意味着生产 SFT 只要 1,000 条数据就够了？**
不能机械照搬。LIMA 证明的是**通用对齐风格与基础指令遵循**只需要少量极高信噪比、高多样性的样本即可激发，前提是基座预训练已具备底层知识。但在真实企业生产中，如果任务涵盖数十种复杂工单分类、专有工具参数组合或长尾拒答边界，仍需覆盖完整分布的数千至数万条精标样本；LIMA 真正指导工程的铁律是"先洗质量、提多样性、去重防脏，再谈扩量"。

**Q4：Chat Template 为什么是 SFT 最容易踩坑的环节？上线前如何零误差验证？**
开源模型家族（Qwen、Llama、DeepSeek、Mistral）各自使用不同的特殊角色与停机 Token，微调框架若选错模板，特殊控制符会被切分成普通子词，导致角色边界失灵、复读指令或停不下来。验证方法是上线前抽样 10 条训练样本，将 `input_ids` 与 `labels != -100` 还原为带特殊符号的原始字符串，与线上推理引擎（如 vLLM）经 `tokenizer.apply_chat_template()` 生成的字符串逐字符比对。

**Q5：在 2026 年的技术栈下，Full FT、LoRA、QLoRA 与 DoRA 应该怎么选？**
90% 的应用微调默认从 **LoRA（全线性层 `all`）** 起步，兼顾显存、效果、低遗忘风险与多租户热加载能力；单卡显存紧张（如 24 GiB 跑 14B–32B）切 **QLoRA**；若发现标准 LoRA 即使调高 Rank 仍存在表达欠拟合，再试 **DoRA** 逼近全参更新方向；只有当数据量达到数万至百万级、涉及深层领域分布重构（如 CPT 或推理蒸馏）且具备多机多卡算力时，才投入 **Full FT**。

**Q6：什么情况下应该果断拒绝微调需求，坚持用 Prompt + RAG？**
当业务核心痛点是"查最新业务事实、遵守严格用户权限隔离、需求每周迭代、缺乏 Golden Dataset 基线或调用量太低摊不平 GPU 运维成本"时，必须坚持 Prompt + RAG + 工具调用。微调只应该在基线评测明确指向**长 Few-Shot 成本过高、格式/风格不稳定、专有语法缺失或高流量模型蒸馏降本**时才启动。
