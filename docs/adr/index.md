# 架构决策记录（ADR）

> 本目录记录本仓库在课程架构、实验设计、文档渲染与工程门禁方面满足「难以逆转、脱离上下文会令人困惑、存在真实权衡」三要素的关键决策。单篇保持精炼，仅记录决定内容、备选方案与后果。

| 编号 | 决策标题 | 核心取舍 | 状态 |
| --- | --- | --- | --- |
| [0001](./0001-dual-layer-architecture-and-url-preservation) | 双层掌握架构与全量 URL 兼容 | 新增四阶段主线与实验 vs 推倒删除 235+ 旧页 | 已采纳 |
| [0002](./0002-four-stage-learning-graph-and-one-home-per-fact) | 四阶段学习图与单一事实源 | 阶段 DAG 主线 vs 按岗位/框架分目录 | 已采纳 |
| [0003](./0003-zero-dependency-python-labs-with-offline-mock-mode) | 零外部依赖 Python 实验与离线 Mock 模式 | 纯标准库可运行实验 vs 绑定重型框架/付费 Key | 已采纳 |
| [0004](./0004-static-svg-diagrams-and-build-time-math) | 静态矢量 SVG 架构图与构建期数学渲染 | 零水合 SVG + 构建期 MathJax vs 运行时 Mermaid | 已采纳 |
| [0005](./0005-grouped-reference-navigation-and-strict-link-gate) | 分组参考导航与严格死链门禁 | 6 项顶栏 + 8 组折叠侧栏 + 严格 CI vs 89 项扁平菜单 | 已采纳 |
| [0006](./0006-declarative-curriculum-and-editorial-motion) | 声明式动态课程引擎与出版物风动效 | `curriculum.json` + Frontmatter 自动派生 + 零依赖动效 vs 硬编码 4 阶段 | 已采纳 |

延伸阅读：

- [全站深度设计树（Grill-with-Docs 记录）](/meta/design-tree)
- [领域统一术语表（GLOSSARY）](/meta/glossary)
