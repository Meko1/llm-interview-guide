---
title: "位置编码（Positional Encoding）"
stageId: l2-foundation
trackRole: deep-dive
order: 112
difficulty: 基础
readingTime: 17 分钟
updated: "2026-12"
prerequisites:
  - text: 应用开发者的底层原理必修课
    link: /learn/l2-foundation/01-internals-for-app-devs
  - text: Attention 与变体
    link: /basics/attention
outcomes:
  - 推导 RoPE 二维旋转矩阵如何在内积中严格编码相对距离 m-n
  - 对比 PI、ABF、NTK-aware 与 YaRN 在长上下文扩展中的频段缩放策略
  - 理解 NoPE 混合布局与多模态 3D M-RoPE 的工程动机并运行代码验证旋转不变性
---

# 位置编码（Positional Encoding）

> 自注意力对输入顺序天然**置换不变（Permutation-Invariant）**，必须显式或隐式注入顺序信息。位置编码不仅决定短文本词序建模，更直接决定模型能否低成本扩展到 128K-1M 上下文与视频/图像多模态输入。长上下文显存、分块检索与 Lost-in-the-Middle 系统讨论见 [长上下文专题](/basics/long-context)。

## 一、问题定义与 2025-2026 现状校准

不加位置编码时，交换输入序列中的“甲击败乙”与“乙击败甲”，自注意力输出只会做同样的行置换，语义完全混淆。位置编码经历了四代演进：

1. **第一代（绝对加性编码）**：2017 年原始 Transformer 的正弦/余弦固定编码（Sinusoidal）与 BERT/GPT-2 的可学习位置嵌入（Learned Absolute PE），直接与词向量相加。
2. **第二代（注意力分数相对偏置）**：T5 Relative Bias（分桶可学习偏置）与 ALiBi（按相对距离线性惩罚），直接加到 $QK^T$ 矩阵上，具备较强长度外推性。
3. **第三代（乘性旋转编码 RoPE）**：LLaMA、Qwen、DeepSeek、Gemma、Mistral 全线采用 RoPE（Rotary Position Embedding），通过旋转 $Q, K$ 兼得绝对注入与相对内积。
4. **第四代（超长混合与多模态拓展，2025-2026）**：结合 **ABF（超高频率基）+ YaRN** 扩展至 128K-1M；局部 RoPE 与全局 **NoPE（无位置编码）** 交替堆叠（如 LLaMA-4 iRoPE / SmolLM3）；视觉语言模型普及 **3D M-RoPE**（Qwen2.5-VL 等）统一编码文本、图像与视频时空坐标。

## 二、核心机制、架构与选型对比

### 2.1 主流位置编码方案对比

原始 Transformer 的**正弦绝对位置编码（Sinusoidal）**通过几何级数波长给每个位置生成固定向量并与词嵌入相加：

$$PE_{(m, 2i)} = \sin\!\left(\frac{m}{10000^{2i / d}}\right), \qquad PE_{(m, 2i+1)} = \cos\!\left(\frac{m}{10000^{2i / d}}\right)$$

尽管 $PE_{m+k}$ 可表示为 $PE_m$ 的线性变换，但经过 $W_Q, W_K$ 与残差层非线性投影后相对性难以严格保持；而 **ALiBi** 直接在注意力分数减去线性距离惩罚 $\text{score}_{ij} = q_i^T k_j / \sqrt{d_k} - h \cdot |i - j|$（$h$ 为头专属斜率），外推强却会系统性压低远距精确信息权重。下表横向汇总七类方案：

| 方案 | 编码类型 | 注入位置 | 额外参数量 | 外推 / 扩展能力 | FlashAttention 友好度 | 代表模型 |
| --- | --- | --- | ---: | --- | --- | --- |
| Sinusoidal | 绝对（固定） | Embedding 相加 | `0` | 理论可、实测弱 | 高 | Transformer (2017) |
| Learned PE | 绝对（可学） | Embedding 相加 | $L_{\max} \cdot d$ | 不可外推（超长无向量） | 高 | BERT / GPT-2 |
| T5 Bias | 相对（分桶） | Attention Score | 极小（每头约 32） | 中等 | 低（需传 2D Bias） | T5 / Flan-T5 |
| ALiBi | 相对（线性斜率） | Attention Score | `0` | 强（但强衰减抑制远距检索） | 中 | BLOOM / MPT |
| **RoPE** | 绝对旋转 -> 相对内积 | $Q, K$ 向量 | `0` | 优（配 ABF / YaRN 可达 1M） | 极高（直接融合） | LLaMA-3 / Qwen3 / DeepSeek |
| **NoPE** | 隐式（靠因果掩码） | 无显式注入 | `0` | 极强（配合局部 RoPE） | 极高 | SmolLM3 / 混合全局层 |
| **M-RoPE (3D)** | 多轴时空旋转 | $Q, K$ 分组通道 | `0` | 优（兼容任意分辨率/帧率） | 极高 | Qwen2.5-VL / Qwen3-VL |

### 2.2 RoPE 数学核心：为什么旋转能把绝对变成相对？

RoPE 将每个 Head 的 $d_k$ 维向量（偶数维）拆成 $d_k / 2$ 个二维平面。对第 $i$ 对分量 $(x_{2i}, x_{2i+1})$，定义角频率：

$$\theta_i = b^{-2i / d_k}, \quad i \in \{0, 1, \dots, d_k/2 - 1\}$$

其中 $b$ 为频率基（`rope_theta`，原始默认 `10,000`）。低维索引 $i$ 对应**高频**（波长短，对相邻词序敏感），高维索引 $i$ 对应**低频**（波长长，捕获远距依赖）。

在绝对位置 $m$ 处，对二维向量施以角度 $m\theta_i$ 的正交旋转矩阵 $R(m\theta_i)$：

$$R(m\theta_i) = \begin{pmatrix} \cos m\theta_i & -\sin m\theta_i \\ \sin m\theta_i & \cos m\theta_i \end{pmatrix}$$

等价写成复数乘法 $q_m = q e^{i m \theta}$、$k_n = k e^{i n \theta}$。由于旋转矩阵正交且满足 $R(m\theta)^T R(n\theta) = R((n - m)\theta)$，位置 $m$ 的查询与位置 $n$ 的键做内积时：

$$(R_m q)^T (R_n k) = q^T R_m^T R_n k = q^T R_{n - m} k = \text{Re}\!\left[q \, k^* \, e^{i (m - n) \theta}\right]$$

**工程红利**：

1. **严格相对性**：内积结果只依赖相对距离 $m - n$，与绝对起点平移无关。
2. **范数不变性**：$\|R_m q\|_2 = \|q\|_2$，不破坏 QK-Norm 的尺度约束。
3. **KV Cache 零重算**：历史 token $n$ 的键只需在写入缓存前旋转一次 $R_n k_n$，后续新 token 到达时直接复用（除非使用跨位置重排的特殊上下文拼接）。
4. **注意 MLA 特殊解耦**：DeepSeek-V2/V3 的 MLA 压缩 KV 时不能把 RoPE 直接吸收进投影矩阵（因为 $R_m^T R_n$ 依赖位置），因此单独拆出一小段 **Decoupled RoPE** 通道（如 64 维）承载位置旋转。

### 2.3 长上下文扩展：PI vs ABF vs NTK vs YaRN

假设模型在长度 $L_0$ 上预训练，目标扩展到 $L_1 = s \cdot L_0$（扩展倍率 $s > 1$）。如果直接外推，低频维会遇到训练期从未见过的相位角度，困惑度迅速爆炸。

| 扩展方法 | 核心变换 | 高频维（局部词序） | 低频维（全局距离） | 是否改注意力温度 | 免微调效果 |
| --- | --- | --- | --- | --- | --- |
| **PI（位置插值）** | 位置压缩 $m \to m / s$ | 过度压缩（局部模糊） | 均匀压缩 | 否 | 弱（需继续训练） |
| **ABF（调大基频）** | 直接提高 $b$（如 `1e4 -> 1e6/1e7`） | 几乎不变 | 波长拉长 | 否 | 需长文继续预训练 |
| **NTK-aware** | $b' = b \cdot s^{d_k / (d_k - 2)}$ | 轻度缩放 | 重度缩放 | 否 | 中（免训可撑 `2-4x`） |
| **YaRN** | 按波长分段插值（NTK-by-parts） | **保持不缩放** | 线性插值 | **是**（$\sqrt{1/t} = 0.1 \ln s + 1$） | 强（微调极少步即可） |

- **ABF 是 2025-2026 预训练扩窗标准**：LLaMA-3 将 `rope_theta` 设为 `500,000`，Qwen2.5/Qwen3 与长文阶段直接拉升至 `1,000,000` 至 `10,000,000`，再配合真实长文继续预训练（Long-context Continual Pretraining）。
- **YaRN 是推理/轻量微调扩窗标准**：把各维按波长 $\lambda_i = 2\pi / \theta_i$ 与原训练长度 $L_0$ 的比值 $r_i = L_0 / \lambda_i$ 分成三段——高频（$r > \beta$）完全保留，低频（$r < \alpha$）完全插值，中频平滑过渡；同时对 logits 乘以温度因子抑制超长序列下 Softmax 熵发散。

### 2.4 NoPE 与多模态 3D M-RoPE

- **NoPE（No Positional Encoding）**：理论与实证表明，带因果掩码的自回归 Transformer 即使去掉位置编码，也能通过第 1 层对历史 token 的均值方差差异隐式恢复绝对与相对位置。2025-2026 出现的 **Hybrid RoPE / NoPE**（如每 3 层局部窗口 RoPE 配 1 层全局 NoPE，以及 Gemma-3 采用局部低频基 `10,000` + 全局高频基 `1,000,000` 双基频设计）有效缓解了 RoPE 在超长距离上的隐式衰减问题。
- **M-RoPE（Multimodal 3D Rotary Position Embedding）**：将单个 Head 的二维旋转对切分为三组通道，分别编码 **时间 $t$、高度 $h$、宽度 $w$**（例如 64 个旋转对按 `16 / 24 / 24` 分配）。对于纯文本 token，令 $t = h = w = m$，**数学上严格退化为标准 1D RoPE**；对于图像帧，同帧所有 patch 共享 $t$，各自携带二维坐标 $(h, w)$，自然兼容任意长宽比与动态视频帧率。

```text
3D M-RoPE 通道切分 (head_dim = 128 -> 64 对二维旋转):
[  时间轴 t (16 对)  |  高度轴 h (24 对)  |  宽度轴 w (24 对)  ]
纯文本 token m:  t = m, h = m, w = m   --> 与标准 1D RoPE 逐位一致
图像 patch (y,x): t = frame_id, h = y, w = x  --> 保留 2D 空间相对距离
```

## 三、可运行代码 / 配置样例或量化算例

典型生产推理配置（以 `config.json` / vLLM 启动参数将 `32K` 原生模型经 YaRN 扩展至 `128K` 为例）：

```json
{
  "rope_theta": 1000000.0,
  "max_position_embeddings": 131072,
  "rope_scaling": {
    "rope_type": "yarn",
    "factor": 4.0,
    "original_max_position_embeddings": 32768,
    "beta_fast": 32,
    "beta_slow": 1
  }
}
```

下面用零依赖 Python 验证三项核心性质：**RoPE 内积严格平移不变性**、**YaRN 三频段缩放系数**，以及 **3D M-RoPE 在纯文本上严格等价于 1D RoPE**：

```python
import math
from typing import List, Tuple

def rope_freqs(head_dim: int, base: float = 10000.0) -> List[float]:
    return [base ** (-2.0 * i / head_dim) for i in range(head_dim // 2)]

def apply_rope_1d(x: List[float], pos: int, freqs: List[float]) -> List[float]:
    out = [0.0] * len(x)
    for i, theta in enumerate(freqs):
        angle = pos * theta
        c, s = math.cos(angle), math.sin(angle)
        x0, x1 = x[2 * i], x[2 * i + 1]
        out[2 * i] = x0 * c - x1 * s
        out[2 * i + 1] = x0 * s + x1 * c
    return out

def apply_mrope_3d(
    x: List[float],
    pos_thw: Tuple[int, int, int],
    sections: Tuple[int, int, int],
    freqs: List[float],
) -> List[float]:
    # sections 为分配给 (t, h, w) 的旋转对数量，之和等于 head_dim // 2
    assert sum(sections) == len(freqs)
    axis_pos = [pos_thw[0]] * sections[0] + [pos_thw[1]] * sections[1] + [pos_thw[2]] * sections[2]
    out = [0.0] * len(x)
    for i, (theta, p) in enumerate(zip(freqs, axis_pos)):
        angle = p * theta
        c, s = math.cos(angle), math.sin(angle)
        x0, x1 = x[2 * i], x[2 * i + 1]
        out[2 * i] = x0 * c - x1 * s
        out[2 * i + 1] = x0 * s + x1 * c
    return out

def yarn_scale_freqs(
    head_dim: int, base: float, orig_len: int, scale: float, alpha: float = 1.0, beta: float = 32.0
) -> Tuple[List[float], float]:
    scaled = []
    for theta in rope_freqs(head_dim, base):
        wavelength = 2.0 * math.pi / theta
        r = orig_len / wavelength
        if r < alpha:
            gamma = 0.0  # 低频：完全插值 (theta / scale)
        elif r > beta:
            gamma = 1.0  # 高频：完全保留原频率
        else:
            gamma = (r - alpha) / (beta - alpha)
        scaled.append((1.0 - gamma) * (theta / scale) + gamma * theta)
    attn_temp = 0.1 * math.log(scale) + 1.0  # sqrt(1/t) 缩放因子
    return scaled, attn_temp

def dot(a: List[float], b: List[float]) -> float:
    return sum(u * v for u, v in zip(a, b))

def l2_norm(a: List[float]) -> float:
    return math.sqrt(dot(a, a))

# 1. 验证 RoPE 平移不变性与范数守恒
d_k = 8
freqs = rope_freqs(d_k, base=10000.0)
q = [0.6, -0.3, 1.1, 0.4, -0.8, 0.2, 0.5, -0.9]
k = [-0.2, 0.7, 0.3, -0.5, 0.9, 0.4, -0.6, 0.1]

s_base = dot(apply_rope_1d(q, 17, freqs), apply_rope_1d(k, 5, freqs))
for shift in (1, 100, 4096, 65536):
    s_shifted = dot(apply_rope_1d(q, 17 + shift, freqs), apply_rope_1d(k, 5 + shift, freqs))
    assert abs(s_base - s_shifted) < 1e-10
assert abs(l2_norm(q) - l2_norm(apply_rope_1d(q, 9999, freqs))) < 1e-12

# 2. 验证 3D M-RoPE 在纯文本 (t=h=w=pos) 下严格退化为 1D RoPE
v_1d = apply_rope_1d(q, 42, freqs)
v_3d = apply_mrope_3d(q, (42, 42, 42), sections=(1, 1, 2), freqs=freqs)
assert max(abs(a - b) for a, b in zip(v_1d, v_3d)) < 1e-12

# 3. 输出 32K -> 128K (scale=4) YaRN 频段缩放比
y_freqs, temp = yarn_scale_freqs(head_dim=64, base=1_000_000.0, orig_len=32768, scale=4.0)
raw_f = rope_freqs(64, base=1_000_000.0)
print(f"OK | dot(17,5)={s_base:.6f} | YaRN attn_scale={temp:.4f} | hi_ratio={y_freqs[0]/raw_f[0]:.2f} | lo_ratio={y_freqs[-1]/raw_f[-1]:.2f}")
```

## 四、生产踩坑与线上排障清单

| 线上/训练现象 | 根因定位 | 观测指标 / 排查信号 | 最小修复方案 |
| --- | --- | --- | --- |
| 超出原训练长度（如 `32K -> 64K`）后输出复读、困惑度骤升 | 未开启 YaRN 缩放，或直接在推理配置中强改 `max_model_len` 触发未见相位外推 | `seq_len > orig_ctx` 时 PPL 从 `6` 跳升至 `50+` | 在 vLLM/SGLang 正确传入 `rope_scaling={"rope_type":"yarn","factor":4.0}` 并用长文验证集实测 |
| 开启静态 YaRN 后，**短文本（`< 8K`）** 基准掉点 | 静态全局缩放拉长了全部请求的中低频波长，压缩了原生短窗内的位置分辨率 | `< 8K` 切片准确率下降 `1-3` 个百分点 | 仅在超长请求启用动态缩放（Dynamic YaRN）或拆分短窗/长窗两套推理路由 |
| 自研/移植推理内核输出结果与 HuggingFace 对不齐 | 混用了两种 RoPE 通道配对约定：相邻交错 `(x0, x1)` vs 前后半切分 `(x_i, x_{i+d/2})` | 单层 Attention 输出 `max_abs_diff > 0.5` | 核对权重来源（LLaMA 原版用交错，HF Transformers 用 `rotate_half` 前后半切分） |
| BF16 下 `128K+` 位置精度漂移 | `pos * theta` 与 `cos/sin` 表直接在 BF16（仅 7 位尾数）下计算，大位置 `m` 发生舍入合并 | `pos=131072` 与 `pos=131073` 的 `inv_freq` 相位差失真 | 强制在 **FP32** 中生成 `cos/sin` 缓存并做旋转，输出再转回 BF16 |
| 多块文档拼装复用 `Prefix Cache` 时效果异常 | 缓存的 `K` 向量已烘焙旧绝对位置 `R_n`，换序拼接导致相对距离 $m - n$ 错乱 | 重排检索 chunk 后回答忠实度显著下滑 | 仅对**严格同前缀**复用已旋转 KV；非前缀缓存（CacheBlend）需存未旋转 `K` 或重算部分层 |

::: details 进阶深挖：RoPE 的两种通道配对约定为何数学等价却不能混用权重？
RoPE 论文按相邻两维配对 `(x_0, x_1), (x_2, x_3), ...`，而 HuggingFace `rotate_half` 实现按前后两半配对 `(x_0, x_{d/2}), (x_1, x_{d/2+1}), ...`。从零训练时两者**完全等价**（仅相差一个固定通道置换矩阵 $P$）。但加载预训练权重时，若权重转换脚本没有对 $W_Q$ 和 $W_K$ 的输出行同步做置换 $P$，推理端一旦选错内核（例如 vLLM / TensorRT-LLM 的 `is_neox_style` 开关设反），相邻维会被错误配对旋转，输出直接崩溃成乱码。
:::

## 五、延伸阅读与关联实验

- [长上下文专题](/basics/long-context)：KV Cache 显存、注意力稀疏化、NIAH 评测与上下文腐烂
- [Attention 与变体](/basics/attention)：MLA 中 Decoupled RoPE 的解耦设计
- [Mask 与 Padding](/basics/masks-padding)：左填充 `position_ids` 偏移与 Packing 位置重置
- [多模态 VLM 架构](/multimodal/vlm-architecture)：视觉编码器、动态分辨率与 3D M-RoPE 联合建模
- [Prompt Prefix Cache 生产手册](/interview/llm-prompt-prefix-cache-production-playbook)：KV 缓存命中率与位置一致性
- [手撕代码题解集](/interview/coding-problems)：PyTorch 版 `rotate_half` 与 RoPE 实现模板

## 六、高频面试追问

**Q1：为什么 Transformer 自注意力必须加位置编码，而 RNN 不需要？**
RNN 通过隐状态 $h_t = f(h_{t-1}, x_t)$ 按时间步串行递推，结构本身已经编码了先后顺序。自注意力把所有 token 同时做两两内容点积，是一个对集合（Set）操作的置换等变/不变算子，不包含位置信息，必须显式（如 RoPE）或隐式（如 NoPE 的因果掩码）打破对称性。

**Q2：RoPE 相比正弦绝对位置编码和可学习绝对位置编码好在哪里？**
第一，它把绝对位置旋转转化为内积中的**严格相对距离 $m - n$**；第二，作用于每层的 $Q, K$ 且不增加任何参数，不污染 Residual / Value 的语义空间；第三，正交旋转保持向量范数，配合 ABF / YaRN 易于低成本扩展到百万上下文；第四，历史 `K` 只需旋转一次即可写入 `KV Cache`。

**Q3：为什么 RoPE 的内积结果只依赖相对位置 $m - n$？**
二维旋转矩阵满足正交性与群乘法性质：$R(m\theta)^T = R(-m\theta)$ 且 $R(-m\theta) R(n\theta) = R((n-m)\theta)$。因此 $(R_m q)^T (R_n k) = q^T R_{n-m} k$，绝对位置 $m$ 和 $n$ 抵消，只剩差值 $n - m$。

**Q4：扩窗时为什么 YaRN 比简单的位置插值（PI）效果更好？**
PI 把所有维度的位置统一除以 $s$，等价于把高频维度（负责分辨相邻 1-5 个 token 词序的“尺子刻度”）也一起压扁，导致局部句法分辨率下降。YaRN 按波长分段（NTK-by-parts）：保留高频维度不缩放以守住局部精度，仅对超出原训练长度的低频维度做插值，并引入注意力温度 $\sqrt{1/t}$ 修正长序列 Softmax 熵偏移。

**Q5：为什么不能直接把 `KV Cache` 里的两段任意缓存文档拼在一起复用？**
标准推理框架存入 `KV Cache` 的 `K` 已经乘上了当时的绝对位置旋转 $R_n$。如果把原先位于 `[0..1000]` 的文档 B 直接拼到 `[1000..2000]` 后面而不做位置补偿，模型看到文档 B 的相对距离会出现负值或重叠，注意力分数错乱。需要要么存储未旋转的 `K`，要么在读取时补乘增量旋转 $R_{\Delta}$ 并对关键层做重计算。

**Q6：NoPE 没有任何位置编码，模型怎么知道谁在前谁在后？**
仅靠**因果掩码**即可。位置 `1` 只能看到自己，位置 `t` 是前 `t` 个 token 的加权平均，随着 $t$ 增大，注意力汇聚结果的统计方差按 $1/t$ 规律变化；后续 MLP 与注意力层可以从这种不对称性中重构绝对和相对位置信号。因此 NoPE 只适用于带因果掩码的 Decoder，不适用于双向 Encoder。
