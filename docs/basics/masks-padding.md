---
title: "Mask 与 Padding：因果掩码、填充与序列打包"
stageId: l2-foundation
trackRole: deep-dive
order: 109
difficulty: 基础
readingTime: 16 分钟
updated: "2026-12"
prerequisites:
  - text: 应用开发者的底层原理必修课
    link: /learn/l2-foundation/01-internals-for-app-devs
  - text: Attention 与变体
    link: /basics/attention
outcomes:
  - 区分因果掩码、Padding 掩码、块对角文档掩码与损失掩码的语义及叠加顺序
  - 解释训练右填充、自回归推理左填充及 position_ids 偏移的工程原因
  - 掌握 FlashAttention varlen 序列打包机制及线性注意力状态重置的必要性
---

# Mask 与 Padding：因果掩码、填充与序列打包

> Mask 与 Padding 是 Transformer 从公式落到 GPU Kernel 时最容易埋下静默 Bug 的实现层细节。本文聚焦因果掩码、填充方向、基于 `cu_seqlens` 的无填充序列打包（Padding-Free Sequence Packing），以及该机制在混合线性注意力模型上的边界条件；Attention 算子本身见 [Attention 与变体](/basics/attention)，损失函数见 [从 Logits 到损失](/basics/logits-loss)。

## 一、问题定义与 2025-2026 现状校准

标准自注意力 $\text{softmax}(QK^T / \sqrt{d_k})V$ 在数学上允许任意查询位置访问全部键位置。实际训练与推理存在三类必须阻断的非法依赖：

1. **时间维非法依赖（因果性）**：自回归语言模型的训练目标是预测下一 token。若位置 $i$ 可见位置 $j > i$，即构成标签泄漏（Label Leakage），交叉熵损失会迅速坍缩但推理完全失效。
2. **有效性非法依赖（Padding）**：传统矩形张量批处理需要将短序列补齐到 batch 内最大长度 `max_len`。填充 token 不携带语义，既不能被其他位置注意，也不能计入梯度损失。
3. **样本间非法依赖（Cross-Contamination）**：预训练与 SFT 语料长度高度右偏，按最大长度补齐常导致超过 $40$% 至 $65$% 的有效 FLOPs 浪费在 PAD 位。序列打包将多条样本拼接进同一长槽位，必须隔离跨样本注意力。

2025-2026 年的工程基线已经明确分化：

- **训练侧默认 Padding-Free Packing**：主流框架（Transformers `DataCollatorWithFlattening`、Megatron-Core、Axolotl、LLaMA-Factory）不再物化 $O(L^2)$ 稠密 4D 掩码矩阵，而是把整个 micro-batch 摊平为一维 token 流，通过 `cu_seqlens` 传给 `flash_attn_varlen_func` 或 FlexAttention 块稀疏掩码。
- **推理侧消灭静态 Padding**：vLLM 与 SGLang 使用 Ragged / Continuous Batching 与 PagedAttention，按真实 token 边界调度，仅在离线 HuggingFace `model.generate` 批量测试时仍需手动配置左填充。
- **混合线性架构引入新约束**：随着 Mamba、Gated DeltaNet 等线性/状态空间混合模型进入生产，打包隔离不能只靠重置 `position_ids` 或注意力掩码，还必须在文档边界显式重置递推隐状态。

## 二、核心机制、架构与选型对比

### 2.1 Mask 实现的统一形式与全家福

所有注意力掩码在算子层面都归结为在 `softmax` 前对非法位置施加加性负无穷偏置（实际使用当前 `dtype` 的安全极小值，例如 FP16/BF16 下避免直接乘除引发 `NaN`）：

$$\text{Attn}(Q, K, V) = \text{softmax}\!\left(\frac{QK^T}{\sqrt{d_k}} + M\right)V, \quad M_{ij} = \begin{cases} 0 & \text{允许可见} \\ -\infty & \text{屏蔽} \end{cases}$$

注意全行被屏蔽（整行皆为 $-\infty$）会导致 `softmax` 出现 `0/0 = NaN`，因此 PAD 查询行在计算后必须置零或直接不参与反向传播。下表汇总生产中六类常见掩码：

| Mask 类型 | 屏蔽对象 | 生效阶段 | 显存复杂度（稠密 / Varlen） | 典型实现 |
| --- | --- | --- | ---: | --- |
| 因果掩码（Causal） | 未来位置 $j > i$ | Decoder 训练与 Prefill | $O(L^2)$ / $O(1)$ | `is_causal=True` 下三角 |
| Padding 掩码 | Batch 内填充列 | 矩形批处理训练/推理 | $O(B \cdot L)$ / $O(1)$ | `attention_mask` 按位与合并 |
| 块对角文档掩码 | 同槽位其他样本 | Packing 训练 | $O(L^2)$ / $O(N_{\text{doc}})$ | `cu_seqlens` / FlexAttention |
| 损失掩码（Loss Mask） | PAD 与 SFT Prompt 段 | 训练反向传播 | $O(B \cdot L)$ / $O(T)$ | `labels = -100`（`ignore_index`） |
| 滑动窗口掩码（SWA） | 距离 $i - j > W$ 的历史 | 局部注意力层 | $O(L^2)$ / $O(1)$ | `window_size=(W, 0)` |
| 前缀双向掩码 | 生成段未来位置 | Prefix-LM / 多模态前缀 | $O(L^2)$ / $O(B \cdot L)$ | 前缀全通 + 后缀下三角 |

> **关键区分**：Decoder 推理的 **Decode 阶段**通常无需显式未来屏蔽矩阵，因为 `KV Cache` 中物理上仅存放历史 token，因果性由数据结构保证；**Prefill 阶段**仍需完整因果掩码。

### 2.2 左 Padding 与右 Padding 的方向选择

当必须在矩形张量上做批处理时，填充方向取决于序列最右端是否承担自回归续写入口：

| 对比维度 | 右 Padding（`padding_side="right"`） | 左 Padding（`padding_side="left"`） |
| --- | --- | --- |
| 张量排布示例 | `[A, B, C, PAD, PAD]` | `[PAD, PAD, A, B, C]` |
| 训练与单次 Prefill | 推荐（标准默认，切片索引直观） | 少用（需额外修正标签对齐） |
| Decoder 批量 `generate` | 错误（最右端为 PAD，续写垃圾） | 推荐（真实末位对齐到最后一列） |
| `position_ids` 计算 | 直接 `0..L-1`（PAD 位置被屏蔽） | 必须按 `attention_mask` 累加并归零 |
| 有效 token 吞吐占比（示例均长 320 / 峰长 1024） | $31.3$% | $31.3$% |

左 Padding 最容易遗漏的配套步骤是 **RoPE 位置索引修正**。若直接对 `[PAD, PAD, A, B, C]` 赋 `position_ids = [0, 1, 2, 3, 4]`，真实首 token `A` 的旋转相位会偏移 2 位，导致批量生成结果与 `batch_size=1` 不一致。标准做法为：

```text
attention_mask: [0, 0, 1, 1, 1]
cumsum - 1:     [-1, -1, 0, 1, 2]
masked_fill(0): [0, 0, 0, 1, 2]   # 真实 token 严格从 0 开始
```

### 2.3 Sequence Packing：`cu_seqlens` 与三层掩码叠加

对于 SFT 场景，将三条样本 `A(1200)`、`B(800)`、`C(2000)` 打包进长度 `4096` 的槽位时，必须同时满足三层约束：

1. **样本边界隔离**：C 的 token 只能注意 C 内前文，通过累积长度数组 `cu_seqlens = [0, 1200, 2000, 4000]` 告知 FlashAttention `varlen` 内核，无需构造 `4096 x 4096` 布尔矩阵。
2. **位置编码重置**：每条样本的 `position_ids` 必须从 `0` 重新计数，防止 RoPE 跨文档相位漂移。
3. **标签偏移与 Prompt 屏蔽**：在 `A` 的最后一个 token 位置，若直接做整条序列的 `shift_labels`，模型会被迫用 `A` 的结尾预测 `B` 的开头。`DataCollatorWithFlattening` 会在每条样本边界将标签置为 `-100`，并与 Prompt 损失屏蔽叠加。

| 批处理策略 | 吞吐提升（相对朴素右 Padding） | 显存掩码开销 | 是否需要重置 `position_ids` | 适用场景 |
| --- | ---: | ---: | --- | --- |
| 朴素右 Padding | $1.0\times$（基线） | 低 | 否 | 调试 / 等长语料 |
| 长度分桶（Length Bucketing） | $1.4\times - 1.8\times$ | 低 | 否 | 不支持 `varlen` 的旧算子 |
| 朴素 EOS 拼接（无块对角隔离） | $2.1\times - 2.6\times$ | 低 | 否 | 早期超长预训练（短样本 SFT 有串味） |
| Padding-Free Packing（`cu_seqlens`） | $2.2\times - 3.1\times$ | 极低 | 是 | 2026 预训练与 SFT 标准基线 |

### 2.4 为什么线性注意力不能只靠重置 `position_ids`

标准 Softmax Attention 是无状态的成对点积算子，只要块对角掩码把跨样本权重置零并重置 `position_ids`，文档间就严格独立。但在 **线性注意力 / SSM / Gated DeltaNet**（见 [线性注意力机制](/basics/linear-attention)）中，前向计算维护一个递推压缩矩阵状态 $S_t$：

$$S_t = \alpha_t S_{t-1} + k_t v_t^T, \quad y_t = S_t^T q_t$$

即使在文档 `B` 起始位置把 `position_ids` 归零，如果内核未在 `t = boundary` 处将衰减门 $\alpha_t$ 强制置为 `0`（或依据 `cu_seqlens` / `seq_idx` 清空 $S_{t-1}$），文档 `A` 的历史键值累积矩阵仍会通过 $S_{t-1}$ 泄漏到文档 `B` 的输出 $y_t$ 与反向梯度中。这在多轮指令微调与长短混排训练中会直接造成梯度污染与评估掉点。

## 三、可运行代码 / 配置样例或量化算例

下面给出两段可直接验证的工程样例：先是 HuggingFace Transformers 中 Padding-Free Packing 的标准配置，随后是一段零依赖 Python 单元测试，验证 Softmax 打包泄漏与线性注意力状态泄漏。

```yaml
# HuggingFace Trainer + FlashAttention-2 varlen 打包配置要点
model_init:
  attn_implementation: "flash_attention_2"  # 或 "sdpa" + FlexAttention 块掩码
  torch_dtype: "bfloat16"
data_collator:
  type: "DataCollatorWithFlattening"        # 自动输出 position_ids 与 cu_seqlens
  return_position_ids: true
  separator_id: -100                        # 阻断样本 A 末位预测样本 B 首位
training_args:
  per_device_train_batch_size: 1            # 摊平后有效 batch 由 max_tokens 控制
  group_by_length: false                    # Packing 已消除长度不均，无需分桶
```

```python
import math
from typing import List, Tuple

def softmax_row(scores: List[float]) -> List[float]:
    valid = [s for s in scores if s > -1e18]
    if not valid:
        return [0.0] * len(scores)
    m = max(valid)
    exps = [0.0 if s <= -1e18 else math.exp(s - m) for s in scores]
    z = sum(exps)
    return [e / z for e in exps]

def attention_packed(
    q: List[List[float]],
    k: List[List[float]],
    v: List[List[float]],
    cu_seqlens: List[int],
    use_doc_mask: bool = True,
) -> List[List[float]]:
    n, d = len(q), len(q[0])
    doc_id = [0] * n
    for idx in range(len(cu_seqlens) - 1):
        for pos in range(cu_seqlens[idx], cu_seqlens[idx + 1]):
            doc_id[pos] = idx
    out = []
    for i in range(n):
        row = []
        for j in range(n):
            allowed = j <= i and (not use_doc_mask or doc_id[i] == doc_id[j])
            dot = sum(q[i][c] * k[j][c] for c in range(d)) / math.sqrt(d)
            row.append(dot if allowed else -1e30)
        w = softmax_row(row)
        out.append([sum(w[j] * v[j][c] for j in range(d)) for c in range(d)])
    return out

def linear_attn_packed(
    q: List[List[float]],
    k: List[List[float]],
    v: List[List[float]],
    cu_seqlens: List[int],
    decay: float = 0.9,
    reset_state: bool = True,
) -> List[List[float]]:
    d = len(q[0])
    boundaries = set(cu_seqlens[:-1])
    state = [[0.0] * d for _ in range(d)]
    out = []
    for t in range(len(q)):
        if reset_state and t in boundaries:
            state = [[0.0] * d for _ in range(d)]
        for r in range(d):
            for c in range(d):
                state[r][c] = decay * state[r][c] + k[t][r] * v[t][c]
        out.append([sum(state[r][c] * q[t][r] for r in range(d)) for c in range(d)])
    return out

def build_left_pad_positions(mask: List[int]) -> List[int]:
    pos, acc = [], 0
    for m in mask:
        if m == 1:
            pos.append(acc)
            acc += 1
        else:
            pos.append(0)
    return pos

def max_diff(a: List[List[float]], b: List[List[float]]) -> float:
    return max(abs(x - y) for r1, r2 in zip(a, b) for x, y in zip(r1, r2))

# 构造两条样本：Doc A (len=2) 与 Doc B (len=2)，拼接后 cu_seqlens=[0, 2, 4]
q = [[1.0, 0.2], [0.5, 0.9], [0.3, 0.7], [0.8, 0.1]]
k = [[0.4, 0.6], [0.9, 0.1], [0.2, 0.8], [0.7, 0.5]]
v_a1 = [[1.0, -1.0], [2.0, 0.5], [0.1, 0.3], [0.4, 0.2]]
v_a2 = [[9.0, 9.0], [-8.0, 7.0], [0.1, 0.3], [0.4, 0.2]]  # 仅扰动 Doc A 的 V
cu = [0, 2, 4]

# 1. 验证 Softmax 打包隔离：修改 Doc A 不得影响 Doc B 输出
leak_naive = max_diff(attention_packed(q, k, v_a1, cu, False)[2:],
                      attention_packed(q, k, v_a2, cu, False)[2:])
leak_safe = max_diff(attention_packed(q, k, v_a1, cu, True)[2:],
                     attention_packed(q, k, v_a2, cu, True)[2:])
assert leak_naive > 0.1 and leak_safe == 0.0

# 2. 验证线性注意力：未清零状态时即使 Doc B 的 position_ids 重置仍会严重泄漏
lin_leak = max_diff(linear_attn_packed(q, k, v_a1, cu, reset_state=False)[2:],
                    linear_attn_packed(q, k, v_a2, cu, reset_state=False)[2:])
lin_safe = max_diff(linear_attn_packed(q, k, v_a1, cu, reset_state=True)[2:],
                    linear_attn_packed(q, k, v_a2, cu, reset_state=True)[2:])
assert lin_leak > 1.0 and lin_safe == 0.0

# 3. 验证左填充 position_ids
assert build_left_pad_positions([0, 0, 1, 1, 1]) == [0, 0, 0, 1, 2]
print(f"OK | softmax_leak={leak_naive:.3f}->0 | linear_leak={lin_leak:.3f}->0")
```

## 四、生产踩坑与线上排障清单

| 线上/训练现象 | 根因定位 | 观测指标 / 排查信号 | 最小修复方案 |
| --- | --- | --- | --- |
| 批量 `generate` 输出乱码或提前 EOS，单条正常 | Decoder 使用了右 Padding，或左 Padding 未同步偏移 `position_ids` | `batch_size=1` 与 `batch_size=8` 相同 Prompt 首 token logit `max_abs_diff > 1e-2` | 设置 `tokenizer.padding_side="left"`，并按 `attention_mask.cumsum(-1) - 1` 传入 `position_ids` |
| SFT 初期 loss 异常低且很快过拟合模板，推理答非所问 | 开启 Packing 但未屏蔽边界 `shift_labels`，或遗漏 Prompt `ignore_index=-100` | 有效监督 token 占比接近 $100$%（正常多轮 SFT 常为 $15$% 至 $40$%），跨样本边界 token loss 偏高 | 在每个 `cu_seqlens` 起点将对应 label 设为 `-100`，并加单测校验扰动 Doc A 对 Doc B 梯度为 `0` |
| FP16 训练前几步即出现 `loss = NaN` | 全 PAD 行被填入 `-inf` 后经 `softmax` 产生 `NaN`，或加性掩码用 `-1e9` 溢出 FP16（下限 `-65504`） | `torch.isnan(attn_weights).any()` 命中全 0 `attention_mask` 样本 | 使用 `torch.finfo(dtype).min`，过滤空序列，并将全 PAD 行输出显式置零 |
| 开启 Packing 后微调吞吐反而下降或 OOM | 后端回退到 Eager / 稠密 4D `attention_mask`，物化 `[B, 1, L, L]` 占用数 GB 显存 | Nsight / Profiler 显示未命中 `flash_attn_varlen`，显存随 `L^2` 暴涨 | 确认输入为摊平 2D（无 `4D mask`），显式传递 `cu_seqlens_q/k` 与 `max_seqlen` |
| 混合线性注意力模型开启 Packing 后长文指标骤降 | 仅传递重置后的 `position_ids`，底层 SSM/DeltaNet kernel 未接收 `seq_idx` 清空隐状态 | 扰动前一条打包样本导致后一条样本隐状态 `L2_diff > 0` | 升级至支持 `cu_seqlens` 状态清零的 `fla` / `mamba-ssm` 算子，在边界强制 `decay=0` |

::: details 进阶深挖：Loss 归一化偏差（Token-level vs Sample-level Averaging）
开启 Sequence Packing 后，一个隐蔽但影响显著的数学细节是 **梯度累积与 Loss 均值口径**。若按每个 micro-batch 的平均 token loss 再做平均，当 micro-batch 1 含 200 个有效回答 token、micro-batch 2 含 3000 个有效回答 token 时，短样本中单个 token 获得的梯度权重是长样本的 $15$ 倍。

标准修正方式是在数据并行与梯度累积组内**先对 `loss` 做 `sum` 归约，再除以全局有效监督 token 总数**（即 `labels != -100` 的计数）。2024 年底起 HuggingFace Transformers 与 LLaMA-Factory 均已修复该 Bug，但自研训练脚本若直接写 `loss.backward()` 仍会触发此偏差。
:::

## 五、延伸阅读与关联实验

- [Attention 与变体](/basics/attention)：从 MHA 到 GQA/MLA 的注意力计算与访存结构
- [线性注意力机制](/basics/linear-attention)：递推状态矩阵、衰减门控与文档边界重置原理
- [FlashAttention 原理与演进](/advanced/flash-attention)：分块 Softmax 与 `varlen` 内核免物化机制
- [从 Logits 到损失](/basics/logits-loss)：交叉熵计算、`shift_labels` 与 `ignore_index=-100`
- [KV Cache 原理](/inference/kv-cache) 与 [推理框架对比](/inference/serving-frameworks)：PagedAttention 与 Ragged Batching
- [微调训练工具链实战](/finetuning/training-frameworks)：LLaMA-Factory / Axolotl 中 Packing 开关与显存调优
- [手撕代码题解集](/interview/coding-problems)：包含多头注意力与掩码广播的面试手写题

## 六、高频面试追问

**Q1：因果掩码和 Padding 掩码的本质区别是什么？能否合并？**
因果掩码约束**时间方向**（防止位置 $i$ 读取 $j > i$），是自回归模型的结构属性，在训练与 Prefill 中恒定存在；Padding 掩码约束**数据有效性**（屏蔽批处理补齐位），仅因矩形张量对齐而引入。两者在实现上均为 `softmax` 前加 $-\infty$，对合法位置取逻辑与（`causal & pad`）即可合并。

**Q2：为什么 Decoder-only 批量生成必须使用左 Padding？只改 `padding_side` 够吗？**
自回归解码每步只取序列最右端位置的 hidden state 预测下一 token；若用右 Padding，短样本的最右端是 PAD，模型会基于无效占位续写。仅改 `padding_side="left"` 还不够，必须同步根据 `attention_mask` 重新计算 `position_ids`（真实首 token 从 `0` 起），否则 RoPE 旋转相位会整体右移。

**Q3：为什么训练时 Attention 屏蔽了 PAD，Loss 还要单独设 `ignore_index=-100`？**
Attention 掩码只保证有效 token 不去读取 PAD 的 `K/V`（列屏蔽），但 PAD 位置自身的输出向量依然会经过 LM Head 投影出 logits。若不在交叉熵中把 PAD 与 SFT Prompt 段的 `labels` 设为 `-100`，这些位置仍会产生非零损失与错误梯度，污染词表预测分布。

**Q4：序列打包（Packing）如何彻底验证没有样本串味？**
写一个确定性差分单测（Leak Test）：将两段样本 `[Doc A | Doc B]` 打包前向，随后仅大幅扰动 `Doc A` 的输入 token 或 `Value` 向量再做一次前向与反向，断言 `Doc B` 的全部输出 logits 以及对应位置梯度与扰动前完全一致（误差为 `0` 或在浮点确定性容差内）。

**Q5：为什么开启 Packing 后，混合 Mamba / 线性注意力模型不能直接沿用 Transformer 的 `position_ids` 重置方案？**
因为 Transformer 没有跨 token 的持久压缩状态，块对角注意力掩码已切断所有跨样本边；而线性注意力与 SSM 通过递推状态 $S_t = \alpha_t S_{t-1} + k_t v_t^T$ 隐式传递历史。仅重置 `position_ids` 不会清零 $S_{t-1}$，必须在 `cu_seqlens` 文档起点把状态归零或令衰减门 $\alpha_t = 0$。

**Q6：vLLM / SGLang 等现代推理引擎为什么几乎没有 Padding 开销？**
它们采用 Continuous / Ragged Batching，将同一轮调度的 Prefill 片段与 Decode 单 token 全部摊平为一维连续 token 向量，并用元数据记录每条请求的 `cu_seqlens` 与物理 KV 块表（Block Table），配合 PagedAttention 按块寻址，从数据结构上消除了矩形补齐。
