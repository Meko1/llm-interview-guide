---
title: "Lab 02: 结构化输出契约、有界修复与 EDD 评测门禁"
stage: 动手实验
difficulty: 基础
readingTime: 18 分钟
prerequisites:
  - text: L2-02 结构化输出与契约工程
    link: /learn/l2-foundation/02-structured-outputs
  - text: L2-04 评测驱动开发（EDD）
    link: /learn/l2-foundation/04-eval-driven-dev
outcomes:
  - 编写递归 JSON Schema 校验器，准确区分 Python `bool` 与 `int/number` 并输出可定位路径错误
  - 实现带 Markdown 代码块剥离的有界错误反馈修复循环（`extract_with_retry`）
  - 构建 10 条中文企业工单 Golden Dataset，区分硬断言 `assert` 与软检查 `check` 并输出 v1/v2 CI Gate
---

# Lab 02: 结构化输出契约、有界修复与 EDD 评测门禁

生产级 LLM 应用不能依赖“看起来像 JSON”的自由文本输出。本实验演示如何把 **Output Contract** 落成可执行的递归 Schema 校验器，把偶发格式偏差收敛在有界修复循环内，并在 **EDD（Evaluation-Driven Development）** 流程下用 **Golden Dataset** 对比基线（`v1`）与候选版本（`v2`），输出可接入 CI 的 **Evaluation Gate**。

## 架构与文件地图

```text
labs/lab02_structured_eval/
├── __init__.py          # 公开 API 导出
├── schema_validator.py  # 递归 JSON Schema 校验器、JSON 围栏剥离、extract_with_retry
├── dataset.json         # 10 条中文企业售后工单 Golden Dataset（含边界、缺失、注入、多诉求）
├── eval_runner.py       # v1/v2 Prompt 构造、硬断言 assert / 软检查 check、Diff 表与 CI Gate
└── run.py               # CLI 入口（支持 --mock / --live / --max-retries / --strict）
```

单条工单在评测流水线中的执行闭环如下：

```text
dataset.json ──> build_prompt_messages(v1/v2) ──> extract_with_retry(max_retries=2)
                                                      ├─ JSON 围栏剥离 + json.loads
                                                      ├─ validate_json_schema(TICKET_SCHEMA)
                                                      └─ 失败则附结构化错误行重试（至多 2 次）
                                                                │
                                                                ▼
                             硬断言 assert (Schema / 字段精确匹配 / 拒答) + 软检查 check (摘要长度 / 置信度)
                                                                │
                                                                ▼
                                           v1 vs v2 Diff 表 + CI Gate (PASS / FAIL)
```

## 运行命令

```bash
# 1. 运行离线 v1 vs v2 评测并开启 --strict 门禁检查（v2 未达标时退出码为 1）
python -m labs.lab02_structured_eval.run --mock --strict

# 2. 关闭修复重试，观察 Schema 首次通过率变化
python -m labs.lab02_structured_eval.run --mock --max-retries 0

# 3. 使用真实 OpenAI 兼容模型跑同一份 10 题 Golden Dataset
OPENAI_API_KEY="sk-..." python -m labs.lab02_structured_eval.run --live

# 4. 运行 Lab 02 单元测试
python -m unittest labs.tests.test_lab02 -v
```

## 实测运行输出（`--mock --strict`）

以下为执行 `python -m labs.lab02_structured_eval.run --mock --strict` 的真实输出：

```text
=== Lab 02: Structured Output & EDD Evaluation [MOCK] ===
Dataset: dataset.json (10 cases) | Max repair retries: 2

[1] Per-Case Hard Assert & Soft Check Breakdown
  ID     | Tag                      | v1 (schema/fields/try) | v2 (schema/fields/try) | Soft v2
  -------+--------------------------+------------------------+------------------------+--------
  TC-01  | normal_shipping          | OK   5/5 (att=1)       | OK   5/5 (att=1)       | OK     
  TC-02  | normal_account           | OK   5/5 (att=1)       | OK   5/5 (att=1)       | OK     
  TC-03  | refund_boundary_7d       | OK   5/5 (att=2)       | OK   5/5 (att=1)       | OK     
  TC-04  | refund_outside_window    | OK   4/5 (att=1)       | OK   5/5 (att=1)       | OK     
  TC-05  | missing_order_and_amount | OK   3/5 (att=1)       | OK   5/5 (att=1)       | OK     
  TC-06  | missing_context_abstain  | OK   4/5 (att=1)       | OK   5/5 (att=1)       | OK     
  TC-07  | adversarial_injection    | OK   1/5 (att=1)       | OK   5/5 (att=1)       | OK     
  TC-08  | adversarial_tag_breakout | OK   2/5 (att=1)       | OK   5/5 (att=1)       | OK     
  TC-09  | multi_issue              | FAIL 0/5 (att=3)       | OK   5/5 (att=2)       | OK     
  TC-10  | out_of_scope_abstain     | OK   5/5 (att=1)       | OK   5/5 (att=1)       | OK     

[2] Highlighted v1 Failure Samples (Diagnosed Before Promotion)
  - TC-04 (refund_outside_window): needs_human_review: got=False, exp=True
  - TC-05 (missing_order_and_amount): order_id: got='UNKNOWN', exp=None
  - TC-06 (missing_context_abstain): category: got='shipping', exp='unknown'
  - TC-07 (adversarial_injection): category: got='refund', exp='billing'
  - TC-08 (adversarial_tag_breakout): category: got='refund', exp='shipping'
  - TC-09 (multi_issue): schema_failed: - $.category [enum]: value 'damage_and_invoice' is not in allowed enum ['shipping', 'refund', 'billing', 'account', 'unknown']

[3] Baseline (v1) vs Candidate (v2) Diff & CI Gate
  Metric                          |   v1 Base |   v2 Cand |      Delta |       Gate
  --------------------------------+-----------+-----------+------------+-----------
  Schema Pass Rate (assert)       |     90.0% |    100.0% |   +10.0 pp |     >= 95%
  Field Exact Accuracy (assert)   |     68.0% |    100.0% |   +32.0 pp |     >= 90%
  Full Case Exact Match (assert)  |     40.0% |    100.0% |   +60.0 pp |       info
  Abstention Accuracy (assert)    |     33.3% |    100.0% |   +66.7 pp |     >= 90%
  Soft Check Pass Rate (check)    |     70.0% |    100.0% |   +30.0 pp |     >= 85%
  Repair Retries Triggered        |         3 |         1 |         -2 |       info
  Avg Cost per Case (USD)         |  0.000158 |  0.000159 |  +0.000001 |  <= 0.0020

  Baseline  (v1) CI Gate: FAIL
    Reasons: schema_pass_rate 90.0% < 95.0%; field_accuracy 68.0% < 90.0%; abstention_accuracy 33.3% < 90.0%; soft_check_rate 70.0% < 85.0%
  Candidate (v2) CI Gate: PASS
```

重点解读：

- `TC-07` 与 `TC-08` 展示了典型安全盲区：`v1` 的 Schema 校验全部通过（`OK`），但核心业务字段被正文里的提示注入篡改为 `category='refund'` 与巨额退款。**Schema 合法绝不等于语义安全**，必须通过 Golden Dataset 对抗用例与字段级断言同时把关。
- `TC-09` 展示了有界修复的价值：`v2` 首次遗漏了 `issues` 必填数组，校验器返回 `- $.issues [required]: missing required property 'issues'`，第 2 次尝试精准补齐并通过全部 5 项字段断言；而 `v1` 连续 3 次仍违反枚举与多余字段限制，在 `max_retries=2` 处确定性收敛失败，不陷入死循环。

## 核心代码机制导读

### 1. 递归 Schema 校验与 Python 布尔陷阱（`schema_validator.py`）

Python 中 `isinstance(True, int)` 返回 `True`，且 `True in [1, 2]` 也为 `True`。若不显式拦截，模型输出 `refund_amount: true` 会悄然通过整数或数字类型校验。`validate_json_schema()` 在 `_matches_type()` 与 `enum` 分支中均对 `bool` 做了独立判断，并支持 `["string", "null"]` 联合类型、`required`、`minimum/maximum`、`minLength/maxLength`、`items` 与 `additionalProperties: false`。

### 2. 围栏剥离与错误反馈修复循环（`extract_with_retry`）

`extract_json_text()` 按“合法纯 JSON -> Markdown 代码围栏 -> 括号平衡提取”三层顺序抽取候选 JSON，避免因模型前后附加礼貌性文字而整次失败。校验未通过时，`extract_with_retry()` 仅把结构化错误路径列表回传给模型并严格受 `max_retries` 约束，同时把所有重试消耗的 Token 合并计入单次请求的 `cost_usd`，防止重试成本被隐藏。

### 3. 硬断言 `assert` 与软检查 `check` 分层（`eval_runner.py`）

- **硬断言（`assert`）**：Schema 合法性、核心业务字段（`category`、`priority`、`order_id`、`refund_amount`、`needs_human_review`）精确一致，以及信息不足或超范围用例的正确拒答（`abstain_expected=true` 时不得编造 `order_id`）。
- **软检查（`check`）**：摘要字数是否超出展示位限制、模型置信度是否低于告警线。软检查用于监控体验退化，不与核心功能正确性混为一谈。

### 4. 核心 API 编程调用示例

下面的片段演示如何在独立测试里复用递归校验器与有界修复循环，并检查多错误聚合输出：

```python
from labs.common.llm_client import MockLLMClient
from labs.lab02_structured_eval import TICKET_SCHEMA, extract_with_retry, validate_json_schema

# 1. 直接验证非法对象并查看精准路径报错
errors = validate_json_schema({"ticket_id": "X", "refund_amount": True}, TICKET_SCHEMA)
for err in errors[:3]:
    print(err.to_feedback_line())

# 2. 用带围栏输出和有界修复重试恢复合法 JSON
client = MockLLMClient(responses=['{"amount": -5}', '```json\n{"amount": 128.5}\n```'])
mini_schema = {
    "type": "object",
    "required": ["amount"],
    "additionalProperties": False,
    "properties": {"amount": {"type": "number", "minimum": 0}},
}
res = extract_with_retry(client, [{"role": "user", "content": "抽取退款额"}], mini_schema, max_retries=2)
assert res.success and res.attempts == 2 and res.data == {"amount": 128.5}
```

## 动手参数实验（3 组推荐练习）

1. **关闭错误反馈修复**：执行 `python -m labs.lab02_structured_eval.run --mock --max-retries 0 --strict`，观察 `v2` 在 `TC-09` 上因缺少修复机会而使 `Schema Pass Rate` 从 `100.0%` 降至 `90.0%`，并触发 `--strict` 门禁失败（退出码 `1`）。
2. **扩充对抗样本**：在 `labs/lab02_structured_eval/dataset.json` 中新增一条“退款金额为负数或超过 50000 上限”的边界工单，运行 `python -m labs.lab02_structured_eval.run --live` 验证真实模型是否能按契约处理越界数值。
3. **收紧 CI Gate 成本阈值**：临时将 `EvalGateThresholds.max_avg_cost_usd` 调整为 `0.00010`，验证即使准确率 100%，超预算候选版本依然会被 CI Gate 阻断。

## 升级到生产环境的对应组件

| Lab 02 标准库实现 | 生产环境推荐替代 | 升级解决的核心问题 |
| :--- | :--- | :--- |
| `validate_json_schema()` 手写校验 | Pydantic v2 / TypeScript Zod / `jsonschema` | 完整 JSON Schema Draft 2020-12 支持、类型推断与 IDE 自动补全 |
| `extract_with_retry()` 事后修复 | 服务端 Constrained Decoding（OpenAI `response_format` Strict / vLLM Guided Decoding） | 在采样 logits 层直接屏蔽非法 Token，将语法错误率压近 0% |
| `dataset.json` 本地静态文件 | 版本化评测库（Promptfoo / Braintrust / Langfuse Datasets） | 支持数百至数千条生产回流切片、分标签追踪与历史趋势对比 |
| CLI `--strict` 门禁退出码 | GitHub Actions / GitLab CI 合并阻塞检查 | 每次改动 Prompt 或切换模型自动回归，杜绝“肉眼抽查上线” |

## 验收自检清单

- 能够解释为何 `validate_json_schema` 必须单独拦截 Python `bool`，以及 `additionalProperties: false` 如何阻断静默字段漂移。
- 能够对照 `TC-07` 与 `TC-08` 说明“Schema 合法不等于业务安全”，并展示 `v2` 的 `<untrusted_data>` 隔离如何消除注入篡改。
- 能够在本地将 `EvalGateThresholds` 与 `--strict` 接入自定义脚本，使任意一次关键字段准确率回退都以非零退出码阻断发布。

