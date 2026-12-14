---
layout: home

hero:
  name: "LLMGuide"
  text: "大模型应用开发全栈指南"
  tagline: 从入门、基础、进阶到精通的可扩展工程体系。融合 25 篇主线精讲、5 套零依赖 Python 实验与 230+ 篇 2026 生产专题手册。
  image:
    src: /logo.svg
    alt: LLMGuide
  actions:
    - theme: brand
      text: 开始系统学习
      link: /learn/
    - theme: alt
      text: 运行 5 套动手实验
      link: /labs/

features:
  - icon: "L1"
    title: 入门篇：0 到 1 用对并调通
    details: 建立概率计算第一性原理，算清 Token、上下文窗口与解码成本，调通 OpenAI 兼容流式 API，写出六槽位 Prompt Contract。
    link: /learn/l1-starter/01-mental-model
  - icon: "L2"
    title: 基础篇：稳定可验证的应用
    details: 理解决定线上行为的模型底层机制，交付严格 Schema 结构化输出、Hybrid RAG 混合检索与评测驱动开发（EDD）闭环。
    link: /learn/l2-foundation/01-internals-for-app-devs
  - icon: "L3"
    title: 进阶篇：可控 RAG 与 Agent
    details: 区分 Workflow 与 Agent，掌握 Context Engineering、记忆系统、MCP / A2A 协议、2026 多语言框架选型与多 Agent 协作。
    link: /learn/l3-advanced/01-advanced-rag
  - icon: "L4"
    title: 精通篇：企业生产与架构决策
    details: 深入 Harness 持续进化双循环、Judge 偏差校准、OWASP 2026 安全治理、微调决策、vLLM V1 / PD 分离容量规划与 FinOps 网关。
    link: /learn/l4-mastery/01-harness-and-evolution
  - icon: "LAB"
    title: 5 套零依赖可运行实验
    details: 纯 Python 标准库实现，支持离线 --mock 模式一键跑通 50 项单测，也可直接接入任意 OpenAI 兼容模型（DeepSeek / Qwen / Ollama）。
    link: /labs/
  - icon: "REF"
    title: 全栈专题与生产设计手册
    details: 完整保留 295 篇站内路由与 155+ 篇按阶段挂载的深度专题、手撕代码题解、一手论文阅读图与 9 大行业 Copilot 生产手册。
    link: /catalog
---

## 在线工程计算器

直接拖拽参数，直观量化上下文窗口占用、前缀缓存省钱比例、Agent 多步复合成功率衰减（`p^n`）以及 KV Cache 显存账本：

<LlmCalculators default-tab="compound" />

<div class="he-cta">
  <h3>开源共建 LLMGuide</h3>
  <p>全部主线文档、可运行实验与生产设计手册基于 MIT 协议开放，欢迎 Star、提 Issue 纠错或提交 PR。</p>
  <a class="he-cta-btn" href="https://github.com/Meko1/llm-interview-guide" target="_blank" rel="noreferrer">前往 GitHub 仓库 -></a>
</div>
