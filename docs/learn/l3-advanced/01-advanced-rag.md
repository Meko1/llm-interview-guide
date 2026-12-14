---
title: '01 进阶 RAG、富文档智能与 RAGAS 评估'
stage: L3 进阶
order: 1
difficulty: 进阶
readingTime: 24 分钟
prerequisites:
  - text: 'L2-03 RAG 核心链路与混合检索'
    link: /learn/l2-foundation/03-rag-fundamentals
  - text: 'L2-04 评测驱动开发（EDD）'
    link: /learn/l2-foundation/04-eval-driven-dev
lab:
  text: 'Lab 04 Agent 循环与 MCP Server'
  link: /labs/lab04-agent-mcp-loop
outcomes:
  - '定位 Naive RAG 在企业富文档与多租户场景下的 6 类失效根因'
  - '按延迟与成本预算组合检索前改写、索引增强、重排分组与 Agentic 迭代策略'
  - '设计支持 pre-filtering、迭代 HNSW 扫描与权限吊销传播的多租户索引治理方案'
  - '使用 RAGAS、RAGChecker、RGB 与 BRIGHT 将线上回答问题精准归因到检索或生成环节'
---

# 01 进阶 RAG、富文档智能与 RAGAS 评估

> **TL;DR**：企业级 **RAG** 的瓶颈通常不在生成模型智商，而在 **Chunk** 脱离上下文、多跳证据断裂、富文档表格图表失真以及多租户权限过滤破坏图索引连通性。生产优化应按「检索前路由改写 -> 索引侧语义补全 -> 检索后重排分组 -> 有界 Agentic 迭代」的顺序逐层加码，并用 **RAGAS** 与 **RAGChecker** 在 **Golden Dataset** 上做 claim 级归因后再上线。

![Hybrid RAG 检索与重排流水线](/diagrams/hybrid-rag-pipeline.svg)

L2 阶段建立的 **Hybrid Retrieval**（BM25 + 向量 + RRF）解决了基础语义与字面召回问题。进入 L3 阶段后，系统面对的是带跨页合并表格、PDF 架构图、频繁修订合同与严格租户隔离的真实知识库，必须将单次检索升级为可治理、可诊断的文档智能流水线。

## 1. 为什么 Naive RAG 在企业文档中会触及天花板

固定长度切分加单路 Top-K 向量检索在 Demo 阶段表现良好，但在真实语料上会暴露 6 类结构性失效。以下速览表将现象直接映射到根因与首选解法：

| 失效维度 | 典型线上现象 | 底层根因 | 优先治理手段 |
| :--- | :--- | :--- | :--- |
| 词汇错配 | 报错码 `ERR_4092` 或 SKU 型号召回失败 | 稠密 Embedding 对低频精确标识符平滑压缩 | Hybrid Retrieval + 词典分词 + 精确过滤 |
| 表格碎片化 | 财报数字错行、表头与数值分离 | 固定字符切分切断 Markdown/PDF 表格行列关系 | 版面感知解析 + Parent-Child + 表格摘要索引 |
| 多跳问题 | 「A 项目负责人去年主导的另一项目预算」答不全 | 单次查询只能命中第一跳实体，缺少桥接词 | Query 分解 + Agentic RAG 或局部 GraphRAG |
| 视觉 PDF 图表 | 流程图、折线图、扫描件信息完全缺失 | 纯 OCR/文本抽取丢失空间拓扑与图例映射 | VLM 结构化转写或 ColPali 页面图像检索 |
| 多租户 ACL | 召回结果越权泄漏，或 Post-filter 后 Top-K 为空 | 向量索引未感知权限标签，高选择性过滤截断结果 | Pre-filtering + 迭代 HNSW 扫描 + 吊销传播 |
| 增量更新陈旧 | 已废止政策与新版制度并存，模型引用旧条款 | 仅追加写入未做文档版本 tombstone 与失效清理 | `doc_id` 幂等覆盖 + 版本元数据 + 时间加权 |

工程铁律是先查召回再调 Prompt。如果目标证据根本不在注入 **Context Window** 的候选集里，再精细的 **Prompt Contract** 也无法凭空提高 **Grounding**。

## 2. 检索前优化（Pre-retrieval）

检索前优化的目标是在不改动底层索引的前提下，把用户的口语化、多轮省略或复合意图改写为对检索器友好的查询集合，同时拦住根本不需要走 RAG 的请求。

### 2.1 四种查询变换技术对比

| 技术 | 核心做法 | 适用场景 | 额外延迟 | 主要风险 |
| :--- | :--- | :--- | ---: | :--- |
| Query Rewriting | 结合对话历史消解代词与省略，补全主体 | 多轮客服、连续追问 | 150-400 ms | 误绑定上一轮实体 |
| Multi-Query Expansion | 生成 3-5 个同义/多视角子查询并行召回后融合 | 术语表达多样、口语问法 | 200-500 ms | 召回扇出增大、引入噪声 |
| Step-back Prompting | 先将具体问题抽象为上位概念或规则再联合检索 | 涉及通用原则、公式、制度例外 | 250-500 ms | 过度抽象导致丢失精确约束 |
| HyDE（假设文档嵌入） | 先让 LLM 生成一段假设答案，再用其向量检索 | 问题极短且与文档风格差距大 | 400-900 ms | 幻觉专有名词反伤召回 |

**HyDE 的反伤边界**：在内部私有 API、合规条款编号、罕见药物剂量等模型预训练未覆盖的领域，HyDE 极易编造看似专业但错误的术语（例如虚构配置项名称）。若将该假设文本送入 BM25 或向量检索，会把召回中心拉偏到无关文档。实践中仅将 HyDE 向量作为多路召回的一路辅助信号，且绝不用 HyDE 文本覆盖原始 BM25 查询。

### 2.2 意图路由（RAG vs SQL vs 直答）

并非所有问题都适合文档检索。聚合统计（「上月华东区退货率最高的 5 个品类」）走 RAG 会严重失真，应路由到受控 SQL/BI 工具；闲聊与通用改写应直接生成；混合问题则拆分为并行的 SQL 查询与政策检索。

```python
from dataclasses import dataclass
from typing import Literal

RouteType = Literal["direct", "rag", "sql", "hybrid"]

@dataclass(frozen=True)
class QueryPlan:
    route: RouteType
    rewritten_query: str
    use_hyde: bool
    sub_queries: tuple[str, ...]

def guard_hyde(query: str, domain_is_private: bool) -> bool:
    """含精确编号或高度私有术语时禁用 HyDE，避免幻觉拉偏向量空间。"""
    has_code_token = any(ch.isdigit() for ch in query) and ("_" in query or "-" in query)
    if domain_is_private or has_code_token:
        return False
    return len(query.split()) <= 12
```

## 3. 索引增强（Indexing Enrichment）

当查询改写仍无法召回正确段落时，根因通常在于「用于检索的表示」与「用于生成的上下文」耦合过紧。索引增强的核心思想是解耦二者，并在离线阶段为每个 **Chunk** 注入足够的结构与背景信号。

### 3.1 Parent-Child、Summary Indexing 与 Contextual Retrieval

- **Parent-Child Retrieval（父子分块）**：用 200-300 **Token** 的子块建立高信噪比向量索引，命中后回填对应的 800-1500 **Token** 父块（甚至整节标题范围）给模型生成，兼顾检索精度与上下文完整度。
- **Summary Indexing（摘要索引）**：为长表格、合同附件或长篇 PDF 生成结构化摘要（含关键实体、时间范围、指标口径）并向量化；命中摘要后根据 `doc_id` 取回原始表格或原文段落，避免数字被摘要丢失。
- **Anthropic Contextual Retrieval**：切分后、执行 Embedding 与 BM25 建索引前，调用轻量模型读取整篇文档与单个 Chunk，为该 Chunk 前置一段 50-100 **Token** 的定位说明（例如「本段摘自 2026 年 Q1 ACME 财报风险章节，讨论汇率波动对欧洲区毛利率的影响」）。由于同一文档的所有 Chunk 共享文档正文作为前缀，配合服务端 **Prefix Cache** 可将离线索引 Token 成本显著压低。

```python
import hashlib
from dataclasses import dataclass

@dataclass(frozen=True)
class EnrichedChunk:
    chunk_id: str
    doc_id: str
    content_hash: str
    context_prefix: str
    raw_text: str

    @property
    def indexed_text(self) -> str:
        """同时送入 Dense Embedding 与 BM25 倒排索引的完整文本。"""
        return f"{self.context_prefix}\n\n{self.raw_text}".strip()

def build_contextual_messages(full_doc: str, chunk_text: str) -> list[dict[str, str]]:
    """固定文档正文在前以命中 Prefix Cache，仅在末尾替换当前 Chunk。"""
    return [
        {
            "role": "system",
            "content": (
                "你是文档索引构建器。请用 2 句话（不超过 80 字）概括片段在整篇文档中的"
                "章节位置、主体对象、生效时间与关键背景，不要重复抄录原文。"
            ),
        },
        {"role": "user", "content": f"<document>\n{full_doc}\n</document>"},
        {"role": "user", "content": f"<chunk>\n{chunk_text}\n</chunk>\n请输出定位前缀："},
    ]

def needs_reindex(old_hash: str | None, new_text: str) -> tuple[bool, str]:
    digest = hashlib.sha256(new_text.encode("utf-8")).hexdigest()[:16]
    return (old_hash != digest, digest)
```

| 索引策略 | 离线构建开销 | 索引存储增量 | 检索召回提升重点 | 维护复杂度 |
| :--- | ---: | ---: | :--- | :--- |
| 仅固定切分（基线） | 1.0x | 1.0x | 基线 | 低 |
| Parent-Child 父子块 | 1.1x | 1.3x | 兼顾短查询精度与长段落完整度 | 低 |
| Summary Indexing | 1.8x | 1.2x | 长表格、附件与跨页章节 | 中 |
| Contextual Retrieval（含缓存） | 2.2x-3.0x | 1.2x | 代词指代、缩写、跨节依赖 Chunk | 中 |
| Contextual + Late Interaction | 3.5x+ | 4.0x-8.0x | 细粒度专有名词、多约束条款 | 高 |

### 3.2 Late Interaction 与 ColBERT MaxSim 直观机制

单向量 Bi-Encoder 将整段文本压缩为单一向量，细粒度词项交互全部丢失；Cross-Encoder 交互充分，但无法预计算文档向量，只能用于 Top-K 精排。**ColBERT** 采取折中的 Late Interaction（延迟交互）：离线预存文档每个 Token 的低维归一化向量，在线计算查询每个 Token 与文档中所有 Token 的最大内积之和（MaxSim）：

$$\text{Score}(q, d) = \sum_{i=1}^{|q|} \max_{j=1}^{|d|} \langle \mathbf{q}_i, \mathbf{d}_j \rangle$$

直观理解：查询中的每个关键概念（例如「2026」「社保」「补缴上限」）都独立去文档里找最匹配的局部词元打分，既保留了近似 Cross-Encoder 的词级对齐能力，又能借助预计算向量索引扩展到大规模语料。代价是存储空间显著高于单向量（需配合量化压缩）。

### 3.3 Multimodal RAG：ColPali 与 VLM 解析对比

处理含复杂图表、扫描印章、双栏排版的 PDF 时，业界形成两条主流路线：

| 维度 | VLM 解析流水线（Layout + VLM -> Markdown） | ColPali（页面图像 Patch + MaxSim） |
| :--- | :--- | :--- |
| 索引对象 | 解析后的文本、HTML 表格与图表描述 | 整页 PDF 渲染图切分后的视觉 Patch 多向量 |
| 离线构建成本 | 较高（需版面检测、表格识别、图表描述） | 中等（单次视觉语言编码器前向推理） |
| 文本精确匹配 | 强（可直接叠加 BM25 词法索引） | 弱（纯视觉检索对长串代码/ID 不如 BM25） |
| 复杂排版与图表保真 | 依赖解析器质量，跨页表格易错位 | 高（端到端保留空间布局、颜色、箭头与图例） |
| 推理期 Token 消耗 | 较低（仅注入命中的文本与表格片段） | 较高（需把命中的整页图像送入多模态 LLM） |

生产中对财务报告、工程图纸常采用混合策略：文字主体走 VLM 解析 + Hybrid Retrieval，高密度图表页保留页面截图并挂接 ColPali 或视觉描述索引，回答时把原图页一并交由多模态模型核验。

### 3.4 GraphRAG：适用场景与反模式

Microsoft GraphRAG 在离线阶段从文档抽取实体与关系图谱，通过 Leiden 等社区发现算法构建层级社区，并为每个社区预生成摘要：

- **Global Search（全局搜索）**：面向语料级归纳问题（如「过去一年 500 份客户投诉中最核心的三大系统性缺陷是什么」），采用 Map-Reduce 扫描社区摘要再汇总。
- **Local Search（局部搜索）**：从查询实体出发沿图谱展开 1-2 跳邻居，将关联实体、关系与原始 Chunk 拼装成上下文。

**何时不该上 GraphRAG**：以下情况 GraphRAG 往往得不偿失，应优先用 Contextual Hybrid RAG + Rerank 或 SQL：

| 场景特征 | 为何不推荐 GraphRAG | 推荐替代方案 |
| :--- | :--- | :--- |
| 单跳事实问答占 90% 以上 | 实体抽取与社区摘要构建消耗大量 LLM Token，精度未必优于 Hybrid + Rerank | Contextual Retrieval + RRF + Rerank |
| 文档分钟级频繁变更 | 局部增删可能触发社区结构重算与摘要刷新，维护复杂度陡增 | 增量文档索引 + 元数据版本过滤 |
| 数据本身已高度结构化 | 关系已在 ERP/CRM 数据库中显式建表，抽取成图徒增噪声 | 受控 Text-to-SQL / 预定义参数化 API |
| 延迟预算严格低于 1.5 s | Global Map-Reduce 需多次 LLM 并发汇总，延迟与成本不可控 | 离线定时报表 + 摘要索引 |

## 4. 检索后优化（Post-retrieval）

粗排通常召回 Top-50 到 Top-100 候选，直接全部塞入 Prompt 会迅速触发 **Context Rot** 并推高 TTFT。检索后阶段通过精排、重排序、分组与压缩，把最干净的 Top-5 到 Top-12 证据送给生成模型。

### 4.1 Cross-encoder Reranking：`global-phase` 延迟与 `nDCG@10` 权衡

在分布式检索架构中，各分片先独立完成 BM25 与向量粗排，汇总到协调节点进入 `global-phase` 精排。Cross-encoder 将 `(query, chunk)` 拼接做全注意力打分，对 `nDCG@10` 提升显著，但延迟随候选数量线性增长：

| 精排候选规模 | 典型增加延迟（GPU 批处理） | 相对 `nDCG@10` 收益 | 适用 SLA 档位 |
| ---: | ---: | :--- | :--- |
| 0（仅 RRF） | 0 ms | 基线 | 极低延迟自动补全 |
| Top-20 | 35-80 ms | 高（捕获大部分增益） | 交互式客服 / 实时搜索 |
| Top-50 | 80-180 ms | 最高性价比区间 | 通用企业知识库（默认推荐） |
| Top-100+ | 180-400 ms | 边际递减明显 | 离线研报 / 高风险合规检索 |

### 4.2 LongContextReorder、文档分组去重与上下文压缩

- **LongContextReorder**：研究表明长上下文模型存在 U 型注意力偏好（对首尾信息最敏感，中间容易遗漏，即 Lost in the Middle）。将 Rerank 得分最高的 Chunk 交替放置在证据列表的开头与结尾，得分次之的放在中间，可在零额外 LLM 成本下改善关键事实利用率。
- **文档分组（`limit` + `group_size`）**：当单篇 80 页手册与查询高度相关时，Top-10 可能全部来自同一文档，挤掉补充性的变更公告或 FAQ。通过按 `doc_id` 分组并限制每篇文档最多入选 `group_size`（如 2-3 条），可在总配额 `limit` 内保证证据多样性。
- **Contextual Compression（上下文压缩）**：在注入前用轻量分类器或句子级相似度剔除 Chunk 中与问题无关的寒暄、页眉页脚与旁支条款，压缩 30%-50% 的冗余 Token，同时保留原始引用 ID。

```python
from collections import defaultdict
from typing import Any

def diversify_and_reorder(
    ranked_chunks: list[dict[str, Any]],
    limit: int = 8,
    group_size: int = 2,
) -> list[dict[str, Any]]:
    """按 doc_id 限流防止单文档霸榜，并执行首尾高权重重排。"""
    per_doc: dict[str, int] = defaultdict(int)
    selected: list[dict[str, Any]] = []
    for item in ranked_chunks:
        doc_id = item["doc_id"]
        if per_doc[doc_id] >= group_size:
            continue
        per_doc[doc_id] += 1
        selected.append(item)
        if len(selected) >= limit:
            break

    front = selected[0::2]
    back = list(reversed(selected[1::2]))
    return front + back
```

## 5. Agentic RAG：有界迭代检索

静态流水线无法应对「先查出报错模块，再去查该模块对应版本的变更说明」这类依赖中间结果的查询。**Agentic RAG** 把检索器封装为工具，在有界循环中执行「检索 -> 充分性判断 -> 改写/换库再查 -> 停止」。

```text
[User Query]
     |
     v
[Query Planner] --> (Hop 1: Hybrid Search / SQL / Graph)
     |                               |
     |                               v
     |                     [Evidence Deduplicator]
     |                               |
     |                               v
     |                     [Sufficiency Checker]
     |                       /       |        \
     |               足够支撑        缺口明确    超预算/重复查询
     |                  v            v              v
     |          [Grounded Answer] [Refine Query] [Abstain / Partial]
     |                               |
     +-------------------------------+  (hop < max_hops)
```

生产级 Agentic RAG 必须硬编码 4 项停止守卫，防止陷入高成本空转：
1. **跳数上限（`max_hops`）**：通常设为 3-4 跳，超过即汇总现有证据或拒答。
2. **证据增益阈值**：若连续两跳未新增去重后的高分 Chunk，提前终止。
3. **Token 与延迟预算**：设定总上下文 Token 上限（如 16k）与端到端 wall-clock 超时。
4. **重复查询检测**：对规范化后的查询做集合判重，禁止反复执行等价检索。

## 6. 多租户索引治理（Multi-tenant Index Governance）

在 B2B SaaS 或集团内部知识库中，权限泄漏属于 P0 安全事故。RAG 权限控制绝不能依赖 Prompt 里的「请不要透露用户无权查看的内容」，必须在检索层强制执行。

### 6.1 Pre-filtering 与迭代 HNSW 扫描

- **Post-filtering 的陷阱**：先全局找 Top-50 向量再按 `tenant_id` 与 `acl_groups` 过滤。如果目标租户仅占总语料的 0.5%，过滤后往往只剩 0 条结果。
- **Pre-filtering 的图断裂问题**：在 HNSW 图遍历前先过滤节点，当过滤选择性极高（如仅 1% 文档可见）时，邻接边被大量屏蔽，搜索极易困在局部孤岛，召回率骤降。
- **迭代式扫描与 ACORN**：`pgvector` v0.8 引入 `hnsw.iterative_scan`（支持 `strict_order` 与 `relaxed_order`），当首轮遍历凑不够 `LIMIT` 条满足 `WHERE` 条件的记录时，自动扩大探索范围直至达标或触达 `hnsw.max_scan_tuples`；Qdrant 等专用引擎通过过滤感知图索引（如 ACORN 思路与 payload 反向链接）在遍历阶段跨越不可见节点，保证高选择性过滤下的召回与延迟稳定。

```sql
-- pgvector v0.8 多租户迭代 HNSW 扫描示例
BEGIN;
SET LOCAL hnsw.ef_search = 80;
SET LOCAL hnsw.iterative_scan = relaxed_order;
SET LOCAL hnsw.max_scan_tuples = 20000;

SELECT chunk_id, doc_id, content
FROM kb_chunks
WHERE tenant_id = $1
  AND is_deleted = false
  AND acl_tags && $2::text[]
ORDER BY embedding <=> $3::vector
LIMIT 20;
COMMIT;
```

### 6.2 增量同步、权限吊销传播与一致性模式

企业文档权限变更（如员工离职、项目组收权）必须可追踪传播延迟：
- **增量同步**：基于 `source_version` / `content_hash` 做幂等 upsert，先写新版本 Chunk 再将旧版本标记 tombstone，避免删除与重建窗口期内出现搜索空洞。
- **权限解耦与吊销**：频繁变动的角色关系不宜写死在每个 Chunk 的静态文本里。推荐「粗粒度 `tenant_id` 物理/逻辑分区 + 索引内 `acl_group_ids` 过滤 + 返回前实时 ACL 二次校验（针对高敏库）」。
- **一致性模式选型**：

| 一致性模式 | 读取可见性保证 | 典型写入到可查延迟 | 适用业务 |
| :--- | :--- | ---: | :--- |
| `Strong` | 权限吊销与文档修改立即可见，读前校验主库版本号 | 0 ms（逻辑同步） | 金融风控、法务高敏、离职收权 |
| `Bounded` | 保证落后不超过 SLA 窗口（如 `<= 5 s` 或 `<= 60 s`） | 5-60 s | 协同文档、工单知识库（最常见） |
| `Eventual` | 异步批量刷新，无严格时间上界 | 5-30 min | 公开帮助中心、静态产品手册 |

## 7. 深度评估体系：从 RAGAS 到 claim 级归因

调优 RAG 不能靠主观抽看两条回答。参考 **EDD** 原则，构建覆盖单跳、多跳、表格、冲突与拒答样本的 **Golden Dataset**，按三层指标做量化诊断。

### 7.1 RAGAS 四大核心指标与排障矩阵

| 指标 | 衡量对象 | 核心公式 / 语义直觉 | 偏低时的首要排查方向 |
| :--- | :--- | :--- | :--- |
| `Context Precision` | 检索质量 | 真正相关的 Chunk 是否排在 Top-K 前列 | 精排模型、BM25 权重、RRF 参数、噪声分块 |
| `Context Recall` | 检索质量 | 参考答案所需事实有多少被 Top-K 召回 | 切分粒度、Contextual 前缀、Query 改写、HNSW 过滤 |
| `Faithfulness` | 生成忠实度 | 回答中能被检索证据直接支撑的陈述占比 | Prompt 约束、模型幻觉、温度过高、证据冲突 |
| `Answer Relevancy` | 生成相关性 | 回答是否直接完整回应了用户原问题 | 问题理解偏差、过度拒答、多跳子问题遗漏 |

> **工程提醒**：当 `Context Recall < 0.70` 且 `Faithfulness > 0.90` 时，说明模型很老实，但检索漏了证据；当 `Context Recall > 0.90` 且 `Faithfulness < 0.75` 时，说明证据已送达却发生 **Hallucination** 或 **Context Rot**，应优先压缩上下文、应用 `LongContextReorder` 并收紧 **Prompt Contract**。

### 7.2 进阶诊断基准：RAGChecker、RGB 与 BRIGHT

- **RAGChecker**：超越句子/整段粗打分，先将回答与标准答案拆解为原子事实（claims），再分别计算检索器的 `claim_recall` 与生成器的 `context_utilization`（已召回事实中被正确写入回答的比例）、噪声敏感度与自身知识幻觉率，直接区分「没查到」「查到了没用上」「自己瞎编」。
- **RGB（Retrieval-Augmented Generation Benchmark）**：专门评测 4 项生产鲁棒性 — 噪声鲁棒性（Noise Robustness）、负样本拒答（Negative Rejection，证据不足时能否诚实弃权）、信息整合（Information Integration）与反事实鲁棒性（Counterfactual Robustness，当文档出现明显错误或新旧版本覆盖预训练常识时模型如何表现）。
- **BRIGHT**：针对「推理密集型检索」的基准测试。在编程排障、定理证明、法律适用等任务中，问题与正确文档往往缺乏表面词汇与语义重叠，需要模型先推理出背后的原理或排查路径再检索，适合检验 Step-back 与 Agentic RAG 的真实收益。

### 7.3 生产级端到端延迟预算与 Evaluation Gate 基线

在交互式知识库场景（目标 TTFT `<= 1.2 s`），各环节必须分配显式延迟预算，并在 CI 中用分片指标把关，避免只看全局平均分掩盖长尾短板：

| 流水线阶段 | 目标 P50 | 目标 P95 | 超时降级策略 |
| :--- | ---: | ---: | :--- |
| 意图路由 + Query 改写 | 120 ms | 260 ms | 超时退回原始 Query 直走 Hybrid |
| 多租户 Pre-filter Hybrid 粗排（Top-50） | 45 ms | 110 ms | 限制 `max_scan_tuples`，必要时降 `ef_search` |
| Cross-encoder Rerank（`global-phase`） | 65 ms | 150 ms | 熔断退回 RRF 融合排序 |
| 分组去重 + `LongContextReorder` + 拼装 | 8 ms | 20 ms | 本地纯内存计算 |
| 生成模型首字返回（TTFT） | 380 ms | 650 ms | 降级至低延迟备选模型 |
| **合计（首字可见）** | **618 ms** | **1,190 ms** | — |

| 样本分片 | 最低占比 | 核心门禁指标 | 建议上线阈值 |
| :--- | ---: | :--- | ---: |
| 单跳事实问答 | 35% | `Context Recall@8` / `Faithfulness` | `>= 0.90` / `>= 0.92` |
| 多跳关联与跨节综合 | 20% | `RAGChecker claim_recall` | `>= 0.80` |
| 表格与图表富文档 | 20% | 关键数值精确匹配率 | `>= 0.88` |
| 版本冲突与时效更新 | 10% | 新版条款命中率（旧版泄漏率） | `>= 0.95`（`<= 0.02`） |
| 无答案 / 越权拒答（负样本） | 15% | 正确拒答率 / 越权召回率 | `>= 0.90` / `0.00` |

### 7.4 三类常见调优误区

- **误区一：一上来把 Top-K 从 5 调到 30**。虽然 `Context Recall` 表面涨了几个点，但 `Context Precision` 断崖下跌，噪声诱发 **Context Rot**，最终 `Faithfulness` 与 TTFT 双双恶化。
- **误区二：离线评测直接用同一批文档生成的简单问答凑数**。合成问答往往直接复用原文措辞，BM25 就能轻松拿高分，掩盖了真实用户的口语省略、错别字与多跳推理短板。
- **误区三：把旧版文档和 ACL 变更留到每周全量重建**。在政策修订、价格调整或员工离职场景下，7 天陈旧窗口会直接导致合规与安全事故；增量 upsert + tombstone 必须从首版架构落位。

## 8. 延伸阅读（Reference Vault）

- [高级 RAG 技术全景](/rag/rag-advanced)
- [RAG 生产环境架构与落地](/rag/rag-production)
- [GraphRAG 原理与工程权衡](/rag/graphrag)
- [Agentic RAG 设计模式](/rag/agentic-rag)
- [多模态 RAG 与文档解析](/rag/multimodal-rag)
- [RAG 评估指标与体系](/rag/rag-evaluation)
- [多租户 RAG 索引治理实战手册](/interview/multi-tenant-rag-index-governance-playbook)
- [多模态 RAG 与富文档智能实战手册](/interview/multimodal-rag-document-intelligence-playbook)

## 9. 高频面试追问

1. **为什么接入 HyDE 后，在内部技术文档库上的 MRR@10 反而下降了？**
   回答要点：HyDE 依赖模型内部参数知识生成假设文档。对于私有代码库、内部报错码或专有流程名称，模型会生成似是而非的虚构术语，污染向量与词法查询。修复方式是对含精确编号或私有域查询关闭 HyDE，或仅将其作为多路 RRF 中的低权重辅助路，并保留原始 BM25。

2. **Anthropic Contextual Retrieval 的离线建索引成本很高，工程上怎么压降？**
   回答要点：同一篇文档切出的 N 个 Chunk 共享完整的文档正文前缀。将整篇文档与固定指令放在 system/user 消息最前面，连续批量生成各 Chunk 的定位摘要，利用服务端 **Prefix Cache** 复用文档前缀的 **KV Cache**；同时对变更文档按 `content_hash` 做增量重算，而非全库重建。

3. **同样是复杂 PDF 财报，什么时候选 VLM 转 Markdown，什么时候选 ColPali？**
   回答要点：若业务高度依赖精确字段抽取、数值计算、BM25 关键词检索和低推理期 Token 成本，优先 VLM 版面解析转 Markdown/HTML；若文档充斥密集图表、扫描件、双栏注释且解析器频繁错行，可用 ColPali 直接对页面图像 patch 做 MaxSim 检索，或采用「文本走解析 + 图表页走 ColPali」的双轨索引。

4. **多租户场景下，使用 `pgvector` HNSW 做 `WHERE tenant_id = ?` 时为什么会出现返回条数不足或召回暴跌？**
   回答要点：普通 HNSW 在高选择性 pre-filter 下会因大量邻居节点不可见而陷入局部连通分量，而 post-filter 会在截断 Top-K 后过滤掉绝大部分结果。应启用 `pgvector` v0.8 的 `hnsw.iterative_scan`（配合 `max_scan_tuples` 控尾延迟），对头部大租户按 `tenant_id` 做表分区或独立索引，并在高敏读取时叠加实时 ACL 校验。

5. **线上用户反馈「知识库回答不准」，如何用 RAGAS 和 RAGChecker 在 10 分钟内定界根因？**
   回答要点：先抽取失败 trace 在标准集上拆解原子 claim。若 `Context Recall` / `claim_recall` 低，问题在检索前改写、切分或过滤；若 `Context Recall` 高但 `Context Precision` 低，问题在精排与噪声过多；若二者都高但 `context_utilization` 低，重点查 `LongContextReorder` 与上下文压缩；若 `Faithfulness` 低，则是生成侧越界推断或证据版本冲突。
