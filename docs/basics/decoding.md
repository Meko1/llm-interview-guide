---
title: "解码与采样策略详解"
stageId: l1-starter
trackRole: deep-dive
order: 107
difficulty: 基础
readingTime: 16 分钟
updated: "2026-12"
prerequisites:
  - text: L1 心智模型：LLM 如何工作
    link: /learn/l1-starter/01-mental-model
  - text: 首次 API 调用与流式输出
    link: /learn/l1-starter/03-first-api-streaming
  - text: 从 Logits 到损失：Softmax、交叉熵与困惑度
    link: /basics/logits-loss
outcomes:
  - 掌握 Temperature、Top-K、Top-P、Min-P 与四类重复惩罚的数学作用顺序与参数边界
  - 理解推理模型禁止贪心解码与 `temperature=0` 跨 batch 波动（Batch Invariance）的工程根因
  - 能够编写可运行的数值稳定采样管线，并按任务类型配置可复现的解码策略
---

# 解码与采样策略详解

> 模型每一步在词表上输出未归一化的 logits 向量，“如何从这个分布里选出下一个 token”就是解码策略。本页聚焦推理期选词算法、约束解码与批处理不变性；训练侧损失函数与数值稳定性见 [Logits 与损失](/basics/logits-loss)，Schema 契约工程见 [结构化输出详解](/engineering/structured-output)。

## 一、问题定义与 2025-2026 现状校准

解码层位于 `LM Head` 输出之后、tokenizer detokenize 之前。它**不修改模型权重**，只通过重塑分布、截断候选集、施加惩罚或硬掩码来决定最终生成的 token ID 序列。在自回归生成中，第 $t$ 步的采样选择会立刻进入第 $t+1$ 步的条件上下文 $x_{\le t}$，因此单步微小差异可能沿序列指数级放大。

结合 2025-2026 年生产实践，四个认知必须更新：

1. **长 CoT 推理模型不适用贪心解码**：在 DeepSeek-R1、QwQ 等经 RLVR 训练的推理模型上，设置 `temperature=0` 极易诱发长链复读循环并偏离 RL 采样训练分布。主流官方基线已转向中等温度（如 `temperature=0.6`、`top_p=0.95`）配合多次采样评测（`pass@k` / 多数投票）。
2. **Min-P 成为高温度场景的稳健默认值**：传统 `top_p` 在高温度平坦分布下会放行大量低质量长尾词；`min_p` 锚定最高概率 token 的相对比例，已在 vLLM、SGLang、llama.cpp 中原生支持。
3. **约束解码进入低开销时代**：借助 XGrammar、llguidance 与 Outlines 的预编译上下文无关文法（CFG）/ 有限状态机（FSM）位掩码与 jump-forward 技术，结构化 JSON/正则约束的单步 CPU 掩码开销已压至亚毫秒级，成为生产 `Output Contract` 的底层支柱。
4. **`temperature=0` 默认不保证跨请求完全复现**：2025 年社区对 LLM 推理非确定性的系统剖析表明，主要元凶并非 GPU 随机数，而是动态连续批处理（Continuous Batching）改变归约切分顺序导致的**批处理非不变性（Batch Non-Invariance）**；vLLM 等引擎已引入 `VLLM_BATCH_INVARIANT=1` 选项以支持严格回归评测与 RL 在线训练对齐。

## 二、核心机制、架构与选型对比

### 2.1 标准采样流水线的执行顺序

不同推理引擎的默认顺序略有差异，但在主流实现（如 vLLM / Hugging Face Transformers）中，推荐按以下逻辑依次变换 logits 向量 $z \in \mathbb{R}^{V}$：

1. **重复/频率/存在惩罚**：基于已生成历史 token 计数 $c_i$ 调整原始 $z_i$。
2. **约束解码掩码（FSM / CFG）**：将当前语法状态下的非法 token 置为 $-\infty$。
3. **温度缩放（Temperature）**：$z'_i = z_i / T$，随后经数值稳定 softmax 得到概率 $p_i$。
4. **候选集截断（Top-K / Top-P / Min-P）**：保留合法子集并重新归一化。
5. **选词（Argmax 或多项式采样）**：确定性取最大值，或按归一化分布采样。

### 2.2 确定性解码与随机采样算子

| 策略类别 | 核心数学规则 | 候选集是否自适应 | 主要优势 | 典型缺陷 |
| --- | --- | --- | --- | --- |
| Greedy（贪心） | $\arg\max_i z_i$ | 固定为 1 | 延迟最低、逻辑简单 | 局部最优陷阱、长文本重复退化 |
| Beam Search（束搜索） | 保留 $B$ 条 $\frac{\sum \log p(x_t)}{L^\alpha}$ 最高序列 | 固定为 $B$ 条路径 | 适合翻译、ASR 等窄输出空间 | 开放生成易产生枯燥套话（文本退化） |
| Temperature | $p_i = \frac{\exp(z_i/T)}{\sum_j \exp(z_j/T)}$ | 否（全词表重塑） | 连续控制熵大小，不改变排序 | 单独调高 $T$ 仍会采到极低概率噪声词 |
| Top-K | 仅保留概率最高的 $K$ 个 token | 否（固定 $K$ 个） | 实现极简、封顶尾部噪声 | 分布尖锐时引入垃圾词，平坦时误砍合理词 |
| Top-P（Nucleus） | 最小集合 $S$ 满足 $\sum_{i \in S} p_i \ge p$ | 是（按累积概率） | 确定时候选少、犹豫时候选多 | 高温度下分布过平，$S$ 膨胀引入低质词 |
| Min-P | 保留满足 $p_i \ge p_{\min} \cdot \max_j p_j$ 的 token | 是（锚定最高概率） | 高温度下兼顾创造性与下限 | 若最高概率极低，仍需配合 $p_{\min}$ 上下界 |

关于 **Beam Search 与文本退化（Text Degeneration）**：Holtzman 等人的经典结论是“高概率不等于高质量”。人类自然语言的信息熵随语境起伏，而束搜索强行最大化全局联合概率，往往产出高频、安全、重复的模板句，且在 $B$ 路并行下带来约 $B$ 倍 KV Cache 显存开销，因此在通用对话与 Agent 场景中基本被采样法取代。

### 2.3 四类去重复惩罚机制

设 token $i$ 在已生成上下文中出现次数为 $c_i$，指示函数 $\mathbb{I}[c_i > 0]$ 表示是否出现过：

| 参数 | 数学变换（作用于 logits $z_i$） | 惩罚性质 | 适用场景与副作用 |
| --- | --- | --- | --- |
| `repetition_penalty` ($\theta > 1$) | $z_i > 0$ 时 $z_i / \theta$；$z_i < 0$ 时 $z_i \cdot \theta$ | 乘性、一次性 | 简单直接；必须区分正负号，过大易误伤引号与常见虚词 |
| `frequency_penalty` ($\alpha_f$) | $z_i \leftarrow z_i - \alpha_f \cdot c_i$ | 加性、按频次累计 | 抑制高频死循环；推理链重复关键数字或代码变量时须调低 |
| `presence_penalty` ($\alpha_p$) | $z_i \leftarrow z_i - \alpha_p \cdot \mathbb{I}[c_i > 0]$ | 加性、一次性扣减 | 鼓励引入新概念/换话题，不惩罚后续合理复现 |
| `no_repeat_ngram_size` ($n$) | 禁止已出现的 $n$-gram 尾词（置 $-\infty$） | 硬约束 | 强力阻断短语复读；极易误伤专有名词、API 路径与 JSON 键名 |

### 2.4 进阶解码范式速览

- **约束解码（Constrained Decoding）**：正则表达式编译为 FSM，JSON Schema / SQL / 自定义 DSL 编译为下推自动机（CFG），每步将非法 token 掩码置为 $-\infty$。注意过度死板的语法约束可能轻微影响推理质量，常见做法是允许先输出自由推理字段（或 `reasoning_content`），再约束最终结构化字段。
- **投机解码（Speculative Decoding）**：用小模型或 MTP 头一次起草 $K$ 个 token，大模型单次前向并行校验，并通过拒绝采样（Rejection Sampling）保证输出分布与目标大模型**数学严格等价**。它是无损加速手段，详见 [投机解码](/inference/speculative-decoding)。
- **对比解码（Contrastive Decoding）**：利用 `大模型 logits - 小模型 logits` 放大强模型优势、抵消小模型也会犯的重复与套话倾向；推理期开销需维护双模型前向。
- **采样级 Test-Time Scaling**：Best-of-N（采样 $N$ 条并用奖励模型/验证器筛选）、Self-Consistency（多条 CoT 多数投票），用推理期采样算力换取准确率，详见 [Test-Time Scaling](/inference/test-time-scaling) 与 [推理模型](/advanced/reasoning-models)。

### 2.5 任务类型参数速查表

| 任务场景 | Temperature | Top-P | Min-P | Frequency Penalty | 核心说明 |
| --- | ---: | ---: | ---: | ---: | --- |
| 事实抽取 / 分类 / 路由 | 0.0 ~ 0.2 | 1.00 | 0.00 | 0.0 | 追求确定与稳定；配合 `Prompt Contract` |
| 结构化 JSON / Tool Calling | 0.0 ~ 0.2 | 0.95 | 0.00 | 0.0 | 启用 FSM/CFG 约束解码；禁强重复惩罚 |
| 单次代码生成 / 补全 | 0.0 ~ 0.3 | 0.95 | 0.00 | 0.0 | 代码标识符天然高频复用，慎用惩罚项 |
| 多候选代码（`pass@k`） | 0.6 ~ 0.8 | 0.95 | 0.05 | 0.0 | 采样 $N$ 份经单元测试 Harness 过滤 |
| 翻译 / 忠实摘要 | 0.1 ~ 0.3 | 0.90 | 0.00 | 0.0 | 窄分布任务也可用小宽度 Beam Search |
| 创意写作 / 头脑风暴 | 0.8 ~ 1.1 | 0.92 | 0.08 | 0.2 | 高温度下优先 `min_p` 截断噪声长尾 |
| 长 CoT 推理模型 | 0.5 ~ 0.7 | 0.95 | 0.00 | 0.0 | **避免贪心**；评测采用多次采样均值 |

## 三、可运行代码 / 配置样例或量化算例

下面给出零第三方依赖的 Python 3 完整采样管线，覆盖符号感知 `repetition_penalty`、频率/存在惩罚、语法掩码、温度缩放、`top_k`、`top_p`、`min_p`，并对比尖锐分布与平坦分布下 `top_p` 和 `min_p` 的候选保留数量。

```python
import math
import random
from collections import Counter
from typing import Iterable, List, Optional, Sequence


def stable_softmax(logits: Sequence[float]) -> List[float]:
    finite = [x for x in logits if math.isfinite(x)]
    if not finite:
        raise ValueError("All logits are masked (-inf); check constrained grammar.")
    max_val = max(finite)
    exps = [math.exp(x - max_val) if math.isfinite(x) else 0.0 for x in logits]
    denom = sum(exps)
    return [e / denom for e in exps]


def apply_penalties(
    logits: Sequence[float],
    generated_ids: Iterable[int],
    repetition_penalty: float = 1.0,
    frequency_penalty: float = 0.0,
    presence_penalty: float = 0.0,
) -> List[float]:
    out = list(logits)
    counts = Counter(generated_ids)
    for tok_id, cnt in counts.items():
        if not (0 <= tok_id < len(out)) or not math.isfinite(out[tok_id]):
            continue
        if repetition_penalty != 1.0:
            # Sign-aware scaling: negative logits must become more negative
            out[tok_id] = (
                out[tok_id] / repetition_penalty
                if out[tok_id] > 0
                else out[tok_id] * repetition_penalty
            )
        out[tok_id] -= frequency_penalty * cnt + presence_penalty
    return out


def sample_next_token(
    raw_logits: Sequence[float],
    generated_ids: Sequence[int] = (),
    allowed_mask: Optional[Sequence[bool]] = None,
    temperature: float = 0.7,
    top_k: int = 0,
    top_p: float = 1.0,
    min_p: float = 0.0,
    repetition_penalty: float = 1.0,
    frequency_penalty: float = 0.0,
    presence_penalty: float = 0.0,
    rng: Optional[random.Random] = None,
) -> tuple[int, List[tuple[int, float]]]:
    logits = apply_penalties(
        raw_logits, generated_ids, repetition_penalty, frequency_penalty, presence_penalty
    )
    if allowed_mask is not None:
        logits = [z if ok else float("-inf") for z, ok in zip(logits, allowed_mask)]

    if temperature <= 0.0:
        best_id = max(range(len(logits)), key=lambda i: logits[i])
        return best_id, [(best_id, 1.0)]

    scaled = [z / temperature if math.isfinite(z) else float("-inf") for z in logits]
    probs = stable_softmax(scaled)
    ranked = sorted(enumerate(probs), key=lambda kv: kv[1], reverse=True)
    ranked = [(i, p) for i, p in ranked if p > 0.0]

    if top_k > 0:
        ranked = ranked[:top_k]

    if 0.0 < min_p <= 1.0 and ranked:
        threshold = min_p * ranked[0][1]
        ranked = [(i, p) for i, p in ranked if p >= threshold]

    if 0.0 < top_p < 1.0 and ranked:
        kept, cum = [], 0.0
        for i, p in ranked:
            kept.append((i, p))
            cum += p
            if cum >= top_p:
                break
        ranked = kept

    total = sum(p for _, p in ranked)
    normed = [(i, p / total) for i, p in ranked]
    chooser = rng or random
    r, acc = chooser.random(), 0.0
    for tok_id, p in normed:
        acc += p
        if r <= acc:
            return tok_id, normed
    return normed[-1][0], normed


if __name__ == "__main__":
    vocab = ["def", "class", "return", "pass", "import", "banana", "xyz", "???"]
    # Compare high-temperature flat logits: top_p=0.9 vs min_p=0.1
    logits_demo = [4.0, 3.6, 2.2, 0.8, 0.5, 0.2, 0.1, 0.0]
    rng = random.Random(42)
    _, kept_top_p = sample_next_token(logits_demo, temperature=1.5, top_p=0.9, rng=rng)
    _, kept_min_p = sample_next_token(logits_demo, temperature=1.5, min_p=0.2, rng=rng)
    print("top_p=0.9 @ T=1.5:", [(vocab[i], round(p, 3)) for i, p in kept_top_p])
    print("min_p=0.2 @ T=1.5:", [(vocab[i], round(p, 3)) for i, p in kept_min_p])
    # Output shows min_p=0.2 cleanly drops noisy tail tokens ("banana", "xyz", "???")
```

**量化算例（`logits = [4.0, 3.6, 2.2, 0.8, 0.5, 0.2, 0.1, 0.0]`，`T = 1.5`）**：

- 缩放后首词 `def` 原始概率约 `0.399`，`class` 约 `0.306`，`return` 约 `0.120`（前三者累计 `0.825`），其余 5 个尾部词合计约 `0.175`（`pass=0.047`、`import=0.039`、`banana=0.032`、`xyz=0.030`、`???=0.028`）。
- 使用 `top_p=0.90` 时，必须纳入 `pass` 与 `import` 才使累积概率跨过 `0.90`（`0.911`），候选扩展到 5 个；若使用常见的 `top_p=0.95`，噪声词 `banana` 与 `xyz` 也会被放行（共 7 个）。
- 使用 `min_p=0.20` 时，截断门槛为 $0.20 \times 0.399 = 0.080$，仅保留 `def`（重归一化 `0.484`）、`class`（`0.371`）、`return`（`0.146`）3 个高置信词，在高温度下仍守住语义下限。

## 四、生产踩坑与线上排障清单

| 线上现象 | 根因定位 | 关键观测指标 | 最小侵入修复 |
| --- | --- | --- | --- |
| `temperature=0` 且固定 `seed`，同一批 `Golden Dataset` 回归分数仍有 0.5% ~ 2% 波动 | 连续批处理改变 batch size 与 Split-KV 归约顺序，导致 BF16 近并列 logits 翻转 | 回归 diff token 首次分叉位置、top1-top2 logit 差值 | 离线回归开启 `VLLM_BATCH_INVARIANT=1` 或固定 batch 大小 + 多次采样报告置信区间 |
| 推理模型输出陷入“让我再检查一次...”无限循环直至打满 `max_tokens` | 对长 CoT 模型误用贪心解码（`T=0`）或过低 `top_p` | 平均输出长度 P99、`finish_reason=length` 占比、n-gram 重复率 | 改为官方推荐 `T=0.6` + `top_p=0.95`，并设置循环检测提前熔断 |
| JSON 输出出现语法错误、丢引号或数字被改写 | 误开启较高 `repetition_penalty`（>1.15）或 `frequency_penalty`（>0.3），惩罚了高频 `"`、`,`、`:` 与数字 | Schema 校验失败率、非法 token 拦截次数 | 结构化任务关闭重复惩罚，启用 XGrammar/CFG 约束解码 |
| 数学/代码推理准确率骤降 | `repetition_penalty` 实现未区分负 logits，把负分除以 $\theta$ 反而抬高了已出现垃圾词的分数 | 采样熵曲线、关键数值 token logprob | 使用符号感知缩放（负值乘 $\theta$），推理任务默认设为 `1.0` |
| 首次带复杂 JSON Schema 的请求 TTFT 飙升数百毫秒甚至数秒 | CFG/FSM 语法状态机在请求热路径同步编译，且未命中语法缓存 | 语法编译耗时 `grammar_compile_ms`、TTFT P99 | 按 Schema hash 预热与 LRU 缓存编译产物，限制正则回溯与递归深度 |
| 约束解码返回 `All logits masked` 或在合法字符上卡死 | JSON Schema 过严（如 `minLength` + 复杂 `pattern`）或与 `stop_token` 冲突 | 引擎 400/500 错误率、单步合法掩码 popcount | 放宽正则为后端二次校验，将复杂业务规则移至后置 Validator + 重试 |

::: details 进阶深挖：为什么 temperature=0 仍不完全确定与 VLLM_BATCH_INVARIANT 原理
IEEE-754 浮点数加法不满足结合律，即 $(a + b) + c \neq a + (b + c)$。在 BF16（仅 7 位尾数）下，舍入误差量级约为 $10^{-3}$。即便单个 CUDA kernel 本身是确定性的（固定输入与固定 grid 产生相同输出），现代推理引擎为了吞吐采用 **Continuous Batching**：

1. **RMSNorm**：不同 batch size 触发不同的 warp/block 并行归约策略。
2. **GEMM（矩阵乘）**：cuBLAS/Triton 会根据矩阵行数 $M$（即当前步 token 总数）动态选择不同的 tile 分块与 Split-K 归约路径。
3. **Attention（FlashAttention）**：根据批内序列长度与并行度动态切换 Split-KV 切分数，导致 `online softmax` 的累加顺序随同批其他请求变化。

当某一步 top-1 与 top-2 token 的 logit 差值小于 $10^{-3}$ 时，哪怕 1 ULP 的归约差异都会翻转 `argmax`，随后通过自回归条件放大为完全不同的整段文本。

启用 `VLLM_BATCH_INVARIANT=1` 后，引擎在 RMSNorm、线性层 MatMul 与 Attention 三个算子上强制使用与 batch size 无关的固定 tile 大小和固定归约顺序。实测代价通常为吞吐下降约 10% ~ 20%，但换来两项关键收益：一是回归评测与审计日志实现比特级可复现；二是在线 RL 训练（PPO/GRPO）中显著降低推理引擎与训练引擎之间的 logprob 漂移（train-infer mismatch）。
:::

## 五、延伸阅读与关联实验

- [从 Logits 到损失：Softmax、交叉熵与困惑度](/basics/logits-loss)：理解训练侧 NLL、LogSumExp 与温度为何只用于推理。
- [结构化输出详解](/engineering/structured-output)：FSM/CFG 约束解码、JSON Schema 与 `Output Contract` 工程落地。
- [投机解码原理与实践](/inference/speculative-decoding)：拒绝采样如何保证草稿加速不破坏目标采样分布。
- [Test-Time Scaling](/inference/test-time-scaling) 与 [推理模型与慢思考](/advanced/reasoning-models)：Best-of-N、Majority Voting 与采样预算分配。
- [手撕代码题解集](/interview/coding-problems)：面试现场高频 Top-K / Top-P / Beam Search 手写题。
- 关联实验：[Lab 01 API 与 Prompt 契约](/labs/lab01-api-and-prompt)、[Lab 02 结构化输出与离线评测](/labs/lab02-structured-eval)。

## 六、高频面试追问

**Q1：`temperature` 和 `top_p` 能同时使用吗？调参时应遵循什么顺序？**
可以，且生产中最常见。`temperature` 先重塑 logits 分布的尖锐度，`top_p` 再截断长尾噪声。调参应**固定一个、微调另一个**，避免同时把两者拉向极端（如 `T=1.5` 配 `top_p=0.99`），否则交互效应导致尾部噪声急剧膨胀。

**Q2：为什么开放式文本生成不用 Beam Search？**
因为**文本退化（Text Degeneration）**与显存开销。Beam Search 目标是最大化序列联合概率，但人类自然语言并非始终走最高概率路径；强行追求高概率会产出枯燥、安全、易重复的套话，且每条请求需维持 $B$ 份 KV Cache 分支。Beam Search 更适合翻译、ASR、短摘要等答案空间收敛的任务。

**Q3：`top_k`、`top_p`、`min_p` 三者如何选型？**
`top_k` 固定候选数量，最不自适应；`top_p` 固定累积概率，随模型确定度动态缩放候选数，是默认主流；`min_p` 锚定最高概率 token 的相对比例，在**高温度（$T \ge 0.8$）下最稳健**，能避免 `top_p` 在平坦分布中放进低质量词。

**Q4：`temperature=0` 加上固定 `seed` 是否保证两次 API 返回完全一致？**
默认不保证。GPU 浮点加法不满足结合律，动态批处理下同 batch 其他请求的增减会改变 GEMM/RMSNorm/Attention 的并行归约顺序，导致近并列 logits 的 `argmax` 翻转；此外 MoE 路由在动态容量下也可能受同批 token 影响。严格复现需要 batch-invariant kernel（如 `VLLM_BATCH_INVARIANT=1`）并锁定模型权重与引擎版本。

**Q5：`frequency_penalty`、`presence_penalty` 与 `repetition_penalty` 有何区别？**
`frequency_penalty` 按出现次数线性累计扣减 logits，专治高频复读循环；`presence_penalty` 只要出现过就扣一次固定值，用于鼓励引入新话题；`repetition_penalty` 是乘性缩放，实现时必须对正负 logits 分别做除法和乘法，否则会把负分抬高。

**Q6：为什么 DeepSeek-R1 等长 CoT 推理模型不建议用贪心解码？**
两点原因：一是长推理链（数千至上万 token）显著放大了贪心解码陷入局部重复循环的概率，一旦复读没有随机性可跳出；二是推理模型在 RLVR 阶段是在采样分布下优化的，贪心解码偏离训练分布。实践中通常设 `T=0.5 ~ 0.7`、`top_p=0.95`，评测时多次采样取平均。

**Q7：线上生成频繁复读，按什么优先级排查？**
先查解码配置：是否误用贪心/超低温度，适当提高 `T` 或启用 `top_p` / `min_p`；次查约束与惩罚：非结构化文本加轻度 `frequency_penalty`（0.1 ~ 0.3）；再查输入上下文：Prompt 模板或 few-shot 示例是否包含高度重复句式，或检索 chunk 未去重；若为微调模型，最后排查 SFT/合成数据中的重复模式与 EOS token 损失掩码是否异常。
