---
title: 推理优化、KV Cache 显存账本与 GPU 容量规划
stage: L4 精通
difficulty: 精通
readingTime: 40 分钟
prerequisites:
  - text: L3-03 上下文工程与记忆系统
    link: /learn/l3-advanced/03-context-and-memory
  - text: L4-04 微调与后训练决策
    link: /learn/l4-mastery/04-finetuning-and-adaptation
lab:
  text: Lab 05 模型网关与 Judge 校准
  link: /labs/lab05-production-gateway-eval
outcomes:
  - 能够准确区分 TTFT、TPOT、ITL、Throughput 与 Goodput，并用 Little's Law 与 SLO 反推 GPU 集群容量
  - 能够从 Roofline 算术强度角度解释 Prefill 与 Decode 的硬件瓶颈差异及 PD 分离的适用边界
  - 能够手算任意稠密模型的权重显存与 KV Cache 显存账本，并量化 GQA、MLA 与 FP8 KV 的并发增益
  - 能够针对高并发与长上下文场景调优 vLLM/SGLang 参数、量化验证门禁与线上尾延迟排障
---

# 05 推理优化、KV Cache 显存账本与 GPU 容量规划

> 面向生产的 LLM 推理不是"把模型跑起来看峰值每秒吐多少字"，而是一道**显存容量、HBM 带宽、矩阵算力（TFLOPS）与尾延迟 SLO 四维耦合的运筹学问题**。如果不会手算 **KV Cache** 显存账本与 Roofline 瓶颈，压测前就注定会在并发峰值遭遇 OOM、队列雪崩或吞吐虚高但体验极差的陷阱。

在云端 API 之外，只要进入私有化部署、高并发降本、长上下文 Agent 或 Multi-LoRA Serving，应用架构师都必须掌握推理引擎底层机制与 GPU 容量规划方法论。

## 1. 生产 Serving 核心指标：为什么 Goodput 胜过裸 Throughput

压测报告里最具迷惑性的数字是"单卡最高总吞吐 4,500 tok/s"。当引擎把 Batch Size 堆到 256 冲吞吐峰值时，单个用户可能要干等 9 秒才看到第一个字，随后每秒只蹦出 8 个字，业务网关早就触发超时重试。

| 指标 | 定义 | 主导硬件阶段 | 业务体验含义 | 典型生产 SLO 参考 |
| --- | --- | --- | --- | --- |
| **TTFT** | Time to First Token，请求到达至返回首个输出 Token 的耗时 | **Prefill** + 排队耗时 | 决定用户觉得系统"快不快、卡不卡" | 对话 `< 800 ms`；长文 RAG `< 2.5 s` |
| **TPOT** | Time Per Output Token，首字之后平均每生成 1 个 Token 的耗时 | **Decode**（HBM 带宽） | 流式吐字速度，`1000 / TPOT` 即单流 tok/s | 对话 `< 35 ms`（~28+ tok/s）；底线 `< 60 ms` |
| **ITL** | Inter-Token Latency，相邻两个输出 Token 的真实时间间隔分布 | **Decode** + 抢占/GC 抖动 | 衡量流式输出是否"一顿一顿"，P99 比均值更敏感 | P99 `< 100 ms` |
| **E2E Latency** | 完整响应耗时，$\text{TTFT} + \text{TPOT} \times (N_{\text{out}} - 1)$ | 全链路 | 同步接口或 Agent 工具链单步等待时间 | 按输出预算与总超时反推 |
| **Throughput** | 单位时间整卡或集群输出总 Token 数（tok/s） | 大 Batch 饱和度 | 决定单位 Token 硬件摊销下限，但忽略个体 SLO | 仅用于离线批处理成本估算 |
| **Goodput** | **同时满足 TTFT SLO 与 TPOT/ITL SLO 的有效请求数/秒（req/s）** | 系统真实有效承载力 | **容量规划、选卡与扩缩容的唯一黄金指标** | 峰值 QPS 除以单副本 Goodput 反推卡数 |

> **池化隔离直觉**：在线交互流量（严卡 TTFT / ITL）与离线批处理流量（只要高 Throughput）混跑在同一套推理池时，离线长 Prompt 会持续击穿在线请求的 ITL。**物理拆池或独立优先级队列往往比盲目加卡省 40% 成本**。

## 2. Prefill vs Decode 瓶颈、Roofline 直觉与 PD 分离

Transformer 自回归推理天然分裂为两个物理特性截然相反的计算阶段：

| 对比维度 | Prefill（预填充 / 首字阶段） | Decode（逐 Token 解码阶段） |
| --- | --- | --- |
| **计算形态** | 整段输入（长度 $S$）并行做大矩阵乘（GEMM） | 每步仅前向 1 个新 Token，退化为向量-矩阵乘（GEMV） |
| **算术强度（FLOPs / Byte）** | 极高，迅速打满 Tensor Core | 极低（Batch=1 时每算 1 个 Token 需搬运整份权重 + 历史 KV） |
| **硬件瓶颈** | **Compute-Bound（算力受限）**；Attention 随 $S$ 呈 $O(S^2)$ 增长 | **Memory-Bandwidth-Bound（HBM 带宽受限）**；每步线性读历史 KV |
| **主影响指标** | **TTFT** | **TPOT** / **ITL** |
| **混跑风险** | 突发 32K Prefill 插队打断正在 Decode 的 Batch，导致全员 ITL 毛刺 | KV 显存满载触发抢占（Preemption / Swap），队列雪崩 |

### 2.1 用 Roofline 算术强度算出 Decode 理论极限

以单张 **H100 SXM (80 GiB)** 为例：BF16 峰值算力约 `989 TFLOPS`，FP8 约 `1,979 TFLOPS`，HBM3 带宽约 `3.35 TB/s`。
- **硬件屋脊点（Ridge Point）**：BF16 下 $\frac{989 \times 10^{12}}{3.35 \times 10^{12}} \approx \mathbf{295\text{ FLOPs/Byte}}$。每加载 1 字节权重要做至少 ~295 次浮点运算（近似对应有效并行 Token 数达到 ~295）才能把算力喂饱。
- **单请求 Decode 理论最快 TPOT**：部署 **32B FP8**（权重 ~32 GB），单请求（Batch = 1）每生成 1 个 Token 至少要把 32 GB 权重从 HBM 搬进计算单元一次。忽略 KV 读取与通信，物理极限下限为：
  $$\text{TPOT}_{\min} \approx \frac{32\text{ GB}}{3{,}350\text{ GB/s}} \approx \mathbf{9.55\text{ ms}}$$
  算上 70%–80% 实际有效带宽利用率与 KV Cache 读取，真实单流 TPOT 落在 **12–16 ms**（约 60–80 tok/s）。这直观解释了为什么单卡换更快 HBM（如 H200 4.8 TB/s 或 B200 8 TB/s）或做权重量化（W4A16/FP8）能直接加快吐字速度，而光靠堆算力在低并发下毫无帮助。

### 2.2 Chunked Prefill 与 PD 分离（Prefill-Decode Disaggregation）

解决 Prefill 与 Decode 互相干扰有两层递进架构：
1. **Chunked Prefill（单池标配）**：将长 Prompt 按固定 Token 预算（如 `max_num_batched_tokens = 4096`）切块，与当前 Decode Batch 拼成一个微批次调度。部署零额外开销，显著压低 ITL 尖峰；但在极端长输入场景下两者仍在争抢同一块显存与带宽。
2. **PD 分离（中大规模集群）**：将推理集群拆为专职 **Prefill 池**（高算力配比、优化 TTFT）与专职 **Decode 池**（大显存与高 HBM 带宽、优化 TPOT 与大 Batch）。Prefill 算完首字后，通过 NVLink / InfiniBand RDMA（如 Mooncake、NIXL）把生成的 **KV Cache** 零拷贝传给 Decode 节点继续吐字。

```text
                  +-----------------------+
  Request ------> |  Prefix-Aware Router  |   (llm-d / SGLang Router)
                  +----+-------------+----+
                       |             |
       (1) Compute KV  v             | (3) Stream Decode
            +---------------+        |        +---------------+
            | Prefill Pool  |================>|  Decode Pool  | ---> SSE Stream
            | (Compute Opt) | (2) RDMA KV Xfer| (HBM BW Opt)  |
            +---------------+                 +---------------+
```

> **选型边界**：PD 分离在**多机多卡 + 具备高速 RDMA 网络 + 输入远大于输出（如 32K RAG / Coding Agent 输入、500 Token 输出）**时收益最显著。单机 2–8 卡小集群强行拆 PD，会因为资源碎片化与跨节点 KV 传输延迟反而降低 Goodput。

## 3. GPU 显存与 KV Cache 精确账本

以单张 80 GiB HBM GPU 为例，线上通常设 `gpu_memory_utilization = 0.90`，实际可用显存池为 **72.0 GiB**（统一按 $1\text{ GiB} = 1024^3\text{ Bytes}$ 核算）：

$$M_{\text{total}} = M_{\text{weights}} + M_{\text{KV\_cache}} + M_{\text{activations}} + M_{\text{runtime}}$$

1. **模型权重显存**：$M_{\text{weights}} = \frac{N_{\text{params}} \times b_{\text{weight}}}{1024^3}$
   - BF16 / FP16：$b_{\text{weight}} = 2$ bytes（每 1B 参数约 **1.86 GiB**）。
   - FP8 / INT8：$b_{\text{weight}} = 1$ byte（每 1B 参数约 **0.93 GiB**）。
   - INT4（AWQ / GPTQ）：含分组缩放因子与零点元数据，按 **$b_{\text{weight}} \approx 0.56$–$0.60$ byte** 估算，勿按纯 0.50 死算。
2. **运行时与激活预留（$M_{\text{activations}} + M_{\text{runtime}}$）**：含 CUDA Context、cuBLAS 工作空间、CUDA Graphs 捕获缓冲、临时激活张量与 Multi-LoRA 槽位，生产按 **5–8 GiB/GPU** 预留。
3. **KV Cache 精确公式**：
   $$M_{\text{KV}} = 2 \times L \times n_{\text{kv}} \times d_{\text{head}} \times S \times b_{\text{kv}} \times B$$
   - `2`：每层同时存 Key 与 Value 张量；$L$：层数；$n_{\text{kv}}$：KV 头数；$d_{\text{head}}$：单头维度；$S$：序列总长度（输入 + 输出）；$b_{\text{kv}}$：KV 精度字节数（BF16=2, FP8/INT8=1）；$B$：并发请求数。

不同注意力架构对单 Token KV 体积的影响悬殊：

| 注意力结构 | 代表模型族 | 每层单 Token KV 缩放因子 | 相对传统 MHA 显存压缩比 |
| --- | --- | --- | ---: |
| **MHA** | 早期 LLaMA-1 / GPT-3 | $2 \cdot n_{\text{q}} \cdot d_{\text{head}}$ | 1x（基线） |
| **GQA** | Qwen2.5/3、Llama-3/4、Mistral | $2 \cdot n_{\text{kv}} \cdot d_{\text{head}}$（常见 $n_{\text{q}}/n_{\text{kv}} = 4 \sim 8$） | **4x–8x** |
| **MQA** | Falcon / StarCoder | $2 \cdot 1 \cdot d_{\text{head}}$ | 32x–64x |
| **MLA（潜空间压缩）** | DeepSeek-V2 / V3 / R1 | $(d_c + d_R)$（缓存压缩低秩潜向量，按需还原） | **~10x–20x** |

### 3.1 完整手算案例：32B 与 70B 在 80 GiB GPU 上的并发账本

以下参数与下方交互计算器预设严格一致（`seq_len = 16,384`）：

#### 案例 A：32B 稠密模型（GQA：`L=64, n_kv=8, d_head=128`），单卡 80 GiB

- **单 Token KV（BF16, $b_{\text{kv}}=2$）**：$2 \times 64 \times 8 \times 128 \times 2 = 262{,}144\text{ Bytes} = \mathbf{256\text{ KiB/token}}$。
- **单条 16K 请求 KV（BF16）**：$256\text{ KiB} \times 16{,}384 = \mathbf{4.00\text{ GiB/req}}$；若切 **FP8 KV**（$b_{\text{kv}}=1$）则降至 **2.00 GiB/req**。
- **单卡可用 72.0 GiB，扣除运行时/激活 6.0 GiB，剩余 66.0 GiB 用于权重 + KV**：

| 部署配置（32B, 单卡 80 GiB） | 权重显存 | 剩余 KV 池 | 单条 16K KV | 理论最大 16K 并发 $B_{\max}$ | 工程评价 |
| --- | ---: | ---: | ---: | ---: | --- |
| BF16 权重 + BF16 KV | 59.6 GiB | 6.4 GiB | 4.00 GiB | **1** | 几乎无并发余量，严禁直接上线 |
| **FP8 权重 + BF16 KV** | 29.8 GiB | 36.2 GiB | 4.00 GiB | **9** | 精度近无损，中小并发稳健起点 |
| **FP8 权重 + FP8 KV** | 29.8 GiB | 36.2 GiB | 2.00 GiB | **18** | 并发翻倍，须跑长文检索精度回归 |
| INT4 (AWQ) + FP8 KV | 18.0 GiB | 48.0 GiB | 2.00 GiB | **24** | 极限省卡，须严查推理/代码退化 |

#### 案例 B：70B 稠密模型（GQA：`L=80, n_kv=8, d_head=128`），TP=2（2x 80 GiB）

- **单 Token KV（BF16）**：GQA 8 头为 $2 \times 80 \times 8 \times 128 \times 2 = \mathbf{320\text{ KiB/token}}$，单条 16K 请求占 **5.00 GiB**；若为传统 MHA 64 头则高达 **40.00 GiB/req**（8 倍差距）。
- **TP=2 总可用池**：$2 \times 72.0 = 144.0\text{ GiB}$；70B FP8 权重占 65.2 GiB（每卡 32.6 GiB）；两卡共预留运行时与 NCCL 通信缓冲 12.8 GiB；剩余总 KV 池为 **$66.0\text{ GiB}$**。
- **理论 16K 并发**：BF16 KV 下 $\lfloor 66.0 / 5.00 \rfloor = \mathbf{13}$ 并发；FP8 KV（2.50 GiB/req）下 **26 并发**；若业务共享 8K 静态前缀且 **Prefix Cache** 命中率达 80%，有效并发可再提升近 1.6x。

### 3.2 交互式 KV Cache 显存账本测算

切换下方预设（8B / 32B / 70B GQA / 70B MHA），调整序列长度、KV 精度与并发数即时验证显存消耗：

<LlmCalculators default-tab="kvcache" />

### 3.3 Little's Law 端到端集群定容演练

设业务目标：部署 32B FP8 模型，峰值 **40 QPS**，平均输入 4,000 Token（其中 2,400 Token 为可复用系统/工具前缀），平均输出 400 Token，SLO 要求 `TTFT < 1.5 s`、`TPOT < 40 ms`。

1. **计算单请求驻留时间 $W$**：假设 Prefill（含前缀命中折减）约 `0.8 s`，Decode 耗时 $400 \times 0.035\text{ s} = 14.0\text{ s}$，单请求平均驻留 $W \approx 14.8\text{ s}$。
2. **用 Little's Law 估算在途并发 $L$**：$L = \lambda \cdot W = 40 \times 14.8 = \mathbf{592}$ 条活跃请求；按 1.35x 峰值毛刺系数留余量，目标承载 **~800 条**并发。
3. **核算单卡 Goodput（受显存与 TPOT 双约束）**：单条 4.4K 请求 BF16 KV 占 $256\text{ KiB} \times 4{,}400 \approx 1.07\text{ GiB}$；单卡 36.2 GiB KV 池显存可容 33 条，扣除前缀共享后显存可容 45+ 条，但受 HBM 带宽与 `TPOT < 40 ms` 实测约束，单张 80 GiB H100 稳定 Goodput 落在 **~24 并发（约 1.62 req/s）**。
4. **反推卡数与容灾**：理论基线 $\lceil 40 / 1.62 \rceil = 25$ 张卡；叠加双可用区（Dual-AZ）容灾与滚动发布冗余（+20% / N+2），规划 **32 张 80 GiB GPU**（每 AZ 16 卡，4 台 4 卡机），并在压测台上用真实长度分布回放验证 P99 Goodput。

#### 自建推理集群的利用率回本警示

自建卡池的真实每百万 Token 成本由**全天平均利用率**决定，而非峰值压测吞吐。假设单张 80 GiB 卡含机房电费与折旧月成本约 `2,200 USD`，在 SLO 约束下额定单卡输出 Goodput 为 `650 tok/s`：

| 24 小时平均利用率 | 月有效输出总量（Token） | 折算每百万输出 Token 硬件成本 (USD) | 工程判断 |
| ---: | ---: | ---: | --- |
| 15%（仅白天短时波峰） | 2.53 亿 | ~8.70 | **不划算**（叠加 MLOps 人力后贵于商业 API） |
| 40%（常规双班/多业务混部） | 6.74 亿 | ~3.26 | 接近平衡点；需叠加离线批处理填谷 |
| 70%（在线 + 夜间异步填谷） | 11.79 亿 | ~1.87 | **显著优于商业主力 API**，具备规模经济优势 |

> **关键结论**：提升自建 GPU 性价比最有效的方式往往不是继续压榨单卡 5% 内核速度，而是把**夜间离线评测、批量文档解析与合成数据任务**调度到低谷时段填满算力谷底。

## 4. 生产级核心推理优化杠杆

| 优化杠杆 | 核心原理 | 主要改善指标 | 工程注意与代价 |
| --- | --- | --- | --- |
| **Continuous Batching** | 迭代级调度，任意请求输出 EOS 立刻释放槽位塞入新请求 | Throughput 与排队 TTFT | 必须配合 Chunked Prefill 防止长输入阻塞在途 Decode |
| **PagedAttention（vLLM）** | 将 KV Cache 按固定 Block（如 16 Token）分页非连续分配 | 显存碎片率从 60%+ 压到 `< 4%` | 块表间接寻址开销极微，现代引擎标配 |
| **RadixAttention / Prefix Caching** | 用前缀树或块哈希跨请求复用完全一致前缀的 KV Block | **TTFT 骤降** + 省去重复 Prefill 算力 | 配合 **SGLang HiCache**（HBM -> Host RAM -> NVMe 三级）、**TensorRT-LLM `KvCacheRetentionConfig`** 保活优先级、**`llm-d` 前缀感知路由**效果倍增 |
| **量化（Quantization）** | 降低权重/激活/KV 位宽（FP8、AWQ、GPTQ、SmoothQuant、KV INT8/FP8） | 显存容量 + Decode 带宽翻倍 | 严禁裸上：必过精度回归与长文检索门禁 |
| **投机解码（Speculative Decoding）** | Draft 模型 / **EAGLE** / **Medusa** 一次猜 $k$ 词，主模型单次前向并行验证 | **低并发 TPOT 降 1.5x–2.5x**（分布严格无损） | 高并发 Compute-Bound 区间额外算力反而拖慢吞吐，需按 Batch 动态开关 |
| **CUDA Graphs** | 提前捕获固定 Batch 形状的 Decode Kernel 序列，消除 CPU 发射开销 | 低并发与小模型 TPOT 明显下降 | 捕获桶位过多会挤占 KV 显存，需精简 |
| **Decode Context Parallelism (DCP)** | 超长上下文（64K–1M）下沿序列维度把单请求 KV 切分到多卡并行算 Attention | 打破单卡显存与单卡 HBM 带宽墙 | 引入跨卡 Attention 归约通信，依赖 NVLink |
| **Batch Invariance** | 开启 `VLLM_BATCH_INVARIANT` 等确定性归约算子，消除浮点随 Batch 抖动 | 提升评测复现性与 RLVR `logp` 一致性 | 牺牲约 5%–15% 吞吐，按场景按需开启 |

### 4.1 典型 vLLM 生产启动参数注解

```bash
VLLM_USE_V1=1 \
vllm serve /models/Qwen-32B-FP8 \
  --tensor-parallel-size 1 \
  --quantization fp8 \
  --kv-cache-dtype fp8 \
  --gpu-memory-utilization 0.90 \
  --enable-prefix-caching \
  --enable-chunked-prefill \
  --max-num-batched-tokens 4096 \
  --max-num-seqs 64 \
  --max-model-len 32768
```

> **量化上线四项强制回归门禁**：(1) 校准集 KL 散度与困惑度偏移；(2) **Golden Dataset** 业务通过率降幅 `< 0.5%`；(3) 严格 JSON Schema 与工具调用畸形率无上升；(4) `> 32K` 长上下文 Needle-in-a-Haystack 尾端定位召回率（FP8 KV 最容易先在长文精确定位掉点）。详见 [模型量化生产验证手册](/interview/model-quantization-production-validation-playbook)。

### 4.2 跨引擎前缀缓存与保活调优对比

在不同推理引擎中，优化高复用前缀与多轮 Agent 的核心抓手略有差异：

```bash
# SGLang: 开启 RadixAttention + HiCache（HBM -> Host RAM 分层前缀缓存）+ FP8 KV
python -m sglang.launch_server \
  --model-path /models/Qwen-32B-FP8 \
  --quantization fp8 \
  --kv-cache-dtype fp8_e4m3 \
  --enable-hierarchical-cache \
  --hicache-ratio 2.0 \
  --chunked-prefill-size 4096
```

- **TensorRT-LLM `KvCacheRetentionConfig`**：允许按 Token 区间指定优先级（`priority: 0~100`）与过期时间（`duration_ms`），把系统指令、工具定义与高频共享租户知识库锁定为高保活区，优先淘汰一次性用户提问的 KV 块。
- **`llm-d` 前缀感知路由（Prefix-Cache-Aware Routing）**：在集群入口维护各副本 KV 块索引热度，将共享相同前缀的请求亲和路由至已缓存该前缀的副本，并在副本负载过高时平滑溢出，解决传统 Round-Robin 把前缀缓存打成"冷碎片"的顽疾。

### 4.3 多卡并行策略选型与 Kubernetes 优雅下线

当单卡装不下模型权重或需要压低单流尾延迟时，必须正确组合四类推理并行策略：

| 并行策略 | 切分维度 | 核心通信原语 | 主要收益 | 工程局限与选型建议 |
| --- | --- | --- | --- | --- |
| **DP（Data Parallel）** | 整模型多副本独立服务 | 无（零卡间通信） | **集群总 Goodput 与性价比最高**、故障隔离好 | 要求单副本能装下权重；能单卡 FP8 放下优先 DP |
| **TP（Tensor Parallel）** | 单层权重按列/行切到多卡 | 每层两次 `All-Reduce` | 降低单请求 TTFT/TPOT；容纳超大稠密权重 | **严禁跨机跑 TP**，限于单机 NVLink/HCCS 域内（TP=2/4/8） |
| **PP（Pipeline Parallel）** | 按 Transformer 层段切分 | 点对点 `Send/Recv` | 突破单机显存上限，通信量远小于 TP | 存在流水线气泡，增加首字延迟，仅作跨机无奈之选 |
| **EP（Expert Parallel）** | MoE 不同专家分布在不同卡 | `All-to-All` 路由分发 | 面向 DeepSeek-V3 / Qwen-MoE 等大 MoE 降低显存占用 | 需防热点专家负载不均，依赖高速互联与大 Batch 摊薄通信 |

#### Kubernetes 冷启动加速、弹性扩缩容与零中断滚动发布

32B–70B 模型常规 Pod 扩容需 3–8 分钟，远跟不上突发尖峰。生产级弹性需同时解决**扩得快**与**缩得稳**：
1. **本地 NVMe 权重预热 + 流式加载（`FastSafetensors` / Run:ai Streamer）**：将权重读取压到 10–20 秒。
2. **GPU 进程快照恢复（CRIU + `cuda-checkpoint`）**：预先完成权重加载与 CUDA Graph 捕获后冻结快照，扩容时直接还原进程与显存映像，将冷启动压缩至十余秒。
3. **语义指标驱动 KEDA/HPA**：严禁按 CPU 或单纯 GPU Compute Utilization 扩缩容，必须绑定**等待队列长度（`num_requests_waiting`）、KV 占用率（`gpu_cache_usage_perc`）与滑动窗口 TTFT P95**。
4. **优雅下线（Graceful Draining）防断流**：滚动发布或缩容收到 `SIGTERM` 时，先摘除 Readiness 停止接收新请求，再通过 `preStop` 与 `terminationGracePeriodSeconds: 90` 等待在途长 SSE 流自然吐完，避免大面积客户端流式中断。详见 [LLM 推理容量规划与弹性扩缩容手册](/interview/llm-inference-capacity-autoscaling-playbook)。

## 5. 主流推理引擎与国产算力栈选型

| 引擎 / 算力栈 | 核心优势 | 典型短板 | 最佳适用场景 |
| --- | --- | --- | --- |
| **vLLM** | 生态最广、新模型 Day-0 支持快、PagedAttention + Multi-LoRA + `llm-d` 前缀感知路由 | 极端特定硬件极致手工调优略逊于编译型引擎 | **企业通用生产部署默认首选** |
| **SGLang** | **RadixAttention** 前缀复用极强、XGrammar 零开销约束解码、**HiCache** 分层缓存与 PD 分离成熟 | 部分小众插件生态略小于 vLLM | **多轮 Agent、高前缀复用 RAG、高频严格 JSON 输出与 RLVR Rollout** |
| **TensorRT-LLM** | NVIDIA 硬件极致编译优化、FP8/FP4 原生内核、精细 `KvCacheRetentionConfig` 保活策略 | 引擎编译周期重、新模型适配滞后 | 超大规模固定主力模型（百卡级单一模型池） |
| **Ollama / `llama.cpp`** | 单文件 GGUF 零依赖、Apple Silicon 与 CPU+GPU 混合卸载极简 | 缺乏高并发 Continuous Batching 与多租户生产特性 | 本地开发调试、离线演示、边缘单机端侧 |
| **国产算力栈（昇腾 Ascend / CANN / MindIE）** | 满足金融/政务/国企信创合规与供应链自主；vLLM-Ascend 与 MindIE-LLM 已支持主流开源模型与前缀缓存 | 自定义算子、前沿量化格式与 Day-0 新结构需预留适配验证周期 | 信创强合规场景、政企私有云与国产集群 |

### 5.1 2026 主流推理加速卡硬件选型参考

选卡不仅看显存总量，更要看 **HBM 带宽（决定 Decode TPOT）**、**原生 FP8/FP4 Tensor Core（决定 Prefill 与量化收益）** 以及 **卡间互联（NVLink / HCCS）**：

| 加速卡型号 | 显存容量 | 显存带宽 | 原生低精度 | 单卡 FP8 推荐模型规模 | 最佳定位 |
| --- | ---: | ---: | --- | --- | --- |
| **L40S** | 48 GB | 0.86 TB/s | FP8 | 7B–14B（或 32B AWQ） | 中小并发轻量模型、Embedding/Reranker、性价比边缘池 |
| **A100 SXM** | 80 GB | 2.04 TB/s | BF16 / INT8 | 32B（W4A16/INT8） | 存量成熟集群，无原生 FP8 算子需用 SmoothQuant/AWQ |
| **H100 SXM** | 80 GB | 3.35 TB/s | **FP8** | 32B FP8 高并发；TP=2 跑 70B FP8 | 2026 主力通用生产卡，Prefill 与 Decode 均衡 |
| **H200 SXM** | 141 GB | **4.80 TB/s** | **FP8** | **单卡跑 70B FP8 + 大 KV 池** | 极佳 Decode 节点、超长上下文与高并发 KV 密集型 |
| **B200** | 192 GB | **8.00 TB/s** | **FP8 / FP4** | 超大 MoE 与百 K 长上下文主力 | 大规模云端集群、高吞吐 PD 分离核心池 |
| **昇腾 910B / 910C** | 64 GB / 128 GB | 高带宽 HBM | BF16 / INT8 / FP8(新) | 32B–70B 多卡集群与大模型 MoE | 政企/金融信创合规私有云部署 |

### 5.2 真实压测避坑：不要被固定长度 Benchmark 欺骗

很多团队上线前拿 `input=512, output=128` 跑出漂亮压测报告，上线第一天就被真实流量打崩。真实压测必须遵守四条纪律：
1. **回放真实长度直方图**：采集线上至少 7 天的 `(input_tokens, output_tokens)` 联合分布（特别保留 1%–5% 的 16K–64K 长尾请求，因为正是它们制造了 ITL 尖峰）。
2. **还原真实前缀复用率**：按真实多轮对话与系统前缀结构构造压测请求，既不人为造 100% 假命中，也不全随机抹杀真实前缀红利。
3. **采用泊松到达（Poisson Arrival）而非固定并发闭环**：固定 `concurrency=32` 的闭环压测会掩盖排队雪崩效应（Coordinated Omission）；必须按目标到达率 $\lambda$ 匀速/突刺发压，测量真实的端到端排队 TTFT。
4. **以 Goodput 拐点定容**：逐档抬升 QPS，画出 `QPS -> P95 TTFT & P95 TPOT & P99 ITL` 曲线，取**首次触碰任意 SLO 红线前 80% 水位**作为单副本生产额定承载力。

## 6. 线上推理性能故障排查速查表

| 线上现象 | 首查核心指标 | 常见根因 | 止血与长期修复 |
| --- | --- | --- | --- |
| **GPU 算力利用率仅 30%，但 TTFT 飙到 10 s** | `gpu_cache_usage_perc`、`num_requests_waiting` | **KV Cache 显存墙饱和**，新请求进不了 Batch | 切 FP8 KV、启用前缀感知路由、限制单请求最大长度、拆长短请求池 |
| **均值 TPOT 正常，但 P99 ITL 剧烈卡顿** | `num_preemptions_total`、Prefill 长度直方图 | 超长 Prefill 抢占或 KV 满载触发 Swap/重算 | 开启 Chunked Prefill 并调小 `max_num_batched_tokens`、降 `max_num_seqs` |
| **开启 Prefix Caching 后命中率不足 15%** | `prefix_cache_hit_rate`、前缀 Hash 分布 | 顶部注入动态时间戳/UUID，或轮询负载均衡打散流量 | 静态内容置顶、固定工具 JSON 键序、切 **`llm-d` 前缀感知路由** |
| **开投机解码后高并发下吞吐反降 20%** | 接受率（Accept Rate）、活跃 Batch Size | 高并发已进入 Compute-Bound，Draft 算力得不偿失 | 仅在低 Batch 区间启用，或升级更高接受率 EAGLE-3 头 |
| **多卡 TP=4 吞吐不到单卡 2.5 倍** | NCCL All-Reduce 耗时、PCIe vs NVLink 拓扑 | 跨 PCIe / 跨 NUMA 通信成瓶颈，或单模型没必要过度切 TP | 能单卡 FP8 放下优先多副本（DP）而非盲目拉高 TP |

## 7. 深入阅读与关联手册

- [推理优化全景](/inference/inference-optimization) 与 [KV Cache 原理详解](/inference/kv-cache)
- [主流推理框架对比](/inference/serving-frameworks) 与 [推理压测基准方法论](/inference/inference-benchmark)
- [模型量化技术](/inference/quantization) 与 [投机解码原理](/inference/speculative-decoding)
- [GPU 硬件架构选型](/inference/gpu-hardware) 与 [国产 AI 算力栈](/inference/domestic-ai-stack)
- [LLM 推理容量规划与弹性扩缩容手册](/interview/llm-inference-capacity-autoscaling-playbook)
- [模型量化生产验证手册](/interview/model-quantization-production-validation-playbook)
- 下一章：[06 高可用模型网关、OpenTelemetry 可观测性与 FinOps 成本治理](/learn/l4-mastery/06-reliability-observability-finops)

## 8. 面试高频追问（5 题）

**Q1：为什么不能拿"单卡峰值吞吐 4,000 tok/s"直接除以单请求 Token 数来估算线上能抗多少 QPS？**
- **核心结论**：裸峰值吞吐忽略了 **TTFT / TPOT SLO**，而生产容量规划只能以 **Goodput** 为准。
- **展开要点**：峰值吞吐通常是在极大 Batch（如 128–256）和极长排队下跑出来的，此时单用户的 TTFT 可能超过 8 秒、TPOT 掉到 90 ms 以上，远超交互体验红线。正确做法是用真实业务的输入/输出长度分布压测，画出 `QPS vs P95 TTFT / P95 TPOT` 曲线，找出**同时满足两项 SLO 的最大拐点 QPS（即单副本 Goodput）**，再结合冗余系数算总卡数。

**Q2：什么时候应该把 32B 模型用 4 张卡做 TP=4，什么时候应该跑 4 个单卡 FP8 副本（DP=4）？**
- **核心结论**：**保单流极低延迟（TTFT/TPOT）优先加 TP；保集群总 Goodput 与性价比优先多副本 DP**。
- **展开要点**：32B FP8 权重约 29.8 GiB，单张 80 GiB 卡完全放得下。做 TP=4 虽然能把单请求权重读取时间压到近 1/4（显著缩短极低延迟场景的 TTFT/TPOT），但每层都要做两次 All-Reduce 跨卡通信，集群总吞吐效率通常只有 DP=4 的 60%–75% 且容错域扩大。常规在线并发服务优先用单卡（或最小能放下显存的 TP）横向多副本，配合前缀感知路由获得最高总 Goodput。

**Q3：为什么 Prefix Caching 上线后命中率远低于预期？请给出系统排查步骤。**
- **核心结论**：Prefix Cache 要求从**第 0 个 Token 起逐 Token 绝对一致**，且请求必须落到**持有该 KV Block 的同一台副本**上。
- **排查四步**：(1) 抓包对比两次同场景请求的完整 Prompt 前缀，检查是否误塞了秒级时间戳、`trace_id` 或随机顺序的用户上下文；(2) 检查工具定义 JSON 序列化的键顺序与工具数组顺序是否确定；(3) 检查网关负载均衡策略是否为随机/轮询，若是，立即切为 **Prefix-Cache-Aware Routing**（如 `llm-d`）或会话粘性路由；(4) 检查单卡 KV 池是否过小导致热前缀块刚算完就被 LRU 淘汰（可开启 **SGLang HiCache** 卸载到 Host RAM 或配置 `KvCacheRetentionConfig`）。

**Q4：同样是 80 GiB 卡，开启 FP8 KV Cache 后并发翻倍，为什么业务反馈超长文档问答准确率变差了？**
- **核心结论**：KV Cache 量化误差会在超长上下文（>32K）的 Softmax 注意力分布上被放大，尤其是包含异常离群值（Outlier Channels）的 Key 向量。
- **展开要点**：Key 向量各通道幅值差异极大，粗粒度 Per-Tensor FP8 量化会损失精细位置分辨力，表现为"短对话几乎零感知，但 40K 长文大海捞针（Needle-in-a-Haystack）或表格精确数字抽取掉点"。解决手段：改用更细粒度的 Per-Head / Per-Token 动态缩放校准；对长文精度敏感池保留 BF16 KV（转而用 GQA/MLA 模型或扩容）；并在上线前将 `>32K` 检索定位纳入量化门禁。

**Q5：如何设计 Kubernetes 下大模型推理服务的弹性扩缩容，避免"流量来了扩太慢，扩出来峰值已过"？**
- **核心结论**：单靠被动 HPA 无法解决分钟级冷启动，必须组合**冷启动压缩 + 语义指标触发 + 潮汐预热/溢出兜底**。
- **展开要点**：(1) 用本地 NVMe 权重缓存 + `FastSafetensors` 流式加载，或采用 CRIU + `cuda-checkpoint` 显存快照把就绪耗时压至十余秒；(2) 用 KEDA 监听推理引擎 `num_requests_waiting`、`gpu_cache_usage_perc` 与滑动窗口 TTFT，而非滞后且失真的 CPU/GPU 利用率；(3) 对可预测潮汐做定时预热，对突发尖峰由网关将前 30–60 秒超额流量临时 Spillover 至外部弹性商业 API 吸收，保证 P0 业务零报错。
