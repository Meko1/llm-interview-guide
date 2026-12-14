---
title: 结构化输出与契约工程
stage: L2 基础
order: 2
difficulty: 基础
readingTime: 26 分钟
prerequisites:
  - text: L1-04 把 Prompt 当接口契约
    link: /learn/l1-starter/04-prompt-as-contract
  - text: L2-01 应用视角的模型底层机制
    link: /learn/l2-foundation/01-internals-for-app-devs
lab:
  text: Lab 02 结构化输出与 EDD 评测
  link: /labs/lab02-structured-eval
outcomes:
  - 能根据模型能力、延迟预算与 Schema 复杂度选择正确的四级结构化约束方案
  - 理解语法通过率与语义准确率的区别，并用硬断言与软检查构建分层校验器
  - 能实现带定向错误反馈的修复重试循环，并设计向后兼容的 Output Contract 演进方案
---

# 02 结构化输出与契约工程

> **TL;DR**：自然语言适合给人看，但不适合直接喂给数据库、计费接口和工作流路由器。生产级结构化输出由四层防线共同构成：**生成期约束解码**（确保语法合规）、**应用层强类型校验与分层断言**（区分硬阻断与软告警）、**定向错误反馈修复循环**（有界重试与安全降级）以及**版本化契约演进规范**（防止 Schema 升级击穿线上消费方）。

## 为什么「直接解析自然语言」一定会在线上崩溃

在 Demo 阶段，写一句「请返回 JSON，不要带多余文字」往往能连续跑通十次。一旦进入生产流量，以下六类故障会在数小时内集中爆发：

- **外层包裹污染**：模型习惯性输出 ` ```json ... ``` ` 代码块，或在 JSON 前后附带「好的，以下是提取结果：」。
- **语法瑕疵**：尾逗号、单引号、未转义的换行符或字符串内部未转义的双引号，直接触发 `JSONDecodeError`。
- **静默类型漂移**：`"amount": "199.00"`（字符串冒充浮点数）、`"count": "三"`、`"tags": "urgent"`（单值冒充数组）。
- **字段改名与缺键**：模型把 `customer_id` 写成 `userId`，或在找不到值时直接省略必填键而非返回 `null`。
- **枚举值越界**：下游 switch 语句只认 `refund | replace | escalate`，模型却发明了 `partial_refund`。
- **截断半成品**：输出触达 `max_tokens` 上限，导致 JSON 在半途闭合失败。

这些问题的根源不是「模型不够聪明」，而是**未把模型输出当作正式的 Output Contract 管理**。

## 四级结构化约束强度阶梯

按约束发生的位置与确定性强弱，结构化输出分为四个工程层级：

| 级别 | 机制 | 约束位置 | 语法保证 | Schema 保证 | 延迟/编译开销 | 典型适用场景 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Tier 1 | Prompt-only JSON | 提示词软引导 | 无 | 无 | 0 ms | 仅用于不支持 JSON Mode 的旧模型或快速原型 |
| Tier 2 | JSON Mode | 采样期词法约束 | 合法 JSON | 无（不保证键名/类型） | 极低 | 字段动态变化、后端已有宽容解析器的半结构化场景 |
| Tier 3 | Function / Tool Calling Schema | 模型微调对齐 + 服务端路由 | 高 | 中高（偶发类型/枚举漂移） | 低 | 触发外部工具、多意图路由、Agent 动作选择 |
| Tier 4 | Constrained Decoding（FSM / CFG） | 推理期 Logits 掩码 | 100% | 100%（限支持子集） | 首次编译数 ms 至数 s（可缓存） | 核心数据抽取、分类打标、严格下游入库接口 |

### 约束解码（Constrained Decoding）的工作原理与隐藏代价

以 OpenAI Structured Outputs（`response_format: json_schema, strict: true`）、Outlines、XGrammar 和 vLLM Guided Decoding 为代表的 Tier 4 方案，会在推理服务端将 JSON Schema 预先编译为**有限状态机（FSM）或上下文无关文法（CFG）**。Decode 每生成 1 个 **Token** 前，引擎查表找出当前语法状态下所有合法的后继 **Token** 集合，将非法 **Token** 的 logit 全部设为 $-\infty$，从而在数学上杜绝非法结构。

但在生产落地上必须警惕三个容易被忽视的陷阱：

1. **语法编译开销（Grammar Compilation Overhead）**：复杂 Schema（尤其是大枚举列表、深层嵌套递归）首次编译为 Token Mask 索引表可能消耗数百毫秒甚至数秒。不要在每次请求里动态把用户 ID、实时商品列表塞进 Schema `enum` 字段，否则缓存失效率 100%，TTFT 会严重抖动。
2. **Schema 表达子集限制**：例如 OpenAI Structured Outputs 严格模式要求所有对象显式声明 `additionalProperties: false`、全量字段列入 `required`（可选字段需改写为 `["string", "null"]`），且不支持部分复杂数值约束（如 `multipleOf`）或任意回溯正则。
3. **`JSONSchemaBench` 揭示的核心误区**：**Schema 语法通过率 100% 不等于语义准确率 100%**。如果 Schema 强行要求 `invoice_date` 为非空日期字符串，而原文根本没有开票日期，约束解码会**迫使模型编造一个格式完全合法的虚假日期**来满足掩码。此外，部分推理任务中把结论字段放在最前面而取消思考空间，反而会导致分类准确率下降。

**工程最佳实践**：在关键抽取 Schema 中保留三项「语义减压阀」：
- 在结论字段之前放置 `evidence_quote` 或 `rationale` 字段，让模型先锚定原文再下结论；
- 信息可能缺失的字段一律允许 `null`；
- 枚举字段必须包含 `unknown` 或 `other` 兜底项。

下面是一份符合严格约束解码要求（`additionalProperties: false` + 全量 `required` + 可空联合类型 + 兜底枚举）的 JSON Schema 示例：

```json
{
  "name": "support_ticket_v1_1",
  "strict": true,
  "schema": {
    "type": "object",
    "additionalProperties": false,
    "required": [
      "schema_version",
      "evidence_quote",
      "ticket_id",
      "category",
      "priority",
      "suggested_refund",
      "summary"
    ],
    "properties": {
      "schema_version": { "type": "string", "enum": ["1.1"] },
      "evidence_quote": { "type": ["string", "null"] },
      "ticket_id": { "type": ["string", "null"] },
      "category": {
        "type": "string",
        "enum": ["billing", "bug", "feature", "account", "unknown"]
      },
      "priority": { "type": "string", "enum": ["P0", "P1", "P2", "P3"] },
      "suggested_refund": { "type": ["number", "null"] },
      "summary": { "type": "string" }
    }
  }
}
```

## 语义校验分层：硬断言 `@assert` vs 软检查 `@check`

即使通过了 Tier 4 约束解码，合法 JSON 依然可能违反业务不变量（例如「退款金额大于订单实付金额」或「引用的 `chunk_id` 不在本次检索结果里」）。借鉴 BAML 等现代结构化工程框架的设计，应把应用层校验显式分为两级：

| 校验级别 | 对应语义 | 失败处理动作 | 典型示例 |
| :--- | :--- | :--- | :--- |
| **硬断言（`@assert`）** | 破坏数据完整性、安全边界或下游强假设 | 立即阻断写操作；触发定向修复重试；超限后转人工/安全降级 | `refund_amount <= order_paid_amount`、`cited_ids ⊆ retrieved_ids`、订单号命中正则 |
| **软检查（`@check`）** | 质量瑕疵、风格偏差或置信度不足，但不破坏系统安全 | 保留结果放行（或加 UI 提示），写入观测标签并送入离线抽检队列 | `len(summary) <= 120`、`confidence < 0.7`、关键词覆盖偏低 |

把所有规则都写成硬断言，会导致线上重试风暴与延迟暴涨；把所有规则都降级为日志告警，则会让脏数据直接污染生产库。明确区分两者的边界是 **Output Contract** 落地的关键。

## 流式结构化输出与字段就绪语义（`@stream.done`）

当用户等待一个包含 5 个字段的结构化 JSON 时，如果等整个 JSON 闭合再渲染，首屏等待时间会拉长到数秒。现代流式解析器支持在 JSON 尚未闭合时输出**部分对象（Partial Object）**，但并非所有字段都适合「边吐边用」：

- **可渐进渲染字段（Progressive）**：如 `summary`、`explanation`、`draft_reply`，用户看到逐字追加能显著改善体感延迟。
- **必须原子就绪字段（`@stream.done` 模式）**：如 `order_id`、`refund_amount`、`action_type`、`citation_id`。假设模型正在流式生成 `"refund_amount": 199.50`，若前端在吐到 `19` 时就提前渲染或触发校验，会展示严重误导信息；这类字段必须等解析器确认其语法定界符（逗号、引号或右花括号）闭合后，才允许向下游状态机发射。

## Output Contract 兼容性与版本演进

**Output Contract** 本质上是模型与下游代码之间的 API 协议。修改 Schema 时若不遵守兼容性规则，旧版 Prompt 灰度流量、缓存响应或异步队列里的在途消息会立刻引发反序列化崩溃。

| 变更级别 | 允许操作 | 兼容性影响 | 推荐发布策略 |
| :--- | :--- | :--- | :--- |
| **Patch** | 补充字段 `description`、优化 Prompt 措辞、调整软检查阈值 | 完全兼容 | 经 **Evaluation Gate** 回归后直接灰度 |
| **Minor** | 新增带默认值的可选字段、放宽长度上限、补充文档注释 | 向后兼容（旧消费方可忽略未知键） | 先升级消费方容错，再升级 Prompt/Schema |
| **Major** | 删除/重命名字段、变更字段类型、收窄枚举集合、修改单位（元改分） | 破坏性变更 | 必须提升 `schema_version` 并执行双轨解析迁移 |

### 四项契约演进铁律

1. **显式携带 `schema_version`**：在响应外层或元信息中固化版本号（如 `"schema_version": "1.2"`），方便日志回放、缓存隔离与问题定位。
2. **消费方开启枚举兜底**：所有强类型枚举反序列化必须把未知值映射为 `unknown` 并上报监控指标，而非直接抛异常崩溃。
3. **只增不改，废弃留窗**：需要把 `price`（元）改为 `price_cents`（分）时，先新增 `price_cents` 并与 `price` 双写/双解析（Expand -> Migrate -> Contract），确认旧版本流量清零后再移除旧字段。
4. **缓存键绑定契约版本**：**Semantic Cache** 与离线批处理结果的键必须包含 `schema_version` 哈希，防止新代码读出旧结构缓存。

双轨解析（Dual-Parse）在消费方的典型写法如下，确保 `v1`（`price` 元）与 `v2`（`price_cents` 分）在灰度窗口内平滑共存：

```python
def normalize_refund_cents(payload: dict) -> int | None:
    """Dual-parse migration helper: prefer v2 integer cents, fallback to v1 float yuan."""
    if payload.get("price_cents") is not None:
        return int(payload["price_cents"])
    if payload.get("price") is not None:
        return round(float(payload["price"]) * 100)
    return None
```

## 可运行示例：Schema 校验 + 分层断言 + 定向错误修复循环

以下纯 Python 代码与 [Lab 02](/labs/lab02-structured-eval)（`labs/lab02_structured_eval/`）核心机制保持一致：先做容错提取，再执行结构校验、硬断言与软检查；若失败则仅把**精确字段路径与错误原因**回传给模型执行有界修复，而不是盲目重放原始请求。

```python
import json
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

ALLOWED_CATEGORIES: Set[str] = {"billing", "bug", "feature", "account", "unknown"}
ALLOWED_PRIORITIES: Set[str] = {"P0", "P1", "P2", "P3"}


@dataclass
class ValidationReport:
    ok: bool
    data: Optional[Dict[str, Any]] = None
    hard_errors: List[str] = field(default_factory=list)
    soft_warnings: List[str] = field(default_factory=list)


def extract_json_payload(raw_text: str) -> str:
    """Strip markdown code fences or leading/trailing prose around the first JSON object."""
    text = raw_text.strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", text, flags=re.IGNORECASE)
    if fence:
        return fence.group(1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return text[start : end + 1]
    return text


def validate_ticket_contract(
    raw_text: str, *, max_refund_allowed: float = 500.0
) -> ValidationReport:
    """Validate syntax, schema fields, hard @assert invariants, and soft @check warnings."""
    cleaned = extract_json_payload(raw_text)
    try:
        obj = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        return ValidationReport(
            ok=False,
            hard_errors=[f"syntax: invalid JSON at pos {exc.pos}: {exc.msg}"],
        )

    if not isinstance(obj, dict):
        return ValidationReport(ok=False, hard_errors=["root: expected JSON object"])

    hard: List[str] = []
    soft: List[str] = []

    # 1. Schema compatibility check (additive optional fields allowed, version verified)
    version = obj.get("schema_version")
    if version not in ("1.0", "1.1"):
        hard.append(f"schema_version: unsupported value {version!r}, expected '1.0' or '1.1'")

    ticket_id = obj.get("ticket_id")
    if not isinstance(ticket_id, str) or not re.fullmatch(r"TK-\d{4,8}", ticket_id):
        hard.append(f"ticket_id: must match TK-XXXX, got {ticket_id!r}")

    category = obj.get("category")
    if not isinstance(category, str):
        hard.append("category: must be string")
    elif category not in ALLOWED_CATEGORIES:
        # Enum fallback keeps downstream parsers resilient while emitting a warning
        soft.append(f"category: unknown enum {category!r}, mapped to 'unknown'")
        obj["category"] = "unknown"

    priority = obj.get("priority")
    if priority not in ALLOWED_PRIORITIES:
        hard.append(f"priority: must be one of {sorted(ALLOWED_PRIORITIES)}, got {priority!r}")

    # 2. Hard @assert: domain invariant (cannot proceed if violated)
    refund = obj.get("suggested_refund")
    if refund is not None:
        if isinstance(refund, bool) or not isinstance(refund, (int, float)):
            hard.append(f"suggested_refund: must be number or null, got {type(refund).__name__}")
        elif refund < 0 or refund > max_refund_allowed:
            hard.append(
                f"suggested_refund: @assert violated, {refund} outside [0, {max_refund_allowed}]"
            )

    summary = obj.get("summary")
    if not isinstance(summary, str) or not summary.strip():
        hard.append("summary: must be non-empty string")
    elif len(summary) > 120:
        # 3. Soft @check: flag for review without blocking execution
        soft.append(f"summary: @check length {len(summary)} exceeds recommended 120 chars")

    confidence = obj.get("confidence", 1.0)
    if isinstance(confidence, (int, float)) and not isinstance(confidence, bool):
        if confidence < 0.7:
            soft.append(f"confidence: @check low score {confidence:.2f}, route to human queue")
    else:
        hard.append("confidence: must be numeric when present")

    return ValidationReport(ok=len(hard) == 0, data=obj if not hard else None, hard_errors=hard, soft_warnings=soft)


def generate_with_repair(
    llm_call: Callable[[str], str],
    base_prompt: str,
    *,
    max_retries: int = 2,
    max_refund_allowed: float = 500.0,
) -> Tuple[ValidationReport, int]:
    """Bounded targeted error-feedback repair loop."""
    prompt = base_prompt
    last_report = ValidationReport(ok=False, hard_errors=["uninitialized"])

    for attempt in range(1, max_retries + 2):
        raw = llm_call(prompt)
        report = validate_ticket_contract(raw, max_refund_allowed=max_refund_allowed)
        if report.ok:
            return report, attempt
        last_report = report
        if attempt <= max_retries:
            error_lines = "\n".join(f"- {err}" for err in report.hard_errors)
            prompt = (
                f"{base_prompt}\n\n"
                f"[PREVIOUS_OUTPUT_REJECTED]\n{raw}\n\n"
                f"[VALIDATION_ERRORS]\n{error_lines}\n"
                "Return ONLY a corrected JSON object fixing every listed error."
            )

    return last_report, max_retries + 1


if __name__ == "__main__":
    # Deterministic mock simulating a broken first response and a repaired second response
    responses = iter([
        '```json\n{"schema_version":"1.1","ticket_id":"1042","category":"vip_refund","priority":"HIGH","suggested_refund":800,"summary":"Customer requested full refund."}\n```',
        '{"schema_version":"1.1","ticket_id":"TK-1042","category":"vip_refund","priority":"P1","suggested_refund":200,"summary":"Customer requested partial refund due to outage.","confidence":0.65}',
    ])
    report, attempts = generate_with_repair(lambda _p: next(responses), "Extract ticket JSON.")
    print(f"ok={report.ok} attempts={attempts}")
    print("data=", json.dumps(report.data, ensure_ascii=False))
    print("soft_warnings=", report.soft_warnings)
```

注意上述修复循环的两项关键工程约束：

- **严格有界（`max_retries <= 2`）**：超过 2 轮仍无法修复的输出，大概率是输入本身歧义或 Schema 定义矛盾，继续重试只会白白放大 **Token** 账单与尾延迟；应直接走人工兜底或返回显式失败状态码。
- **盲重试不如定向反馈**：把具体字段名与约束范围回传给模型，修复成功率远高于调高 `temperature` 重新抽卡。

## 延伸阅读与动手实验

- 动手跑通完整校验器、修复重试与评测集：[Lab 02: 结构化输出与 EDD 评测](/labs/lab02-structured-eval)
- 约束解码、FSM/CFG 引擎选型与多厂商能力对比：[结构化输出工程指南](/engineering/structured-output)
- 高频面试题与边界案例速查：[结构化输出 Q&A](/interview/structured-output-qna)
- 线上契约升级、双轨解析与回滚手册：[LLM 输出契约兼容性 Playbook](/interview/llm-output-contract-compatibility-playbook)

## 面试高频追问

1. **追问：已经开启了 OpenAI Structured Outputs（`strict: true`），后端代码还需要 Pydantic / JSON Schema 校验吗？**
   - **考察点**：区分「语法/结构合规」与「业务语义正确 + 纵深防御」。
   - **答题要点**：必须保留。第一，约束解码只保证语法和有限子集类型，无法覆盖跨字段业务不变量（如退款额不超过实付额、引用 ID 真实存在）；第二，网络截断（`finish_reason == "length"`）或内容审核拒绝（`refusal` 字段）仍会导致无有效结构；第三，多模型路由/降级到不支持严格模式的备选模型时，后端校验是最后防线。

2. **追问：为什么 `JSONSchemaBench` 等研究指出，开启约束解码后某些任务的准确率反而下降？**
   - **考察点**：对约束解码副作用的认知与 Schema 设计经验。
   - **答题要点**：若 Schema 缺乏可空逃生阀（`null`）或 `unknown` 枚举，掩码会迫使模型编造合法但错误的字段值；若直接要求先输出最终标签而不允许先输出 `rationale` / `evidence`，会剥夺自回归模型通过中间 **Token** 展开推理的空间。解法是「推理字段前置 + 可空字段 + 兜底枚举」。

3. **追问：如果每次请求都需要把当前用户的 500 个动态标签放入 `enum` 做约束解码，会引发什么线上事故？**
   - **考察点**：文法编译开销与缓存失效意识。
   - **答题要点**：每次不同的 Schema 都会触发服务端重新编译 FSM/CFG 掩码表，缓存命中率归零，导致 TTFT 飙升甚至打满推理节点 CPU。正确做法是让 Schema 保持静态（如 `tag_id: string`），把候选标签列表放进 Prompt 上下文，再通过应用层硬断言校验返回 ID 是否在合法集合内。

4. **追问：在流式输出一个包含「退款金额」和「客服回复草稿」的 JSON 时，前端应该怎么处理？**
   - **考察点**：Partial JSON Streaming 与原子字段保护。
   - **答题要点**：对 `draft_reply` 采用渐进渲染以降低体感延迟；对 `refund_amount`、`order_id`、`action` 等数值/决策字段采用 `@stream.done` 语义，在流式状态机确认该字段完整闭合且通过后端硬断言前，绝不展示中间数字或触发执行按钮。

5. **追问：线上需要把一个被 6 个下游服务消费的抽取字段 `price`（元，float）改为 `price_cents`（分，int），如何零停机迁移？**
   - **考察点**：契约版本化与向后兼容演进能力。
   - **答题要点**：按 Expand -> Migrate -> Contract 三步推进：先将 `schema_version` 升级并在 Schema 中保留 `price` 同时新增 `price_cents`（或由网关兼容层按规则双填并校验一致性）；按批次升级 6 个消费方改读 `price_cents` 并监控旧字段读取计数；确认旧流量与缓存过期归零后，再发 Major 版本移除 `price`。

---

**下一章**：[03 RAG 核心链路与混合检索](/learn/l2-foundation/03-rag-fundamentals) — 让模型基于可验证、可过滤、可溯源的外部权威知识回答问题。
