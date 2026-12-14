---
title: "Attention 与变体：从 Self-Attention 到 GQA 与 MLA"
stageId: l2-foundation
trackRole: deep-dive
order: 101
difficulty: 基础
readingTime: 25 分钟
updated: "2026-12"
prerequisites:
  - text: "L2-01 应用视角的模型底层机制"
    link: /learn/l2-foundation/01-internals-for-app-devs
  - text: "Transformer 架构详解"
    link: /basics/transformer
outcomes:
  - 掌握 Self-Attention、多头投影、缩放因子与 Cross-Attention 的精确张量维度与梯度稳定机制
  - 能够推导并定量对比 MHA、MQA、GQA 与 DeepSeek MLA 的 KV Cache 显存占用与矩阵吸收原理
  - 识别长上下文生产中的 Prefill 算力墙、Decode 带宽墙与 Attention Sink 问题并定位工程抓手
---

# Attention 与变体：从 Self-Attention 到 GQA 与 MLA

> **定位与姊妹页分工**：本页是注意力机制的 **Concept Home**，聚焦 Self-Attention 数学本质、多头维度走查、MHA/MQA/GQA/MLA 演进、Cross-Attention 与稀疏/滑窗变体。底层 GPU SRAM/HBM 分块融合内核见 [FlashAttention 深入](/advanced/flash-attention)，线性复杂度递推替代方案见 [线性注意力与混合架构](/basics/linear-attention)，线上应用侧 TTFT/TPOT 与并发映射见 [应用视角的模型底层机制](/learn/l2-foundation/01-internals-for-app-devs)。

## 一、2025-2026 现状与核心问题

现代大语言模型的底层主干已稳定收敛到 Decoder-only Transformer，但注意力层依然是制约长上下文成本与高并发吞吐的第一瓶颈。2025-2026 年主流旗舰模型（Llama 3/4、Qwen3、DeepSeek-V3/R1、Mistral 系列）在注意力设计上围绕同一对矛盾演进：**如何同时压低 Prefill 的 $O(n^2)$ 算力开销与 Decode 阶段的 KV Cache 显存/带宽开销，且不损伤长程精确检索（Needle-in-a-Haystack）能力**。

这一矛盾驱动了三条主流工程路线：

1. **KV 共享与低秩压缩**：从 MHA 到 GQA 成为稠密/MoE 模型标配，DeepSeek 系列则以 MLA（Multi-Head Latent Attention）将 KV Cache 压缩至 GQA 的数分之一。
2. **数值稳定性增强**：超大规模训练与长序列外推中，Qwen3 等现代架构普遍引入 **QK-Norm**（对 Q、K 在点积前做 RMSNorm），从根源抑制注意力 logits 爆炸。
3. **动态稀疏与混合窗口**：在 128K 到 1M 窗口下，Sliding Window Attention（SWA）、Attention Sink 与可训练稀疏注意力（如 DeepSeek NSA/DSA、MoBA）开始与全注意力层混合排布。

![注意力架构演进：MHA -> GQA -> MLA -> 原生稀疏（NSA）](/diagrams/attention-mla-gqa-compare.svg)

## 二、Self-Attention 数学原理与维度走查

### 2.1 QKV 投影与缩放点积

设输入隐藏状态为 $X \in \mathbb{R}^{B \times n \times d_{\text{model}}}$，通过三个可学习线性投影矩阵 $W_Q, W_K, W_V$ 映射为查询（Query）、键（Key）和值（Value）：

$$Q = X W_Q, \quad K = X W_K, \quad V = X W_V$$

缩放点积注意力（Scaled Dot-Product Attention）定义为：

$$\text{Attention}(Q, K, V) = \text{softmax}\left(\frac{Q K^T}{\sqrt{d_k}} + M\right) V$$

其中 $M \in \mathbb{R}^{n \times n}$ 为加性掩码矩阵（因果掩码中未来位置为 $-\infty$，可见位置为 $0$）。工程上通常把 $W_Q, W_K, W_V$ 合并为单次 GEMM `W_qkv` 投影后再切分，以减少 kernel 启动次数并提升张量核利用率。

### 2.2 为什么必须除以 sqrt(d_k) 与 QK-Norm

假设 $q, k \in \mathbb{R}^{d_k}$ 的各分量独立同分布，满足均值为 0、方差为 1，则点积 $s = \sum_{i=1}^{d_k} q_i k_i$ 的均值为 0，方差满足：

$$\text{Var}(s) = \sum_{i=1}^{d_k} \text{Var}(q_i k_i) = d_k$$

当单头维度 $d_k = 128$ 时，点积标准差达到 $\sqrt{128} \approx 11.3$。未经缩放的极大 logits 会将 softmax 推入梯度趋零的饱和区（分布接近 one-hot），导致反向传播梯度消失、训练发散。除以 $\sqrt{d_k}$ 后点积方差重新拉回 1 量级。

> **2025-2026 训练实战补充**：$\sqrt{d_k}$ 仅保证初始化阶段的方差尺度；随着训练推进，权重范数增长仍会导致某些层的注意力 logits 达到数十甚至上百（即 attention logit growth）。现代模型（如 Gemma 2/3、Qwen3）在注意力内部采用 **QK-Norm** 或 logit soft-capping 稳定深层梯度，详见 [训练深入](/advanced/training-internals)。

### 2.3 多头注意力（MHA）与张量形状流转

多头注意力将 $d_{\text{model}}$ 拆分为 $H$ 个独立子空间（通常 $d_h = d_{\text{model}} / H \in \{64, 128\}$），让不同头并行捕捉句法依赖、长程指代、位置偏移和实体对齐：

$$\text{MultiHead}(X) = \text{Concat}(\text{head}_1, \dots, \text{head}_H) W_O$$

以 $B=2, n=512, d_{\text{model}}=4096, H=32, d_h=128$ 为例：

```text
X: (2, 512, 4096)
  |-- W_qkv 投影与重排 --> Q, K, V: (2, 32, 512, 128)
  |-- RoPE 注入位置 -----> Q_rot, K_rot: (2, 32, 512, 128)
  |-- Q @ K^T / sqrt(128) + CausalMask --> Scores: (2, 32, 512, 512)
  |-- Softmax -----------> Weights: (2, 32, 512, 512)
  |-- Weights @ V -------> Context: (2, 32, 512, 128)
  |-- Transpose+Reshape -> Concat: (2, 512, 4096)
  |-- @ W_O -------------> Output: (2, 512, 4096)
```

单层标准 MHA 的投影参数量为 $4 d_{\text{model}}^2$（Q/K/V/O 四个方阵）；计算量中，线性投影占 $O(B n d_{\text{model}}^2)$，两次注意力矩阵乘占 $O(B n^2 d_{\text{model}})$。

## 三、MHA 到 MQA、GQA 与 DeepSeek MLA 演进

自回归推理时，历史 token 的 K 和 V 被存入 **KV Cache** 以避免重算，但每生成 1 个 token 都必须从 HBM 读取全部历史 KV。单层每 token 的 KV Cache 字节数（设精度字节数为 $b$，BF16 下 $b=2$）为：

$$\text{KV}_{\text{MHA/GQA}} = 2 \times H_{kv} \times d_h \times b$$

因为推理 Decode 阶段受显存容量和 HBM 带宽双重限制，而 Query 不需要缓存，演进主线全部集中在压缩 K、V 存储维度。

### 3.1 四代注意力机制横向对比

假设统一基线：$L=64$ 层、$H_q=64$、$d_h=128$、BF16（$b=2$ 字节）、单请求上下文 $S=32768$（32K tokens），下表给出单请求总 KV Cache 与核心权衡：

| 机制 | KV 头数 / 压缩维 | 每层每 Token 元素数 | 32K 单请求 KV 显存 | 相对 MHA 压缩比 | 表达能力与代表模型 |
| :--- | :--- | ---: | ---: | ---: | :--- |
| **MHA** | $H_{kv} = 64$ | 16384 | 64.00 GiB | 1.0x | 最强；GPT-3、Llama-1 |
| **GQA-8** | $H_{kv} = 8$（8 组） | 2048 | 8.00 GiB | 8.0x | 近乎无损；Llama 3、Qwen2.5/3 |
| **MQA** | $H_{kv} = 1$ | 256 | 1.00 GiB | 64.0x | 质量略降、训练稳定性差；PaLM、Falcon |
| **MLA** | $d_c = 512, d_h^R = 64$ | 576 | 2.25 GiB | 28.4x | 优于同显存 GQA；DeepSeek-V2/V3/R1 |

### 3.2 DeepSeek MLA 的联合低秩压缩

MLA（Multi-Head Latent Attention）不在头维度做硬分组，而是将当前隐状态 $h_t$ 联合投影为一个低维潜在向量 $c_t^{KV} \in \mathbb{R}^{d_c}$（典型 $d_c = 512$），推理时**只缓存 $c_t^{KV}$ 和一个极小的共享 RoPE 键向量 $k_t^R \in \mathbb{R}^{d_h^R}$**：

$$c_t^{KV} = W^{DKV} h_t, \quad k_t^C = W^{UK} c_t^{KV}, \quad v_t^C = W^{UV} c_t^{KV}$$

由于 RoPE 旋转矩阵与上投影 $W^{UK}$ 不满足交换律，MLA 提出 **Decoupled RoPE**：将每个头的 Query 和 Key 拆分为「无位置内容部分（Content）」与「带位置旋转部分（RoPE）」，拼接后做点积：

$$q_{t,i} = [q_{t,i}^C;\; q_{t,i}^R], \quad k_{t,i} = [k_{t,i}^C;\; k_t^R]$$

每层每 token 只需缓存 $d_c + d_h^R = 512 + 64 = 576$ 个标量，远小于 GQA-8 的 2048 个标量，同时保留了多头独立子空间的丰富表达力。详细架构演进见 [DeepSeek 专题](/models/deepseek)。

## 四、Cross-Attention、滑窗与稀疏注意力

### 4.1 Cross-Attention（交叉注意力）

与 Self-Attention 的 Q/K/V 均来自同一序列不同，Cross-Attention 由目标序列提供 Query（$Q = X_{\text{dec}} W_Q$），由源序列提供 Key 和 Value（$K = X_{\text{enc}} W_K, V = X_{\text{enc}} W_V$）。常见于两类场景：

- **Encoder-Decoder 架构**（T5、Whisper、翻译模型）：Decoder 利用 Cross-Attention 对齐源端特征，且源端 K/V 在整个解码过程中只需计算并缓存一次。
- **多模态融合**（Flamingo、Llama 3.2 Vision）：通过 Cross-Attention 将视觉编码器输出的图像 Patch 特征注入语言模型中间层，避免把数千视觉 token 直接塞进自回归主序列。详见 [多模态大模型](/multimodal/multimodal)。

### 4.2 滑窗、Attention Sink 与稀疏注意力

面对 128K 到 1M 长上下文，纯密集注意力的 $O(n^2)$ Prefill 算力即便有 FlashAttention 仍代价高昂：

- **滑动窗口注意力（SWA）**：每个 token 仅关注最近 $W$ 个位置（如 $W=4096$），复杂度降为 $O(nW)$，KV Cache 上限锁定为 $W$。通过 $L$ 层堆叠，理论感受野可达 $L \times W$，但单跳远距精确检索弱于全局层。主流做法是**滑窗层与全局层交替混排**（如 Gemma 2/3、Mistral 局部/全局混合）。
- **Attention Sink（StreamingLLM）**：实验发现无论语义如何，序列最前 1 到 4 个初始 token（如 `<bos>`）会吸收大量注意力权重作为「概率分布泄洪口」。流式淘汰旧 KV 时一旦丢弃初始 token，模型困惑度会瞬间崩溃；保留初始 4 个 Sink Token 加上最近 $W$ 个窗口即可实现稳定无限流式生成。
- **硬件对齐动态稀疏（NSA / MoBA / DSA）**：2025 年兴起的原生可训练稀疏注意力（如 DeepSeek NSA）将历史 KV 组织为压缩粗粒度块、动态 Top-k 精选细粒度块和局部滑窗三路并行，在保持长文检索精度的同时显著降低 Prefill 与 Decode 延迟。更多长上下文技术见 [长上下文专题](/basics/long-context)。

## 五、纯 Python 可运行算例：GQA Causal Attention 维度走查

下面这段零外部依赖的纯 Python 代码完整复现了 **GQA 因果自注意力**的前向计算、KV 广播映射以及 KV Cache 显存对比账本，可直接用 `python3` 运行核对每个张量形状与数值。

```python
import math


def causal_gqa_forward(x, w_q, w_k, w_v, w_o, num_q_heads=4, num_kv_heads=2):
    """
    纯 Python 实现单样本 GQA 因果注意力前向。
    x: [seq_len, d_model]
    """
    seq_len = len(x)
    d_model = len(x[0])
    assert num_q_heads % num_kv_heads == 0
    d_head = d_model // num_q_heads
    group_size = num_q_heads // num_kv_heads

    def matmul(a, b):
        # a: [M, K], b: [K, N] -> [M, N]
        m, k, n = len(a), len(b), len(b[0])
        return [[sum(a[i][p] * b[p][j] for p in range(k)) for j in range(n)] for i in range(m)]

    q_all = matmul(x, w_q)  # [S, H_q * d_h]
    k_all = matmul(x, w_k)  # [S, H_kv * d_h]
    v_all = matmul(x, w_v)  # [S, H_kv * d_h]

    scale = 1.0 / math.sqrt(d_head)
    head_outputs = [[] for _ in range(seq_len)]

    for h in range(num_q_heads):
        kv_h = h // group_size  # GQA 核心：同组 Q 头共享同一个 KV 头
        q_h = [row[h * d_head : (h + 1) * d_head] for row in q_all]
        k_h = [row[kv_h * d_head : (kv_h + 1) * d_head] for row in k_all]
        v_h = [row[kv_h * d_head : (kv_h + 1) * d_head] for row in v_all]

        for t in range(seq_len):
            # 因果掩码：仅计算 j <= t 的点积（等价于 j > t 置 -inf）
            scores = [sum(q_h[t][c] * k_h[j][c] for c in range(d_head)) * scale for j in range(t + 1)]
            max_s = max(scores)
            exps = [math.exp(s - max_s) for s in scores]
            denom = sum(exps)
            probs = [e / denom for e in exps]
            ctx = [sum(probs[j] * v_h[j][c] for j in range(t + 1)) for c in range(d_head)]
            head_outputs[t].extend(ctx)

    out = matmul(head_outputs, w_o)  # [S, d_model]
    return out


def kv_cache_gib(layers, seq_len, batch, elems_per_token_per_layer, dtype_bytes=2):
    total_bytes = layers * seq_len * batch * elems_per_token_per_layer * dtype_bytes
    return total_bytes / (1024 ** 3)


if __name__ == "__main__":
    # 1. 小尺寸张量走查: seq_len=3, d_model=8, H_q=4, H_kv=2, d_head=2
    x = [[0.1 * (t + c + 1) for c in range(8)] for t in range(3)]
    w_q = [[0.05 if i == j else 0.01 for j in range(8)] for i in range(8)]
    w_k = [[0.05 if i == j else 0.01 for j in range(4)] for i in range(8)]
    w_v = [[0.05 if i == j else 0.01 for j in range(4)] for i in range(8)]
    w_o = [[0.1 if i == j else 0.0 for j in range(8)] for i in range(8)]
    y = causal_gqa_forward(x, w_q, w_k, w_v, w_o, num_q_heads=4, num_kv_heads=2)
    print(f"GQA Output shape: ({len(y)}, {len(y[0])}), first token[:3]={[round(v, 5) for v in y[0][:3]]}")

    # 2. 64 层 32K 上下文并发=4 时的 KV Cache 显存账本 (BF16)
    for name, elems in [("MHA-64", 2 * 64 * 128), ("GQA-8", 2 * 8 * 128), ("MLA-576", 512 + 64)]:
        mem = kv_cache_gib(layers=64, seq_len=32768, batch=4, elems_per_token_per_layer=elems)
        print(f"{name:8s} -> 4x32K KV Cache = {mem:6.2f} GiB")
```

## 六、生产瓶颈与排障清单

| 生产现象 | 根因定位 | 诊断与验证手段 | 工程修复动作 |
| :--- | :--- | :--- | :--- |
| 长输入 TTFT 呈超线性飙升 | Prefill 阶段 $O(n^2 d)$ 注意力矩阵乘进入算力瓶颈 | 对比 4K 与 32K 输入下 Prefill 时延斜率 | 启用 FlashAttention-2/3、开启 Prefix Cache、拆分超长输入或启用 Chunked Prefill |
| 高并发 Decode 显存 OOM 或频繁抢占 | KV Cache 随并发与上下文线性膨胀，超出 HBM 余量 | 监控引擎 KV Cache 利用率与 preemption 次数 | 换用 GQA/MLA 模型、开启 FP8 KV Cache、收紧历史上下文窗口 |
| 训练中后期出现注意力 NaN 或 loss 尖刺 | 权重增长导致 QK 点积尺度失控，BF16 softmax 精度塌缩 | 记录每层 max attention logit 与注意力熵 | 开启 QK-Norm、softmax 内部强制 FP32 归约、检查全 mask 行防 `0/0` |
| 流式截断旧上下文后输出突然乱码 | 丢弃了序列前部的 Attention Sink token | 保留首 4 token 后对比长文 PPL | 实施 Sink + Sliding Window 缓存策略而非单纯 FIFO 淘汰 |

::: details 深度推导：DeepSeek MLA 如何在推理 Decode 阶段实现矩阵吸收
在标准直觉里，若每步 Decode 都要先把缓存的 $c_t^{KV}$ 通过 $W^{UK}$ 和 $W^{UV}$ 还原成完整的 $K$、$V$，虽然省了显存，但计算量会大幅上升。MLA 在推理阶段利用矩阵乘法结合律完成**矩阵吸收（Matrix Absorption）**：

1. **Key 侧吸收**：第 $i$ 个头的无位置内容点积为：

$$(q_{t,i}^C)^T k_{j,i}^C = (h_t W_{Q,i}^C)^T (W_i^{UK} c_j^{KV}) = \left(h_t \left(W_{Q,i}^C (W_i^{UK})^T\right)\right)^T c_j^{KV}$$

只需将 $W_i^{UK}$ 离线吸收进 $W_{Q,i}^C$，Decode 时单步 Query 直接与压缩态 $c_j^{KV}$ 做点积，完全无需还原所有历史 $K$。

2. **Value 侧吸收**：加权求和后输出投影满足：

$$\left(\sum_j \alpha_{t,j} (W_i^{UV} c_j^{KV})\right) W_{O,i} = \left(\sum_j \alpha_{t,j} c_j^{KV}\right) (W_i^{UV} W_{O,i})$$

同样将 $W_i^{UV}$ 吸收进输出矩阵 $W_{O,i}$，先在低维空间对 $c_j^{KV}$ 加权聚合，再统一投影回 $d_{\text{model}}$。

3. **Prefill 与 Decode 分流**：矩阵吸收将单步计算转为低维空间运算，极大降低 Decode 的 HBM 访存压力；而在算力密集的 Prefill 阶段，由于 $q$ 序列很长，直接展开标准 FlashAttention 往往更快，生产推理引擎（如 vLLM、SGLang）会按阶段动态切换实现路径。
:::

## 七、延伸阅读

- [FlashAttention 深入](/advanced/flash-attention)：IO 感知分块、Online Softmax 与 SRAM/HBM 访存优化。
- [KV Cache 与显存管理](/inference/kv-cache)：PagedAttention、Prefix Cache 与 FP8 KV 量化细节。
- [线性注意力与混合架构](/basics/linear-attention)：用 $O(n)$ 固定状态递推替代 $O(n^2)$ Softmax 的权衡。
- [Mask 与 Padding](/basics/masks-padding)：因果掩码、Padding 掩码与 Packing 防泄漏实现。
- [应用视角的模型底层机制](/learn/l2-foundation/01-internals-for-app-devs)：注意力机制如何直接映射为线上延迟与成本。

## 八、高频追问

### Q1：为什么 Self-Attention 需要三个独立的 Q、K、V 矩阵，不能共用输入向量？
解耦「主动检索条件（Q）」「被匹配索引特征（K）」「实际传递内容（V）」三个角色。如果直接用输入 $X$ 做 $XX^T$，注意力分数矩阵被迫对称，模型无法表达非对称语义（例如形容词修饰名词、代词回指先行词），且检索特征与输出语义强绑定会严重限制表达力。

### Q2：除以 `sqrt(d_k)` 是不是一劳永逸地解决了注意力数值稳定问题？
不是。$\sqrt{d_k}$ 仅在输入独立同分布、单位方差的初始化假设下把点积方差拉回 1。在大规模深层训练中，权重范数增大和特征相关性增强仍会让 logits 持续漂移导致 softmax 饱和，因此现代架构还会叠加 **QK-Norm**、FP32 softmax 归约或 logit capping 来稳态控制。

### Q3：MHA、MQA、GQA 和 MLA 为什么都只压缩 K/V，从来不共享 Q？
Decode 阶段的性能瓶颈是历史 KV Cache 的显存容量与 HBM 读取带宽。Query 仅在当前步计算并立即丢弃，不需要缓存，共享 Q 几乎不省显存，反而会直接剥夺不同头并行关注不同语义子空间的能力。

### Q4：FlashAttention 把显存从 `O(n^2)` 降到了 `O(n)`，它把注意力计算复杂度变成线性了吗？
没有。FlashAttention 是精确 Softmax 注意力的 IO 感知重组算法，FLOPs 计算复杂度依然是 $O(n^2 d)$。它通过 Tiling 分块与 Online Softmax 避免把 $n \times n$ 中间矩阵写回慢速 HBM，从而消除了 $O(n^2)$ 激活显存并显著减少访存等待。

### Q5：MLA 相比 GQA 到底强在哪里，落地时有什么工程代价？
GQA 靠减少 KV 头数省显存，会硬性压缩每层独立特征通道；MLA 用共享低秩潜空间保留多头表达力，在比 GQA-8 更小的 KV Cache 占用下取得更优困惑度。工程代价是引入了 Decoupled RoPE，且推理引擎必须针对 Prefill（标准展开）和 Decode（权重矩阵吸收）分别实现融合 kernel 才能吃满性能红利。

### Q6：如何排查线上或训练中由注意力层引发的 NaN？
按三步取证：首先检查 Padding 与变长 Packing 场景下是否存在一整行全被掩码为 $-\infty$ 的 Query（导致 `softmax` 出现 `0/0`）；其次查看混合精度下 softmax 归约是否退回了 FP16/BF16；最后打印各层 `max(|QK^T / sqrt(d_k)|)`，确认是否出现未受控的 logit 爆炸。
