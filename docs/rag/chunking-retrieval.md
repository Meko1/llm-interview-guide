---
title: "切分与检索策略深挖：从 Late Chunking 到混合重排"
stageId: l2-foundation
trackRole: deep-dive
order: 151
difficulty: 基础
readingTime: 16 分钟
updated: "2026-12"
prerequisites:
  - text: "L2-03 RAG 核心链路从零到一"
    link: /learn/l2-foundation/03-rag-fundamentals
  - text: "RAG 基础与流程"
    link: /rag/rag-basics
outcomes:
  - "根据文档结构与查询分布选型递归切分、父子分块、Late Chunking 或 Contextual Retrieval"
  - "实现 BM25 + 稠密向量混合召回、RRF 融合与 Cross-Encoder / ColBERT 两段式精排"
  - "基于 Recall@K、MRR 与 P95 延迟定位召回断层与切分边界故障"
---

# 切分与检索策略深挖：从 Late Chunking 到混合重排

> **定位与姊妹页分工**：本文聚焦 RAG 链路中最核心的「索引粒度划分（Chunking）」与「多路召回 + 重排（Retrieval & Rerank）」算法细节与工程权衡。基础端到端流程见 [RAG 基础与流程](/rag/rag-basics)，向量存储与 ANN 索引见 [Embedding 与向量数据库](/rag/embedding-vectordb)，查询前/检索后系统编排见 [RAG 进阶与优化](/rag/rag-advanced)，对应四阶段主线见 [L2-03 RAG 核心链路从零到一](/learn/l2-foundation/03-rag-fundamentals)。

## 一、问题定义与 2025-2026 现状校准

切分决定检索的原子粒度，检索决定送入 `Context Window` 的证据上限。当关键事实在召回阶段漏掉或被切碎时，即使更换最强推理模型也只能产生幻觉或拒答。

切分失当会同时破坏召回与生成：

- **块过大**：单块混入多个主题，池化后的单向量发生语义平均（dilution），相似度区分度下降；同时浪费输入 token 并放大无关噪声。
- **块过小**：主谓宾或因果条件被割裂，代词（「该公司」「上述条款」）失去指代锚点，单独检索时语义残缺。
- **边界错切**：表格行列分离、代码块截断或把条件句与例外条款劈成两块，导致生成端误读约束。

**2025-2026 工程现状校准**：

1. **孤立切分已被上下文增强替代**：固定 token 硬切仅保留作基线。生产高价值知识库普遍在入库侧引入 `Contextual Retrieval`（文本层注入全文背景前缀）或 `Late Chunking`（向量层先整篇编码再按块池化），配合 `Prefix Cache` 将 LLM 上下文标注成本压低至原价的约 $10$% 到 $25$%。
2. **混合检索 + RRF 成为默认基线**：纯稠密向量在工单号、API 参数、型号与罕见术语上仍存在系统性漏召回。`BM25 / SPLADE` 稀疏检索与稠密检索并行召回、用 RRF（Reciprocal Rank Fusion）融合已是生产标配。
3. **重排从单一 Bi-Encoder 走向分层精排**：除 `Cross-Encoder`（如 BGE-Reranker、Cohere Rerank）外，支持长输入与多文档比较的 `Listwise Reranker`（如 RankZephyr 类排序模型）以及 `Late Interaction`（ColBERT / BGE-M3 多向量）在高精度场景加速落地。
4. **切分参数必须由 `EDD`（评测驱动开发）决定**：脱离 `Golden Dataset` 拍脑袋定 `512 token` 的做法已被淘汰，团队普遍在离线评测集上做 chunk size、overlap 与 top-K 网格扫描。

## 二、核心机制、架构与选型对比

### 1. 切分策略全谱系

| 策略 | 核心做法 | 典型块大小 (token) | 相对入库成本 | 适用场景 | 核心局限 |
| --- | --- | ---: | ---: | --- | --- |
| 固定大小切分 | 按 token 窗口硬切 + 重叠 | 256 - 512 | 1.0x | 快速基线、无结构日志 | 破坏句段与表格边界 |
| 递归结构切分 | 按标题/段落/句子/词逐级回退 | 300 - 600 | 1.0x | 通用默认、纯文本语料 | 仍是启发式，无语义理解 |
| 文档结构感知 | 按 Markdown/HTML AST、代码块、表格切 | 200 - 1000 | 1.2x | 技术文档、代码库、合同 | 依赖上游解析器还原版式 |
| 语义断点切分 | 计算相邻句向量余弦谷值切分 | 150 - 800 | 2.5x | 主题混杂的长篇访谈/纪要 | 阈值敏感，易产出极端长短块 |
| 父子分块 (Small-to-Big) | 子块建索引，命中后回取父块送生成 | 128 / 1024 | 1.5x | 多数企业知识库高性价比方案 | 需维护父子 ID 映射与去重 |
| Late Chunking | 长上下文 Embedding 编码全文后再池化 | 256 - 512 | 1.8x | 强代词指代、跨段依赖长文 | 依赖 8K+ 长窗 Embedding 模型 |
| Contextual Retrieval | LLM 为每块生成全文定位前缀再双索引 | 256 - 512 | 8.0x | 财报、法务、医疗等高价值库 | 入库延迟高，需 `Prefix Cache` |

**Late Chunking 与 Contextual Retrieval 的本质差异**：

```text
传统切分:   Doc -> Split(c1, c2, ...) -> Embed(c1), Embed(c2)       [块间无上下文]
Late Chunk: Doc -> LongContextEmbed(tokens) -> Pool(c1), Pool(c2)   [向量层注入上下文]
Contextual: Doc -> LLM(prefix_i) + c_i -> Embed & BM25(prefix+c_i)  [文本层注入上下文]
```

- `Late Chunking` 在**向量表示层**注入全局上下文：token 经过全文双向 Self-Attention 后已吸收指代与主题信息，再按 chunk 的 token 偏移做 Mean Pooling。它不改原文，因此对 `BM25` 关键词召回无直接增益。
- `Contextual Retrieval` 在**文本层**注入全局上下文：例如将原始块「营收同比增长 3%」改写为「摘自 ACME 2025 Q2 财报营收章节。营收同比增长 3%」。它同时提升稠密向量与 `BM25` 召回，且人类可读、便于排查；两者在工程上正交，可叠加使用。

### 2. 检索与重排机制对比

| 检索范式 | 交互粒度 | 可离线预计算 | 单次查询延迟 (ms) | 索引体积倍率 | 优势 | 短板 |
| --- | --- | --- | ---: | ---: | --- | --- |
| 稀疏检索 (BM25) | 词项精确匹配 | 是 (倒排表) | 5 - 15 | 0.3x | 型号/ID/代码/专名极准 | 不懂同义改写与跨语言 |
| 学习型稀疏 (SPLADE) | 扩展词项权重 | 是 (倒排表) | 15 - 40 | 0.6x | 兼顾精确词与同义词扩展 | 需专用模型编码，词表受限 |
| 稠密检索 (Bi-Encoder) | 单向量点积 | 是 (ANN) | 10 - 30 | 1.0x | 语义改写、跨语言召回强 | 细节压缩损失、长尾专名弱 |
| Late Interaction (ColBERT) | Token 级 MaxSim | 部分 (多向量) | 40 - 120 | 6.0x | 细粒度匹配接近 Cross-Encoder | 存储与内存带宽开销大 |
| Cross-Encoder (Pointwise) | 拼接全注意力 | 否 | 80 - 250 | 0.0x | 相关性打分精度高 | 只能精排 Top-50 到 Top-100 |
| Listwise Reranker | 多文档联合比较 | 否 | 200 - 600 | 0.0x | 擅长相对排序与去冗余 | 延迟与算力成本最高 |

**RRF（倒数排名融合）公式**：对文档 $d$ 在各路检索器 $r \in R$ 中的名次 $\text{rank}_r(d)$（从 1 开始）取倒数加权求和，避免不同检索器分数量纲不可比的问题：

$$\text{RRF}(d) = \sum_{r \in R} \frac{w_r}{k + \text{rank}_r(d)}$$

其中平滑常数 $k$ 经验值通常取 $60$：增大 $k$ 会削弱头部名次差距、偏向多路共同命中的文档；减小 $k$ 更相信单一检索器的 Top-1 结果。

**ColBERT MaxSim 评分公式**：对查询 token 向量 $q_i$ 与文档 token 向量 $d_j$ 计算最大余弦相似度并求和：

$$S(Q, D) = \sum_{i=1}^{|Q|} \max_{j=1}^{|D|} \left( q_i^\top d_j \right)$$

## 三、可运行代码 / 配置样例或量化算例

### 1. 可运行 Python：父子分块 + RRF 混合融合 + Contextual 前缀成本估算

```python
from collections import defaultdict
from dataclasses import dataclass
from typing import Dict, List, Sequence, Tuple


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    parent_id: str
    text: str


def build_parent_child_chunks(
    doc_id: str,
    tokens: Sequence[str],
    parent_size: int = 800,
    child_size: int = 160,
    child_overlap: int = 32,
) -> Tuple[Dict[str, str], List[Chunk]]:
    """按父子两级切分，子块用于精确检索，父块用于回填完整上下文。"""
    parents: Dict[str, str] = {}
    children: List[Chunk] = []
    step = max(1, child_size - child_overlap)

    for p_idx, p_start in enumerate(range(0, len(tokens), parent_size)):
        p_id = f"{doc_id}:p{p_idx}"
        p_slice = tokens[p_start : p_start + parent_size]
        parents[p_id] = " ".join(p_slice)

        for c_idx, c_start in enumerate(range(0, len(p_slice), step)):
            c_slice = p_slice[c_start : c_start + child_size]
            if not c_slice:
                continue
            children.append(
                Chunk(
                    chunk_id=f"{p_id}:c{c_idx}",
                    parent_id=p_id,
                    text=" ".join(c_slice),
                )
            )
            if c_start + child_size >= len(p_slice):
                break
    return parents, children


def rrf_fuse(
    ranked_lists: Dict[str, List[str]],
    weights: Dict[str, float] | None = None,
    k: int = 60,
    top_n: int = 20,
) -> List[Tuple[str, float]]:
    """对多路检索结果执行加权 RRF 融合。"""
    scores: Dict[str, float] = defaultdict(float)
    weights = weights or {name: 1.0 for name in ranked_lists}
    for name, doc_ids in ranked_lists.items():
        w = weights.get(name, 1.0)
        for rank, doc_id in enumerate(doc_ids, start=1):
            scores[doc_id] += w / (k + rank)
    return sorted(scores.items(), key=lambda item: item[1], reverse=True)[:top_n]


def lift_to_unique_parents(
    ranked_children: Sequence[Tuple[str, float]],
    child_to_parent: Dict[str, str],
    max_parents: int = 5,
) -> List[Tuple[str, float]]:
    """将命中的子块回映射到父块，保留每个父块的最高融合分并去重。"""
    seen: Dict[str, float] = {}
    for cid, score in ranked_children:
        pid = child_to_parent[cid]
        if pid not in seen:
            seen[pid] = score
        if len(seen) >= max_parents:
            break
    return list(seen.items())


if __name__ == "__main__":
    fused = rrf_fuse(
        {
            "dense": ["d1:p0:c1", "d1:p0:c2", "d2:p1:c0", "d3:p0:c0"],
            "bm25": ["d2:p1:c0", "d4:p0:c3", "d1:p0:c1"],
        },
        weights={"dense": 1.0, "bm25": 1.2},
        k=60,
        top_n=5,
    )
    mapping = {cid: ":".join(cid.split(":")[:2]) for cid, _ in fused}
    print("Fused children:", [(c, round(s, 5)) for c, s in fused])
    print("Lifted parents:", lift_to_unique_parents(fused, mapping, max_parents=3))
```

### 2. Contextual Retrieval 入库成本量化算例

假设需索引 10,000 篇文档，每篇平均 8,000 token，切为 16 个 500 token 块（共 160,000 块），每块生成 80 token 上下文前缀。使用支持 `Prefix Cache` 的轻量模型（基准输入 `USD 0.80 / 1M`，缓存写入 `USD 1.00 / 1M`，缓存命中 `USD 0.08 / 1M`，输出 `USD 4.00 / 1M`）：

| 计费项 | 无 Prefix Cache | 开启 Prefix Cache | 说明 |
| --- | ---: | ---: | --- |
| 文档主体输入 token | 1,280.0M | 80.0M (写) + 1,200.0M (读) | 每篇 16 次调用共享 8K 前缀 |
| 输入费用 (USD) | 1,024.00 | 176.00 | 写入 USD 80 + 命中 USD 96 |
| 单块指令与原文 (USD) | 64.00 | 64.00 | 160K 块 * 500 token |
| 输出前缀费用 (USD) | 51.20 | 51.20 | 160K 块 * 80 token |
| **合计费用 (USD)** | **1,139.20** | **291.20** | **成本下降 74.4%** |

## 四、生产踩坑与线上排障清单

| 线上现象 | 常见根因 | 关键观测指标 | 最小侵入修复 |
| --- | --- | --- | --- |
| 含错误码/型号的查询召回为 0 | 纯稠密检索或分词器把 `ERR-5042` 拆分过滤 | `bm25_hit_rate`, `zero_recall_rate` | 启用 BM25 混合检索，定制保留连字符与大小写的 analyzer |
| 命中多条但全是同一文档相邻块 | 重叠率过高或父子回填未按 `parent_id` 去重 | `unique_doc_ratio@K`, `context_redundancy` | 按 `parent_id` 聚合取最高分，或加 MMR 多样性约束 |
| 表格数值问答张冠李戴 | 固定切分把表头与数据行拆到不同 chunk | `table_qa_faithfulness`, `chunk_boundary_err` | 解析阶段将表格转 Markdown 并在每块续写表头 |
| 中文长文出现「它/该公司」误匹配 | 孤立切分丢失主语锚点 | `coref_query_mrr`, `recall@20` | 优先加标题面包屑前缀，高价值文档上 Contextual/Late Chunking |
| RRF 融合后 Rerank 仍不稳定 | BM25 返回空或两路候选量失衡（如 100 vs 5） | `rrf_overlap_rate`, `rerank_score_p50` | 统一各路粗召回深度（如各取 50 - 100），再送 Cross-Encoder |
| 权限过滤后实际只返回 1 - 2 条 | 采用后过滤（post-filtering）导致 Top-K 被 ACL 剪光 | `post_filter_drop_ratio`, `returned_k_p10` | 切换为向量库原生预过滤（pre-filtering）或按租户分片 |
| 加 Rerank 后 P95 延迟飙升超 1s | Cross-Encoder 输入未截断或串行逐条推理 | `rerank_latency_p95`, `gpu_batch_util` | 限制候选数为 30 - 50，单块截断至 512 token 并开批处理 |

::: details 进阶深挖：切分与检索调优的标准网格实验流程
不要同时改动切分、Embedding、融合权重与 Reranker。标准 `EDD` 调优顺序如下：

1. **构建 `Golden Dataset`**：抽样 150 - 300 条真实查询，按类型分层（精确编号、语义改写、跨段推理、表格数值、无答案拒答），标注相关 `doc_id` 与证据 span。
2. **先盯 `Recall@50`（召回上限）**：固定生成模型，扫描 `chunk_size`（256 / 512 / 768）、`overlap`（10% / 15%）、BM25 权重（0.5 / 1.0 / 1.5）与 RRF $k$（20 / 60 / 100）。若 `Recall@50` 不足 $90$%，不要急于调 Prompt 或换 Reranker。
3. **再盯 `MRR@10` 与 `nDCG@5`（排序质量）**：引入 `Cross-Encoder` 或 `Listwise Reranker`，观察 Top-5 命中率提升与 P95 延迟增量；若 `nDCG@5` 提升低于 2 个百分点，检查是否因块内容缺上下文前缀导致 Reranker 误判。
4. **最后做 `Faithfulness` 与拒答阈值校准**：根据 Reranker 分数分布设定低置信度阈值，低于阈值时触发查询改写或明确拒答，避免把噪声喂给 LLM。
5. **警惕「离线切分漂移」**：文档更新后若仅用新策略切分增量文档，会导致新旧块粒度混杂、BM25 文档长度归一化（`avgdl`）失真；切分策略变更必须配合版本号与双写蓝绿重建。
:::

## 五、延伸阅读与关联实验

- **四阶段主线**：[L2-03 RAG 核心链路从零到一](/learn/l2-foundation/03-rag-fundamentals)、[L3-01 高级 RAG 与混合检索架构](/learn/l3-advanced/01-advanced-rag)
- **动手实验**：[Lab 03 从零手写 Hybrid RAG](/labs/lab03-hybrid-rag)（包含分块、BM25 + Dense RRF、ACL 预过滤与评测脚本）
- **同专题姊妹页**：[Embedding 与向量数据库](/rag/embedding-vectordb)、[RAG 进阶与优化](/rag/rag-advanced)、[RAG 评估体系](/rag/rag-evaluation)、[RAG 生产化与系统设计](/rag/rag-production)
- **底层索引延伸**：[向量检索与 ANN](/advanced/vector-search)

## 六、高频面试追问

**Q1：chunk 大小怎么定？有没有通用最佳值？**
没有通用最佳值，本质是在「向量语义纯度（块小）」与「生成上下文完整度（块大）」之间权衡。工程起点通常取 256 - 512 token、10% - 15% 重叠；FAQ/客服类偏小（128 - 256），法规/论文类偏大或直接采用父子分块（160 子块索引 + 800 - 1024 父块生成）。最终必须以业务 `Golden Dataset` 上的 `Recall@K` 和 `nDCG@5` 为准。

**Q2：Late Chunking、Contextual Retrieval 和父子分块有什么区别？能叠加吗？**
三者作用的层级不同：父子分块改变的是**索引与喂入的粒度**（小块检、大块喂）；`Late Chunking` 改变的是**Embedding 计算方式**（先整篇编码再按块池化，在向量层注入上下文）；`Contextual Retrieval` 改变的是**chunk 文本本身**（用 LLM 生成定位前缀，同时惠及向量与 BM25）。三者正交，高价值文档库常组合「父子分块 + 轻量标题前缀 / Contextual Retrieval」。

**Q3：为什么 RRF 比直接线性加权（`alpha * dense + (1-alpha) * bm25`）更稳健？**
BM25 分数无固定上界且随查询词数与词频剧烈波动，余弦相似度则集中在 $[0.4, 0.9]$ 窄区间。做 min-max 归一化时，一旦某次查询没有真正相关文档，最高噪声项也会被拉伸成 1.0。RRF 只依赖排名位置，对分数量纲与长尾异常值不敏感，冷启动几乎免调参；只有当两路分数都经过校准且有充足标注数据时，加权分数融合才可能小幅反超。

**Q4：ColBERT 的 Late Interaction 为什么准，为什么没有全面取代单向量检索？**
单向量 Bi-Encoder 强行把整段 512 token 压进一个向量，细节必然损失；ColBERT 保留每个 token 的低维向量（如 128 维），在线用 MaxSim 做细粒度词对词匹配，精度接近 `Cross-Encoder` 且文档侧可离线预计算。它未全面取代单向量的主因是**索引体积大 4 - 10 倍、内存带宽与量化复杂度高**，通常用于高精度垂类或作为二阶段重排器。

**Q5：什么时候该用 HyDE，什么时候 HyDE 反而会拉低召回？**
当用户 query 极短、口语化、与文档专业表述差距大（问句 vs 陈述句）且 LLM 具备该领域通识时，HyDE 生成假想答案能拉近语义距离。但若查询涉及**私有内部编号、最新未见事实或冷门术语**，LLM 编造的假答案会引入错误实体，导致向量漂移并拉低 `Recall@K`。工程上应仅对语义型开放问题路由 HyDE，且保留原始 query 参与 RRF。

**Q6：重叠窗口（overlap）是不是越大越好？**
不是。过大的 overlap（如 40% - 50%）会直接让索引体积与嵌入成本翻倍，还会导致 Top-K 中塞满同一段落的近重复片段，挤占其他有效证据的 `Context Window` 配额，同时扭曲 BM25 的词频统计。一般控制在 10% - 20% 即可；采用结构感知切分或父子分块后，overlap 甚至可降至 0 - 10%。

**Q7：如果离线 `Recall@50` 只有 65%，应该先换更好的 Reranker 吗？**
不应该。Reranker 只能对粗召回送进来的候选集重排序，无法凭空找回漏掉的文档（`Recall@50` 是精排的硬上限）。正确排障顺序是抽样 50 条漏召回 bad case，区分属于解析丢失（表格/PDF 乱码）、切分断裂、专名未命中（缺 BM25）、权限过严，还是 Embedding 领域不匹配，先把 `Recall@50` 提到 90% 以上再投入精排。
