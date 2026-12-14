---
title: 应用视角的模型底层机制
stage: L2 基础
order: 1
difficulty: 基础
readingTime: 28 分钟
prerequisites:
  - text: L1-02 Token、上下文与成本账本
    link: /learn/l1-starter/02-token-context-cost
  - text: L1-05 L1 关卡验收与实战
    link: /learn/l1-starter/05-stage-gate-and-project
lab:
  text: Lab 02 结构化输出与 EDD 评测
  link: /labs/lab02-structured-eval
outcomes:
  - 能将 7 个核心架构机制直接翻译为 TTFT、TPOT、显存并发与长上下文退化等线上指标
  - 能独立手算给定模型与上下文长度下的 KV Cache 显存占用与并发上限
  - 能运行纯 Python 因果注意力维度脚本并定位常见应用侧性能瓶颈
---

# 01 应用视角的模型底层机制

> **TL;DR**：应用工程师学习 Transformer 的目的不是手推反向传播，而是建立「架构机制 -> 线上指标 -> 工程抓手」的因果模型。一次 API 调用的首字延迟（TTFT）、吐字速度（TPOT）、最大并发数、长文本「中间遗忘」以及中英文成本差，几乎全部由 Self-Attention、RoPE、Causal Mask、GQA/MLA、KV Cache、MoE 与 Tokenizer 这七项机制直接决定。

在 [L1 入门](/learn/l1-starter/01-mental-model) 中，我们把大语言模型视为按 **Token** 计费的概率预测引擎。进入 **L2 基础** 后，只要系统开始承载长文档 **RAG**、高并发流式接口或严格预算约束，黑盒心智模型就会立刻失灵：为什么输入翻倍时首字延迟飙升超过两倍？为什么把关键规则塞进 20K **Context Window** 中段就突然失效？为什么同样 70B 级别的模型并发能力相差数倍？

本章按 **One Home per Fact** 原则，只讲这些底层机制如何直接决定线上应用行为，完整数学推导与手写算子外链至对应的 **Concept Home**。

## 一次请求经过了什么

现代主流大语言模型（如 GPT、Claude、Gemini、Llama、Qwen、DeepSeek 系列）均采用 **Decoder-only Transformer** 架构。文本先经 Tokenizer 切分为离散 **Token** ID，映射到高维向量并叠加位置信息，随后串行通过多层「自注意力（Self-Attention）+ 前馈网络（FFN / MoE）」，最终输出词表维度上的 logits，交由 **Decoding Strategy** 采样出下一个 **Token**。

![Transformer 架构](/diagrams/transformer.svg)

从线上请求视角看，一次生成过程被严格切分为两个物理特性截然不同的阶段：

1. **Prefill（预填充阶段）**：一次性并行读入全部输入 **Token**（系统指令、工具 Schema、检索 **Chunk**、历史对话），计算各层 Key/Value 矩阵并写入 **KV Cache**，产出第 1 个输出 **Token**。此阶段直接决定 **TTFT（Time to First Token）**。
2. **Decode（解码阶段）**：每次仅输入最新生成的 1 个 **Token**，复用 **KV Cache** 中已保存的历史 K/V，逐个自回归生成后续 **Token**，直到命中停止符或 `max_tokens`。此阶段决定 **TPOT（Time per Output Token）** 与端到端总耗时：

$$T_{\text{total}} \approx \text{TTFT} + (N_{\text{out}} - 1) \times \text{TPOT}$$

## 七大底层机制与线上表现总表

下表将 7 个核心底层机制直接映射到线上可观测现象与应用工程师可调控的工程手段。

| 底层机制 | 核心直觉 | 线上直接表现 | 应用侧可调手段 |
| :--- | :--- | :--- | :--- |
| Self-Attention $O(n^2)$ | 输入中每个 Token 都要与此前所有 Token 计算相关性得分 | 长上下文输入时 TTFT 呈超线性上升，Prefill 算力开销陡增 | 裁剪冗余上下文、用 Hybrid Retrieval 替代整库塞入、拆分多步 Workflow、启用 Prefix Cache |
| RoPE 旋转位置编码 | 通过复平面旋转把相对位置注入 Q/K 内积，外推或超长序列时高频分量衰减 | 出现「Lost in the Middle」，中段指令与证据召回率下降，产生 Context Rot | 关键指令与 Output Contract 放首尾、对检索 Chunk 做重排置顶/置底、控制有效上下文长度 |
| Causal Mask 因果掩码 | 上三角置 $-\infty$，禁止当前位置偷看未来 Token，强制从左到右自回归 | Prefill 可全序列并行，Decode 必须串行生成；TTFT 与 TPOT 走势分离 | 精简输出字段名与废话、用结构化枚举替代长段解释、对低延迟场景使用推测解码模型 |
| GQA / MLA 与 KV Cache | 缓存历史 K/V 避免重复计算；GQA 共享 KV 头，MLA 对 KV 做低秩压缩 | 决定单卡可同时承载的并发请求数与 OOM 风险；长对话触发换出或排队 | 优先选用 GQA/MLA 模型、开启 FP8 KV Cache、限制单会话历史轮次并做摘要压缩 |
| Prefill vs Decode 双瓶颈 | Prefill 矩阵乘密集（Compute-bound）；Decode 逐 Token 搬运权重（Memory-bandwidth-bound） | 并发高时 Prefill 抢占 Decode 导致流式卡顿（ITL 抖动）；单请求调小输入无法加速 TPOT | 推理层做 Chunked Prefill / PD 分离；应用层拆分长输入异步任务与短交互实时通道 |
| MoE 稀疏激活 | 总参数由大量专家构成，每个 Token 仅路由激活少数专家参与计算 | 静态显存由总参数量决定，单请求算力与时延接近激活参数量级；大并发下通信与带宽压力上升 | 私有化部署按总参数规划显存，API 选型按激活成本与质量性价比路由分层 |
| Tokenizer 切分效率（Fertility） | 不同词表对同一段文本切出的 Token 数差异显著（子词/字节级切分） | 中文、代码、UUID 与 JSON 符号 Token 膨胀，同时放大输入费用、TTFT、KV 显存与输出步数 | 选中文/代码词表优化模型、压缩 JSON 键名与空白缩进、避免把长 Base64 塞入 Prompt |

## 核心机制逐项拆解与定量估算

### 1. Self-Attention 的 `O(n^2)` 与 TTFT 拐点

给定长度为 $n$ 的输入序列，Query 与 Key 的矩阵乘 $QK^T$ 产生 $n \times n$ 的注意力分数矩阵。序列较短时（如 1K–4K **Token**），线性投影与 FFN 计算占主导，TTFT 近似随 $n$ 线性增长；一旦上下文跨入 16K–128K 区间，二次项 $n^2$ 开始主导 Prefill 计算量。

应用侧常见的反模式是「每轮请求都把 50 页 PDF 原文重新塞进 **Context Window**」。这不仅推高 TTFT，还会直接放大账单。如果前缀确实必须复用，必须保持 Leading **Token** 字节级稳定（不要在 System Prompt 顶部写入精确到秒的时间戳或随机 Request ID），以命中服务端的 **Prefix Cache**。

> 注意区分 **KV Cache**、**Prefix Cache** 与 **Semantic Cache**：**KV Cache** 是单次请求内的 GPU 显存缓存；**Prefix Cache** 是跨请求复用相同前缀 **Token** 的服务端 KV 块；**Semantic Cache** 是应用层基于向量相似度缓存历史回答。三者作用域与失效语义完全不同，详见 [术语表](/meta/glossary)。

### 2. RoPE 与长上下文「中间遗忘」

RoPE（Rotary Position Embedding）将位置索引编码为旋转角度，使 $q_m^T k_n$ 仅依赖相对距离 $m - n$。然而，模型即使标称支持 128K 或 1M **Context Window**，其**有效上下文窗口（Effective Context Length）**通常显著小于标称上限。

大量「大海捞针（Needle-in-a-Haystack）」与多跳检索评测表明，信息位于上下文开头（Primacy）和结尾（Recency）时注意力权重更集中，位于中段时最容易被稀释。工程上应遵循三项布局纪律：

- **静态约束置顶**：角色边界、安全底线、工具 Schema 放最前，兼顾注意力锚定与 **Prefix Cache** 命中。
- **高分证据分置两端**：**Hybrid Retrieval** 与重排后，可将最相关证据放在上下文首尾而非全部埋在中段。
- **格式提醒与任务指令置尾**：将 **Output Contract** 核对清单与当前用户问题紧贴生成起点放置。

### 3. KV Cache 显存账本与并发上限

在 BF16/FP16（每个元素 $b = 2$ 字节）精度下，标准 Transformer（含 MHA 与 GQA）的 **KV Cache** 显存占用公式为：

$$\text{KV}_{\text{bytes}} = 2 \times L \times H_{kv} \times d_h \times S \times B \times b$$

其中 $2$ 代表 Key 和 Value 两份张量，$L$ 为层数，$H_{kv}$ 为 KV 头数，$d_h$ 为单头维度，$S$ 为单请求总序列长度（输入 + 输出），$B$ 为并发批大小。以典型 70B 模型（$L = 80$，$H_q = 64$，$d_h = 128$，BF16）为例对比 MHA 与 GQA：

| 注意力变体 | KV 头数 $H_{kv}$ | 单 Token 显存 (KiB) | 8K 单请求 (GiB) | 32K 单请求 (GiB) | 128K 单请求 (GiB) |
| :--- | ---: | ---: | ---: | ---: | ---: |
| MHA（每 Q 头独享 KV） | 64 | 2,560 | 20.0 | 80.0 | 320.0 |
| GQA-8（8 个 Q 头共享 1 组 KV） | 8 | 320 | 2.5 | 10.0 | 40.0 |
| GQA-8 + FP8 KV ($b=1$) | 8 | 160 | 1.25 | 5.0 | 20.0 |

以 32K 上下文为例，MHA 单条请求就需要 80.0 GiB 显存，几乎占满一整张 H100 80GB 显卡（尚未扣除权重显存）；切换为 GQA-8 后骤降至 10.0 GiB，并发容量直接放大 8 倍。如果你在私有化部署时发现 GPU 算力利用率（SM Utilization）只有 20% 却频繁排队，首要怀疑对象往往是 **KV Cache** 显存耗尽触发了调度器准入限制。

### 4. Prefill 与 Decode 的物理瓶颈差异

- **Prefill（计算受限，Compute-bound）**：一次并行处理成百上千个 **Token**，权重从 HBM 读入一次可被整个矩阵复用，算术强度（FLOPs / Byte）高，瓶颈在 Tensor Core 算力。
- **Decode（显存带宽受限，Memory-bandwidth-bound）**：batch size 较小时，每生成 1 个 **Token** 仍需将几乎全部激活权重从 HBM 完整搬运一遍。以 70B 稠密模型 BF16 权重（约 140 GB）在 3.35 TB/s 显存带宽的 H100 SXM 上运行为例，单用户仅读取权重的理论下界耗时为：

$$\text{TPOT}_{\min} \approx \frac{140\text{ GB}}{3350\text{ GB/s}} \approx 41.8\text{ ms} \quad (\approx 23.9\text{ tokens/s})$$

这直接解释了两个常见线上误区：第一，把单请求输入从 2K 压到 500 **Token** 可以显著降低 TTFT，但对单请求 Decode 阶段的 TPOT 改善微乎其微；第二，把无意义的寒暄从输出里删掉 100 个 **Token**，在 40 ms/token 下就能立省 4 秒端到端延迟。

### 5. MoE 稀疏激活与部署错觉

MoE（Mixture of Experts）将稠密 FFN 替换为多个专家子网络加一个轻量路由器，每个 **Token** 仅激活 Top-$K$ 个专家（外加可选共享专家）。例如 671B 总参数、37B 激活参数的 MoE 模型：

- **API 调用视角**：单次推理计算量接近 37B 稠密模型，因此往往能以接近小模型的价格和延迟提供旗舰级知识容量。
- **私有化部署视角**：你不能用 37B 模型的显卡预算去买机器，因为所有未被当前 **Token** 选中的专家权重仍需常驻显存。且当并发 batch 增大时，不同 **Token** 会触发不同专家，整体读取的权重比例与跨卡 All-to-All 通信开销都会显著抬升。

### 6. Tokenizer Fertility 与非英语税

**Fertility（切分系数）**指平均每个自然语言词或字符被切分成的 **Token** 数量。对于同一份中英双语技术文档，英文词表主导的老旧 Tokenizer 往往把单个汉字拆成 1.5 至 2.5 个字节级 **Token**，而现代多语种词表可压低至 0.6 至 0.8 个 **Token**/汉字。

Fertility 升高会触发「四重税」：输入计费上升、Prefill $O(n^2)$ 耗时平方级放大、**KV Cache** 占用上升、输出步数 $N_{\text{out}}$ 同步拉长导致总延迟变慢。此外，长串十六进制哈希、未压缩 UUID、深层缩进 JSON 都会急剧浪费 **Token** 预算。

## 动手验证：纯 Python 因果注意力与 KV Cache 维度走查

下面的零依赖脚本演示了三件事：完整 Prefill 的 `Q/K/V` 维度变换与 Causal Mask 掩码、Decode 单步复用 **KV Cache** 与全量重算的数值等价性，以及 GQA **KV Cache** 显存估算。保存为 `toy_attention.py` 直接用 `python3 toy_attention.py` 运行即可。

```python
import math
from typing import List, Tuple

Matrix = List[List[float]]


def matmul(a: Matrix, b: Matrix) -> Matrix:
    """Naive matrix multiplication: (m, k) @ (k, n) -> (m, n)."""
    rows, inner, cols = len(a), len(a[0]), len(b[0])
    return [
        [sum(a[i][t] * b[t][j] for t in range(inner)) for j in range(cols)]
        for i in range(rows)
    ]


def transpose(m: Matrix) -> Matrix:
    return [list(col) for col in zip(*m)]


def softmax_row(row: List[float]) -> List[float]:
    valid = [v for v in row if v > -1e18]
    peak = max(valid) if valid else 0.0
    exps = [0.0 if v <= -1e18 else math.exp(v - peak) for v in row]
    total = sum(exps)
    return [e / total for e in exps]


def causal_attention_prefill(
    q: Matrix, k: Matrix, v: Matrix
) -> Tuple[Matrix, Tuple[Matrix, Matrix]]:
    """
    q, k, v shape: (seq_len, d_head)
    Returns output (seq_len, d_head) and KV cache (k, v).
    """
    seq_len, d_head = len(q), len(q[0])
    scale = 1.0 / math.sqrt(d_head)
    scores = matmul(q, transpose(k))  # (seq_len, seq_len) -> O(n^2)

    weights: Matrix = []
    for i in range(seq_len):
        # Causal mask: forbid attending to future token j > i
        masked = [
            scores[i][j] * scale if j <= i else -1e30 for j in range(seq_len)
        ]
        weights.append(softmax_row(masked))

    out = matmul(weights, v)  # (seq_len, d_head)
    return out, (k, v)


def causal_attention_decode_step(
    q_new: List[float],
    k_new: List[float],
    v_new: List[float],
    kv_cache: Tuple[Matrix, Matrix],
) -> Tuple[List[float], Tuple[Matrix, Matrix]]:
    """Single autoregressive step using KV cache: O(n) per step instead of O(n^2)."""
    k_hist, v_hist = kv_cache
    k_all = k_hist + [k_new]  # (seq_len + 1, d_head)
    v_all = v_hist + [v_new]
    scale = 1.0 / math.sqrt(len(q_new))

    raw_scores = [
        sum(q_new[d] * k_row[d] for d in range(len(q_new))) * scale
        for k_row in k_all
    ]
    w = softmax_row(raw_scores)
    out_new = [
        sum(w[t] * v_all[t][d] for t in range(len(v_all)))
        for d in range(len(v_new))
    ]
    return out_new, (k_all, v_all)


def estimate_kv_cache_gib(
    layers: int,
    kv_heads: int,
    head_dim: int,
    seq_len: int,
    batch_size: int = 1,
    bytes_per_elem: int = 2,
) -> float:
    total_bytes = 2 * layers * kv_heads * head_dim * seq_len * batch_size * bytes_per_elem
    return total_bytes / (1024**3)


if __name__ == "__main__":
    # 4 tokens total, head_dim = 4; first 3 in prefill, 4th in decode
    q_all = [
        [0.2, 0.5, -0.1, 0.8],
        [0.4, -0.3, 0.7, 0.1],
        [-0.2, 0.9, 0.3, -0.5],
        [0.6, 0.1, -0.4, 0.9],
    ]
    k_all = [
        [0.5, 0.2, 0.4, -0.1],
        [-0.3, 0.8, 0.2, 0.6],
        [0.7, -0.2, 0.5, 0.3],
        [0.1, 0.6, -0.7, 0.4],
    ]
    v_all = [
        [1.0, 0.0, 0.5, -0.2],
        [0.2, 1.0, -0.4, 0.8],
        [-0.5, 0.3, 1.0, 0.1],
        [0.7, -0.6, 0.2, 1.0],
    ]

    full_out, _ = causal_attention_prefill(q_all, k_all, v_all)
    _, cache = causal_attention_prefill(q_all[:3], k_all[:3], v_all[:3])
    step_out, cache = causal_attention_decode_step(q_all[3], k_all[3], v_all[3], cache)

    max_diff = max(abs(a - b) for a, b in zip(full_out[3], step_out))
    print(f"Prefill+Decode vs Full max_abs_diff = {max_diff:.2e}")
    print(f"Cached KV length after 4th token    = {len(cache[0])}")

    mha_gib = estimate_kv_cache_gib(80, 64, 128, 32768)
    gqa_gib = estimate_kv_cache_gib(80, 8, 128, 32768)
    print(f"70B 32K single-req KV (MHA BF16)    = {mha_gib:.2f} GiB")
    print(f"70B 32K single-req KV (GQA-8 BF16)  = {gqa_gib:.2f} GiB")
```

运行后 `max_abs_diff` 处于浮点舍入误差量级（`1e-16`），直观印证了 **KV Cache** 是一种**无损算力换显存**的机制：它把生成第 $t$ 个 **Token** 时的注意力计算从 $O(t^2)$ 降到 $O(t)$，代价是显存占用随序列长度 $S$ 与并发数 $B$ 线性增长。

::: details 进阶旁注：FlashAttention 的 IO 感知与 MLA 低秩压缩直觉
**1. FlashAttention 为什么省显存却没有把 FLOPs 变成 $O(n)$？**
标准注意力需要把 $n \times n$ 的 $S = QK^T$ 和 $P = \text{softmax}(S)$ 完整写回慢速 GPU HBM 显存，再读回来乘 $V$，导致大量时间花在显存读写而非矩阵计算上。FlashAttention 将 $Q, K, V$ 切分成小块（Tiling），载入高速片上 SRAM，利用 **Online Softmax** 边分块边维护局部最大值与归一化因子，全程**不在 HBM 物化完整的 $n \times n$ 矩阵**。因此 HBM 显存占用从 $O(n^2)$ 降为 $O(n)$，实际墙钟速度提升 2–4 倍，但数学上仍是精确注意力，总计算量（FLOPs）依然是 $O(n^2)$。详见 [FlashAttention 专题](/advanced/flash-attention)。

**2. DeepSeek MLA（Multi-Head Latent Attention）如何进一步压缩 KV Cache？**
GQA 通过「减少 KV 头数」换显存，但头数过少会损失表达能力。MLA 的核心思路是**低秩联合压缩**：不再直接缓存每个头的高维 Key 与 Value，而是将隐藏状态投影到一个极低维的共享潜向量 $c_t^{KV}$（例如 $d_c = 512$），**KV Cache** 仅保存这个压缩潜向量。推理时通过矩阵吸收（把升维矩阵合并进 $W_Q$ 和 $W_O$），在不显式恢复大 KV 矩阵的前提下完成多头注意力计算。由于 RoPE 旋转矩阵夹在 $Q$ 和 $K$ 中间会破坏矩阵结合律，MLA 额外拆出少量独立维度专门承载 **Decoupled RoPE**。结果是 **KV Cache** 体积较传统 MHA 压缩 90% 以上，同时保持接近甚至优于 MHA 的建模精度。
:::

## 延伸阅读（Concept Home 外链）

按 **One Home per Fact** 原则，如需深入数学推导、算子实现或推理系统优化，请前往对应主文档：

- 架构全景与残差/归一化细节：[Transformer 架构详解](/basics/transformer)
- 注意力矩阵推导与变体对比（MHA / MQA / GQA / MLA）：[注意力机制详解](/basics/attention)
- 绝对位置编码、ALiBi 与 RoPE 频率外推：[位置编码详解](/basics/position-encoding)
- 路由负载均衡与专家并行机制：[MoE 混合专家架构](/basics/moe)
- 分页显存（PagedAttention）、量化与驱逐策略：[KV Cache 深度指南](/inference/kv-cache)
- 长上下文扩展与衰减评估：[长上下文技术](/basics/long-context)
- 词表构建与 BPE 切分原理：[Tokenizer 与分词](/basics/tokenizer)
- 面试手写 Attention / RoPE / KV Cache 代码题：[大模型手撕代码题库](/interview/coding-problems)
- L4 推理容量规划与显存预算：[推理优化与容量规划](/learn/l4-mastery/05-inference-and-capacity)

## 面试高频追问

1. **追问：如果线上接口的 TTFT 突然从 600ms 涨到 4s，但 TPOT 几乎不变，你会优先排查什么？**
   - **考察点**：能否区分 Prefill 与 Decode 阶段瓶颈。
   - **答题要点**：TTFT 恶化而 TPOT 稳定，首要指向 Prefill 计算量激增或队列等待。按顺序排查：输入 **Token** 分布是否因 RAG 召回膨胀或历史未截断而暴涨（触发 $O(n^2)$ 陡升）；System Prompt 前缀是否混入动态字段导致 **Prefix Cache** 命中率暴跌；是否存在批量长文档请求阻塞了调度队列。

2. **追问：FlashAttention 是否解决了长上下文推理的全部成本问题？**
   - **考察点**：区分 HBM 显存复杂度与计算复杂度（FLOPs）。
   - **答题要点**：没有。FlashAttention 把注意力中间激活值的 HBM 占用从 $O(n^2)$ 降为 $O(n)$，大幅减少 HBM IO 瓶颈，但总浮点计算量仍是 $O(n^2)$，且它不减少自回归阶段常驻显存的 **KV Cache** 大小。超长上下文的成本与并发治理仍需结合 GQA/MLA、**Prefix Cache** 与 **Context Engineering**。

3. **追问：为什么同样是缓存，面试官经常纠正不要把 KV Cache、Prefix Cache 和 Semantic Cache 混为一谈？**
   - **考察点**：层级边界、命中条件与安全风险。
   - **答题要点**：**KV Cache** 是单次请求生命周期内的 GPU 中间张量缓存，无跨用户泄露风险；**Prefix Cache** 是推理引擎跨请求复用**严格前缀一致**的 KV 块，需注意多租户缓存隔离；**Semantic Cache** 是应用层对历史最终回答的相似度缓存，一旦缺少租户/权限/时效分区就会引发越权泄露或脏读。

4. **追问：把 70B 稠密模型换成总参数 600B、激活参数 37B 的 MoE 模型，自建集群一定更省钱吗？**
   - **考察点**：总参数（显存/互联）与激活参数（算力）的权衡。
   - **答题要点**：不一定。MoE 在单请求算力和高吞吐多租户共享池下具备显著单 **Token** 成本优势；但如果业务 QPS 很低，私有化部署仍需为 600B 静态权重买单（多卡乃至多机显存 + NVLink/RDMA 互联），固定卡时摊销成本可能远高于 70B 稠密模型。

5. **追问：为什么很多团队发现把关键 JSON 格式要求写在 30K Prompt 正中间，违规率远高于写在末尾？**
   - **考察点**：RoPE 相对位置衰减与实际 Prompt 布局能力。
   - **答题要点**：受位置编码衰减与训练数据分布影响，模型在超长上下文中呈现「首尾强、中间弱」的注意力偏差（Lost in the Middle）。同时，仅靠位置摆放无法保证 100% 合规，生产系统还必须叠加下一章介绍的 **Output Contract** 与约束解码。

---

**下一章**：[02 结构化输出与契约工程](/learn/l2-foundation/02-structured-outputs) — 把概率生成的文本变成下游 API 与数据库可安全消费的强类型契约。
