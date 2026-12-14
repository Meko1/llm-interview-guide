---
title: "归一化、激活函数与训练稳定性"
stageId: l2-foundation
trackRole: deep-dive
order: 111
difficulty: 基础
readingTime: 16 分钟
updated: "2026-12"
prerequisites:
  - text: 应用开发者的底层原理必修课
    link: /learn/l2-foundation/01-internals-for-app-devs
  - text: Transformer 架构详解
    link: /basics/transformer
outcomes:
  - 区分 BatchNorm、LayerNorm 与 RMSNorm 的统计维度、计算开销与 FP32 精度保护细节
  - 对比 Post-Norm、Pre-Norm、Peri-LN 与 QK-Norm 在深层梯度传播与注意力稳定性上的取舍
  - 推导 SwiGLU 中间维度 8/3 倍隐藏维的参数等价关系并手写无溢出 RMSNorm 与 SwiGLU
---

# 归一化、激活函数与训练稳定性

> 归一化与激活函数看似只是 Transformer 中的“小组件”，实则构成了大模型从 12 层扩展到 100+ 层过程中的**训练稳定性主线**。每一次默认配置替换（Post-Norm 到 Pre-Norm、LayerNorm 到 RMSNorm、GELU 到 SwiGLU、QKV Bias 到 QK-Norm）背后，都是一次大规模训练 Loss Spike 或梯度爆炸的工程教训。训练崩溃全景排查见 [训练深入](/advanced/training-internals)。

## 一、问题定义与 2025-2026 现状校准

深层神经网络的前向激活与反向梯度在逐层矩阵乘法中会呈指数级放大或衰减。**残差连接**与**归一化**是深层 Transformer 能稳定收敛的两大支柱：残差提供梯度直通路径（解决“传得到”），归一化约束每层数值尺度（解决“不爆炸”）。

| 演进阶段 | 规模化痛点 | 默认工程解法 | 代表模型 |
| --- | --- | --- | --- |
| 2017 | 6-12 层 Post-Norm 对学习率敏感 | Linear Warmup + 精细调参 | 原始 Transformer / BERT |
| 2019-2020 | 深度增至 48+ 层，梯度不稳 | **Pre-Norm** 成为默认残差布局 | GPT-2 / GPT-3 |
| 2020-2023 | 归一化访存开销与冗余参数 | **RMSNorm** 替代 LayerNorm | LLaMA / Qwen / DeepSeek |
| 2022-2023 | 固定非线性 FFN 表达瓶颈 | **SwiGLU** 替代 GELU | PaLM / LLaMA / Qwen |
| 2024-2026 | 大学习率下注意力 logits 爆炸与深层激活稀释 | **QK-Norm** + **Peri-LN / Soft-capping** | Gemma-2/3 / Qwen3 / OLMo-2 |

截至 2025-2026 年，绝大多数开源 LLM 底座已形成高度收敛的默认组合：**RMSNorm + Pre-Norm（或 Peri-LN 双 Norm）+ QK-Norm + SwiGLU（无 Bias 线性层）**。

## 二、核心机制、架构与选型对比

### 2.1 BatchNorm vs LayerNorm vs RMSNorm

| 对比维度 | BatchNorm | LayerNorm | RMSNorm |
| --- | --- | --- | --- |
| 统计维度 | 跨样本 `(B, L)` 维 | 单 token 特征维 `d` | 单 token 特征维 `d` |
| 是否依赖 Batch 大小 | 是（小 Batch 噪声大） | 否 | 否 |
| 训练 / 推理行为 | 不一致（推理用滑动均值） | 完全一致 | 完全一致 |
| 是否减均值（Re-centering） | 是 | 是 | 否（仅 Re-scaling） |
| 可学习参数量（每层每处） | $2d$（$\gamma, \beta$） | $2d$（$\gamma, \beta$） | $d$（仅 $\gamma$） |
| 相对算子耗时（融合 Kernel） | 基准（视觉为主） | $1.00\times$ | $0.70\times - 0.85\times$ |

NLP 不使用 BatchNorm，是因为序列长度参差且自回归推理时 Batch 动态变化，跨样本统计量失真。LayerNorm 与 RMSNorm 公式对照如下：

$$\text{LayerNorm}(x) = \frac{x - \mu}{\sqrt{\sigma^2 + \epsilon}} \odot \gamma + \beta, \qquad \text{RMSNorm}(x) = \frac{x}{\sqrt{\frac{1}{d}\sum_{i=1}^{d} x_i^2 + \epsilon}} \odot \gamma$$

消融实验表明，LayerNorm 带来的优化收益主要来自 **Re-scaling（稳定向量范数）** 而非 Re-centering（零均值中心化）。去掉均值归约与偏置 $\beta$ 后，不仅减少一次跨特征维 `all-reduce` 同步读取（Normalization 是典型的内存带宽受限算子），在相同训练步数下困惑度几乎无损。

### 2.2 残差布局：Post-Norm vs Pre-Norm vs Peri-LN

```text
Post-Norm:  x ---> Sublayer ---> (+ x) ---> Norm       (梯度每层都被 Norm 缩放)
Pre-Norm:   x ---> Norm ---> Sublayer ---> (+ x)       (残差主干恒等直通，梯度稳)
Peri-LN:    x ---> Norm1 ---> Sublayer ---> Norm2 ---> (+ x)  (兼顾直通与分支限幅)
```

| 布局方案 | 梯度直通性 | 深层激活范数增长 | 表达力 / 深度利用率 | 工程采用现状 |
| --- | --- | --- | --- | --- |
| Post-Norm | 弱（需长 Warmup） | 恒定（每步重缩放） | 高 | 浅层 Encoder / 配合 DeepNorm |
| Pre-Norm | 强（恒等映射） | 随层数 $L$ 增长（约 $\propto \sqrt{L}$） | 中（深层增量易被主干稀释） | LLaMA-3 / DeepSeek 主流基线 |
| DeepNorm | 中（残差放大 $\alpha x$） | 受控 | 高 | 早期百层/千层翻译模型 |
| Sandwich / Peri-LN | 强（主干仍无 Norm） | 受控（分支输出被 Norm2 限幅） | 较高 | Gemma-2/3 / OLMo-2 变体 |

Pre-Norm 的代价在于**“深而不深”（Representation Collapse）**：越靠近顶层，残差主干的范数 $\|x_l\|$ 越大，单个子层输出的增量相对占比越小，导致深层近似恒等映射。**Peri-LN / OLMo-2 风格双 Norm**在保留主干无阻断或轻缩放的同时，对子层输出再做一次归一化，有效抑制大幅激活尖峰（Outlier）。

### 2.3 QK-Norm：遏制注意力 Logits 爆炸

大规模训练中一种典型的 Loss Spike 来源是**注意力熵坍缩（Entropy Collapse）**：随着训练推进，$W_Q$ 与 $W_K$ 权重范数持续增长，导致 $q_i^T k_j / \sqrt{d_k}$ 数值暴涨，`softmax` 饱和成近似 one-hot 分布，反向梯度趋零并引发数值震荡。

$$\text{Score}_{ij} = \frac{\text{RMSNorm}(q_i)^T \, \text{RMSNorm}(k_j)}{\sqrt{d_k}}$$

- **与 $1/\sqrt{d_k}$ 不重复**：$1/\sqrt{d_k}$ 是静态常数，只解决**初始化阶段**点积方差随头维度 $d_k$ 线性扩大的问题；QK-Norm 解决**训练动态过程**中 $Q/K$ 范数漂移失控的问题。
- **典型放置顺序**：对每个 Head 的 $q, k$ 独立执行 RMSNorm，**再施加 RoPE 旋转**（因为 RoPE 是正交变换，不改变向量欧氏范数；Qwen3、Gemma-3 均采用此做法）。
- **同类互补手段**：Gemma-2 曾使用 Logit Soft-capping（$c \cdot \tanh(s / c)$），但在 FlashAttention 通用内核上会带来额外开销；Gemma-3 与 Qwen3 均转向更简洁、硬件友好的 QK-Norm，并彻底移除早期 Qwen 的 QKV Bias。

### 2.4 激活函数与 SwiGLU 参数等价推导

| 激活 / FFN 形态 | 公式 | 负半轴梯度 | 线性矩阵数 | 等参中间维 $d_{\text{ff}}$ | 代表模型 |
| --- | --- | --- | ---: | ---: | --- |
| ReLU | $\max(0, x)$ | 恒为 `0`（易失活） | `2` | $4.00 \, d$ | 原始 Transformer / OPT |
| GELU | $x \cdot \Phi(x)$ | 平滑小负值 | `2` | $4.00 \, d$ | BERT / GPT-2 / GPT-3 |
| GEGLU | $\text{GELU}(xW_g) \odot (xW_u)$ | 平滑门控 | `3` | $2.67 \, d$ | Gemma-1/2/3 / T5 v1.1 |
| **SwiGLU** | $\text{SiLU}(xW_g) \odot (xW_u)$ | 平滑非单调门控 | `3` | $2.67 \, d$ | LLaMA / Qwen / DeepSeek |

其中 $\text{SiLU}(x) = x \cdot \sigma(x)$（即 Swish），完整 SwiGLU FFN 为：

$$\text{FFN}_{\text{SwiGLU}}(x) = \left(\text{SiLU}(x W_{\text{gate}}) \odot (x W_{\text{up}})\right) W_{\text{down}}$$

**为什么中间维度 $d_{\text{ff}}$ 常取 $\frac{8}{3} d$？**
传统两矩阵 FFN（`d -> 4d -> d`）的参数量为 $2 \times d \times 4d = 8d^2$。SwiGLU 包含三个矩阵（`gate`、`up`、`down`），若要保持总参数量同为 $8d^2$：

$$3 \times d \times d_{\text{ff}} = 8d^2 \implies d_{\text{ff}} = \frac{8}{3} d \approx 2.667 \, d$$

实际工程还会将 $d_{\text{ff}}$ 向上取整到硬件 Tensor Core 友好的倍数（通常为 `128` 或 `256`）。例如 LLaMA-3 8B 隐藏维 $d = 4096$，理论 $\frac{8}{3}d = 10922.7$，进一步加宽并对齐后取 `14336`（`256` 的 `56` 倍）以适配 GQA 省出的参数预算。

**主流开源模型稳定化配置快照：**

| 模型 | 归一化 | 残差布局 | QK-Norm / Soft-cap | FFN 激活 | QKV Bias |
| --- | --- | --- | --- | --- | --- |
| LLaMA-3 | RMSNorm | Pre-Norm | 无（依赖保守学习率与初始化） | SwiGLU | 无 |
| Qwen2.5 | RMSNorm | Pre-Norm | 无 | SwiGLU | 有（提升外推） |
| **Qwen3** | RMSNorm | Pre-Norm | **Per-Head QK-Norm** | SwiGLU | **无（已移除）** |
| Gemma-2 | RMSNorm | Sandwich / 双 Norm | Logit Soft-capping | GEGLU | 无 |
| **Gemma-3** | RMSNorm | Sandwich / 双 Norm | **Per-Head QK-Norm** | GEGLU | 无 |

## 三、可运行代码 / 配置样例或量化算例

先给出生产训练中优化器排除 Norm 权重衰减的 YAML / 伪配置规则，随后运行零依赖 Python 数值验证：

```yaml
# AdamW 参数分组：严禁对 1D 参数（Norm gamma 与 bias）施加 weight_decay
optimizer:
  type: "AdamW"
  betas: [0.9, 0.95]
  eps: 1.0e-8
  grad_clip_norm: 1.0
  param_groups:
    - name: "decay_2d_weights"
      match: "ndim >= 2"        # Q/K/V/O, gate/up/down, embedding
      weight_decay: 0.1
    - name: "no_decay_1d_params"
      match: "ndim < 2"         # RMSNorm.weight, QK-Norm.weight, biases
      weight_decay: 0.0
```

下面是一段零依赖 Python 实现，演示 **(1) 带 FP32 精度保护的 RMSNorm**、**(2) 硬件对齐的 SwiGLU FFN**，以及 **(3) QK-Norm 如何阻止权重放大引起的 Softmax 熵坍缩**：

```python
import math
from typing import List

def align_swiglu_dim(d_model: int, multiple_of: int = 256) -> int:
    raw = int(2 * (4 * d_model) / 3)
    return multiple_of * ((raw + multiple_of - 1) // multiple_of)

def rmsnorm(x: List[float], weight: List[float], eps: float = 1e-6) -> List[float]:
    # 生产中（PyTorch）须先 x_fp32 = x.float() 再求平方均值，防止 FP16 下溢或平方溢出
    mean_sq = sum(float(v) * float(v) for v in x) / len(x)
    inv_rms = 1.0 / math.sqrt(mean_sq + eps)
    return [float(v) * inv_rms * float(g) for v, g in zip(x, weight)]

def silu(z: float) -> float:
    return z / (1.0 + math.exp(-max(-30.0, min(30.0, z))))

def matvec(x: List[float], w: List[List[float]]) -> List[float]:
    return [sum(x[i] * row[i] for i in range(len(x))) for row in w]

def swiglu_ffn(
    x: List[float],
    w_gate: List[List[float]],
    w_up: List[List[float]],
    w_down: List[List[float]],
) -> List[float]:
    gate = [silu(v) for v in matvec(x, w_gate)]
    up = matvec(x, w_up)
    hidden = [g * u for g, u in zip(gate, up)]
    return matvec(hidden, w_down)

def softmax_entropy(logits: List[float]) -> float:
    m = max(logits)
    exps = [math.exp(v - m) for v in logits]
    z = sum(exps)
    probs = [e / z for e in exps]
    return -sum(p * math.log(p + 1e-12) for p in probs)

# 1. 验证 SwiGLU 参数等价与对齐维度
for d in (1024, 2048, 4096, 5120):
    d_ff = align_swiglu_dim(d, multiple_of=256)
    ratio = (3 * d * d_ff) / (2 * d * 4 * d)
    print(f"d_model={d:>4d} -> d_ff={d_ff:>5d} | param_ratio_vs_4d={ratio:.3f}")

# 2. 验证 RMSNorm 与 SwiGLU 前向
x = [0.5, -1.2, 0.8, 0.3]
xn = rmsnorm(x, [1.0] * 4)
rms_after = math.sqrt(sum(v * v for v in xn) / len(xn))
assert abs(rms_after - 1.0) < 1e-5

wg = [[0.2, -0.1, 0.3, 0.4]] * 6
wu = [[0.1, 0.2, -0.2, 0.5]] * 6
wd = [[0.1, -0.1, 0.2, 0.1, -0.2, 0.3]] * 4
out = swiglu_ffn(xn, wg, wu, wd)
assert len(out) == 4

# 3. 模拟训练中 Q/K 权重范数放大 10 倍，对比有无 QK-Norm 的注意力熵
q_base = [0.9, -0.4, 0.6, 0.2]
keys_base = [[1.0, -0.3, 0.5, 0.1], [0.2, 0.8, -0.1, 0.4], [-0.5, 0.2, 0.3, 0.9]]
d_k = len(q_base)
for scale in (1.0, 4.0, 10.0):
    q = [v * scale for v in q_base]
    ks = [[v * scale for v in k] for k in keys_base]
    raw_logits = [sum(a * b for a, b in zip(q, k)) / math.sqrt(d_k) for k in ks]
    qn = rmsnorm(q, [1.0] * d_k)
    kns = [rmsnorm(k, [1.0] * d_k) for k in ks]
    norm_logits = [sum(a * b for a, b in zip(qn, k)) / math.sqrt(d_k) for k in kns]
    print(f"scale={scale:>4.1f} | raw max_logit={max(raw_logits):>6.2f} H={softmax_entropy(raw_logits):.3f} | qknorm max_logit={max(norm_logits):.2f} H={softmax_entropy(norm_logits):.3f}")
```

运行可见：当 `Q/K` 范数随训练增大到 `10x` 时，未加 QK-Norm 的最大 logit 暴增 `100x`（因为点积与范数平方成正比），注意力熵迅速坍缩到 `0.000`；启用 QK-Norm 后最大 logit 与熵始终保持恒定。

## 四、生产踩坑与线上排障清单

| 训练/推理现象 | 根因定位 | 观测指标 / 排查信号 | 最小修复方案 |
| --- | --- | --- | --- |
| FP16 训练 RMSNorm 处出现 `NaN` / `Inf` | 未先升精度至 FP32，大激活值平方超过 FP16 上限 `65504`，或 `eps=1e-6` 下溢 | 反向梯度钩子首次在 `RMSNorm` 捕获 `Inf/NaN` | 计算 `mean(x^2)` 与 `rsqrt` 强制转 FP32，输出再 cast 回原 dtype |
| 训练中后期突发尖锐 Loss Spike 并伴随梯度爆炸 | 注意力 `Q/K` 权重范数漂移，logits 饱和导致 softmax 熵坍缩 | `max_attention_logit > 100`、注意力熵骤降、`grad_norm` 飙升 | 在新训架构启用 QK-Norm，并配合 Router/LM Head 的 `z-loss` 与梯度裁剪 `1.0` |
| 从 Weight Decay 误伤 Norm 缩放参数 $\gamma$ | 对所有参数统一施加 `weight_decay=0.1`，把 $\gamma$ 压向 `0` 破坏残差尺度 | 各层 `norm.weight` 均值持续跌破 `0.2` | 优化器参数分组中排除 1D 参数（Norm `weight` 与所有 `bias`） |
| INT8/INT4 量化后模型精度异常下滑 | SwiGLU 门控相乘与 Pre-Norm 主干放大了少数通道激活离群值（Massive Activations） | 单通道 `max(abs(x)) / median(abs(x)) > 100` | 采用 SmoothQuant / AWQ / QuaRot 旋转迁移离群值，或保留 Norm/敏感层 FP16 |
| 自研 RMSNorm 比 PyTorch 编译版慢 `2-3x` | 拆分多次逐元素 Kernel 启动（`pow -> mean -> add -> rsqrt -> mul`），HBM 往返读写 | Nsight 显示大量小 Kernel 间隙与高 DRAM 读写字节 | 使用 Liger-Kernel / Apex / FlashAttention 融合 Triton RMSNorm 与 SwiGLU |

::: details 进阶深挖：SwiGLU 为何容易产生激活离群值（Massive Activations）与量化难题？
SwiGLU 包含两路线性输出的**二次乘积** $\text{SiLU}(x W_g) \odot (x W_u)$。若输入向量 $x$ 在某一通道本身存在 $10\times$ 尖峰，经门控相乘后在 `W_down` 输入端可能被放大为 $100\times$ 离群值（例如实测常见于首 token / `<bos>` 对应的 Attention Sink 位置）。这也是 **W4A8 / FP8 激活量化**中 `down_proj` 输入端往往最难量化的根本原因；工程上常结合 **per-token / per-group 动态缩放**（如 DeepSeek-V3 的 `1x128` 细粒度 FP8 块量化）或在线 Hadamard 旋转（QuaRot / SpinQuant）平滑方差。
:::

## 五、延伸阅读与关联实验

- [Transformer 架构详解](/basics/transformer)：残差块与子层连接全景
- [训练深入](/advanced/training-internals)：Loss Spike、混合精度溢出与 z-loss 治理
- [反向传播与优化器](/basics/backpropagation-optimization)：AdamW Weight Decay 参数分组与梯度裁剪
- [LLaMA 与 Qwen 系列演进](/models/llama-qwen)：从 QKV Bias 到 QK-Norm 的代际变更
- [模型量化](/inference/quantization)：离群值迁移与低比特推理精度保护
- [手撕代码题解集](/interview/coding-problems)：PyTorch 版 RMSNorm、LayerNorm 与 SwiGLU 面试手写实现

## 六、高频面试追问

**Q1：RMSNorm 相比 LayerNorm 省在哪里？去掉减均值为什么几乎不掉点？**
RMSNorm 省去了特征维均值 $\mu$ 的计算、减均值操作以及偏置参数 $\beta$，减少了内存带宽读写（少一次归约扫描）。大量消融实验表明，LayerNorm 稳定优化的核心在于 **Re-scaling（控制向量均方根尺度）**，而不是 Re-centering（强制零均值），因此在带残差与深层线性投影的 LLM 中去掉均值几乎无损且更快。

**Q2：实现 RMSNorm 时为什么必须先转为 FP32 再计算？**
两个原因：第一，求方差或平方和时，若激活值绝对值大于 `256`，其平方会直接突破 FP16 最大值 `65504` 变为 `Inf`；第二，正则项 $\epsilon$（常取 `1e-5` 或 `1e-6`）在 FP16 下的精度极差甚至下溢，极易导致除零 `NaN`。先升至 FP32 完成 `rsqrt`，再转回 BF16/FP16 与 $\gamma$ 相乘（或乘完再转回）是标准做法。

**Q3：为什么现代大模型几乎全部采用 Pre-Norm 而非 Post-Norm？它有什么代价？**
Post-Norm 的归一化位于残差加法之后，反向梯度每经过一层都要乘以 Norm 的雅可比缩放，深层训练极易不稳定并重度依赖长 Warmup。Pre-Norm 把 Norm 移入子层分支，使残差主干成为恒等直通路径，几十上百层也能平稳收敛。代价是主干激活范数随层数累积增大，深层子层的相对增量被稀释，等效深度略低于名义深度，这也是 Peri-LN 等双 Norm 变体出现的原因。

**Q4：QK-Norm 和注意力公式里的 $1/\sqrt{d_k}$ 缩放是否重复？**
不重复。$1/\sqrt{d_k}$ 是固定常数，只保证**初始化时**（假设 $q, k$ 各维独立同分布、方差为 1）点积方差保持为 1；它挡不住**训练过程中** $W_Q, W_K$ 权重范数持续长大。QK-Norm 在每步动态归一化 $q, k$ 向量，把点积上界锁定在可控范围内，防止 softmax 饱和与熵坍缩。

**Q5：为什么 SwiGLU 的中间维度通常是 `8/3 * d`？实际模型中为何不完全等于这个数？**
标准 FFN 有两个矩阵，参数量 $2 \cdot d \cdot 4d = 8d^2$；SwiGLU 有 `gate / up / down` 三个矩阵，要维持 $8d^2$ 总参数，中间维度需取 $d_{\text{ff}} = \frac{8}{3}d$。实际模型里一是要向上对齐到 `128` 或 `256` 的倍数以打满 Tensor Core，二是采用 GQA 节省 Attention 参数后，常会把省下的参数预算补给 FFN 使其略高于 $\frac{8}{3}d$。

**Q6：为什么 AdamW 中通常不对 Norm 层的 $\gamma$ 施加 Weight Decay？**
Weight Decay 会将参数拉向 `0`。线性层权重缩小等价于降低模型复杂度；但 RMSNorm/LayerNorm 的 $\gamma$ 初始化为 `1`，若将其拉向 `0` 会直接压缩子层有效输出幅度，反而破坏归一化维持的尺度不变性并拖慢深层收敛。
