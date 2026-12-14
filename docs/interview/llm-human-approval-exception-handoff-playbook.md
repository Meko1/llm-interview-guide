---
title: "LLM 人工审批与异常接管手册：不可变快照、TOCTOU 防护与状态机"
stageId: l4-mastery
trackRole: playbook
order: 318
difficulty: 进阶
readingTime: 25 分钟
updated: "2026-12"
prerequisites:
  - text: L4-03 大模型与 Agent 安全治理
    link: /learn/l4-mastery/03-security-owasp-governance
  - text: Agent 沙箱执行边界手册
    link: /interview/agent-sandbox-execution-boundaries-playbook
  - text: 持久化 Agent 工作流
    link: /agent/durable-agent-workflows
outcomes:
  - 能够将模型“非确定性建议”与系统“真实业务动作”严格隔离，建立独立策略引擎信任边界
  - 能够按 R0-R3 风险分级设计审批路由、Maker-Checker 职责分离与差异化超时策略
  - 能够用不可变参数快照 SHA-256 哈希 + 乐观锁 CAS 状态机彻底杜绝 TOCTOU 审批篡改漏洞
  - 能够处理“批准带修改”、批准后执行超时对账（幂等键 + Saga 补偿）与人工改写数据回流
---

# LLM 人工审批与异常接管设计（HITL）

::: tip 对应主线章节
从安全边界与持久化暂停/恢复视角联动学习人机协同，请见 **[L4-03 大模型与 Agent 安全治理](/learn/l4-mastery/03-security-owasp-governance)** 与 **[持久化 Agent 工作流](/agent/durable-agent-workflows)**。
:::

> **定位与姊妹页分工**：本手册聚焦 **企业高风险业务动作的 Human-in-the-Loop（HITL）审批控制面、TOCTOU 防护、异常处理队列与面试系统设计**。底层容器/网络沙箱与逃逸处置见 [Agent 沙箱执行边界手册](/interview/agent-sandbox-execution-boundaries-playbook)；组织审计控制面见 [企业 AI 治理与审计系统设计](/interview/enterprise-ai-governance-audit-system-design)；多供应商切换防重放见 [多供应商故障切换手册](/interview/llm-multi-provider-failover-playbook)。

## 一、2025-2026 现状校准：为什么不是“加一个确认弹窗”

当企业 Agent 从“只读问答”跨入“退单补偿、授信初审、改库发版、对外发信”后，把 `approved = true` 当布尔开关是最常见的线上事故源。2025–2026 年生产级 HITL 遵循三条铁律：

1. **严格隔离“建议（Proposal）”与“动作（Action）”**：模型永远只输出结构化候选计划，**不能直接持有高危写凭证**；独立确定性策略引擎（OPA / Cedar / 业务规则引擎）判定是否自动放行或进入审批，执行器在验签通过后才以服务身份执行。
2. **禁止以模型 Token 置信度代替风险策略**：对齐后的 LLM 普遍存在校准偏差（过度自信），`max_prob = 0.96` 不能证明金额、权限、法域或客户 SLA 合规。
3. **防止审批疲劳（Approval Fatigue）**：如果连 R0 只读查询都弹窗，审批人 10 分钟后就会变成“无脑点通过的橡皮图章”。必须**按风险分级把专家注意力集中在最关键的 5%–15% 边界动作上**。

## 二、R0–R3 风险分级与超时策略矩阵

| 风险层级 | 典型动作示例 | 默认执行策略 | 职责分离 (SoD) | 超时 (Deadline) 行为 | 典型 SLA |
| --- | --- | --- | --- | --- | ---: |
| **R0 只读低风险** | 查 FAQ、拉订单详情、生成摘要草稿 | 自动执行 + 异步抽检 | 无需 | 自动重试或报错 | < 5 s |
| **R1 可逆低金额** | 创建内部工单草稿、发小额券（<= USD 10） | 策略校验自动执行 / 事后抽审 | 无需 | 降级为草稿留存 | < 30 s |
| **R2 中风险有影响** | 大额补偿、批量改工单、合入业务 PR | 指定角色单人审批 | 建议发起/审批分离 | **按值班表升级备选人，达上限拒绝** | 15–120 min |
| **R3 高风险不可逆** | 资金转账、删库、对外发正式合同、改权限 | **双人复核 (Maker-Checker) + 二次认证** | **强制禁止自批** | **默认过期拒绝（绝不自动放行）** | 1–24 h |

## 三、不可变审批快照与原子状态机（杜绝 TOCTOU）

**TOCTOU（Time-of-Check to Time-of-Use）漏洞**：审批人 10:00 看到并批准了 `compensate(order=101, amount=50)`；10:02 模型因重试或注入把参数改成了 `amount=5000`，如果执行器只检查 `if ticket.approved == True`，就会按 `5000` 真实打款。

**根治方案**：持久化不可变 `action_revision` 快照并计算 **Canonical JSON SHA-256 哈希**，执行器在真正调用外部写 API 前重新校验 `(status == approved, payload_sha256, not expired, cas_version)`：

```text
draft ──▶ policy_checked ──▶ pending_approval ──(approve)──▶ approved ──(CAS claim)──▶ executing ──▶ succeeded
                                   │                            │                           ├──▶ failed_retryable
                                   ├──(reject)──▶ rejected      ├──(ttl)────▶ expired       └──▶ unknown_reconcile
                                   └──(patch)───▶ new_revision  └──(revoke)─▶ revoked
                                                  (重新走 policy_checked 与审批)
```

### 人工接管的 5 种结构化 Outcome

| Decision | 含义 | 版本与权限要求 |
| --- | --- | --- |
| `approved` | 原样批准当前快照 | 绑定 `approval_id + rev + sha256 + ttl` |
| `approved_with_changes` | 人工修改部分字段（如金额从 `100` 改为 `50`）后批准 | **生成新 `revision` + 重新跑策略引擎 + 校验审批人对新金额的权限** |
| `rejected` | 明确驳回并附 `reason_code` | 终态，不可被迟到 worker 覆写 |
| `reassigned` | 转派给法务/风控/更高级主管队列 | 保留完整流转审计链 |
| `regenerate_requested` | 退回模型补充证据或按批注重写 | 回到 `draft`，旧快照作废 |

## 四、可运行状态机与 TOCTOU 防护校验器（纯 Python）

```python
from dataclasses import dataclass
import hashlib
import json
import time

def canonical_hash(tool: str, args: dict, schema_ver: str) -> str:
    body = json.dumps({"tool": tool, "args": args, "schema_ver": schema_ver}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(body.encode("utf-8")).hexdigest()

@dataclass
class ActionRecord:
    action_id: str
    revision: int
    proposer_id: str
    risk_tier: str            # "R0" | "R1" | "R2" | "R3"
    tool: str
    args: dict
    schema_ver: str
    payload_sha256: str
    status: str               # pending_approval | approved | executing | succeeded | rejected | expired
    expires_at: float
    approver_id: str | None = None
    idempotency_key: str = ""

def approve_action(rec: ActionRecord, approver_id: str, now: float) -> tuple[bool, str]:
    """服务端强校验 Maker-Checker、状态合法性与过期时间。"""
    if rec.status != "pending_approval":
        return False, f"INVALID_STATE: {rec.status}"
    if now > rec.expires_at:
        rec.status = "expired"
        return False, "EXPIRED: 高风险动作过期自动拒绝"
    if rec.risk_tier in {"R2", "R3"} and approver_id == rec.proposer_id:
        return False, "SOD_VIOLATION: 禁止发起人自审高风险动作"
    rec.status = "approved"
    rec.approver_id = approver_id
    rec.idempotency_key = f"{rec.action_id}:rev{rec.revision}:{rec.payload_sha256[:12]}"
    return True, f"APPROVED (idem={rec.idempotency_key})"

def claim_for_execution(rec: ActionRecord, runtime_args: dict, expected_rev: int, now: float) -> tuple[bool, str]:
    """执行前 CAS 领取 + TOCTOU 参数哈希核对。"""
    if rec.revision != expected_rev or rec.status != "approved":
        return False, "CAS_CONFLICT_OR_NOT_APPROVED"
    if now > rec.expires_at:
        rec.status = "expired"
        return False, "APPROVAL_EXPIRED_BEFORE_EXEC"
    live_hash = canonical_hash(rec.tool, runtime_args, rec.schema_ver)
    if live_hash != rec.payload_sha256:
        return False, "TOCTOU_BLOCKED: 运行时参数哈希与审批快照不一致"
    rec.status = "executing"
    return True, f"CLAIMED (idem={rec.idempotency_key})"

t0 = time.time()
orig_args = {"order_id": "ORD-101", "amount_cents": 5000}
act = ActionRecord("act_9", 1, "user_alice", "R3", "refund", orig_args, "v2",
                   canonical_hash("refund", orig_args, "v2"), "pending_approval", t0 + 3600)
print("Self-approve:", approve_action(act, "user_alice", t0 + 10))
print("Peer-approve:", approve_action(act, "mgr_bob", t0 + 20))
print("Tampered exec:", claim_for_execution(act, {"order_id": "ORD-101", "amount_cents": 500000}, 1, t0 + 30))
print("Clean exec   :", claim_for_execution(act, orig_args, 1, t0 + 35))
```

## 五、核心可观测指标与常见事故排障表

| 监控指标 | 健康信号 / 关注目标 | 异常意味着什么 |
| --- | --- | --- |
| **Approval / Modify / Reject Rate** | 持续跟踪各场景周趋势 | `modify_rate > 40%` 说明 Prompt/检索/Schema 差；`approval_rate = 99.9%` 警惕**审批疲劳或分级过严** |
| **Pending Age P95 / SLA Breach** | 低于各 Tier 目标 SLA | 队列积压、缺少值班升级或 R1 误标成 R2 |
| **Unknown-Outcome Reconcile Rate** | 趋近 `0%` | 下游写 API 超时频发，需查幂等对账与超时阈值 |
| **TOCTOU / Expired Reject Count** | 偶发正常，突增告警 | 上游订单高频变更或疑似参数篡改/注入尝试 |

| 生产事故 | 根因诊断 | 修复与防护措施 |
| --- | --- | --- |
| **审批通过后下游 API 超时，Worker 自动重试导致重复打款 2 次** | 写接口未传业务幂等键，且对“超时（结果未知）”盲目重试 | 用 `action_id:rev:hash` 映射外部 **`Idempotency-Key`**；超时先调查询/对账接口，不可直接重放 |
| **管理员账号“全能自审”，内部风控审计直接不通过** | 权限仅靠前端隐藏按钮，服务端未校验 Maker-Checker 与租户边界 | 服务端强制 RBAC/ABAC + **`approver_id != proposer_id`** + R3 二次 MFA 鉴权 |
| **人工把退款从 50 改成 5000 后绕过风控直接打款** | `approved_with_changes` 未重新触发策略引擎与额度审批 | 任何人工 patch 必须生成 **`rev+1` 重跑风险分级与额度鉴权** |
| **多步骤动作第 2 步失败，让 LLM 自己决定怎么“撤回”把数据改乱** | 把补偿逻辑交给非确定性模型 | 补偿/回滚必须是**确定性 Saga 编排**（预设补偿函数 + 人工异常队列），模型无权自由编造回滚 |
| **把全部人工审批记录直接灌进 SFT 训练导致隐私泄漏与偏差** | 未脱敏、未授权、混入审批人随意草率操作噪声 | 先用于**离线评测集与规则调优**；入训前必经 PII 脱敏、合规授权与双人质量复核 |

::: details 60 秒系统设计面试收束讲法
“设计高风险 AI 审批系统，核心是把‘模型建议’与‘真实业务动作’拆开：模型只能产出带证据引用的 Schema 化 `action_plan`，独立策略引擎按金额、可逆性、数据分级映射为 `R0–R3`。需要审批的动作冻结为带 Canonical SHA-256 哈希、版本和过期时间的不可变快照，进入原子 CAS 状态机；服务端强校验 RBAC、Maker-Checker 禁止自审和 R3 二次认证。审批支持批准、驳回、转派和**带修改批准**（修改生成新 `revision` 重跑策略校验）。执行前复核哈希杜绝 TOCTOU，下游写入绑定幂等键，超时先对账不盲目重试，多步失败走确定性 Saga 补偿与异常队列。超时 R3 默认拒绝绝不自动放行。最后通过 `approval/modify/reject rate`、SLA 积压和 Append-Only 审计追踪闭环，脱敏改写 diff 回流评测集持续降低人工负担。”
:::

## 六、延伸阅读

- [持久化 Agent 工作流](/agent/durable-agent-workflows)：跨小时/跨天暂停等待人工审批的 Checkpointer 与 Temporal 实现
- [Agent 沙箱执行边界手册](/interview/agent-sandbox-execution-boundaries-playbook)：底层执行隔离
- [企业 AI 治理与审计系统设计](/interview/enterprise-ai-governance-audit-system-design)：全链路审计账本
- [工作流工程化](/agent/workflow-engineering)：Saga 补偿与状态机模式

## 七、高频面试追问

**Q1：如果审批队列积压了 500 条，业务方强烈要求“超过 2 小时没人批就自动通过”，你怎么回应？**
坚决反对对 **R2/R3 不可逆高风险动作**设“超时自动通过（Fail-Open）”——攻击者只需在深夜或用大量低价值请求把审批队列塞满（DoS 审批人），就能让恶意转账自动放行。正确解法是：1）**R3 永远 Fail-Closed（过期拒绝）**；2）把队列拆细，把真正低风险可逆的 R0/R1 用确定性规则放进自动通道减负；3）R2 配置多级值班表升级（On-call Escalation）；4）审批卡片高亮 **Diff + 原文证据 + 相似历史案例**，把单条人工审核时间从 3 分钟压到 15 秒。

**Q2：审批卡片里应该展示什么，才能既让审批人看得快，又防止被间接注入欺骗？**
展示“**事实 > 模型解释**”：1）顶部突出**确定性结构化参数**（收款人、金额、目标表/文件 Diff、不可逆警告标签），这是即将真正执行的载荷；2）命中的策略规则与风险等级；3）带原文定位链接的检索证据（而非只看模型一段“看起来很合理”的摘要）；4）明确区分“来自外部不可信邮件/附件的原文”与“内部系统权威字段”，避免审批人被外部恶意文案误导点击同意。

**Q3：为什么“批准率高达 99.8%”在 HITL 运营指标里反而是危险信号？**
只有两种可能：1）该动作其实完全可控、**风险分级过严**，白白浪费专家人力；2）**审批人已陷入严重的审批疲劳**，根本没仔细核对参数就条件反射点“通过”（形同虚设）。可以通过**定期注入少量无害模拟演练单（Canary Error Cases，如故意标错金额）**测算审批人的真实拦截率，同时把真低风险子类升级为规则自动放行 + 事后抽检。

**Q4：等待人工审批可能需要 6 小时甚至 2 天，Agent 进程该怎么等？**
**绝不能让 HTTP 请求或 Python 进程在内存里 `sleep` 干等**（重启即丢状态且占满连接池）。必须依托 **持久化执行引擎（如 Temporal Signal / LangGraph `interrupt()` + Postgres Checkpointer / 任务状态机 + Webhook 回调）**：发出审批单后立刻释放计算线程并将状态持久化落盘；6 小时后审批人点击批准，事件总线携带 `approval_id + rev + signature` 唤醒 Worker 从断点校验哈希并继续执行。

**Q5：为什么人工改写 diff 回流后，优先优化“上游规则/检索/Prompt”，而不是直接拿去微调模型？**
改写记录往往暴露的是**确定性配置缺陷**（例如检索漏了最新补偿上限文档、Tool Schema 单位“元 vs 分”写糊了、Prompt 没写清 VIP 等级豁免规则），改配置小时级见效且零遗忘风险；只有攒够数百–数千条高质量、去敏、跨审批人一致的改写偏好对，且 Prompt/RAG 已达天花板时，才考虑纳入 DPO / KTO 或 SFT 微调。
