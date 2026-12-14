---
title: "Agent 沙箱、执行准入与逃逸处置实战手册"
stageId: l4-mastery
trackRole: playbook
order: 306
difficulty: 进阶
readingTime: 18 分钟
updated: "2026-12"
prerequisites:
  - text: 安全治理与 OWASP LLM 风险
    link: /learn/l4-mastery/03-security-owasp-governance
  - text: 多 Agent 与 Coding Harness 工程
    link: /learn/l3-advanced/06-multi-agent-coding-harness
outcomes:
  - 构建“工具策略 + 进程沙箱 + 文件系统 + 网络 Egress + 凭证注入 + 业务鉴权”六层隔离模型
  - 落地不可变 `execution_contract`、L0-L4 分级准入与 `failIfUnavailable` 硬失败策略
  - 掌握四类 Runtime 沙箱边界差异、逃逸演练指标与宿主机提权审批方案
---

# Agent 沙箱、执行准入与逃逸处置：Claude Code / Codex / OpenClaw / Hermes

> **定位与姊妹页分工**：“在 Docker 里跑”不是完整的沙箱答案。本手册聚焦进程与工具执行边界、网络 egress 代理、宿主机提权审批与逃逸处置演练。外部 App OAuth 生命周期见 [Agent 外部连接与 OAuth 凭证生命周期](/interview/agent-connector-identity-lifecycle-playbook)，单次业务 action 短期 capability 与撤权见 [长任务 Agent 持续授权与紧急撤权](/interview/agent-continuous-authorization-playbook)，远程节点与云端运行池见 [远程与云端 Agent 生产运行手册](/interview/remote-agent-operations-playbook)。

## 一、问题定义与 2025-2026 现状校准

2025-2026 年 Coding 与 Operations Agent 普遍具备 Shell 执行、依赖安装与网络调用能力。生产事故复盘表明，多数边界失守并非源于零日内核逃逸，而是源于配置缺口：只限写不限读（泄露 `.ssh` / `.env`）、沙箱不可用时静默降级为宿主机执行、持久容器跨任务复用残留 token、以及只禁 `WebFetch` 却放行 Bash `curl`。

核心执行隔离 SLO 门禁如下：

| 隔离与安全指标 | 生产目标阈值 | 告警 / 阻断红线 | 统计口径 |
| --- | ---: | ---: | --- |
| 沙箱不可用静默降级率 | `0.0%` | `> 0.0%` | 依赖缺失时绕过 sandbox 直接 host 执行的 run 占比 |
| 非授权 Egress 拦截率 | `100.0%` | `< 100.0%` | 未在 allowlist 内的外联 / 私网 / metadata 请求拦截占比 |
| 凭证日志泄露事件数 | `0` | `> 0` | stdout、trace、core dump 或容器层检出明文 secret 次数 |
| 沙箱冷启动延迟 P95 | `<= 2.5 s` | `> 8.0 s` | 从 admission 到非特权 workspace 沙箱就绪耗时 |
| 逃逸演练围堵耗时（Kill + Revoke） | `<= 60 s` | `> 180 s` | 触发越界告警到终止进程、封 egress 与吊销 lease 耗时 |
| 提权审批令牌 TTL | `<= 180 s` | `> 600 s` | 单次 `approved_promotion` 绑定 `command_digest` 有效期 |

## 二、核心机制、架构与选型对比

### 2.1 六层纵深隔离模型（不可互相替代）

| 控制层 | 解决的核心问题 | 常见误区 | 最小基线要求 |
| --- | --- | --- | --- |
| 工具策略 | Agent 能看到、调用哪些工具 | 以为隐藏工具等于进程隔离 | 按 `task_manifest` 最小暴露 |
| 进程 Sandbox | 子进程触及哪台机器与内核边界 | “普通 Docker 容器一定安全” | 非 root、drop caps、`no-new-privileges`、gVisor/microVM（高危） |
| 文件系统 | 能读写哪些目录与挂载点 | 只限制写入，忘记禁止读 SSH/凭证 | 仅 `/workspace` 与 `/tmp` 可写；`.ssh`/secrets 显式 deny-read |
| 网络 Egress | 能解析、连接、上传到哪 | 默认开公网 `*` 或只靠 prompt | 默认 `--network=none`；必要域名走审计 proxy |
| 凭证与身份 | 运行时持有何种短期 secret | 把宿主 `.env` 全量透传进容器 | Vault 短 TTL、scope 受限、按调用注入、用完即毁 |
| 审批与业务鉴权 | 副作用是否符合人与资源策略 | 以为沙箱能判断是否该删库/发版 | 后端二次鉴权 + 幂等键 + effect ledger |

### 2.2 隔离技术选型与 L0-L4 准入分级

| 隔离后端 | 内核隔离强度 | 典型冷启动 | 内存额外开销 | 适用任务场景 |
| --- | --- | ---: | ---: | --- |
| OS Sandbox（Seatbelt / bwrap） | 共享宿主内核（轻量） | `~50 ms` | `~5 MB` | 本地 IDE 辅助、可信仓库快速测试 |
| 加固 Docker（drop caps + seccomp） | 共享宿主内核（命名空间） | `~400 ms` | `~30 MB` | 内部 CI 仓库构建、常规单测（禁用 Docker socket） |
| gVisor（用户态内核） | 强（拦截大部分 syscall） | `~800 ms` | `~80 MB` | 多租户云端 Coding Agent、半可信依赖安装 |
| Firecracker / Kata MicroVM | 极强（独立 Guest 内核） | `~1,500 ms` | `~128 MB` | 不可信外部代码审查、公开 webhook、对抗样本执行 |

命令准入绝不能只靠字符串黑名单（无法防管道、解释器、符号链接与路径穿越），必须按 L0-L4 分级：

| 级别 | 典型命令 / 动作 | 准入控制策略 |
| --- | --- | --- |
| L0 观察 | `git diff`、lint、读测试日志 | 只读 sandbox 自动执行 + 审计 |
| L1 Workspace 变更 | 格式化、改代码、跑单测 | `workspace-write`、CPU/内存/PID 配额、diff 证据 |
| L2 受控网络 | 拉取锁定依赖、调测试 API | allowlist egress proxy、DNS/redirect 再校验、禁 RFC1918/metadata |
| L3 受限 Host / Node | 硬件诊断、访问受控构建节点 | 绑定 canonical command AST/digest、cwd、短 TTL、人工审批 |
| L4 特权 / 不可逆 | 生产部署、删库、改 IAM 权限 | 变更单 / 双人批准、后端鉴权、可回滚与 effect 对账 |

### 2.3 逃逸与降级状态机

```text
admitted -> sandboxed -> boundary_blocked -> promotion_requested
  -> [approved (bound command_digest + cwd + TTL)] -> constrained_host_exec -> completed
  -> [denied | sandbox_unavailable | plan_mismatch] -> fail_closed
```

> 关键注意：域名 allowlist **不是** HTTPS 内容审查。若内置代理不终止 TLS，则必须保证白名单域名本身可信，并拒绝 RFC1918 私网、loopback 敏感端口与 `169.254.169.254` 云 metadata 地址。

### 2.4 四类 Runtime 沙箱边界映射

| Runtime | 沙箱机制与默认行为 | 必配生产加固项 | 关键易踩坑点 |
| --- | --- | --- | --- |
| Claude Code | Seatbelt（macOS）/ bwrap（Linux）隔离 Bash；[Sandboxing](https://code.claude.com/docs/en/sandboxing) | 开启 `failIfUnavailable=true`、`allowUnsandboxedCommands: false`，显式 deny-read 私钥路径 | Read/Edit 与 Computer Use 不走 Bash sandbox；只禁 `WebFetch` 不防 Bash `curl`（见 [Admin setup](https://code.claude.com/docs/en/admin-setup)） |
| Codex | `read-only` / `workspace-write` + managed proxy；[Running Codex safely](https://openai.com/index/running-codex-safely/) | 管理员锁定 `allowed_sandbox_modes` 与域名 allow/deny，事件上报 OpenTelemetry | Full Auto 默认是当前目录无网 sandbox，非无限权限（见 [CLI Getting Started](https://help.openai.com/en/articles/11096431)） |
| OpenClaw | `exec` 路由至 sandbox / gateway / node；[Exec tool](https://docs.openclaw.ai/tools/exec) | 显式 `host=sandbox` 防 fail-open；审批绑定 canonical plan；限制 `/elevated full` | `host=auto` 在 sandbox 未激活时会落回 gateway；见 [Exec approvals](https://docs.openclaw.ai/tools/exec-approvals) |
| Hermes | Docker 默认 drop caps + `no-new-privileges` + PID 限额；[Security](https://hermes-agent.nousresearch.com/docs/user-guide/security/) | `docker_forward_env` 显式白名单；无网阶段设 `terminal.docker_network=false` | 持久容器跨 session 复用易残留 repo/token，须按 task/tenant 重建（见 [Configuration](https://hermes-agent.nousresearch.com/docs/user-guide/configuration/)） |

## 三、可运行代码与量化算例

### 3.1 不可变 `execution_contract` JSON 契约

```json
{
  "run_id": "run_428",
  "execution_class": "workspace_sandbox",
  "fail_if_unavailable": true,
  "allow_unsandboxed_escape": false,
  "repo_sha": "c91e4a0b",
  "image_digest": "sha256:81f39c0e...",
  "writable_roots": ["/workspace", "/tmp/build"],
  "read_denied": ["/home/agent/.ssh", "/var/run/secrets", "/etc/shadow"],
  "network": {"mode": "allowlist", "domains": ["registry.npmjs.org", "api.github.com"], "block_private_cidr": true},
  "secret_refs": ["vault://ci/read-token@v7"],
  "limits": {"cpu": 2, "memory_mb": 4096, "pids": 256, "timeout_sec": 900},
  "promotion": {"host_exec": "approval_required", "policy_rev": "p-2026-12"}
}
```

### 3.2 零依赖 Python 执行准入与 Canonical Plan 审批校验器

模拟控制面在执行 `exec` 或宿主机提权（promotion）时，校验沙箱可用性（fail-closed）、私网/metadata 拦截以及审批 plan 绑定防篡改（参考 OpenClaw canonical plan 语义）：

```python
import hashlib, ipaddress, time
from typing import Dict, Any, List, Optional

def canonical_plan_digest(agent_id: str, session_id: str, cwd: str, argv: List[str], target_host: str) -> str:
    raw = "|".join([agent_id, session_id, cwd, target_host, "\x1f".join(argv)])
    return "sha256:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]

def is_blocked_ip(ip_str: str) -> bool:
    ip = ipaddress.ip_address(ip_str)
    return ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast

def admit_execution(
    req: Dict[str, Any],
    contract: Dict[str, Any],
    sandbox_ready: bool,
    approval: Optional[Dict[str, Any]] = None,
    now_ts: Optional[int] = None,
) -> Dict[str, Any]:
    now = now_ts or int(time.time())

    # 1. 路径安全检查（禁止访问 deny-read 目录）
    for p in req.get("resolved_paths", []):
        if any(p.startswith(denied) for denied in contract["read_denied"]):
            return {"decision": "DENY", "reason": f"read_denied_path:{p}"}

    # 2. 网络 Egress 检查（域名白名单 + 解析后 IP 禁私网/metadata）
    if req.get("egress_domain"):
        if contract["network"]["mode"] == "none":
            return {"decision": "DENY", "reason": "network_disabled"}
        if req["egress_domain"] not in contract["network"]["domains"]:
            return {"decision": "DENY", "reason": f"domain_not_allowed:{req['egress_domain']}"}
        if req.get("resolved_ip") and is_blocked_ip(req["resolved_ip"]):
            return {"decision": "DENY", "reason": f"private_or_metadata_ip_blocked:{req['resolved_ip']}"}

    # 3. 沙箱不可用时强制 fail-closed，拒绝静默降级到 host
    if req["target_host"] == "sandbox":
        if not sandbox_ready and contract["fail_if_unavailable"]:
            return {"decision": "FAIL_CLOSED", "reason": "sandbox_unavailable_no_fallback"}
        return {"decision": "ALLOW_SANDBOX", "reason": "within_contract"}

    # 4. 请求宿主机 / 构建节点提权：必须校验 canonical plan digest 与短 TTL
    digest = canonical_plan_digest(
        req["agent_id"], req["session_id"], req["cwd"], req["argv"], req["target_host"]
    )
    if not approval:
        return {"decision": "PROMOTION_REQUIRED", "plan_digest": digest, "reason": "host_exec_requires_approval"}
    if approval["expires_at"] < now:
        return {"decision": "DENY", "reason": "approval_expired"}
    if approval["plan_digest"] != digest:
        return {"decision": "DENY", "reason": "canonical_plan_mismatch"}
    return {"decision": "ALLOW_PROMOTED_HOST", "plan_digest": digest, "reason": "verified_approval"}

if __name__ == "__main__":
    ct = {
        "fail_if_unavailable": True,
        "read_denied": ["/home/agent/.ssh", "/var/run/secrets"],
        "network": {"mode": "allowlist", "domains": ["api.github.com"]},
    }
    print("DNS rebinding to metadata:", admit_execution(
        {"agent_id": "a1", "session_id": "s1", "cwd": "/workspace", "argv": ["curl"], "target_host": "sandbox",
         "egress_domain": "api.github.com", "resolved_ip": "169.254.169.254"}, ct, True))
    print("Sandbox down:", admit_execution(
        {"agent_id": "a1", "session_id": "s1", "cwd": "/workspace", "argv": ["pytest"], "target_host": "sandbox"}, ct, False))
    d = canonical_plan_digest("a1", "s1", "/workspace", ["git", "status"], "build-node-1")
    print("Tampered argv:", admit_execution(
        {"agent_id": "a1", "session_id": "s1", "cwd": "/workspace", "argv": ["git", "push", "--force"],
         "target_host": "build-node-1"}, ct, True, {"plan_digest": d, "expires_at": int(time.time()) + 60}))
```

### 3.3 逃逸与资源配额量化算例

某 16 vCPU / 64 GB RAM 宿主机承载多租户 Coding Agent 沙箱池（预留 2 vCPU / 8 GB 给宿主 OS、egress proxy 与遥测守护进程）：
- 单沙箱配额：`2 vCPU`（burst 限制）、`4 GB RAM`、`256 PIDs`、`10 GB` 临时盘、`900 s` 超时。
- 按内存硬限制计算，单机最大安全并发为 `(64 - 8) / 4 = 14` 个独立沙箱（若用 Firecracker microVM 额外扣 128 MB/VM，约 13 个）；开启 `pids=256` 可彻底阻断 fork bomb 拖垮宿主机。
- 若改用无网预热镜像池（保留 3 个 warm container），依赖缓存通过只读镜像层挂载，P95 准备耗时可从 `6.2 s` 降至 `1.1 s`，同时避免跨任务写污染。

## 四、生产踩坑与线上排障清单

| 线上现象 | 根因定位 | 关键观测指标 | 最小侵入修复 |
| --- | --- | --- | --- |
| 禁用了 `WebFetch` 但仓库源码仍被传出 | Agent 通过已授权的 Bash 调用 `curl`/`python urllib` | `egress_proxy_denied_bytes` | 在网络层统一收口（`--network=none` + proxy allowlist） |
| 升级宿主 OS 后所有任务默默跑在非沙箱模式 | bwrap 缺内核权限且默认配置允许警告后降级 | `sandbox_fallback_total` | 托管配置强制 `failIfUnavailable=true` 与显式 `host=sandbox` |
| 攻击者通过白名单域名访问内网 Redis / Metadata | Proxy 仅校验 HTTP Host 头，未复检 DNS 解析 IP 与重定向 | `private_cidr_connect_attempts` | Egress proxy 拦截解析后 RFC1918、loopback 与 `169.254.0.0/16` |
| 批准了一次 `git status`，结果执行了 `git push` | 审批规则按命令前缀通配符授权，未锁定完整参数 | `approval_scope_wildcard_count` | 改为绑定 `(agent, session, cwd, argv, host)` 的 canonical digest |
| 租户 B 的任务读到了租户 A 的 npm token | 持久 Docker 容器跨 session 复用且共享 `~/.npmrc` | `sandbox_reuse_cross_tenant` | 改为 per-task 一次性容器或任务结束销毁卷 + tmpfs 凭证 |
| 挂了 `/var/run/docker.sock` 给 Agent 跑集成测试 | 等价于授予宿主机 root 权限，可直接挂载宿主 `/` | `privileged_mount_alerts` | 禁挂宿主 Docker socket，改用 rootless DinD 或独立 microVM |

**验证与事故演练清单**：
- [ ] 沙箱不可用、镜像拉取失败、proxy 不可达时，高风险任务验证确为 fail-closed。
- [ ] 红队演练 `curl | sh`、读取 `.ssh`、探测 `169.254.169.254`、符号链接穿越与挂载 Docker socket。
- [ ] 网络测试覆盖 DNS rebinding、302 redirect、私网 IP、大文件上传与未知域名。
- [ ] 确认 secret 在 stdout、stderr、trace、core dump、shell history 与镜像层均不可见。
- [ ] 演练一键 kill sandbox -> 封禁 egress -> 吊销 Vault lease -> 保留镜像取证 -> 重建干净环境。

::: details 进阶深挖：60 秒面试辩护脚本与追问话术
**30 秒总答法**：我把 Agent 执行边界设计为“先准入、再隔离、再授权、再留证”，通过六层不可互相替代的控制落地：工具策略、进程沙箱、文件系统、网络 egress、短期凭证注入和业务二次鉴权。运行前冻结不可变 `execution_contract`，默认采用无网络、非特权、最小挂载、短寿命的 workspace sandbox，必要外联走审计 proxy 并阻断私网/metadata。任何宿主机或节点提权都必须申请显式 promotion，绑定 canonical command digest、cwd 与短 TTL；沙箱不可用时一律 fail-closed，严禁静默降级。

**加分延展（后 30 秒）**：面试里常被忽略的三个生产细节是：第一，内置文件工具（如 Read/Edit）往往不经过 Bash 沙箱，只禁 `WebFetch` 也拦不住 Bash `curl`，必须工具权限与网络层联动；第二，持久容器虽有命名空间隔离，但不等于任务或租户隔离，必须清理缓存并用 tmpfs 注入短 TTL 凭证；第三，针对不同信任级别选对内核隔离（本地轻量用 Seatbelt/bwrap，多租户不可信代码必须上 gVisor 或 Firecracker microVM）。
:::

## 五、延伸阅读与关联实验

- 内部学习路径：[安全治理与 OWASP LLM 风险](/learn/l4-mastery/03-security-owasp-governance)、[多 Agent 与 Coding Harness 工程](/learn/l3-advanced/06-multi-agent-coding-harness)、[企业级架构综合案例](/learn/l4-mastery/07-enterprise-architecture-capstones)
- 关联实战手册：[Agent 外部连接与 OAuth 凭证生命周期](/interview/agent-connector-identity-lifecycle-playbook)、[长任务 Agent 持续授权与紧急撤权](/interview/agent-continuous-authorization-playbook)、[远程与云端 Agent 生产运行手册](/interview/remote-agent-operations-playbook)
- 官方外部参考：[Claude Code Sandboxing](https://code.claude.com/docs/en/sandboxing)、[Running Codex Safely at OpenAI](https://openai.com/index/running-codex-safely/)、[OpenClaw Exec Approvals](https://docs.openclaw.ai/tools/exec-approvals)、[Hermes Security](https://hermes-agent.nousresearch.com/docs/user-guide/security/)

## 六、高频面试追问

**Q1：如果容器里没有挂载任何 secret，是不是就可以放心开放公网？**
不行。源代码本身、Git 提交历史、商业逻辑、依赖指纹、任务上下文里的用户描述以及运行时产生的临时 token 都是高价值资产，同样可以通过 HTTP POST 或 DNS query 外泄；此外开放公网还允许被注入的 Agent 下载恶意二进制或把容器当跳板发起滥用请求。

**Q2：为什么说普通 Docker 容器不足以隔离来自公网的不可信代码执行？**
普通 Docker 与宿主机共享同一个 Linux 内核。即使 drop 了大部分 capabilities 并启用 seccomp，一旦遇到内核 syscall 漏洞或配置失误（如挂载宿主目录/socket），仍存在提权逃逸风险。多租户云端或公网 PR webhook 执行场景应升级到 gVisor 或 Firecracker/Kata microVM。

**Q3：Agent 需要运行 `docker build` 或 `testcontainers` 做集成测试，又不能挂宿主 Docker socket，怎么办？**
三种安全替代方案：一是把整个任务放进独立 Firecracker microVM，在 microVM 内部运行独立 Docker daemon；二是使用无守护进程构建工具（如 Kaniko / Buildah rootless）；三是把受控构建步骤外包给只接受参数化请求的远端 builder 服务，Agent 无法直接操控宿主机容器运行时。

**Q4：如何防御符号链接（symlink）绕过 `/workspace` 目录限制？**
攻击者可在仓库中提交指向 `/etc/passwd` 或 `~/.ssh/id_rsa` 的符号链接。防御不能靠字符串前缀匹配，必须双管齐下：OS mount namespace 仅把目标 worktree bind-mount 进沙箱根（外部路径在沙箱内根本不可见）；在宿主机侧校验路径时先做 `realpath` 解析并用 `O_NOFOLLOW` 防止 TOCTOU 竞争。

**Q5：为什么不能仅靠字符串黑名单（如禁止 `rm -rf`、`curl`）来做命令审批？**
Shell 表达力等价图灵完备：攻击者可通过 base64 解码执行、变量拼接（`c=cu; ${c}rl`）、`python -c` / `node -e` 内联脚本、`find -delete` 或修改 `PATH` 轻松绕过黑名单。黑名单只适合减少无意误操作，真正安全边界必须依赖进程沙箱、无网代理与 L3/L4 canonical plan 审批。

**Q6：检测到某个运行中的沙箱尝试外泄数据，标准逃逸处置顺序是什么？**
按“止血 -> 断权 -> 留证 -> 溯源”四步在 60 秒内执行：立即阻断该沙箱 egress 网络并暂停进程（`SIGSTOP` 或 freeze cgroup 保留内存现场）-> 吊销该 run 的 Vault lease 与 OAuth capability -> 导出进程树、代理日志、文件 diff 与 `execution_contract` 快照 -> 销毁沙箱并按 `effect_ledger` 核查是否已触发外部副作用。
