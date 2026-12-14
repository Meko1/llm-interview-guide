---
title: "状态空间模型与 Mamba：S4、选择性 S6、Mamba-2 SSD 与混合架构"
stageId: l4-mastery
trackRole: deep-dive
order: 250
difficulty: 进阶
readingTime: 26 分钟
updated: "2026-12"
prerequisites:
  - text: 线性注意力与混合架构
    link: /basics/linear-attention
  - text: 长上下文专题
    link: /basics/long-context
  - text: Attention 与变体
    link: /basics/attention
outcomes:
  - 能够写出连续到离散（ZOH）状态空间方程，并解释 S4 同时具备卷积并行训练与 RNN 常数显存推理的原因
  - 能够拆解 Mamba-1（选择性 S6 + 硬件感知并行扫描）解决 LTI 系统内容盲视的核心创新
  - 能够阐明 Mamba-2 的结构化状态空间对偶性（SSD），打通 SSM 与线性注意力的统一矩阵视角
  - 能够分析纯 SSM 在精确关联回忆（Recall）上的理论信息下界，以及 2025-2026 混合架构的工程收敛
---

# 状态空间模型与 Mamba（SSM）

::: tip 对应主线章节
理解次二次（Sub-quadratic）架构如何降低长上下文推理显存与 TCO，可配合阅读 **[L4-05 推理优化与容量规划](/learn/l4-mastery/05-inference-and-capacity)** 与 **[长上下文专题](/basics/long-context)**。
:::

> **定位与姊妹页分工**：本页聚焦 **控制论启发的状态空间模型（S4 -> Mamba-1 S6 -> Mamba-2 SSD）的数学推导、对偶矩阵等价性与混合模型选型**。广义线性注意力族（RWKV / RetNet / Gated DeltaNet / GLA / Lightning Attention）横向对比见姊妹页 [线性注意力与混合架构](/basics/linear-attention)；标准 Softmax 注意力与 FlashAttention 见 [Attention 与变体](/basics/attention) 与 [FlashAttention 深入](/advanced/flash-attention)。

## 一、2025-2026 现状校准：从“取代 Transformer”转向“SSM + Attention 混合共生”

标准 Softmax Transformer 在超长序列上面临双重瓶颈：**训练/Prefill 注意力复杂度 $O(N^2)$**，以及 **推理 KV Cache 随长度 $O(N)$ 线性膨胀**。

2023–2024 年 Mamba-1/2 曾引发“能否彻底取代 Transformer”的热议；到 2025–2026 年，大量大规模实证（**Jamba 1.5、NVIDIA Nemotron-H / Hymba、IBM Bamba、Zamba 2、Qwen3-Next 混合线性探索**）给出了冷静而一致的工程答案：
1. **纯 SSM 无法在精确回忆（Associative Recall / 大海捞针 / 多轮精确复制）上匹敌 Softmax Attention**——这是**固定状态大小 vs 无界 KV 存储**的信息论硬权衡。
2. **混合架构（Hybrid：约 75%–90% Mamba/线性层 + 10%–25% 全注意力层，常叠加 MoE）是当前最佳甜点**：在 128K–256K 上下文上，KV Cache 直接砍掉 **5×–10×**、高并发吞吐提升 **2×–4×**，同时几乎完整保住精确检索与复杂推理能力。
3. **Mamba-2 (SSD) 打通了 SSM 与 Linear Attention 的统一数学理论**，使训练可以像 Transformer 一样吃满 GPU **Tensor Core 矩阵乘（MatMul）**，告别慢速定制扫描。

## 二、从连续 SSM 到 S4、Mamba-1 与 Mamba-2

### 2.1 经典连续与离散 LTI 状态空间（S4）

连续时间线性时不变（LTI）系统通过固定维度隐状态 $h(t) \in \mathbb{R}^{N}$ 映射 $x(t) \to y(t)$：

$$h'(t) = \mathbf{A} h(t) + \mathbf{B} x(t), \qquad y(t) = \mathbf{C} h(t)$$

经**零阶保持（ZOH, Zero-Order Hold）**按步长 $\Delta$ 离散化（$\bar{\mathbf{A}} = \exp(\Delta \mathbf{A})$，$\bar{\mathbf{B}} = (\Delta \mathbf{A})^{-1}(\exp(\Delta \mathbf{A}) - I)\Delta \mathbf{B} \approx \Delta \mathbf{B}$）：

$$h_t = \bar{\mathbf{A}} h_{t-1} + \bar{\mathbf{B}} x_t, \qquad y_t = \mathbf{C} h_t$$

因为 $\bar{\mathbf{A}}, \bar{\mathbf{B}}, \mathbf{C}$ **不随时间 $t$ 变化（时不变）**，它天然拥有**两种等价计算视图**：
- **训练期（全局卷积）**：$y = x * \bar{\mathbf{K}}$，卷积核 $\bar{\mathbf{K}} = (\mathbf{C}\bar{\mathbf{B}}, \mathbf{C}\bar{\mathbf{A}}\bar{\mathbf{B}}, \dots, \mathbf{C}\bar{\mathbf{A}}^{L-1}\bar{\mathbf{B}})$，可用 FFT 在 $O(L \log L)$ 内并行训练；
- **推理期（RNN 递推）**：每步只需保存**固定大小状态 $h_{t-1}$**，单步耗时 $O(1)$、显存 $O(1)$，**完全无需 KV Cache**。

### 2.2 Mamba-1（S6：Selective SSM）

S4 擅长音频、传感器等连续信号，但在自然语言上惨败，根因是 **LTI 矩阵固定不变，无法根据当前 Token 内容决定“记住还是忘掉”**（例如遇到关键手机号应重度写入，遇到停用词/填充噪声应直接跳过）。

Mamba-1 让 **$\Delta_t, \mathbf{B}_t, \mathbf{C}_t$ 成为输入 $x_t$ 的线性投影函数（Selection Mechanism）**：
- 当 $\Delta_t$ 较大时：$\bar{\mathbf{A}}_t = e^{\Delta_t A} \to 0$（遗忘旧状态），$\bar{\mathbf{B}}_t x_t$ 放大（**重度写入当前重要 Token**）；
- 当 $\Delta_t \to 0$ 时：$\bar{\mathbf{A}}_t \to I$（**原样保持历史状态**），忽略当前无关噪声。

失去时不变性后不能再用 FFT 卷积；Mamba-1 利用离散线性递推的**结合律**，设计了**硬件感知并行前缀扫描（Hardware-Aware Parallel Scan）**：直接在 GPU **高速 SRAM** 里完成离散化与扫描，避免把巨大的 $(B, L, D, N)$ 展开状态写回慢速 HBM（与 FlashAttention 同源的 IO-Aware 思想）。

### 2.3 Mamba-2（SSD：结构化状态空间对偶性）

Dao & Gu（ICML 2024）将 $\mathbf{A}_t$ 进一步简化为**标量对角 $a_t I$**（类似每头一个标量遗忘门），证明标量选择性 SSM 与 **带衰减掩码的线性注意力** 数学完全等价：

$$y = \underbrace{\big(L \odot (C B^{\top})\big)}_{\text{半可分矩阵 } M} x, \qquad L_{ij} = \begin{cases} \prod_{k=j+1}^{i} a_k & i \ge j \\ 0 & i < j \end{cases}$$

对照注意力符号：**$C \leftrightarrow Q$、$B \leftrightarrow K$、$x \leftrightarrow V$、$L \leftrightarrow \text{因果衰减掩码}$**。借助 **Chunkwise 分块混合计算**（块内用矩阵乘吃满 Tensor Core，块间用极小状态递推），Mamba-2 把状态维度从 `N=16` 扩到 **`N=64–256`**（显著提升记忆容量），同时训练速度比 Mamba-1 快 **2×–8×**。

## 三、架构横向对比矩阵

| 维度 | Standard Transformer (GQA) | Mamba-1 (S6) | Mamba-2 (SSD) | Hybrid (Mamba + Attn + MoE) |
| --- | --- | --- | --- | --- |
| **训练 / Prefill 复杂度** | $O(L^2 d)$ | $O(L d N)$ | $O(L d N)$（**Tensor Core 友好**） | 绝大多数层 $O(L)$，少数层 $O(L^2)$ |
| **单请求推理状态显存** | **$O(L)$**（随长度线性增长） | **$O(1)$**（固定 $D \times N$） | **$O(1)$**（固定，更大 $N$） | 仅保留 ~10%–25% 层的 KV（**降 5×–10×**） |
| **状态压缩方式** | 无损保存全部历史 K/V | 对角衰减线性有损压缩 | 标量衰减块矩阵压缩 | 压缩状态 + 全历史精准检索互补 |
| **精确回忆 / 复制 / 电话簿** | **极强** | 弱 | 中（仍弱于 Attention） | **接近纯 Transformer** |
| **前缀缓存 (Prefix Cache)** | 极易（按 block 任意截断复用） | 仅能缓存特定检查点状态 $h_t$ | 同左（需快照状态） | 需同时管理 KV Block + SSM State 快照 |
| **代表模型** | LLaMA 3、Qwen 3 | Mamba-2.8B | Mamba2-2.7B / Codestral Mamba | **Jamba 1.5、Nemotron-H、Bamba、Hymba** |

## 四、可运行 Python 验证：SSM 递推形式 vs SSD 对偶矩阵形式严格等价

```python
import math

def verify_ssd_duality(seq_len: int = 8, state_dim: int = 4) -> None:
    """验证 Mamba-2 标量 SSM 顺序递推与对偶下三角矩阵乘法在数值上完全一致。"""
    # 构造确定性测试输入: x (L,), a (L,) in (0,1), B (L, N), C (L, N)
    x = [math.sin(t + 1.0) for t in range(seq_len)]
    a = [0.7 + 0.03 * (t % 5) for t in range(seq_len)]
    B = [[math.cos((t + 1) * (n + 0.5)) * 0.5 for n in range(state_dim)] for t in range(seq_len)]
    C = [[math.sin((t + 0.5) * (n + 1.0)) * 0.5 for n in range(state_dim)] for t in range(seq_len)]

    # 1. RNN 顺序递推视图: h_t = a_t * h_{t-1} + B_t * x_t; y_t = C_t^T h_t  (O(1) 推理状态)
    h = [0.0] * state_dim
    y_rnn = []
    for t in range(seq_len):
        h = [a[t] * h[n] + B[t][n] * x[t] for n in range(state_dim)]
        y_rnn.append(sum(C[t][n] * h[n] for n in range(state_dim)))

    # 2. SSD 对偶矩阵视图: y = (L_mask * (C @ B^T)) @ x  (Tensor Core 并行训练)
    y_mat = []
    for i in range(seq_len):
        acc = 0.0
        for j in range(i + 1):
            decay = 1.0
            for k in range(j + 1, i + 1):
                decay *= a[k]
            cb_ij = sum(C[i][n] * B[j][n] for n in range(state_dim))
            acc += decay * cb_ij * x[j]
        y_mat.append(acc)

    max_diff = max(abs(u - v) for u, v in zip(y_rnn, y_mat))
    print(f"Max abs diff (RNN vs SSD Dual Matrix): {max_diff:.3e}")
    assert max_diff < 1e-12

verify_ssd_duality()
```

## 五、工程落地常见踩坑与排障表

| 现象 | 常见根因 | 修复方案 |
| --- | --- | --- |
| **用纯 Mamba 模型做 RAG 精确抽号/长文档拷贝频繁出错** | 固定大小状态 $h_t$ 的香农信息容量有限，无法无损记住 10 万字中任意随机 UUID | 改用 **Hybrid 混合架构**（每 4–8 层插 1 层 Softmax Attention）或外挂检索缩短输入 |
| **序列 Packing 训练时，后一条样本泄漏了前一条的状态** | Mamba 递推不像 Attention 那样靠 2D 掩码隔离，跨文档未清零 $h_t$ | 在每个 EOS 文档边界处**强制将衰减因子 $a_t = 0$** 重置隐状态（传 `seq_idx` 给 SSD kernel） |
| **vLLM / SGLang 服务混合模型时 Prefix Caching 命中率低** | KV Cache 可以按任意 Token 切片，而 SSM 状态 $h_t$ **只能向前递推、无法回退减法** | 在固定块边界周期性保存 SSM State 快照，或升级支持 Mamba Prefix Cache 的新版推理引擎 |
| **与投机解码混用时拒绝草稿后状态错乱** | 验证 $K$ 个草稿后前进了 $K$ 步，若第 2 步被拒必须把 SSM $h_t$ 回滚到第 1 步 | 在 Verify 前**备份旧状态**，或仅在草稿验证后对被接受前缀保存中间状态 |

## 六、延伸阅读

- [线性注意力与混合架构](/basics/linear-attention)：RWKV、Gated DeltaNet、GLA 与 Lightning Attention
- [长上下文专题](/basics/long-context)：RoPE 外推、YaRN 与长文本有效召回评估
- [掩码与序列打包](/basics/masks-padding)：Packing 时的因果掩码与线性状态泄漏防范
- [FlashAttention 深入](/advanced/flash-attention)：对比 IO-Aware Attention 与 Mamba SRAM Scan

## 七、高频面试追问

**Q1：用信息论直觉解释，为什么纯 SSM / RNN 在“长文本精确复制”上永远有理论天花板？**
复制一段长度为 $L$ 的随机比特串需要存储 $\Omega(L)$ bits 信息。Softmax Transformer 的 KV Cache 随长度 $L$ 线性增长，本质是**可随机寻址的外置内存**，容量 $\Omega(L)$；而纯 SSM 的隐状态 $h_t$ 维度固定（$D \times N$ 个浮点数），属于**常数容量 $O(1)$ 的有损压缩瓶**。一旦 $L$ 超过状态容量上限，按鸽巢原理必然丢失早期低频精确细节。

**Q2：Mamba-1 里的 $\Delta_t$ 步长在直觉上对应传统 LSTM/GRU 里的什么机制？**
精确对应 **门控（Gating）机制**。当离散化步长 $\Delta_t \to 0$ 时，$\bar{A}_t = \exp(\Delta_t A) \to 1$ 且 $\bar{B}_t \to 0$，等价于遗忘门全开、输入门关闭（保持旧记忆、跳过当前无关词）；当 $\Delta_t$ 增大时，$\bar{A}_t \to 0$ 且 $\bar{B}_t$ 变大，等价于清空旧记忆并写入当前关键新信息。

**Q3：Mamba-2 相比 Mamba-1 最大的工程突破是什么？**
把状态转移矩阵 $A_t$ 约束为每头标量 $a_t I$，揭示了 SSM 与带衰减线性注意力的**对偶性（SSD）**。这让训练核心从“低算力利用率的定制 CUDA Associative Scan”升级为 **“分块 Tensor Core 矩阵乘法（Chunkwise MatMul）”**——既能把硬件算力利用率拉满（快 2×–8×），又能把隐状态维度 $N$ 扩大 4×–16× 增强记忆力，还天然适配多头张量并行（TP）。

**Q4：为什么 Jamba / Nemotron-H 这类混合架构只需要插 10%–15% 的 Attention 层，召回就能接近纯 Transformer？**
经验与电路分析表明，Transformer 几十层中并不需要**每一层**都做全局精确 Token 拷贝——绝大多数层负责局部语法组合、特征平滑与知识变换（这正是 SSM 极擅长的）；只需在关键中高层保留少数 **Induction Head / 全局检索 Attention 层** 充当“随机访问索引器”，就能让全网恢复精确回忆与 In-Context Learning 能力。

**Q5：为什么说“增量更新规则”方面，Gated DeltaNet 等 2025 变体又比 Mamba-2 往前走了一步？**
Mamba-2 的状态更新 $S_t = a_t S_{t-1} + v_t k_t^{\top}$ 是**纯加法写入**，如果同一个 key $k$ 的值在后文被更新，旧值只能靠全局衰减慢慢淡掉，容易发生键值干扰（Memory Interference）；**Delta Rule / Gated DeltaNet** 在写入前先按当前 $S_{t-1} k_t$ 擦除旧值再写误差项 $S_t = a_t S_{t-1}(I - \beta_t k_t k_t^{\top}) + \beta_t v_t k_t^{\top}$，类似在线梯度下降覆写，大幅提升了有限状态下的键值更新准确率。
