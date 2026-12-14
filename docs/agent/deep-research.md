---
title: "深度研究 Agent（Deep Research）"
stageId: l3-advanced
trackRole: deep-dive
order: 164
difficulty: 进阶
readingTime: 18 分钟
updated: "2026-12"
prerequisites:
  - text: L3-02 工作流与智能体边界
    link: /learn/l3-advanced/02-workflows-vs-agents
  - text: Agentic RAG 与多跳检索
    link: /rag/agentic-rag
outcomes:
  - 掌握 Deep Research 从问题拆解、并行检索扇出、缺口分析到综合写作的完整范式
  - 能定量权衡单 Agent 迭代与 Orchestrator-Workers 并行架构的成本与隔离收益
  - 掌握来源权威分级、边际收益停止条件与论断级引文溯源（Citation Grounding）机制
---

# 深度研究 Agent（Deep Research）

> **定位与姊妹页分工**：本页聚焦 Deep Research 的**研究型 Agent 范式与算法机制**——查询拆解、Orchestrator-Worker 搜索扇出、迭代缺口分析（Gap Analysis）、停止条件、证据综合与引文溯源（Citation Grounding）。若关注线上任务调度、抓取合规、成本护栏、异步交付、SLO 监控与多租户部署，请转姊妹页 [Deep Research 生产系统设计](/engineering/deep-research-production)；多智能体主线见 [L3-06 多 Agent 与编码 Harness](/learn/l3-advanced/06-multi-agent-coding-harness)；算力与预算路由见 [推理时算力扩展](/inference/test-time-scaling) 与 [Test-Time Compute 预算路由 Playbook](/interview/test-time-compute-budget-routing-playbook)。

## 一、问题定义与 2025-2026 现状校准

普通问答与传统 RAG 解决的是「找到一个已知片段并简短作答」；Deep Research 解决的是**开放域、多视角、证据分散的长程研究问题**——系统自主规划大纲、执行数十至上百次迭代检索、阅读原始网页/论文/财报、交叉核验冲突数据，最终输出结构化且**逐论断可溯源**的研究报告。

2025-2026 年的范式校准如下：

- **本质是长程 Test-Time Compute**：用分钟级的并发搜索与推理算力换取信息覆盖度与综合质量，因此在产品与工程上必须显式暴露**研究深度档位**（快速/标准/深度）与硬预算上限（检索次数、阅读页数、Token 与时间）。
- **端到端 Agentic RL 成为分水岭**：早期纯 Prompt 编排的 Deep Research 常见两类病症——过早停止（浅尝辄止）或盲目追搜（烧穿预算）。2025-2026 年头部系统普遍结合结果奖励与过程奖励的 **Agentic RL** 训练模型学会何时换词、何时下钻、何时回溯以及何时停止（详见 [Agentic RL](/advanced/agentic-rl)）。
- **从「堆链接」转向「论断级溯源」**：仅在文末列一串参考文献列表已无法满足企业审计；主流标准要求每个关键数值或事实论断绑定具体 `evidence_id` 与原文摘录 span，并经独立核验阶段过滤幻觉引用。

| 维度 | 普通单次 RAG | Agentic RAG | Deep Research |
| --- | --- | --- | --- |
| 检索轮次 | `1 - 2` | `2 - 6` | `15 - 120` |
| 阅读来源数 | `3 - 8` | `5 - 15` | `20 - 150` |
| 端到端耗时 (s) | `1 - 4` | `4 - 20` | `90 - 1200` |
| 输出规模 (tokens) | `150 - 600` | `400 - 1500` | `2500 - 15000` |
| 单次典型成本 (USD) | `0.002 - 0.02` | `0.01 - 0.08` | `0.25 - 3.50` |
| 核心能力重心 | 召回与重排 | 查询改写与反思 | 规划 + 并行探索 + 交叉核查 + 综合 |

## 二、核心机制、架构与选型对比

### 2.1 五阶段研究闭环与 Orchestrator-Worker 扇出

```text
研究问题 + 范围澄清
       |
       v
[1] Query Decomposition（规划与子问题拆解 -> 形成 DAG / 研究大纲）
       |
       +------------------+------------------+
       v                  v                  v
  [Worker A]         [Worker B]         [Worker C]    [2] 并行搜索扇出
  搜/读/抽证据        搜/读/抽证据        搜/读/抽证据    (各自独立上下文)
       \                  |                  /
        +-----------------+-----------------+
                          v
[3] Evidence Ledger（证据账本：去重、权威分级、哈希存证、冲突标注）
                          |
                          v
[4] Gap Analysis（缺口分析：覆盖度达标 / 边际增益 < 阈值 / 预算耗尽?）
       |--- 否：生成定向追搜子查询 ---> 回到 [2]
       |--- 是
       v
[5] Synthesis & Citation Grounding（分节写作 + 论断-引文蕴含校验）
```

1. **规划与查询拆解**：先判断问题是否存在时间范围、地域、口径歧义（必要时做 1 轮前置澄清），再按互斥且穷尽（MECE）原则拆分为 `3 - 8` 个子问题，明确每个子问题需要的一手证据类型（财报、论文、标准文档、基准测试）。
2. **并行搜索扇出与阅读**：为每个子问题生成多视角查询词（同义词、英文一手源、反证查询），先看摘要筛选 URL，再按需抓正文或调浏览器工具（见 [Computer Use 与浏览器 Agent](/agent/computer-use)），避免把低质 SEO 页面全量塞入上下文。
3. **证据账本与权威分级**：所有提取结果以结构化事实条目入账，不直接把原始 HTML 传给主 Agent。来源按权威度分级，交叉验证优先采信高等级一手源：
   - **T1（一手原始数据）**：监管公告、SEC/年报、RFC/官方规范、原始实验数据集。
   - **T2（同行评审/官方技术资料）**：顶会/期刊论文、官方工程博客、官方文档。
   - **T3（主流二手报道）**：权威行业媒体、分析师研报摘要（需溯源至 T1）。
   - **T4（社区 UGC）**：论坛、问答、匿名博客（仅作线索，不得单独支撑核心数值结论）。
4. **迭代缺口分析（Gap Analysis）**：主 Agent 审视证据账本，识别三类缺口——**无证据覆盖的子问题**、**仅依赖 T3/T4 缺一手背书的论断**、**多源数值/结论冲突点**，据此定向发起下一轮追搜，直到满足停止条件。
5. **证据综合与引文溯源**：写作模型仅允许基于已入账的 `evidence_id` 生成正文；冲突数据必须并列呈现口径差异（时间、样本、定义），严禁强行折中或编造平均值。

### 2.2 三种实现架构对比

| 架构形态 | 并行度 | 相对单 Agent Token 倍数 | 上下文隔离性 | 协调复杂度 | 适用研究任务 |
| --- | ---: | ---: | --- | --- | --- |
| **单 Agent 长循环** | `1` | `1.0x` | 弱（依赖 Compaction） | 低 | 强依赖前序发现的深度单线追踪 |
| **Orchestrator-Workers** | `3 - 8` | `2.5x - 6.0x` | 强（Worker 仅回传证据条目） | 中 | 竞品对比、行业全景、多维度尽调 |
| **层级树状研究（Tree）** | `8 - 20` | `5.0x - 15.0x` | 极强（按章节分治） | 高 | 超长白皮书、学术综述（需严格预算控流） |

经验法则：广度优先、子主题彼此独立的问题用 **Orchestrator-Workers** 收益最大；而「A 线索决定查 B，B 决定查 C」的强串行侦探式问题，过度拆分反而导致 Worker 重复搜索与上下文割裂。

## 三、可运行代码 / 配置样例或量化算例

以下零依赖 Python 原型演示 Deep Research 的核心骨架：子问题拆解、带内容哈希与权威等级的证据账本、基于覆盖度与边际增益的停止判定，以及论断级引文核验。

```python
from dataclasses import dataclass, field
import hashlib


@dataclass(frozen=True)
class EvidenceItem:
    evidence_id: str
    subtopic: str
    url: str
    tier: int  # 1=一手官方, 2=论文/文档, 3=媒体, 4=UGC
    snippet: str
    content_hash: str


@dataclass
class ResearchLedger:
    items: list[EvidenceItem] = field(default_factory=list)
    seen_hashes: set[str] = field(default_factory=set)

    def add(self, subtopic: str, url: str, tier: int, snippet: str) -> bool:
        digest = hashlib.sha256(snippet.strip().lower().encode()).hexdigest()[:16]
        if digest in self.seen_hashes:
            return False  # 去重：防止同一二手通稿被重复计为多源验证
        self.seen_hashes.add(digest)
        eid = f"E{len(self.items) + 1:03d}"
        self.items.append(EvidenceItem(eid, subtopic, url, tier, snippet.strip(), digest))
        return True

    def coverage_and_gaps(self, subtopics: list[str], min_primary_tier: int = 2) -> tuple[float, list[str]]:
        gaps = []
        for topic in subtopics:
            topic_items = [e for e in self.items if e.subtopic == topic and e.tier <= min_primary_tier]
            if not topic_items:
                gaps.append(topic)
        cov = (len(subtopics) - len(gaps)) / max(1, len(subtopics))
        return cov, gaps


def verify_citations(claims: list[dict], ledger: ResearchLedger) -> dict:
    """校验每条论断是否绑定了真实存在且包含关键数字/实体的证据 ID。"""
    index = {e.evidence_id: e for e in ledger.items}
    supported, unsupported, broken_refs = 0, [], []
    for c in claims:
        refs = c.get("citations", [])
        if not refs:
            unsupported.append(c["text"])
            continue
        valid_snips = [index[r].snippet.lower() for r in refs if r in index]
        missing = [r for r in refs if r not in index]
        if missing:
            broken_refs.extend(missing)
        anchors = [a.lower() for a in c.get("must_match_tokens", [])]
        if valid_snips and all(any(a in s for s in valid_snips) for a in anchors):
            supported += 1
        else:
            unsupported.append(c["text"])
    total = max(1, len(claims))
    return {"citation_grounding_rate": round(supported / total, 3), "unsupported": unsupported, "broken_refs": broken_refs}


def mock_worker_search(subtopic: str, round_idx: int) -> list[tuple[str, int, str]]:
    corpus = {
        ("protocol", 1): [("https://spec.example/a2a", 1, "A2A donated to Linux Foundation in 2025-06.")],
        ("cost", 1): [("https://blog.example/rumor", 4, "Forum guesses cost is around USD 1.")],
        ("cost", 2): [("https://paper.example/bench", 2, "Benchmark median task cost is USD 0.85 across 40 queries.")],
    }
    return corpus.get((subtopic, round_idx), [])


if __name__ == "__main__":
    subtopics = ["protocol", "cost"]
    ledger = ResearchLedger()
    max_rounds, min_gain = 3, 1
    for r in range(1, max_rounds + 1):
        cov, gaps = ledger.coverage_and_gaps(subtopics)
        if not gaps:
            break
        added = sum(ledger.add(t, u, tier, s) for t in gaps for u, tier, s in mock_worker_search(t, r))
        cov_after, _ = ledger.coverage_and_gaps(subtopics)
        print(f"Round {r}: gaps={gaps}, added_unique={added}, primary_coverage={cov_after:.0%}")
        if added < min_gain:
            break

    report_claims = [
        {"text": "A2A 于 2025 年 6 月捐赠给 Linux Foundation", "citations": ["E001"], "must_match_tokens": ["2025-06"]},
        {"text": "基准测试中位单任务成本为 USD 0.85", "citations": ["E003"], "must_match_tokens": ["0.85"]},
        {"text": "未经核实的市场占有率 99%", "citations": ["E999"], "must_match_tokens": ["99%"]},
    ]
    print("Audit:", verify_citations(report_claims, ledger))
```

## 四、生产踩坑与线上排障清单

| 线上现象 | 根因定位 | 观测指标 | 最小可行修复 |
| --- | --- | --- | --- |
| 报告篇幅长但关键子问题空洞 | 缺少显式 Gap Analysis，模型搜到前几篇就过早停止 | `subtopic_primary_coverage` | 将每个子问题至少命中 1 条 T1/T2 证据设为软完成条件，未达标定向追搜 |
| 单次研究烧穿预算且超时 | 遇到冷门/无公开答案问题持续换词死循环 | `avg_queries_per_task` / `budget_cap_hit_rate` | 配置硬上限（轮次、查询数、Token、墙钟时间）及边际新增证据 `< 1` 早停规则 |
| 出现伪造 URL 或引用错位 | 写作阶段由模型自由回忆 URL，未做论断-引文核验 | `citation_precision` / `broken_url_rate` | 写作只允许输出内部短 ID（`E001`），后处理映射 URL 并跑 NLI 蕴含抽检 |
| 多源「交叉验证」实为同一谣言 | 10 家媒体转载同一份二手稿，被误判为 10 个独立信源 | `duplicate_origin_ratio` | 按正文指纹/Shingling 去重并追踪引用源头，区分独立信源数与网页数 |
| 冲突数据被强行折中编造 | 提示词要求给出「单一明确结论」，模型擅自取均值 | `conflict_disclosure_rate` | 在 Output Contract 增加冲突表字段，要求并列列出各来源时间与统计口径 |
| 主 Agent 写作阶段遗忘早期证据 | Worker 返回整篇原始网页导致主窗口触发 Context Rot | `orchestrator_context_utilization` | Worker 在隔离上下文内只输出结构化 `EvidenceItem` 摘要，原文落盘可按需回查 |
| 过时旧闻污染最新结论 | 搜索引擎按权重返回历史高链页面，未注入时间约束 | `stale_source_ratio` | 对时效性查询注入日期过滤，证据账本强制记录 `published_at` 与 `fetched_at` |

::: details 进阶深挖：停止条件建模、引文双指标与 Agentic RL
**1. 停止条件形式化**：设第 $t$ 轮后子问题一手覆盖率为 $C_t \in [0, 1]$，本轮新增有效独立证据数为 $\Delta E_t$，已耗成本为 $B_t$。当满足 $(C_t \ge C_{\text{target}} \land \text{unresolved\_conflicts} = 0)$、或连续两轮信息增益 $\Delta E_t / \Delta B_t < \tau$、或 $B_t \ge B_{\max}$ 时终止搜索，转入综合写作并在报告中显式声明「未查明项（Known Unknowns）」。

**2. 引文评测双指标**：评估 Deep Research 的真实性必须拆分 **Citation Recall（引文召回）** 与 **Citation Precision（引文精确率）**：前者衡量「报告中需要背书的论断里，有多少确实获得了所附引文的支持」；后者衡量「所附引文里，有多少真正支撑了该论断，而非凑数挂链接」。两者通常结合规则锚点（数字/日期/专有名词）与轻量 NLI/LLM-as-a-Judge 裁判完成自动化回归。

**3. 为什么纯 Prompt 难匹敌 Agentic RL**：在真实开放网络里，「什么时候该放弃无效关键词、什么时候该点进 PDF 附表、什么时候该承认查不到」是典型的延迟奖励决策问题。通过端到端强化学习在最终报告事实准确率、引文精确率与 Token/步数惩罚的联合奖励上优化，模型能内化更稳健的探索-利用（explore-exploit）平衡，而非依赖脆弱的提示词阈值。
:::

## 五、延伸阅读与关联实验

- [Deep Research 生产系统设计](/engineering/deep-research-production)：姊妹页——异步任务调度、抓取合规、成本护栏与线上 SLO
- [L3-01 进阶 RAG 与混合检索](/learn/l3-advanced/01-advanced-rag)：检索召回与重排基础
- [L3-06 多 Agent 与编码 Harness](/learn/l3-advanced/06-multi-agent-coding-harness)：Orchestrator-Worker 编排与 Harness 工程
- [Agentic RAG](/rag/agentic-rag)：从单次检索到多跳反思检索
- [上下文工程](/agent/context-engineering)：Isolate 隔离与外部笔记防上下文爆炸
- [多 Agent 与进阶范式](/agent/multi-agent)：子 Agent 分工与聚合模式
- [Agent 记忆系统](/agent/agent-memory)：外部证据账本与跨任务复用
- [Computer Use 与浏览器 Agent](/agent/computer-use)：动态渲染页面的浏览与抓取
- [推理时算力扩展](/inference/test-time-scaling)：长程检索与 Test-Time Compute 视角
- [Agentic RL](/advanced/agentic-rl)：研究策略与停止判断的端到端强化学习
- [Test-Time Compute 预算路由 Playbook](/interview/test-time-compute-budget-routing-playbook)：研究深度档位与成本路由
- [Lab 03 混合检索实验](/labs/lab03-hybrid-rag)：检索排序与证据融合实操

## 六、高频面试追问

**Q1：Deep Research 与普通 RAG、Agentic RAG 的核心区别是什么？**
普通 RAG 是「一次检索 -> 简短回答」，耗时秒级；Agentic RAG 增加查询改写与反思重试，通常 2 到 6 轮；Deep Research 则是面向整份报告尺度的长程 Test-Time Compute，包含问题拆解、数十至上百次多跳并行检索、来源权威分级与冲突交叉验证、迭代缺口分析，最终产出带论断级引文的万字级结构化报告。

**Q2：什么时候选单 Agent 长循环，什么时候选 Orchestrator-Workers？**
当研究问题可拆为多个相对独立的子维度（例如对比 5 家厂商的定价、架构、合规与生态）时，Orchestrator-Workers 能并发缩短墙钟时间并通过独立上下文防止噪声串扰，代价是 Token 消耗通常增加 `2.5x - 6x` 且需要统一综合。若是强串行依赖的深挖追踪（下一跳完全取决于上一跳结果），单 Agent 配合外部笔记往往更连贯省钱。

**Q3：如何防止 Deep Research 编造引用或出现「挂羊头卖狗肉」的错位引文？**
分三步：首先在检索阶段把每条摘录存入带不可变短 ID（如 `E001`）和原文 span 的证据账本，写作时禁止模型手写 URL，只允许引用短 ID；其次后处理程序把短 ID 还原为真实 URL 并拦截悬空 ID；最后运行独立的引文核验器（数字/日期规则匹配 + NLI/Judge 蕴含判断），对未获支撑的论断触发改写、降调或删去。

**Q4：十个网页都写了同一个数字，能否说明交叉验证通过？**
不能。开放网络存在严重的回音室与通稿转载现象，十家二手媒体可能全都在转述同一份存在错误的原始博客。真正的交叉验证必须结合内容去重指纹与来源权威分级（T1/T2 优先），优先追溯至监管公告、财报、论文或官方规范等独立一手源。

**Q5：两个权威来源的数据互相冲突时，研究 Agent 应该怎么处理？**
绝对不能静默丢弃其中一方，更不能擅自取平均值。正确做法是检查三类口径差异：统计时间窗口是否不同、样本范围/定义是否不同、是否为修订前后版本。若仍存在真实分歧，应在报告中显式并列两个数值、各自来源等级与口径说明，把最终判断权留给读者。

**Q6：如何设计 Deep Research 的停止条件，避免浅尝辄止或无限烧钱？**
采用「质量 + 边际收益 + 硬预算」三重门控：质量上检查各子问题是否达到 T1/T2 证据覆盖且无未解释冲突；收益上监控每轮新增独立证据数与单位 Token 信息增益，连续低于阈值即早停；预算上强制设置最大轮次、查询次数、阅读页数、Token 与墙钟超时，触顶后输出当前报告并明确列出未查明缺口。

**Q7：如何系统评测一个 Deep Research 系统的好坏？**
单一的 LLM 总体打分掩盖问题，应拆成四个维度构建 Golden Dataset 回归：信息覆盖率（是否命中专家预设的关键子问题与必查事实）、论断真实性与引文双指标（Citation Recall / Citation Precision）、来源质量（T1/T2 占比与去重后独立信源数）、以及效率指标（端到端耗时、单次成功成本与预算超限率）。
