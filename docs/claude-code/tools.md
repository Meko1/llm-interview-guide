---
title: "Claude Code 工具系统详解：ACI 设计、精准 Diff、搜索与 Bash 防护"
stageId: l3-advanced
trackRole: deep-dive
order: 184
difficulty: 进阶
readingTime: 23 分钟
updated: "2026-12"
prerequisites:
  - text: Claude Code 代码架构
    link: /claude-code/architecture
  - text: Function Calling 与 MCP
    link: /agent/function-calling-mcp
  - text: 编程 Agent 底层架构与机制
    link: /engineering/coding-agent-internals
outcomes:
  - 能够按 ACI（Agent-Computer Interface）原则设计低歧义、易自纠错的工具 Schema 与描述
  - 能够解释 Read 分段防爆、Edit 唯一匹配替换（vs 整文件覆写）与 Write 原子写的工程取舍
  - 能够对比 ripgrep Agentic Search 与预建向量代码索引的精确度、时效性与成本边界
  - 能够设计 Bash 命令 AST 拆分校验、输出截断与双轨任务管理（TodoWrite vs Task）
---

# Claude Code 工具系统详解

::: tip 对应主线章节
从通用协议与 Harness 角度学习工具定义、MCP 与 A2A 协同，请见 **[L3-04 工具调用、MCP 与 A2A](/learn/l3-advanced/04-tools-mcp-a2a)** 与 **[L3-06 多 Agent 与编程 Harness](/learn/l3-advanced/06-multi-agent-coding-harness)**。
:::

> **定位与姊妹页分工**：本页聚焦 **Claude Code 内置核心工具的接口契约（ACI）、安全防护与输出预算控制**。六层架构与并发中间件见 [代码架构](/claude-code/architecture)；权限优先级与 Compaction 见 [核心机制](/claude-code/mechanisms)；外部 MCP / Hooks 扩展见 [扩展机制](/claude-code/extensibility)；跨产品 Agentic Search 原理见 [编程 Agent 底层架构与机制](/engineering/coding-agent-internals)。

## 一、2025-2026 现状校准：ACI（Agent-Computer Interface）与人机接口同样重要

Anthropic 在多篇工程实践中强调：**把花在调优 Prompt 上的同等精力，投入到工具接口（ACI）设计上，往往能换来更大的成功率跃升。**

核心第一性认知始终不变：**模型不执行任何真实操作**——它只输出结构化的 `{name, input}` 调用意图，宿主运行时负责参数校验、Hook 拦截、权限裁决、真实执行与结果回喂。2025–2026 年生产级编程 Agent 的工具集设计呈现三大收敛：
1. **宁少勿滥、正交清晰**：与其塞给模型 80 个高度重叠的细碎工具（导致上下文膨胀与路由混淆），不如提供 **10–15 个正交的高杠杆原生工具**，把长尾能力交给 `Bash` 与按需搜索加载的 MCP。
2. **报错信息面向 LLM 可行动（Actionable Errors）**：工具失败时不仅返回 `exit 1`，还要指明**错因与下一步修正建议**（例如“`old_string` 在文件中匹配到 3 处，请增加前后 2 行上下文使其唯一，或传 `replace_all=true`”）。
3. **强制 poka-yoke（防呆设计）**：把容易出错的参数格式（如让模型手算 diff 行号、转义 JSON 内嵌多行代码）改成模型天然擅长的形式（绝对路径、原文子串精确匹配）。

## 二、内置工具矩阵与元数据契约

| 工具类别 | 代表工具 | 只读 / 并发安全 | 上下文开销风险 | 核心防呆 / 安全机制 |
| --- | --- | --- | --- | --- |
| **文件读取** | `Read` | 是（可并行） | 高（大文件） | 行号 `offset/limit` 分段、单行超长截断、修改时间（mtime）追踪 |
| **文件编辑** | `Edit` | **否（串行）** | 低 | **编辑前必须先读过（Read-Before-Edit）** + `old_string` 唯一匹配 |
| **文件写入** | `Write` | **否（串行）** | 中 | 临时文件 + `os.replace` 原子写，防止中途崩溃留半截文件 |
| **文件导航** | `Glob` | 是（可并行） | 低 | 遵守 `.gitignore`、结果按修改时间倒序并截断条目上限 |
| **内容搜索** | `Grep` | 是（可并行） | 中–高 | 基于 **ripgrep**、默认仅返回匹配文件路径或 `head_limit` 预览 |
| **命令执行** | `Bash` | **视命令 AST** | **极高（日志）** | 语法解析拆分、危险模式拦截、超时杀进程组、头尾截断 |
| **任务追踪** | `TodoWrite` | 否（内存态） | 极低 | 单 Agent 多步进度锚定，防长任务遗漏验收项 |
| **子任务派生** | `Task` / `Agent` | 视子工具集 | **隔离（省主窗）** | 独立上下文 + 工具白名单过滤 + 只回传摘要 |

## 三、三大核心工具深度设计剖析

### 3.1 文件编辑：`old_string -> new_string` vs Unified Diff vs 整文件覆写

| 编辑协议 | 优点 | 模型易犯错误 | Token 消耗（改 1000 行文件中的 3 行） |
| --- | --- | --- | ---: |
| **整文件覆写 (`Write`)** | 协议最简单 | 偷懒写 `// ... 其余代码省略` 导致**误删大量生产代码** | ~8,000 output tokens（极慢极贵） |
| **Unified Diff (`@@ -12,5 +12,7 @@`)** | Git 原生格式 | LLM 极不擅长心算精确 hunk 行号与行数，patch 频繁失败 | ~80 output tokens |
| **精确锚点替换 (`Edit`)** | 无需算行号、唯一匹配强制精确定位、diff 干净 | 空白缩进差异或短片段匹配多处（可通过报错立刻自修复） | **~90 output tokens** |

**Read-Before-Edit + 乐观并发校验**：运行时记录每个文件上次 `Read` 时的 `mtime` / 内容哈希。若模型未读过该文件就试图 `Edit`，或文件在 `Read` 之后被用户/其他进程改动过，工具立刻拒绝并要求重新读取——彻底避免**盲改覆盖人类刚写的代码**。

### 3.2 Agentic Search（ripgrep） vs 向量代码索引

| 维度 | Agentic Search (`Glob` + `Grep` + `Read`) | 预建 Embedding 向量索引 |
| --- | --- | --- |
| **代码时效性** | **100% 实时**（刚 `Edit` 完下一毫秒就能搜到） | 存在索引同步延迟，切分支/重构易过期 |
| **精确标识符/符号查找** | **100% 精确**（正则、字面量、函数调用点） | 向量易被语义相近但无关的同名方法混淆 |
| **安全与隐私面** | 纯本地执行，无需把私有代码库上传第三方索引 | 需维护索引存储、ACL 权限同步与加密 |
| **跨百万行模糊概念定位** | 需多轮 `Grep` 探索，消耗较多往返轮次 | **首跳语义召回更快** |

> **2026 共识**：对绝大多数中小到中型代码仓（< 50 万行），**`Glob`/`Grep` + 强模型多步探索**已稳定胜过朴素 RAG 代码切块；在千万行级超大型 Monorepo 中，最佳形态是 **Agentic Search + LSP（Language Server Protocol：精确 `goToDefinition` / `findReferences`）**，仅在极模糊需求时辅以轻量语义索引。

### 3.3 Bash 工具安全校验与防呆（可运行 Python 示例）

```python
import os
import tempfile
from pathlib import Path
import shlex

DANGEROUS_TOKENS = {"&&", "||", ";", "|", "`", "$(", ">", ">>"}
SAFE_READONLY_BINARIES = {"ls", "cat", "head", "tail", "wc", "pwd", "which", "rg", "grep", "find"}

def safe_edit_file(
    path: Path,
    old_string: str,
    new_string: str,
    read_mtimes: dict[str, float],
    replace_all: bool = False,
) -> str:
    """带 Read-Before-Edit 校验、唯一性断言与原子写盘的安全 Edit 实现。"""
    key = str(path.resolve())
    if key not in read_mtimes:
        return "ERROR: 编辑前必须先调用 Read 读取该文件，请先 Read 再重试。"
    current_mtime = path.stat().st_mtime
    if abs(current_mtime - read_mtimes[key]) > 1e-6:
        return "ERROR: 文件在上次 Read 后已被外部修改，请重新 Read 获取最新内容。"

    content = path.read_text(encoding="utf-8")
    count = content.count(old_string)
    if count == 0:
        return "ERROR: 未找到 old_string，请核对缩进空格与换行符。"
    if count > 1 and not replace_all:
        return f"ERROR: old_string 匹配到 {count} 处，请增加前后上下文使其唯一，或设 replace_all=true。"

    updated = content.replace(old_string, new_string) if replace_all else content.replace(old_string, new_string, 1)
    # 原子替换：同目录写临时文件 -> fsync -> os.replace
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=".edit_tmp_")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as tmp:
            tmp.write(updated)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise

    read_mtimes[key] = path.stat().st_mtime
    return f"OK: 已替换 {count if replace_all else 1} 处。"

def quick_readonly_check(command: str) -> tuple[bool, str]:
    """保守型只读预判（生产环境应叠加 tree-sitter-bash AST 与 OS 沙箱）。"""
    if any(tok in command for tok in DANGEROUS_TOKENS):
        return False, "包含复合操作符/重定向/命令替换，需完整 AST 校验或人工确认"
    try:
        parts = shlex.split(command)
    except ValueError as exc:
        return False, f"Shell 语法解析失败: {exc}"
    if not parts:
        return False, "空命令"
    cmd = parts[0]
    if cmd == "git" and len(parts) >= 2 and parts[1] in {"status", "diff", "log", "branch", "show"}:
        # 防止 git -c / --output 等隐蔽写参数
        if any(p.startswith(("-c", "--output")) for p in parts[1:]):
            return False, "包含潜在副作用 git 选项"
        return True, "只读 git 查询"
    if cmd in SAFE_READONLY_BINARIES:
        if cmd == "find" and any(p in {"-delete", "-exec", "-execdir"} for p in parts):
            return False, "find 含写/执行参数"
        return True, "白名单只读命令"
    return False, f"非白名单命令: {cmd}"
```

## 四、任务管理双轨：`TodoWrite` vs `Task`

| 维度 | `TodoWrite`（待办清单） | `Task` / 子 Agent（子任务） |
| --- | --- | --- |
| **定位** | 自己的工作草稿进度条 | 外包给独立承包商的子任务 |
| **持久化范围** | 当前会话内存 / Transcript | 独立子会话 + 可选文件系统状态 |
| **上下文关系** | **共享主上下文**（极小开销） | **完全隔离上下文**（只回传结论） |
| **并发能力** | 单线程顺序勾选 | 支持多子任务并行 |
| **典型场景** | 5 步线性改动（改模型 -> 改接口 -> 补单测 -> 跑 lint） | 同时调研 3 个陌生模块、并行修补多个独立包 |

## 五、常见踩坑与排障表

| 现象 | 常见根因 | 修复方案 |
| --- | --- | --- |
| **一次 `Grep` 匹配 12,000 行把上下文撑爆** | 模型搜了高频词（如 `import` / `error`）且工具默认返回全部匹配行 | `Grep` 默认设 **`files_with_matches` 模式** + `head_limit=50`，提示模型缩小 `path`/`glob` |
| **模型反复用 `Bash` 调 `cat`/`sed` 而不是专用工具** | 专用工具描述未说明优先级，或缺少 `offset/limit` 能力 | 在 `Bash` 工具描述中明确引导“读/搜/改文件优先用 `Read`/`Grep`/`Edit`”，便于细粒度权限审计 |
| **测试日志截断后丢掉了真正的报错行** | 只保留了 `stdout` 的**前 4,000 字符**，而 `pytest`/`tsc` 失败摘要全在末尾 | 采用**头尾双端保留（如前 20% + 后 80%）**，并把完整日志落盘返回路径 |
| **Windows / Linux 换行符 CRLF 导致 `Edit` 反复匹配失败** | 模型输出 `\n`，而磁盘文件是 `\r\n` | 工具层读取时记录原始行尾风格，匹配时做规范化并在写回时保留原 CRLF |
| **后台启动 dev server 导致 `Bash` 工具永久卡死** | 子进程继承了 `stdout/stderr` 管道未关闭，直到超时才中断 | 提供显式 `run_in_background` 模式或要求重定向输出并独立管理后台任务生命周期 |

## 六、延伸阅读

- [Claude Code 子 Agent 与多 Agent](/claude-code/subagents)：`Task` 工具隔离与 Worktree 并发
- [Claude Code 扩展机制](/claude-code/extensibility)：用 `PreToolUse` / `PostToolUse` Hook 包裹工具
- [Function Calling 与 MCP](/agent/function-calling-mcp)：工具 Schema 设计与协议标准
- [Agent 沙箱执行边界手册](/interview/agent-sandbox-execution-boundaries-playbook)：OS 级隔离与网络白名单

## 七、高频面试追问

**Q1：为什么 `Edit` 工具强烈要求 `Read-Before-Edit` 和 `old_string` 唯一匹配？**
`Read-Before-Edit` 保证模型基于磁盘上的**最新真实内容**修改（配合 `mtime` 校验还能防止静默覆盖人类刚改的代码）；`old_string` 唯一匹配则逼迫模型提供足够辨识度的上下文锚点，如果匹配 0 次或多次就安全失败并返回可行动报错，杜绝“误改了同名函数/另一个分支里的相似代码”。

**Q2：为什么大输出截断应该保留“头小尾大”而不是简单 `text[:8000]`？**
编译、测试、安装依赖（`pytest`、`cargo test`、`npm run build`）的输出开头通常是环境版本和成百上千条 `PASSED` 信息，真正定位故障的 **AssertionError、堆栈回溯与 Failed Summary** 绝大多数出现在末尾。保留头部约 15%–20%（看启动配置）+ 尾部 75%–80%（看最终报错）+ 完整日志落盘路径，信噪比最高。

**Q3：为什么有了 `Bash`（万能工具），还要单独提供 `Read`、`Edit`、`Grep`、`Glob`？**
三个核心原因：1）**权限最小化与可审计性**——可以安全地把 `Read`/`Grep` 设为自动 `Allow`，而把 `Bash` 锁为 `Ask`，否则 `cat` 和 `rm` 混在同一个工具里极难管控；2）**结构化 UI 渲染**——专用工具能清晰渲染彩色 Diff 和文件路径；3）**跨平台与防呆**——避免模型拼错 `sed -i`（macOS vs GNU 参数差异）或引号转义损坏文件。

**Q4：同样是查找代码，LSP（Language Server Protocol）相对 ripgrep 补齐了什么短板？**
`ripgrep` 是纯文本正则匹配，遇到**同名重载方法、接口多态实现、类型别名、跨文件 re-export 或注释里的同名词**时会产生大量误报或漏报；LSP 理解语言的完整 AST 与类型系统，能 100% 精确返回 `goToDefinition`、`findReferences` 和实时编译诊断（diagnostics）。二者互补：`rg` 搜文本快、零启动成本；LSP 查类型/引用最准。

**Q5：为什么 `find . -name "*.log" -delete` 或 `git -c ...` 会绕过简单的只读命令白名单？**
很多看似“查询类”的 Unix 工具内置了执行或写盘参数（如 `find -exec / -delete`、`sed -i`、`awk system()`、`tar --checkpoint-action=exec`、`git -c core.pager=...`）。因此只读判定必须采用**默认拒绝（Fail-Closed）**策略：只对明确审计过的无副作用子命令与参数组合放行，任何未知 flag、管道重定向或子 Shell 替换一律升级为 `Ask` 并依托 OS 沙箱兜底。
