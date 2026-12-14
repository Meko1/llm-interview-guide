---
title: "Claude Code 扩展机制：Hooks、MCP、Skills 与 Slash Commands 协同"
stageId: l3-advanced
trackRole: deep-dive
order: 186
difficulty: 进阶
readingTime: 24 分钟
updated: "2026-12"
prerequisites:
  - text: Claude Code 代码架构
    link: /claude-code/architecture
  - text: MCP 协议深入
    link: /agent/mcp
  - text: 提示注入与越狱攻防
    link: /prompt/prompt-injection
outcomes:
  - 能够以“确定性约束（Hooks）vs 概率性能力扩展（MCP / Skills / Commands）”框架做扩展选型
  - 能够编写可落地的 PreToolUse / PostToolUse / Stop Hook 配置与拦截脚本（含退出码契约）
  - 能够理解 Skills 的渐进披露（Progressive Disclosure）加载机制及其相对常驻 System Prompt 的优势
  - 能够把 MCP、Hooks、Skills、Slash Commands 与自定义 Agent 组装为端到端团队工作流（Plugin）
---

# Claude Code 扩展机制（Hooks / MCP / Skills / 命令）

::: tip 对应主线章节
从跨平台协议与生态演进视角学习 MCP、A2A 与插件化 Harness 设计，请见 **[L3-04 工具调用、MCP 与 A2A](/learn/l3-advanced/04-tools-mcp-a2a)** 与 **[L4-01 Harness 工程与持续演进](/learn/l4-mastery/01-harness-and-evolution)**。
:::

> **定位与姊妹页分工**：本页聚焦 **Claude Code 四大扩展机制的职责边界、配置契约、渐进披露与组合编排**。MCP 协议底层 JSON-RPC / 传输层 / 2026 无状态演进见 [MCP 协议深入](/agent/mcp)；内置工具设计见 [工具系统详解](/claude-code/tools)；`CLAUDE.md` 与日常用法见 [最佳实践](/claude-code/best-practices)。

## 一、2025-2026 现状校准：把“建议”与“法律”彻底分开

给生产级编程 Agent 做二次定制，最核心的设计原则可以用一句话概括：

> **Prompt / Skills 是“概率性建议”（教模型怎么干得更好）；Hooks / 权限策略是“确定性法律”（用代码保证红线 100% 不被突破）。**

```text
                    ┌──────────────────┐
                    │  入口与编排层     │  Slash Commands (/review) + Custom Subagents
                    └────────┬─────────┘
             ┌───────────────┴───────────────┐
             ▼                               ▼
  ┌─────────────────────┐         ┌──────────────────────────┐
  │ 确定性纪律（代码强制）│         │ 能力扩展（按需注入/调用） │
  │   Hooks 生命周期     │         │  • MCP   (外部工具与数据) │
  │   Pre/PostToolUse   │         │  • Skills(领域方法与模板) │
  └─────────────────────┘         └──────────────────────────┘
```

### 四大扩展机制选型速查矩阵

| 扩展机制 | 扩展的是什么 | 执行确定性 | 上下文 Token 占用 | 触发方式 | 典型例子 |
| --- | --- | --- | --- | --- | --- |
| **Hooks** | 生命周期强制拦截 / 自动化动作 | **100% 确定性（代码）** | **极低（仅拦截反馈进窗）** | 运行时事件自动触发 | 禁读 `.env`、写后自动 `prettier`、拦截 `git push --force` |
| **MCP** | 外部系统读写工具、资源与数据 | 工具执行确定，**调用时机概率** | 中–高（工具 Schema 占窗） | 模型 Function Calling | 查 PostgreSQL、读 Sentry/Jira/Linear、操控浏览器 |
| **Skills** | 领域知识、SOP、脚手架与模板 | 概率性（模型遵循） | **极低（渐进披露，按需读全文）** | 模型语义匹配或用户显式调用 | 公司 SQL 规约、PR 模板、故障 RCA 写作规范 |
| **Slash Commands** | 高频工作流快捷入口 | 入口确定，步骤概率 | 仅调用时展开 | 用户手动输入 `/cmd [args]` | `/review`、`/release-notes`、`/fix-issue 142` |

## 二、Hooks：确定性生命周期治理

Hooks 挂载在 Agent 运行时的关键事件点上，通过标准 `stdin` 接收 JSON 事件载荷（工具名、参数、会话 ID、工作目录），并通过**进程退出码或 `stdout` JSON** 决定放行、阻断还是向模型注入纠错反馈。

| 常见生命周期事件 | 触发时机 | 能否阻断动作 | 典型工程用途 |
| --- | --- | --- | --- |
| **`PreToolUse`** | 模型发起工具调用后、真实执行前 | **可以**（如 exit 2 阻断） | 拦截 `rm -rf`、禁读/改 `.env`、校验 SQL 必须只读 |
| **`PostToolUse`** | 工具执行完成后、结果回喂前 | 不可撤回（可追加反馈） | 写 `.py`/`.ts` 后自动跑 `ruff`/`eslint --fix`、写审计日志 |
| **`UserPromptSubmit`** | 用户提交消息送给模型前 | 可以 | 扫描输入是否误贴明文密钥/PII、注入上下文标签 |
| **`Notification` / `Stop`** | 等待人工确认或回合即将结束 | `Stop` 可要求继续 | 发送 Slack/桌面提醒；检查是否忘了跑单测 |

### 生产级配置示例（`.claude/settings.json` + 阻断脚本）

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Read|Edit|Write",
        "hooks": [
          {
            "type": "command",
            "command": "python3 .claude/hooks/block_secrets.py",
            "timeout": 5
          }
        ]
      }
    ],
    "PostToolUse": [
      {
        "matcher": "Edit|Write",
        "hooks": [
          {
            "type": "command",
            "command": "python3 .claude/hooks/auto_lint.py",
            "timeout": 15
          }
        ]
      }
    ]
  }
}
```

```python
#!/usr/bin/env python3
"""PreToolUse Hook: 确定性拦截对敏感密钥文件的读写，并返回可行动提示。"""
import json
import os
import sys
from pathlib import Path

BLOCKED_NAMES = {".env", ".env.local", ".env.production", "id_rsa", "id_ed25519"}
BLOCKED_SUFFIXES = (".pem", ".key", ".p12", ".keystore")

def main() -> int:
    payload = json.load(sys.stdin)
    tool_input = payload.get("tool_input", {})
    raw_path = tool_input.get("file_path") or tool_input.get("path") or ""
    if not raw_path:
        return 0

    name = Path(os.path.normpath(raw_path)).name.lower()
    if name in BLOCKED_NAMES or name.endswith(BLOCKED_SUFFIXES):
        # 退出码 2 阻断工具调用，并将 stderr 文本直接回喂给模型说明原因
        sys.stderr.write(
            f"BLOCKED by policy hook: 禁止访问敏感文件 '{name}'。如需查看环境变量结构，请读取 '.env.example'。\n"
        )
        return 2
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
```

> **Hook 工程纪律**：`PostToolUse` 每次 `Edit` 都会触发，**严禁在里面跑 3 分钟的全量构建/集成测试**（会把 Agent 拖死）；只放毫秒–秒级的增量单文件 lint/format，重型测试留给任务收尾阶段。

## 三、MCP 接入：传输层与上下文膨胀治理

MCP（Model Context Protocol）将“M 个 Agent × N 个外部系统”的集成复杂度降至 `M + N`。在 Claude Code 中常见两种配置传输：
- **`stdio`（本地子进程）**：适合本地 Git/SQLite/私有 CLI 包装器，零端口暴露，生命周期随宿主启停。
- **`Streamable HTTP`（远程服务，2025–2026 推荐替代旧 SSE）**：适合企业共享的 Jira、Sentry、文档库、内部网关，支持 OAuth 鉴权、负载均衡与无状态水平扩展。

**最容易踩的 MCP 陷阱 —— Schema 上下文爆炸**：同时挂载 5 个企业级 MCP Server（每个暴露 25 个工具，每个 Schema 约 350 tokens）会直接吃掉 **`5 × 25 × 350 = 43,750` tokens**——还没说一句话，200K 窗口先没了五分之一，且工具选错率明显上升。工程对策：
1. 按项目按需配置 `.mcp.json`，关闭当前仓库无关的 Server；
2. 对只读查询类场景使用**工具延迟加载 / Tool Search（按需发现 Schema）**；
3. 锁定第三方 MCP Server 版本与工具定义哈希，防范 **Tool Poisoning / Rug Pull** 间接注入。

## 四、Skills：渐进披露（Progressive Disclosure）与跨工具复用

Skills 是一套轻量开放目录规范（核心为 `SKILL.md` + 可选 `scripts/`、`references/`、`examples/`）：

```text
.claude/skills/sql-migration/
├── SKILL.md              # YAML frontmatter (name, description) + 精简 SOP
├── references/
│   └── lock_safety.md    # 仅在涉及大表 DDL 时按需读取
└── scripts/
    └── check_ddl.py      # 确定性校验脚本（不占用上下文逻辑推理）
```

**三层渐进披露模型**：
1. **L1 目录层（常驻）**：会话启动时只注入每个 Skill 的 `name` + `description`（每条约 30–60 tokens），装 40 个 Skill 也仅占 ~2K tokens；
2. **L2 正文层（触发加载）**：仅当当前任务匹配 `description` 时，模型才 `Read` 该 `SKILL.md` 正文（建议控制 <= 500 行）；
3. **L3 附属资源层（按需执行）**：详细参考表与校验脚本放子目录，需要时才读或直接通过 `Bash` 执行（只把脚本精简 stdout 放进窗口）。

## 五、端到端协同模式与常见排障表

成熟的团队会把 `Slash Command + Custom Agent + Skill + MCP + Hook` 打包成一个可版本化分发的 **Plugin**：

```text
开发者输入 /sec-audit HEAD~3..HEAD
  └─▶ 1. Slash Command 展开参数与目标范围
        └─▶ 2. 派生只读 Custom Agent (security-reviewer, 禁用 Edit/Write)
              ├─ 3. 加载 Skill (company-owasp-checklist/SKILL.md) 套用内部审计口径
              ├─ 4. 调用 MCP (internal-cve-db) 查询依赖组件已知漏洞
              └─ 5. Hooks 全程护航: PreToolUse 禁读 .env / PostToolUse 写入合规审计日志
```

| 故障现象 | 常见根因 | 修复方案 |
| --- | --- | --- |
| **Skill 写了但模型从来不主动触发** | `description` 写得太抽象（“帮助处理数据库”），缺少具体触发词与场景边界 | 在 `description` 明确写出 `Use when ...` 的具体关键词、文件类型与反例（`Not for ...`） |
| **把 10 条 SOP 全塞进 `CLAUDE.md`，导致简单任务也极贵** | 混淆了“每次必用规约”与“特定任务专长” | `CLAUDE.md` 只留全局高频约定（<= 150–200 行），低频重型 SOP 拆成按需加载的 **Skills** |
| **PreToolUse Hook 拦截了 `Read .env`，但 Agent 用 `Bash: cat .env` 绕过** | `matcher` 只匹配了 `Read\|Edit\|Write`，遗漏了 `Bash` / `Grep` | 同时对 `Bash`/`Grep` 加 Hook 校验，并用 **OS 文件权限/容器不挂载 `.env`** 做最终防线 |
| **Hook 脚本报错导致所有工具全部瘫痪** | 脚本依赖未安装的包、超时或路径用相对路径在子目录执行失败 | 使用仓库根目录环境变量定位脚本、设短 `timeout`、在 CI 对 Hook 脚本本身跑单测 |
| **团队拉取不受信任的开源仓库后 Hook 自动执行恶意命令** | 仓库级 `.claude/settings.json` 或 `.mcp.json` 含未审计命令 | 首次打开陌生仓库**必须审阅并确认信任**项目级 Hooks 与 MCP 配置，企业托管策略可锁白名单 |

## 六、延伸阅读

- [MCP 协议深入](/agent/mcp)：JSON-RPC、Streamable HTTP 与 OAuth 安全机制
- [Claude Code 最佳实践](/claude-code/best-practices)：`CLAUDE.md` 瘦身与团队协作落地
- [Claude Code 子 Agent 与多 Agent](/claude-code/subagents)：自定义 Agent 工具过滤与隔离
- [提示注入与越狱攻防](/prompt/prompt-injection)：MCP Tool Poisoning 与 Rug Pull 防护

## 七、高频面试追问

**Q1：Hooks、Skills 和 `CLAUDE.md` 三者到底怎么划分边界？**
- **`CLAUDE.md`**：**全局高频、每次会话都需要**的精简项目背景与常用命令（建议短小常驻）；
- **`Skills`**：**特定任务才需要**的重型方法论、模板与配套脚本（按需渐进披露，省 Token）；
- **`Hooks`**：**零容忍、必须 100% 确定执行**的安全拦截、格式化与审计逻辑（代码强制，不靠模型自觉）。

**Q2：什么时候该把一个能力做成 MCP Server，什么时候用“Skill + 现有 CLI（如 `gh` / `kubectl`）”更划算？**
如果目标系统已有成熟、文档清晰、鉴权完备的本地 CLI（如 `git`、`gh`、`aws`、`psql`），直接用 **Skill 教模型调用 CLI** 往往更轻量——**零常驻 Schema Token 占用**、无需维护额外 Server 进程；当需要**统一远程 OAuth 鉴权、细粒度 RBAC 审计、跨端/无 Shell 环境（Web/IDE/沙箱）复用或返回结构化资源**时，MCP Server 的标准化优势才真正胜出。

**Q3：为什么渐进披露（Progressive Disclosure）能同时提升准确率和降低成本？**
把 30 份不同领域的 SOP 一次性塞进 System Prompt，不仅每轮多付数万 Token 账单，还会让不相关规则彼此干扰（Context Confusion，例如写前端 CSS 时被后端数据库迁移规则分散注意力）。渐进披露只在需要时加载对应的 1–2 个 Skill，既保住了全局前缀精简，又显著提升了指令遵循信噪比。

**Q4：PreToolUse Hook 返回阻断时，为什么“返回清晰理由”比“静默拒绝”效果好得多？**
如果 Hook 只返回 `Permission Denied` 而不给原因，模型往往以为是临时权限或路径写法问题，接着反复换 `sed`、`python -c`、`cat` 等变体继续试探（既烧 Token 又像在绕过策略）；把明确原因与合法替代路径写进回喂消息（如“禁止读 `.env`，请改读 `.env.example`”），模型通常 1 拍内就能转向正确方案。

**Q5：在企业里统一分发 Hooks、Skills 和 MCP 时，最大的安全风险是什么？**
**供应链与恶意仓库风险**。项目级 Hook 本质是“在开发者本机自动执行的任意 Shell 脚本”，第三方 MCP Server 则同时拥有工具执行权与向模型上下文注入文本的能力。企业级治理必须做到：1）陌生仓库首次加载强制人工审核信任；2）内部 Plugin / MCP 走私有签名注册表与版本哈希锁定；3）企业托管策略（Managed Settings）禁止下层覆盖安全 Deny 规则。
