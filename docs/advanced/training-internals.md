---
title: "训练深入：优化器演进（AdamW / Muon）、混合精度与 Loss Spike 治理"
stageId: l4-mastery
trackRole: deep-dive
order: 251
difficulty: 进阶
readingTime: 26 分钟
updated: "2026-12"
prerequisites:
  - text: 反向传播与优化器基础
    link: /basics/backpropagation-optimization
  - text: 预训练全流程
    link: /pretraining/pretrain
  - text: 分布式训练显存与通信
    link: /basics/distributed-training-memory
outcomes:
  - 能够写出 Adam 与 AdamW 解耦权重衰减的精确差异，并掌握 Muon/MuonClip、8-bit Adam 与 GaLore 的前沿演进
  - 能够对比 FP32、FP16、BF16 与 FP8 (E4M3/E5M2) 的位宽布局、动态范围与 Loss Scaling 机制
  - 能够设计 Warmup + Cosine / WSD 学习率调度，并识别梯度累积中的“不等长微批均值偏差”
  - 能够按现象、根因与缓解措施系统排查大规模训练中的 Loss Spike、Grad Norm 爆炸与 Logit 漂移
---

# 训练深入：优化器、混合精度与稳定性

::: tip 对应主线章节
从全流程预训练算力核算与 WSD 退火视角联动阅读，请见 **[预训练全流程](/pretraining/pretrain)** 与 **[分布式训练并行策略](/pretraining/distributed-training)**。
:::

> **定位与姊妹页分工**：本页聚焦 **大模型训练核心工程内功——优化器演进（SGD -> AdamW -> Muon / 低显存优化器）、浮点精度位宽布局、梯度处理陷阱与 Loss Spike 稳定性排障**。反向传播链式法则与基础显存推导见姊妹页 [反向传播与优化器基础](/basics/backpropagation-optimization)；5D 分布式并行通信见 [分布式训练](/pretraining/distributed-training)；微调 YAML 工具链见 [微调训练工具链实战](/finetuning/training-frameworks)。

## 一、2025-2026 现状校准：AdamW 仍是基石，但三大演进已落地生产

1. **矩阵正交化优化器 Muon 崛起**：长期以来 AdamW 几乎垄断了大模型预训练；2025 年 **Muon**（对 2D 权重矩阵的动量做 **Newton-Schulz 近似正交化**，如 **Moonshot Kimi K2 1T MoE** 采用 **MuonClip** 结合 `QK-Clip` 压制注意力 logits 爆炸）在多项大规模实验中展现出比 AdamW 更高的样本效率（常报告同质量节省约 20%–40% tokens，且仅需保存一阶矩省一半优化器状态）。
2. **学习率调度从 Cosine 转向 WSD（Warmup-Stable-Decay）**：Cosine 要求训练前必须提前锁死总步数 $T$；**WSD** 先线性预热、在恒定峰值 LR 无限期稳定训练（随时可拉出分支退火）、最后 10%–15% 用高质量数据快速衰减退火（Mid-training / Annealing），已被 MiniCPM、DeepSeek、Qwen 等广泛采用。
3. **数值精度向细粒度 FP8 演进**：BF16 取代 FP16 成为默认基线，而 Hopper/Blackwell 集群上的 **Block-wise FP8（E4M3 前向/权重 + 周期 FP32 累加）** 已在大规模 MoE 预训练中跑通。

## 二、优化器演进：Adam vs AdamW vs 前沿替代方案

### 2.1 Adam 与 AdamW 的核心数学差异（必考）

给定梯度 $g_t = \nabla_\theta \mathcal{L}(\theta_{t-1})$，一阶矩 $m_t = \beta_1 m_{t-1} + (1-\beta_1) g_t$，二阶矩 $v_t = \beta_2 v_{t-1} + (1-\beta_2) g_t^2$，偏差修正 $\hat{m}_t = m_t/(1-\beta_1^t),\; \hat{v}_t = v_t/(1-\beta_2^t)$：

- **Adam（耦合 L2 正则）**：先把 $\lambda \theta_{t-1}$ 塞进梯度 $g'_t = g_t + \lambda \theta_{t-1}$，结果权重衰减项也被**除以了 $\sqrt{\hat{v}_t}$**——梯度越大的参数反而衰减得越少，正则化强度被自适应分母扭曲。
- **AdamW（解耦权重衰减 Decoupled Weight Decay）**：权重衰减绕过自适应分母，直接按固定比例 $\eta \lambda$ 收缩权重：

$$\theta_t = (1 - \eta \lambda)\,\theta_{t-1} - \eta \frac{\hat{m}_t}{\sqrt{\hat{v}_t} + \epsilon}$$

> **工程细节**：**不要对 LayerNorm / RMSNorm 的缩放参数 `weight` 和 `bias` 施加 weight decay**（把它们的 `weight_decay` 设为 `0.0`），否则会破坏归一化层的尺度稳定。典型大模型 AdamW 超参：$\beta_1 = 0.9,\; \beta_2 = 0.95$（比默认 `0.999` 更快遗忘偶发梯度尖刺）、$\epsilon = 10^{-8},\; \lambda = 0.1$。

### 2.2 主流与前沿优化器横向对比

| 优化器 | 优化器状态显存 (相对 FP32 参数) | 核心机制 | 优势 | 局限 / 适用边界 |
| --- | ---: | --- | --- | --- |
| **SGD + Momentum** | 1× (仅 $m$) | 惯性动量 | 省显存 | Transformer 跨层梯度尺度差异极大，极难收敛 |
| **AdamW (FP32 状态)** | **2× ($m, v$)** | 自适应步长 + 解耦衰减 | **最稳、生态最成熟默认标准** | 状态占显存大（8 Bytes/param + 4B 主权重） |
| **8-bit AdamW (bnb)** | **0.5×** | 分块动态量化 $m, v$ 到 8-bit | 几乎无损、大幅省单卡显存 | 适合单机/小规模微调 |
| **Adafactor / CAME** | ~0.2× | 用行列外积低秩分解 $v_t$ | 极省显存 | 超参较敏感，收敛略逊全状态 AdamW |
| **GaLore** | 低（视秩 $r$） | 将梯度投影到低秩子空间做 Adam | 允许小显存跑全参预训练/微调 | 周期 SVD 投影有额外开销 |
| **Muon / MuonClip** | **1×（仅 2D 矩）** | Newton-Schulz 近似正交化矩阵更新 | **样本效率高、省二阶矩显存** | 1D 向量/Embedding/Head 仍需混用 AdamW；需防注意力 logit 放大 |

## 三、混合精度浮点格式位宽全景

| 格式 | 总位宽 | 符号 / 指数 / 尾数 | 最大正数 (约) | 最小正规数 (约) | 需 Loss Scaling | 2026 训练定位 |
| --- | ---: | --- | ---: | ---: | --- | --- |
| **FP32** | 32 bit | `1 / 8 / 23` | $3.4 \times 10^{38}$ | $1.2 \times 10^{-38}$ | 否 | 主权重（Master Weights）、优化器状态、归约累加 |
| **TF32** | 19 bit | `1 / 8 / 10` | $3.4 \times 10^{38}$ | $1.2 \times 10^{-38}$ | 否 | Ampere+ 矩阵乘内部默认加速精度 |
| **FP16** | 16 bit | `1 / 5 / 10` | **65,504** | $6.1 \times 10^{-5}$ | **必须** | 仅旧卡（V100/T4）兼容，极易上溢/下溢 |
| **BF16** | 16 bit | **`1 / 8 / 7`** | **$3.4 \times 10^{38}$** | **$1.2 \times 10^{-38}$** | **否** | **大模型混合精度默认首选**（与 FP32 同动态范围） |
| **FP8 E4M3** | 8 bit | `1 / 4 / 3` | **448** | $1.56 \times 10^{-2}$ | Block Scale | 前向激活 & 权重（精度略高，动态范围窄） |
| **FP8 E5M2** | 8 bit | `1 / 5 / 2` | 57,344 | $6.1 \times 10^{-5}$ | Block Scale | 反向梯度（动态范围更宽，防梯度下溢） |

> **为什么混合精度即使开了 BF16，仍然要保留 FP32 Master Weights（主权重）？**
> BF16 只有 **7 位尾数**（相邻两个可表示数的相对间隔约 $2^{-7} \approx 0.78$%）。当某权重 $w = 1.0$、学习率 $\eta = 10^{-4}$、单步更新 $\Delta w = -2 \times 10^{-4}$ 时，在 BF16 里 **`1.0 - 0.0002` 会被直接舍入回 `1.0`（更新彻底消失，Swallowing）**。用 FP32 保存主权重并做累加更新（或采用随机舍入 Stochastic Rounding），才能精确积累微小梯度。

### 可运行验证脚本：BF16 精度吞噬（Swallowing）与 Adam vs AdamW 对比

```python
import struct

def round_to_bf16(x: float) -> float:
    """模拟 IEEE 754 FP32 截断/近偶舍入到 BF16（保留高 16 bit）。"""
    bits = struct.unpack(">I", struct.pack(">f", x))[0]
    rounding_bias = 0x7FFF + ((bits >> 16) & 1)
    bf16_bits = (bits + rounding_bias) & 0xFFFF0000
    return struct.unpack(">f", struct.pack(">I", bf16_bits))[0]

# 1. 演示 10,000 步微小更新在纯 BF16 权重上被完全吞噬 vs FP32 主权重
w_bf16 = 1.0
w_fp32_master = 1.0
step_delta = -2e-4
for _ in range(1000):
    w_bf16 = round_to_bf16(w_bf16 + step_delta)
    w_fp32_master += step_delta

print(f"Pure BF16 weight after 1000 steps (-0.2 expected): {w_bf16:.6f}  (吞噬丢失)")
print(f"FP32 Master weight -> BF16 cast                  : {round_to_bf16(w_fp32_master):.6f}")

# 2. 演示梯度累积“不等长微批”均值偏差（经典 bug）
# 微批 1 有 2 个有效 token (loss 1.0, 1.0)；微批 2 有 6 个有效 token (loss 0.2 x 6)
mb1, mb2 = [1.0, 1.0], [0.2] * 6
true_global_mean = sum(mb1 + mb2) / len(mb1 + mb2)
buggy_avg_of_avgs = 0.5 * (sum(mb1) / len(mb1) + sum(mb2) / len(mb2))
print(f"True global token mean={true_global_mean:.4f} | Buggy avg-of-avgs={buggy_avg_of_avgs:.4f}")
```

## 四、学习率调度（Cosine vs WSD）与梯度处理

- **Warmup（线性预热）**：初期权重随机、梯度方向剧烈震荡且 Adam 二阶矩 $\hat{v}_t$ 样本少方差大，用 1%–5% 步数（或 2,000 步）从 `0` 线性爬升至峰值 LR，避免早期把表示带飞。
- **Cosine Decay**：平滑降至 `min_lr ≈ 0.1 × max_lr`；缺点是中途决定多训 2T tokens 时曲线已衰减到底，难以衔接。
- **WSD（Warmup-Stable-Decay）**：恒定平台期可持续追加数据、定期分叉做短退火评测中间 Checkpoint 真实实力；末期快速衰减（如 `1 - sqrt(t)` 或 cosine）常能带来肉眼可见的“**退火悬崖式降 Loss**”。
- **Global Gradient Clipping（通常 `max_norm = 1.0`）**：按所有参数的**全局 L2 范数**等比例缩放梯度（保持方向不变），拦住偶发脏数据引发的巨型步长。
- **muP（Maximal Update Parametrization）**：解决“在 100M 小模型调好的 LR，放大到 70B 不能直接用”的痛点，按宽度 $d$ 调整各层初始化方差与 LR 缩放规则，实现**超参零样本跨尺度迁移**。

## 五、Loss Spike 稳定性排障全景表

| 故障现象 / 信号 | 常见根因 | 核心诊断指标 | 预防与急救修复动作 |
| --- | --- | --- | --- |
| **Loss 突然尖刺但几步后自行回落** | 单个微批混入乱码、超长重复字符或损坏数据 | 定位该 step 的 `data_index` 与 `grad_norm` 尖刺 | 开启跳过极端坏 batch；预训练加强重复率与困惑度清洗 |
| **Loss 飙升后彻底发散（不可逆）** | 峰值 LR 过高、Attention Logits 爆炸、或 $\beta_2=0.999$ 滞后 | `max_attn_logit`、`grad_norm` 持续 > 10、`entropy` 归零 | **回滚至最近健康 Checkpoint + 跳过前后 100 步脏数据** + 降 LR 20%–30%；架构加 **QK-Norm** |
| **训练后期 `lm_head` 输出 Softmax 分母 $\log Z$ 漂移爆炸** | 交叉熵仅依赖 logit 差值，整体平移不改 loss 导致数值持续膨胀 | 监控 `logsumexp(logits)` 均值与方差 | 添加 **Router / Output z-loss**：$\mathcal{L}_z = c_z (\log \sum_v e^{z_v})^2$（$c_z \approx 10^{-4}$） |
| **FP16 训练反复触发 `Overflow`、loss scale 跌到 1** | 激活或梯度超过 `65,504`（上溢）或低于 `6e-5`（下溢） | `grad_scaler.get_scale()` 持续减半 | **直接切 BF16**；旧卡无法切时检查是否有未保护的 `exp`/`1/x` 并升 FP32 |
| **AdamW 长时间训练后个别层权重范数异常缩小或爆炸** | 对 Norm 层误加了 weight decay，或忘记初始化残差输出缩放 $1/\sqrt{2L}$ | 按层统计 `param_norm` / `update_ratio`（理想约 $10^{-3}$） | 排除 Norm/Bias 的 WD；残差分支末端投影按深度缩放初始化 |
| **SFT 开梯度累积后效果明显不如真大 Batch** | 不等长回复下“先微批内求平均再相加”导致短样本权重被严重放大 | 对比单卡 `bs=1, ga=8` vs `bs=8, ga=1` loss 曲线 | 升级按**整个累积窗口总有效 token 数**归一化的 Loss 计算 |

## 六、延伸阅读

- [反向传播与优化器基础](/basics/backpropagation-optimization)：链式法则与显存基础算例
- [预训练全流程](/pretraining/pretrain)：WSD 调度、MFU 与 Z-Score Spike 检测器代码
- [归一化与激活函数](/basics/normalization)：Pre-Norm、RMSNorm 与 QK-Norm 稳定化实验
- [DeepSeek 专题](/models/deepseek)：细粒度 FP8 训练与周期 FP32 累加细节

## 七、高频面试追问

**Q1：为什么大模型训练中，AdamW 的 $\beta_2$ 经常从 PyTorch 默认的 `0.999` 调小到 `0.95`？**
$\beta_2$ 控制二阶矩 $v_t$（历史梯度平方指数滑动平均）的记忆窗口，有效半衰期约 $1/(1-\beta_2)$：`0.999` 对应约 **1,000 步**，`0.95` 对应约 **20 步**。大模型训练 Batch 极大、总步数相对少；遇到局部梯度陡增（Loss Spike 前兆）时，`0.999` 反应太慢，分母 $\sqrt{v_t}$ 来不及变大就会迈出灾难性大步（或者被 500 步前的旧尖刺长期压死步长）。调成 **`0.95`** 能更快自适应当前局部曲率，显著减少 Loss Spike。

**Q2：用 BF16 混合精度训练时，既然 BF16 几乎不溢出、不需要 Loss Scaling，那为什么还是比 FP32 容易训出轻微掉点？怎么补救？**
BF16 的优势是 **8 位指数（动态范围同 FP32）**，短板是**只有 7 位尾数（精度甚至不如 FP16 的 10 位尾数）**。当单步参数更新远小于权重幅值（$|\Delta w / w| < 2^{-8}$）时，直接用 BF16 存权重会发生舍入吞噬。标准补救是：**前向/反向矩阵乘用 BF16，优化器里的 Master Weights、$m_t$、$v_t$ 以及归约/Softmax/Norm 累加保留 FP32**。

**Q3：Output `z-loss` 解决了什么问题？为什么交叉熵自己管不住？**
Softmax 具有**平移不变性**：把所有词表 logits 同时加上 `+100`，概率分布和交叉熵损失完全不变；但在低精度（BF16/FP8）下，`z` 飘到很大后 `exp(z)` 与 `logsumexp(z)` 的浮点舍入误差会急剧放大引发 Loss Spike（PaLM、Chameleon 等均报告过此现象）。`z-loss = 1e-4 * (log Z)^2` 温柔地把 `log Z` 锚定在 0 附近，几乎不影响主任务却大幅提升数值稳定性。

**Q4：Muon 优化器（如 Kimi K2 采用）背后的核心直觉是什么？**
AdamW 把 2D 权重矩阵展平成一堆互不相关的 1D 标量，逐元素做归一化（对应 $L_\infty$ 类几何）；而神经网络线性层本质是**矩阵算子**，其梯度矩阵往往极度低秩（被少数几个超大奇异值方向主导）。Muon 用几步极快的 **Newton-Schulz 矩阵多项式迭代**把动量矩阵 $M_t$ 近似正交化（把所有非零奇异值拉平到接近 1，即 $U V^{\top}$），让各个有效特征方向都能以均衡步长同步更新，显著提升了每 token 的训练效率。

**Q5：为什么梯度裁剪（Gradient Clipping）必须是“全局范数裁剪（clip_grad_norm_）”而不是“逐元素截断（clip_grad_value_）”？**
逐元素截断会**扭曲梯度的真实方向**（例如把 `(10, 1)` 截成 `(1, 1)`，方向偏转近 40 度），破坏最速下降性质；而全局 L2 范数裁剪先算所有参数梯度的总范数 $\|g\|_2$，仅当 $\|g\|_2 > C$ 时把**所有梯度乘以同一个标量因子 $C / \|g\|_2$**，**严格保持梯度方向不变**，只收缩过猛的步长。
