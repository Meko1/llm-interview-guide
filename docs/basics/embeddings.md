---
title: "嵌入层与表示学习详解"
stageId: l2-foundation
trackRole: deep-dive
order: 105
difficulty: 基础
readingTime: 16 分钟
updated: "2026-12"
prerequisites:
  - text: L2 应用开发者视角的模型内部机制
    link: /learn/l2-foundation/01-internals-for-app-devs
  - text: Tokenizer 与分词原理
    link: /basics/tokenizer
  - text: Transformer 架构详解
    link: /basics/transformer
outcomes:
  - 区分静态词嵌入表、Transformer 上下文隐状态与专用检索句向量三类表示
  - 掌握大词表下 `V x d` 参数占比估算与 Weight Tying（权重绑定）的利弊权衡
  - 理解 Pooling 策略、Matryoshka（MRL）截断重归一化与表示空间各向异性（Anisotropy）
---

# 嵌入层与表示学习详解

> 文本经分词后变为一串离散整数 ID，嵌入层（Embedding）负责将其映射为可微分的稠密向量空间。**姐妹页分工说明**：本页聚焦**词嵌入查找表、权重绑定、上下文表示、Pooling、MRL 截断与表示空间几何**；向量数据库索引（HNSW/IVF/PQ）与线上检索工程见 [Embedding 与向量数据库](/rag/embedding-vectordb)，对比学习微调流程见 [Embedding 模型训练](/rag/embedding-training)。

## 一、问题定义与 2025-2026 现状校准

离散 token ID 本身没有几何距离含义（ID `1234` 与 `1235` 并不比 `8000` 更相似）。嵌入层本质是一张可学习的查找表 $E \in \mathbb{R}^{V \times d}$，给定 token ID $i$，前向等价于用 one-hot 向量左乘矩阵（实现上直接做 $O(d)$ 行索引），把长度为 $S$ 的序列映射为形状 `(S, d)` 的初始矩阵。

嵌入层**只编码“是什么 token”，不编码“在第几位”**。位置信息由独立机制注入：早期模型采用绝对位置嵌入相加，现代主流模型使用 RoPE 在注意力内部对 $Q, K$ 施加相对角度旋转（详见 [位置编码](/basics/position-encoding)）。

2025-2026 年的四个关键演进：

1. **超大词表重塑小模型参数预算**：Llama 3（128K）、Qwen2.5/3（151K）、Gemma（256K）为提升多语言与代码压缩率大幅扩词，使 `V x d` 在 0.5B~3B 小模型中占总参数的 $15$% ~ $35$%，**权重绑定（Weight Tying）**在端侧小模型中几乎必选。
2. **Decoder-only 底座接管高质量检索嵌入**：相比传统 BERT 双塔，经对比学习改造的 Decoder 嵌入模型（如 Qwen3-Embedding、e5-mistral、NV-Embed）凭借指令前缀与 Last-Token Pooling，在多语言与长文档检索基准上成为主力。
3. **Matryoshka（MRL）成为默认接口能力**：主流嵌入模型在训练时对多个嵌套前缀维度同时施加损失，允许业务在索引侧无损或微损地将向量从 `1024/1536` 维截断到 `512/256` 维，直接按比例削减内存与带宽成本。
4. **多粒度统一表示普及**：以 **BGE-M3** 为代表的模型在单次前向中同时输出稠密向量（Dense）、词项稀疏权重（Sparse/Lexical）与多向量（ColBERT Late Interaction），简化混合检索链路。

## 二、核心机制、架构与选型对比

### 2.1 三类容易混淆的“向量”

| 表示类型 | 典型来源 | “苹果”的向量 | 粒度 | 典型用途 |
| --- | --- | --- | --- | --- |
| 静态词嵌入 | word2vec / LLM `embed_tokens` 查表 | 永远相同 | 单 token | Transformer 第 0 层输入 |
| 上下文隐状态 | Transformer 中间层或末层输出 $h_t$ | “吃苹果” $\neq$ “苹果公司” | 单 token | 预测下一个词、序列标注 |
| 检索句向量 | 经对比学习训练的 Embedding 模型 + Pooling | 融合整句语义与任务指令 | 句 / 段落 / 文档 | RAG 向量召回、聚类、去重 |

### 2.2 权重绑定（Weight Tying）与大词表参数账

Transformer 末端 `lm_head` 需要把 `(S, d)` 投影回词表 logits `(S, V)`，权重形状恰为嵌入表的转置。**权重绑定**让输入 `embed_tokens` 与输出 `lm_head` 共享同一份物理矩阵 $E$：

- **优势**：直接省去一份 $V \times d$ 参数及对应的 $16 \cdot V \cdot d$ bytes AdamW 训练状态；中小模型上因共享语义几何，梯度更新更充分，常带来轻微 PPL 收益。
- **劣势**：输入端希望语义相近词靠近（如“红”与“蓝”），输出端在预测下一词时却常需要把同词性词强烈区分开；大模型参数充足时，**解绑（Untied）**可消除输入/输出梯度冲突，且便于 Pipeline Parallel 首尾 stage 独立部署（避免跨机同步共享梯度）。

不同规模模型的词表参数占比核算（以典型 `V` 与 `d` 估算）：

| 模型示例 | 词表 $V$ | 隐维 $d$ | 单份 $V \times d$（M） | 绑定占比 | 不绑定占比 | 常见选择 |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Qwen2.5-0.5B | 151,936 | 896 | 136.1 | 27.6% | 43.2% | 绑定（Tied） |
| Llama-3.2-1B | 128,256 | 2,048 | 262.7 | 21.3% | 35.1% | 绑定（Tied） |
| Llama-3.2-3B | 128,256 | 3,072 | 394.0 | 12.3% | 21.9% | 绑定（Tied） |
| Llama-3.1-8B | 128,256 | 4,096 | 525.3 | 6.5% | 13.1% | 不绑定（Untied） |
| Llama-3.1-70B | 128,256 | 8,192 | 1,050.7 | 1.5% | 3.0% | 不绑定（Untied） |

### 2.3 检索嵌入的 Pooling 与多粒度方案对比

将变长上下文隐状态 $H \in \mathbb{R}^{S \times d}$ 压缩为检索表示时，不同架构的 Pooling 方式不可混用：

| 方案 | 计算方式 | 适配底座 | 存储开销（每文档） | 精度与工程特征 |
| --- | --- | --- | ---: | --- |
| `[CLS]` Pooling | 取第 0 位特殊 token 向量 $h_0$ | 双向 Encoder（BGE-M3 等） | $1 \times d$ | 须经过对比学习显式训练 `[CLS]`，否则效果差 |
| Mean Pooling | 按 `attention_mask` 对有效 token 求均值 | 双向 Encoder / 去因果掩码 LLM | $1 \times d$ | 信息覆盖均匀；**必须排除 padding token** |
| Last-Token / EOS Pooling | 取有效序列末位 token $h_{L-1}$ | 因果 Decoder LLM | $1 \times d$ | 因因果掩码，只有末位 token 见过全文；对左侧/右侧 padding 敏感 |
| Multi-Vector（ColBERT） | 保留所有 token 降维向量 $H' \in \mathbb{R}^{S \times d'}$ | 双向 Encoder / BGE-M3 | $S \times d'$ | MaxSim 细粒度匹配精度高，但存储与计算大，常用于精排 |
| Lexical Sparse（BGE-M3 / SPLADE） | 线性层映射每 token 重要性权重 | BGE-M3 等 | 非零词项数 | 补齐精确 ID、专有名词与版本号匹配短板 |

### 2.4 BGE-M3 单模型多粒度融合机制

传统企业 RAG 常同时维护 BM25 倒排索引、独立稠密 Embedding 服务与交叉编码器 Reranker。**BGE-M3** 在同一 XLM-RoBERTa 骨干上挂载三个轻量输出头，经自知识蒸馏（Self-Knowledge Distillation）联合训练，单次前向即可产出：

- **Dense（`[CLS]` 1024d）**：负责语义泛化与跨语言召回，相似度为余弦点积 $s_{\text{dense}} = e_q^T e_p$。
- **Lexical Sparse（词项权重）**：通过 `ReLU(W_lex @ h_t)` 为每个输入 token 预测非负重要性权重，取同 token 最大值构成稀疏向量，直接对接倒排索引（弥补 Dense 对工单号、报错码、专有名词不敏感的短板）。
- **Multi-Vector（ColBERT Late Interaction）**：对每个 token 投影并归一化后计算细粒度 MaxSim 分数：

$$s_{\text{mul}}(q, p) = \frac{1}{|q|} \sum_{i=1}^{|q|} \max_{j=1}^{|p|} E_q[i]^T E_p[j]$$

线上通常以 `Dense + Sparse` 做一阶段低延迟混合召回，再用 `Multi-Vector`（或独立 Reranker）对 Top-50~100 候选精排，在延迟与 Recall@10 之间取得稳健平衡。

### 2.5 表示空间几何与各向异性（Anisotropy）

直觉上我们期望语义向量均匀分布在单位超球面上（且具备“国王 - 男 + 女 $\approx$ 女王”等局部线性结构）。但实证研究表明，**未经对比学习校准的原生 LLM / BERT 隐状态存在严重的各向异性**：所有句向量挤在超球面的一个狭小圆锥（narrow cone）内，任意两句毫不相关的文本余弦相似度也可能高达 `0.6 ~ 0.9`。因此，**绝对不能直接拿通用生成模型最后一层的平均隐状态做 RAG 向量召回**。

### 2.6 输入嵌入表的前向与反向稀疏性

训练时 `nn.Embedding(V, d)` 虽然参数量高达数亿，但单个 batch 中只有实际出现的 token ID 对应行会产生非零梯度。注意在使用 **AdamW** 优化器时，**解耦权重衰减（weight decay）与历史动量仍会作用于整张 `[V, d]` 表**，因此即使极低频 token 长时间未出现，也需完整保存 `16 * V * d` bytes 的训练状态，这也是大词表模型对低频 token 训练不充分且显存昂贵的工程根因。

## 三、可运行代码 / 配置样例或量化算例

下面用零依赖 Python 3 演示：（1）带 `attention_mask` 的 Mean Pooling 与 Last-Token Pooling；（2）MRL（Matryoshka）前缀截断与**强制重新 L2 归一化**；（3）1000 万条文档向量在不同维度与精度下的内存账本。

```python
import math
from typing import List, Sequence


def l2_normalize(vec: Sequence[float], eps: float = 1e-12) -> List[float]:
    norm = math.sqrt(sum(x * x for x in vec))
    denom = max(norm, eps)
    return [x / denom for x in vec]


def cosine_sim(a: Sequence[float], b: Sequence[float]) -> float:
    na, nb = l2_normalize(a), l2_normalize(b)
    return sum(x * y for x, y in zip(na, nb))


def masked_mean_pooling(hidden: Sequence[Sequence[float]], mask: Sequence[int]) -> List[float]:
    dim = len(hidden[0])
    acc = [0.0] * dim
    valid = sum(mask)
    if valid == 0:
        raise ValueError("attention_mask has zero valid tokens.")
    for row, m in zip(hidden, mask):
        if m:
            for j in range(dim):
                acc[j] += row[j]
    return l2_normalize([v / valid for v in acc])


def last_token_pooling(hidden: Sequence[Sequence[float]], mask: Sequence[int]) -> List[float]:
    # Works for both right-padding [1,1,1,0] and left-padding [0,1,1,1]
    last_idx = max(i for i, m in enumerate(mask) if m == 1)
    return l2_normalize(hidden[last_idx])


def mrl_truncate(vec: Sequence[float], target_dim: int, renormalize: bool = True) -> List[float]:
    if target_dim <= 0 or target_dim > len(vec):
        raise ValueError("target_dim out of range.")
    sliced = list(vec[:target_dim])
    return l2_normalize(sliced) if renormalize else sliced


def estimate_index_gib(num_vectors: int, dim: int, bytes_per_dim: float, hnsw_overhead: float = 1.5) -> float:
    raw = num_vectors * dim * bytes_per_dim
    return round(raw * hnsw_overhead / (1024 ** 3), 2)


if __name__ == "__main__":
    # Simulated MRL-ordered 8D vectors (front dims carry coarse semantics, tail dims carry fine details)
    q = l2_normalize([0.82, -0.51, 0.35, 0.22, 0.11, -0.08, 0.05, -0.02])
    d_rel = l2_normalize([0.79, -0.48, 0.31, 0.19, 0.04, -0.10, -0.01, 0.03])
    d_irr = l2_normalize([-0.20, 0.65, -0.40, 0.15, 0.10, -0.09, 0.04, -0.02])

    for d_cut in (8, 4, 2):
        # Inner product equals cosine ONLY if renormalized after truncation
        q_c = mrl_truncate(q, d_cut, renormalize=True)
        r_c = mrl_truncate(d_rel, d_cut, renormalize=True)
        i_c = mrl_truncate(d_irr, d_cut, renormalize=True)
        dot_rel = sum(a * b for a, b in zip(q_c, r_c))
        dot_irr = sum(a * b for a, b in zip(q_c, i_c))
        q_bad = mrl_truncate(q, d_cut, renormalize=False)
        norm_bad = math.sqrt(sum(x * x for x in q_bad))
        print(f"dim={d_cut} | dot(q,rel)={dot_rel:.4f} dot(q,irr)={dot_irr:.4f} | unnorm_len={norm_bad:.4f}")

    # 10M vectors memory footprint (with ~1.5x HNSW graph overhead)
    print("\n10M vectors RAM estimate (GiB, incl. 1.5x HNSW overhead):")
    for d in (1536, 1024, 512, 256):
        fp32 = estimate_index_gib(10_000_000, d, 4)
        fp16 = estimate_index_gib(10_000_000, d, 2)
        int8 = estimate_index_gib(10_000_000, d, 1)
        print(f"  d={d:4d} -> FP32: {fp32:6.1f} GiB | FP16: {fp16:6.1f} GiB | INT8: {int8:6.1f} GiB")
```

**1000 万文档向量内存账本（含 $1.5\times$ HNSW 图开销）**：

| 向量维度 $d$ | FP32（GiB） | FP16 / BF16（GiB） | INT8 标量量化（GiB） | 相对 `1536d FP32` 压缩比 |
| ---: | ---: | ---: | ---: | ---: |
| 1536 | 85.8 | 42.9 | 21.5 | $1.0\times$ |
| 1024 | 57.2 | 28.6 | 14.3 | $1.5\times$ |
| 512 | 28.6 | 14.3 | 7.2 | $3.0\times$ |
| 256 | 14.3 | 7.2 | 3.6 | $6.0\times$ |

通过 **MRL 截断（1536 -> 512）+ INT8 量化**，1000 万向量内存占用可从 $85.8$ GiB 压至 $7.2$ GiB（压缩 $12\times$），且常用“粗排截断向量 + 精排全维向量/Reranker”的两阶段策略把召回损失压至 $1$% 以内。

## 四、生产踩坑与线上排障清单

| 线上现象 | 根因定位 | 关键观测指标 | 最小侵入修复 |
| --- | --- | --- | --- |
| 任意不相关文档余弦相似度都在 0.75 ~ 0.92，阈值过滤失效 | 直接抽取原生 LLM 隐状态（各向异性），未做对比学习训练 | 随机文档对余弦均值与方差 | 换用专用对比学习 Embedding 模型（如 BGE-M3 / Qwen3-Embedding） |
| MRL 截断后内积（IP）检索分数整体缩水、排序错乱 | 切片 `vec[:256]` 后忘记重新做 L2 归一化，向量模长小于 1 且长短不一 | 向量 L2 模长分布 `||v||_2` | 截断后强制重新 `l2_normalize` 再入库与查询 |
| 对非 MRL 模型强行截取前 256 维，Recall@10 断崖下跌 | 非 MRL 模型语义均匀分散在全部维度，前段无优先排序 | Recall@10 / NDCG@10 | 仅对声明支持 MRL 的模型直接切片；否则改用 PCA/降维投影或重训 |
| 短查询彼此相似度异常偏高 | Mean Pooling 未乘 `attention_mask`，大量 `<pad>` 向量主导均值；或 Decoder 用右填充取了 `[-1]` | 按文本长度分桶的召回率 | 严格用 `attention_mask` 掩码求均值；Last-Token 按有效末位索引取值 |
| SFT 新增 `<tool_call>` 等特殊 token 后初期 loss 爆炸 | 扩词表后新行随机初始化范数与原嵌入表差异过大，或未同步 resize `lm_head` | 新增 token 的 embedding norm 与梯度范数 | 使用原嵌入表均值加微弱噪声初始化新行（注意检查 tied weights） |
| 同模型检索 NDCG 比官方基准低 5 ~ 10 分 | 遗漏非对称指令前缀（如 query 需加 `Instruct: ... Query:` 而 passage 不加） | 离线 `Golden Dataset` NDCG@10 | 严格对齐模型卡中的 query / document 模板与 Pooling 配置 |
| 升级 Embedding 模型后线上召回大幅回退 | 仅切换了查询侧模型，存量向量库未全量重建，混用两套不可比向量空间 | 零命中率、Top-K 相似度分布漂移 | 向量索引绑定 `embedding_model@version`，采用双写/影子索引灰度重建 |

::: details 进阶深挖：各向异性（Anisotropy）成因与 InfoNCE 的 Alignment / Uniformity
**为什么原生 Transformer 隐状态会塌缩进狭小圆锥？**
1. **词频偏置与 Softmax 梯度**：语言分布服从 Zipf 定律。大量低频词在训练中几乎每次都作为“负类”被 Softmax 梯度推向同一个远离高频词的半空间方向，导致嵌入矩阵均值显著偏离原点。
2. **共享权重与奇异维度（Rogue Dimensions）**：少数维度方差极大（outlier features），主导了点积与余弦计算，压缩了其余维度的有效角分辨率。

**InfoNCE 对比损失为何能修复几何？**
Wang 与 Isola（2020）证明，温度为 $\tau$ 的对比损失在渐近意义上同时优化两项几何性质：
- **Alignment（对齐性）**：$\mathbb{E}_{(x, x^+)} \left[ \|f(x) - f(x^+)\|_2^2 \right]$，把正样本对拉近。
- **Uniformity（均匀性）**：$\log \mathbb{E}_{x, y} \left[ \exp(-2 \|f(x) - f(y)\|_2^2) \right]$，把所有不相关样本在单位超球面上推开均匀分布。

当缺乏训练条件时，也可通过后处理 **BERT-whitening**（减均值 + 协方差白化）或 **All-but-the-Top**（剔除前 $k$ 个主成分方向）临时缓解各向异性，但上限仍显著低于端到端对比学习。
:::

## 五、延伸阅读与关联实验

- [Embedding 与向量数据库](/rag/embedding-vectordb)：姐妹页，深入 HNSW/IVF/PQ 索引、距离度量与向量库生产选型。
- [Embedding 模型训练](/rag/embedding-training)：难负样本挖掘、InfoNCE 损失与 MRL 多维度训练配方。
- [Tokenizer 与分词原理](/basics/tokenizer)：词表大小如何决定压缩率与嵌入表体积。
- [位置编码详解](/basics/position-encoding)：位置信息如何通过 RoPE 注入注意力而非写入静态词表。
- [LLaMA 与 Qwen 架构对比](/models/llama-qwen)：真实开源家族的词表规模与权重绑定差异。
- [向量检索底层算法](/advanced/vector-search)：ANN 近似最近邻与量化召回误差分析。
- 关联实验：[Lab 03 混合检索 RAG](/labs/lab03-hybrid-rag)。

## 六、高频面试追问

**Q1：嵌入层和 RAG 里的“向量”是一回事吗？**
同源但粒度与训练目标不同。模型内部的嵌入层是**单 token 静态查找表**（`[V, d]`），只负责提供第 0 层输入；经过 Transformer 后得到单 token 的上下文隐状态；RAG 检索使用的是**专用 Embedding 模型对整段文本 Pooling 后的句向量**，经过对比学习优化了全局余弦几何，二者不能直接混用。

**Q2：什么是 Weight Tying（权重绑定）？为什么小模型爱用而大模型常解绑？**
让输入 `embed_tokens` 与输出 `lm_head` 共享同一份 `[V, d]` 矩阵。0.5B~3B 小模型在大词表（128K~151K）下，单份嵌入表就占总参数 $12$% ~ $28$%，绑定可大幅省参数并让低频 token 获得更充分梯度；8B~70B+ 大模型嵌入占比低（$1.5$% ~ $6.5$%），解绑能消除输入语义聚合与输出下一词判别的梯度冲突，并降低流水线并行跨卡同步开销。

**Q3：为什么大词表对小模型“不划算”？**
嵌入参数量等于 $V \times d$，与层数无关。词表 150K 时单份嵌入表就能吃掉数亿参数，挤占小模型用于注意力与 MLP 推理的有效计算参数；同时大词表会带来大量低频 token 欠训练，并推高 `LM Head` 计算与 logits 显存开销。

**Q4：Decoder-only LLM 做句向量时，为什么常用 Last-Token Pooling 而不是 `[CLS]`？**
因为 Decoder 使用因果掩码（Causal Mask）：第 0 位 token 只能看见自己，完全看不到后文；只有有效序列的**最后一个 token**通过逐层注意力聚合了整段输入信息。若想对 Decoder 用 Mean Pooling，通常需在对比学习微调阶段解除因果掩码（转为双向注意力）。

**Q5：使用 Matryoshka（MRL）截断向量维度时，最容易忽略哪一步？**
**截断后重新做 L2 归一化**。原始 `d=1024` 向量满足 $\sum_{i=1}^{1024} v_i^2 = 1$，切出前 `256` 维后模长严格小于等于 1 且不同文档衰减比例不同。若向量库使用内积（IP）或 L2 距离度量，不重归一化会导致排序严重失真。

**Q6：为什么直接拿原生 BERT/LLM 末层隐状态做均值池化，不相关句子余弦相似度也很高？**
这是**各向异性（Anisotropy）**导致的狭小圆锥效应：受词频不均衡、Softmax 负类梯度与少数高方差奇异维度影响，向量集中分布在超球面同一方向附近。必须通过对比学习（InfoNCE 拉开负样本、提升均匀性）或白化后处理校准空间。

**Q7：BGE-M3 为什么在企业 RAG 中流行？**
它支持单模型同时产出三种互补表示：Dense 向量捕捉跨词义语义相似、Sparse 词项权重捕捉精确专有名词/型号/报错码、Multi-Vector（ColBERT）提供 token 级细粒度 MaxSim 精排，同时支持最长 8192 token 与百余种语言，显著降低多路检索的运维复杂度。
