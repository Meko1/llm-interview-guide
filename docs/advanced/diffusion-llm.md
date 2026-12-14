---
title: "扩散语言模型（Diffusion LLM）：离散去噪与并行解码"
stageId: l4-mastery
trackRole: deep-dive
order: 242
difficulty: 进阶
readingTime: 18 分钟
updated: "2026-12"
prerequisites:
  - text: 扩散模型与图像生成
    link: /multimodal/diffusion
  - text: 解码与采样策略
    link: /basics/decoding
  - text: 推理优化与容量规划
    link: /learn/l4-mastery/05-inference-and-capacity
outcomes:
  - 掌握吸收态掩码扩散（Absorbing [MASK]）的前向加噪、1/t 加权 ELBO 与置信度重掩码推理流程
  - 能够用算术强度（Arithmetic Intensity）定量解释 DLM 在小 batch 带宽受限场景下的加速边界
  - 理解纯双向 DLM 丧失标准 KV Cache 的原因，以及块扩散（Block Diffusion）混合架构的工程解法
---

# 扩散语言模型（Diffusion LLM）：离散去噪与并行解码

> **定位与姊妹页分工**：本页聚焦**离散文本扩散语言模型（DLM）**的数学目标、并行去噪调度、KV Cache 约束与块扩散混合架构。连续高斯空间图像扩散（DDPM / Flow Matching / DiT）见 [扩散模型与图像生成](/multimodal/diffusion)；自回归外挂式并行解码见 [投机解码详解](/inference/speculative-decoding)；线性时间递推架构见 [状态空间模型与 Mamba](/advanced/state-space-models)。

## 一、问题定义与 2025-2026 现状校准

主流大模型几乎全部采用**自回归（Autoregressive, AR）**范式：严格从左到右、单次前向仅产出 1 个 token。AR 的工程痛点在于三点：生成 $L$ 个 token 必须串行搬运全模型权重 $L$ 次（小 batch 下严重受限于 HBM 带宽）；单向 causal mask 使模型生成左侧时看不见右侧约束；一旦前面出错便难以回头修正。

**扩散语言模型（Diffusion LLM / DLM）**把图像扩散的「迭代去噪」迁移到离散词表上，通过 $K$ 步（$K \ll L$）并行去噪同时预测并修正多个 token。

### 2025-2026 代表工作与现状校准

| 代表模型 / 工作 | 发布方 / 时间 | 参数规模 | 权重初始化 | 核心里程碑 |
| --- | --- | ---: | --- | --- |
| **SEDD** | Stanford / 2024 | 0.4B | 从零训练 | 首个用得分熵损失在困惑度上追平 GPT-2 的离散扩散模型 |
| **LLaDA / LLaDA 1.5** | 人大 & 蚂蚁 / 2025 | 8B | 从零（2.3T tok） | 首个 8B 级从零训练的掩码 DLM，验证 VRPO 偏好对齐可行 |
| **Dream 7B** | HKU / 2025 | 7B | Qwen2.5 初始化 | 从预训练 AR 权重平滑迁移，规划与编辑任务显著优于同级 AR |
| **DiffuLLaMA / DiffuGPT** | 学术界 / 2025 | 0.1B–7B | AR 权重改造 | 验证数百亿 token 扩散化续训即可将 AR 转为 DLM |
| **Mercury / Mercury Coder** | Inception Labs / 2025 | 未公开 | 商业闭源 | 首个商业化扩散代码模型，H100 展示超 1,000 tokens/s |
| **Gemini Diffusion（预览）** | Google DeepMind / 2025 | 未公开 | 商业闭源 | 面向代码与数学的并行文本扩散预览，验证秒级整段草稿与迭代编辑 |
| **BD3-LMs（Block Diffusion）** | Cornell / 2025 | 0.1B–1B+ | 混合范式 | 块间因果复用 KV Cache + 块内双向并行扩散，解决定长与缓存痛点 |

2026 年的工程共识已经清晰：**纯双向 DLM 短期不会全面替代 AR**，尤其在超长上下文推理、复杂多步规划与成熟生态上仍弱于顶级 AR；但在**代码补全/填洞（FIM）、局部文本改写、结构化槽位填充与低延迟草稿生成**场景，DLM 与 **Block Diffusion 混合架构**已具备真实生产价值。

## 二、核心机制、架构与选型对比

### 2.1 吸收态掩码扩散（Absorbing `[MASK]`）vs 得分熵扩散（SEDD）

文本 token 属于离散集合 $\mathcal{V}$，无法直接叠加连续高斯噪声。离散扩散主要有两条路线：

1. **吸收态掩码扩散（Masking Diffusion，工业主流）**：引入吸收态 `[MASK]`。给定干净序列 $x_0$ 与噪声时间步 $t \in (0, 1]$，每个位置独立以概率 $t$ 替换为 `[MASK]`、以概率 $1-t$ 保持不变（一旦变成 `[MASK]` 不再跳回其他词）。反向过程训练双向 Transformer $p_\theta(x_0^i \mid x_t)$，最小化连续时间变分下界（ELBO）的简化加权交叉熵：

$$\mathcal{L}_{\text{MDLM}}(\theta) = \mathbb{E}_{t \sim \mathcal{U}(0,1],\, x_0,\, x_t \sim q_t(\cdot \mid x_0)} \left[ \frac{1}{t} \sum_{i:\, x_t^i = \text{[MASK]}} -\log p_\theta(x_0^i \mid x_t) \right]$$

其中 $1/t$ 是重要性权重（低噪声步被 mask 位置少、更接近终态，单个位置权重大）。当固定 $t=0.15$ 且不做迭代生成时，该式退化为经典的 BERT MLM。

2. **得分熵离散扩散（SEDD）**：基于连续时间马尔可夫链（CTMC）建模词表内任意 token 间跳转比率 $p_t(y)/p_t(x)$，采用 Score Entropy Loss 并用 Euler/Tweedie $\tau$-leaping 求解器采样。数学更严格，但工程改造成本与词表计算开销高于掩码扩散。

### 2.2 反向并行去噪与 Anytime 速度-质量旋钮

推理时从全 `[MASK]` 画布出发（长度为预设 $L$），执行 $K$ 步迭代：

1. 将当前序列 $x_{t_k}$ 送入双向 Transformer，**一次前向同时预测所有 `[MASK]` 位置的词表分布**。
2. 对每个掩码位置采样候选 token，并计算置信度分数（常用最大概率 $\max_v p_\theta(v)$ 或 top1-top2 概率间隔 margin）。
3. 仅将置信度最高的 $\lceil L/K \rceil$ 个位置**锁定提交**，其余低置信度位置重新设为 `[MASK]`（Low-Confidence Remasking），进入下一步 $t_{k-1}$。

这赋予了 DLM 原生的 **Anytime 速度-质量旋钮**：同一套权重无需重训，线上只需调整去噪步数 $K$——高峰期或 IDE 实时补全设 $K=16$ 换取极低延迟，复杂重构设 $K=64$ 或 $K=128$ 换取更高联合一致性。

### 2.3 AR vs 纯掩码 DLM vs 块扩散（Block Diffusion）对比

| 维度 | 自回归 LLM（AR） | 纯掩码扩散 DLM（LLaDA/Dream） | 块扩散混合（BD3-LM，块大小 $B$） |
| --- | --- | --- | --- |
| 生成顺序 | 严格从左到右 | 全局任意顺序、全并行 | 块间从左到右，块内任意并行 |
| 前向次数（生成 $L$ tok） | $L$ 次 | $K$ 次（$K \ll L$） | $(L/B) \cdot K_b$ 次 |
| 上下文可见性 | 仅左侧 | 全局双向 | 历史块因果 + 当前块双向 |
| **KV Cache 复用** | 原生精确复用 | **无标准 KV Cache**（仅 Prompt 可缓存） | **已提交历史块精确复用 KV Cache** |
| 单次注意力复杂度 | $O(L)$（含 Cache） | $O((P+L)^2)$ 全重算 | $O(B(P+L))$ |
| 输出长度控制 | 自然终止（EOS） | 固定画布 $L$，易浪费算力 | 动态续块，遇 EOS 块即停 |
| 流式输出体验 | 逐 token 稳定输出 | 中途可能回改，需局部提交 | 逐块稳定流式输出 |
| 代码填洞（FIM）/ 编辑 | 需专门 FIM 训练 | 原生强 | 块内原生强 |

### 2.4 与其他非纯 AR 加速路线的关系

| 方案 | 核心机制 | 是否保留 AR 训练目标 | 并行度来源 | 与 DLM 的本质区别 |
| --- | --- | --- | --- | --- |
| **投机解码** | 小模型出草稿 + 大模型批量校验 | 是（无损分布） | 草稿验证并行 | 外挂推理技巧，分布严格等价 AR |
| **Medusa / EAGLE** | 多预测头并行猜未来 $N$ token | 是 | 多头树状验证 | 仍是因果单向，无法右侧条件填空 |
| **Mamba / SSM** | $O(L)$ 状态递推替代注意力 | 是 | 降低单步注意力成本 | 仍逐 token 串行解码 |
| **非自回归翻译（NAT）** | 一次性前向输出全句 | 否 | 单步全并行 | 缺少多步迭代 refine，质量明显更低 |

## 三、可运行代码：掩码去噪模拟器与算术强度对比

下面这段零依赖 Python 脚本包含两部分：（1）模拟吸收态 `[MASK]` 的前向加噪、$1/t$ 加权 ELBO 损失与低置信度重掩码反向解码；（2）量化对比 H100（FP16 989 TFLOPS / HBM 3.35 TB/s）上 AR、纯 DLM 与 Block Diffusion 的权重搬运与总延迟边界。

```python
import math
import random
from typing import List


MASK_ID = -1
VOCAB = ["def", "add", "(", "a", ",", "b", ")", ":", "return", "a+b"]


def forward_absorb_mask(tokens: List[int], t: float, rng: random.Random) -> List[int]:
    """按概率 t 将每个 token 独立替换为吸收态 [MASK]。"""
    return [MASK_ID if rng.random() < t else tok for tok in tokens]


def elbo_weighted_loss(true_tokens: List[int], masked: List[int], t: float, probs: List[List[float]]) -> float:
    """计算 1/t 加权的 MDLM 交叉熵损失（仅统计 [MASK] 位置）。"""
    t_safe = max(t, 1e-4)
    total = 0.0
    for i, m_tok in enumerate(masked):
        if m_tok == MASK_ID:
            p_true = max(probs[i][true_tokens[i]], 1e-9)
            total += -math.log(p_true)
    return total / t_safe


def mock_bidirectional_predict(state: List[int], target: List[int], rng: random.Random):
    """演示用双向预测器：已 unmask 邻居越多，预测置信度越高。"""
    n = len(state)
    preds, confs = [], []
    for i in range(n):
        if state[i] != MASK_ID:
            preds.append(state[i])
            confs.append(1.0)
            continue
        left_known = 1 if (i > 0 and state[i - 1] != MASK_ID) else 0
        right_known = 1 if (i < n - 1 and state[i + 1] != MASK_ID) else 0
        # 模拟双向语境提升置信度（锚点标点更容易先确定）
        anchor_bonus = 0.18 if target[i] in (0, 2, 6, 7) else 0.0
        conf = min(0.99, 0.42 + 0.20 * (left_known + right_known) + anchor_bonus + rng.uniform(0, 0.08))
        pred = target[i] if rng.random() < conf else rng.randrange(len(VOCAB))
        preds.append(pred)
        confs.append(conf)
    return preds, confs


def parallel_denoise(target: List[int], steps: int = 4, seed: int = 7) -> List[int]:
    """低置信度重掩码（Low-Confidence Remasking）反向采样流程。"""
    rng = random.Random(seed)
    n = len(target)
    state = [MASK_ID] * n
    for k in range(steps, 0, -1):
        masked_idx = [i for i, tok in enumerate(state) if tok == MASK_ID]
        if not masked_idx:
            break
        # 本步计划锁定提交的 token 数（余弦/线性调度均可用）
        commit_cnt = math.ceil(len(masked_idx) / k)
        preds, confs = mock_bidirectional_predict(state, target, rng)
        ranked = sorted(masked_idx, key=lambda i: confs[i], reverse=True)
        for idx in ranked[:commit_cnt]:
            state[idx] = preds[idx]
        readable = " ".join("_" if x == MASK_ID else VOCAB[x] for x in state)
        print(f"step {steps - k + 1}/{steps} (commit {commit_cnt}): {readable}")
    return state


def estimate_decode_ms(
    params_b: float = 8.0,
    bytes_per_param: int = 2,
    prompt_len: int = 1024,
    gen_len: int = 512,
    batch: int = 1,
    d_model: int = 4096,
    n_layers: int = 32,
    gpu_tflops: float = 989.0,
    gpu_bw_tb_s: float = 3.35,
    dlm_steps: int = 32,
    block_size: int = 32,
    block_steps: int = 4,
):
    """基于 Roofline 模型估算 AR / 纯 DLM / Block Diffusion 生成 gen_len 的下界耗时（ms）。"""
    weight_bytes = params_b * 1e9 * bytes_per_param
    kv_per_tok_bytes = 2 * n_layers * (d_model // 4) * bytes_per_param  # 假设 GQA 4:1

    def step_ms(active_toks: int, attended_toks: int, read_kv: bool) -> float:
        flops_mlp_proj = 2.0 * params_b * 1e9 * batch * active_toks
        flops_attn = 4.0 * n_layers * d_model * batch * active_toks * attended_toks
        total_flops = flops_mlp_proj + flops_attn
        kv_bytes = (batch * attended_toks * kv_per_tok_bytes) if read_kv else 0.0
        t_compute = total_flops / (gpu_tflops * 1e12)
        t_memory = (weight_bytes + kv_bytes) / (gpu_bw_tb_s * 1e12)
        return max(t_compute, t_memory) * 1e3

    ar_ms = sum(step_ms(1, prompt_len + i, True) for i in range(gen_len))
    dlm_ms = dlm_steps * step_ms(gen_len, prompt_len + gen_len, True)  # 复用 prompt prefix KV
    n_blocks = gen_len // block_size
    bd_ms = sum(
        block_steps * step_ms(block_size, prompt_len + (b + 1) * block_size, True)
        for b in range(n_blocks)
    )
    return {"AR_ms": round(ar_ms, 1), "PureDLM_ms": round(dlm_ms, 1), "BlockDLM_ms": round(bd_ms, 1)}


if __name__ == "__main__":
    target = list(range(len(VOCAB)))
    parallel_denoise(target, steps=4)
    print("B=1  (L=512, P=1024):", estimate_decode_ms(batch=1, prompt_len=1024, gen_len=512))
    print("B=16 (L=512, P=1024):", estimate_decode_ms(batch=16, prompt_len=1024, gen_len=512))
    print("B=1  (L=512, P=32768):", estimate_decode_ms(batch=1, prompt_len=32768, gen_len=512))
```

重点观察三组 Roofline 算例结论：在 **`batch=1`、短 Prompt（1K）** 时，AR 每步仅算 1 个 token，严重卡死在权重搬运，纯 DLM（$K=32$）将过权重次数从 512 降为 32，理论延迟大幅领先；但当 **`batch` 增大到计算受限区**，或 **`prompt_len` 拉长到 32K** 时，纯 DLM 每步对全画布重算双向注意力，FLOPs 迅速撞墙，此时 `Block Diffusion` 通过块级 KV Cache 复用保持更稳健的加速比。

## 四、生产踩坑与线上排障清单

| 故障现象 | 根因定位 | 核心监控指标 | 最小可行修复 |
| --- | --- | --- | --- |
| 同一步生成重复/矛盾词（如「北京上海是首都」） | **并行独立性误差**：单步同时 unmask 过多强相关位置，忽略条件联合分布 | `tokens_per_step`、N-gram 重复率、单测通过率 | 降低单步提交比例（增大 $K$），改用 top1-top2 margin 置信度调度 |
| 响应尾部大量 `[PAD]` 或内容被腰斩 | 固定画布长度 $L$ 预估失准，过长浪费 FLOPs、过短截断答案 | `effective_length_ratio`、截断率 | 改用半自回归块扩展或 Block Diffusion，遇 EOS 块提前终止 |
| 前端流式渲染出现「文字闪烁跳变」 | 纯 DLM 后续迭代修改了已显示的低置信度 token | 前端回改字符数 `revision_rate` | 采用双态 UI（灰字草稿 + 黑字已锁定），仅向兼容 SSE 客户端提交已冻结前缀块 |
| 长上下文（$>16$K）吞吐反而慢于 AR | 无标准 KV Cache，每步 $O((P+L)^2)$ 双向注意力成为算力瓶颈 | 单步 `attn_flops_ratio`、TTFT / TPOT | 冻结并缓存 Prompt `Prefix Cache`；启用周期刷新的近似 dKV-Cache 或切换 Block Diffusion |
| 近似 KV Cache 加速后代码语法错误飙升 | 历史块 K/V 过期漂移，未掩码邻域语义已变化但缓存未刷新 | 缓存刷新周期 `refresh_interval`、编译失败率 | 缩短双向区域刷新间隔（如每 2–4 步全刷一次），高敏感位置（括号/变量名）禁用 stale cache |
| DPO/GRPO 对齐后性能不升反降 | DLM 整句似然无法像 AR 逐 token 精确分解，单步 MC 估计方差过大 | ELBO 估计方差、奖励模型 KL 漂移 | 采用方差缩减偏好优化（如 VRPO 的配对时间步采样）或固定 mask 轨迹做重要性加权 |

::: details 进阶深挖：并行独立性误差与 VRPO 离散扩散对齐
1. **为什么步数 $K$ 不能无限压缩？** 反向采样单步从乘积分布 $\prod_{i \in S} p_\theta(x_0^i \mid x_t)$ 独立采样被选中的集合 $S$。该近似与真实联合分布的 KL 散度正好等于这批 token 的**条件总相关性（Conditional Total Correlation）**。若两个相邻槽位强耦合（例如多词专有名词、函数名与参数类型），同时独立采样就会产生冲突。置信度/熵间隔调度的本质是「先锁定与其他位置耦合弱、分布尖锐的骨架 token」，从而把剩余位置解耦。
2. **DLM 如何做偏好对齐（LLaDA 1.5 的 VRPO）？** AR 的 DPO 直接使用精确的 $\log \pi_\theta(y_w \mid x) - \log \pi_\theta(y_l \mid x)$；而掩码 DLM 只有基于随机时间步 $t$ 和随机 mask 的 ELBO 下界。若对 $y_w$ 和 $y_l$、$\pi_\theta$ 和 $\pi_{\text{ref}}$ 分别独立采样 $(t, x_t)$，蒙特卡洛噪声会淹没偏好信号。**VRPO（Variance-Reduced Preference Optimization）** 通过在同一对样本的策略与参考模型间共享反演时间步与 mask 预算、并对单样本增大 MC 采样数 $n_{\text{mc}}$，显著压低梯度方差，使 DLM 在数学与指令跟随上稳定吃进对齐红利。
:::

## 五、延伸阅读与关联实验

- **前置与对比架构**：[扩散模型与图像生成](/multimodal/diffusion)、[状态空间模型与 Mamba](/advanced/state-space-models)、[解码与采样策略](/basics/decoding)
- **推理加速与底层算子**：[投机解码详解](/inference/speculative-decoding)、[KV Cache 管理](/inference/kv-cache)、[FlashAttention 深入](/advanced/flash-attention)
- **典型落地与对齐**：[结构化输出](/engineering/structured-output)、[偏好优化（DPO 家族）](/finetuning/preference-optimization)、[L4-05 推理与容量规划](/learn/l4-mastery/05-inference-and-capacity)

## 六、高频面试追问

**Q1：把图像扩散搬到文本上，最本质的障碍是什么？主流怎么解？**
图像像素在连续欧氏空间中，可直接加高斯噪声并用可微 SDE/ODE 去噪；文本 token 是离散符号，没有自然的连续加噪路径。主流解法有二：一是工业界最常用的**吸收态掩码扩散**（多步 `[MASK]` 替换与并行恢复，损失为 $1/t$ 加权交叉熵）；二是 **SEDD** 的连续时间马尔可夫链得分熵扩散，建模词表间的离散跳转比率。

**Q2：为什么 Mercury 这类 DLM 在 H100 上能跑出 1,000+ tokens/s？这个优势何时消失？**
关键在 GPU 显存带宽平摊。小 batch 推理是典型的 memory-bound：AR 生成 $L$ 个 token 必须把几十 GB 权重从 HBM 搬进 SRAM $L$ 次；DLM 用 $K \ll L$ 步前向并行填完 $L$ 个位置，将权重搬运次数压缩 $L/K$ 倍。但当 **batch 很大（进入 compute-bound）** 或 **上下文极长（$O(K L^2)$ 双向注意力主导算力）** 时，该加速比会迅速收窄甚至反超 AR 耗时。

**Q3：LLaDA 和 BERT 都是掩码预测，本质区别在哪里？**
二者数学同源，差异有三：（1）BERT 使用固定 15% 掩码率，LLaDA 让掩码率 $t \in (0, 1]$ 连续随机采样并附带 $1/t$ 变分下界加权；（2）BERT 是单步表示编码器，无法从全 `[MASK]` 生成连贯文本；LLaDA 是严格定义似然下界的生成模型；（3）推理时 LLaDA 采用多轮低置信度重掩码迭代，逐步由骨架细化到局部细节。

**Q4：纯双向 DLM 为什么不能直接用标准 KV Cache？工程上有哪些补救方案？**
标准 KV Cache 成立的前提是**因果不可变性**——历史 token 的表示不依赖未来 token。纯 DLM 采用全局双向注意力，任何位置在第 $k$ 步被 unmask 后，都会改变其他全部位置的 Key/Value。工程补救分三层：（1）Prompt 固定时复用 `Prefix Cache`；（2）采用周期性刷新的近似 KV Cache（如 Fast-dLLM / dKV-Cache）；（3）架构升级为 **Block Diffusion（块扩散）**，块间因果精确缓存 KV、块内双向并行去噪。

**Q5：如果把去噪步数 $K$ 压得很小（例如 512 token 只用 4 步），生成质量为什么会突然崩塌？**
因为单步并行解码假设本步同时提交的 token 在给定 $x_t$ 时**条件相互独立**。当单步提交数量过大时，强耦合词组（变量名一致性、括号配对、专有名词）之间互相看不到对方的采样结果，导致重复词、语法冲突与事实自相矛盾。这正是步数 $K$ 构成 Anytime 速度-质量权衡曲线的数学原因。

**Q6：从零训练 DLM 太贵，如何低成本把已有 AR 模型改造成 DLM？**
代表路线是 DiffuLLaMA 与 Dream 7B：复用预训练 AR 权重初始化 Transformer；将 causal attention mask 退火或切换为双向 mask（保留或平移位置预测对齐，缓解分布突变）；引入 `[MASK]` token 并将训练目标替换为随机 $t \in (0, 1]$ 的加权掩码交叉熵；在数百亿 token 上做扩散化续训即可获得可用 DLM，算力开销比从零训练低 1–2 个量级。

**Q7：相比 AR，DLM 的偏好对齐（DPO/RL）难在哪里？**
AR 的序列对数似然 $\log p(y \mid x) = \sum_i \log p(y_i \mid y_{<i}, x)$ 可单次前向精确求出；DLM 的精确边缘似然不可解，只能用随机 $(t, x_t)$ 的 ELBO 蒙特卡洛估计，或对整条去噪采样轨迹做策略梯度，导致方差大、显存开销高。当前工程解法包括共享采样时间步与 mask 的 VRPO（LLaDA 1.5），以及在固定去噪调度上做局部步骤 GRPO。
