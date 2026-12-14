---
title: "长运行 Agent 崩溃恢复、检查点隔离与人工 Steer 实战手册"
stageId: l3-advanced
trackRole: playbook
order: 320
difficulty: 进阶
readingTime: 18 分钟
updated: "2026-12"
prerequisites:
  - text: Workflow 与 Agent 边界
    link: /learn/l3-advanced/02-workflows-vs-agents
  - text: 持久化 Agent 工作流原语
    link: /agent/durable-agent-workflows
outcomes:
  - 清晰拆解 Task、Attempt、Session 与 Effect 四层状态，区分对话续聊与业务对账恢复
  - 设计带单调 fencing token、lease TTL、幂等键与 UNKNOWN 对账状态机的检查点协议
  - 掌握带版本号的人工 Steer 抢占控制以及 Claude Code、Codex、OpenClaw 与 Hermes 恢复边界
---

# 长运行 Agent 崩溃恢复、检查点隔离与人工 Steer 实战手册

::: tip 对应主线章节
本手册对应主线学习路径 [L3-02：Workflow 与 Agent 边界](/learn/l3-advanced/02-workflows-vs-agents) 与 [L4-06：可靠性、可观测性与 FinOps](/learn/l4-mastery/06-reliability-observability-finops)，侧重生产级长任务崩溃恢复 Runbook 与面试系统设计答辩。
:::

> **定位与姊妹页分工**：[持久化 Agent 工作流](/agent/durable-agent-workflows) 系统讲解 Temporal / LangGraph 的持久化执行引擎、Replay 确定性与状态机原语；本手册聚焦生产事故视角下的崩溃恢复 Runbook、检查点 Fencing、租约过期接管、下游 Effect 对账、人工中途 Steer 与面试追问防御。后台队列编排见 [Agent 自动化与后台编排](/interview/agent-automation-orchestration-playbook)，持续授权与撤权见 [长任务 Agent 持续授权与紧急撤权](/interview/agent-continuous-authorization-playbook)，SAGA 跨系统写事务见 [Agent 外部副作用事务与补偿](/interview/agent-effect-transaction-compensation-playbook)。

## 一、问题定义与 2025-2026 现状校准（含 30 秒定调）

长运行 Agent 的工程难点不在把进程留在后台，而在客户端断开、Worker OOM、Gateway 重启或主机休眠后，控制面能否明确区分三件事：聊天记录能否续接、执行计划能否继续、外部副作用是否已经落库。2025-2026 年主流编码与通用 Agent Runtime（Claude Code Agent View、Codex Remote Threads、OpenClaw Gateway、Hermes CLI）普遍补齐了本地或云端会话持久化，但所有 Runtime 的 transcript resume 仅保证上下文续聊，无法替代业务侧 Tool Gateway 的幂等校验与下游回执对账。

**30 秒面试定调**：
我将长运行 Agent 拆为逻辑 `Task`、单次执行 `Attempt`、人机交互 `Session` 和外部副作用 `Effect` 四个一等对象。控制面只在副作用边界、工具返回、人工等待和 Worker 切换处通过 CAS 写检查点，绑定 `plan_revision`、`manifest_digest`、已验证 artifact、`lease/fence`、`idempotency_key` 与 `effect_status`。故障恢复时先抢占新租约并重检策略与审批有效期，再按下游回执决定 `continue`、`wait`、`compensate` 或冻结转人工；人工中途 Steer 必须写成带 `expected_plan_revision` 的控制命令，先吊销未开始步骤的能力凭证，再对账在途副作用，绝不靠追加聊天文本赌模型听话。

## 二、核心机制、架构与选型对比

### 2.1 四层对象模型与恢复边界

生产恢复必须把「对话线索」与「业务事实」彻底分离：transcript 只是排障线索，下游 Tool Gateway 返回的 receipt 才是事实源。

| 状态对象 | 职责边界 | 核心持久化字段 | 仅恢复该层时的盲区 |
| --- | --- | --- | --- |
| Task | 业务目标、DAG 与最终验收 | owner、plan revision、预算上限、终态 | 不含单次重试的进程上下文 |
| Attempt | 单次执行尝试与抢占隔离 | worker_id、lease_id、fencing_token、checkpoint_seq | 无法证明网络分区前发出请求的结果 |
| Session | 人机对话与上下文压缩视图 | transcript、summary、Prompt Contract 快照 | 模型历史说「已部署」不等于下游真部署 |
| Effect | 外部世界状态变更账本 | idempotency_key、resource_id、receipt、对账状态 | 无法直接还原模型推理链路 |

### 2.2 检查点边界、租约参数与对账决策矩阵

检查点不应按 token 或每次只读工具调用写入，而应锚定在不可逆副作用前、DAG 阶段完成、人工审批挂起和 Context 压缩迁移四个边界。

| 对账查询结果 | 下游真实状态判定 | 控制面标准动作 | 建议轮询上限（s） | 自动化重试上限（次） |
| --- | --- | --- | ---: | ---: |
| `NOT_STARTED` | 请求未到达或被鉴权拒绝 | 在新 fencing_token 下复用原 idempotency_key 重发 | 0 | 3 |
| `CONFIRMED` | 外部资源已成功创建或变更 | 补写 checkpoint 与 receipt，推进下一 DAG step | 0 | 0 |
| `IN_PROGRESS` | 下游异步任务仍在执行 | 挂起轮询直到终态，严禁并发重提 | 300 | 0 |
| `UNKNOWN` | 网关超时且查询接口不可用 | 立即冻结当前分支，升级人工或异步 Reconciler | 600 | 0 |
| `FAILED_COMPENSABLE` | 写入半成功或可逆业务失败 | 派生独立补偿 Task 与审批单，不在原 Attempt 静默覆盖 | 60 | 1 |

关键时间窗口基线：常规后台执行租约 TTL 设为 `60 s` 至 `180 s`，心跳间隔 `15 s`（TTL 的四分之一），检查点写入开销控制在 `20 ms` 至 `80 ms` 内。恢复状态机如下：

```text
interrupted / lease_expired
  -> RECOVERY_CANDIDATE -> verify(policy, approval, manifest_digest)
     |-- invalid / revoked -> NEEDS_HUMAN
     '-- valid -> acquire_lease(new_fence) -> reconcile_effects()
                    |-- NOT_STARTED        -> resume_step
                    |-- CONFIRMED          -> advance_next_step
                    |-- IN_PROGRESS        -> wait_with_budget
                    |-- UNKNOWN            -> freeze_for_reconciler
                    '-- FAILED_COMPENSABLE -> spawn_compensation_task
```

### 2.3 人工 Steer 控制命令与主流 Runtime 能力边界

人类在移动端发一句「先别发版，只出报告」，如果只是拼接到 Session 消息尾，无法拦住已经在队列中执行的 Worker。人工干预必须建模为带乐观锁版本号 `expected_plan_revision` 的控制指令：`PAUSE` 停止派发新 step、`CANCEL` 吊销未执行能力并发送协同取消、`REPLAN` 生成新 DAG 版本并只复用带摘要校验的 artifact、`TAKE_OVER` 强制递增 fence 令旧 Worker 失效。

| Runtime | 公开持久化与恢复面 | 明确限制与不可假设行为 | 生产控制面补齐项 |
| --- | --- | --- | --- |
| Claude Code | [Agent View](https://code.claude.com/docs/en/agent-view) 独立 supervisor 托管后台会话，终端关闭可 `attach` / `respawn` | 官方明确后台会话不穿越主机休眠或关机；删除 worktree 会丢失未合并代码 | 外部 durable ledger、Tool Gateway 幂等键、发版审批门禁 |
| Codex | [Work with Codex from anywhere](https://openai.com/index/work-with-codex-from-anywhere/) 支持跨设备查看 diff、审批与改方向，执行留在受信机 | 移动端 UI 属于控制视图，Relay 不直接持有企业级业务对账账本 | 企业统一认证、版本化 Steer 命令网关、受控凭证吊销 |
| OpenClaw | [Restart Recovery](https://docs.openclaw.ai/gateway/restart-recovery) 与 [Cron](https://docs.openclaw.ai/cli/cron) 持久化 session、job、outbound queue，含防盲目重跑安全阀 | Runtime 安全阀只保护队列不重发明显坏尾，无法查询第三方业务系统状态 | 业务侧 `idempotency_key` 查询接口与 `UNKNOWN` 人工兜底队列 |
| Hermes | [Sessions](https://hermes-agent.nousresearch.com/docs/user-guide/sessions/) 用 SQLite 存配置、Prompt 快照与 lineage，`/background` 建独立会话 | 有完整消息历史不代表工具可安全重放，后台会话不自动继承主会话锁 | 租约 fencing、artifact 摘要校验、跨步骤补偿编排 |

## 三、可运行验证脚本与配置契约

### 3.1 检查点与人工 Steer 契约样例

```yaml
checkpoint:
  task_id: task_842
  attempt_id: att_104
  sequence: 19
  state: WAITING_FOR_APPROVAL
  plan_revision: 7
  manifest_digest: sha256:9c81f4a2e0
  lease: { id: lease_23, fence: 18, ttl_seconds: 120 }
  completed:
    - { step: patch, artifact: git:worktree@abc123, digest: sha256:44de19, verified: true }
  pending:
    step: deploy_staging
    intent_digest: sha256:7b20aa
    idempotency_key: dep_task842_rev7
    approval_id: apr_390
  effects:
    - { id: ci:run/19, status: CONFIRMED }
    - { id: deploy:pending, status: UNKNOWN }
```

### 3.2 零依赖检查点 Fencing、对账与 Steer 抢占模拟器

下面这段零依赖 Python 脚本演示三类生产高危场景：网络分区后僵尸 Worker 携带旧 `fence` 写入被拒绝、下游回执 `UNKNOWN` 阻止重复发版、以及带 `expected_plan_revision` 的 `SUSPEND_AND_REPLAN` 抢占生效。

```python
from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class EffectRecord:
    idempotency_key: str
    status: str  # NOT_STARTED | IN_PROGRESS | CONFIRMED | UNKNOWN | FAILED_COMPENSABLE
    receipt_id: Optional[str] = None


@dataclass
class TaskControlPlane:
    task_id: str
    plan_revision: int = 1
    current_fence: int = 0
    active_worker: Optional[str] = None
    lease_expires_at: float = 0.0
    revoked_steps: set = field(default_factory=set)
    checkpoints: List[Dict] = field(default_factory=list)
    downstream_ledger: Dict[str, EffectRecord] = field(default_factory=dict)

    def acquire_lease(self, worker_id: str, now: float, ttl: float = 120.0) -> int:
        if self.active_worker is not None and now < self.lease_expires_at:
            raise RuntimeError(f"lease_held_by:{self.active_worker}")
        self.current_fence += 1
        self.active_worker = worker_id
        self.lease_expires_at = now + ttl
        return self.current_fence

    def write_checkpoint(self, fence: int, plan_rev: int, step: str, idem_key: str) -> str:
        if fence != self.current_fence:
            return f"REJECTED_STALE_FENCE(got={fence}, current={self.current_fence})"
        if plan_rev != self.plan_revision:
            return f"REJECTED_STALE_PLAN(got={plan_rev}, current={self.plan_revision})"
        if step in self.revoked_steps:
            return f"REJECTED_REVOKED_STEP({step})"
        self.checkpoints.append({"seq": len(self.checkpoints) + 1, "fence": fence, "step": step, "idem_key": idem_key})
        return "ACCEPTED"

    def reconcile_effect(self, idem_key: str) -> str:
        rec = self.downstream_ledger.get(idem_key, EffectRecord(idem_key, "NOT_STARTED"))
        actions = {
            "NOT_STARTED": "CONTINUE_WITH_NEW_FENCE",
            "CONFIRMED": "ADVANCE_NEXT_STEP_NO_RETRY",
            "IN_PROGRESS": "WAIT_AND_POLL",
            "UNKNOWN": "FREEZE_AND_ESCALATE_HUMAN",
            "FAILED_COMPENSABLE": "SPAWN_COMPENSATION_TASK",
        }
        return actions[rec.status]

    def apply_steer(self, expected_plan_rev: int, operation: str, revoke_steps: List[str]) -> str:
        if expected_plan_rev != self.plan_revision:
            return f"CONFLICT_REVISION(expected={expected_plan_rev}, actual={self.plan_revision})"
        self.plan_revision += 1
        self.current_fence += 1  # Invalidate in-flight worker writes immediately
        self.revoked_steps.update(revoke_steps)
        return f"STEER_APPLIED({operation}, new_rev={self.plan_revision}, new_fence={self.current_fence})"


if __name__ == "__main__":
    cp = TaskControlPlane(task_id="task_842", plan_revision=7, current_fence=17)
    fence_old = cp.acquire_lease("worker-a", now=100.0, ttl=120.0)
    assert cp.write_checkpoint(fence_old, 7, "patch", "patch_842_r7") == "ACCEPTED"

    # Simulate worker-a partition and lease expiry; worker-b takes over
    fence_new = cp.acquire_lease("worker-b", now=250.0, ttl=120.0)
    stale_res = cp.write_checkpoint(fence_old, 7, "deploy_staging", "dep_842_r7")
    assert stale_res.startswith("REJECTED_STALE_FENCE"), stale_res

    # Downstream deploy receipt is UNKNOWN -> must NOT retry
    cp.downstream_ledger["dep_842_r7"] = EffectRecord("dep_842_r7", "UNKNOWN")
    decision = cp.reconcile_effect("dep_842_r7")
    assert decision == "FREEZE_AND_ESCALATE_HUMAN", decision

    # Human issues SUSPEND_AND_REPLAN from mobile
    steer_res = cp.apply_steer(7, "SUSPEND_AND_REPLAN", ["deploy_staging", "notify_release"])
    assert "new_rev=8" in steer_res, steer_res
    post_steer = cp.write_checkpoint(fence_new, 7, "deploy_staging", "dep_842_r7")
    assert post_steer.startswith("REJECTED_STALE_FENCE"), post_steer
    print("PASS:", stale_res, "|", decision, "|", steer_res)
```

## 四、生产踩坑与线上排障清单

| 线上症状 | 根因定位 | 观测指标与日志证据 | 最小止血与根治方案 |
| --- | --- | --- | --- |
| 重启恢复后同一发版或打款执行两次 | 仅靠 transcript 判断失败并自动重跑，缺少 `idempotency_key` 与 `UNKNOWN` 冻结态 | `tool_gateway_duplicate_effect_count > 0`；两次请求的 `attempt_id` 不同但业务主键相同 | 立即冻结自动重试策略；Tool Gateway 强制要求幂等键并实现先查 receipt 再写入 |
| 网络抖动后旧 Worker 覆盖新进度或误发请求 | 仅检查租约布尔值，未在下游网关校验单调 `fencing_token` | `checkpoint_cas_conflict_rate` 升高；日志出现小 fence 晚于大 fence 到达 | 所有状态存储与外部写网关强制对比 `incoming_fence >= stored_fence`，拒绝迟到写入 |
| 人类已发「暂停部署」但 Agent 仍执行发布 | 人工干预被当成普通对话追加，未中断调度器与吊销短期能力令牌 | Steer 消息时间戳早于工具调用时间；`approval_revocation_lag_ms > 5000` | 将 Steer 升级为带 `expected_plan_revision` 的控制命令，CAS 升版并立即 revoke 令牌 |
| 前端断网刷新导致 40 分钟后台任务被误杀 | 把 SSE / WebSocket 断开直接映射为 `CANCEL` 事件 | `client_disconnect_cancel_ratio` 突增；Worker 正常无错却收 SIGTERM | 解耦连接生命周期与 Task 生命周期；客户端断线后用 `event_cursor` 重连拉快照 |
| 崩溃多次后集群容器与 git worktree 耗尽 | 缺少 Orphan Recovery 回收任务，租约过期未联动清理执行环境 | `orphan_worktree_count`、`active_lease_vs_pod_gap` 持续上升 | 独立 Janitor 按 `lease_expires_at + grace_window` 清理容器、worktree 与临时密钥 |

上线前最小检查清单：持久化四层对象而非仅存聊天记录；恢复入口强制重验 policy、approval、manifest 与 fence；`UNKNOWN` 态严禁自动重试高危写动作；定期演练主机休眠、Gateway 重启、网络分区迟到写入与过期审批四类故障注入。

::: details 进阶深挖：60 秒面试防御脚本与 90 分钟告警修复系统设计拆解
**高频系统设计题**：Agent 耗时 90 分钟完成告警排查、修复代码与测试，等待 staging 发布审批时执行机休眠且 Gateway 重启，用户在手机端发出「停止部署，只保留报告」。如何保证零误发版且不丢失排查成果？

1. **边界切分**：将 `research -> patch -> test -> approval -> deploy` 拆为独立 DAG 阶段，前三个阶段均产出内容寻址的 `artifact_digest` 与测试报告，写入检查点；`deploy` 阶段仅生成冻结的 `intent_digest` 与 `idempotency_key`，未跨过副作用边界。
2. **恢复准入**：Gateway 重启后新 Worker 抢占递增 `fence`，重检 `manifest_digest`、策略版本与审批状态，确认任务停留在 `WAITING_FOR_APPROVAL`，不重跑已通过测试的补丁步骤。
3. **版本化 Steer**：手机端下发 `SUSPEND_AND_REPLAN(expected_plan_revision=7)`，控制面 CAS 将版本升至 8、递增 `fence` 并撤销 `deploy_staging` 能力凭证。
4. **在途兜底**：若休眠前 `deploy` 请求已发出，必须先用 `idempotency_key` 查发布平台回执；返回 `UNKNOWN` 则冻结并建人工核验单，绝不盲目重试或自动回滚。
5. **证据复用**：新计划直接挂载已验证的告警分析、PR diff 与测试摘要生成报告，保证恢复过程零重复算力浪费与零越权动作。

**60 秒项目防御脚本**：
「我们线上长运行 Agent 最早用后台进程加聊天历史恢复，结果一次主机休眠加网关重启导致重复发版。重构后我们把状态拆成 Task、Attempt、Session 和 Effect 四层：模型对话历史只做排障线索，控制面在副作用前、人工等待前和 DAG 节点边界通过 CAS 写检查点，绑定单调 `fencing_token`、租约 TTL、artifact 摘要和稳定幂等键。恢复时先抢占新租约并重检审批与策略，再向 Tool Gateway 查下游回执，遇到 `UNKNOWN` 一律冻结转人工，严禁自动重试。人工中途改方向也从追加聊天改为带 `expected_plan_revision` 的控制命令，先吊销未执行步骤的令牌再对账在途动作。上线后我们常态化演练分区迟到写入与休眠恢复，跨小时任务重复副作用降为零。」
:::

## 五、延伸阅读与关联实验

- [持久化 Agent 工作流（Temporal / LangGraph 原语）](/agent/durable-agent-workflows)
- [Agent 外部副作用事务与补偿（SAGA / 幂等 / 对账）](/interview/agent-effect-transaction-compensation-playbook)
- [Agent 自动化与后台编排生产设计](/interview/agent-automation-orchestration-playbook)
- [长任务 Agent 持续授权与紧急撤权](/interview/agent-continuous-authorization-playbook)
- [Agent 观测、取证与事故响应手册](/interview/agent-observability-incident-response)
- [多 Agent 共享工作区并发控制手册](/interview/multi-agent-workspace-concurrency-playbook)

## 六、高频面试追问

**Q1：为什么不在每次工具调用或每个生成 token 后都写检查点？**
细粒度写盘缺乏业务语义且会引入高昂的序列化与 IO 抖动，更关键的是只读查询重试成本低，写入检查点反而掩盖了真正的不可逆边界。正确做法是在外部副作用前、工具返回写入回执后、人工等待前和 DAG 节点完成时落盘检查点，把过程细节留给异步 OpenTelemetry Trace。

**Q2：既然有租约（Lease TTL），为什么还要额外引入单调递增的 Fencing Token？**
租约只能约束合作式客户端，无法阻止发生 GC 停顿或网络分区的旧 Worker 在租约过期后继续向外发包。只有将单调递增的 `fencing_token` 透传到检查点存储和 Tool Gateway，由服务端原子拒绝小于当前最大值的写入，才能在分布式环境下彻底消除脑裂造成的迟到覆盖。

**Q3：为什么对话历史（Transcript Resume）不能当作恢复依据？**
模型上下文记录的是「模型尝试调用了某工具」或「模型声称已完成」，当进程在工具响应写回前崩溃时，历史里没有成功记录但下游可能已经扣款或发版；反之历史里出现过旧规划也可能已被后续策略撤销。恢复决策必须以控制面检查点和下游 receipt 查询为准。

**Q4：恢复执行后模型因为采样非确定性给出了完全不同的修复方案怎么办？**
已通过验收的阶段应通过 `manifest_digest`、只读 artifact 摘要与测试报告锁定，不让模型重新推演已完成步骤。若因环境变化确实需要 `REPLAN`，必须递增 `plan_revision`、作废旧审批，并让新方案的所有写操作重新通过当前策略引擎与 Tool Gateway 审批门禁。

**Q5：下游系统不支持原生幂等键时，如何做崩溃恢复对账？**
需要在 Tool Gateway 层引入「业务自然键 + 客户端请求登记表」的适配模式：发起写入前先写本地 `PENDING` 意图日志并附带可查询的业务标签（如 PR commit SHA、工单关联 ID）；恢复时先调用下游只读查询接口按业务标签反查状态，若既无法查证又无幂等保障，则将该步归为 `UNKNOWN` 强制走人工确认。

**Q6：如何防止人工紧急 Steer 与正在执行的工具调用发生竞态？**
采用两阶段拦截：对尚未开始的步骤，控制面通过 CAS 递增 `plan_revision` 与 `fence` 并立即吊销短期能力令牌，使调度器和 Tool Gateway 在毫秒级拒绝派发；对已越过网关进入外部系统的在途调用，不伪造「取消成功」，而是等其进入终态或超时后触发对账与显式补偿 Task。
