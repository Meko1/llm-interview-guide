---
title: "GPU 与硬件基础：显存、带宽、Roofline 模型与多卡互联"
stageId: l4-mastery
trackRole: deep-dive
order: 191
difficulty: 基础
readingTime: 24 分钟
updated: "2026-12"
prerequisites:
  - text: L4-05 推理优化与容量规划
    link: /learn/l4-mastery/05-inference-and-capacity
  - text: 分布式训练显存与通信
    link: /basics/distributed-training-memory
  - text: 推理性能压测与服务化指标
    link: /inference/inference-benchmark
outcomes:
  - 能够用 Roofline 模型与硬件算术强度拐点（Ridge Point）定量判断 Prefill 与 Decode 的性能瓶颈
  - 能够按精度与架构精确估算推理（权重 + KV Cache + 激活）与训练显存占用
  - 能够对比 A100、H100、H200、B200/GB200、L40S 与消费级 GPU 的显存、带宽与原生精度能力
  - 能够区分 PCIe、NVLink/NVSwitch、InfiniBand/RoCE 在 TP / PP / DP / EP 并行中的拓扑约束
---

# GPU 与硬件基础

::: tip 对应主线章节
将硬件参数直接转化为线上实例选型、KV Cache 并发上限与成本预算，请见 **[L4-05 推理优化与容量规划](/learn/l4-mastery/05-inference-and-capacity)** 与 **[推理部署与成本治理高频问答](/interview/inference-cost-qna)**。
:::

> **定位与姊妹页分工**：本页聚焦 **AI 加速器硬件三要素（显存容量 / 算力与带宽 / 互联拓扑）、Roofline 算术强度分析与主流 NVIDIA GPU 选型**。国产算力（昇腾/海光/寒武纪等）见 [国产算力与国产化适配](/inference/domestic-ai-stack)；跨机 RoCE/InfiniBand 网络与拥塞控制见 [AI Infra 网络专题](/pretraining/ai-infra-networking)；训练显存分片推导见 [分布式训练显存](/basics/distributed-training-memory)。

## 一、2025-2026 现状校准：瓶颈重心从“峰值 FLOPS”转向“HBM 带宽与互联”

大模型工程受限于三大硬件资源：**显存容量（装得下）、算力与显存带宽（算得快/读得快）、卡间与机间互联（同步得快）**。2025–2026 年的硬件演进呈现出三个鲜明趋势：

1. **HBM 带宽增速远慢于 Tensor Core 算力增速**：从 A100 到 H100 再到 B200，低精度 Tensor Core 峰值算力跃升超过 10 倍，而 HBM 带宽仅增长约 4 倍（`2.04 -> 3.35 -> 8.0 TB/s`）。这导致 **Memory Wall（内存墙）愈发尖锐**，低 batch Decode 阶段 GPU 算力大量空转。
2. **原生低精度成为新硬件标配**：Hopper（H100/H200）普及原生 **FP8**；Blackwell（B200/GB200）引入第二代 Transformer Engine 原生支持 **NVFP4 / MXFP4**，使显存容量与有效带宽再次翻倍。
3. **机架级 Scale-Up（超大 NVLink 域）崛起**：面对 DeepSeek-V3 等超大 MoE 模型的专家并行（EP）All-to-All 通信，GB200 NVL72 把 **72 颗 GPU** 纳入同一高速 NVLink 域，打破传统“单机 8 卡”的高带宽边界。

## 二、Roofline 模型与算术强度（Arithmetic Intensity）

定义算子或阶段的**算术强度（AI）**为“每搬运 1 Byte 显存数据所执行的浮点运算次数”：

$$\text{AI} = \frac{\text{FLOPs}}{\text{Bytes Transferred}}, \qquad \text{Ridge Point (硬件拐点)} = \frac{\text{Peak FLOPS}}{\text{HBM Bandwidth}}$$

- 当 **$\text{AI} < \text{Ridge Point}$** 时，处于 **Memory-Bound（访存受限）**，实际吞吐 $\approx \text{AI} \times \text{Bandwidth}$；
- 当 **$\text{AI} \ge \text{Ridge Point}$** 时，处于 **Compute-Bound（算力受限）**，实际吞吐逼近 $\text{Peak FLOPS}$。

以 **H100 SXM（BF16 稠密峰值 `989 TFLOPS`，HBM3 带宽 `3.35 TB/s`）** 为例：

$$\text{Ridge Point}_{\text{H100, BF16}} = \frac{989 \times 10^{12}}{3.35 \times 10^{12}} \approx 295 \text{ FLOPs/Byte}$$

对于线性层 $Y = X W$（$X \in \mathbb{R}^{B \times d_{\text{in}}}$，$W \in \mathbb{R}^{d_{\text{in}} \times d_{\text{out}}}$，BF16 每元素 2 Bytes），总计算量 $2 B d_{\text{in}} d_{\text{out}}$，当 $B \ll d$ 时访存主要由读取权重 $2 d_{\text{in}} d_{\text{out}}$ Bytes 主导，因此 **$\text{AI} \approx B$ FLOPs/Byte**：
- **单请求 Decode（$B=1$）**：$\text{AI} \approx 1 \ll 295$，算力利用率不足 $0.4$%，**极度访存受限**。
- **批量 Decode / Prefill**：只有当同批处理 token 数接近 **~250–300** 时，H100 的 BF16 Tensor Core 才真正从访存瓶颈跨入算力瓶颈（FP8 下权重减半、算力翻倍，拐点约 **590 FLOPs/Byte**）。

## 三、主流 GPU 核心规格与选型矩阵

以下为公开常见数据中心 / 消费级 SKU 参考规格（Tensor Core 为**稠密 non-sparse** 口径；稀疏 2:4 理论值为下表 2 倍）：

| GPU 型号 | 架构 | 显存容量 / 类型 | HBM / 显存带宽 | BF16 稠密峰值 | FP8 / FP4 原生 | 机内互联 | 2026 典型定位 |
| --- | --- | ---: | ---: | ---: | --- | --- | --- |
| **B200 (SXM)** | Blackwell | 192 GB HBM3e | ~8.0 TB/s | ~2,250 TFLOPS | FP8 / **FP4** | NVLink 5 (1.8 TB/s) | 旗舰训练与超大 MoE 高吞吐推理 |
| **GB200 NVL72** | Blackwell | 72×192 GB (机架) | 机架级共享 | 机架级 | FP8 / **FP4** | NVSwitch 72 卡域 | 万亿参数推理 / PD 分离大规模部署 |
| **H200 (SXM)** | Hopper | 141 GB HBM3e | 4.8 TB/s | 989 TFLOPS | FP8 | NVLink 4 (900 GB/s) | 长上下文 / 70B FP16 单卡或少卡推理 |
| **H100 (SXM)** | Hopper | 80 GB HBM3 | 3.35 TB/s | 989 TFLOPS | FP8 | NVLink 4 (900 GB/s) | 工业界主力训练与 FP8 推理基准 |
| **A100 (80G SXM)** | Ampere | 80 GB HBM2e | 2.04 TB/s | 312 TFLOPS | 仅 INT8 | NVLink 3 (600 GB/s) | 成熟高性价比训练 / W4A16 推理 |
| **L40S** | Ada | 48 GB GDDR6 | 0.86 TB/s | 362 TFLOPS | FP8 | PCIe Gen4 | 中小模型推理、视觉/多模态与微调 |
| **RTX 4090 / 5090** | Ada / Blackwell | 24 / 32 GB GDDR | 1.01 / 1.79 TB/s | 165 / ~209* | FP8 (/ FP4) | PCIe（无 NVLink） | 本地开发、单卡 QLoRA（注意商用许可） |

> **证据边界提醒**：厂商宣传的“GB200 较 H100 推理提速 30×”是在**特定万亿 MoE（如 GPT-MoE-1.8T）、高并发、FP4 vs FP8 及 72 卡 NVLink 域**下的极限对比，切勿误解为单卡同精度快 30 倍。此外 RTX 消费卡的 FP16/BF16 累积精度（FP16 vs FP32 accumulate）与数据中心卡存在策略差异，压测请以实测为准。

## 四、显存核算与可运行 Roofline 估算脚本

### 4.1 推理 vs 训练显存快速心算

- **推理显存** = `模型权重 + KV Cache + 临时激活与 CUDA Graph / 碎片缓冲`
  - 权重速算：`参数量(B) × 每参数字节数`（FP16/BF16=2，FP8/INT8=1，INT4/FP4≈0.55 含 scale）。
  - KV Cache 速算（单 Token）：$2 \times L \times n_{\text{kv}} \times d_{\text{head}} \times \text{bytes}$。例如 Llama-3-70B（GQA $L=80, n_{\text{kv}}=8, d_{\text{head}}=128$, BF16）：每 Token 仅 `320 KB`，100 条 8K 并发上下文合计约 `244 GiB`（超过权重本身）。
- **全参训练显存（AdamW 混合精度）** = `16–18 Bytes/param（权重+梯度+FP32 主权重/m/v） + 激活显存`。

```python
def decode_roofline_check(
    params_b: float,
    weight_bytes_per_param: float,
    batch_size: int,
    kv_bytes_total_gb: float,
    gpu_tflops: float,
    gpu_bw_tb_s: float,
) -> dict[str, float | str]:
    """估算单步 Decode 的理论时间下限（不计通信与 kernel 调度开销）。"""
    weight_gb = params_b * weight_bytes_per_param  # 十进制 GB 对齐厂商带宽口径
    bytes_read_gb = weight_gb + kv_bytes_total_gb
    flops_t = 2.0 * params_b * 1e-3 * batch_size   # TFLOPs (2 * N * B)

    t_mem_ms = (bytes_read_gb / (gpu_bw_tb_s * 1e3)) * 1e3
    t_comp_ms = (flops_t / gpu_tflops) * 1e3
    bottleneck = "memory-bound" if t_mem_ms >= t_comp_ms else "compute-bound"
    t_step_ms = max(t_mem_ms, t_comp_ms)
    return {
        "bottleneck": bottleneck,
        "ridge_point": round(gpu_tflops / gpu_bw_tb_s, 1),
        "t_mem_ms": round(t_mem_ms, 2),
        "t_comp_ms": round(t_comp_ms, 2),
        "ideal_tpot_ms": round(t_step_ms, 2),
        "ideal_total_tok_s": round(batch_size / (t_step_ms / 1e3), 1),
    }

# 例：单张 H100 SXM (3.35 TB/s, 989 TFLOPS BF16) 跑 8B BF16 模型
print("B=1  :", decode_roofline_check(8.0, 2.0, 1, 0.5, 989, 3.35))
print("B=64 :", decode_roofline_check(8.0, 2.0, 64, 16.0, 989, 3.35))
print("B=512:", decode_roofline_check(8.0, 2.0, 512, 32.0, 989, 3.35))
```

## 五、互联拓扑与并行策略映射

| 互联层级 | 典型双向带宽 | 延迟 | 适配的并行策略 | 常见错配后果 |
| --- | ---: | ---: | --- | --- |
| **PCIe Gen4 / Gen5 ×16** | 64 / 128 GB/s | 微秒级 | 单卡独立部署、PP、小规模 DP | 在无 NVLink 机器硬开 TP=8，AllReduce 拖垮延迟 |
| **NVLink 4 / 5 + NVSwitch** | 900 / 1,800 GB/s | 亚微秒 | **TP（张量并行）、SP、机内 EP** | 最稀缺的高带宽域，优先分配给每层同步 2 次的 TP |
| **InfiniBand NDR / RoCEv2 (400G/800G)** | 100–200 GB/s/NIC | 数微秒 | **跨机 DP/FSDP、PP、CP、跨机 EP** | 跨机开 TP 延迟暴涨 5–10× |
| **普通 10G/25G 以太网** | 2.5–6.25 GB/s | 数十微秒 | 仅 API 流量 / 存储拉取 | 严禁用于分布式大模型训练 |

## 六、常见硬件选型踩坑与排障表

| 踩坑现象 | 根因诊断 | 修复与选型建议 |
| --- | --- | --- |
| **买了高算力低带宽卡（如 L40S），单用户生成很慢** | GDDR6 带宽仅 `0.86 TB/s`，远低于 H100 `3.35 TB/s`，单流 Decode 吃满带宽 | 改用 W4A16/FP8 量化减半权重读取量，或用于高吞吐中小模型/视觉场景 |
| **70B 模型 FP16 塞进 2×80G A100 后一上并发就 OOM** | 权重已占 `~140 GB`（每卡 70 GB），留给 KV Cache 与激活的空间不足 10 GB | 升级 4×80G、切 **2×H200 (141G)**，或改用 **AWQ W4A16 / FP8** 释放 KV 池 |
| **PCIe 机器上 4 卡开 TP=4 比单卡还慢** | 缺少 NVLink，Transformer 每层 2 次 `AllReduce` 挤爆 PCIe 交换芯片 | 改用 **多副本 DP 负载均衡**（若单卡装得下），或换 **PP（流水线并行）** |
| **只按 `1 GB = 10^9 B` 算容量，实际 `nvidia-smi` 显示超限** | 混淆十进制 GB 与二进制 GiB（`80 GB ≈ 74.5 GiB`），且忽略 CUDA 上下文（~1–2 GiB） | 容量规划统一按 GiB 计算，并预留 **15%–20%** 显存安全余量 |
| **MoE 模型显存按“激活参数”估算导致直接装不下** | MoE 虽每 token 只激活少量参数（如 37B），但**全部专家权重（如 671B）必须常驻显存** | 容量按**总参数量**算，单步计算量与带宽读取按**激活参数（低 batch）**算 |

## 七、延伸阅读

- [推理性能压测与服务化指标](/inference/inference-benchmark)：TTFT、TPOT、Goodput 与泊松压测
- [量化实战深入](/inference/quantization)：用 W4A16 / FP8 / NVFP4 突破内存墙
- [国产算力与国产化适配](/inference/domestic-ai-stack)：昇腾 910B/910C、海光 DCU 与软件栈映射
- [AI Infra 网络专题](/pretraining/ai-infra-networking)：RDMA、RoCEv2 与 InfiniBand 集群组网

## 八、高频面试追问

**Q1：为什么同样 80GB 显存，H100 跑 70B 推理的吞吐远高于 A100？**
不只是显存大小，而是三项叠加：1）**HBM 带宽高 1.64×**（`3.35` vs `2.04 TB/s`），直接加快低并发 Decode；2）**BF16 算力高 3.17×**（`989` vs `312 TFLOPS`），大幅缩短长文本 Prefill（TTFT）；3）**原生 FP8 Tensor Core**（`1,979 TFLOPS`），权重体积减半，省出的显存直接变成更多并发 KV Cache 槽位，整体 goodput 提升常达 2.5×–4×。

**Q2：为什么单请求 Decode（batch=1）时，GPU 的 `nvidia-smi` 利用率显示 95%，实际算力却只用了不到 1%？**
`nvidia-smi` 的 `GPU-Util` 指标统计的是**“过去采样窗口内有任意 CUDA kernel 正在执行的驻留时间占比”**，并不是 Tensor Core 的 FLOPs 利用率（MFU）。Decode 阶段 kernel 一直在忙着**等 HBM 把权重搬进寄存器**，所以 GPU 看似 95% 忙碌，Tensor Core 绝大多数周期都在空等数据。

**Q3：为什么 H200 算力峰值和 H100 完全一样，推理吞吐却能大幅领先？**
H200 保留了与 H100 相同的计算芯片，但把显存升级为 **141 GB HBM3e（+76% 容量）与 4.8 TB/s 带宽（+43% 带宽）**。对 Decode 访存受限且受 KV Cache 并发容量卡脖子的 LLM 推理，H200 既直接提速单步读权重，又能容纳数倍并发请求（甚至免去 70B 的跨卡 TP 通信），所以性价比在长上下文推理上显著优于 H100。

**Q4：MoE 模型（例如 671B 总参 / 37B 激活）在 batch=1 和 batch=256 时，单步 Decode 要读多少权重？**
- **`batch=1`**：每个 token 只路由到 Top-K 个专家，每步只需读取约 **37B 激活参数**，延迟像 37B 稠密模型一样快（但显存仍必须装下全部 671B）。
- **`batch=256`**：256 个不同 token 几乎会**命中全部专家**，单步实际要把接近 **671B 权重** 全部从 HBM 读一遍——因此高并发 MoE 推理必须靠多卡 **EP（专家并行）+ 大 NVLink 域**把权重和带宽摊开。

**Q5：为什么说“算力越大、带宽不涨”反而让小 batch 推理更难吃满 GPU？**
因为硬件 Roofline 拐点 $\text{Ridge Point} = \text{FLOPS} / \text{Bandwidth}$ 会不断右移。A100 BF16 拐点约 153 tokens，H100 BF16 约 295 tokens，H100 FP8 约 590 tokens——意味着需要**更大的有效并发 Batch**（或配合投机解码、PD 分离）才能把新卡的 Tensor Core 喂饱。
