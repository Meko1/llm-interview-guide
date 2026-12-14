---
title: "模型网关与多模型路由：生产架构与治理实战"
stageId: l4-mastery
trackRole: deep-dive
order: 213
difficulty: 进阶
readingTime: 18 分钟
updated: "2026-12"
prerequisites:
  - text: LLM 服务架构与网关基础
    link: /learn/l2-foundation/05-service-architecture
  - text: 可靠性、可观测性与 FinOps
    link: /learn/l4-mastery/06-reliability-observability-finops
outcomes:
  - 掌握 Token 感知双维度限流（RPM/TPM）的预扣与流式校正实现
  - 能够设计 Prefix Cache 亲和路由、多厂商熔断降级与成本归因闭环
  - 完成 LiteLLM / Bifrost / Portkey / Kong AI / Higress / Envoy AI Gateway 生产选型
---

# 模型网关与多模型路由：生产架构与治理实战

> **定位与姊妹页分工**：本页聚焦请求数据面的 **AI Gateway（模型网关）** 架构——统一接入、鉴权、双维度限流、缓存亲和路由、故障切换与计量落账。企业级模型目录、审批与多租户治理见 [MaaS 平台与模型服务治理](/engineering/maas-platform)；全链路观测与评估闭环见 [LLMOps 生产运营](/engineering/llmops)；多厂商容灾演练与预算控制面深挖见 [多厂商 Failover 实战手册](/interview/llm-multi-provider-failover-playbook) 与 [FinOps 计量与预算控制面](/interview/llm-finops-metering-budget-control-plane)。

## 一、问题定义与 2025-2026 现状校准

企业很少维持"一个应用直连一个模型"的拓扑。典型生产环境是几十个业务服务同时调用外部闭源 API、国内公有云模型与内网自部署 vLLM / SGLang 集群。直连模式会立即暴露五类横切失控：上游 API Key 散落与轮换困难、各厂商协议与流式 SSE 语义不一致、单点 429/5xx 直接击穿业务、缺乏统一 PII 脱敏与审计日志、无法按租户与场景归因 Token 账单。

2025-2026 年 AI Gateway 的工程范式发生了四次关键校准：

- **协议层分化与双栈统一**：单纯转发 `/v1/chat/completions` 已不够，网关需同时兼容 OpenAI Responses API、Anthropic Messages、推理模型 `reasoning_tokens` 计量以及 MCP / Tool Calling 结构化透传。
- **从纯 HTTP RPS 转向 Token + 并发双控**：长上下文（128K-1M）与推理模型让单请求算力差异达到 3 个数量级，传统 API 网关的 RPS 限流既防不住 GPU 显存打满，也防不住预算烧穿。
- **Prefix Cache 亲和路由成为默认项**：上游 Prompt Caching 与自建引擎 KV Cache 复用可将输入成本和 TTFT 压低 50%-80%；若网关盲目轮询（Round-Robin）上游实例或 Key，会直接击穿前缀缓存命中率。
- **数据面语言下沉**：高并发场景下，纯 Python 代理在 SSE 长连接与 JSON 解析上的开销显著（P99 附加延迟 15-40 ms），Go / Rust / Envoy C++ 与 WASM 路线（如 Bifrost、Higress、Envoy AI Gateway）成为大规模集群主流。

## 二、核心机制、架构与选型对比

### 2.1 数据面分层架构

```text
业务应用 / Agent (携带 Virtual Key + traceparent)
  └─► AI Gateway Data Plane
        ├─ 1. 鉴权与策略：Virtual Key 解析、租户权限、合规标签、数据出境拦截
        ├─ 2. 输入护栏：PII 脱敏（占位符可逆映射）、Prompt Injection 规则/分类器
        ├─ 3. 双维准入：RPM + TPM 预扣（按 input + 估算 output）与日预算检查
        ├─ 4. 缓存层：Exact Cache (hash) -> Semantic Cache (保守阈值 + 租户隔离)
        ├─ 5. 智能路由器：能力分层 / 成本路由 / Prefix Cache 亲和 / 熔断 Failover
        │      ├─► 外部 API 池（多 Key / 多 Region / PTU + PayGo 溢出）
        │      └─► 自部署 vLLM / SGLang（一致性哈希 / KV-aware endpoint）
        └─ 6. 异步后置：流式 token 实扣校正、OTel GenAI Trace、计费流水、输出审计
```

网关的本质是把"调模型"从应用私事收拢为公共控制面，而把 **Tool Gateway** 的外部写操作权限与模型调用权限解耦（详见 [Tool Gateway 安全设计](/interview/tool-gateway-security-design)）。

### 2.2 传统 HTTP 限流 vs Token 感知限流

| 治理维度 | 传统 HTTP RPS 限流 | AI Gateway 限流（RPM + TPM + 并发） | 生产实现要点 |
| --- | --- | --- | --- |
| 度量单位 | 请求数 / 秒 | 请求数 / 分 + Token 数 / 分 + Active Streams | 推理模型需将 `reasoning_tokens` 计入输出 TPM |
| 扣减时机 | 请求入口一次性扣减 | **入口预扣 + 流式结束校正（Two-Phase）** | 入口按 `prompt_tokens + est_out` 预占，SSE 结束退还差额 |
| 突发放大 | 单请求成本接近 $1\times$ | 单请求成本跨度 $1\times$ 至 $500\times$ | 必须叠加 `max_tokens` 上限与租户级日预算熔断 |
| 超限动作 | 直接返回 429 | 离线排队 / 在线快速失败 / 降级低价通道 | 区分可重试（429/503/超时）与不可重试（400 合规拒答） |

### 2.3 四类路由策略与 Failover 纪律

- **能力路由（难度分层）**：优先用确定性规则（任务标签、输入长度、是否含工具 schema），其次用轻量分类器打分，最后才是 Cascade（小模型先答、低置信度升级大模型，难点在置信度校准与双倍延迟）。
- **Prefix Cache 亲和路由**：提取 `system_prompt + tools + tenant_id` 前缀哈希，配合 **Consistent Hashing with Bounded Loads** 固定发往同一上游 Key / Region / vLLM 实例；当目标节点队列深度超阈值时才溢出到次选节点（详见 [Prompt Prefix Cache 生产手册](/interview/llm-prompt-prefix-cache-production-playbook)）。
- **成本与容量路由**：同档位能力优先打满包年私有集群或 PTU（Provisioned Throughput），高峰溢出到按量 API；离线任务强制改写到 Batch 通道。
- **熔断与多厂商 Failover**：对上游维护滑动窗口（错误率、429 率、TTFT P95），熔断触发半开探测；**跨厂商降级不是只换 URL**，必须绑定对应的 Prompt Contract 适配器，并在 Golden Dataset 上验证 JSON Output Contract 与工具调用兼容度。

### 2.4 主流开源与云原生网关选型对比

以下延迟开销为单跳非缓存转发、千级并发 SSE 场景下的典型工程量级参考（具体受护栏插件与硬件影响）：

| 方案 | 实现语言 / 底座 | 典型附加延迟 P99 (ms) | 支持模型数 | Prefix/语义缓存 | 适合团队与场景 |
| --- | --- | ---: | ---: | --- | --- |
| **LiteLLM Proxy** | Python (FastAPI) | 18-45 | 100+ | Redis / Qdrant | Python 技术栈、快速落地程序化路由与预算回调 |
| **Bifrost** | Go (Maxim 开源) | 1-5 | 30+ | 内置语义缓存 | 高吞吐低开销、需要 Drop-in 替换 Python 网关 |
| **Portkey Gateway** | TypeScript / Edge | 3-10 | 200+ | 精确 + 语义缓存 | 轻量边缘代理、强重试/降级配置与商业控制台 |
| **Higress AI** | Envoy C++ / Go WASM | 2-6 | 30+ | 插件支持 | 已有 K8s/阿里云原生体系、需统一东西/南北网关 |
| **Envoy AI Gateway** | Envoy + Kubernetes GW | 2-5 | 持续扩展 | 结合 EPP/KV 路由 | CNCF 标准化路线、对接自建 vLLM/SGLang 推理池 |
| **Kong AI Gateway** | Nginx/OpenResty + Lua | 3-8 | 20+ | 企业/插件支持 | 已有 Kong 插件生态、强调传统 API 与 AI 统一治理 |
| **OneAPI / NewAPI** | Go | 2-8 | 50+ | 基础/扩展 | 中小团队内部 Key 分发、令牌配额与国内渠道聚合 |

> Java 后端面试切入点：若团队基于 Spring 生态，可用 **Spring Cloud Gateway + Reactive Redis Lua** 自研过滤器链，在 Netty 非阻塞线程中实现 Virtual Key 鉴权、两阶段 TPM 扣减、SSE chunk 边转发边计数与多渠道 Failover，避免阻塞线程池（参考 [Java / Spring AI 生产架构](/interview/java-ai-production-architecture-system-design)）。

## 三、可运行代码与量化算例

### 3.1 两阶段 TPM 限流与 Prefix 亲和熔断路由器（零依赖 Python）

```python
import hashlib, time
from dataclasses import dataclass, field


@dataclass
class Upstream:
    name: str
    tpm_limit: int
    weight: int = 1
    used_tokens: int = 0
    window_start: float = field(default_factory=time.time)
    failures: int = 0
    open_until: float = 0.0

    def _roll_window(self, now: float) -> None:
        if now - self.window_start >= 60.0:
            self.used_tokens = 0
            self.window_start = now

    def is_healthy(self, now: float) -> bool:
        return now >= self.open_until

    def reserve(self, est_tokens: int, now: float) -> bool:
        self._roll_window(now)
        if self.used_tokens + est_tokens > self.tpm_limit:
            return False
        self.used_tokens += est_tokens
        return True

    def reconcile(self, est_tokens: int, actual_tokens: int) -> None:
        # 差额退还或补扣；实际生产需以 Redis Lua 保证原子性并防跨窗口负值
        self.used_tokens = max(0, self.used_tokens + (actual_tokens - est_tokens))

    def record_result(self, ok: bool, now: float, threshold: int = 3, cooldown: float = 30.0) -> None:
        if ok:
            self.failures = 0
        else:
            self.failures += 1
            if self.failures >= threshold:
                self.open_until = now + cooldown


class AIGatewayRouter:
    def __init__(self, upstreams: list[Upstream]) -> None:
        self.upstreams = upstreams

    def _rank_by_prefix(self, prefix_key: str) -> list[Upstream]:
        # Rendezvous (HRW) Hashing：相同 system prompt 前缀稳定命中同一上游以复用 KV Cache
        def score(u: Upstream) -> int:
            digest = hashlib.blake2b(f"{prefix_key}:{u.name}".encode(), digest_size=8).digest()
            return int.from_bytes(digest, "big") * u.weight
        return sorted(self.upstreams, key=score, reverse=True)

    def acquire(self, prefix_key: str, prompt_tokens: int, max_tokens: int, p75_out: int) -> tuple[Upstream, int]:
        now = time.time()
        est_out = min(max_tokens, p75_out)  # 用历史 P75 输出替代满额 max_tokens，降低虚占
        est_total = prompt_tokens + est_out
        for u in self._rank_by_prefix(prefix_key):
            if u.is_healthy(now) and u.reserve(est_total, now):
                return u, est_total
        raise RuntimeError("429: all upstreams rate-limited or circuit-open")


if __name__ == "__main__":
    pool = [Upstream("vllm-node-a", 120_000), Upstream("vllm-node-b", 120_000), Upstream("cloud-fallback", 500_000)]
    gw = AIGatewayRouter(pool)
    node, reserved = gw.acquire("tenant42:sys_v3", prompt_tokens=6000, max_tokens=4096, p75_out=600)
    node.reconcile(reserved, actual_tokens=6280)  # SSE [DONE] 后按 usage 校正
    node.record_result(True, time.time())
    print(f"routed={node.name} reserved={reserved} final_used={node.used_tokens}")
```

### 3.2 声明式路由与降级策略配置样例（YAML）

```yaml
# gateway-routes.yaml（适用于 Envoy AI / Higress / LiteLLM 类网关策略抽象）
virtual_key_policy:
  tenant_id: "fin-support-prod"
  compliance_tier: "L3-PII"
  rate_limit: { rpm: 3000, tpm: 4000000, max_concurrent_streams: 250 }
  daily_budget_usd: 1200.0
  pii_redaction: { mode: "reversible_placeholder", entities: ["PHONE", "ID_CARD", "BANK_ACCT"] }
routes:
  - name: "support-primary"
    match: { task_tier: "complex" }
    cache: { exact: true, semantic: false, prefix_affinity: "hrw_bounded_load" }
    upstreams:
      - { provider: "vllm-internal", model: "qwen3-72b-fp8", weight: 80, timeout_ms: 8000 }
      - { provider: "cloud-ptu-cn", model: "deepseek-v3", weight: 20, timeout_ms: 10000 }
    fallback_chain:
      - { provider: "cloud-paygo-cn", model: "qwen-max", prompt_adapter: "qwen_strict_json_v2" }
    retry_policy: { retry_on: [429, 502, 503], max_attempts: 2, retry_budget_pct: 10 }
```

### 3.3 缓存与亲和路由降本量化账本

假设某客服与知识助手应用日均 100 万次调用，平均输入 `4,000` tokens（其中稳定系统提示 + 工具定义占 `3,000` tokens），平均输出 `400` tokens。基线模型按输入 `USD 2.50` / 1M tokens、Cached Input `USD 0.25` / 1M tokens（90% 折扣）、输出 `USD 10.00` / 1M tokens 计价；轻量小模型按输入 `USD 0.40` / 1M（同样享 80% 前缀缓存 90% 折扣，即 `USD 0.04` / 1M）、输出 `USD 1.60` / 1M 计价：

| 优化阶段 | 策略配置 | 日输入费用 (USD) | 日输出费用 (USD) | 日总费用 (USD) | 相对基线降幅 |
| --- | --- | ---: | ---: | ---: | ---: |
| 0. 直连基线 | 全走主模型，无缓存 | 10,000 | 4,000 | 14,000 | 0.0% |
| 1. Prefix 亲和 | 稳定前缀命中率 80%（`2,400` tok 享折扣） | 4,600 | 4,000 | 8,600 | -38.6% |
| 2. + 精确/语义缓存 | 15% 高频 FAQ 直接命中网关缓存 | 3,910 | 3,400 | 7,310 | -47.8% |
| 3. + 难度分层路由 | 剩余流量中 45% 简单意图切轻量模型 | 2,432 | 2,115 | 4,547 | -67.5% |

> 口径说明：上述为纯 Token 账单测算，未计入网关 Redis/向量检索基础设施（约 `USD 50-150` / 日）与语义缓存误命中带来的业务复核成本。

### 3.4 系统设计面试答题骨架（设计统一模型网关）

面对"设计公司内部统一模型网关，支持多业务接入外部 API 与自部署 vLLM"时，按 6 步推进：1) **澄清规模与约束**（应用数、峰值 RPM/TPM、流式比例、数据出境与审计）；2) **南北向契约**（对上 OpenAI 兼容 + Virtual Key，对下 Adapter 统一消息/SSE/错误码）；3) **准入与安全**（两阶段 RPM/TPM、日预算熔断、可逆 PII 脱敏）；4) **路由与缓存**（Exact/Semantic Cache、HRW 前缀亲和、能力分层与合规硬过滤）；5) **容灾与重试**（熔断器、Retry Budget、带 Prompt 适配器的 Failover 链）；6) **演进路径**（先 Key 托管与计量 -> 再路由降级 -> 最后缓存与评测门禁）。

## 四、生产踩坑与线上排障清单

| 线上现象 | 典型根因 | 核心观测指标 | 最小止血修复 |
| --- | --- | --- | --- |
| 上游未满额但网关频繁 429 | 按 `max_tokens=16384` 满额预扣，导致 TPM 账本虚占 80%+ | `gw_tpm_reserved_vs_actual_ratio` | 改为 `min(max_tokens, model_p75_output)` 预扣，并设置 120 s 租约防 SSE 断连泄漏 |
| 切入网关后 Prompt Cache 命中率骤降 | 上游多 Key 轮询或网关注入了动态时间戳/TraceID 到 system prompt | `upstream_cached_prompt_tokens_ratio` | 将动态字段移至 user message 末尾，启用 HRW 前缀哈希亲和路由 |
| 语义缓存串租户或答非所问 | 缓存键未包含 `tenant_id / role / prompt_version`，相似度阈值过松（如 0.85） | `semantic_cache_false_hit_rate` | 缓存键强制绑定租户与权限 ACL hash，阈值收紧至 0.96+ 并仅对无状态 FAQ 启用 |
| 主模型抖动引发雪崩重试 | SDK 与网关双层重试（$3 \times 3 = 9$ 倍流量）且未设 Retry Budget | `upstream_retry_amplification_ratio` | 禁用业务 SDK 重试由网关统一托管；开启指数退避 + Jitter 与 10% 重试预算上限 |
| 降级到备用模型后 JSON 解析大面积报错 | 备用模型不支持 strict `json_schema` 或指令遵循风格差异 | `fallback_schema_violation_rate` | 按模型能力标签过滤候选池，降级链路必须携带专属 Prompt 模板与后置校验 |
| 流式响应中断后计费漏记 | 客户端提前 disconnect，上游未返回末尾 `usage` 字段 | `missing_usage_stream_ratio` | 开启 `stream_options.include_usage=true`；断连时由网关按已转发 chunk 做本地 tokenizer 兜底估算 |

::: details 进阶深挖：跨实例分布式 TPM 记账与 PII 可逆脱敏细节
**1. 分布式 TPM 限流的精度与延迟权衡**：高频调用下若每次请求都同步写中心 Redis，单热点 Key 容易成为瓶颈。生产通常采用**本地令牌桶批量租借（Local Lease）**：每个网关 Pod 一次从 Redis 申请 1-2 秒的 token 额度（例如 20k tokens），本地内存无锁扣减；当剩余不足 20% 时异步续租，接近租户日预算 95% 时自动退化为强一致 Redis Lua 同步扣减。这样在稳态下把 90%+ 的 Redis RTT 抹平，同时将超卖误差控制在 1%-2% 以内。

**2. 可逆 PII 脱敏的流式状态机坑**：若在请求侧将手机号 `13800138000` 替换为 `[PHONE_1]`，响应侧需在 SSE 吐出给业务前还原。注意 LLM 的单个 token chunk 可能把占位符截断为 `[PH`、`ONE`、`_1]`。网关必须在响应过滤器中维护一个**滑动缓冲窗口**（遇到 `[` 暂存最多 16 字节，匹配完整占位符后替换，未匹配或超时立即 flush），并在请求结束后立即销毁内存中绑定 `request_id` 的映射表，禁止落盘原始 PII。
:::

## 五、延伸阅读与关联实验

- [MaaS 平台与模型服务治理](/engineering/maas-platform)：从请求数据面上升到模型目录、PTU/Serverless 治理与上线门禁。
- [LLMOps 生产运营](/engineering/llmops)：网关 Trace 接入 OpenTelemetry GenAI 与质量回归闭环。
- [多厂商 Failover 实战手册](/interview/llm-multi-provider-failover-playbook)：熔断参数、故障演练与跨厂商能力对齐。
- [FinOps 计量与预算控制面](/interview/llm-finops-metering-budget-control-plane)：双账本对账、配额隔离与成本归因架构。
- [Prompt Prefix Cache 生产手册](/interview/llm-prompt-prefix-cache-production-playbook) 与 [语义缓存正确性手册](/interview/llm-cache-correctness-semantic-cache-playbook)。
- [Lab 05：生产网关与评估实验](/labs/lab05-production-gateway-eval)：动手搭建带限流、降级与评测门的网关服务。

## 六、高频面试追问

**Q1：为什么要引入 AI Gateway，业务直连厂商 SDK 不行吗？**
多应用对多模型下，Key 托管与轮换、协议转换、双维限流、Failover、PII 脱敏、成本拆账都是横切关注点。如果留在业务 SDK 中，任何一次上游 429 切换或 Key 泄漏都需要全公司几十个服务同时改代码发版。网关把"调模型"变成可治理的公共基础设施，同时保持业务与模型解耦。

**Q2：LLM 限流和传统微服务 API 限流最核心的差异是什么？**
传统限流以 RPS 为核心，假设单请求开销近似均匀；LLM 必须做 **RPM + TPM + 并发流** 联合控制，因为一个 100K 输入的推理请求可能消耗普通问答 300 倍以上的 GPU 显存与费用。且输出 Token 长度在请求进入前未知，必须采用"入口按 `prompt + P75_output` 预扣，SSE 结束后按真实 `usage` 校正，异常断连按租约过期回收"的两阶段记账。

**Q3：如果上游开启了 Prompt Caching，网关的负载均衡策略要怎么改？**
不能用普通 Round-Robin 或 Random，否则相同系统提示的请求被打散到多个上游实例或 Key，Prefix Cache 命中率会趋近于零。应基于 `tenant_id + system_prompt + tool_schema` 的前缀哈希做一致性哈希（HRW）亲和路由，并叠加 **Bounded Load**（单节点排队超阈值时自动溢出），同时严禁在前缀中拼入 `request_id` 或秒级时间戳。

**Q4：主模型 429 触发降级到备用厂商，如何避免"服务没挂但效果崩了"？**
降级不能只换 URL。首先在模型目录维护能力矩阵（是否支持 `tool_choice`、strict JSON、多模态、上下文长度、合规区域），只允许向满足契约的候选模型降级；其次为备用模型维护独立的 Prompt 模板；第三将主备切换路径纳入 Golden Dataset 回归集；最后监控 `fallback_hit_rate` 与降级流量的 Schema 违规率，高频降级说明主通道容量规划不足而非容灾成功。

**Q5：网关层的语义缓存为什么在生产中很容易出事故？**
两大高危点：一是**权限与上下文泄漏**（不同租户、不同用户角色或不同 RAG 知识库版本问了同一句话，却返回了别人的缓存答案）；二是**语义边界误判**（如"如何开通发票"与"如何作废发票"在向量空间距离极近）。生产原则是：缓存键必须带 `tenant_id + acl_hash + model + prompt_version`，阈值保守（通常 `>= 0.96`），严禁缓存含工具副作用、时效性或个性化记忆的请求。

**Q6：LiteLLM、Bifrost 和 Higress / Envoy AI Gateway 怎么选？**
团队以 Python 为主、日调用量中等（万到百万级）、强调快速接入上百个模型和自定义回调，优先 LiteLLM；并发高且观测到 Python 代理成为 P99 延迟或 CPU 瓶颈，选 Go 实现的 Bifrost 或 OneAPI/NewAPI（偏 Key 与计费）；企业已有 Kubernetes / Envoy 云原生基础设施且需要统一南北向安全策略与自建 vLLM KV-aware 路由，选 Higress AI 或 Envoy AI Gateway。

**Q7：如果让你在系统设计面里用 60 秒设计公司统一模型网关，怎么收束？**
按"数据面 + 控制面 + 演进顺序"讲：对上暴露统一 OpenAI 兼容接口并签发 Virtual Key，对下用 Adapter 屏蔽厂商协议与 SSE 差异；数据面串联鉴权、PII 可逆脱敏、两阶段 RPM/TPM 限流、精确/语义缓存、Prefix 亲和与熔断 Failover；异步旁路写 OTel Trace 与计费流水（严禁阻塞主链路）。演进上先落 Key 托管与计量，再上路由降级，最后接缓存与自动化评测门禁。
