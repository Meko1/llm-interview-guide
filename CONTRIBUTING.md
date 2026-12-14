# 贡献指南

欢迎参与 **LLMGuide（大模型应用开发全栈指南）** 的共建。无论是修正错误、补全代码实验、更新前沿实践还是推荐高质量一手资料，都可以直接提交 Issue 或 Pull Request。

## 本地环境与常用命令

需要 Node.js 18+（推荐 20+）；如涉及 `labs/` 代码改动，需要 Python 3.10+（推荐 3.11+，纯标准库零额外依赖）。

```bash
git clone https://github.com/Meko1/llm-interview-guide.git
cd llm-interview-guide
npm install
npm run dev          # 本地热更新预览 http://localhost:5173
npm run check        # 文档门禁：内部死链、frontmatter、config 导航、URL 清单
npm run test:labs    # 运行 labs/tests 全部自动化单测
npm run diagrams     # 重新生成核心矢量 SVG 架构图
npm run build        # 严格静态构建（ignoreDeadLinks: false）
```

## 核心架构约束

1. **单一事实源（One Home per Fact）**：每个核心概念优先在 `docs/learn/` 对应阶段建立权威主讲（Concept Home），其他页面通过站内链接引用，避免大段复制粘贴导致漂移。详见 [ADR-0002](./docs/adr/0002-four-stage-learning-graph-and-one-home-per-fact.md)。
2. **统一领域术语**：严格遵循根目录 [GLOSSARY.md](./GLOSSARY.md) 的规范定义与 `_Avoid_` 清单（例如区分 `Workflow` 与 `Agent`、`Context Window` 与 `Memory`、`KV Cache` 与 `Prefix Cache` 与 `Semantic Cache`）。
3. **历史 URL 零破坏**：不要直接删除或重命名已发布页面；新增页面后运行 `npm run manifest` 更新 `scripts/url-manifest.json`。详见 [ADR-0001](./docs/adr/0001-dual-layer-architecture-and-url-preservation.md)。
4. **实验零外部依赖**：`labs/` 下的主线实验仅使用 Python 标准库，必须同时支持离线 `--mock` 模式（供 CI 确定性测试）与 OpenAI 兼容环境变量 `--live` 模式。详见 [ADR-0003](./docs/adr/0003-zero-dependency-python-labs-with-offline-mock-mode.md)。

## 写作与排版规范

- **工程语态**：保持克制、客观、量化，避免感叹号与夸张修饰词；明确区分实证数据与工程推断。
- **分隔符约定**：不使用中圆点作为分隔符，优先使用 `/`、`|`、`—` 或空格。
- **表格格式**：对比维度清晰，数值列右对齐（`---:`）。
- **主线与实验页 Frontmatter**：`docs/learn/` 与 `docs/labs/` 下的章节页（`index.md` 除外）必须包含以下字段：

```yaml
---
title: 章节标题
stage: L2 基础 # L1 入门 | L2 基础 | L3 进阶 | L4 精通 | 动手实验
difficulty: 基础
readingTime: 18 分钟
prerequisites:
  - text: 前置章节名
    link: /learn/l1-starter/04-prompt-as-contract
lab:
  text: Lab 02 结构化输出与评测
  link: /labs/lab02-structured-eval
outcomes:
  - 学完后可验证的具体产出 1
  - 学完后可验证的具体产出 2
---
```

- **Vue 模板安全**：VitePress 会用 Vue 3 编译 Markdown，正文中的 XML 或占位标签（如 `` `<instructions>` ``、`` `<untrusted_data>` ``）以及双花括号必须放入反引号或代码块中。
- **KaTeX 数学与货币安全**：行内公式使用 `$...$`，独立公式使用 `$$...$$`。正文表示美元价格时请使用 `USD 2.0` 或反引号 `` `$2.00` ``，避免同一段内出现两个裸 `$` 触发误解析。
- **架构图示**：核心架构图使用静态矢量 SVG（见 `scripts/generate_diagrams.mjs`），确保浅色与暗黑模式下均清晰可读。

## 新增页面流程

1. 确定页面归属：阶段主线放入 `docs/learn/l*-*/`，实验导读放入 `docs/labs/`，专项参考放入对应参考目录。
2. 在 `docs/.vitepress/config.mts` 中将页面挂入对应 `sidebar`（必要时更新 `nav`）。
3. 运行 `npm run manifest` 登记新路由，再依次执行 `npm run check`、`npm run test:labs` 与 `npm run build`。
4. 基于 `main` 创建语义化分支并提交 PR（如 `docs: add ...`、`lab: fix ...`）。
