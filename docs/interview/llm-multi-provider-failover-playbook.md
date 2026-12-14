---
title: "LLM 多供应商故障切换手册：能力矩阵、流式中断与幂等一致性"
stageId: l4-mastery
trackRole: playbook
order: 319
difficulty: 进阶
readingTime: 25 分钟
updated: "2026-12"
prerequisites:
  - text: L4-06 可靠性、可观测性与 FinOps
    link: /learn/l4-mastery/06-reliability-observability-finops
  - text: 大模型网关架构
    link: /engineering/llm-gateway
  - text: LLM 流式输出与会话恢复手册
    link: /interview/llm-streaming-session-resilience-playbook
outcomes:
  - 能够将多供应商 Failover 从简单的 URL 列表升级为“硬约束能力过滤 + 实时健康排序”的确定性路由
  - 能够按错误类型（连接/429/5xx/未出字超时/半流中断/400/内容审核拒绝）制定安全重试与切换矩阵
  - 能够解释为何“已吐出部分 SSE Token 后严禁静默拼接备用模型”以及写工具防重放状态机
  - 能够设计按 deployment 粒度的三态熔断器、备用路径独立质量门禁与定期混沌演练 SOP
---

# LLM 多供应商故障切换与结果一致性手册

::: tip 对应主线章节与实验
结合零依赖 Python 代码动手演练 AI 网关熔断器、退避重试与多模型 Fallback，请见 **[L4-06 可靠性、可观测性与 FinOps](/learn/l4-mastery/06-reliability-observability-finops)** 与 **[Lab 05 生产网关与评测闭环](/labs/lab05-production-gateway-eval)**。
:::

> **定位与姊妹页分工**：本手册聚焦 **多供应商高可用 Failover 的路由契约、错误分类、熔断防雪崩、一致性与混沌演练**。AI 网关整体组件见 [大模型网关](/engineering/llm-gateway)；流式断连重连与断点恢复见 [LLM 流式输出与会话恢复手册](/interview/llm-streaming-session-resilience-playbook)；按任务难度做成本能力分层路由见 [Agent 模型路由与能力治理手册](/interview/agent-model-routing-capability-playbook)；计量与防双扣见 [LLM FinOps 控制面](/interview/llm-finops-metering-budget-control-plane)。

## 一、2025-2026 现状校准与 30 秒定调

“主模型超时就自动换备用模型”在 Demo 里只需 5 行 `try/except`，在线上却极易酿成 P1 事故：**数据偷偷跨出合规地域、JSON Schema 严格模式失效、内容审核拒绝被备用厂商绕过、流式答复前半句是 Model A 后半句拼了 Model B、Agent 写工具被重复执行扣款两次、以及重试风暴把备用厂商配额瞬间打爆**。

> **30 秒核心定调**：“我不会把 Fallback 写成静态 Provider 列表。核心原则是 **‘Provider 在线 ≠ 对当前请求合法可用’**。网关先将请求归一化为内部契约，按**数据驻留 -> 必需能力（JSON Schema / Tool / Vision / 窗口）-> 质量/安全门槛 -> 实时健康熔断**做不可协商过滤，再按延迟与成本排序。故障时严格区分错误类型：仅可安全重试且未吐出流式字节的错误才切换；**内容安全拒绝严禁切换绕过**；半流中断绝不静默拼接；写工具靠 `idempotency_key` 与状态机防重。所有备用路径必须独立过离线门禁并定期做混沌注入演练。”

## 二、切换边界：什么请求能切、什么绝不能静默切

| 请求类型 | 是否可自动 Failover | 核心约束 / 处理策略 |
| --- | --- | --- |
| **幂等短文本分类 / 抽取** | **可以** | 输出可 Schema 校验，零外部副作用 |
| **RAG 只读问答（未出字前）** | **可以** | 锁定同一份检索证据片段与引用格式；备模须过 Faithfulness 门禁 |
| **严格 JSON Structured Output** | **仅限兼容候选** | 备模必须支持对应 Schema 特性（如 nested `anyOf`/enum），否则改走修复校验 |
| **流式聊天（已输出 >= 1 token）** | **严禁静默拼接** | 保留已发草稿 + 标记 `provider_interrupted`，由前端显式触发新 `run_id` 重试 |
| **Agent 写工具调用阶段** | **暂停检查状态** | 先查工具幂等态（`tool_started` 未知态禁重放），**只对未提交推理步切模型** |
| **内容审核拒绝（Safety Refusal）** | **绝对禁止切换** | 必须透传拒绝语义，严禁借 Fallback 形成“越狱套利通道” |
| **涉密 / 指定区域驻留租户** | **仅限同区合规池** | 即使全区不可用也应 Fail-Closed 报错，绝不把 CN/EU 数据切去境外端点 |

## 三、路由过滤管线与错误分类重试矩阵

```text
Internal Request Contract (tenant, residency, required_caps, ctx_tokens, risk_tier, idem_key)
   ├─ 1. 硬过滤 (不可协商): 数据驻留 / ZDR 留存协议 -> 必需协议能力 -> 上下文窗口 >= ctx_tokens
   ├─ 2. 质量与安全过滤   : 已通过该 task_class 离线评测门禁 + 安全合规等级
   ├─ 3. 健康度过滤       : 跳过 deployment 级熔断器为 OPEN 的节点（HALF-OPEN 仅放少量探针）
   └─ 4. 软排序与快照     : 综合 TTFT / 成功率 / 单位成本 / 前缀缓存亲和性 -> 固化 route_snapshot
```

### 精确错误分类矩阵

| 上游异常类型 | 退避重试原节点 | 自动切备用节点 | 触发熔断计数 | 额外防雪崩约束 |
| --- | --- | --- | --- | --- |
| **DNS / TLS / TCP 连接失败** | 1 次短退避 | **是** | 是 | 指数退避 + Full Jitter |
| **429 Rate Limit / TPM 耗尽** | 尊重 `Retry-After` / 排队 | **是（限预算内）** | **仅限流计数**（区分单租户 vs 全局） | 控备路并发上限防级联打爆 |
| **上游 500 / 502 / 503 / 529** | 1–2 次有界重试 | **是** | 是 | 受全局 **Retry Budget（如 <= 10% 总流量）** 限制 |
| **首字超时（0 byte 已发）** | 视剩余 E2E 预算 | **是** | 是 | 须向上游发 `Cancel` 防隐性计费 |
| **半流中断（已发部分 delta）** | **否** | **否** | 是 | 结束当前 run，保存已发 chunk 与 usage |
| **400 Bad Request / Schema 不兼容** | **否** | **否（除非明确适配器降级）** | 否 | 请求本身有错，盲切只会连续报错 |
| **Content Policy Refusal** | **否** | **绝对禁止** | 否 | 透传安全拦截状态 + 记录审计 |

## 四、可运行网关路由 + 能力过滤 + 三态熔断器（纯 Python）

```python
from dataclasses import dataclass, field
import time

@dataclass
class RouteCandidate:
    id: str                     # e.g. "azure-eastus:gpt-5-mini@2026-08"
    residency: str              # "cn" | "eu" | "us"
    zero_data_retention: bool
    max_context: int
    capabilities: set[str]      # {"streaming", "json_schema", "tools", "vision"}
    certified_tasks: set[str]   # 仅通过离线门禁的 task_class 才允许接流
    cost_per_1k_usd: float
    p95_ttft_ms: float

@dataclass
class CircuitBreaker:
    fail_threshold: int = 5
    open_cooldown_sec: float = 30.0
    state: str = "closed"       # closed | open | half_open
    consecutive_fails: int = 0
    opened_at: float = 0.0
    probe_in_flight: bool = False

    def allow(self, now: float) -> bool:
        if self.state == "closed":
            return True
        if self.state == "open":
            if now - self.opened_at >= self.open_cooldown_sec:
                self.state = "half_open"
                self.probe_in_flight = True
                return True
            return False
        # half_open: 同一时刻只放 1 个探测请求，防止惊群打垮刚恢复的上游
        return False

    def record(self, ok: bool, now: float) -> None:
        if ok:
            self.state, self.consecutive_fails, self.probe_in_flight = "closed", 0, False
        else:
            self.consecutive_fails += 1
            self.probe_in_flight = False
            if self.state == "half_open" or self.consecutive_fails >= self.fail_threshold:
                self.state, self.opened_at = "open", now

def select_failover_chain(
    pool: list[RouteCandidate],
    breakers: dict[str, CircuitBreaker],
    req: dict,
    now: float,
) -> list[RouteCandidate]:
    """先做不可协商硬过滤，再按健康与成本/延迟排序，生成本次请求的有序 Fallback 链。"""
    eligible = []
    for c in pool:
        if c.residency != req["residency"]:
            continue
        if req.get("require_zdr") and not c.zero_data_retention:
            continue
        if c.max_context < req["context_tokens"]:
            continue
        if not req["required_caps"].issubset(c.capabilities):
            continue
        if req["task_class"] not in c.certified_tasks:
            continue
        if not breakers[c.id].allow(now):
            continue
        eligible.append(c)
    # 综合成本与 TTFT 排序（可扩展加入前缀缓存亲和加权）
    eligible.sort(key=lambda c: (c.cost_per_1k_usd * 100.0 + c.p95_ttft_ms / 1000.0))
    return eligible[:3]  # 限制最多 3 跳，控制尾延迟与重试放大

pool = [
    RouteCandidate("us-primary", "us", True, 200_000, {"streaming", "json_schema", "tools"}, {"rag_qa"}, 0.004, 650),
    RouteCandidate("cn-primary", "cn", True, 128_000, {"streaming", "json_schema", "tools"}, {"rag_qa"}, 0.002, 520),
    RouteCandidate("cn-cheap-unverified", "cn", True, 128_000, {"streaming", "json_schema"}, set(), 0.0005, 300),
    RouteCandidate("cn-backup", "cn", True, 128_000, {"streaming", "json_schema", "tools"}, {"rag_qa"}, 0.003, 700),
]
cbs = {c.id: CircuitBreaker() for c in pool}
cbs["cn-primary"].record(False, 100.0)
cbs["cn-primary"].state, cbs["cn-primary"].opened_at = "open", 100.0
chain = select_failover_chain(
    pool, cbs,
    {"residency": "cn", "require_zdr": True, "context_tokens": 48_000, "required_caps": {"streaming", "json_schema"}, "task_class": "rag_qa"},
    now=110.0,
)
print("Selected safe chain:", [c.id for c in chain])  # 仅选中 cn-backup；跳过境外、未认证与已熔断节点
```

## 五、防级联雪崩：备用路径治理与混沌演练表

1. **熔断粒度按 `provider + region + deployment`**：不要因为某厂商 `Model-X` 在 `us-east` 报 429，就把它在 `eu-west` 或 `Model-Y` 也一起熔断。
2. **备用路径独立健康指标与常态小流量保活**：许多团队配置的 Fallback 半年没触发过，真到主供应商宕机那天切过去才发现 **API Key 过期、配额太小、Prompt 格式报 400**。标准做法是**常驻 1%–2% 灰度/金丝雀流量或每日合成探针**验证备路端到端可用。
3. **全局 Retry Budget（重试预算）与 Hedge 慎用**：当 100% 请求都失败时，“每请求重试 3 次 + 切 2 个备路”会把总流量瞬间放大 **6 倍**，引发全站雪崩。网关必须限制全局重试占比（如 `<= 10%`），超出直接快速失败或降级排队。

| 生产事故现象 | 根因诊断 | 根治措施 |
| --- | --- | --- |
| **主厂商宕机切到备厂商后，5 秒内备厂商也全线 429 崩盘** | 备厂商只买了低配额 TPM，且叠加 3× 重试风暴瞬间打满 | 为备路做容量预留/PTU 弹性 + **切备路时同步削减低优先级/Batch 流量（Load Shedding）** |
| **主备切换后，输入费用突然暴涨 3 倍** | 备路没有预热 **Prompt Cache**，所有长上下文多轮对话全部按未缓存原价重算 Prefill | 避免抖动式频繁切主备（加熔断冷却与迟滞阈值）；平时用稳定亲和路由保缓存 |
| **切到备模型后 JSON 合法率从 99.8% 跌到 82%** | 备模型未支持原生 `strict: true` 约束解码，或 Prompt 未针对备模型重跑回归 | 备模型上线前必须**独立通过 `task_class` 离线门禁**；Trace 单独切片监控备路质量 |
| **主厂商触发超时但实际完成了生成，切备厂商后两边都扣费** | 网关超时设得过短（如 8s，而推理模型思考需 15s）且未发上游取消 | 按任务 P99 + 安全余量设 TTFT/Read 分离超时；超时立即发 `Abort` 并在账本记录每次 `attempt` |

::: details 60 秒系统设计面试收束讲法
“多供应商 Failover 的难点不是配多个 Key，而是**在故障下守住合规、能力、幂等与质量一致性**。我们的网关先定义统一内部请求契约，路由顺序是**先硬过滤再软排序**：按数据驻留、ZDR 协议、窗口长度、JSON/Tool 能力和已通过离线门禁的 `certified_tasks` 筛出合法候选，再剔除 `deployment` 级三态熔断器为 OPEN 的节点，最后按成本和 TTFT 排序并固化快照写进 Trace。重试矩阵严格区分错误：连接/5xx/未出字超时可安全切备路；400 不盲切；**内容安全拒绝严禁切换绕过**；流式已吐字后不静默拼接备模，而是落盘草稿明确结束当前 run；Agent 写工具靠幂等键与状态机保护。同时配全局 Retry Budget 防雪崩、切备路时 Load Shedding 丢弃低优先级流量，并用常态 1% 探针 + 定期混沌演练（注入 429/超时/断流/畸形 JSON）保证备路真能顶上。”
:::

## 六、延伸阅读

- [大模型网关架构](/engineering/llm-gateway) 与 [LLM FinOps 控制面](/interview/llm-finops-metering-budget-control-plane)
- [LLM 流式输出与会话恢复手册](/interview/llm-streaming-session-resilience-playbook)
- [Agent 模型路由与能力治理手册](/interview/agent-model-routing-capability-playbook)
- [LLM 推理容量与弹性伸缩设计](/interview/llm-inference-capacity-autoscaling-playbook)

## 七、高频面试追问

**Q1：如果主供应商的延迟抖动但没报错（TTFT 从 0.8s 涨到 9s，即“灰故障”），怎么触发切换？**
传统熔断器只看 HTTP 5xx 会对“慢死（Gray Failure）”完全失明。应采用**慢请求/SLO 违约感知熔断**：把超过 `TTFT_timeout`（如 4s，且 `0 byte` 返回）计为失败；用滑动时间窗统计 **Error Rate + Slow Rate**，一旦违约率超过阈值（如 25%）即打开熔断；同时在 `HALF-OPEN` 阶段用**单探针**测真实 TTFT 恢复后才渐进放量（如 `5% -> 25% -> 100%`），避免惊群。

**Q2：什么时候可以用“同厂商跨区域（Multi-Region）”切换，什么时候必须“跨厂商（Multi-Vendor）”？**
- **同厂商跨区域（如 Azure OpenAI EastUS -> SwedenCentral / Bedrock 多区）**：**零 Prompt 漂移、100% Schema 与工具协议一致、质量完全相同**，应作为 **第一跳首选 Fallback**（解决绝大多数单区 429 与局部机房故障）。
- **跨厂商（如 OpenAI <-> Anthropic <-> 自建 vLLM Qwen/DeepSeek）**：用于抵御**单厂商全局宕机、账单/封号风险或区域合规断供**，但必须投入独立的 Prompt 适配与离线回归门禁成本。

**Q3：为什么说“对 LLM 盲目做 Hedged Requests（同时发给两个厂商取先返回的）”通常非常危险？**
传统只读 KV 存储（如 DynamoDB）单次查询极便宜，发对冲请求能压 P99 尾延迟；但 LLM 单次调用消耗大量 **GPU 算力与 Token 账单**，全量对冲直接让**成本与 TPM 消耗翻倍**，还可能自己把配额打成 429。仅在**极少数超高价值/严格低延迟只读路径**，采用 **延迟对冲（Backup Request：等主路超过 P95 仍无首字时才发第 2 路，且首字到达立刻 Cancel 另一路）**，并严格限制对冲预算 <= 5%。

**Q4：主模型故障切到备模型期间，如何避免用户在多轮对话里体验割裂？**
在同一次 **Turn（单轮回复）** 内绝不拼接两个模型输出；但在**跨 Turn** 恢复时，务必做三件事：1）剥离上一轮厂商私有的不兼容字段（如加密 thinking 签名块 / 专有 citation 对象），只传标准化 `role + content + tool_result`；2）统一使用该备模型对应的已认证 System Prompt 变体；3）在 `session_affinity` 上适当粘住备模型若干分钟直至主模型彻底稳定，避免每说一句话就在 A/B 两个模型之间反复横跳（也利于备路重建 Prompt Caching）。

**Q5：为什么不能在主模型返回“内容安全策略拒绝（Content Filter）”时自动切去更宽松的备用模型？**
这会造成严重的安全与合规漏洞（**Safety Arbitrage / 最低公分母效应**）：攻击者只需不断发边缘越狱请求，只要主模型拦了、网关就贴心地帮他转发给拦截最松的模型，导致整个系统的实际安全水位跌到**所有候选中最弱的那个**。策略拒绝属于“预期业务终态”而非“基础设施故障”，必须直接返回给调用方并记入安全审计。
