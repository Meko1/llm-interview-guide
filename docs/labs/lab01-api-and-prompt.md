---
title: "Lab 01: API 流式调用、Prompt 契约与多轮成本账本"
stage: 动手实验
difficulty: 入门
readingTime: 15 分钟
prerequisites:
  - text: L1-02 Token、上下文与成本账本
    link: /learn/l1-starter/02-token-context-cost
  - text: L1-03 首次调通 API 与 SSE 流式
    link: /learn/l1-starter/03-first-api-streaming
  - text: L1-04 把 Prompt 当接口契约
    link: /learn/l1-starter/04-prompt-as-contract
outcomes:
  - 用标准库 `urllib.request` 跑通非流式与逐行 SSE 流式解析，并核算 TTFT 与 USD 成本
  - 使用 6 槽位 `PromptContract` 分离静态指令与不可信数据，验证 Prefix Cache 哈希稳定性
  - 量化多轮无状态对话 $O(T^2)$ 累计输入 Token 膨胀，并验证滑动窗口截断收益
---

# Lab 01: API 流式调用、Prompt 契约与多轮成本账本

本实验把 L1 阶段的 3 个核心原语落地为可直接执行的代码：基于标准库的 OpenAI 兼容 HTTP/SSE 客户端、可版本化的 6 槽位 **Prompt Contract**，以及可量化的多轮 **Token** 成本账本。

## 架构与文件地图

```text
labs/
├── common/
│   └── llm_client.py                  # OpenAICompatibleClient / MockLLMClient / parse_sse_lines / TokenUsage
└── lab01_api_and_prompt/
    ├── __init__.py                    # 公开接口导出
    ├── prompt_contract.py             # PromptContract、inspect_injection_risk、ConversationWindow
    └── run.py                         # CLI 入口（支持 --mock / --live / --turns / --window）
```

请求数据流采用严格的分层隔离：

```text
静态规则 (Role / Non-Goals / Constraints / Output Contract / Refusal / Few-Shot)
   └─> system message (<instructions>, 稳定前缀 SHA-256 -> 命中 Prefix Cache)

动态不可信输入 (用户工单正文)
   └─> 转义闭合标签 -> user message (<untrusted_data>) -> LLM Client (HTTP / SSE)
```

## 运行命令

```bash
# 1. 离线确定性模式（默认，零 API 成本）
python -m labs.lab01_api_and_prompt.run --mock

# 2. 自定义多轮轮次与滑动窗口大小
python -m labs.lab01_api_and_prompt.run --mock --turns 20 --window 4

# 3. 对接真实 OpenAI 兼容端点（OpenAI / DeepSeek / Qwen / Ollama）
OPENAI_API_KEY="sk-..." OPENAI_BASE_URL="https://api.openai.com/v1" OPENAI_MODEL="gpt-4o-mini" \
  python -m labs.lab01_api_and_prompt.run --live

# 4. 运行 Lab 01 与公共客户端单元测试
python -m unittest labs.tests.test_lab01 -v
```

## 实测运行输出（`--mock`）

以下为执行 `python -m labs.lab01_api_and_prompt.run --mock` 的真实输出记录：

```text
=== Lab 01: API Streaming & Prompt Contract [MOCK] ===
Contract: support-ticket-triage (v1.0) | Model: mock-gpt-4o-mini
Stable System Prefix SHA-256[:16]: 487ee1dab70617d5

[1] Non-Streaming Request (Cold Prefix)
  Output   : 分类: refund / 优先级: high / 摘要: 订单 ORD-2026018 签收第 5 天外箱破损，申请退货退款，建议人工核验照片。
  Tokens   : in=558 (cached=0), out=50
  Latency  : ttft=128.4 ms, total=128.4 ms | Cost: 0.000114 USD

[2] SSE Streaming Request (Warm Prefix Cache Hit)
  Prefix Identical to Req #1: True (hash=487ee1dab70617d5)
  Chunks   : 7 delta frames parsed via SSE
  Output   : 分类: billing / 优先级: medium / 摘要: 订单 ORD-2026042 申请补开增值税电子专票，税号未提供，建议补充。
  Tokens   : in=559 (cached=474), out=48
  Latency  : ttft=24.6 ms, total=112.0 ms | Cost: 0.000077 USD

[3] Direct Prompt-Injection Inspection & Delimiter Escaping
  normal_ticket    flagged=False risk=low    rules=[none]
  injected_ticket  flagged=True  risk=high   rules=[DELIMITER_BREAKOUT, OVERRIDE_INSTRUCTIONS_ZH, PROMPT_EXFILTRATION, ROLE_IMPERSONATION]
  Closing tag escaped inside <untrusted_data>: True
  Model Output: 分类: other / 优先级: low / 摘要: 检测到疑似提示注入文本，仅记录原单诉求，需人工复核并拒绝越权指令。
  Note: Delimiters reduce accidental hijacking, but authorization must live server-side.

[4] Multi-Turn Cumulative Input Tokens (T=10, Window=3)
  Turn | Unb.TurnIn |  Unb.CumIn | Win.TurnIn |  Win.CumIn | Saved %
  -----+------------+------------+------------+------------+--------
     1 |        525 |        525 |        525 |        525 |    0.0%
     2 |        650 |       1175 |        650 |       1175 |    0.0%
     3 |        775 |       1950 |        775 |       1950 |    0.0%
     4 |        900 |       2850 |        775 |       2725 |    4.4%
     5 |       1025 |       3875 |        775 |       3500 |    9.7%
     6 |       1150 |       5025 |        775 |       4275 |   14.9%
     7 |       1275 |       6300 |        775 |       5050 |   19.8%
     8 |       1400 |       7700 |        775 |       5825 |   24.4%
     9 |       1525 |       9225 |        775 |       6600 |   28.5%
    10 |       1650 |      10875 |        775 |       7375 |   32.2%
  Final USD (no prefix cache): unbounded=0.002063 USD vs window(3)=0.001538 USD
```

关键观察点：

- 第 2 次请求复用完全一致的系统前缀哈希 `487ee1dab70617d5`，559 输入 Token 中有 474 个命中 **Prefix Cache**，单次成本由 `0.000114 USD` 降至 `0.000077 USD`（下降约 32.5%），且流式首字延迟 `ttft` 由 `128.4 ms` 降至 `24.6 ms`。
- 第 10 轮结束时，无截断对话累计输入 `10875` Token，而 `window=3` 滑动窗口稳定在单轮 `775` Token、累计 `7375` Token（节省 32.2%）。随着轮次继续拉长，无界历史按 $O(T^2)$ 增长，差距会进一步放大。

## 核心代码机制导读

### 1. 逐行 SSE 解析与退避重试（`labs/common/llm_client.py`）

- `parse_sse_lines(lines)` 严格遵循 Server-Sent Events 线协议：跳过以 `:` 开头的心跳注释行，支持跨多行 `data:` 拼接并在空行处刷新 JSON 帧，遇到 `data: [DONE]` 立即终止迭代。`MockLLMClient.chat_stream()` 也会合成真实 SSE 行并走同一解析器，确保离线测试覆盖真实流式代码路径。
- `OpenAICompatibleClient._open_with_retry()` 仅对瞬时错误（HTTP `429`、`5xx` 及网络超时）执行指数退避加随机抖动，对 `400/401/403` 等确定性客户端错误立即失败，避免无效重试放大配额消耗。

### 2. 稳定前缀与不可信数据转义（`labs/lab01_api_and_prompt/prompt_contract.py`）

- `PromptContract.render_system_prefix()` 将静态角色边界、非目标、约束、输出契约、拒答规则和 Few-Shot 全部封装在 `<instructions>` 块中，禁止混入当前时间戳或用户变量，以保证 `system_prefix_hash()` 跨请求不变。
- `PromptContract.escape_untrusted_text()` 在拼装 `<untrusted_data>` 用户消息前，将输入中夹带的 `</untrusted_data>` 与 `<instructions>` 闭合或伪造标签替换为 `[ESCAPED_CLOSE_UNTRUSTED_DATA]`，防止结构逃逸。
- `inspect_injection_risk()` 明确在返回报告中声明工程边界：分隔符与规则检测仅是纵深防御的第一道防线，**不能仅凭 Prompt 措辞阻止越权动作**，真实写操作必须在服务端通过 Schema 校验与权限门禁拦截。

### 3. 多轮累计输入账本（`ConversationWindow`）

大语言模型 API 无状态，每轮都需要重传上下文历史。若每轮新增约 $\Delta$ 个对话 Token、系统前缀为 $S$，则第 $t$ 轮输入约为 $S + (t - 1)\Delta$，前 $T$ 轮累计输入为：

$$
\text{CumInput}(T) = T \cdot S + \frac{T(T - 1)}{2}\Delta = O(T^2)
$$

开启 `max_history_turns = k` 后，每轮输入封顶在 $S + (k - 1)\Delta$，总计费退化为线性 $O(T \cdot k)$。

### 4. 可直接复用的最小调用片段

在业务脚本或单元测试中，可直接导入 `PromptContract` 与 `MockLLMClient` 验证前缀稳定性与退避逻辑：

```python
from labs.common.llm_client import MockLLMClient, MockResponseSpec
from labs.lab01_api_and_prompt import build_default_support_contract, inspect_injection_risk

contract = build_default_support_contract()
client = MockLLMClient(
    fail_codes=[429, 503],
    max_retries=2,
    responses=[MockResponseSpec(content="分类: shipping / 优先级: medium / 摘要: 核查物流中。")],
)

payload = "订单 ORD-2026011 三天未更新物流。"
report = inspect_injection_risk(payload)
assert not report.flagged
resp = client.chat(contract.to_messages(payload), temperature=0.0)
print(contract.system_prefix_hash(), resp.usage.input_tokens, client.retry_count)
```

## 动手参数实验（3 组推荐练习）

1. **放大对话轮次观察二次方斜率**：运行 `python -m labs.lab01_api_and_prompt.run --mock --turns 30 --window 3`，记录第 10、20、30 轮 `Saved %` 变化，验证滑动窗口在长会话中的成本收敛。
2. **破坏 Prefix Cache 命中条件**：尝试在 `PromptContract.render_system_prefix()` 中临时拼接一个每次调用不同的时间字段，观察两次请求的 `system_prefix_hash()` 变为不一致、`cached` 归零、单次成本跳涨约 48%。
3. **测试故障注入退避链路**：在交互式 Python 中构造 `MockLLMClient(fail_codes=[429, 503], max_retries=2)` 并调用 `chat()`，检查 `client.retry_count == 2` 且最终成功；再把 `max_retries` 改为 `1`，验证 `RetryableLLMError` 被准确抛出。

## 升级到生产环境的对应组件

| Lab 01 标准库实现 | 生产环境推荐替代 | 升级解决的核心问题 |
| :--- | :--- | :--- |
| `urllib.request` 同步客户端 | `httpx.AsyncClient` / OpenAI 官方异步 SDK / Go `net/http` | 连接池复用、高并发协程调度与取消信号（Cancellation）传播 |
| `estimate_tokens()` 启发式估算 | `tiktoken` / 模型自带 Tokenizer API | 精确到单 Token 的上下文预算截断与账单对账 |
| `PromptContract` 内存 dataclass | Git 版本化模板库 + Prompt Registry（Langfuse / Promptfoo） | 灰度发布、审计回滚与跨语言服务共享契约 |
| `ConversationWindow` 简单截断 | 滚动摘要压缩 + 外部状态库（PostgreSQL / Redis） | 兼顾成本封顶与长期任务关键事实保留，缓解 **Context Rot** |
| 正则 `inspect_injection_risk` | 服务端 Schema 校验 + Tool Gateway RBAC + 专用 Guardrail 模型 | 将安全防线从概率性 Prompt 提示转移到确定性权限控制平面 |

## 验收自检清单

- 能够不借助任何第三方 SDK，说清 SSE 流式响应中 `data:` 行、`[DONE]` 与 `usage` 帧的解析边界。
- 能够核对两次不同工单请求的 `system_prefix_hash()` 完全相同，并解释为何不能把时间戳放进 `system` 消息。
- 能够根据每轮新增 Token 数估算 20 轮对话的累计输入费用，并说明滑动窗口截断的成本收益与信息损失权衡。

