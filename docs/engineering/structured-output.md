---
title: "结构化输出与约束解码工程详解"
stageId: l2-foundation
trackRole: deep-dive
order: 211
difficulty: 基础
readingTime: 16 分钟
updated: "2026-12"
prerequisites:
  - text: L1-04 Prompt 作为工程契约
    link: /learn/l1-starter/04-prompt-as-contract
  - text: L2-02 结构化输出与契约工程
    link: /learn/l2-foundation/02-structured-outputs
outcomes:
  - 掌握 Prompt 约束、JSON Mode、Tool Calling 与约束解码（FSM/PDA/CFG）的本质差异
  - 理解 XGrammar、Outlines、llguidance 与 OpenAI Strict Schema 的实现原理与性能开销
  - 能够设计抗幻觉的 Output Contract（reasoning 前置、nullable 出口）与分层修复兜底链
---

# 结构化输出与约束解码工程详解

::: tip 对应四阶段主线与实验
查看完整输出契约版本演进、硬断言 vs 软检查（BAML 模式）与可运行校验重试代码，请见 **[L2-02 结构化输出与契约工程](/learn/l2-foundation/02-structured-outputs)** 与 **[Lab 02 结构化输出与 EDD 评测](/labs/lab02-structured-eval)**。
:::

> **定位与姊妹页分工**：本页深入底层机制与引擎选型，覆盖 Prompting、JSON Mode、Tool Calling 与约束解码（FSM / CFG）谱系、XGrammar / Outlines / llguidance 性能对比、约束解码的三大副作用、Schema 设计原则及语义校验兜底链。入门契约版本演进请看 [L2-02 结构化输出与契约工程](/learn/l2-foundation/02-structured-outputs)；流式增量 JSON 前端渲染请看 [LLM 流式传输与生产化](/engineering/llm-streaming-production)。

## 一、问题定义与 2025-2026 现状校准

自回归 LLM 本质上是基于词表概率分布的逐 Token 采样器，天生产出自由文本。一旦将其接入数据库写入、工单分流或 `Tool Calling`，常见翻车包括：前后夹带解释性废话、用 Markdown 代码块包裹、括号/引号未闭合、字段名拼写漂移、枚举值自由发挥或类型错乱（把数字输出成带单位字符串）。

在生产规模下，1% 的格式失效率不可接受：日均 100,000 次调用意味着每天 1,000 次线上解析异常；若是 5 步串行链路，整链无故障概率会跌至 $0.99^{5} \approx 0.951$（失败率约 4.9%）。

2025 至 2026 年，结构化输出领域达成三项关键演进：

1. **CFG 级约束解码成为推理引擎标配**：vLLM、SGLang 等主流引擎已原生集成 **XGrammar** 与 **llguidance**，将每步词表掩码计算压低到微秒级，并支持递归 JSON Schema（上下文无关文法 CFG）而不局限于正则/FSM。
2. **闭源 API 全面支持 Strict Schema**：OpenAI Structured Outputs（`response_format: json_schema, strict: true` 与工具 `strict: true`）、Anthropic/Gemini 原生结构化输出，使“语法 100% 合规”成为基础前提。
3. **工程重心从“能不能 parse”转向“语义对不对”**：大量生产评测表明，**强硬约束解码无法消除事实幻觉，反而可能压缩思考空间导致分类/推理掉点**。2026 年的最佳实践是“先推理或 `reasoning` 前置 + 约束解码 + `nullable` 逃生舱 + 业务语义校验 + 字段级 `EDD`”。

## 二、核心机制、架构与选型对比

### 2.1 结构化输出实现手段谱系

| 实现手段 | 作用阶段 | 语法合法率 | Schema 严格合规 | 首请求编译开销 | 典型适用场景 |
| --- | --- | ---: | --- | ---: | --- |
| **纯 Prompt + Few-shot** | 输入提示 | 88% - 97% | 弱（易多废话/缺键） | 0 ms | 非关键内部脚本、不支持约束的老模型 |
| **JSON Mode** | 解码层（通用 JSON） | 99.9%+ | 无（仅保证是合法 JSON） | 0 ms | 键名动态开放的半结构化场景 |
| **Tool Calling（非 strict）** | 微调 + 模板 | 97% - 99.5% | 中（偶发类型/枚举越界） | 0 ms | 早期兼容 API（需配合 Pydantic 校验重试） |
| **Strict Schema / 约束解码** | 解码层 Logits 掩码 | 100% (未截断时) | 强（字段/类型/枚举全合规） | 5 - 300 ms | 生产抽取、分类、强类型 `Tool Calling` |
| **BAML / 宽容解析修复** | 输出后处理 | 99.5%+ | 依赖 Schema 与重试 | < 1 ms | 需保留模型自由推理、避免约束掉点的复杂任务 |

核心区分：**JSON Mode 只保证“它是合法 JSON”，Strict Schema / 约束解码保证“它是严格符合你契约的那个 JSON”**。

### 2.2 约束解码原理与主流引擎对比

约束解码在每一步采样前，根据当前已生成前缀所处的文法状态，把词表 $V$（通常 $|V| \approx 128\text{k} - 152\text{k}$）中所有会导致文法非法的 Token 的 logit 置为 $-\infty$：

```text
已生成前缀: {"age":
合法下一 Token 集合: 数字 [0-9]、可选空格    ──► 其余 ~150,000 个 Token logits 置为 -inf
已生成前缀: {"age": 28, "role":
合法下一 Token 集合: 双引号 "               ──► 仅 1 个确定性分支，部分引擎可直接 Fast-Forward
```

| 引擎 / 方案 | 文法表达能力 | 典型单步掩码延迟 (us) | 递归 Schema | 生态集成 | 核心优化技术 |
| --- | --- | ---: | --- | --- | --- |
| **XGrammar** | CFG（下推自动机 PDA） | 35 - 60 | 支持 | SGLang / vLLM / MLC | 区分上下文无关与上下文相关 Token，异步 CPU/GPU 重叠 |
| **llguidance** | CFG + 正则 + Lexer | 25 - 60 | 支持 | vLLM / OpenAI Guidance | 增量 Earley 解析 + Rust 零拷贝位图掩码 + 极速首编 |
| **Outlines** | FSM（正则/非递归 JSON） | 50 - 200 | 有限（需限深） | vLLM / TGI / Transformers | 离线将正则编译为 FSM 状态-词表索引查找表 |
| **llama.cpp GBNF** | CFG（BNF 扩展语法） | 100 - 800 | 支持 | llama.cpp / Ollama | 轻量 C++ 栈式解析，适合端侧本地小并发部署 |
| **OpenAI Strict Schema** | 受限 JSON Schema 子集 | API 托管 | 支持 (`$ref`) | OpenAI 兼容网关 | 服务端编译缓存（首次请求多耗时约 1 至 5 秒，缓存后复用） |

注：单步掩码延迟以 128k 词表、典型中等 JSON Schema 在 CPU 侧测算量级为参考；GPU Decode 单步通常为 10 至 40 ms（`10,000 - 40,000 us`），因此编译缓存命中后，XGrammar / llguidance 对单步延迟的额外占比低于 0.5%。

### 2.3 约束解码的三大副作用（高分考点）

1. **“语法合法”不等于“事实正确”**：如果 Schema 强制要求 `birth_date: string` 且不允许 `null`，当原文未提及出生日期时，模型被迫在合法日期格式里编造假值。**解法**：允许 `null` 或 `"unknown"` 枚举，并增加 `evidence_quote` 原文证据字段。
2. **思考空间被压缩导致准确率下降**：被迫第 1 个 Token 就输出 `{` 并立刻填 `"label": "reject"`，剥夺了自回归模型“先打草稿再定结论”的计算步数。**解法**：在 Schema 中把 `reasoning` 字段放在结论字段**之前**（或先用非约束模式/推理模型思考，再做第二跳轻量结构化抽取）。
3. **非自然 Schema 偏移训练分布**：超过 3 层的深层嵌套、晦涩缩写键名或复杂正则（如要求字段内嵌转义 JSON 字符串）会把模型推离预训练舒适区。**解法**：保持 Schema 扁平（嵌套 $\le 2$ 层）、键名语义自然、每个字段附简洁清晰的 `description`。

## 三、可运行代码样例：分层校验、修复与语义兜底链

即便开启了上游约束解码，生产代码仍必须防范 `finish_reason == "length"` 截断与跨字段语义矛盾（例如 `evidence_quote` 根本不在原文中，或 `discount > total_amount`）。以下 Python 脚本可直接本地运行，展示完整的 `Output Contract` 兜底流水线。

```python
from __future__ import annotations

import json
import re
from typing import Literal, Optional

from pydantic import BaseModel, Field, ValidationError, model_validator


# 1. 抗幻觉 Output Contract：reasoning 前置 + evidence 锚定 + nullable 逃生舱
class InvoiceExtraction(BaseModel):
    model_config = {"extra": "forbid"}  # 对应 JSON Schema additionalProperties: false

    reasoning: str = Field(description="先简述定位金额与税号的依据，不超过 80 字")
    invoice_no: Optional[str] = Field(default=None, description="发票号码；原文缺失时必须为 null")
    currency: Literal["CNY", "USD", "EUR", "unknown"] = Field(description="币种；不确定填 unknown")
    subtotal: Optional[float] = Field(default=None, ge=0)
    tax: Optional[float] = Field(default=None, ge=0)
    total: Optional[float] = Field(default=None, ge=0)
    evidence_quote: Optional[str] = Field(default=None, description="原文中包含总金额的精确片段")

    @model_validator(mode="after")
    def check_arithmetic(self) -> "InvoiceExtraction":
        if self.subtotal is not None and self.tax is not None and self.total is not None:
            if abs((self.subtotal + self.tax) - self.total) > 0.02:
                raise ValueError(f"金额校验失败: {self.subtotal} + {self.tax} != {self.total}")
        return self


def strip_and_repair_json(raw: str) -> str:
    """最小确定性清洗：去除 Markdown 围栏、首尾闲聊与常见尾逗号。"""
    cleaned = raw.strip()
    fence = re.search(r"\x60{3}(?:json)?\s*([\s\S]*?)\x60{3}", cleaned)
    if fence:
        cleaned = fence.group(1).strip()
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start != -1 and end > start:
        cleaned = cleaned[start : end + 1]
    cleaned = re.sub(r",\s*([}\]])", r"\1", cleaned)
    return cleaned


def verify_grounding(data: InvoiceExtraction, source_text: str) -> list[str]:
    """软语义检查：验证证据片段是否真实出自原文（防编造引用）。"""
    errors: list[str] = []
    if data.total is not None:
        if not data.evidence_quote or data.evidence_quote not in source_text:
            errors.append("evidence_quote 未在原文中精确命中，疑似金额幻觉")
    return errors


def parse_with_fallback(
    source_text: str,
    llm_outputs: list[tuple[str, str]],  # (raw_text, finish_reason)
) -> tuple[Optional[InvoiceExtraction], list[str]]:
    trace_errors: list[str] = []
    for idx, (raw, finish_reason) in enumerate(llm_outputs, start=1):
        if finish_reason == "length":
            trace_errors.append(f"attempt {idx}: truncated (finish_reason=length)")
            continue
        candidate = strip_and_repair_json(raw)
        try:
            payload = json.loads(candidate)
            parsed = InvoiceExtraction.model_validate(payload)
        except (json.JSONDecodeError, ValidationError) as exc:
            trace_errors.append(f"attempt {idx}: schema_error={exc.__class__.__name__}: {exc}")
            continue

        grounding_errs = verify_grounding(parsed, source_text)
        if grounding_errs:
            trace_errors.append(f"attempt {idx}: semantic_error={'; '.join(grounding_errs)}")
            continue
        return parsed, trace_errors
    return None, trace_errors


if __name__ == "__main__":
    doc = "电子发票 NO.INV-2026-091，不含税金额 100.00，税额 13.00，价税合计 USD 113.00。"
    # 模拟第 1 次输出带 markdown 围栏且金额算错，第 2 次带错误反馈重试后通过
    bt = "`" * 3
    simulated_responses = [
        (
            f"好的，结果如下：\n{bt}json\n"
            '{"reasoning":"读取合计","invoice_no":"INV-2026-091",'
            '"currency":"USD","subtotal":100.0,"tax":13.0,"total":120.0,"evidence_quote":"价税合计 USD 113.00",}'
            f"\n{bt}",
            "stop",
        ),
        (
            '{"reasoning":"核对 100+13=113","invoice_no":"INV-2026-091","currency":"USD",'
            '"subtotal":100.0,"tax":13.0,"total":113.0,"evidence_quote":"价税合计 USD 113.00"}',
            "stop",
        ),
    ]
    result, errs = parse_with_fallback(doc, simulated_responses)
    print("PARSED:", result.model_dump() if result else None)
    print("RETRY LOG:", errs)
```

生产落地时，重试应把 `trace_errors` 中的具体字段错误回喂给模型，且**严格限制最多 1 至 2 次重试**；仍失败则降级到人工复核队列或返回显式业务错误码，禁止静默塞入默认值污染数据库。

## 四、生产踩坑与线上排障清单

| 线上现象 | 常见根因 | 关键观测指标 | 最小侵入修复 |
| --- | --- | --- | --- |
| 新 Schema 上线首次请求 TTFT 飙升 2 至 8 秒 | 约束解码器首次将复杂 JSON Schema 编译为文法状态机，未做预热 | `grammar.compile_ms`、`ttft_p99_ms` | 服务启动期预热常用 Schema 缓存；避免在请求内动态拼接不同字段名破坏缓存键 |
| 开启 Strict Schema 后仍报 `JSONDecodeError` | 响应触发 `max_tokens` 或内容安全拒答（`refusal`），输出在半途截断 | `finish_reason.length_rate`、`refusal_rate` | 解析前先检查 `finish_reason == "stop"` 与 `refusal` 字段，再做 `json.loads` |
| OpenAI Strict Mode 接口直接返回 `400 Invalid Schema` | 缺少 `additionalProperties: false`，或可选字段未列入 `required` 并设为 `["string", "null"]` | `http.400.schema_reject_count` | 使用 Pydantic 适配器自动补齐 `additionalProperties: false` 与全量 `required` |
| 原文没有某个属性，模型却高频编造假值 | 字段设为必填非空，剥夺了模型表达“不知道”的合法 Token 路径 | `eval.false_positive_null_rate` | 字段改为 `Optional`（允许 `null`），Prompt 与 `description` 明确“缺失填 null”，加 `evidence_quote` |
| 加上约束解码后复杂分类 F1 下降 5 至 12 个百分点 | 结论枚举字段放在第 1 个键，模型无法先展开推理 | `eval.macro_f1` | 把 `reasoning` 字段放到结论字段之前，或拆成“自由思考 -> 轻量抽取”两步 |
| 推理服务 CPU 打满导致全集群吞吐下滑 | Schema 内含复杂正则回溯或超大动态枚举（如 5,000 个商品 SKU） | `cpu.grammar_mask_util`、`itl_p95_ms` | 禁止把数千动态 ID 塞进 `enum`；改用 RAG 候选集（Top-10）+ 服务端白名单校验 |
| `minLength` / `maximum` 等校验规则被静默忽略 | 多数 API Strict Schema 仅支持核心结构子集，不支持全部数值/长度关键字 | `semantic.validation_fail_rate` | 服务端 Pydantic 永远保留二次硬校验，不假设上游执行了全部 JSON Schema 关键字 |

::: details 进阶深挖：XGrammar 的 Token 分类优化与 Fast-Forward 解码
1. **为什么 XGrammar 能把 15 万词表掩码压到 50 微秒内**：在任意 JSON 文法状态下，词表中绝大多数 Token（超过 99%）是否合法**只取决于当前局部规则，而不依赖下推自动机的完整调用栈**。XGrammar 离线将词表划分为“上下文无关 Token（可预先缓存自适应压缩位图）”与“上下文相关 Token（占比常低于 1%，运行时再结合栈状态检测）”，并利用 CPU 线程与 GPU 当前步前向计算并行重叠，几乎隐藏了全部掩码耗时。
2. **Jump-Forward / Fast-Forward 反而可能加速推理**：JSON 中大量字符属于零信息熵的样板结构，例如 `{"reasoning": "`、 `", "currency": "`。当 FSM/PDA 在某状态只有**唯一合法 Token 序列**时，推理引擎（如 SGLang 的 Compressed FSM）可直接把整段确定性字符串追加进上下文并批量计算 KV，跳过多次昂贵的 GPU Decode 迭代。需注意：**Tokenizer 跨边界合并（如 `": "` 是单个 Token）** 要求引擎正确处理多字节/子词切分，否则会引入微妙的分布偏移。
3. **两步法 vs 单步 `reasoning` 前置如何选**：若任务需要复杂数学/多跳逻辑，且主模型是普通非推理模型，建议 `reasoning` 字段前置（省一次 RTT 和重复 Prefill 费用）；若 Schema 极其复杂或使用强推理模型（自带 hidden/visible thinking 通道），则推理本身已在独立 thinking 块完成，最终结构化输出无需再重复写冗长 `reasoning`。
:::

## 五、延伸阅读与关联实验

- [L2-02 结构化输出与契约工程](/learn/l2-foundation/02-structured-outputs)：Output Contract 版本演进与 BAML 模式
- [Lab 02 结构化输出与 EDD 评测](/labs/lab02-structured-eval)：动手实现校验重试与字段级评测实验
- [LLM 流式传输与生产化](/engineering/llm-streaming-production)：流式 Partial JSON 乐观渲染与工具参数分片缓冲
- [Function Calling 与 MCP](/agent/function-calling-mcp)：工具参数 Schema 约束与安全执行
- [LLM 应用开发全栈工程实践](/engineering/llm-app-dev)：端到端容错、重试与成本治理
- [解码策略基础](/basics/decoding)：Logits、温度采样与概率分布操控原理

## 六、高频面试追问

**Q1：怎么保证大模型在生产中稳定输出符合预期的 JSON？**
采用分层防线：优先开启 API 或自部署推理引擎的 **Strict Schema / 约束解码**（保证未截断时语法与结构 100% 合规）；次选 JSON Mode 或 Tool Calling；无论上游有多强，应用侧必须保留 **“检查 `finish_reason` -> 确定性清洗修复 -> Pydantic 类型与跨字段语义校验 -> 带精确错误信息的有界重试（最多 1 至 2 次）-> 降级人工”** 兜底链。

**Q2：JSON Mode 和 Structured Outputs（Strict Schema）有什么本质区别？**
JSON Mode 仅约束解码器输出“能被 `json.loads` 解析的任意 JSON 对象”，模型仍可能漏字段、改键名、把整数写成字符串或编造枚举值；Structured Outputs 将你指定的 JSON Schema 编译成文法状态机，逐 Token 强制字段名、层级、类型与枚举值严格匹配，省去了大量键名漂移防御逻辑。

**Q3：约束解码的底层原理是什么？词表有 15 万个 Token，为什么不会把推理拖得很慢？**
原理是将正则或 JSON Schema 编译成 FSM 或下推自动机（CFG），每步采样前把当前状态不允许的 Token logits 置为 $-\infty$。不慢的原因有三点：离线/首次编译并缓存状态掩码；XGrammar/llguidance 把 99% 以上的上下文无关 Token 预计算成压缩位图，运行时只检查极少栈相关 Token；掩码在 CPU 上与 GPU 前向推理异步重叠执行，部分引擎还能对固定样板符号做 Jump-Forward 快进。

**Q4：约束解码有哪些容易忽略的副作用？怎么缓解？**
主要有三个：第一，**只管格式不管事实**，如果字段非空会逼迫模型编造假值，需留 `null`/`unknown` 出口并加 `evidence_quote` 原文锚定；第二，**压缩思考空间**，直接输出结论枚举会掉点，应把 `reasoning` 字段放在结论前或拆成两步；第三，**怪异 Schema 偏移训练分布**，应保持扁平（嵌套 $\le 2$ 层）、键名自然并写好字段 `description`。

**Q5：为什么开启了 Strict Schema，线上依然会出现 JSON 解析失败？**
最常见是三种情况：`finish_reason == "length"`（达到 `max_tokens` 上限，尤其推理模型思考 Token 占用了总预算导致 JSON 输出一半被截断）、内容安全触发 `refusal` 返回拒答文本而非 JSON、以及上游流式网络中途断开。因此解析前必须显式校验 `finish_reason` 与 `refusal`。

**Q6：为什么不建议把 5,000 个动态业务 ID 写进 JSON Schema 的 `enum`？**
一是会导致文法编译耗时暴增、缓存命中率归零（每次请求 ID 集合微调都要重编），打满推理节点 CPU；二是巨型 Schema 本身会消耗数万输入 Token 并显著抬高模型选错率。正确做法是先通过检索召回 Top-10 至 20 候选并编号，只让模型在精简候选内选择，最后在服务端做数据库白名单校验。

**Q7：评估一个结构化抽取系统时，只看“JSON 解析成功率 100%”有什么问题？**
解析成功率只度量了语法外壳，完全掩盖了业务质量。生产 `EDD` 必须拆到**字段级指标**：非空字段的精确率/召回率/F1、缺失字段的 **Null 校准率**（原文没有时是否老实填 `null`）、跨字段业务守恒校验通过率（如 `subtotal + tax == total`），以及证据片段原文命中率。
