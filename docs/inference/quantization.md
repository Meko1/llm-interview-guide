---
title: "量化实战深入：GPTQ、AWQ、SmoothQuant、FP8、QuaRot 与 KV 量化"
stageId: l4-mastery
trackRole: deep-dive
order: 193
difficulty: 进阶
readingTime: 26 分钟
updated: "2026-12"
prerequisites:
  - text: GPU 与硬件基础
    link: /inference/gpu-hardware
  - text: 推理性能压测与服务化指标
    link: /inference/inference-benchmark
  - text: 知识蒸馏与模型压缩
    link: /inference/model-compression
outcomes:
  - 能够写出均匀仿射量化与对称量化的数学公式，并权衡 per-tensor / per-channel / per-group 粒度
  - 能够解释 LLM 激活离群值（Outliers）的成因与四大解法（隔离 / 缩放保护 / 平滑迁移 / 正交旋转）
  - 能够按硬件能力与负载瓶颈在 FP8、NVFP4/MXFP4、AWQ、GPTQ、SmoothQuant、GGUF 间精准选型
  - 能够制定覆盖任务精度、结构化输出、长上下文 KV 量化与配套 Kernel 的生产上线门禁
---

# 量化实战深入（GPTQ / AWQ / SmoothQuant / FP8 / KV 量化）

::: tip 对应主线章节
从端到端容量与成本视角学习量化在推理部署中的投入产出比，请见 **[L4-05 推理优化与容量规划](/learn/l4-mastery/05-inference-and-capacity)**；生产上线验收与灰度排障见 **[模型量化生产验证手册](/interview/model-quantization-production-validation-playbook)**。
:::

> **定位与姊妹页分工**：本页聚焦 **大模型量化的数学机制、激活离群值治理、主流算法对比（GPTQ / AWQ / SmoothQuant / FP8 / QuaRot / NVFP4）、KV Cache 量化与 Kernel 选型**。蒸馏与剪枝见 [知识蒸馏与模型压缩](/inference/model-compression)；QLoRA 4-bit 训练见 [LoRA / QLoRA 详解](/finetuning/lora)；上线验证与回滚演练见 [模型量化生产验证手册](/interview/model-quantization-production-validation-playbook)。

## 一、2025-2026 现状校准：从 INT4/INT8 走向原生 FP8 与微缩放 FP4

2025–2026 年的工业量化版图已大幅清晰，按硬件代际收敛为四条主力方案：

1. **Hopper (H100/H200) / Ada (L40S) 生产默认 —— FP8 (`W8A8 E4M3`)**：相比 INT8，浮点格式（4-bit 指数 + 3-bit 尾数）动态范围大得多，对激活离群值天然宽容；配合 **细粒度 Block-wise / Per-token-Per-channel 缩放**（如 DeepSeek-V3/R1 原生 FP8 块缩放 `1x128` 激活 / `128x128` 权重），精度几乎无损（< 0.3% 掉点）且吞吐直接翻倍。
2. **Ampere (A100/A10/3090) 显存与低并发首选 —— `W4A16` (AWQ / GPTQ + Marlin Kernel)**：A100 不支持原生 FP8，采用 4-bit 权重量化可将 70B 权重从 `140 GB` 压到 `~38 GB`，直接降低 Decode 访存 3.5× 以上。
3. **Blackwell (B200/GB200) 新前沿 —— `NVFP4 / MXFP4`**：微缩放浮点（OCP Microscaling，如每 16/32 个元素共享一个 FP8/E8M0 缩放因子），兼顾 4-bit 极致带宽与硬件 Tensor Core 原生吞吐。
4. **端侧 / Apple Silicon / CPU 首选 —— `GGUF` K-Quants / IQ-Quants（`llama.cpp`）**：按层重要性分配混合比特（如 `Q4_K_M` 平均约 4.8 bpw，保留关键注意力/嵌入层更高精度）。

## 二、量化数学基础与粒度权衡

将高精度浮点 $x$ 映射到 $b$ 比特有符号整数 $q \in [-2^{b-1}, 2^{b-1}-1]$（或无符号 $[0, 2^b-1]$）：

$$q = \text{clip}\!\Big(\text{round}(x / s) + z,\; q_{\min},\; q_{\max}\Big), \qquad \hat{x} = s \cdot (q - z)$$

- **对称量化（$z = 0$）**：$s = \frac{\max(|x|)}{2^{b-1}-1}$。硬件乘法展开无额外零点交叉项，计算最快，**权重默认使用**。
- **非对称量化（$z \neq 0$）**：$s = \frac{x_{\max} - x_{\min}}{2^b - 1}$。能充分利用经 ReLU/GELU/SwiGLU 偏移后的非对称区间，**激活与 KV Cache 常用**。

| 量化粒度 | 缩放因子数量 | 额外存储开销（4-bit 下） | 抗离群值能力 | 典型应用场景 |
| --- | --- | ---: | --- | --- |
| **Per-Tensor** | 整张量 1 个 | ~0.00 bit/param | 极差 | 几乎已被 LLM 淘汰 |
| **Per-Channel / Per-Token** | 每输出通道/每 token 1 个 | ~0.01 bit/param | 中–高 | SmoothQuant、FP8 推理 |
| **Per-Group (`g=128`)** | 每 128 个权重 1 个 FP16 scale | **~0.125–0.25 bit/param** | 高 | **GPTQ / AWQ 默认配置** |
| **Block / Microscaling (`g=16/32`)** | 每 16/32 个元素 1 个 E8M0/FP8 | ~0.25–0.50 bit/param | **极高** | **NVFP4 / MXFP4 / FP8** |

## 三、核心难题：激活离群值与四大解法

研究发现当 LLM 参数超过 ~6.7B 时，隐藏状态激活 $X$ 的极少数固定特征通道会出现**幅度比其余通道大 20–100 倍的系统性离群值**（与 Attention Sink / 残差流高频 token 聚集有关）。如果直接做粗粒度量化，离群值会把 scale $s$ 撑爆，导致 99% 的正常数值被压进极少数整数桶内，模型直接吐乱码。

```text
应对激活离群值的四代思路
 ├── 1. 混合精度隔离 (LLM.int8())   ──▶ 离群列单独 FP16 算，其余 INT8（精度好但拆分慢）
 ├── 2. 重要性缩放保护 (AWQ)         ──▶ 放大 ~1% 关键权重通道保护其舍入精度（W4A16）
 ├── 3. 难度平滑迁移 (SmoothQuant)   ──▶ Y = (X diag(s)^-1)(diag(s) W)，把激活尖峰分摊给权重（W8A8）
 └── 4. 正交旋转打散 (QuaRot/SpinQuant) ─▶ 利用 Hadamard 旋转矩阵 H (H^T H = I) 把离群能量均摊到全维度（W4A4）
```

### 主流算法与格式全景对比

| 算法 / 格式 | 比特写法 | 需校准数据 | 核心原理 | 主要收益 | 配套高性能 Kernel | 最佳适用场景 |
| --- | --- | --- | --- | --- | --- | --- |
| **FP8 (Block/Dynamic)** | **W8A8 (浮点)** | 可选（动态免校准） | E4M3 浮点高动态范围 + 细粒度缩放 | 显存减半 + **算力/吞吐翻倍** | CUTLASS FP8 / FlashInfer | **H100/H200/B200 生产首选** |
| **AWQ** | **W4A16** | 少量（~128 条） | 观察激活幅度保护 Top ~1% 显著权重通道 | 权重减 73% + **Decode 提速** | **Marlin** / GEMV / Machete | A100/L40S/单卡显存受限 |
| **GPTQ** | **W4A16** | 少量（~128 条） | 近似逆 Hessian $H^{-1}$ 逐列误差补偿 | 权重减 73% + 高精度 | **Marlin** / ExLlamaV2 | 离线精调权重量化（注意防校准集过拟合） |
| **SmoothQuant** | **W8A8 (INT8)** | 少量 | 逐通道因子 $s_j = \max(|X_j|)^\alpha / \max(|W_j|)^{1-\alpha}$ | 利用 INT8 Tensor Core 提吞吐 | CUTLASS INT8 / TRT-LLM | 无 FP8 的旧卡（A100/A800）高并发 |
| **QuaRot / SpinQuant** | **W4A4** | 无 / 少量 | 融合 Hadamard / 可学习正交旋转消除离群值 | 4-bit 全计算 + KV 压缩 | 定制 INT4/FP4 Kernel | 极低比特研究与前沿压缩 |
| **NVFP4 / MXFP4** | **W4A4 (浮点)** | 少量 / 原生训练 | 每 16/32 元素微缩放 FP4 | 极低显存 + Blackwell 峰值算力 | TensorRT-LLM / CUTLASS 4 | B200 / GB200 大规模推理 |
| **GGUF (`Q4_K_M`)** | **混合 ~4.8 bpw** | 可选 (`imatrix`) | 超级块双层缩放 + 重要层保 6-bit | 体积小、CPU/Metal 极快 | `llama.cpp` | 本地开发、边缘端侧、Apple Silicon |

> **关键区分**：`W4A16` 在 GPU 上执行时，必须先把 INT4 权重在寄存器里**实时反量化回 FP16**，再用 FP16 Tensor Core 乘以 FP16 激活。因此 **低并发（Memory-Bound）时 `W4A16` 很快**；但到了 **极高并发/长 Prefill（Compute-Bound）时，反量化指令反而可能拖慢速度**，此时 `W8A8`（FP8/INT8）或 `FP4` 真低精度矩阵乘才能继续拉高吞吐。

## 四、可运行算例：离群值破坏 vs Per-Group 与 SmoothQuant 误差对比

```python
import math

def quant_dequant_sym(vec: list[float], bits: int = 8) -> list[float]:
    qmax = (1 << (bits - 1)) - 1
    amax = max((abs(v) for v in vec), default=0.0)
    if amax == 0.0:
        return [0.0] * len(vec)
    scale = amax / qmax
    return [max(-qmax, min(qmax, round(v / scale))) * scale for v in vec]

def mse(a: list[float], b: list[float]) -> float:
    return sum((x - y) ** 2 for x, y in zip(a, b)) / len(a)

def dot(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))

# 构造含单个 80x 离群通道的激活向量 x 与平滑权重 w
x = [0.6, -0.8, 0.5, -0.4, 0.7, -0.9, 0.3, 48.0]
w = [0.12, -0.15, 0.10, 0.08, -0.11, 0.14, -0.09, 0.10]
true_y = dot(x, w)

# 1. 朴素 INT8 W8A8 (per-tensor): 48.0 撑爆 x 的 scale
xq_naive = quant_dequant_sym(x, bits=8)
wq_naive = quant_dequant_sym(w, bits=8)
err_naive = abs(dot(xq_naive, wq_naive) - true_y)

# 2. SmoothQuant 等价迁移 (alpha=0.5): s_j = |x_j|^0.5 / |w_j|^0.5
alpha = 0.5
s = [(abs(xi) ** alpha) / max(abs(wi), 1e-6) ** (1.0 - alpha) for xi, wi in zip(x, w)]
x_smooth = [xi / si for xi, si in zip(x, s)]
w_smooth = [wi * si for wi, si in zip(w, s)]
err_smooth = abs(dot(quant_dequant_sym(x_smooth, 8), quant_dequant_sym(w_smooth, 8)) - true_y)

print(f"True y={true_y:.4f} | Naive err={err_naive:.4f} | SmoothQuant err={err_smooth:.4f}")
print(f"Normal-channel x MSE: naive={mse(x[:7], xq_naive[:7]):.6f}")
```

## 五、KV Cache 量化与 PTQ vs QAT

- **KV Cache 量化（`--kv-cache-dtype fp8`）**：在 32K–128K 长上下文高并发下，KV Cache 占用远超模型权重。在 vLLM / SGLang 上开启 **FP8 E4M3/E5M2 KV Cache** 可把并发槽位直接翻倍，常规任务精度损失极小；注意 **Key 往往比 Value 有更明显的通道级离群值**（因此 4-bit KV 方案如 KIVI 对 Key 做 per-channel、对 Value 做 per-token 量化）。
- **PTQ vs QAT**：
  - **PTQ（训练后量化）**：只需 128–512 条校准样本、几分钟到几小时，是 **8-bit / 4-bit LLM 的绝对主流**。
  - **QAT（量化感知训练）**：训练/退火末期插入伪量化 STE（Straight-Through Estimator）节点让权重适应低比特；在 **极低比特（<= 3-bit / 1.58-bit BitNet）**、**端侧小模型（1B–4B 对量化更敏感）** 或 **旗舰模型原生 FP4/FP8 退火** 中收益显著（如 Gemma 3 QAT / Llama QAT 检查点）。

## 六、常见踩坑与排障表

| 现象 | 常见根因 | 排查方式 | 修复方案 |
| --- | --- | --- | --- |
| **量化后显存降了，但推理速度反而比 FP16 慢 40%** | 缺少硬件匹配的融合量化 Kernel，框架回退到“先完整反量化到显存再算 GEMM” | 启动日志检查是否命中 `Marlin` / `Machete` / `CUTLASS FP8` | 更换受 Marlin 支持的格式（如 `AWQ`/`GPTQ` `group_size=128, sym=True`）或升级 vLLM |
| **PPL 只涨了 0.1，但线上代码/JSON/工具调用崩了** | 量化对**长尾精确语法、括号闭合、低概率推理反思 Token**的伤害远大于 PPL 均值 | 在业务 **Schema 合规率、Tool Call 参数准确率与数学/代码集** 上对照 BF16 | **严禁只看 PPL**；保留 `lm_head`、`embed_tokens` 与 MoE `router gate` 为 BF16/FP16 |
| **GPTQ 在英文上很好，中文/代码任务明显掉点** | 校准集只用了 128 条纯英文 `WikiText2`/`C4`，逆 Hessian 补偿过拟合英文分布 | 对比英文 vs 中文/代码切片掉点 | 校准集按**真实业务语种与领域分布**混采样（中英+代码+多轮对话共 256–512 条） |
| **开 4-bit KV 量化后长文档“大海捞针”细节丢失** | Key 矩阵离群通道被压缩，导致 64K 处注意力得分扁平化 | 跑 Needle-in-a-Haystack 与 RAG 精确引用评测 | 回退到 **FP8 KV Cache**，或保留最近/最前 Sink Token 为 BF16 |
| **小模型（1.5B–3B）做 4-bit PTQ 掉点远大于 70B** | 参数越少冗余越低，单位权重的量化噪声无法被高维累加抵消 | 对比同任务 `70B INT4` vs `32B BF16` vs `3B INT4` | 记住经验律：**“大模型 4-bit 通常显著强于同显存的小模型 FP16”**；小模型优先 QAT 或 FP8/Q6_K |

## 七、延伸阅读

- [模型量化生产验证手册](/interview/model-quantization-production-validation-playbook)：量化上线门禁、灰度与回滚实战
- [知识蒸馏与模型压缩](/inference/model-compression)：蒸馏、剪枝与量化组合拳
- [LoRA / QLoRA 详解](/finetuning/lora)：4-bit NF4 与双重量化在微调中的应用
- [推理部署与成本治理高频问答](/interview/inference-cost-qna)：量化选型高频面试题

## 八、高频面试追问

**Q1：同样占用 ~40 GB 显存，选“70B W4A16（4-bit）”还是“14B/20B FP16”？**
绝大多数任务上，**70B W4A16 显著更强**。缩放规律与实证（Dettmers et al. *The Case for 4-bit Precision*）表明，在固定总比特预算（模型体积）下，4-bit 通常是精度-体积的帕累托最优点；大模型参数冗余度高，4-bit 量化损失通常只有 1%–2%，远小于把参数量砍到 1/4 带来的能力断崖。

**Q2：为什么说 AWQ 比 GPTQ 泛化性通常更好、量化也更快？**
GPTQ 通过近似 Hessian 矩阵的逆逐列修改未量化权重以最小化**校准集上的**重构误差 $\|WX - \hat{W}X\|_2^2$，如果校准集与线上分布偏差大，容易过拟合且求逆耗时较长；AWQ 不做逐元素反向误差补偿，而是只用校准集统计各通道平均激活幅度，找出约 1% 显著通道并搜索一个极简的 per-channel 缩放因子 $s$ 来保护它们，过拟合风险更低且速度快数倍。

**Q3：为什么 SmoothQuant 里的等价变换 $Y = (X \text{diag}(s)^{-1})(\text{diag}(s) W)$ 能缓解 W8A8 精度崩塌？**
数学上 $\text{diag}(s)^{-1}$ 与 $\text{diag}(s)$ 相乘为单位阵，输出 $Y$ 严格不变；对于激活离群很大的第 $j$ 通道，取较大的 $s_j$（如 $s_j = \max(|X_j|)^\alpha / \max(|W_j|)^{1-\alpha}$，$\alpha \approx 0.5$）会把激活 $X_j$ 压平、同时把对应原本分布非常均匀平坦的权重行 $W_j$ 略微放大——且 $\text{diag}(s)^{-1}$ 可以直接**融合进前一层 RMSNorm/LayerNorm 的权重里**，推理期零额外开销。

**Q4：为什么在做模型量化时，通常把 `embed_tokens`、`lm_head`、RMSNorm 和 MoE 路由器（Gate）保留在 FP16/BF16？**
这些层**参数占比极小（通常 < 3%）**，但对最终数值分布极其敏感：`lm_head` 的微小舍入误差直接翻转 Top-1/Top-K token 排序；MoE `router gate` 的微小偏差会让整个 token 被路由到**完全错误的专家**（引发离散跳变误差）。保留它们高精度几乎不增显存，却能保住大部分精度。

**Q5：为什么 `W4A16` 在高并发长 Prefill 时，吞吐有时反而打不过 `FP8 (W8A8)`？**
`W4A16` 的优势是**少读显存**（4 bit vs 8 bit），但它的矩阵乘依然必须在 **FP16 Tensor Core** 上算，还要多执行 INT4->FP16 反量化指令。低并发 Decode 是 Memory-Bound，少读就是硬道理；而高并发大 Batch 与 Prefill 是 Compute-Bound，此时 `FP8` 可以直接调动 **2× 算力的原生 FP8 Tensor Core** 且无需 INT4 解包，吞吐全面反超。
