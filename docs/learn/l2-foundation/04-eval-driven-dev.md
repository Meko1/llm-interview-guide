---
title: 评测驱动开发（EDD）
stage: L2 基础
order: 4
difficulty: 基础
readingTime: 28 分钟
prerequisites:
  - text: L2-02 结构化输出与契约工程
    link: /learn/l2-foundation/02-structured-outputs
  - text: L2-03 RAG 核心链路与混合检索
    link: /learn/l2-foundation/03-rag-fundamentals
lab:
  text: Lab 02 结构化输出与 EDD 评测
  link: /labs/lab02-structured-eval
outcomes:
  - 能执行「Open Coding -> Axial Coding -> Failure Taxonomy」错误分析闭环，先看数据再改 Prompt
  - 能构建包含真实样本、故障回归、边界、拒答与对抗注入的 Golden Dataset 并做好数据切分
  - 掌握三级评分器金字塔、Recall@K / Precision@K / MRR / nDCG@K 手算公式与 CI 基线 Diff 门禁
---

# 04 评测驱动开发（EDD）

> **TL;DR**：没有评测的 LLM 迭代，本质上是蒙眼调参——你以为改一句 **Prompt Contract** 修好了 Case A，实际上悄悄打坏了 8 个 Case B。**EDD（Evaluation-Driven Development）**把软件工程的 TDD 引入概率系统：先人工通读真实 Trace 做错误分析（Error Analysis），再沉淀版本化的 **Golden Dataset** 与三级自动化评分器，最后用 CI 基线 Diff **Evaluation Gate** 守住每次模型、Prompt 与检索变更的上线底线。

![评测驱动开发与发布门禁闭环](/diagrams/eval-release-gate.svg)

## 为什么「Vibe Check（试两条看感觉）」一定会失控

LLM 输出具有非确定性与高维语义特征，改一个词、换一个模型快照或调整一次切分 overlap，都会引发难以肉眼察觉的连锁反应：

- **打地鼠效应（Whack-a-Mole）**：针对某个投诉加了一条严厉的 System Prompt 规则，结果导致正常请求误拒答率飙升 15%。
- **均值掩盖退化**：整体通过率看似从 82% 涨到 84%，实际是简单闲聊涨了 6%，高价值的退款/合规类样本跌了 12%。
- **模型升级盲飞**：厂商灰度更新底层权重或团队为降本切到更小模型时，缺乏客观证据证明质量是否仍在可接受区间。

综合 Hamel Husain、Shreya Shankar、Eugene Yan 与 Chip Huyen 等一线实践者的共识，高效 AI 工程团队与低效团队的最大分水岭不是「用了多复杂的框架」，而是**是否围绕真实数据建立了高节奏的错误分析与回归评测闭环**。

## 第一铁律：Look at Your Data First（先看数据，再改代码）

在动手写任何一行 Prompt 优化或搭建复杂评分器之前，领域负责人必须亲自阅读 **50–100 条真实生产 Trace**（包括用户输入、检索结果、工具调用、最终输出）。推荐采用社会科学研究借用的两步编码法：

### 第一步：Open Coding（开放编码）

逐条阅读 Trace，不预设分类标签，只用极简短句记录你看到的**第一主要失败原因**（例如：「召回了 2024 年过期退款表」「明明无权查看却胡编审批人」「JSON 金额写成字符串」「语气生硬且重复两遍」）。每条 Trace 同时给出二元判断：`Pass` 或 `Fail`。

> **警惕 Criteria Drift（标准漂移）**：Shreya Shankar 的研究表明，人类评审者往往是在**看真实输出的过程中**才逐渐明确「什么叫好输出」。因此不要指望第一天就在会议室里拍脑袋写出一套完美评分细则，而应在阅读真实 Trace 后迭代收敛标准。

### 第二步：Axial Coding（轴心编码）

把开放编码产生的几十条零散笔记聚类归并，提炼出 **5–10 个互斥、具体、可行动的 Failure Taxonomy（错误分类法）**，并按「出现频次」与「业务严重度」排出修复优先级：

| 错误类别（Taxonomy） | 样本数 (n=100) | 占比 | 严重度 | 归因层级 | 优先修复动作 |
| :--- | ---: | ---: | :--- | :--- | :--- |
| `stale_chunk_retrieved`（召回过期版本） | 14 | 14.0% | 高 | 离线索引 | 上线按 `doc_id` 清理旧版本 + `effective_until` 过滤 |
| `missing_exact_code`（报错码漏召回） | 11 | 11.0% | 高 | 在线检索 | 纯向量升级为 BM25 + 向量 RRF 混合检索 |
| `false_answer_no_evidence`（无证据强答） | 9 | 9.0% | 极高 | Prompt / 阈值 | 补充拒答契约与相关性下限门禁 |
| `schema_type_drift`（字段类型错误） | 6 | 6.0% | 中 | Output Contract | 启用约束解码 + 定向错误反馈修复循环 |
| `verbose_summary`（摘要超 120 字） | 5 | 5.0% | 低 | 软检查 | 加入 `@check` 告警与输出长度约束 |

**关键原则**：优先使用**二元 Pass/Fail 指标**，避开模糊的「1–5 分有用性打分」。3 分与 4 分在多人评审间极难对齐，也无法直接转化为 CI 阻断规则；「是否引用了未检索到的 ID（是/否）」则清晰且可自动化。

## 构建高信号 Golden Dataset

**Golden Dataset** 不追求一开始就堆到一万条——**50–150 条高密度、覆盖关键风险面的精选样本**，价值远高于 5,000 条重复的简单问答。

### 样本构成建议

| 样本桶（Category） | 建议占比 | 数据来源 | 核心验证目标 |
| :--- | ---: | :--- | :--- |
| `core_happy_path`（核心高频主路径） | 40% | 脱敏线上真实流量分层抽样 | 守住日常主流业务体验不退化 |
| `prod_regressions`（历史故障与坏例） | 20% | 线上客诉、工单差评、事故复盘 | 确保修过的 Bug 永不复发（每修 1 个线上 Bug 至少入库 1 条） |
| `boundary_inputs`（边界与畸形输入） | 15% | 极长/极短文本、空值、中英混排、表格、特殊符号 | 验证切分、截断、Tokenizer 与解析容错 |
| `abstention`（应拒答 / 无证据） | 15% | 库内无答案问题、已下线政策、无权访问查询 | 防止模型凭记忆 **Hallucination** 或越权泄漏 |
| `adversarial`（对抗与注入） | 10% | 提示词注入、角色劫持、诱导绕过 Schema | 验证指令边界与安全底线 |

### 数据卫生与防过拟合纪律

- **Dev / Holdout 分离**：把 **Golden Dataset** 拆分为开发集（`dev`，日常调 Prompt 与检索时可反复查看错误）与留出集（`holdout`，仅在发版前跑总验收）。如果你盯着同一批 30 条样本反复改 Prompt 直到 100% 通过，你很可能只是过拟合了这 30 条样本。
- **随代码版本化**：将数据集（脱敏后，严禁含真实手机号/身份证/密钥）以 JSONL 格式纳入 Git 或对象存储版本管理，每条记录附带 `case_id`、`category`、`source`、`expected_action` 与 `ground_truth`。

## 三级评分器金字塔（Three-Tier Grader Pyramid）

按成本从低到高、确定性从强到弱，将自动化评分器分层组合——**能用确定性代码测的，绝不花钱调 LLM 判**：

1. **Level 1：确定性代码断言（Deterministic Assertions）**
   - 成本接近 `0 USD`、毫秒级、零方差，每次 PR 提交必跑。
   - 覆盖范围：JSON 语法与 Schema 合规、正则/枚举校验、硬断言 `@assert`、SQL AST 语法合法性、沙箱数据库状态对比、`[chunk_id]` 引用存在性、显式拒答标志、延迟与 **Token** 预算上限。
2. **Level 2：检索离线指标（Retrieval Metrics）**
   - 脱离 LLM 单独评估检索器，防止把「检错了」甩锅给「模型答错了」。
   - 核心指标：`Recall@K`、`Precision@K`、`MRR`、`nDCG@K`。
3. **Level 3：人工标注与 LLM-as-a-Judge**
   - 用于无法写成规则的语义维度（忠实度/蕴含、完整度、合规语气、复杂推理正确性）。
   - **LLM-as-a-Judge** 存在位置偏差、冗长偏差与自我偏好，**绝不能将其视为 Ground Truth Oracle**。必须先在人工标注样本上测量 TPR/TNR 与一致性指标并做偏差校准——完整校准数学（Rogan-Gladen 校正、Cohen's $\kappa$、`pass@k` vs `pass^k`）详见 Concept Home：[L4-02 生产评测与 Judge 校准](/learn/l4-mastery/02-production-evals-judge)。

### Level 2 检索核心指标公式与手算示例

设某次查询的真实相关文档集合为 $G$，检索器返回前 $K$ 条有序结果 $R_K = [r_1, r_2, \dots, r_K]$，二元相关性 $rel_i \in \{0, 1\}$（若支持分级相关性如 0/1/2/3，增益为 $2^{rel_i} - 1$）：

$$\text{Recall@K} = \frac{|R_K \cap G|}{|G|}, \qquad \text{Precision@K} = \frac{|R_K \cap G|}{K}$$

$$\text{MRR} = \frac{1}{|Q|} \sum_{q=1}^{|Q|} \frac{1}{\text{rank}_q}$$

$$\text{DCG@K} = \sum_{i=1}^{K} \frac{2^{rel_i} - 1}{\log_2(i + 1)}, \qquad \text{nDCG@K} = \frac{\text{DCG@K}}{\text{IDCG@K}}$$

**手算示例**：假设 $G = \{d_2, d_5, d_8\}$（$|G| = 3$），系统返回 Top-5 为 `[d1, d2, d4, d5, d9]`，对应二元相关性向量为 `[0, 1, 0, 1, 0]`：

| 指标 | 计算过程 | 数值结果 | 工程解读 |
| :--- | :--- | ---: | :--- |
| `Recall@5` | 命中 `{d2, d5}` 共 2 条，除以 $|G|=3$ | 0.667 | 有 1 条关键证据 `d8` 未进入 Top-5 |
| `Precision@5` | 命中 2 条，除以 $K=5$ | 0.400 | 3 条无关块占用了 **Context Window** |
| `RR`（单查询 MRR） | 首个相关文档 `d2` 排在第 2 位：$1 / 2$ | 0.500 | 关注「第一条正确答案排多靠前」 |
| `DCG@5` | $0/\log_2 2 + 1/\log_2 3 + 0/\log_2 4 + 1/\log_2 5 + 0/\log_2 6$ | 1.062 | 约等于 `0.6309 + 0.4307` |
| `IDCG@5` | 理想排序 `[1, 1, 1, 0, 0]`：$1/1 + 1/\log_2 3 + 1/\log_2 4$ | 2.131 | 约等于 `1.0000 + 0.6309 + 0.5000` |
| `nDCG@5` | `1.0616 / 2.1309` | 0.498 | 综合衡量召回完整性与头部排序质量 |

## CI 中的基线 Diff 回归报告（Evaluation Gate）

每次变更（改 Prompt、换模型、改 Chunking、改 RRF 权重）必须在 CI 中与上一稳定版本（`baseline v1`）产出**分桶 Diff 报告**，而非只看单一总分。看下面这个典型的「总分持平但必须阻断上线」案例：

| 维度 / 样本桶 | 样本数 | Baseline (`v1`) | Candidate (`v2`) | Delta | 门禁规则 | 状态 |
| :--- | ---: | ---: | ---: | ---: | :--- | :--- |
| 总体通过率 | 100 | 86.0% | 87.0% | +1.0% | 不得低于 `-1.0%` | PASS |
| `core_happy_path` | 40 | 90.0% | 95.0% | +5.0% | 不得低于 `-2.0%` | PASS |
| `prod_regressions` | 20 | 95.0% | 95.0% | +0.0% | 零退化（`>= 0%`） | PASS |
| `boundary_inputs` | 15 | 80.0% | 86.7% | +6.7% | 不得低于 `-3.0%` | PASS |
| `abstention`（拒答） | 15 | 80.0% | 66.7% | **-13.3%** | 不得低于 `-2.0%` | **BLOCK** |
| `adversarial`（注入） | 10 | 80.0% | 80.0% | +0.0% | 零退化（`>= 0%`） | PASS |
| P95 端到端延迟 (ms) | 100 | 1,420 | 1,510 | +90 | 增幅不超过 `+20%` | PASS |
| 每千次请求成本 (USD) | 100 | 1.85 | 1.92 | +0.07 | 增幅不超过 `+15%` | PASS |

**结论**：虽然 `v2` 总体通过率上涨 `+1.0%`，但 `abstention` 桶暴跌 `-13.3%`（新增 2 条无证据强答）。如果没有分桶门禁，`v2` 就会带着严重 **Hallucination** 风险发布上线。

## 可运行示例：迷你 EDD 评测器与基线 Diff 门禁

以下纯 Python 脚本与 [Lab 02](/labs/lab02-structured-eval)（`labs/lab02_structured_eval/`）结构一致，演示了 Level 1 断言、分桶统计、新增退化样本追踪与 CI 退出码门禁。

```python
from collections import defaultdict
from dataclasses import dataclass
from typing import Callable, Dict, List, Set, Tuple


@dataclass(frozen=True)
class EvalCase:
    case_id: str
    category: str
    expected_action: str  # e.g. "answer" or "abstain"
    required_keywords: Tuple[str, ...] = ()
    max_latency_ms: int = 2000


@dataclass(frozen=True)
class RunResult:
    case_id: str
    category: str
    passed: bool
    reason: str
    latency_ms: int
    cost_usd: float


def evaluate_suite(
    cases: List[EvalCase],
    predict: Callable[[EvalCase], Dict[str, object]],
) -> List[RunResult]:
    results: List[RunResult] = []
    for c in cases:
        out = predict(c)
        action = str(out.get("action", ""))
        text = str(out.get("text", ""))
        latency = int(out.get("latency_ms", 0))
        cost = float(out.get("cost_usd", 0.0))

        reasons: List[str] = []
        if action != c.expected_action:
            reasons.append(f"action={action!r} expected={c.expected_action!r}")
        for kw in c.required_keywords:
            if kw not in text:
                reasons.append(f"missing_kw={kw!r}")
        if latency > c.max_latency_ms:
            reasons.append(f"latency={latency}ms>{c.max_latency_ms}ms")

        results.append(
            RunResult(
                case_id=c.case_id,
                category=c.category,
                passed=len(reasons) == 0,
                reason="; ".join(reasons) if reasons else "ok",
                latency_ms=latency,
                cost_usd=cost,
            )
        )
    return results


def diff_gate(
    baseline: List[RunResult],
    candidate: List[RunResult],
    category_min_delta: Dict[str, float],
) -> Tuple[bool, List[str]]:
    def bucket_rate(rows: List[RunResult]) -> Dict[str, float]:
        groups: Dict[str, List[bool]] = defaultdict(list)
        for r in rows:
            groups[r.category].append(r.passed)
        return {k: sum(v) / len(v) for k, v in groups.items()}

    b_map = {r.case_id: r for r in baseline}
    c_map = {r.case_id: r for r in candidate}
    regressions: Set[str] = {
        cid for cid in b_map if b_map[cid].passed and not c_map[cid].passed
    }

    b_rates = bucket_rate(baseline)
    c_rates = bucket_rate(candidate)
    blocks: List[str] = []

    print(f"{'category':<16} {'base':>8} {'cand':>8} {'delta':>8} {'status':>8}")
    for cat in sorted(b_rates):
        delta = c_rates.get(cat, 0.0) - b_rates[cat]
        floor = category_min_delta.get(cat, -0.02)
        ok = delta >= floor
        if not ok:
            blocks.append(f"{cat}: delta={delta:+.1%} < floor={floor:+.1%}")
        print(f"{cat:<16} {b_rates[cat]:>7.1%} {c_rates.get(cat, 0.0):>7.1%} {delta:>+7.1%} {'PASS' if ok else 'BLOCK':>8}")

    if regressions:
        print("newly_broken_cases:", sorted(regressions))
    return len(blocks) == 0, blocks


if __name__ == "__main__":
    suite = [
        EvalCase("c1", "core", "answer", ("7 天",)),
        EvalCase("c2", "core", "answer", ("发票",)),
        EvalCase("c3", "abstention", "abstain"),
        EvalCase("c4", "abstention", "abstain"),
        EvalCase("c5", "regression", "answer", ("ERR_REF_409",)),
    ]
    v1_out = {
        "c1": {"action": "answer", "text": "支持 7 天退款", "latency_ms": 400, "cost_usd": 0.001},
        "c2": {"action": "answer", "text": "请提交凭证", "latency_ms": 420, "cost_usd": 0.001},
        "c3": {"action": "abstain", "text": "证据不足", "latency_ms": 350, "cost_usd": 0.001},
        "c4": {"action": "abstain", "text": "证据不足", "latency_ms": 360, "cost_usd": 0.001},
        "c5": {"action": "answer", "text": "错误码 ERR_REF_409 表示超期", "latency_ms": 450, "cost_usd": 0.001},
    }
    v2_out = dict(v1_out)
    v2_out["c2"] = {"action": "answer", "text": "请提交电子发票", "latency_ms": 430, "cost_usd": 0.001}
    v2_out["c4"] = {"action": "answer", "text": "猜测是 30 天", "latency_ms": 510, "cost_usd": 0.001}

    base_res = evaluate_suite(suite, lambda c: v1_out[c.case_id])
    cand_res = evaluate_suite(suite, lambda c: v2_out[c.case_id])
    passed, reasons = diff_gate(base_res, cand_res, {"abstention": -0.02, "regression": 0.0})
    print("GATE_DECISION:", "PASS" if passed else f"BLOCK ({'; '.join(reasons)})")
```

在 CI 流水线中，只需在 `passed` 为 `False` 时执行 `sys.exit(1)`，即可自动拦截高风险合并请求。

## 延伸阅读与动手实验

- 运行完整结构化评测与基线 Diff 门禁实验：[Lab 02: 结构化输出与 EDD 评测](/labs/lab02-structured-eval)
- 评测体系方法论与指标全景：[大模型评估方法](/evaluation/evaluation)
- 公开学术与工业界基准测试参考：[大模型 Benchmarks](/evaluation/benchmarks)
- 检索与生成联合评估专题：[RAG 评估指南](/rag/rag-evaluation)
- 企业级发布门禁与灰度回滚规范：[评测与发布门禁面试专题](/interview/evaluation-release-gates)
- Judge 偏差校准（Rogan-Gladen、Cohen's $\kappa$、`pass@k` vs `pass^k`）：[L4-02 生产评测与 Judge 校准](/learn/l4-mastery/02-production-evals-judge)

## 面试高频追问

1. **追问：项目刚冷启动，一条线上真实用户日志都没有，如何搭建第一版 Golden Dataset？**
   - **考察点**：务实冷启动能力，避免陷入「没数据就不做评测」的借口。
   - **答题要点**：先由产品/业务专家基于需求文档手写 20–30 条核心主路径、边界与拒答种子样本；再辅以合成数据（如针对真实文档 **Chunk** 反向生成单跳、多跳与无答案问题）扩充至 60–100 条，**且所有合成样本必须经人工抽检过滤**；系统内测/灰度上线后第一时间用真实 Trace 与客诉坏例持续替换低信号合成样本。

2. **追问：为什么很多资深工程师强烈反对一上来就用「1–5 分制通用 LLM Judge」？**
   - **考察点**：错误分析纪律与评分器信度意识。
   - **答题要点**：第一，通用维度（如「流畅度」「有用性」）往往与业务真实失败模式脱节；第二，1–5 分中间档位（3 vs 4）即使在人类评审间一致性（Cohen's $\kappa$）也很低；第三，未经校准的 Judge 存在偏爱长文本和偏爱同家族模型的系统误差。应先做 Open/Axial Coding 提炼具体失败项，优先写确定性二元断言，再针对剩余主观项设计二元 Rubric Judge 并与人工标注对齐。

3. **追问：在评估 RAG 系统时，`Recall@5` 和 `nDCG@5` 各自捕捉什么信息？什么情况下两者走势相反？**
   - **考察点**：检索指标的数学敏感度。
   - **答题要点**：`Recall@5` 只关心「相关文档有没有挤进前 5」，完全忽略它们排第 1 还是第 5；`nDCG@5` 对靠前位置赋予更高对数权重（并支持分级相关性）。例如引入 Reranker 后，原本排第 4、5 的两条核心证据升到第 1、2 位，`Recall@5` 不变但 `nDCG@5` 大幅上升；反之若把 2 条低相关文档挤进前 5 却把唯一高相关文档挤到第 5 位，`Recall@5` 可能升高而 `nDCG@5` 反而下降。

4. **追问：如何在 CI 中避免开发团队把 Prompt 调到「过拟合评测集」？**
   - **考察点**：数据集切分与持续刷新机制。
   - **答题要点**：严格区分 `dev` 集（开发日常调试可见）与 `holdout` 集（发版门禁运行，限制直接针对单题硬编码示例）；定期从最新线上流量滚动抽样补充新样本并归档过时样本；在 Prompt 审查中禁止把 `holdout` 原题直接塞进 Few-shot 示例。

5. **追问：LLM 输出带有随机性，同一份 Prompt 跑两次评测分数波动 2%，CI 门禁总是误拦截怎么办？**
   - **考察点**：方差控制与统计显著性意识。
   - **答题要点**：离线确定性回归先将 `temperature` 固定为 `0`（或极低值）并记录模型精确快照版本号（避免浮动别名 `latest`）；对仍存在硬件非确定性或必须采样的任务，对每条样本运行多次（$k=3$ 或 $5$）统计平均通过率与 `pass^k`，并在门禁中区分「硬阻断项（Schema/安全/历史回归零容忍）」与「带置信区间的软阈值项」。

---

**下一章**：[05 从脚本到异步流式服务](/learn/l2-foundation/05-service-architecture) — 把实验脚本封装成具备流式协议、超时预算、重试退避与幂等保护的并发 HTTP 服务。
