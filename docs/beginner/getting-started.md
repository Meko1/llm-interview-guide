---
title: "大模型零基础入门"
stageId: l1-starter
trackRole: deep-dive
order: 101
difficulty: 入门
readingTime: 18 分钟
updated: "2026-12"
prerequisites:
  - text: 四阶段学习总纲
    link: /learn/
  - text: 领域统一术语表
    link: /meta/glossary
outcomes:
  - 建立「概率计算引擎而非精确数据库」的心智模型，理清 AI 到 LLM 应用系统的层次关系
  - 完成云端 API 与本地 Ollama 环境选型，并在 Day 1 跑通首个可计费流式调用脚本
  - 按首周微项目闭环完成可控原型，结合三大岗位方向规划进入 L1 至 L4 主线的节奏
---

# 大模型零基础入门

> **定位提要**：本页保留为全站零基础快速入口，面向首次接触大模型或准备从传统研发切入 LLM 应用开发的读者。你不需要先啃完高等数学或几十篇论文；若需系统进阶（含成本账本、Python 实验与关卡自测），请搭配进入 [L1-01 第一性原理与能力边界](/learn/l1-starter/01-mental-model) 与 [四阶段学习总纲](/learn/)。

## 一、问题与 2025-2026 现状校准

多数新手卡在「会用聊天网页，但写不出能上线的程序」，核心原因不是框架没背熟，而是把 2023 年的「提示词对话思维」直接带入了 2026 年的工程现场。

2025 至 2026 年，主流闭源与开源模型（如 DeepSeek、Qwen 等系列）均已全面支持 OpenAI 兼容接口、结构化输出、原生工具调用与长推理模式，调用成本下降了一个数量级。但线上交付的难点也随之迁移：**模型本身只是概率推理内核，真正决定可用性、成本与安全的是外围应用系统。**

先理清五个常被混用的名词包含关系：

```text
人工智能 AI（让机器表现出智能行为的广义领域）
  └── 机器学习 ML（不靠写死规则，从数据中拟合统计规律）
        └── 深度学习 DL（使用多层神经网络拟合复杂表示）
              └── 大语言模型 LLM（在海量文本与代码上预训练的超大神经网络）
                    └── LLM 应用系统（Prompt + RAG + Tool + Harness + Eval 的工程组合）
```

- **AI**：广义目标，涵盖规则系统、搜索、统计学习与深度学习。
- **机器学习（ML）**：通过样本与损失函数自动拟合参数，而非人工穷举规则。
- **深度学习（DL）**：以多层神经网络为载体，当前主流大模型基于 Transformer 架构。
- **大语言模型（LLM）**：核心训练目标是自回归地预测下一个 Token；经预训练、指令微调（SFT）与偏好或可验证强化学习（RLHF / RLVR）后具备对话、推理与工具调用能力。
- **LLM 应用系统**：真正交付生产的产品，由上下文构造、外部检索、受控工具网关、权限审批、评测门禁与可观测性共同组成。

一句话记住大模型本质：**它是基于上下文的概率计算引擎，而不是精确数据库或确定性计算器。**

当你输入「中国的首都是」，模型计算词表中所有候选 Token 的概率分布，再按解码策略逐个输出「北」「京」。语句流畅只说明统计似然度高，不代表经过外部事实验证。由此推导出应用开发的第一条铁律：

> 需要事实就给证据（RAG）；需要精确就给工具（Function Calling / MCP）；需要行动就给权限与审批（Tool Gateway）；需要上线就先建评测（EDD）。

## 二、核心概念、四阶段路径与岗位对照

### 1. 开工前最少必要概念（6 个）

| 概念 | 一句话理解 | 新手常见误解 | 规范定义入口 |
| :--- | :--- | :--- | :--- |
| **Token** | 模型处理与计费的最小文本碎片单位 | 以为 1 个 Token 严格等于 1 个汉字或单词 | [L1-02 Token 与成本](/learn/l1-starter/02-token-context-cost) |
| **Context Window** | 单次请求可见的输入加输出 Token 总上限 | 以为是永久记忆，或塞得越满回答越准 | [GLOSSARY](/meta/glossary) |
| **Prompt Contract** | 含角色、输入、约束、格式与拒答条件的任务契约 | 以为靠华丽形容词或堆字数就能提效 | [L1-04 Prompt 契约](/learn/l1-starter/04-prompt-as-contract) |
| **RAG** | 生成前先检索外部可信资料并注入上下文 | 以为接了向量库就能彻底消灭幻觉 | [L2-03 RAG 核心链路](/learn/l2-foundation/03-rag-fundamentals) |
| **Workflow vs Agent** | 代码固定路径编排 vs 模型动态决策工具循环 | 把所有多步链式调用都笼统称作 Agent | [L3-02 Workflow vs Agent](/learn/l3-advanced/02-workflows-vs-agents) |
| **Hallucination** | 缺乏证据支撑却表述流畅的编造内容 | 认为换更贵的旗舰模型就能完全消除 | [L1-01 第一性原理](/learn/l1-starter/01-mental-model) |

更多直觉速查见 [大模型术语速查表](/beginner/glossary)，严格工程词汇以 [领域统一术语表（GLOSSARY）](/meta/glossary) 为准。

### 2. 四阶段务实上手顺序

| 阶段 | 建议周期（周） | 核心产出目标 | 配套实战实验 |
| :--- | ---: | :--- | :--- |
| **L1 入门** | 1 - 2 | 算清 Token 与成本，调通流式 API，写出六槽位 Prompt 契约 | [Lab 01 API 与 Prompt](/labs/lab01-api-and-prompt) |
| **L2 基础** | 3 - 4 | 补齐 Attention / KV Cache 原理，落地严格 JSON Schema、混合 RAG 与 EDD 基线 | [Lab 02](/labs/lab02-structured-eval) / [Lab 03](/labs/lab03-hybrid-rag) |
| **L3 进阶** | 4 - 6 | 划清 Workflow 与 Agent 边界，掌握上下文工程、记忆系统、MCP / A2A 与框架选型 | [Lab 04 Agent 与 MCP](/labs/lab04-agent-mcp-loop) |
| **L4 精通** | 8 - 12 | 落地 Harness 双循环、Judge 校准门禁、OWASP 安全治理、微调决策与 vLLM 容量规划 | [Lab 05 生产网关与校准](/labs/lab05-production-gateway-eval) |

### 3. 三类主要岗位方向

| 方向 | 核心职责 | 门槛与切入建议 |
| :--- | :--- | :--- |
| **LLM 应用与 Agent 开发** | Prompt 契约、RAG、工具调用、MCP、评测集与业务集成 | 工程落地为主，后端或全栈工程师最快上手 |
| **AI Infra 与推理部署** | vLLM / SGLang、量化、KV Cache 调度、GPU 容量与多模型网关 | 偏系统编程、分布式、K8s 与性能调优 |
| **大模型算法与后训练** | 预训练数据工程、SFT / LoRA、DPO / GRPO、合成数据与架构改进 | 需扎实数学、PyTorch 与实验复现功底 |

详细岗位 JD 与面试能力雷达见 [2026 岗位能力地图](/interview/job-market-2026)。

## 三、Day-1 环境选型：云端 API 与本地 Ollama 对比

新手第一天最容易把时间消耗在配 CUDA 驱动和下载几十 GB 权重上。建议按硬件与隐私约束直接二选一，且优先保持 **OpenAI 兼容 HTTP 协议**，以便后续一行配置自由切换底座：

| 方案维度 | 云端 OpenAI 兼容 API（推荐默认） | 本地 Ollama（8B 级量化模型） | 企业内网托管 vLLM / 网关 |
| :--- | ---: | ---: | ---: |
| **本地显存需求（GB）** | 0 | 8 - 16 | 0（调用内网服务） |
| **首次跑通耗时（分钟）** | 5 | 15 - 30 | 10 |
| **典型输入单价（USD / 百万 Token）** | 0.15 - 3.00 | 0.00（仅电费与硬件） | 内部成本分摊 |
| **输出速度（Token / 秒）** | 40 - 120 | 15 - 45 | 30 - 100 |
| **数据不出网保障** | 依赖商用隐私协议 | 完全本地离线 | 企业私有 VPC 隔离 |
| **最适用的 Day-1 场景** | 快速验证 Prompt、工具调用与评测 | 离线练习、敏感私有文本初探 | 公司内部 PoC 与合规开发 |

> **选型建议**：若无强离线保密要求，Day 1 优先使用云端性价比模型（如主流轻量级 API，充值 5 USD 足以支撑完整学习周期）；若设备配有 16 GB 统一内存或 8 GB 以上独立显存，可同步安装 Ollama 运行 Qwen 或 Llama 量化版做对照。

## 四、Day-1 可运行检查清单与最小脚本

完成下面 5 项动作，即可确认开发环境达标（预计 20 分钟）：

1. **确认 Python 3.10+**：在终端执行 `python --version`，无需急于安装庞大编排框架。
2. **隔离密钥与地址**：在本地环境变量中配置 `LLM_BASE_URL`、`LLM_API_KEY`、`LLM_MODEL`，严禁写入源码或提交 Git。
3. **选通至少一条通道**：云端填入厂商 OpenAI 兼容地址；本地执行 `ollama pull qwen2.5:7b` 后指向 `http://localhost:11434/v1`。
4. **运行最小脚本并记录指标**：每次调用必须打印 `latency_ms` 与 `usage`（输入/输出 Token 数），从第一行代码起建立成本意识。
5. **验收异常路径**：故意把超时设为极短值或传错模型名，确认程序能给出清晰错误信息而非静默卡死。

下面是一份**零第三方依赖**的纯 Python 最小调用脚本，同一份代码可直接对接云端 OpenAI 兼容接口或本地 Ollama：

```python
import json
import os
import time
import urllib.error
import urllib.request


def chat_once(prompt: str, timeout_s: int = 30) -> dict:
    base_url = os.getenv("LLM_BASE_URL", "http://localhost:11434/v1").rstrip("/")
    api_key = os.getenv("LLM_API_KEY", "ollama")
    model = os.getenv("LLM_MODEL", "qwen2.5:7b")

    payload = {
        "model": model,
        "temperature": 0.2,
        "max_tokens": 256,
        "messages": [
            {
                "role": "system",
                "content": "你是严谨的技术助手。仅依据已知信息作答，不确定时明确说明无法确认。",
            },
            {"role": "user", "content": prompt},
        ],
    }

    req = urllib.request.Request(
        url=f"{base_url}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )

    start = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code}: {detail[:300]}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Network error: {exc.reason}") from exc

    latency_ms = round((time.perf_counter() - start) * 1000, 1)
    usage = body.get("usage", {})
    return {
        "content": body["choices"][0]["message"]["content"],
        "latency_ms": latency_ms,
        "prompt_tokens": usage.get("prompt_tokens", 0),
        "completion_tokens": usage.get("completion_tokens", 0),
    }


if __name__ == "__main__":
    result = chat_once("用三句话解释 Token 和汉字数量为什么不相等。")
    print(json.dumps(result, ensure_ascii=False, indent=2))
```

## 五、首周微项目拆解（7 天最小闭环）

只看教程不动手极易遗忘。建议在第一周完成一个**「本地技术文档问答与工单分诊 CLI」**微项目，按天拆解验收标准：

| 天数 | 当日目标 | 核心工程动作 | 可验证交付物 |
| ---: | :--- | :--- | :--- |
| **Day 1** | 跑通最小调用 | 配置云端 API 或 Ollama，运行上方脚本并记录耗时与 Token | 含耗时与用量日志的 CLI |
| **Day 2** | 切换流式输出 | 解析 SSE 数据块，统计首字延迟（TTFT）与总耗时 | 流式终端打印与延迟统计 |
| **Day 3** | 升级 Prompt 契约 | 按六槽位改写提示词，要求严格输出 JSON（类别、风险、依据） | 版本化 Prompt 模板文件 |
| **Day 4** | 加上输出校验 | 用脚本校验必填字段、枚举值与解析失败降级逻辑 | 带自动重试的解析校验器 |
| **Day 5** | 接入最小检索 | 准备 10 篇 Markdown 文档，按标题切块并注入 Top-3 证据片段 | 附带来源文件名的问答脚本 |
| **Day 6** | 建立迷你评测集 | 准备 15 条测试样本（含 5 条超纲应拒答题），自动统计通过率 | `eval_report.json` 对比记录 |
| **Day 7** | 补齐工程收尾 | 脱敏日志、校验超时退避、整理 README 与架构说明 | 可复现运行的 Git 仓库 |

若希望直接对照标准实现，可同步运行仓库内的 [Lab 01：API 流式调用与 Prompt 契约](/labs/lab01-api-and-prompt)（内置离线 Mock 模式，无密钥也能验证结构）。

## 六、常见新手反模式与排障清单

| 常见反模式 | 典型表现 | 底层根因 | 立即修正动作 |
| :--- | :--- | :--- | :--- |
| **先啃完高数再写代码** | 停留在推导公式两周，连一次 API 都没调通 | 把算法研究门槛误当成应用开发前置条件 | 先跑通 Lab 01，按需查阅 [必备数学基础](/beginner/math-basics) |
| **文档全塞长上下文** | 成本飙升、延迟翻倍，回答反而遗漏关键条款 | 长窗口存在 Context Rot 与注意力稀释 | 先切块检索 Top-K，保留最精简高信噪比证据 |
| **靠微调同步业务知识** | 政策每周一变，模型反复重训且旧事实残留 | 权重更新滞后且易引发灾难性遗忘 | 常变事实走 RAG，微调仅用于行为与格式固化 |
| **只学单一编排框架** | 框架大版本升级后代码失效，出问题不会排障 | 过度封装掩盖了真实 Prompt、Token 与超时细节 | 先用原生 HTTP/SDK 写通核心链路，再评估框架 |
| **手工试两条即上线** | 改一句提示词修好 A 案例，线上却破坏 B 场景 | 缺乏固定样本回归基线，无法量化波动 | 哪怕只有 15 条样本，也要先固定 Golden Dataset |
| **源码硬编码 API Key** | 误推公开仓库导致密钥泄露与账单异常 | 缺少基础配置隔离与权限最小化习惯 | 使用环境变量与 `.gitignore`，设置额度告警上限 |

::: details 折叠扩展：不同背景学习者的 2 周起步路线建议
- **后端工程师**：跳过基础语法，第 1 周直奔 [L1-02 Token 与成本](/learn/l1-starter/02-token-context-cost)、[L1-04 Prompt 契约](/learn/l1-starter/04-prompt-as-contract) 与 [Lab 01](/labs/lab01-api-and-prompt)，第 2 周切入 [L2-02 结构化输出](/learn/l2-foundation/02-structured-outputs) 与 [L2-03 RAG 核心链路](/learn/l2-foundation/03-rag-fundamentals)。
- **前端与全栈开发者**：重点打通 [L1-03 首次 API 调用与流式传输](/learn/l1-starter/03-first-api-streaming) 中的 SSE 断线重连与增量渲染，再补齐服务端工具校验边界。
- **零代码或在校生**：先通读 [大模型是怎么工作的（直觉版）](/beginner/how-llm-works) 与 [LLM 新手实战手册](/beginner/llm-first-practice-handbook)，按本页首周微项目节奏每天稳定推进 1 个最小闭环。
- **算法背景转工程**：略过基础概念直奔 [L2-04 评测驱动开发](/learn/l2-foundation/04-eval-driven-dev) 与 [L3-02 Workflow vs Agent](/learn/l3-advanced/02-workflows-vs-agents)，重点补齐网关容错、权限隔离与线上观测。
:::

## 延伸阅读

- 系统主线起点：[L1-01 第一性原理与能力边界](/learn/l1-starter/01-mental-model)
- 成本与窗口精算：[L1-02 Token、上下文与成本账本](/learn/l1-starter/02-token-context-cost)
- 流式工程落地：[L1-03 首次 API 调用与流式 SSE](/learn/l1-starter/03-first-api-streaming)
- 可验收提示词：[L1-04 Prompt 作为工程契约](/learn/l1-starter/04-prompt-as-contract)
- 首关实战项目：[Lab 01 API 流式调用与 Prompt 契约](/labs/lab01-api-and-prompt)
- 长篇手把手指南：[从零到能做项目：LLM 新手实战手册](/beginner/llm-first-practice-handbook)
- 规范词汇表：[领域统一术语表（GLOSSARY）](/meta/glossary) 与 [大模型术语速查表](/beginner/glossary)

## 高频追问

**Q1：完全没有机器学习基础，直接做 LLM 应用开发够用吗？**
完全够用。2026 年的 LLM 应用开发本质上是围绕概率模型构建确定性软件工程：你最需要的是 HTTP 接口、数据结构校验、检索与数据库基础、并发容错与评测思维。数学和模型内部原理只需在影响线上行为的节点（如 Token 计费、温度采样、向量相似度、KV Cache 显存）按需补齐，参见 [实用数学基础](/beginner/math-basics)。

**Q2：新手第一天应该选云端 API 还是本地部署 Ollama？**
优先选云端 OpenAI 兼容 API。原因有三点：一是零显卡门槛、5 分钟即可跑通；二是旗舰与轻量级云端模型在指令遵循、JSON 稳定性与工具调用上显著优于本地 7B/8B 量化模型，避免新手把模型能力不足误判成自己代码写错；三是代码采用统一接口后，随时可以改两行环境变量切到本地 Ollama。

**Q3：为什么同样调用一次大模型 API，有人做的是玩具，有人做的是生产应用？**
差别不在调用代码，而在外围工程护栏。玩具只关心「输入一句话拿到回复」；生产应用则必须回答五个问题：输出格式坏了怎么自动校验降级、事实依据从哪来、调用超时或限流怎么重试熔断、权限与敏感数据怎么隔离、改动 Prompt 后怎么用固定测试集验证没有倒退。

**Q4：LangChain、LangGraph、Dify、Spring AI 等框架很多，新手应该先学哪个？**
第一周一个都不要先学。先用原生 HTTP 或官方 SDK 手写完一次流式请求、一次结构化输出校验和一次最小检索注入，看清发给模型的原始 `messages` 数组到底长什么样。等你理解了底层痛点（如状态持久化、人工审批中断、多节点观测），再去对照 [L3-05 主流框架选型对比](/learn/l3-advanced/05-frameworks-comparison) 会事半功倍。

**Q5：每天只有 1 到 2 小时业余时间，多久能做出可以写入简历的项目？**
按本指南路径，通常 4 到 6 周即可交付一个扎实项目：前 2 周完成 L1 与 [Lab 01](/labs/lab01-api-and-prompt) 打牢基础；第 3 至 5 周完成 [Lab 02](/labs/lab02-structured-eval) 和 [Lab 03](/labs/lab03-hybrid-rag)，产出一个带混合检索、来源溯源、拒答策略与离线评测报告的知识库服务；第 6 周补齐压测延迟、单次成本统计与故障复盘文档。

**Q6：怎么判断自己已经跨过 L1 入门门槛，可以进入 L2？**
用行为而非阅读时长验收：你能不看模板独立说清幻觉成因与六层技术选型边界；能手工估算一次请求的输入/输出成本；能独立跑通带超时控制、流式输出和 JSON 校验的 API 脚本，并通过 [L1-05 阶段通关门禁](/learn/l1-starter/05-stage-gate-and-project) 的自测清单。
