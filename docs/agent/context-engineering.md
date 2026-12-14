---
title: "上下文工程（Context Engineering）"
stageId: l3-advanced
trackRole: deep-dive
order: 163
difficulty: 进阶
readingTime: 20 分钟
updated: "2026-12"
prerequisites:
  - text: L3-03 上下文工程与记忆系统
    link: /learn/l3-advanced/03-context-and-memory
  - text: 长上下文与位置效应专题
    link: /basics/long-context
outcomes:
  - 掌握运行时 Write / Select / Compress / Isolate 四大上下文原语及适用边界
  - 能诊断并治理 Poisoning / Distraction / Confusion / Clash 四类上下文退化模式
  - 掌握工具结果落盘、分级 Compaction 阈值与 Prefix Cache 字节级稳定优化
---

# 上下文工程（Context Engineering）

::: tip 对应四阶段主线与实验
系统学习 Context Rot、注意力预算计算、前缀缓存成本测算与用户记忆控制面，请见 **[L3-03 上下文工程与记忆系统](/learn/l3-advanced/03-context-and-memory)**，并配合 **[Lab 04 Agent 上下文压缩与轨迹追踪](/labs/lab04-agent-mcp-loop)** 实操验证。
:::

> **定位与姊妹页分工**：本页专注**运行时上下文管理原语**——`Write / Select / Compress / Isolate`、四大退化模式（`Poisoning / Distraction / Confusion / Clash`）、`KV Cache / Prefix Cache` 前缀稳定性规则，以及工具结果落盘与 Compaction 阈值控制。提示词契约、指令层级与工具描述写法见 [Agentic Prompting](/prompt/agentic-prompting)；面向面试的预算分配、SLO 权衡与长期记忆系统设计见 [上下文工程、预算与记忆 Playbook](/interview/context-engineering-budget-memory-playbook)；快照与运行时视角见 [智能体运行时架构高频问答](/interview/agent-runtime-architecture-qna)；项目指令与隐私运维见 [Agent 上下文与记忆生产治理](/interview/agent-context-memory-governance)；配置溯源与重放回归见 [Agent 可复现运行与配置溯源](/interview/agent-reproducibility-provenance-playbook)。

## 一、问题定义与 2025-2026 现状校准

如果把大模型比作 CPU，**`Context Window`（上下文窗口）就是易失性 RAM**，而外部数据库、文件系统与长期 **`Memory`（记忆）则是持久化磁盘**。上下文工程的任务不是写好某一句静态提示词，而是在多步 Agent 循环的每一步推理前，把**最小充分、无矛盾、前缀稳定**的信息装填进有限的注意力预算中。

2025-2026 年的工程校准集中在三个事实：

- **名义窗口不等于有效窗口**：尽管主流模型已提供 `128k` 至 `1M` Token 的名义窗口，但 **Context Rot（上下文腐化）** 与 **Lost in the Middle** 依然显著——在超过 `40% - 60%` 填充率且混入大量噪声工具输出后，多跳推理与约束遵守率普遍下滑。
- **工具返回是第一大膨胀源**：运行 20 轮以上的 Coding 或 Research Agent 中，System Prompt 通常只占 `3% - 8%`，真正把窗口撑爆的是未经裁剪的网页抓取、日志输出、数据库结果集与测试栈跟踪（占比常达 `65% - 85%`）。
- **区分三种缓存概念**：**`KV Cache`** 是单次请求内保存历史 Token 的 Key/Value 显存状态；**`Prefix Cache`** 是跨请求/跨轮次复用字节级完全一致前缀的 KV 状态（命中单价通常仅为未命中的 `10% - 25%`）；**`Semantic Cache`** 则是应用层按语义相似度复用最终回答。上下文工程直接决定 `Prefix Cache` 命中率。

![Context Engineering 四大核心动作与前缀缓存边界](/diagrams/context-engineering-layers.svg)

## 二、核心机制、架构与选型对比

### 2.1 上下文构成与预算基线

| 成分 | 核心内容 | 典型占比 (%) | 膨胀形态 | 治理重点 |
| --- | --- | ---: | --- | --- |
| System Prompt | 角色边界、Prompt Contract、安全规则 | `3 - 8` | 静态固定 | 最小充分集，禁止嵌入动态时间戳 |
| 工具定义 Schema | JSON Schema、参数说明、示例 | `5 - 15` | 随工具数增长 | 按需加载 / Tool RAG，顺序保持稳定 |
| 对话与推理历史 | 用户指令、Assistant 决策、错误反思 | `10 - 20` | 随轮数线性增长 | Append-only 追加，阶段性 Compaction |
| 工具返回结果 | 文件内容、检索网页、SQL/Shell 输出 | `50 - 80` | 突发尖峰膨胀 | 设单次上限，超长落盘只留引用与摘要 |
| 检索与长期记忆 | RAG 片段、跨会话偏好与事实 | `5 - 15` | 随 top-k 线性增长 | 控制召回量、带时间戳与来源元数据 |
| 任务工作态 | 计划清单、关键决策、未决问题 | `2 - 5` | 易被新内容冲淡 | 持久化到外部笔记并在尾部轻量重申 |

### 2.2 四大运行时原语：Write / Select / Compress / Isolate

| 原语 | 解决的核心矛盾 | 典型工程机制 | 信息损耗 | 对 Prefix Cache 影响 |
| --- | --- | --- | --- | --- |
| **Write（写入）** | 窗口装不下、跨轮易忘 | 外部 Scratchpad/TODO 文件、对象存储落盘、长期记忆库 | 无损（外存可回溯） | 友好（窗口内仅留短引用） |
| **Select（选择）** | 候选信息过多、预加载噪声大 | 按需检索（grep/读片段）、Tool RAG、动态 Few-shot | 低（可能漏召回） | 需把动态选择结果放窗口尾部 |
| **Compress（压缩）** | 必须保留的历史过长 | 截断落盘、Observation Masking、结构化摘要 Compaction | 中（有损，需保约束） | 频繁改写会打穿前缀，须按周期批量触发 |
| **Isolate（隔离）** | 单窗口承载过多无关职责 | 子 Agent 独立上下文只回传结论、代码沙箱处理大数据集 | 低（仅摘要跨边界） | 最优（主线与子线各自缓存） |

### 2.3 四大上下文失败模式（Context Failure Modes）

| 失败模式 | 典型表现 | 触发根因 | 针对性防线 |
| --- | --- | --- | --- |
| **Poisoning（污染）** | 一次幻觉或错误工具输出被后续步骤反复引用、滚雪球 | 缺乏输出校验，错误状态永久写入历史 | 关键节点加确定性校验/单测、引用溯源、发现污染回滚至干净检查点 |
| **Distraction（分心）** | 模型忽视最新目标，机械重复历史模式或无关细节 | 大量低相关日志/历史淹没注意力预算 | 控制 RAG top-k、超长工具输出截断落盘、定期清理过时观测 |
| **Confusion（混淆）** | 选错工具、张冠李戴参数或混用相似规则 | 一次性注入几十上百个语义重叠的 Tool Schema | Tool RAG 分组筛选（每步控制在 `5 - 15` 个）、合并冗余工具 |
| **Clash（冲突）** | 上下文内指令或事实互相矛盾，输出摇摆不定 | 旧记忆未失效、多源检索口径冲突、补丁式叠加规则 | 记忆写入执行去重与失效覆盖、数据附版本号与时间、明确指令优先级 |

### 2.4 分级卸载与 Compaction 阈值策略

以 `200k` 有效上下文预算为例，推荐设置四档水位线，而非等到 API 报错 `context_length_exceeded` 才被动截断：

| 水位线 | 占窗口比例 (%) | 触发动作 | 目标回落比例 (%) |
| --- | ---: | --- | ---: |
| 绿区（常规卸载） | `0 - 60` | 单条工具输出超 `4k` Token 立即落盘，窗口内只留 head/tail + `artifact_ref` | 维持自然增长 |
| 黄区（软裁剪） | `60 - 75` | 标记可回收的早期观测块，准备在下一 Epoch 边界执行 Masking | `45 - 55` |
| 橙区（Compaction） | `75 - 85` | 生成结构化状态摘要（目标/已完成/关键决策/文件引用/待办），替换旧历史重启前缀 | `25 - 35` |
| 红区（硬熔断） | `>= 92` | 拒绝继续追加工具调用，强制落盘快照并转人工或降级输出阶段结论 | 终止当前循环 |

## 三、可运行代码 / 配置样例或量化算例

### 3.1 零依赖 Python：前缀稳定校验、工具落盘与分级 Compaction 管理器

```python
from dataclasses import dataclass, field
import hashlib
import json


def approx_tokens(text: str) -> int:
    # 粗略估算：英文约 4 chars/token，中文偏密，取保守值 // 3
    return max(1, len(text) // 3)


@dataclass
class ContextBudgetManager:
    system_prompt: str
    tool_schemas: list[dict]
    window_limit: int = 128_000
    tool_offload_tokens: int = 2_000
    compact_ratio: float = 0.80
    history: list[dict] = field(default_factory=list)
    offload_store: dict[str, str] = field(default_factory=dict)
    _prefix_digest: str = field(default="", init=False)

    def __post_init__(self) -> None:
        # 固定 tool schema 排序与序列化，确保字节级稳定以命中 Prefix Cache
        canonical_tools = json.dumps(self.tool_schemas, sort_keys=True, ensure_ascii=False)
        self._prefix_digest = hashlib.sha256((self.system_prompt + canonical_tools).encode()).hexdigest()[:12]

    def verify_prefix_stable(self, current_system: str, current_tools: list[dict]) -> bool:
        canonical = json.dumps(current_tools, sort_keys=True, ensure_ascii=False)
        digest = hashlib.sha256((current_system + canonical).encode()).hexdigest()[:12]
        return digest == self._prefix_digest

    def append_tool_result(self, call_id: str, raw_output: str) -> dict:
        toks = approx_tokens(raw_output)
        if toks > self.tool_offload_tokens:
            ref = f"artifact://{call_id}.txt"
            self.offload_store[ref] = raw_output
            preview = raw_output[:400] + "\n...[truncated]...\n" + raw_output[-200:]
            content = f"[OFFLOADED ref={ref} orig_tokens={toks}]\n{preview}"
        else:
            content = raw_output
        msg = {"role": "tool", "call_id": call_id, "content": content}
        self.history.append(msg)  # append-only，不回头改写历史
        return msg

    def total_tokens(self) -> int:
        base = approx_tokens(self.system_prompt) + approx_tokens(json.dumps(self.tool_schemas, sort_keys=True))
        return base + sum(approx_tokens(m["content"]) for m in self.history)

    def maybe_compact(self, pinned_goal: str, key_decisions: list[str]) -> bool:
        if self.total_tokens() / self.window_limit < self.compact_ratio:
            return False
        keep_tail = self.history[-4:]
        dropped = self.history[:-4]
        refs = [m["content"].splitlines()[0] for m in dropped if m["content"].startswith("[OFFLOADED")]
        summary = {
            "role": "assistant",
            "content": json.dumps({
                "type": "compaction_checkpoint",
                "goal": pinned_goal,
                "key_decisions": key_decisions,
                "dropped_messages": len(dropped),
                "artifact_refs": refs,
            }, ensure_ascii=False),
        }
        self.history = [summary] + keep_tail
        return True


if __name__ == "__main__":
    mgr = ContextBudgetManager(
        system_prompt="You are a careful verification agent.",
        tool_schemas=[{"name": "run_sql", "params": ["query"]}, {"name": "read_artifact", "params": ["ref"]}],
        window_limit=3_000,
        tool_offload_tokens=400,
    )
    for i in range(12):
        mgr.append_tool_result(f"c{i}", ("row_data_1234567890\n" * 180))
    before = mgr.total_tokens()
    compacted = mgr.maybe_compact("核对 Q3 营收差异", ["排除测试租户 tenant_0"])
    print(f"Prefix={mgr._prefix_digest} | Before={before} | Compacted={compacted} | After={mgr.total_tokens()} | Offloaded={len(mgr.offload_store)}")
```

### 3.2 量化算例：30 轮 Agent 的 Prefix Cache 成本账本

假设基础前缀（System + Tools）为 `8,000` Token，每轮新增用户/模型/工具消息 `2,000` Token，连续运行 30 轮。未命中输入单价按 `USD 3.00 / 1M Token`，命中缓存读取单价按 `USD 0.30 / 1M Token`（`10%` 折扣）估算，总输入 Token 为 $\sum_{t=0}^{29}(8000 + 2000t) = 1,110,000$ Token：

| 策略 | 缓存命中 Token | 未命中 Prefill Token | 30 轮输入总费用 (USD) | 相对基线节省 (%) |
| --- | ---: | ---: | ---: | ---: |
| 前缀含动态秒级时间戳（全打穿） | `0` | `1,110,000` | `3.33` | `0.0` |
| Append-only 稳定前缀（单次会话） | `1,044,000` | `66,000` | `0.51` | `84.7` |
| 第 15 轮批量 Compaction（压为 `4k` 摘要） | `652,000` | `68,000` | `0.40` | `88.0` |

注：第 3 行保留 `8,000` Token 稳定前缀继续命中缓存，仅对 `4,000` 摘要与新增轮次执行 Prefill（总输入降至 `720,000` Token）。上述算例仅计输入读取费用，未含部分厂商对首次缓存写入收取的溢价（如 `1.25x` write fee）及 Output Token 费用。

## 四、生产踩坑与线上排障清单

| 线上现象 | 根因定位 | 观测指标 | 最小可行修复 |
| --- | --- | --- | --- |
| Prefix Cache 命中率长期低于 `15%` | System Prompt 顶部注入当前秒级时间、随机 `trace_id` 或无序 dict 序列化工具列表 | `prompt_cache_hit_ratio` | 移除前缀动态字段（时间改放到最新一条 `user` 消息），对 Tool Schema 固定键排序 |
| 做了裁剪反而账单上涨 | 每轮都在历史中部删除/改写旧工具输出，破坏字节级前缀匹配 | `uncached_input_tokens_per_turn` | 坚持 Epoch 内 append-only，仅在达到 `75% - 85%` 阈值时一次性 Compaction |
| 单次工具调用直接触发超窗 | 未限制网页抓取/SQL 查询/grep 返回字节数 | `max_tool_output_tokens` | 在执行器出口强制截断落盘，窗口内只返回头尾预览与可按需读取的 `artifact_ref` |
| Compaction 后模型忘记硬约束 | 自由文本摘要把否定约束、文件路径或版本号泛化丢弃 | `post_compact_constraint_violation` | 改用结构化摘要模板（强字段保留目标、禁令、已验证事实、失败路径、引用 ID） |
| 工具越多调用错误率越高 | 超过 40 个语义相近工具同时暴露触发 `Confusion` | `tool_selection_error_rate` | 按阶段路由工具子集或引入 Tool RAG，合并高重叠工具 |
| 模型死循环重复错误修复 | 错误结论进入历史后被当成既定事实反复引用（`Poisoning`） | `repeated_tool_call_rate` | 检测到连续 3 次同类失败时截断污染分支，回退到上一个验证通过的检查点 |
| 回答前后口径自相矛盾 | 检索结果与旧记忆同时存在且缺少时间标记（`Clash`） | `contradiction_eval_rate` | 为记忆与 RAG 片段强制附加 `updated_at` 与权威等级，写入记忆前执行冲突覆盖 |

::: details 进阶深挖：Observation Masking vs 摘要 Compaction 与缓存周期权衡
长程 Coding Agent 的实证研究表明，并非所有压缩都需要调用 LLM 生成摘要。**Observation Masking（观测掩码）**只把较早轮次冗长的工具返回体替换为占位符（如 `[omitted: 3,400 tokens, ref=artifact://c2]`），同时保留完整的推理决策链与工具调用参数。它具备零摘要幻觉、零额外摘要推理开销的优势。

关键在于**触发时机必须与 Prefix Cache 周期对齐**。如果第 $t$ 轮刚刚执行完就把第 $t-5$ 轮的内容掩码掉，第 $t+1$ 轮的前缀哈希就会在第 $t-5$ 轮处断裂，导致之后所有历史全部重新 Prefill。正确做法是采用 **Epoch 批量回收**：在上下文从 `30%` 增长到 `80%` 的整个周期内保持严格 append-only，享受接近 `90%` 的缓存命中率；触及 `80%` 水位后一次性对旧区间执行 Observation Masking（优先）或结构化摘要 Compaction，将水位压回 `30%`，再开启下一个高命中 Epoch。
:::

## 五、延伸阅读与关联实验

- [L3-03 上下文工程与记忆系统](/learn/l3-advanced/03-context-and-memory)：四阶段主线系统讲解与预算测算
- [Agentic Prompting](/prompt/agentic-prompting)：姊妹页——Prompt Contract、指令层级与工具描述工程
- [上下文工程、预算与记忆 Playbook](/interview/context-engineering-budget-memory-playbook)：姊妹页——面试系统设计与预算/SLO 权衡
- [Agent 记忆系统](/agent/agent-memory)：跨会话持久化记忆的写入、召回与失效
- [多 Agent 与进阶范式](/agent/multi-agent)：基于子 Agent 的 Isolate 上下文隔离
- [长上下文与位置效应专题](/basics/long-context)：Lost in the Middle 与长窗注意力衰减机理
- [KV Cache 原理与优化](/inference/kv-cache)：推理引擎层 KV 显存管理
- [推理优化](/inference/inference-optimization)：Prefix Caching 与 Prefill/Decode 加速
- [Prompt 前缀缓存生产 Playbook](/interview/llm-prompt-prefix-cache-production-playbook)：多实例路由与缓存命中治理
- [Agent 上下文与记忆生产治理](/interview/agent-context-memory-governance)：项目指令、隐私边界与运维流程
- [智能体运行时架构高频问答](/interview/agent-runtime-architecture-qna)：快照与子 Agent 回传架构
- [Agent 可复现运行与配置溯源](/interview/agent-reproducibility-provenance-playbook)：指令/模型/环境版本溯源
- [Lab 04 Agent 上下文压缩与轨迹追踪](/labs/lab04-agent-mcp-loop)：配套零依赖实验

## 六、高频面试追问

**Q1：上下文工程与传统 Prompt 工程的本质区别是什么？**
Prompt 工程面向静态指令设计，关注单段文本的措辞、角色与 Few-shot；上下文工程面向多步有状态运行时，管理每一步推理前整个 `Context Window` 的动态装填——包括工具定义、历史轨迹、工具结果、检索片段、长期记忆与工作态的 Write / Select / Compress / Isolate。长任务中 System Prompt 占比不到十分之一，运行时上下文质量才是成败主因。

**Q2：模型已经支持 1M 上下文了，为什么还需要上下文工程？**
三个硬约束不会因名义窗口扩大而消失：一是 Prefill 算力、TTFT 延迟与账单随长度上升；二是 Context Rot 与 Lost in the Middle 导致有效注意力随噪声增加而退化；三是无关工具与过时错误会引发 Distraction、Confusion、Poisoning 和 Clash。名义窗口解决「装得下」，上下文工程解决「算得快、付得起、答得准」。

**Q3：Write / Select / Compress / Isolate 四个原语在真实 Coding Agent 里分别怎么落地？**
Write 体现为把计划清单写入外部 Markdown 文件、超长命令输出落盘；Select 体现为不预加载全仓库，而是让模型用 `grep` / `read_file` 按需读取局部行号；Compress 体现为触及水位后做 Observation Masking 与结构化 Compaction；Isolate 体现为派发独立子 Agent 做广度代码探索，主线只接收精炼结论与文件路径。

**Q4：什么是 Context Poisoning？它和 Context Clash 有什么区别？**
Poisoning 是错误信息（幻觉或坏工具输出）进入上下文后，被后续步骤当作既定事实不断引用放大，呈现链式滚雪球；Clash 是上下文中同时存在两条互相矛盾的事实或规则（例如旧记忆与新接口文档不一致），导致模型输出摇摆。前者靠校验节点与回滚检查点治理，后者靠版本号、时间戳与写入期冲突覆盖解决。

**Q5：为什么说「每轮滑动窗口删掉最早一条消息」会破坏推理成本？**
主流推理服务与模型 API 的 `Prefix Cache` 依赖从第 0 个 Token 开始的**字节级精确前缀匹配**。每轮都从头部或中部删改消息，会导致后续所有 Token 的前缀哈希全部失效，退化为每轮全量 Prefill。正确做法是周期内 append-only，仅在触及 `75% - 85%` 水位时批量 Compaction 一次。

**Q6：Compaction 时为什么更推荐结构化模板而不是一句「请总结以上对话」？**
自由摘要会按语言流畅度优先压缩文本，极易抹掉否定约束（「不得修改生产表」）、精确错误码、已尝试失败的方案和文件路径，导致重启后 Agent 重复踩坑。结构化 Compaction 强制按固定字段输出目标、硬约束、已完成动作、已排除假设、外部 `artifact_ref` 与下一步待办，可直接做 Schema 校验与回归评测。

**Q7：如果线上发现 `prompt_cache_hit_ratio` 突然从 `82%` 跌到 `20%`，你怎么排查？**
按从易到难顺序核查四项：首先比对连续两轮请求的原始字节流 diff，定位第一个分叉位置（最常见是 System Prompt 插入时间戳/随机 ID 或 JSON 键无序）；其次检查 Tool RAG 是否在每轮动态增删了靠前的工具定义；再次检查是否触发了高频局部裁剪；最后排查网关负载均衡是否把同一会话路由到了没有共享前缀缓存池的不同推理副本。
