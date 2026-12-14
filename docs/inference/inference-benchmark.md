---
title: "推理性能压测与服务化指标：TTFT、TPOT、Goodput 与 SLO 容量规划"
stageId: l4-mastery
trackRole: deep-dive
order: 192
difficulty: 进阶
readingTime: 25 分钟
updated: "2026-12"
prerequisites:
  - text: GPU 与硬件基础
    link: /inference/gpu-hardware
  - text: 推理优化与部署
    link: /inference/inference-optimization
  - text: L4-05 推理优化与容量规划
    link: /learn/l4-mastery/05-inference-and-capacity
outcomes:
  - 能够精确定义并区分 TTFT、TPOT、ITL、E2E、Throughput 与 Goodput 的计算口径与业务意义
  - 能够设计控制变量严格的压测实验（长度分布、泊松到达、前缀缓存命中率、流式与 Warmup）
  - 能够绘制并发-延迟-吞吐甜点区曲线，并基于 Goodput 核算满足 SLO 的单位 Token 成本
  - 能够按 TTFT / TPOT / 尾延迟抖动快速定位 Prefill 阻塞、KV 抢占与排队根因
---

# 推理性能压测与服务化指标

::: tip 对应主线章节
从全站容量规划、SLO 制定与成本核算视角串联推理压测与 FinOps，请见 **[L4-05 推理优化与容量规划](/learn/l4-mastery/05-inference-and-capacity)** 与 **[L4-06 可靠性、可观测性与 FinOps](/learn/l4-mastery/06-reliability-observability-finops)**。
:::

> **定位与姊妹页分工**：本页聚焦 **LLM 推理服务的指标体系、压测方法论、Goodput 容量门禁与尾延迟归因**。硬件 Roofline 基础见 [GPU 与硬件基础](/inference/gpu-hardware)；框架选型（vLLM / SGLang / TensorRT-LLM）见 [推理框架对比](/inference/serving-frameworks)；面试高频系统题见 [推理部署与成本治理高频问答](/interview/inference-cost-qna)。

## 一、2025-2026 现状校准：为什么“裸峰值 token/s”是最具误导性的数字

只报一个“某卡跑出了 4,800 tokens/s”的压测结论在生产评审中**完全不合格**。2025–2026 年的工业压测已全面转向以下四项硬标准：

1. **以 Goodput（合规有效吞吐）取代裸吞吐**：DistServe、vLLM 与各大云厂商基准统一把**同时满足 TTFT 与 TPOT/ITL 双 SLO 阈值（通常看 P90/P95/P99 而非均值）**的请求吞吐作为唯一上线口径。
2. **必须区分 TPOT 与 ITL**：平均 `TPOT` 会掩盖单次 Chunked Prefill 抢占或 KV Swap 造成的 **2 秒“打字机卡顿”**；必须同时追踪逐 Token 间隔 **ITL（Inter-Token Latency）的 P99**。
3. **必须建模 Prefix Cache 命中率与 Reasoning Token**：现代 Agent / RAG 流量拥有 50%–85% 共享系统前缀，而推理模型会吐出数千隐式思考 Token。用“随机乱码 512->128”压测会严重错估真实 TTFT 与显存水位。
4. **Pareto 前沿曲线替代单点对比**：对比两个框架或精度（如 FP8 vs AWQ）必须画出 **横轴 `每用户速度 (1/TPOT)` vs 纵轴 `每 GPU 吞吐 (tok/s/GPU)`** 的帕累托前沿，才能看出不同 SLO 下的真正赢家。

## 二、两阶段瓶颈与核心指标全表

| 阶段 | 计算特征 | 硬件瓶颈 | 主导指标 | 主要影响因素 |
| --- | --- | --- | --- | --- |
| **Prefill（首字填充）** | 并行处理完整 Prompt 矩阵乘 | **Compute-Bound** | **TTFT** | 排队时长、Prompt 长度、Prefix Cache 命中率、是否启用 Chunked Prefill |
| **Decode（逐词生成）** | 自回归每步读权重 + 全量 KV | **Memory-Bound** | **TPOT / ITL** | HBM 带宽、量化比特、Batch Size、KV Cache 总量、TP 通信延迟 |

| 指标 | 精确公式 / 口径 | 典型在线聊天 SLO | 典型 RAG / Agent SLO | 常见统计陷阱 |
| --- | --- | ---: | ---: | --- |
| **TTFT** | `t_first_token - t_request_sent` | P95 <= 0.8–1.5 s | P95 <= 1.5–3.0 s | 漏掉排队等待时间或客户端网络 RTT |
| **TPOT** | `(t_last - t_first) / max(1, N_out - 1)` | P95 <= 30–50 ms | P95 <= 40–80 ms | 误除以 `N_out` 而非 `N_out - 1`；均值掩盖卡顿 |
| **ITL** | `t_i - t_{i-1}`（相邻两 token 间隔） | P99 <= 80–120 ms | P99 <= 150 ms | SSE 服务端合并多个 token flush 导致失真 |
| **E2E Latency** | `TTFT + TPOT × (N_out - 1)` | 视输出长度定 | 视工具轮数定 | 跨不同输出长度直接比较未归一化 E2E |
| **Output Throughput** | `总输出 tokens / 压测总时长` | 越高越好 | 越高越好 | 牺牲延迟拉爆 batch 刷出的无效峰值 |
| **Goodput** | **满足全部 SLO 的请求 RPS 或 tok/s** | **上线门禁核心** | **上线门禁核心** | 未剔除 `5xx` / 超时 / 截断失败请求 |

## 三、延迟-吞吐权衡曲线与压测方法论

```text
Goodput (有效 RPS) ↑          延迟 P95 ↑
  |        * * (甜点区)           |                 / (排队雪崩)
  |      *     *                  |                /
  |    *         \ (SLO 违约)     |          ____/
  |  *            \               |   ______/  <-- SLO 红线
  +------------------→ 到达率 λ    +------------------→ 到达率 λ
```

- **闭环压测（固定并发 `concurrency = C`）**：客户端始终维持 `C` 个在途请求，一个结束立刻发下一个。**优点**：适合探测硬件吞吐极限与显存上限；**缺点**：存在“协同遗漏（Coordinated Omission）”——服务端变慢时客户端自动减速，**掩盖真实排队雪崩**。
- **开环压测（泊松到达 `request_rate = λ RPS`）**：按指数分布间隔独立发起请求（可选 Gamma 分布模拟突发流量）。**最贴近真实线上流量**，能准确暴露服务拐点与排队延迟飙升。

### 合格压测报告必须锁定的 6 组控制变量

1. **硬件与拓扑**：卡型、卡数、NVLink/PCIe、CPU/内存、CUDA/驱动版本。
2. **模型与引擎**：精确模型快照、权重/KV 精度（BF16/FP8/W4A16）、并行方式（TP/PP/DP/EP）、引擎版本与完整启动 flag（`max_num_seqs`、`gpu_memory_utilization`、`enable_chunked_prefill`、`enable_prefix_caching`）。
3. **负载分布**：`input_len` 与 `output_len` 的真实直方图/分位数（而非单一常数），以及**前缀共享比例**（0% vs 70%）。
4. **解码设置**：`ignore_eos` 是否关闭（注意：测输出分布时强行 `ignore_eos=true` 仅用于对齐长度对比）、温度与 `max_tokens`、是否流式 SSE。
5. **到达模式与预热**：至少 **30–60 秒 Warmup**（排除 CUDA Graph 捕获、JIT 编译与首轮缓存冷启动），稳定采集 >= 3–5 分钟或 >= 500–1,000 条请求。
6. **成本口径**：明确 GPU 小时租价，**必须用 Goodput 而非超 SLO 裸吞吐**计算 `USD / 1M output tokens`。

## 四、常用工具命令与 Goodput / 成本计算脚本

主流开源压测工具：**`vllm bench serve`**（vLLM 原生）、**`sglang.bench_serving`**、**NVIDIA `genai-perf`**（支持多后端与完整图表）、**`evalscope perf`**（中文生态友好）与 **`locust` / `k6`**（端到端含网关鉴权压测）。

```bash
# 示例：使用 vLLM 原生开环泊松压测（模拟 6 RPS，输入均值 2048，输出均值 512）
vllm bench serve \
  --backend openai-chat \
  --base-url http://127.0.0.1:8000 \
  --endpoint /v1/chat/completions \
  --model Qwen/Qwen2.5-32B-Instruct-FP8 \
  --dataset-name random \
  --random-input-len 2048 \
  --random-output-len 512 \
  --request-rate 6.0 \
  --num-prompts 600 \
  --percentile-metrics ttft,tpot,itl,e2e \
  --metric-percentiles 50,90,95,99
```

```python
from dataclasses import dataclass
import math

@dataclass(frozen=True)
class ReqTrace:
    ok: bool
    input_tokens: int
    output_tokens: int
    ttft_ms: float
    tpot_ms: float
    itl_p99_ms: float

def quantile(vals: list[float], q: float) -> float:
    s = sorted(vals)
    idx = min(len(s) - 1, max(0, math.ceil(q * len(s)) - 1))
    return s[idx]

def summarize_goodput(
    traces: list[ReqTrace],
    duration_sec: float,
    gpu_hourly_usd: float,
    num_gpus: int,
    ttft_slo_ms: float = 1500.0,
    tpot_slo_ms: float = 50.0,
) -> dict[str, float]:
    """计算裸吞吐、SLO Goodput 达标率及合规口径 USD / 1M output tokens。"""
    ok_reqs = [r for r in traces if r.ok]
    good_reqs = [
        r for r in ok_reqs
        if r.ttft_ms <= ttft_slo_ms and r.tpot_ms <= tpot_slo_ms
    ]
    raw_out_tok_s = sum(r.output_tokens for r in ok_reqs) / duration_sec
    good_out_tok_s = sum(r.output_tokens for r in good_reqs) / duration_sec
    cluster_usd_per_sec = (gpu_hourly_usd * num_gpus) / 3600.0
    usd_per_1m_good_out = (
        (cluster_usd_per_sec / good_out_tok_s) * 1e6 if good_out_tok_s > 0 else float("inf")
    )
    return {
        "total_reqs": len(traces),
        "slo_attainment_pct": round(len(good_reqs) / max(1, len(traces)) * 100.0, 2),
        "ttft_p95_ms": round(quantile([r.ttft_ms for r in ok_reqs], 0.95), 1),
        "tpot_p95_ms": round(quantile([r.tpot_ms for r in ok_reqs], 0.95), 1),
        "raw_out_tok_s": round(raw_out_tok_s, 1),
        "good_out_tok_s": round(good_out_tok_s, 1),
        "usd_per_1m_good_out": round(usd_per_1m_good_out, 3),
    }

# 样例对比：假设 4 张 H100 (USD 2.8/卡/小时) 在 100 秒内完成压测
sample = [
    ReqTrace(True, 2000, 400, 620, 28, 55),
    ReqTrace(True, 2200, 450, 980, 34, 70),
    ReqTrace(True, 8000, 500, 2400, 38, 120),  # TTFT 超出 1500ms SLO，不计入 Goodput
    ReqTrace(True, 1800, 380, 710, 31, 60),
]
print(summarize_goodput(sample, duration_sec=2.0, gpu_hourly_usd=2.8, num_gpus=4))
```

## 五、七大调优杠杆与尾延迟排障表

| 调优手段 | 主攻指标 | 副作用 / 权衡 | 适用信号 |
| --- | --- | --- | --- |
| **Chunked Prefill** | 降 **ITL P99 / TPOT 抖动** | 长请求 TTFT 略微增加 | 长 Prompt 进来时正在生成的用户集体卡顿 |
| **Prefix Caching（APC / RadixAttention）** | 大幅降 **TTFT** 与 Prefill 算力 | 少量 KV 管理开销 | System Prompt / RAG / 多轮对话前缀重复 |
| **PD 分离（Prefill/Decode Disaggregation）** | 同时稳 **TTFT + TPOT** | 需高速 KV 传输网络与调度复杂度 | 输入极长（>= 16K）且高并发在线集群 |
| **权重量化（FP8 / AWQ W4A16）** | 提吞吐、降 **TPOT**、省显存 | 轻微精度风险（须跑业务门禁） | 显存不足或 Decode 带宽打满 |
| **KV Cache 量化（FP8 KV）** | 翻倍最大并发、降排队 TTFT | 极长上下文细节召回略降 | KV Cache 使用率持续 > 85% 引发抢占 |
| **张量并行 (TP) vs 数据并行 (DP)** | **TP 降单请求延迟**；**DP 提总吞吐** | TP 引入 AllReduce 通信损耗 | 单卡已满足延迟 SLO 时优先扩 DP 副本 |
| **投机解码（EAGLE-3 / MTP / PLD）** | 降 **低并发 TPOT** | 高并发 compute-bound 时反而变慢 | 低并发实时交互、代码/RAG 高接受率 |

| 线上/压测异常现象 | 常见根因 | 关键监控指标 | 修复动作 |
| --- | --- | --- | --- |
| **TPOT 均值 25ms，但 ITL P99 飙到 1,800ms** | 未开 Chunked Prefill，一条 32K 新请求插队独占 GPU 做 Prefill | `num_prefill_tokens` 尖刺、GPU SM 突满 | 开启 `enable_chunked_prefill`，调小 `max_num_batched_tokens`（如 2048–4096） |
| **压测跑到第 2 分钟延迟锯齿状暴涨** | KV Cache 打满触发 **Preemption（请求被逐出重算或 Swap 到 CPU）** | `num_preemptions_total`、`gpu_cache_usage_perc` | 调低 `max_num_seqs`、开启 FP8 KV Cache、提高 `gpu_memory_utilization` 或加卡 |
| **同并发下压测吞吐虚高 3 倍，上线却崩了** | 用完全相同的固定 prompt 压测，100% 命中了 Prefix Cache | `prefix_cache_hit_rate` 压测 vs 线上对比 | 按真实流量前缀分布构造数据集（区分共享前缀 + 随机后缀） |
| **离线批处理任务一跑，在线聊天 TTFT 超时** | 在线交互池与离线批量池混部，无优先级队列与配额隔离 | 按 `tenant / priority` 切片 TTFT | **物理/逻辑隔离在线池与离线池**，网关做令牌桶限流与准入控制 |

## 六、延伸阅读

- [GPU 与硬件基础](/inference/gpu-hardware)：Roofline 拐点与硬件规格
- [量化实战深入](/inference/quantization)：FP8 / AWQ / SmoothQuant / KV 量化
- [投机解码详解](/inference/speculative-decoding)：EAGLE-3 / MTP / PLD 无损加速
- [推理框架对比](/inference/serving-frameworks)：vLLM、SGLang 与 TensorRT-LLM 架构差异
- [推理部署与成本治理高频问答](/interview/inference-cost-qna)：容量规划与成本面试深挖

## 七、高频面试追问

**Q1：同样加 1 倍 GPU（比如从 4 张 H100 变 8 张），应该把 `TP=4` 改成 `TP=8`，还是部署 `2 个 TP=4` 副本（DP=2）？**
看你缺的是**单请求延迟**还是**集群总吞吐**。只要 `TP=4` 的单请求 TTFT/TPOT 已经满足业务 SLO，**一律优先扩成 `2 × TP=4`（DP=2）**——因为扩副本几乎是线性扩展吞吐且零额外跨卡同步；把 `TP=4` 拉到 `TP=8` 会把每层 `AllReduce` 通信开销放大、单卡矩阵变瘦降低计算效率，总吞吐往往远低于 2 倍，只在**单请求延迟不达标或单组显存装不下模型**时才增大 TP。

**Q2：压测时为什么必须用泊松到达（开环），而不能只测固定并发（闭环）？**
固定并发压测中，客户端发完 64 个请求后必须等服务端返回才能发第 65 个；一旦服务端卡顿，客户端会自动“替你限流”，测不出队列积压效应（Coordinated Omission）。真实用户不会因为别人超时就停止点发送按钮，因此必须用开环泊松/突发到达模型才能准确测出**系统在哪个 RPS 发生排队雪崩**。

**Q3：vLLM 日志里出现 `Swapped / Preempted requests` 飙升说明什么？怎么立刻缓解？**
说明当前并发请求累计占用的 **KV Cache 物理块耗尽了 GPU 显存池**，调度器被迫暂停部分正在生成的请求，把它们的 KV Cache 丢弃（Recompute，后续重新 Prefill）或换出到 CPU 内存（Swap）。这会直接造成吞吐骤降和 P99 延迟毛刺。缓解顺序：1）调高 `gpu_memory_utilization`（如 `0.90–0.92`）；2）限制准入并发 `max_num_seqs`（宁可在队列等也别进批后反复重算）；3）开启 **FP8 KV Cache** 或限 `max_model_len`；4）横向扩容或 PD 分离。

**Q4：怎么防止自己做的压测对比“偏袒”某一个引擎（保证公平性）？**
做到五对齐：1）同权重文件、同量化精度与 KV 精度；2）关闭或**同等开启** Prefix Caching、Chunked Prefill 与 Speculative Decoding；3）用同一份带真实长度分布与前缀结构的回放数据集；4）剔除 Warmup 期，验证两边**生成输出长度与质量（评测集）一致**（防止某引擎因提前吐 EOS 显得吞吐高）；5）对比 **Pareto 曲线与同 SLO 下的 Goodput**，而不是各自挑最有利的并发单点。

**Q5：为什么开启 `Chunked Prefill` 会改善 `ITL P99`，却可能让一条独立长请求的 `TTFT` 稍微变慢？**
`Chunked Prefill` 把一条 16K 的长 Prompt 切成例如 4 个 4K 小块，每一拍与正在进行的 Decode 请求混合打包进同一个 batch。这样 Decode 用户不必苦等整条 16K 算完，**ITL P99 骤降**；但对那条 16K 长请求自身而言，它被分摊到 4 个迭代周期才完成首字计算（还要多读 3 次被混合的权重/中间态），因此单看它的 TTFT 会略微增加——这是典型的“保护全局尾延迟”的工程权衡。
