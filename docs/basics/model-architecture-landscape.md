---
title: "模型架构谱系与选型"
stageId: l2-foundation
trackRole: deep-dive
order: 110
difficulty: 基础
readingTime: 17 分钟
updated: "2026-12"
prerequisites:
  - text: LLM 核心心智模型
    link: /learn/l1-starter/01-mental-model
  - text: 应用开发者的底层原理必修课
    link: /learn/l2-foundation/01-internals-for-app-devs
outcomes:
  - 按注意力可见性、训练目标与推理状态机制区分六大主流模型架构家族
  - 阐明通用生成收敛到 Decoder-only 与稀疏 MoE 的工程动因，以及何时应坚持 Encoder-only
  - 结合任务类型、延迟预算与显存约束完成 2026 生产级多架构组合选型
---

# 模型架构谱系与选型

> 面试被问到“主流大模型架构有哪些”时，不能停留在 BERT / GPT / T5 的 2020 年三分法。本文从**信息可见性、计算稀疏度与解码状态机制**切入，系统梳理 Encoder-only、Encoder-Decoder、Dense Decoder-only、Sparse MoE、Linear/Hybrid SSM 与 Diffusion LLM 六大家族，并给出 2026 应用架构选型矩阵；MoE 内部算账见 [MoE 混合专家模型](/basics/moe)，扩散语言模型细节见 [Diffusion LLM](/advanced/diffusion-llm)。

## 一、问题定义与 2025-2026 现状校准

语言模型的架构选择本质上决定三件事：**每个 token 能看见哪些上下文（Attention Mask）**、**训练时优化什么目标**、以及**推理每生成一个 token 需维持多大状态**。

```text
Encoder-only:     x1 <-> x2 <-> x3 <-> x4                  (双向全可见，输出表示向量)
Decoder-only:     x1 ->  x2 ->  x3 ->  x4                  (因果单向，链式自回归生成)
Encoder-Decoder:  src(双向) ==CrossAttn==> tgt(因果单向)    (源/目标堆栈解耦)
Hybrid SSM:       [SSM 线性递推状态 S_t] x K + [全局 Attn]  (常数状态 + 周期精确回忆)
Diffusion LLM:    [M, M, x3, M] => [x1, M, x3, x4] => 全文  (双向并行迭代去掩码)
```

截至 2025-2026 年，生产生态呈现“**顶层生成统一、底层检索与专用路径分化**”的格局：

1. **通用对话与 Agent 底座收敛至 Decoder-only + 稀疏 MoE**：大厂旗舰（DeepSeek-V3/R1、Qwen3-MoE、GPT/Claude 系列）几乎全部采用因果 Decoder-only；中大参数段普遍通过 MoE 将总容量与单 token 激活计算解耦。
2. **Encoder-only 在检索、精排与安全护栏中不可替代**：ModernBERT（引入 RoPE、FlashAttention 与 8K 上下文）、BGE-M3、GTE 等双塔/交叉编码器以极低延迟支撑 RAG 召回、Rerank 与实时内容风控。
3. **混合线性/SSM 与扩散语言模型进入可用区间**：Jamba、MiniMax-01、Qwen3-Next 等混合架构将长上下文 KV Cache 压低数倍；LLaDA、Mercury、Gemini Diffusion 等离散扩散模型在代码编辑与低延迟批量草稿上展现每秒千 token 级吞吐潜力。

## 二、核心机制、架构与选型对比

### 2.1 六大架构家族全景对比

| 架构家族 | 代表模型 | 可见性 / 解码方式 | Prefill 复杂度 | 单步 Decode 状态 | 典型长文本上限 | 核心优势与主要代价 |
| --- | --- | --- | ---: | ---: | ---: | --- |
| Encoder-only | ModernBERT / BGE-M3 / RoBERTa | 双向 / 非自回归 | $O(L^2)$ | 无 KV Cache | 8K | 语义表示密度高、延迟极低；无法自然流式长生成 |
| Encoder-Decoder | T5 / Flan-T5 / BART | 源双向 + 目标因果 | $O(L_s^2 + L_t^2)$ | $O(L_s + L_t)$ | 16K | 条件转换归纳偏置强；双堆栈维护与通用规模化生态弱 |
| Dense Decoder-only | LLaMA-3 / Qwen3-8B / Gemma-3 | 因果 / 逐 token | $O(L^2)$ | $O(L \cdot H_{kv})$ | 128K | 生态最成熟、端侧/小卡显存紧凑；大参数单步 FLOPs 高 |
| Sparse MoE Decoder | DeepSeek-V3 / Qwen3-235B-A22B | 因果 / 稀疏激活 | $O(L^2)$ | $O(L \cdot H_{kv})$ | 128K-256K | 大容量低激活 FLOPs；全专家驻留显存、低并发受带宽限制 |
| Linear / Hybrid SSM | Mamba-2 / Jamba / Qwen3-Next | 因果 / 混合递推 | $O(L)$ 主导 | $O(1)$ + 少量 $O(L)$ | 256K-1M+ | 超长序列吞吐高、显存平缓；纯 SSM 远距精确复制弱于全局 Attn |
| Diffusion LLM | LLaDA / Mercury / Gemini Diffusion | 双向 / 并行去掩码 | $O(S \cdot L^2)$ | 定长画布 $O(L)$ | 32K-128K | 多 token 并行生成、擅长全局改写；定长预测与 KV 复用受限 |

注：Diffusion LLM 中 $S$ 为去噪迭代步数，通常远小于生成长度 $L_{\text{gen}}$；`Sparse MoE` 与 `Dense` 均结合 GQA 或 MLA 压缩 $H_{kv}$。

### 2.2 关键机制拆解

**1. Encoder-only：池化方式与对比学习决定检索上限**

Encoder-only 通过 MLM（Masked Language Modeling）学习双向上下文表示 $H = [h_1, \dots, h_n]$，下游需将变长矩阵压为固定向量：

- `[CLS]` 池化：仅在预训练或微调阶段显式约束 `[CLS]` 汇总全局语义时有效。
- **Mean Pooling**：对有效 token 取均值，必须乘以 `attention_mask` 排除 Padding，否则短句向量会被零位稀释。
- **Last-token Pooling**：用于 Qwen3-Embedding 等 Decoder 改造型向量模型，对尾部模板 token 高度敏感。
- **多向量（Late Interaction）**：如 ColBERT / BGE-M3，为文档保留每个 token 向量并在查询端做 `MaxSim`，精度更高但索引体积放大 $10\times$ 以上。

直接拿原始 BERT 分类权重算余弦相似度通常不可用，检索模型必须经过**对比学习（InfoNCE + 难负样本）**重塑向量空间几何结构。

**2. Decoder-only：概率链式分解与 FIM 洞填**

Decoder-only 将一切任务（问答、SQL、JSON、工具调用、多模态离散 token）统一为联合概率分解：

$$p(x_1, \dots, x_n) = \prod_{t=1}^{n} p(x_t \mid x_1, \dots, x_{t-1})$$

同一底座按训练阶段分为三类 Checkpoint，**严禁混用 Chat Template 与采样参数**：

- **Base**：纯续写模型，适合继续预训练或 Few-shot 评测。
- **Instruct / Chat**：经 SFT 与偏好对齐，遵循角色边界、Output Contract 与拒答策略。
- **Reasoning**：经可验证奖励强化学习（RLVR）训练，能在推理期分配动态思维链算力。

针对 IDE 中间代码插入，单纯左到右续写看不到光标右侧语法约束。**Fill-in-the-Middle（FIM）**将样本重排为带哨兵标记的序列，让因果模型在不改网络结构的前提下利用右侧断言与闭合括号：

```text
原始文件:  def calc(x): [光标待补全] return res * 2
FIM 重排:  <fim_prefix>def calc(x): <fim_suffix> return res * 2<fim_middle>res = x + 1
```

生产级代码补全除了选用经过 FIM 训练的底座，还需在外层 `Harness` 中约束可编辑区间、用 AST 截断越界生成、运行编译与单测，并展示 Diff 供人工确认。

**Encoder 向量与 Decoder 改造向量的微调选型对照：**

| 向量模型形态 | 代表 | 典型参数量 | 池化方式 | 单条 P50 延迟（T4/L4） | 适用优先场景 |
| --- | --- | ---: | --- | ---: | --- |
| 经典 Encoder-only | BGE-M3 / ModernBERT | `150M - 568M` | Mean / `[CLS]` | `4 - 12 ms` | 高并发召回、多语言混合检索、护栏分类 |
| Cross-Encoder 精排 | BGE-Reranker-v2-m3 | `278M - 568M` | 拼接打分头 | `25 - 45 ms`（Top-50） | 检索精排、消除双塔交互缺失 |
| Decoder 改造型 | Qwen3-Embedding | `0.6B - 8B` | Last-token / 双向 Mean | `18 - 90 ms` | 指令条件检索、长代码跨文件匹配 |

**3. Encoder-Decoder：Cross-Attention 的受控转换价值**

$$\text{CrossAttention}(Q_{\text{target}}, K_{\text{source}}, V_{\text{source}})$$

BART（文本删改打乱去噪）与 T5（Span Corruption 哨兵还原）在**专用机器翻译、语音转写（Whisper）、OCR 文档解析与低成本结构化改写**中仍有很高性价比：源端仅编码一次，Decoder 每层共享静态源表示。

**4. Linear / Hybrid SSM 与 Diffusion LLM：两条突破自回归瓶颈的路线**

- **Hybrid SSM（空间/状态换长度）**：纯 Mamba/线性注意力把历史压进固定维度状态矩阵 $S_t$，长文精确键值查找（Needle-in-a-Haystack / 复制长 UUID）天然弱于全局注意力。2025-2026 主流做法是以 `3:1` 至 `7:1` 的比例交替堆叠线性层与全局注意力层，兼顾百万级上下文显存与精确回忆。
- **Diffusion LLM（迭代并行换速度）**：从全掩码画布出发，每步双向预测并按置信度解开一批 token，天然支持局部重写与高吞吐草稿输出；但在严格变长流式输出、Prefix Cache 增量复用以及复杂多步逻辑推理稳定性上仍在快速演进。

### 2.3 2026 应用架构选型决策矩阵

| 业务场景 | 首选主架构 | 配套辅架构 | 核心验收指标 | 常见选型误区 |
| --- | --- | --- | --- | --- |
| 企业知识库 RAG | Dense / MoE Decoder | Encoder 双塔 + Cross-Encoder Reranker | Recall@20 / nDCG@10 / 引用忠实度 | 用大模型直接替代廉价精排，P95 延迟超标 |
| 实时安全护栏 / 意图路由 | Encoder-only（ModernBERT） | 规则引擎 / 正则 | P99 `< 15 ms` / F1 / 误杀率 | 用 70B Decoder 做简单二分类 |
| 高并发通用对话 / Agent | Sparse MoE Instruct | Semantic / Prefix Cache | TTFT / TPOT / 工具调用成功率 | 忽视全专家显存占用，单机小卡部署 OOM |
| 端侧 / 私有化低预算部署 | 3B-14B Dense（INT4/FP8） | LoRA 场景适配器 | 显存占用 / tokens/s / Schema 合格率 | 盲目选用超大 MoE 导致 PCIe 卸载卡顿 |
| IDE 中间补全与快速改写 | FIM 代码 Decoder / Diffusion | AST 解析 + 单测 Harness | 接受率 / 补全 P95 `< 250 ms` | 只测文件末尾续写，不测中间插入 |
| 百万 token 日志/代码库分析 | Hybrid SSM + Global Attn | 离线摘要 / 分层索引 | 分桶 Needle / 首字延迟 / 单次成本 | 用 4K 短文榜单推断 512K 真实表现 |

## 三、可运行代码 / 配置样例或量化算例

生产系统通常不是“选一个模型”，而是把不同架构编排在各自最优环节。下面先给出网关层多架构路由配置骨架，再用 Python 量化比较 **日均 100 万次请求的企业 RAG + 护栏管道** 在“全链路通用大模型”与“多架构混合编排”下的延迟与成本差异：

```yaml
# 网关层多架构分工路由配置样例
routes:
  input_guard:
    arch: "encoder-only"
    model: "modernbert-guard-base"
    timeout_ms: 25
    fallback: "rule-regex-blocklist"
  rag_recall:
    arch: "bi-encoder"
    model: "bge-m3"
    top_k: 50
  rag_rerank:
    arch: "cross-encoder"
    model: "bge-reranker-v2-m3"
    top_n: 8
    timeout_ms: 80
  answer_generate:
    default:
      arch: "sparse-moe-decoder"
      model: "qwen3-30b-a3b-instruct"
      prefix_cache: true
    escalation_on_low_confidence:
      arch: "sparse-moe-reasoning"
      model: "deepseek-r1"
      max_reasoning_tokens: 2048
  code_infill:
    arch: "fim-decoder"
    model: "qwen-coder-fim"
    stop_tokens: ["<fim_middle>", "<|endoftext|>"]
```

```python
from dataclasses import dataclass
from typing import List

@dataclass
class StageCost:
    name: str
    arch: str
    latency_ms: float
    cost_per_1k_req_usd: float

def summarize(pipeline_name: str, stages: List[StageCost]) -> None:
    total_ms = sum(s.latency_ms for s in stages)
    total_usd_day = sum(s.cost_per_1k_req_usd for s in stages) * 1000  # 1M req/day
    print(f"=== {pipeline_name} ===")
    for s in stages:
        print(f"  {s.name:<14} [{s.arch:<18}] {s.latency_ms:>6.1f} ms | USD {s.cost_per_1k_req_usd:>5.3f}/1k")
    print(f"  TOTAL: {total_ms:.1f} ms P50 | USD {total_usd_day:.2f}/day (1M req)\n")

# 方案 A：全部交给旗舰 Dense/MoE Decoder 处理（意图 + 重排 + 生成 + 审核）
all_decoder = [
    StageCost("Intent+Guard", "Decoder-only", 180.0, 0.450),
    StageCost("LLM Rerank",   "Decoder-only", 620.0, 2.400),
    StageCost("RAG Answer",   "Sparse MoE",   950.0, 1.800),
    StageCost("Output Audit", "Decoder-only", 210.0, 0.500),
]

# 方案 B：多架构分工（Encoder 护栏/召回/精排 + MoE 生成，并复用 Prefix Cache）
hybrid_arch = [
    StageCost("Intent+Guard", "Encoder-only",   9.0, 0.008),
    StageCost("Embed+Recall", "Bi-Encoder",    12.0, 0.005),
    StageCost("Top50 Rerank", "Cross-Encoder", 38.0, 0.032),
    StageCost("RAG Answer",   "Sparse MoE",   680.0, 0.950),
    StageCost("Output Audit", "Encoder-only",  11.0, 0.010),
]

summarize("All-Decoder Pipeline", all_decoder)
summarize("Multi-Architecture Pipeline", hybrid_arch)
```

上述算例中，多架构方案将端到端 P50 延迟从 **1960.0 ms** 降至 **750.0 ms**（下降 $61.7$%），日均模型推理成本从 **USD 5150.00** 降至 **USD 1005.00**（下降 $80.5$%），同时把 `Cross-Encoder` 精排与 `Encoder` 护栏解耦为独立可灰度组件。

## 四、生产踩坑与线上排障清单

| 线上现象 | 根因定位 | 观测指标 / 排查信号 | 最小修复方案 |
| --- | --- | --- | --- |
| 向量检索短文档分数虚高或全库区分度差 | Encoder Mean Pooling 未排除 Padding 位，或误用未做对比学习的 MLM 底座 | 任意两句不相关文本余弦相似度集中在 `0.75-0.92`（各向异性） | 池化时乘以 `attention_mask` 求加权均值，替换为经过 InfoNCE 微调的检索模型 |
| 切换推理底座后输出不断复读或拒绝停止 | 把 Base Checkpoint 当 Instruct 使用，或跨家族混用 Chat Template / Stop Token | 生成长度频繁触达 `max_tokens`，输出中出现原始角色标签文本 | 严格锁定 `tokenizer_config.json` 模板与停止符 ID，在 CI 中加入模板快照单测 |
| 长上下文混合 SSM 模型漏掉中段精确 ID / 金额 | 纯线性递推层状态容量有限，远距单点键值被高频噪声覆盖 | 分桶 Needle-in-a-Haystack 中 `> 64K` 精确复制准确率骤降 | 选用含全局注意力层的混合架构，或对关键结构化字段前置 RAG 精排提取 |
| 代码补全在函数中间反复重写已有尾部代码 | 使用普通左到右续写模型而非 FIM 训练模型，无法感知光标后代码 | 补全 Diff 出现重复闭合括号、编译失败率升高 | 切换支持 FIM 特殊标记的代码模型，并在 Harness 中接入 AST 截断与单测校验 |
| 小卡私有化部署 MoE 吞吐远低于同激活参数 Dense | 权重超出显存触发 CPU/PCIe Offload，每步 Decode 被总线带宽锁死 | `GPU Util < 15%`，PCIe 读带宽打满，TPOT 超过 `200 ms` | 显存不足时改用 INT4/FP8 Dense 小模型，或量化后确保全部专家常驻显存 |

::: details 进阶深挖：Decoder 改造型 Embedding 为何在 2025-2026 崛起？
传统观点认为 Encoder-only 双向注意力一定优于 Decoder-only 因果注意力。但在 2025-2026 年的 MTEB 榜单中，基于 0.6B-8B Decoder 底座改造的向量模型（如 Qwen3-Embedding、NV-Embed）表现突出，原因在于两方面：第一，Decoder 底座享受了数十万亿 token 的多语言与代码预训练红利，远超传统 BERT 的预训练规模；第二，微调阶段往往**去掉因果掩码恢复双向可见性**（如 LLM2Vec / NV-Embed），再结合指令前缀做对比学习。但在延迟预算 `< 15 ms`、CPU 或入门 GPU 场景下，100M-400M 参数的 ModernBERT / BGE 依然具备绝对性价比优势。
:::

## 五、延伸阅读与关联实验

- [Transformer 架构详解](/basics/transformer)：自注意力、残差与前馈子层的标准构造
- [MoE 混合专家模型](/basics/moe)：稀疏路由、细粒度与共享专家、显存与算力账本
- [线性注意力机制](/basics/linear-attention) 与 [状态空间模型（SSM）](/advanced/state-space-models)：线性扫描与混合层设计
- [Diffusion LLM 扩散语言模型](/advanced/diffusion-llm)：离散去掩码并行生成原理与限制
- [从数据到回答：LLM 全链路](/basics/llm-lifecycle-dataflow)：架构在训练、对齐与推理链路中的位置
- [RAG 基础原理](/rag/rag-basics) 与 [长上下文专题](/basics/long-context)：检索与长窗口的协同边界
- [Lab 03：混合检索 RAG 实验](/labs/lab03-hybrid-rag)：动手验证双塔检索、BM25 与重排组合效果

## 六、高频面试追问

**Q1：Encoder-only、Encoder-Decoder 与 Decoder-only 的本质区别是什么？**
核心区别在于**注意力可见性（Attention Mask）**与**训练目标**。Encoder-only 双向读取全文，优化 MLM 或对比学习，产出高密度语义表示；Decoder-only 施加因果掩码，优化下一 token 链式概率，天然适配流式生成；Encoder-Decoder 用双向 Encoder 编码源序列，再用因果 Decoder 通过 Cross-Attention 条件生成目标序列。

**Q2：既然 Decoder-only 几乎统一了通用 LLM，为什么生产里还要保留 Encoder-only？**
生成统一不代表子任务性价比最优。检索 Embedding、Cross-Encoder 精排、PII 检测、Prompt 注入分类等任务只需要固定向量或低维标签，无需逐 token 自回归。150M-500M 的 Encoder-only 可以在单次前向中完成双向上下文聚合，延迟与成本常比通用 Decoder 低 $10\times$ 至 $50\times$。

**Q3：标准 BERT 能不能用来做开放式对话生成？**
标准 BERT 的预训练目标假设预测位置同时拥有左侧与右侧上下文；逐 token 生成时右侧缺失，存在训练与推理分布不对称。虽然可以用迭代掩码采样做生成（Diffusion LLM 正是将这一思路在噪声调度与缩放上系统化后的产物），但原始 BERT 并非为稳定流式生成设计。

**Q4：Decoder-only 训练时可以并行，为什么推理生成必须串行？**
训练采用 Teacher Forcing，整条真实序列已知，因果掩码保证位置 $t$ 只读 $1 \dots t$，因此所有位置的 loss 可在一次矩阵前向中并行计算。推理时第 $t+1$ 个 token 依赖第 $t$ 步刚采样出的结果，存在真实数据依赖。投机解码（Speculative Decoding）只能通过草稿猜测加批量验证降低等待，并未消除因果依赖。

**Q5：SSM / 线性注意力会完全取代 Transformer 吗？**
短期不会，长期主流是**混合架构**。固定大小的递推状态在信息论上存在压缩上限，面对需要精确回忆远处任意字符、长代码符号或跨页表格引用的任务时，全局 Softmax Attention 仍具优势。将大部分层替换为线性/SSM 以压缩 KV Cache，并保留少量全局注意力层负责精确检索，是当前工程最优折中。

**Q6：Diffusion LLM 相比自回归模型有哪些优势与短板？**
优势在于每步可并行解开多个掩码位置，解码吞吐高，且双向可见性天然适合局部填空与全局代码重构；短板在于需要预先设定或动态扩展生成画布长度，难以像自回归模型那样直接复用增量 KV Cache，且在复杂多步严格逻辑一致性上仍在追赶旗舰自回归推理模型。
