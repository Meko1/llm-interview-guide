---
title: "从 Logits 到损失：Softmax、交叉熵与困惑度"
stageId: l2-foundation
trackRole: deep-dive
order: 107
difficulty: 基础
readingTime: 16 分钟
updated: "2026-12"
prerequisites:
  - text: L2 应用开发者视角的模型内部机制
    link: /learn/l2-foundation/01-internals-for-app-devs
  - text: 嵌入层与表示学习详解
    link: /basics/embeddings
  - text: Mask 与 Padding 机制
    link: /basics/masks-padding
outcomes:
  - 掌握 Logits -> 数值稳定 Softmax/LogSumExp -> 交叉熵 NLL -> 困惑度 PPL 与 BPB 的完整推导
  - 能够解释大词表下 Cut Cross-Entropy 的显存收益、Z-loss 稳态作用及 LLM 预训练弃用 Label Smoothing 的原因
  - 能够手写零依赖的数值稳定交叉熵、PPL/BPB 与分块交叉熵等价校验代码
---

# 从 Logits 到损失：Softmax、交叉熵与困惑度

> “手写数值稳定 Softmax 与交叉熵”“为什么不同 Tokenizer 的 PPL 不能直接比较”“大词表 logits 爆显存怎么解”是 LLM 基础面试的高频试金石。本页把 **LM Head 输出（Logits）-> 概率（Softmax）-> 损失（Cross-Entropy）-> 评估（PPL / BPB）** 一次讲清；推理侧采样选词策略见 [解码与采样策略](/basics/decoding)，完整训练显存账本见 [分布式训练显存账本](/basics/distributed-training-memory)。

## 一、问题定义与 2025-2026 现状校准

在自回归语言模型中，Transformer 末层为每个位置产出隐藏向量 $h_t \in \mathbb{R}^d$，经 `LM Head` 线性投影 $W_{\text{lm}} \in \mathbb{R}^{d \times V}$ 得到未归一化分数 **logits**：

$$z_t = h_t W_{\text{lm}} \in \mathbb{R}^V$$

logits 可正可负、不是概率，所有训练损失与推理干预（`logit_bias`、约束解码掩码、温度缩放）都直接作用于 $z_t$。训练目标是最大化语料似然（MLE），等价于最小化每 token 平均负对数似然（NLL），即 one-hot 目标下的**交叉熵损失**。

结合 2025-2026 年大模型训练工程，三项实践已成为默认共识：

1. **大词表 logits 必须分块计算（Cut Cross-Entropy / Liger Kernel）**：词表扩张到 128K~256K 后，FP32 `[B, S, V]` logits 张量及其反向梯度动辄吞噬 10~40 GiB 显存；Apple Cut Cross-Entropy（CCE）等融合 kernel 直接在 SRAM 中分块投影并累加 `logsumexp`，把 logits 显存压缩 **$95$% 以上**且数学零近似。
2. **跨模型比较语言建模效率改用 BPB（Bits-Per-Byte）**：随着各家族词表差异拉大（32K vs 128K vs 151K vs 256K），按 token 归一化的 PPL 已失去横向对比意义，评测报告普遍转为 UTF-8 字节归一化的 BPB。
3. **BF16 混合精度下损失必用 FP32 + 适度 Z-loss**：BF16 仅 7 位尾数，在 150K 词表求和时舍入误差显著；同时大模型与 MoE 路由器广泛引入 Z-loss 抑制 logits 整体漂移引发的 loss spike。

## 二、核心机制、架构与选型对比

### 2.1 数值稳定 Softmax 与 LogSumExp

标准 Softmax 定义为 $p_i = \frac{e^{z_i}}{\sum_{j=1}^V e^{z_j}}$。由于 IEEE-754 浮点上限有限（FP16 最大约 $65504$，在 $z > 11.1$ 即溢出；FP32 在 $z > 88.7$ 即得 `inf`），直接求指数极易产生 `inf / inf = NaN`。利用平移不变性，分子分母同乘 $e^{-m}$（$m = \max_j z_j$）：

$$p_i = \frac{e^{z_i - m}}{\sum_{j=1}^{V} e^{z_j - m}}, \qquad \text{LogSumExp}(z) = m + \log \sum_{j=1}^{V} e^{z_j - m}$$

减去最大值后，最大指数项恒为 $e^0 = 1$（永不上溢），极小项最多下溢为 $0$（分母至少为 $1$，不会除零）。FlashAttention 的 **online softmax** 正是在分块遍历中动态维护 running max $m$ 与归一化因子 $\ell$，详见 [FlashAttention 深入](/advanced/flash-attention)。

**为什么训练严禁“先 `softmax` 再 `log`”**：下溢为 `0.0` 的概率取对数会直接得到 `-inf` 导致梯度 NaN，且两步舍入损失尾数精度。正确做法是融合 **log-softmax**：

$$\log p_i = z_i - \text{LogSumExp}(z) = (z_i - m) - \log \sum_{j=1}^{V} e^{z_j - m}$$

### 2.2 交叉熵、梯度形式与训练对齐细节

对于长度为 $T$ 的有效序列，真实目标为 $y_t = x_{t+1}$（one-hot 分布 $q$），交叉熵损失退化为负对数似然：

$$\mathcal{L}_{\text{CE}} = -\frac{1}{T} \sum_{t=1}^{T} \log p_\theta(y_t \mid x_{\le t}) = \frac{1}{T} \sum_{t=1}^{T} \left[ \text{LogSumExp}(z_t) - z_{t, y_t} \right]$$

它对 logits $z_t$ 的反向梯度极其简洁且数值有界（始终落在 $[-1, 1]$ 之间）：

$$\frac{\partial \ell_t}{\partial z_{t, i}} = p_{t, i} - \mathbb{I}[i = y_t]$$

四个必考实现细节：
- **Teacher Forcing**：训练时第 $t$ 步输入始终是真实前文而非模型自生成结果，配合因果掩码可全序列并行算 loss。
- **Shift 错位对齐**：位置 $t$ 的 logits 预测 $t+1$ 的 token，代码必须切片 `logits[:, :-1, :]` 对齐 `labels[:, 1:]`。
- **`ignore_index = -100`**：屏蔽 `<pad>` token 以及 SFT 阶段的 `system` / `user` prompt token，使其既不计入分子也不计入分母有效 token 数 $T$。
- **温度只在推理期使用**：训练损失固定 $T=1$（蒸馏除外），确保输出概率是校准的条件分布。

### 2.3 困惑度（PPL）与 Bits-Per-Byte（BPB）

$$\text{PPL} = \exp(\mathcal{L}_{\text{CE}}), \qquad \text{BPB} = \frac{\sum_{t=1}^{T} (-\ln p(x_t \mid x_{<t}))}{N_{\text{bytes}} \cdot \ln 2} = \frac{T}{N_{\text{bytes}}} \cdot \frac{\mathcal{L}_{\text{CE}}}{\ln 2}$$

| 交叉熵 Loss（nat/tok） | 对应 PPL（$e^{\mathcal{L}}$） | 正确词几何平均概率 | 直觉解读 |
| ---: | ---: | ---: | --- |
| 0.00 | 1.00 | 100.0% | 确定性完美预测 |
| 0.69 | 2.00 | 50.0% | 平均在 2 个等概率词中二选一 |
| 1.50 | 4.48 | 22.3% | 强模型在常规文档上的典型区间 |
| 2.00 | 7.39 | 13.5% | Loss 每降 0.1，PPL 约降 9.5% |
| 2.30 | 9.97 | 10.0% | 约在 10 个等概率候选中犹豫 |
| 4.61 | 100.48 | 1.0% | 训练早期或高噪声/领域外文本 |

**为什么不同 Tokenizer 的 PPL 不可直接对比**：大词表把常见词组合成 1 个 token，单步预测更难（token 级 PPL 往往**更高**），但总 token 数 $T$ 更少，整篇文档的联合负对数似然 $\sum -\log p$ 可能反而**更低**（压缩更好）。只有归一化到原始 UTF-8 字节数 $N_{\text{bytes}}$ 的 **BPB**（越低越好）才能公平跨词表对比。

### 2.4 正则化、稳态项与显存优化对比

| 技术 | 数学修改 / 机制 | 核心作用 | 现代 LLM 预训练采用情况 |
| --- | --- | --- | --- |
| Label Smoothing | 目标改为 $(1-\epsilon)\text{onehot}(y) + \frac{\epsilon}{V}$ | 传统小数据集防过拟合 | **基本弃用**：抬高 loss 下限、扭曲概率校准、损害 PPL 与采样置信度 |
| Z-loss（PaLM） | $\mathcal{L} + \alpha_z \cdot \frac{1}{T}\sum_t (\log Z_t)^2$（$\alpha_z \approx 10^{-4}$） | 把 $\log Z = \text{LogSumExp}(z)$ 锚定在 0 附近，防 logits 整体漂移 | **广泛采用**：常用于大模型 LM Head 与 MoE Router（router z-loss） |
| Logit Soft-Capping | $z \leftarrow c \cdot \tanh(z / c)$（如 Gemma $c=30$） | 硬封顶 logits 绝对值范围 | 部分模型采用；需注意与 FlashAttention/vLLM 算子适配 |
| Cut Cross-Entropy | 不物化 `[B, S, V]`，按 token/vocab 分块在 SRAM 融合算损失与梯度 | 消除大词表显存尖峰（节省 $95$%+） | **2025-2026 标配**：Liger Kernel / Apple CCE |

## 三、可运行代码 / 配置样例或量化算例

### 3.1 数值稳定 Cross-Entropy、PPL、BPB 与 Cut Cross-Entropy 等价验证（Python）

```python
import math
import random
from typing import List, Sequence, Tuple


def logsumexp(vec: Sequence[float]) -> float:
    m = max(vec)
    return m + math.log(sum(math.exp(x - m) for x in vec))


def stable_cross_entropy_and_grad(
    logits: Sequence[Sequence[float]],
    targets: Sequence[int],
    ignore_index: int = -100,
    z_loss_weight: float = 0.0,
) -> Tuple[float, List[List[float]]]:
    """Compute exact shifted CE + optional Z-loss and dL/dlogits."""
    # Caller passes aligned logits[t] -> targets[t]
    valid_indices = [i for i, y in enumerate(targets) if y != ignore_index]
    n_valid = len(valid_indices)
    if n_valid == 0:
        raise ValueError("No valid targets (all masked by ignore_index).")

    vocab = len(logits[0])
    grads = [[0.0] * vocab for _ in range(len(logits))]
    total_loss = 0.0

    for i in valid_indices:
        row = logits[i]
        y = targets[i]
        lse = logsumexp(row)
        ce_i = lse - row[y]
        z_i = z_loss_weight * (lse * lse)
        total_loss += ce_i + z_i

        # d(ce_i)/dz = p - onehot(y); d(z_i)/dz = 2 * alpha * lse * p
        scale_p = 1.0 + 2.0 * z_loss_weight * lse
        inv_n = 1.0 / n_valid
        for v in range(vocab):
            p_v = math.exp(row[v] - lse)
            g = scale_p * p_v - (1.0 if v == y else 0.0)
            grads[i][v] = g * inv_n

    return total_loss / n_valid, grads


def chunked_cut_cross_entropy(
    hidden: Sequence[Sequence[float]],
    w_lm: Sequence[Sequence[float]],  # shape (V, d)
    targets: Sequence[int],
    vocab_chunk: int = 4,
    ignore_index: int = -100,
) -> float:
    """Online LogSumExp across vocab chunks without materializing full [T, V] logits."""
    vocab = len(w_lm)
    dim = len(hidden[0])
    total, n_valid = 0.0, 0

    for h, y in zip(hidden, targets):
        if y == ignore_index:
            continue
        n_valid += 1
        running_m = float("-inf")
        running_sum = 0.0
        target_logit = sum(h[k] * w_lm[y][k] for k in range(dim))

        for v0 in range(0, vocab, vocab_chunk):
            chunk_logits = [
                sum(h[k] * w_lm[v][k] for k in range(dim))
                for v in range(v0, min(v0 + vocab_chunk, vocab))
            ]
            c_m = max(chunk_logits)
            new_m = max(running_m, c_m)
            # Rescale previous sum + current chunk sum stably
            running_sum = running_sum * math.exp(running_m - new_m) + sum(
                math.exp(z - new_m) for z in chunk_logits
            )
            running_m = new_m

        lse = running_m + math.log(running_sum)
        total += lse - target_logit

    return total / n_valid


if __name__ == "__main__":
    rng = random.Random(2026)
    T, d, V = 6, 8, 16
    H = [[rng.gauss(0, 1) * 5.0 for _ in range(d)] for _ in range(T)]  # Large scale tests overflow
    W = [[rng.gauss(0, 1) * 2.0 for _ in range(d)] for _ in range(V)]
    raw_targets = [-100, -100, 3, 7, 1, 12]  # First 2 tokens are prompt (masked)

    # Full logits reference (note shift alignment in real training: logits[:-1] vs labels[1:])
    full_logits = [[sum(h[k] * W[v][k] for k in range(d)) for v in range(V)] for h in H]
    loss_full, grads = stable_cross_entropy_and_grad(full_logits, raw_targets, z_loss_weight=0.0)
    loss_cut = chunked_cut_cross_entropy(H, W, raw_targets, vocab_chunk=5)

    print(f"Full CE: {loss_full:.10f} | Cut CE: {loss_cut:.10f} | diff: {abs(loss_full - loss_cut):.2e}")
    print(f"Grad row sum (valid row 2, should be ~0): {sum(grads[2]):.2e}")

    # Cross-tokenizer PPL vs BPB demo on the SAME 100-byte text (same total NLL = 72 nats)
    for name, n_tok in [("Tokenizer-A (32K, 40 toks)", 40), ("Tokenizer-B (151K, 25 toks)", 25)]:
        avg_nll = 72.0 / n_tok
        ppl = math.exp(avg_nll)
        bpb = 72.0 / (100 * math.log(2))
        print(f"{name} -> avg_loss={avg_nll:.2f}, PPL={ppl:.2f}, BPB={bpb:.3f}")
```

**跨 Tokenizer 算例结论**：同一段 100 字节文本，若两个模型给出完全相同的文档总负对数似然 `72.0 nats`（压缩能力完全一样）：
- 32K 小词表切出 40 个 token：平均 loss `1.80`，**PPL = `6.05`**；
- 151K 大词表切出 25 个 token：平均 loss `2.88`，**PPL = `17.81`**（看似差近 3 倍）；
- 但两者的 **BPB 均为 `1.039 bits/byte`**，准确反映真实建模质量一致。

### 3.2 Cut Cross-Entropy 显存收益账本（`B=2, S=8192, V=151936`）

- **传统实现**：物化 FP32 `logits`（$2 \times 8192 \times 151936 \times 4 = 9.27$ GiB）+ 反向 `grad_logits`（$9.27$ GiB）= **`18.55 GiB`**。
- **Cut Cross-Entropy**：按 token/vocab 分块在片上 SRAM 即算即弃，仅保留 `lse` 标量 `(B, S)`（`64 KiB`）与单块缓冲（`< 0.2 GiB`），显存骤降至 **`< 0.25 GiB`**（下降 **$98.7$%**）。

## 四、生产踩坑与线上排障清单

| 线上现象 | 根因定位 | 关键观测指标 | 最小侵入修复 |
| --- | --- | --- | --- |
| 训练前几步 loss 迅速掉到 `0.01` 以下，推理却只会复读 | 忘记做 `shift` 错位对齐，用位置 $t$ 的 logits 预测 $t$ 自身（泄漏答案） | 首 20 步训练 loss 与验证生成 | 严格切片 `logits[:, :-1]` 对齐 `labels[:, 1:]` 并写单元测试 |
| 混合精度训练跑数千步后突然 `loss = NaN` | Softmax 未减 max、先 `softmax` 再 `log(0)`，或 BF16 下 `logits` 绝对值漂移过大 | `max(abs(logits))`、`mean(lse^2)` | 使用融合 `F.cross_entropy` 并强制 FP32 算 loss；加 Z-loss（`1e-4`） |
| SFT 梯度累积的 loss 均值与单大 batch 对不上 | 各 micro-batch 有效 token 数不同（被 `-100` 掩码比例不同），直接对 batch mean 求平均造成短回答权重偏大 | 不同 micro-batch 的 `sum(labels != -100)` | 梯度累积时按**总有效 token 数**求和归一化（`reduction="sum" / global_valid_tokens`） |
| 扩词表后一进入 `loss.backward()` 立即 OOM | 物化了完整 FP32 `[B, S, V]` logits 及梯度 | CUDA memory snapshot backward 峰值 | 启用 Liger Kernel `LigerFusedLinearCrossEntropyLoss` 或 Apple CCE |
| 某条长样本中全都是 prompt（没有 assistant token），训练报 NaN | `targets` 全为 `-100`，有效分母 `n_valid = 0` 触发 `0 / 0` | 样本级有效 token 计数 | 数据 packing/过滤阶段剔除有效标签为 0 的截断样本 |
| 换用更大词表重训后，汇报 PPL 上升被误判为“模型退化” | 直接对比了不同 tokenizer 的每 token PPL | BPB（bits-per-byte）与下游基准 | 统一用 `BPB` 汇报跨词表语言建模效率 |

::: details 进阶深挖：为什么 Z-loss 不改变 Softmax 概率却能拯救训练稳定？
Softmax 具有**全局平移不变性**：对 logits 向量 $z$ 的每一个分量同时加上任意常数 $c$，输出概率分布完全不变：

$$\text{softmax}(z + c \cdot \mathbf{1}) = \text{softmax}(z), \qquad \text{LogSumExp}(z + c \cdot \mathbf{1}) = \text{LogSumExp}(z) + c$$

这意味着纯交叉熵损失对 logits 的**整体偏移量 $c$ 梯度为零**（$\sum_i (p_i - \mathbb{I}[i=y]) = 0$）。在长时间低精度训练与 AdamW 噪声累积下，$\log Z = \text{LogSumExp}(z)$ 可能沿零梯度方向持续漂移到几十甚至上百，触发 BF16 精度崩溃与指数溢出。

PaLM 引入的 **Z-loss** $\alpha_z (\log Z)^2$ 在不扭曲最优概率分布的前提下，专门惩罚配分函数对数偏离 $0$ 的自由度，把 $\log Z$ 软锚定在 $0$ 附近（即 $Z \approx 1$），从而大幅降低超大模型训练中期的 loss spike 频率。MoE 架构中的 `router z-loss` 遵循完全相同的数学原理。
:::

## 五、延伸阅读与关联实验

- [解码与采样策略详解](/basics/decoding)：推理期如何利用 Temperature、Top-P、Min-P 与约束掩码变换 logits。
- [分布式训练显存账本](/basics/distributed-training-memory)：把 logits 显存纳入 7B/70B 单卡训练总账。
- [FlashAttention 深入](/advanced/flash-attention)：Online Softmax 在注意力分块中的同源推导。
- [训练底层原理](/advanced/training-internals)：BF16/FP8 混合精度、loss spike 排障与梯度裁剪。
- [MoE 训练与专家并行](/pretraining/moe-training)：Router Z-loss 与负载均衡辅助损失。
- [模型评估与幻觉](/evaluation/evaluation) 与 [量化实战深入](/inference/quantization)：PPL 在量化初筛中的边界。
- [手撕代码题解集](/interview/coding-problems)：稳定 Softmax 与交叉熵白板代码模板。

## 六、高频面试追问

**Q1：Softmax 为什么要先减去最大值？数学上等价吗？**
完全等价，因为 $\frac{e^{z_i - m}}{\sum_j e^{z_j - m}} = \frac{e^{-m} e^{z_i}}{e^{-m} \sum_j e^{z_j}}$。不减最大值时，FP16 在 $z > 11.1$、FP32 在 $z > 88.7$ 就会指数上溢为 `inf` 并产出 `NaN`。减去 $m = \max_j z_j$ 后最大指数恒为 $e^0 = 1$，彻底杜绝上溢，分母也保证 $\ge 1$ 不会除零。

**Q2：为什么训练用 `log_softmax + nll_loss`（融合 `F.cross_entropy`），而不是先 `softmax` 再 `torch.log`？**
两点原因：一是极小 logits 经 `softmax` 可能下溢为精确的 `0.0`，再取 `log(0)` 直接得 `-inf` 导致梯度 NaN；二是分步计算引入额外舍入误差与 HBM 读写。融合公式 $z_i - m - \log \sum e^{z_j - m}$ 避免了对 0 取对数且数值更精确。

**Q3：Softmax + 交叉熵对 logits 的梯度公式是什么？有什么优点？**
梯度为 $\frac{\partial \ell}{\partial z_i} = p_i - \mathbb{I}[i = y]$（预测概率减真实 one-hot 分布）。形式极简、无除法项、各分量严格有界于 $[-1, 1]$，不会像均方误差配 Sigmoid 那样在饱和区出现梯度消失。

**Q4：两个开源模型 A（PPL 6.1）和 B（PPL 9.8），能直接说 A 更好吗？**
不能，除非确认两者使用**完全相同的 Tokenizer、相同的评测语料与相同的滑动窗口长度**。大词表模型的 token 级 PPL 天然偏高，因为每步预测的信息量更大；跨词表公平比较必须换算为 **Bits-Per-Byte（BPB）**。此外，PPL 低也不完全等价于指令遵循或推理能力强。

**Q5：为什么现代 LLM 预训练基本不用 Label Smoothing？**
Label Smoothing 把真实标签软化为 $1-\epsilon$，在早期小规模分类/机器翻译任务中用于防过拟合。但在万亿 token 预训练下过拟合不是主要矛盾，它反而会抬高损失理论下限、**破坏模型输出概率的真实校准性**、恶化 PPL，并影响下游蒸馏、采样与置信度估计。

**Q6：什么是 Cut Cross-Entropy？它是有损近似吗？**
不是近似，是**数学严格等价的 IO-aware 融合算子**。它借鉴 FlashAttention 的分块思想，不把完整的 `[B, S, V]` FP32 logits 写回 HBM，而是直接拿着隐藏状态 $H$ 和 `LM Head` 权重 $W_{\text{lm}}$ 在片上 SRAM 分块计算点积并维护 online `logsumexp`，反向再按需重算块内概率，可将大词表 loss 显存压降 $95$% 以上。

**Q7：SFT 梯度累积时，对每个 micro-batch 的平均 loss 求平均有什么坑？**
若各 micro-batch 被 `-100` 屏蔽掉的 prompt 比例不同（比如 batch A 有 50 个有效 assistant token，batch B 有 1500 个），简单对两个 batch 的 mean loss 取平均会让短样本中每个 token 的梯度权重被放大 30 倍，系统性偏置向短回答。正确做法是在整个全局 batch 内按 `sum(loss) / sum(valid_tokens)` 归一化。
