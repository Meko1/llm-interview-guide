---
title: "投机解码（Speculative Decoding）：无损拒绝采样、EAGLE-3、MTP 与工程边界"
stageId: l4-mastery
trackRole: deep-dive
order: 194
difficulty: 进阶
readingTime: 25 分钟
updated: "2026-12"
prerequisites:
  - text: 解码与采样策略
    link: /basics/decoding
  - text: GPU 与硬件基础
    link: /inference/gpu-hardware
  - text: 推理性能压测与服务化指标
    link: /inference/inference-benchmark
outcomes:
  - 能够完整推导投机采样的拒绝采样（Rejection Sampling）公式，严格证明其输出分布与目标模型完全等价
  - 能够计算期望单轮接收 Token 数、有效加速比以及正收益门槛公式
  - 能够准确区分独立草稿模型、Medusa、EAGLE-1/2/3、DeepSeek MTP 与 N-Gram/PLD 的架构与显存权衡
  - 能够判断何时应关闭投机解码（大 Batch Compute-Bound、高温创意、OOD 分布偏移）
---

# 投机解码（Speculative Decoding）

::: tip 对应主线章节
从全局推理加速与低延迟 SLA 架构定位投机解码（对比量化、KV Cache 与 PD 分离），请见 **[L4-05 推理优化与容量规划](/learn/l4-mastery/05-inference-and-capacity)**。
:::

> **定位与姊妹页分工**：本页聚焦 **投机解码的无损数学证明、期望加速比建模、主流算法家族（Draft Model / Medusa / EAGLE-3 / MTP / PLD）与生产启用边界**。常规采样参数（Temperature / Top-P / Min-P）见 [解码与采样策略](/basics/decoding)；硬件算术强度 Roofline 原理见 [GPU 与硬件基础](/inference/gpu-hardware)；DeepSeek MTP 训练侧设计见 [DeepSeek 专题](/models/deepseek) 与 [预训练流程](/pretraining/pretrain)。

## 一、2025-2026 现状校准：为什么单步能“免费”多验 5 个 Token

在低并发 Decode 阶段，GPU 处于极度 **Memory-Bound** 状态（H100 BF16 Roofline 拐点约 `295` tokens）。把 70B 权重从 HBM 读进寄存器一次，**顺手算 1 个 token 的前向**和**并行算 5–8 个候选 token 的前向**，耗时几乎完全相同。

**投机解码（Speculative Decoding）的本质，就是用 Decode 阶段原本闲置的 Tensor Core 算力去换取更少的 HBM 权重读取次数，且在数学上保证 100% 无损（输出分布严格不变）。**

2025–2026 年生产生态已从“额外维护一个小 Draft Model（词表易不匹配、部署繁琐）”收敛为三条高 ROI 主流路线：
1. **EAGLE-3（特征层轻量自回归 + 动态树验证）**：在 vLLM / SGLang 上成为通用加速主力，单卡低并发下常见 **2.0×–3.8×** 加速（视任务与温度而定）。
2. **原生 MTP（Multi-Token Prediction，如 DeepSeek-V3/R1 / Qwen3-Next）**：预训练阶段自带预测 `t+2` 及后续 token 的轻量模块，推理时**零额外训练直接复用为投机草稿头**，天然对齐分布与词表。
3. **PLD / N-Gram / Suffix Cache（零模型检索草稿）**：代码编辑、RAG 摘录、多轮文档修改等输入输出高度重叠场景，零显存开销、即插即用，常见 **1.4×–2.5×** 加速。

## 二、核心数学证明：为什么投机采样 100% 无损

设目标大模型分布为 $p(x)$，草稿模型分布为 $q(x)$（均已施加相同的 temperature / top-p 截断）。对草稿模型依次提出的第 $i$ 个候选 token $x_i \sim q_i(\cdot)$，大模型并行前向一次即可同时拿到 $p_1, p_2, \dots, p_K, p_{K+1}$。

逐位执行**修正拒绝采样（Modified Rejection Sampling）**：
1. 采样 $u \sim \text{Uniform}(0, 1)$；
2. 若 $u \le \min\!\left(1, \frac{p(x)}{q(x)}\right)$，**接受 $x$**；
3. 否则**拒绝 $x$**（丢弃 $x_i$ 及之后所有草稿），并从**残差归一化分布** $p'(x)$ 中重采样 1 个修正 token 后立刻结束本轮：

$$p'(x) = \text{norm}\!\Big(\max\big(0,\; p(x) - q(x)\big)\Big) = \frac{\max(0, p(x) - q(x))}{\sum_v \max(0, p(v) - q(v))}$$

4. 若全部 $K$ 个草稿均被接受，免费从大模型已顺便算出的 $p_{K+1}$ 采样 1 个 **Bonus Token**（单轮最多产出 $K+1$ 个 token，最少也保证产出 **1 个** token，永不死循环）。

**无损等价性证明（3 行直觉）**：对任意词表 token $x$，它被最终输出的概率 = `被直接接受的概率` + `发生拒绝后从 p'(x) 重采到 x 的概率`：
- 直接接受概率：$q(x) \cdot \min\!\big(1, \frac{p(x)}{q(x)}\big) = \min(p(x), q(x))$；
- 总拒绝概率：$1 - \sum_v \min(p(v), q(v)) = \sum_v \max(0, p(v) - q(v))$（正好消掉 $p'(x)$ 的分母）；
- 两者相加：$\min(p(x), q(x)) + \max(0, p(x) - q(x)) \equiv p(x)$。证毕。

### 期望接收长度与正收益门槛

设平均单 token 接受率为 $\alpha \in (0, 1)$，每次草拟 $K$ 个 token。假设各步近似独立，本轮期望产出 token 数（含最后 1 个修正/Bonus token）为：

$$\mathbb{E}[L] = \sum_{j=0}^{K} \alpha^j = \frac{1 - \alpha^{K+1}}{1 - \alpha}$$

设草稿模型单步耗时与目标模型单步验证耗时之比为 $c = T_{\text{draft}} / T_{\text{verify}}$，则墙钟加速比为：

$$\text{Speedup}(K, \alpha, c) \approx \frac{\mathbb{E}[L]}{K \cdot c + 1} = \frac{1 - \alpha^{K+1}}{(1 - \alpha)(K c + 1)}$$

例如 $K=5, \alpha=0.80, c=0.05$：$\mathbb{E}[L] = (1 - 0.8^6)/0.2 = 3.69$ tokens，耗时因子 $5 \times 0.05 + 1 = 1.25$，理论净加速 **`2.95×`**；若高温创意导致 $\alpha=0.30$：$\mathbb{E}[L] = 1.43$，净加速骤降至 **`1.14×`**（再叠验证开销与 KV 碎片甚至**倒挂变慢**）。

## 三、主流算法家族全景对比

| 算法家族 | 草稿来源 | 需独立同词表小模型 | 额外显存 | 典型低并发加速比 | 核心优缺点 |
| --- | --- | --- | ---: | ---: | --- |
| **独立 Draft Model** | 同族小模型（如 0.5B 辅 72B） | 是（必须同词表） | 中 | 1.8×–2.8× | 实现直观，但需双模型 KV 管理与蒸馏对齐（DistillSpec） |
| **Medusa** | 主干顶层挂 $K$ 个并行 MLP 头 | 否 | 极低 | 1.8×–2.6× | 头之间**条件独立**（缺自回归依赖），长 $K$ 接受率衰减快 |
| **EAGLE-1 / 2** | 轻量 1 层 Transformer 在**特征层**自回归 | 否 | 低（~2–5%） | 2.2×–3.3× | 共享 Embedding 与 LM Head；EAGLE-2 引入动态置信度草稿树 |
| **EAGLE-3** | **融合多层隐藏特征**直接预测 token（Training-time test） | 否 | 低（~3–6%） | **2.5×–4.0×** | 突破特征预测误差累积，数据越多收益越稳，SGLang/vLLM 主力 |
| **原生 MTP 头** | 预训练自带的多 Token 预测模块 | 否 | **极低（自带）** | 1.6×–2.5× | DeepSeek-V3/R1 原生集成，**零额外后训成本**，分布最贴合 |
| **PLD / N-Gram / Suffix** | 从 Prompt / 历史中检索匹配后缀 | 否 | **0** | 1.3×–2.5× | 仅对代码修改、RAG 引用、编辑类高重叠任务极有效 |
| **REST** | 外部大型代码/文本语料检索库 | 否 | 仅 CPU 内存 | 1.4×–2.0× | 零 GPU 草稿开销，适合固定领域模板输出 |

> **Tree Attention（树状并行验证）**：单条链式草稿只要第 2 个 token 猜错，第 3–5 个全作废。SpecInfer / Medusa / EAGLE-2/3 在每个位置保留 Top-B 个分支组成一棵小树（例如共 16–60 个候选节点），通过**定制树形因果注意力掩码**让目标模型在**单次前向中并行验证整棵树**，选出最长被接受路径，大幅抬高 $\mathbb{E}[L]$。

## 四、可运行验证脚本：无损拒绝采样分布检验与加速比计算

```python
import random

def speculative_sample_one_step(
    p: list[float], q: list[float], rng: random.Random
) -> tuple[int, bool]:
    """单步修正拒绝采样：严格保证输出 token 的边际分布等于 p。"""
    vocab = len(p)
    x = rng.choices(range(vocab), weights=q, k=1)[0]
    accept_prob = min(1.0, p[x] / max(q[x], 1e-12))
    if rng.random() <= accept_prob:
        return x, True
    residual = [max(0.0, p[v] - q[v]) for v in range(vocab)]
    return rng.choices(range(vocab), weights=residual, k=1)[0], False

def expected_speedup(alpha: float, k: int, draft_cost_ratio: float, verify_overhead: float = 1.05) -> float:
    """估算投机解码净加速比（verify_overhead 计入 K token 并行验证相对 1 token 的额外延迟）。"""
    exp_tokens = (1.0 - alpha ** (k + 1)) / (1.0 - alpha) if alpha < 1.0 else k + 1
    return exp_tokens / (k * draft_cost_ratio + verify_overhead)

# 1. 蒙特卡洛验证：100,000 次采样后经验分布与目标分布 p 完全吻合
p_target = [0.50, 0.30, 0.15, 0.05]
q_draft = [0.25, 0.45, 0.20, 0.10]  # 故意构造偏差较大的草稿分布
rng = random.Random(42)
counts = [0] * 4
N = 100_000
accepted = 0
for _ in range(N):
    tok, ok = speculative_sample_one_step(p_target, q_draft, rng)
    counts[tok] += 1
    accepted += int(ok)
empirical = [round(c / N, 4) for c in counts]
print("Target p :", p_target)
print("Empirical:", empirical, f"| Empirical alpha={accepted/N:.4f}")

# 2. 不同接受率与 K 下的理论加速比
for a in (0.4, 0.6, 0.8):
    print(f"alpha={a}: K=3 -> {expected_speedup(a,3,0.05):.2f}x | K=5 -> {expected_speedup(a,5,0.05):.2f}x")
```

### 引擎启用示例（SGLang + EAGLE-3 / vLLM + N-Gram）

```bash
# 1. SGLang 启用 EAGLE-3 动态树投机解码
python3 -m sglang.launch_server \
  --model-path meta-llama/Llama-3.1-8B-Instruct \
  --speculative-algorithm EAGLE3 \
  --speculative-draft-model-path yuhuili/EAGLE3-LLaMA3.1-Instruct-8B \
  --speculative-num-steps 5 \
  --speculative-eagle-topk 8 \
  --speculative-num-draft-tokens 32

# 2. vLLM 零模型 N-Gram (PLD) 投机解码（适合 RAG/代码改写）
vllm serve Qwen/Qwen2.5-32B-Instruct-FP8 \
  --speculative-config '{"method":"ngram","num_speculative_tokens":5,"prompt_lookup_max":4}'
```

## 五、生产踩坑与何时应该关闭（排障表）

| 现象 | 常见根因 | 监测指标 | 修复方案 |
| --- | --- | --- | --- |
| **高并发（batch > 64）时开了投机反而吞吐降 25%** | Batch 已跨过 Roofline 拐点进入 **Compute-Bound**，验证被拒绝的草稿 token 纯属浪费 FLOPs | `goodput` vs `batch_size` 对比、`spec_decode_efficiency` | **动态自适应关闭**：并发高于阈值时自动绕过草稿，或减小 `K` |
| **代码任务快 2.8×，开放创意写作只有 0.9×** | 高温（`T=0.9`）+ 高熵任务导致接受率 $\alpha < 0.35$ | 按路由/业务切片的 **`mean_acceptance_length`** | 按场景路由开关（代码/JSON/RAG/Agent 开，创意写作关） |
| **领域微调（LoRA/SFT）后投机加速突然腰斩** | 目标模型输出分布偏移，但冻结的通用 EAGLE/Draft 头未同步更新 | 微调前后 $\alpha$ 下降 > 0.15 | 用微调后目标模型生成的 on-policy 轨迹**轻量重训 EAGLE 头**（或改用 MTP/PLD） |
| **验证结果偶发与非投机输出略有差异（贪心下）** | 并非算法有损，而是大 Batch 并行矩阵乘（`batch×K`）与单 token 矩阵乘的 **BF16 浮点累加舍入顺序差异** | `temperature=0` 下 top-1/top-2 logit 极接近（差 < 1e-3） | 属正常浮点非结合性现象；用统计分布一致性而非逐字符强等验收 |
| **与结构化输出（FSM 约束解码）混用报错或掉速** | 草稿阶段未同步施加 Grammar 掩码，草拟出非法 JSON token 被 100% 拒绝 | 约束解码请求 $\alpha$ 异常偏低 | 升级支持 Grammar + Speculative 联动的引擎版本，或对草稿头同步 mask |

::: details 投机解码 vs 量化 vs PD 分离：如何组合？
三者作用于正交维度，**在低–中并发实时交互场景（如 Coding Agent、语音 Agent）可以叠加**：1）`FP8 / AWQ` 缩短单次权重读取耗时 $T_{\text{verify}}$；2）`PD 分离` 防止长 Prefill 打断 Decode 批；3）`EAGLE-3 / MTP` 在 Decode 池并发尚低于 Compute-Bound 拐点时，把单用户 TPOT 再砍掉 **50%–65%**（例如从 28ms 压到 11ms，接近 90 tok/s 丝滑体验）。但如果是追求极限单位成本的**离线大 Batch 批处理**，直接拉大 Batch 吃满算力即可，**不要开投机解码**。
:::

## 六、延伸阅读

- [解码与采样策略](/basics/decoding)：Temperature、Top-P、Min-P 与分布截断
- [推理性能压测与服务化指标](/inference/inference-benchmark)：如何用 Pareto 曲线评估投机开关收益
- [DeepSeek 模型专题](/models/deepseek)：DeepSeek-V3/R1 原生 MTP 模块设计
- [推理时算力扩展](/inference/test-time-scaling)：投机解码与长思维链 / Best-of-N 结合

## 七、高频面试追问

**Q1：如果面试官让你白板证明“投机解码是数学无损的”，最关键的两步是什么？**
第一步写出接受概率 $\min(1, p(x)/q(x))$，算出直接接受 $x$ 的概率为 $q(x)\min(1, p(x)/q(x)) = \min(p(x), q(x))$；第二步写出拒绝后的残差重采样分布 $p'(x) = \max(0, p(x)-q(x)) / Z$，指出**总拒绝概率 $1 - \sum_v \min(p(v), q(v))$ 恰好等于分母 $Z = \sum_v \max(0, p(v)-q(v))$**；两者相加 $\min(p,q) + \max(0, p-q) = p(x)$，对任意词表项严格相等。

**Q2：为什么大 Batch 高并发在线服务里，投机解码往往不但不赚反而亏吞吐？**
投机解码赚的是 **Memory-Bound 下闲置的 Tensor Core 算力**。当并发 Batch 已经大到跨过硬件 Roofline 拐点（进入 Compute-Bound）时，GPU 已经没有免费算力了；此时草拟 $K$ 个 token 若只接受了其中 3 个，那被丢弃的 $K-3$ 个 token 加上草稿模型自身消耗的 FLOPs 全是净浪费，直接拖低整个集群的 token/s/GPU。所以**投机解码本质是“用多余算力换低延迟（降 TPOT）”的工具**。

**Q3：EAGLE 系列为什么比 Medusa 接受率更高、加速更明显？**
Medusa 在目标模型最后一层特征上挂 $K$ 个独立 MLP 头同时猜 $t+1, t+2, \dots, t+K$，猜 $t+2$ 时**不知道 $t+1$ 到底采样了什么**，在稍有不确定性的位置（如“他买了 [苹果/香蕉]”）联合概率迅速崩塌；EAGLE 在轻量 1 层 Transformer 中**把已采样的 token 嵌入与隐藏特征拼接做自回归预测**，保留了前后 token 的条件依赖，因此接受率高得多（EAGLE-3 更进一步融合多层特征直接预测 token 消除特征误差累积）。

**Q4：假设 `temperature = 0`（贪心解码），投机解码的验证规则怎么简化？**
贪心解码时 $p(x)$ 与 $q(x)$ 都是 one-hot 分布，拒绝采样退化为**逐位精确比对**：只要草稿 $x_i == \arg\max p_i$ 就接受；遇到第一个不等的位置，直接把大模型该位置的 $\arg\max p_i$ 作为修正 token 输出并截断后续草稿。

**Q5：在 RAG 客服或 Coding Agent 编辑代码场景，你首选哪种投机解码？**
优先测 **PLD / N-Gram（甚至零成本先开）** 或 **原生 MTP（若模型自带）**，因为代码局部修改和 RAG 摘录往往有大量与上下文完全一致的连续子串，零显存零训练即可拿到 1.4×–2.2× 提速；如果追求全场景（含纯新写代码、长推理思考）极限低延迟且 GPU 算力有富余，再上 **EAGLE-3**。
