---
title: "多 Agent 架构与进阶规划范式：拓扑、隔离与误差放大"
stageId: l3-advanced
trackRole: deep-dive
order: 168
difficulty: 进阶
readingTime: 17 分钟
updated: "2026-12"
prerequisites:
  - text: L3-06 多 Agent 与 Coding Agent 架构
    link: /learn/l3-advanced/06-multi-agent-coding-harness
  - text: AI 工作流 vs Agent 编排边界
    link: /agent/workflow
outcomes:
  - 掌握从单 Agent 升级到多 Agent 的四条可验证工程阈值
  - 对比 Supervisor、Hierarchical、Swarm-Handoff、Debate 与 Market 五类拓扑的复杂度与失效模式
  - 用显式数学模型量化上下文隔离收益、Handoff 误差放大与 Token 消耗膨胀
---

# 多 Agent 架构与进阶规划范式：拓扑、隔离与误差放大

::: tip 对应四阶段主线与实验
关于何时该用 Workflow 而非多 Agent（含 `p^n` 复合成功率交互计算器），以及 Claude Code / Codex 式 Coding Agent Harness 深度拆解，请见 **[L3-02 Workflow vs Agent](/learn/l3-advanced/02-workflows-vs-agents)** 与 **[L3-06 多 Agent 与 Coding Agent 架构](/learn/l3-advanced/06-multi-agent-coding-harness)**。
:::

> **定位与姊妹页分工**：本文聚焦**框架内/系统内多 Agent 协作拓扑**、进阶规划范式与误差/Token 工程数学。若多个 Agent 跨团队、跨框架或跨组织协作，需升级为可发现、可授权、可追踪的协议边界，见 [A2A 协议](/agent/a2a-protocol) 与 [A2A 跨 Agent 互操作生产设计面试题](/interview/a2a-production-interoperability-qna)；若需 LangGraph 的 State/Node/Edge/Checkpoint 实操模板，见 [LangGraph 与状态图 Agent](/engineering/langgraph)；若需单链路编排模式，见 [AI 工作流 vs Agent](/agent/workflow)。

## 一、问题定义与 2025-2026 现状校准

多 Agent 系统将复杂任务拆分给多个拥有**独立 `Context Window`、专用工具集与差异化模型**的执行单元协作完成。它的工程价值并非“拟人化角色扮演（模拟公司开会）”，而是解决单 Agent 在规模扩大后暴露的四个物理瓶颈：

1. **上下文隔离（Context Isolation）**：单 Agent 在连续检索、读代码或调工具后，海量中间输出会污染主 `Context Window`，稀释注意力并破坏 `Prefix Cache`；子 Agent 在局部窗口消化噪声后只回传精炼摘要与工件引用。
2. **权限域隔离（Least Privilege）**：将“读不可信外部网页”与“写内部敏感系统”拆到不同 Agent 边界，阻断 `Lethal Trifecta`（私密数据 + 不可信输入 + 外部动作在同一上下文汇聚）。
3. **模型异构与并发（Specialization & Parallelism）**：规划用高推理模型，信息抽取/文件搜索并发派给低成本小模型，缩短端到端墙钟时间。
4. **独立演进与评测（Modularity）**：每个子 Agent 拥有独立的 `Prompt Contract`、工具 Schema 与离线 `Golden Dataset`。

**2025-2026 工程现状校准**：随着长上下文与工具选择能力提升，过去单纯为了“多写几段人设”而拆分的群聊式多 Agent 已在生产中被大量裁撤。当前主流共识是：**先榨干单 Agent + Context Engineering；出现明确上下文污染、并行收益或权限隔离需求时，优先采用轻量的“主 Agent + 受限 Sub-agent（Supervisor / 分片委托）”**，仅在必要场景引入 Handoff 或分层拓扑。

### 单 Agent 升级至多 Agent 的四条硬阈值

| 判断维度 | 保留单 Agent + Workflow | 考虑引入 Sub-agent / 多 Agent |
| --- | --- | --- |
| 挂载工具数量 | 工具 Schema 紧凑（通常 `<= 15` 个） | 跨多领域工具膨胀，单窗口工具误选率显著上升 |
| 中间观测噪声 | 工具返回精简，单次轨迹占窗口比例低 | 检索/日志/文件内容庞大，挤占主推理上下文 |
| 并发独立性 | 步骤强前后依赖，必须串行 | 存在 3 个以上互不依赖的子调研或子审查任务 |
| 安全与租户域 | 同权限域、只读或低风险动作 | 需硬隔离不可信内容解析与高危写操作凭证 |

## 二、核心机制、架构与选型对比

### 1. 五类主流多 Agent 拓扑对比

注：下表通信复杂度以 $N$ 个 Agent、$R$ 轮协作为参数；Token 放大倍数为**相对同任务单 Agent 串联基线的结构化估算区间**（详见第三节显式公式，非特定厂商基准）。

```text
Supervisor（中心调度）        Hierarchical（分层调度）        Swarm-Handoff（对等移交）
      [Supervisor]                  [Top Planner]                [Triage] --> [Billing]
     /     |      \                /             \                  ^             |
  [W1]   [W2]    [W3]          [Lead A]       [Lead B]              |             v
                                /    \         /    \            [Tech] <---- [Escalation]
                             [A1]   [A2]    [B1]   [B2]
```

| 拓扑结构 | 控制流特征 | 通信边复杂度 | 估算 Token 倍数 | 路径可控性 | 典型失效模式 | 适用场景 |
| --- | --- | ---: | ---: | --- | --- | --- |
| **Supervisor** | 中心节点拆任务、派发、汇总 | $O(N)$ | 1.3x - 2.5x | 高 | 中心节点成为瓶颈；汇总丢失细节 | 并行调研、代码多模块检索 |
| **Hierarchical** | 多层主管递归拆解与归约 | $O(N)$ | 1.8x - 4.0x | 中高 | 层级过多导致指令逐级失真与高延迟 | 超大规模代码库/跨部门复杂流程 |
| **Swarm / Handoff** | 当前 Agent 显式将控制权移交下一 Agent | $O(N)$ | 1.1x - 1.8x | 中 | 乒乓移交（A->B->A 死循环） | 多意图客服分流、阶段式状态切换 |
| **Debate / Group Chat** | 多 Agent 共享群聊历史轮流辩论 | $O(N^2)$ | 3.0x - 10.0x+ | 低 | 从众妥协、Token 随轮次平方膨胀 | 离线红蓝对抗、高价值方案评审 |
| **Market / Auction** | 任务广播，Agent 依能力/报价/置信度竞标 | $O(N)$ | 1.5x - 3.0x | 低中 | 竞价开销过高、自报置信度未校准 | 异构模型/专家池动态路由（偏前沿） |

注：**Pipeline（流水线）** 属于确定性顺序串联（如 `调研 -> 写作 -> 审校`），本质等价于带角色隔离的 Prompt Chaining，可控性最高。

### 2. 信息传递与状态共享机制

| 机制 | 传递内容 | 优点 | 风险与对策 |
| --- | --- | --- | --- |
| **共享状态 / 黑板（Shared State）** | 强类型状态对象（如 LangGraph State） | 可追踪、可 Checkpoint、减少重复拷贝 | 并行写冲突 -> 为字段定义显式 reducer |
| **结构化消息（Message Passing）** | JSON `Output Contract` + 明确状态码 | 接口边界清晰，便于跨进程/A2A 演化 | 字段版本漂移 -> 契约测试与 schema 版本号 |
| **工件引用（Artifact Ref）** | 文件路径 / 对象存储 URI + 简短摘要 | 彻底避免大文本塞爆主 `Context Window` | 引用失效 -> 绑定不可变哈希与 TTL |

### 3. 主流多 Agent 框架定位对比

| 框架 | 核心抽象 | 耐久执行 / 审批 | 适用定位 |
| --- | --- | --- | --- |
| **LangGraph** | 有状态有环图（State / Node / Edge） | 原生 Checkpoint + Interrupt | 生产级强可控多 Agent 与混合 Workflow |
| **AutoGen** | 异步事件驱动 / 可对话 Agent | 需结合外部状态存储 | 群聊协作、代码沙箱交互与研究原型 |
| **CrewAI** | Role + Task + Process | 轻量 Flows 支持 | 快速搭建角色分工式内容/调研流程 |
| **MetaGPT** | 软件公司 SOP + 标准化文档工件 | 依赖任务流水线配置 | 强模板化软件工程多角色生成 |
| **轻量 Handoff SDK** | 极简 Agent + Tool + Handoff 原语 | 依赖外部网关与状态库 | 低抽象开销的客服分流与单层委托 |

## 三、可运行代码与误差/Token 放大算例

多 Agent 争论常流于定性。下面用一段零依赖 Python 3.11 脚本，基于显式假设公式量化**单 Agent 累积窗口**、**Supervisor + 上下文隔离**与 **Group Chat 共享历史** 的 Token 消耗与复合成功率：

```python
from dataclasses import dataclass

@dataclass(frozen=True)
class SimParams:
    subtasks: int = 4          # 并行/串行子任务数 N
    base_prompt: int = 4_000   # 系统提示 + 任务目标 tokens
    tool_noise: int = 6_000    # 每个子任务拉取的原始检索/日志 tokens
    summary_out: int = 500     # 子 Agent 提炼后的结构化摘要 tokens
    step_p: float = 0.95       # 单步内部执行正确率 p
    handoff_h: float = 0.92    # 无契约自然语言移交保真度 h
    gate_d: float = 0.80       # 确定性/Schema Gate 缺陷检出率 d

def single_agent_tokens(c: SimParams) -> int:
    # 单窗口顺序拉取全部 tool_noise，每步重读此前全部历史（不含 Prefix Cache 折扣）
    total = 0
    ctx = c.base_prompt
    for _ in range(c.subtasks):
        ctx += c.tool_noise
        total += ctx + c.summary_out
    total += ctx + c.summary_out  # 最终汇总步
    return total

def supervisor_isolated_tokens(c: SimParams) -> int:
    # 1 次规划 + N 个隔离 Sub-agent 各自只看自己的 tool_noise + 1 次仅看摘要的汇总
    plan_call = c.base_prompt + 300
    worker_calls = c.subtasks * (1_500 + c.tool_noise + c.summary_out)
    synth_call = c.base_prompt + c.subtasks * c.summary_out + 800
    return plan_call + worker_calls + synth_call

def group_chat_tokens(c: SimParams, rounds: int = 3) -> int:
    # N 个 Agent 共聊 rounds 轮，每次发言后全量广播给下一位（平方级膨胀）
    total = 0
    shared = c.base_prompt + c.subtasks * c.summary_out
    for _ in range(rounds * c.subtasks):
        total += shared + 600
        shared += 600
    return total

def compound_success(c: SimParams, with_handoff: bool, with_gate: bool) -> float:
    p_eff = c.step_p
    if with_gate:
        # 检出错误后允许 1 次重试
        p_eff = c.step_p + (1.0 - c.step_p) * c.gate_d * c.step_p
    base = p_eff ** c.subtasks
    if not with_handoff:
        return base
    # N 次移交的保真度累乘；若启用结构化 Gate，假设移交保真度升至 0.985
    h_eff = 0.985 if with_gate else c.handoff_h
    return base * (h_eff ** c.subtasks)

if __name__ == "__main__":
    cfg = SimParams()
    sa = single_agent_tokens(cfg)
    sup = supervisor_isolated_tokens(cfg)
    gc = group_chat_tokens(cfg, rounds=3)
    print(f"single_agent_tokens={sa:,} | ratio=1.00x")
    print(f"supervisor_isolated={sup:,} | ratio={sup / sa:.2f}x")
    print(f"group_chat_3rounds ={gc:,} | ratio={gc / sa:.2f}x")
    print(f"P(single, no gate)          = {compound_success(cfg, False, False):.3f}")
    print(f"P(multi, raw handoff)       = {compound_success(cfg, True, False):.3f}")
    print(f"P(multi, contract + gate)   = {compound_success(cfg, True, True):.3f}")
```

### 参数化算例结果对照表（基于上述显式假设）

以 $N=4$ 个子任务、每子任务原始工具噪声 `6,000` tokens、摘要 `500` tokens、$p=0.95$、裸自然语言移交保真度 $h=0.92$、Gate 检出率 $d=0.80$ 计算：

| 方案 | 总计 Tokens（未折算缓存） | 相对单 Agent 倍数 | 主窗口峰值 Tokens | 公式推导端到端成功率 |
| --- | ---: | ---: | ---: | ---: |
| 单 Agent 累积上下文（无 Gate） | 106,500 | 1.00x | 28,000 | 81.5% |
| Supervisor + 隔离 Sub-agent（裸移交） | 43,100 | 0.40x | 6,000 | 58.4% |
| Supervisor + 隔离 Sub-agent（契约 + Gate） | 43,100 | 0.40x | 6,000 | 89.7% |
| 4-Agent Group Chat（3 轮广播） | 118,800 | 1.12x | 13,200 | 视仲裁而定 |

结论清晰：（1）**当子任务包含高噪声工具输出时，隔离 Sub-agent 反而能大幅降低主窗口峰值与总输入重读开销**（若单 Agent 命中高比例 `Prefix Cache`，实际费用差距会收窄）；（2）**若缺少结构化契约与 Gate，仅靠自然语言 Handoff 会因 $h^N$ 衰减使端到端成功率从 $81.5$% 跌至 $58.4$%**（$0.95^4 \times 0.92^4 \approx 0.584$）；（3）补齐结构化契约与校验 Gate 后，成功率反超至 $89.7$%。

## 四、生产踩坑与线上排障清单

| 线上现象 | 根因定位 | 关键观测指标 | 最小修复动作 |
| --- | --- | --- | --- |
| 结论出现“电话传话”式事实失真 | Agent 间传递长段自然语言，关键 ID/数值在多次转述中丢失 | `handoff_field_loss_rate`、引用核验失败率 | 强制结构化 `Output Contract` + 原始证据引用 `artifact_ref` |
| 两个 Agent 反复互踢任务直至超时 | Swarm-Handoff 路由条件重叠且无环路检测 | `handoff_count_per_run`、重复转移对计数 | 设置最大移交次数（如 `<= 4`）、禁止立即回传源 Agent、超时转人工 |
| Group Chat 账单异常暴涨 | 全量历史向每个 Agent 广播，Token 随 `N * R` 平方级增长 | `tokens_per_run`、`max_context_tokens` | 改用 Supervisor + 摘要归约，或限制共享窗口只保留最近 K 条 |
| 并行 Sub-agent 覆盖彼此写入结果 | 共享状态缺乏字段级 reducer 或外部资源无乐观锁 | `state_conflict_count`、版本校验失败率 | 每个 Sub-agent 写独立命名空间或使用 `append-only` 归约函数 |
| 低权限 Agent 借高权限 Agent 越权 | 委托链路丢失原始用户主体（Confused Deputy / `Lethal Trifecta`） | `privilege_escalation_alert`、`policy_deny_rate` | 全链路透传用户 `principal` 与最小范围衰减令牌（scope attenuation） |
| 线上出现幻觉但无法定位责任节点 | 日志只记录最终答案，未关联子 Agent 的 `span_id` 与模型版本 | `unattributed_error_rate` | 为每次委托签发独立 `parent_span_id -> child_run_id` 树状 Trace |

::: details 进阶深挖：进阶规划范式与 Sub-agent 委托契约
除基础 ReAct（边想边做，灵活但易短视）外，面试常考三种结构化规划范式：

| 规划范式 | 核心机制 | 优势 | 短板与适用场景 |
| --- | --- | --- | --- |
| **Plan-and-Execute** | 强模型先一次性生成 DAG/步骤清单，执行器逐步完成并按需重规划 | 全局视野好、不必每步调大模型 | 依赖初始计划质量；适合步骤较长的已知域任务 |
| **Reflexion / Self-Refine** | `执行 -> 客观评估 -> 写入反思记忆 -> 重试` | 可利用编译/测试/规则反馈显著提质 | 无客观信号时易陷入“自我安慰”；适合代码与SQL |
| **LATS（树搜索）** | ReAct + 蒙特卡洛树搜索（MCTS）探索多分支并用价值函数剪枝 | 复杂推理上限高 | 调用量成倍放大、延迟极高；仅限离线高价值决策 |

**生产级 Sub-agent 委托 JSON 契约示例**：

```json
{
  "task_id": "sub_20261204_03",
  "objective": "检索近 90 天华东区退款率异常波动的工单样本",
  "allowed_tools": ["ticket_search_readonly", "metrics_query_readonly"],
  "principal_scope": { "tenant_id": "acme", "region": "cn-east", "read_only": true },
  "budgets": { "max_steps": 6, "max_tokens": 12000, "timeout_s": 25 },
  "return_contract": "refund_anomaly_summary_v2",
  "store_raw_to": "s3://agent-artifacts/run-8821/sub-03/"
}
```
:::

## 五、延伸阅读与关联实验

- 主线课程与计算器：[L3-02 Workflow vs Agent](/learn/l3-advanced/02-workflows-vs-agents) | [L3-06 多 Agent 与 Coding Agent 架构](/learn/l3-advanced/06-multi-agent-coding-harness)
- 核心关联主题：[Agent 基础](/agent/agent-basics) | [上下文工程](/agent/context-engineering) | [A2A 协议](/agent/a2a-protocol) | [LangGraph 与状态图 Agent](/engineering/langgraph)
- 专项面试剧本：[A2A 跨 Agent 互操作生产设计](/interview/a2a-production-interoperability-qna) | [多 Agent 委托与 Handoff 剧本](/interview/multi-agent-delegation-handoff-playbook) | [多 Agent 工作区并发控制剧本](/interview/multi-agent-workspace-concurrency-playbook)

## 六、高频面试追问

**Q1：什么时候用单 Agent，什么时候必须拆成多 Agent？**
默认单 Agent。只有当工具数量膨胀导致误选率上升、中间检索/日志严重污染 `Context Window`、存在可并发的独立子任务，或需要将“处理不可信输入”与“执行敏感操作”做权限硬隔离时，才拆成多 Agent。不要为拟人化角色扮演而拆分。

**Q2：为什么很多团队把单 Agent 改成多 Agent 后，准确率反而下降了？**
核心原因是 **Handoff 误差放大**。每增加一次自然语言交接就引入一项保真度衰减因子 $h < 1$，同时子 Agent 看不到全貌容易误解约束。若没有结构化 `Output Contract`、原始证据引用与中间校验 Gate，端到端成功率会按 $p^N \cdot h^N$ 快速下跌。

**Q3：Supervisor 和 Swarm-Handoff 拓扑如何选择？**
需要全局规划、多子任务并行执行与最终综合（如调研报告、多仓库代码审计）时选 **Supervisor**；任务属于阶段式或单线切换、每次只有一个专家面向用户对话（如售前 -> 账单 -> 技术支持）且希望减少中心二次转述延迟时选 **Swarm-Handoff**。

**Q4：多 Agent 一定比单 Agent 更费 Token 吗？**
不一定。如果是 Group Chat 广播，Token 会因历史重复投递呈平方级上升；但如果是 **Supervisor + 隔离 Sub-agent** 处理高噪声检索/读文件任务，子 Agent 在局部窗口消化原始噪声后只返回精炼摘要，反而可能大幅压低主 Agent 的峰值窗口与总重读 Token（需结合 `Prefix Cache` 命中率综合算账）。

**Q5：如何防止多 Agent 陷入无限循环或乒乓移交？**
从四层封顶：全局 `max_steps` 与子 Agent `max_steps`、端到端墙钟超时与总 Token 预算、转移历史检测（禁止短窗口内重复 `A -> B -> A` 边或相同 `tool_name + args_hash`）、以及用显式状态图（如 LangGraph）约束合法可达边并设置降级人工出口。

**Q6：多 Agent 之间如何传递信息最可靠？**
优先采用 **“强类型共享状态 / JSON 契约 + 不可变工件引用（Artifact Ref）”**，避免纯自然语言转述。大段原始文档、日志和代码 diff 存对象存储或工作区文件，消息体里只传结构化结论、字段值、置信度、错误码和引用 URI。

**Q7：多 Agent 场景下如何防止“低权限 Agent 借高权限 Agent 越权”？**
严禁子 Agent 继承平台管理员全局凭证。每次委托必须携带原始调用方的 `principal` 与 **权限衰减令牌（Attenuated Token）**——子 Agent 权限只能是父 Agent 与任务所需权限的交集；所有写操作统一经 `Tool Gateway` 二次鉴权，高危动作触发人工审批。
