---
title: "分布式训练与 5D 并行编排"
stageId: l4-mastery
trackRole: deep-dive
order: 122
difficulty: 精通
readingTime: 22 分钟
updated: "2026-12"
prerequisites:
  - text: 分布式训练显存推导与预算
    link: /basics/distributed-training-memory
  - text: AI 训练集群与网络通信
    link: /pretraining/ai-infra-networking
  - text: L4 推理优化与容量规划
    link: /learn/l4-mastery/05-inference-and-capacity
outcomes:
  - 掌握 DP/FSDP2、TP、SP、PP、CP、EP 的通信原语、带宽域映射与 DeviceMesh 编排
  - 理解 FSDP2 fully_shard、DualPipe 双向调度与 TorchAO FP8 动态缩放的通信重叠机制
  - 能够使用 PyTorch Join 与 StatefulDataLoader 定位并规避不均匀输入死锁与断点续训漂移
---

# 分布式训练与 5D 并行编排

> 单卡显存的精确字节推导（权重 / 梯度 / AdamW 状态 `2Ψ + 2Ψ + 12Ψ` 与激活值公式）请阅读姊妹篇 [分布式训练显存推导与预算](/basics/distributed-training-memory)。本文聚焦**集群与并行编排视角**：拆解 5D 并行（DP/FSDP2、TP/SP、PP、CP、EP）的通信原语、计算通信重叠、FP8 动态缩放同步以及万卡级容错工程细节。

## 一、问题定义与 2025-2026 现状校准

以 70B 参数稠密模型为例，BF16 参数与梯度叠加 FP32 AdamW 优化器主副本仅静态状态即需约 `1120 GB`（`70B x 16 B`），叠加长序列激活值远超单张 80 GB H100/H800 显存上限。分布式训练的核心目标是在**显存可行**的前提下，把跨节点低带宽通信隐藏进 GPU Tensor Core 计算流中，最大化 MFU（Model FLOPs Utilization）。

先用一张速览表锚定单卡显存四要素（完整推导见 [分布式训练显存推导与预算](/basics/distributed-training-memory)）：

| 显存组成部分 | 混合精度典型布局 | 静态量级（参数量 $\Psi$） | 主要压缩 / 切分手段 |
| --- | --- | ---: | --- |
| 模型参数（Weights） | BF16 / FP8 计算副本 | $2\Psi$（FP8 为 $1\Psi$） | TP / PP / FSDP2（ZeRO-3） |
| 梯度（Gradients） | BF16 或 FP32 归约缓冲 | $2\Psi$（或 $4\Psi$） | ZeRO-2 / FSDP2 / PP |
| 优化器状态（Optimizer） | FP32 主权重 + Adam $m, v$ | $12\Psi$ | ZeRO-1 / FSDP2 / 8-bit Adam |
| 激活值（Activations） | 前向中间张量 | 随 $B \cdot S \cdot L \cdot h$ 增长 | 选择性重计算 / SP / CP |

2025-2026 年大规模训练框架完成了三项关键代际切换：

1. **FSDP2（`fully_shard`）取代 FSDP1**：FSDP2 基于 PyTorch `DTensor` 按单个参数张量切分，淘汰了 FSDP1 的 `FlatParameter` 拼接方案。它天然支持与 TP、CP 组合成多维 `DeviceMesh`，简化了异步 checkpoint 切分与混合精度控制，并降低了显存碎片。
2. **从 3D 并行演进为 5D/6D 组合**：32K 到 128K 长上下文迫使引入 **CP（Context Parallelism，Ring Attention / Ulysses）**；稀疏 MoE 架构普及使 **EP（Expert Parallelism）** 成为必选项（详见 [MoE 训练与专家并行](/pretraining/moe-training)）；流水线并行从 1F1B 演进到 **ZeroBubble** 与 **DualPipe** 双向重叠调度。
3. **FP8 混合精度进入主线**：H100/B200 及国产新一代加速卡已广泛支持 FP8 训练。BF16 因 8 位指数与 FP32 一致、无需 FP16 的 Loss Scaling 仍是稳健基线；FP8 通过 `E4M3` / `E5M2` 配合细粒度分块缩放（或 TorchAO 动态缩放）进一步把 GEMM 算力翻倍并压缩激活与通信字节。

## 二、核心机制、架构与选型对比

### 2.1 多维并行策略全景对比

设计并行拓扑的第一原则是**把最高频、最大字节的通信压进最高带宽的物理互联域**（NVLink 机内 450-900 GB/s 单向，InfiniBand/RoCE 机间通常为 50 GB/s 每卡）。

| 并行维度 | 切分对象 | 核心通信原语 | 典型通信频次 | 推荐物理带宽域 | 常见并行度 | 主要额外代价 |
| --- | --- | --- | --- | --- | ---: | --- |
| **DP（DDP）** | Batch 数据样本 | AllReduce | 每步 1 次 | 机间 IB / RoCE | 8 - 1024 | 无显存切分（完整副本） |
| **ZeRO-1 / 2** | 优化器 / +梯度 | ReduceScatter + AllGather | 每步 1 次 | 机间 IB / RoCE | 8 - 256 | 通信量与 DDP 同级（约 $2\Psi$） |
| **ZeRO-3 / FSDP2** | 参数 + 梯度 + 优化器 | AllGather + ReduceScatter | 每层前反向 | HSDP 机内分片 / 机间复制 | 8 - 64 | 通信量增至约 $3\Psi$ |
| **TP（Megatron）** | 层内大矩阵（列切/行切） | AllReduce（含 SP 为 AG+RS） | 每层前反向各 2 次 | 机内 NVLink | 2 - 8 | 跨机延迟敏感，MFU 易骤降 |
| **SP（Sequence）** | LayerNorm/Dropout 序列维 | AllGather + ReduceScatter | 与 TP 融合替换 | 机内 NVLink | 同 TP（2 - 8） | 零额外通信量，显著省激活 |
| **PP（1F1B / DualPipe）** | 模型层（Stage） | P2P Send / Recv | 跨 Stage 边界 | 机间 IB / RoCE | 2 - 16 | 流水线气泡与首尾层显存偏斜 |
| **CP（Ring / Ulysses）** | 长序列 Attention | P2P 环传 / AllToAll | 每层 Attention | 机内 NVLink 或高带宽 IB | 2 - 16 | 因果掩码需 Zig-Zag 负载均衡 |
| **EP（MoE）** | 稀疏路由专家 | AllToAll（Dispatch/Combine） | 每 MoE 层 2 次 | NVLink + 高带宽 IB | 8 - 64 | 路由偏斜引发木桶效应 |

### 2.2 DeviceMesh 拓扑映射（1024 卡 H100/H800 示例）

在 128 节点（每节点 8 卡，共 1024 卡）上训练长序列 70B 稠密模型，典型 `DeviceMesh` 顺序从外到内为 `[pp, dp_replicate, dp_shard, cp, tp]`，确保最内层连续 rank 位于同一 NVLink 域：

```text
Cluster (1024 GPUs = 128 nodes x 8 GPUs)
├── pp = 8            (跨机 P2P, 相邻 stage 走 IB 交换机最短跳数)
│   ├── dp_replicate = 4  (HSDP 跨 POD 梯度 AllReduce, 降低 FSDP AllGather 域)
│   │   ├── dp_shard = 2  (FSDP2 参数/梯度/优化器分片域)
│   │   │   ├── cp = 2    (Ring Attention 长序列上下文切分, 如 128K -> 64K/rank)
│   │   │   └── tp = 8    (严格限制在单机 8 卡 NVLink 内部, 叠加 SP)
```

对于超大规模 64K 以上序列，**CP 两种主流实现**取舍明确：
- **Ring Attention**：按序列分块后环形异步 P2P 传递 KV 块，通信量与头数无关；为避免因果掩码导致前半段 rank 计算量远小于后半段，生产中必配 **Zig-Zag 分片**（每卡同时持有首尾对称块）。
- **DeepSpeed Ulysses**：用 AllToAll 将切分维度从序列维临时转换为注意力头维，单步通信延迟低且兼容任意 FlashAttention 内核；但并行度受限于 KV 头数（GQA 若只有 8 个 KV head，则 Ulysses 上限为 8，超出需与 Ring 混合为 **USP**）。

### 2.3 ZeRO 分阶段与 FSDP2 / HSDP 对比

ZeRO（Zero Redundancy Optimizer）与 PyTorch FSDP2 的本质是**带分片的数据并行**：不改写单层矩阵算子逻辑，只在计算边界按需拉取参数、释放分片。

| 方案 | 分片内容 | 相对 DDP 静态显存缩减（$N_d$ 卡） | 单步通信字节（每卡 BF16） | 典型适用场景 |
| --- | --- | ---: | ---: | --- |
| DDP | 无 | $1\times$ | $2\Psi \cdot 2\text{B} = 4\Psi$ | 小模型（单卡可放） |
| ZeRO-1 | 优化器状态 $12\Psi$ | 最高约 $4\times$ | $4\Psi$ | 中等模型叠加 TP/PP |
| ZeRO-2 | 优化器 + 梯度 $14\Psi$ | 最高约 $8\times$ | $4\Psi$ | 显存略紧的中小规模训练 |
| ZeRO-3 / FSDP2 | 优化器 + 梯度 + 参数 $16\Psi$ | 接近 $N_d\times$ | $6\Psi$（重算时 $8\Psi$） | 7B-70B 弹性扩展、无需改写模型 |
| HSDP（混合分片） | 机内分片 + 机间复制 | 接近 $N_{shard}\times$ | 机内 $6\Psi$ + 机间 $4\Psi$ | 百卡以上替代全局 FSDP3 |

### 2.4 流水线调度与气泡率对比

设流水线阶段数为 $p$，每个全局 batch 切分的 micro-batch 数为 $m$，虚拟阶段数（交错切分）为 $v$：

| 调度策略 | 理论气泡占比近似公式 | 峰值激活显存（相对 GPipe） | 额外权重显存 | 工程复杂度 |
| --- | --- | ---: | ---: | --- |
| GPipe | $(p - 1) / (m + p - 1)$ | $1.0\times$（缓存全部 $m$ 份） | $1.0\times$ | 低 |
| 1F1B（Steady-State） | $(p - 1) / (m + p - 1)$ | 约 $p / m\times$ | $1.0\times$ | 中 |
| Interleaved 1F1B | $(p - 1) / (v \cdot m + p - 1)$ | 略高于 1F1B | $1.0\times$ | 中高（P2P 通信增 $v$ 倍） |
| ZeroBubble（ZB-H1/V） | 趋近 $0$（拆分 $B_x$ 与 $B_w$） | 约 $1.0\times$ 1F1B | $1.0\times$ | 高（需改写 autograd） |
| DualPipe（双向重叠） | 约 $(p/2 - 1) / (m + p/2 - 1)$ | 略增（双向 micro-batch） | $2.0\times$（双端对称副本） | 高（专为 MoE AllToAll 重叠） |

### 2.5 混合精度与 TorchAO FP8 动态缩放同步

- **FP16**：5 位指数、动态范围有限（最小正规数约 $6.1 \times 10^{-5}$），必须配合动态 Loss Scaling 防止梯度下溢。
- **BF16**：8 位指数（与 FP32 相同）、7 位尾数，几乎不发生梯度溢出，是 2026 年默认基准精度。
- **TorchAO FP8（`float8_dynamic` vs `float8_delayed`）**：在分布式训练中若启用 **delayed scaling** 或 **per-tensor dynamic scaling**，各 DP/TP rank 需对张量 `amax`（绝对值最大值）做 **AllReduce(MAX)** 以保持跨卡缩放因子一致。若未把多层的 `amax` 合并为单次异步 `all_reduce`，每层小消息同步会显著抬高 NCCL launch 延迟；因此 2026 年主流实践优先采用 **per-row / fine-grained blockwise（无跨卡 amax 通信）** 或将 `torchao` 的 `sync_float8_amax_and_scale_history` 合并至步末执行。

## 三、可运行代码 / 配置样例与量化算例

### 3.1 FSDP2 + TP + TorchAO FP8 + Join + StatefulDataLoader 编排样例

以下 PyTorch 2.6+ 风格脚本展示生产训练循环中的四项核心组件：**多维 `DeviceMesh` 与 `fully_shard`、FP8 缩放转换、`Join` 处理不均匀 rank 输入、以及 `StatefulDataLoader` 断点可复现**。

```python
import os
import torch
import torch.nn as nn
import torch.distributed as dist
from torch.distributed.device_mesh import init_device_mesh
from torch.distributed.fsdp import fully_shard, MixedPrecisionPolicy
from torch.distributed.algorithms.join import Join
from torch.utils.data import IterableDataset


class UnevenShardDataset(IterableDataset):
    """模拟流式分片长度不均: rank 0 多 2 个 batch, 其余 rank 提前耗尽."""

    def __init__(self, rank: int, base_steps: int = 8, seq_len: int = 128, dim: int = 512):
        self.rank = rank
        self.total = base_steps + (2 if rank == 0 else 0)
        self.seq_len = seq_len
        self.dim = dim
        self.cursor = 0

    def state_dict(self) -> dict:
        return {"cursor": self.cursor}

    def load_state_dict(self, state: dict) -> None:
        self.cursor = state["cursor"]

    def __iter__(self):
        while self.cursor < self.total:
            gen = torch.Generator().manual_seed(self.rank * 10000 + self.cursor)
            x = torch.randn(4, self.seq_len, self.dim, generator=gen)
            y = torch.randn(4, self.seq_len, self.dim, generator=gen)
            self.cursor += 1
            yield x, y


class ToyBlock(nn.Module):
    def __init__(self, dim: int = 512):
        super().__init__()
        self.norm = nn.RMSNorm(dim)
        self.w1 = nn.Linear(dim, dim * 4, bias=False)
        self.w2 = nn.Linear(dim * 4, dim, bias=False)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return x + self.w2(torch.nn.functional.silu(self.w1(self.norm(x))))


def build_parallel_model(dp_mesh, use_fp8: bool = False) -> nn.Module:
    model = nn.Sequential(*[ToyBlock(512) for _ in range(4)]).cuda()

    if use_fp8:
        # 可选: TorchAO FP8 动态/行级缩放, 避免每层同步 per-tensor amax 带来的小包开销
        from torchao.float8 import Float8LinearConfig, convert_to_float8_training

        cfg = Float8LinearConfig.from_recipe_name("rowwise")
        convert_to_float8_training(model, config=cfg)

    mp_policy = MixedPrecisionPolicy(
        param_dtype=torch.bfloat16,
        reduce_dtype=torch.float32,  # 梯度归约保留 FP32 提升大 batch 数值稳定性
    )
    for block in model:
        fully_shard(block, mesh=dp_mesh, mp_policy=mp_policy)
    fully_shard(model, mesh=dp_mesh, mp_policy=mp_policy)

    # 显式配置前向 AllGather 预取, 将通信与当前层 GEMM 重叠
    blocks = list(model.children())
    for i in range(len(blocks) - 1):
        blocks[i].set_modules_to_forward_prefetch([blocks[i + 1]])
    return model


def train_loop(resume_ckpt: str | None = None):
    dist.init_process_group(backend="nccl")
    local_rank = int(os.environ.get("LOCAL_RANK", 0))
    torch.cuda.set_device(local_rank)
    world_size = dist.get_world_size()

    # 示例: 2D HSDP/DP 网格 (dp_replicate=1, dp_shard=world_size)
    mesh = init_device_mesh("cuda", (1, world_size), mesh_dim_names=("dp_rep", "dp_shard"))
    model = build_parallel_model(mesh, use_fp8=False)
    optimizer = torch.optim.AdamW(model.parameters(), lr=3e-4, weight_decay=0.1)

    dataset = UnevenShardDataset(rank=dist.get_rank())
    # 生产推荐使用 torchdata.stateful_dataloader.StatefulDataLoader 保存精确 worker 游标
    try:
        from torchdata.stateful_dataloader import StatefulDataLoader
        loader = StatefulDataLoader(dataset, batch_size=None, num_workers=0)
    except ImportError:
        loader = torch.utils.data.DataLoader(dataset, batch_size=None, num_workers=0)

    if resume_ckpt and os.path.exists(resume_ckpt):
        state = torch.load(resume_ckpt, map_location="cpu", weights_only=True)
        if hasattr(loader, "load_state_dict"):
            loader.load_state_dict(state["loader"])

    # Join 上下文保证提前耗尽数据的 rank 发送影子集合通信, 防止 NCCL 卡死
    with Join([model], divide_by_initial_world_size=False):
        for step, (x, y) in enumerate(loader):
            x, y = x.cuda(non_blocking=True), y.cuda(non_blocking=True)
            loss = nn.functional.mse_loss(model(x), y)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
            optimizer.step()
            optimizer.zero_grad(set_to_none=True)

    dist.destroy_process_group()
```

### 3.2 量化算例：70B 模型 256 卡并行通信与气泡账本

假设在 32 节点 x 8 卡 H100（单卡 NVLink 双向 900 GB/s，单向有效约 380 GB/s；单卡 IB 单向有效约 45 GB/s）上训练 Llama-3 70B 风格模型（$L=80, h=8192, \Psi \approx 70\text{B}$），全局 batch 为 4M tokens（$S=8192$，共 512 条序列），配置 `TP=8, PP=4, DP(FSDP2)=8`（单 micro-batch 含 1 条序列，则每 DP 组 $m = 512 / 8 = 64$）：

| 通信 / 损耗项 | 计算公式 | 单步数值 | 占单步计算时间估算 | 关键结论 |
| --- | --- | ---: | ---: | --- |
| 单卡计算量（不含重算） | $6 \cdot \Psi \cdot D_{step} / 256$ | $6.56 \times 10^{15}\text{ FLOPs}$ | 约 `13.2 s`（按 50% 峰效 495 TFLOPS） | 基准计算预算 |
| PP 1F1B 气泡率 | $(p-1)/(m+p-1) = 3/67$ | `4.48%` | 约 `0.59 s` | $m \ge 4p$ 后气泡可控 |
| 单层 TP+SP 通信量 | 每卡 $4 \cdot B_m S h \cdot 2\text{B}$（前反向） | `512 MB/层` | `1.35 ms/层`（NVLink 380 GB/s） | 20 层/stage 共约 `1.7 s`（多可重叠） |
| PP P2P 边界激活传输 | $B_m S h \cdot 2\text{B} / \text{TP}$ | `16 MB/次` | `0.36 ms/次`（IB 45 GB/s） | 几乎完全被 1F1B 隐藏 |
| FSDP2 梯度 ReduceScatter | 每 stage 参数 $\Psi/(p \cdot \text{TP}) \approx 2.19\text{B}$ | `4.38 GB/卡`（BF16） | `0.10 s`（IB 45 GB/s） | 与反向计算高度重叠 |

*口径说明：以上为基于硬件有效带宽的理论估算账本，未计入 NCCL 软件启动抖动与激活重计算开销；若将 `TP=8` 错误跨节点部署到 IB（45 GB/s），单步 TP 通信时间会暴涨约 $8.4\times$，直接拖垮 MFU。*

## 四、生产踩坑与线上排障清单

| 线上现象（Symptom） | 常见根因（Root Cause） | 关键观测指标（Telemetry） | 最小修复方案（Minimal Fix） |
| --- | --- | --- | --- |
| 训练运行至 epoch 末尾随机卡死，触发 `Watchdog caught collective operation timeout` | 各 DP rank 数据分片条数不一致，提前结束的 rank 退出循环未参与 AllReduce | NCCL flight recorder 停留在 `AllReduce`；部分 rank 已离开 step | 用 `torch.distributed.algorithms.join.Join` 包裹训练循环，或在 sampler 端 `drop_last=True` 对齐步数 |
| 开启 FSDP2 后 MFU 从 48% 跌至 26%，Nsight 显示大量通信空洞 | 未开启前向/反向 prefetch，或每个小算子（而非 Transformer Block）套用 `fully_shard` | GPU SM 利用率呈锯齿状；NCCL AllGather 与 GEMM 串行 | 按 Transformer Block 粒度 `fully_shard`，显式设置 `set_modules_to_forward_prefetch` 与 `reshard_after_forward` |
| PP 训练时 Stage 0 或最后 Stage 率先 OOM，中间卡显存余量 30%+ | 词表 Embedding（Stage 0）与 LM Head + CrossEntropy（末 Stage）显存远重于普通层 | 各 stage `max_memory_allocated` 偏斜 > 20% | 首尾 stage 少分配 1-2 个 Transformer 层；或使用 chunked cross-entropy 避免物化全词表 logits |
| 从断点恢复训练（resume）后 loss 突然跳升或周期性抖动 | 普通 `DataLoader` 重启后从头读数据导致重复过拟合，或未恢复 RNG / grad scaler 状态 | resume 后 50 步内 loss 异常下降随后反弹；grad norm 飙升 | 切换 `StatefulDataLoader` 持久化 worker 游标，同步保存 `torch/cuda/numpy` RNG 与优化器分片状态 |
| 开启 TorchAO FP8 `delayed scaling` 后吞吐反降于 BF16 | 每层同步 per-tensor `amax` 发起大量小字节 `all_reduce`，且小矩阵受量化 kernel 启动拖累 | step 中 CUDA kernel launch 间隙变长；AllReduce 次数激增 | 过滤小尺寸 linear 层（仅转换 `M,K,N >= 512`），改用 `rowwise` 缩放或合并步末 `amax` 同步 |
| 长序列开启 Ring Attention（CP=8）后前半段卡算力闲置 | 因果掩码下序列首块几乎无历史 KV 可算，末块计算量满载 | 各 CP rank kernel 耗时差达 4-7 倍 | 启用 Zig-Zag 对称序列分片，使每卡总 FLOPs 严格相等 |
| 千卡集群周期性出现单步耗时突刺（P99 = 3x P50） | 单台慢节点（PCIe 降速至 Gen3、IB 端口误码重传、GPU 过热降频或 CPU GC 抖动） | `step_time_p99 / p50`、IB `symbol_error` / `port_xmit_wait`、GPU 时钟频率 | 用 `all_gather` 采集每卡独立前反向耗时定位 straggler，隔离异常节点并开启 ECC/PCIe 巡检 |
| 梯度归约设为 BF16 后大 batch 训练后期 loss 停滞或发散 | 跨 256+ rank 累加微小梯度时 BF16 7 位尾数发生舍入截断（underflow） | 参数更新比 `\|\|dW\|\| / \|\|W\|\|` 异常偏小或骤降 | `MixedPrecisionPolicy` 中保持 `reduce_dtype=torch.float32`，仅前反向计算用 BF16/FP8 |

::: details 进阶深挖：DualPipe 双向调度、ZeroBubble 拆分与 FP8 细粒度缩放
1. **ZeroBubble 的算子拆分逻辑**：标准反向传播 `B` 实际由两部分组成——对输入激活求导 `B_x`（必须立刻发给上游 stage，位于关键路径上）和对权重求导 `B_w`（只依赖本层缓存激活，不阻塞上游 stage）。ZeroBubble 将 `B_w` 延迟调度去填补原本空闲的流水线气泡，配合优化器步后延迟同步，在理论上可将气泡压至接近 `0`。
2. **DualPipe 如何同时解决 PP 气泡与 MoE AllToAll**：DeepSeek-V3 将两股独立的 micro-batch 流分别从 Stage 0 与 Stage `p-1` 相对注入，并在稳态阶段把一个 micro-batch 的前向（Attention / Dispatch / MLP / Combine）与另一个 micro-batch 的反向交错排布。这样 AllToAll 跨机通信与 Attention/MLP 的 Tensor Core 计算在同一时间窗口并行执行，代价是每张卡需保存对称两端的权重副本（权重显存约 2 倍，但在多机大 EP 下被专家分片摊薄）。
3. **FP8 细粒度缩放为何优于 per-tensor delayed scaling**：Transformer 激活值常出现通道级离群点（outliers），单个异常值会拉大整张 tensor 的 `amax`，导致其余 99% 正常值被量化到接近 0。采用 `1x128` 激活 tile 缩放与 `128x128` 权重 block 缩放后，离群点影响被隔离在 128 个元素内，既消除跨卡 `amax` AllReduce，又能避免训练中后期的 loss spike。
:::

## 五、延伸阅读与关联实验

- **姊妹篇（显存公式完整推导）**：[分布式训练显存推导与预算](/basics/distributed-training-memory)
- **集群网络与集合通信底层**：[AI 训练集群与网络通信](/pretraining/ai-infra-networking)
- **MoE 专家并行与 AllToAll 深入**：[MoE 训练与专家并行](/pretraining/moe-training)
- **端到端训练全流程与算力账本**：[大模型训练全流程（从 0 到 1）](/pretraining/llm-training-pipeline)
- **底层训练稳定性与混合精度细节**：[训练深入与稳定性工程](/advanced/training-internals)
- **注意力算子与长上下文优化**：[FlashAttention 原理与实现](/advanced/flash-attention) | [长上下文专题](/basics/long-context)
- **关联主干课程与硬件参考**：[GPU 硬件架构与算力指标](/inference/gpu-hardware) | [L4 推理优化与容量规划](/learn/l4-mastery/05-inference-and-capacity)

## 六、高频面试追问

**Q1：DP、TP、PP、CP、EP 的选型优先级和物理拓扑摆放原则是什么？**
单卡能放就只用 DP/FSDP2（通信最简单）。放不下时，先在**机内 NVLink 域**启用 TP + SP（通常 `TP <= 8`）切分单层大矩阵；若层数仍放不下，在**机间 IB 域**加 PP（P2P 通信量小且易隐藏）；遇到 32K+ 长序列激活爆炸时再叠 CP（Ring Attention 或 Ulysses）；MoE 架构则用 EP 切分专家并尽量把 AllToAll 限域在 NVLink 或少量节点内。核心原则是通信强度 `TP > EP > CP > FSDP3 > PP > DP`，带宽越高的互联承载越重的通信。

**Q2：FSDP2（`fully_shard`）相比 FSDP1 和 DeepSpeed ZeRO-3 改进了什么？与 TP 的本质区别是什么？**
FSDP1 将模块内所有参数拍平拼接为 `FlatParameter`，与 TP/DTensor 组合困难且易造成 checkpoint 重分片复杂与显存碎片。FSDP2 改为基于 `DTensor` 的**逐参数分片（dim-0）**，可直接组合 `DeviceMesh` 实现 2D/3D 并行、原生免通信元数据管理与更灵活的异步预取。FSDP/ZeRO-3 与 TP 的本质区别在于：**TP 改变算子计算方式**（层内切矩阵并行算），**ZeRO-3/FSDP 只切分参数存储**（算子边界临时 AllGather 聚合完整权重再计算），二者正交可叠加。

**Q3：分布式训练中为什么会出现“部分 rank 跑完数据后整个作业 NCCL 超时卡死”？怎么修？**
因为 DDP/FSDP 的反向传播依赖**同步集合通信**（AllReduce / ReduceScatter）。若流式数据集分片不均或动态过滤导致 rank 1 比 rank 0 少 1 个 batch，rank 1 退出训练循环后不再发起通信，rank 0 会无限等待直至 NCCL watchdog 超时。工程上可用 PyTorch 的 `Join` 上下文管理器让提前结束的 rank 自动发出影子（shadow）集合通信参与同步，或在数据加载器侧做全局步数对齐（`drop_last=True` 或 padded dummy batch + 零 loss mask）。

**Q4：断点续训（checkpoint resume）只保存模型和优化器权重够不够？`StatefulDataLoader` 解决什么问题？**
不够。仅恢复权重和优化器会导致数据加载器从 epoch 起点重新遍历，造成同一批样本重复训练（引发过拟合与 loss 阶跃波动），同时多进程 prefetch worker 内部缓冲与随机种子状态也会丢失。`StatefulDataLoader` 将每个 worker 的精确读取游标和采样状态纳入 `state_dict`，配合 `torch/cuda` RNG 状态与分布式异步 checkpoint，才能保证故障重启后的**数据不重不漏与曲线平滑衔接**。

**Q5：为什么开启 FP8 动态缩放时可能引入额外通信开销？生产中如何规避？**
如果采用 per-tensor delayed scaling 或全局 dynamic scaling，为保证各卡对同一权重/激活使用一致的量化比例，需要跨 DP/TP 组对 `amax` 执行 `AllReduce(MAX)`。虽然单次 payload 只有几字节，但每层触发会导致严重的延迟与同步气泡。规避手段有三：一是改用 TorchAO `rowwise` 或 DeepSeek-V3 式 `1x128 / 128x128` 细粒度本地缩放（无需跨卡同步 `amax`）；二是将多层 `amax` 打包在 step 末尾单次异步规约；三是跳过尺寸过小的 linear 层。

**Q6：梯度检查点（Activation Checkpointing）省了什么显存，为什么现代训练更推崇“选择性重计算”？**
它省的是前向保存的**激活值显存**，全量重计算会多付出约 33% 的额外前向 FLOPs（总算力从 $6ND$ 升至约 $8ND$）。现代训练（如 Megatron-LM）采用**选择性重计算**：只丢弃“显存占比大但重算极快”的算子输出（如 Attention softmax、Dropout、LayerNorm、SiLU），保留计算密集的线性层 GEMM 输出。通常能以不到 10% 的算力代价节省 60%-70% 的激活显存。

**Q7：Ring Attention 与 DeepSpeed Ulysses 这两种 Context Parallelism 如何取舍？**
Ring Attention 沿序列分块环形传递 KV，不依赖注意力头数、可扩展至极高 CP 度，但需配 Zig-Zag 切分解决因果掩码负载不均且存在多轮 P2P 延迟；Ulysses 通过两次 AllToAll 把切分维转到 head 维，通信轮次少、与任意单卡 FlashAttention 无缝兼容，但并行度不能超过 GQA 的 KV 头数。超长上下文（如 256K-1M）通常用 **USP（Unified Sequence Parallelism）** 混合编排：机内 NVLink 走 Ulysses，机间 IB 走 Ring Attention。
