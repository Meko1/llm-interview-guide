---
title: 大模型应用开发四阶段学习地图
description: 从 L1 入门、L2 基础、L3 进阶到 L4 精通的有向无环学习图（Learning Graph）：25 篇主线精讲、5 套零依赖 Python 动手实验与全量参考手册索引。
---

# 大模型应用开发四阶段学习地图

> **TL;DR**：本路线将大模型应用开发拆解为 **L1 入门 -> L2 基础 -> L3 进阶 -> L4 精通** 四个可验收的掌握阶段（Stage），串联 **25 篇主线章节** 与 **5 套零依赖 Python 实战实验（Capstone Lab）**。每个核心概念仅设一个唯一事实源（Concept Home），每阶段末尾提供可勾选、可运行、可断言的 **Stage Gate**；全站原有 235+ 篇深度专题与面试手册完整保留为 **Reference Vault**，按依赖按需跳转，避免碎片化刷题与重复阅读。

## 0. 路线速览（Summary Card）

| 维度 | 规格说明 |
| --- | --- |
| 主线架构 | 四阶段有向无环学习图（Learning Graph）：L1 入门 / L2 基础 / L3 进阶 / L4 精通 |
| 章节与实验规模 | 25 篇主线精讲（L1 5 篇 / L2 6 篇 / L3 7 篇 / L4 7 篇）+ 5 套 Capstone Lab |
| 实验运行门槛 | Python 3.10+ 零第三方依赖，默认支持离线 `--mock` 模式与 `unittest` 自动化校验 |
| 真实模型接入 | 兼容任意 OpenAI 协议端点（OpenAI / DeepSeek / Qwen / SiliconFlow / Ollama / vLLM） |
| 推荐学习周期 | 4 周冲刺（资深后端）/ 12 周标准（在职与在校）/ 24 周零基础精通 |
| 治理与术语基线 | [领域术语表](/meta/glossary) / [架构决策记录](/adr/) / [全站重构设计树](/meta/design-tree) |

## 1. 全景视图与六层参考架构

开始阅读前，先建立两张全局坐标系：第一张定义**个人能力如何沿 L1 到 L4 逐级跃迁**，第二张定义**企业级 LLM 应用在生产环境中的六层职责边界**。后续 25 篇文章与 5 套实验都精准落在对应坐标上。

![大模型应用开发四阶段学习地图](/diagrams/mastery-roadmap-l1-l4.svg)

*图 1：四阶段学习图（L1 入门 -> L2 基础 -> L3 进阶 -> L4 精通）与 5 套 Capstone Lab 的依赖映射。*

![企业级 LLM 应用六层参考架构](/diagrams/llm-app-stack.svg)

*图 2：企业级 LLM 应用六层参考架构（接入与网关层、编排与 Harness 层、上下文与检索层、工具与协议层、模型与推理层、评测安全与观测控制面）。*

## 2. 有向无环学习图（Learning Graph / DAG）

传统教程常以扁平目录或标签云堆砌主题，导致读者在尚未理解 Token 与上下文预算前就去调试 Agent 框架。本指南强制按**前置依赖边（A -> B 表示理解 B 必须先掌握 A）**组织主线：

```text
[L1 入门: 概率心智 + Token/成本 + SSE API + Prompt 契约] ──(Lab 01)──┐
                                                                      ▼
[L2 基础: 底层直觉 + Schema + Hybrid RAG + EDD + 异步服务] ──(Lab 02 / Lab 03)──┐
                                                                                ▼
[L3 进阶: 高级 RAG + Workflow/Agent + Context/Memory + MCP/A2A + 多 Agent] ──(Lab 04)──┐
                                                                                       ▼
[L4 精通: 持续进化 + Judge 校准 + OWASP 安全 + 微调 + 推理 + 网关/FinOps] ──(Lab 05)──> [生产架构交付]
```

### 四阶段依赖与出口验收表

| 阶段 | 前置依赖 | 入口门槛 | 核心退出交付物（Exit Deliverables） | 配套 Capstone Lab | 预计学时（h） |
| --- | --- | --- | --- | --- | ---: |
| **L1 入门** | 无 | 能读懂基础 Python 与 HTTP JSON | 跑通流式 SSE 助手、Token 成本账本、六槽位 Prompt Contract 与拒答用例 | [Lab 01](/labs/lab01-api-and-prompt) | 12 |
| **L2 基础** | L1 Stage Gate | 独立调用兼容 API 并处理重试 | 严格 Schema 校验器、BM25 + 向量 RRF 混合检索库、Golden Dataset 与异步服务 | [Lab 02](/labs/lab02-structured-eval) / [Lab 03](/labs/lab03-hybrid-rag) | 28 |
| **L3 进阶** | L2 Stage Gate | 交付带离线评测的 RAG 原型 | Workflow vs Agent 选型文档、上下文压缩策略、带预算上限的 Agent 循环与 MCP Server | [Lab 04](/labs/lab04-agent-mcp-loop) | 36 |
| **L4 精通** | L3 Stage Gate | 具备工具编排与错误定位经验 | 熔断降级网关、Rogan-Gladen 校准后的 Judge 门禁、安全红队清单与容量/FinOps 方案 | [Lab 05](/labs/lab05-production-gateway-eval) | 44 |
| **合计** | 逐级门禁 | — | 5 套可测试代码仓库 + 4 份 Stage Gate 验收记录 | 5 套实验 | 120 |

> **阅读纪律**：如果尚未通过当前阶段的 Stage Gate，不建议跳过实验直接堆叠多 Agent 框架。工程排障中 80% 的「模型变蠢」问题，根因都落在 L1 的上下文/契约缺陷与 L2 的检索/评测缺失。

### 2.1 六条不可倒置的关键依赖边

为什么本路线采用 DAG 而非自由选修列表？以下 6 条核心前置边解释了每个概念在真实系统中的因果位置：

| 依赖边（前置 -> 后继） | 跳过前置直接学后继的典型后果 | 涉及阶段 |
| --- | --- | --- |
| Token 与 Prefix Cache -> RAG 检索注入 -> Context Engineering | 盲目 `top_k=50` 塞文档导致账单暴涨、TTFT 飙升与 Context Rot | L1 -> L2 -> L3 |
| 概率心智与解码 -> Output Contract -> EDD -> Judge 校准 | 把 LLM 当确定性 API 写硬编码解析，或靠肉眼试 2 条样本就上线 | L1 -> L2 -> L4 |
| 无状态 HTTP $O(T^2)$ -> 滑动窗口 -> 分层 Memory | 误把全量原始聊天日志当 Memory，会话拉长后延迟与错误率失控 | L1 -> L3 |
| 决策阶梯 -> Workflow vs Agent $p^n$ -> Harness 持续进化 | 把 3 步固定流水线硬写成自由 Agent，10 步后成功率跌破 50% | L1 -> L3 -> L4 |
| 数据/指令分离 -> Tool Gateway -> OWASP 2026 / Lethal Trifecta | 误以为一句「忽略恶意指令」就能守住数据库权限与用户隐私 | L1 -> L3 -> L4 |
| Prefill / Decode 与 KV Cache -> 推理量化与容量规划 -> FinOps | 无法区分首字慢与吐字慢，自托管 GPU 显存估算差出一个数量级 | L2 -> L4 |

### 2.2 六层参考架构到主线章节映射

对照图 2《企业级 LLM 应用六层参考架构》，各架构层在本路线中的主修章节与实验分布如下：

| 架构层 | 核心职责 | 对应主线章节 | 对应实验 |
| --- | --- | --- | --- |
| **1. 接入与网关层** | 协议适配、SSE 流式转发、限流熔断、多模型降级、Semantic Cache | [L1-03](/learn/l1-starter/03-first-api-streaming) / [L2-05](/learn/l2-foundation/05-service-architecture) / [L4-06](/learn/l4-mastery/06-reliability-observability-finops) | [Lab 01](/labs/lab01-api-and-prompt) / [Lab 05](/labs/lab05-production-gateway-eval) |
| **2. 编排与 Harness 层** | 确定性 Workflow、有界 Agent 循环、沙箱、断点恢复、确定性验证器 | [L3-02](/learn/l3-advanced/02-workflows-vs-agents) / [L3-05](/learn/l3-advanced/05-frameworks-comparison) / [L3-06](/learn/l3-advanced/06-multi-agent-coding-harness) / [L4-01](/learn/l4-mastery/01-harness-and-evolution) | [Lab 04](/labs/lab04-agent-mcp-loop) |
| **3. 上下文与检索层** | Chunk 切分、BM25 + 向量混合检索、RRF 重排、上下文压缩、Memory | [L1-02](/learn/l1-starter/02-token-context-cost) / [L2-03](/learn/l2-foundation/03-rag-fundamentals) / [L3-01](/learn/l3-advanced/01-advanced-rag) / [L3-03](/learn/l3-advanced/03-context-and-memory) | [Lab 03](/labs/lab03-hybrid-rag) |
| **4. 工具与协议层** | Schema 契约、Tool Gateway 鉴权审批、MCP 垂直集成、A2A 水平协作 | [L1-04](/learn/l1-starter/04-prompt-as-contract) / [L2-02](/learn/l2-foundation/02-structured-outputs) / [L3-04](/learn/l3-advanced/04-tools-mcp-a2a) | [Lab 02](/labs/lab02-structured-eval) / [Lab 04](/labs/lab04-agent-mcp-loop) |
| **5. 模型与推理层** | Attention/RoPE/KV Cache、Prefix Cache、微调/后训练、并发容量规划 | [L1-01](/learn/l1-starter/01-mental-model) / [L2-01](/learn/l2-foundation/01-internals-for-app-devs) / [L4-04](/learn/l4-mastery/04-finetuning-and-adaptation) / [L4-05](/learn/l4-mastery/05-inference-and-capacity) | — |
| **6. 评测安全与观测面** | Golden Dataset、Judge 偏差校准、OWASP 2026、OTel GenAI 追踪 | [L2-04](/learn/l2-foundation/04-eval-driven-dev) / [L4-02](/learn/l4-mastery/02-production-evals-judge) / [L4-03](/learn/l4-mastery/03-security-owasp-governance) / [L4-07](/learn/l4-mastery/07-enterprise-architecture-capstones) | [Lab 02](/labs/lab02-structured-eval) / [Lab 05](/labs/lab05-production-gateway-eval) |

## 3. 三套节奏模板与角色切入点

根据现有工程背景与每周可投入时间，选择对应节奏执行；每套模板都保留全部 5 个实验，差异仅在于理论深挖与 Reference Vault 的展开幅度。

### 3.1 四周冲刺模板（资深后端 / 全栈工程师，约 12–15 小时/周）

| 周次 | 目标阶段 | 核心章节 | 必跑实验与产出 | 本周学时（h） |
| --- | --- | --- | --- | ---: |
| 第 1 周 | L1 入门 + L2 前半 | L1 `01–05` + L2 `01–02` | 跑通 Lab 01、Lab 02，完成 Prompt Contract 与 Schema 自动重试 | 14 |
| 第 2 周 | L2 后半 + L3 起步 | L2 `03–06` + L3 `01` | 跑通 Lab 03，记录 BM25 vs Dense vs RRF 的 Recall/MRR 对照 | 14 |
| 第 3 周 | L3 进阶主干 | L3 `02–07` | 跑通 Lab 04，实现最小 MCP Server 与步数/Token 熔断器 | 15 |
| 第 4 周 | L4 精通核心 | L4 `01–07`（精读 02/03/05/06/07） | 跑通 Lab 05，输出一份目标业务的架构设计评审文档 | 15 |

### 3.2 十二周标准模板（在职工程师 / 高年级学生，约 8–10 小时/周）

| 周期 | 目标阶段 | 推进策略 | 阶段里程碑 | 累计学时（h） |
| --- | --- | --- | --- | ---: |
| 第 1–2 周 | L1 入门 | 逐章精读并手写成本估算器与 SSE 解析器 | 通过 L1 Stage Gate + Lab 01 扩展题 | 16 |
| 第 3–5 周 | L2 基础 | 每周攻克 2 章，补读 `basics/` 与 `rag/` 对应条目 | 通过 L2 Stage Gate + Lab 02 / Lab 03 | 44 |
| 第 6–8 周 | L3 进阶 | 结合 1 个主流框架复现 Lab 04 循环并做性能对比 | 通过 L3 Stage Gate + Lab 04 | 74 |
| 第 9–11 周 | L4 精通 | 精读安全、推理容量、网关与持续进化双循环 | 通过 L4 Stage Gate + Lab 05 | 104 |
| 第 12 周 | 复盘与面试 | 按 [2026 岗位画像与趋势](/interview/job-market-2026) 补齐弱项 | 完成 2 套垂直系统设计白板演练 | 120 |

### 3.3 二十四周零基础精通模板（跨方向转型 / 系统深造，约 5–6 小时/周）

| 周期 | 目标阶段 | 额外补基础动作 | 阶段产出 | 累计学时（h） |
| --- | --- | --- | --- | ---: |
| 第 1–4 周 | L1 入门 | 同步补齐 Python 类型注解、`urllib`/异步 HTTP、JSON 基础 | 个人可复用的 CLI 流式问答助手 | 20 |
| 第 5–10 周 | L2 基础 | 精读 Reference Vault 中的分词、Attention、解码与检索深挖 | 带引用溯源与离线评测表的本地知识库 | 50 |
| 第 11–16 周 | L3 进阶 | 逐个拆解手写循环、MCP 协议与 2 种不同语言框架 | 具备沙箱与记忆隔离的工具型 Agent | 82 |
| 第 17–22 周 | L4 精通 | 补充 LoRA/DPO 微调实验、vLLM 容量估算与 OWASP 红队测试 | 完整多租户网关 + 校准 Judge CI 门禁 | 114 |
| 第 23–24 周 | 毕业作品与求职 | 整理 GitHub 作品集与 3 篇故障/评测复盘文章 | 端到端 Capstone 报告 + 模拟面试过关 | 126 |

### 3.4 按背景快速切入

| 读者背景 | 建议起点 | 可略读部分 | 重点补强方向 |
| --- | --- | --- | --- |
| 零基础 / 业务转技术 | [L1-01 第一性原理与能力边界](/learn/l1-starter/01-mental-model) | 无（建议完整按序推进） | HTTP/SSE 调试、Token 成本、结构化契约 |
| 传统后端 / 基础设施 | [L1-02 Token、上下文与成本账本](/learn/l1-starter/02-token-context-cost) | HTTP 重试与基础并发概念 | 概率输出评测（EDD）、RAG 召回、Prompt 注入 |
| 算法 / 训推工程师转应用 | [L1-04 把 Prompt 当接口契约](/learn/l1-starter/04-prompt-as-contract) | Transformer 基础推导 | 契约工程、Harness 权限边界、网关高可用与 FinOps |
| 近期面试冲刺 | [2026 岗位与市场画像](/interview/job-market-2026) + 各阶段 Stage Gate | 按自测清单缺口回跳对应章 | 复合误差 $p^n$、Judge 校准、OWASP 2026、系统设计 |

## 4. 全部 25 篇主线章节索引

### L1 入门（5 章）：建立概率心智与最小可控调用

| 序号 | 章节链接 | 核心 Concept Home | 配套实验 | 建议时长（min） |
| ---: | --- | --- | --- | ---: |
| 01 | [01 第一性原理与能力边界](/learn/l1-starter/01-mental-model) | 概率计算引擎、能力边界矩阵、决策阶梯、Hallucination 分类 | [Lab 01](/labs/lab01-api-and-prompt) | 20 |
| 02 | [02 Token、上下文与成本账本](/learn/l1-starter/02-token-context-cost) | Token、Context Window 预算方程、Decoding Strategy、Prefix Cache | [Lab 01](/labs/lab01-api-and-prompt) | 25 |
| 03 | [03 首次调通 API 与 SSE 流式](/learn/l1-starter/03-first-api-streaming) | OpenAI 兼容协议、Responses API、SSE、TTFT/TPOT、$O(T^2)$ 历史账单 | [Lab 01](/labs/lab01-api-and-prompt) | 25 |
| 04 | [04 把 Prompt 当接口契约](/learn/l1-starter/04-prompt-as-contract) | Prompt Contract 六槽位、XML 分隔、Few-shot 拒答、数据/指令分离 | [Lab 01](/labs/lab01-api-and-prompt) | 25 |
| 05 | [05 L1 关卡验收与实战项目](/learn/l1-starter/05-stage-gate-and-project) | 8 大新手排雷、Lab 01 导览、Stage Gate 自测清单、5 道模拟面试 | [Lab 01](/labs/lab01-api-and-prompt) | 25 |

### L2 基础（6 章）：结构化交付、混合检索与评测驱动

| 序号 | 章节链接 | 核心 Concept Home | 配套实验 | 建议时长（min） |
| ---: | --- | --- | --- | ---: |
| 06 | [01 应用视角的模型底层机制](/learn/l2-foundation/01-internals-for-app-devs) | Attention、RoPE、Prefill/Decode、KV Cache、MoE 路由 | — | 30 |
| 07 | [02 结构化输出与契约工程](/learn/l2-foundation/02-structured-outputs) | Output Contract、JSON Schema、Constrained Decoding、修复重试 | [Lab 02](/labs/lab02-structured-eval) | 30 |
| 08 | [03 RAG 核心链路与混合检索](/learn/l2-foundation/03-rag-fundamentals) | RAG、Chunk、BM25、Dense 向量、Hybrid Retrieval（RRF）、Grounding | [Lab 03](/labs/lab03-hybrid-rag) | 35 |
| 09 | [04 评测驱动开发（EDD）](/learn/l2-foundation/04-eval-driven-dev) | EDD、Golden Dataset、失败分类学、确定性断言与回归门禁 | [Lab 02](/labs/lab02-structured-eval) | 30 |
| 10 | [05 从脚本到异步流式服务](/learn/l2-foundation/05-service-architecture) | 异步并发、背压、流式取消、超时预算传播、幂等与限流 | [Lab 02](/labs/lab02-structured-eval) | 30 |
| 11 | [06 L2 关卡验收与知识库复盘](/learn/l2-foundation/06-stage-gate-and-project) | L2 Stage Gate、Lab 02/03 联动验收与典型检索故障复盘 | [Lab 03](/labs/lab03-hybrid-rag) | 25 |

### L3 进阶（7 章）：上下文工程、协议生态与可控 Agent

| 序号 | 章节链接 | 核心 Concept Home | 配套实验 | 建议时长（min） |
| ---: | --- | --- | --- | ---: |
| 12 | [01 进阶 RAG 与 RAGAS 评估](/learn/l3-advanced/01-advanced-rag) | 查询改写、Rerank、父子切分、ACL 权限过滤、RAGAS 指标 | [Lab 03](/labs/lab03-hybrid-rag) | 35 |
| 13 | [02 Workflow vs Agent 与 p^n](/learn/l3-advanced/02-workflows-vs-agents) | Workflow vs Agent、复合误差 $p^n$、`pass@k` vs `pass^k` | [Lab 04](/labs/lab04-agent-mcp-loop) | 35 |
| 14 | [03 上下文工程与记忆系统](/learn/l3-advanced/03-context-and-memory) | Context Engineering、Context Rot、压缩隔离、分层 Memory | [Lab 04](/labs/lab04-agent-mcp-loop) | 35 |
| 15 | [04 工具工程、MCP 与 A2A](/learn/l3-advanced/04-tools-mcp-a2a) | 工具描述设计、Tool Gateway、MCP（JSON-RPC 2.0）、A2A 互操作 | [Lab 04](/labs/lab04-agent-mcp-loop) | 35 |
| 16 | [05 2026 主流多语言框架选型](/learn/l3-advanced/05-frameworks-comparison) | 手写循环 / LangGraph / PydanticAI / ADK / Vercel AI / Spring AI / Eino | — | 30 |
| 17 | [06 多 Agent 与 Coding Harness](/learn/l3-advanced/06-multi-agent-coding-harness) | 分治与路由拓扑、Harness 确定性验证、Coding Agent 沙箱回路 | [Lab 04](/labs/lab04-agent-mcp-loop) | 35 |
| 18 | [07 L3 关卡验收与实战复盘](/learn/l3-advanced/07-stage-gate-and-project) | L3 Stage Gate、Lab 04 验收清单与 Agent 失控故障复盘 | [Lab 04](/labs/lab04-agent-mcp-loop) | 25 |

### L4 精通（7 章）：生产治理、推理容量与持续进化

| 序号 | 章节链接 | 核心 Concept Home | 配套实验 | 建议时长（min） |
| ---: | --- | --- | --- | ---: |
| 19 | [01 Harness 与 Agent 持续进化](/learn/l4-mastery/01-harness-and-evolution) | Continuous Evolution 在线/离线双循环、Trace 蒸馏、灰度晋升 | [Lab 05](/labs/lab05-production-gateway-eval) | 35 |
| 20 | [02 生产评测与 Judge 校准](/learn/l4-mastery/02-production-evals-judge) | LLM-as-a-Judge、TPR/TNR、Rogan-Gladen 纠偏、Evaluation Gate | [Lab 05](/labs/lab05-production-gateway-eval) | 35 |
| 21 | [03 OWASP 2026 安全与治理](/learn/l4-mastery/03-security-owasp-governance) | OWASP LLM/ASI Top 10、Lethal Trifecta、间接注入与审批闸门 | [Lab 05](/labs/lab05-production-gateway-eval) | 35 |
| 22 | [04 微调与后训练决策](/learn/l4-mastery/04-finetuning-and-adaptation) | SFT / LoRA / DPO / GRPO / RLVR 选型边界与 ROI 核算 | — | 35 |
| 23 | [05 推理优化与容量规划](/learn/l4-mastery/05-inference-and-capacity) | PagedAttention、Continuous Batching、量化、KV 显存与并发估算 | — | 35 |
| 24 | [06 高可用网关、观测与 FinOps](/learn/l4-mastery/06-reliability-observability-finops) | 熔断降级、Semantic Cache、OTel GenAI 追踪、单位成本治理 | [Lab 05](/labs/lab05-production-gateway-eval) | 35 |
| 25 | [07 企业级系统设计与 L4 验收](/learn/l4-mastery/07-enterprise-architecture-capstones) | 多租户控制面、垂直行业 Capstone 蓝图、L4 Stage Gate | [Lab 05](/labs/lab05-production-gateway-eval) | 40 |

## 5. 五套零依赖动手实验（Capstone Labs）

所有实验遵循 [ADR-0003](/adr/) 的零第三方依赖约束，仅依赖 Python 3.10+ 标准库即可在 5 秒内完成离线 `--mock` 验证与 `unittest` 回归；配置环境变量后可无缝切换 `--live` 调用真实模型。详见 [实验总览与运行说明](/labs/)。

| 实验编号 | 导览文档 | 对应阶段 | 核心手写模块 | 离线运行入口 |
| --- | --- | --- | --- | --- |
| **Lab 01** | [API 流式与 Prompt 契约](/labs/lab01-api-and-prompt) | L1 入门 | Token/成本估算、SSE 拆包、指数退避、六槽位契约 | `python -m labs.lab01_api_and_prompt.run --mock` |
| **Lab 02** | [结构化输出与 EDD 评测](/labs/lab02-structured-eval) | L2 基础 | JSON Schema 校验、自动修复重试、Golden Dataset 评测器 | `python -m labs.lab02_structured_eval.run --mock` |
| **Lab 03** | [从零手写 Hybrid RAG](/labs/lab03-hybrid-rag) | L2–L3 | 文档切分、BM25、TF-IDF 向量、RRF 融合与 Grounding 检查 | `python -m labs.lab03_hybrid_rag.run --mock` |
| **Lab 04** | [Agent 循环与 MCP Server](/labs/lab04-agent-mcp-loop) | L3 进阶 | 有界 ReAct 循环、权限门禁、JSON-RPC 2.0 MCP Server | `python -m labs.lab04_agent_mcp_loop.run --mock` |
| **Lab 05** | [模型网关与 Judge 校准](/labs/lab05-production-gateway-eval) | L4 精通 | 熔断降级、租户隔离 Semantic Cache、Rogan-Gladen 纠偏 | `python -m labs.lab05_production_gateway_eval.run --mock` |

一键执行全仓实验测试：

```bash
python -m unittest discover -s labs -p "test_*.py" -v
```

### 5.1 离线 `--mock` 与真实 `--live` 环境准备

本地学习无需安装任何第三方 pip 包，只需确认 `python --version` 为 `3.10` 及以上。完成离线 `--mock` 断言后，若希望使用真实大模型对比延迟、缓存命中与输出质量，按以下方式注入任意 OpenAI 兼容端点变量即可：

```bash
# Linux / macOS 示例（可替换为 OpenAI / DeepSeek / Qwen / SiliconFlow / Ollama / vLLM）
export OPENAI_BASE_URL="https://api.openai.com/v1"
export OPENAI_API_KEY="sk-your-key"
export OPENAI_MODEL="gpt-4.1-mini"
python -m labs.lab01_api_and_prompt.run --live
```

```powershell
# Windows PowerShell 示例
$env:OPENAI_BASE_URL = "http://127.0.0.1:11434/v1"
$env:OPENAI_API_KEY  = "ollama"
$env:OPENAI_MODEL    = "qwen2.5:7b"
python -m labs.lab01_api_and_prompt.run --live
```

| 运行模式 | 网络与费用 | 确定性 | 适用场景 |
| --- | --- | --- | --- |
| `--mock`（默认） | 离线、零费用 | 100% 确定 | CI 回归、理解协议帧/算法细节、快速改参数对照 |
| `--live` | 需外网或本地 Ollama/vLLM | 概率输出 | 观察真实模型 TTFT/TPOT、拒答稳定性与 Prompt 鲁棒性 |

## 6. 与外部主流开源课程/著作的对标

在设计本路线前，我们对社区公认的高星项目与一线工程指南做了横向拆解，识别各自强项与覆盖盲区，并将它们统一收束到同一套四阶段 DAG 中：

| 外部标杆 | 核心强项 | 主要局限 / 缺口 | 本指南的吸收与统一方式 |
| --- | --- | --- | --- |
| Datawhale `llm-universe` | 中文入门友好、手把手搭建个人知识库 | 偏早期框架 API 教程，缺少生产评测、网关与安全治理 | L1–L2 承接零门槛体验，但去除重框架依赖，前置 Token 账本与 EDD |
| Datawhale `all-in-rag` | RAG 切分、检索、重排链路系统详尽 | 独立于 Agent/Harness、推理容量与多租户网关之外 | 收敛为 L2-03 + L3-01 + Lab 03，并与权限过滤、Semantic Cache 打通 |
| Datawhale `hello-agents` | 覆盖 Agent 范式演进与多框架实践 | 对 Judge 偏差校准、FinOps 与持续进化双循环涉及较少 | L3-02 至 L3-06 吸收范式拆解，补齐复合误差 $p^n$ 与 L4 治理闭环 |
| Datawhale `happy-llm` | 从零实现 Transformer 与预训练原理扎实 | 偏算法训练视角，应用层契约/流式/安全链路不是主轴 | 采用「应用视角先导（L2-01 / L4-04）+ `basics/` 原理深挖外链」 |
| Maxime Labonne `llm-course` | 覆盖面广，微调、量化、推理生态紧跟前沿 | 以 Notebook 与外链清单为主，缺少统一术语与应用工程门禁 | 引入 `GLOSSARY.md` 唯一术语源，将微调与推理纳入 L4-04 / L4-05 ROI 决策 |
| Chip Huyen *AI Engineering* | 评测方法论、数据飞轮与系统权衡极为严谨 | 偏方法论综述，缺少可直接运行的端到端代码与 2026 协议细节 | 将 EDD 与评测门禁贯通 L2–L4，并以 5 套 `unittest` 实验落地 |
| Anthropic Engineering | Workflow vs Agent 边界、Context Engineering 与 Harness 洞察深刻 | 分散在多篇工程博客中，无渐进式入门前置 | 确立为 L3–L4 主线骨架，用 L1–L2 铺平前置认知与定量计算 |
| OpenAI Agents Guide | 实用工具设计、Guardrails 与交接模式清晰 | 偏单厂商 SDK 视角，跨厂商兼容与自托管推理不足 | 坚持 OpenAI 兼容协议 + MCP/A2A 开放标准 + 多语言框架中立对比 |

本路线的差异化在于**三项结构约束**：

1. **Concept Home 单一定义**：每个核心术语只在主线一处深度展开，其余章节与 Reference Vault 通过链接引用，杜绝口径漂移。
2. **双层零破坏保留**：学习主线保持 25 篇精炼可读，原有 235+ 篇行业 Copilot、底层原理与面试题库全量保留，按需下钻。
3. **可验证工程闭环**：每一级都配备 `读文档 -> 跑 --mock 实验 -> 改参数做对照 -> 勾选 Stage Gate` 的四步验收，而不是「看过即学会」。

## 7. 动态阶段挂载总览（自动汇总主线与升级专题）

下方视图直接由 `docs/learn/curriculum.json` 与全站 Markdown Frontmatter（`stageId` / `trackRole`）在构建期自动扫描生成。未来增删阶段或升级任意专题文档时，只需更新配置与文档头即可自动归档展示：

<StageMountedDirectory />

## 8. 治理文档、高频参考库与求职出口

### 7.1 治理与术语基线

- **唯一术语源**：[领域术语表（GLOSSARY）](/meta/glossary) — 查阅全部规范术语及明确禁用的混淆说法（例如 `Workflow` vs `Agent`、`KV Cache` vs `Semantic Cache`）。
- **架构决策记录**：[ADR 索引](/adr/) — 查阅双层目录、四阶段学习图、零依赖实验、静态 SVG 与严苛死链门禁的设计依据。
- **重构设计树**：[全站深度重构设计树](/meta/design-tree) — 查阅 16 个核心架构问题的压力测试记录与重构前审计基线。
- **求职与市场趋势**：[2026 大模型岗位与能力画像](/interview/job-market-2026) — 结合目标岗位（应用开发 / Agent / RAG / 评测 / 推理工程）反推重点章节。

### 7.2 与 L1 最常联动的 Reference Vault 入口

主线章节聚焦工程因果与可执行决策；当你想继续深挖某项底层原理或协议细节时，可直接按需下钻到对应参考条目：

| 主题方向 | Reference Vault 入口 | 建议搭配阅读时机 |
| --- | --- | --- |
| 零基础原理解读 | [大语言模型是如何工作的](/beginner/how-llm-works) / [LLM 基础原理总览](/basics/overview) | 学完 L1-01 后补齐直观底层印象 |
| 分词、采样与长窗口 | [Tokenizer 与分词](/basics/tokenizer) / [解码策略](/basics/decoding) / [长上下文](/basics/long-context) | 学完 L1-02 后查 BPE 与采样细节 |
| 流式传输生产实践 | [LLM 流式传输生产实践](/engineering/llm-streaming-production) | 学完 L1-03 后排查反代缓冲与断连 |
| 提示工程与注入攻防 | [Prompt Engineering](/prompt/prompt-engineering) / [CoT 推理](/prompt/cot-reasoning) / [Prompt 注入](/prompt/prompt-injection) | 学完 L1-04 后扩展攻防案例库 |

## 9. 推荐的单章学习循环

为避免「收藏即精通」，每学完一章建议按以下固定节奏执行（单章约 45–60 分钟）：

1. **读顶栏与 TL;DR（3 分钟）**：确认前置依赖、本节可验证产出与对应实验。
2. **精读核心模型与表格（20 分钟）**：重点关注公式中的变量口径、边界条件与反例，而不是背诵定义。
3. **运行并扰动代码（15 分钟）**：运行本章脚本或 `--mock` 实验，至少修改 1 个参数（如上下文上限、前缀顺序、重试策略）观察输出差异。
4. **口述回答文末追问（10 分钟）**：合上页面尝试用 2 分钟结构化作答文末 4 道面试追问，答不出即回看对应小节。

准备就绪后，直接进入第一站：[L1-01 第一性原理与能力边界](/learn/l1-starter/01-mental-model)。
