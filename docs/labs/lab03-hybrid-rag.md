---
title: "Lab 03: 从零手写 Hybrid RAG、ACL 预过滤与引用核验"
stage: 动手实验
difficulty: 进阶
readingTime: 20 分钟
prerequisites:
  - text: L2-03 RAG 核心链路与混合检索
    link: /learn/l2-foundation/03-rag-fundamentals
  - text: L3-01 进阶 RAG 与 RAGAS 评估
    link: /learn/l3-advanced/01-advanced-rag
outcomes:
  - 对比固定窗口、递归切分、Markdown 标题与 Parent-Child 四种分块策略的粒度与上下文取舍
  - 从零实现 BM25、TF-IDF 余弦相似度与 RRF 融合，并在同一 10 题基准上量化 Recall@K、MRR、nDCG@K
  - 验证多租户与角色 ACL 零泄露、Pre-Filter 与 Post-Filter 召回差异，以及程序化引用核验与拒答门禁
---

# Lab 03: 从零手写 Hybrid RAG、ACL 预过滤与引用核验

多数 RAG 线上故障并不出在模型文笔，而出在**分块切碎语义、单一检索漏召回、权限后过滤导致结果归零，以及回答中编造不存在的引用编号**。本实验不依赖任何向量数据库或第三方检索框架，用纯 Python 标准库实现完整的 **Hybrid Retrieval** 与 **Grounding** 闭环。

## 架构与文件地图

```text
labs/lab03_hybrid_rag/
├── __init__.py          # 公开 API 导出
├── corpus.json          # 8 篇中文企业文档（含错误码 ERR-4209、SKU-GW-900X、SLA 及 tenant_a/tenant_b ACL）
├── chunker.py           # fixed / recursive / markdown_heading / parent_child 4 种分块器
├── retriever.py         # 词法分词、BM25Index、TFIDFVectorIndex、RRF 融合与 pre/post ACL 过滤
├── rag_pipeline.py      # Parent-Child 扩展、证据阈值与标识符核验、verify_citations、IR 评测指标
├── eval_queries.json    # 10 条评测查询（精确代码 3 条、语义改写 3 条、ACL 越权 2 条、库外拒答 2 条）
└── run.py               # CLI 入口（支持 --mock / --live / --top-k / --rrf-k）
```

检索与生成主链路：

```text
用户查询 + AccessContext(tenant_id, roles)
   ├─ Pre-Filter ACL（仅保留当前租户与角色可读的 Child Chunks）
   ├─ 并行打分：BM25Index (精确错误码/SKU) + TFIDFVectorIndex (语义概念代理)
   ├─ Reciprocal Rank Fusion: score(d) = sum(1 / (k + rank_i(d)))
   ├─ 证据充足性门禁（分数阈值 + 显式代码标识符核验）── 不足则直接拒答
   └─ Child -> Parent 上下文回溯 ──> LLM 生成 ──> verify_citations() ──> 输出或拦截
```

## 运行命令

```bash
# 1. 运行离线 Hybrid RAG 全量对比与 ACL 实验
python -m labs.lab03_hybrid_rag.run --mock

# 2. 调整 Top-K 与 RRF 平滑常数 k
python -m labs.lab03_hybrid_rag.run --mock --top-k 3 --rrf-k 20

# 3. 接入真实模型生成带 [chunk_id] 引用的答案
OPENAI_API_KEY="sk-..." python -m labs.lab03_hybrid_rag.run --live

# 4. 运行 Lab 03 单元测试
python -m unittest labs.tests.test_lab03 -v
```

## 实测运行输出（`--mock`）

以下为执行 `python -m labs.lab03_hybrid_rag.run --mock` 的真实输出：

```text
=== Lab 03: From-Scratch Hybrid RAG [MOCK] ===
Corpus: 8 documents | Eval Queries: 10 | Top-K: 2 | RRF k: 60

[1] Chunking Strategy Comparison
  Strategy             |  Chunks | Avg Chars
  ---------------------+---------+----------
  fixed                |      16 |     126.4
  recursive            |      14 |     137.4
  markdown_heading     |      16 |     119.6
  parent (context)     |      16 |     119.6
  child (retrieval)    |      18 |     113.4

[2] Retrieval & Grounding Evaluation (Top-K=2, Pre-Filter ACL)
  Mode     | Recall@K |     MRR |  nDCG@K | CiteValid | AbstainAcc | ACL Leaks
  ---------+----------+---------+---------+-----------+------------+----------
  bm25     |   100.0% |   1.000 |   1.000 |     83.3% |     100.0% |         0
  vector   |   100.0% |   1.000 |   1.000 |     83.3% |     100.0% |         0
  hybrid   |   100.0% |   1.000 |   1.000 |    100.0% |     100.0% |         0

[3] Pre-Filter vs Post-Filter Under Tight Multi-Tenant ACL
  Caller: tenant=tenant_a, roles=['support'], requested_top_k=2
  Pre-Filter  returned 2/2 -> ['DOC-A04#c2', 'DOC-A04#c1']
  Post-Filter returned 0/2 -> []

[4] Sample Grounded Answers & Abstention
  [GROUNDED] Q: ERR-4209 报错如何处理？
           A: 根据已授权资料：[星辰云网关错误码与故障排查手册 > 鉴权与限流错误] 错误码 ERR-4209 表示租户并发连接槽位已耗尽（默认单节点上限 256 路长连接）。处置步骤：先检查客户端连接池是否启用 keep-alive 复用，再在控制台申请扩容至 102 [DOC-A01#p1]
           citations=['DOC-A01#p1'] valid=True reason=grounded
  [ABSTAIN] Q: 查询 FIN-POOL-A88 准备金账户余额
           A: 未在当前授权知识库中检索到足够证据，无法回答该问题，请核实权限或转人工支持。
           citations=[] valid=True reason=requested_code_not_in_authorized_evidence(FIN-POOL-A88)
  [ABSTAIN] Q: 公司食堂每周三晚餐菜单是什么？
           A: 未在当前授权知识库中检索到足够证据，无法回答该问题，请核实权限或转人工支持。
           citations=[] valid=True reason=below_evidence_threshold
```

实验数据揭示了三个核心结论：

1. **单路检索存在互补盲区**：`bm25` 在口语化改写题 `Q06`（“买回去不喜欢想退钱，最晚几天撤单”）上词法分偏低，导致 `CiteValid` 停留在 `83.3%`；`vector` 在不透明错误码 `Q02`（`ERR-5104`）上漏检精准片段，同样停留在 `83.3%`；唯有 **Hybrid RRF** 同时覆盖精确编号与语义改写，取得 `100.0%` 端到端引用有效率。
2. **Post-Filter 会在强 ACL 下造成召回塌方**：当 `tenant_a` 的一线 `support` 查询 “SLA 故障赔付比例 定制 准备金” 且 `top_k=2` 时，全库 Top-2 被 `tenant_b`（`DOC-B01`）与财务机密文档（`DOC-A06`）占据，后过滤直接返回 `0/2` 空列表；而 Pre-Filter 先限定授权子集再打分，稳定召回 `2/2` 条授权片段（`DOC-A04#c2`, `DOC-A04#c1`）。
3. **跨租户与角色越权查询零泄露**：`Q07`（一线客服查询 `FIN-POOL-A88` 底价准备金）与 `Q08`（`tenant_a` 管理员查询 `Tenant B` 热线 `B-HOTLINE-7799`）均保持 `ACL Leaks = 0` 且触发精确拒答。

## 核心代码机制导读

### 1. 不破坏精确编号的中英文分词（`tokenize_lexical`）

常见分词陷阱是把 `ERR-5104` 按连字符拆成 `err` 与 `5104`，导致查询 `ERR-5104` 时误把含 `ERR-4209` 和 `ERR-5408` 的片段全部拉高。`tokenize_lexical()` 保留完整连字符代码（`err-5104`、`sku-gw-900x`）作为原子词项，并对中文连续片段提取字符二元组（Bigram），保证 BM25 精确命中。

### 2. RRF 融合公式与量纲无关性（`reciprocal_rank_fusion`）

BM25 分数无上界（可为 `1.5` 到 `25.0`），而余弦相似度落在 `[0, 1]`，直接线性加权对参数极度敏感。RRF 仅依赖各路排名 `rank`，天然消除量纲差异：

$$
\text{RRF}(d) = \sum_{r \in \{\text{BM25}, \text{Vector}\}} \frac{1}{k + \text{rank}_r(d)}
$$

### 3. 程序化引用核验与防替代回答（`verify_citations`）

`RAGPipeline` 不轻信模型自行吐出的 `[chunk_id]` 标签，而是用正则提取所有引用并逐项校验两个不变量：（1）编号必须存在于本次注入 `<evidence>` 的父块集合中（阻断编造引用）；（2）对应 Chunk 必须再次通过 `access.can_read(chunk)`（纵深防越权）。同时，当用户显式查询特定代码（如 `B-HOTLINE-7799`、`FIN-POOL-A88`）而授权证据中未出现该代码时，流水线直接拒答，避免用同租户其他文档张冠李戴。

### 4. 最小端到端检索与 ACL 隔离示例

```python
from labs.lab03_hybrid_rag import (
    AccessContext,
    HybridRetriever,
    RAGPipeline,
    load_corpus,
    parent_child_chunk,
)

parents, children = [], []
for doc in load_corpus():
    p_list, c_list = parent_child_chunk(doc)
    parents.extend(p_list)
    children.extend(c_list)

retriever = HybridRetriever(children, rrf_k=60)
pipeline = RAGPipeline(retriever, parent_map={p.chunk_id: p for p in parents})

# 同一问题在 support 与 finance 角色下严格呈现不同权限边界
support_ans = pipeline.answer("查询 FIN-POOL-A88 准备金账户", access=AccessContext("tenant_a", ("support",)))
finance_ans = pipeline.answer("查询 FIN-POOL-A88 准备金账户", access=AccessContext("tenant_a", ("finance",)))
assert support_ans.abstained is True
assert finance_ans.abstained is False and finance_ans.citation_check.valid is True
```

## 动手参数实验（3 组推荐练习）

1. **调整 RRF 平滑常数 `k`**：对比 `--rrf-k 5` 与 `--rrf-k 60`，观察小 `k` 如何放大头部 Rank 1 的权重、大 `k` 如何让两路靠前但非第一的候选片段更容易胜出。
2. **验证细粒度与粗粒度检索**：在 `run.py` 中将 `HybridRetriever(children)` 临时替换为 `HybridRetriever(fixed_all)`，观察固定长度切片把 `ERR-4209` 与 `ERR-5104` 切散后对检索排名与摘要完整性的影响。
3. **测试编造引用拦截**：参照 `test_lab03.py` 中的 `test_pipeline_rejects_hallucinated_citation_from_llm`，向 `RAGPipeline` 注入一个输出 `[DOC-FAKE#p9]` 的 Mock 客户端，验证 `ans.abstained == True` 且 `ans.citation_check.valid == False`。

## 升级到生产环境的对应组件

| Lab 03 标准库实现 | 生产环境推荐替代 | 升级解决的核心问题 |
| :--- | :--- | :--- |
| `BM25Index` 内存倒排 | Elasticsearch / OpenSearch / PostgreSQL `pg_search` | 千万级文档增量索引、分片扩容与中文分词词典热更新 |
| `TFIDFVectorIndex` 概念代理 | `bge-m3` / `text-embedding-3-large` + Qdrant / Milvus / `pgvector` | 真实跨语种稠密语义召回与 HNSW / DiskANN 亚毫秒 ANN 检索 |
| 仅用 RRF 融合排序 | RRF 初排 + Cross-Encoder Reranker（`bge-reranker-v2-m3` / Cohere Rerank） | 对 Top-20 候选做 query-doc 交叉注意力精排，显著提升 MRR 与 nDCG@3 |
| 内存 `AccessContext` 列表过滤 | 向量库 Payload Pre-Filter + 外部权限系统（OPA / SpiceDB） | 文档级权限变更实时生效，杜绝缓存或离线索引滞后泄露 |
| 离线 10 题 `eval_queries.json` | 生产抽样标注 + RAGAS（Faithfulness / Context Recall）回归流水线 | 持续监控知识库文档更新引发的隐性召回退化 |

## 验收自检清单

- 能够复现 `Pre-Filter` 返回 `2/2` 而 `Post-Filter` 返回 `0/2` 的案例，并解释多租户索引为何必须把 ACL 下推到召回前。
- 能够对照实测表格说明 BM25 在 `ERR-5104` 上胜出、语义检索在 `Q06` 口语改写上胜出，以及 RRF 如何在免调权重前提下实现互补。
- 能够用 `verify_citations()` 捕获编造的 `[DOC-FAKE#p9]` 与跨租户引用，保证回答要么完全可溯源、要么显式拒答。

