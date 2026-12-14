---
title: "Agent 可复现运行与配置溯源实战手册"
stageId: l4-mastery
trackRole: playbook
order: 304
difficulty: 进阶
readingTime: 18 分钟
updated: "2026-12"
prerequisites:
  - text: Harness 设计与持续演进
    link: /learn/l4-mastery/01-harness-and-evolution
  - text: 上下文与记忆系统设计
    link: /learn/l3-advanced/03-context-and-memory
outcomes:
  - 构建可签名的 `run_manifest` 配置闭包，区分“声明配置”与“解析后有效配置（effective_digest）”
  - 掌握 trace replay、context replay 与 sandbox replay 三类无副作用回放策略
  - 针对 Claude Code、Codex、OpenClaw、Hermes 的加载优先级差异落地变更回归与故障定位流程
---

# Agent 可复现运行与配置溯源：Claude Code / Codex / OpenClaw / Hermes

> **定位与姊妹页分工**：当线上出现“模型没变，为什么昨天能修好今天却改坏”时，只存聊天 transcript 或 Git SHA 无法定位根因。本手册定义单次 Agent run 的不可变“配置闭包（`run_manifest`）”、实际命中事件与无副作用回放方法。Runtime 跨版本升级与状态迁移见 [Agent Runtime 升级、兼容性与回滚](/interview/agent-runtime-upgrade-rollback-playbook)，扩展供应链见 [跨运行时 Agent 扩展生产治理](/interview/agent-skills-production-governance)，事故证据包见 [Agent 观测、取证与事故响应手册](/interview/agent-observability-incident-response)。

## 一、问题定义与 2025-2026 现状校准

一次生产 Agent 运行的行为由六类可变输入共同决定：指令树（instructions）、记忆与上下文、能力扩展（Skill/MCP/Plugin）、执行环境与模型、权限策略以及外部状态（repo SHA、索引、feature flag）。把“模型不稳定”当成默认解释，本质上是缺少版本化配置闭包。

2025-2026 年生产级 Harness 将可复现性拆解为可量化治理指标，而非要求永久明文存储所有私有文本：

| 溯源与复现指标 | 生产目标阈值 | 告警红线 | 统计口径 |
| --- | ---: | ---: | --- |
| Manifest 完整签发率 | `100.0%` | `< 99.9%` | 写入 `effective_digest` 与 KMS 签名的生产 run 占比 |
| 运行中途配置漂移率（Mid-run Drift） | `0.0%` | `> 0.0%` | 单次 run 内静默刷新 Skill / MCP schema 的次数占比 |
| 回归根因定位 P90 耗时（MTTR-ID） | `<= 15 min` | `> 60 min` | 通过两次 `run_manifest` diff 锁定变化因子的耗时 |
| 失败 Run 闭包留存率 | `100.0%` | `< 99.0%` | 报错 / 超时 / 被拒 run 同样完整保留 manifest 占比 |
| 明文 Secret 落盘率 | `0.0%` | `> 0.0%` | manifest 与事件日志中检出明文凭证占比（仅允许 vault ref） |
| 确定性回放覆盖率 | `>= 90.0%` | `< 75.0%` | 可完成无副作用 trace / context / sandbox replay 的关键任务占比 |

## 二、核心机制、架构与选型对比

### 2.1 配置闭包的六个维度与隐蔽风险

| 闭包维度 | 典型输入 | 常被遗漏的漂移风险 |
| --- | --- | --- |
| Instructions | `AGENTS.md`、`CLAUDE.md`、path rules、system prompt | 子目录规则或 import 覆盖了根规则 |
| Memory / Context | 自动记忆、历史摘要、检索引用、session state | 恢复会话时读到了已更新的知识或记忆 |
| Capability | tools、MCP、plugin、skill、tool schema | 同名工具静默升级后参数与副作用语义变化 |
| Execution | model snapshot、endpoint、effort、sandbox、image | 本地开发机与云端容器依赖或权限不一致 |
| Policy | allow/deny、审批义务、网络域名、预算 | 同一调用在新 policy revision 下应被拒绝 |
| External State | repo SHA、向量索引快照、feature flag、下游 API | 外部知识库或接口返回内容已经变化 |

### 2.2 四步生命周期与三类回放模式

```text
discover sources -> resolve precedence -> validate / secret scan -> freeze signed manifest
                                                                         |
                                                                         v
execute with pinned refs -> emit actual-use events -> reconcile artifacts & effect IDs
```

1. **Discover & Resolve**：记录文件 URI、scope、import 链、优先级、截断状态与安全扫描结果；**`effective_digest` 比文件名列表更关键**。
2. **Validate & Freeze**：做 schema、签名、循环 import 与 secret 扫描后冻结；**严禁在任务中途静默刷新 Skill、重读远程 URL 或升级 MCP**。
3. **Emit Actual Use**：声明过不等于命中过，需记录 `instruction.loaded`、`rule.matched`、`memory.read`、`skill.invoked`、`tool.schema_resolved`、`sandbox.denied`。
4. **Reconcile**：把 diff、测试报告、artifact digest、`effect_id` 与 manifest 绑定；失败 run 同样保留闭包。

| 回放模式 | 复现对象 | 外部副作用 | 适用场景 | 算力成本 |
| --- | --- | --- | --- | ---: |
| Trace Replay | 工具调用序列、策略判定与状态迁移 | 无（读取 recorded response） | 快速定位策略变更、parser bug、审计复核 | 极低（`< USD 0.01`） |
| Context Replay | 固定输入闭包重新调用模型 | 无（mock 工具执行） | 评估新 prompt、新 model snapshot 或 effort 变化 | 中（单次推理费） |
| Sandbox Replay | 固定 repo SHA + image + mock API | 无（隔离容器内执行） | 验证补丁、单测与对抗注入端到端回归 | 高（含容器耗时） |

### 2.3 四类 Runtime 的配置加载优先级差异

| Runtime | 加载与优先级规则 | 必记 Manifest 字段 | 常见误判 |
| --- | --- | --- | --- |
| Claude Code | [Memory](https://code.claude.com/docs/en/memory) 与 [Configuration](https://code.claude.com/docs/en/configuration)：多 scope `CLAUDE.md` 按路径组装；managed settings 覆盖低层 | 各 `CLAUDE.md`/rule digest、auto-memory manifest、setting source、enabled MCP/skill 版本 | 误把 `CLAUDE.md` 当强制安全边界（实为上下文） |
| Codex | [Unrolling Loop](https://openai.com/index/unrolling-the-codex-agent-loop/) 与 [App Server](https://openai.com/index/unlocking-the-codex-harness/)：聚合 `$CODEX_HOME` 与路径 `AGENTS.md` / `AGENTS.override.md`，深路径靠后 | 解析后 instruction order、config profile、thread lineage、worktree SHA、sandbox 策略 | 本地与云端共享 harness 却忽略环境 image 差异 |
| OpenClaw | [Multi-agent](https://docs.openclaw.ai/concepts/multi-agent) 与 [Tools](https://docs.openclaw.ai/tools)：每 agent 独立 workspace、state dir、auth profile 与 session store | `agentId`、workspace digest、auth profile ref、effective tool profile、channel binding | 以为共享 gateway 即共享同一状态与权限 |
| Hermes | [Context Files](https://hermes-agent.nousresearch.com/docs/user-guide/features/context-files) 与 [Sessions](https://hermes-agent.nousresearch.com/docs/user-guide/sessions/)：`.hermes.md -> AGENTS.md -> CLAUDE.md -> .cursorrules` **first-match** | 命中文件类型与 digest、子目录动态发现、截断/扫描结果、`HERMES_HOME`、session snapshot ref | 只存 `AGENTS.md` 漏掉更高优先级的 `.hermes.md` |

## 三、可运行代码与量化算例

### 3.1 生产 `run_manifest` YAML 契约

```yaml
run_manifest:
  manifest_version: 1
  run_id: run_20261204_481
  task: {id: task_842, input_digest: "sha256:9c12ab..."}
  principal: {subject: "user:alice", tenant: "acme", auth_context_ref: "vault://auth/ctx_481"}
  instructions:
    effective_digest: "sha256:f18e02..."
    resolved_order: [managed, user, project, path]
    sources:
      - {uri: "repo://AGENTS.md", digest: "sha256:11aa...", scope: root, truncated: false}
      - {uri: "repo://services/payments/AGENTS.md", digest: "sha256:22bb...", scope: path, truncated: false}
  capabilities:
    skills: [{name: release-check, version: "1.4.0", digest: "sha256:33cc..."}]
    plugins: [{name: jira, version: "3.2.1", digest: "sha256:44dd..."}]
    tools: [{name: deploy.prepare, schema_digest: "sha256:55ee...", policy_profile: staging}]
  execution:
    runtime: codex
    runtime_version: "0.42.1"
    model_snapshot: "gpt-5.2-codex-2026-07-01"
    reasoning_effort: high
    sandbox: {mode: workspace-write, network_policy: allowlist-v4}
    environment: {image: "ghcr.io/acme/agent@sha256:66ff...", repo_sha: "abc123f", worktree: wt_481}
  context:
    session_ref: "session://acme/481/redacted"
    memory_manifest_digest: "sha256:77aa..."
    retrieval_snapshot: "index://handbook@2026-12-04T08:00Z"
  policy: {revision: policy-78, capability_id: cap_9f1}
  integrity: {manifest_digest: "sha256:88bb...", signature_ref: "kms://acme/agent-sign-v2"}
```

### 3.2 零依赖 Python Manifest Diff 排障器

给定昨天成功与今天失败的两份 `run_manifest`，按归因优先级自动输出字段级 diff 与建议回放模式：

```python
from typing import Dict, Any, List, Tuple

RISK_WEIGHTS = {
    "policy.revision": (100, "trace_replay"),
    "execution.model_snapshot": (90, "context_replay"),
    "instructions.effective_digest": (85, "context_replay"),
    "capabilities.tools_digest": (80, "trace_replay"),
    "capabilities.skills_digest": (75, "sandbox_replay"),
    "context.retrieval_snapshot": (60, "context_replay"),
    "context.memory_manifest_digest": (55, "context_replay"),
    "execution.image_digest": (50, "sandbox_replay"),
    "execution.repo_sha": (40, "sandbox_replay"),
}

def flatten(d: Dict[str, Any], prefix: str = "") -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for k, v in d.items():
        path = f"{prefix}.{k}" if prefix else k
        if isinstance(v, dict):
            out.update(flatten(v, path))
        else:
            out[path] = v
    return out

def diff_manifests(baseline: Dict[str, Any], current: Dict[str, Any]) -> Dict[str, Any]:
    fb, fc = flatten(baseline), flatten(current)
    diffs: List[Tuple[int, str, Any, Any, str]] = []
    for key in sorted(set(fb) | set(fc)):
        if fb.get(key) != fc.get(key):
            weight, replay = RISK_WEIGHTS.get(key, (10, "trace_replay"))
            diffs.append((weight, key, fb.get(key), fc.get(key), replay))
    diffs.sort(reverse=True)
    replay_order = {"trace_replay": 1, "context_replay": 2, "sandbox_replay": 3}
    recommended = max((d[4] for d in diffs), key=lambda r: replay_order[r], default="none")
    return {
        "changed_fields": len(diffs),
        "recommended_replay": recommended,
        "findings": [
            {"field": k, "priority": w, "from": old, "to": new, "verify_by": r}
            for w, k, old, new, r in diffs
        ],
    }

if __name__ == "__main__":
    yesterday = {
        "policy": {"revision": "policy-78"},
        "instructions": {"effective_digest": "sha256:aaa1"},
        "execution": {"model_snapshot": "gpt-5.2-codex-2026-07-01", "repo_sha": "c100", "image_digest": "sha256:img1"},
        "capabilities": {"tools_digest": "sha256:t10", "skills_digest": "sha256:s10"},
        "context": {"retrieval_snapshot": "idx@08:00Z", "memory_manifest_digest": "sha256:m1"},
    }
    today = {
        "policy": {"revision": "policy-78"},
        "instructions": {"effective_digest": "sha256:bbb2"},
        "execution": {"model_snapshot": "gpt-5.2-codex-2026-07-01", "repo_sha": "c100", "image_digest": "sha256:img1"},
        "capabilities": {"tools_digest": "sha256:t11", "skills_digest": "sha256:s10"},
        "context": {"retrieval_snapshot": "idx@08:00Z", "memory_manifest_digest": "sha256:m2"},
    }
    print(diff_manifests(yesterday, today))
```

### 3.3 存储与发布策略对比（量化估算）

按日均 20,000 次 run 计算：若保存全量明文 prompt + tool output（均值 180 KB/run），日增 3.6 GB 且包含大量 PII/secret 审计风险；改为保存签名 `run_manifest` + actual-use digest 事件（均值 4.2 KB/run），原文仅按需留存于加密短 TTL vault，结构化溯源存储日增仅 **84 MB**（压缩比 42.8x），365 天冷热总存储约 30.7 GB。

| 配置发布策略 | 流量暴露面 | 外部副作用 | 适用场景 |
| --- | ---: | --- | --- |
| Pinned Run | 锁定特定任务 | 正常执行 | 财务、合规、发布审批等强确定性流程 |
| Shadow Run | 镜像 1% - 10% | 禁用（仅比轨迹） | 验证新指令树、新模型 snapshot 与新 MCP schema |
| Canary Run | 1% -> 5% -> 25% | 仅低风险租户/仓库 | 渐进切流，超阈值按 `manifest_digest` 一键回滚 |

## 四、生产踩坑与线上排障清单

| 线上现象 | 根因定位 | 关键观测指标 | 最小侵入修复 |
| --- | --- | --- | --- |
| 同一 issue 昨天通过今天失败，模型别名未变 | 子目录新增 `AGENTS.md` 或远程 MCP 静默更新 schema | `effective_digest_drift`、`tool_schema_changed` | 做两次 manifest diff，锁定 `manifest_digest` 并关闭中途自动更新 |
| Hermes 中修改了 `AGENTS.md` 完全不生效 | 仓库根目录存在优先级更高的 `.hermes.md`（first-match） | `instruction.loaded` 命中文件名 | 补充 parser unit test，记录实际命中文件与优先级顺序 |
| 本地能复现成功，云端 CI Agent 报错 | 本地依赖机器级 auto-memory 与全局 CLI 缓存 | `memory.read` 命中数、`image_digest` diff | 明确隔离本地 auto-memory，云端使用固定容器 digest |
| Resume / Handoff 后权限意外扩大 | 恢复会话未重新解析 manifest，沿用旧高权 capability | `resume_manifest_mismatch` | Resume 时强制比对或重新签发 manifest 与 policy revision |
| Git 回滚后线上故障依然存在 | 漂移发生在远程索引快照、记忆或模型 alias，而非 Git 代码 | `retrieval_snapshot_age`、`model_snapshot` | 回滚单位改为 `manifest_digest`，联动快照与模型 pin |
| 回归测试只测文本相似度，漏掉破坏性工具调用 | 缺少 trajectory、policy deny 与 artifact 断言 | `golden_trajectory_pass_rate` | 按 6 层矩阵（Parser/Policy/Golden/Adversarial/Compat/Replay）回归 |

**上线检查清单**：
- [ ] 每个关键 run（含失败 run）写入带签名的 `manifest_digest`，敏感原文仅存受控 vault 引用。
- [ ] Manifest 覆盖 instructions、memory、skills/plugins/MCP、tool schema、model snapshot、policy/sandbox、image 与 external snapshot。
- [ ] 记录 `effective_digest`、实际命中的 rule/tool 以及截断/安全扫描结果。
- [ ] 所有配置变更经过 parser、policy、golden、对抗注入与兼容测试；支持 pinned / shadow / canary 发布。
- [ ] Resume 与跨端 handoff 强制重新校验 manifest，回放默认关闭外部副作用。

::: details 进阶深挖：60 秒面试辩护脚本与追问话术
**30 秒总答法**：我把一次 Agent run 视为可签名的“配置闭包”，而不是一段聊天记录。Admission 时解析并固定 instruction tree、skill/plugin/MCP 清单、model snapshot、tool schema、policy、sandbox、repo/image、vault 凭证引用、retrieval snapshot 与 memory 版本，生成带 `effective_digest` 的 `run_manifest`。执行时发射 actual-use 事件区分“声明”与“命中”；回放时按需选择 trace、context 或 sandbox replay 且默认禁止重放外部副作用。变更像代码一样走 PR、golden task 与 canary，回滚对象是 `manifest_digest` 而非单一 Git SHA。

**加分延展（后 30 秒）**：特别要注意跨 Runtime 加载语义差异：Claude Code 与 Codex 多层合并 `CLAUDE.md`/`AGENTS.md`，OpenClaw 按 `agentId` 隔离 workspace 与工具过滤，而 Hermes 是 `.hermes.md -> AGENTS.md -> CLAUDE.md` 的 first-match。因此不能只记录文件名，必须记录解析、裁剪与扫描之后的 `effective_digest`。排查回归时，先跑两次 manifest diff，再核对 actual-use 事件，通常 15 分钟内就能区分是模型、配置还是外部状态漂移。
:::

## 五、延伸阅读与关联实验

- 内部学习路径：[Harness 设计与持续演进](/learn/l4-mastery/01-harness-and-evolution)、[上下文与记忆系统设计](/learn/l3-advanced/03-context-and-memory)、[生产评测与 Judge 体系](/learn/l4-mastery/02-production-evals-judge)
- 关联实战手册：[Agent Runtime 升级、兼容性与回滚](/interview/agent-runtime-upgrade-rollback-playbook)、[上下文工程](/agent/context-engineering)、[跨运行时 Agent 扩展生产治理](/interview/agent-skills-production-governance)、[Agent 观测、取证与事故响应手册](/interview/agent-observability-incident-response)
- 官方外部参考：[Claude Code Memory](https://code.claude.com/docs/en/memory)、[Unrolling the Codex Agent Loop](https://openai.com/index/unrolling-the-codex-agent-loop/)、[OpenClaw Multi-agent Routing](https://docs.openclaw.ai/concepts/multi-agent)、[Hermes Context Files](https://hermes-agent.nousresearch.com/docs/user-guide/features/context-files)

## 六、高频面试追问

**Q1：为了可复现，是否必须把所有 prompt 和工具返回原文永久存下来？**
不需要，也不合规。保存不可变 digest、结构化摘要、来源标签、密级与访问日志，原始敏感工件按合规留存期存放在加密 vault 中，仅在经审批的事故调查时按引用读取。可复现性追求的是“可归因、可验证”，而非无限制采集 PII。

**Q2：为什么禁止 Agent 在长任务中途自动拉取最新插件或 MCP schema？**
因为 tool schema、参数语义、权限需求与副作用边界可能改变，导致同一个 `task_id` 前半段与后半段处于不同契约下，事后既无法审计也无法复现。任何升级都应生成新 `manifest_digest`，经 shadow/canary 验证后作用于新任务。

**Q3：长期记忆究竟算“配置”还是“数据”？**
兼具两者特征：用户与自动记忆属于高频可变数据，但注入上下文后会直接改变决策行为。因此 `run_manifest` 必须记录 memory 版本 digest 与实际检索命中的引用 ID；一旦某条记忆演变为长期组织规范，应人工审核并提升为版本化的指令配置或 Skill。

**Q4：LLM 本身采样存在非确定性，就算 manifest 完全一致也不保证 100% 逐字复现，怎么做回归？**
工程上追求“行为与契约级可复现”，而非逐 token 相同。除了固定 `model_snapshot` 与低温度参数外，对 Golden Dataset 跑多次采样计算 `pass@k` 与 `pass^k`，重点断言 diff 正确性、单测通过、工具轨迹合规、策略拒绝行为与成本区间。

**Q5：外部 API（如实时股价、工单状态）已经变化，无法完全复现昨天结果怎么办？**
在 manifest 中诚实标记不可重获的外部状态边界：trace replay 使用当时录制的脱敏 response digest 做确定性重放；若做 sandbox replay 则明确声明外部依赖为 recorded stub，避免把不可控的外部状态变化误判为配置或模型回退。

**Q6：如何把 `run_manifest` 的开销控制在可接受范围内？**
只对未变更的静态工件计算并缓存 content-addressed hash（例如指令树、容器镜像、Skill 包在发布期预计算 digest），admission 阶段仅组装 JSON 指针并做一次 KMS 签名，实测额外延迟可控制在 20 ms 以内，单 run 存储开销约 4 KB。
