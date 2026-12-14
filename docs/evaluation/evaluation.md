---
title: "模型评估与幻觉治理：五层金字塔、Judge 校准与发布门禁"
stageId: l2-foundation
trackRole: deep-dive
order: 141
difficulty: 基础
readingTime: 28 分钟
updated: "2026-12"
prerequisites:
  - text: L2-04 评测驱动开发
    link: /learn/l2-foundation/04-eval-driven-dev
  - text: Lab 02 结构化输出与自动评测
    link: /labs/lab02-structured-eval
  - text: RAG 基础
    link: /rag/rag-basics
outcomes:
  - 能够用五层评估金字塔系统拆解从离线自动指标到线上 A/B 实验的成本与信噪比权衡
  - 能够识别 LLM-as-a-Judge 的五类常见偏置，并用交换位置、长度控制、Cohen's Kappa 与 Rogan-Gladen 校准裁判
  - 能够区分 RAG（检索+生成四指标）与 Agent（结果+轨迹、`pass@k` vs `pass^k`）的评估差异
  - 能够将幻觉拆分为事实性与忠实性两类，并设计检测、缓解与按变更类型分级的 CI 发布门禁
---

# 模型评估与幻觉治理

::: tip 对应四阶段主线与可运行实验
从基础评测驱动开发（EDD）到生产级 LLM-as-a-Judge 校准（Rogan-Gladen / Cohen's Kappa / `pass@k` vs `pass^k`），请见 **[L2-04 评测驱动开发](/learn/l2-foundation/04-eval-driven-dev)**、**[L4-02 生产评测与 Judge 校准](/learn/l4-mastery/02-production-evals-judge)**，配套 **[Lab 02](/labs/lab02-structured-eval)** 与 **[Lab 05](/labs/lab05-production-gateway-eval)**。
:::

> **定位与姊妹页分工**：本页是 **模型评估体系与幻觉治理的 Concept Home**，覆盖五层评估金字塔、Judge 偏差治理、RAG/Agent 指标、CI 门禁与幻觉全链路。公开 Benchmark 污染与 Elo/Pass@k 细节见 [评测基准深入](/evaluation/benchmarks)；裁判统计学深度校准见 [LLM-as-Judge 校准手册](/interview/llm-as-judge-calibration-playbook)；CI 门禁与线上灰度见 [LLM 评测与发布门禁实战](/interview/evaluation-release-gates)。

## 一、2025-2026 现状校准

“没有评估体系，一切调优都是盲人摸象。”到 2026 年，LLM 评估完成了三次关键转向：

1. **从“只看公开榜”转向“私有业务集 + 切片门禁”**：MMLU / GSM8K / HumanEval 等早期基准已严重饱和或数据污染；即便 SWE-bench Verified / GPQA Diamond / HLE 等前沿难题也只代表基座通用上限，无法替代 **50–300 条贴近真实分布的企业自有数据集**。
2. **从“单点打分”转向“先校准裁判（Meta-Eval）”**：未经校准的 1–5 分 LLM Judge 往往因位置偏置、长度偏置和误报率扭曲真实通过率。工业实践普遍改用 **二元原子检查清单（Binary Rubric）+ 人工盲评算 Cohen's Kappa + 偏差校正**。
3. **从 `pass@k` 转向 `pass^k`**：研究榜单喜欢看“试 $k$ 次至少对 1 次”（`pass@k`），但生产 Agent 面对的是同一客户重复下单/报销，真正决定 SLA 的是**“连续试 $k$ 次全部稳定成功”的 `pass^k`**。

## 二、评估全景：五层金字塔

```text
               ▲   L5 线上业务实验   A/B 实验、解决率、人工转接率、留存（最真实，反馈最慢）
              ▲▲   L4 专家人类评估   双盲标注、Rubric 仲裁、LMArena（金标准，最贵）
             ▲▲▲   L3 LLM-as-Judge   校准后的二元/Pairwise 裁判（规模化主力）
            ▲▲▲▲   L2 公开基准测试   MMLU-Pro / AIME / GPQA / SWE-bench / BFCL（横向初筛）
           ▲▲▲▲▲   L1 确定性/自动指标 Schema 校验、单测、正则、PPL/BLEU/ROUGE（最快最稳）
```

| 层级 | 典型指标/工具 | 单条成本量级 | 延迟 | 与真实业务相关性 | 最佳使用阶段 |
| --- | --- | ---: | ---: | --- | --- |
| **L1 确定性断言** | JSON Schema、SQL 执行、pytest、引用存在性 | USD 0.00 | < 10 ms | 高（限可验证维度） | **每次 PR 必跑** |
| **L1 传统文本指标** | PPL、BLEU、ROUGE、BERTScore | ~USD 0.00 | < 50 ms | 弱（开放生成失效） | 预训练监控 / 翻译摘要初筛 |
| **L2 公开基准** | MMLU-Pro、GPQA、SWE-bench、BFCL | 中 | 小时级 | 中（防污染/饱和） | 基座模型入围初选 |
| **L3 LLM-as-Judge** | Binary Rubric / Pairwise Judge | USD 0.001–0.02 | 1–3 s | 中–高（**需校准**） | 离线回归与线上抽样监控 |
| **L4 人类专家盲评** | 3 人标注 + Cohen's Kappa 仲裁 | USD 0.50–5.00 | 天–周级 | **最高** | 校准 L3 Judge + 重大发版 |
| **L5 线上 A/B** | 解决率、转人工率、点踩率、单位成本 | 流量机会成本 | 周级 | **终极裁判** | Canary / A/B 放量决策 |

> **PPL（困惑度）易错点**：$\text{PPL} = \exp\!\left(-\frac{1}{N}\sum_{i=1}^{N} \log p(x_i \mid x_{<i})\right)$ 衡量模型对文本序列的平均分支因子。**不同 Tokenizer 的模型绝对不能直接比较 Token 级 PPL**（词表越大，单 Token 切分越粗，数值基数不同）；跨模型对比必须换算为 **Bits-Per-Byte（BPB）**。

## 三、LLM-as-a-Judge 偏差治理与统计学校准

| 用法 | 输入形态 | 优势 | 典型适用场景 |
| --- | --- | --- | --- |
| **Binary Checklist（推荐）** | 单条回复 + 拆解好的 Yes/No 原子核查项 | 方差远低于 1–5 分制，易与人工对齐 | **生产 CI 回归、忠实度、合规检查** |
| **Pairwise（两两比较）** | 同一问题 + `(回复 A, 回复 B)` | 相对判断信噪比高、区分度好 | 新旧 Prompt / 模型版本 A/B 胜率对比 |
| **Reference-Based** | 回复 + 专家参考答案 | 降低裁判自身知识盲区 | 领域问答、复杂规则判定 |

### 五大系统性偏差与缓解动作

| 偏差类型 | 典型表现 | 工程缓解动作 |
| --- | --- | --- |
| **位置偏差（Position Bias）** | 明显偏向先出现（或后出现）的候选答案 | **A/B 交换位置评两次**；仅两次方向一致判胜，否则判 `tie` |
| **长度偏差（Verbosity Bias）** | 偏爱字数更多、条款更细的啰嗦回复 | Rubric 显式惩罚冗余；汇报 **Length-Controlled Win Rate** |
| **自我偏好（Self-Enhancement）** | 用 GPT 评 GPT、Claude 评 Claude 分数偏高 | 选用**第三方异构强模型**当裁判，或多模型裁判多数投票 |
| **格式偏差（Format Bias）** | 偏爱 Markdown 标题、加粗、Emoji 排版 | 评估前剥离纯装饰格式，或把“内容正确”与“排版”拆成独立项 |
| **谄媚/锚定偏差** | 提示中泄露“这是优化后的新版本”或参考分 | **严格双盲匿名**，禁止向裁判暴露模型名或候选身份 |

**裁判先校准，再使用（Meta-Evaluation）**：抽取 100–200 条真实样本由领域专家双盲标注，计算 Judge 与人工的 **Cohen's Kappa（$\kappa$）** 以及敏感度（TPR）和特异度（TNR）。工程经验阈值：$\kappa < 0.4$ 不可用；$0.6 \le \kappa < 0.8$ 可作趋势参考；$\kappa \ge 0.8$ 可接入自动化 CI 门禁。已知 Judge 存在非零误报/漏报时，可用 **Rogan-Gladen 公式**把观测通过率 $p_{\text{obs}}$ 修正为无偏真实通过率估计：

$$\hat{\theta} = \frac{p_{\text{obs}} + \text{TNR} - 1}{\text{TPR} + \text{TNR} - 1}$$

## 四、应用层评估（RAG / Agent）与可运行 Python 工具

- **RAG 拆两段（避免互相背锅）**：检索层看 **`Recall@K`、`MRR`、`NDCG@K`、`Context Precision`**；生成层看 **`Faithfulness`（忠实度，是否无中生有）、`Answer Relevance`（是否答非所问）、`Citation Accuracy`（引用编号与原文是否匹配）**。
- **Agent 拆两层（结果 + 轨迹）**：结果层看任务完成率与最终环境状态断言；轨迹层看工具选择准确率、参数 Schema 合规率、冗余步数、平均 Token/成本与越权尝试次数；稳定性看 **`pass^k = p^k`**（单次成功率 `p = 0.80` 时，连续 5 次全成功 `pass^5` 仅 **`0.328`**，而 `pass@5 = 1 - (1-p)^5` 高达 **`0.9997`**）。

```python
import math

def cohens_kappa(human: list[int], judge: list[int]) -> float:
    """计算二元标注 (0/1) 的 Cohen's Kappa 一致性系数。"""
    n = len(human)
    assert n == len(judge) and n > 0
    tp = sum(1 for h, j in zip(human, judge) if h == 1 and j == 1)
    tn = sum(1 for h, j in zip(human, judge) if h == 0 and j == 0)
    fp = sum(1 for h, j in zip(human, judge) if h == 0 and j == 1)
    fn = sum(1 for h, j in zip(human, judge) if h == 1 and j == 0)
    p_o = (tp + tn) / n
    p_e = ((tp + fn) * (tp + fp) + (tn + fp) * (tn + fn)) / (n * n)
    return 1.0 if abs(1.0 - p_e) < 1e-12 else (p_o - p_e) / (1.0 - p_e)

def rogan_gladen(p_obs: float, tpr: float, tnr: float) -> float:
    """用人工校准集测得的 TPR/TNR 校正 LLM Judge 的观测通过率。"""
    denom = tpr + tnr - 1.0
    if denom <= 0:
        raise ValueError("裁判分辨力不足 (TPR + TNR <= 1)，不可用于估计")
    return max(0.0, min(1.0, (p_obs + tnr - 1.0) / denom))

def pass_at_k_vs_power_k(n: int, c: int, k: int) -> dict[str, float]:
    """给定单题采样 n 次中成功 c 次，对比无偏 pass@k 与稳定性 pass^k。"""
    pass_at_k = 1.0 if n - c < k else 1.0 - math.comb(n - c, k) / math.comb(n, k)
    p_hat = c / n
    pass_pow_k = p_hat ** k
    return {"pass_at_k": round(pass_at_k, 4), "pass_pow_k": round(pass_pow_k, 4)}

# 示例：单次成功率 8/10 (80%)，观察 k=5 时的巨大反差
print(pass_at_k_vs_power_k(n=10, c=8, k=5))
# 输出: {'pass_at_k': 1.0, 'pass_pow_k': 0.3277}
```

## 五、按变更类型分级的 CI 发布门禁

| 变更类型 | 必跑评估维度 | 重点防范风险 |
| --- | --- | --- |
| **Prompt / Few-shot** | Golden、Regression、Schema 合规、TTFT/Token | 修好 A 场景悄悄破坏 B 场景 |
| **RAG 分块 / 召回 / 精排** | `Recall@K`、`Context Precision`、Faithfulness、ACL 越权 | 召回掉点、旧文档污染、跨租户泄密 |
| **SFT / LoRA 微调** | 任务集、停止符 EOS、**通用能力回归**、安全红队 | 过拟合、模板错位、灾难性遗忘 |
| **DPO / RL 对齐** | 长度控制 Pairwise 胜率、危险拒答率、**正常误拒率 FRR** | Reward Hacking、过度拒答、谄媚 |
| **基座模型版本升级** | 全套质量 + 成本 + TTFT/TPOT + 工具调用兼容性 + 安全 | 行为漂移、价格上涨、推理 Token 暴涨 |

## 六、幻觉（Hallucination）分类、检测与缓解

幻觉指模型生成**流畅自信但与客观事实或给定上下文矛盾/无依据**的内容，工程上必须拆成两类分别治理：

- **事实性幻觉（Factuality）**：违背客观世界知识（编造论文 DOI、过时股价、虚构法条）。根因是参数记忆有损压缩、知识截止与长尾欠覆盖。
- **忠实性幻觉（Faithfulness）**：违背或超出**当前给定的上下文/检索材料**（RAG 脑补文档没写的数字、摘要篡改主语）。根因是先验知识压过上下文、长窗注意力分散与对齐奖励“自信回答”。

| 治理环节 | 核心技术 | 成本/延迟 | 效果边界 |
| --- | --- | --- | --- |
| **事前预防（架构）** | **RAG + 强引用溯源 + 工具实时查询** | 中 | 事实性问题最有效，需先保检索召回 |
| **事前预防（提示/解码）** | 授权说“不知道”、`evidence` 字段前置、低温度 `0.0–0.2` | 极低 | 缓解忠实性幻觉，无法补齐缺失事实 |
| **事中/事后检测** | NLI 蕴含模型 / 二元 Faithfulness Judge / 逐字 `quote` 子串校验 | 低–中 | 可拦截绝大多数无依据数字与伪造引用 |
| **不确定性检测** | **SelfCheckGPT**（多采样语义一致性）、Token 熵 / 语义熵 | 高（多采样） | 适合无外部知识源的高价值离线核查 |
| **训练期校准** | 诚实性偏好对齐（正确拒答 > 瞎猜）、RLVR 惩罚胡编 | 高 | 改善模型“知道自己不知道”的校准度 |

## 七、常见踩坑与排障表

| 现象 | 常见根因 | 修复方案 |
| --- | --- | --- |
| **离线评测 95 分，上线用户狂点踩** | 评测集全是开发自己拍脑袋造的简单题，与真实脏输入分布脱节 | 用**脱敏后的真实线上高频 + 长尾失败日志**重构评估集，每周回流 |
| **1–5 分 Judge 打分几乎全是 4 分，拉不开差距** | 评分标准含糊（“4 分良好，3 分一般”），模型倾向安全中庸分 | 拆成 **3–5 条二元 Yes/No 原子核查项**，每条配明确反例 |
| **RAG 生成答案错，盲目换更贵模型仍无效** | 根因是检索阶段 `Recall@5` 只有 55%，正确文档根本没进上下文 | 强制**先查检索再查生成**：把 Oracle 正确文档直接喂给模型测上限 |
| **微调后公开榜大涨，私有题没涨** | 训练集混入了公开基准或近重复测试题（数据污染/泄漏） | 训练前对评估集做 MinHash + 语义近似去重；设立团队不可见 Holdout 集 |

::: details 实战起步：2 天搭出最小可用评估闭环（EDD）
1. **Day 1 上午**：从真实用户问题/工单挑 **50–100 条**（60% 高频 + 25% 边界 + 15% 已知失败/对抗），建立 JSONL 版本化数据集。
2. **Day 1 下午**：先写**确定性代码断言**（JSON Schema、必填字段、引用 ID 存在性、延迟/Token 上限），覆盖所有能用代码判定的维度。
3. **Day 2 上午**：对剩余语义维度写 2–3 条 **Binary Rubric**，用异构强模型跑 Judge，**人工盲评 50 条核对 Cohen's Kappa >= 0.7**。
4. **Day 2 下午**：接入 GitHub Actions / CI，把评估报告（含切片对比与成本变化）自动贴到每个 PR 评论区，上线后每周把差评脱敏回流进数据集。
:::

## 八、延伸阅读

- [L2-04 评测驱动开发](/learn/l2-foundation/04-eval-driven-dev) 与 [Lab 02](/labs/lab02-structured-eval)
- [L4-02 生产评测与 Judge 校准](/learn/l4-mastery/02-production-evals-judge) 与 [Lab 05](/labs/lab05-production-gateway-eval)
- [评测基准深入](/evaluation/benchmarks)：数据污染检测、SWE-bench、Elo 与统计显著性
- [LLM-as-Judge 校准手册](/interview/llm-as-judge-calibration-playbook)：偏置拆解与置信区间估算
- [RAG 进阶](/rag/rag-advanced)：检索与生成两段式 RAG 评估细节

## 九、高频面试追问

**Q1：不同模型之间可以直接比较困惑度（PPL）吗？为什么？**
不能直接比。PPL 是按 **Token 数量 $N$** 取几何平均的；不同模型使用不同 Tokenizer 与词表大小，同一句中文 A 模型切 10 个 Token、B 模型切 18 个 Token，切得越细往往单 Token 预测越容易、PPL 数值天然偏低。跨 Tokenizer 比较语言建模能力必须统一归一化到字节或字符维度，即 **Bits-Per-Byte（BPB）**。

**Q2：为什么 2026 年大家越来越推荐用“二元原子检查项”而不是“1–5 分制”做 LLM Judge？**
1–5 分制（Likert 量表）中“3 分和 4 分的边界”高度主观，不仅 LLM Judge 自己跨批次漂移大，连两位人类专家的一致性（Kappa）也常低于 0.5，且分数扎堆在 4 分失去区分度。把任务拆成独立的 `Yes/No` 核查点（如“是否包含正确金额？”“是否捏造了未提供的条款？”），既大幅提升人工与裁判的一致率，又能直接做失败归因分布统计。

**Q3：`pass@k` 和 `pass^k` 分别衡量什么？为什么 Agent 上线必须看 `pass^k`？**
`pass@k` 衡量“独立尝试 $k$ 次，**至少成功 1 次**的概率”，反映能力上限（适合有自动单测可筛选的离线代码生成）；`pass^k` 衡量“独立尝试 $k$ 次，**全部成功**的概率”（$p^k$），反映生产可靠性与一致性。例如单次成功率 85% 看似不错，但一个用户连续发起 5 次任务全不翻车的 `pass^5` 只有 **44.4%**，在企业客服或财务自动化里远远不够。

**Q4：怎么用极低成本证明你搭的 LLM Judge 是可信的，而不是“用幻觉评幻觉”？**
做 **Meta-Evaluation**：随机分层抽取 100–200 条（包含正负例与边界），由领域专家在不看 Judge 结论的情况下盲评；计算 **Cohen's Kappa、TPR、TNR** 与混淆矩阵。先迭代修改 Judge 的 Rubric 直到 $\kappa \ge 0.75\text{–}0.8$；之后在全量评测集上应用 **Rogan-Gladen 公式**校正观测通过率，并给出不确定性区间；每月抽检 30–50 条新样本监控 Judge 是否随业务分布漂移。

**Q5：为什么模型总是“宁愿一本正经胡说八道，也不肯说不知道”？**
源于预训练与后训练的双重激励错配：1）预训练语料（百科、教程、问答）里绝大多数是自信陈述，“我不知道”占比极低；2）传统二元考试评测与 RLHF 标注规则常常给“答对 +1、答错 0、拒答 0”（像蒙选择题一样鼓励瞎猜），模型在期望收益最大化下自然学会自信胡编。缓解需要在评测和对齐奖励中明确做到 **`答对 > 诚实拒答 > 自信胡编`**。

**Q6：老板问“能不能把幻觉降到 0%”，你怎么专业回应？**
明确指出**基于概率自回归生成的 LLM 无法从数学上将开放域幻觉降到绝对 0%**，但工程上可以把**“对业务产生危害的未检出幻觉”压到极低且可兜底**：1）强约束高风险事实必须走数据库/工具/RAG 精确检索而非参数记忆；2）要求逐字 `quote` 引用并做确定性子串/数字核对；3）对低置信度或校验不通过的回复自动拒答或转人工复核，并建立事后可追溯审计链路。
