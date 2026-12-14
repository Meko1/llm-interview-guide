---
title: "预训练数据工程：清洗漏斗、MinHash 去重与课程退火"
stageId: l4-mastery
trackRole: deep-dive
order: 121
difficulty: 进阶
readingTime: 35 分钟
updated: "2026-12"
prerequisites:
  - text: 预训练核心机制与训练遥测
    link: /pretraining/pretrain
  - text: Tokenizer 与分词原理
    link: /basics/tokenizer
  - text: 评测基准与数据污染分析
    link: /evaluation/benchmarks
outcomes:
  - 能够设计对标 FineWeb2 与 DCLM 的现代预训练数据清洗漏斗并量化各阶段留存率
  - 能够解释精确哈希、MinHash+LSH 与跨快照去重的工程细节，以及为何必须保留 cluster_size 用于高质量上采样
  - 能够制定覆盖 PII 脱敏、毒性治理与多粒度评测去污染的合规与防泄漏防线
  - 能够设计主预训练、Mid-training 长上下文与 WSD 退火阶段的领域配比与合成数据验证闭环
---

# 预训练数据工程：清洗漏斗、MinHash 去重与课程退火

> **定位与姊妹页分工**：本页是**预训练语料工程（数据采集抽取、模型质量过滤、多层级去重、去污染与退火配比）**的 Concept Home。后训练指令/偏好合成数据生产管线见 [合成数据工程](/finetuning/synthetic-data)，数据受限与多 Epoch 重复衰减的数学规律见 [缩放定律深挖](/pretraining/scaling-law)，CLM/MTP 训练目标与 WSD 学习率调度见 [预训练核心机制](/pretraining/pretrain)，评测基准设计与防刷榜治理见 [评测基准深入](/evaluation/benchmarks)。

## 1. 2025-2026 现状与核心问题

2025-2026 年的预训练共识已经彻底从"拼原始网页规模"转向**"拼单位 Token 的信息密度与样本效率"**。开源数据工程标杆 **FineWeb / FineWeb-Edu / FineWeb2**、**DCLM-Baseline** 与 **Nemotron-CC** 的系统消融实验证明：在同等算力与架构下，经过模型质量打分、跨快照聚类去重与课程退火的数据集，只需 **1/2 至 1/4 的训练 Token** 即可追平甚至超越粗洗语料。

当前工业界直面三大数据工程挑战：
1. **数据墙（Data Wall）与跨快照衰减**：Common Crawl 累计已超过 100 次快照，原始抓取量达 PB 级，但新增独立高质量人类文本增速放缓，简单做全局激进去重反而会误删高价值权威文档。
2. **结构化语料损毁**：传统 `WET` 纯文本抽取会破坏网页中的代码缩进、Markdown 表格与 LaTeX 数学公式，直接拉低模型的代码与 STEM 推理上限。
3. **评测污染与合成坍缩**：公开评测题以改写、翻译、网页博客复述等形式渗入网页，导致榜单分数虚高；而无验证器约束的合成数据回流会诱发分布尾部坍缩（Model Collapse）。

## 2. 现代预训练语料清洗漏斗全拆解

```text
原始 WARC / 代码仓 / 论文 / 书籍 (PB 级)
  -> [1] HTML 正文抽取 (trafilatura / resiliparse, 保留代码与公式)
  -> [2] 语种识别分流 (GlotLID / fastText, 语种独立阈值)
  -> [3] 启发式规则过滤 (URL 黑名单 + Gopher / C4 / FineWeb 规则)
  -> [4] 多层去重 (精确哈希 -> MinHash LSH -> 跨快照保留 cluster_size -> 子串去重)
  -> [5] 模型质量过滤 (FineWeb-Edu / DCLM 分类器 + 集成打分 + 改写补救)
  -> [6] PII 脱敏 / 毒性治理 / 评测集去污染 (Decontamination)
  -> [7] 领域配比与分阶段退火打包 (DoReMi / RegMix + WSD Annealing)
```

| 流水线阶段 | 典型工具 / 模型 | 相对上一步留存率 | 累计留存率（相对原始 CC） | 核心工程动作与常见失误 |
| --- | --- | ---: | ---: | --- |
| **HTML 抽取** | `trafilatura` / `resiliparse` | `55% - 70%` | `~60%` | 直接解析 `WARC` 而非 `WET`，保护代码块与 MathJax 公式 |
| **语种识别** | `fastText` / `GlotLID` | 视目标语种 | 英文约 `28%` | 短文档与中英混排易误判，需设置信度阈值与代码特殊通道 |
| **启发式规则** | Gopher / FineWeb 规则集 | `45% - 60%` | `~15%` | 过滤过短文本、高频重复行、SEO 垃圾站、高标点/符号比 |
| **多层级去重** | xxHash + MinHash LSH | `30% - 50%` | `~6%` | 保留去重簇大小 `cluster_size`，严禁盲目丢弃高频权威元信息 |
| **模型质量打分** | FineWeb-Edu / DCLM 分类器 | `15% - 35%` | `1.5% - 3%` | 结合教育价值与指令密集度双分类器，避免风格单一化 |
| **隐私/安全/去污染** | 正则+NER / 13-gram 索引 | `94% - 98%` | `1.4% - 2.8%` | 剔除邮箱/密钥/评测集重叠片段，保留安全边界与技术文档 |

### 2.1 模型质量过滤：FineWeb-Edu 与 DCLM 的范式演进

启发式规则只能筛掉明显乱码，无法区分"流水账广告软文"与"高密度技术教程"。2025-2026 主流管线将质量过滤推进到**LLM 蒸馏打分 + 混合分类器 + 合成改写**三板斧：

- **FineWeb-Edu 路线**：用强模型按 `0-5` 分的"教育与知识价值"量表标注约 50 万篇样本，蒸馏为轻量级 DeBERTa/BERT 分类器，以低成本扫遍数十万亿 Token。在 MMLU、ARC、OpenBookQA 等知识基准上带来显著跃升。
- **DCLM 路线**：用 fastText 二分类器以高质量指令/问答语料（如 ELI5、高质量社区讨论）为正样本、随机网页为负样本筛选前 `10%`，实证表明分类器质量是决定同算力下游性能的首要杠杆。
- **Nemotron-CC 混合补救路线**：单一严格分类器（如只要 Edu >= 3 分）会丢掉 `85%` 以上语料，引发数据饥饿。最新实践采用**多分类器集成**保留多样性，并对中低质量但含真实信息的网页做**合成改写（如转为百科问答或结构化笔记）**，把废弃网页转化为高信息密度语料。

## 3. 多层级去重与"保留 Cluster Size 上采样"机制

去重通常按成本由低到高分三层：**精确哈希去重**（URL 与全文 SHA-256/xxHash64，去完全拷贝）、**文档级模糊去重**（MinHash + LSH，去转载与小幅改动）、**子串/行级去重**（后缀数组或行哈希，去跨文档导航栏、版权声明与免责条款）。

### 3.1 为什么跨快照全局去重反而可能掉点（FineWeb2 核心发现）

早期经验认为"去重越彻底越好"，但 FineWeb 与 FineWeb2 在横跨 `90+` 个 Common Crawl 快照做全局去重时发现了反直觉现象：**单快照去重后拼接的效果，往往优于直接全局去重丢弃所有重复项**。

根因在于重复分布具有强烈偏斜性：
- 一类是**垃圾模板重复**（SEO 站群、报错页、爬虫日志），必须在全局彻底清除；
- 另一类是**高权威自然重现**（经典百科词条、核心开源文档、高引用教程），它们在多年快照中被反复抓取，全局只留 1 份相当于把高价值知识权重人为压低了数倍。

**2026 标准工程解法**：在全局 MinHash LSH 聚类并删重时，**必须将每个聚类簇的原始重复次数 `cluster_size` 作为元数据随代表文档一并保留**。下游经过质量分类器过滤后，对"高质且 `cluster_size > 1`"的文档按对数上限（通常封顶 `2-5` 次，契合 [缩放定律](/pretraining/scaling-law) 中的多 Epoch 收益阈值）执行**质量感知上采样（Quality-Aware Upsampling）**，兼得"清除垃圾冗余"与"放大精品权重"双重收益。

## 4. PII 脱敏、去毒、去污染与课程退火配比

1. **PII 脱敏与毒性过滤**：用正则+轻量 NER 掩码邮箱、手机号、身份证、IP 与云密钥（注意跳过技术文档中的 RFC 保留示例 IP 如 `192.0.2.x` 与开源代码占位符）。毒性过滤切忌用单一高阈值一刀切，否则会误杀医疗科普、司法判例与特定方言文本。
2. **多维度基准去污染（Decontamination）**：对核心评测集（MMLU、GSM8K、MATH、HumanEval、LiveCodeBench 等）构建 `13-gram` 倒排索引并删除命中文档或窗口；针对改写题和翻译题，补充轻量 Embedding 检索 + 最长公共子序列复核；同时严格记录语料时间戳，配合**时间切分基准**（仅评测截断日期之后的新题）防止隐性污染。
3. **领域配比与分阶段退火（Curriculum & Annealing）**：

| 训练阶段 | 占比（按 Token） | 通用网页占比 | 代码与仓库占比 | 数学与 STEM 占比 | 合成推理与 Agent 轨迹 | 核心目标 |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| **主预训练（Stable）** | `80% - 85%` | `55% - 65%` | `18% - 25%` | `8% - 12%` | `5% - 10%` | 夯实广谱世界知识、多语言与基础语法 |
| **中期长文扩展** | `5% - 10%` | `30% - 40%` | `30% - 35%` | `15% - 20%` | `15% - 20%` | 长文档、跨文件代码仓、多步工具轨迹 |
| **WSD 退火收尾（Decay）** | `5% - 10%` | `15% - 25%` | `25% - 30%` | `25% - 30%` | `20% - 30%` | 随学习率衰减灌注最高信噪比精品数据 |

领域配比不再靠拍脑袋：前沿团队普遍用 **RegMix / DoReMi** 范式，在 `100M - 1B` 代理小模型上对不同领域混合比例做网格/回归拟合，再将验证损失最低的配比外推至主力大模型。

## 5. 代码实战：MinHash + LSH 模糊去重与 Cluster Size 保留

下面用纯 Python 展示工业级 MinHash LSH 去重的核心骨架：切分 Word n-gram、生成多哈希最小签名、按 Band 分桶召回候选对、通过并查集（Union-Find）归并重复簇，并**保留每条代表文档的 `cluster_size` 供后续质量感知上采样使用**：

```python
import hashlib
import re
from collections import defaultdict

def word_ngrams(text: str, n: int = 5) -> set[bytes]:
    tokens = re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]", text.lower())
    if len(tokens) < n:
        return {" ".join(tokens).encode("utf-8")}
    return {" ".join(tokens[i : i + n]).encode("utf-8") for i in range(len(tokens) - n + 1)}

def minhash_signature(shingles: set[bytes], num_perm: int = 128) -> list[int]:
    # 使用线性同余置换行模拟 num_perm 个独立哈希函数 (Mersenne prime 2^61 - 1)
    P = (1 << 61) - 1
    sig = [P] * num_perm
    for s in shingles:
        h = int.from_bytes(hashlib.blake2b(s, digest_size=8).digest(), "little")
        for i in range(num_perm):
            a = (i * 2654435761 + 1) | 1
            b = i * 40503 + 17
            val = (a * h + b) % P
            if val < sig[i]:
                sig[i] = val
    return sig

def lsh_dedup_with_cluster_size(
    docs: dict[str, str], bands: int = 16, rows: int = 8, jaccard_thresh: float = 0.8
) -> list[tuple[str, int]]:
    num_perm = bands * rows
    sigs = {doc_id: minhash_signature(word_ngrams(text), num_perm) for doc_id, text in docs.items()}
    buckets: dict[tuple[int, tuple[int, ...]], list[str]] = defaultdict(list)
    for doc_id, sig in sigs.items():
        for b in range(bands):
            band_key = (b, tuple(sig[b * rows : (b + 1) * rows]))
            buckets[band_key].append(doc_id)

    parent = {doc_id: doc_id for doc_id in docs}
    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for group in buckets.values():
        if len(group) < 2:
            continue
        anchor = group[0]
        for other in group[1:]:
            est_j = sum(x == y for x, y in zip(sigs[anchor], sigs[other])) / num_perm
            if est_j >= jaccard_thresh:
                ra, ro = find(anchor), find(other)
                if ra != ro:
                    parent[ro] = ra

    clusters: dict[str, list[str]] = defaultdict(list)
    for doc_id in docs:
        clusters[find(doc_id)].append(doc_id)
    # 返回 (代表文档ID, 原始重复簇大小)，后续结合质量分决定上采样倍率
    return [(members[0], len(members)) for members in clusters.values()]
```

## 6. 踩坑与排障清单

1. **直接消费 Common Crawl `WET` 文件导致代码与公式失效**：`WET` 抽取会剥离缩进、合并换行并破坏 `<pre>` / MathML 结构。**对策**：始终从原始 `WARC` 出发，采用针对代码/公式保留优化的 HTML 解析器并做抽样人工目检。
2. **中文与非拉丁语种照搬英文启发式阈值**：英文规则按空格分词计算词长和停用词比例，套到中文、日文上会触发大面积误杀。**对策**：按语种分桶设置独立规则（参考 FineWeb2），中文使用字符/分词双维度统计并统一繁简与全半角策略。
3. **单一分类器引发"风格过拟合"**：仅保留维基百科或教科书风格的网页，会削弱模型的多轮对话、创意写作与真实世界嘈杂文本鲁棒性。**对策**：采用多维度打分器并集（教育价值 + 推理密度 + 代码质量 + 对话自然度），按配额分层抽样。
4. **去重后未重置随机种子或按来源顺序喂入**：按快照或域名顺序直接打包进训练流，导致连续数千步全是同一站点风格，诱发 Loss 剧烈震荡。**对策**：在 Token 打包（Packing）前做全局块级打乱（Global Block Shuffling），并在文档拼接处插入 `<|endoftext|>` 配合块对角注意力掩码。
5. **合成数据缺乏外部验证器导致静默退化**：批量用强模型改写开放域文本却不做过滤，错误事实和固定套话被放大数百万次。**对策**：代码与数学合成数据必须接入沙盒单测/符号验证器；开放域合成语料严格控制占比并始终锚定高比例真实清洗文本。

::: details 深挖：MinHash + LSH 的 S 曲线阈值数学推导与分布式内存预算
若两篇文档的真实 Jaccard 相似度为 $J$，MinHash 单次哈希碰撞概率恰好等于 $J$。将 $k = b \times r$ 维签名分为 $b$ 个 Band、每 Band 含 $r$ 行：
- 单个 Band 内 $r$ 行全部相等的概率为 $J^r$；
- 至少有一个 Band 发生碰撞、从而进入候选比对池的概率为：
$$P(\text{candidate} \mid J) = 1 - \left(1 - J^r\right)^b$$
该函数呈陡峭的 S 形曲线，拐点阈值近似为 $t \approx (1 / b)^{1/r}$。

| 配置方案（总签名维度 $k$） | Band 数 $b$ | 每 Band 行数 $r$ | 拐点阈值 $t$ | $J=0.5$ 召回概率 | $J=0.8$ 召回概率 | 适用场景 |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| 激进去重（$k=100$） | `20` | `5` | `0.55` | `0.47` | `1.00` | 清除高变体洗稿、SEO 模板站 |
| 工业均衡（$k=112$） | `14` | `8` | `0.72` | `0.05` | `0.92` | FineWeb 标准网页模糊去重 |
| 保守精准（$k=128$） | `16` | `8` | `0.71` | `0.06` | `0.95` | 技术文档、代码与跨快照聚类 |

**分布式落地要点**：在 `10^9` 篇文档规模下，直接维护全图并查集会击穿单机内存。Datatrove / Spark 生产管线采用**两阶段外存排序 + 迭代 Connected Components**：先按 `band_hash` 分区写盘，仅对同桶文档输出 `(min_doc_id, doc_id)` 边表，再做分布式星形归约收敛连通分量，单步峰值内存可控在集群百 GB 级。
:::

## 延伸阅读

- [预训练核心机制：CLM 目标、WSD 调度与 MTP](/pretraining/pretrain)：理解数据如何经 Packing 与 WSD 退火进入优化循环。
- [缩放定律深挖：数据受限缩放与多 Epoch 衰减](/pretraining/scaling-law)：量化上采样倍率上限与有效数据量公式。
- [大模型端到端训练全生命周期](/pretraining/llm-training-pipeline)：数据工程在全流程预算与门禁中的位置。
- [合成数据工程](/finetuning/synthetic-data)：后训练指令、思维链与可验证轨迹的合成流水线。
- [评测基准深入](/evaluation/benchmarks)：数据污染检测与防刷榜评测体系。
- [Tokenizer 与分词原理](/basics/tokenizer)：词表压缩率与多语言语料配比的耦合关系。

## 高频追问

**Q1：FineWeb2 为什么强调跨快照去重时必须保留 `cluster_size`，而不是去重完直接丢掉重复次数？**
全局去重会把"恶意 SEO 垃圾重复"和"被反复收录的权威优质网页"一视同仁都压成 1 份，导致高质量经典知识在整体语料中的占比被稀释。保留 `cluster_size` 后，流水线可以先清除所有重复垃圾，再对通过质量分类器筛出的高分文档按 `cluster_size` 做有上限（如 2-5 倍）的上采样，实验证明能显著提升下游知识与推理基准表现。

**Q2：去重为什么选 MinHash + LSH，而不是直接算 Embedding 相似度聚类？**
十亿级文档两两比对复杂度是 $O(N^2)$，无法落地；而为数十 TB 原始网页全量跑稠密 Embedding 推理和十亿级向量近邻图构建，算力与存储开销往往比规则/哈希方案高出两个数量级，且语义向量容易把"同主题但不同事实的科普文"误判为重复。MinHash + LSH 的签名生成完全无状态并行，LSH 分桶把候选对压缩到近似线性复杂度，专门精准清除字面复制与轻度改写；语义聚类通常仅在最后几亿篇高质数据或 SFT 阶段使用。

**Q3：为什么预训练提高代码和数学数据占比，能连带提升通用逻辑推理能力？**
代码和数学推导具有极高密度的确定性因果依赖、符号状态追踪与分层抽象结构，每一行语句都受前文变量定义和逻辑前提严格约束，迫使模型在 Next-Token Prediction 中学习长程规划与反事实检验。同时，高质量代码仓中的注释、Issue 与文档提供了天然的"自然语言意图到形式化执行步骤"对齐信号。

**Q4：评测集去污染（Decontamination）仅做 `13-gram` 精确匹配够不够？如何验证模型没有隐性污染？**
远远不够。`13-gram` 匹配只能抓原题照搬，防不住改写题干、换数字的数学题以及中英文互译污染。工业界通常三管齐下：一是 `n-gram` + 最长公共子序列 + 语义近邻联合去污；二是使用**动态时间切分基准**（如 LiveCodeBench、最新竞赛真题），严格校验其发布时间晚于预训练语料截断日期；三是构建完全不公开的私有 Holdout 评测集，若公开榜与私有新题分数出现系统性断层，即判定存在数据污染。

**Q5：WSD 退火阶段（Annealing）的数据配比和主预训练有什么本质区别？为什么要最后才喂精品数据？**
神经网络参数更新具有近因效应（Recency Bias）：在主预训练高学习率阶段，海量广谱网页帮助权重探索参数空间并吸收长尾知识；进入 WSD Decay 阶段后学习率持续衰减、参数步长收敛，此时大幅提高教科书、高质代码、数学与验证过的合成推理占比，能让权重稳定落入高信噪比损失盆地，以仅 5%-10% 的 Token 预算撬动下游基准的显著跳升。

**Q6：面对"高质量人类网页接近耗尽"的数据墙，2026 年最务实的四条突围路径是什么？**
第一，**质量补救与改写**（参考 Nemotron-CC，将中质网页改写为高密度问答/笔记而非直接丢弃）；第二，**验证器驱动的合成数据**（在代码沙盒、数学定理证明、工具执行环境中生成可验证轨迹）；第三，**控制重复上限的精准上采样**（基于 `cluster_size` 与质量分在 4 Epoch 有效红利期内复用精品）；第四，**跨模态与后训练算力转移**（引入图文/视频/语音多模态信息，并将增量算力投入 RLVR 与 Test-time Scaling）。
