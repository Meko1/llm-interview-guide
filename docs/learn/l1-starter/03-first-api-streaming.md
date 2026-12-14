---
title: 03 首次调通 API 与 SSE 流式
stage: L1 入门
difficulty: 入门
readingTime: 25 分钟
prerequisites:
  - text: 02 Token、上下文与成本账本
    link: /learn/l1-starter/02-token-context-cost
lab:
  text: Lab 01 API 流式与 Prompt 契约
  link: /labs/lab01-api-and-prompt
outcomes:
  - 能区分 Chat Completions 与 Responses API 的演进边界，并通过 base_url / api_key / model 统一接入六类主流端点
  - 能正确解析 SSE 数据帧、[DONE] 结束标记与 stream_options.include_usage 账单事件
  - 能计算并观测 TTFT、TPOT 与多轮无状态对话的 O(T^2) 输入膨胀成本
  - 能按 HTTP 状态码实施重试分类、三段式超时控制与指数退避全抖动（Full Jitter）
---

# 03 首次调通 API 与 SSE 流式

> **TL;DR**：无论底层模型是云端闭源服务还是本地开源权重，**OpenAI 兼容 HTTP 协议**都是当前应用层最通用的最小公约数。写好第一次调用的核心不是把响应打印到控制台，而是从第一天起就把 **SSE 流式拆包、TTFT/TPOT 观测、多轮无状态 $O(T^2)$ 账单裁剪** 与 **可重试错误退避** 纳入客户端契约。

## 1. Chat Completions vs OpenAI Responses API

2025–2026 年间，模型调用接口形成两条并行标准：经典的 `POST /v1/chat/completions` 与新一代 `POST /v1/responses`。工程选型前需先看清两者的语义差异：

| 对比维度 | Chat Completions（`/v1/chat/completions`） | OpenAI Responses API（`/v1/responses`） |
| --- | --- | --- |
| **定位** | 跨厂商、跨自托管引擎的事实通用标准 | 面向多步推理、内置工具与事件流的新一代接口 |
| **状态模型** | 纯无状态（客户端每轮重传完整 `messages`） | 默认无状态，亦支持服务端按 `previous_response_id` 串链 |
| **输出数据结构** | 扁平 `choices[].message`（文本或 `tool_calls`） | 类型化 `output[]` 条目列表（推理摘要、工具调用、消息分项） |
| **流式事件粒度** | 单一 `data:` JSON 增量块（`delta.content`） | 语义化具名 SSE 事件（如 `response.output_text.delta`） |
| **跨供应商兼容度** | **极高**（OpenAI / DeepSeek / Qwen / Ollama / vLLM 全支持） | **逐步扩展**（部分网关与引擎已跟进，老端点仍以 Completions 为主） |
| **L1 推荐策略** | **作为应用层默认兼容协议**，将客户端封装在独立适配层后 | 仅当强依赖原生推理项、内置检索/代码执行工具时按需启用 |

**架构底线**：业务代码禁止直接耦合某家 SDK 的专有响应对象。定义一个极薄的 `ChatResponse` / `StreamChunk` 内部数据类，底层即可在 Chat Completions 与 Responses API 之间无痛切换。

## 2. 一套代码统一接入六类模型后端

只要抽象出三个环境变量——`OPENAI_BASE_URL`、`OPENAI_API_KEY`、`OPENAI_MODEL`——同一份客户端代码即可无缝切换云端 API、国内聚合网关与本地 GPU/CPU 推理服务：

| 后端提供商 / 引擎 | 兼容 Base URL 示例 | 常见 `OPENAI_MODEL` 示例 | 鉴权与接入要点 |
| --- | --- | --- | --- |
| **OpenAI** | `https://api.openai.com/v1` | `gpt-4.1-mini` / `o4-mini` | 标准 Bearer Token；生产建议锁定带日期后缀快照 |
| **DeepSeek** | `https://api.deepseek.com/v1` | `deepseek-chat` / `deepseek-reasoner` | 推理模型增量思考内容位于 `delta.reasoning_content` |
| **通义千问（DashScope）** | `https://dashscope.aliyuncs.com/compatible-mode/v1` | `qwen-plus` / `qwen-max` | 使用兼容模式路径；注意地域端点（北京/新加坡） |
| **硅基流动（SiliconFlow）** | `https://api.siliconflow.cn/v1` | `Qwen/Qwen2.5-72B-Instruct` | 托管多款开源权重，适合低成本横向模型对比 |
| **Ollama（本地开发）** | `http://127.0.0.1:11434/v1` | `qwen2.5:7b` / `llama3.1:8b` | 本地默认无需真实 Key，传占位串（如 `ollama`）即可 |
| **vLLM（自托管生产）** | `http://vllm-svc:8000/v1` | 与 `--served-model-name` 一致 | 启动时通过 `--api-key` 开启内网鉴权，支持 Prefix Cache |

> **凭证安全底线**：严禁将真实 API Key 硬编码进源码、Notebook、前端 JS 包或 Git 提交历史；本地使用环境变量或 `.env`（加入 `.gitignore`），线上使用密钥管理服务（KMS / Vault）注入。

## 3. 流式传输 SSE（Server-Sent Events）协议帧剖析

如果关闭流式（`stream: false`），生成 800 Token 可能需要等待 10–25 秒才会收到首个字节，极易触发浏览器/网关超时并造成用户流失。开启 `stream: true` 后，服务端返回 `Content-Type: text/event-stream`，按 **SSE** 规范逐帧推送：

```text
HTTP/1.1 200 OK
Content-Type: text/event-stream; charset=utf-8
Cache-Control: no-cache
X-Accel-Buffering: no

: keep-alive

data: {"id":"chatcmpl-1","choices":[{"index":0,"delta":{"role":"assistant","content":""},"finish_reason":null}]}

data: {"id":"chatcmpl-1","choices":[{"index":0,"delta":{"content":"首字"},"finish_reason":null}]}

data: {"id":"chatcmpl-1","choices":[{"index":0,"delta":{},"finish_reason":"stop"}]}

data: {"id":"chatcmpl-1","choices":[],"usage":{"prompt_tokens":128,"completion_tokens":42,"total_tokens":170}}

data: [DONE]
```

### 流式解析必避的 5 个坑

1. **必须显式开启 `stream_options: {"include_usage": true}`**：默认流式响应**不返回 `usage`**，导致成本账本出现黑洞；开启后最后一条数据帧会带 `choices: []` 与精确 `usage` 对象（兼容端点如 Ollama/vLLM 亦普遍支持）。
2. **绝不能假设「一个 TCP chunk = 一条完整 SSE 行」**：网络分包可能把一条 JSON 截断在半路，甚至切在单个 UTF-8 中文字符的 3 个字节中间；必须使用**增量行缓冲 + UTF-8 增量解码器**（或 `readline()`）。
3. **过滤空行与注释心跳行**：以 `:` 开头的行（如 `: OPENROUTER PROCESSING` / `: keep-alive`）是合法 SSE 注释，用于保活连接，解析器必须直接跳过而不能送进 `json.loads`。
4. **判空保护 `choices` 与 `delta.content`**：首帧可能只有 `role`，推理模型帧可能只有 `reasoning_content`，终帧可能只有 `usage`（`choices` 为空数组），必须安全读取。
5. **务必检查 `finish_reason`**：`stop` 代表正常结束；`length` 代表触碰 `max_tokens` 被硬截断（下游 JSON 必然损坏）；`content_filter` 代表触发安全过滤；`tool_calls` 代表进入工具调度。反代 Nginx 层还需关闭缓冲（`proxy_buffering off;`），否则流式会退化成整包卡顿。

## 4. 延迟指标：TTFT、TPOT 与端到端感知

流式应用的延迟不能只看一个平均值，必须拆解为三个可归因的指标：

$$L_{\text{total}} = \text{TTFT} + (N_{\text{out}} - 1) \times \text{TPOT}$$

| 指标 | 全称与含义 | 主要物理瓶颈 | 交互体验参考阈值 | 常见优化杠杆 |
| --- | --- | --- | ---: | --- |
| **TTFT** | Time To First Token（请求发出到收到第 1 个有效内容 Token） | 网络 RTT + 服务端排队 + **Prefill** 长度 | 交互问答 < 800–1,500 ms | 缩短无用输入、命中 **Prefix Cache**、同地域部署 |
| **TPOT** | Time Per Output Token（后续每个输出 Token 的平均间隔） | **Decode** 显存带宽与并发 Batch 大小 | 流畅阅读 < 30–50 ms/token | 选更小/MoE 模型、量化、投机解码 |
| **Output TPS** | 输出吞吐速率（$1000 / \text{TPOT}$） | 同 TPOT | > 20–35 tokens/s（超人眼阅读速） | 同上，并减少不必要废话输出 |
| **$L_{\text{total}}$** | 完整响应结束耗时 | TTFT + 输出总长度 | 取决于业务是否等待全量 JSON | 非对话任务做流式局部渲染或并发拆分子任务 |

## 5. 无状态 HTTP 与多轮 `messages` 的 `O(T^2)` 成本陷阱

Chat Completions 是**完全无状态（Stateless）**的 HTTP 协议——服务端不会替你记住上一轮聊了什么。为了让模型「记得」上下文，客户端必须在第 $t$ 轮把此前所有 `user` 和 `assistant` 消息重新打包放进 `messages` 数组发给服务端。

这个机制带来一个新手极易忽视的**平方级 Token 账单增长**：假设固定系统前缀为 $S$ Token，每轮对话（用户提问 + 助手回复）净增 $m$ Token，则第 $t$ 轮发送的输入 Token 为 $S + (t-1)m$。连续进行 $T$ 轮后，累计发送的总输入 Token 为：

$$I_{\text{total}}(T) = \sum_{t=1}^{T} \bigl(S + (t-1)m\bigr) = T \cdot S + \frac{T(T-1)}{2} \cdot m = O(T^2)$$

### 数值实算：设 S = 1,000，m = 600，输入单价 `USD 2.00 / 1M`（无缓存 vs 80% 缓存折扣）

| 对话轮数 $T$ | 末轮单次输入 Token | 累计总输入 Token | 无缓存输入费（USD） | 仅前缀缓存估算（USD） |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 1,000 | 1,000 | 0.0020 | 0.0020 |
| 5 | 3,400 | 11,000 | 0.0220 | 0.0076 |
| 10 | 6,400 | 37,000 | 0.0740 | 0.0206 |
| 20 | 12,400 | 134,000 | 0.2680 | 0.0686 |
| 40 | 24,400 | 508,000 | 1.0160 | 0.2516 |

即便服务端提供前缀缓存，40 轮后单轮输入也已逼近 **25k Token**，不仅推高 TTFT，还会触发严重的 **Context Rot**。

### L1 阶段必须落地的三条历史裁剪基线

1. **硬预算滑动窗口**：固定保留 `system` 消息，从最新一轮往前累加 Token，超出 $T_{\text{history}}$ 上限的旧轮次整对（`user` + `assistant`）截断，避免留下孤立的半轮消息。
2. **大载荷即用即弃**：单轮贴入的 5,000 行报错日志或长文档，回答完毕后在历史记录中替换为简短占位摘要，绝不原样携带进入后续 20 轮。
3. **长会话升级压缩/记忆**：超过 10 轮且需保留早期决策时，升级到滚动摘要与分层 **Memory**（详见 [L3-03 上下文工程与记忆系统](/learn/l3-advanced/03-context-and-memory)）。

## 6. 错误分类学、三段超时与指数退避全抖动

线上调用外部或自托管 LLM 接口，瞬时限流与尾延迟抖动是常态。盲目 `while True` 立即重试会把局部拥塞放大为雪崩；反之把 `400` 反复重试纯属浪费配额。

### HTTP 状态码处理决策表

| 状态码 | 含义 | 是否可重试 | 正确客户端动作 |
| ---: | --- | --- | --- |
| `400` | 请求参数非法 / 上下文超窗 | 否（除非缩减输入） | 检查报文结构；若为上下文超限，执行一次裁剪后重试或直接报错 |
| `401` | API Key 缺失、错误或过期 | 否 | 立即告警，检查环境变量与密钥轮换 |
| `403` | 账号无权访问该模型 / 地域受限 | 否 | 切换合规模型或权限组，禁止重试 |
| `404` | `base_url` 路径或 `model` 名称错误 | 否 | 核对路径是否漏 `/v1` 与模型 ID 拼写 |
| `408` / `409` | 请求超时 / 瞬时冲突 | 是 | 指数退避 + 全抖动重试 |
| `422` | Schema 或字段语义校验失败 | 否 | 修正请求体字段后重新提交 |
| `429` | 触发 RPM/TPM 限流或配额不足 | 是（区分限流 vs 欠费） | 优先遵循响应头 `Retry-After`；若明确为余额不足则立即停止并告警 |
| `500` / `502` / `503` / `504` | 服务端内部错误 / 网关超时 / 过载 | 是 | 指数退避 + 全抖动重试，达阈值触发降级备用模型 |

### 三段超时与全抖动（Full Jitter）公式

- **连接超时（`connect_timeout`）**：建议 `3–5s`，快速发现 DNS/路由不可达。
- **流式读间隔超时（`read_timeout` / idle timeout）**：建议 `15–30s`（推理模型首个思考段可适当放宽至 `60s`），检测上游假死断流。
- **端到端总截止时间（`total_deadline`）**：包含所有重试在内不得突破上游接口 SLA（例如 `45s`），避免请求堆积拖垮线程池。

第 $k$ 次重试（$k = 0, 1, 2, \dots$）采用 **Full Jitter** 打散重试尖峰：

$$\text{sleep}_k = \text{Uniform}\Bigl(0,\; \min(d_{\max},\; d_0 \cdot 2^k)\Bigr)$$

其中 $d_0$ 为基础退避（如 `0.5s`），$d_{\max}$ 为单次最大等待（如 `8.0s`），最大重试次数通常控制在 `2–3` 次。

## 7. 可运行代码对照：Python 标准库 vs `openai` SDK

### 7.1 零依赖 Python 标准库（完整 SSE + 重试 + TTFT/TPOT 统计）

与 [Lab 01](/labs/lab01-api-and-prompt) 架构一致，仅使用 `urllib.request`，不依赖任何第三方库即可看清协议层的每一个字节：

```python
"""Zero-dependency OpenAI-compatible SSE client with retry and TTFT/TPOT metrics."""

from __future__ import annotations

import json
import os
import random
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

RETRYABLE_STATUS = {408, 409, 429, 500, 502, 503, 504}


@dataclass
class StreamResult:
    text: str
    finish_reason: str | None
    usage: dict
    ttft_ms: float
    total_ms: float
    tpot_ms: float | None


def stream_chat_completion(
    messages: list[dict[str, str]],
    *,
    base_url: str | None = None,
    api_key: str | None = None,
    model: str | None = None,
    temperature: float = 0.2,
    max_tokens: int = 512,
    read_timeout: float = 30.0,
    max_retries: int = 3,
) -> StreamResult:
    url = (base_url or os.environ["OPENAI_BASE_URL"]).rstrip("/") + "/chat/completions"
    key = api_key or os.environ["OPENAI_API_KEY"]
    mdl = model or os.environ["OPENAI_MODEL"]

    payload = {
        "model": mdl,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "Accept": "text/event-stream",
    }

    for attempt in range(max_retries + 1):
        started = time.perf_counter()
        first_token_at: float | None = None
        chunks: list[str] = []
        finish_reason: str | None = None
        usage: dict = {}

        req = urllib.request.Request(url, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=read_timeout) as resp:
                for raw_line in resp:
                    line = raw_line.decode("utf-8", errors="replace").strip()
                    if not line or line.startswith(":"):
                        continue
                    if not line.startswith("data:"):
                        continue
                    data_str = line[5:].strip()
                    if data_str == "[DONE]":
                        break

                    event = json.loads(data_str)
                    if event.get("usage"):
                        usage = event["usage"]
                    choices = event.get("choices") or []
                    if not choices:
                        continue
                    choice = choices[0]
                    if choice.get("finish_reason"):
                        finish_reason = choice["finish_reason"]
                    delta_text = (choice.get("delta") or {}).get("content")
                    if delta_text:
                        if first_token_at is None:
                            first_token_at = time.perf_counter()
                        chunks.append(delta_text)
                        print(delta_text, end="", flush=True)

            ended = time.perf_counter()
            print()
            ttft_ms = ((first_token_at or ended) - started) * 1000
            total_ms = (ended - started) * 1000
            out_tokens = usage.get("completion_tokens", 0)
            tpot_ms = (
                (total_ms - ttft_ms) / max(1, out_tokens - 1)
                if out_tokens > 1 and first_token_at is not None
                else None
            )
            return StreamResult(
                text="".join(chunks),
                finish_reason=finish_reason,
                usage=usage,
                ttft_ms=round(ttft_ms, 1),
                total_ms=round(total_ms, 1),
                tpot_ms=round(tpot_ms, 2) if tpot_ms is not None else None,
            )
        except urllib.error.HTTPError as exc:
            if exc.code not in RETRYABLE_STATUS or attempt == max_retries:
                err_body = exc.read().decode("utf-8", errors="replace")
                raise RuntimeError(f"HTTP {exc.code}: {err_body[:300]}") from exc
            retry_after = exc.headers.get("Retry-After")
            delay = (
                float(retry_after)
                if retry_after and retry_after.isdigit()
                else random.uniform(0, min(8.0, 0.5 * (2**attempt)))
            )
            time.sleep(delay)
        except (urllib.error.URLError, TimeoutError) as exc:
            if attempt == max_retries:
                raise RuntimeError(f"Network error after retries: {exc}") from exc
            time.sleep(random.uniform(0, min(8.0, 0.5 * (2**attempt))))

    raise RuntimeError("Unreachable retry loop exit")
```

### 7.2 `openai` 官方 Python SDK 等价写法

生产项目中通常使用 `openai` SDK（底层为 `httpx`，自带连接池、异步 `AsyncOpenAI` 与基础退避），切换任意兼容端点同样只需传入 `base_url` 与 `api_key`：

```python
import os
from openai import OpenAI

client = OpenAI(
    base_url=os.environ["OPENAI_BASE_URL"],
    api_key=os.environ["OPENAI_API_KEY"],
    timeout=30.0,
    max_retries=2,
)

stream = client.chat.completions.create(
    model=os.environ["OPENAI_MODEL"],
    messages=[
        {"role": "system", "content": "用不超过两句话回答问题。"},
        {"role": "user", "content": "什么是 TTFT？"},
    ],
    temperature=0.1,
    stream=True,
    stream_options={"include_usage": True},
)

for chunk in stream:
    if chunk.choices and chunk.choices[0].delta.content:
        print(chunk.choices[0].delta.content, end="", flush=True)
    if chunk.usage:
        print("\nusage:", chunk.usage.model_dump())
```

> **提示**：即便使用 SDK，也应始终在业务侧显式记录 `ttft_ms`、`finish_reason`、`usage` 以及自定义总超时截止时间，不要把可观测性黑盒交给默认配置。

## 8. 延伸阅读与下一站

- **配套实验**：[Lab 01: API 流式与 Prompt 契约](/labs/lab01-api-and-prompt)（离线 `--mock` 完整复现 SSE 解析、重试与预算检查）
- **Reference Vault**：[LLM 流式传输生产实践](/engineering/llm-streaming-production)
- **下一章**：[04 把 Prompt 当接口契约](/learn/l1-starter/04-prompt-as-contract) — 链路通了之后，解决「如何让输出可控、可验证、能安全拒答」。

## 9. 高频面试追问（4 题）

1. **为什么开启 SSE 流式后很多团队发现账单统计丢了，或者后端代码解析最后一个 chunk 时报 `IndexError`？**
   - *答题要点*：流式默认不下发 `usage`，需显式传 `stream_options: {"include_usage": true}`；而携带 `usage` 的最后一个事件帧里 `choices` 往往为空列表 `[]`，直接写 `chunk.choices[0]` 必然越界。
2. **线上前端反映「流式接口明明开了 `stream=true`，但页面卡住 8 秒后一下子全吐出来」，排查路径是什么？**
   - *答题要点*：沿链路逐跳检查缓冲：推理网关/BFF 是否错误缓存了整个响应体再转发；Nginx/Ingress 是否未关 `proxy_buffering off` 或未设 `X-Accel-Buffering: no`；CDN/WAF 是否启用了响应体 gzip 整包压缩缓冲；推理模型本身是否在前 8 秒处于隐藏思考阶段未输出可见 `content`。
3. **多轮客服对话平均 25 轮后费用飙升且回复质量下降，数学原因与工程解法是什么？**
   - *答题要点*：HTTP API 无状态导致客户端全量重传历史，总输入呈 $O(T^2)$ 增长；同时长历史引发 Context Rot。解法包括硬预算滑动窗口、大文本工具输出即用即弃摘要、保持静态前缀触发 Prefix Cache，以及 L3 阶段引入滚动摘要与分层 Memory。
4. **面对上游 LLM 返回 `429`、`503` 与 `400`，重试策略应该如何区分？为什么指数退避必须加 Jitter？**
   - *答题要点*：`400` 属客户端请求错误不可盲目重试（除非确认为超窗后主动裁剪）；`429` 需区分速率限制（遵循 `Retry-After` 退避）与账号欠费（立即终止告警）；`503` 走有限次数指数退避。加 Full Jitter 是为了打散高并发下所有失败请求在同一秒同时回打造成的惊群效应（Thundering Herd）。
