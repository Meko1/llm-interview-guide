---
title: 从脚本到异步流式服务
stage: L2 基础
order: 5
difficulty: 基础
readingTime: 28 分钟
prerequisites:
  - text: L1-03 首次调通 API 与 SSE 流式
    link: /learn/l1-starter/03-first-api-streaming
  - text: L2-02 结构化输出与契约工程
    link: /learn/l2-foundation/02-structured-outputs
lab:
  text: Lab 03 从零手写 Hybrid RAG
  link: /labs/lab03-hybrid-rag
outcomes:
  - 能把同步阻塞脚本改造为基于异步 I/O 与连接池的高并发流式 HTTP 服务
  - 能正确选型 SSE、WebSocket 与 HTTP Chunked，并处理流中途报错、代理缓冲与断线恢复
  - 掌握三级超时预算、指数退避加抖动、幂等键与多语言（Python / Java / TS）服务解耦模式
---

# 05 从脚本到异步流式服务

> **TL;DR**：把 Notebook 里的同步脚本直接套一层 Flask 上线，几乎会在第一个流量波峰被拖垮——传统微服务耗时 50 ms，而一次 LLM 生成耗时 5–30 s，同步工作线程会迅速被 I/O 等待占满。生产级 LLM 服务必须同时具备四项基础能力：**非阻塞异步流式 I/O**、**带类型化事件信封的流中途容错**、**超时/退避/幂等可靠性边界**，以及**业务后端与 AI 管线的清晰解耦**。

![企业级 LLM 应用六层参考架构](/diagrams/llm-app-stack.svg)

## 为什么同步阻塞脚本扛不住 LLM 流量

用 **Little's Law（利特尔法则）**算一笔极简并发账：

$$\text{最大吞吐 (RPS)} = \frac{\text{并发工作槽位数}}{\text{平均请求耗时 (s)}}$$

| 服务模型 | 工作槽位 | 典型单请求耗时 | 理论吞吐上限 (RPS) | 瓶颈根因 |
| :--- | ---: | ---: | ---: | :--- |
| 传统 CRUD（同步 4 Worker） | 4 | 0.05 s | 80.0 | CPU / DB 连接 |
| LLM 同步脚本（同步 4 Worker） | 4 | 10.00 s | **0.4** | 99% 时间死等上游 HTTP 响应 |
| LLM 异步服务（单进程 `asyncio` + 信号量） | 200 | 10.00 s | 20.0 | 上游限流与出口连接池 |

在同步阻塞模型下，只要同时进来 5 个用户，第 5 个用户就会被阻塞在连接队列里等待超过 10 秒。切换到异步 I/O（如 Python `asyncio` + `httpx.AsyncClient` + FastAPI `StreamingResponse`、Java Spring WebFlux、Node.js/Go 原生异步）后，单进程事件循环只需极少内存即可挂起数百上千条等待上游 **Token** 的长连接。

> **关键防坑**：异步事件循环最怕**混入同步 CPU 密集任务**。PDF 版面解析、本地 Embedding 推理、超大正则匹配或同步数据库驱动（如 `psycopg2`）会直接卡死整个事件循环，让所有并发 SSE 流同时冻结。这类任务必须卸载到独立线程池（`asyncio.to_thread`）、进程池或异步任务队列。

## 前后端流式协议选型：SSE vs WebSocket vs HTTP Chunked

| 对比维度 | SSE（`text/event-stream`） | WebSocket（`ws/wss`） | HTTP Chunked（NDJSON） |
| :--- | :--- | :--- | :--- |
| 通信方向 | 服务端 -> 客户端单向推送 | 全双工双向实时 | 服务端 -> 客户端单向推送 |
| 协议基础 | 标准 HTTP/1.1 或 HTTP/2 | 需 `Upgrade` 握手切协议 | 标准 HTTP/1.1 或 HTTP/2 |
| 网关 / CDN / LB 兼容性 | 极高（仅需关闭响应缓冲） | 中（需配置长连接与粘性会话） | 极高 |
| 鉴权与请求体 | `fetch` POST 支持自定义 Header 与 JSON Body | 浏览器原生不支持自定义 Header | 支持自定义 Header 与 JSON Body |
| 断线重连与续传 | 原生 `id` + `Last-Event-ID` 语义 | 需自行实现心跳与序号重传 | 需自行实现序号与重传 |
| 典型 LLM 适用场景 | **文本对话、RAG 问答、Agent 进度流（默认首选）** | 实时全双工语音打断（Voice Agent）、协同编辑 | 服务端对服务端（S2S）内部流式管道 |

### Nginx 与反向代理的 SSE 必配响应头

线上最常见的「本地流式正常，上线后卡 15 秒一次性吐完」故障，几乎都是反向代理默认开启了响应缓冲。后端响应必须显式返回以下响应头：

- `Content-Type: text/event-stream; charset=utf-8`
- `Cache-Control: no-cache, no-transform`（防止 CDN 压缩或改写分帧）
- `X-Accel-Buffering: no`（显式关闭 Nginx 缓冲）
- 定期发送 SSE 注释心跳帧（如每 15 秒发送 `: ping\n\n`），防止 ALB / Cloudflare / 企业防火墙在模型长推理静默期断开空闲连接。

## 流中途故障处理与断线恢复

传统 REST API 出错可以直接返回 HTTP `500` 或 `502`；但在 SSE 流式接口中，一旦服务端刷出第一个字节，**HTTP 状态码 `200 OK` 就已经写死在响应头里，无法再修改**。

### 1. 类型化事件信封（Typed Event Envelope）

生产 SSE 不应裸推纯文本片段，而应统一为带 `seq`（递增序号）与 `trace_id` 的结构化事件协议：

```text
id: 1
event: meta
data: {"trace_id":"tr_9f81c","schema_version":"1.0","model":"gpt-4o-mini"}

id: 2
event: delta
data: {"seq":2,"text":"订单在支付后 7 天内可申请全额退款"}

id: 3
event: citation
data: {"seq":3,"chunk_id":"refund#c1","source_uri":"kb://policy/refund.md"}

id: 4
event: error
data: {"seq":4,"code":"UPSTREAM_TIMEOUT","message":"上游模型响应超时","partial":true,"retryable":true,"trace_id":"tr_9f81c"}
```

当上游在中途断连、触发内容审核或超时时，服务端发送明确的 `event: error` 帧并标记 `partial: true`，前端据此在已渲染文本下方展示「回答未完整生成，可点击重试」与 `trace_id`，避免用户误以为截断的半句话就是完整结论。

### 2. 客户端断连：立即取消 vs 后台续传（Resumable Stream）

当用户刷新页面、切换 App 或地铁断网时，存在两种截然不同的策略，应按任务成本选型：

- **立即取消（Abort-on-Disconnect）**：适合低成本短对话。服务端轮询 `request.is_disconnected()`（或监听 `AbortSignal`），一旦客户端断开立即 cancel 上游请求，**立刻止损未生成的输出 Token 费用**。
- **后台生产 + 断线续传（Resumable Stream）**：适合长报告生成、高价推理模型或弱网移动端（参考 Vercel AI SDK + Redis Streams 模式）。将生成协程与 HTTP 连接解耦：后台 Worker 持续把 `(seq, event_json)` 写入带 TTL 的 Redis Stream；客户端重连时携带 `stream_id` 与 `Last-Event-ID`，网关先回放缺失帧，再无缝追上实时流，避免重复支付昂贵的 LLM 推理成本。

## 可靠性工程四件套

### 1. 三级超时预算（Timeout Budgets）

只配一个粗暴的 `timeout=60` 会在流中途卡死时白白挂满连接。必须拆分为三层：

| 超时层级 | 建议范围 | 防护目标 |
| :--- | ---: | :--- |
| `connect`（建连超时） | 2–3 s | 快速失败不可达节点或 DNS 异常，尽早切换备选供应商 |
| `read`（单帧间隔超时） | 15–20 s | 捕获「首字后僵死」的僵尸流（推理模型长思考阶段可单独放宽） |
| `total`（端到端总截止时间） | 60–90 s | 防止极慢的逐字滴水输出（1 token/5s）无限占用连接与预算 |

### 2. 指数退避 + 全抖动 + `Retry-After`

- **只重试瞬态可恢复错误**：`429 Too Many Requests`、`502/503/504`、建连超时或首字节前的读超时。
- **严禁重试确定性错误**：`400`、`401`、`403`、`404`、`422`、上下文超长错误；流已经向客户端吐出半截数据时也不应无感知从头重放同一流，而应交由客户端显式发起新请求或基于 `seq` 续传。
- **尊重 `Retry-After` 并加入 Full Jitter**：无 `Retry-After` 响应头时，采用全抖动公式打散惊群（Thundering Herd）：

$$t_{\text{sleep}} = \text{Uniform}\left(0,\; \min\left(t_{\text{cap}},\; t_{\text{base}} \cdot 2^{\text{attempt}}\right)\right)$$

### 3. 幂等键（`Idempotency-Key`）

对于触发写入副作用、创建异步长任务或扣减用户额度的接口，客户端必须在 Header 传入唯一 UUID `Idempotency-Key`：

1. 服务端以 `(tenant_id, idempotency_key)` 为唯一索引写入幂等记录表，并保存**请求体哈希（`request_hash`）**。
2. 状态为 `COMPLETED` 且哈希一致：直接返回缓存的响应结果，不重复调 LLM、不重复扣费。
3. 相同 Key 但 `request_hash` 不一致：返回 `409 Conflict`，防止客户端误复用旧 Key 引发静默错误。
4. 状态为 `IN_PROGRESS`：返回 `409` 或 `202` 提示稍后轮询，防止并发双击触发两次昂贵生成。

### 4. 优雅降级（Graceful Degradation）

当主模型供应商大面积 `503` 或触达速率上限时，按预设阶梯逐级降级，而不是直接给用户抛白屏：

1. **同级备选供应商 / 降级小模型**：通过统一网关自动切换（详见 [L4-06 高可用网关与 FinOps](/learn/l4-mastery/06-reliability-observability-finops)）。
2. **仅检索证据卡片（Retrieval-Only Fallback）**：在 RAG 场景下，即使生成模型全部不可用，Hybrid Retrieval 依然能返回带高亮片段与来源链接的 Top-3 文档卡片，守住核心查资料体验。
3. **转异步队列**：非实时批处理或长文档摘要转入后台队列，返回任务 ID 待恢复后通知。

## 可运行参考：FastAPI 异步 SSE 服务端

下面给出生产骨架级 FastAPI 示例（需 `fastapi` 与 `httpx`，重点关注连接池生命周期、信号量限流、三级超时、退避抖动、断连取消与结构化 SSE 帧）：

```python
import asyncio
import json
import random
import time
import uuid
from contextlib import asynccontextmanager
from typing import AsyncIterator, Dict, Optional

import httpx
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

RETRYABLE_STATUS = {429, 502, 503, 504}
MAX_CONCURRENCY = asyncio.Semaphore(100)
IDEMPOTENCY_STORE: Dict[str, Dict[str, object]] = {}  # Replace with Redis/PostgreSQL in prod


@asynccontextmanager
async def lifespan(app: FastAPI):
    timeout = httpx.Timeout(connect=3.0, read=20.0, write=10.0, pool=5.0)
    limits = httpx.Limits(max_connections=200, max_keepalive_connections=50)
    app.state.http = httpx.AsyncClient(timeout=timeout, limits=limits)
    try:
        yield
    finally:
        await app.state.http.aclose()


app = FastAPI(lifespan=lifespan)


class ChatRequest(BaseModel):
    query: str
    tenant_id: str


def sse_frame(event: str, payload: Dict[str, object], event_id: Optional[int] = None) -> str:
    lines = []
    if event_id is not None:
        lines.append(f"id: {event_id}")
    lines.append(f"event: {event}")
    lines.append(f"data: {json.dumps(payload, ensure_ascii=False)}")
    return "\n".join(lines) + "\n\n"


def compute_backoff_seconds(attempt: int, retry_after: Optional[str] = None) -> float:
    if retry_after and retry_after.isdigit():
        return min(float(retry_after), 30.0)
    cap, base = 16.0, 0.5
    return random.uniform(0.0, min(cap, base * (2**attempt)))


async def open_upstream_with_retry(
    client: httpx.AsyncClient, url: str, body: Dict[str, object], max_retries: int = 2
) -> httpx.Response:
    """Retry only before streaming begins; respect Retry-After + full jitter."""
    last_err: Optional[Exception] = None
    for attempt in range(max_retries + 1):
        try:
            req = client.build_request("POST", url, json=body)
            resp = await client.send(req, stream=True)
            if resp.status_code not in RETRYABLE_STATUS:
                return resp
            retry_after = resp.headers.get("Retry-After")
            await resp.aclose()
            if attempt < max_retries:
                await asyncio.sleep(compute_backoff_seconds(attempt, retry_after))
                continue
            raise HTTPException(status_code=503, detail=f"upstream status {resp.status_code}")
        except (httpx.ConnectTimeout, httpx.ConnectError) as exc:
            last_err = exc
            if attempt < max_retries:
                await asyncio.sleep(compute_backoff_seconds(attempt))
    raise HTTPException(status_code=504, detail=f"upstream unreachable: {last_err}")


@app.post("/v1/chat/stream")
async def chat_stream(
    body: ChatRequest,
    request: Request,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
):
    trace_id = f"tr_{uuid.uuid4().hex[:10]}"
    if idempotency_key:
        scoped_key = f"{body.tenant_id}:{idempotency_key}"
        if scoped_key in IDEMPOTENCY_STORE:
            existing = IDEMPOTENCY_STORE[scoped_key]
            if existing["query"] != body.query:
                raise HTTPException(status_code=409, detail="Idempotency-Key payload mismatch")
        else:
            IDEMPOTENCY_STORE[scoped_key] = {"query": body.query, "trace_id": trace_id}

    deadline = time.monotonic() + 60.0  # Total wall-clock budget

    async def event_generator() -> AsyncIterator[str]:
        seq = 1
        async with MAX_CONCURRENCY:
            yield sse_frame("meta", {"trace_id": trace_id, "schema_version": "1.0"}, seq)
            try:
                # Demo token iterator; replace with open_upstream_with_retry(...) line reader
                for piece in ["订单支持 ", "7 天内", "全额退款", " [refund#c1]。"]:
                    if await request.is_disconnected():
                        return  # Abort early to stop paying upstream output tokens
                    if time.monotonic() > deadline:
                        raise TimeoutError("total request deadline exceeded")
                    await asyncio.sleep(0.05)
                    seq += 1
                    yield sse_frame("delta", {"seq": seq, "text": piece}, seq)
                seq += 1
                yield sse_frame("done", {"seq": seq, "partial": False, "trace_id": trace_id}, seq)
            except TimeoutError:
                seq += 1
                yield sse_frame(
                    "error",
                    {"seq": seq, "code": "DEADLINE_EXCEEDED", "partial": True, "retryable": True, "trace_id": trace_id},
                    seq,
                )
            except Exception as exc:
                seq += 1
                yield sse_frame(
                    "error",
                    {"seq": seq, "code": "STREAM_INTERNAL_ERROR", "message": str(exc), "partial": True, "retryable": False, "trace_id": trace_id},
                    seq,
                )

    headers = {
        "Cache-Control": "no-cache, no-transform",
        "X-Accel-Buffering": "no",
        "X-Trace-Id": trace_id,
    }
    return StreamingResponse(event_generator(), media_type="text/event-stream", headers=headers)
```

## 多语言栈架构对照与业务解耦

同一套异步流式与容错模式在 Java 与 TypeScript 中完全同构：

| 工程能力 | Python（FastAPI） | Java（Spring AI / WebFlux） | TypeScript（Next.js / Edge） |
| :--- | :--- | :--- | :--- |
| 非阻塞流抽象 | `AsyncIterator[str]` + `StreamingResponse` | `Flux<ServerSentEvent<String>>`（或 Servlet `SseEmitter`） | Web Standard `ReadableStream` |
| 断连取消信号 | `await request.is_disconnected()` | Reactor `doOnCancel(...)` 回调 | `request.signal`（`AbortSignal`） |
| 连接池与超时 | `httpx.AsyncClient(timeout, limits)` | Reactor Netty `HttpClient` + `ReadTimeoutHandler` | `undici` Pool + `AbortSignal.timeout(ms)` |

```java
// Spring AI + WebFlux SSE 最小等价模式
@PostMapping(value = "/v1/chat/stream", produces = MediaType.TEXT_EVENT_STREAM_VALUE)
public Flux<ServerSentEvent<String>> stream(@RequestBody ChatReq req) {
    return chatClient.prompt().user(req.query()).stream().content()
        .timeout(Duration.ofSeconds(20)) // 单帧间隔超时
        .map(tok -> ServerSentEvent.builder(tok).event("delta").build())
        .onErrorResume(ex -> Flux.just(
            ServerSentEvent.builder("{\"partial\":true}").event("error").build()
        ))
        .doOnCancel(() -> log.info("client disconnected, cancel upstream"));
}
```

```typescript
// TypeScript Web Standard ReadableStream + AbortSignal 最小等价模式
export async function POST(req: Request): Promise<Response> {
  const encoder = new TextEncoder();
  const stream = new ReadableStream({
    async start(controller) {
      req.signal.addEventListener("abort", () => controller.close());
      controller.enqueue(encoder.encode("event: delta\ndata: {\"text\":\"hello\"}\n\n"));
      controller.enqueue(encoder.encode("event: done\ndata: {\"partial\":false}\n\n"));
      controller.close();
    },
  });
  return new Response(stream, {
    headers: { "Content-Type": "text/event-stream", "Cache-Control": "no-cache", "X-Accel-Buffering": "no" },
  });
}
```

### 业务后端（Java / Go）与 AI 管线（Python）如何解耦

在真实企业架构中，**不要为了接大模型把整个 Java/Go 核心系统重写成 Python**，也不要把认证、计费和数据库事务塞进 Python 实验脚本里：

- **Java / Go 业务控制面**：负责登录鉴权、RBAC 权限计算、多租户配额、幂等校验、订单/工单事务写入、审计日志与对外 API 网关。
- **Python AI 数据与推理面**：负责复杂文档解析（PDF/OCR）、切分与 Embedding 批处理、**Hybrid Retrieval**、离线 **EDD** 评测与复杂模型编排。
- **两条通信通道**：
  - **在线低延迟通道**：Java/Go 通过 HTTP/2 SSE 或 gRPC Server Streaming 调用 Python 服务，显式透传 `trace_id`、`tenant_id`、`acl_roles` 与剩余超时预算。
  - **离线重任务通道**：文档入库索引、批量评测、超长异步报告经消息队列（Kafka / RabbitMQ / Redis Streams）与对象存储异步解耦，任务完成后回调 Webhook 或写入状态表。

## 延伸阅读

- LLM 应用工程全景架构：[LLM 应用开发指南](/engineering/llm-app-dev)
- 生产级流式传输与代理调优：[LLM 流式输出生产实践](/engineering/llm-streaming-production)
- Java / Spring 生态落地细节：[Spring AI 工程实践](/engineering/spring-ai) 与 [Java AI 生产架构设计](/interview/java-ai-production-architecture-system-design)
- 流式会话恢复与断连韧性手册：[LLM 流式会话韧性 Playbook](/interview/llm-streaming-session-resilience-playbook)
- 流量准入、限流与过载保护：[流量准入与过载保护 Playbook](/interview/llm-traffic-admission-overload-control-playbook)
- 网关路由、熔断与 FinOps 账本：[L4-06 高可用网关、观测与 FinOps](/learn/l4-mastery/06-reliability-observability-finops)

## 面试高频追问

1. **追问：SSE 接口已经返回了 HTTP 200，生成到一半上游 503 断开，怎么防止前端把半截输出当成完整答案入库或展示？**
   - **考察点**：流式协议状态机与显式完成语义。
   - **答题要点**：客户端必须默认任何流在收到显式 `event: done`（且 `partial: false`）之前都处于**未完成态**。服务端在捕获上游异常后发送类型化 `event: error`（带 `code`、`partial: true`、`retryable`、`trace_id`）；若连 `error` 帧也因网络闪断丢失，客户端检测到 EOF 时未见过 `done` 帧，同样判定为异常截断并提示重试或续传，严禁触发自动入库。

2. **追问：为什么重试退避必须加 Jitter（抖动）？什么情况下必须禁止自动重试？**
   - **考察点**：分布式系统稳定性常识与副作用安全。
   - **答题要点**：当上游短暂抖动恢复时，无抖动的固定指数退避（1s -> 2s -> 4s）会让成千上万失败请求在同一毫秒同步打回上游，造成二次雪崩（惊群效应）；Full Jitter 把重试均匀打散。遇到 `4xx` 客户端错误（`429` 除外）、上下文超长、流已输出部分内容、剩余总超时预算不足，或无幂等键保护的写操作时，必须禁止自动重试。

3. **追问：用户端发起 SSE 请求后 2 秒关掉浏览器，服务端到底该立刻取消生成，还是继续跑完？**
   - **考察点**：成本止损与用户体验之间的业务权衡。
   - **答题要点**：取决于单次请求成本与客户端重连概率。普通高频短问答优先监听断连立即取消，节省无意义的输出 **Token**；高成本长任务（如深度研究报告、耗时 2 分钟的代码审查）或移动端弱网场景，应把生成任务解耦到后台 Worker + Redis Stream，允许客户端携带 `Last-Event-ID` 断点续传，同时设置最大无人订阅 TTL 兜底回收。

4. **追问：线上 FastAPI 异步服务在并发只有 30 时就出现所有用户 SSE 流一起卡顿 2 秒，CPU 单核打满，可能是什么原因？**
   - **考察点**：异步事件循环阻塞定位。
   - **答题要点**：典型症状是事件循环主线程被同步阻塞操作占满。重点排查：是否在 `async def` 路由中调用了同步 `requests` / 同步 ORM / 同步向量库 SDK，或直接执行了 CPU 密集的 PDF 解析、大文本分块、本地 Tokenizer/BM25 扫描或巨型 JSON 序列化。修复方式是全链路替换为异步 I/O 客户端，并将 CPU 任务卸载到线程池/独立 Worker 进程。

---

**下一章**：[06 L2 关卡验收与知识库复盘](/learn/l2-foundation/06-stage-gate-and-project) — 贯通 Lab 02 与 Lab 03，完成故障排查矩阵、简历表达升级与 L2 通关自测。
