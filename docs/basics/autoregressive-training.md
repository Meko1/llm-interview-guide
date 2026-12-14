---
title: "自回归训练：Teacher Forcing、标签对齐与 Loss Masking"
stageId: l2-foundation
trackRole: deep-dive
order: 102
difficulty: 基础
readingTime: 22 分钟
updated: "2026-12"
prerequisites:
  - text: "Tokenizer 与分词"
    link: /basics/tokenizer
  - text: "Attention 与变体"
    link: /basics/attention
outcomes:
  - 掌握自回归条件概率分解、Teacher Forcing 并行原理以及单次 Shift 标签对齐的工程契约
  - 能够严格区分 Causal Mask、Padding Mask 与 Loss Mask（ignore_index=-100）的作用对象与排障方法
  - 理解 Exposure Bias 的成因、Sequence Packing 跨文档泄漏风险与 2025-2026 主流工程解法
---

# 自回归训练：Teacher Forcing、标签对齐与 Loss Masking

> **定位与姊妹页分工**：本页是自回归训练样本构造与监督信号闭环的 **Concept Home**，聚焦 Next-Token Prediction、Teacher Forcing、单次标签右移、SFT 掩码构造、Exposure Bias 与 Sequence Packing 边界隔离。交叉熵与数值稳定性见 [从 Logits 到损失](/basics/logits-loss)，掩码张量底层实现见 [Mask 与 Padding](/basics/masks-padding)，反向传播与梯度累积见 [反向传播、自动微分与参数更新](/basics/backpropagation-optimization)。

## 一、2025-2026 现状与核心问题

「大模型在预测下一个 token」是高度简化的表述。在 2025-2026 年的真实训练流水线中，从原始语料到可更新梯度的训练步之间，最隐蔽、最容易造成「loss 正常下降但模型学废」的故障，几乎全部出在**标签对齐（Shift）、多轮对话 Loss Masking、EOS 边界语义与 Sequence Packing 隔离**四个环节。

现代训练体系同时面临三类典型工程挑战：

1. **预训练与后训练监督形态分化**：预训练对打包后的全序列 token 计算损失（除跨文档首 token 外）；多轮 SFT（含工具调用与思考链 `<think>`）必须精准只对 Assistant 回复段计算损失，将 System、User 与 Tool Observation 全部置为 `-100`。
2. **吞吐优化引入的跨样本污染**：为消除短文本 Padding 带来的算力浪费，2025-2026 训练框架普遍默认开启 Sequence Packing（将多条文档或对话拼入单条 8K-128K 序列）。若只拼接 token 而未做块对角注意力隔离与位置编码重置，会产生严重的跨文档注意力泄漏。
3. **自回归偏移与推理链路失配**：多步 Agent 与长 CoT 场景放大了 Teacher Forcing 带来的 Exposure Bias，纯 SFT 已不足以支撑长轨迹稳定性，必须与在线采样强化学习（如 RLVR/GRPO）衔接。

## 二、Next-Token Prediction 与单次 Shift 契约

### 2.1 自回归似然分解

给定分词后的完整序列 $x = (x_0, x_1, \dots, x_{T-1})$，自回归语言模型按链式法则分解联合概率：

$$P_\theta(x) = \prod_{t=0}^{T-2} P_\theta(x_{t+1} \mid x_{\le t})$$

对应每个有效监督位置集合 $\mathcal{V}$ 的平均负对数似然损失为：

$$\mathcal{L} = -\frac{1}{|\mathcal{V}|} \sum_{t \in \mathcal{V}} \log P_\theta(x_{t+1} \mid x_{\le t})$$

### 2.2 标签对齐：为什么只能 Shift 一次

设一条样本的 token 序列为 `[<bos>, 我, 喜欢, 学习, LLM, <eos>]`。位置 $t$ 的隐状态在 Causal Mask 约束下只见过 $x_0 \dots x_t$，因此它的输出 logits 必须预测 $x_{t+1}$：

```text
索引位置 t:     0       1     2     3     4       5
input_ids:   [<bos>,  我,   喜欢,  学习,  LLM,  <eos>]
logits[:-1]: [pos0,  pos1, pos2, pos3, pos4]
labels[1:]:  [  我,  喜欢,  学习,  LLM, <eos>]
```

工程实现存在两种合法约定，**但二者绝对不能叠加使用**：

| 约定模式 | Data Collator 产出 | 模型内部 / Loss 计算 | 典型框架代表 | 混用后果 |
| :--- | :--- | :--- | :--- | :--- |
| **模型内 Shift** | `labels = input_ids.clone()`（仅屏蔽位改 `-100`） | `logits[:, :-1]` 对齐 `labels[:, 1:]` | Hugging Face `transformers` 内置 `ForCausalLM` | 若外部又提前左移一次，变成预测 $x_{t+2}$，loss 居高不下 |
| **外部预 Shift** | `inputs = seq[:-1]`, `targets = seq[1:]` | 直接算 `cross_entropy(logits, targets)` | Megatron-LM、手写 PyTorch 训练循环 | 若送入内置 Shift 的模型，同样造成双重错位 |

若不小心**零次 Shift**（位置 $t$ 预测 $x_t$），由于 Causal Mask 允许位置 $t$ 看见自己，模型在极短步数内即可学会恒等复制，训练 loss 瞬间跌到接近 0，而推理生成完全乱码。

## 三、Teacher Forcing、并行训练与 Exposure Bias

### 3.1 为什么训练并行而推理串行

在训练阶段，整条真实序列预先已知。每个位置 $t$ 的条件前缀全部采用**真实历史 token（Ground Truth）**，而非模型上一步的预测结果，这种机制称为 **Teacher Forcing**。配合下三角因果掩码，Transformer 可以把整个序列组装成二维矩阵，用一次前向矩阵乘并行算出全部 $T-1$ 个位置的 logits 与梯度。

而在推理 Decode 阶段，未来 token 尚不存在，模型必须把第 $t$ 步采样出的 $\hat{x}_t$ 拼回输入，才能计算第 $t+1$ 步，存在严格的数据依赖，因此无法跨时间步并行（除非引入投机解码校验草稿，见 [投机解码](/inference/speculative-decoding)）。

### 3.2 Exposure Bias（曝光偏差）的本质与应对

Teacher Forcing 带来一个结构性分布偏移：

- **训练态条件分布**：$P_\theta(x_{t+1} \mid x_{\le t}^{\text{gold}})$，前缀永远干净、无错。
- **推理态条件分布**：$P_\theta(x_{t+1} \mid \hat{x}_{\le t}^{\text{model}})$，前缀由模型自己逐步生成。

一旦模型在第 15 个 token 犯了轻微格式或事实错误，后续所有步骤都将落入训练分布之外（OOD），错误逐级放大，最终表现为复读循环、JSON 括号不闭合或推理跑偏。

> **为什么 Scheduled Sampling 不是 LLM 默认解？** 早期 RNN 时代常以一定概率把模型预测喂回下一步（Scheduled Sampling），但在 LLM 中它破坏了整序列并行训练优势、需要离散采样不可微或引入高方差梯度。2025-2026 年的工业界解法聚焦在四条路径：覆盖错误恢复的多轮真实轨迹 SFT、基于在线自生成 Rollout 的后训练强化学习（DPO/GRPO/RLVR，见 [偏好优化](/finetuning/preference-optimization)）、推理期约束解码（见 [结构化输出](/engineering/structured-output)）以及端到端长链路评测门禁。

## 四、Attention Mask 与 Loss Mask 的边界对比

面试与线上代码审查中，最常见的概念混淆是把「模型能不能看见」与「该位置算不算损失」混为一谈：

| 掩码类型 | 作用位置 | 屏蔽值 | 是否改变前向注意力可见性 | 典型场景 |
| :--- | :--- | :--- | :--- | :--- |
| **Causal Mask** | Attention logits 上三角 | $-\infty$ | 是（禁止偷看未来） | 所有 Decoder-only 预训练与 SFT |
| **Padding Mask** | Attention logits 中 `<pad>` 列 | $-\infty$ | 是（阻止有效 token 关注补齐位） | 变长未 Packing 的常规 Batch |
| **Packing Block Mask** | Attention logits 跨样本区域 | $-\infty$ | 是（阻断文档 A/B 相互可见） | 高吞吐预训练与长短混排 SFT |
| **Loss Mask** | 交叉熵目标 `labels` | `-100` | 否（模型仍完整看见前缀） | 多轮 SFT 中屏蔽 System、User、Tool 输出 |

在多轮对话 SFT 中，User 提问和 Tool 返回结果**必须对模型完全可见**（Attention Mask 为 1），模型才能据此推理回答；但它们**不应参与交叉熵梯度计算**（Loss Mask 为 `-100`），否则模型容量会被迫去死记硬背用户的各种错别字、长文档原文与冗长 JSON 载荷。

> **关于「是否监督 User Token」的细微差别**：常规 SFT 仅监督 Assistant 回复（Completion-only loss）；但在特定领域持续适应或小样本极长上下文下，也有团队实验对高质量领域 Prompt 施加较小权重损失以缓解灾难性遗忘。生产默认仍推荐严格 Completion-only，并通过验证集任务指标做消融。

## 五、纯 Python 可运行算例：多轮 SFT Loss Masking 与 Packing 验证

以下零依赖 Python 脚本演示了：1）多轮 Chat SFT 如何构造单次 Shift 的 `labels` 与 `-100` 掩码；2）如何检查 `<eos>` 监督完整度；3）如何在 Packed 序列上生成块对角因果注意力掩码并拦截跨文档泄漏。

```python
import math

IGNORE_INDEX = -100


def build_sft_sample(turns, vocab):
    """
    构造多轮 SFT 的 input_ids 与 labels（遵循模型内部 shift 约定）。
    仅监督 assistant 内容及其紧随的 <eos>，system/user/tool 全部屏蔽为 -100。
    """
    input_ids = []
    labels = []
    for role, tokens in turns:
        role_header = [vocab["<|start|>"], vocab[role], vocab["<|sep|>"]]
        body_ids = [vocab[t] for t in tokens]
        end_id = [vocab["<eos>"]]

        input_ids.extend(role_header + body_ids + end_id)
        if role == "assistant":
            # 角色头不监督，正文与结束符 <eos> 必须监督
            labels.extend([IGNORE_INDEX] * len(role_header) + body_ids + end_id)
        else:
            labels.extend([IGNORE_INDEX] * (len(role_header) + len(body_ids) + len(end_id)))
    return input_ids, labels


def build_packed_causal_mask(doc_ids):
    """
    为打包的多文档序列生成块对角因果掩码：
    位置 i 可见位置 j 当且仅当 j <= i 且 doc_ids[i] == doc_ids[j]。
    """
    n = len(doc_ids)
    return [[1 if (j <= i and doc_ids[i] == doc_ids[j]) else 0 for j in range(n)] for i in range(n)]


def verify_shift_and_loss(input_ids, labels, id_to_tok):
    """核对模型内部单次 shift 后的 (当前输入 -> 预测目标) 对应关系。"""
    supervised_pairs = []
    for t in range(len(input_ids) - 1):
        target = labels[t + 1]
        if target != IGNORE_INDEX:
            supervised_pairs.append((id_to_tok[input_ids[t]], id_to_tok[target]))
    return supervised_pairs


if __name__ == "__main__":
    tokens_list = ["<|start|>", "<|sep|>", "<eos>", "user", "assistant", "你好", "在吗", "我在", "请说", "谢谢", "不客气"]
    vocab = {t: i for i, t in enumerate(tokens_list)}
    id_to_tok = {i: t for t, i in vocab.items()}

    turns = [
        ("user", ["你好", "在吗"]),
        ("assistant", ["我在", "请说"]),
        ("user", ["谢谢"]),
        ("assistant", ["不客气"]),
    ]
    inp, lbl = build_sft_sample(turns, vocab)
    pairs = verify_shift_and_loss(inp, lbl, id_to_tok)
    print(f"Total tokens={len(inp)}, supervised tokens={len(pairs)}")
    print("Shift pairs (input_t -> target_{t+1}):", pairs)

    # 校验两篇打包文档（长度 3 和 2）的注意力隔离矩阵
    mask = build_packed_causal_mask([0, 0, 0, 1, 1])
    cross_doc_leak = any(mask[i][j] == 1 for i in [3, 4] for j in [0, 1, 2])
    print("Packed mask rows:", mask)
    print("Cross-document attention leak:", cross_doc_leak)
```

## 六、踩坑与排障清单

| 故障症状 | 典型根因 | 快速复现与验证方式 | 修复动作 |
| :--- | :--- | :--- | :--- |
| Loss 秒降到 0.01 以下，推理全乱码 | 零次 Shift（`logits[t]` 直接预测 `input_ids[t]`） | 打印前 10 个位置 `(input[t], argmax(logits[t]), label)` | 强制遵循单次 Shift 契约并加单元测试 |
| SFT 后模型停不下来，一直输出到 `max_tokens` | Data Collator 把 `pad_token_id` 设为 `eos_token_id` 后一并替换成了 `-100`，误杀真实结尾 `<eos>` | 统计每条样本 `labels` 中 `<eos>` 的有效监督数量 | 保留每轮 Assistant 结尾唯一 `<eos>` 为有效 label，仅将后续 Padding 置 `-100` |
| 模型在长文输出中途莫名提前结束 | 超过 `max_seq_len` 被截断的样本末尾强行补了 `<eos>` | 抽样检查被截断样本尾部 token | 截断窗口绝不伪造 `<eos>`，仅自然结束样本保留 `<eos>` |
| Packing 预训练后模型出现跨话题串味 | 多文档拼在一条序列里只用了标准下三角 mask，未按文档边界切隔 | 检查是否传入 `cu_seqlens` / 4D block mask 与文档内重置 `position_ids` | 切换 `flash_attn_varlen_func` 或 FlexAttention 块掩码，并在文档边界重置 RoPE 位置 |
| 多轮 SFT 学会复读用户问题或模仿用户语气 | Loss Mask 漏盖模板分隔符或将 User 段纳入监督 | 随机抽 5 条样本高亮打印 `labels != -100` 的解码文本 | 严格按 Chat Template 定位 Assistant 边界，上线前人工目视抽检 Mask 可视化 |

::: details 深度解析：Sequence Packing 中的 varlen FlashAttention 与位置重置
在 2025-2026 的大规模训练（Megatron-Core、Torchtitan、Axolotl）中，Packing 不再构建庞大的 $O(n^2)$ 布尔 4D Mask（既占显存又降低内核效率），而是采用 **Unpadded Variable-Length（`varlen`）** 范式：

1. **一维展平拼接**：将同一 Micro-Batch 内 $K$ 篇文档压平为一维张量 `input_ids`（长度 $N_{\text{total}}$），同步传入累积长度数组 `cu_seqlens = [0, L_1, L_1+L_2, ..., N_total]` 和 `max_seqlen`。
2. **文档内位置编码重置**：每篇文档的 `position_ids` 均从 `0` 重新计数（如 `[0,1,2, 0,1,2,3]`），防止后半段文档被迫使用极大 RoPE 位置索引而扭曲短文本位置分布。
3. **跨文档首 token 损失屏蔽**：若未在物理上切分前向，文档 B 的第一个 token 紧跟在文档 A 的 `<eos>` 之后；模型内 Shift 会误把文档 A 的 `<eos>` 拿去预测文档 B 的首词。必须将每篇文档首 token 对应的 label 设为 `-100`，阻断无意义的跨文档首词梯度。
:::

## 七、延伸阅读

- [从 Logits 到损失](/basics/logits-loss)：交叉熵数值稳定性、困惑度 PPL 与大词表融合损失。
- [Mask 与 Padding](/basics/masks-padding)：左/右 Padding 差异、Causal Mask 构造与 FlashAttention varlen 细节。
- [反向传播、自动微分与参数更新](/basics/backpropagation-optimization)：有效监督 token 数如何影响梯度累积归一化。
- [预训练目标与数据](/pretraining/pretrain)：文档拼接、去重与预训练语料配比工程。
- [偏好优化：DPO 与 GRPO](/finetuning/preference-optimization)：超越 Teacher Forcing 缓解 Exposure Bias 的后训练对齐。

## 八、高频追问

### Q1：Causal Mask 和 Label Shift 各自解决什么问题，缺一个会怎样？
Causal Mask 约束前向注意力的信息可见性，确保位置 $t$ 不能看到未来 token；Label Shift 定义监督目标的对齐关系，让位置 $t$ 的输出预测 $x_{t+1}$。缺 Causal Mask 会导致未来信息泄漏（训练作弊、推理崩溃）；缺 Label Shift 会导致位置 $t$ 预测自己（恒等映射、loss 归零但毫无语言能力）。

### Q2：为什么说「Pad 等于 EOS」是 SFT 中极其隐蔽的线上事故源？
Llama 等早期词表没有独立 `<pad>`，很多教程随手设 `tokenizer.pad_token = tokenizer.eos_token`，随后在 collator 里写 `labels[labels == pad_token_id] = -100`。这会把 Assistant 结尾真正的 `<eos>` 一并掩码掉，模型在 SFT 期间从未收到「说完就停止」的梯度，上线后就会无休止复读直到撞上 `max_tokens`。

### Q3：同样用交叉熵，为什么预训练算全序列 loss，而 SFT 通常要屏蔽 prompt？
预训练的目标是学习通用语言分布与世界知识，文档中每个 token 都承载有效统计信号；SFT 的目标是在给定指令和上下文后学会高质量遵循与回复格式。如果对超长 Prompt（例如 10K 字的 RAG 检索原文）也计算损失，绝大部分梯度都会被用来拟合输入原文分布，严重稀释简短高质量回答的监督权重。

### Q4：怎么在 5 分钟内确认一套新写的自回归训练管线没有 Shift 或 Mask Bug？
执行三步烟雾测试：第一，取出 1 条多轮样本，逐位置打印 `(t, input_tok, target_tok)` 人工核对是否只监督 Assistant 正文与结尾 `<eos>`；第二，关闭 dropout 用单条 Batch（4 到 8 条样本）跑 100 步过拟合测试，正常应在数十步内将 loss 压到 0.05 以下；第三，在验证生成时把同一提示送入 `generate`，确认能精准复现目标回答并在 `<eos>` 处准时停止。

### Q5：Sequence Packing 把多条短样本拼在一起后，只插一个 `<eos>` 够不够？
不够。只插 `<eos>` 而不做块对角注意力掩码（`cu_seqlens`）和 `position_ids` 重置，依然允许后一篇文档的注意力头去检索前一篇文档的无关 KV，这在长文档训练中会引入伪相关性，并且让后续文档的起始位置编码整体右移。现代训练框架必须同时保证注意力隔离、位置重置与文档首词 label 屏蔽。

### Q6：既然 Teacher Forcing 会导致 Exposure Bias，为什么预训练阶段不改成自回归 Rollout？
效率与信噪比双重约束。预训练涉及数万亿到十数万亿 token，Teacher Forcing 让 8K-128K 长度序列可以一次并行算完所有位置的精确交叉熵梯度；若改用自回归 Rollout，训练吞吐会骤降数千倍，且早期模型生成的乱码前缀没有高质量监督意义。工程最优解是预训练与 SFT 保持 Teacher Forcing 高效吸收知识，再由后训练在线 RL（如 RLVR/GRPO）针对真实自生成轨迹纠偏。
