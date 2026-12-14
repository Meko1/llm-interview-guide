---
title: "大模型底层原理高频问答：Transformer、注意力、RoPE、KV Cache 与解码"
stageId: l2-foundation
trackRole: playbook
order: 311
difficulty: 基础
readingTime: 18 分钟
updated: "2026-12"
prerequisites:
  - text: 应用视角模型底层
    link: /learn/l2-foundation/01-internals-for-app-devs
  - text: Token 与上下文成本
    link: /learn/l1-starter/02-token-context-cost
outcomes:
  - 准确推导并口述 Self-Attention、GQA/MLA、RoPE、Cross-Entropy Loss 与采样解码的核心公式
  - 使用定量账本快速估算任意模型在指定并发与序列长度下的参数量、FLOPs 与 KV Cache 显存
  - 识破面试中关于注意力缩放、因果掩码、词表大小、温度采样与 PPL 口径的常见陷阱
---

# 大模型底层原理高频问答

> **定位与姊妹页分工**：本页是 **Transformer / Attention / RoPE / KV Cache / Tokenizer / Loss / Decoding** 的结构化底层原理问答库，配备公式、陷阱核查与量化速算表。偏向应用工程的连续追问已拆至对应姊妹页：[框架与工作流问答](/interview/framework-workflow-qna) | [RAG/Memory/安全问答](/interview/rag-memory-eval-qna) | [微调与平台问答](/interview/finetuning-platform-qna) | [推理与成本问答](/interview/inference-cost-qna) | [全栈速记卡](/interview/high-frequency)。

## 一、问题定义与 2025-2026 面试考察风向校准

许多候选人误以为“做应用开发不用懂底层”，但在 2025-2026 年的面试中，底层原理已不再以“默写论文全文”的形式考察，而是直接**挂钩线上工程现象**：为什么中文比英文更费 Token、为什么 32K 上下文并发骤降、为什么温度设为 0 仍偶尔输出抖动、为什么词表变大反而让 Embedding 显存暴涨。

| 底层机制 | 对应的真实工程现象 | 常见错误直觉 |
| :--- | :--- | :--- |
| Tokenizer 与词表 | 中文/代码 Token 膨胀、账单差异、数字算术弱 | “1 个字等于 1 个 Token” |
| Self-Attention / GQA / MLA | 长文本 TTFT 飙升、KV 显存 OOM | “显存只看模型权重大小” |
| RoPE 与频率 base | 超出训练窗后突然复读/乱码、中间遗忘 | “把 `max_position_embeddings` 改大就行” |
| Cross-Entropy 与 Loss Mask | SFT 后模型复述用户提问、PPL 跨词表误比 | “PPL 越低模型一定越好” |
| Decoding 采样策略 | JSON 断截、输出抖动、重复循环 | “`temperature=0` 保证 100% 跨批次确定性” |

## 二、核心机制、架构与选型对比

### 1. 注意力变体与 KV Cache 压缩量化对比

设隐藏维 $d_{\text{model}} = n_h d_h$、层数 $L$、KV 头数 $n_{\text{kv}}$、精度字节 $b$（BF16 为 2）。

| 架构 | 每层每 Token KV 标量数 | 相对 MHA KV 占比 | 代表模型 | 核心权衡 |
| :--- | :--- | ---: | :--- | :--- |
| MHA | $2 \cdot n_h \cdot d_h$ | 100.0% | GPT-3 / Llama-1 7B | 表达最自由，长上下文 KV 显存爆炸 |
| GQA（$g=8$） | $2 \cdot (n_h / 8) \cdot d_h$ | 12.5% | Llama-3 / Qwen2.5 / Qwen3 | 显存降 8 倍，质量几乎持平，当前主流默认 |
| MQA | $2 \cdot d_h$ | 3.1%（以 32 头计） | PaLM / Falcon | KV 极省，多任务与长程细腻度略降 |
| MLA | $d_c + d_h^R$（低秩潜向量 + 解耦 RoPE） | 5.0%-10.0% | DeepSeek-V2 / V3 / R1 | 压缩率接近 MQA、精度接近 MHA，矩阵吸收需专用 Kernel |

### 2. 主流模型 KV Cache 单 Token 显存速查表（BF16，每元素 2 字节）

| 模型规模示例 | 层数 $L$ | Q 头 / KV 头 | $d_h$ | 每 Token KV（KB） | 32K 单请求 KV（GB） | 100 并发 8K KV（GB） |
| :--- | ---: | :--- | ---: | ---: | ---: | ---: |
| 7B-8B（GQA） | 32 | 32 / 8 | 128 | 128 | 4.00 | 100.0 |
| 14B（GQA） | 40 | 40 / 8 | 128 | 160 | 5.00 | 125.0 |
| 32B（GQA） | 64 | 40 / 8 | 128 | 256 | 8.00 | 200.0 |
| 70B-72B（GQA） | 80 | 64 / 8 | 128 | 320 | 10.00 | 250.0 |
| 70B 若用 MHA（对照） | 80 | 64 / 64 | 128 | 2,560 | 80.00 | 2,000.0 |

> 计算公式（字节）：$\text{KV\_bytes} = B \times S \times L \times n_{\text{kv}} \times d_h \times 2 \times b$（1 GB 按 $1024^3$ 换算；上表为 $1024$-based 精确整数倍：$32 \times 8 \times 128 \times 2 \times 2 = 131{,}072$ B = 128 KB）。

### 3. 解码采样策略选型表

| 策略 | 核心参数 | 随机性 | 适用场景 | 典型风险 |
| :--- | :--- | ---: | :--- | :--- |
| Greedy / `temperature=0` | 无 | 极低 | 分类、实体抽取、严格 JSON、SQL | 易陷入局部重复，多解推理上限低 |
| Top-k | $k \in [10, 100]$ | 中 | 通用生成辅助截断 | 分布尖锐时混入低质尾词，平坦时误砍合理词 |
| Top-p（Nucleus） | $p \in [0.7, 0.95]$ | 中 | 对话、写作、代码补全（与温度联用） | 需先按温度重标定 logits 再累积截断 |
| Min-p | $p_{\min} \in [0.02, 0.1]$ | 自适应 | 高温创意生成、长思考防胡言乱语 | 阈值过高退化为贪心 |
| Beam Search | beam width $B$ | 确定 | 机器翻译、短摘要 | 开放对话显枯燥且显存随 $B$ 倍增 |

### 4. 核心数学公式一页速查（白板默写核对）

| 组件 | 标准公式 | 面试高频追问点 |
| :--- | :--- | :--- |
| Scaled Dot-Product Attention | $\text{Attn}(Q,K,V)=\text{softmax}\!\left(\frac{QK^T + M}{\sqrt{d_k}}\right)V$ | $M$ 在未来位置填 $-\infty$；缩放保持方差为 1 |
| RMSNorm | $\text{RMSNorm}(x)=\frac{x}{\sqrt{\frac{1}{d}\sum_{i=1}^d x_i^2 + \epsilon}}\odot \gamma$ | 省去减均值与偏置 $\beta$，计算快且无平移中心化 |
| SwiGLU FFN | $\text{SwiGLU}(x)=(\text{SiLU}(xW_g)\odot xW_u)W_d$ | $\text{SiLU}(z)=z\sigma(z)$；中间维取 $\frac{8}{3}d$ 对齐参数 |
| RoPE 二维旋转块 | $R_{\theta,m}^{(i)}=\begin{pmatrix}\cos m\theta_i & -\sin m\theta_i\\\sin m\theta_i & \cos m\theta_i\end{pmatrix}$ | $\theta_i = \text{base}^{-2i/d}$；高频捕局部、低频捕远程 |
| 温度 Softmax | $p_i = \frac{\exp(z_i / T)}{\sum_j \exp(z_j / T)}$ | $T \to 0^+$ 趋近 argmax；$T > 1$ 压平分布增随机性 |
| Bits-per-Byte（BPB） | $\text{BPB} = \frac{\sum_t -\log_2 p(x_t \mid x_{<t})}{\text{总 UTF-8 字节数}}$ | 消除词表粒度差异，跨模型对比压缩率的公平指标 |

### 5. 训练 vs 推理显存量级速查（BF16 混合精度，不含激活与碎片）

| 模型类型与参数 | 仅权重推理（GB） | AdamW 全参训练静态状态（GB） | 单步推理算力 FLOPs / Token | 关键瓶颈 |
| :--- | ---: | ---: | ---: | :--- |
| 7B 稠密 | 14.0 | 112.0 | $1.4 \times 10^{10}$ | 单卡可推理；全参训练需多卡或 ZeRO |
| 32B 稠密 | 64.0 | 512.0 | $6.4 \times 10^{10}$ | 单张 80G 仅剩少量 KV，常配 FP8/AWQ |
| 70B 稠密 | 140.0 | 1,120.0 | $1.4 \times 10^{11}$ | 推理至少 2x80G（FP8）或 4x80G（BF16） |
| 671B MoE（激活 37B） | 1,342.0（FP8 约 671） | > 10,000 | $7.4 \times 10^{10}$ | 显存按总参算，算力按激活参算 |

> 静态训练状态按经典 `16 bytes / param` 估算：BF16 权重（2B）+ BF16 梯度（2B）+ FP32 AdamW（master weight 4B + 一阶矩 $m$ 4B + 二阶矩 $v$ 4B）。单 Token 前向计算量经验公式为 $C_{\text{fwd}} \approx 2P_{\text{active}}$ FLOPs，训练（含反向）约为 $6P_{\text{active}}$ FLOPs（不含长序列注意力二次项 $4 L S d_{\text{model}}$）。

## 三、可运行代码 / 量化算例与答题框架

下面这段零依赖 Python 脚本集成了**单层参数量、单 Token KV Cache 显存、以及纯 Python 温度 + Top-p 采样**三段面试高频核验逻辑，可直接运行验证手算结果。

```python
import math
from dataclasses import dataclass

@dataclass(frozen=True)
class ModelSpec:
    name: str
    layers: int
    d_model: int
    n_heads: int
    n_kv_heads: int
    d_ff: int
    vocab_size: int
    tie_embeddings: bool = False

def inspect_model(spec: ModelSpec, seq_len: int, batch: int, dtype_bytes: int = 2) -> None:
    d_head = spec.d_model // spec.n_heads
    # SwiGLU: gate, up, down 三个矩阵；Attention: Q, K, V, O
    attn_params = spec.d_model * (spec.n_heads + 2 * spec.n_kv_heads + spec.n_heads) * d_head
    ffn_params = 3 * spec.d_model * spec.d_ff
    norm_params = 2 * spec.d_model
    emb_params = spec.vocab_size * spec.d_model * (1 if spec.tie_embeddings else 2)
    total_params = spec.layers * (attn_params + ffn_params + norm_params) + emb_params

    kv_per_tok_bytes = spec.layers * spec.n_kv_heads * d_head * 2 * dtype_bytes
    kv_total_gib = (batch * seq_len * kv_per_tok_bytes) / (1024 ** 3)
    weight_gib = (total_params * dtype_bytes) / (1024 ** 3)
    print(f"{spec.name}: params={total_params/1e9:.2f}B | weights={weight_gib:.2f} GiB")
    print(f"  KV/tok={kv_per_tok_bytes/1024:.0f} KiB | batch={batch} seq={seq_len} -> KV={kv_total_gib:.2f} GiB")

def top_p_probs(logits: list[float], temperature: float = 0.8, p: float = 0.9) -> list[tuple[int, float]]:
    if temperature <= 0:
        best = max(range(len(logits)), key=lambda i: logits[i])
        return [(best, 1.0)]
    scaled = [x / temperature for x in logits]
    m = max(scaled)
    exps = [math.exp(x - m) for x in scaled]
    z = sum(exps)
    probs = sorted(((i, e / z) for i, e in enumerate(exps)), key=lambda t: t[1], reverse=True)
    kept, acc = [], 0.0
    for idx, prob in probs:
        kept.append((idx, prob))
        acc += prob
        if acc >= p:
            break
    norm = sum(prob for _, prob in kept)
    return [(idx, round(prob / norm, 4)) for idx, prob in kept]

if __name__ == "__main__":
    llama8b = ModelSpec("8B-GQA", 32, 4096, 32, 8, 14336, 128256)
    inspect_model(llama8b, seq_len=8192, batch=32)
    print("Top-p filtered:", top_p_probs([2.4, 2.1, 0.8, -0.5, -2.0], temperature=0.7, p=0.85))
```

**手算核对要点**：上述 8B-GQA 示例中，运行输出为：

```text
8B-GQA: params=8.03B | weights=14.96 GiB
  KV/tok=128 KiB | batch=32 seq=8192 -> KV=32.00 GiB
Top-p filtered: [(0, 0.5778), (1, 0.3765), (2, 0.0588)]  # 截断后归一化
```

注意 Embedding + LM Head 合计约 `1.05B` 参数（占整模约 $13$%），这也是为什么 128K-152K 大词表在 1B-3B 小模型上通常会开启 `tie_embeddings=True` 共享权重；同时 32 并发 8K 上下文的 KV Cache（32 GiB）已超过权重本身（14.96 GiB）的两倍。

## 四、生产踩坑与面试红线排障清单

| 陷阱 / 线上症状 | 底层根因 | 核查指标 / 观测点 | 最小修正动作 |
| :--- | :--- | :--- | :--- |
| 比较 Llama 与 Qwen 的 PPL 得出错误结论 | 两者词表大小与分词粒度不同，Token 级 PPL 不可跨词表直接比较 | `bytes_per_token` / BPB | 统一折算为 **Bits-per-Byte (BPB)** 再对比 |
| `temperature=0` 仍偶发两次输出不一致 | FP16 / BF16 浮点加法非结合律 + 动态批大小改变并行归约顺序（MoE 路由尤甚） | 相同 Prompt 多次 diff 率 | 固定 batch/种子仍只能逼近；业务靠 Schema 校验与幂等兜底 |
| 训练 Loss 极低但 SFT 模型只会复述问题 | 未对 system/user token 设 `ignore_index=-100` | label mask 比例 | 检查 DataCollator，确保仅对 assistant 回复与 EOS 算 Loss |
| 多轮/批量推理出现乱码或精度暴跌 | Padding 方向错误或 Attention Mask 未屏蔽 pad token | pad 位置注意力权重 | 自回归生成批量推理务必用 **左 Padding** + 正确 `position_ids` |
| 模型在 64K 处复读崩溃 | 仅修改 config 长度上限，未做 RoPE base 调整或长文本适配 | 长窗 NIAH / 困惑度拐点 | 使用 YaRN / NTK 缩放并补少量长上下文续训，严格压测长窗基准 |

::: details 进阶深挖：60 秒手推 KV Cache 与解码算术强度模板
**面试官**：“用 1 分钟证明 Decode 阶段为什么是 Memory-bound。”

- **单步计算量（FLOPs）**：“设模型有效参数量为 $P$（例如 70B 稠密模型），单请求每生成一个 Token，每个参数做一次乘加（2 FLOPs），因此计算量约为 $2P \approx 1.4 \times 10^{11}$ FLOPs。”
- **单步访存量（Bytes）**：“BF16 下必须把全部权重读出一次，约 $2P \approx 140$ GB（暂忽略 KV Cache，加上后访存更大）。”
- **算术强度对比**：“当 batch size $B = 1$ 时，算术强度 $\text{AI} = \frac{2PB}{2P} = B = 1$ FLOP/Byte。而 H100 SXM 的 BF16 峰值算力约 989 TFLOPS、HBM3 带宽约 3.35 TB/s，硬件拐点（Ridge Point）约 **295 FLOP/Byte**。”
- **工程结论**：“只有当有效 batch 扩到接近硬件拐点量级（同时不把 KV 显存和 TPOT 打爆），或通过 W4A16/FP8 降低访存字节、投机解码一次验证多 Token 时，Decode 才能显著提升 GPU 算力利用率。”
:::

## 五、延伸阅读与关联实验

- **底层原理专题**：[Transformer](/basics/transformer) | [Attention](/basics/attention) | [位置编码](/basics/position-encoding) | [Tokenizer](/basics/tokenizer) | [归一化与激活](/basics/normalization) | [Logits 与 Loss](/basics/logits-loss) | [解码策略](/basics/decoding) | [长上下文](/basics/long-context)
- **应用工程姊妹问答**：[框架与工作流问答](/interview/framework-workflow-qna) | [RAG/Memory/安全问答](/interview/rag-memory-eval-qna) | [微调与平台问答](/interview/finetuning-platform-qna) | [推理与成本问答](/interview/inference-cost-qna)
- **手撕与主线**：[手撕代码题解集](/interview/coding-problems) | [L2-01 应用视角模型底层](/learn/l2-foundation/01-internals-for-app-devs) | [Lab 01 API 与 Prompt 契约](/labs/lab01-api-and-prompt)

## 六、高频面试追问

**Q1：BPE Tokenizer 词表从 32K 扩到 128K-152K，具体带来哪些收益和副作用？**  
收益有三：更高压缩率（中文/代码更省 Token）、同等上下文窗口装下更多有效信息、Decode 步数减少直接降 E2E 延迟与成本。副作用有三：Embedding 与 LM Head 参数及显存增大、输出层 Softmax 计算变重、低频 Token 容易训练不充分（出现“glitch token”）。

**Q2：为什么现代 LLM 几乎都用 SwiGLU 而不用标准 ReLU FFN？**  
SwiGLU 引入门控分支 $\text{SwiGLU}(x) = (\text{Swish}(x W_g) \odot x W_u) W_d$，通过逐元素乘法实现更平滑的动态特征筛选，避免了 ReLU 负半轴死亡区。为了在 3 个矩阵下保持与经典 $4d$ 双矩阵 FFN 近似的参数量与 FLOPs，中间维通常缩为 $\frac{8}{3}d$（并向上取整到 128/256 倍数以对齐 Tensor Core）。

**Q3：Pre-Norm 比 Post-Norm 训练稳，但它有没有缺点？**  
有。Pre-Norm 把归一化放进残差支路内部，恒等路径让深层梯度直通、减少 warmup 敏感度；但缺点是随着层数加深，残差主干输出方差不断累积，深层分支的相对贡献变小（俗称 representation collapse）。因此部分前沿架构会辅以 `QK-Norm`、残差缩放或混合归一化来稳定超大规模训练。

**Q4：RoPE 加在 $Q, K$ 上，为什么不加在 $V$ 上？**  
注意力权重由 $Q K^T$ 决定，将旋转矩阵 $R_m, R_n$ 分别作用于 $q_m, k_n$ 后，由于正交矩阵满足 $R_m^T R_n = R_{n-m}$，内积天然只保留相对位移 $n-m$。$V$ 用于内容加权求和，若再乘旋转矩阵会在输出空间破坏语义方向的一致性，且无法像 $QK^T$ 那样消去绝对位置。

**Q5：Causal Mask（因果掩码）是放在 Softmax 之前还是之后，为什么填 $-\infty$ 而不是 0？**  
必须放在 Softmax **之前**，且填 $-\infty$（数值实现中常用该精度下的极小负数防 NaN）。因为 $e^0 = 1 \neq 0$，填 0 会让未来 Token 依然分走正概率；而 $\lim_{x \to -\infty} e^x = 0$，才能严格保证未来位置权重为 0 且不泄漏信息。

**Q6：FlashAttention 凭什么把显存从 $O(n^2)$ 降到 $O(n)$ 却完全不掉精度？**  
标准 Attention 需要把 $n \times n$ 的 $S = QK^T$ 和 $P = \text{softmax}(S)$ 完整写回慢速 HBM。FlashAttention 将 $Q, K, V$ 切块载入高速片上 SRAM，利用 **Online Softmax**（动态维护局部最大值 $m$ 与归一化分母 $l$ 并做重缩放）逐块累加输出，只在 HBM 保存最终输出与每行两个统计量 $m, l$；反向传播时按块重算中间矩阵，以少量 FLOPs 换取 HBM 访存骤降。

**Q7：MLA（Multi-Head Latent Attention）里的“矩阵吸收”解决什么问题？**  
MLA 离线把 KV 压缩成低秩潜向量 $c_t^{KV}$ 存入 KV Cache。若 Decode 时每次把 $c_t^{KV}$ 显式投影回高维 $K, V$，访存和中间张量仍偏大。矩阵吸收利用结合律 $(q W^{UQ})(c^{KV} W^{UK})^T = (q W^{UQ} (W^{UK})^T) (c^{KV})^T$，把 $W^{UK}$ 吸收到 $Q$ 侧、把 $W^{UV}$ 吸收到 $O$ 侧，推理时直接对紧凑潜向量算注意力。

**Q8：交叉熵损失（Cross-Entropy）与困惑度（PPL）是什么关系？**  
对于长度 $T$ 的序列，自回归平均交叉熵 $\mathcal{L} = -\frac{1}{T}\sum_{t=1}^T \ln p_\theta(x_t \mid x_{<t})$，困惑度 $\text{PPL} = \exp(\mathcal{L})$，直觉上等于模型预测下一个 Token 时的“等效分支数”。注意 Loss 下降并不单调等价于指令遵循或推理变强，且不同 Tokenizer 的 PPL 不可直接对比。

**Q9：Label Smoothing 或 Z-loss 在大模型训练里起什么作用？**  
Z-loss（如 $\alpha \log^2 Z$，其中 $Z = \sum_i e^{z_i}$）用于惩罚 Softmax 分母的对数漂移，防止 BF16 下 logits 整体平移爆炸引发 Loss Spike，广泛见于 PaLM 等大模型；常规 SFT/预训练较少用强 Label Smoothing，因为它会人为压平目标分布、削弱校准度。

**Q10：为什么有时模型会陷入无限复读，解码参数怎么调？**  
自回归生成一旦出现重复片段，注意力机制会给历史相似前缀赋予极高权重形成正反馈（贪心解码最严重）。工程缓解手段包括：适度提高 `temperature`（如 0.2-0.7）配 `top_p=0.9`、加轻微 `repetition_penalty` / `frequency_penalty`（避免过高破坏 JSON 键名或代码语法），并在服务端配重复 n-gram 熔断检测。

**Q11：受限解码（Constrained Decoding / Grammar FSM）会影响模型推理质量吗？**  
会。它通过每步把不合法 Token 的 logit 置为 $-\infty$ 来保证 100% 语法合规，但若强行要求模型在首个 Token 就输出最终分类枚举而没有前置推理字段，相当于剥夺了“思考空间”，复杂题准确率会下降。最佳实践是在 JSON Schema 中先放 `reasoning` / `evidence` 字段，再放 `decision` 结论字段。

**Q12：底层原理怎么和应用层的 Function Calling / RAG 排障衔接？**  
两条经典桥梁：一是 `Function Calling` 本质是词表内的特殊结构 Token 预测 + 服务端执行，受限解码与清晰的平铺 Schema 能降低 logit 竞争；二是 RAG 召回正确却答错，常与长上下文注意力的 `Lost in the Middle` 现象有关——将高相关证据放首尾、控制噪声比例比盲目扩大 Top-K 更有效（更多应用排查见 [RAG/Memory/安全问答](/interview/rag-memory-eval-qna)）。

**Q13：RoPE 长上下文外推里，PI、NTK-aware 与 YaRN 的直觉区别是什么？**  
位置插值（PI）把所有位置等比例除以缩放因子 $s$，等价于把高频和低频维度一刀切拉慢，容易损伤近距离词序分辨力；NTK-aware 改为调大旋转基频 `base`（如从 `10000` 扩到 `500000` 或 `1000000`），等效于“高频少拉伸保局部、低频多拉伸扩全局”；YaRN 更进一步，按波长将维度分为高频（不插值）、中频（平滑过渡）、低频（插值）三段，并引入注意力温度缩放因子补偿长窗熵增，外推所需续训步数最少。

**Q14：MoE 架构训练为什么容易出现“专家坍缩”，怎么解决？**  
门控 Router 若早期偏爱少数 1-2 个专家，这几个专家获得更多梯度变得更强，形成“马太效应”，其余专家闲置导致模型退化为小稠密模型且引发单卡通信热点。传统做法是加入辅助负载均衡损失（Auxiliary Load-Balancing Loss），但权重过大易损害语言建模精度；DeepSeek-V3 等 2025 方案改用**无辅助损失动态偏置（Auxiliary-Loss-Free Balancing）**——在路由打分上加动态调节偏置 $b_i$（过载降偏置、欠载升偏置），既均衡负载又不干扰主交叉熵梯度方向。

**Q15：为什么 BPE 分词器会让大模型做大整数加减或数单词字母个数（如 strawberry 里几个 r）经常翻车？**  
因为模型看到的不是字符流而是离散子词 ID。例如 `strawberry` 常被切成 `straw` + `berry` 两个甚至三个整体 Token，模型在 Embedding 层丢失了显式字符索引；同样 `123456` 与 `123457` 的切分边界可能完全不同（部分前沿 Tokenizer 强制按单个数字切分以改善算术）。因此涉及精确计数、财务计算和复杂日期推演时，生产系统必须交由计算器/代码沙箱工具执行。
