---
title: "Context Engineering 预算账本、压缩 SLA 与记忆淘汰实战手册"
stageId: l3-advanced
trackRole: playbook
order: 307
difficulty: 进阶
readingTime: 16 分钟
updated: "2026-12"
prerequisites:
  - text: 上下文与记忆系统设计
    link: /learn/l3-advanced/03-context-and-memory
  - text: Workflow 与 Agent 边界决策
    link: /learn/l3-advanced/02-workflows-vs-agents
outcomes:
  - 建立包含系统约束、输出预留、工作集、证据、摘要与记忆的分层 Context Budget 账本
  - 落地确定性降级瀑布、压缩 SLA 与 `candidate -> active -> tombstoned -> erased` 记忆生命周期
  - 运用因果消融评测与零依赖预算分配器，控制长会话 TTFT、成本与跨会话记忆污染
---

# Context Engineering：预算账本、压缩 SLA 与记忆淘汰实战手册

> **定位与姊妹页分工**：关于 Context Engineering 的基础原理与方法论见概念主场 [上下文工程](/agent/context-engineering)，Agentic Prompt 设计模式与指令写法见 [Agentic Prompting](/prompt/agentic-prompting)。**本手册专注生产运维与面试实战**：提供 token 预算分配账本、确定性压缩降级瀑布与 SLA、记忆生命周期删除收敛 Runbook、因果评测方法及 60 秒面试辩护脚本。

## 一、问题定义与 2025-2026 现状校准

2025-2026 年主流模型已普遍提供 128k 至 1M Context Window，但生产实践反复证明 **Context Window 不等于 Memory，塞得越满不等于越聪明**。盲目拼接完整聊天记录与原始工具日志，会同时引发三类退化：prefill 计算与 TTFT 线性/超线性膨胀、有效证据被噪声稀释（Context Rot / 注意力偏移）、以及陈旧或受污染片段在长会话中反复放大。

工程上需把上下文管理视为带预算上限的动态工作集调度，受以下生产 SLA 约束：

| 上下文与记忆指标 | 生产目标阈值 | 告警红线 | 统计口径 |
| --- | ---: | ---: | --- |
| Prefill 有效证据命中率 | `>= 65.0%` | `< 40.0%` | 最终被回答/决策引用或经消融证实有效的片段 token 占比 |
| 输出预留保护率（Output Reserve） | `100.0%` | `< 100.0%` | 保留不少于目标 `max_output_tokens` + 思考预算的请求占比 |
| Prefix Cache 稳定命中率 | `>= 75.0%` | `< 50.0%` | 静态前缀（系统策略+工具定义）字节不变带来的缓存命中率 |
| 摘要事实保真率（Compaction Fidelity） | `>= 98.0%` | `< 94.0%` | 抽样评测中未篡改数值、决策、ID 与未决事项的摘要占比 |
| 记忆撤权/删除读阻断延迟 | `<= 5 s` | `> 30 s` | 状态置为 `tombstoned` 后全节点停止召回的最大耗时 |
| 记忆副本全量擦除收敛 SLA | `<= 24 h` | `> 72 h` | 向量库、摘要缓存、Semantic Cache 与倒排索引异步清理完成 |
| 跨租户记忆泄露次数 | `0` | `> 0` | 召回结果出现非当前 `(tenant_id, principal)` 记忆次数 |

## 二、核心机制、架构与选型对比

### 2.1 五层上下文预算分配表（以 128k 窗口为例）

| 上下文层级 | 承载内容 | 预算占比 | Token 上限 | 淘汰 / 压缩优先级 | 缓存属性 |
| --- | --- | ---: | ---: | --- | --- |
| L0 不可替代层 | 系统策略、Prompt Contract、工具 Schema | 12% | 15,360 | 永不裁剪、不被摘要覆盖 | 强静态（高 Prefix Cache） |
| L1 输出与思考预留 | 最终回答、结构化 JSON、reasoning tokens | 16% | 20,480 | 硬预留，严禁被输入挤占 | 不适用 |
| L2 当前工作集 | 当前目标、外置状态指针、最近 2 轮工具结果 | 28% | 35,840 | 高优先；大日志优先截断/外置 | 动态 |
| L3 授权检索证据 | RAG chunk、代码片段、引用文档（经 ACL） | 24% | 30,720 | 按相关性与新鲜度裁剪去重 | 可按任务复用 |
| L4 会话历史摘要 | 结构化 checkpoint + 最近原始消息窗口 | 12% | 15,360 | 达软阈值（80%）触发分层压缩 | 准静态（仅 checkpoint 更新） |
| L5 长期记忆 | 跨会话已验证用户偏好与持久事实 | 8% | 10,240 | 按需召回，过期/冲突不注入 | 动态（强 ACL 隔离） |

### 2.2 五类压缩策略权衡矩阵

| 压缩方法 | 适用场景 | Token 压缩比 | 核心风险 | 生产兜底做法 |
| --- | --- | ---: | --- | --- |
| 滑动最近窗口 | 短对话连续性、寒暄 | `2x - 4x` | 丢失早期关键约束与架构决策 | 必须与 L0 固定契约及 checkpoint 联用 |
| 结构化摘要 | 任务进度、已验证事实、未决事项 | `6x - 15x` | 摘要幻觉、丢失精确 ID 或错误码 | 强制 JSON 槽位（facts/decisions/open/refs/taint） |
| 分层增量摘要 | 超长会话（`> 30` 轮）定期 checkpoint | `10x - 30x` | 多次再摘要导致细节衰减 | 保留原始 transcript ref，定期从源重建 |
| 按需历史检索 | 跨数百轮的长周期项目协作 | `> 30x` | 召回漏检或跨权限串召回 | 混合检索 + ACL 二次过滤 + 时间衰减 |
| 任务状态外置 | 审批状态、订单、工单、工具大输出 | `50x+` | 误以聊天文本为唯一事实源 | 高风险状态实时读权威库，context 只放 ref |

### 2.3 确定性降级瀑布（Soft 80% / Hard 95%）

严禁在 token 超限时随机丢弃头部消息或系统约束，必须执行可预测的六级降级瀑布：

```text
[1] Dedupe exact/near-duplicate chunks & drop stale tool observations
  -> [2] Externalize large tool outputs (> 2k tokens -> artifact ref + head/tail summary)
  -> [3] Compact older dialogue turns into structured checkpoint (keep taint & source refs)
  -> [4] Trim lowest-score L3 RAG chunks & L5 memories (preserve required ACL evidence)
  -> [5] Ask user for clarification OR spill task to async sub-agent / batch job
  -> [6] High-risk write lacking mandatory evidence -> FAIL_CLOSED (refuse execution)
```

### 2.4 记忆生命周期、并发写与删除收敛

```text
candidate -> quarantined -> verified -> active -> superseded -> tombstoned -> erased
```

- **准入控制**：仅 `verified / active` 状态可被常规召回；外部网页、工具输出与低置信推断默认落入 `candidate / quarantined`，**继承 `tainted` 标签**，不能因“被写进 memory”而洗白为系统指令。
- **多 Agent 并发写**：共享记忆使用版本号 CAS（Compare-And-Swap）或 append-only 事件流避免静默覆盖；单 Agent 临时推断不直接覆写权威事实。
- **删除与撤权收敛**：用户删记忆或文档撤权时，同步将状态改为 `tombstoned`（5 秒内阻断召回），异步清理向量 embedding、摘要缓存、Semantic Cache 与全文索引，落盘带重试记录的擦除审计收据。

## 三、可运行代码与量化算例

### 3.1 零依赖 Python 上下文预算账本与降级瀑布调度器

下面脚本在固定窗口下扣除系统层与输出预留，按优先级装填片段，并在超预算时按确定性策略裁剪、外置大工具输出、输出可追溯的 `context_manifest`（含污点继承）：

```python
from dataclasses import dataclass
from typing import List, Dict, Any

@dataclass
class ContextItem:
    item_id: str
    layer: str          # workset | evidence | history | memory
    tokens: int
    score: float        # 相关性 / 重要度 (0..1)
    source_uri: str
    tainted: bool = False
    status: str = "active"  # active | tombstoned | candidate

LAYER_ORDER = {"workset": 0, "evidence": 1, "history": 2, "memory": 3}

def pack_context_budget(
    window_tokens: int,
    system_tokens: int,
    output_reserve: int,
    layer_caps: Dict[str, int],
    items: List[ContextItem],
    large_tool_threshold: int = 2000,
) -> Dict[str, Any]:
    available = window_tokens - system_tokens - output_reserve
    if available <= 0:
        raise ValueError("system + output_reserve exceeds context window")

    used_total = 0
    used_by_layer = {k: 0 for k in layer_caps}
    included, externalized, dropped = [], [], []
    seen_uris = set()

    # 确定性排序：先按层级优先级，再按重要度降序、item_id 升序
    ordered = sorted(items, key=lambda x: (LAYER_ORDER[x.layer], -x.score, x.item_id))

    for it in ordered:
        # 1. 强制过滤非 active 记忆（tombstoned / candidate 永不召回）
        if it.layer == "memory" and it.status != "active":
            dropped.append({"id": it.item_id, "reason": f"memory_status={it.status}"})
            continue
        # 2. Step 1: 精确去重
        if it.source_uri in seen_uris:
            dropped.append({"id": it.item_id, "reason": "deduplicated"})
            continue

        tok = it.tokens
        mode = "full"
        # 3. Step 2: 超大工具输出自动外置为 artifact 指针 + 摘要
        if it.layer == "workset" and tok > large_tool_threshold:
            tok = 220  # 固定摘要+artifact ref 成本
            mode = "externalized_ref"

        cap_left = layer_caps[it.layer] - used_by_layer[it.layer]
        total_left = available - used_total
        if tok <= cap_left and tok <= total_left:
            seen_uris.add(it.source_uri)
            used_by_layer[it.layer] += tok
            used_total += tok
            rec = {"id": it.item_id, "layer": it.layer, "tokens": tok, "mode": mode, "tainted": it.tainted}
            included.append(rec)
            if mode == "externalized_ref":
                externalized.append(it.item_id)
        else:
            dropped.append({"id": it.item_id, "reason": "budget_exceeded", "tokens": tok})

    return {
        "window": window_tokens,
        "system_fixed": system_tokens,
        "output_reserve": output_reserve,
        "input_used": system_tokens + used_total,
        "utilization_pct": round((system_tokens + used_total) / (window_tokens - output_reserve) * 100, 1),
        "any_tainted": any(x["tainted"] for x in included),
        "used_by_layer": used_by_layer,
        "externalized": externalized,
        "included": included,
        "dropped": dropped,
    }

if __name__ == "__main__":
    caps = {"workset": 4000, "evidence": 3000, "history": 2000, "memory": 1000}
    sample = [
        ContextItem("tool_log_1", "workset", 8500, 0.95, "artifact://pytest/881"),
        ContextItem("doc_a", "evidence", 1800, 0.91, "rag://kb/auth-v3"),
        ContextItem("doc_a_dup", "evidence", 1800, 0.88, "rag://kb/auth-v3"),
        ContextItem("web_b", "evidence", 1600, 0.72, "https://ext.test/post", tainted=True),
        ContextItem("mem_old", "memory", 300, 0.99, "mem://u1/9", status="tombstoned"),
        ContextItem("mem_ok", "memory", 420, 0.85, "mem://u1/12", status="active"),
    ]
    print(pack_context_budget(16000, 3000, 3000, caps, sample))
```

### 3.2 长会话成本与 TTFT 量化对比算例（40 轮 Coding Session）

假设每轮新增用户输入与工具日志共 `3,000` token，静态系统前缀 `10,000` token，输入单价 `USD 3.00 / 1M`（Prefix Cache 命中 `USD 0.75 / 1M`）：

| 上下文策略 | 第 40 轮输入 Token | 40 轮累计输入 Token | Cache 命中率 | 单会话输入成本 | 第 40 轮估算 TTFT |
| --- | ---: | ---: | ---: | ---: | ---: |
| 朴素全量拼接（无缓存稳定） | 130,000 | 2,860,000 | 0% | USD 8.58 | `~7.8 s` |
| 全量拼接 + 稳定 Prefix Cache | 130,000 | 2,860,000 | 88% | USD 2.92 | `~2.1 s` |
| 外置大日志 + 每 8 轮 Checkpoint | 28,000 | 860,000 | 80% | USD 1.03 | `~0.9 s` |

> 可见：仅靠大窗口硬塞，40 轮会话输入成本高达 `USD 8.58`；通过外置大工具输出 + 分层 checkpoint 配合稳定前缀，成本下降 **88.0%** 且第 40 轮 TTFT 压缩至 1 秒以内。

## 四、生产踩坑与线上排障清单（含记忆淘汰 Runbook）

| 线上现象 | 根因定位 | 关键观测指标 | 最小侵入修复 |
| --- | --- | --- | --- |
| 模型回答到一半突然截断或 JSON 闭合失败 | 输入占满窗口未给 `output_reserve` 与思考留空间 | `finish_reason_length_rate` | 硬扣除 L1 输出预留后再计算动态输入上限 |
| Prefix Cache 命中率每轮骤降至个位数 | 系统提示开头塞了动态时间戳/UUID 或每轮改写前文摘要 | `prefix_cache_hit_ratio` | 把动态变量移到消息尾部；摘要仅按 checkpoint 周期更新 |
| 压缩后 Agent 反复重做已完成的步骤 | 自然语言摘要漏掉关键文件 SHA、ID 与 `DONE` 决策 | `redundant_tool_call_ratio` | 改为固定 JSON 槽位摘要（facts / decisions / open / refs） |
| 用户已删除偏好，Agent 三天后仍继续按旧偏好执行 | 只删了主表，未同步 tombstone 向量库与摘要缓存 | `tombstoned_memory_leak_count` | 读路径强查 `status=active`；按血缘异步清理索引并落盘收据 |
| 昨日一次外部网页内容持续左右今天的多轮对话 | 不可信文本未经审核晋升为 `active` 长期记忆 | `unverified_memory_promote_cnt` | 强制 `candidate -> quarantined -> review`，按 `source_uri` 批量撤销 |
| 多 Agent 并行写同一用户画像导致规则丢失 | 缺少并发版本控制，后写入直接覆盖先写入 | `memory_cas_conflict_total` | 共享记忆启用版本号 CAS 或 append-only 事件溯源合并 |

**记忆紧急淘汰 Runbook（怀疑记忆投毒或越权泄露时）**：
1. **立即阻断读取（`< 5 s`）**：按 `source_uri` / `session_id` / `tenant_id` 批量将受影响记忆及其派生血缘置为 `tombstoned`。
2. **失效派生缓存（`< 60 s`）**：刷新关联会话的 checkpoint 摘要与 Semantic Cache 键。
3. **异步擦除副本（`< 24 h`）**：触发向量索引、BM25 倒排与冷归档删除任务，记录失败重试与最终 `erasure_receipt`。
4. **回流评测集**：把该污染样本脱敏后写入 Golden Dataset，补齐因果消融与注入回归测试。

::: details 进阶深挖：60 秒面试辩护脚本与追问话术
**30 秒总答法**：我不会把 Agent 上下文当成无限拼接的聊天记录，而是为每次 run 建立分层的 Context Budget 账本。系统策略与工具边界固定保留，输出与思考预算硬预留；当前工作集、ACL 过滤后的检索证据、结构化历史摘要与长期记忆按配额与优先级装填。超预算时按确定性降级瀑布执行：去重 -> 外置大工具输出 -> 结构化 checkpoint 压缩 -> 裁剪低分证据 -> 澄清或异步，绝不随机丢弃系统约束。每次运行落盘 `context_manifest` 记录片段 ID、来源、token、分数与是否使用，确保可回放与可归因。

**加分延展（后 30 秒）**：在长期记忆治理上，我把记忆和 RAG 区分开，采用 `candidate -> quarantined -> verified -> active -> superseded -> tombstoned -> erased` 生命周期，外部内容与摘要强制继承 `tainted` 污点防跨会话投毒；撤权时 5 秒内 tombstone 阻断读路径，24 小时内收敛清理向量库与缓存副本。同时通过 **KV Cache / Prefix Cache 稳定性**（动态内容后置、按周期而非每轮压缩）与**因果消融评测**（测移除某 800 token 后任务成功率变化），把长会话成本压降 80% 以上。
:::

## 五、延伸阅读与关联实验

- 概念主场（姊妹页）：[上下文工程](/agent/context-engineering)、[Agentic Prompting](/prompt/agentic-prompting)
- 内部学习路径：[上下文与记忆系统设计](/learn/l3-advanced/03-context-and-memory)、[Workflow 与 Agent 边界决策](/learn/l3-advanced/02-workflows-vs-agents)、[可靠性、可观测与 FinOps 治理](/learn/l4-mastery/06-reliability-observability-finops)
- 关联实战手册：[Agent 记忆](/agent/agent-memory)、[RAG 生产化与系统设计](/rag/rag-production)、[RAG vs 长上下文](/rag/rag-vs-long-context)、[LLM 推理容量与弹性伸缩设计](/interview/llm-inference-capacity-autoscaling-playbook)、[Agent Prompt Injection 溯源、污点审计与应急演练手册](/interview/agent-prompt-injection-provenance-playbook)

## 六、高频面试追问

**Q1：模型窗口都已经到 1M 了，为什么还要费力做 Context Budget 和压缩？**
大窗口只提高了物理上限，没有消除三笔硬成本：一是 prefill 延迟与按 token 计费成本（40 轮无压缩输入可达近 3M token）；二是注意力稀释（Context Rot），无关日志与过期代码会显著拉低工具参数与指令遵循精度；三是攻击面扩大，塞入越多低价值外部文本，间接注入成功率越高。

**Q2：为什么“每轮都重新压缩历史对话”反而可能比“每 8 轮压缩一次”更贵？**
因为每轮改写历史摘要都会破坏输入前缀的字节一致性，导致推理引擎的 Prefix Cache 每次全部失效，迫使后端重新 prefill 整段前缀。更优做法是把静态 system prompt 与工具 schema 放最前，checkpoint 摘要仅在触达软阈值（如 80% 或每 N 轮）时增量追加，最大化缓存复用。

**Q3：长期记忆（Memory）与 RAG 检索的本质区别是什么？**
两者都需要 embedding、版本与 ACL 过滤，但定位与写入治理不同：RAG 面向相对稳定的组织知识与文档证据，由受控数据管道入库；Memory 面向用户/任务的持续状态、偏好与跨会话经验，写入频率高、时效性强、冲突多且错误/投毒会直接改变后续交互策略，因此必须有 `candidate` 审核、CAS 并发控制与 tombstone 删除收敛。

**Q4：如何避免摘要把模型的一次早期错误永久固化进后续 50 轮会话？**
四条规则：摘要采用结构化槽位并附带 `source_ref` 与 `confidence`；高风险业务事实（审批状态、订单金额、CI 结果）从权威系统实时读取，不从聊天摘要恢复；保留原始 transcript 指针并支持定期从源重建 checkpoint；发现冲突或撤权时按血缘直接作废派生摘要。

**Q5：怎么证明某段占了 800 token 的记忆或检索证据“真的值得留在上下文里”？**
不能只统计“召回了多少条”，要做**上下文因果评测（Ablation / Counterfactual）**：基于落盘的 `context_manifest`，在 Golden Dataset 上对该片段做移除、替换或打乱顺序实验，量化任务成功率、引用准确率、风险动作率与 token 成本的边际变化，淘汰负贡献或零贡献的高耗时来源。

**Q6：KV Cache、Prefix Cache 和 Semantic Cache 在 Context Engineering 中分别扮演什么角色？**
KV Cache 是单次请求 decode 阶段在显存内缓存历史 token 的 Key/Value 张量；Prefix Cache 是跨请求复用**相同字节前缀**的 KV Cache 块，要求系统提示与工具定义严格稳定；Semantic Cache 是应用层按查询向量相似度直接复用历史完整答案，但涉及私有 ACL、实时状态或工具副作用时必须谨慎隔离或禁用。
