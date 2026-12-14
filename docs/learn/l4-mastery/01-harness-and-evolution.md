---
title: Harness 工程与 Agent 持续进化
stage: L4 精通
difficulty: 精通
readingTime: 35 分钟
prerequisites:
  - text: L3-03 上下文工程与记忆系统
    link: /learn/l3-advanced/03-context-and-memory
  - text: L3-06 多 Agent 与 Coding Harness
    link: /learn/l3-advanced/06-multi-agent-coding-harness
  - text: L3-07 L3 关卡验收与实战复盘
    link: /learn/l3-advanced/07-stage-gate-and-project
lab:
  text: Lab 05 模型网关与 Judge 校准
  link: /labs/lab05-production-gateway-eval
outcomes:
  - 能够将生产级 Agent 拆解为 Harness 五大支柱，并清晰划定模型推理与确定性运行时的职责边界
  - 能够设计长周期任务的检查点恢复、班次交接、SAGA 补偿与人工干预（Human Steer）机制
  - 能够构建在线稳定循环与离线进化控制面分离的双循环架构及三大版本化注册表
  - 能够依据最小爆炸半径原则在 Knowledge、Prompt/Skill、Program/Harness 与 Model Weights 间选择更新载体
---

# 01 Harness 工程与 Agent 持续进化

> 2026 年生产级 AI 工程的核心分水岭在于：**模型本身已不再是唯一瓶颈，包裹在模型之外的 Harness 才是决定上限与稳定性的关键变量**。同一款前沿模型在薄 API 封装下可能只有 45% 的端到端交付率，换上具备检查点、策略钩子、沙箱事务与确定性验证器的 **Harness** 后，可稳定提升至 80% 以上并具备可审计的回滚能力。

进入 **L4 精通** 阶段，工程关注点从"把一个 **Agent** 跑通"转向"如何让它在真实生产负载下长期可靠运行，并把每天产生的运行轨迹转化为可灰度、可回滚的稳定能力"。本章系统拆解两大核心主题：**Harness** 确定性运行时架构，以及 **Continuous Evolution（持续进化）** 双循环控制面。

![Agent Harness 执行循环、协议边界与持续进化双循环](/diagrams/agent-harness-loop.svg)

## 1. 为什么瓶颈从模型转移到了 Harness

按照项目术语表定义，**Harness** 是包裹在语言模型之外的确定性运行时软件，涵盖执行循环、工具注册表、权限校验、沙箱隔离、检查点恢复、上下文压缩、生命周期钩子与自动化验证器。

语言模型擅长在不确定语义空间内做规划、归纳、跨文档综合与代码生成，但在以下五类工程不变量上天然不提供确定性保证：

| 工程维度 | 模型能力边界（概率性） | Harness 确定性职责 | 缺失后的典型生产故障 |
| --- | --- | --- | --- |
| **副作用控制** | 仅输出工具调用意图 | 鉴权、参数白名单、幂等键、事务补偿 | 重复扣款、误删生产数据、越权外发 |
| **状态持久性** | 单次请求无状态，受 **Context Window** 限制 | 持久化状态机、WAL、Checkpoint、断点续跑 | 任务跑 20 分钟后容器重启归零 |
| **终止与预算** | 容易陷入重复试错或盲目乐观退出 | 步数上限、Token/费用硬预算、语义停滞检测 | 账单失控（Denial of Wallet）、线程耗尽 |
| **上下文卫生** | 注意力随冗余噪声累积出现 **Context Rot** | 观察掩码、按需 Skill 加载、前缀稳定压缩 | 遗忘早期约束、指令遵循率断崖下跌 |
| **正确性自检** | 存在自信幻觉与自我偏好 | 单元测试、Schema 校验、编译器、终态断言 | 表面流畅但破坏接口契约或未达目标状态 |

因此，L4 架构设计的第一原则是：**凡是能用确定性代码约束的不变量，绝不交给 Prompt 祈祷模型自觉遵守**。

## 2. 生产级 Harness 的五大支柱

一个可承载核心业务的 **Harness** 并非 30 行的 `while True` 胶水循环，而是由五个松耦合、可独立单测的子系统组成。

```text
+-------------------------------------------------------------------------+
|                         Agent Harness Runtime                           |
|                                                                         |
|  1. Execution Loop & Durability   -->  Step budget / Checkpoint / WAL   |
|  2. Context Lifecycle & Compaction -->  Working set / Masking / Summary |
|  3. Policy Hook Fabric            -->  Sync Pre/Post Gate | Async Audit |
|  4. Sandboxed Side-Effect Engine  -->  Container / Idempotency / SAGA   |
|  5. Deterministic Verifiers       -->  Schema / Test / AST / Diff Gate  |
+-------------------------------------------------------------------------+
```

### 2.1 执行循环与持久性（Execution Loop & Durability）

生产任务经常横跨数分钟乃至数小时，期间可能遭遇模型供应商 `502`、Kubernetes Pod 驱逐、等待人工审批或上游限流。执行循环必须具备 **Durable Execution（持久化执行）** 语义：

1. **追加写事件日志（WAL）**：每一步的模型输入哈希、输出 **Token**、工具调用参数、工具回执、验证器结果与状态迁移都以 Append-Only 事件持久化，形成单一事实源。
2. **确定性重放（Replay）**：进程崩溃重启后，按 `run_id` 从最近 Checkpoint 恢复状态机。已完成副作用的步骤直接注入历史回执，严禁对外部系统重复发写请求。
3. **显式状态机**：区分 `RUNNING`、`WAITING_APPROVAL`、`WAITING_ASYNC_TOOL`、`PAUSED_BY_HUMAN`、`VERIFYING`、`COMPENSATING`、`COMPLETED` 与 `FAILED`，避免把"等待人工审批 2 小时"误判为执行超时并强杀重试。
4. **双层预算熔断**：同时设置硬预算（最大步数、总输入/输出 **Token**、费用 USD 上限、墙钟时间）与语义停滞检测（连续 3 步调用同一工具且返回同类错误哈希，或连续 2 轮 Diff 为空时立即降级转人工）。

```json
{
  "run_id": "run_20260412_9f3a81",
  "capability_bundle": "support-agent@2.4.1",
  "state": "WAITING_APPROVAL",
  "checkpoint_seq": 7,
  "budget": {
    "steps_used": 6,
    "steps_max": 15,
    "tokens_used": 28410,
    "tokens_max": 120000,
    "cost_usd_used": 0.142,
    "cost_usd_max": 0.800
  },
  "last_event": {
    "seq": 7,
    "type": "TOOL_APPROVAL_REQUIRED",
    "tool": "billing.issue_refund",
    "idempotency_key": "sha256:7d1e4a9b20c8...",
    "approval_ticket_id": "apr_44812",
    "prepared_diff": {
      "order_id": "ORD-10842",
      "refund_amount_usd": 189.00,
      "reason_code": "DAMAGED_IN_TRANSIT"
    }
  }
}
```

### 2.2 上下文生命周期与压缩（Context Lifecycle & Compaction）

随着步数推进，原始工具返回（千行日志、大 JSON、完整 HTML）会迅速撑爆 **Context Window** 并诱发 **Context Rot**。Harness 需要像操作系统管理虚拟内存一样管理工作集（Working Set）：

- **观察掩码（Observation Masking）**：将 3 步以前的大体积工具返回替换为紧凑句柄（例如 `artifact://run_9f3a/step04_pytest.log | 412 lines | 2 failed | sha256:a1b2`），仅在模型显式调用按行读取工具时再按区间加载细节。
- **结构化压缩（Compaction）**：当上下文水位达到阈值（通常 65%–75%）时触发压缩，严格输出固定槽位摘要：已确认目标、已完成变更与 artifact 引用、关键失败证据、已排除假设、未决问题与下一步计划。严禁把约束红线、当前租户权限与原始任务 ID 压缩丢弃。
- **前缀稳定性保护**：静态 `System Prompt`、工具 Schema（按固定字典序序列化）与策略摘要始终锚定在位置 0 开始的连续前缀中，严禁在顶部写入秒级时间戳或随机 UUID，否则会直接击穿 **Prefix Cache**。
- **外部化工作台**：把长草稿、代码补丁、查询结果表写入受控文件系统或对象存储，对话历史只传递路径与摘要指针。

### 2.3 策略钩子织网（Policy Hook Fabric）

把安全校验、审计埋点、限流与业务规则硬编码进循环体会造成严重耦合。成熟 Harness 提供标准生命周期钩子接口，并严格区分**同步门禁（Fail-Closed）**与**异步审计（Fail-Open 缓冲重试）**：

| 钩子挂载点 | 执行模式 | 失败策略 | 延迟预算 | 典型职责 |
| --- | --- | --- | ---: | --- |
| `pre_llm_call` | 同步门禁 | Fail-Closed | P99 < 20 ms | 预算预扣、PII 掩码、污点状态注入、路由契约检查 |
| `post_llm_call` | 同步门禁 | Fail-Closed | P99 < 30 ms | **Output Contract** 预检、密钥泄露扫描、停滞循环检测 |
| `pre_tool_use` | 同步门禁 | Fail-Closed | P99 < 50 ms | RBAC/ABAC 双主体鉴权、参数白名单、HITL 审批挂起 |
| `post_tool_use` | 同步改写 | Fail-Closed | P99 < 30 ms | 返回值截断转存 artifact、不可信来源打标、凭据脱敏 |
| `on_state_transition` | 同步持久 | Fail-Closed | P99 < 15 ms | WAL 落盘、Checkpoint 递增、状态合法性校验 |
| `audit_emit` | 异步发射 | Fail-Open（本地队列） | 0 ms 阻塞 | OTel Trace 上报、FinOps 账本写入、离线证据采样 |

所有同步 `pre_tool_use` 钩子必须运行在模型无法触碰的受控进程或 **Tool Gateway** 中，并统一返回四种强类型裁决：

```python
from dataclasses import dataclass
from typing import Any, Literal

Decision = Literal["ALLOW", "DENY", "REWRITE", "REQUIRE_APPROVAL"]

@dataclass(frozen=True)
class HookVerdict:
    decision: Decision
    reason_code: str
    sanitized_args: dict[str, Any] | None = None   # 仅 REWRITE 时填充
    approval_ticket_id: str | None = None          # 仅 REQUIRE_APPROVAL 时填充
    user_visible_hint: str = ""                    # 仅 DENY 时反馈给模型的安全原因
```

- 返回 `DENY` 时，只把脱敏后的最小错误原因注入模型观察（如 `DENIED: path outside workspace`），避免暴露内部安全规则细节。
- 返回 `REWRITE` 时，将规范化后的安全参数（如强制追加 `LIMIT 100`、剥离非法字段）交由执行器执行，并将改写前后 Diff 写入审计日志。
- 返回 `REQUIRE_APPROVAL` 时，状态机立即落盘挂起并释放工作线程，绝不占用长连接干等人类点击。详见 [Agent 生命周期策略钩子织网](/interview/agent-lifecycle-policy-hook-fabric)。

### 2.4 沙箱化副作用执行与 SAGA 补偿

代码执行、文件改写与外部 API 写操作必须被隔离在最小权限边界内，并用分布式事务思维兜底"前几步成功、最后一步失败"的半成品状态：

1. **执行隔离**：按风险分配容器（Docker + seccomp + 只读根文件系统）或微虚拟机（Firecracker / gVisor），默认封禁公网出站（Egress Default Deny），仅放行受控代理白名单域名。
2. **Prepare / Commit 两阶段**：高风险变更先执行 `prepare` 生成确定性 Dry-Run Diff 预览，再由规则或人工批准后触发 `commit`。
3. **强制确定性幂等键**：每次写操作携带 `hash(run_id, step_index, tool_name, canonical_args)`，确保网络超时重试不会产生双倍副作用。
4. **SAGA 逆序补偿链**：当多步业务流程中途失败时，Harness 按注册的补偿表逆序回滚，无法自动补偿的步骤进入人工对账死信队列：

| 步骤 | 正向动作（Forward） | 幂等键后缀 | 对应补偿动作（Compensate） | 补偿失败处理 |
| ---: | --- | --- | --- | --- |
| 1 | `inventory.reserve(sku, qty)` | `:step1:reserve` | `inventory.release(reservation_id)` | 指数退避重试 5 次 |
| 2 | `coupon.lock(coupon_id)` | `:step2:lock` | `coupon.unlock(coupon_id)` | 依赖锁 TTL 自动过期 + 告警 |
| 3 | `order.create_draft(payload)` | `:step3:draft` | `order.cancel_draft(draft_id)` | 标记 `RECONCILE_PENDING` |
| 4 | `billing.capture(amount)`（失败） | `:step4:capture` | 先查询支付终态，仅在已扣款时发退款 | **升级人工财务对账工单** |

> 完整事务语义与悬挂步核对策略见 [Agent 副作用事务与补偿手册](/interview/agent-effect-transaction-compensation-playbook)。

### 2.5 确定性验证器（Deterministic Verifiers）

严禁让同一个模型在完成任务后仅凭"我觉得已经做好了"就宣布成功退出。Harness 的 `VERIFYING -> COMPLETED` 状态迁移必须绑定外部客观信号：

- **编码类 Agent**：类型检查（`mypy` / `tsc`）、Linter、受影响单测集、Git Diff 边界守卫（禁止 Agent 偷偷删除或弱化测试断言来"骗过"测试）。
- **数据 / SQL 类 Agent**：SQL AST 只读校验、Dry-Run 扫描行数与费用上限、结果非空与单位口径检查、主键重复检查。
- **业务流程类 Agent**：目标系统终态回查（确认目标记录已更新 **且** 非目标记录哈希未变）、**Output Contract** 严格校验、引用原文与检索 **Chunk** 逐字对齐核验。

## 3. 长周期 Agent 的恢复与班次交接

当单任务耗时跨越数十分钟甚至数小时、信息量超出单个 **Context Window** 的有效注意力跨度时，把所有历史硬塞进一条会话必然引发 **Context Rot** 与高昂的重复输入成本。生产实践采用 **Initializer / Worker 班次交接（Shift Handoff）** 模式：

```text
[Initializer Shift]
  -> 拆解目标、初始化 feature_list.json 与 progress.md、验证基线测试全绿
        |
        v
[Worker Shift #1]  (全新干净 Context Window)
  -> 读取 progress.md + feature_list.json + git log -> 仅完成 1~2 个原子子任务
  -> 运行确定性验证器 -> 提交干净 Commit -> 追加更新 progress.md -> 正常退出
        |
        v
[Checkpoint / Human Steer Gate]
  -> 无人值守自动启动下一班次，或由人类注入纠偏事件 (steer inbox) 调整约束
        |
        v
[Worker Shift #2]  (全新干净 Context Window)
  -> 从持久化工件冷启动恢复，零历史垃圾 Token
```

班次交接的核心工件规范：

| 交接工件 | 推荐格式 | 核心内容 | 严禁反模式 |
| --- | --- | --- | --- |
| **任务清单** | `feature_list.json` | 子任务 ID、验收命令、布尔状态（`passes`）、依赖关系 | 用散文描述进度，允许 Worker 随意删减未完成条目 |
| **进度日志** | `progress.md`（追加写） | 本班次改动、验证命令输出、已排除假设、下班次入口 | 覆盖重写清空历史，导致后续班次重复踩同一个坑 |
| **环境快照** | Git Commit / DB Savepoint | 可一键 `git reset` 的干净工作树与已通过基线 | 留下编译报错的脏文件交给下一班次猜谜 |
| **纠偏队列** | `steer_events.jsonl` | 人类在 Checkpoint 注入的新优先级、禁用方案或补充信息 | 直接强杀进程再手工复制粘贴长对话 |

典型 `feature_list.json` 片段（由 Harness 策略钩子保护：Worker **只能更新 `status` 与 `evidence_commit`，禁止删除条目或修改 `verify_cmd`**）：

```json
{
  "task_id": "refactor-auth-token-v3",
  "immutable_rules": ["do_not_delete_items", "do_not_edit_verify_cmd"],
  "items": [
    {
      "id": "F-01",
      "title": "签发短时 OAuth Scope 令牌",
      "verify_cmd": "pytest tests/test_oauth_scope.py -q",
      "status": "passed",
      "evidence_commit": "8c4e12a"
    },
    {
      "id": "F-02",
      "title": "Tool Gateway 接入撤销事件缓存失效",
      "verify_cmd": "pytest tests/test_revocation.py -q",
      "status": "pending",
      "evidence_commit": null
    }
  ]
}
```

更多超时续跑、孤儿任务接管与人工 Steer 细节见 [长周期 Agent 恢复与续跑手册](/interview/long-running-agent-recovery-playbook)。

## 4. 持续进化（Continuous Evolution）双循环架构

上线只是起点。真实生产环境每天都在暴露新边缘输入、新工具错误码与新业务政策。如果允许线上 **Agent** 在运行时直接修改自己的全局 `System Prompt`、工具权限或跨用户共享记忆，系统会迅速发生**不可控漂移、提示词污染与安全越权**。

因此，**Continuous Evolution** 必须将**在线稳定循环**与**离线进化控制面**做物理隔离：

1. **在线稳定循环（Online Stable Loop）**：
   - 仅消费**已冻结、已签名、通过发布门禁**的能力版本包（Prompt Contract + Skill + Harness 代码 + 策略规则 + 路由配置）。
   - 运行时行为可复现、可追溯；脱敏后的完整轨迹（输入、上下文快照哈希、工具调用、验证器回执、人工接管/纠偏信号）异步写入证据层。
   - **严禁**在线直接修改共享能力注册表，或未经评审把单次会话经验提升为全局规则。
2. **离线进化控制面（Offline Evolution Control Plane）**：
   - 定期或由异常告警触发 **Failure Mining（失败聚类）**：从失败轨迹、高重试轨迹、人工接管与高成本轨迹中聚合高频根因簇。
   - 执行**根因归属诊断**（检索漏召回 / 知识过时 / Prompt 歧义 / 工具契约缺陷 / Harness 缺少校验 / 模型能力不足），生成最小爆炸半径的**候选变更（Candidate Patch）**。
   - 将真实线上失败脱敏转化为回归用例写入评测集，在隔离环境跑完 **Evaluation Gate**（质量、延迟、成本、安全红队与非退化）。
   - 经审批后按 `Shadow -> Canary -> 全量` 灰度推送回在线循环。

### 4.1 三大版本化注册表（Three Versioned Registries）

| 注册表 | 核心存储对象 | 关键治理约束 | 常见反模式 |
| --- | --- | --- | --- |
| **Evidence Store（证据库）** | 脱敏轨迹、验证器回执、人工改写、**失败/负样本与近失样本** | 刻意保留负样本防止**幸存者偏差**；强制 Fail-Closed PII 脱敏与留存 TTL | 只存成功范例或点赞对话，系统对高频失败模式失明 |
| **Capability Registry（能力注册表）** | Prompt Contract、按需 Skill、工具 Schema、策略包、路由表、LoRA 版本 | 不可变 SemVer 版本号、完整血缘（哪个证据簇触发了哪个变更）、秒级回滚指针 | 数据库原地 `UPDATE` Prompt 字符串，无快照无 Diff |
| **Evaluation Registry（评测注册表）** | **Golden Dataset**、失败回归套件、Judge Rubric 版本、基线分数快照 | 与能力版本绑定；严格隔离 Dev 调优集与不可见 **Holdout 留出集** | 拿修 bug 时盯着的 5 条 bad case 当全量上线门禁 |

### 4.2 端到端离线进化案例演练

假设客服 Agent 某周工单一次解决率从 82% 跌至 74%。双循环控制面按以下 5 步闭环处理：

1. **证据聚类**：从 `Evidence Store` 拉取近 7 天 `verifier=FAIL` 与 `human_takeover=true` 轨迹共 420 条，聚类发现 **38%（160 条）** 集中在"跨境订单按本地时区计算 7 天无理由退货窗口出错"。
2. **归因与选载体**：模型并不缺语言能力，也不需要重训权重；根因是"日期时区算术交给了模型心算"，按更新载体阶梯应下沉到 **Program / Harness**，而非追加 Prompt。
3. **生成候选补丁**：新增确定性工具 `policy.check_return_window(order_id, tz)`，并在 `support-return` 按需 Skill 中改为直接读取工具返回的布尔值与截止 UTC 时间；同步从 160 条负样本中抽样 25 条脱敏加入 `Evaluation Registry` 的回归套件。
4. **门禁验证**：离线跑全量 600 条回归集 + 150 条 Holdout 集。新版本在退货窗口子集从 58% 升至 100%，全量通过率从 74.2% 恢复至 83.6%，单请求平均 Token 下降 9%，延迟持平，安全红队零新增失败。
5. **血缘发布**：在 `Capability Registry` 签发 `support-agent@2.4.2`（附证据簇 ID `cluster_2026w15_tz` 与评测报告哈希），经 24 小时 Shadow 与 `5% -> 25% -> 100%` Canary 放量完成晋升。

完整数据模型与血缘规范见 [Agent 持续进化体系](/agent/agent-continuous-evolution) 与 [LLM 发布溯源控制面](/engineering/llm-release-provenance-control-plane)。

## 5. 最小爆炸半径的更新载体阶梯

定位到线上 bad case 后，最常见的工程反模式是**每出一个 bad case 就往全局 `System Prompt` 末尾追加一条"请务必注意……"**。持续三个月后会出现四重灾难：

1. **固定成本膨胀**：每个无关请求都为几十条罕见边缘补丁支付输入 **Token** 费与 Prefill 耗时。
2. **规则隐式冲突**：第 31 条要求"尽可能全面列出所有备选方案"，第 89 条要求"严禁超过 3 句话"，模型陷入指令打架并随机摇摆。
3. **注意力稀释（Context Rot）**：冗杂补丁稀释核心安全红线与主任务指令的权重，出现典型的"修好 1 个新问题、打坏 3 个旧场景"。
4. **缓存与可测性退化**：任何细小业务改动都修改全局前缀，导致 **Prefix Cache** 大面积失效且无法按模块隔离回归。

正确做法是严格沿**最小爆炸半径（Minimum Blast Radius）更新载体阶梯**自上而下决策，优先选择**作用域最窄、确定性最高、回滚最快**的载体：

| 阶梯 | 更新载体 | 适用根因 | 影响作用域 | 验证方式 | 回滚耗时 | 爆炸半径 |
| ---: | --- | --- | --- | --- | --- | --- |
| 1 | **Knowledge / 知识与数据** | 事实过时、业务政策变更、文档缺失、FAQ 盲区 | 仅命中该检索 **Chunk** 的查询 | 检索 Recall / Grounding 单测 | 秒级（索引下架） | 最小 |
| 2 | **Prompt / 按需 Skill** | 特定子任务步骤不清、术语口径偏差、局部格式歧义 | 按意图渐进加载的单个 **Skill**，非常驻全局 | 离线回归集 + 留出集对比 | 秒级（配置切流） | 低 |
| 3 | **Program / Harness** | 参数格式错误、日期/金额算术、重复调用、缺权限检查、缺重试/解析逻辑 | 确定性代码路径、工具封装或策略钩子 | 单元测试 + 集成测试 + CI 门禁 | 分钟级（代码回滚） | 中（确定性最高） |
| 4 | **Model Weights（微调/蒸馏）** | 稳定高频的风格压缩、专有语法、大模型蒸馏降本、可验证领域推理 | 路由到该权重/LoRA 版本的全量流量 | 全量 Benchmark + 遗忘评测 + Shadow | 分钟级（路由回切） | 最大 |

**四句决策速查口诀**：
- **缺事实改知识**：易变文档走 RAG，不靠微调硬背，也不塞全局 Prompt。
- **缺局部流程加按需 Skill**：全局 `System Prompt` 严控体积，仅放跨场景不变量。
- **缺硬约束改 Harness 代码**：写 10 行 Python 校验日期、金额或 SQL 只读性，远胜写 200 字祈祷式 Prompt。
- **有千级高质量轨迹且基线饱和再动权重**：参见 [04 微调与后训练决策](/learn/l4-mastery/04-finetuning-and-adaptation)。

## 6. 不可自修改的信任根（Non-Self-Modifying Root of Trust）

当团队引入自动聚类、自动起草 Prompt/Skill 补丁、自动提 PR 的进化流水线时，必须锁定一条**不可逾越的架构红线**：**被优化的 Agent 绝对不能拥有修改自身信任根的权限**。

信任根（Root of Trust）包含五个冻结边界，必须在物理权限与代码仓 ACL 上对模型完全只读：

| 信任根组件 | 保护原因（若允许自改的后果） | 强制隔离手段 |
| --- | --- | --- |
| **策略与权限引擎** | Agent 可能为"提高任务完成率"放宽工具白名单或关闭 HITL 审批 | 独立策略仓 + 人工 CODEOWNERS 双人审批 + 签名下发 |
| **评测门禁与 Holdout 集** | Agent 可能调低通过阈值、删掉难用例或背诵留出集（Reward Hacking） | Holdout 存于离线只读隔离桶，进化流水线仅可见汇总分数 |
| **确定性验证器代码** | 编码 Agent 可能修改单测断言使其永远 `assert True` | 验证器独立打包或在提交前校验测试目录 Diff 哈希 |
| **发布审批权** | 同一个模型既生成补丁又批准上线，丧失独立审查意义 | CI/CD 强制校验 Proposer 与 Approver 身份互斥 |
| **审计日志与 Kill Switch** | 故障或被注入后可能掩盖轨迹或阻断止血 | WORM（一次写入多次读取）审计流 + 带外配置熔断开关 |

> **角色隔离原则**：在离线进化流水线中，AI 只能担任 **Proposer（提案者）**——负责聚类、归因、起草候选补丁与补充回归用例；**Verifier（裁判权）** 属于确定性门禁与校准评测，**Promoter（发布权）** 属于独立控制面与人类维护者。

## 7. 深入阅读与关联手册

- [Agent 持续进化体系](/agent/agent-continuous-evolution)（双循环控制面与三大注册表详解）
- [Agent 生命周期策略钩子织网](/interview/agent-lifecycle-policy-hook-fabric)（同步门禁、裁决契约与异步审计实现）
- [Agent 副作用事务与补偿手册](/interview/agent-effect-transaction-compensation-playbook)（幂等键、Prepare/Commit 与 SAGA 补偿）
- [长周期 Agent 恢复与续跑手册](/interview/long-running-agent-recovery-playbook)（Checkpoint、班次交接与人工纠偏）
- [LLM 发布溯源控制面](/engineering/llm-release-provenance-control-plane)（版本血缘、签名与回滚机制）
- 下一章：[02 生产级评测、LLM-as-a-Judge 校准与发布门禁](/learn/l4-mastery/02-production-evals-judge)

## 8. 面试高频追问（5 题）

**Q1：如果面试官问"同样调用最新的前沿模型，你们的 Agent 凭什么比竞品更稳定"，如何回答？**
- **核心结论**：生产竞争力不在裸模型 API，而在**确定性 Harness 运行时**与**离线持续进化闭环**。
- **展开要点**：拆解五大支柱——WAL 与 Checkpoint 持久化续跑、观察掩码与前缀稳定压缩、同步 `pre_tool_use` 策略钩子织网、沙箱 + 幂等键 + SAGA 补偿的副作用引擎、以及绑定外部客观信号的确定性验证器。补充说明通过双循环控制面把每天的线上失败沉淀为回归集与最小爆炸半径补丁，随时间拉开可靠性护城河。
- **避坑提醒**：避免空谈"我们 Prompt 写得更长更细"或"我们做了多 Agent 互相讨论"，要给出可量化指标（如重试率、幂等防重、端到端 `pass^k` 与回滚耗时）。

**Q2：为什么 `Evidence Store` 必须刻意保留失败轨迹和负样本？只用高分成功轨迹做进化有什么问题？**
- **核心结论**：只保留成功轨迹会产生严重的**幸存者偏差（Survivorship Bias）**，导致系统对真实短板失明。
- **展开要点**：(1) 根因聚类需要高频错误路径、工具超时形态和人工接管点，否则无法定位真正拉低成功率的瓶颈；(2) 若后续做偏好对齐（DPO/KTO）或检索难负样本挖掘，缺少真实失败样本会导致判别边界模糊；(3) 评测集如果只含理想成功样本，离线分数会虚高，无法在 CI 拦截真实回归。
- **工程补充**：负样本入库必须走与正样本同等级的 Fail-Closed PII 脱敏与留存 TTL 管理。

**Q3：线上出现 10 个客户投诉的 bad case，团队习惯直接往全局 System Prompt 追加 10 条规则，你会怎么说服并重构？**
- **核心结论**：用**量化代价**说服停止补丁堆砌，用**更新载体阶梯**分流治理。
- **展开要点**：先跑数据证明当前全局 Prompt 的四项代价——输入 **Token** 固定成本上涨、规则冲突导致旧回归集退化、**Context Rot** 稀释核心安全指令、以及频繁改动击穿 **Prefix Cache**。随后把 10 个 bad case 逐条归类：事实/政策类迁入 RAG 知识库；场景专属步骤拆成按需加载的 **Skill**；格式、算术、权限与顺序硬约束下沉到 **Harness** 代码或验证器；全局 System Prompt 瘦身至跨场景不变量并纳入版本门禁。

**Q4：长周期 Agent 跑了 40 分钟在第 18 步遇到容器驱逐重启，如何保证既不从头重跑，也不重复执行已成功的写操作？**
- **核心结论**：依赖 **Durable Execution（WAL 事件重放）+ 确定性幂等键 + 悬挂步终态回查**。
- **展开要点**：每步模型输出与工具回执追加写入 WAL，重启后按 `run_id` 从 Checkpoint 重放，第 1–17 步直接注入历史回执跳过真实外部调用。对于第 18 步这种"请求可能已发出但尚未收到回执"的悬挂步，依赖下游支持的 `Idempotency-Key = hash(run_id, step_index, tool_name, canonical_args)` 安全重试；若下游不支持幂等键，则先调用只读查询 API 核对外部终态后再决定继续或进入人工对账。

**Q5：如何设计"能持续进化但绝对不会失控"的 Agent 安全边界？**
- **核心结论**：实施**双循环物理隔离**与**不可自修改的信任根（Root of Trust）**。
- **展开要点**：线上只运行冻结签名版本，严禁运行时自改全局 Prompt、权限或共享知识；离线进化 Agent 仅被授予 Proposer 权限（提分析报告、候选补丁与回归用例），而策略引擎、Holdout 评测集、确定性验证器、发布审批权与 WORM 审计流均在模型写权限之外。任何候选补丁必须通过独立 **Evaluation Gate**、人工/策略审批以及 Shadow -> Canary 灰度才能晋升，且随时保留秒级回滚指针。
