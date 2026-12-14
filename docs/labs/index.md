---
title: 动手实验总览（零依赖 Python 3.11+）
description: 5 套零依赖可运行 Capstone Lab、离线 --mock 与在线 --live 模式说明、OpenAI 兼容接口配置与自动化测试入口。
---

# 动手实验总览（Capstone Labs）

本指南配套 5 套端到端可运行的 **Capstone Lab**（源码位于仓库根目录 `labs/`），覆盖从 **L1 入门** 到 **L4 精通** 四个 **Stage** 的核心工程能力。全部实验与 50 项自动化单元测试仅依赖 Python 3.11+ 标准库（`urllib.request`、`json`、`math`、`re`、`hashlib`、`dataclasses`、`unittest` 等），零 `pip install`、零 Docker、零 API 预算即可在 5 秒内完成全量本地验证。

关于放弃重框架、坚持标准库 + 离线 `--mock` 模式的设计权衡，详见架构决策记录 [ADR 0003: Zero-Dependency Python Labs with Offline Mock Mode](/adr/0003-zero-dependency-python-labs-with-offline-mock-mode)。

## 实验矩阵与阶段映射

| 实验编号 | 导览文档与入口 | 对应 Stage | 难度 | 核心代码模块 | 核心工程验证点 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Lab 01 | [Lab 01: API 流式与 Prompt 契约](/labs/lab01-api-and-prompt) | L1 入门 | 入门 | `labs/common/llm_client.py`, `labs/lab01_api_and_prompt/` | HTTP/SSE 流式解析、6 槽位 `PromptContract`、Prefix Cache 哈希、注入分隔符转义、多轮 $O(T^2)$ 成本对比 |
| Lab 02 | [Lab 02: 结构化输出与 EDD 评测](/labs/lab02-structured-eval) | L2 基础 | 基础 | `labs/lab02_structured_eval/` | 递归 JSON Schema 校验器、有界错误反馈修复、硬断言 `assert` 与软检查 `check`、v1/v2 基线 Diff 与 CI Gate |
| Lab 03 | [Lab 03: 从零手写 Hybrid RAG](/labs/lab03-hybrid-rag) | L2-L3 基础/进阶 | 进阶 | `labs/lab03_hybrid_rag/` | 4 种分块（含 Parent-Child）、手写 BM25 + TF-IDF 余弦 + RRF、Pre-Filter vs Post-Filter ACL、引用核验与拒答 |
| Lab 04 | [Lab 04: Agent 循环与 MCP Server](/labs/lab04-agent-mcp-loop) | L3 进阶 | 进阶 | `labs/lab04_agent_mcp_loop/` | JSON-RPC 2.0 MCP Server/Client（内存与 `stdio`）、有界 Harness、循环熔断、HITL 写审批、幂等去重与 JSONL 追踪 |
| Lab 05 | [Lab 05: 模型网关与 Judge 校准](/labs/lab05-production-gateway-eval) | L4 精通 | 精通 | `labs/lab05_production_gateway_eval/` | 令牌桶限流、原子预算预占结算、多租户 Exact/Semantic Cache、熔断故障转移、Rogan-Gladen 与 `pass@k`/`pass^k` |

## 30 秒快速上手（离线 `--mock` 模式）

在仓库根目录执行以下命令，确认本地 Python 版本为 `3.11+` 后即可直接运行全部 5 套实验与完整测试套件：

```bash
python --version

# 1. 运行全部 50 项自动化单元测试（耗时 < 1 秒）
python -m unittest discover -s labs/tests -v
# 或使用仓库 npm 脚本
npm run test:labs

# 2. 依次运行 5 套 Capstone Lab 离线模式
python -m labs.lab01_api_and_prompt.run --mock
python -m labs.lab02_structured_eval.run --mock --strict
python -m labs.lab03_hybrid_rag.run --mock
python -m labs.lab04_agent_mcp_loop.run --mock
python -m labs.lab05_production_gateway_eval.run --mock
```

::: tip Windows PowerShell 编码提示
各实验入口均内置 `configure_utf8_stdout()` 以避免控制台 `cp936` 编码报错；若需将输出重定向至文件，建议先执行 `$env:PYTHONUTF8 = "1"`。
:::

## 切换真实模型（`--live` 模式）

共享客户端 `labs/common/llm_client.py` 中的 `OpenAICompatibleClient` 遵循标准 Chat Completions HTTP/SSE 协议，内置 `429/5xx` 指数退避加抖动重试。只需导出 3 个环境变量并传入 `--live`，即可无缝对接任意 OpenAI 兼容服务端：

| 提供商 / 运行时 | `OPENAI_BASE_URL` | `OPENAI_MODEL` 示例 | `OPENAI_API_KEY` 说明 |
| :--- | :--- | :--- | :--- |
| OpenAI | `https://api.openai.com/v1` | `gpt-4o-mini` | 官网 API Key |
| DeepSeek | `https://api.deepseek.com/v1` | `deepseek-chat` | DeepSeek API Key |
| 通义千问（DashScope） | `https://dashscope.aliyuncs.com/compatible-mode/v1` | `qwen-plus` | DashScope API Key |
| 本地 Ollama | `http://localhost:11434/v1` | `qwen2.5:7b` | 任意非空占位串（如 `ollama`） |
| 自建 vLLM / SGLang | `http://127.0.0.1:8000/v1` | 启动时指定的模型名 | 与 `--api-key` 一致或占位串 |

Linux / macOS（bash / zsh）：

```bash
export OPENAI_API_KEY="sk-your-key"
export OPENAI_BASE_URL="https://api.deepseek.com/v1"
export OPENAI_MODEL="deepseek-chat"

python -m labs.lab01_api_and_prompt.run --live
python -m labs.lab02_structured_eval.run --live
```

Windows PowerShell：

```powershell
$env:OPENAI_API_KEY = "sk-your-key"
$env:OPENAI_BASE_URL = "https://api.deepseek.com/v1"
$env:OPENAI_MODEL = "deepseek-chat"

python -m labs.lab01_api_and_prompt.run --live
```

## 共享基础设施目录结构

```text
labs/
├── common/
│   └── llm_client.py          # Token 估算、USD 计费、SSE 解析、退避重试、Mock 故障注入
├── lab01_api_and_prompt/      # L1: PromptContract、注入检测、多轮 O(T^2) 账本
├── lab02_structured_eval/     # L2: JSON Schema 校验、有界修复、10 题 Golden Dataset 与 CI Gate
├── lab03_hybrid_rag/          # L2-L3: 4 种分块、BM25 + TF-IDF 余弦 + RRF、ACL 隔离与引用核验
├── lab04_agent_mcp_loop/      # L3: JSON-RPC 2.0 MCP Server/Client、有界 Harness 与 JSONL 追踪
├── lab05_production_gateway_eval/ # L4: 生产网关模拟器、FinOps 账本、Judge 统计校准
└── tests/                     # 50 项确定性 unittest 回归测试（test_lab01 ~ test_lab05）
```

## 建议实操节奏

1. 先按阶段阅读对应主线章节，再跑通当前阶段的 Capstone Lab `--mock` 模式并对照实测输出。
2. 逐个完成每篇实验导览中的 3 组参数调优实验，观察延迟、成本、召回、安全边界如何随参数漂移。
3. 修改任意模块代码后，执行 `npm run test:labs` 确认 50 项单元测试保持全绿，养成 **EDD（评测驱动开发）** 习惯。
