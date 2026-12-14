---
title: "分布式训练显存账本与切分公式"
stageId: l4-mastery
trackRole: deep-dive
order: 104
difficulty: 进阶
readingTime: 18 分钟
updated: "2026-12"
prerequisites:
  - text: L4 微调与模型适配
    link: /learn/l4-mastery/04-finetuning-and-adaptation
  - text: 反向传播与优化器基础
    link: /basics/backpropagation-optimization
  - text: Transformer 架构详解
    link: /basics/transformer
outcomes:
  - 能够按字节精确核算混合精度 AdamW 训练的五本显存账（权重、梯度、优化器状态、激活、缓冲）
  - 掌握 ZeRO-1/2/3 与 FSDP2 `reshard_after_forward` 的分片公式及通信量权衡
  - 能够区分状态主导与激活主导 OOM，并量化计算 7B/70B 模型在不同重计算策略下的单卡峰值显存
---

# 分布式训练显存账本与切分公式

> “用了多卡”不是分布式训练的答案，先算清显存账本才能选对并行策略。**姐妹页分工说明**：本页专注**单卡显存精确账本、ZeRO/FSDP2 切分公式与激活重计算量化算例**；集群级 3D/4D 并行拓扑、NCCL 集合通信原语、计算通信重叠与网络互联见姐妹页 [分布式训练架构与通信](/pretraining/distributed-training)。

## 一、问题定义与 2025-2026 现状校准

“权重能放进显存”远不等于“模型能训练”。一次标准混合精度训练中，单卡显存由**五本账**组成：

1. **模型权重（Weights）**：前向与反向计算使用的低精度参数（BF16 / FP8）。
2. **梯度（Gradients）**：反向传播产出的参数偏导，用于跨卡同步与参数更新。
3. **优化器状态（Optimizer States）**：AdamW 的 FP32 主权重（master weights）、一阶矩 $m$ 与二阶矩 $v$。
4. **激活值（Activations）**：前向保存、供反向链式法则使用的中间张量，随 batch、序列长度与层数增长。
5. **临时缓冲与碎片（Workspace & Fragmentation）**：通信 bucket、FlashAttention 临时缓冲、CUDA Caching Allocator 内存碎片与运行时上下文（通常预留 $10$% ~ $15$%）。

2025-2026 年的三个关键变化改变了传统经验法则：

- **FSDP2（`fully_shard`）取代 FSDP1 成为 PyTorch 主流**：基于每参数 `DTensor` 分片替代原来的扁平 `FlatParameter` 拼接，通过 `reshard_after_forward` 布尔开关无缝切换 ZeRO-3 与 ZeRO-2 语义，且原生可与 TP/CP/PP 组合。
- **长上下文让激活值反超静态状态**：序列长度从 4K 迈向 32K~128K 后，即便开启 ZeRO-3，单层激活与大词表 logits（`V=128K~152K`）仍可瞬间打爆 80 GB 显存。
- **选择性激活重计算（Selective Checkpointing）+ FlashAttention 成为标配**：不再非黑即白地在“全存”和“全重算”之间二选一，而是优先重算高显存低 FLOPs 算子（softmax、dropout、RMSNorm、SwiGLU 逐点激活）。

### 1.1 先区分三类容量瓶颈

| 放不下的对象 | 判定信号 | 优先手段 | 核心代价 |
| --- | --- | --- | --- |
| 优化器 / 梯度 / 参数（静态状态） | `seq_len` 与 `micro_batch` 极小时即 OOM | ZeRO-1/2/3、FSDP2、LoRA/QLoRA、8-bit AdamW | AllGather / ReduceScatter 通信量增加 |
| 中间激活与 logits（动态显存） | `batch=1, seq=512` 正常，拉长序列即 OOM | FlashAttention、选择性重计算、Cut Cross-Entropy、CP/SP | 约 $10$% ~ $33$% 额外前向重算 FLOPs |
| 单层权重矩阵 / 单步计算 | 单层 gather 后仍超显存或单卡算力不足 | Tensor Parallel（TP） | 层内高频 AllReduce，强依赖 NVLink |

### 1.2 全局 Batch 与扩展效率公式

数据并行下的全局 batch 大小为：

$$B_{\text{global}} = B_{\text{micro}} \times N_{\text{DP}} \times N_{\text{accum}}$$

梯度累积可降低单步激活峰值，但拉长更新周期、不减少通信轮次外的串行计算时间。衡量多卡扩展性的**真实扩展效率**为（注意分子是实测多卡吞吐 $T_N$）：

$$E = \frac{T_N}{N \times T_1}$$

若卡数翻倍而吞吐仅增 $30$%（$E = 1.3 / 2 = 0.65$），必须用 profiler 拆分 `compute`、`collective wait`、`dataloader`、`pipeline bubble`，而非盲目加卡。

## 二、核心机制、架构与选型对比

### 2.1 静态模型状态精确字节公式

设模型总参数量为 $\Phi$。在标准 **BF16 混合精度 + FP32 AdamW** 下，每参数静态字节分解如下：

- BF16 权重：$2\Phi$ bytes
- BF16 梯度：$2\Phi$ bytes（若在梯度累积/AllReduce 阶段保留 FP32 梯度，则为 $4\Phi$ bytes）
- FP32 主权重（master weights）：$4\Phi$ bytes
- FP32 AdamW 一阶矩 $m$：$4\Phi$ bytes
- FP32 AdamW 二阶矩 $v$：$4\Phi$ bytes

合计 **$16\Phi$ bytes**（保留 FP32 梯度时为 **$18\Phi$ bytes**）。对于纯推理 BF16 权重仅需 $2\Phi$ bytes，训练静态状态是推理权重的 **8 ~ 9 倍**。

设数据并行度为 $N_d$，DDP、ZeRO 系列与 FSDP2 的每卡静态显存及单步通信量对比如下：

| 策略 | 等价 FSDP2 配置 | 每卡静态显存（bytes） | 每步通信量（bytes） | 额外峰值缓冲 |
| --- | --- | ---: | ---: | --- |
| DDP | 无分片 | $16\Phi$ | $2\Phi$（AllReduce） | 梯度 bucket |
| ZeRO-1 | 仅分片优化器 | $4\Phi + \frac{12\Phi}{N_d}$ | $2\Phi$（RS + AG） | 梯度 bucket |
| ZeRO-2 | `reshard_after_forward=False` | $2\Phi + \frac{14\Phi}{N_d}$ | $2\Phi$（RS + AG） | 梯度 bucket |
| ZeRO-3 | `reshard_after_forward=True` | $\frac{16\Phi}{N_d}$ | $3\Phi$（2 AG + 1 RS） | 1~2 层 unsharded 权重 |

> 注：AllReduce（Ring 实现）通信量为 $2\Phi$，等价于一次 ReduceScatter（$\Phi$）加一次 AllGather（$\Phi$）。ZeRO-3 在反向传播时因前向已释放非本地分片，需要**额外一次 AllGather（$+\Phi$）**，因此总通信量为 $3\Phi$。当 DP 跨节点且网卡带宽受限时，可将节点内设为 `reshard_after_forward=True`、节点间仅做 ZeRO-2/DDP（即 Hybrid Sharding / HSDP）。

### 2.2 激活显存精确公式（按层核算）

依据 Megatron-LM（Korthikanti et al.）对单层 Transformer 的字节分析（BF16 下每元素 2 bytes，batch 为 $b$，序列长为 $s$，隐藏维为 $h$，注意力头数为 $a$，层数为 $L$）：

- **无 FlashAttention / 无重计算（标准 MHA + GeLU）**：

$$M_{\text{act,vanilla}} = L \cdot s b h \left(34 + \frac{5 a s}{h}\right)$$

其中 $\frac{5 a s}{h}$ 来自 $O(s^2)$ 注意力分数、softmax 概率与 dropout 掩码；当 $s = 32768$ 时该二次项会占总激活的 $90$% 以上。

- **开启 FlashAttention（消除 $O(s^2)$ 物化）**：

$$M_{\text{act,FA}} \approx L \cdot s b h \cdot c_{\text{mlp}}$$

在标准 MLP 下系数约为 $34$；在现代 **SwiGLU + GQA** 架构中（$d_{\text{ff}} \approx \frac{8}{3} h$ 或 $3.5h$），因 gate/up 双路投影及 SiLU 中间张量，不含注意力的单层激活系数通常在 $32 \sim 44$ 字节/token/隐维量级（与 `tp` 与 `sp` 成反比）。

- **全量 Activation Checkpointing（仅保存每层输入）**：

$$M_{\text{act,full\_ckpt}} \approx 2 \cdot L \cdot s b h$$

激活显存压缩一个数量级，但代价是反向前需重算一整次前向（总训练 FLOPs 约增加 $33$%）。

- **选择性重计算（Selective Checkpointing）**：仅丢弃注意力和逐点非线性中间量、保留大 GEMM 输出，可将激活再压降 $50$% ~ $70$%，而额外 FLOPs 仅约 $5$% ~ $12$%。
- **大词表 LM Head Logits 峰值**：若不采用分块损失，FP32 `logits` `[b, s, V]` 独占 $4 b s V$ bytes。当 $b=1, s=8192, V=151936$ 时，**仅 logits 及反向梯度就消耗约 $9.3$ GiB**（解法见 [Logits 与损失](/basics/logits-loss) 的 Cut Cross-Entropy）。

### 2.3 7B 与 70B 静态状态单卡显存对照（16 倍参数字节基线，GiB）

| 模型规模 | 并行配置（$N_d$） | DDP（GiB） | ZeRO-1（GiB） | ZeRO-2（GiB） | ZeRO-3（GiB） |
| --- | ---: | ---: | ---: | ---: | ---: |
| 7B（$\Phi=7\times10^9$） | 8 卡 | 104.3 | 35.9 | 24.4 | 13.0 |
| 7B（$\Phi=7\times10^9$） | 16 卡 | 104.3 | 31.0 | 18.7 | 6.5 |
| 70B（$\Phi=7\times10^{10}$） | 8 卡 | 1043.1 | 358.6 | 244.5 | 130.4 |
| 70B（$\Phi=7\times10^{10}$） | 64 卡 | 1043.1 | 273.0 | 144.6 | 16.3 |

> 注：$1\ \text{GiB} = 1024^3$ bytes。可见 8 张 80 GB GPU 上，70B 模型即使开启纯 ZeRO-3 仅静态状态就需 $130.4$ GiB（不含激活），必须进一步扩卡、开启 CPU Offload 或改用 QLoRA。

## 三、可运行代码 / 配置样例或量化算例

### 3.1 7B / 70B 单卡训练显存计算器（Python）

```python
from dataclasses import dataclass

GIB = 1024 ** 3


@dataclass
class ModelSpec:
    name: str
    params_b: float
    layers: int
    hidden: int
    vocab: int
    act_bytes_per_sbh: float = 36.0  # SwiGLU + FlashAttention empirical coeff


def estimate_gpu_memory_gib(
    spec: ModelSpec,
    micro_batch: int,
    seq_len: int,
    dp: int,
    tp: int = 1,
    zero_stage: int = 3,
    ckpt_mode: str = "selective",  # "none" | "selective" | "full"
    use_cut_ce: bool = True,
    fp32_grad: bool = False,
    overhead_ratio: float = 0.12,
) -> dict[str, float]:
    phi = spec.params_b * 1e9
    g_bytes = 4 if fp32_grad else 2
    opt_bytes = 12  # FP32 master(4) + AdamW m(4) + v(4)
    w_bytes = 2     # BF16 weights

    # Static states sharded by TP first, then ZeRO across DP
    phi_tp = phi / tp
    if zero_stage == 0:
        w, g, opt = w_bytes * phi_tp, g_bytes * phi_tp, opt_bytes * phi_tp
    elif zero_stage == 1:
        w, g, opt = w_bytes * phi_tp, g_bytes * phi_tp, opt_bytes * phi_tp / dp
    elif zero_stage == 2:
        w, g, opt = w_bytes * phi_tp, g_bytes * phi_tp / dp, opt_bytes * phi_tp / dp
    elif zero_stage == 3:
        w, g, opt = w_bytes * phi_tp / dp, g_bytes * phi_tp / dp, opt_bytes * phi_tp / dp
    else:
        raise ValueError("zero_stage must be 0, 1, 2, or 3")

    # Prefetch unsharded buffer for 1 Transformer layer under ZeRO-3
    prefetch = (w_bytes * (phi_tp / spec.layers) * 2) if zero_stage == 3 else 0.0

    # Activations (assuming FlashAttention eliminates O(s^2) score matrix)
    sbh = micro_batch * seq_len * spec.hidden
    if ckpt_mode == "none":
        act = spec.layers * sbh * spec.act_bytes_per_sbh / tp
    elif ckpt_mode == "selective":
        act = spec.layers * sbh * (spec.act_bytes_per_sbh * 0.45) / tp
    elif ckpt_mode == "full":
        act = spec.layers * sbh * 2.0 + sbh * spec.act_bytes_per_sbh / tp
    else:
        raise ValueError("invalid ckpt_mode")

    # LM Head logits peak (FP32 logits + grad unless Cut Cross-Entropy is enabled)
    logits_peak = (4 * micro_batch * 1024 * spec.vocab) if use_cut_ce else (8 * micro_batch * seq_len * spec.vocab / tp)

    subtotal = w + g + opt + prefetch + act + logits_peak
    total = subtotal * (1.0 + overhead_ratio)
    return {
        "weights": round(w / GIB, 2),
        "grads": round(g / GIB, 2),
        "optimizer": round(opt / GIB, 2),
        "activations": round(act / GIB, 2),
        "logits_peak": round(logits_peak / GIB, 2),
        "total_est": round(total / GIB, 2),
    }


if __name__ == "__main__":
    m8b = ModelSpec("Llama-3-8B", params_b=8.03, layers=32, hidden=4096, vocab=128256)
    m70b = ModelSpec("Llama-3-70B", params_b=70.6, layers=80, hidden=8192, vocab=128256)

    cases = [
        ("8B  | 8xGPU ZeRO-3 | seq=8K  | none",      m8b,  1, 8192,  8, 1, 3, "none",      False),
        ("8B  | 8xGPU ZeRO-3 | seq=8K  | selective", m8b,  1, 8192,  8, 1, 3, "selective", True),
        ("8B  | 8xGPU ZeRO-3 | seq=32K | full",      m8b,  1, 32768, 8, 1, 3, "full",      True),
        ("70B | 64xGPU TP8 DP8 Z3 | seq=8K | sel",   m70b, 1, 8192,  8, 8, 3, "selective", True),
        ("70B | 64xGPU TP8 DP8 Z3 | seq=8K | full",  m70b, 1, 8192,  8, 8, 3, "full",      True),
    ]
    for label, spec, mb, seq, dp, tp, z, ckpt, cce in cases:
        res = estimate_gpu_memory_gib(spec, mb, seq, dp, tp, z, ckpt, cce)
        print(f"{label:42s} -> {res}")
```

**典型输出摘要（80 GB H100 单卡判界）**：

- `8B | 8xGPU ZeRO-3 | seq=8K | 无重计算 + 无 Cut CE`：静态状态约 `14.96 GiB`，激活 `36.00 GiB`，FP32 logits+grad `7.83 GiB`，含碎片预估 **`66.89 GiB`**（`mb=2` 立即 OOM）。
- 仅开启 `selective` + `Cut CE` 后，峰值降至 **`36.49 GiB`**，可安全翻倍 `micro_batch` 提升 MFU。
- `70B | 64xGPU (TP=8, DP=8, ZeRO-3) | seq=8K`：静态仅 `16.43 GiB`；`selective` 激活 `10.12 GiB`，含碎片预估 **`30.76 GiB`**，远低于 80 GB 红线；若关闭 TP 改为纯 `DP=64`，单卡 `selective` 激活将暴涨 8 倍至 `81.0 GiB` 直接 OOM（此外 `full` 模式若未配合 Sequence Parallel 切分层输入，80 层输入本身也要占 `10.0 GiB`，与 `selective` 几乎持平）。

### 3.2 PyTorch FSDP2（`fully_shard`）最小配置片段

```python
import torch
from torch.distributed.fsdp import fully_shard, MixedPrecisionPolicy

mp_policy = MixedPrecisionPolicy(
    param_dtype=torch.bfloat16,
    reduce_dtype=torch.float32,  # Preserve precision during gradient ReduceScatter
)

for layer in model.layers:
    # True -> ZeRO-3 semantics (min memory, 3*Phi comm)
    # False -> ZeRO-2 semantics (keep unsharded params after fwd, 2*Phi comm)
    fully_shard(layer, mp_policy=mp_policy, reshard_after_forward=True)

fully_shard(model, mp_policy=mp_policy, reshard_after_forward=True)
```

## 四、生产踩坑与线上排障清单

| 线上现象 | 根因定位 | 关键观测指标 | 最小侵入修复 |
| --- | --- | --- | --- |
| 开启 ZeRO-3 后长序列训练仍 OOM | ZeRO-3 只切静态状态，未切激活与大词表 logits | `torch.cuda.memory_snapshot()` 中激活占比、`seq_len` | 开启 FlashAttention + Selective Checkpointing + Cut CE，必要时加 SP/CP |
| `memory_allocated` 距 80 GB 还有 15 GB 却报 OOM | 变长序列引发 CUDA Caching Allocator 碎片化 | `reserved - allocated`、`num_alloc_retries` | 设置 `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`，并做 sequence packing 定长打包 |
| 跨节点开启 FSDP2 `reshard_after_forward=True` 后 MFU 腰斩 | 反向阶段额外 AllGather 暴露在低带宽跨机网卡上，无法与计算重叠 | `ncclKernel_AllGather` 占 step 时间比、MFU | 改为 HSDP（机内 ZeRO-3、机间 ZeRO-2/DDP），显式开启 `backward_prefetch` |
| 开启 Activation Checkpointing 后 loss 与基线不完全一致或偶发震荡 | 重算未保存/恢复 CUDA RNG 状态，导致 Dropout 掩码前后不一致 | 同 seed 前 100 步 grad norm 差值 | 传 `preserve_rng_state=True` 与 `use_reentrant=False` |
| 扩词表至 128K~152K 后在 loss 计算瞬间 OOM | 未分块物化 FP32 `[b, s, V]` logits 及其反向梯度张量 | backward 入口 `max_memory_allocated` 尖峰 | 接入 Liger Kernel / Apple Cut Cross-Entropy 分块计算 |
| 多卡扩展效率 $E < 0.70$，但 `nvidia-smi` 显示 GPU 利用率 $99$% | NCCL 通信 kernel 在 GPU 上自旋等待，被 `nvidia-smi` 计入 busy | PyTorch Profiler 拆分 `compute / comm / idle` | 增大 `micro_batch` 或梯度累积步数、打开 bucket 通信重叠、排查慢节点 straggler |

::: details 进阶深挖：FSDP2 DTensor 架构与 Selective Checkpointing 重算 ROI
**为什么 PyTorch 2.4+ 全面转向 FSDP2**：FSDP1 将整个子模块的参数拍平拼接为一个一维 `FlatParameter` 存储，导致多处工程痛点——无法与每参数级别的张量并行（TP）或 LoRA 冻结参数干净组合、checkpoint 保存/加载需要复杂的 `state_dict` 聚合转换、通信与显存释放耦合 `recordStream` 易诱发延迟释放峰值。FSDP2 将每个参数表示为沿 dim-0 切分的 `DTensor`，原生支持混合冻结参数、无拷贝异步分布式 checkpoint（DCP），以及通过 `DeviceMesh` 一行组合 `DP x TP x CP`。

**Selective Checkpointing 的重算 ROI 排序**：评价一个算子是否值得丢弃重算，核心指标是**显存收益 / 计算代价（Bytes Saved per Recomputed FLOP）**：
- **高 ROI（优先重算）**：Softmax、Dropout、LayerNorm/RMSNorm、RoPE 旋转、SiLU/GeLU 逐点激活——这些算子是 memory-bound，保存体积大（$O(sbh)$ 甚至 $O(bs^2a)$），重算 FLOPs 极低。
- **低 ROI（优先保留）**：Attention $Q/K/V/O$ 与 MLP Gate/Up/Down 大矩阵乘（GEMM）——compute-bound，重算代价高昂。PyTorch 的 `create_selective_checkpoint_contexts` 允许按 aten 算子白名单精确控制保存集合，以 $< 10$% 吞吐代价换取 $> 50$% 激活下降。
:::

## 五、延伸阅读与关联实验

- [分布式训练架构与通信](/pretraining/distributed-training)：姐妹页，涵盖 3D/4D 并行、NCCL 集合通信、Megatron-LM TP/PP 切分与通信重叠。
- [AI Infra 与集群网络](/pretraining/ai-infra-networking)：NVLink / InfiniBand / RoCEv2 拓扑对 AllGather 与 AllReduce 的带宽影响。
- [训练底层原理](/advanced/training-internals)：混合精度 BF16/FP8、loss scaling 与梯度裁剪细节。
- [FlashAttention 深入](/advanced/flash-attention)：为何 online softmax 能彻底消除 $O(s^2)$ 激活矩阵。
- [从 Logits 到损失](/basics/logits-loss)：Cut Cross-Entropy 如何消除大词表 logits 峰值。
- [MoE 训练与专家并行](/pretraining/moe-training)：稀疏模型静态权重与激活路由显存核算。
- [LoRA 与参数高效微调](/finetuning/lora) 与 [训练框架选型](/finetuning/training-frameworks)。

## 六、高频面试追问

**Q1：混合精度 AdamW 训练一个 7B 模型，为什么不能说“只需要 14 GB 显存”？**
14 GB（$2\Phi$）只是 BF16 推理权重。标准训练还需要 BF16 梯度（$2\Phi$，若 FP32 梯度则 $4\Phi$）、FP32 主权重（$4\Phi$）以及 AdamW 的 FP32 一阶/二阶矩（$4\Phi + 4\Phi$），静态状态合计 **$16\Phi \approx 104.3$ GiB**（或 $18\Phi \approx 117.3$ GiB），这还不包含随序列长度增长的激活值、大词表 logits 与 allocator 缓冲。

**Q2：ZeRO-1、ZeRO-2、ZeRO-3 的显存与通信量分别是多少？**
设 DP 卡数为 $N_d$、总参数 $\Phi$、单卡静态 $16\Phi$：ZeRO-1 仅切优化器，每卡 $4\Phi + 12\Phi/N_d$，通信 $2\Phi$；ZeRO-2 再切梯度，每卡 $2\Phi + 14\Phi/N_d$，通信 $2\Phi$；ZeRO-3 再切权重，每卡 $16\Phi/N_d$，但反向需重新 AllGather 权重，通信增至 $3\Phi$。

**Q3：ZeRO-3 和 Tensor Parallel（TP）的本质区别是什么？**
ZeRO-3 属于数据并行维度的状态分片，计算某层前把完整权重 AllGather 到本地，各卡独立处理不同数据样本，**不减少单卡激活量**；TP 属于层内模型并行，把单层权重矩阵按行/列切到多卡共同算同一批样本，**同时切分单层权重与激活**，但每层引入高频 AllReduce，必须留在机内 NVLink 域内。

**Q4：FSDP2 中 `reshard_after_forward=True` 与 `False` 有什么区别？**
`True` 等价于 ZeRO-3：前向算完一层立刻释放非本地参数分片，反向再重新 AllGather，显存最省但通信为 $3\Phi$；`False` 等价于 ZeRO-2：前向保留聚合后的参数直至反向结束再释放，多占约 $2\Phi(1 - 1/N_d)$ 显存，但省掉反向 AllGather（通信降回 $2\Phi$），适合跨节点带宽偏紧且静态显存尚有余量的场景。

**Q5：训练发生 OOM，标准排查顺序是什么？**
第一步抓 `torch.cuda.memory_snapshot()` 并对比 `allocated` 与 `reserved`：若 `reserved - allocated` 很大，先治碎片（`expandable_segments:True` + 定长 packing）。第二步判断峰值来源：缩小 `seq_len` / `micro_batch` 若显著缓解，则是激活或 logits 主导，上 FlashAttention、Selective Checkpointing、Cut CE 或 SP/CP；若 `seq=512, mb=1` 仍 OOM，则是静态状态主导，上 ZeRO-3/FSDP2、TP、8-bit 优化器或 PEFT。

**Q6：Activation Checkpointing 能省优化器显存吗？代价是什么？**
不能，它只减少**动态激活显存**，对权重、梯度和优化器状态零影响。全量重计算每层只存输入（$2sbh$ bytes），代价是反向前额外重算一次前向，总训练 FLOPs 约增 $33$%（因为前向约占 1 份、反向约占 2 份）；生产中优先用选择性重计算以 $< 10$% 算力代价换取主要显存收益。

**Q7：为什么 `nvidia-smi` 利用率长期 99%，多卡扩展效率却只有 60%？**
`nvidia-smi` 统计的是“采样窗口内是否有任意 GPU kernel 在运行”，而 NCCL 集合通信等待本身也是运行在 SM 上的 kernel，会被误报为忙碌。正确做法是用 PyTorch Profiler / Nsight Systems 分离 GEMM/Attention 纯计算时间、通信暴露时间、数据加载等待与气泡，并用 MFU 和 $E = T_N / (N T_1)$ 评估真实效率。
