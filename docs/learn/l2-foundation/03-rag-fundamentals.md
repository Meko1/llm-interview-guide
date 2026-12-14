---
title: RAG 核心链路与混合检索
stage: L2 基础
order: 3
difficulty: 基础
readingTime: 32 分钟
prerequisites:
  - text: L2-01 应用视角的模型底层机制
    link: /learn/l2-foundation/01-internals-for-app-devs
  - text: L2-02 结构化输出与契约工程
    link: /learn/l2-foundation/02-structured-outputs
lab:
  text: Lab 03 从零手写 Hybrid RAG
  link: /labs/lab03-hybrid-rag
outcomes:
  - 能根据数据规模、时效性、权限与计算形态在 RAG、长上下文、微调与 SQL 工具之间做出合理选型
  - 掌握离线索引的文档解析避坑、5 种切分策略、Token 级 Recall/IoU 评估与 ACL 元数据建模
  - 能独立实现带多租户预过滤的 BM25 + 向量 + RRF 混合检索器，并构建可溯源引用与拒答核验器
---

# 03 RAG 核心链路与混合检索

> **TL;DR**：**RAG（Retrieval-Augmented Generation）**的核心价值不是「接一个向量库」，而是在请求期把**有权限边界、有时效版本、可逐句溯源**的最小高信号证据注入 **Context Window**。生产环境中，80% 的 RAG 回答错误源于离线文档解析与切分失真，或单一向量检索漏召回精确标识符；用「结构化解析 + 标题/父子切分 + ACL 预过滤 + BM25 与向量 RRF 融合 + 引用核验与拒答契约」搭建基线，即可解决绝大多数基础故障。

![生产级 Hybrid RAG 全链路架构](/diagrams/hybrid-rag-pipeline.svg)

## 先做架构决策：什么时候不该用 RAG

面对「让模型掌握企业私有知识」的需求，**RAG** 只是四种候选方案之一。错误选型往往比参数没调好更致命：

| 维度 | RAG（Hybrid Retrieval） | 长上下文直塞（Long Context） | 模型微调（SFT / LoRA） | SQL / API 确定性工具 |
| :--- | :--- | :--- | :--- | :--- |
| 知识更新频率 | 高（分钟/秒级增量索引） | 极高（单次请求即生效） | 低（需重训、评测与发布） | 实时（直连权威业务库） |
| 典型语料规模 | 百万级至亿级 Token | 单次数万至数十万 Token | 海量风格/领域语料 | 任意规模结构化表 |
| 单次查询成本 | 低（仅注入 Top-K 证据） | 高（受 $O(n^2)$ 与输入计费约束，需依赖 Prefix Cache） | 推理低，训练与运维高 | 极低（仅传查询结果） |
| 精确聚合/统计 | 弱（切分后无法 `SUM/COUNT`） | 中（超长表易漏算） | 极弱（容易 Hallucination） | 极强（数据库精确执行） |
| 多租户权限隔离 | 强（索引层 ACL 预过滤） | 强（应用层按权限拼装） | 极弱（权重无法按行鉴权） | 强（RBAC / 行级安全） |
| 审计与引用溯源 | 强（精确到 Chunk 与页码） | 中（需模型自标页码） | 弱（知识内化为参数） | 强（SQL 语句与主键可追溯） |
| 最佳适用场景 | 制度文档、客服知识库、工单/代码检索 | 审阅单份 30 页合同、一次性对比两份财报 | 统一输出风格、垂直术语对齐、降小模型延迟 | 查订单状态、算季度营收、改库存余额 |

> **组合原则**：不要试图用 RAG 回答「上季度华东区退货率最高的 5 个 SKU 是什么」，那是 SQL/API 工具的职责；也不要试图用微调往权重里「背诵」每天变动的员工手册或带权限隔离的客户合同。

## 离线索引流水线（Offline Indexing）

在线检索质量的天花板，在离线索引写入向量库和倒排索引的那一刻就已经锁定。

### 1. 文档解析（Parsing）的五大高频坑

直接用简单文本提取器（如把 PDF 逐行 `extract_text()`）会在向量化之前就彻底破坏语义：

| 常见解析陷阱 | 实际破坏现象 | 工程对策 |
| :--- | :--- | :--- |
| 多栏排版 PDF | 左右两栏文字横向拼接，句子语义完全错乱 | 使用版面分析解析器（如 Docling、MinerU、Unstructured）先做 Reading Order 重排 |
| 合并单元格与无线表格 | 表头与数值分离，金额、税率与年份错位 | 转换为保留表头的 Markdown / HTML 表格，或补充行级自然语言摘要 |
| 重复页眉、页脚与页码 | 「机密文件 第 14 页」混入每个 Chunk 污染 Embedding 与 BM25 TF | 按版面坐标（top/bottom margin）与跨页高频重复率自动剥离 |
| 扫描件 OCR 噪声 | `0/O`、`1/l/I`、SKU 编码或生僻字识别错误，精确匹配失效 | 对低置信度页面触发 VLM 识别或高精 OCR，并对编码类字段做词典纠偏 |
| 图表与流程图丢失 | 架构图、阶梯价格表内文字完全缺席索引 | 提取图片并在离线阶段生成带关键数值的结构化 Caption 附着在邻近 Chunk |

### 2. 五种 Chunking 切分策略对比

**Chunk** 不是随机文本切片，而是「检索最小单元」与「生成上下文单元」的权衡结果。

| 切分策略 | 核心机制 | 优点 | 缺陷 | 适用文档 |
| :--- | :--- | :--- | :--- | :--- |
| 定长滑动窗口（Fixed-size） | 按固定 Token 数切分并保留 10%–20% overlap | 实现最简单、块长可控 | 频繁腰斩句子、表格与代码块 | 兜底基线、无结构纯日志 |
| 递归字符切分（Recursive） | 按 `\n\n` -> `\n` -> 句号 -> 空格逐级回退 | 尽量尊重段落与句子边界 | 不理解跨段落标题层级归属 | 通用新闻、博客、客服 FAQ |
| 结构/标题感知（Structure-aware） | 基于 Markdown/HTML/Docling AST 按章节切分 | 保留完整表格与 `H1 > H2 > H3` 面包屑 | 某些超长单节仍需二次递归切分 | 技术文档、制度手册、法规合同 |
| 语义切分（Semantic） | 计算相邻句子 Embedding 相似度，在谷值处断开 | 主题边界更贴近语义转折 | 离线计算开销大、阈值对语料敏感 | 会议纪要、播客转录、无标题长文 |
| 父子切分（Parent-Child） | 用小 Child Chunk（如 200 Token）检索，命中后回传所属 Parent Chunk（如 800 Token） | 兼顾检索精准度与生成上下文完整度 | 需维护父子映射与去重逻辑 | 生产级知识库（推荐默认升级项） |

### 3. 用 Token 级 Recall 与 IoU 科学选块长

许多团队用「命中文档级 Recall」挑块长，结论几乎总是「块越大越好」——因为把整篇文档当成 1 个 **Chunk** 时 Recall 天然是 100%。但 Chroma Research 的切分评测指出，超大块会把大量无关 **Token** 塞进 **Context Window**，推高成本并诱发 **Context Rot**。

更严谨的做法是标注答案在原文中的精确字符/Token 区间 $G$，与召回 **Chunk** 覆盖的 Token 集合 $R$ 计算 **Token 级 Recall、Precision 与 IoU**：

$$\text{Recall}_{\text{tok}} = \frac{|G \cap R|}{|G|}, \quad \text{IoU}_{\text{tok}} = \frac{|G \cap R|}{|G \cup R|}$$

在保证 $\text{Recall}_{\text{tok}}$ 达标的前提下最大化 $\text{IoU}_{\text{tok}}$，通常能迅速锁定最优块长（大多数中文/英文业务文档落在 250–600 **Token**，并配合标题路径前缀注入）。

### 4. 必备元数据与 ACL 建模

每个入库 **Chunk** 必须携带结构化元数据，缺一不可：

```json
{
  "chunk_id": "doc_refund_v3#c04",
  "doc_id": "doc_refund",
  "tenant_id": "tenant_acme",
  "acl_roles": ["support_l1", "support_l2", "finance"],
  "doc_version": "3.2",
  "updated_at": "2026-09-15T08:00:00Z",
  "effective_until": null,
  "source_uri": "kb://policy/refund-guide-v3.md",
  "heading_path": "售后服务 > 退款政策 > 阶梯手续费"
}
```

**增量更新与删除纪律**：源文档修订时，不能只追加新版本 **Chunk**，必须按 `doc_id` 清理或软删除（tombstone）旧版本 **Chunk**；否则新旧两条制度会同时被召回，导致模型在同一回答里左右互搏。

## 在线检索与混合融合（Online Retrieval）

### 1. 为什么单一检索必然漏召回

- **纯稠密向量（Dense Embedding）的盲区**：对精确符号极不敏感。例如商品编码 `SKU-9941-B`、报错码 `ERR_CONN_RESET_502`、合同条款编号 `第 14.2.3 条`、内部项目代号与罕见专有名词，语义向量往往把 `SKU-9941-B` 和 `SKU-9942-A` 映射到几乎重合的点。
- **纯词法检索（BM25）的盲区**：依赖字面词项重叠。用户问「出差打车费怎么报销」，文档写的是「差旅市内交通补贴申请流程」，两者几乎没有相同关键词，BM25 得分接近 0。

### 2. Hybrid Retrieval 与 RRF（倒数排名融合）

不能把 BM25 原始分与向量余弦相似度直接相加，因为 BM25 分数无上界（$[0, +\infty)$），而余弦相似度落在 $[-1, 1]$，尺度漂移极难调参。生产基线普遍采用 **RRF（Reciprocal Rank Fusion）**，只依赖各路召回的**名次（Rank）**：

$$\text{score}_{\text{RRF}}(d) = \sum_{i=1}^{m} \frac{1}{k + \text{rank}_i(d)}$$

常数 $k$ 行业默认取 `60`（用于平滑头部名次差距，防止单路第 1 名过度碾压双路稳健命中的文档）。看一个具体计算示例（$k = 60$）：

| 候选 Chunk | BM25 名次 | 向量名次 | BM25 贡献 $1/(60+r)$ | 向量贡献 $1/(60+r)$ | RRF 总分 | 最终排名 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `doc_B` | 2 | 2 | 0.01613 | 0.01613 | **0.03226** | 1 |
| `doc_A` | 1 | 10 | 0.01639 | 0.01429 | 0.03068 | 2 |
| `doc_C` | 未命中 | 1 | 0.00000 | 0.01639 | 0.01639 | 3 |

可以看到，在词法与语义两路都排第 2 的 `doc_B`（`0.03226`）成功反超了只在单路排第 1 的 `doc_C`（`0.01639`），同时兼顾精确命中与语义相关。若业务明显偏重某一路，也可为各路引入权重 $w_i$ 形成加权 RRF，并在 RRF 之后衔接 Cross-Encoder Reranker（详见 [L3 进阶 RAG](/learn/l3-advanced/01-advanced-rag)）。

### 3. 预过滤 vs 后过滤陷阱与多租户安全

企业知识库最危险的事故是**跨租户越权泄露**。权限过滤绝对不能写在 Prompt 里（如「请勿透露其他部门文档」），因为一旦越权 **Chunk** 进入 **Context Window**，提示词注入就能轻易诱导模型将其吐出。权限必须在检索引擎层强制执行，但过滤时机有显著差异：

- **后过滤（Post-filtering）隐患**：先全库召回 Top-20，再丢弃当前用户无权访问的文档。如果当前用户仅对 2% 的文档有权限（高选择性过滤），Top-20 过滤后可能只剩 **0 条结果**，明明库里有答案却触发误拒答。
- **朴素预过滤（Naive Pre-filtering）隐患**：在 HNSW 近似近邻图上直接屏蔽大量节点，会导致图连通性断裂，搜索提前陷入局部死胡同或退化为全表暴力扫描。
- **现代向量引擎解法**：`pgvector` 0.8+ 引入了**迭代索引扫描（Iterative Index Scans）**，在过滤后候选不足时自动扩大图遍历范围；`Qdrant` 等专用库通过 **ACORN / 可过滤 HNSW 额外边**维持子图连通性。高隔离要求的大租户还应采用独立分区或独立 Collection。

## 引用溯源（Grounding）与拒答契约

检索到证据后，生成阶段必须绑定**引用溯源与拒答契约**，将 **Hallucination** 压至最低：

1. **输入编号显式化**：注入上下文的每条 **Chunk** 都带唯一稳定 ID（如 `[doc_refund_v3#c04]`）。
2. **强制句级标注**：在 **Prompt Contract** 中规定：每条事实陈述后必须紧跟方括号引用 `[chunk_id]`，禁止引用上下文之外的 ID，禁止将未提及的数值外推补全。
3. **显式拒答（Abstention）**：当 ACL 过滤后候选为空、最高相关性低于阈值，或现有证据不足以回答问题时，必须输出固定拒答结构（如 `status: "insufficient_evidence"`）并说明缺失的信息点，不得凭参数记忆猜测。
4. **程序化引用核验器**：生成完成后先跑确定性检查——提取回答中所有 `[chunk_id]`，验证其是否为本次 `retrieved_ids` 的子集，以及非拒答回答是否至少包含 1 个合法引用。

> **边界提示**：L2 的确定性引用核验解决的是「**有没有编造不存在的引用 ID**（Citation Existence）」；至于被引用的 **Chunk** 在语义上是否**真正蕴含/支持**该陈述（Faithfulness / Entailment），需要结合 [L3 进阶 RAG 与 RAGAS 评估](/learn/l3-advanced/01-advanced-rag) 中的语义评测或 [L4 Judge 校准](/learn/l4-mastery/02-production-evals-judge)。

## 可运行示例：BM25 + TF-IDF 向量 + ACL 预过滤 + RRF + 引用核验

以下代码使用纯 Python 标准库实现，与 [Lab 03](/labs/lab03-hybrid-rag)（`labs/lab03_hybrid_rag/`）的核心链路完全对齐，可直接保存运行。

```python
import math
import re
from collections import Counter
from dataclasses import dataclass
from typing import Dict, Iterable, List, Sequence, Set, Tuple


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    tenant_id: str
    acl_roles: Tuple[str, ...]
    text: str


def tokenize(text: str) -> List[str]:
    """Minimal bilingual tokenizer: alphanumeric identifiers + individual CJK chars."""
    return re.findall(r"[a-z0-9_-]+|[\u4e00-\u9fff]", text.lower())


class HybridRetriever:
    def __init__(self, chunks: Sequence[Chunk], k1: float = 1.5, b: float = 0.75) -> None:
        self.chunks = list(chunks)
        self.k1 = k1
        self.b = b
        self.tokens_by_id: Dict[str, List[str]] = {}
        self.tf_by_id: Dict[str, Counter[str]] = {}
        self.df: Counter[str] = Counter()

        for c in self.chunks:
            toks = tokenize(c.text)
            self.tokens_by_id[c.chunk_id] = toks
            tf = Counter(toks)
            self.tf_by_id[c.chunk_id] = tf
            for term in tf:
                self.df[term] += 1

        self.n_docs = max(len(self.chunks), 1)
        self.avg_dl = sum(len(v) for v in self.tokens_by_id.values()) / self.n_docs

    def _authorized(self, tenant_id: str, user_roles: Set[str]) -> List[Chunk]:
        """Mandatory pre-filter enforced before scoring so unauthorized chunks never enter top-K."""
        return [
            c for c in self.chunks
            if c.tenant_id == tenant_id and bool(user_roles.intersection(c.acl_roles))
        ]

    def _bm25_rank(self, query_terms: List[str], pool: Sequence[Chunk]) -> List[str]:
        scored: List[Tuple[float, str]] = []
        for c in pool:
            tf = self.tf_by_id[c.chunk_id]
            dl = len(self.tokens_by_id[c.chunk_id]) or 1
            score = 0.0
            for t in query_terms:
                if t not in tf:
                    continue
                df = self.df[t]
                idf = math.log(1.0 + (self.n_docs - df + 0.5) / (df + 0.5))
                num = tf[t] * (self.k1 + 1.0)
                den = tf[t] + self.k1 * (1.0 - self.b + self.b * dl / self.avg_dl)
                score += idf * (num / den)
            if score > 0.0:
                scored.append((score, c.chunk_id))
        scored.sort(key=lambda x: (-x[0], x[1]))
        return [cid for _, cid in scored]

    def _tfidf_vec_rank(self, query_terms: List[str], pool: Sequence[Chunk]) -> List[str]:
        """Lightweight dense-analog vector rank using L2-normalized TF-IDF cosine similarity."""
        def vec(tf_map: Counter[str]) -> Dict[str, float]:
            return {
                t: (1.0 + math.log(cnt)) * math.log((self.n_docs + 1.0) / (self.df.get(t, 0) + 1.0) + 1.0)
                for t, cnt in tf_map.items()
            }

        q_vec = vec(Counter(query_terms))
        q_norm = math.sqrt(sum(v * v for v in q_vec.values())) or 1.0
        scored: List[Tuple[float, str]] = []
        for c in pool:
            d_vec = vec(self.tf_by_id[c.chunk_id])
            d_norm = math.sqrt(sum(v * v for v in d_vec.values())) or 1.0
            dot = sum(q_vec[t] * d_vec[t] for t in q_vec if t in d_vec)
            sim = dot / (q_norm * d_norm)
            if sim > 0.0:
                scored.append((sim, c.chunk_id))
        scored.sort(key=lambda x: (-x[0], x[1]))
        return [cid for _, cid in scored]

    @staticmethod
    def rrf_fuse(rankings: Sequence[Sequence[str]], k: int = 60) -> List[Tuple[str, float]]:
        fused: Dict[str, float] = {}
        for ranking in rankings:
            for rank, doc_id in enumerate(ranking, start=1):
                fused[doc_id] = fused.get(doc_id, 0.0) + 1.0 / (k + rank)
        return sorted(fused.items(), key=lambda x: (-x[1], x[0]))

    def search(
        self, query: str, *, tenant_id: str, user_roles: Iterable[str], top_k: int = 3
    ) -> List[Tuple[str, float]]:
        pool = self._authorized(tenant_id, set(user_roles))
        q_terms = tokenize(query)
        if not pool or not q_terms:
            return []
        bm25_ids = self._bm25_rank(q_terms, pool)
        vec_ids = self._tfidf_vec_rank(q_terms, pool)
        return self.rrf_fuse([bm25_ids, vec_ids], k=60)[:top_k]


def verify_citations(answer: str, retrieved_ids: Set[str], *, abstained: bool = False) -> Tuple[bool, List[str]]:
    """Deterministic post-generation verifier checking citation presence and ID validity."""
    cited = re.findall(r"\[([a-zA-Z0-9_#.-]+)\]", answer)
    errors: List[str] = []
    if abstained:
        return True, errors
    if not cited:
        errors.append("missing_citation: non-abstention answer must cite at least one chunk_id")
    invalid = sorted(set(cited) - retrieved_ids)
    if invalid:
        errors.append(f"hallucinated_citation_id: {invalid} not in retrieved set {sorted(retrieved_ids)}")
    return len(errors) == 0, errors


if __name__ == "__main__":
    corpus = [
        Chunk("refund#c1", "acme", ("support",), "订单在支付后 7 天内可申请全额退款，错误码 ERR_REF_409 表示已超期。"),
        Chunk("refund#c2", "acme", ("finance",), "机密财务规则：大客户退款审批上限 50000 USD。"),
        Chunk("travel#c1", "acme", ("support", "employee"), "差旅市内交通补贴需在返程 15 日内提交电子发票。"),
        Chunk("refund#c9", "other_corp", ("support",), "竞品租户数据：ERR_REF_409 支持 30 天退款。"),
    ]
    retriever = HybridRetriever(corpus)
    hits = retriever.search("ERR_REF_409 退款规则", tenant_id="acme", user_roles={"support"})
    retrieved_set = {cid for cid, _ in hits}
    print("hits=", [(cid, round(sc, 5)) for cid, sc in hits])

    ok_ans = "支付后 7 天内可全额退款，ERR_REF_409 代表已超期 [refund#c1]。"
    bad_ans = "大客户上限 50000 USD [refund#c2]。"
    print("verify ok_ans :", verify_citations(ok_ans, retrieved_set))
    print("verify bad_ans:", verify_citations(bad_ans, retrieved_set))
```

运行结果会明确隔离 `other_corp` 租户和 `finance` 专属文档；即便模型幻觉引用了 `[refund#c2]`，`verify_citations` 也会立即将其拦截。

## 延伸阅读与动手实验

- 从零跑通多策略切分、混合检索与 Recall@K / MRR / nDCG 评测：[Lab 03: 从零手写 Hybrid RAG](/labs/lab03-hybrid-rag)
- RAG 架构演进与基础概念库：[RAG 基础详解](/rag/rag-basics)
- 切分算法、重排与检索调优深挖：[切分与检索策略](/rag/chunking-retrieval)
- 向量模型与主流向量数据库选型：[Embedding 与向量数据库](/rag/embedding-vectordb)
- RAG 与长上下文成本/效果定量对比：[RAG vs 长上下文](/rag/rag-vs-long-context)
- 多租户索引隔离与同步治理手册：[多租户 RAG 索引治理 Playbook](/interview/multi-tenant-rag-index-governance-playbook)
- 进阶主题（Query 改写、Cross-Encoder Rerank、HyDE、RAGAS）：[L3-01 进阶 RAG 与 RAGAS 评估](/learn/l3-advanced/01-advanced-rag)

## 面试高频追问

1. **追问：用户反馈 RAG 知识库「明明文档里有答案，却老是答不上来」，你会如何系统性拆解定位？**
   - **考察点**：能否按「离线解析 -> 切分 -> 召回 -> 融合/过滤 -> 生成」逐段二分排查。
   - **答题要点**：第一步直接查索引原文，确认文档是否已同步且表格/PDF 未解析乱码；第二步脱离 LLM 单独跑检索，观察目标 **Chunk** 是否进入 Top-K（检查是否被 ACL 预/后过滤误杀，或精确编码被纯向量检索漏掉）；第三步若 Top-K 已命中目标块但回答错误，再定位 Prompt 证据位置（中间遗忘）、块长噪声过大（**Context Rot**）或拒答阈值过严。

2. **追问：RRF 公式里的常数 $k=60$ 起什么作用？调成 $k=1$ 或 $k=500$ 会怎样？**
   - **考察点**：对 RRF 平滑机制的数学直觉。
   - **答题要点**：$k$ 控制头部名次之间的相对权重斜率。$k$ 很小（如 `1`）时，第 1 名得分 `0.5` 远高于第 3 名 `0.25`，单路极端排名会主导结果，对噪声敏感；$k$ 极大（如 `500`）时，第 1 名与第 20 名分差被过度抹平，排序区分度下降。`k=60` 是在原始论文与大量生产基准中对多路异构检索最稳健的默认折中值。

3. **追问：向量数据库做多租户权限过滤时，为什么「后过滤」在高选择性场景下容易出故障？**
   - **考察点**：HNSW 过滤语义与工程权衡。
   - **答题要点**：后过滤先取全局 Top-K 再剔除无权项；当用户可见比例只有 1%–5% 时，Top-K 很容易被其他租户填满，过滤后返回 0 条或极少结果。解法是采用索引层预过滤配合迭代扫描（如 `pgvector` iterative scan）或可过滤 HNSW（如 `Qdrant` ACORN），并在高敏大租户场景做物理分区隔离。

4. **追问：有了 1M Token 的长上下文模型后，企业还需要建 RAG 吗？**
   - **考察点**：成本、延迟、权限与有效上下文长度的综合判断。
   - **答题要点**：仍需要。首先企业知识库动辄千万至数十亿 Token，远超 1M 上限；其次 1M 输入即使命中 **Prefix Cache** 仍有高昂 TTFT 与费用，且多租户动态权限导致无法共享同一个全库前缀缓存；最后超长上下文存在 **Context Rot** 与中间遗忘。单份文档精读用长上下文，大规模多租户知识库用 **RAG**，两者是互补而非替代。

5. **追问：程序校验通过了「所有 `[chunk_id]` 都存在于检索结果中」，是否就能保证回答没有 Hallucination？**
   - **考察点**：区分引用存在性与语义蕴含（Entailment）。
   - **答题要点**：不能。模型完全可能写出「支持 30 天无理由退款 `[refund#c1]`」，而 `refund#c1` 原文写的是「7 天内可退款」——ID 合法但陈述被篡改。确定性校验只负责 0 成本兜底 ID 合法性与引用覆盖率，语义忠实度必须靠 **EDD** 评测集、NLI 模型或校准后的 **LLM-as-a-Judge** 检验。

---

**下一章**：[04 评测驱动开发（EDD）](/learn/l2-foundation/04-eval-driven-dev) — 用错误分析、Golden Dataset 与三级评分器替代「改完 Prompt 试两条看感觉」。
