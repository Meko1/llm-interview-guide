---
layout: home

hero:
  name: "LLMGuide"
  text: "大模型应用开发全栈指南"
  tagline: 从入门、基础、进阶到精通的四阶段工程体系。融合 25 篇主线精讲、5 套零依赖可运行 Python 实验、RAG / Agent / MCP / Harness 生产实践与高频面试冲刺库。
  image:
    src: /logo.svg
    alt: LLMGuide
  actions:
    - theme: brand
      text: 开始 L1-L4 主线学习
      link: /learn/
    - theme: alt
      text: 运行 5 套动手实验
      link: /labs/
    - theme: alt
      text: 面试冲刺与岗位地图
      link: /interview/job-market-2026
    - theme: alt
      text: GitHub 仓库
      link: https://github.com/Meko1/llm-interview-guide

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
    details: 深入 Harness 持续进化双循环、Judge 偏差校准、OWASP 2026 安全治理、微调决策、vLLM 容量规划与高可用 FinOps 网关。
    link: /learn/l4-mastery/01-harness-and-evolution
  - icon: "LAB"
    title: 5 套零依赖可运行实验
    details: 纯 Python 标准库实现，支持离线 --mock 模式一键跑通全部单测，也支持接入任意 OpenAI 兼容真实模型（DeepSeek / Qwen / Ollama）。
    link: /labs/
  - icon: "REF"
    title: 专题百科与 89 篇面试手册
    details: 全量保留并分组重构 235+ 篇深度专题、手撕代码题解、线上排障手册与 9 大行业 Copilot 系统设计，学完即能实战求职。
    link: /interview/high-frequency
---

## 核心工程工具与必读入口

- **[四阶段学习总纲与学习图（DAG）](/learn/)**：查看 L1 到 L4 完整依赖关系、能力里程碑与 4 周 / 12 周 / 24 周学习计划。
- **[5 套零依赖 Python 动手实验](/labs/)**：从流式 API 计量、结构化评测、从零手写 Hybrid RAG、Agent + MCP Server 到高可用网关与 Judge 校准。
- **[领域统一术语表（GLOSSARY）](/meta/glossary)**：厘清 Workflow vs Agent、Context vs Memory、KV Cache vs Prefix Cache vs Semantic Cache 等高频混淆词。
- **[架构决策记录（ADR）](/adr/)** 与 **[全站重构设计树](/meta/design-tree)**：透明记录本项目课程分层、实验设计、导航重组与门禁策略的全部权衡。
- **[2026 岗位能力地图](/interview/job-market-2026)**：面向 LLM 应用、Agent 工程、RAG & Memory、Java AI、AI Infra 五条求职路线。
- **[高频面试题速记](/interview/high-frequency)** 与 **[手撕代码题解集](/interview/coding-problems)**：面试前快速过一遍核心考点与 10 道可运行手撕实现。
- **[精选学习资源汇总](/interview/resources)**：整合高星开源课程、论文、Anthropic / OpenAI 一手工程指南与源码级实验清单。

## 在线工程计算器

直接拖拽参数，直观感受上下文窗口占用、前缀缓存省钱比例、Agent 多步复合成功率衰减（`p^n`）以及 KV Cache 显存账本：

<LlmCalculators default-tab="compound" />

<div class="he-cta">
  <h3>开源共建 LLMGuide</h3>
  <p>全部主线文档、可运行实验与生产设计手册基于 MIT 协议开放，欢迎 Star、提 Issue 纠错或提交 PR。</p>
  <a class="he-cta-btn" href="https://github.com/Meko1/llm-interview-guide" target="_blank" rel="noreferrer">前往 GitHub 仓库 -></a>
</div>
