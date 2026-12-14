---
title: "经典模型盘点与架构谱系：三条路线分化与演进脉络"
stageId: l1-starter
trackRole: deep-dive
order: 221
difficulty: 入门
readingTime: 23 分钟
updated: "2026-12"
prerequisites:
  - text: L1-01 建立大模型心智模型
    link: /learn/l1-starter/01-mental-model
  - text: Transformer 架构详解
    link: /basics/transformer
  - text: 大模型发展史
    link: /beginner/llm-history
outcomes:
  - 能够按“三条架构路线 -> 动机 -> 取舍”而非死记时间表，系统梳理主流模型谱系
  - 能够解释 Decoder-Only 胜出生成赛道以及 Encoder-Only 坚守 Embedding/Rerank 的结构性原因
  - 能够准确复述 GPT、BERT、T5、Mixtral、LLaMA、Qwen、DeepSeek 的核心里程碑贡献
  - 能够将早期 Transformer 与 2025-2026 现代主力架构的 7 项组件升级逐一对应
---

# 经典模型盘点与架构谱系

::: tip 对应主线章节
从零建立大模型应用开发者的全局心智模型与 Token/成本直觉，请见 **[L1-01 建立大模型心智模型](/learn/l1-starter/01-mental-model)** 与 **[L2-01 面向应用开发者的模型内部机制](/learn/l2-foundation/01-internals-for-app-devs)**。
:::

> **定位与姊妹页分工**：本页聚焦 **大模型架构谱系纵览与里程碑模型（2017–2026）**，回答“各条路线如何分化、为何 Decoder-Only 胜出”。具体分支深挖见 [LLaMA 与 Qwen 架构演进](/models/llama-qwen)、[DeepSeek 专题](/models/deepseek)、[中文大模型生态全景](/models/chinese-llm-landscape) 与 [2025-2026 前沿模型盘点](/models/frontier-models-2025)；偏底层注意力与归一化公式见 [模型架构全景](/basics/model-architecture-landscape)。

## 一、2025-2026 现状校准：统一于 Decoder-Only，但内部已全面分化

面试官问“盘点一下你了解的大模型”，**低分答法是流水账式背模型名和参数量**；**高分答法是“路线分化 -> 里程碑问题 -> 架构组件收敛 -> 业务选型取舍”**。

到 2026 年，生成式模型表面上统一于 **Decoder-Only**，但内部已演进出三条清晰方向：
1. **稀疏化（Dense -> MoE）**：从 Mixtral 8×7B 到 DeepSeek-V3、Qwen3-MoE、Llama 4，旗舰模型全面采用稀疏混合专家以解耦“知识容量”与“单 token 计算量”。
2. **KV 压缩与混合注意力**：GQA 成为默认标配；MLA（低秩潜空间压缩）与 **Softmax + 线性注意力/SSM 混合层**（如 Jamba、MiniMax-01）打破长上下文显存墙。
3. **快慢思考合流与原生多模态**：单一模型通过后训练 RLVR 同时覆盖直答对话、长思维链推理、工具调用与图文音视频原生理解。

## 二、三条 Transformer 架构路线的分化与归宿

```text
                       Transformer (Vaswani et al., 2017)
                                      │
          ┌───────────────────────────┼───────────────────────────┐
          ▼                           ▼                           ▼
     Encoder-Only               Decoder-Only              Encoder-Decoder
    (双向自注意力)              (单向因果注意力)           (双向编码 + 因果解码)
          │                           │                           │
    BERT / RoBERTa / DeBERTa    GPT / Claude / Gemini     T5 / BART / Flan-T5
    ModernBERT (2024)           LLaMA / Qwen / DeepSeek   Whisper / 专用翻译
    统治 Embedding & Rerank     统治生成 / 对话 / Agent    退出通用 LLM 主舞台
```

| 架构路线 | 注意力可见性 | 典型预训练目标 | Token 监督密度 | KV Cache 增量推理 | 2026 生态地位 |
| --- | --- | --- | ---: | --- | --- |
| **Encoder-Only** | 全序列双向 | MLM（掩码完形填空，约 15% 词元） | ~15% | 不适用（非生成） | **主力：Embedding / Rerank / 轻量护栏分类器** |
| **Decoder-Only** | 因果单向（仅看前文） | CLM（下一 Token 预测） | **100%** | **天然原生支持** | **绝对主流：几乎全部通用与推理 LLM** |
| **Encoder-Decoder** | 编码双向 + 解码单向 + 交叉 | Span Corruption（片段还原） | ~15%–30% | 需维护 Self + Cross KV | 小众：语音识别（Whisper）、传统翻译、多模态编码子模块 |

### 为什么 Decoder-Only 最终赢下通用 LLM 赛道？

1. **监督信号利用率最高**：CLM 对序列中**每一个 Token** 都计算交叉熵损失，而 MLM 只对被 mask 的 ~15% 计算损失。
2. **推理期 KV Cache 与工程栈最简洁**：同一组权重同时承担“理解 Prompt（Prefill）”和“逐词生成（Decode）”，前缀缓存、Continuous Batching 与 PagedAttention 调度无双塔割裂。
3. **规模化与零样本泛化（ICL）**：经验上 Decoder-Only 在万亿 Token + 百亿/千亿参数下的 Scaling Law 最平滑，且通过“指令即前缀续写”把分类、抽取、翻译、代码、推理统一为单一接口。
4. **矩阵秩优势（理论视角）**：双向注意力对称易出现表征低秩退化倾向，而因果下三角注意力矩阵在每一步天然满秩（非奇异）。

> **注意 BERT 的新演进**：BERT 并没有消失——RAG 检索栈里的 **BGE、GTE、E5、ModernBERT** 与 **Guardrail 分类器**仍大量采用 Encoder-Only；同时 2024–2026 也出现了基于 **Qwen/Mistral 等 Decoder-Only 移除因果掩码或取末位 token 对比学习** 的大尺寸 Embedding 模型（如 Qwen3-Embedding），两者按延迟预算分工共存。

## 三、四大里程碑家族：每一代解决了什么核心问题

### 3.1 GPT 系列（闭源范式定义者）

| 里程碑模型 | 发布年份 | 核心跨越（回答的行业问题） |
| --- | ---: | --- |
| **GPT-1** | 2018 | 验证“无监督生成式预训练 + 有监督微调”可行 |
| **GPT-2 (1.5B)** | 2019 | “语言模型即多任务学习器”，初步展现 Zero-shot 能力 |
| **GPT-3 (175B)** | 2020 | **In-Context Learning（上下文学习）**：免更新参数、靠示例即可适配任务 |
| **InstructGPT** | 2022 | **RLHF 对齐**：1.3B 对齐模型人类偏好胜过 175B Base——“对齐比纯堆参数便宜” |
| **ChatGPT / GPT-4** | 2022–2023 | 对话产品化引爆全行业；多模态理解与复杂推理大跃迁 |
| **GPT-4o** | 2024 | 端到端全模态（Omni）低延迟语音/视觉/文本统一建模 |
| **o1 / o3 -> GPT-5** | 2024–2025 | **RLVR 慢思考推理 -> 快慢思考合流与工具交织推理** |

### 3.2 闭源三巨头定位对比

| 厂商 / 系列 | 历史基因与代表优势 | 典型企业首选场景 |
| --- | --- | --- |
| **OpenAI (GPT / o 系列)** | 范式开创者、全栈工具链与生态标准（OpenAI API 兼容协议） | 通用推理、综合 Agent、Realtime 语音 |
| **Anthropic (Claude 系列)** | Constitutional AI 安全对齐、长程代码工程、Agent Harness、MCP 协议发起者 | Coding Agent、复杂文档审阅、工具编排 |
| **Google (Gemini 系列)** | 原生全模态（含长视频/音频）、百万级超长上下文、TPU 全栈性价比 | 多模态理解、超长上下文检索、高性价比 Flash 路由 |

### 3.3 开源关键转折点：LLaMA -> Mixtral -> Qwen -> DeepSeek

- **LLaMA 1/2/3（Meta）**：确立开源标准稠密配方，推动“Over-Training（推理最优过量训练）”共识。
- **Mistral 7B / Mixtral 8×7B（Mistral AI）**：`Mixtral 8×7B`（总参 47B / 激活 13B）是首个现象级开源 MoE，把稀疏专家架构从行业传闻变成可复现工程现实。
- **Qwen 1–3（阿里）**：原生 152K 多语言大词表、0.5B 到 235B 全尺寸 + 专项全家桶 + Apache 2.0 宽松协议，成为中文乃至全球二次微调第一底座。
- **DeepSeek-V2/V3/R1（深度求索）**：MLA 极致 KV 压缩 + 细粒度无辅助损失 MoE + 细粒度 FP8 训练 + GRPO 纯 RL 推理，公开详尽技术报告直接重塑全行业成本预期。

## 四、早期 Transformer (2017) vs 现代 LLM (2026) 架构升级对照

| 架构组件 | 原始 Transformer (2017) | 现代主力 LLM (2025-2026) | 演进核心收益 |
| --- | --- | --- | --- |
| **整体拓扑** | Encoder-Decoder | Decoder-Only | 100% Token 监督、单塔 KV Cache 简洁 |
| **归一化位置与算子** | Post-Norm + LayerNorm | **Pre-Norm + RMSNorm（+ QK-Norm）** | 深层梯度稳定、省均值计算、压制注意力 logit 尖刺 |
| **FFN 激活函数** | ReLU（2 矩阵） | **SwiGLU**（3 矩阵门控，中间维约 $\frac{8}{3}d$） | 同参数量下困惑度与推理表现更优 |
| **位置编码** | 固定正弦绝对编码 | **RoPE**（+ YaRN / NTK / M-RoPE / iRoPE） | 内积显式承载相对距离，支持长上下文与多模态外推 |
| **注意力机制** | MHA（每头独立 KV） | **GQA / MLA**（+ 局部滑动窗口 / 线性混合） | KV Cache 显存压降 4×–20× |
| **参数扩展方式** | Dense 稠密全激活 | **MoE 稀疏激活**（细粒度 + 共享专家） | 总容量与单 token FLOPs 解耦 |
| **偏置项 (Bias)** | 线性层普遍带 bias | 绝大多数线性层去掉 bias | 减少显存与算子开销，大模型下收益可忽略 |

### 快速估算脚本：对比同总参 Dense vs MoE 与 MHA vs GQA

```python
def compare_kv_and_active_params(
    name: str, total_b: float, active_b: float, layers: int, n_q: int, n_kv: int, d_head: int, seq_len: int = 32768
) -> dict[str, float | str]:
    """估算单条 BF16 序列的 KV Cache 占用 (GiB) 与激活参数比例。"""
    kv_bytes_per_tok = 2 * layers * n_kv * d_head * 2  # K+V, BF16=2B
    kv_gib = kv_bytes_per_tok * seq_len / (1024 ** 3)
    return {
        "model": name,
        "total_b": total_b,
        "active_b": active_b,
        "active_ratio_pct": round(active_b / total_b * 100, 1),
        "kv_32k_gib": round(kv_gib, 2),
        "kv_compress_vs_mha": round(n_q / n_kv, 1),
    }

print(compare_kv_and_active_params("70B Dense MHA (假想)", 70, 70, 80, 64, 64, 128))
print(compare_kv_and_active_params("70B Dense GQA-8",     70, 70, 80, 64, 8,  128))
print(compare_kv_and_active_params("235B-A22B MoE GQA-4", 235, 22, 94, 64, 4, 128))
```

## 五、常见认知误区与纠偏表

| 常见误区 | 事实纠偏 |
| --- | --- |
| **“开源和闭源只要看公开榜分数一样就能平替”** | 公开榜常有饱和/污染；企业替换必须实测**复杂多轮工具调用稳定性、长上下文抗干扰、安全误拒率与 P95 延迟/总拥有成本（TCO）** |
| **“BERT 已经彻底过时没人用了”** | 生成任务退出，但在**毫秒级意图路由、护栏安全分类、BGE/ModernBERT 向量检索与 Cross-Encoder 精排**中仍是性价比王者 |
| **“Decoder-Only 绝对不能做双向上下文表示”** | 只需微调阶段去掉因果掩码（如 LLM2Vec）或配合指令前缀对比学习，Decoder-Only 也能训出顶尖 Embedding，只是推理比百 M 级 BERT 贵 |
| **“参数量越大推理一定越慢”** | MoE 打破了这一直觉：235B 总参 / 22B 激活在低并发下延迟接近 22B Dense，远快于 70B Dense（但**显存仍需装下 235B 总权重**） |

## 六、延伸阅读

- [LLaMA 与 Qwen 架构演进](/models/llama-qwen)：两大开源主线的逐代变更与选型
- [DeepSeek 专题](/models/deepseek)：MLA、DeepSeekMoE、FP8、MTP 与 GRPO/R1
- [中文大模型生态全景](/models/chinese-llm-landscape)：国内厂商矩阵、数据集与中文评测基准
- [2025-2026 前沿模型盘点](/models/frontier-models-2025)：最新闭源与开源旗舰横评
- [小语言模型与端侧部署（SLM）](/models/slm)：0.5B–10B 轻量模型与端云协同

## 七、高频面试追问

**Q1：如果面试官让你 60 秒回答“为什么现代大模型几乎全是 Decoder-Only”？**
按四点答：1）**训练效率**：CLM 每个 token 都有监督信号（100% vs MLM 15%）；2）**推理与系统友好**：单塔架构天然适配 KV Cache 增量解码、Prefix Caching 与 PagedAttention；3）**接口统一**：把所有 NLP/代码/推理任务统一成条件续写，大规模下涌现 In-Context Learning；4）**生态惯性与 Scaling 实证**：工程工具链与千卡训练配方最成熟。

**Q2：Encoder-Decoder（如 T5 / Flan-T5）在今天还有什么不可替代的应用场景吗？**
在**强跨模态/强对齐固定转换任务**中依然非常高效，典型例子是 **Whisper（音频梅尔谱双向编码 -> 文本自回归解码）**、超低延迟专用神经机器翻译（NMT），以及部分视觉/文档 OCR 专用小模型——当输入很长、输出很短且需要极致低算力吞吐时，轻量 Encoder-Decoder 性价比极高。

**Q3：GPT-3 到 InstructGPT 揭示了什么至今仍在指导工程落地的规律？**
揭示了**“能力拥有”与“能力对齐”是两回事**。GPT-3 175B 已经在预训练里学到了海量知识，但不会按人类意图老实回答；InstructGPT 仅用少量 SFT + RLHF 数据，就让 **1.3B** 模型的人类偏好胜率超过 **175B** 原始基座。这也印证了今天企业落地时“高质量后训练/对齐与 Prompt 契约的 ROI 往往远高于盲目堆参数”。

**Q4：同样是做 RAG 检索的 Embedding 模型，选 300M 的 BERT 系还是 7B/8B 的 LLM-based Embedding？**
取决于**查询复杂度与延迟/算力预算**。常规中文/英文文档关键词与语义匹配、高 QPS 低成本场景（如 < 10ms 延迟），300M–600M 双向编码器（BGE / GTE / Qwen3-Embedding-0.6B）性价比极高；涉及**多语言跨语种、复杂代码检索、带长指令意图区分**且预算充足时，4B–8B 级 LLM Embedding 配合 Matryoshka 降维与二进制量化能明显拉高 Recall@K。

**Q5：为什么 Mixtral 8×7B 在开源大模型历史上地位极高？**
在它之前，业界虽普遍猜测 GPT-4 使用 MoE，但开源界缺乏训练稳定、效果扎实且推理框架原生支持的稀疏模型标杆。Mixtral 8×7B（47B 总参 / 13B 激活）在多项基准上打平甚至超过 Llama 2 70B Dense，却只花约 1/5 的单 token 计算量，直接引爆了开源 MoE 生态与 vLLM/SGLang 专家并行优化。
