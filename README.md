<div align="center">

# LLMGuide | 大模型应用开发全栈指南

**从入门、基础、进阶到精通的四阶段大模型应用开发体系，配套 5 套零依赖可运行 Python 实验与高频面试生产手册。**

[![Pages](https://img.shields.io/badge/在线阅读-meko1.github.io-0f766e?logo=github)](https://meko1.github.io/llm-interview-guide/)
[![License](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)
[![VitePress](https://img.shields.io/badge/Built%20with-VitePress-646cff?logo=vite&logoColor=white)](https://vitepress.dev/)
[![Python](https://img.shields.io/badge/Labs-Python%203.11%20Stdlib-3776ab?logo=python&logoColor=white)](./labs/README.md)
[![Stars](https://img.shields.io/github/stars/Meko1/llm-interview-guide?style=social)](https://github.com/Meko1/llm-interview-guide)

在线阅读：[https://meko1.github.io/llm-interview-guide/](https://meko1.github.io/llm-interview-guide/)

</div>

---

![大模型应用开发四阶段学习地图](./docs/public/diagrams/mastery-roadmap-l1-l4.svg)

## 项目定位

`LLMGuide` 已从单一的「大模型八股文面试题库」全面升级为 **双层掌握架构（Dual-Layer Mastery Architecture）**，兼顾系统化工程学习与高强度面试冲刺：

1. **四阶段学习图主线（`docs/learn/`，26 篇）**：按无环依赖（DAG）从 `L1 入门 -> L2 基础 -> L3 进阶 -> L4 精通` 递进，每篇均包含真实痛点、规范术语、量化模型、代码片段与高频追问，每阶段末尾配有本地可持久化勾选的关卡自测清单（Stage Gate）。
2. **5 套零依赖可运行实验（`labs/` + `docs/labs/`）**：纯 Python 3.11+ 标准库实现，零 `pip` 依赖冲突。支持离线 `--mock` 模式 5 秒跑通全部实验与 `unittest` 单测，也支持通过环境变量直连 OpenAI / DeepSeek / 通义千问 / Ollama / vLLM。
3. **专题百科与 89 篇面试生产手册（Reference Vault）**：全量保留既有 235+ 篇深度文档与历史 URL（零 404），并将原本扁平的 89 项面试菜单重组为 9 个可折叠语义分组，覆盖 9 大行业 Copilot 系统设计、Agent 运行时治理、线上排障与手撕代码。
4. **领域建模与工程门禁**：根目录维护唯一术语事实源 [GLOSSARY.md](./GLOSSARY.md)、5 份架构决策记录 [docs/adr/](./docs/adr/index.md) 与完整重构设计树 [design-tree.md](./docs/meta/design-tree.md)；CI 强制执行死链校验、frontmatter 校验、URL 清单防回归与实验单测。

![企业级 LLM 应用六层参考架构](./docs/public/diagrams/llm-app-stack.svg)

## 四阶段学习主线

| 阶段 | 核心目标 | 建议周期 | 核心主题 | 配套实验 |
| :--- | :--- | ---: | :--- | :--- |
| **[L1 入门](https://meko1.github.io/llm-interview-guide/learn/l1-starter/01-mental-model)** | 0 到 1 用对并调通 | 1 到 2 周 | 概率计算心智模型、Token/上下文/成本、SSE 流式 API、六槽位 Prompt Contract | [Lab 01](./labs/lab01_api_and_prompt/) |
| **[L2 基础](https://meko1.github.io/llm-interview-guide/learn/l2-foundation/01-internals-for-app-devs)** | 稳定可验证的应用 | 3 到 4 周 | 应用视角底层原理、Schema 结构化输出、Hybrid RAG、EDD 评测、异步流式服务 | [Lab 02](./labs/lab02_structured_eval/) / [Lab 03](./labs/lab03_hybrid_rag/) |
| **[L3 进阶](https://meko1.github.io/llm-interview-guide/learn/l3-advanced/01-advanced-rag)** | 可控 RAG 与 Agent | 4 到 6 周 | 进阶 RAG 与 RAGAS、Workflow vs Agent 与 `p^n`、Context/Memory、MCP/A2A、9 框架选型、多 Agent | [Lab 04](./labs/lab04_agent_mcp_loop/) |
| **[L4 精通](https://meko1.github.io/llm-interview-guide/learn/l4-mastery/01-harness-and-evolution)** | 企业生产与架构决策 | 8 到 12 周 | Harness 持续进化双循环、Judge 校准门禁、OWASP 2026、微调决策、vLLM 容量规划、FinOps 网关 | [Lab 05](./labs/lab05_production_gateway_eval/) |

> 完整学习图与 4 周 / 12 周 / 24 周节奏表见 [四阶段学习总纲](https://meko1.github.io/llm-interview-guide/learn/)。

## 5 套零依赖 Python 动手实验

无需安装重型框架，无需付费 Key 即可离线运行（也支持设置 `OPENAI_API_KEY` / `OPENAI_BASE_URL` / `OPENAI_MODEL` 后传入 `--live` 实测真实模型）：

```bash
# 1. 运行全部自动化单测
python -m unittest discover -s labs/tests -v

# 2. 逐个运行实验（离线确定性 --mock 模式）
python -m labs.lab01_api_and_prompt.run --mock
python -m labs.lab02_structured_eval.run --mock
python -m labs.lab03_hybrid_rag.run --mock
python -m labs.lab04_agent_mcp_loop.run --mock
python -m labs.lab05_production_gateway_eval.run --mock
```

| 实验 | 对应阶段 | 从零实现的核心机制 | 文档导读 |
| :--- | :---: | :--- | :--- |
| `lab01_api_and_prompt` | L1 | OpenAI 兼容 SSE 流式解析、Token 成本计量、六槽位 Prompt Contract、多轮 `O(T^2)` 增长对比 | [Lab 01 导读](https://meko1.github.io/llm-interview-guide/labs/lab01-api-and-prompt) |
| `lab02_structured_eval` | L2 | 递归 JSON Schema 校验、错误反馈自动修复重试、硬断言与软检查、EDD 基线 Diff 门禁 | [Lab 02 导读](https://meko1.github.io/llm-interview-guide/labs/lab02-structured-eval) |
| `lab03_hybrid_rag` | L2 / L3 | 四种分块策略（含父子分块）、BM25 + TF-IDF 向量检索、RRF 融合、ACL 预过滤、引用溯源与 Recall/MRR/nDCG | [Lab 03 导读](https://meko1.github.io/llm-interview-guide/labs/lab03-hybrid-rag) |
| `lab04_agent_mcp_loop` | L3 | 有界 Agent Harness（步数/Token 预算、死循环检测、HITL 写审批、幂等去重、上下文压缩）+ JSON-RPC 2.0 MCP Server + OTel 轨迹 | [Lab 04 导读](https://meko1.github.io/llm-interview-guide/labs/lab04-agent-mcp-loop) |
| `lab05_production_gateway_eval` | L4 | 令牌桶限流与原子预算预扣、多租户语义缓存、前缀缓存统计、熔断与多供应商 Failover、Rogan-Gladen Judge 校准、`pass@k` vs `pass^k` | [Lab 05 导读](https://meko1.github.io/llm-interview-guide/labs/lab05-production-gateway-eval) |

## 专题百科与面试冲刺索引

- **模型与训练原理**：[大模型基础（19 篇）](https://meko1.github.io/llm-interview-guide/basics/overview) | [预训练与微调（16 篇）](https://meko1.github.io/llm-interview-guide/pretraining/pretrain) | [推理优化与部署（11 篇）](https://meko1.github.io/llm-interview-guide/inference/inference-optimization) | [经典与前沿模型（6 篇）](https://meko1.github.io/llm-interview-guide/models/classic-models)
- **应用与智能体专题**：[Prompt（7 篇）](https://meko1.github.io/llm-interview-guide/prompt/prompt-engineering) | [RAG（11 篇）](https://meko1.github.io/llm-interview-guide/rag/rag-basics) | [Agent（17 篇）](https://meko1.github.io/llm-interview-guide/agent/agent-basics) | [工程实战（24 篇）](https://meko1.github.io/llm-interview-guide/engineering/llm-app-dev) | [Claude Code 深入（7 篇）](https://meko1.github.io/llm-interview-guide/claude-code/overview)
- **评估、多模态与前沿**：[模型评估与基准](https://meko1.github.io/llm-interview-guide/evaluation/evaluation) | [多模态与语音视频](https://meko1.github.io/llm-interview-guide/multimodal/multimodal) | [前沿专题与安全（12 篇）](https://meko1.github.io/llm-interview-guide/advanced/reasoning-models)
- **面试冲刺（89 篇，9 组折叠导航）**：
  - [2026 岗位能力地图](https://meko1.github.io/llm-interview-guide/interview/job-market-2026) | [高频面试题速记](https://meko1.github.io/llm-interview-guide/interview/high-frequency) | [手撕代码题解集](https://meko1.github.io/llm-interview-guide/interview/coding-problems) | [分岗位真题](https://meko1.github.io/llm-interview-guide/interview/real-questions)
  - [系统设计面试题](https://meko1.github.io/llm-interview-guide/interview/application-system-design) | [线上排障手册](https://meko1.github.io/llm-interview-guide/interview/application-troubleshooting-playbook) | [学习资源汇总](https://meko1.github.io/llm-interview-guide/interview/resources)
  - 9 大行业 Copilot 系统设计：Text2SQL / 客服 / HR / 销售 CRM / 反欺诈 / 采购尽调 / 法务合同 / FP&A 财务 / ITSM SRE
- **领域模型与治理文档**：[GLOSSARY.md](./GLOSSARY.md) | [架构决策记录 (ADR)](./docs/adr/index.md) | [全站重构设计树](./docs/meta/design-tree.md)

## 本地运行与质量校验

需要 Node.js 20+（或 18+）与 Python 3.11+（仅运行实验时）。

```bash
npm install          # 安装 VitePress 依赖
npm run dev          # 启动本地开发服务（默认 http://localhost:5173）
npm run check        # 运行文档门禁（死链 / frontmatter / URL 清单防回归）
npm run test:labs    # 运行 5 套实验的 Python unittest 套件
npm run diagrams     # 重新生成 docs/public/diagrams/ 下 6 张矢量 SVG 架构图
npm run build        # 严格模式构建静态站点（ignoreDeadLinks: false）
npm run preview      # 本地预览构建产物
```

## 仓库目录结构

```text
llm-interview-guide/
├── GLOSSARY.md                 # 唯一领域术语事实源
├── docs/
│   ├── .vitepress/             # VitePress 配置、构建期统计 loader 与交互 Vue 组件
│   ├── learn/                  # 四阶段学习图主线（L1 入门 / L2 基础 / L3 进阶 / L4 精通）
│   ├── labs/                   # 5 套动手实验文档导读
│   ├── adr/                    # 架构决策记录（ADR-0001 ~ 0005）
│   ├── meta/                   # 站点术语页（include 根 GLOSSARY.md）与重构设计树
│   ├── public/diagrams/        # 静态矢量 SVG 架构图（浅色/暗黑双模式可读）
│   └── {beginner,basics,pretraining,finetuning,prompt,rag,agent,inference,engineering,claude-code,evaluation,multimodal,models,advanced,interview}/
├── labs/                       # 纯 Python 标准库可运行实验与 unittest 测试套件
└── scripts/                    # check_docs.mjs / generate_diagrams.mjs / url-manifest.json
```

## 参与贡献

欢迎提 Issue 报告错误或提 PR 补充内容与实验。贡献前请先阅读 [CONTRIBUTING.md](./CONTRIBUTING.md) 与 [GLOSSARY.md](./GLOSSARY.md)，确保本地 `npm run check`、`npm run test:labs` 与 `npm run build` 全部通过。

## 许可

[MIT](./LICENSE) © Meko1
