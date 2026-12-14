---
title: '03 上下文工程与记忆系统：Context Rot、压缩策略与用户记忆控制面'
stage: L3 进阶
order: 3
difficulty: 进阶
readingTime: 25 分钟
prerequisites:
  - text: 'L1-02 Token、上下文与成本账本'
    link: /learn/l1-starter/02-token-context-cost
  - text: 'L2-03 RAG 核心链路与混合检索'
    link: /learn/l2-foundation/03-rag-fundamentals
  - text: 'L3-02 Workflow vs Agent 与复合误差'
    link: /learn/l3-advanced/02-workflows-vs-agents
lab:
  text: 'Lab 04 Agent 循环与 MCP Server'
  link: /labs/lab04-agent-mcp-loop
outcomes:
  - '解释 Context Rot 的 5 类退化机制，并制定高信噪比的 Context Window 预算分配'
  - '落地 Write / Select / Compress / Isolate 四大上下文工程操作与 Prefix Cache 稳定布局'
  - '清晰划分 Session Context、Task State、组织知识库与用户 Memory 的四向数据边界'
  - '设计带 Schema、写入门禁、冲突版本化、tombstone 删除传播与 acting_for 隔离的用户记忆控制面'
---

# 03 上下文工程与记忆系统：Context Rot、压缩策略与用户记忆控制面

> **TL;DR**：多轮 **Agent** 系统的核心竞争力不是写一段华丽的单轮 Prompt，而是**Context Engineering（上下文工程）** — 在每一个执行步精确筛选并构造体积最小、信噪比最高的 **Token** 集合。即使模型标称支持 1M **Context Window**，无节制堆砌日志与过时历史仍会诱发 **Context Rot**、推高 TTFT 并击穿 **Prefix Cache**。

## 1. 范式转移：从 Prompt Engineering 到 Context Engineering

单轮问答时代，开发者关注的是措辞技巧（Prompt Engineering）。进入多轮工具调用时代，单次推理的输入由系统指令、工具 Schema、检索证据、任务进度、历史工具返回、用户记忆与当前问题动态拼接而成。

| 对比维度 | 单轮 Prompt Engineering | 多轮 Context Engineering |
| :--- | :--- | :--- |
| 优化对象 | 静态文本模板与少样本示例 | 每一步动态进入窗口的全量状态集合 |
| 核心约束 | 语义清晰度与格式服从 | 有限注意力预算、延迟、成本与缓存命中率 |
| 失败模式 | 理解偏差、格式错误 | 工具输出撑爆窗口、旧结论误导新决策、前缀失效 |
| 关键工程手段 | **Prompt Contract**、**Output Contract** | 写外置、按需筛选、里程碑压缩、子 Agent 隔离 |

将 **Context Window** 视作 CPU 的 L1 缓存而非廉价硬盘。即使名义窗口高达 128k 或 1M Token，生产中通常仍把单步活跃上下文控制在 **16k-40k Token** 的高信噪比工作区间内：

| 窗口分区 | 典型预算占比 | 变化频率 | 治理要点 |
| :--- | ---: | :--- | :--- |
| 静态系统指令 + 工具 Schema | 15%-25% | 极低（按发布） | 置顶且字节级稳定，最大化 **Prefix Cache** |
| 滚动里程碑摘要 + 任务账本 | 10%-15% | 低（达水位触发） | 保留已验证事实与未决项，剔除试错过程 |
| 检索证据 + 用户记忆切片 | 20%-30% | 按轮次 | 严格去重、重排与来源标注，控条数上限 |
| 最近 $k$ 轮对话与工具摘要 | 20%-30% | 每步更新 | 超长工具输出外置为 artifact 指针 |
| 预留输出与推理 Token | 10%-20% | 固定预留 | 防止长思维链截断 JSON 闭合括号 |

![Context Engineering 四大核心动作与前缀缓存边界](/diagrams/context-engineering-layers.svg)

## 2. Context Rot：为什么 1M 窗口依然会退化

**Context Rot（上下文腐化）** 指随着噪声、过时或相互矛盾的 Token 在长上下文中不断累积，模型的检索精度、指令遵循度与多步推理准确率出现渐进式下降。它不是「超出窗口报错」，而是更隐蔽的静默质量滑坡，主要源于 5 个机制：

1. **注意力稀释（Attention Dilution）**：Softmax 注意力权重总和恒为 1。当窗口塞满 50 KB 原始 HTML 与重复 JSON 键名时，分配给关键约束条款（如「禁止未经审批执行退款」）的相对权重被大幅摊薄。
2. **过时工具输出干扰**：Agent 第 2 步读取的报错日志或旧版文件内容，在第 12 步修复完成后依然留在历史里，模型可能误把旧报错当成当前状态继续修补。
3. **规则与事实冲突**：早期轮次的用户临时口吻、旧版文档片段与新版检索结论同时存在，模型缺乏显式时间戳裁决，容易折中编造或沿用旧值。
4. **位置偏差（Position Bias）**：Transformer 在长序列中普遍呈现 U 型注意力曲线，夹在上下文中段的细则最容易被忽略。
5. **KV Cache 膨胀与成本失控**：Prefill 阶段全注意力计算随长度近似 $O(L^2)$ 增长，**KV Cache** 显存随长度线性增长，导致 TTFT 飙升与单任务 Token 费用指数级放大（15 轮无压缩 Agent 的累计输入是 $\sum_{t=1}^{15} L_t$）。

| 线上异常信号 | 最可能的 Context Rot 诱因 | 首选止血手段 |
| :--- | :--- | :--- |
| 前 3 轮严守格式，第 10 轮开始丢字段 | 注意力稀释 + 规则位于远端 | 压缩历史 + 尾部轻量复述关键输出约束 |
| 反复修改已经修好的文件或重复报错 | 历史残留旧版 tool output | 淘汰过期观察值，保留最新状态快照 |
| 回答引用了上一轮被用户否定的假设 | 冲突事实未标记失效 | 结构化任务账本显式记录 `superseded` |
| 第 8 轮起 TTFT 从 1.2 s 飙升至 9 s | 前缀缓存失效 + 原始 JSON 堆积 | 修复前缀抖动 + 工具输出指针外置 |

## 3. 上下文工程四大核心操作

业界将上下文治理归纳为 4 个正交操作：**Write（写入窗口外）**、**Select（按需选入）**、**Compress（压缩保留高信号）**、**Isolate（跨窗口隔离）**。

```text
                  +---------------------------+
                  |  External Artifact / Log  |  <-- Write (笔记/大输出外置/无损日志)
                  +-------------+-------------+
                                | Select (按需召回/指针读取)
                                v
[Static Prefix] --> [ Active Context Window ] --> Compress (水位触发滚动摘要)
                                |
                                +---> Isolate (Subagent 独立窗口探索 -> 返回精简摘要)
```

### 3.1 前缀稳定性与 Prefix Caching（Select / 布局）

现代推理引擎（vLLM Automatic Prefix Caching、SGLang RadixAttention 及主流商业 API）通过**严格字节/Token 前缀匹配**复用历史请求的 **KV Cache** 块。只要第 10 个 Token 发生 1 字符变动，其后的全部缓存都会瞬间失效。

**典型反模式**：在 System Prompt 顶部写入动态字段，例如 `Current time: 2026-06-15 14:23:09`、`request_id: req_9821`、随机打乱的工具列表顺序，或把每轮变化的用户检索结果插在工具定义前面。

**正确的分层布局**：

```text
[1. 静态 System Instructions]         <- 跨所有用户共享，命中缓存
[2. 按名称字典序固定的 Tool Schemas]    <- 避免动态增删导致前缀漂移
[3. 稳定的仓库/组织规范文档]            <- 同租户/同项目共享
----------- Cache Breakpoint -----------
[4. 滚动里程碑摘要（Compaction 后更新）] <- 仅在压缩节点变化
[5. 本轮注入的用户 Memory 与 RAG 证据]  <- 动态区，放缓存断点之后
[6. 最近 k 轮对话与工具观察结果]         <- 仅尾部追加（append-only）
```

量化收益示例：假设静态前缀 8,000 Token，单次多轮任务 10 步，输入单价 2.0 USD / 1M Token，缓存命中折扣 85%（即 0.3 USD / 1M Token）。未命中缓存时仅前缀重复计费为 0.16 USD / 任务；稳定前缀命中后降至 0.0376 USD / 任务，前缀输入成本下降 **76.5%**，TTFT 同步大幅降低。

**Prefix Cache 失活高频排查表**：

| 常见破坏源 | 为何击穿缓存 | 修复做法 |
| :--- | :--- | :--- |
| System Prompt 顶部写 `now()` 秒级时间 | 每秒都变化，第 1 个 block 即不匹配 | 改为按「日」粒度或移到最后一条 user 消息元数据 |
| 工具列表按哈希表无序序列化 | Python/JS 字典顺序抖动导致 JSON 字节不同 | 启动时按 `tool.name` 排序并冻结 Schema 字节串 |
| 按轮次动态增删 MCP 工具 | 中间删除 1 个工具，后续全部工具与历史失效 | 保持核心工具集合稳定；扩展能力通过 tool search 按需加载 |
| 改写早期历史消息（非 append-only） | 改动第 2 轮消息导致第 3-10 轮前缀全失活 | 仅在达到压缩水位时批量重建，平时严格尾部追加 |
| 在系统指令中混入 `user_id` / `trace_id` | 跨用户完全无法共享静态前缀缓存 | 把租户与追踪标识移至 HTTP header 或断点后字段 |

### 3.2 工具输出截断与指针外置（Write / Offload）

切勿把 50 KB 原始 API JSON、3,000 行单元测试日志或整页 HTML 直接塞回 `tool` 消息。正确做法是将完整内容写入会话级 artifact 存储，只把**紧凑摘要 + 统计信息 + 外部句柄**返回给模型；若模型确实需要某几行，再调用 `read_artifact(path, offset, limit)` 精确读取。

```python
from pathlib import Path
import hashlib

def externalize_tool_output(
    raw_text: str,
    artifact_dir: Path,
    tool_name: str,
    threshold_chars: int = 2400,
    head_chars: int = 800,
    tail_chars: int = 600,
) -> str:
    """超长工具输出落盘外置，窗口内仅保留首尾高信号片段与句柄。"""
    if len(raw_text) <= threshold_chars:
        return raw_text

    artifact_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()[:10]
    path = artifact_dir / f"{tool_name}_{digest}.log"
    path.write_text(raw_text, encoding="utf-8")

    line_count = raw_text.count("\n") + 1
    omitted = len(raw_text) - head_chars - tail_chars
    return (
        f"[TOOL_OUTPUT_EXTERNALIZED] tool={tool_name} chars={len(raw_text)} "
        f"lines={line_count} artifact_path={path}\n"
        f"--- HEAD ---\n{raw_text[:head_chars]}\n"
        f"... ({omitted} chars omitted; call read_artifact with line range if needed) ...\n"
        f"--- TAIL ---\n{raw_text[-tail_chars:]}"
    )
```

### 3.3 压缩策略与结构化笔记（Compress）

当上下文 Token 触及软水位（如预算的 70%-75%）时启动分层压缩，触及硬水位（85%）时强制截断归档：

1. **Tool Result Clearing（轻量优先）**：先将 3 轮以前的大体积工具返回值替换为单行占位摘要（保留工具名、参数、关键结论与 `artifact_path`），往往无需调用 LLM 就能释放 40%-60% 空间。
2. **结构化里程碑压缩（Rolling Compaction）**：将早期多轮对话折叠为固定 Schema 的状态摘要，明确区分以下槽位：
   - `goal`：原始用户目标与硬约束（禁止被改写漂移）。
   - `verified_facts`：已通过工具/证据证实的事实及来源引用。
   - `decisions`：已拍板方案与被否决选项（防止反复重踩旧坑）。
   - `artifacts`：已修改文件、生成物路径与关键 ID。
   - `open_questions`：尚未解决的阻塞项与下一步计划。
3. **双轨存储铁律**：**无损原始事件日志（Raw Event Log）必须始终保留在窗口之外**（如 append-only JSONL 或数据库表）。窗口内摘要是可重建的「物化视图」，绝不是唯一真相源；且避免把「摘要的摘要的摘要」无限递归（会引发传话失真），应保留原始 `goal` 与关键 `verified_facts` 锚点。

```python
from dataclasses import dataclass, field
from typing import Any

@dataclass
class CompactionPolicy:
    budget_tokens: int = 32000
    soft_ratio: float = 0.72    # 先清理老旧工具原文
    hard_ratio: float = 0.85    # 触发结构化里程碑压缩
    keep_recent_turns: int = 4  # 保留最近 4 条消息原文

def estimate_tokens(messages: list[dict[str, Any]]) -> int:
    """粗粒度离线估算（中英混合按 2.5 字符约 1 Token），生产建议使用对应 tokenizer。"""
    return sum(max(1, int(len(str(m.get("content", ""))) / 2.5)) for m in messages)

def clear_stale_tool_results(messages: list[dict[str, Any]], keep_recent: int) -> list[dict[str, Any]]:
    cutoff = max(0, len(messages) - keep_recent)
    compacted: list[dict[str, Any]] = []
    for idx, msg in enumerate(messages):
        if idx < cutoff and msg.get("role") == "tool" and len(str(msg.get("content", ""))) > 400:
            tool_name = msg.get("name", "unknown")
            artifact = msg.get("artifact_path", "raw_event_log")
            compacted.append({
                **msg,
                "content": f"[CLEARED_TOOL_RESULT] tool={tool_name} ref={artifact}",
            })
        else:
            compacted.append(msg)
    return compacted

def maybe_compact(messages: list[dict[str, Any]], policy: CompactionPolicy, summarize_fn) -> list[dict[str, Any]]:
    used = estimate_tokens(messages)
    if used < int(policy.budget_tokens * policy.soft_ratio):
        return messages

    # 第一档：零 LLM 成本，清理早期大体积工具返回值
    trimmed = clear_stale_tool_results(messages, policy.keep_recent_turns)
    if estimate_tokens(trimmed) < int(policy.budget_tokens * policy.hard_ratio):
        return trimmed

    # 第二档：保留 system 与最近 k 条，将中段折叠为结构化里程碑摘要
    head = [m for m in trimmed if m.get("role") == "system"]
    body = [m for m in trimmed if m.get("role") != "system"]
    old_part, recent_part = body[:-policy.keep_recent_turns], body[-policy.keep_recent_turns:]
    milestone = summarize_fn(old_part)  # 返回 goal / verified_facts / decisions / open_questions JSON
    return head + [{"role": "assistant", "content": f"[MILESTONE_SUMMARY]\n{milestone}"}] + recent_part
```

结构化里程碑快照建议采用固定 JSON 结构，避免散文式摘要遗漏关键 ID：

```json
{
  "goal": "定位支付回调偶发 502 并补齐幂等测试（不得修改对外接口签名）",
  "verified_facts": [
    {"fact": "连接池上限为 10，高峰期 wait_timeout 触发 502", "ref": "logs/prod_0615.log:412"}
  ],
  "decisions": [
    {"choice": "将连接池调至 30 并加请求级去重键", "rejected": "放宽网关超时到 60 s"}
  ],
  "artifacts": ["src/payment/webhook.py", "tests/test_webhook_idempotency.py"],
  "open_questions": ["待确认灰度集群数据库连接数配额"]
}
```

### 3.4 子 Agent 上下文隔离（Isolate）

当主 Agent 需要调研「仓库里所有鉴权中间件如何处理过期 Token」时，探索过程可能触发 15 次 `grep` 与 12 次文件读取，消耗 45,000 Token 噪声，而最终有效结论只有 5 条 `file:line` 引用。

将这类高扇出探索派发给**独立上下文窗口的子 Agent（Subagent）**。子 Agent 在自己的临时窗口内完成试错、筛选与交叉核验，结束后仅向主 Agent 返回 300-600 Token 的结构化结论摘要，临时噪声随子窗口直接销毁。

## 4. 四向数据边界：别把所有东西都塞进 Memory

生产架构中最常见的混乱，是把对话历史、任务状态、企业知识库与用户记忆混为一谈。下表给出严格的四向边界：

| 维度 | Session Context（会话上下文） | Task State（任务状态） | Organizational Knowledge（组织知识） | User Memory（用户记忆） |
| :--- | :--- | :--- | :--- | :--- |
| 定义 | 当前会话窗口内的活跃消息与观察 | 单个长任务的检查点、步骤与产物 | 面向团队/租户共享的权威文档与数据 | 跨会话持久化的个体偏好、经历与规则 |
| 生命周期 | 分钟到小时（随会话结束销毁） | 秒到天（随任务完结归档） | 长期（随文档版本演进与废止） | 跨会话（可过期、可更正、可遗忘） |
| 权威真相源 | 否（原始事件日志的投影） | 是（驱动断点续跑与幂等） | 是（外部权威库，走 RAG/API） | 受治理的辅助画像（不得覆盖业务主库） |
| 隔离粒度 | `session_id` | `run_id` / `workflow_id` | `tenant_id` + `acl_groups` | `tenant_id` + `subject_id` + `scope` |
| 存储介质 | 内存 / Redis / JSONL Log | PostgreSQL / Temporal 状态库 | 搜索引擎 + 向量库 + 关系库 | 关系主库 + 向量索引（带 tombstone） |
| 典型反模式 | 当永久存储、永不压缩 | 只放 Prompt 文本不落库 | 塞进用户个人记忆或微调权重 | 存全量聊天记录、存密码/实时余额 |

在 **User Memory** 内部，按认知类型通常细分为三类：
- **Semantic Memory（语义记忆）**：稳定的事实与偏好（如「默认输出 Python 3.12」「回复优先给结论和表格」）。
- **Episodic Memory（情景记忆）**：带时间与上下文的历史交互结果（如「2026-05 上线支付网关时曾因连接池耗尽回滚」）。
- **Procedural Memory（程序性记忆）**：经过验证的操作习惯与纠偏规则（如「发周报前先按 P0/P1 聚合 Jira 阻塞项」）。

## 5. 用户记忆控制面（User Memory Control Plane）

把用户记忆做成「后台偷偷抽几句话塞进向量库」在企业产品中极易引发隐私投诉、记忆污染与合规事故。生产级记忆系统必须作为**独立控制面**建设。

### 5.1 规范化记忆 Schema

每一条持久记忆都应具备可审计、可过期、可撤回的结构化字段：

```python
from dataclasses import dataclass
from typing import Literal, Optional

@dataclass(frozen=True)
class MemoryRecord:
    memory_id: str                  # 全局唯一主键
    subject_id: str                 # 记忆归属主体（最终用户/客户）
    tenant_id: str                  # 租户隔离边界
    scope: Literal["global", "workspace", "project", "app"]
    kind: Literal["semantic", "episodic", "procedural"]
    content: str                    # 简洁规范化陈述（单条原子事实）
    source: Literal["explicit_user", "confirmed_suggestion", "auto_extract"]
    consent: Literal["granted", "implicit_policy", "revoked"]
    confidence: float               # 0.0 - 1.0，自动抽取需达阈值才生效
    status: Literal["active", "pending", "superseded", "deleted"]
    expires_at: Optional[str]       # ISO-8601，临时偏好必须设 TTL
    supersedes_id: Optional[str] = None
    actor_id: Optional[str] = None  # 写入操作者（区分本人 vs 客服代操作）
```

### 5.2 三档写入门禁与冲突裁决

| 写入模式 | 触发方式 | 准入门槛 | 适用记忆类型 |
| :--- | :--- | :--- | :--- |
| Explicit（显式写入） | 用户明确指令「记住：以后 SQL 用 PostgreSQL 方言」 | 直接写入 `status=active`，`confidence=1.0` | 格式偏好、称呼、长期工作约束 |
| Suggested（建议确认） | 模型识别出潜在长期偏好，在 UI 弹出卡片待确认 | 先写 `status=pending`，用户点击确认后转 `active` | 跨项目流程规范、重要个人背景 |
| Auto-write（自动抽取） | 会话结束后离线异步抽取 | 严格低敏白名单 + `confidence >= 0.85` + 去重检查 | 轻量交互习惯、非敏感情景摘要 |

**硬性禁写清单**：严禁自动写入凭证、银行卡号、健康/政治/宗教等高敏属性、实时易变业务状态（库存、余额、工单当前状态）以及未经用户证实的情绪揣测。

**冲突裁决（版本化而非静默覆盖）**：当用户从「我常驻上海」变更为「我下月搬到深圳」时，新建一条 `active` 记录并设置 `supersedes_id` 指向旧记录，同时将旧记录状态更新为 `superseded`。这样检索层默认只读 `status = 'active'`，既避免了新旧两条事实同时注入引发矛盾，又保留了可审计与可回滚的历史轨迹。

### 5.3 用户 CRUD 与 Tombstone 删除传播

完整的用户主权接口必须支持四项原子操作：**remember（写入）、view（透明查看）、correct（更正）与 forget（遗忘删除）**。

当用户触发 `forget(memory_id)` 或撤回 `consent` 时，必须执行**tombstone（墓碑）删除传播**：
1. 关系主库立即将记录置为 `deleted` 并写入 `tombstone_at`（或按 GDPR 要求物理擦除正文，仅留脱敏审计哈希）。
2. 同步/近实时从向量索引与 BM25 索引移除对应 `memory_id`，并在检索返回前做主库 `status == 'active'` 复核。
3. 失效关联该 `subject_id` 的 **Semantic Cache** 与会话热缓存条目，防止「删了记忆但缓存还在复述」。
4. 登记异步清理任务，防止离线备份恢复或增量回放把已删记忆重新复活（zombie resurrection）。

```text
User: forget(memory_id)
        |
        v
[Memory Control API] --1. 事务置 deleted + 写 tombstone--> [Primary SQL DB]
        |                                                       |
        +--2. 同步/队列删除向量与倒排条目---------------------> [Vector / BM25 Index]
        +--3. 按 subject_id 失效响应缓存----------------------> [Semantic Cache / Redis]
        +--4. 写入脱敏审计事件（actor_id, acting_for, ts）----> [Immutable Audit Log]
        +--5. 写入墓碑黑名单（阻止离线回放复活）---------------> [Backfill Exclusion Table]
```

**记忆召回注入 SQL 约束模板**（默认只召回有效、未过期、已授权记录，并限制最大注入条数防止噪声挤爆窗口）：

```sql
SELECT memory_id, kind, content, updated_at, source
FROM user_memories
WHERE tenant_id = $1
  AND subject_id = $2
  AND status = 'active'
  AND consent IN ('granted', 'implicit_policy')
  AND (expires_at IS NULL OR expires_at > NOW())
ORDER BY embedding <=> $3::vector
LIMIT 6;
```

注入 Prompt 时建议显式包裹标签并附带 `updated_at` 与优先级声明：「以下为用户历史偏好参考，若与本轮用户明确要求或权威业务 API 返回冲突，**一律以本轮指令与业务 API 为准**」。

### 5.4 共享设备与代客场景（`acting_for` 隔离）

在家庭共享平板、门店终端或 B2B 客服工单系统中，**操作者（`actor_id`）与归属主体（`subject_id`）并不相同**：
- **共享设备 / 未登录态**：默认关闭跨会话个人记忆读写，或强制按显式切换的 profile 隔离。
- **客服代客操作**：请求上下文必须显式区分 `actor_id = agent_007` 与 `acting_for = customer_8821`。客服本人的回复风格偏好（读 `actor_id`）与客户的历史投诉记忆（读 `acting_for`）严格分槽加载；代客会话默认禁止把客服临时口吻自动写入客户长期记忆，所有变更审计同时记录 `actor_id` 与 `acting_for`。

## 6. 跨会话记忆评估：LongMemEval

验证记忆系统不能只测「上一轮说了名字，这一轮记不记得」。**LongMemEval** 等跨会话基准围绕 5 项贴近真实生产的维度评测记忆管线：

| 评测维度 | 核心考察点 | 常见失败模式 |
| :--- | :--- | :--- |
| 单会话信息抽取 | 从数十轮历史噪声中精准捞出单个偏好或事实 | 向量召回被高频寒暄淹没 |
| 多会话跨度推理 | 综合 A、B 两次独立会话的碎片得出结论 | 只取 Top-1 记忆导致证据不全 |
| 时间更新（Temporal Updates） | 偏好或住址发生 2-3 次变更后，仅回答最新有效状态 | 新旧记忆同分召回，模型答出过期值 |
| 跨会话一致性 | 长期保持既定约束而不随新话题退化 | 未命中触发词导致记忆漏注入 |
| 拒答 / 弃权（Abstention） | 询问从未发生或已被用户遗忘的信息时诚实说明不知道 | 强行关联相似记忆编造虚假经历 |

**上线前建议设置的记忆 Evaluation Gate**：
- 跨租户 / 跨主体记忆泄漏率：**0.0%**（确定性集成测试强门禁）。
- `forget` 删除后过期记忆复现率：**0.0%**（含 Semantic Cache 校验）。
- Temporal Update 最新事实准确率：`>= 90%`（对比新旧版本冲突样本集）。
- Abstention 误编造率：`<= 5%`。

## 7. 延伸阅读（Reference Vault）

- [上下文工程深度指南](/agent/context-engineering)
- [Agent 记忆架构与实现](/agent/agent-memory)
- [Agentic Prompting 与指令分层](/prompt/agentic-prompting)
- [Agent 上下文与记忆治理面试专题](/interview/agent-context-memory-governance)
- [LLM 用户记忆与个性化控制面架构](/interview/llm-user-memory-personalization-control-plane)

## 8. 高频面试追问

1. **模型上下文窗口都已经到 1M Token 了，为什么还需要做 Context Engineering 和 RAG？**
   回答要点：大窗口解决的是「能装下」，不解决「注意力信噪比」「延迟成本」和「权限更新」。1M 窗口堆满噪声会触发 **Context Rot**（注意力稀释、过时信息干扰、U 型位置偏差），且每次多轮迭代重放巨量前缀会导致 TTFT 与成本暴增。此外，权限变更与实时数据仍需通过 RAG/工具按需精确筛选。

2. **线上 Agent 的 Prompt Caching 命中率只有 8%，你如何快速排查并拉高到 80% 以上？**
   回答要点：抓两条连续轮次的实际 HTTP 请求体做逐字符 diff，找到第一个出现差异的字节位置。最常见元凶包括：System Prompt 顶部注入秒级时间戳或 `request_id`、JSON 序列化 tool definitions 未固定键序或动态增删工具、把每轮变化的 RAG 证据或记忆放在了静态指令前面、以及每轮都改写历史消息（破坏 append-only）。

3. **为什么不能把上下文压缩摘要直接覆盖原始会话记录？**
   回答要点：摘要是有损压缩，多次「摘要套摘要」会丢失精确 ID、报错行号、被否决方案与合规证据，导致传话失真且无法做事故审计与离线回放。正确做法是保留窗口外的无损 append-only 原始事件日志作为真相源，窗口内仅维护带固定 Schema 的物化摘要视图，必要时允许 Agent 按 `artifact_path` 或事件 ID 回查原文。

4. **用户点击「忘掉这条记忆」后，为什么隔天对话里模型又提起了这件事？**
   回答要点：通常发生了删除传播断链或僵尸复活。常见漏点有四个：只删了关系库没删向量索引、只软删但检索 SQL 漏写 `status = 'active'`、**Semantic Cache** 里仍缓存着带旧记忆的回答、或者离线批处理任务把旧会话日志重新跑了一遍自动抽取。必须通过 tombstone 机制串联主库、索引、缓存与回放任务。

5. **客服使用 AI 助手代客处理工单时，记忆系统应如何设计隔离边界？**
   回答要点：严格拆分 `actor_id`（客服）与 `acting_for`（客户 `subject_id`）及 `tenant_id`。客服的语言习惯与快捷键规则按 `actor_id` 读写；客户的合同约束与历史问题按 `acting_for` 读取；代客模式下关闭自动把会话内容写入客户记忆，如确需补充客户备注须走 `Suggested` 显式确认，并在审计日志中同时落盘两个主体 ID。
