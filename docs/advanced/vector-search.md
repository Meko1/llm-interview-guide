---
title: "向量检索与 ANN 算法深入：HNSW、IVF-PQ、DiskANN、过滤检索与量化"
stageId: l4-mastery
trackRole: deep-dive
order: 252
difficulty: 进阶
readingTime: 26 分钟
updated: "2026-12"
prerequisites:
  - text: Embedding 与向量数据库
    link: /rag/embedding-vectordb
  - text: 分块与混合检索
    link: /rag/chunking-retrieval
  - text: L3-01 进阶 RAG 与混合检索
    link: /learn/l3-advanced/01-advanced-rag
outcomes:
  - 能够证明单位归一化下余弦相似度、点积与欧氏距离的严格排序等价性
  - 能够深入拆解 HNSW、IVF-Flat、IVF-PQ 与 DiskANN（Vamana）的索引结构、复杂度与核心调参旋钮
  - 能够精确核算百万到十亿级向量在 FP32 / SQ8 / PQ / Binary Quantization (BQ) + Rescoring 下的内存账本
  - 能够解决企业级 Filtered ANN（Pre/Post/Inline-ACORN 过滤）、软删除墓碑退化与混合稀疏-稠密检索难题
---

# 向量检索与 ANN 算法深入

::: tip 对应主线章节
从 RAG 端到端系统设计视角学习混合检索（BM25 + Dense + RRF）与重排，请见 **[L2-03 RAG 基础架构](/learn/l2-foundation/03-rag-fundamentals)** 与 **[L3-01 进阶 RAG 与混合检索](/learn/l3-advanced/01-advanced-rag)**。
:::

> **定位与姊妹页分工**：本页聚焦 **近似最近邻（ANN）底层算法原理、相似度数学等价性、量化内存核算与 Filtered ANN 过滤机制**。向量数据库产品选型（Qdrant / Milvus / pgvector / Elasticsearch）与业务接入见姊妹页 [Embedding 与向量数据库](/rag/embedding-vectordb)；Embedding 对比学习微调见 [Embedding 模型训练](/rag/embedding-training)。

## 一、2025-2026 现状校准：内存墙倒逼“量化 + 磁盘图 + 重排”成为标配

精确暴力检索（Flat Scan）复杂度为 $O(N \cdot d)$：1 亿条 `1024` 维 FP32 向量仅原始存储就高达 **`~381 GiB` RAM**，单次暴力扫描耗时秒级，无法支撑在线高并发。

2025–2026 年大规模向量检索形成了三大成熟工程范式：
1. **Binary / Scalar Quantization + Over-fetch Rescoring（极致降本）**：用 **1-bit 二值量化（BQ，压缩 32×，CPU SIMD Hamming `popcnt` 极快）** 或 **INT8 标量量化（SQ8，压缩 4×）** 常驻内存做粗召回（例如多拉 `oversample = 3×–5×` 候选），再从 **SSD/NVMe 读取原始 FP16/FP32 向量做精确重打分（Rescoring）**，内存账单直降 **75%–95%** 且 Recall@10 仍维持 **95%–99%**。
2. **DiskANN（Vamana SSD 图索引）普及**：当数据迈向数亿–数十亿级，全内存 HNSW 账单高不可攀；DiskANN 将完整图与全精度向量放 NVMe SSD，内存仅存轻量 PQ/BQ 压缩码，以 **极少随机 SSD 跳数（~5–15ms）** 拿下高召回。
3. **Matryoshka（MRL）动态降维 + 原生 Filtered ANN**：搭配 MRL Embedding（如 `3072 -> 1024/512`）与 **ACORN / Inline 过滤图遍历**，彻底解决多租户 ACL 权限过滤下 HNSW “搜不到结果”的经典故障。

## 二、相似度度量与单位归一化等价性

| 度量方式 | 数学公式 | 排序方向 | 适用前提 |
| --- | --- | --- | --- |
| **余弦相似度 (Cosine)** | $\frac{a^{\top} b}{\|a\|_2 \|b\|_2}$ | 越大越相似 | 只看语义方向，屏蔽向量长度差异（文本最常用） |
| **内积 / 点积 (IP)** | $a^{\top} b = \sum_{i=1}^d a_i b_i$ | 越大越相似 | 模长含热度/置信度信息（推荐 MIPS）或**已归一化时最快** |
| **欧氏距离平方 ($L_2^2$)** | $\|a - b\|_2^2 = \|a\|_2^2 + \|b\|_2^2 - 2 a^{\top} b$ | **越小越相似** | 图像/空间聚类、坐标绝对距离 |

**单位归一化等价证明**：当入库与查询向量均预先做 L2 归一化（$\|a\|_2 = \|b\|_2 = 1$）时：

$$\|a - b\|_2^2 = 1 + 1 - 2 a^{\top} b = 2\big(1 - \cos(a, b)\big)$$

因此 **三者产生的 Top-K 排序完全一致**。工程上入库时预归一化、检索直接用 **Inner Product（省去每次开方与除法）** 是最快实践。

## 三、四大核心 ANN 索引与压缩算法拆解

### 3.1 HNSW（Hierarchical Navigable Small World）

受 **跳表（Skip List）+ 导航小世界图** 启发的多层图索引：每个节点以指数衰减概率 $P(l) \propto e^{-l/m_L}$ 分配最高层数。
- **上层**：节点极稀疏、连边跨度极长 -> 从入口点贪心大步“空降”到目标邻域（`ef=1`）；
- **底层（Layer 0）**：包含全部 $N$ 个节点与稠密短边 -> 维护大小为 `efSearch` 的动态候选优先队列做精细 Beam Search，返回 Top-K。

**三大核心旋钮**：
- **`M`（每节点最大出度，常 `16–48`；Layer 0 为 `2M`）**：越大图连通性越好、高维召回越高，但**内存与构建时间线性上升**。
- **`efConstruction`（建图搜索队列宽，常 `100–400`）**：越大图质量越高，**只拖慢离线构建，不增加内存与查询负担**。
- **`efSearch`（查询搜索队列宽，常 `64–256`，须 $\ge K$）**：在线“延迟 vs 召回”动态旋钮，可按请求级别调节。

### 3.2 IVF（Inverted File）与 PQ / SQ8 / BQ / RaBitQ

- **IVF（倒排聚类索引）**：离线用 k-means 将向量划入 `nlist` 个质心桶（经验 `nlist ≈ 4 * sqrt(N)`）；查询先找最近的 `nprobe` 个桶再扫描桶内向量。短板是**桶边界效应**（查询恰好落在两簇交界处时需增大 `nprobe`）。
- **PQ（Product Quantization，乘积量化）**：将 $d$ 维向量切成 $m$ 段子向量（每段 $d/m$ 维），每段独立聚类成 `256` 个码字（仅占 **1 Byte** `uint8` ID）。查询时用 **ADC（非对称距离计算）** 预算出 `m × 256` 距离查找表，之后每条库向量只需 **$m$ 次查表加法**。
- **RaBitQ（SIGMOD 2024）**：随机正交旋转 + 带理论无偏误差界的量化编码，在同等极低比特（1–4 bit）下精度与稳定性显著优于传统 PQ / 朴素 BQ，已被多款 2025–2026 引擎采纳。

### 3.3 DiskANN（Vamana 单层图 + NVMe SSD）

HNSW 上下多层随机指针跳跃若直接放磁盘，会产生数十次随机 SSD I/O（延迟爆炸）。**DiskANN** 改用 **单层高连通 Vamana 图**（结合长程捷径边与鲁棒裁剪），将每个节点的“全精度向量 + 邻居 ID 列表”紧邻打包进同一个 **4KB SSD 页**，内存仅驻留极小 PQ/BQ 码用于 beam 排序预判，单次 10 亿级检索可压到 **< 10 ms、仅需数分之一内存**。

| 索引方案 | 查询复杂度 | Recall@10 | 内存占用 (相对原始 FP32) | 增量插入 / 删除 | 最佳数据规模与场景 |
| --- | --- | ---: | ---: | --- | --- |
| **Flat（暴力精确）** | $O(N d)$ | **100%** | 1.0× | 极易 | `< 10 万` 条、或作为离线 Recall 基准真值 |
| **HNSW (FP32)** | $O(\log N)$ | **95%–99%** | **~1.2×–1.6×**（含图边） | 插易 / 删标记退化 | `10 万 – 5,000 万`、低延迟高并发在线 |
| **HNSW + SQ8 / BQ + Rescore** | $O(\log N)$ | **94%–98%** | **~0.15×–0.40×** | 同上 | **2026 最具性价比的中大规模默认选型** |
| **IVF-PQ** | $O(N \cdot \frac{\text{nprobe}}{\text{nlist}})$ | 80%–93% | **~0.05×–0.15×** | 需周期重聚类 | 内存极紧、可接受重排补召回的亿级库 |
| **DiskANN (Vamana)** | 图遍历 + SSD | **92%–97%** | **~0.08×–0.20×**（主存） | 支持 FreshDiskANN | **亿级 – 十亿级超大规模低成本集群** |

## 四、可运行算例：1,000 万条 `1024` 维向量内存账本与度量等价验证

```python
import math

def verify_metric_equivalence() -> None:
    raw_a, raw_b = [1.2, -0.5, 2.3, 0.8], [0.4, 1.1, 1.7, -0.3]
    norm = lambda v: [x / math.sqrt(sum(t * t for t in v)) for x in v]
    a, b = norm(raw_a), norm(raw_b)
    ip = sum(x * y for x, y in zip(a, b))
    l2_sq = sum((x - y) ** 2 for x, y in zip(a, b))
    assert abs(l2_sq - 2.0 * (1.0 - ip)) < 1e-12
    print(f"Unit-norm check OK: IP={ip:.6f}, L2^2={l2_sq:.6f}, 2(1-IP)={2*(1-ip):.6f}")

def estimate_index_ram_gib(n_vecs: int = 10_000_000, dim: int = 1024, m_hnsw: int = 16) -> None:
    """估算千万级向量在不同量化与 HNSW 图边配置下的常驻内存占用 (GiB)。"""
    gib = 1024 ** 3
    # HNSW 图边粗估: Layer 0 存 2*M 个 uint32 (4B), 上层均摊约 +10%, ~ 2.2 * M * 4 Bytes/vec
    graph_bytes = n_vecs * int(2.2 * m_hnsw * 4)
    configs = [
        ("Flat FP32",             n_vecs * dim * 4),
        ("HNSW FP32 (M=16)",      n_vecs * dim * 4 + graph_bytes),
        ("HNSW FP16 (M=16)",      n_vecs * dim * 2 + graph_bytes),
        ("HNSW SQ8  (INT8, M=16)", n_vecs * dim * 1 + graph_bytes),
        ("HNSW BQ   (1-bit, M=16)", n_vecs * (dim // 8) + graph_bytes),
        ("IVF-PQ (m=64 bytes)",   n_vecs * 64 + n_vecs * 8),
    ]
    for name, total_b in configs:
        print(f"{name:26s} | {total_b / gib:6.2f} GiB")

verify_metric_equivalence()
estimate_index_ram_gib()
```

> 千万条 `1024` 维向量实算对比：`HNSW FP32` 需 **`~39.4 GiB`**（还不含 metadata 与 OS 预留）；切 **`SQ8`** 降至 **`~10.8 GiB`**；切 **`BQ + 磁盘 FP16 Rescore`** 仅 **`~2.5 GiB`**（内存立省 **93.6%**）。

## 五、企业级核心难题：Filtered ANN（带权限/元数据过滤的向量检索）

企业 RAG 几乎每条查询都带过滤条件（如 `WHERE tenant_id = 'acme' AND acl_group IN (...) AND updated_at >= '2026-01-01'`）。不同过滤策略在**选择率（Selectivity，满足过滤条件的文档占比 $s$）**极端变化时表现天差地别：

| 过滤策略 | 执行流程 | 极高选择率 ($s \approx 80$%) | 极低选择率 ($s \approx 0.1$%) | 致命缺陷 |
| --- | --- | --- | --- | --- |
| **Post-Filter（后过滤）** | 先 HNSW 查 Top-K，再丢掉不满足条件的 | 极快 | **灾难（返回 0 条结果）** | 严禁直接用于严格多租户 ACL |
| **Pre-Filter（先过滤 + 暴力）** | 先倒排/Bitmap 筛出子集，再暴力算距离 | **极慢（退化全表扫描）** | **极快且 100% 精确召回** | 中高选择率延迟不可接受 |
| **Inline / Single-Stage（图内过滤）** | HNSW 遍历时用 Roaring Bitmap 边跳边判是否合规 | 快 | 可能出现**图不连通孤岛**（中间跳板节点被拦） | 需允许**穿过不合规节点仅不加入结果集**（Qdrant/ACORN 扩展 2-hop 邻域） |

**生产最佳实践 —— 基于选择率的自适应执行器 + 物理分片**：
- 高隔离大租户（`tenant_id`）：**直接用 Tenant-aware 分区/子图（Payload Indexing）**，物理隔离既保安全又不破坏图连通性；
- 运行期估算 Bitmap 命中行数 `M_pass`：若 `M_pass < 10,000` **直接走 Pre-Filter SIMD 暴力扫（100% Recall 且 < 2ms）**；否则走 **Inline 图内过滤（含穿透与 ACORN 邻居扩展）**。

## 六、常见踩坑与排障表

| 现象 | 常见根因 | 修复方案 |
| --- | --- | --- |
| **pgvector / HNSW 线上频繁删除更新半年后，延迟翻倍、召回暴跌** | HNSW 删除只是**软删除打墓碑（Tombstone）**，死节点仍占图边与内存、割裂连通路径 | 配置自动 **Compaction / Vacuum / Segment 合并**，或定期双写蓝绿离线重建 |
| **入库没归一化却配了 Inner Product 索引，长/异常向量霸榜** | 未归一化时点积被大模长向量主导，无关高模长噪声挤掉真相关项 | **入库与查询强制 L2 归一化**，并核对索引 metric 与 Embedding 训练 metric 一致 |
| **加了 `tenant_id` 过滤后，返回条数不足 `Top-10` 甚至为空** | 误用了固定 `Top-K` 后过滤，或旧版 HNSW 过滤遇到孤岛提前终止 | 开启引擎原生 **Tenant Payload Index / Inline Filter** + 低基数回退 Pre-Filter 精确扫 |
| **上了 1-bit Binary Quantization 后短文本召回掉点 15%** | 维度太小（如 384 维）或 Embedding 分布未做中心化/非适配 BQ，未开 Rescoring | BQ 优先用于 **`>= 1024` 维**且零均值分布的现代模型，**必须搭配 `oversample=4×` + FP16 Rescoring** |
| **只在 10 万条数据上调好 `efSearch=32`，涨到 1,000 万后召回大跌** | 未随规模重测 Recall-QPS 曲线 | 用 **Flat 暴力真值集（500 条真实 query）** 定期计算真实 `Recall@10` 并重调 `M / efSearch` |

## 七、延伸阅读

- [Embedding 与向量数据库](/rag/embedding-vectordb)：Milvus / Qdrant / pgvector / ES 工程选型
- [Embedding 模型训练](/rag/embedding-training)：InfoNCE、难负例与 Matryoshka (MRL) 训练
- [分块与混合检索](/rag/chunking-retrieval)：BM25 + Dense + RRF 融合与 SPLADE 稀疏向量
- [RAG 进阶](/rag/rag-advanced)：Rerank 精排与 Retrieval 评估指标

## 八、高频面试追问

**Q1：怎么测你线上 HNSW 索引的真实召回率（Recall@K）？**
**注意不要把“ANN 索引召回率”和“RAG 业务召回率”混淆。** 测 ANN 索引自身精度时，随机抽 500–1,000 条真实线上 query 向量，用 **精确暴力扫描（Flat / `enable_indexscan=off`）** 算出精确前 $K$ 个 ID 集合 $G_K$ 作为真值，再用 HNSW 查出集合 $A_K$，计算平均 $|A_K \cap G_K| / K$。然后固定目标 Recall（如 `>= 0.95`），扫描 `efSearch` 画出 `Recall@10 vs P95 延迟 / QPS` 曲线。

**Q2：HNSW 为什么不能像 B+ 树一样轻松做原地物理删除？**
B+ 树是有序局部指针结构，删一个键只需局部合并相邻页；HNSW 是高维**导航图**，被删除的节点可能是连接两个稠密语义簇的**关键桥接跳板（Hub）**。直接抹掉它的边会导致图断裂、后续查询陷入局部极小值掉召回。因此多数引擎先打墓碑标记（遍历时仍可路过但过滤不返回），等墓碑占比超阈值（如 20%–30%）再在后台执行邻居重连修复或段合并重建。

**Q3：IVF-PQ 里的 ADC（非对称距离计算）为什么比 SDC（对称距离计算）准得多？**
SDC 把**库向量和查询向量都量化**成 PQ 码字再查码字间距离表，引入了**双重**量化误差；**ADC 保持查询向量 `q` 为精确 FP32 不量化**，每次查询只需花极少时间算出 `q` 的 $m$ 个子段到各自 `256` 个聚类中心的精确距离表（总计仅 $256 \cdot d$ 次乘加，相对百万库向量完全可忽略），库向量依然用 1 Byte 码字查表累加——**零额外存储、几乎同速、误差减半**。

**Q4：高维向量数据库（如 5000 万条 `1536` 维）内存费用太高，老板要求预算砍 70%，按什么优先级给方案？**
四步组合拳（均须拿 `Recall@10` 压测验收）：1）**MRL 截断降维**（若模型支持，`1536 -> 768` 或 `512`，直接省 50%–67%）；2）**SQ8 / BQ 量化 + `oversample` + NVMe FP16 Rescoring**（内存再省 75%–90%，精度损失通常 < 1–2%）；3）**冷热分层 / DiskANN（Vamana）**，把冷历史租户/旧文档放 SSD；4）**调小 HNSW `M`**（如 `32 -> 16`）并定期清理软删除墓碑与冗余重复 chunk。

**Q5：在多租户企业知识库里，为什么千万不能把 `acl_filter` 放到“HNSW 查出 Top-20 后在应用代码里过滤”？**
第一，**召回归零（Recall Collapse）**：如果全库 1,000 万文档中当前用户只有权看 5,000 条（$s=0.05$%），全库 Top-20 几乎 100% 属于其他无权部门，过滤后返回 0 条；第二，**侧信道与越权风险**：一旦应用层某条代码路径漏写过滤或日志打印了过滤前候选，即发生严重跨租户数据泄露。ACL 必须**下推到检索存储引擎内部强制执行**（租户分片 + Inline Bitmap / 小集合 Pre-Filter）。
