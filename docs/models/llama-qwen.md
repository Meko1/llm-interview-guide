---
title: "LLaMA 与 Qwen 架构演进：标准开源配方、逐代变更与商用选型"
stageId: l2-foundation
trackRole: deep-dive
order: 222
difficulty: 基础
readingTime: 24 分钟
updated: "2026-12"
prerequisites:
  - text: 经典模型盘点与架构谱系
    link: /models/classic-models
  - text: 归一化与激活函数
    link: /basics/normalization
  - text: 分词器与词表设计
    link: /basics/tokenizer
outcomes:
  - 能够完整背诵并解释现代开源 LLM 标准配方（Decoder-Only + Pre-RMSNorm + SwiGLU + RoPE + GQA）的每项动机
  - 能够逐代对比 LLaMA 1 / 2 / 3 / 4 与 Qwen 1 / 2 / 2.5 / 3 的架构、数据、词表与对齐变化
  - 能够解释 Qwen3 用 QK-Norm 取代 QKV Bias 以及 LLaMA 3 扩词表到 128K 的收益与显存代价
  - 能够在企业落地中准确抉择 Qwen vs LLaMA、Base vs Instruct 与协议合规边界
---

# LLaMA 与 Qwen 架构演进

::: tip 对应主线章节
从应用开发者视角理解词表压缩率、KV Cache 与模型内部机制如何直接影响账单与延迟，请见 **[L2-01 面向应用开发者的模型内部机制](/learn/l2-foundation/01-internals-for-app-devs)** 与 **[L4-04 微调与后训练决策](/learn/l4-mastery/04-finetuning-and-adaptation)**。
:::

> **定位与姊妹页分工**：本页聚焦 **LLaMA（Meta）与 Qwen（阿里）两条开源主线的逐代架构演进、设计动机与商用对比**。更广的模型谱系见 [经典模型盘点](/models/classic-models)；DeepSeek MLA/MTP/GRPO 见 [DeepSeek 专题](/models/deepseek)；国内全厂商生态见 [中文大模型生态全景](/models/chinese-llm-landscape)。

## 一、2025-2026 现状校准：架构趋同、数据与 MoE 决胜

面试官问“LLaMA 1 到 3 架构几乎没变，为什么效果差了两个时代？”或“Qwen3 相对 Qwen2.5 改了什么？”，考察的不是死背参数表，而是**区分“哪些改动贡献能力上限，哪些改动服务训练稳定与推理经济性”**：

- **能力跃迁的主要驱动力**：预训练数据量与清洗配比（`1T -> 15T -> 36T` tokens）、高质量合成数学/代码数据、退火（Mid-training / Annealing）以及后训练 RLVR。
- **架构微调的主要驱动力**：
  - **省推理显存 / 成本**：MHA -> GQA、大词表提升压缩率、Dense -> MoE（Llama 4 与 Qwen3 旗舰全面转向 MoE）。
  - **稳大规模训练**：Post-Norm -> Pre-RMSNorm、QKV Bias -> **QK-Norm** 压制注意力 logits 尖刺。
  - **统一交互形态**：Qwen3 率先在开源全系引入**思考 / 非思考混合模式**。

### 现代开源 LLM 的“标准稠密配方”

```text
Modern Open LLM ≈ Decoder-Only + Pre-RMSNorm (+ QK-Norm) + SwiGLU + RoPE (高 base + YaRN) + GQA + 无 Bias + 128K~152K 大词表
```

## 二、LLaMA 系列逐代演进（Meta）

| 维度 | LLaMA 1 (2023.02) | LLaMA 2 (2023.07) | LLaMA 3 / 3.1 (2024) | Llama 4 Scout / Maverick (2025.04) |
| --- | --- | --- | --- | --- |
| **架构形态** | Dense | Dense | Dense | **MoE（16 / 128 专家 + 1 共享专家）** |
| **参数规模** | 7B / 13B / 33B / 65B | 7B / 13B / 70B | 8B / 70B / 405B | 109B-A17B / 400B-A17B |
| **训练 Token 量** | 1.0–1.4T | 2.0T | **15T+** | **~22T–40T（原生多模态）** |
| **词表大小** | 32K (SentencePiece) | 32K | **128K (Tiktoken BPE)** | **200K** |
| **上下文窗口** | 2K | 4K | 8K -> **128K (3.1)** | **10M (Scout) / 1M (Maverick)** |
| **注意力机制** | MHA | 70B 引入 GQA | **全系 GQA (8 KV 头)** | GQA + **iRoPE**（交替局部 RoPE 与 NoPE 全局层） |
| **后训练对齐** | 无（仅 Base） | SFT + 拒绝采样 + PPO | SFT + 拒绝采样 + DPO | SFT + 在线 RL + 轻量 DPO |

- **LLaMA 1**：将 Chinchilla 理念推向 **Inference-Optimal Over-Training**——用 `1T` token 过量训练小尺寸模型（远超 Chinchilla `20×N`），开启开源“训练多花钱、推理长期省钱”路线。
- **LLaMA 2**：首次开放 RLHF 对齐的 Chat 权重，70B 引入 GQA-8 将 KV Cache 压缩 8 倍，并将 Helpful RM 与 Safety RM 拆开训练。
- **LLaMA 3 / 3.1**：**数据工程与词表的典范**——15T 精洗语料 + 128K 词表（英文/代码压缩率明显提升）；3.1 通过分阶段长文本 CPT + 将 RoPE `theta` 提高到 `500,000` 扩至 128K 上下文。
- **Llama 4**：正式告别纯 Dense 旗舰，转向原生早期融合多模态 MoE；Scout 引入 **iRoPE（Interleaved attention without positional embeddings in global layers + 温度缩放）** 探索超长上下文外推。

## 三、Qwen 系列逐代演进（阿里通义）

| 维度 | Qwen 1 (2023) | Qwen 2 (2024.06) | Qwen 2.5 (2024.09) | Qwen 3 (2025.04) |
| --- | --- | --- | --- | --- |
| **架构形态** | Dense | Dense + MoE (57B-A14B) | Dense + 专项 (Coder/Math) | **Dense (0.6B–32B) + MoE (30B-A3B / 235B-A22B)** |
| **训练 Token 量** | ~3T | 7T | **18T** | **36T（119 种语言）** |
| **词表大小** | **151,851 (~152K)** | ~152K | ~152K | ~152K |
| **上下文窗口** | 2K–32K | 32K–128K | 128K | 32K–128K（后续更新扩至 256K+） |
| **注意力关键细节** | MHA + QKV Bias | 全系 GQA + QKV Bias | GQA + QKV Bias | GQA + **QK-Norm（移除 QKV Bias）** |
| **核心创新** | 中文大词表先驱 | DCA + YaRN 长窗 | 高质合成数据与专项全家桶 | **混合思考模式 + 细粒度 MoE + 在线 RL (GSPO)** |

### Qwen3 值得重点掌握的三项工程决策

1. **用 QK-Norm 取代 QKV Bias**：Qwen 1–2.5 为改善长度外推保留了注意力 QKV 偏置；但随着训练数据扩到 36T 与 MoE/RL 深度加深，**QK-Norm（对 $Q$ 和 $K$ 在点积前各自做 RMSNorm）**能从数学根源上界定注意力 logits 的尺度，显著压低大规模训练中的 Loss Spike 与熵崩风险（后续部分衍生更新与 Gemma 2/3 亦采用该范式）。
2. **思考 / 非思考模式（及后续 Instruct / Thinking 分版演进）**：Qwen3 初版支持通过 `enable_thinking`（`/think` vs `/no_think`）在单模型内按需切换长 CoT 慢思考与直接快答，用 **Thinking Budget** 灵活权衡延迟与准确率（后续 2507 迭代也提供了各自拉满上限的专用 Instruct 与 Thinking 权重）。
3. **高性价比中小 MoE（`Qwen3-30B-A3B`）**：30B 总参仅激活 **3B**，单张消费/推理卡（4-bit ~18GB）即可跑出极高解码速度，成为 Agent 子任务与本地私有化热门选择。

## 四、量化算例：大词表（32K vs 128K vs 152K）的 Embedding 参数代价

面试高频追问：“词表越大压缩率越高，为什么不把词表扩到 100 万？”下面用精确计算看清**小模型上的 Embedding 占比陷阱**：

```python
def vocab_param_share(total_params_b: float, vocab_size: int, hidden_size: int, tied: bool) -> dict[str, float]:
    """计算词嵌入层 (+ lm_head) 占总参数量的比例。"""
    mult = 1 if tied else 2
    emb_params = mult * vocab_size * hidden_size
    share_pct = emb_params / (total_params_b * 1e9) * 100.0
    return {
        "vocab": vocab_size,
        "hidden": hidden_size,
        "tied": float(tied),
        "emb_params_b": round(emb_params / 1e9, 3),
        "share_pct": round(share_pct, 1),
    }

# 对比 LLaMA 2 7B (32K, untied), LLaMA 3 8B (128K, untied), Qwen3 0.6B (152K, tied), Qwen2.5 7B (152K, untied)
print("LLaMA-2 7B  (32K, untied) :", vocab_param_share(6.74,  32000, 4096, tied=False))
print("LLaMA-3 8B  (128K, untied):", vocab_param_share(8.03, 128256, 4096, tied=False))
print("Qwen2.5 7B  (152K, untied):", vocab_param_share(7.62, 152064, 3584, tied=False))
print("Qwen3 0.6B  (152K, tied)  :", vocab_param_share(0.60, 151936, 1024, tied=True))
```

结果非常直观：
- **LLaMA-2 7B**（32K, untied）：词表仅占 **`0.262B`（`3.9%`）**；
- **LLaMA-3 8B**（128K, untied）：词表跃升至 **`1.051B`（`13.1%`）**；
- **Qwen2.5 7B**（152K, untied）：词表占 **`1.090B`（`14.3%`）**；
- **Qwen3 0.6B**（152K）：**必须启用权重绑定（Tied Embeddings：`embed_tokens` 与 `lm_head` 共享权重）**，即便绑定仍占 **`0.156B`（`26.0%`）**，若不绑定将吃掉超过一半参数。同时输出层 Softmax `logits (B, T, V)` 显存随 `V` 线性暴涨（训练需配 Liger `FusedLinearCrossEntropy`）。

## 五、LLaMA vs Qwen 企业商用选型对比

| 选型维度 | LLaMA 系列 (Meta) | Qwen 系列 (阿里) |
| --- | --- | --- |
| **中文 / 亚太语言 Token 效率** | 中（Llama 3 较 2 改善，仍逊于 Qwen） | **极高**（同篇中文省约 15%–35% tokens） |
| **开源商用协议** | 自定义 Llama Community License（含 MAU 7 亿限制、署名与衍生命名要求、EU 多模态条款等） | **主力全系 Apache 2.0**（商用最宽松，少数早期/特定 72B 需逐版本核对 `LICENSE`） |
| **尺寸谱系完整度** | 偏少（缺 14B/32B 中间黄金档） | **极全（0.6B / 1.7B / 4B / 8B / 14B / 32B / 30B-A3B / 235B-A22B）** |
| **配套生态（VL/Coder/Emb/Rerank）** | 通用为主，衍生靠社区 | **官方一站式全家桶**（含 `Qwen-VL`、`Qwen-Coder`、`Qwen-Embedding`） |
| **推荐选型场景** | 纯英文/欧美合规偏好、海外客户指定 | **中文/多语言业务、微调底座、端侧/单卡部署、国内私有化** |

## 六、常见选型踩坑与排障表

| 踩坑现象 | 根因诊断 | 修复方案 |
| --- | --- | --- |
| **拿 Instruct 模型做大规模领域继续预训练（CPT）** | 大量无格式原始文档冲毁了 Instruct 原有的对话与安全对齐分布 | 大规模 CPT 一律从 **Base** 起步，再接 SFT + DPO；仅做少量任务问答微调才选 **Instruct** |
| **152K 词表模型 SFT 时 80G 卡也轻易 OOM** | 标准 PyTorch CrossEntropy 实体化整张 `(B, T, 152064)` FP32 logits（`B=4, T=4096` 单步即 **~9.3 GiB**） | 开启 **Liger-Kernel / Unsloth Chunked Cross-Entropy** 融合算子 |
| **商用发布未核对 Llama / 特定 Qwen 版本的 `LICENSE`** | 误以为所有开放权重模型都是 MIT/Apache 2.0 | 上线前由法务核查目标 exact repo 的 `LICENSE`（关注 MAU 限制、衍生模型命名与蒸馏条款） |
| **GQA KV 头数与张量并行 `TP` 不能整除** | 如 `Qwen3` 某型号有 4 或 8 个 KV 头，强行开 `TP=16` 导致 KV 需跨卡复制 | 尽量使 `TP` 整除 `n_kv_heads`（例如 `n_kv=8` 配 `TP=1/2/4/8`） |

## 七、延伸阅读

- [DeepSeek 专题](/models/deepseek)：对比 Qwen/LLaMA 的 GQA vs DeepSeek MLA
- [中文大模型生态全景](/models/chinese-llm-landscape)：国内全厂商与开源工具链
- [分词器与词表设计](/basics/tokenizer)：BPE 算法与中文压缩率实测
- [归一化与激活函数](/basics/normalization)：RMSNorm、SwiGLU 与 QK-Norm 数值实验
- [微调训练工具链实战](/finetuning/training-frameworks)：Qwen / LLaMA 模板与 Liger 配置

## 八、高频面试追问

**Q1：LLaMA 1 到 LLaMA 3 架构几乎没怎么大改，为什么能力提升如此巨大？**
核心贡献按权重排：**1）数据规模与质量飞跃**（`1.4T -> 15T+` tokens，系统化的去重、启发式与模型质量打分过滤、代码/数学配比提升与末期高质量退火）；**2）词表从 32K 扩到 128K**（显著提高代码和多语言压缩率，变相扩长有效上下文）；**3）后训练管线升级**（大规模拒绝采样 + 多轮 SFT/DPO）；**4）长上下文分阶段 CPT**（RoPE base 抬高到 500K 扩至 128K）。

**Q2：为什么小尺寸模型（如 0.6B/1.7B/3B）普遍采用 Tied Embeddings，而 70B 大模型通常 Untied？**
词表矩阵大小为 `V × d`，在小模型上 `d` 虽小但层数与总参极少，若输入 `embed_tokens` 与输出 `lm_head` 不共享，词表会吃掉 **30%–50%** 的总参数量，严重挤压用于推理的 Transformer 层容量；而在 70B 大模型中，两份词表合计也仅占 **~3%**，解绑（Untied）让“输入表征空间”和“输出概率预测空间”各自优化能带来稳定的困惑度收益。

**Q3：GQA 里的 KV 头数为什么工程上最常选 4 或 8？**
一是**精度-显存甜点**：MQA（1 个 KV 头）压得最狠但容易出现长上下文质量损失与训练不稳定；4–8 个 KV 头在实测中几乎追平 MHA 质量，同时把 KV Cache 砍掉 **75%–93%**。二是**硬件并行对齐**：4 和 8 恰好能被主流机内张量并行度 `TP=2/4/8` 整除，避免每张 GPU 重复缓存同一份 KV 头。

**Q4：为什么 Llama 4 Scout 的 `iRoPE` 会在部分全局注意力层去掉位置编码（NoPE）？**
标准 RoPE 在远超训练长度的外推（如从 256K 推到 10M）时，高频/低频旋转角相位偏移会导致注意力分布坍塌。`iRoPE` 将**带 RoPE 的局部块注意力层**（负责精确近邻局部顺序）与**不带显式位置编码（NoPE）的全局注意力层**（依赖因果掩码隐式编码位置，并配合推理期注意力温度缩放抑制熵增）交替堆叠，从而以更低显存和更稳的数值特性支撑超长上下文。

**Q5：做企业中文垂直微调，为什么“Qwen 14B/32B Instruct + Apache 2.0”常被选为默认起点？**
四点叠加：1）**黄金显存档位**：14B/32B 填补了 LLaMA `8B`（太弱）与 `70B`（太贵）之间的巨大空档，单卡 40G/80G 即可 FP8/AWQ 流畅服务；2）**中文压缩率高**，同等吞吐下账单更低；3）**Apache 2.0 商用零顾虑**；4）`ms-swift` / `LLaMA-Factory` / `vLLM` / `MindIE` 对 Qwen 均为 Day-0 优先级支持。
