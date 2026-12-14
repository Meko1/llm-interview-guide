---
title: "缩放定律与可预测扩展"
stageId: l4-mastery
trackRole: deep-dive
order: 126
difficulty: 进阶
readingTime: 19 分钟
updated: "2026-12"
prerequisites:
  - text: 预训练目标、调度与监控指标
    link: /pretraining/pretrain
  - text: 缩放规律与模型能力边界
    link: /basics/scaling-capacity-boundaries
  - text: 推理时缩放（Test-Time Scaling）
    link: /inference/test-time-scaling
outcomes:
  - 掌握 Kaplan 与 Chinchilla 计算最优缩放律的拉格朗日推导及结论分歧根因
  - 能够定量计算推理期感知缩放（过度训练）与数据受限缩放（多 epoch 衰减）的最优配比
  - 理解小规模代理实验的 IsoFLOP 拟合与可预测扩展流程，并客观看待涌现能力争议
---

# 缩放定律与可预测扩展

> 应用侧的上下文饱和、能力边界与部署选型请阅读姊妹篇 [缩放规律与模型能力边界](/basics/scaling-capacity-boundaries)。本文聚焦**训练侧经验缩放定律（Scaling Law）与定量推导**：拆解 Kaplan vs Chinchilla、推理期感知缩放、数据受限下的重复衰减、小模型代理外推流程，以及涌现能力的度量争议。

## 一、问题定义与 2025-2026 现状校准

预训练单次开销可达数百万美元，不可能直接在最终规模上反复试错。缩放定律的核心工程价值只有四个字：**性能可预测**——模型的留出集交叉熵损失 $L$ 与非嵌入参数量 $N$、训练 token 数 $D$ 及总计算量 $C$ 之间存在平滑幂律关系：

$$L(N, D) = \underbrace{E}_{\text{不可约熵下界}} + \frac{A}{N^{\alpha}} + \frac{B}{D^{\beta}}, \qquad C \approx 6ND$$

其中 $E$ 代表自然语言本身的不可约熵（噪声下界，无论模型多大都无法归零）；后两项分别刻画**模型容量误差**与**有限样本估计误差**。Chinchilla（Hoffmann et al., 2022，Approach 3）拟合的经典参数为 $E \approx 1.69,\ A \approx 406.4,\ B \approx 410.7,\ \alpha \approx 0.34,\ \beta \approx 0.28$（Epoch AI 2024 复现修正了置信区间与常数项，但参数与数据近似等比例扩展的结论保持稳健）。

2025-2026 年缩放定律已从单一的「训练算力最优」扩展为**四条并行曲线**：

1. **推理感知过度训练（Over-training）**：模型一次训练、万亿级 token 推理，把小模型喂到远超 `20 tok/param`（如 Llama 3 8B 的 `1875 tok/param`、Qwen2.5 7B 的 `2571 tok/param`）在全生命周期总成本上远胜 Chinchilla 最优。
2. **数据受限缩放（Data Wall 应对）**：高质量公开人类文本增长见顶，量化重复 epoch 收益衰减、数据质量过滤系数与合成数据替代率成为预训练立项前置项。
3. **稀疏 MoE 缩放**：解耦总参数 $N_{\text{total}}$ 与激活参数 $N_{\text{active}}$，在同等训练 FLOPs 下获得更低损失（见 [MoE 训练与专家并行](/pretraining/moe-training)）。
4. **推理时缩放（Test-Time Scaling）**：通过 RLVR 激励模型在推理期消耗更多思考 token 换取准确率跃升（见 [推理时缩放](/inference/test-time-scaling) 与 [推理模型与慢思考](/advanced/reasoning-models)）。

## 二、核心机制、架构与选型对比

### 2.1 Kaplan vs Chinchilla 计算最优推导

在固定训练算力预算 $C = 6ND$ 约束下，对 $L(N, D) = E + A N^{-\alpha} + B D^{-\beta}$ 构造拉格朗日函数并令偏导为零，可得最优分配指数：

$$N_{\text{opt}}(C) \propto C^{a}, \quad D_{\text{opt}}(C) \propto C^{b}, \quad \text{其中 } a = \frac{\beta}{\alpha + \beta},\quad b = \frac{\alpha}{\alpha + \beta}$$

当 $\alpha \approx \beta$ 时，$a \approx b \approx 0.5$，即**算力每扩大 100 倍，参数量与数据量应各扩大约 10 倍**，在 Chinchilla 实验设定下最优比值约为 **$D / N \approx 20$**。

**为什么 Kaplan（2020）得出 $a \approx 0.73, b \approx 0.27$（严重偏向做大参数）？** 主要有两项实验设定差异：
1. **学习率调度未按预算重调**：Kaplan 对所有实验固定了相同的余弦衰减总步数，导致中途截断的中小模型学习率尚未充分下降，系统性低估了多喂数据的收益。
2. **参数量统计口径剔除了词表嵌入层**：在小模型上 embedding 参数占比极高，剔除后扭曲了小规模区域的幂律斜率。

### 2.2 五类缩放定律全景对比

| 缩放范式 | 优化目标 | $N_{\text{opt}}$ 指数 $a$ | $D_{\text{opt}}$ 指数 $b$ | 典型 $D/N$（tok/param） | 核心假设 / 适用边界 |
| --- | --- | ---: | ---: | ---: | --- |
| **Kaplan (2020)** | 训练 loss 最小 | `0.73` | `0.27` | `1.5 - 5` | 历史口径，已证实欠训练 |
| **Chinchilla (2022)** | **训练**算力 $C$ 最优 | `0.50` | `0.50` | 约 `20` | 忽略推理成本与数据上限 |
| **Inference-Adjusted** | **训练+推理**总成本最优 | `< 0.50` | `> 0.50` | `150 - 3000` | 高并发在线推理模型 |
| **Data-Constrained** | 唯一数据 $U$ 受限下最优 | 随重复增高 | 有效 $D'$ 饱和 | 受 $U$ 制约 | 高质量数据不足、多 epoch |
| **Test-Time Scaling** | 单题推理算力换准确率 | 固定权重 | 思考 token $T_{\text{think}}$ | 不适用 | 数学/代码/搜索等可验证任务 |

### 2.3 真实代表模型的 D/N 演化对照

| 模型 | 发布年份 | 参数量 $N$ | 训练数据 $D$ | $D / N$（tok/param） | 相对 Chinchilla（20:1）定位 |
| --- | ---: | ---: | ---: | ---: | --- |
| GPT-3 | 2020 | `175B` | `0.3T` | `1.7` | 明显欠训练 |
| Chinchilla | 2022 | `70B` | `1.4T` | `20.0` | 训练计算最优基准 |
| Llama 2 70B | 2023 | `70B` | `2.0T` | `28.6` | 轻度过度训练 |
| Llama 3 405B | 2024 | `405B` | `15.6T` | `38.5` | 旗舰均衡（近 2x 过训） |
| Llama 3 8B | 2024 | `8B` | `15.0T` | `1875.0` | 极度过度训练（面向端侧/低价推理） |
| Qwen2.5 7B | 2024 | `7.6B` | `18.0T` | `2368.4` | 极度过度训练（SLM 路线） |

### 2.4 推理期感知缩放（Inference-Adjusted Scaling）

设模型上线后全生命周期预计服务 $D_{\text{inf}}$ 个推理 token。仅从 FLOPs 视角（每推理 token 约 $2N$ FLOPs），总算力为：

$$C_{\text{total}} = C_{\text{train}} + C_{\text{inf}} \approx 6ND + 2 \kappa N D_{\text{inf}}$$

其中 $\kappa$ 为推理相对训练的单位 FLOP 真实成本系数（由于 Decode 受显存带宽限制、MFU 远低于训练，$\kappa$ 往往大于 `1`）。最小化 $L(N, D)$ 约束于固定 $C_{\text{total}}$ 时，只要 $\kappa D_{\text{inf}} \gg 3D$，把模型缩得更小并用海量数据过度训练，就能在**相同目标 loss 下大幅压低总 TCO**。这也是 [SLM 小语言模型](/models/slm) 成为企业高并发主力模型的数学根因。

### 2.5 数据受限缩放（Data-Constrained Scaling）

当唯一高质量 token 数 $U$ 受限时，若训练总量 $D > U$（重复次数 $R_D = D / U - 1$），Muennighoff et al. (2023) 给出有效数据量 $D'$ 的指数衰减模型：

$$D' = U + U \cdot R_D^* \cdot \left(1 - e^{-R_D / R_D^*}\right), \qquad R_D^* \approx 15.3$$

工程经验法则：
- **1 - 4 个 epoch**（$R_D \le 3$）：重复数据几乎保留了新数据 `85% - 95%` 的边际价值，对高纯度教科书/代码/数学子集甚至可小幅超配。
- **超过 4 - 8 个 epoch**：边际收益迅速衰减，且显著抬高记忆化（memorization）与隐私泄露风险；此时继续投入算力不如转向**质量提纯、合成数据或多模态语料**。

### 2.6 小规模代理外推与“涌现能力”争议

**可预测扩展（Predictable Scaling）两段式流程**：
1. **Loss 外推**：在极小算力预算（如最终预算的 `1/1000` 至 `1/100`）上跑多组 **IsoFLOP 曲线**（固定 $C$ 扫不同 $N, D$），配合 WSD 退火检查点拟合 $L(N, D)$ 及最优超参（`LR(C)`、`BatchSize(C)`）。
2. **Loss -> 下游指标映射**：将预测出的目标 loss 通过 Sigmoid / Logistic 映射函数关联到代码 Pass@1 或数学准确率（例如 GPT-4 在主训练启动前即凭 `< 0.1%` 算力的代理实验预测了部分 HumanEval 区间）。

**涌现能力（Emergent Abilities）的双重解读**：部分多步推理、ICL 与 CoT 能力看似在某参数阈值后“突变”出现。但 Schaeffer et al. (2023)（*Are Emergent Abilities a Mirage?*）指出，突变在很大程度上源于**非连续评测指标**（如 Exact Match / 多步全对才给 1 分）：即使单步 token 准确率随规模**平滑**上升 $p^k$，在 $k$ 步连乘后也会呈现陡峭的“相变”曲线。因此工程上外推能力时，应优先跟踪**连续指标（Bits-Per-Byte / 负对数似然 / Brier Score）**，再换算为离散准确率。

## 三、可运行代码 / 配置样例与量化算例

以下零依赖 Python 脚本（仅标准库 `math`）完成三项实操计算：**Chinchilla 最优 $(N, D)$ 求解**、**推理感知总成本对比**，以及**数据受限下的有效 token 衰减表**。

```python
import math

# Chinchilla (Hoffmann et al., 2022) Approach 3 经典拟合参数
E, A, B, ALPHA, BETA = 1.69, 406.4, 410.7, 0.34, 0.28


def chinchilla_loss(n_params: float, d_tokens: float) -> float:
    return E + A / (n_params ** ALPHA) + B / (d_tokens ** BETA)


def chinchilla_optimal(compute_flops: float) -> tuple[float, float, float]:
    """在 C = 6 * N * D 下解析求解最小化 loss 的 (N_opt, D_opt, L_min)."""
    # 由 d/dN [A N^-alpha + B (C / 6N)^-beta] = 0 解得:
    # (alpha * A) / (beta * B) * (C / 6)^beta = N^(alpha + beta)
    k = (ALPHA * A) / (BETA * B)
    n_opt = (k * ((compute_flops / 6.0) ** BETA)) ** (1.0 / (ALPHA + BETA))
    d_opt = compute_flops / (6.0 * n_opt)
    return n_opt, d_opt, chinchilla_loss(n_opt, d_opt)


def find_tokens_for_target_loss(n_params: float, target_loss: float) -> float | None:
    """给定更小的模型 N, 反解达到同一目标 loss 所需的过度训练 token 数 D."""
    rem = target_loss - E - A / (n_params ** ALPHA)
    if rem <= 0:
        return None  # 容量不足, 即使无限数据也达不到 target_loss
    return (B / rem) ** (1.0 / BETA)


def effective_tokens_data_constrained(unique_u: float, epochs: float, rd_star: float = 15.3) -> float:
    """Muennighoff et al. (2023) 有效数据量衰减公式."""
    if epochs <= 1.0:
        return unique_u * epochs
    r_d = epochs - 1.0
    return unique_u + unique_u * rd_star * (1.0 - math.exp(-r_d / rd_star))


if __name__ == "__main__":
    # 1) Chinchilla 基准: C = 5.88e23 FLOPs (对应 70B x 1.4T)
    c_budget = 6.0 * 70e9 * 1.4e12
    n_opt, d_opt, l_target = chinchilla_optimal(c_budget)
    print(f"Chinchilla 最优: N={n_opt/1e9:.1f}B, D={d_opt/1e12:.2f}T, D/N={d_opt/n_opt:.1f}, L={l_target:.4f}\n")

    # 2) 达到同一 L_target, 对比不同模型尺寸在 D_inf = 50T / 500T (kappa=2.0) 下的总 FLOPs 成本
    print("== 推理感知总成本对比 (目标同 Loss, kappa=2.0) ==")
    for n_b in (70, 50, 32, 20, 2):
        d_req = find_tokens_for_target_loss(n_b * 1e9, l_target)
        if d_req is None:
            print(f"N={n_b:2d}B -> 不可达 (容量误差超标)")
            continue
        c_tr = 6.0 * n_b * 1e9 * d_req
        tot_50t = (c_tr + 2.0 * 2.0 * n_b * 1e9 * 50e12) / 1e24
        tot_500t = (c_tr + 2.0 * 2.0 * n_b * 1e9 * 500e12) / 1e24
        print(
            f"N={n_b:2d}B | D_req={d_req/1e12:5.2f}T (D/N={d_req/(n_b*1e9):5.0f}) | "
            f"C_train={c_tr/1e24:.2f}e24 | TCO@50T={tot_50t:.2f}e24 | TCO@500T={tot_500t:.2f}e24"
        )

    # 3) 数据受限有效 token 折损 (假设唯一高质量语料 U = 1.0T)
    print("\n== 数据受限有效 Token 衰减 (U = 1.0T, R_D* = 15.3) ==")
    for ep in (1, 2, 4, 8, 16, 32):
        d_eff = effective_tokens_data_constrained(1.0, ep)
        print(f"epochs={ep:2d} | raw={ep:4.1f}T | effective={d_eff:5.2f}T | retention={d_eff/ep*100:5.1f}%")
```

### 3.2 算例结果账本与参数舍入陷阱

直接运行上述脚本（采用原论文舍入后的 `E=1.69, A=406.4, B=410.7, alpha=0.34, beta=0.28`，目标 $L = 1.9300$，按 $\kappa = 2.0$ 估算推理单位 FLOP 成本），得到以下量化对照：

| 模型尺寸 $N$ | 达到同 Loss 所需数据 $D_{\text{req}}$ | 过训比 $D/N$ | 训练算力 $C_{\text{train}}$ | 全周期总算力（$D_{\text{inf}}=500\text{T}$） | 结论 |
| ---: | ---: | ---: | ---: | ---: | --- |
| `70B` | `1.62T` | `23` | `0.68e24` | `140.68e24` | 推理阶段主导总成本 |
| `50B` | `2.06T` | `41` | `0.62e24` | `100.62e24` | 总成本下降约 `28.5%` |
| `32B` | `3.06T` | `96` | `0.59e24` | `64.59e24` | 训练接近该组参数谷底 |
| `20B` | `5.34T` | `267` | `0.64e24` | `40.64e24` | 多训 `3.3x` 数据，总成本省 `71.1%` |
| `2B` | 不可达 | 不适用 | 不适用 | 不适用 | 容量误差超过 $L_{\text{target}} - E$ |

数据受限重复衰减（唯一语料 $U = 1.0\text{T}, R_D^* = 15.3$）：

| 重复轮数（Epochs） | 原始消耗 Token | 有效等价 Token $D'$ | 相对新鲜数据保留率 |
| ---: | ---: | ---: | ---: |
| `1` | `1.0T` | `1.00T` | `100.0%` |
| `2` | `2.0T` | `1.97T` | `98.4%` |
| `4` | `4.0T` | `3.72T` | `93.1%` |
| `8` | `8.0T` | `6.62T` | `82.7%` |

*口径与数值陷阱说明：上表用原论文 Approach 3 四舍五入后的 `alpha=0.34, beta=0.28` 求解，得到理论训练谷底为 `N=32.5B, D=3.02T (D/N ≈ 92.8)` 而非 `20:1`。Besiroglu et al. (2024, Epoch AI) 的复现研究指出，这是原论文小数舍入与拟合置信区间敏感性所致；未舍入重拟合仍支持 $a \approx b \approx 0.50$ 与约 `20:1` 的训练最优比。工程立项切忌直接套用他人的舍入常数，必须在自有数据与词表上实测 IsoFLOP 曲线。*

## 四、生产踩坑与线上排障清单

| 线上现象（Symptom） | 常见根因（Root Cause） | 关键观测指标（Telemetry） | 最小修复方案（Minimal Fix） |
| --- | --- | --- | --- |
| 代理实验拟合出的大模型 loss 严重乐观，主训练偏高 `0.05+` | 小模型使用了不同数据配比、未做充分退火，或固定余弦周期未按 $C$ 重调 | 外推残差 `L_actual - L_pred` | 保证代理与目标同数据分布/同词表，改用 WSD 在每个预算点独立退火 |
| 更换词表（如 32K -> 152K）后，token 级 loss 升高误判为模型退化 | 词表变大拉高单 token 信息熵，直接对比交叉熵口径不可比 | Token-level NLL vs **BPB（Bits-Per-Byte）** | 跨词表缩放实验统一换算为字节级损失 $\text{BPB} = \frac{\mathcal{L} \cdot N_{\text{tok}}}{\ln 2 \cdot N_{\text{bytes}}}$ |
| 极小代理模型（`< 50M`）拟合的幂律斜率在大规模失效 | 小模型 embedding 占比过高、batch size/LR 未对齐且受初始化噪声主导 | 不同规模段斜率漂移 | 代理规模下限设在 `100M - 300M` 以上，结合 `muP` 保持超参一致 |
| Loss 外推准确，但目标模型在代码/数学榜单上不及预期 | 仅用通用网页 loss 预测垂类推理；或代理集存在基准污染抬高了映射曲线 | 分领域留出集 BPB（代码/数学/网页） | 分领域独立拟合 loss 与下游 Sigmoid 映射，并先完成去污染校验 |
| 对同一份 500B 语料重复训 15 个 epoch 后，训练 loss 极低但验证集反弹 | 过度重复突破数据受限拐点，模型进入逐字背诵而非泛化 | `val_loss - train_loss` 剪刀差、记忆复现率 | 单份语料重复尽量 <= 4 epochs；高重复前先做强过滤、合成改写与多样性扩充 |
| 按 $2 N D_{\text{inf}}$ 选出的“最优小模型”上线后未省钱 | 忽略了长上下文 **KV Cache 显存开销** 与低并发下 Decode 带宽瓶颈 | 实际单卡 Goodput、USD / 1M output tokens | 在 TCO 公式中引入实测单 token 服务单价（含 KV 显存、量化精度与 SLA 并发） |

::: details 进阶深挖：IsoFLOP 曲线拟合流程与词表无关指标（BPB）
1. **标准 IsoFLOP 拟合 4 步法**（Chinchilla Approach 2）：
   - 选定 4-6 档小算力预算（如 $C \in \{10^{18}, 3\times 10^{18}, 10^{19}, 3\times 10^{19}, 10^{20}\}$ FLOPs）。
   - 每档预算固定 $C$，均匀采样 6-8 个模型尺寸 $N_i$（对应 $D_i = C / 6N_i$），每个点用 WSD 完整退火并按 `muP` 或小网格取最优 LR。
   - 在每条等算力曲线上对 $(\log N, L)$ 做二次抛物线拟合，找到谷底 $N_{\text{opt}}(C)$ 与 $L_{\text{min}}(C)$。
   - 对 $(\log C, \log N_{\text{opt}})$ 做线性回归得到斜率 $a$ 与截距，外推至目标大算力预算（如 $10^{24}$ FLOPs）。
2. **Bits-Per-Byte（BPB）换算**：当比较两个不同 tokenizer 的模型时，大词表把更长词组压成 1 个 token，平均每 token 携带信息更多，因此交叉熵 $\mathcal{L}_{\text{tok}}$ 天然更高。乘以压缩率 $N_{\text{tok}} / N_{\text{bytes}}$ 并除以 $\ln 2$ 转为 **每字节比特数（BPB）** 后，所有词表回到同一物理压缩标尺。
3. **MoE 稀疏缩放律要点**：实验（如 Ludziejewski et al., 2024）表明，MoE 的有效损失同时受激活参数 $N_{\text{active}}$、总参数 $N_{\text{total}}$ 与细粒度系数 $G$ 共同驱动；在给定算力预算下增加细粒度专家数能持续降低最优 loss，直到被 AllToAll 通信与显存容量上限拦截。
:::

## 五、延伸阅读与关联实验

- **姊妹篇（应用侧能力边界）**：[缩放规律与模型能力边界](/basics/scaling-capacity-boundaries)
- **预训练目标与 WSD 调度**：[预训练目标、调度与监控指标](/pretraining/pretrain) | [大模型训练全流程（从 0 到 1）](/pretraining/llm-training-pipeline)
- **数据墙与合成数据**：[数据工程与合成数据](/pretraining/data-engineering) | [合成数据质量治理手册](/interview/synthetic-data-quality-governance-playbook)
- **稀疏与小模型路线**：[MoE 训练与专家并行](/pretraining/moe-training) | [SLM 小语言模型](/models/slm) | [前沿模型架构演化](/models/frontier-models-2025)
- **第二条缩放曲线**：[推理时缩放（Test-Time Scaling）](/inference/test-time-scaling) | [推理模型与慢思考](/advanced/reasoning-models) | [推理算力预算路由手册](/interview/test-time-compute-budget-routing-playbook)

## 六、高频面试追问

**Q1：Kaplan（2020）和 Chinchilla（2022）的核心分歧是什么？为什么会产生分歧？**
给定更多训练算力，Kaplan 认为应优先把大部分预算投给模型参数（$N \propto C^{0.73}, D \propto C^{0.27}$）；Chinchilla 修正为参数和数据应**大致等比例增长**（$N \propto C^{0.50}, D \propto C^{0.50}$，经验约 `20 tok/param`）。分歧根因有二：Kaplan 对不同规模实验沿用了**固定的余弦衰减周期**（未针对各自预算退火完毕），且**参数统计剔除了词表 embedding**，扭曲了小模型区域的拟合斜率。

**Q2：既然 Chinchilla 得出“1 参数配 20 token”最优，为什么 Llama 3 8B 喂了 15T tokens（1875:1）？**
因为 Chinchilla 优化的只是**训练阶段**的 FLOPs 最小化，完全忽略了模型上线后的**推理部署成本**。像 7B/8B 这类面向海量并发与端侧部署的模型，全生命周期推理 token 量 $D_{\text{inf}}$ 往往是训练数据量的几十到上千倍。虽然把 8B 过度训练到 15T 增加了训练开销，但换来更小的推理显存、更低延迟和显著下降的总体拥有成本（TCO）。

**Q3：过度训练有极限吗？能不能把一个 1B 模型喂 100T tokens 追上 70B？**
不能。由 $L(N, D) = E + A N^{-\alpha} + B D^{-\beta}$ 可见，即使数据量 $D \to \infty$ 使采样误差项 $B D^{-\beta} \to 0$，模型仍受限于**容量误差下界** $E + A N^{-\alpha}$。1B 模型参数量决定了其知识存储与复杂推理表征的天花板，过度训练只能无限逼近 1B 自身的渐近极限，无法跨过容量鸿沟追平训练充分的 70B。

**Q4：什么是“数据墙（Data Wall）”？同一份高质量语料重复训几个 epoch 性价比最高？**
数据墙指公开互联网高质量人类文本增速远慢于训练算力扩张，纯靠抓新网页难以支撑下一代扩展。根据 Data-Constrained Scaling 规律，唯一高质量语料重复 **1 - 4 个 epoch** 几乎不损失边际价值（保留约 85% 以上有效性）；超过 4 - 8 个 epoch 后收益快速衰减并加剧过拟合与背诵。破局路径包括细粒度质量过滤、合成数据（尤其带执行验证器的代码/数学数据）、多模态语料及推理时缩放。

**Q5：公司要花数百万美元训一个大模型，如何用“可预测扩展”降低试错风险？**
采用小规模代理实验 + IsoFLOP 两段式外推：先在最终预算千分之一到百分之一的算力上，保持**同数据配比、同 tokenizer、WSD 独立退火**，拟合出跨预算的 $L(N, D)$ 曲线以及 `LR(C)`、`BatchSize(C)` 最优超参（配合 `muP` 迁移）；再用分领域（代码/数学/通用）连续指标（BPB）建立到下游基准的 Sigmoid 映射。若中途主训练实际 loss 偏离预测曲线超过阈值，可尽早停机排障。

**Q6：如何客观看待“涌现能力（Emergent Abilities）”？它到底是真实现象还是假象？**
两者兼有。在业务体验上，多步算术、复杂工具调用、CoT 推理确实在模型超过某规模后才从“不可用”跃升为“可用”。但学术界（Schaeffer et al., 2023）已证明，曲线上的剧烈“突变”很大程度来自**非连续度量指标**（如 Exact Match 多步连乘放大）；换用连续指标（如 token 概率、BPB）后性能提升往往是平滑可预测的。面试中同时点出体验跃迁与度量放大效应最稳妥。

**Q7：训练时缩放（Pre-training Scaling）和推理时缩放（Test-Time Scaling）如何互补？**
训练时缩放通过增大 $N, D$ 提升模型的**内化知识与直觉先验**，属于一次性固定投入（CapEx）；推理时缩放通过让模型在回答前多生成思考 token、搜索或验证，把难题的准确率推高，属于按请求付费的可变投入（OpEx）。二者正交互补：没有扎实的预训练先验，推理期延长思考只会原地兜圈；有了推理时缩放，中等尺寸模型在复杂难题上可以按需分配算力，达到更大基座的效果。
