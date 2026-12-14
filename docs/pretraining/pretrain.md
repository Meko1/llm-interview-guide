---
title: "预训练目标、调度与监控指标"
stageId: l4-mastery
trackRole: deep-dive
order: 125
difficulty: 进阶
readingTime: 18 分钟
updated: "2026-12"
prerequisites:
  - text: 自回归训练原理
    link: /basics/autoregressive-training
  - text: Logits 与交叉熵损失
    link: /basics/logits-loss
  - text: 数据工程与合成数据
    link: /pretraining/data-engineering
outcomes:
  - 对比 CLM、MLM、PrefixLM 与 Multi-Token Prediction（MTP）的目标函数与工程收益
  - 掌握 C ≈ 6ND 算力估算（含长序列注意力修正项）、MFU/HFU 口径差异与临界批大小
  - 理解 WSD（Warmup-Stable-Decay）学习率调度优势并建立核心训练遥测监控清单
---

# 预训练目标、调度与监控指标

> 预训练（Pre-training）是在万亿级无标注语料上通过自监督学习构建基座模型（Base Model）的阶段，占全生命周期算力的 80% 以上。本文聚焦**预训练目标函数、算力与批大小定律、WSD 学习率调度、MTP 多步预测与线上监控指标**；数据清洗细节见 [数据工程与合成数据](/pretraining/data-engineering)，集群并行见 [分布式训练与 5D 并行编排](/pretraining/distributed-training)。

## 一、问题定义与 2025-2026 现状校准

预训练的核心价值在于**无需人工标注即可利用海量文本**：训练信号直接从文本序列自身构造，使模型习得语言结构、代码逻辑与世界知识。产出的 Base 模型擅长续写与上下文学习（ICL），需经 [SFT](/finetuning/finetuning) 与 [偏好对齐 / RLVR](/finetuning/rlhf) 才会转为遵循指令的助手模型。

在标准自回归目标（Causal LM）中，训练使用 **Teacher Forcing**——每个位置 $t$ 都以真实前文 $x_{< t}$ 而非模型自产 token 为条件，最小化平均负对数似然（交叉熵）：

$$\mathcal{L}_{\text{CLM}} = -\frac{1}{T}\sum_{t=1}^{T} \log P_\theta(x_t \mid x_{< t})$$

2025-2026 年主流预训练配方在四个关键点上完成了更新：

1. **WSD 调度取代传统 Cosine Decay**：余弦衰减必须在开训前锁死总 token 预算 $D$；**WSD（Warmup-Stable-Decay）** 保持高学习率稳态平台，允许随时拉出分支做退火消融、中途扩量续训，并与中期高质量数据退火无缝衔接。
2. **Multi-Token Prediction（MTP）进入旗舰标配**：在下一 token 预测基础上同时预测未来 $k$ 步，提供更稠密的梯度与前瞻表征，且 MTP 头可在推理期直接复用为投机解码草稿头。
3. **长序列打破纯 $6ND$ 近似**：在 4K 短序列下 $C \approx 6ND$ 极为准确；但扩至 32K-128K 长上下文时，二次复杂度 Attention 计算项显著抬升，必须纳入精确 FLOPs 账本以免误判 MFU。
4. **文档打包配块对角掩码（Document Masking）**：将多篇短文档拼接成定长序列（如 8192）以消除 padding 浪费，同时用文档边界掩码阻断跨文档注意力泄露（详见 [掩码与填充](/basics/masks-padding)）。

## 二、核心机制、架构与选型对比

### 2.1 预训练目标函数对比

| 训练目标 | 注意力方向 | 单序列监督信号利用率 | KV Cache 复用 | 核心优势 | 代表模型 |
| --- | --- | ---: | --- | --- | --- |
| **CLM（Causal LM）** | 单向因果 | `100%`（每位置） | 原生支持 | 目标统一、生成与 ICL 强、易扩展 | GPT / Llama / Qwen |
| **MLM（Masked LM）** | 全双向 | 约 `15%` | 不适用 | 双向上下文理解强、适合向量检索 | BERT / RoBERTa |
| **PrefixLM / Span** | 前缀双向 + 后缀单向 | 约 `15% - 50%` | 部分支持 | 兼顾编码理解与片段填充 | T5 / GLM-130B |
| **FIM（代码填充）** | 单向（重排 PSM/SPM） | `100%` | 原生支持 | 适配 IDE 光标中段补全 | Qwen-Coder / StarCoder |
| **CLM + MTP** | 单向 + 序列预测头 | `100%` + 多步稠密信号 | 支持（兼作草稿头） | 强化长程规划、提速推理投机解码 | DeepSeek-V3 / Meta MTP |

**MTP（Multi-Token Prediction）目标公式**：以 DeepSeek-V3 的**顺序因果 MTP**为例，深度 $k$ 的轻量 Transformer 预测模块接收上一层表征与真实 token $x_{t+k}$ 嵌入的拼接，维持完整因果链，总损失为：

$$\mathcal{L}_{\text{total}} = \mathcal{L}_{\text{CLM}} + \frac{\lambda}{D_{\text{mtp}}} \sum_{k=1}^{D_{\text{mtp}}} \left( -\frac{1}{T}\sum_{t=1}^{T-k} \log P_\theta^{(k)}(x_{t+k} \mid x_{\le t+k-1}) \right)$$

典型超参 $D_{\text{mtp}} = 1$（兼顾额外显存与收益），$\lambda$ 在训练前期设 `0.3`、后期降至 `0.1`。

### 2.2 算力公式 C ≈ 6ND 与临界批大小

对非嵌入参数量为 $N$ 的稠密模型，处理单个 token 的矩阵乘加量约为：前向 $2N$ FLOPs + 反向对激活求导 $2N$ FLOPs + 反向对权重求导 $2N$ FLOPs = **$6N$ FLOPs**。计入自注意力项（序列长度 $S$、层数 $L$、隐藏维 $h$）后，完整模型 FLOPs 近似为：

$$C_{\text{exact}} \approx \left(6N + 12 L h S\right) \cdot D$$

- 若开启全量激活重计算，GPU 实际执行约 **$8N \cdot D$**（记入 **HFU**），但 **MFU** 分子始终只计 $C_{\text{exact}}$（理想无重算 FLOPs），以公平衡量软硬件端到端效率。
- **MoE 模型**：公式中的 $N$ 替换为单 token **激活参数量** $N_{\text{active}}$（不含未命中专家）。

**临界批大小（Critical Batch Size, $B_{\text{crit}}$）**：由梯度噪声尺度决定 $B_{\text{crit}} \approx \text{tr}(\Sigma) / \|G\|^2$。
- 当全局 batch size $B \ll B_{\text{crit}}$ 时，增大 $B$ 几乎线性减少训练步数（时间省、总 token 不增）。
- 当 $B \gg B_{\text{crit}}$ 时，梯度信噪比已饱和，继续加倍 $B$ 几乎不降步数，反而白白多烧近一倍 token 算力。
- 随着训练推进，loss 下降、梯度变平缓，$B_{\text{crit}}$ 会随 loss 降低而**逐步增大**；因此万亿 token 预训练普遍采用 **Batch Size Warmup**（例如早期 4M tokens 逐步爬升至 16M-60M tokens）。

### 2.3 WSD vs Cosine 学习率调度对比

| 维度 | Cosine Decay（传统） | WSD（Warmup-Stable-Decay） |
| --- | --- | --- |
| 三阶段结构 | 线性 Warmup -> 余弦下降至 `0.1x` | Warmup -> 恒定峰值 **Stable** -> 快速 **Decay**（10%-20% tokens） |
| 预算灵活性 | 必须开训前锁死总 token 数 $D$ | 随时可从 Stable 断点续训加量，无需重启 |
| 中间消融成本 | 未衰减完的 checkpoint 评估偏差大 | 可低成本拉出短分支做 Decay 评估真实上限 |
| 退火数据耦合 | 高质量数据难精准对齐低 LR 末期 | Decay 期天然对接高质量数学/代码/合成数据（中期训练） |
| 典型衰减曲线 | 余弦 | `1 - sqrt(t)` 或余弦降至 `0.01x - 0.1x` peak LR |

### 2.4 预训练数据流水线与继续预训练（CPT）

数据流水线决定基座上限（详尽工程见 [数据工程与合成数据](/pretraining/data-engineering)）：

```text
原始语料 (数十至数百 TB: 网页 / 代码 / 书籍 / 论文 / 百科)
  ├─ 1. 文本抽取与清洗   去 HTML、乱码、模板页与极短文本
  ├─ 2. 多级去重         URL + 文档级 MinHash + 段落/行级精确去重
  ├─ 3. 质量过滤         启发式规则 + 分类器打分 (如 FineWeb-Edu 范式)
  ├─ 4. 去毒与隐私脱敏   有害内容、PII 邮箱/手机号/密钥脱敏
  ├─ 5. 去污染与配比     剔除基准测试集重叠; 调整代码/数学/多语言权重
  └─ 6. 分词与打包       Tokenize + 拼接定长序列 + 块对角文档掩码
        ▼
训练就绪 Token 分片 (数万亿至数十万亿 token)
```

**继续预训练（Continue Pre-training, CPT）** 适用于金融、医疗、法律或私有代码库等行业模型：在开源 Base 上继续跑 CLM 注入领域知识，再接 SFT。关键纪律是**混入 20%-40% 通用回放语料**并调低峰值学习率（通常为预训练峰值的 `0.1x - 0.3x`），防止通用推理与语言能力灾难性遗忘。

### 2.5 核心训练遥测监控清单（Telemetry Watch-List）

| 监控指标 | 正常基线特征 | 异常预警阈值（经验参考） | 首要排查方向 |
| --- | --- | --- | --- |
| **Train / Val Loss** | 双对数坐标平滑幂律下降 | 单步突刺 > 滚动 EMA `0.08 - 0.15` 或持续不降 | 坏数据批次、LR 过高、FP8 溢出 |
| **Global L2 Grad Norm** | 稳态期集中在 `0.1 - 1.0` | 连续多步触碰 clip 上限 `1.0` 或突跳 > `5x` | 异常长重复序列、数值下溢/爆炸 |
| **Attention Max Logit** | 缓慢平稳变化 | 持续攀升突破 `100 - 200`（Entropy Collapse） | 引入 QK-Norm 或 logit soft-capping |
| **Update-to-Weight Ratio** | 约 `1e-3` 量级且各层接近 | 某层偏离均值 > `10x` 或骤降接近 `0` | Weight decay / LR 失配或 BF16 归约截断 |
| **MFU / HFU** | H100 稠密常见 `40% - 55%` | 突然下跌 > `5` 个百分点 | 慢节点、网络降速、通信未重叠 |
| **Step Time P99 / P50** | 接近 `1.00 - 1.08` | 比值 > `1.30` | Checkpoint 阻塞、数据 IO 饿死、GC 抖动 |
| **FP8 Overflow / Underflow** | 接近 `0%` | 比例连续上升 | 离群通道激活、缩放因子粒度过粗 |

## 三、可运行代码 / 配置样例与量化算例

以下零依赖 Python 脚本提供三个预训练高频工具：**WSD 学习率调度器（支持 `1-sqrt` 衰减）**、**含长序列注意力修正的 MFU/HFU 计算器**，以及**基于滚动 Z-Score 的 Loss/Grad-Norm Spike 自动告警器**。

```python
import math
from collections import deque


def wsd_lr(
    step: int,
    total_steps: int,
    peak_lr: float = 3e-4,
    min_lr: float = 3e-5,
    warmup_ratio: float = 0.02,
    decay_ratio: float = 0.15,
    decay_style: str = "1-sqrt",
) -> float:
    """Warmup-Stable-Decay 学习率调度."""
    warmup_steps = max(1, int(total_steps * warmup_ratio))
    decay_steps = max(1, int(total_steps * decay_ratio))
    stable_end = total_steps - decay_steps

    if step < warmup_steps:
        return peak_lr * (step + 1) / warmup_steps
    if step < stable_end:
        return peak_lr
    progress = min(1.0, (step - stable_end) / decay_steps)
    if decay_style == "1-sqrt":
        factor = 1.0 - math.sqrt(progress)
    else:
        factor = 0.5 * (1.0 + math.cos(math.pi * progress))
    return min_lr + (peak_lr - min_lr) * factor


def compute_mfu(
    active_params: float,
    num_layers: int,
    hidden_dim: int,
    seq_len: int,
    tokens_per_sec_per_gpu: float,
    peak_tflops: float = 989.0,  # H100 SXM BF16
    recompute_multiplier: float = 1.0,  # 全量重算时 HFU 约 8/6 = 1.33
) -> dict[str, float]:
    """比较纯 6ND 与含注意力项 (6N + 12LhS) 的 MFU 口径差异."""
    flops_per_tok_simple = 6.0 * active_params
    attn_flops_per_tok = 12.0 * num_layers * hidden_dim * seq_len
    flops_per_tok_exact = flops_per_tok_simple + attn_flops_per_tok

    mfu_simple = (flops_per_tok_simple * tokens_per_sec_per_gpu) / (peak_tflops * 1e12)
    mfu_exact = (flops_per_tok_exact * tokens_per_sec_per_gpu) / (peak_tflops * 1e12)
    hfu = mfu_exact * recompute_multiplier
    return {
        "attn_share_pct": attn_flops_per_tok / flops_per_tok_exact * 100.0,
        "mfu_6nd_pct": mfu_simple * 100.0,
        "mfu_exact_pct": mfu_exact * 100.0,
        "hfu_pct": hfu * 100.0,
    }


class SpikeDetector:
    """滑动窗口 Z-Score 检测 Loss / Grad Norm 突刺."""

    def __init__(self, window: int = 50, z_thresh: float = 4.0):
        self.buf: deque[float] = deque(maxlen=window)
        self.z_thresh = z_thresh

    def observe(self, value: float) -> tuple[bool, float]:
        if len(self.buf) < 10:
            self.buf.append(value)
            return False, 0.0
        mean = sum(self.buf) / len(self.buf)
        var = sum((x - mean) ** 2 for x in self.buf) / len(self.buf)
        std = max(math.sqrt(var), 1e-6)
        z = (value - mean) / std
        is_spike = z > self.z_thresh
        if not is_spike:  # 避免异常点污染基线统计
            self.buf.append(value)
        return is_spike, z


if __name__ == "__main__":
    # 7B 稠密模型 (L=32, h=4096) 在 4K vs 64K 序列下的注意力 FLOPs 占比
    for seq in (4096, 32768, 65536, 131072):
        res = compute_mfu(7e9, 32, 4096, seq, tokens_per_sec_per_gpu=9500, recompute_multiplier=1.25)
        print(
            f"seq={seq:6d} | attn_share={res['attn_share_pct']:5.1f}% | "
            f"MFU(6ND)={res['mfu_6nd_pct']:4.1f}% | MFU(exact)={res['mfu_exact_pct']:4.1f}%"
        )

    print("WSD sample LRs:", [round(wsd_lr(s, 10000), 6) for s in (0, 200, 5000, 8500, 9250, 10000)])

    det = SpikeDetector(window=20, z_thresh=4.0)
    for i in range(25):
        val = 2.10 - i * 0.002 + (0.35 if i == 22 else 0.0)
        flagged, z = det.observe(val)
        if flagged:
            print(f"[ALERT] step={i} loss={val:.3f} z={z:.1f} -> 建议回滚最近 ckpt 并跳过问题 batch")
```

从输出可见（7B 模型 `L=32, h=4096`）：在 `S=4096` 时注意力仅占总算力的约 **13.3%**；但当 `S=65536` 时，注意力飙升至 **71.1%**，若仍沿用 `6ND` 会把真实 MFU 严重低估超过一半。

## 四、生产踩坑与线上排障清单

| 线上现象（Symptom） | 常见根因（Root Cause） | 关键观测指标（Telemetry） | 最小修复方案（Minimal Fix） |
| --- | --- | --- | --- |
| 训练中突然出现尖锐 loss spike 且随后不可逆发散 | 脏数据批次（如超长重复符号/乱码）、峰值 LR 过高或注意力熵坍缩 | `loss`、`grad_norm`、`attn_max_logit` | 回滚至 spike 前 100-500 步 checkpoint，跳过触发 batch；若复发则加 QK-Norm 或略降 LR |
| 多文档打包训练后，推理时模型常在结尾“串台”续写无关主题 | 拼接文档时仅插入 EOS token，但未启用块对角文档注意力掩码 | 跨文档注意力权重占比、续写串台抽检率 | 开启 FlashAttention `varlen` / `cu_seqlens` 隔离不同文档的注意力与 RoPE 位置 |
| 全局 batch 翻倍后吞吐上去了，但相同 token 数下 val loss 明显变差 | 超出当前阶段的临界批大小 $B_{\text{crit}}$，梯度噪声不足导致泛化与样本效率下降 | 相同 token 预算下的 val loss 差值 | 改用 Batch Size Warmup，早期用较小 batch 换样本效率，中后期再拉大 batch |
| WSD 进入 Decay 阶段后 loss 先骤降、随后验证集反升 | 退火语料规模过小重复多轮（过拟合），或退火期过长/学习率过早归零 | Train loss 降而留出 Val loss 升 | 扩大高质量退火语料多样性，将 Decay 比例控制在 10%-20%，保留 `0.05x-0.1x` 下限 |
| 扩长上下文到 64K 时，监控面板显示 MFU 暴跌 | 监控脚本沿用 `6ND` 未计入 $12 L h S$ 注意力项，或全量重计算开销过大 | `tok/s/GPU`、`MFU(6ND)` vs `MFU(exact)` | 修正 MFU 统计口径纳入注意力项，并切换选择性重计算与 FlashAttention-3 |
| 领域继续预训练（CPT）后专业术语准确，但代码和指令遵循大幅退化 | 100% 纯领域语料训练且学习率过高导致灾难性遗忘 | 通用 MMLU/GSM8K/HumanEval 回归分 | 混入 20%-40% 通用高质量语料，峰值 LR 降至预训练的 `0.1x-0.3x` 并配合短 warmup |
| 开启 MTP 后显存骤增引发 OOM | 多步预测头同时物化全词表 logits（`[B, S, V]`） | 末层 `lm_head` 显存峰值 | 限制 $D_{\text{mtp}}=1$，与主干共享 Embedding / LM Head 权重，并使用 chunked cross-entropy |

::: details 进阶深挖：从 6ND 到 MFU / HFU 口径，以及 muP 超参迁移
1. **MFU 与 HFU 的严格区分**：
   - **MFU（Model FLOPs Utilization）** = 实际每秒处理的“理想前反向模型 FLOPs（不含重计算）” / 硬件理论峰值 FLOPs。它回答“每块钱 GPU 算力真正推进了多少训练进度”。
   - **HFU（Hardware FLOPs Utilization）** = 实际 GPU 执行的全部 FLOPs（包含激活重计算） / 硬件理论峰值 FLOPs。若某团队开启全量重计算，HFU 看似高达 60%，但 MFU 可能只有 45%。横向对比论文指标时必须确认分母精度（BF16 vs FP8 峰值）与分子是否含重计算/注意力项。
2. **muP（Maximal Update Parameterization）超参迁移**：直接在大模型上网格搜索 LR 与初始化方差成本极高。muP 通过按模型宽度 $h$ 缩放初始化标准差、注意力分母（用 $1/d$ 替代 $1/\sqrt{d}$）和各层学习率，使得在 `100M-500M` 小代理模型上搜出的最优 LR 可以**零样本直接迁移**到 `70B+` 大模型，大幅压低预训练试错开销。
:::

## 五、延伸阅读与关联实验

- **数据工程深入**：[数据工程与合成数据](/pretraining/data-engineering) | [Tokenizer 与分词](/basics/tokenizer) | [掩码与填充](/basics/masks-padding)
- **端到端与缩放规律**：[大模型训练全流程（从 0 到 1）](/pretraining/llm-training-pipeline) | [缩放定律与可预测扩展](/pretraining/scaling-law)
- **并行与稳定性底层**：[分布式训练与 5D 并行编排](/pretraining/distributed-training) | [训练深入与稳定性工程](/advanced/training-internals) | [反向传播与优化器](/basics/backpropagation-optimization)
- **MTP 与投机解码联动**：[投机解码详解](/inference/speculative-decoding) | [DeepSeek 架构与训练专题](/models/deepseek)
- **下游微调与对齐**：[微调范式（SFT / PEFT）](/finetuning/finetuning) | [领域专家模型定制](/finetuning/domain-expert-model) | [L2 应用开发者底层原理](/learn/l2-foundation/01-internals-for-app-devs)

## 六、高频面试追问

**Q1：为什么现代大模型几乎统一采用 Causal LM（CLM），而不是 BERT 的 MLM 或 T5 的 Span Corruption？**
第一，CLM **每个 token 都有监督信号（100% 利用率）**，而 MLM 仅对约 15% 被遮盖位置算 loss，样本效率低；第二，CLM 天然匹配自回归生成、对话、代码补全与 KV Cache 复用，不需要额外任务头；第三，实验表明 CLM 在大参数与大数据量级下具备更强的 In-Context Learning 与统一多任务扩展性。MLM 如今主要保留在轻量 Embedding / Reranker 编码器场景。

**Q2：预训练中的 $C \approx 6ND$ 是怎么推导出来的？什么情况下会失效？**
单次矩阵乘加 $y = xW$ 对应每参数 2 次浮点运算（1 乘 + 1 加）。前向计算消耗约 $2N$，反向传播需分别对输入激活求导（$2N$）和对权重求导（$2N$），合计每 token 约 $6N$ FLOPs，乘以总 token 数 $D$ 得 $6ND$。它在三种情况下会明显偏离：一是**超长序列**（注意力项 $12LhS$ 不可忽略）；二是**小模型超大词表**（嵌入与 LM head 占比高）；三是 **MoE 模型**（需用激活参数 $N_{\text{active}}$ 而非总参数 $N$）。

**Q3：WSD 学习率调度相比经典 Cosine Decay 解决了什么工程痛点？**
Cosine Decay 要求开训前确定总 token 数 $D$：如果训到一半算力加码想继续训，学习率已跌到谷底无法有效更新；如果提前停下评估，未充分衰减的 checkpoint 性能偏低难以判断真实潜力。WSD 在 Warmup 后维持恒定峰值 **Stable** 期，可无限期续训，并随时拉出短分支做 **Decay** 评测真实效果，还能把 Decay 期精准对齐到中期高质量数学/代码数据退火。

**Q4：什么是 Multi-Token Prediction（MTP）？它在训练和推理阶段各有什么收益？**
MTP 让模型在每个位置不仅预测 $x_{t+1}$，还通过额外的轻量预测头预测 $x_{t+2}, \dots, x_{t+k}$。训练阶段它把原本稀疏的局部下一步信号变为**更稠密的前瞻监督**，倒逼隐藏表征提前规划句法与推理结构；推理阶段，训练好的 MTP 模块可直接作为**投机解码（Speculative Decoding）的草稿头**，在零额外外挂模型的前提下显著提升 Decode 吞吐。

**Q5：遇到 Loss Spike 怎么系统排查和处理？**
先看 **grad norm、attn_max_logit 与 FP8 溢出率** 判断是“数据偶发”还是“数值/超参系统性失稳”。偶发单步突刺若很快自行回落到原曲线可继续观察；若出现大幅跃升或持续发散，标准预案是**回滚至突刺前的稳定 checkpoint，定位并跳过触发的脏数据 batch**（如超长重复串）。若反复复发，则需引入 QK-Norm、启用 FP32 梯度归约/router、收紧 `grad_clip` 或适当下调学习率。

**Q6：Teacher Forcing 是什么？它带来的 Exposure Bias 在 LLM 时代怎么缓解？**
Teacher Forcing 指训练时每个位置始终喂入真实前文 $x_{< t}$ 而非模型自己上一步生成的 token，这样整个序列可以一次性并行算完损失且训练稳定。缺点是训练与推理分布不一致（Exposure Bias）：推理时一旦前文出错容易滚雪球。在现代 LLM 中，该问题通过大规模预训练提升鲁棒性，并在后训练阶段借助 **on-policy 强化学习（PPO / GRPO / RLVR）** 直接在模型自产轨迹上优化来缓解。

**Q7：继续预训练（CPT）与 SFT 的核心区别是什么？怎么做 CPT 才不容易忘掉通用能力？**
CPT 仍用无标注文本做自监督 CLM，数据量通常在数十亿到千亿 token，目的是**注入新领域知识与词分布**；SFT 用标注的指令-回答对做有监督训练（仅对回答部分算 loss），数据量在几千到百万条，目的是**教指令遵循与输出格式**。CPT 防遗忘的三板斧是：混入 20%-40% 通用高质量回放语料、把峰值学习率降为预训练峰值的 `0.1x-0.3x`、并做分领域+通用双轨回归评测。
