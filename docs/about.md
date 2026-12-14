# 关于本项目

## 项目定位

**LLMGuide（大模型应用开发全栈指南）** 是一个开源的大模型应用工程学习与面试知识库。2.0 版本在完整保留原有 235+ 篇专题文档与面试手册的基础上，重构为**双层掌握架构**：

1. **四阶段学习图主线（`/learn/`）**：按无环依赖（DAG）组织 `L1 入门 -> L2 基础 -> L3 进阶 -> L4 精通` 25 篇精讲章节，覆盖概率心智模型、API 与流式、Prompt Contract、模型底层机制、结构化输出、Hybrid RAG、EDD 评测、Workflow vs Agent、Context Engineering、Memory、MCP / A2A、2026 主流多语言框架、Harness 持续进化、Judge 校准、OWASP 2026 安全、微调决策、vLLM 容量规划与高可用 FinOps 网关。
2. **5 套零依赖 Python 动手实验（`/labs/`）**：纯 Python 标准库实现，内置确定性离线 `--mock` 模式与 `unittest` 自动化测试套件，也可通过环境变量直连 OpenAI / DeepSeek / 通义千问 / Ollama / vLLM。
3. **专题百科与面试冲刺库（Reference Vault）**：按语义分组的 89 篇面试与生产系统设计手册（含 9 大行业 Copilot、Agent 运行时治理、线上排障、手撕代码与岗位能力地图），以及基础原理、训练微调、推理优化、多模态、前沿专题参考文档。

## 如何使用本站

- **系统学大模型应用开发**：从 [四阶段学习总纲](/learn/) 开始，按顺序读完一关并跑通对应 [动手实验](/labs/)，用文末交互清单验收后再进入下一关。
- **有工程经验快速转型**：在首页「按背景选起点」切换对应角色，跳过已知常识直达核心章节。
- **准备求职面试**：打开 [2026 岗位能力地图](/interview/job-market-2026) 锁定目标岗位，结合 [高频面试题速记](/interview/high-frequency)、[手撕代码题解集](/interview/coding-problems) 与 9 组折叠专题查漏补缺。
- **核对术语与设计权衡**：查阅 [领域统一术语表](/meta/glossary)、[架构决策记录（ADR）](/adr/) 与 [全站重构设计树](/meta/design-tree)。

## 工程技术栈与质量门禁

- 基于 [VitePress](https://vitepress.dev/) 构建，纯静态部署于 GitHub Pages。
- 核心架构图采用浅色/暗黑双模式可读的静态矢量 SVG（`npm run diagrams` 生成）。
- 数学公式通过 SPA 路由感知的 KaTeX 自动渲染支持。
- CI 在每次 PR 与主干推送时自动执行 `npm run check`（死链 / frontmatter / URL 清单回归）、`npm run test:labs`（Python 单元测试）与严格模式 `npm run build`。

## 参与贡献

欢迎在 [GitHub 仓库](https://github.com/Meko1/llm-interview-guide) 提 Issue 纠错或提 PR 补充内容与实验，详见 [贡献指南](https://github.com/Meko1/llm-interview-guide/blob/main/CONTRIBUTING.md)。

## 免责声明

本项目内容仅用于技术学习与工程交流。大模型生态演进迅速，涉及具体版本 API、价格、基准数据与安全合规要求时，请以官方最新文档为准。
