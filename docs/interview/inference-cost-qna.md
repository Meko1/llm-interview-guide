---
title: "推理部署、性能压测与成本治理高频问答"
stageId: l4-mastery
trackRole: playbook
order: 314
difficulty: 进阶
readingTime: 18 分钟
updated: "2026-12"
prerequisites:
  - text: 推理优化与容量规划
    link: /learn/l4-mastery/05-inference-and-capacity
  - text: 高可用网关与 FinOps
    link: /learn/l4-mastery/06-reliability-observability-finops
  - text: 应用视角模型底层
    link: /learn/l2-foundation/01-internals-for-app-devs
outcomes:
  - 在 vLLM、SGLang、TensorRT-LLM 与 llama.cpp 之间结合业务前缀命中与硬件栈做出选型
  - 基于 TTFT、TPOT、Goodput 与 KV Cache 显存完成生产容量规划与压测报告评审
  - 讲清 FP8/AWQ 量化、PD 分离、投机解码与 API vs 自建 GPU TCO 盈亏平衡计算
---

# 推理部署与成本治理高频问答

> **定位与姊妹页分工**：本页面向 AI Infra、推理部署、模型平台与高并发后端岗位，聚焦 **vLLM / SGLang 选型、TTFT / TPOT / Goodput 压测、量化、PD 分离、投机解码、线上抖动排障与 API vs 自建 TCO 盈亏平衡**。底层 KV 公式推导见 [底层原理问答](/interview/foundation-qna)；微调与平台门禁见 [微调与平台问答](/interview/finetuning-platform-qna)；深度原理见 [推理优化](/inference/inference-optimization) 与 [量化实战](/inference/quantization)。

## 一、问题定义与 2025-2026 面试考察风向校准

2025-2026 年的推理面试早已超越“会不会用 `vllm serve` 启动模型”。由于 API 单价持续下探、长上下文与 Reasoning Model（长输出 CoT）普及，面试官的核心追问集中在三条硬指标上：

1. **延迟与有效吞吐**：为什么不能只报 `tokens/s`？如何在满足 TTFT / TPOT SLA 下最大化 **Goodput**？
2. **显存与架构演进**：长上下文 + 高并发如何防 KV OOM？何时上 **Chunked Prefill** 与 **PD 分离**？
3. **商业账本（FinOps）**：当前流量与利用率下，**调云 API 还是自建 GPU 集群**更划算？

| 核心阶段 | 计算特性 | 决定指标 | 成本占比特征 | 主力优化手段 |
| :--- | :--- | :--- | :--- | :--- |
| **Prefill**（输入） | 并行矩阵乘（Compute-bound） | **TTFT**（首 Token 延迟） | 单价较低 | `Prefix Cache`、Chunked Prefill、FlashAttention、TP、FP8 |
| **Decode**（输出） | 逐 Token 自回归（Memory-bound） | **TPOT / ITL**（词间延迟） | 单价通常高 3-5x | Continuous Batching、W4A16/FP8、KV 量化、投机解码 |

## 二、核心机制、架构与选型对比

### 1. 主流推理引擎选型矩阵

| 推理引擎 | 核心 KV / 调度特性 | 结构化输出 | 多 LoRA | 硬件绑定 | 工程运维复杂度 | 默认首选场景 |
| :--- | :--- | :--- | :--- | :--- | ---: | :--- |
| **vLLM** | PagedAttention + Continuous Batching + APC | 成熟 | 成熟 | NVIDIA / AMD / 国产适配广 | 低中（2/5） | 通用在线生产默认首选、多模型统一托管 |
| **SGLang** | **RadixAttention**（基数树前缀复用） | 极快（FSM 跳跃） | 支持 | NVIDIA / AMD | 中（3/5） | 多轮 Agent、公共前缀命中高、JSON 密集任务 |
| **TensorRT-LLM** | 深度图融合 + 定制 FP8/FP4 Kernel | 支持 | 支持 | 强绑定 NVIDIA | 高（5/5） | 超大流量、硬件统一、压榨极致单卡延迟/吞吐 |
| **llama.cpp / Ollama** | GGUF 异构（CPU + GPU） | 基础 | 基础 | 跨平台（含 Apple Silicon） | 极低（1/5） | 本地开发、端侧离线、低并发 Demo 验证 |

### 2. 量化方案对比（以 70B 稠密模型为例）

| 精度方案 | 权重显存（约 GB） | 激活精度 | 主攻瓶颈 | 硬件要求 | 典型掉点风险与上线重点 |
| :--- | ---: | :--- | :--- | :--- | :--- |
| BF16 / FP16 | 140 | 16-bit | 基线 | 通用 GPU | 精度参照基线；显存与带宽开销最大 |
| **FP8（W8A8）** | 70 | FP8 | 显存 + 算力 + 带宽 | H100 / H200 / Blackwell / Ada | 2025-2026 Hopper 默认首选，近乎无损且双阶段提速 |
| **INT8（W8A8）** | 70 | INT8 | 显存 + 算力 | A100 / L40S 等 | 需处理激活 Outlier（SmoothQuant），Kernel 调优敏感 |
| **AWQ / GPTQ（W4A16）** | 35 | FP16 | 显存 + Decode 带宽 | 广泛兼容 | 小中 batch 降本显著；高 batch Compute-bound 时反量化开销显现 |
| **KV Cache FP8** | 权重不变 | KV 8-bit | 长上下文并发容量 | Hopper / Ada 优先 | KV 显存减半；**必须**专项评测长文引用、多轮记忆与数值保真 |

### 3. 三级缓存边界与安全属性对比

| 缓存层级 | 缓存对象 | 典型命中场景 | 收益维度 | 跨租户复用安全性 |
| :--- | :--- | :--- | :--- | :--- |
| **KV Cache** | 单次请求历史 Token 的 K/V | 同请求 Decode 阶段 | 避免 $O(n^2)$ 重复算 | 请求内隔离，无跨租户风险 |
| **Prefix Cache** | 共享前缀的 K/V 块（Radix / APC） | 固定 System Prompt、工具定义、多轮历史 | 显著降 TTFT 与 Prefill 算力 | 仅公共前缀可共享；含租户私有数据必须绑定 `tenant_id` |
| **Semantic Cache** | 完整生成结果（按向量相似度命中） | 高频标准 FAQ | 跳过整次推理，成本接近 0 | **高危**：须绑定模型/Prompt/知识库版本、ACL 角色与 TTL |

### 4. 推理并行策略选型与互联要求对照

| 并行方式 | 切分维度 | 通信模式与频次 | 对延迟/吞吐的影响 | 硬件互联要求 | 典型适用场景 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **TP（张量并行）** | 单层权重矩阵按行/列切 | 每层 2 次 AllReduce | **降低**单请求 TTFT / TPOT | 强依赖机内 NVLink | 单卡放不下或追求低延迟（如 70B 用 TP=2/4） |
| **DP（数据/副本并行）** | 多副本独立处理不同请求 | 无模型内同步 | **线性提升**总吞吐 | 普通以太网即可 | 首选水平扩容方式，容错隔离最好 |
| **PP（流水线并行）** | 按 Transformer 层切分 | 点对点传激活值 | 不降单请求延迟，略有气泡 | 可跨机 IB / RoCE | 机内显存不足以 TP 放下时的补充手段 |
| **EP（专家并行）** | MoE 各专家分布到不同卡 | All-to-All 路由通信 | 降低单卡权重占用 | 高带宽低延迟互联 | 超大稀疏 MoE（如 DeepSeek 671B）大规模部署 |

> 推理部署黄金法则：在满足显存与单请求延迟 SLA 的前提下，**TP 越小越好、DP 副本越多越好**——因为 TP 通信开销随卡数上升且单卡故障拖垮整组。

## 三、可运行代码 / 量化算例与答题框架

下面这段零依赖 Python 脚本完成 **GPU 容量规划** 与 **云 API vs 自建 GPU 的 TCO 盈亏平衡测算**（按满足 SLA 的 Goodput 与真实日均利用率计算，不拿 100% 满载峰值粉饰成本）。

```python
import math
from dataclasses import dataclass

@dataclass(frozen=True)
class Workload:
    peak_qps: float
    avg_in_tok: int
    avg_out_tok: int
    daily_avg_to_peak: float  # 日均流量 / 峰值流量，在线业务常见 0.25 - 0.45

def capacity_and_tco(
    wl: Workload,
    gpu_goodput_out_tps: float,   # 单实例(如 1x H100 或 4x L40S)在 SLA 下的有效输出 token/s
    redundancy: float,            # 冗余系数：故障/灰度/突发，常取 1.3 - 1.5
    instance_hour_usd: float,     # 单实例全包小时成本(含云租/折旧/机房/运维)
    api_in_per_m_usd: float,      # API 输入单价 (USD / 1M tokens)
    api_out_per_m_usd: float,     # API 输出单价 (USD / 1M tokens)
) -> None:
    peak_out_tps = wl.peak_qps * wl.avg_out_tok
    instances = math.ceil((peak_out_tps / gpu_goodput_out_tps) * redundancy)
    monthly_hours = 24 * 30
    self_host_month = instances * instance_hour_usd * monthly_hours

    avg_qps = wl.peak_qps * wl.daily_avg_to_peak
    monthly_reqs = avg_qps * monthly_hours * 3600
    m_in = monthly_reqs * wl.avg_in_tok / 1e6
    m_out = monthly_reqs * wl.avg_out_tok / 1e6
    api_month = m_in * api_in_per_m_usd + m_out * api_out_per_m_usd

    # 反推自建反超 API 所需的最低日均/峰值利用率
    full_peak_api = api_month / wl.daily_avg_to_peak
    breakeven_ratio = self_host_month / full_peak_api

    effective_out_usd_per_m = self_host_month / m_out
    print(f"Peak out={peak_out_tps:.0f} tok/s -> Need {instances} instances (redundancy={redundancy}x)")
    print(f"Monthly volume: in={m_in:.1f}M, out={m_out:.1f}M tokens")
    print(f"Self-host={self_host_month:,.0f} USD/mo (eq {effective_out_usd_per_m:.2f} USD/1M out) | API={api_month:,.0f} USD/mo")
    print(f"Breakeven avg/peak utilization ratio = {breakeven_ratio*100:.1f}%")

if __name__ == "__main__":
    w = Workload(peak_qps=15.0, avg_in_tok=2500, avg_out_tok=400, daily_avg_to_peak=0.35)
    capacity_and_tco(
        w,
        gpu_goodput_out_tps=1800.0,
        redundancy=1.4,
        instance_hour_usd=3.20,
        api_in_per_m_usd=0.30,
        api_out_per_m_usd=1.20,
    )
```

运行输出样例与**利用率敏感性对照表**（同上负载参数：峰值 15 QPS，均值 2500 输入 / 400 输出 token，5 个实例月固定开销 `11,520 USD`）：

```text
Peak out=6000 tok/s -> Need 5 instances (redundancy=1.4x)
Monthly volume: in=34020.0M, out=5443.2M tokens
Self-host=11,520 USD/mo (eq 2.12 USD/1M out) | API=16,738 USD/mo
Breakeven avg/peak utilization ratio = 24.1%
```

| 日均/峰值利用率 | 月输入量（M tok） | 月输出量（M tok） | 自建月成本（USD） | 云 API 月成本（USD） | 更优选择 |
| ---: | ---: | ---: | ---: | ---: | :--- |
| 10%（强潮汐/试运营） | 9,720 | 1,555 | 11,520 | 4,782 | **云 API**（省 58.5%） |
| 24.1%（盈亏拐点） | 23,416 | 3,747 | 11,520 | 11,520 | 持平（按合规/运维决策） |
| 35%（常规在线业务） | 34,020 | 5,443 | 11,520 | 16,738 | **自建 GPU**（省 31.2%） |
| 65%（在线+夜间批任务） | 63,180 | 10,109 | 11,520 | 31,085 | **自建混部**（省 62.9%） |

> 关键口径提醒：公式 `USD / 百万有效 token = 实例小时全包成本 / (3600 * SLA 有效吞吐 * 真实利用率) * 1,000,000`。若云 API 对重复前缀提供 `50%`-`90%` 的 `Prefix Cache` 折扣，盈亏拐点会明显右移——真实评审中必须把 API 缓存命中折扣与自建人力运维成本一并入账。

### 企业私有化部署六层架构速记

1. **入口层**：OpenAI 兼容 API、虚拟 Key 鉴权、租户限流、SSE 断连清理、审计日志。
2. **路由层**：意图/难度分级路由、租户合规路由、多供应商/多副本健康检查与 Fallback。
3. **推理层**：vLLM / SGLang / TensorRT-LLM、Continuous Batching、Prefix Cache、FP8/AWQ、多 LoRA 热加载。
4. **容量层**：GPU 池、准入队列、长短请求隔离、在线/离线混部错峰、弹性扩缩与 PD 分离。
5. **观测层**：TTFT / TPOT / E2E（P50/P95/P99）、Goodput、KV 使用率、Prefix 命中率、抢占/换出次数、单租户账单。
6. **治理层**：模型目录、五道评测门禁、灰度放量、预算熔断与 60 秒回滚预案。

### 面试前 30 分钟速背清单

1. **双阶段分离**：Prefill 算力密集定 TTFT；Decode 访存密集定 TPOT 与输出单价。
2. **Goodput 优先**：任何不附输入输出分布与 TTFT / TPOT SLA 的 `tokens/s` 都不可信。
3. **显存核心**：权重固定，KV Cache 随并发与上下文线性膨胀，准入必须按 Token 预算限流。
4. **引擎选型**：默认 vLLM，高前缀复用/结构化输出看 SGLang，NVIDIA 极致性能看 TensorRT-LLM，端侧看 llama.cpp。
5. **降本顺序**：减无效 Token -> 模型分级路由 -> `Prefix Cache` -> 量化（FP8/AWQ）-> 错峰混部。
6. **缓存安全**：`Prefix Cache` 复用需隔离私有前缀；`Semantic Cache` 必须绑定租户/角色/知识库版本。
7. **PD 分离边界**：中小规模先用 Chunked Prefill，大集群且具高速互联再拆 Prefill / Decode 池。

## 四、生产踩坑与面试红线排障清单

| 线上故障现象 | 常见根因 | 第一时间看的监控指标 | 最小止血动作 |
| :--- | :--- | :--- | :--- |
| **TTFT 突然飙升** | 排队积压、超长 Prompt 打满 Prefill、离线批任务挤占、Prefix Cache 失效 | `queue_wait_ms`、`prefix_hit_rate`、`prompt_len_p99` | 隔离长请求队列、暂停低优批任务、限制 `max_input_tokens`、检查动态前缀变动 |
| **TPOT 突然飙升** | 并发 batch 过大、长输出拉满 KV 带宽、KV 抢占/重算（Preemption）、量化 Kernel 退化 | `kv_cache_usage`、`num_preemptions`、`itl_p99` | 降低 `max_num_seqs`、截断 `max_tokens`、降级小模型路由、扩容 Decode 副本 |
| **长上下文高并发 OOM** | 权重固定但 KV 随 $B \times S$ 线性膨胀，并发准入只按 QPS 未按 Token 预算 | GPU HBM 占用、KV 块分配失败数 | 准入改为 **Token-budget 限流** + 开启 Chunked Prefill / KV FP8 / 摘要裁剪 |
| **Prefix Cache 命中率归零** | 在 System Prompt 开头插入了实时时间戳、`request_id` 或随机顺序工具列表 | `prefix_cache_hit_rate` | 把动态变量移到 Prompt 末尾，固定 System 与 Tool JSON 键顺序 |
| **Semantic Cache 泄露跨租户答案** | 缓存 Key 仅存 Query 向量，未绑定 `tenant_id / role / kb_version` | 跨租户内容审计告警 | 强制复合键隔离，知识库更新触发版本号失效，敏感接口禁用语义缓存 |
| **量化上线后业务指标悄悄下滑** | 上线前只看 PPL，未测 JSON Schema、长文引用与数学推理 | `schema_pass_rate`、业务回归集 | 补齐效果/性能/稳定性三类门禁，回滚 FP8 或切回 BF16 |

::: details 进阶深挖：60 秒模拟面试高分作答模板
**面试官**：“线上大促期间，对话服务 P95 TTFT 从 600 ms 突然飙到 4.5 s，但 TPOT 变化不大，你怎么排查和止血？”

- **先定性（10s）**：“TTFT 飙升而 TPOT 稳定，说明瓶颈主要在 **排队队列或 Prefill 阶段**，而不是 Decode 显存带宽。”
- **四步排查（20s）**：“第一看网关与引擎的 `queue_wait_ms`，区分是流量突增排队还是单次 Prefill 变慢；第二看 `prompt_len` 分布，确认是否涌入超长文档请求或离线批任务挤占在线池；第三看 `prefix_cache_hit_rate`，排查刚发布的 Prompt 是否把时间戳/动态变量放进了前缀头部；第四看 GPU 计算利用率和节点健康，排除单卡降频或副本掉线。”
- **分级止血（20s）**：“先保核心在线 SLA：切走/暂停离线批任务、把超长 Prompt 路由到独立长文池、对非核心流量降级小模型或收紧 `max_input_tokens`；若是刚发布的模板破坏了缓存则立即回滚 Prompt。”
- **长效防复发（10s）**：“补上 Token-budget 准入控制、开启 Chunked Prefill 防止长 Prefill 阻塞短请求，高负载场景评估 PD 分离独立扩缩 Prefill 池。”
:::

## 五、延伸阅读与关联实验

- **主线与实验**：[L4-05 推理优化与容量规划](/learn/l4-mastery/05-inference-and-capacity) | [L4-06 高可用网关与 FinOps](/learn/l4-mastery/06-reliability-observability-finops) | [Lab 05 网关与 Judge 校准](/labs/lab05-production-gateway-eval)
- **推理深度专题**：[推理优化与部署](/inference/inference-optimization) | [推理框架对比](/inference/serving-frameworks) | [推理性能压测](/inference/inference-benchmark) | [KV Cache 专题](/inference/kv-cache) | [量化实战](/inference/quantization) | [投机解码](/inference/speculative-decoding) | [推理时算力扩展](/inference/test-time-scaling)
- **生产 Playbook**：[Prefix Cache 生产手册](/interview/llm-prompt-prefix-cache-production-playbook) | [量化生产验证手册](/interview/model-quantization-production-validation-playbook) | [流量准入与过载控制](/interview/llm-traffic-admission-overload-control-playbook)

## 六、高频面试追问

**Q1：一份可信的推理压测报告必须包含哪些字段？**  
至少写全六组上下文：模型精确版本与量化格式、引擎版本与关键参数（`tp/pp/chunked_prefill/prefix_cache`）、硬件型号与互联、**输入输出长度分布**（不只是均值）、到达模式（恒定并发 vs Poisson 到达）、以及分位数结果（TTFT / TPOT / E2E 的 P50/P95/P99、Goodput、错误率、KV 占用、抢占次数与单百万 Token 成本）。只报“某卡 3000 tok/s”没有工程参考价值。

**Q2：Chunked Prefill 解决什么问题？**  
当一个 32K 长 Prompt 进入引擎做 Prefill 时，可能独占 GPU 算力数百毫秒到数秒，导致同批正在 Decode 的所有在线请求出现严重“卡顿毛刺”（ITL 飙升）。Chunked Prefill 把长 Prefill 切成固定 Token 块（如 512/2048），与当前 Decode batch 混合调度，既平滑了 TPOT 尾延迟，又利用 Decode 的空余算力提升了硬件利用率。

**Q3：什么是 PD 分离（Prefill-Decode Disaggregation），什么规模才值得上？**  
Prefill 是 Compute-bound、Decode 是 Memory-bound，混部在同一 GPU 节点会导致互相干扰且无法针对性扩缩（且两者最优并行策略不同）。PD 分离把 Prefill 与 Decode 拆到独立实例池，Prefill 算完后通过 RDMA / NVLink / 高速网络把 KV Cache 传给 Decode 实例。**前提条件**：集群规模较大、长输入高并发干扰严重、且具备高速低延迟节点互联；中小流量（几张到十几张卡）先用 Chunked Prefill + Prefix Cache 性价比更高，避免引入 KV 传输延迟和运维复杂度。

**Q4：投机解码（Speculative Decoding）为什么严格不掉精度，什么时候反而变慢？**  
用小草稿模型（或 MTP / Medusa / Eagle 头）连续猜出 $k$ 个 Token，大模型**一次前向并行验证**这 $k+1$ 个位置，按概率比做拒绝采样并在拒绝处从修正分布重采样，数学上保证输出分布与大模型单步采样完全一致。**变慢场景**：高并发大 batch 下 GPU 已从 Memory-bound 转向 Compute-bound，验证额外 $k$ 个 Token 直接增加计算耗时；或草稿与目标模型领域分布差异大导致接受率 $\alpha$ 过低。

**Q5：为什么 output token 在 API 定价里通常比 input token 贵 3 到 5 倍？**  
Input token 在 Prefill 阶段可一次性并行吃满 Tensor Core；Output token 必须自回归串行生成，每吐出 1 个 Token 都要把完整权重与不断增长的 KV Cache 从 HBM 搬运一遍，占用 GPU 驻留时间与显存带宽远高于输入阶段。带隐式长思考的推理模型还要把不可见的 `reasoning_tokens` 一并计入输出账单。

**Q6：API 采购 vs 自建 GPU 集群，除了单价还有哪些决定性维度？**  
用 TCO + 非功能约束综合判断。**偏向 API**：日均/峰值利用率低（潮汐明显）、需要前沿闭源旗舰能力、流量尚在验证期、缺少 7x24 Infra 运维团队；**偏向自建**：数据合规要求严格不出域、流量大且全天平稳（可利用夜间离线任务填谷把利用率推高至 $60$%+）、深度依赖私有 LoRA 或定制解码/SLA。生产常见终态是**混合架构**：平稳基线与敏感流量走自建，突发洪峰与超难长尾走 API。

**Q7：PagedAttention 和 RadixAttention 的核心区别是什么？**  
PagedAttention（vLLM）解决的是**KV 显存碎片与动态分配**，像操作系统虚拟内存分页一样把 KV 切固定块按需映射；RadixAttention（SGLang）在此基础上引入**基数树（Radix Tree）+ LRU 淘汰**自动索引历史请求的 KV 块，即使请求已结束也保留可复用前缀，能更细粒度地命中多轮对话、树状分支与 Few-shot 共享前缀（现代 vLLM 的 APC 也已提供哈希块级前缀缓存）。

**Q8：Self-Consistency / Best-of-N 等 test-time scaling 线上怎么控成本？**  
禁止全量请求固定开大 $K$。采用四重控制：先做难度路由（简单题 $K=1$，高难题才升 $K$）；对可投票任务启用**提前停止**（当第二名拿满剩余票也追不上第一名时立即终止）；多条采样复用同一 `Prefix Cache` 只付一次 Prefill；仅对存在确定性 Verifier（单测/SQL/符号校验）的高价值任务启用 BoN，实时低价值聊天默认关闭。

**Q9：W4A16 与 FP8（W8A8）在 H100 上怎么选？**  
在 H100 / H200 等原生支持 FP8 Tensor Core 的硬件上，中大并发在线服务通常优先 **FP8（W8A8）**，因为 Prefill 算力与 Decode 带宽双收益、量化掉点极小；当单卡显存极紧（例如想把 70B 压进更少卡数）且并发 batch 偏小、纯受限于 HBM 带宽时，**W4A16（AWQ）** 显存减半更具性价比。

**Q10：为什么 Reasoning Model 的线上成本容易突然失控，怎么治理？**  
长思考模型在遇到模糊提问、死胡同逻辑或对抗样本时，可能输出数千甚至上万 `reasoning_tokens`，把单次延迟和账单放大 10 倍。治理手段包括：在网关层配置 `reasoning_effort` 动态分级（简单题 low / 难题 high）、硬性限制 `max_completion_tokens`、为每租户设置 Token 预算熔断、以及将确定性子步骤抽离给非推理小模型执行。

**Q11：如何做在线/离线推理混部来拉高 GPU 利用率，同时不伤在线 SLA？**  
利用在线流量的昼夜潮汐，在低谷期调度评测、文档摘要、批量标注与合成数据任务填谷。隔离底线是：入口网关强制区分 `priority=realtime / batch`；在线队列始终享有抢占权，当在线 P95 TTFT 或 KV 占用逼近阈值（如 $70$%）时自动限流或暂停批任务派发；批任务单独走异步 Batch API 接口不占同步连接池。

**Q12：模型量化上线前，除了 PPL 还要跑哪三类门禁？**  
第一**效果门禁**：真实业务 `Golden Dataset`、严格 JSON Schema 通过率、长上下文 NIAH/引用准确率、安全拒答与对抗样本；第二**性能门禁**：同长度分布与到达率下的 TTFT / TPOT 分位数与 Goodput 净收益；第三**稳定性门禁**：长时间压测下的显存泄漏、NaN/乱码率、极端长短混合并发与一键回滚演练。
