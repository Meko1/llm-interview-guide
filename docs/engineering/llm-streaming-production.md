---
title: "LLM 流式传输、缓冲与指标埋点生产化"
stageId: l2-foundation
trackRole: deep-dive
order: 212
difficulty: 基础
readingTime: 18 分钟
updated: "2026-12"
prerequisites:
  - text: L1-03 第一次 API 调用与流式输出
    link: /learn/l1-starter/03-first-api-streaming
  - text: L2-05 从脚本到异步流式服务
    link: /learn/l2-foundation/05-service-architecture
outcomes:
  - 能够按交互形态在 SSE、WebSocket、WebRTC 与 HTTP Chunked 之间做出合理选型
  - 掌握 Nginx/反向代理防缓冲配置、微批 Chunk 聚合与有界背压队列实现
  - 能够落地 Partial JSON 流式渲染、工具参数分片缓冲、取消传播与 TTFT/ITL 埋点
---

# LLM 流式传输、缓冲与指标埋点生产化

> **定位与姊妹页分工**：本页专注**传输层与单流生产语义**——涵盖 **SSE vs WebSocket vs WebRTC** 协议选型、显式事件帧协议、微批 Chunk 缓冲、反向代理防缓冲配置（`X-Accel-Buffering: no`）、流式结构化增量 JSON（Partial JSON）与工具参数分片处理、客户端取消/背压治理，以及 **TTFT / ITL / TPOT** 指标埋点。跨节点无状态故障切换、多副本断线续传恢复、Redis Stream 游标治理与大规模会话韧性系统设计，请看姊妹页 [LLM 流式会话韧性与断线续传剧本](/interview/llm-streaming-session-resilience-playbook)。

## 一、问题定义与 2025-2026 现状校准

自回归推理逐 Token 输出，一条 600 Token 的回答总耗时常在 8 至 20 秒。若采用非流式阻塞等待，用户会在第 3 秒开始怀疑页面卡死，同时触发网关默认超时。**流式输出的本质不是加速总计算量，而是把用户体感等待从“总生成时长”压缩到 TTFT（Time To First Token），并让连接生命周期显式可控。**

2025 至 2026 年，生产流式架构已形成四项明确校准：

1. **SSE 仍是文本与 Agent 事件流默认首选**：相比早期盲目上 WebSocket，如今文本问答、Reasoning 思考过程展示、工具状态推送及 MCP Streamable HTTP 普遍采用 `POST` 提交 + **SSE（`text/event-stream`）** 推送 + 独立 `POST /cancel` 控制面，天然兼容现有 HTTP/2 网关、鉴权与审计。
2. **WebRTC 接管实时多模态语音/视频流**：全双工语音对话要求端到端延迟 `< 300 - 500 ms`，基于 TCP 的 WebSocket 在弱网丢包时会触发队头阻塞（HOL Blocking）；实时语音 API 普遍切向 WebRTC（UDP + ICE + Opus/SRTP）。
3. **不要逐 Token 裸发网络包**：高速推理引擎（80 至 200+ tokens/s）若每 Token 触发一次 TCP flush 与 React 重渲染，会打满浏览器主线程并放大帧头开销。生产标准是 **20 至 80 ms 微批聚合（Micro-batching）**。
4. **结构化流式必须“展示乐观、执行严格”**：正文 UI 字段可用增量 Partial JSON 解析提前渲染，但 `tool_call` 参数必须缓冲完整并通过 Schema 与权限校验后才可执行。

## 二、核心机制、架构与选型对比

### 2.1 传输协议横向对比：SSE vs WebSocket vs WebRTC vs HTTP Chunked

| 维度 | SSE (HTTP/2 优先) | WebSocket | WebRTC (Media/DataChannel) | HTTP Chunked (NDJSON) |
| --- | --- | --- | --- | --- |
| 通信方向 | 服务端单向推送（上行走 HTTP） | 全双工双向 | 全双工双向（媒体 + 数据） | 服务端单向推送 |
| 底层传输 | TCP（HTTP/1.1 或 HTTP/2） | TCP（Upgrade 握手） | UDP（DTLS/SRTP/SCTP） | TCP |
| 建连握手 RTT | 1 - 2 | 2 - 3 | 3 - 5 (含 ICE/STUN) | 1 - 2 |
| 浏览器同域并发上限 | HTTP/1.1 为 6 / HTTP/2 为 100+ | 无 6 连接限制 | 受 ICE 端口与终端算力限制 | 同 SSE |
| 弱网队头阻塞 | 有（TCP 层） | 有（TCP 层） | 可规避（非可靠/部分可靠通道） | 有（TCP 层） |
| 断线重连语义 | 原生 `EventSource` + `Last-Event-ID` | 需自建心跳与序号重传 | ICE Restart + 媒体抖动缓冲 | 需完全自建 |
| 代理与网关穿透 | 极佳（标准 HTTP，需关缓冲） | 中（需长连接 Upgrade 支持） | 较差（企业防火墙常需 TURN） | 极佳 |
| 最佳适用场景 | 聊天、RAG 引用、Agent 进度流 | 协同编辑、高频双向控制指令 | 实时语音/视频多模态低延迟通话 | 服务间内部转发、批量导出 |

### 2.2 显式版本化事件协议与流生命周期状态机

禁止向前端裸透传上游厂商的原始文本 chunk。应用网关应统一收敛为带 `seq`（对应 SSE `id`）的版本化事件协议，将正文、思考态、工具进度、引用与计费解耦：

```text
event: message.start     | id: 1 | data: {"v":1,"stream_id":"s_123","message_id":"m_456","model":"primary"}
event: message.delta     | id: 2 | data: {"seq":2,"channel":"answer","text":"首先，我们需要核对"}
event: tool.status       | id: 3 | data: {"seq":3,"call_id":"tc_9","tool":"query_policy","status":"running"}
event: citation          | id: 4 | data: {"seq":4,"items":[{"doc_id":"doc_88","title":"差旅报销规范"}]}
event: message.completed | id: 5 | data: {"seq":5,"finish_reason":"stop","usage":{"input_tokens":812,"output_tokens":265}}
```

单条流在服务端对应确定性状态机（若已落盘 `completed` 则完成优先；在此前收到显式取消则 `cancelled` 优先）：

```text
created -> queued -> connecting -> generating <--> tool_waiting -> (completed | cancelled | failed)
```

**关键工程区分**：浏览器 TCP 断开只说明**下行消费者暂时消失**（可能是地铁切网），并不等价于**用户点击了停止按钮**。高价值任务应区分“断连宽限期（如 5 至 15 秒等待重连）”与“显式业务取消（立刻 `abort` 上游推理以止损）”。跨节点重连存储设计见姊妹页。

### 2.3 核心延迟与可靠性指标 SLO 参考

| 指标 | 精确定义 | 聊天交互参考 SLO (P95) | 异常时优先排查层 |
| --- | --- | ---: | --- |
| **TTFT** | 收到请求到发出首个可见正文 Delta 的耗时 | $\le 1,200$ ms | 排队、RAG 检索、Prefill 长度、代理缓冲 |
| **ITL** (Inter-Token Latency) | 相邻两个输出 Token 到达的时间间隔 | $\le 80$ ms | GPU 批处理抢占、网络抖动、微批窗口过大 |
| **TPOT** (Time Per Output Token) | `(总生成耗时 - TTFT) / (输出 Token 数 - 1)` | $\le 45$ ms | 模型 Decode 吞吐、KV Cache 显存换出 |
| **Cancel Propagation** | 收到 `/cancel` 到中止上游连接耗时 | $\le 200$ ms | 协程取消信号未透传到 HTTP Client |
| **Mid-Stream Failure Rate** | 已发首包但未达 `completed`/`cancelled` 占比 | $\le 0.3$% | 上游超时、代理 `read_timeout`、OOM |
| **Backpressure Pause Rate** | 触发单连接有界队列满阈值的流占比 | $\le 1.0$% | 弱网慢客户端、前端主线程渲染阻塞 |

## 三、可运行配置与代码样例

### 3.1 反向代理（Nginx）防缓冲最小安全配置

线上 50% 以上的“本地是流式、上线变一次性整段吐出”都源于反向代理或 CDN 缓冲与压缩：

```nginx
location /api/v1/streams/ {
    proxy_pass http://llm_gateway_upstream;
    proxy_http_version 1.1;
    proxy_set_header Connection "";           # 启用 keepalive 且禁止误传 close

    proxy_buffering off;                      # 关闭 Nginx 响应体缓冲
    proxy_cache off;                          # 禁止缓存流式响应
    gzip off;                                 # 禁止 gzip 攒满压缩块再 flush
    chunked_transfer_encoding on;

    add_header Cache-Control "no-cache, no-transform" always;
    add_header X-Accel-Buffering "no" always; # 通知上游/多层 Nginx 透传禁缓冲

    proxy_connect_timeout 5s;
    proxy_read_timeout 180s;                  # 必须大于服务端心跳间隔与长思考时间
    proxy_send_timeout 60s;
}
```

### 3.2 Python 异步微批聚合、有界背压、取消传播与 Partial JSON / Tool 缓冲

以下脚本零外部依赖，可直接运行，演示服务端如何同时完成 **TTFT/ITL/TPOT 埋点、50ms 微批聚合、有界队列背压、心跳保活、显式取消、`tool_call` 参数严格缓冲以及 Partial JSON 乐观字段提取**。

```python
from __future__ import annotations

import asyncio, json, re, time
from dataclasses import dataclass, field
from typing import AsyncIterator


@dataclass
class StreamMetrics:
    started_at: float = field(default_factory=time.perf_counter)
    first_at: float | None = None
    last_at: float | None = None
    tokens: int = 0
    itls: list[float] = field(default_factory=list)
    bp_waits: int = 0

    def record(self) -> None:
        now = time.perf_counter()
        self.tokens += 1
        if self.first_at is None:
            self.first_at = now
        elif self.last_at is not None:
            self.itls.append((now - self.last_at) * 1000)
        self.last_at = now

    def summary(self) -> dict[str, float | int]:
        ttft = (self.first_at - self.started_at) * 1000 if self.first_at else -1.0
        tpot = ((self.last_at - self.first_at) * 1000) / max(self.tokens - 1, 1) if self.first_at and self.last_at else 0.0
        p95 = sorted(self.itls)[int(0.95 * (len(self.itls) - 1))] if self.itls else 0.0
        return {"tokens": self.tokens, "ttft_ms": round(ttft, 2), "tpot_ms": round(tpot, 2), "itl_p95_ms": round(p95, 2), "bp_waits": self.bp_waits}


def extract_partial_string_field(buf: str, key: str) -> str | None:
    """乐观提取未闭合 JSON 中的字符串字段，仅用于 UI 预览渲染。"""
    m = re.search(rf'"{re.escape(key)}"\s*:\s*"((?:[^"\\]|\\.)*)', buf)
    if not m:
        return None
    raw = re.sub(r"\\(?:u[0-9a-fA-F]{0,3})?$", "", m.group(1))
    try:
        return json.loads(f'"{raw}"')
    except json.JSONDecodeError:
        return raw


async def sse_stream_adapter(
    upstream: AsyncIterator[dict], cancel_event: asyncio.Event,
    flush_s: float = 0.05, max_batch: int = 8, heartbeat_s: float = 15.0, maxsize: int = 32,
) -> AsyncIterator[str]:
    metrics, q = StreamMetrics(), asyncio.Queue(maxsize=maxsize)
    tool_bufs: dict[str, list[str]] = {}
    batch: list[str] = []
    seq, last_flush, last_emit = 0, time.perf_counter(), time.perf_counter()

    async def producer() -> None:
        try:
            async for item in upstream:
                if cancel_event.is_set():
                    break
                if q.full():
                    metrics.bp_waits += 1
                await q.put(item)  # 有界队列：慢客户端自动反压上游读取
        finally:
            await q.put(None)

    def frame(event: str, payload: dict) -> str:
        nonlocal seq, last_emit
        seq += 1
        last_emit = time.perf_counter()
        return f"event: {event}\nid: {seq}\ndata: {json.dumps({'seq': seq, **payload}, ensure_ascii=False)}\n\n"

    prod = asyncio.create_task(producer())
    try:
        while not cancel_event.is_set():
            try:
                item = await asyncio.wait_for(q.get(), timeout=flush_s if batch else heartbeat_s)
            except asyncio.TimeoutError:
                now = time.perf_counter()
                if batch:
                    yield frame("message.delta", {"text": "".join(batch)})
                    batch.clear(); last_flush = now
                elif now - last_emit >= heartbeat_s:
                    last_emit = now; yield ": keep-alive\n\n"
                continue
            if item is None:
                if batch:
                    yield frame("message.delta", {"text": "".join(batch)})
                yield frame("message.completed", {"finish_reason": "stop", "metrics": metrics.summary()})
                return
            if item["type"] == "text":
                metrics.record(); batch.append(item["delta"])
                if len(batch) >= max_batch or (time.perf_counter() - last_flush) >= flush_s:
                    yield frame("message.delta", {"text": "".join(batch)})
                    batch.clear(); last_flush = time.perf_counter()
            elif item["type"] == "tool_delta":
                tool_bufs.setdefault(item["call_id"], []).append(item["delta"])
            elif item["type"] == "tool_done":
                # 严禁在 tool_delta 阶段执行工具；收齐并解析完整 JSON 后再触发校验
                yield frame("tool.ready", {"call_id": item["call_id"], "args": json.loads("".join(tool_bufs.pop(item["call_id"], [])))})
        yield frame("message.cancelled", {"metrics": metrics.summary()})
    finally:
        prod.cancel()
        await asyncio.gather(prod, return_exceptions=True)


async def _mock_upstream() -> AsyncIterator[dict]:
    await asyncio.sleep(0.06)
    for tok in ["首", "先", "，", "核", "对", "订", "单", "状", "态", "。"]:
        await asyncio.sleep(0.015); yield {"type": "text", "delta": tok}
    for part in ['{"order_', 'id": "ORD-77"}']:
        yield {"type": "tool_delta", "call_id": "tc_1", "delta": part}
    yield {"type": "tool_done", "call_id": "tc_1"}


if __name__ == "__main__":
    async def _run() -> None:
        async for f in sse_stream_adapter(_mock_upstream(), asyncio.Event(), flush_s=0.04, max_batch=4):
            print(f, end="")
        print("PARTIAL:", extract_partial_string_field('{"title":"复盘","summary":"收入同比增', "summary"))
    asyncio.run(_run())
```

## 四、生产踩坑与线上排障清单

| 线上现象 | 常见根因 | 关键观测指标 | 最小侵入修复 |
| --- | --- | --- | --- |
| 本地逐字流式，上线后卡 10 秒一次性整段出现 | Nginx `proxy_buffering` 默认开启、CDN 启用响应缓冲或开启 `gzip` 压缩 | 网关发出首包 vs 浏览器收到首包时间差 | 关闭 `proxy_buffering` 与 `gzip`，响应头加 `X-Accel-Buffering: no` 与 `Cache-Control: no-transform` |
| 用户同时开 7 个浏览器标签页后全站 API 卡死 | 站点仍跑在 HTTP/1.1，SSE 长连接占满浏览器同域 6 连接上限 | `http.protocol_version`、`pending_request_time` | 入口全量升级 HTTP/2（多路复用），或用 `BroadcastChannel` 跨标签共享单连接 |
| 弱网/后台手机端挂起导致网关 Pod OOM | 未对单连接写缓冲设上限，高速上游 Token 在内存无限堆积 | `process.resident_memory_bytes`、`queue.depth_max` | 使用有界 `Queue(maxsize=N)` 施加背压，写超时断开下行并转短期事件缓冲 |
| 模型思考 65 秒期间 SSE 连接被 LB 静默掐断 | ALB / Nginx 默认 `idle_timeout` 为 60 秒且期间无下行字节 | `sse.eof_without_terminal_event_rate` | 每 15 秒发送 `: keep-alive\n\n` SSE 注释心跳帧，同时把代理读超时调至 180s+ |
| 用户点击“停止生成”，月底账单却按完整回复扣费 | 只关闭了前端 `EventSource`，后端未向下游 HTTP Client 传播 cancel/abort | `cancel_to_upstream_abort_ms`、`post_cancel_tokens` | 显式 `/cancel` 接口触发 `cancel_event` 并关闭上游连接；审计上游是否支持强中断 |
| 流式工具调用提前报错或执行了不完整参数 | 收到第 1 个 `tool_call` delta 就反序列化调用业务 API | `tool.json_parse_error_rate` | 按 `call_id` 累加分片，仅在 `finish_reason == "tool_calls"` 或 `tool_done` 后校验并执行 |
| 高危敏感词已先闪现在用户屏幕上 0.5 秒才被撤回 | 逐 Token 即时输出叠加异步流中审核，必然存在展示先于拦截的窗口 | `safety.mid_stream_redact_count` | 高合规场景改为按**句子/子句边界缓冲审核**再 flush，以 200 至 500 ms TTFT 换取零闪现 |

::: details 进阶深挖：Partial JSON 乐观渲染与流中安全审核的延迟权衡
1. **Partial JSON 渲染的“防闪烁”纪律**：使用增量 JSON 解析器（如 `partial-json`、`best-effort-json-parser` 或 Vercel AI SDK `streamObject`）时，只适合对**追加型文本字段**（`title`、`summary`、`markdown_body`）做边收边渲染。对于**离散控制字段**（`severity`、`approve_button_enabled`、`chart_numeric_value`），必须在字段值闭合（收到后续 `,` 或 `}`）后才更新 UI，避免 `"1000"` 先被渲染成 `"1"` 再跳变成 `"1000"` 误导用户。
2. **流中安全审核三档缓冲策略**：
   - **极速档（普通消费问答）**：立即吐出微批 Token，后台滑动窗口检测，命中时发 `event: message.redacted` 覆盖前端已渲染内容。TTFT 增量 `0 ms`，但存在短暂闪现窗口。
   - **平衡档（企业内部助手）**：按句末标点（句号、问号、分号或换行符）或每 32 至 48 字符切句缓冲，整句过轻量分类器后放行。TTFT 增量约 `250 - 600 ms`，显著降低闪现概率。
   - **严控档（金融投顾/对外法务）**：全量生成并完成合规规则 + 审核模型复核后一次性展示，或仅流式展示“正在检索/正在合规复核”进度事件。
3. **浏览器原生 `EventSource` 的局限**：原生 `EventSource` 仅支持 `GET` 且无法自定义 `Authorization` 请求头。生产常见两种解法：一是 `POST /messages`（带 Bearer Token 与 `idempotency_key`）返回 `stream_id`，再以 `fetch()` + `ReadableStream` 读取 POST/GET SSE 流；二是颁发短有效期单次签名 ticket 给 `GET /streams/{stream_id}`。
:::

## 五、延伸阅读与关联实验

- [LLM 流式会话韧性与断线续传剧本](/interview/llm-streaming-session-resilience-playbook)：姊妹页——跨节点重连、Redis Stream 游标与并发竞态系统设计
- [L1-03 第一次 API 调用与流式输出](/learn/l1-starter/03-first-api-streaming)：SSE 流式基础上手
- [L2-05 从脚本到异步流式服务](/learn/l2-foundation/05-service-architecture)：异步 FastAPI 服务化架构
- [LLM 应用开发全栈工程实践](/engineering/llm-app-dev)：幂等、重试、降级与多层缓存全景
- [结构化输出与约束解码工程详解](/engineering/structured-output)：Schema 契约与约束解码原理
- [模型网关与多模型路由](/engineering/llm-gateway)：上游多厂商流式转发与配额治理
- [推理优化](/inference/inference-optimization)：影响 TTFT 与 TPOT 的 Continuous Batching 与 PagedAttention

## 六、高频面试追问

**Q1：做 AI 聊天应用，SSE、WebSocket 和 WebRTC 怎么选？**
按交互方向与延迟预算选：文本聊天、RAG 引用与 Agent 状态推送本质是“低频上行 + 持续下行”，优先选 **SSE（基于 HTTP/2）+ 独立 HTTP 取消接口**，最契合现有鉴权、审计与负载均衡；只有需要高频双向实时交互（如协同画布、边生成边频繁注入控制指令）时再选 WebSocket；如果是端到端 `< 500 ms` 的实时全双工语音/视频对话，选基于 UDP 的 **WebRTC** 规避 TCP 队头阻塞。

**Q2：为什么本地跑流式很丝滑，一上生产就变成等十几秒一次性全部吐出？**
绝大多数是中间代理层缓冲了响应体。逐跳排查：Nginx 是否开启 `proxy_buffering` 或 `gzip`（需关闭并下发 `X-Accel-Buffering: no` 与 `Cache-Control: no-transform`）；CDN / WAF 是否在做整包安全扫描；应用框架是否误把中间步骤写成了收集完整字符串的同步包装（例如未实现流式迭代的中间件）。

**Q3：为什么不建议收到一个 Token 就立刻发一个 SSE 包？**
在 100+ tokens/s 的推理速度下，逐 Token 发包会放大 HTTP/SSE 帧头开销、频繁触发系统调用与前端 DOM/Markdown 全量重排，导致手机端发烫卡顿。按 `20 - 80 ms` 或 `4 - 8` 个 Token 做微批聚合，人眼几乎感知不到延迟增加，却能把网络包与前端渲染次数压低 4 至 8 倍。

**Q4：TTFT、ITL 和 TPOT 分别衡量什么？TTFT 突然升高怎么排查？**
TTFT 是首 Token 延迟（决定“是不是卡住了”），ITL 是相邻两 Token 到达间隔（决定“有没有一顿一顿的卡顿”），TPOT 是平均每输出 Token 耗时（衡量整体阅读流速）。TTFT 升高按 Trace 分段拆解：入口排队（看并发限流）-> 预处理/RAG 检索（看向量库与重排耗时）-> 上游建连与 Prefill（看输入长度与 Prefix Cache 命中率）-> 代理层是否发生缓冲。

**Q5：客户端 SSE 断连时，应该立刻取消上游大模型推理吗？**
不应该一刀切。把**网络被动断连**和**用户主动取消**区分开：如果是用户点击“停止生成”，必须通过幂等 `/cancel` 接口立即向上游传播中止信号释放算力与费用；如果是 TCP 意外断开，可能只是移动网络切换，对高价值长任务可设 5 至 15 秒宽限期并缓冲事件供 `Last-Event-ID` 续传，超期无人重连再取消。

**Q6：流式输出 JSON 或 Tool Call 时，前端和后端分别怎么处理？**
原则是**展示乐观、执行严格**。前端展示类文本字段可以用 Partial JSON 解析器边收边渲染，但数字、枚举和按钮状态等离散字段需等闭合后再更新；后端的 `tool_call` 参数在流中是碎片 delta，必须按 `call_id` 完整拼接，直到收到结束标志并通过 JSON Schema、权限范围与幂等键校验后，才能触发真实工具执行。

**Q7：慢客户端长期不消费 SSE 数据，如何防止拖垮整个网关服务？**
为每条流配置**有界内存缓冲队列**（禁止无界 `list` 累积）。队列到达高水位时暂停读取上游流（反压）；若下游 TCP 写超时超过阈值（如 10 秒）仍无进展，主动断开该下行连接，按策略把生成结果转为短期持久化供重连拉取，或触发预算取消，避免单条慢连接把 Pod 内存打爆。
