---
title: 02 Token、上下文与成本账本
stage: L1 入门
difficulty: 入门
readingTime: 25 分钟
prerequisites:
  - text: 01 第一性原理与能力边界
    link: /learn/l1-starter/01-mental-model
lab:
  text: Lab 01 API 流式与 Prompt 契约
  link: /labs/lab01-api-and-prompt
outcomes:
  - 能按文本形态（英文/中文/JSON/代码/日志）估算 Token 消耗，避免用字符数误算预算
  - 能写出完整的 Context Window 预算方程并预留推理与输出空间
  - 能根据任务类型配置 temperature、top_p、max_tokens、stop 与 seed，并解释为何 temperature=0 仍非完全确定
  - 能核算输入输出定价不对称与 Prefix Cache 命中后的千次调用成本，并正确排列前缀顺序
---

# 02 Token、上下文与成本账本

> **TL;DR**：**Token** 是大语言模型分词、上下文容量（Context Window）、推理延迟与账单计费的唯一统一计量单位。上线前若只看「字数」不看 Token，只看「标称窗口」不算有效预算，或把动态时间戳放在 System Prompt 第一行破坏 **Prefix Cache**，延迟与费用往往会无声放大 3 到 10 倍。

## 1. 跨文本形态的 Tokenization 现实

按 [领域术语表](/meta/glossary)，Token 是分词器切分出的最小离散单元，范围从单个字节到常见词根。**绝对不要用「1 字 = 1 Token」或「1 词 = 1 Token」做粗暴换算**——不同内容形态与不同模型词表（如 `o200k_base`、DeepSeek、Qwen 词表）之间的密度差异极大。

### 常见内容形态 Token 密度经验表（估算基线）

| 内容形态 | 示例片段 | 约多少字符 / 1 Token | 1,000 字符约占 Token 数 | 典型膨胀原因 |
| --- | --- | ---: | ---: | --- |
| 英文自然语言 | `The quick brown fox jumps` | 3.8–4.2 | 240–265 | 高频词整词入表，效率最高 |
| 中文自然语言（大词表模型） | `请核对本季度报销发票` | 1.3–1.8 | 560–770 | 现代中文友好词表收录常用双字词 |
| 中文自然语言（早期/偏英词表） | `请核对本季度报销发票` | 0.5–0.9 | 1,100–2,000 | 生僻字触发 UTF-8 字节回退（1 字 2–3 Token） |
| 格式化 JSON（带缩进换行） | `{\n  "order_id": "A9"\n}` | 1.8–2.5 | 400–560 | 重复 Key 名、引号、冒号与缩进空格 |
| Python / TS 源代码 | `def fetch_user(uid: str):` | 2.6–3.4 | 295–385 | 标识符拆分、缩进与符号密度高 |
| 线上堆栈 / UUID / Base64 | `f47ac10b-58cc-4372-a567` | 1.5–2.2 | 455–670 | 随机十六进制串无法命中高频子词 |
| 表格 Markdown / HTML | `<td>12.50</td>` | 1.6–2.4 | 415–625 | 大量结构标签噪音挤压有效语义 |

除此之外，每条聊天消息还会额外附带 **3–7 个不可见协议开销 Token**（角色标记、起止分隔符等），以及工具调用时的 JSON Schema 字段描述。在高精度计费与截断场景，必须以**对应模型的真实 Tokenizer 或 API 返回的 `usage` 字段**为准；离线粗估仅用于发送前预检与留足安全余量（通常预留 10%–15% buffer）。

> **工程小技巧**：向模型传入 JSON 数据时，使用 `json.dumps(obj, ensure_ascii=False, separators=(",", ":"))` 去除无意义缩进空格并避免把中文转义成 `\u4e2d\u6587`——后者会让中文 Token 暴涨 3 至 4 倍。

## 2. Context Window 解剖与预算方程

**Context Window** 是单次模型调用所能同时「看见」的总 Token 上限。它不是持久化存储，也不是自动记忆——**输入与输出共同争抢同一块固定配额**。

```text
|<---------------------------- W_total (标称上下文窗口) ---------------------------->|
+--------+-------+--------------+-----------+------+-----------+------------+-------+
| System | Tools | RAG Evidence |  History  | User | Reasoning | Output Max | Guard |
+--------+-------+--------------+-----------+------+-----------+------------+-------+
|<--- 静态前缀 (Prefix Cache 黄金区) --->|<----- 动态后缀 ----->|<--- 生成预留区 --->|
```

单次调用必须满足的硬性预算方程：

$$W_{\text{total}} \ge T_{\text{sys}} + T_{\text{tools}} + T_{\text{rag}} + T_{\text{history}} + T_{\text{user}} + T_{\text{reasoning}} + T_{\text{out}} + T_{\text{guard}}$$

| 预算分项 | 含义 | 典型占比建议（以 32k 工作预算为例） | 常见失控原因 |
| --- | --- | ---: | --- |
| $T_{\text{sys}}$ | 系统指令、六槽位契约、静态 Few-shot | 1,000–3,500（约 5%–10%） | 不断追加补丁规则却从不删旧规则 |
| $T_{\text{tools}}$ | Function / MCP 工具 Schema 定义 | 0–5,000（约 0%–15%） | 一次性挂载 80+ 未筛选工具定义 |
| $T_{\text{rag}}$ | 外部检索注入的 Chunk 与元数据 | 4,000–12,000（约 15%–38%） | 盲目 `top_k=50` 塞入整篇 PDF |
| $T_{\text{history}}$ | 历史多轮对话与工具返回摘要 | 2,000–8,000（约 6%–25%） | 原始长日志/网页 HTML 直接留存多轮 |
| $T_{\text{user}}$ | 当前轮用户输入 | 200–2,000（约 1%–6%） | 未限制上传文本长度导致 `400` 溢出 |
| $T_{\text{reasoning}}$ | 推理模型隐藏思考链（仅推理模型） | 0–8,000（按需） | 忘记思考链也占输出配额并按输出单价计费 |
| $T_{\text{out}}$ | 预留最大可见输出（`max_tokens`） | 1,000–4,000（约 3%–12%） | 设为过小导致 JSON 半路截断 |
| $T_{\text{guard}}$ | 分词估算误差与协议标记缓冲 | 500–1,000（约 2%–3%） | 零余量卡线发送，遇生僻字即报错 |

### 标称窗口 vs 有效工作窗口

厂商宣传的 `128k / 200k / 1M` 是**技术上不报错的上限**，不等于「塞满 128k 后检索与指令遵循精度保持不变」。随着无关或矛盾 Token 堆积，模型会出现 **Context Rot**（上下文腐化，详见 [L3-03 上下文工程与记忆系统](/learn/l3-advanced/03-context-and-memory)）——表现为遗漏中段规则、混用过期数字、忽略输出约束。工程上应主动设定远小于标称值的**有效工作预算**（例如 16k–48k），先做精准筛选，再谈扩容。

## 3. 解码策略（Decoding Strategy）与非确定性真相

模型前向计算得到词表 logits 向量 $z = (z_1, \dots, z_V)$ 后，温度缩放 Softmax 将其转换为采样概率：

$$p_i = \frac{\exp(z_i / T)}{\sum_{j=1}^{V} \exp(z_j / T)}$$

- 当 $T \to 0$ 时，概率质量集中到最大值（趋近贪心解码 `argmax`）。
- 当 $T = 1$ 时，保持模型原始校准分布。
- 当 $T > 1$ 时，分布变平坦，低概率长尾词更容易被抽中，语义发散与胡言乱语风险同步上升。

### 核心解码参数对照表

| 参数名 | 作用机制 | 常见取值范围 | 关键注意事项 |
| --- | --- | ---: | --- |
| `temperature` | 缩放 logits 尖锐程度 | `0.0` – `2.0` | 事实抽取建议 `0.0–0.2`；超过 `1.2` 极易出现语法崩坏 |
| `top_p`（Nucleus） | 仅从累计概率达到 $p$ 的最小词集合中采样 | `0.1` – `1.0` | **建议与 `temperature` 二选一微调**，避免双重截断难以排查 |
| `max_tokens` / `max_completion_tokens` | 限制单次生成的最大 Token 数 | `1` – 模型上限 | 推理模型若用 `max_completion_tokens`，必须包含隐藏思考 Token |
| `stop` | 命中指定字符串序列时立即终止生成 | 最多 1–4 个串 | 适合定界符停止；注意某些推理/结构化接口不支持 |
| `seed` | 伪随机数生成器种子 | 整数 | 属于「尽力复现（best-effort）」，不保证跨批次严格一致 |
| `presence_penalty` | 惩罚已出现过的 Token（鼓励新主题） | `-2.0` – `2.0` | 抽取/代码场景保持 `0`，否则模型会刻意改写字段值 |
| `frequency_penalty` | 按出现频次递增惩罚（抑制复读） | `-2.0` – `2.0` | 过高会破坏重复出现的 JSON Key 与代码关键字 |

### 按任务类型的推荐起点配置

| 任务类型 | `temperature` | `top_p` | `max_tokens` | 说明 |
| --- | ---: | ---: | ---: | --- |
| JSON 抽取 / 分类 / 路由 | `0.0` | `1.0` | 512–1,024 | 优先稳定性与低方差 |
| 企业知识库 RAG 问答 | `0.1`–`0.2` | `1.0` | 1,024–2,048 | 兼顾忠实度与自然表达 |
| 代码生成 / 单测编写 | `0.0`–`0.2` | `0.95` | 2,048–4,096 | 多候选采样（`pass@k`）时可升至 `0.6–0.8` |
| 营销文案 / 头脑风暴 | `0.7`–`0.9` | `1.0` | 1,024–2,048 | 允许一定表达多样性，仍需后置合规检查 |

### 为什么 `temperature = 0` 线上仍然不完全确定？

许多开发者把 `temperature=0` 当作「100% 可复现开关」，但线上同一输入重复发 10 次仍可能出现措辞差异。核心原因有四条：

1. **GPU 浮点加法不满足结合律**：在 BF16/FP16 低精度下，$(a + b) + c \ne a + (b + c)$。推理引擎使用 **Continuous Batching** 动态拼批时，请求所处的 Batch 大小与归约顺序每次不同，导致 logits 末位出现微小漂移；当 Top-1 与 Top-2 候选词分差极小（例如 `0.0002`）时，`argmax` 就会翻转，并在后续自回归步骤中雪球式放大。
2. **MoE（混合专家）路由容量抖动**：稀疏 MoE 模型在批级 Token 路由时，同行请求可能影响专家负载均衡与丢弃边界。
3. **硬件与算子差异**：多机房异构 GPU、不同 Tensor Parallel 切分或 CUDA Kernel 调度路径引入微小数值差。
4. **服务端静默更新**：未锁定快照版本号（如只写 `model-latest`）时，后端量化策略或权重微调会改变分布。

**工程结论**：永远不要把业务正确性押注在「输出逐字节一致」上；需要用 **Schema 校验 + 断言规则 + 离线评测集统计分布** 保障质量。

## 4. 输入输出定价不对称与 Prefix Cache 机制

查阅任意主流模型定价页都会发现：**每百万输出 Token 的单价通常是输入 Token 的 3 到 8 倍**。这并非商业随意定价，而是 GPU 物理瓶颈的直接反映（底层原理详见 [L2-01 应用视角的模型底层机制](/learn/l2-foundation/01-internals-for-app-devs) 与 [L4-05 推理优化与容量规划](/learn/l4-mastery/05-inference-and-capacity)）：

- **输入阶段（Prefill）**：所有输入 Token 一次性并行做矩阵乘法，GPU 算力利用率高（Compute-bound），单 Token 边际耗时极低。
- **输出阶段（Decode）**：每次只能串行吐出 1 个 Token，每步都要从显存（HBM）重新搬运全部激活权重与 **KV Cache**（Memory-bandwidth-bound），占用显存槽位时间长、单 Token 硬件成本高数倍。

### Prefix Cache（前缀缓存）成本方程

当多个请求共享**逐 Token 完全一致的开头前缀**（如静态 `system` 指令、工具 Schema、固定 Few-shot）时，推理服务端可以直接复用之前算好的 **KV Cache** 块，避免重复 Prefill，并在账单上提供 **50%–90% 的缓存输入折扣**。设单次请求总输入为 $T_{\text{in}}$，其中可缓存静态前缀为 $T_{\text{prefix}}$，缓存命中率为 $h \in [0, 1]$，折扣率为 $d \in [0, 1]$，输入/输出每百万 Token 单价为 $P_{\text{in}}, P_{\text{out}}$，则单次请求成本为：

$$C_{\text{req}} = \frac{T_{\text{prefix}} \cdot h \cdot (1 - d) + (T_{\text{in}} - T_{\text{prefix}} \cdot h)}{10^6} \cdot P_{\text{in}} + \frac{T_{\text{out}}}{10^6} \cdot P_{\text{out}}$$

### 示例：1,000 次请求账单对照（假设 `P_in = USD 2.00 / 1M`，`P_out = USD 8.00 / 1M`，`d = 0.85`）

| 场景配置 | 静态前缀 | 动态输入 | 输出 Token | 命中率 $h$ | 每千次成本（USD） | 较基线降幅 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1. 动态时间放第 1 行（缓存失效） | 8,000 | 20,000 | 1,500 | 0% | 68.00 | 0.0% |
| 2. 静态前缀前置（命中 80%） | 8,000 | 20,000 | 1,500 | 80% | 57.12 | -16.0% |
| 3. 前缀前置 + 精简 RAG（12k -> 6k） | 8,000 | 14,000 | 1,500 | 80% | 45.12 | -33.6% |
| 4. 再压缩冗余输出（1.5k -> 600） | 8,000 | 14,000 | 600 | 80% | 37.92 | -44.2% |

> **最常犯的缓存破坏错误**：在 System Prompt 第一行写入 `当前时间：2026-12-03 14:22:09` 或 `request_id: uuid`。只要第 1 个 Token 发生变化，整条后续 **8,000 Token 的 KV Cache 全部失效**。正确做法是**静态内容永远置顶，动态变量一律后置到最后一条 User 消息或末尾区块**。

## 5. 交互式上下文预算与缓存计算器

拖动下方滑块，直接验证你的业务窗口占用率、是否溢出以及 Prefix Cache 节省比例：

<LlmCalculators default-tab="context" />

**建议顺手做 3 组对照实验**：
1. 把 `Cache Hit Rate` 从 `0%` 调到 `85%`，观察当静态 `System + Tools` 占比较高（例如 `12,000` Token）时的千次成本降幅。
2. 保持输入不变，将 `Output Tokens` 从 `500` 拉高到 `3,000`，体会输出单价不对称对总账单的杠杆效应。
3. 把 `Window Size` 设为 `32,000`，模拟 RAG 与 History 同步膨胀，确认触发溢出告警的临界点。

## 6. 可运行 Python Token 与成本估算器（零依赖）

以下代码仅依赖 Python 标准库，与 [Lab 01](/labs/lab01-api-and-prompt) 的设计风格一致，可直接保存为 `budget_estimator.py` 运行，用于在真正发起 HTTP 调用前做预算拦截与费用预测。

```python
"""Zero-dependency Token & Context Window cost estimator (aligned with Lab 01)."""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass

_CJK_RE = re.compile(r"[\u4e00-\u9fff\u3000-\u303f\uff00-\uffef]")
_ASCII_WORD_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_NUMBER_RE = re.compile(r"\d+")


@dataclass(frozen=True)
class PricingProfile:
    """Model pricing in USD per 1,000,000 tokens."""

    name: str
    window_size: int
    input_per_m: float
    output_per_m: float
    cache_discount: float = 0.75  # 0.75 means cached tokens pay 25%


@dataclass(frozen=True)
class BudgetReport:
    prefix_tokens: int
    dynamic_input_tokens: int
    total_input_tokens: int
    reserved_output_tokens: int
    guard_tokens: int
    total_budget_tokens: int
    window_size: int
    utilization_pct: float
    overflow: bool
    cost_usd_no_cache: float
    cost_usd_with_cache: float


def estimate_tokens(text: str) -> int:
    """Heuristic cross-script token estimator (always use model tokenizer for billing)."""
    if not text:
        return 0
    cjk_chars = len(_CJK_RE.findall(text))
    words = _ASCII_WORD_RE.findall(text)
    numbers = _NUMBER_RE.findall(text)

    word_tokens = sum(max(1, math.ceil(len(w) / 4)) for w in words)
    num_tokens = sum(max(1, math.ceil(len(n) / 3)) for n in numbers)
    consumed = cjk_chars + sum(len(w) for w in words) + sum(len(n) for n in numbers)
    remaining = max(0, len(text) - consumed)  # punctuation, spaces, brackets

    # CJK ~0.68 token/char on modern multilingual vocabs; punctuation ~0.55 token/char
    raw = cjk_chars * 0.68 + word_tokens + num_tokens + remaining * 0.55
    return max(1, math.ceil(raw))


def estimate_messages_tokens(messages: list[dict[str, str]]) -> int:
    """Estimate chat payload tokens including per-message framing overhead."""
    total = 3  # assistant reply priming tokens
    for msg in messages:
        total += 4  # role + delimiter markers
        total += estimate_tokens(msg.get("role", ""))
        total += estimate_tokens(msg.get("content", ""))
    return total


def evaluate_budget(
    *,
    system_prompt: str,
    tool_schemas: list[dict],
    rag_chunks: list[str],
    history_messages: list[dict[str, str]],
    user_query: str,
    max_output_tokens: int,
    profile: PricingProfile,
    cache_hit_rate: float = 0.8,
    guard_ratio: float = 0.10,
) -> BudgetReport:
    compact_tools = (
        json.dumps(tool_schemas, ensure_ascii=False, separators=(",", ":"))
        if tool_schemas
        else ""
    )
    prefix_tokens = estimate_tokens(system_prompt) + estimate_tokens(compact_tools) + 7
    rag_tokens = sum(estimate_tokens(c) + 6 for c in rag_chunks)
    history_tokens = estimate_messages_tokens(history_messages)
    user_tokens = estimate_tokens(user_query) + 4

    dynamic_input = rag_tokens + history_tokens + user_tokens
    total_input = prefix_tokens + dynamic_input
    guard_tokens = math.ceil(total_input * guard_ratio)
    total_budget = total_input + max_output_tokens + guard_tokens

    inp_unit = profile.input_per_m / 1_000_000
    out_unit = profile.output_per_m / 1_000_000
    no_cache = total_input * inp_unit + max_output_tokens * out_unit

    cached = prefix_tokens * max(0.0, min(1.0, cache_hit_rate))
    uncached = total_input - cached
    with_cache = (
        uncached * inp_unit
        + cached * inp_unit * (1.0 - profile.cache_discount)
        + max_output_tokens * out_unit
    )

    return BudgetReport(
        prefix_tokens=prefix_tokens,
        dynamic_input_tokens=dynamic_input,
        total_input_tokens=total_input,
        reserved_output_tokens=max_output_tokens,
        guard_tokens=guard_tokens,
        total_budget_tokens=total_budget,
        window_size=profile.window_size,
        utilization_pct=round(total_budget / profile.window_size * 100, 2),
        overflow=total_budget > profile.window_size,
        cost_usd_no_cache=round(no_cache, 6),
        cost_usd_with_cache=round(with_cache, 6),
    )


if __name__ == "__main__":
    profile = PricingProfile(
        name="demo-standard-128k",
        window_size=128_000,
        input_per_m=2.0,
        output_per_m=8.0,
        cache_discount=0.85,
    )
    report = evaluate_budget(
        system_prompt="你是企业工单分诊助手，仅基于给定证据输出 JSON。" * 80,
        tool_schemas=[{"name": "lookup_order", "parameters": {"order_id": "string"}}],
        rag_chunks=["退货政策：签收后 7 天内无理由退货，需保持原包装完好。"] * 12,
        history_messages=[
            {"role": "user", "content": "我的订单号是 ORD-2026-8841"},
            {"role": "assistant", "content": "收到，请问您需要查询物流还是申请退货？"},
        ],
        user_query="如果已经拆封还能退吗？",
        max_output_tokens=800,
        profile=profile,
        cache_hit_rate=0.8,
    )
    print(json.dumps(report.__dict__, ensure_ascii=False, indent=2))
```

## 7. 延伸阅读与下一站

- **Reference Vault**：[Tokenizer 与分词原理](/basics/tokenizer) / [解码与采样策略详解](/basics/decoding) / [长上下文与位置编码](/basics/long-context)
- **配套实验**：[Lab 01: API 流式与 Prompt 契约](/labs/lab01-api-and-prompt)
- **下一章**：[03 首次调通 API 与 SSE 流式](/learn/l1-starter/03-first-api-streaming) — 将预算控制接入 OpenAI 兼容 HTTP 协议、SSE 流式解析与多轮状态管理。

## 8. 高频面试追问（4 题）

1. **同一段 JSON 数据传给模型，有哪些零信息损失的方法可以立竿见影降低 20%–50% 的输入 Token？**
   - *答题要点*：关闭 `indent` 缩进与多余空格（`separators=(",", ":")`）；设置 `ensure_ascii=False` 避免中文 `\uXXXX` 转义；剔除下游不用的冗余字段与 `null` 默认值；批量同构对象改用紧凑 CSV/TSV 表头格式（省去重复 Key）。
2. **线上把 `temperature` 设成 `0` 且固定了 `seed`，为什么压测时相同输入仍偶发不同输出？**
   - *答题要点*：BF16/FP16 浮点加法非结合律 + Continuous Batching 动态拼批顺序变化导致 logits 末位抖动，Top-1/Top-2 分差极小时触发 `argmax` 翻转；补充 MoE 路由负载与服务端快照更新因素。
3. **为什么几乎所有模型 API 的输出 Token 单价都是输入的 3 到 8 倍？**
   - *答题要点*：Prefill 阶段并行矩阵乘属于算力受限（Compute-bound），硬件利用率高；Decode 阶段逐 Token 串行自回归读取全部权重与 KV Cache，属于显存带宽受限（Memory-bandwidth-bound），单 Token 占用 GPU 时间与显存周期显著更长。
4. **如何设计 Prompt 拼装顺序才能最大化 Prefix Cache 命中率？常见反模式有哪些？**
   - *答题要点*：严格遵循「最稳定 -> 最易变」排序：`静态 System 契约 -> 固定排序的 Tool Schema -> 静态 Few-shot -> 可复用知识前缀 -> 会话历史 -> 动态时间/用户信息/当前问题`。反模式包括把精确到秒的时间戳、`trace_id` 放首行，或每次请求随机打乱 `tools` 数组顺序。
