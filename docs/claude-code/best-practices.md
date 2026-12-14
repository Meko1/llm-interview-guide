---
title: "Claude Code 最佳实践：CLAUDE.md、验证闭环、成本账本与安全基线"
stageId: l3-advanced
trackRole: deep-dive
order: 187
difficulty: 基础
readingTime: 23 分钟
updated: "2026-12"
prerequisites:
  - text: Claude Code 功能总览
    link: /claude-code/overview
  - text: Claude Code 核心机制
    link: /claude-code/mechanisms
  - text: Claude Code 扩展机制
    link: /claude-code/extensibility
outcomes:
  - 能够编写高信噪比、低 Token 占用的 CLAUDE.md，并合理拆分到子目录与 Skills
  - 能够落地“探索 -> Plan -> 小步实现 -> 自动验证 -> Diff 审查”的六步高可靠工作流
  - 能够通过会话边界、缓存前缀、模型分级与上下文预算将长任务 Token 费用压降 50% 以上
  - 能够为个人与团队建立最小权限配置、Hook 护栏与 CI 自动化安全基线
---

# Claude Code 最佳实践与高效用法

::: tip 对应主线章节
从全团队研发效能与 Harness 持续演进角度评估 AI 编程落地，请见 **[L3-06 多 Agent 与编程 Harness](/learn/l3-advanced/06-multi-agent-coding-harness)** 与 **[L4-01 Harness 工程与持续演进](/learn/l4-mastery/01-harness-and-evolution)**。
:::

> **定位与姊妹页分工**：本页是 Claude Code 板块的**实操落地手册**，把前五页的架构与机制转化为可直接复制的模板、成本算例与检查清单。底层原理见 [核心机制](/claude-code/mechanisms)；Hooks/MCP/Skills 写法见 [扩展机制](/claude-code/extensibility)；企业级 PR 交付门禁见 [Agent 代码审查与交付手册](/interview/agent-code-review-delivery-playbook)。

## 一、2025-2026 现状校准：拉开 5 倍效能差距的不是“魔法提示”

经过 2025–2026 年大量工程团队的真实使用复盘，高手与新手用同一款编程 Agent 的产出质量差异，核心集中在四个可复制习惯：

1. **先给验证手段，再让它写代码**：只要告诉 Agent 怎么跑单测、类型检查、截图或接口 curl 验证，它的端到端修复率会从“碰运气”跃升到稳定交付；没有验证器时，Agent 只能靠“看起来像对的”交差。
2. **`CLAUDE.md` 贵精不贵长**：把 1,500 行团队 Wiki 原封不动贴进 `CLAUDE.md` 会稀释注意力并抬高每轮费用；实测 **80–200 行、只写“代码里看不出来的命令、架构边界与高频踩坑”**效果最好。
3. **像管理 RAM 一样管理会话**：一个会话只做一件事，完成即 `/clear`；重度调研外包给只读子 Agent；不要在一个 180K tokens 的脏会话里连续做 5 个无关需求。
4. **“人守两端、AI 跑中间”**：人类把控最前头的**需求规格与 Plan 审批**，以及最后头的 **`git diff` 审查与架构把关**；中间繁琐的检索、编码、跑测、修类型报错交给循环自动跑完。

## 二、高杠杆 `CLAUDE.md` 编写规范与模板

判断一句话**该不该写进根目录 `CLAUDE.md`** 的黄金测试：**“如果删掉这行，Agent 会不会犯错？且它是不是几乎每次会话都会用到？”** 若两个答案不都是“是”，就删掉或下沉到子目录 `CLAUDE.md` / 按需 `SKILL.md`。

| 应该放进 `CLAUDE.md` | 不应该放进 `CLAUDE.md` | 正确归宿 |
| --- | --- | --- |
| 精确的 `build / test / single-test / lint` 命令 | 代码格式化细节（2 空格、分号、单引号） | `prettier` / `ruff` + **`PostToolUse` Hook** |
| 非显而易见的架构禁区与模块边界 | 完整目录树拷贝（极快过期，Agent 自己会 `Glob`） | 删除 |
| 历史真实踩坑（如特殊环境变量、Mock 约定） | 仅某类任务才用的 400 行发布 SOP | 拆成按需加载的 **`SKILL.md`** |
| 禁止触碰的核心表/目录与迁移纪律 | 明文 API Key、密码、内网敏感地址 | Secret Manager + `.env.example` |

### 可直接套用的精简 `CLAUDE.md` 模板（~35 行）

```markdown
# Project: Billing API (Node 22 + TypeScript + PostgreSQL)

## Commands
- Install: `pnpm install --frozen-lockfile`
- Typecheck: `pnpm typecheck`
- Single test: `pnpm vitest run path/to/file.test.ts` (优先跑单文件，收尾再跑全量)
- Lint: `pnpm lint`
- DB migration (禁止手改已合并迁移): `pnpm drizzle-kit generate`

## Architecture & Conventions
- 金额一律以 **整数“分”（cents, bigint/integer）** 存储与计算，严禁使用 JS float。
- 路由层 (`src/routes/`) 只做 Zod 校验与 DTO 映射，业务逻辑必须放在 `src/services/`。
- 所有写接口必须支持 `Idempotency-Key` 请求头；跨表写必须包裹在 `db.transaction` 内。
- 外部 HTTP 调用必须使用 `src/lib/http.ts` 封装（内置超时与 OTel 追踪），勿直接调用裸 `fetch`。

## Verification Before Done
1. 修改 `src/` 后必须运行受影响单测与 `pnpm typecheck`。
2. 不要修改 `packages/legacy-sdk/`（冻结兼容包）；如需变更先说明方案并征求确认。
3. 严禁读取或提交 `.env*`、私钥与生产 dump 文件。
```

> **持续演进技巧（Compound Engineering）**：每当 Agent 在你的仓库里**踩了一次非平凡的坑**（比如跑错了测试命令、误用了已废弃的内部 helper），顺手往 `CLAUDE.md` 补一行简短的反例记录（并在 PR review 时一起提交）——几周后，整个团队的 Agent 准确率就会显著复利提升。

## 三、六步高可靠日常工作流

```text
[1. 明确验收]  给具体复现步骤 / 输入输出样例 / 单测路径（拒绝模糊需求）
      │
[2. 探索调研]  大范围读码先开只读模式或派生 Explore 子 Agent（保护主窗口）
      │
[3. 计划审批]  复杂/跨 >=3 文件改动必开 Plan Mode ──▶ 人工审改动清单与边界
      │
[4. 小步实现]  拆成可独立验证的小步（先写失败单测 TDD -> 实现 -> 跑绿）
      │
[5. 确定性自验] 跑单测 + typecheck + lint（UI 改动配浏览器截图核验）
      │
[6. 人工收口]  git diff 逐块审查 -> 删多余调试代码 -> 干净 commit -> /clear
```

### 强效 Prompt vs 低效 Prompt 对照

| 维度 | 低效写法（容易改偏/瞎猜） | 高效写法（一次命中率高） |
| --- | --- | --- |
| **修 Bug** | “登录接口好像有 bug，修一下” | “用户 token 过期后 `POST /api/orders` 返回 500 而非 401；见 `src/middleware/auth.ts`。先补复现单测再修复，跑 `pnpm vitest run auth.test.ts` 验证。” |
| **加功能** | “帮我加个导出 Excel 功能” | “参考 `src/routes/users-export.ts` 的流式 CSV 模式，为订单列表加导出接口；限单次 <= 10,000 行、保留现有 RBAC 校验，先给 Plan 再动手。” |
| **重构** | “把整个仓库代码优化得更干净” | “仅将 `src/services/invoice.ts` 的日期处理统一迁到 `src/lib/time.ts`；保持外部函数签名与既有单测零改动。” |

## 四、成本量化账本与 5 个省钱抓手

假设某 20 轮交互任务，若每轮平均累积上下文 `80K` tokens，对比“无缓存 + 全用旗舰”与“前缀缓存 + 上下文治理 + 模型分级”的估算差异（按常见前沿模型公开价量级示意：旗舰输入 `USD 3.0 / 1M`、缓存读 `USD 0.3 / 1M`、输出 `USD 15.0 / 1M`）：

| 策略组合 | 20 轮累计输入 | 缓存命中率 | 输出 (20 轮) | 估算单任务费用 | 相对节省 |
| --- | ---: | ---: | ---: | ---: | ---: |
| **基线：脏会话 + 缓存失效 + 单旗舰** | 1.60M tokens | 0% | 12K tokens | **USD 4.98** | 基准 |
| **优化 1：稳定前缀 + 集中会话命中缓存** | 1.60M tokens | 85% | 12K tokens | **USD 1.31** | **-73.7%** |
| **优化 2：+ 子 Agent 隔离 + `/clear` 控窗** | 0.65M tokens | 85% | 12K tokens | **USD 0.64** | **-87.1%** |

五大最高 ROI 省钱动作：
1. **保住 Prompt Caching 命中**：不要在会话中途频繁改 `CLAUDE.md` 或开关 MCP Server；同一任务尽量连续推进，避免每次隔 10 分钟回来导致缓存 TTL 过期重建。
2. **用单文件测试替代全量测试**：迭代期跑 `pytest tests/test_auth.py -q`（输出 20 行），只在收尾跑 1 次全量套件，避免把 5,000 行测试日志反复灌进上下文。
3. **重探索丢给低价子 Agent**：读 20 个文件找调用链用轻量快模型子 Agent，只把 300 字结论带回旗舰主窗口。
4. **及时 `/clear` 或 `/compact`**：完成一个 PR / 切换任务立刻 `/clear`；阶段切换时带重点指令执行 `/compact`。
5. **用 `.claudeignore` 屏蔽大噪音目录**：排除生成代码、静态数据、大型 JSON dump 与 lockfile，防止误读。

## 五、个人与团队最小安全基线（`.claude/settings.json`）

```json
{
  "permissions": {
    "allow": [
      "Read",
      "Glob",
      "Grep",
      "Bash(git status)",
      "Bash(git diff*)",
      "Bash(git log*)",
      "Bash(pnpm typecheck)",
      "Bash(pnpm vitest run*)"
    ],
    "ask": [
      "Bash(git push*)",
      "Bash(pnpm install*)",
      "Bash(rm *)"
    ],
    "deny": [
      "Read(**/.env*)",
      "Edit(**/.env*)",
      "Read(**/*.pem)",
      "Read(**/*.key)",
      "Bash(git push --force*)",
      "Bash(git reset --hard*)",
      "Bash(curl * | sh*)"
    ]
  }
}
```

## 六、高频踩坑与避坑表

| 常见坑 | 典型症状 | 立即止损动作 |
| --- | --- | --- |
| **连续纠错 3 轮越改越乱（“负螺旋”）** | 上下文堆满失败尝试与冲突补丁，模型开始胡乱改测试凑绿灯 | 立刻 `git checkout` 回退脏改动、**`/clear` 新开会话**，把刚发现的真正约束写进开场 Prompt |
| **模型偷偷改掉断言/加 `@ts-ignore` 让测试通过** | 测试绿了，但真实 bug 被掩盖 | `git diff` 重点核查 `*.test.*` 与类型抑制注释；在 `CLAUDE.md` 禁止弱化既有断言 |
| **不看 Plan 直接放行大改** | 改了 18 个文件还顺手重构了无关代码，review 成本高于自己写 | 强制 Plan Mode + 限定改动文件范围；大需求拆成 2–3 个独立小 PR |
| **把 Agent 的“已完成”口头汇报当真** | 没实际跑命令就宣称“全部测试通过” | 要求附上真实命令输出与退出码；以本地/CI 实际运行结果为准 |
| **在脏 Git 工作区直接让 Agent 开工** | 自己的未提交代码和 Agent 的改动混在一起，想回滚都分不开 | 开工前先 `git commit`（或 `git stash` / 新建 `git worktree`），保证随时可一键回退 |

## 七、延伸阅读

- [Claude Code 功能总览](/claude-code/overview)：CLI 与 Headless `-p` 管道用法
- [Claude Code 扩展机制](/claude-code/extensibility)：Hooks 拦截脚本、MCP 与 Skills 渐进披露
- [Claude Code 子 Agent 与多 Agent](/claude-code/subagents)：Worktree 并发与独立审查者模式
- [Agent 代码审查与交付手册](/interview/agent-code-review-delivery-playbook)：团队级 AI PR 审查与质量门禁
- [小语言模型（SLM）与模型分级](/models/slm)：按任务难度路由模型降本

## 八、高频面试追问

**Q1：如果 Agent 连续修改 3 轮都没修好同一个 bug，最明智的做法是什么？**
不要继续在同一会话里第 4、5、6 次追问“还是报错，再修一下”——此时上下文已被前 3 次错误假设和残余补丁严重污染（Context Poisoning），模型很难跳出局部死胡同。正确做法是**回滚脏改动 -> 提炼前 3 轮确认过的事实与排除项 -> `/clear` 新开干净会话**，给出更小范围的复现单测，或由人工定位根因后再交由 Agent 实施。

**Q2：为什么开工前保持干净的 Git 工作区如此重要？**
Git 是编程 Agent 最高效的 **Undo / Checkpoint / 审计引擎**。干净工作区意味着任何时刻执行 `git diff` 看到的 100% 都是 Agent 引入的变更，审查一目了然；一旦方向跑偏，一行 `git restore .` 即可零损失回到起点，绝不会误伤开发者自己手写了一半的逻辑。

**Q3：团队推广 Claude Code 后，如何防止 PR 体积暴涨、代码风格发散和“AI 垃圾代码”淹没审查者？**
四条硬治理：1）**把规范仓库化**（精简 `CLAUDE.md` + 共享 Skills + `PostToolUse` 自动 lint/format）；2）**单 PR 体积与范围门禁**（鼓励小步拆分，禁止在修 bug 时顺手重构无关文件）；3）**强自动化门禁**（类型检查、单测覆盖率、SAST 安全扫描、独立只读审查 Agent 初筛）；4）**作者责任制**——提 PR 的工程师必须能解释每一行 diff 的意图，严禁未读直接转发 AI 生成代码。

**Q4：同样给 `CLAUDE.md` 加规范，为什么写得越长（如 1,000 行）有时效果反而越差？**
两方面原因：1）**注意力稀释与规则冲突**——过多低频细节和互相重叠的措辞会降低模型对真正关键 10 条红线的遵循率；2）**无谓成本膨胀**——`CLAUDE.md` 每次会话默认注入，长文抬高每轮基线 Token。最佳实践是把 `CLAUDE.md` 控制在 200 行以内，按子目录懒加载或拆为渐进披露的 `Skills`，确定性规则移进 `Hooks`。

**Q5：为什么 TDD（先让 Agent 写复现失败的测试，再写实现）在编程 Agent 上特别有效？**
因为**“先跑出红灯”直接验证了测试本身真的能复现问题**，避免了“改完代码后补一个永远通过的假测试”的 Reward Hacking 倾向；随后 Agent 拥有了一个客观、可重复、零歧义的完成判据（把红灯变绿灯且不破坏既有测试），大幅减少了人工反复来回验收的轮次。
