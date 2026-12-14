---
title: "Deep Research 生产化：异步作业、预算控制与引用核验"
stageId: l3-advanced
trackRole: deep-dive
order: 203
difficulty: 进阶
readingTime: 17 分钟
updated: "2026-12"
prerequisites:
  - text: 服务架构、流式输出与网关设计
    link: /learn/l2-foundation/05-service-architecture
  - text: Workflow 与 Agent 的架构边界
    link: /learn/l3-advanced/02-workflows-vs-agents
  - text: 可靠性、可观测性与 FinOps
    link: /learn/l4-mastery/06-reliability-observability-finops
outcomes:
  - 设计带持久化 Checkpoint 与取消传播的可恢复 Deep Research 异步状态机
  - 构建分级抓取链路、规范化 URL 去重、Politeness 限流与 SSRF/间接注入防线
  - 落地多维预算预留器、SSE 断点续传协议以及基于 Claim Ledger 的引用蕴含核验
---

# Deep Research 生产化：异步作业、预算控制与引用核验

> **定位与姊妹页分工**：本页聚焦 Deep Research 的**生产部署与运行控制面**（持久化异步作业、抓取可靠性与礼貌度、时间/Token/API 预算上限、增量 SSE 进度流、Claim Ledger 引用核验与去重）。核心概念、检索规划范式与提示策略见 [Deep Research 原理](/agent/deep-research)；浏览器交互控制见 [Computer Use / 浏览器 Agent 生产系统设计](/interview/computer-use-browser-agent-system-design)；多 Agent 委派协作见 [多 Agent 委派与交接](/interview/multi-agent-delegation-handoff-playbook)。

## 一、问题定义与 2025-2026 现状校准

Deep Research 的生产难点不在于让 Agent“多搜几次”，而在于它把**长耗时异步作业（3-45 分钟）**、**开放不可信公网输入**、**高方差外部抓取成本**和**强审计引用要求**叠加在同一条链路里。若按普通同步聊天接口实现，上线后会迅速遭遇 HTTP 超时断连、Worker 重启白烧钱、反爬封禁、“带链接的幻觉”以及网页间接 Prompt 注入。

2025-2026 年企业级 Deep Research 系统的工程校准集中在四点：

1. **交付物结构化**：最终报告只是视图之一，后台必须产出完整可审计的 `research_run` 交付包（规格与新鲜度策略、子问题计划、来源注册表与快照哈希、Claim Ledger、报告正文与未解决项）。
2. **作业持久化（Durable Execution）**：用 Temporal 或数据库 Checkpoint 状态机托管每个阶段；Worker 崩溃或模型限流时从最近一致快照恢复，绝不重复抓取或重复计费。
3. **抽取与综合硬解耦**：强制分离 `acquirer`（抓取）、`extractor`（抽取片段）、`synthesizer`（基于账本写报告）与 `verifier`（核验蕴含与冲突），消除单步自由生成的自证循环。
4. **预算预留与诚实退化**：提前为核验与成稿预留最小预算；资源耗尽或遇到付费墙时显式返回 `budget_exhausted` / `blocked_by_access`，绝不用模型脑补伪装“完整结论”。

## 二、核心机制、架构与选型对比

### 2.1 可恢复研究状态机与交付包结构

```text
created -> planning -> acquiring -> extracting -> synthesizing
  -> verifying -> reporting -> completed
                 \-> blocked_by_access / budget_exhausted / cancelled / failed
```

每个阶段切换写入不可变 Checkpoint，包含 `plan_version`、已完成子问题 ID、来源注册表指针、已消耗预算与未决项。任务取消必须通过 `CancellationToken` / `run_id` 向下游传播到搜索 API、HTTP 抓取器、无头浏览器会话与在途模型流；已合法获取的来源快照可按数据保留策略缓存复用。

### 2.2 分级抓取链路与可靠性对比

生产抓取不应默认对所有 URL 启动无头浏览器，而应按内容形态与失败码逐级升级，并严格遵守单域名 Politeness 限流与 `robots.txt` / 条款合规：

| 抓取层级 | 实现方式 | 典型延迟 P95 | 单页成本 (USD) | 成功率 (公开页) | 适用范围与降级条件 |
| --- | --- | ---: | ---: | ---: | --- |
| L0 搜索摘要 | Search API 返回片段 | 0.4-1.2 s | 0.002-0.005 | 98% | 仅用于初筛与排序，禁止当成关键事实原文 |
| L1 轻量 HTTP | `httpx` + `ETag` + 正文提取 | 0.8-2.5 s | 0.0002-0.001 | 72% | 静态文档、博客、公告；遇 JS 渲染或空正文升级 |
| L2 托管渲染 | Headless Browser + 资源屏蔽 | 4.0-12.0 s | 0.004-0.015 | 89% | SPA / 动态表格；屏蔽图片字体，设严格超时 |
| L3 富文档解析 | PDF / Office 版面抽取 | 2.0-10.0 s | 0.003-0.025 | 85% | 财报、白皮书、论文；保留页码与表格行 locator |

**抓取安全底线**：所有 URL 跳转后均须重新解析 DNS，阻断私网/回环/云元数据网段（如 `169.254.169.254`）以防 **SSRF**；限制单次下载字节与重定向跳数；对网页正文打上 `trust_level=untrusted`，与系统指令、计划和工具白名单严格隔离，防止网页文本篡改研究计划或触发越权调用。

### 2.3 来源注册表、去重与 Claim Ledger

每个来源进入 Source Registry 时需规范化 URL（去 `utm_*` 跟踪参数、统一大小写与协议、去 `#fragment`），再结合内容 `sha256`（精确去重）与 SimHash/MinHash（转载/镜像近似去重）避免多份同源稿件被误判为“多个独立来源交叉印证”。

| 字段组 | 关键字段 | 核心用途 |
| --- | --- | --- |
| 身份与去重 | `source_id`、`canonical_url`、`content_hash`、`simhash` | 跨子问题去重、复现与镜像识别 |
| 权威与时效 | `source_tier`（一手官方 > 论文/权威媒体 > 二手 > 社区）、`published_at`、`fetched_at` | 冲突仲裁与新鲜度门禁 |
| 合规与状态 | `fetch_tier`、`http_status`、`license_tag`、`access_status` | 审计、`blocked_by_access` 显式标记 |
| 证据定位 | `locator`（段落锚点 / 表格行 / PDF 页码）、`quote_hash` | 支撑 Claim，避免只丢裸 URL |

先构建 **Claim Ledger** 再生成正文（而不是写完报告再补参考链接）：

```json
{
  "claim_id": "c_17",
  "statement": "供应商 A 企业版默认提供 0 天数据留存选项",
  "evidence": [
    {"source_id": "s_4", "locator": "section:Data Retention#p2", "quote_hash": "9f31a8c2"}
  ],
  "status": "supported",
  "conflict_with": [],
  "freshness": "2026-07-20",
  "confidence": "high"
}
```

### 2.4 增量 SSE 进度流与质量 SLO

因为任务耗时以分钟计，前端不能干等最终结果。生产服务应使用带 `id`（单调递增序号）的 **SSE（Server-Sent Events）** 推送阶段事件：`plan_ready` -> `source_fetched` -> `claim_verified` -> `budget_warning` -> `report_delta` -> `done`。客户端断线后携带 `Last-Event-ID` 重连，服务端直接从 Redis Stream / 事件表补发缺失帧，保证零丢失。

| 运营 / 质量指标 | 定义 | 生产建议 SLO |
| --- | --- | ---: |
| Claim Citation Coverage | 关键事实结论绑定可定位证据的比例 | `>= 95%` |
| Citation Entailment Rate | 抽样/NLI 核验证据确实蕴含结论的比例 | `>= 92%` |
| Source Duplicate Rate | 最终进入综合阶段的重复/镜像来源占比 | `<= 5%` |
| TTFA（首个有用产物时间） | 从提交到推送 `plan_ready` 与首批来源的 P95 | `<= 15 s` |
| Budget Overrun Rate | 实际花费超过任务硬预算上限的比例 | `<= 0.5%` |
| Checkpoint Resume Success | Worker 中断后成功续跑且不重复抓取的比例 | `>= 99%` |

## 三、可运行代码 / 配置样例或量化算例

以下零依赖 Python 样例实现 **Canonical URL 去重器**、**单域名礼貌限流器**、**带核验预留的预算控制器** 以及 **增量 SSE 事件帧格式化器**。

```python
import json
import time
from dataclasses import dataclass, field
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

TRACKING_PARAMS = {"utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "ref", "fbclid", "gclid"}


def canonicalize_url(raw_url: str) -> str:
    """规范化 URL：统一小写 host、移除追踪参数与 fragment、排序查询键。"""
    parsed = urlparse(raw_url.strip())
    scheme = parsed.scheme.lower() or "https"
    netloc = parsed.netloc.lower()
    if (scheme == "https" and netloc.endswith(":443")) or (scheme == "http" and netloc.endswith(":80")):
        netloc = netloc.rsplit(":", 1)[0]
    filtered_q = sorted((k, v) for k, v in parse_qsl(parsed.query) if k.lower() not in TRACKING_PARAMS)
    path = parsed.path.rstrip("/") or "/"
    return urlunparse((scheme, netloc, path, "", urlencode(filtered_q), ""))


@dataclass
class ResearchBudgetGovernor:
    total_usd: float
    verify_reserve_usd: float      # 强制预留给核验与成稿的最低预算
    max_fetches: int
    min_host_interval_s: float = 1.0
    spent_usd: float = 0.0
    fetch_count: int = 0
    seen_urls: set[str] = field(default_factory=set)
    host_last_ts: dict[str, float] = field(default_factory=dict)
    event_seq: int = 0

    def emit_sse(self, event: str, payload: dict) -> str:
        self.event_seq += 1
        data = json.dumps(payload, ensure_ascii=False)
        return f"id: {self.event_seq}\nevent: {event}\ndata: {data}\n\n"

    def can_explore(self, est_cost_usd: float) -> tuple[bool, str]:
        remaining_after = self.total_usd - (self.spent_usd + est_cost_usd)
        if self.fetch_count >= self.max_fetches:
            return False, "MAX_FETCHES_REACHED"
        if remaining_after < self.verify_reserve_usd:
            return False, "RESERVE_FOR_VERIFICATION"
        return True, "OK"

    def admit_url(self, raw_url: str, est_cost_usd: float, now: float | None = None) -> tuple[bool, str, str]:
        now = time.monotonic() if now is None else now
        canon = canonicalize_url(raw_url)
        if canon in self.seen_urls:
            return False, "DUPLICATE_URL", canon
        ok, reason = self.can_explore(est_cost_usd)
        if not ok:
            return False, reason, canon
        host = urlparse(canon).netloc
        last = self.host_last_ts.get(host, -1e9)
        if now - last < self.min_host_interval_s:
            return False, f"POLITENESS_BACKOFF({host})", canon
        self.seen_urls.add(canon)
        self.host_last_ts[host] = now
        self.fetch_count += 1
        self.spent_usd += est_cost_usd
        return True, "ADMITTED", canon


if __name__ == "__main__":
    gov = ResearchBudgetGovernor(total_usd=1.00, verify_reserve_usd=0.35, max_fetches=5, min_host_interval_s=2.0)
    candidates = [
        ("https://Example.com/docs/pricing/?utm_source=x&tier=ent#top", 0.25, 10.0),
        ("https://example.com:443/docs/pricing?tier=ent", 0.25, 13.0),           # 规范化后重复
        ("https://example.com/docs/security", 0.25, 11.0),                        # 命中单域礼貌限流
        ("https://vendor-b.io/whitepaper.pdf", 0.30, 11.5),                       # 允许
        ("https://vendor-c.io/blog/2026", 0.20, 12.0),                            # 触碰核验预留线
    ]
    for url, cost, ts in candidates:
        ok, reason, canon = gov.admit_url(url, cost, now=ts)
        print(f"admit={str(ok):<5} | {reason:<30} | spent=USD {gov.spent_usd:.2f} | {canon}")
    print("\n示例 SSE 帧:")
    print(gov.emit_sse("budget_warning", {"phase": "acquiring", "action": "switch_to_verifying", "spent_usd": round(gov.spent_usd, 2)}))
```

### 3.2 单次深度研究成本量化账本（预算上限 `USD 1.50`）

| 阶段 | 资源消耗估算 | 占比 | 费用 (USD) | 硬停止策略 |
| --- | --- | ---: | ---: | --- |
| 规划与拆解 | 1 次强模型调用（12k in / 2k out） | 4.4% | 0.066 | 子问题数上限 `<= 8`，最大深度 `<= 2` |
| 搜索与抓取 | 18 次搜索 + 24 页 L1 + 6 页 L2 | 12.7% | 0.190 | 单域间隔 `>= 1.5 s`，单页超时 `12 s` |
| 结构化抽取 | 30 页正文走轻量模型批抽取 | 28.0% | 0.420 | 仅保留带 locator 的证据片段 |
| 核验与反证（预留区） | 25 条关键 Claim 蕴含校验 + 冲突检查 | 26.7% | 0.400 | **禁止被探索阶段挪用** |
| 综合与流式成稿 | 基于 Claim Ledger 写报告（含 `Prefix Cache`） | 22.9% | 0.344 | 仅允许引用 `supported` / `conflicted` 项 |
| 缓冲余量 | 失败重试与退避余量 | 5.3% | 0.080 | 超限即输出部分报告与未解决清单 |

## 四、生产踩坑与线上排障清单

| 线上现象 | 常见根因 | 关键观测指标 | 最小可行修复 |
| --- | --- | --- | --- |
| 任务跑满 20 分钟仍在疯狂发新搜索 | 缺少边际收益停止条件与深度上限，子问题无限分裂 | `subquestions_generated`、`new_unique_claims_per_fetch` | 设 `max_depth=2`、最大抓取页数与连续 3 页无新增有效 Claim 即停 |
| 报告文末挂满真实 URL 但结论全是编造 | 先自由生成长文再检索补链接，缺少 Claim 级蕴含核验 | `citation_entailment_rate` | 改为先产出 Claim Ledger，成稿仅允许引用已验证 `claim_id`，上线 NLI/裁判核验 |
| 用户刷新页面后 15 分钟研究结果丢失 | 绑定单次 HTTP 长连接且无事件持久化 | `sse_disconnect_abort_rate` | 异步 `POST /runs` 返回 `run_id`，SSE 携带递增 `id` 并支持 `Last-Event-ID` 续传 |
| 多个并发任务被目标站点集体 `429/403` | 仅按单任务限流，未做全局/单域名令牌桶与 `ETag` 缓存 | `host_429_rate`、`conditional_get_hit_rate` | 改为分布式按 host 限流，遵守 `Retry-After`，对公共热页做带 TTL 校验的快照缓存 |
| 抓取器访问到内网元数据或内部管理页 | 未拦截 302 重定向目标 IP，存在 SSRF 漏洞 | `egress_blocked_private_ip` | 在网络代理层拦截私网/回环/链路本地 CIDR，每次重定向重做 DNS 校验 |
| 网页隐藏文本诱使 Agent 修改结论或外发数据 | 网页正文直接拼接进 system/developer 角色且未做控制流隔离 | `prompt_injection_detector_hits` | 强制数据与指令角色分离，禁止网页内容修改计划、预算或工具白名单 |
| 多家媒体转载同一通稿被当成“独立佐证” | 仅按精确 URL 去重，未识别内容相似度与原始信源 | `source_simhash_cluster_ratio` | 引入 SimHash 聚类与一手信源溯源，同簇转载只计 1 票独立证据 |

::: details 进阶深挖：系统设计 8 步答题骨架与 60 秒收束模板

**典型题目**：“设计一个面向投研 / 法务 / 商业分析的企业级 Deep Research 助手。”

1. **澄清边界**：领域合规要求、允许抓取的来源范围、事实新鲜度 SLA、引用粒度、单次预算与数据外发驻留策略。
2. **异步作业建模**：创建可恢复的 `research_run`，定义状态机、阶段 Checkpoint、取消传播与 `Last-Event-ID` SSE 流。
3. **可停止规划**：拆解带验收条件的子问题，区分“需查证事实 / 可推断分析 / 待澄清范围”，设深度与边际收益停止规则。
4. **来源注册表与分级抓取**：L0->L3 分级抓取，遵守 `robots.txt` 与单域限流，以规范化 URL + `sha256` + SimHash 去重。
5. **安全边界**：SSRF 出口校验；网页一律标记不可信数据，隔离控制流，浏览器动作加白名单与下载隔离。
6. **Claim Ledger 与角色分离**：分离 `acquirer / extractor / synthesizer / verifier`，每条关键结论绑定可定位片段，显式保留冲突与不确定性。
7. **预算治理**：预留 `minimum_verify_budget`，耗尽或遇付费墙时停止探索、优先核验高风险 Claim 并返回范围声明。
8. **持续评测**：围绕引用覆盖率、蕴含正确性、时效合规、来源多样性、注入抵抗力与单次成本搭建 Golden Dataset。

**60 秒收束模板**：
> 我会把 Deep Research 设计成证据驱动的持久化异步工作流，而不是同步循环搜索的 Agent。请求提交后立即返回 `run_id`，通过带 `Last-Event-ID` 的 SSE 流式推送计划、来源与验证进度；后台按阶段落盘 Checkpoint 以便故障续跑与取消传播。抓取链路从轻量 HTTP 按需升级到无头浏览器，并用规范化 URL 与 SimHash 去重、用代理白名单防 SSRF、用角色隔离防网页注入。核心质量靠分离抽取、综合与核验：先建立绑定段落/页码 locator 的 Claim Ledger，再基于账本成稿，冲突与缺证显式暴露。预算上强制预留核验与成稿配额，不足时诚实停下并说明未解决范围。

:::

## 五、延伸阅读与关联实验

- [Deep Research 原理与规划范式](/agent/deep-research)：了解研究 Agent 的概念演进与规划模式。
- [Computer Use / 浏览器 Agent 生产系统设计](/interview/computer-use-browser-agent-system-design)：深入 L2 渲染层与浏览器动作安全控制。
- [多 Agent 委派与交接](/interview/multi-agent-delegation-handoff-playbook)：拆解多研究子 Agent 并行探索与汇总契约。
- [数据治理与外发审计](/interview/data-governance-egress-audit-qna)：处理私有查询与内部文档接入时的模型外发合规。
- [可靠性、可观测性与 FinOps](/learn/l4-mastery/06-reliability-observability-finops)：完善长任务预算控制、指标告警与成本归因。
- [安全治理与 OWASP 防护](/learn/l4-mastery/03-security-owasp-governance)：系统排查间接 Prompt 注入与 SSRF 风险。

## 六、高频面试追问

**Q1：Deep Research 和传统企业 RAG 的根本工程差别是什么？**
传统 RAG 面向预先治理、相对稳定且可信的内部语料，查询通常在秒级同步完成；Deep Research 面对开放、动态且不可信的公网来源，耗时以分钟计，必须额外解决多步子问题规划、分级抓取与反爬限流、来源权威性与新鲜度仲裁、网页间接注入防护、异步断点续跑以及预算熔断。

**Q2：如何证明输出的报告不是“挂着真实链接的幻觉”？**
杜绝“先写报告再补链接”。必须先由 `extractor` 从原文抽取带精确 locator（段落锚点、表格行、PDF 页码）和 `quote_hash` 的证据片段，写入 Claim Ledger；`synthesizer` 只能引用账本中的 `claim_id`；`verifier` 独立执行蕴含校验（Entailment），检查引用原文是否真正支持结论的数值、主语、时间与限定条件，不通过的 Claim 必须降级标注或剔除。

**Q3：遇到多个权威来源互相冲突时，系统应该怎么处理？**
绝不能用“少数服从多数”或取平均值掩盖差异。正确做法是在 Claim Ledger 中显式记录 `status=conflicted`，按来源优先级（一手官方公告 > 监管/财报原文 > 权威媒体 > 二手解读）、发布时间与适用口径（如地区、版本、含税/不含税）进行排序对比，报告中同时呈现分歧各方、日期与采用某一方的理由。

**Q4：预算快耗尽时，为什么不能跳过 Verifier 阶段直接把草稿发给用户？**
研究报告一旦交付决策层，一条未经核验的错误数字或过期价格带来的业务损失远大于“少覆盖两个次要子问题”。因此预算控制器必须从总预算中硬性切出 `verify_reserve`，探索阶段触线后立即停止新抓取，把剩余预算优先用于核验高风险核心 Claim，并在报告末尾透明列出未探索范围与 `budget_exhausted` 状态。

**Q5：如何设计高可用的实时进度推送，避免用户切换网络后任务白跑？**
将“任务执行”与“连接生命周期”彻底解耦：`POST /runs` 仅落库并返回 `run_id`，由后台队列和 Durable Worker 执行；Worker 每完成一个节点就把带单调递增序号的事件写入 Redis Stream 或事件表；客户端通过 `GET /runs/{id}/events` 建立 SSE 订阅，断线重连携带 `Last-Event-ID` 即可无缝补帧，取消任务必须通过显式 `POST /runs/{id}/cancel` 触发而非依赖 TCP 断开。

**Q6：抓取来源网页在报告生成两周后被修改或 404 了，如何保证审计可追溯？**
Source Registry 必须记录 `canonical_url`、`fetched_at`、`content_hash`、合规短证据片段与必要元数据；报告显式声明数据截至时间与新鲜度策略。在版权允许范围内保存内部受控快照供合规审计，不可无边界复制受版权保护全文；对持续跟踪的高价值主题，定期触发基于 `ETag` 的轻量复核，内容变化时标记旧结论过期。

**Q7：为什么 URL 去重之外还需要内容级 SimHash 去重？**
公网信息存在大量同稿转载、CDN 镜像、AMP/移动版 URL 以及仅改标题的二次搬运。若只做 URL 去重，系统不仅会重复支付解析与抽取 Token 费用，还会在权威性评估中把 5 家转载同一份新闻稿的站点误算为“5 个独立交叉印证来源”。结合 `sha256` 精确去重与 SimHash 近似聚类，能把重复来源压低到 `5%` 以内。
