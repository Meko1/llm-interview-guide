---
title: "多 Agent 共享工作区并发控制、租约隔离与合并队列手册"
stageId: l3-advanced
trackRole: playbook
order: 323
difficulty: 进阶
readingTime: 18 分钟
updated: "2026-12"
prerequisites:
  - text: 多 Agent 编程 Harness 主线
    link: /learn/l3-advanced/06-multi-agent-coding-harness
  - text: 多 Agent 协作拓扑
    link: /agent/multi-agent
  - text: Claude Code Subagents 机制
    link: /claude-code/subagents
outcomes:
  - 区分文本、语义、共享资源与集成基线四类并发冲突，明确 git worktree 的能力边界
  - 设计带路径所有权、资源租约、单调 fencing token 与产物契约的 Work Item 协议
  - 落地包含基线过期校验、语义冲突仲裁与 CI 合并队列的多 Agent 安全合入流程
---

# 多 Agent 共享工作区并发控制、租约隔离与合并队列手册

::: tip 对应主线章节
本手册对应主线学习路径 [L3-06：多 Agent 编程 Harness](/learn/l3-advanced/06-multi-agent-coding-harness)，聚焦多编码 Agent 并行修改同一代码仓库时的并发控制、隔离原语与 CI 合并门禁。
:::

> **定位与姊妹页分工**：[多 Agent 系统架构](/agent/multi-agent) 讲解 Supervisor、Swarm、Handoff 等角色协作拓扑，[Claude Code Subagents](/claude-code/subagents) 讲解子代理配置、上下文隔离与工具权限；本手册聚焦物理工作区与代码交付层的并发控制——git worktree 与容器隔离、不相交路径所有权、共享资源锁、单调 Fencing Token、语义冲突仲裁以及 CI Merge Queue 门禁。任务委派见 [多 Agent 委派与 Handoff 控制平面](/interview/multi-agent-delegation-handoff-playbook)，编码 Agent 验收规范见 [智能编码 Agent 企业操作手册](/interview/coding-agent-production-playbook)，崩溃恢复见 [长运行 Agent 崩溃恢复手册](/interview/long-running-agent-recovery-playbook)。

## 一、问题定义与 2025-2026 现状校准（含 30 秒定调）

多编码 Agent 并行提速的瓶颈不在同时拉起多少会话，而在如何避免文件相互覆盖、测试环境互相污染、两套 Agent 重复实现同一业务契约，以及把「在过期主干上绿灯通过」的代码合入 `main` 引发集成崩坏。2025-2026 年 Claude Code（[Worktrees](https://code.claude.com/docs/en/worktrees) 与 [Parallel Agents](https://code.claude.com/docs/en/agents)）和 [Codex App](https://openai.com/index/introducing-the-codex-app/) 均已原生内置 git worktree 隔离，但官方同时提醒：worktree 只隔开源码目录与本地分支，既不会自动隔离数据库迁移、端口、测试租户和全局 lockfile，也不能代替 CI 合并队列解决语义冲突。

**30 秒面试定调**：
我严禁多个 Agent 直接在同一 checkout 目录并发编辑。协调器先把需求拆成声明了 `base_commit`、读写路径所有权、共享资源租约、验收命令和产物契约的 `Work Item`；每个可写任务在独立 git worktree 与容器中运行，并分配带 TTL 和单调递增 `fencing_token` 的 Claim。Worktree 解决文件即时覆盖，单写队列保护 lockfile、schema migration 和公开契约，资源租约隔离端口与临时测试库，Artifact Bundle 取代聊天摘要做交付证据；最终由 Merge Controller 在最新主干队列头执行 rebase、影响面测试与语义仲裁，任何基线过期或 stale fence 的产出都不得静默合入。

## 二、核心机制、架构与选型对比

### 2.1 多 Agent 并行编码的四层冲突模型

| 冲突层级 | 典型生产事故 | Worktree 能否单独解决 | 必需的控制面原语 |
| --- | --- | --- | --- |
| 文件文本冲突 | 两个 Agent 同时编辑同一文件或 `pnpm-lock.yaml` | 仅避免未提交覆盖 | 不相交路径所有权 + 高碰撞文件单写队列 |
| 语义设计冲突 | 分别在不同目录实现两套鉴权错误码或 DTO 契约 | 否 | API/Schema 契约先串行定稿 + Contract Diff 仲裁 |
| 共享资源冲突 | 并发执行 DB migration、抢占 8080 端口、清空共享测试库 | 否 | 资源租约 + Ephemeral DB / 端口 Namespace |
| 集成基线冲突 | 两个分支分别基于旧 `main` 通过单测，合并后破坏主干 | 否 | Merge Queue 串行重放 + 队列头全量影响面重验 |

### 2.2 隔离平面与并发配额基线

| 隔离面 | 生产推荐实现 | 常见致命遗漏 | 建议单任务租约 TTL（s） | 建池冷启动预算（s） |
| --- | --- | --- | ---: | ---: |
| 源码目录 | 每 Work Item 独立 `git worktree` + 临时分支 | 在主 checkout 直接编辑或未清理孤儿目录 | 1800 | 3 |
| 依赖与构建缓存 | 按 `lockfile_digest` 只读共享缓存，写入原子发布 | 多 Agent 同时向共享 `node_modules` 写依赖 | 1800 | 8 |
| 进程与端口 | 独立容器 / PID cgroup + 动态分配端口段 | 测试服务硬编码默认端口或遗留后台僵尸进程 | 1800 | 5 |
| 测试数据 | 每任务独立 ephemeral DB / 独立 `test_tenant` | 多个测试套件共用同一测试库触发 `TRUNCATE` | 1800 | 6 |
| 凭证与网络 | Task 级短期最小权限 Token + Egress 白名单代理 | 把宿主 `.env` 生产密钥连带复制到新 worktree | 900 | 2 |

### 2.3 主流编码 Runtime 能力映射

| Runtime | 可直接复用的并发原语 | 企业控制面必须补齐的短板 |
| --- | --- | --- |
| Claude Code | `isolation: worktree` 子代理、共享 Task List 与消息总线 | 路径所有权强校验、端口/DB 租约、CI Merge Controller |
| Codex | 内置多工作区 worktree 与并行执行线程 | 跨模块契约仲裁、高碰撞文件单写锁、主干合并门禁 |
| OpenClaw | Gateway 级 session / job / subagent 持久化编排 | Git worktree 生命周期、仓库写权限边界、CI 队列 |
| Hermes | 多独立会话、`/background` 作业与终端策略 | 容器与数据隔离、Artifact 摘要签发、语义合并仲裁 |

## 三、可运行验证脚本与配置契约

### 3.1 Work Item 与 Artifact 交付契约

```yaml
work_item:
  id: wi_auth_17
  base_commit: a1b2c3d
  owner_agent: auth-implementer
  ownership:
    write_paths: ["services/auth/", "tests/auth/"]
    read_only_paths: ["packages/contracts/"]
    single_writer_locks: ["db/migrations/", "pnpm-lock.yaml"]
  resources:
    leases: ["test-tenant:auth-17", "port-range:4500-4510"]
  acceptance:
    commands: ["pnpm test auth"]
    required_checks: ["api-contract-diff", "security-scan"]
  claim: { ttl_seconds: 1800, fence: 21 }
```

### 3.2 零依赖多 Agent 所有权、Fencing 与 Merge Queue 仲裁器

下面的 Python 脚本实现了完整的多 Agent 并发控制内核：校验不相交写路径与高碰撞单写锁、拒绝过期 `fencing_token` 提交、检测基线 `base_commit` 落后与公开契约冲突（自动转入 `NEEDS_REPLAN` 而非静默合入）。

```python
from dataclasses import dataclass, field
from typing import Dict, List, Set, Tuple

SINGLE_WRITER_PREFIXES = ("db/migrations/", "pnpm-lock.yaml", "packages/contracts/", ".github/workflows/")


@dataclass
class WorkItemClaim:
    item_id: str
    agent_id: str
    base_commit: str
    write_prefixes: List[str]
    fence: int


@dataclass
class ArtifactBundle:
    item_id: str
    fence: int
    base_commit: str
    head_commit: str
    changed_paths: List[str]
    contracts_changed: List[str]
    tests_passed: bool


class WorkspaceMergeController:
    def __init__(self, main_head: str):
        self.main_head = main_head
        self.next_fence = 1
        self.active_claims: Dict[str, WorkItemClaim] = {}
        self.locked_prefixes: Dict[str, str] = {}
        self.merged_contracts: Set[str] = set()

    def _overlaps(self, a: str, b: str) -> bool:
        return a.startswith(b) or b.startswith(a)

    def acquire_claim(self, item_id: str, agent_id: str, write_prefixes: List[str]) -> Tuple[bool, str, int]:
        for p in write_prefixes:
            for existing_p, holder in self.locked_prefixes.items():
                if self._overlaps(p, existing_p):
                    return False, f"OWNERSHIP_CONFLICT({p} vs {existing_p} held by {holder})", -1
            for sw in SINGLE_WRITER_PREFIXES:
                if self._overlaps(p, sw) and sw in self.locked_prefixes:
                    return False, f"SINGLE_WRITER_LOCKED({sw})", -1
        fence = self.next_fence
        self.next_fence += 1
        claim = WorkItemClaim(item_id, agent_id, self.main_head, write_prefixes, fence)
        self.active_claims[item_id] = claim
        for p in write_prefixes:
            self.locked_prefixes[p] = item_id
        return True, "CLAIMED", fence

    def submit_to_merge_queue(self, bundle: ArtifactBundle) -> str:
        claim = self.active_claims.get(bundle.item_id)
        if not claim or bundle.fence != claim.fence:
            return f"REJECTED_STALE_FENCE(got={bundle.fence})"
        if not bundle.tests_passed:
            return "REJECTED_FAILED_TESTS"
        # Verify agent stayed strictly inside declared ownership
        for path in bundle.changed_paths:
            if not any(path.startswith(prefix) for prefix in claim.write_prefixes):
                return f"REJECTED_OWNERSHIP_VIOLATION({path})"
        # Semantic arbitration when queue head advanced since base_commit
        if bundle.base_commit != self.main_head:
            if set(bundle.contracts_changed) & self.merged_contracts:
                return "NEEDS_REPLAN_SEMANTIC_CONTRACT_CONFLICT"
            return "REBASE_AND_REVALIDATE_ON_QUEUE_HEAD"
        # Atomic merge on current queue head
        self.main_head = bundle.head_commit
        self.merged_contracts.update(bundle.contracts_changed)
        for p in claim.write_prefixes:
            self.locked_prefixes.pop(p, None)
        self.active_claims.pop(bundle.item_id, None)
        return f"MERGED(new_head={self.main_head})"


if __name__ == "__main__":
    ctrl = WorkspaceMergeController(main_head="c0001")
    ok1, _, f1 = ctrl.acquire_claim("wi_contract", "agent-a", ["packages/contracts/", "services/auth/"])
    ok2, msg2, _ = ctrl.acquire_claim("wi_overlap", "agent-b", ["services/auth/login.ts"])
    ok3, _, f3 = ctrl.acquire_claim("wi_ui", "agent-c", ["apps/web/"])
    assert ok1 and (not ok2) and ok3, (ok1, msg2, ok3)

    # Agent-a merges contract change first, advancing main_head
    res1 = ctrl.submit_to_merge_queue(
        ArtifactBundle("wi_contract", f1, "c0001", "c0002", ["packages/contracts/auth.ts"], ["auth-api@v2"], True)
    )
    assert res1 == "MERGED(new_head=c0002)", res1

    # Agent-c tries submitting with stale fence -> rejected; valid fence with old base -> rebase & revalidate
    bad = ctrl.submit_to_merge_queue(ArtifactBundle("wi_ui", f3 - 1, "c0001", "c0003", ["apps/web/a.tsx"], [], True))
    assert bad.startswith("REJECTED_STALE_FENCE"), bad
    res3 = ctrl.submit_to_merge_queue(ArtifactBundle("wi_ui", f3, "c0001", "c0003", ["apps/web/a.tsx"], [], True))
    assert res3 == "REBASE_AND_REVALIDATE_ON_QUEUE_HEAD", res3
    print("PASS |", msg2, "|", res1, "|", bad, "|", res3)
```

## 四、生产踩坑与线上排障清单

| 线上症状 | 根因定位 | 观测指标与日志证据 | 最小止血与根治方案 |
| --- | --- | --- | --- |
| 两个分支各自绿灯，合入主干后 CI 全红或线上海量报错 | 均基于旧 `main` 跑单测，未在队列头重放集成测试与 Contract Diff | `post_merge_main_red_rate` 升高；两个 PR 的 `base_commit` 均落后当前主干 | 禁止 Agent 直接 push 或绕过队列合并；强制所有变更在 Merge Queue 头部 rebase 并重跑影响面测试 |
| 并发执行数据库测试时出现随机 schema 报错或数据丢失 | Worktree 仅隔离文件，未隔离测试数据库与迁移编号，两个 Agent 冲突生成同序 migration | `db_migration_collision_count > 0`；日志出现重复表创建或外键缺失 | 将 `db/migrations/**` 设为全局单写队列，每 Work Item 强制绑定独立 ephemeral DB / schema |
| 新建 Worktree 自动复制 `.env` 导致测试脚本误调用真实生产 API | 简单用脚本拷贝全部 gitignored 文件，把开发者本地生产凭证带入沙箱 | Egress 代理审计日志出现非允许域名的出站请求 | 禁止全量拷贝 gitignored 文件；仅注入白名单非敏配置，所有凭证由代理按任务颁发生命周期受限 Token |
| 超时接管后，已失联旧 Agent 的延迟提交覆盖了新任务产物 | 仅用布尔字段 `claimed=true` 管任务，未在 Artifact Registry 与合并接口校验 `fencing_token` | `artifact_stale_write_reject_count` 缺失，同一 `work_item_id` 出现乱序覆盖 | Claim 分配单调递增 `fence`，所有产物上传、状态更新与合并请求强制比对当前最高 `fence` |
| 两个 Agent 改了完全不同的文件，合入后业务却出现双重逻辑 | 任务拆分时缺少接口契约约束，各自造了一套 DTO / 鉴权中间件 / Feature Flag | PR 评审或集成测试暴露重复实现；`replan_rate` 与返工轮次居高不下 | 遵循「契约先行」调度顺序：先由单 Owner 串行合并公共契约，再并行派发各消费模块实现 |

上线前核心核验项：每个 Work Item 明确声明 `base_commit`、读写路径、资源租约与验收命令；lockfile、migration、CI workflow 与公共契约全部纳入单写保护；Claim 过期自动回收 worktree、容器、端口与临时凭证，保留只读 commit 与日志供新 Owner 接管。

::: details 进阶深挖：60 秒面试防御脚本与 10 Agent 并行修复 Monorepo 架构拆解
**高频系统设计题**：10 个编码 Agent 在 1 小时内并行修复同一 Monorepo 的支付、鉴权、前端、文档、测试与 CI，要求不影响开发者本地工作，且不污染测试库、不重复 migration、不误合主干。如何设计控制面？

1. **Planner（依赖图与所有权规划）**：先解析模块依赖图，把公共 API/Schema 契约与 `db/migrations/**` 划为前置串行单写节点；再将下游服务与前端拆为路径不相交的并行 Work Item，绑定统一 `base_commit` 与验收命令。
2. **Scheduler（租约与 Fencing 调度）**：按依赖与风险分级派发 Claim，颁发 TTL（如 `1800 s`）与单调递增 `fencing_token`；心跳超时后自动标为可接管并吊销旧 Token。
3. **Workspace Manager（全栈隔离）**：为每个任务分配独立 `git worktree`、容器、端口段与 ephemeral 测试库，依赖缓存按 `lockfile_digest` 只读挂载，杜绝复制宿主 `.env` 密钥。
4. **Agent Runner（受限执行与产物打包）**：通过工具 Hook 限制写路径落在 `write_paths` 内；任务结束不靠聊天口头总结，而是产出包含 `head_commit`、变更路径清单、测试日志摘要与安全扫描结果的不可变 `Artifact Bundle`。
5. **Merge Controller（顺序集成与语义仲裁）**：按「契约优先 -> 关键路径优先」入队，在最新 `main` 队列头执行三方合并与受影响测试；若发现公共契约冲突或测试基线漂移，自动转 `NEEDS_REPLAN` 交回原 Agent 或人工仲裁，严禁为提高合并率静默丢弃 diff。

**60 秒项目防御脚本**：
「我们把多编码 Agent 并行从『开多个分支各写各的』重构为五层并发控制面。第一层是 Work Item 契约，派发前先锁死 `base_commit`、不相交写路径和资源清单，把 lockfile、migration 和公共契约纳入全局单写队列。第二层是工作区与运行环境隔离，用 `git worktree` 隔开源码，同时用容器、动态端口、ephemeral 测试库和任务级短期 Token 隔开进程与数据。第三层是带 TTL 和单调 `fencing_token` 的 Claim，彻底堵住超时僵尸 Agent 的迟到覆盖。第四层用不可变 `Artifact Bundle` 取代聊天摘要传递测试和扫描证据。第五层在 Merge Queue 头部顺序 rebase 并重跑影响面测试与 Contract Diff，遇到语义冲突直接转 `NEEDS_REPLAN` 而非静默合入，最终把 10 并发合入主干的破坏率压到接近零。」
:::

## 五、延伸阅读与关联实验

- [多 Agent 系统协作拓扑与路由](/agent/multi-agent)
- [Claude Code Subagents 隔离与编排](/claude-code/subagents)
- [多 Agent 委派与 Handoff 控制平面](/interview/multi-agent-delegation-handoff-playbook)
- [智能编码 Agent 企业操作手册](/interview/coding-agent-production-playbook)
- [长运行 Agent 崩溃恢复与人工 Steer 手册](/interview/long-running-agent-recovery-playbook)
- [L3-06：多 Agent 编程 Harness 主线](/learn/l3-advanced/06-multi-agent-coding-harness)

## 六、高频面试追问

**Q1：为什么不让多个 Agent 在同一个主分支上随时 `git pull --rebase`？**
共享目录会立刻引入未保存文件互相覆盖、依赖安装锁竞争、测试服务抢占同一端口和不可复现的脏中间状态；即使改用多目录但频繁实时 rebase，也会不断打断模型上下文并诱发反复重规划。正确解耦方式是「编写期在固定基线的 worktree 完全隔离，交付期由 Merge Controller 串行整合」。

**Q2：两个 Agent 修改的文件路径完全没有交集，为什么仍可能发生冲突？**
路径不相交只是低成本的前置准入筛选，无法捕获跨文件的语义耦合——例如两者隐式依赖同一个 API 字段语义、共享数据库表约束、复用同一个测试 fixture 或修改了互斥的 Feature Flag 开关。因此必须在合并队列中运行 Contract Diff、依赖影响分析与集成测试验证可组合性。

**Q3：如果一个 Agent 运行 25 分钟后失联，它留下的半成品提交还能复用吗？**
不能直接当作可合并结果，但可以保留为只读 `candidate artifact`。控制面在租约过期后递增 `fencing_token` 使旧 Agent 的一切后续写入失效，新接管者可以读取其 commit diff 和已落盘测试日志避免从零重复探索，但必须在当前最新主干、新 `fence` 和当前策略下重新验证所有变更。

**Q4：高碰撞文件（如 `pnpm-lock.yaml` 或根配置文件）在并行场景下怎么优雅处理？**
不要让 10 个 Agent 各自改 lockfile 然后在合并时解几千行文本冲突。最佳实践是声明「依赖变更请求」而不是直接改锁文件：业务 Agent 在只读锁文件约束下申报新增依赖，由专门的单写 Dependency Owner 节点在队列中统一执行 `install`、安全审计与锁文件更新，再把新基线同步给后续任务。

**Q5：Merge Queue 中出现语义冲突时，为什么不能直接调用一个「仲裁 Agent」自动强行解决并合入？**
自动解决纯格式或导入顺序冲突风险较低，但在业务规则、API 签名或权限逻辑冲突时，仲裁 Agent 缺少业务需求上下文，极易为了「让测试变绿」而静默删除某一方的关键校验或改弱断言。生产门禁要求：一旦触及契约变更、核心风控路径或测试断言改动，一律转入 `NEEDS_REPLAN` 由原任务 Owner 或人工复核。

**Q6：Claude Code 的 Agent Teams 与 Worktree 隔离在工程上有什么区别？**
Agent Teams 侧重多角色通过共享任务列表和消息总线协同探索、分工评审与传递上下文，但默认并不自动为每个 teammate 创建独立 worktree；只要多个 teammate 存在并行写仓库行为，仍须显式配置 `isolation: worktree` 并补齐路径所有权与资源锁，不能把「能发消息协作」误认为「能安全并发写盘」。
