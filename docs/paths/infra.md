---
title: "推理与 Infra 路线"
description: "从显存账本到调度与性能实验，准备大模型推理工程面试。"
---

# 推理与 Infra 路线

从一份请求长度和并发分布出发，先算这台机器能装下什么，再解释服务在何处排队。适合熟悉 Linux、GPU 基本概念和服务部署的读者。没有 GPU 时也可以完成容量估算，在报告里标明哪些数值仍待实测。

::: tip 联动系统主线与动手实验
推荐配合 **[L4-05 推理优化、KV Cache 与容量规划](/learn/l4-mastery/05-inference-and-capacity)** 与 **[推理 SLO 账本](/inference/slo-goodput)** 做交互式显存与吞吐复算。
:::

| 阶段 | 阅读 | 可验证产出 | 面试检验 |
| --- | --- | --- | --- |
| 显存账本 | [KV Cache](/inference/kv-cache)、[GPU 硬件](/inference/gpu-hardware) | 权重、KV、运行时保留与碎片的预算 | GB 与 GiB 为什么不能混用？ |
| 算子与带宽 | [Attention](/basics/attention)、[FlashAttention](/advanced/flash-attention) | Prefill / Decode 的瓶颈假设 | IO 优化是否降低了注意力算术复杂度？ |
| 引擎与调度 | [推理框架](/inference/serving-frameworks)、[推理优化](/inference/inference-optimization) | 前缀缓存、并发、排队与公平性的设计记录 | 吞吐变高为什么 TTFT 可能变差？ |
| 性能实验 | [推理 Benchmark](/inference/inference-benchmark)、[量化](/inference/quantization) | 固定模型与长度分布的压测报告 | 如何排除缓存命中和请求分布的干扰？ |

建议四周完成。每周既保留结果也保留失败：OOM、队列积压、性能退化和量化误差都应有定位路径。

## 自测与卡点

能解释 TTFT、TPOT、吞吐和尾延迟各自衡量什么；能复算 GQA 的 KV 占用；能说明某个优化在哪类负载下会失效。没有同一负载的基线，不引用别人的倍数作为本服务收益。
