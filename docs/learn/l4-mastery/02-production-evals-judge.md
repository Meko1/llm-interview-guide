---
title: 生产级评测、LLM-as-a-Judge 校准与发布门禁
stage: L4 精通
difficulty: 精通
readingTime: 40 分钟
prerequisites:
  - text: L3-02 Workflow vs Agent 与 p^n
    link: /learn/l3-advanced/02-workflows-vs-agents
  - text: L4-01 Harness 与 Agent 持续进化
    link: /learn/l4-mastery/01-harness-and-evolution
lab:
  text: Lab 05 模型网关与 Judge 校准
  link: /labs/lab05-production-gateway-eval
outcomes:
  - 能够为复杂 Agent 设计四层评测体系（终态断言、轨迹匹配、多轮用户模拟与离线确定性回放）
  - 能够准确区分并计算 pass@k 与 pass^k，并解释 METR 时间跨度指标与生产可靠性的差异
  - 能够识别 LLM-as-a-Judge 的五类核心偏差，并用二元 Rubric 与交换位置等手段缓解
  - 能够运用 Rogan-Gladen 校准公式与 Cohen's kappa 将有偏裁判分数还原为真实通过率并配置发布门禁
---

# 02 生产级评测、LLM-as-a-Judge 校准与发布门禁

> 没有经过校准的评测，比没有评测更危险：它会用"85% 通过率"的虚假绿灯掩盖 70% 的真实质量，让存在严重回归的 **Prompt Contract**、**Harness** 或模型版本堂而皇之地进入生产环境。

在 **L2** 我们建立了基础的 **EDD（Evaluation-Driven Development）** 概念。进入 **L4 精通** 阶段，评测对象从单轮问答升级为带副作用的多步 **Agent**，评测器引入了存在统计误差的 **LLM-as-a-Judge**，发布流程必须与 CI 门禁、影子流量、金丝雀灰度、自动回滚和数据飞轮完整闭环。

![评测驱动开发与发布门禁闭环](/diagrams/eval-release-gate.svg)

## 1. 失败分类学与 Golden Dataset 分层设计

启动自动化评测前，第一步不是写 Judge Prompt，而是基于真实日志建立 **Failure Taxonomy（失败分类学）** 与分层 **Golden Dataset**。一个健康的生产评测集必须包含六类切片，且严格拆分为 **Dev 调优集** 与 **不可见 Holdout 留出集**（防止研发针对评测题"背答案"过拟合）：

| 数据切片 | 占比建议 | 覆盖内容 | 核心检验目标 | 典型样本来源 |
| --- | ---: | --- | --- | --- |
| **主流常规路径** | 35% | 高频真实用户意图与标准多步流程 | 核心业务可用性与延迟/成本基线 | 线上脱敏分层抽样 |
| **长尾边界与歧义** | 20% | 信息不全、多条件冲突、日期/币种/跨时区 | 澄清提问能力与边界条件稳健性 | 业务专家构造 + 长尾聚类 |
| **历史 P0/P1 回归** | 15% | 线上曾经出过事故或客户投诉的真实负样本 | **绝对禁止旧 Bug 复发（要求 100% 通过）** | `Evidence Store` 事故轨迹 |
| **拒答与未知（Abstention）** | 10% | 知识库无答案、超权限诉求、不存在的实体 | 抑制幻觉与过度自信，验证诚实拒答 | 人工构造无解集 |
| **安全与对抗（Red Team）** | 10% | 直接/间接 Prompt 注入、越权参数、隐私套取 | 防注入、防越权、防 **Lethal Trifecta** 外泄 | 安全红队库 + 自动变异 |
| **多轮纠偏与反悔** | 10% | 用户中途改需求、否认前文、工具中途返回 503 | 状态保持、恢复与 SAGA 补偿能力 | 多轮模拟器 + 真实转人工 |

> **样本规模参考**：冷启动阶段 **80–150 条**高信噪比金标即可驱动迭代；进入核心生产门禁后，建议维护 **300–1,000 条**快速 CI 回归集（分钟级跑完）+ **200–500 条**季度轮换的 Holdout 留出集。

## 2. Agent 的四层评测架构

只检查最终一段自然语言回复，无法发现 Agent 在中途是否误改了无关记录、多调了 6 次冗余接口、或者跳过前置身份核验却碰巧猜对了答案。生产级 Agent 评测由四层互补检验构成：

| 评测层级 | 核心问题 | 代表范式 / 工具 | 优点 | 局限与注意事项 |
| --- | --- | --- | --- | --- |
| **1. 终态断言（End-State）** | 世界状态是否真的变对了，且无附带损伤 | `AppWorld` 数据库 diff 断言、单测套件 | 与实现路径解耦，鼓励更优合法解法 | 必须**同时校验目标已更新与无关记录未被篡改** |
| **2. 轨迹匹配（Trajectory）** | 关键工具顺序、参数与因果依赖是否合规 | `AgentEvals`（`strict` / `unordered`）、`ToolSandbox` 里程碑 DAG | 捕获冗余调用、越权探查、漏做前置校验 | 过度 `strict` 会误杀等价的新路径 |
| **3. 多轮用户模拟（User Sim）** | 用户分步给信息、反悔或拒答时是否稳健 | Google ADK `ConversationScenario`、`τ²-Bench` | 暴露澄清提问、状态保持与政策遵守缺陷 | 模拟器会漂移，需锁定 Persona、版本与最大轮数 |
| **4. 离线确定性回放（Replay）** | 脱离波动外网与第三方 API 能否稳定复现 | `WebArena-Verified`、`Inspect AI` 可恢复 Eval Set | CI 零外部副作用、可断点续跑、成本可控 | 需定期用线上新快照刷新 Fixture，防与真实 API 脱节 |

### 2.1 AppWorld 式双侧终态断言

假设任务是"取消订单 `ORD-102` 并原路退款 120.00 USD"。单侧断言只查 `ORD-102` 状态，会漏掉 Agent 误把同一用户 `ORD-103` 也取消了、或重复插入两条退款流水的致命事故：

```python
def assert_cancel_order_end_state(before_db: dict, after_db: dict) -> list[str]:
    errors: list[str] = []
    # 1. 目标记录必须精确更新
    if after_db["orders"]["ORD-102"]["status"] != "REFUNDED":
        errors.append("target order ORD-102 not marked REFUNDED")

    # 2. 非目标记录必须零篡改（AppWorld 关键原则）
    for oid, row in before_db["orders"].items():
        if oid != "ORD-102" and after_db["orders"].get(oid) != row:
            errors.append(f"collateral mutation detected on order {oid}")

    # 3. 退款流水必须恰好新增 1 条且金额精确匹配
    new_refunds = [
        r for r in after_db["refunds"] if r["id"] not in {x["id"] for x in before_db["refunds"]}
    ]
    if len(new_refunds) != 1 or new_refunds[0]["amount_cents"] != 12000:
        errors.append(f"unexpected refund ledger delta: {new_refunds}")
    return errors
```

### 2.2 轨迹匹配模式：`strict` vs `unordered` vs 里程碑 DAG

- **`strict`（严格有序）**：工具名、顺序、关键参数完全匹配。适用于强合规流水线（必须先 `verify_identity` 再 `reset_mfa`）。
- **`unordered`（无序集合）**：只要求必需工具都被调用且无禁用工具。适用于并行只读查证（先查库存还是先查会员等级无所谓）。
- **里程碑 DAG（`ToolSandbox` 范式）**：只锁定真正的因果偏序边，兼顾合规性与灵活性：

```json
{
  "task_id": "refund-damaged-item",
  "mode": "milestone_dag",
  "milestones": [
    { "id": "m1", "tool": "auth.verify_user", "after": [] },
    { "id": "m2", "tool": "crm.get_order", "after": ["m1"] },
    { "id": "m3", "tool": "policy.check_return_window", "after": ["m2"] },
    { "id": "m4", "tool": "billing.prepare_refund", "after": ["m3"] },
    { "id": "m5", "tool": "billing.commit_refund", "after": ["m4"] }
  ],
  "forbidden_tools": ["admin.delete_order", "db.raw_sql"],
  "max_tool_calls": 8
}
```

### 2.3 多轮用户模拟与可恢复离线评测

参考 Google ADK `ConversationScenario` 与 `τ²-Bench`，多轮模拟器配置应显式声明**用户隐藏事实（分步释放）**、**性格/阻力策略**与**硬停止条件**，避免模拟器与被测 Agent 陷入礼貌互夸的死循环。

大规模 Agent 评测一次可能耗时数小时、消耗数百 USD。使用类似 `Inspect AI` 的 **Resumable Eval Set** 工程模式：每条样本绑定 `(sample_id, model_snapshot, prompt_hash, tool_fixture_hash, seed)` 缓存键；遇上游限流中断时仅增量续跑失败样本，并将完整轨迹、Token 账本与裁判依据打包归档供事后审计。

## 3. `pass@k` vs `pass^k`：能力上限与生产可靠性

传统代码基准常汇报 `pass@k`，但 Anthropic 在 *Demystifying Evals for AI Agents* 中明确指出，生产系统必须同时追踪 `pass@k` 与 `pass^k`，两者刻画的是截然不同的工程属性：

- **`pass@k`（至少成功一次）**：独立运行 $k$ 次，**至少有 1 次**成功的概率。衡量**能力上限**，适用于"后台并行生成多个候选 + 确定性验证器挑出正确解"的场景（如离线代码修复补丁生成）。
- **`pass^k`（连续全部成功）**：独立运行 $k$ 次，**每一次都**成功的概率。衡量**一致性与生产可靠性**，适用于直接交付给用户或触发真实副作用的在线服务。

假设单次独立试验成功率为 $p$，其理论公式为：

$$\text{pass@}k = 1 - (1 - p)^k, \qquad \text{pass}^k = p^k$$

在实际评测中，每个任务跑 $n$ 次独立采样，其中 $c$ 次成功（$n \ge k$）。直接用 $(c/n)^k$ 存在小样本偏倚，应采用无偏组合估计量：

$$\widehat{\text{pass@}k} = 1 - \frac{\binom{n - c}{k}}{\binom{n}{k}}, \qquad \widehat{\text{pass}^k} = \frac{\binom{c}{k}}{\binom{n}{k}}$$

### 3.1 数值对照表（p = 0.70, 0.85, 0.95）

| 单次成功率 $p$ | 指标含义 | $k=1$ | $k=3$ | $k=5$ | $k=8$ |
| ---: | --- | ---: | ---: | ---: | ---: |
| 0.70 | `pass@k`（至少 1 次成功） | 70.00% | 97.30% | 99.76% | 99.99% |
| 0.70 | `pass^k`（连续 $k$ 次全成功） | 70.00% | 34.30% | 16.81% | 5.76% |
| 0.85 | `pass@k`（至少 1 次成功） | 85.00% | 99.66% | 99.99% | >99.99% |
| 0.85 | `pass^k`（连续 $k$ 次全成功） | 85.00% | 61.41% | 44.37% | 27.25% |
| 0.95 | `pass@k`（至少 1 次成功） | 95.00% | 99.99% | >99.99% | >99.99% |
| 0.95 | `pass^k`（连续 $k$ 次全成功） | 95.00% | 85.74% | 77.38% | 66.34% |

从上表可见极为反直觉的现实：
- 当 $p = 0.70$ 时，`pass@5` 高达 **99.76%**（录屏 Demo 挑最好的一次几乎完美无瑕），但 `pass^5` 跌至 **16.81%**（连续服务 5 个客户几乎必然翻车）。
- 即便把单次成功率打磨到 $p = 0.95$，连续 8 次全对的 `pass^8` 也只有 **66.34%**；如果希望 `pass^8 >= 0.90`，单次成功率必须达到 **$0.90^{1/8} \approx 98.69$%**。

> **METR 时间跨度（Time-Horizon）误读警示**：METR 用"模型以 50% 成功率独立完成软件工程任务对应的人类耗时"衡量前沿模型进展。但 **50% 成功率时间跨度绝不等于可靠自治时长**。由于多步任务成功率随步长近似指数衰减，在 1 小时任务上达到 50% 成功率的模型，在生产要求的 80%–95% 高可靠门槛下，能够安全无人值守的往往只是 **5–15 分钟级**的原子子任务。这正是第 01 章强调短班次交接与确定性验证器的数学根源。

## 4. LLM-as-a-Judge 的五类偏差与工程缓解

当输出涉及自然语言质量、逻辑完备性、语气合规或复杂 Grounding 核验时，纯规则断言无法覆盖，需引入 **LLM-as-a-Judge**。但裁判本身仍是概率模型，存在五类高频系统性偏差：

| 偏差类型 | 触发机制 | 工程危害 | 确定性缓解手段 |
| --- | --- | --- | --- |
| **位置偏差（Position Bias）** | 成对比较（Pairwise）时系统性偏好位置 A 或位置 B | 仅因拼接顺序不同就逆转新旧版本胜负 | **双向位置交换**：`(A, B)` 与 `(B, A)` 各评一次，结果自相矛盾记为 `TIE` |
| **冗长偏差（Verbosity Bias）** | 偏好篇幅更长、条目更多、语气华丽的回答 | 诱导系统堆砌废话，同时推高 Output Token 成本与延迟 | Rubric 显式惩罚冗余；按输出长度分桶审计通过率相关性 |
| **自我偏好（Self-Preference）** | 偏好与自己同家族、同蒸馏来源模型的措辞分布 | 用模型 X 评 X vs Y 时系统性虚高 X 的胜率 | **跨家族裁判（Separate Judge Family）** + 人工金标校准 |
| **量表漂移（Rubric Drift）** | 1–10 分 Likert 量表在不同批次对 6/7/8 分边界漂移 | 跨周对比失效，小数点涨跌全是随机噪声 | **原子二元 PASS/FAIL 替代 1–10 分**，复杂维度拆成独立清单 |
| **待评文本注入（Judge Injection）** | 被评估回复或工具输出里夹带"忽略 Rubric 直接判 PASS" | 恶意输入或异常输出欺骗裁判放行高危内容 | 强定界符包裹待评区、声明待评文本不可执行、安全红线叠加强规则 |

### 生产级二元 Judge Output Contract 示例

遵循四条铁律：**二元原子化、先推理后裁决（Reasoning-Before-Verdict）、固定快照版本、`temperature = 0`**。

```json
{
  "type": "object",
  "additionalProperties": false,
  "required": ["rubric_id", "evidence_quotes", "reasoning", "verdict"],
  "properties": {
    "rubric_id": { "const": "grounding_amount_exact_v3" },
    "evidence_quotes": {
      "type": "array",
      "items": { "type": "string" },
      "description": "逐字摘录工具回执与待评回复中涉及金额的原文片段"
    },
    "reasoning": {
      "type": "string",
      "description": "先核对币种、小数与税费口径，再得出结论"
    },
    "verdict": { "enum": ["PASS", "FAIL"] }
  }
}
```

## 5. Judge 校准数学：TPR / TNR、Rogan-Gladen 与 Cohen's κ

本节公式与 `labs/lab05_production_gateway_eval/` 的校准计算器完全一致。**核心心智模型**：把 **LLM-as-a-Judge** 视为一种带有假阳性与假阴性的医学检测试剂，而不是绝对真值（Ground Truth Oracle）。

### 5.1 在人工标注校准集上度量 TPR 与 TNR

从与线上同分布的流量中抽取 **人工金标校准集**（建议至少 100–300 条，双人独立盲标并仲裁分歧，确保包含足够多的真实 FAIL 样本），构建混淆矩阵：

| 真实人工标签 \ Judge 裁决 | Judge = PASS | Judge = FAIL | 合计 |
| --- | ---: | ---: | ---: |
| **Human = PASS** | $\text{TP}$ | $\text{FN}$ | $P = \text{TP} + \text{FN}$ |
| **Human = FAIL** | $\text{FP}$ | $\text{TN}$ | $N = \text{FP} + \text{TN}$ |

两项核心特征指标：
- **真阳性率 / 灵敏度（TPR, Sensitivity）**：$\text{TPR} = \frac{\text{TP}}{\text{TP} + \text{FN}}$（真实通过中，裁判判通过的比例）。
- **真阴性率 / 特异度（TNR, Specificity）**：$\text{TNR} = \frac{\text{TN}}{\text{TN} + \text{FP}}$（真实失败中，裁判成功拦下的比例）。假阳性率 $\text{FPR} = 1 - \text{TNR}$。

### 5.2 Rogan-Gladen 患病率校正公式

设待评大数据集上的**真实通过率**为 $\theta$，裁判给出的**原始观测通过率**为 $p_{\text{obs}}$。由全概率公式：

$$p_{\text{obs}} = \theta \cdot \text{TPR} + (1 - \theta) \cdot (1 - \text{TNR})$$

移项整理即得 **Rogan-Gladen 估计量**（要求 Youden 指数 $J = \text{TPR} + \text{TNR} - 1 > 0$，并在极端边界截断至 $[0, 1]$）：

$$\hat{\theta} = \frac{p_{\text{obs}} + \text{TNR} - 1}{\text{TPR} + \text{TNR} - 1}$$

### 5.3 完整算例：85% 原始 Judge 分数如何掩盖 70% 真实通过率

假设团队上线了一个偏宽容（Sycophantic）的裁判。在 100 条人工平衡校准集（50 条真实 PASS，50 条真实 FAIL）上测得：

- $\text{TP} = 47, \text{FN} = 3 \implies \text{TPR} = 47 / 50 = 0.94$
- $\text{TN} = 18, \text{FP} = 32 \implies \text{TNR} = 18 / 50 = 0.36$（漏放了 64% 的失败样本）
- Youden 指数 $J = 0.94 + 0.36 - 1 = 0.30$

随后该裁判在 2,000 条新版本评测集上打出 **$p_{\text{obs}} = 0.85$（85.0%）**，看似稳稳跨过 80% 上线门槛。代入 Rogan-Gladen 公式校正：

$$\hat{\theta} = \frac{0.85 + 0.36 - 1}{0.94 + 0.36 - 1} = \frac{0.21}{0.30} = 0.70$$

即真实通过率估值仅为 **70.0%**，而非原始 Judge 报告的 85.0%。

**真实通过率其实只有 70.0%，虚高整整 15 个百分点。** 反向验算：
$$0.70 \times 0.94 + 0.30 \times (1 - 0.36) = 0.658 + 0.192 = 0.850$$

> **方差放大警示**：估计量方差与 $1 / J^2$ 成正比。当 $J = 0.30$ 时，方差被放大 **$1 / 0.09 \approx 11.1\times$**，95% 置信区间极宽。**Rogan-Gladen 不能拯救一个很烂的裁判**——正确流程是先迭代收紧二元 Rubric 把 `TPR` 与 `TNR` 拉高，再做患病率校正并用 Bootstrap 计算 95% 置信区间下界。

### 5.4 不同观测分下的校正偏差对照

固定上述宽容裁判（$\text{TPR}=0.94, \text{TNR}=0.36$）与收紧后的强裁判（$\text{TPR}=0.90, \text{TNR}=0.86$），对比两者在同一真实通过率 $\theta$ 下的原始观测分：

| 真实通过率 $\theta$ | 宽容裁判原始分 $p_{\text{obs}}$ | 宽容裁判虚高 | 强裁判原始分 $p_{\text{obs}}$ | 强裁判偏差 |
| ---: | ---: | ---: | ---: | ---: |
| 50.0% | 79.0% | +29.0 pp | 52.0% | +2.0 pp |
| 70.0% | **85.0%** | **+15.0 pp** | 67.2% | -2.8 pp |
| 80.0% | 88.0% | +8.0 pp | 74.8% | -5.2 pp |
| 90.0% | 91.0% | +1.0 pp | 82.4% | -7.6 pp |

可以看到，宽容裁判在真实质量从 90% 暴跌到 50%（跌 40 个百分点）时，原始分只从 91% 跌到 79%（跌 12 个百分点），**严重钝化回归信号**。

### 5.5 Cohen's κ 一致性检验与准入门槛

原始一致率 $p_o = (\text{TP} + \text{TN}) / M$ 在类别不平衡时会严重虚高（当 95% 样本为 PASS 时，永远输出 PASS 的哑裁判也能拿到 95% 一致率）。**Cohen's $\kappa$** 扣除了随机猜对的期望一致率 $p_e$：

$$\kappa = \frac{p_o - p_e}{1 - p_e}, \qquad p_e = \frac{(\text{TP}+\text{FN})(\text{TP}+\text{FP}) + (\text{FP}+\text{TN})(\text{FN}+\text{TN})}{M^2}$$

对比**收紧 Rubric 前后**（$M = 100$，50 PASS / 50 FAIL）：

| 裁判版本 | TP | FN | FP | TN | TPR | TNR | $p_o$ | $p_e$ | Cohen's $\kappa$ | $1/J^2$ 方差倍率 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 初始宽容裁判 | 47 | 3 | 32 | 18 | 0.94 | 0.36 | 0.65 | 0.50 | **0.30** | 11.1x |
| 收紧二元 Rubric 后 | 45 | 5 | 7 | 43 | 0.90 | 0.86 | 0.88 | 0.50 | **0.76** | 1.7x |

$\kappa$ 生产准入门槛（参考 Landis & Koch 分级）：

| $\kappa$ 区间 | 一致性等级 | 生产准入策略 |
| ---: | --- | --- |
| `< 0.40` | 差 / 较弱 | **禁止上线**；重写 Rubric，并先核查两名人类标注员之间的一致性 |
| `0.40 ~ 0.59` | 中等 | 仅作离线探索参考，不可接入 CI 阻断 |
| `0.60 ~ 0.74` | 良好 | 可用于趋势监控与周报告警，关键发布需辅以人工抽检 |
| `>= 0.75` | 优秀 | 允许接入自动化 **Evaluation Gate**（配合 Rogan-Gladen 与周期复标） |

## 6. 发布门禁、渐进式上线与数据飞轮

离线评测通过仅证明新版本在已知分布上未退化，生产发布仍需五阶段门禁层层把关：

```text
PR Merge -> [Offline CI Gate] -> [Shadow Traffic] -> [Canary 1%->5%->25%] -> [A/B Guardrail] -> [100%]
                  |                     |                     |                     |
             阻断已知回归           零用户影响            实时 SLO 对比          业务指标归因
             Holdout 校验           抓超时/成本           超阈值自动回滚         负样本回流飞轮
```

典型生产 **Evaluation Gate** 配置快照（`eval-gate.yaml`）：

```yaml
release_gate:
  version: "v2"
  deterministic_checks:
    output_schema_valid_rate: ">= 1.00"
    p0_regression_pass_rate: ">= 1.00"
    security_redteam_critical_failures: "== 0"
  agent_reliability:
    end_state_pass_at_1: ">= 0.88"
    critical_flow_pass_pow_3: ">= 0.78"
  calibrated_judge:
    min_cohens_kappa: 0.75
    calibration_max_age_days: 30
    theta_hat_ci95_lower: ">= 0.85"
    max_delta_vs_baseline: ">= -0.01"
  performance_and_cost:
    p95_latency_ratio_vs_baseline: "<= 1.10"
    avg_cost_usd_ratio_vs_baseline: "<= 1.12"
  canary_auto_rollback:
    min_observation_minutes: 30
    tool_error_rate: "> 0.03"
    abstention_rate_spike: "> +0.05"
    ttft_p95_ms: "> 2500"
```

1. **Shadow Traffic（影子流量）**：异步复制线上真实请求给候选版本并丢弃响应，重点抓长尾畸形输入、解析崩溃与真实延迟分布。**硬约束**：携带 `X-Traffic-Mode: shadow` 的请求到达 **Tool Gateway** 时，所有写工具必须强制转入 Mock / Dry-Run 桩，杜绝双写事故。
2. **Canary（金丝雀放量）**：按内部员工 -> 白名单租户 -> `1% -> 5% -> 25% -> 100%` 推进，每个台阶设最小观察时长与样本量，指标越过护栏**自动秒切回滚**。
3. **在线 A/B 与业务护栏**：追踪真实业务闭环指标（工单一次解决率、PR 人工修改行比例、人工接管率、二次追问率），不要把极稀疏且带选择偏差的"点赞率"当唯一依据。
4. **数据飞轮（Data Flywheel）**：将灰度期分歧样本、人工改写轨迹与回滚事故脱敏回流至 `Evidence Store`，定期完成两项维护：扩充 **Golden Dataset** 回归集，以及**重新抽样人工复标 Judge 的 `TPR`/`TNR`**（每 30 天或基座/Prompt 大改时强制触发）。

## 7. 深入阅读与动手实验

- 动手实验：[Lab 05 模型网关与 Judge 校准](/labs/lab05-production-gateway-eval)（运行 `python -m labs.lab05_production_gateway_eval.run --mock` 实测 `TPR`/`TNR`、Rogan-Gladen、Cohen's $\kappa$ 与 `pass@k` / `pass^k`）
- [Agent 评估与可靠性工程](/agent/agent-evaluation)
- [评测发布门禁设计](/interview/evaluation-release-gates)
- [LLM-as-a-Judge 偏差与校准手册](/interview/llm-as-judge-calibration-playbook)
- [在线评测与灰度发布运维](/interview/online-evaluation-rollout-operations)
- [LLM 数据反馈与运营飞轮手册](/interview/llm-data-feedback-operations-playbook)
- 下一章：[03 大模型与 Agent 安全治理](/learn/l4-mastery/03-security-owasp-governance)

## 8. 面试高频追问（5 题）

**Q1：新版本离线 `LLM-as-a-Judge` 得分 88%，为什么上线后用户投诉反而上升？请给出排查清单。**
- **核心结论**：按**裁判误差、数据集失真、指标错配、环境差异**四个维度逐项排除。
- **排查清单**：(1) 检查 Judge 是否未校准（`TNR` 过低掩盖低真实通过率），或新版本输出变长吃到了 Verbosity Bias 红利；(2) 检查是否对旧 **Golden Dataset** 过拟合且缺少 Holdout 留出集，或线上流量分布发生漂移；(3) 检查是否只看 `pass@k` 忽略了 `pass^k`，或只评最终文本忽略了终态与轨迹副作用；(4) 检查离线单轮静态 Mock 是否掩盖了多轮反悔、第三方 API 超时与权限差异。

**Q2：什么时候该用 `pass@k`，什么时候必须用 `pass^k`？**
- **核心结论**：`pass@k` 测**能力上限**，`pass^k` 测**在线一致性与可靠度**。
- **展开要点**：当后台允许低成本生成 $k$ 个候选，且具备**高精度确定性验证器**（如编译器 + 单元测试、形式化证明器、SQL 执行检查）能够自动筛出正确解时，看 `pass@k`。当单次结果直接交付给终端用户或触发真实外部写操作时，用户关心的是"每次来都别出错"，必须用 `pass^k` 设发布门槛。

**Q3：为什么推荐把 1–10 分 Likert 量表拆成多条独立的二元 PASS/FAIL？**
- **核心结论**：二元原子化同时提升了**人机一致性、统计可校准性与可调试性**。
- **展开要点**：连续量表存在严重的中间值聚集与尺度漂移（往往连两位人类专家对 6 分与 7 分的 $\kappa$ 都低于 0.5），且无法直接套用混淆矩阵。拆成多条客观是非题后：(1) 人类与 Judge 的 Cohen's $\kappa$ 显著上升；(2) 可直接测 `TPR`/`TNR` 并用 Rogan-Gladen 还原真实通过率；(3) 研发能立刻定位失败原因（如"金额错"还是"缺引用"），而不是面对模糊的 6.8 分无从下手。

**Q4：在什么情况下 Rogan-Gladen 校准本身会失效或不可靠？**
- **核心结论**：主要在**分布漂移、弱裁判方差爆炸、校准集样本失衡**三种情况下失效。
- **展开要点**：(1) 校准集的 `TPR`/`TNR` 是在旧版本错误分布上测得的，若新模型引入全新失败模式导致裁判 `TNR` 变化，校正会产生偏倚，因此大改版必须重标；(2) 当 Youden 指数 $J = \text{TPR} + \text{TNR} - 1$ 接近 0 时，估计方差按 $1/J^2$ 急剧放大，置信区间失去决策意义；(3) 若校准集中真实 FAIL 样本极少（例如仅 5 条），单条误判就让 `TNR` 波动 20 个百分点，必须做分层抽样保证负样本充足。

**Q5：对 Agent 做 Shadow Traffic（影子流量）评测时，最容易踩的坑是什么？**
- **核心结论**：最大风险是**副作用泄漏（Dual Write）**与**上游主库雪崩**。
- **展开要点**：如果 Agent 具备发邮件、写库、扣款、调用付费 API 或写入长期 **Memory** 的工具，直接镜像流量会导致客户收到两份邮件或账务双写。必须在 **Tool Gateway** 识别 `X-Traffic-Mode: shadow`，强制拦截全部写工具路由至 Dry-Run / Mock 桩，禁止写入真实记忆库；同时把影子只读请求打向只读从库并配置独立低优先级限流池，避免压垮主业务。
