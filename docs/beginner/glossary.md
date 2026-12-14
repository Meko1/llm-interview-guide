---
title: "大模型术语速查表（直觉与误区版）"
stageId: l1-starter
trackRole: deep-dive
order: 102
difficulty: 入门
readingTime: 16 分钟
updated: "2026-12"
prerequisites:
  - text: 大模型零基础入门
    link: /beginner/getting-started
  - text: 领域统一术语表（GLOSSARY）
    link: /meta/glossary
outcomes:
  - 按模型基础、训练对齐、应用开发、推理部署、评测安全五大分组快速查清高频术语直觉
  - 精准辨析缓存三兄弟、记忆三层次与 Workflow/Agent/Harness 等高频易混词
  - 在速查直觉与规范定义之间建立映射，直接跳转至各术语的 Concept Home 深入学习
---

# 大模型术语速查表

> **定位提要**：本页定位为**新手友好的直觉与排雷速查字典**，按五大工程领域分组，每个术语提供「一句话类比 + 高频误区 + 深入入口」。若需查阅全站唯一规范定义与推荐/禁用译法，请访问规范词表 [领域统一术语表（GLOSSARY）](/meta/glossary)。

## 一、问题与 2025-2026 现状校准

大模型领域缩写密集，且 2025 至 2026 年又新增了 RLVR、MCP、A2A、Harness、Context Rot、Lethal Trifecta 等工程高频词。新手翻车往往不是「没听过词」，而是**把名字相近的词混为一谈**（例如把 KV Cache 当成 Redis 响应缓存，或把 Context Window 当成跨会话 Memory）。

先明确本页与全站规范词表、各专题深度文档的分工边界，避免重复阅读：

| 文档载体 | 核心职责 | 适用时机 | 访问入口 |
| :--- | :--- | :--- | :--- |
| **本页（术语速查表）** | 生活化类比、常见误区预警、按模块快速定位 | 读文章遇到生词，30 秒建立正确直觉 | 当前页面 |
| **GLOSSARY（规范词表）** | 单一真相源（SSOT），给出严格工程定义与避坑同义词 | 写架构评审文档、统一团队口径、面试背标准定义 | [GLOSSARY](/meta/glossary) |
| **Concept Home（专题主页）** | 完整原理推导、代码示例与生产权衡 | 准备动手落地或深挖某一子模块机制 | 各表最右列链接 |

## 二、模型基础

| 术语 | 一句话直觉类比 | 常见误区 | 规范与深挖入口 |
| :--- | :--- | :--- | :--- |
| **LLM（大语言模型）** | 读遍海量文本后擅长「概率文字接龙」的超大神经网络 | 当成实时数据库或具备自我意识的大脑 | [工作原理直觉版](/beginner/how-llm-works) |
| **Token / Tokenizer** | 把文章切成计费积木块的切词器，积木可能是字、词根或字节 | 以为 1 个 Token 等于 1 个汉字或英文单词 | [Tokenizer](/basics/tokenizer) / [GLOSSARY](/meta/glossary) |
| **Parameter（参数）** | 模型内部数十亿个可调节旋钮，7B 即 70 亿个浮点权重 | 认为参数越多就绝对越聪明、越适合所有场景 | [小语言模型 SLM](/models/slm) |
| **Embedding / 向量** | 把文字或图片映射到语义地图上的坐标数组 | 认为两个向量余弦值高就一定代表逻辑蕴含 | [Embedding](/basics/embeddings) |
| **Context Window** | 模型单次答题时桌面能摊开的最大纸张总页数 | 误以为是永久记忆，或塞满整个桌面不会掉点 | [长上下文](/basics/long-context) / [GLOSSARY](/meta/glossary) |
| **Autoregressive（自回归）** | 逐个吐出 Token，每次把刚说的话拼回前文再预测下一个 | 以为模型先在脑中打完完整腹稿再统一打印 | [自回归训练](/basics/autoregressive-training) |
| **Transformer / Attention** | 让句子里每个词都能直接向相关前词「回头查照」的并行架构 | 认为 Attention 权重等同于人类因果推理证据 | [Transformer](/basics/transformer) / [Attention](/basics/attention) |
| **MHA / GQA / MLA** | 注意力的显存瘦身家族，通过共享或压缩键值降低显存占用 | 把它们当成互相完全独立的非 Transformer 架构 | [Attention 变体](/basics/attention) |
| **RoPE（位置编码）** | 给每个词打上可感知相对距离的旋转坐标戳 | 以为模型原生就知道词的先后顺序 | [位置编码](/basics/position-encoding) |
| **MoE（混合专家）** | 团队有上百位专家，但每次只叫最匹配的几位出手以省算力 | 混淆总参数与单 Token 实际激活参数 | [MoE 架构](/basics/moe) |
| **Encoder / Decoder** | 编码器擅长双向阅读理解（如 BERT），解码器擅长续写生成（如 GPT） | 认为 Decoder-only 不能做分类与抽取任务 | [经典模型盘点](/models/classic-models) |
| **Scaling Law / 多模态** | 算力、数据与参数按幂律提效；多模态把图文音统一进同一表示空间 | 以为原生多模态能 100% 替代高精度版面解析 | [缩放定律](/pretraining/scaling-law) / [多模态](/multimodal/multimodal) |

## 三、训练与对齐

| 术语 | 一句话直觉类比 | 常见误区 | 规范与深挖入口 |
| :--- | :--- | :--- | :--- |
| **Pre-training（预训练）** | 耗费海量算力通读全网语料的「通识基础教育」 | 企图在中小团队从零重做通用预训练 | [预训练总览](/pretraining/pretrain) |
| **Base vs Instruct 模型** | Base 只会顺着往下续写；Instruct 经过调教会听指令答题 | 直接拿 Base 模型接对话业务却怪它答非所问 | [微调范式](/finetuning/finetuning) |
| **SFT（监督微调）** | 用高质量「指令与示范答案」成对样本教模型模仿格式与风格 | 试图靠几百条 SFT 样本注入频繁变动的业务知识 | [微调范式](/finetuning/finetuning) |
| **LoRA / QLoRA** | 冻结大块原权重，只在旁路挂轻量化低秩补丁以低显存微调 | 以为 LoRA 在所有任务上都能无损替代全量训练 | [LoRA 微调](/finetuning/lora) |
| **RLHF / DPO（偏好对齐）** | 用「好回答 vs 差回答」对比信号校准模型礼貌、诚实与安全 | 忽略过度偏好优化可能引发「迎合用户」偏置 | [RLHF](/finetuning/rlhf) / [偏好优化](/finetuning/preference-optimization) |
| **RLVR（可验证强化学习）** | 用代码单测、数学标准答案等客观判分器驱动模型学会反思回溯 | 把 RLVR 与纯主观打分的 RLHF 混为一谈 | [推理模型与慢思考](/advanced/reasoning-models) |
| **Distillation（蒸馏）** | 让旗舰大模型充当老师生成高质量轨迹，教会轻量小模型降本提速 | 忽视商业协议中对模型输出蒸馏的合规限制 | [小语言模型 SLM](/models/slm) |
| **Synthetic Data（合成数据）** | 由强模型与校验器按规则批量生成的训练或评测语料 | 不做去重与质量过滤直接循环自喂导致模型坍塌 | [合成数据](/finetuning/synthetic-data) |

## 四、应用开发

| 术语 | 一句话直觉类比 | 常见误区 | 规范与深挖入口 |
| :--- | :--- | :--- | :--- |
| **Prompt Contract** | 带角色边界、输入源、约束、格式与拒答条件的版本化需求说明书 | 当作玄学咒语，靠反复堆砌感叹和形容词碰运气 | [L1-04 Prompt 契约](/learn/l1-starter/04-prompt-as-contract) |
| **Output Contract** | 供下游代码严格校验的 JSON Schema / Pydantic 结构契约 | 仅在提示词里口头要求「请返回 JSON」而不校验 | [L2-02 结构化输出](/learn/l2-foundation/02-structured-outputs) |
| **Few-shot / CoT** | 给示范样例引导格式，或引导模型显式分步展开中间推理 | 在已内置慢思考的推理模型上强行堆砌冗长 CoT | [Prompt 工程](/prompt/prompt-engineering) / [思维链](/prompt/cot-reasoning) |
| **RAG（检索增强生成）** | 答题前先翻开最新授权资料，把相关段落放上桌面再作答 | 以为接上向量库就能根治幻觉，忽略切块与重排 | [L2-03 RAG 核心链路](/learn/l2-foundation/03-rag-fundamentals) |
| **Chunk / Hybrid Retrieval** | 带标题与权限元数据的文档切片；关键词与向量双路召回再融合 | 按固定字数硬切表格，或只靠单路向量检索专有名词 | [切块与检索](/rag/chunking-retrieval) / [GLOSSARY](/meta/glossary) |
| **Grounding（证据锚定）** | 让输出中的每条事实主张都能追溯到本次检索片段或工具返回值 | 把「行文流畅有条理」误认为有证据支撑 | [GLOSSARY](/meta/glossary) |
| **Workflow vs Agent** | Workflow 走代码写死的流程图；Agent 按观察结果动态决定下一步工具 | 不管业务确定性高低，一律强上自主 Agent 循环 | [L3-02 Workflow vs Agent](/learn/l3-advanced/02-workflows-vs-agents) |
| **Context Engineering / Rot** | 动态筛选、压缩并隔离高信噪比上下文；Rot 指噪声堆积引发的退化 | 把所有历史与大段工具日志原封不动长期拼接 | [上下文工程](/agent/context-engineering) / [GLOSSARY](/meta/glossary) |
| **Memory（记忆系统）** | 跨会话持久化、可作用域隔离、可撤销删除的外部用户/情景状态 | 把原始聊天流水直接全量灌回下一轮请求 | [Agent 记忆](/agent/agent-memory) / [GLOSSARY](/meta/glossary) |
| **Function Calling / MCP / A2A** | 模型吐出工具意图；MCP 统一模型连工具，A2A 统一跨 Agent 协作 | 误以为模型自己直接执行了数据库写入，或把 A2A 当 MCP 替代 | [MCP](/agent/mcp) / [A2A](/agent/a2a-protocol) |
| **Harness（运行时底座）** | 包裹在模型外的确定性工程外壳：循环控制、沙箱、权限、恢复与校验 | 以为生产 Agent 只是一个薄封装的 API 客户端 | [L4-01 Harness 演进](/learn/l4-mastery/01-harness-and-evolution) |

## 五、推理与部署

| 术语 | 一句话直觉类比 | 常见误区 | 规范与深挖入口 |
| :--- | :--- | :--- | :--- |
| **Inference（推理）** | 冻结模型权重后对外提供生成服务的运行阶段（区别于训练） | 把中文「推理（部署预测）」与「逻辑推理（Reasoning）」混淆 | [推理优化](/inference/inference-optimization) |
| **Decoding Strategy** | 从词表概率分布里挑选下一个 Token 的采样规则（温度、Top-p 等） | 把 `temperature` 当作「模型智商或真实性开关」 | [解码与采样](/basics/decoding) |
| **Prefill / Decode** | Prefill 并行读完输入（算力瓶颈）；Decode 逐词吐字（带宽瓶颈） | 用同一套硬件压测指标同时评估长输入与长输出 | [推理基准测试](/inference/inference-benchmark) |
| **KV Cache / Prefix Cache** | KV Cache 缓存单次历史注意力状态；Prefix Cache 跨请求复用相同前缀 | 把它们当成应用层 Redis 问答结果缓存 | [KV Cache](/inference/kv-cache) / [GLOSSARY](/meta/glossary) |
| **Semantic Cache** | 按用户提问向量相似度直接命中历史完整回答的应用层缓存 | 未做租户、权限与时效隔离导致跨用户泄密 | [语义缓存实战](/interview/llm-cache-correctness-semantic-cache-playbook) |
| **Quantization（量化）** | 用 INT8 / FP8 / INT4 等低精度压缩权重，省显存提吞吐但略有损 | 不跑业务回归集就直接上线激进低比特量化 | [模型量化](/inference/quantization) |
| **FlashAttention / vLLM** | 硬件感知的高效注意力算子；采用 PagedAttention 的高吞吐推理引擎 | 认为装上 vLLM 不用调显存与并发参数就能稳态运行 | [FlashAttention](/advanced/flash-attention) / [推理框架](/inference/serving-frameworks) |
| **TTFT / TPOT / Throughput** | 首字等待耗时 / 后续单字间隔 / 系统整体每秒产出吞吐 | 只盯平均耗时，忽略 P99 首字延迟导致的流式体验卡顿 | [推理基准测试](/inference/inference-benchmark) |
| **Test-time Compute** | 回答前花更多推理算力进行思考、验证或搜索，以时间换准确率 | 简单分类任务也开长思考，导致延迟与账单暴涨 | [推理时扩展](/inference/test-time-scaling) |

## 六、评测与安全

| 术语 | 一句话直觉类比 | 常见误区 | 规范与深挖入口 |
| :--- | :--- | :--- | :--- |
| **Hallucination（幻觉）** | 语义通顺却缺乏事实依据或违背给定证据的自信编造 | 认为只靠提示词写「严禁胡说」即可彻底杜绝 | [能力边界与误区](/beginner/llm-capabilities) |
| **EDD（评测驱动开发）** | 改 Prompt 或换模型前，先固定失败分类、样本集与自动评分器 | 凭主观试聊两条觉得不错就直接发版 | [L2-04 评测驱动开发](/learn/l2-foundation/04-eval-driven-dev) |
| **Golden Dataset** | 版本化沉淀的真实失败案例、边界输入、对抗与应拒答测试集 | 临时手写 5 条理想正例充当回归基准 | [GLOSSARY](/meta/glossary) |
| **Evaluation Gate** | 接入 CI 的发布硬门禁，质量、延迟或成本回归即自动阻断上线 | 把评测做成无人查看的事后统计看板 | [发布门禁设计](/interview/evaluation-release-gates) |
| **LLM-as-a-Judge** | 用强模型配明确评分细则自动批改主观输出，需对照人工做 TPR/TNR 校准 | 把未经校准的裁判模型打分当成绝对真值 | [L4-02 Judge 校准](/learn/l4-mastery/02-production-evals-judge) |
| **Benchmark / 数据污染** | 公开标准化考卷（MMLU、GSM8K 等）；污染指考题泄漏进训练集 | 直接按公开榜单第一名选型，忽略自有业务分布差异 | [评测基准](/evaluation/benchmarks) |
| **Perplexity（困惑度）** | 衡量语言模型对下一词有多犹豫的指标，越低表示拟合越自信 | 认为困惑度低就一定代表业务指令遵循和安全性好 | [实用数学基础](/beginner/math-basics) |
| **Tool Gateway** | 拦截所有工具调用的服务端安全闸门，负责鉴权、限流、幂等与审计 | 把数据库连接串或写接口直接暴露给模型自由拼接 | [工具网关安全](/interview/tool-gateway-security-design) |
| **Prompt Injection** | 恶意外部文本伪装成系统指令，劫持模型忽略原规则或外泄信息 | 企图只靠系统提示词强调「不要听用户的」完成防御 | [提示注入攻防](/prompt/prompt-injection) |
| **Lethal Trifecta** | Agent 同时具备私有数据访问、不可信外部输入与外发通道的高危组合 | 忽视三者同时满足时外部网页即可诱导静默数据外泄 | [L4-03 安全治理](/learn/l4-mastery/03-security-owasp-governance) |

## 七、高频易混组对比与全链路速查算例

线上最常引发设计事故的混淆集中在「三种 Cache」：

| 缓存类型 | 所在层级 | 命中条件 | 典型首字降延幅度（参考） | 核心风险与防线 |
| :--- | :--- | :--- | ---: | :--- |
| **KV Cache** | 推理引擎显存 | 同一请求内部解码历史 | 70% - 95% | 显存随上下文线性增长，需 PagedAttention 治理 |
| **Prefix Cache** | 推理引擎显存 | 多请求完全一致的开头 Token 序列 | 50% - 85% | 动态时间戳放最开头会导致前缀命中率归零 |
| **Semantic Cache** | 应用层向量缓存 | 问题向量相似度超过阈值 | 90% - 98% | 跨租户或过期事实泄露，必须按租户与版本号分桶 |

用一段极简 Python 伪代码把常见术语放回单次请求的真实位置，便于建立全局坐标系：

```python
def handle_user_query(user_id: str, query: str) -> dict:
    # 1. Context Engineering: 先走 Hybrid Retrieval 取证据，不盲目塞长上下文
    chunks = hybrid_retrieve(query, tenant=user_id, top_k=5)
    # 2. Prompt Contract: 固定前缀放最前以命中 Prefix Cache
    messages = build_prompt_contract(system_rules=STATIC_RULES, evidence=chunks, query=query)
    # 3. Inference + Output Contract: 推理端使用 KV Cache，返回后执行 Schema 硬校验
    raw = call_llm_with_schema(messages, schema=AnswerSchema, temperature=0.1)
    # 4. Tool Gateway: 若模型输出工具意图，必须在服务端完成鉴权与幂等检查
    if raw.tool_call:
        return execute_via_tool_gateway(user_id=user_id, call=raw.tool_call)
    # 5. EDD Observability: 记录 Token、延迟与证据引用供离线 Golden Dataset 抽检
    log_trace(user_id=user_id, evidence_ids=[c.id for c in chunks], output=raw)
    return raw.model_dump()
```

## 八、常见术语误用排障清单

| 误用现象 | 导致的工程事故 | 正确替代与修正方式 |
| :--- | :--- | :--- |
| 把 **Context Window** 叫成「模型记忆」 | 每次对话拼接全部历史，账单与延迟失控 | 区分瞬时窗口与外部持久化 **Memory**，定期做上下文压缩 |
| 把 **Prefix Cache** 与 **Semantic Cache** 混谈 | 业务层乱用语义缓存，A 员工问出 B 部门薪资 | 静态指令复用靠引擎 Prefix Cache；语义缓存必须强绑定 ACL 键 |
| 把所有多步代码调用称作 **Agent** | 为确定性流程引入不可控自主循环，线上频繁跑飞 | 固定分支直接落 **Workflow**，仅动态探索环节使用有界 Agent |
| 把 **SFT 微调** 当成知识更新手段 | 文档改版后模型继续吐出旧版本口径 | 知识更新交 **RAG**；微调专注格式、风格、领域术语与延迟蒸馏 |
| 把 **公开榜单排名** 当成上线依据 | 选了榜单高分模型，但在自家中文表格抽取上表现极差 | 建立业务专属 **Golden Dataset** 与 **Evaluation Gate** 实测选型 |

::: details 折叠扩展：一张图串联单次生产请求的 15 个核心术语
```text
用户问题
  ──> [Tokenizer] 切分并估算预算
  ──> [Hybrid Retrieval] 检索带权限的 [Chunk] 证据
  ──> [Context Engineering] 拼装 [Prompt Contract]（静态前缀在前）
  ──> 推理引擎命中 [Prefix Cache] -> Prefill -> [KV Cache] 加速 Decode
  ──> [Decoding Strategy] 采样并经 [Output Contract] 校验结构
  ──> 若需外部动作 -> 经 [Tool Gateway] / [MCP] 鉴权执行（规避 [Lethal Trifecta]）
  ──> 全链路日志回流 [EDD] / [Golden Dataset] 与 [LLM-as-a-Judge] 校准门禁
```
:::

## 延伸阅读

- 唯一规范词表：[领域统一术语表（GLOSSARY）](/meta/glossary)
- 零基础全景入口：[大模型零基础入门](/beginner/getting-started)
- 零公式工作机制：[大模型是怎么工作的（直觉版）](/beginner/how-llm-works)
- 成本与窗口精算：[L1-02 Token、上下文与成本账本](/learn/l1-starter/02-token-context-cost)
- 首关可运行实验：[Lab 01 API 流式调用与 Prompt 契约](/labs/lab01-api-and-prompt)
- 底层架构总览：[大模型基础总览](/basics/overview)

## 高频追问

**Q1：本页和 `GLOSSARY.md`（`/meta/glossary`）有什么区别，面试前该看哪份？**
本页用来「快速听懂直觉并避开混淆」，覆盖底层训练、推理到应用安全 50 余个高频词；`/meta/glossary` 是全站规范词表，强调单一精确定义与禁止混用的口径（Avoid 列表）。建议初学先翻本页建立画面感，写方案或面试前对照 `/meta/glossary` 校准专业表达。

**Q2：KV Cache、Prefix Cache 和 Semantic Cache 名字里都有 Cache，核心差异在哪？**
KV Cache 和 Prefix Cache 都在模型推理引擎的显存层缓存注意力中间张量（不改变数学语义，前者作用于单次生成内部，后者跨请求复用相同开头）；Semantic Cache 在应用层按语义相似度直接复用历史文本答案，省钱最多，但存在权限串话与过期事实风险。

**Q3：RAG 和微调（SFT / LoRA）都能让模型更懂业务，怎么一眼区分该用谁？**
记一条简单法则：**改知识用 RAG，改习惯用微调**。制度文档、库存价格、工单记录随时在变且需要出处溯源，必须走 RAG；而输出风格统一、特定领域代码范式、超低延迟小模型蒸馏属于稳定行为习惯，适合微调。

**Q4：Context Window 和 Memory 都能让模型「记得之前的事」，为什么工程上必须拆开？**
Context Window 是单次推理的瞬时输入缓冲区，成本与延迟随长度上升，且存在 Context Rot 噪声退化；Memory 是落在外部数据库里的跨会话持久化状态，支持权限控制、有效期清理与按需检索注入。两者是「内存桌面」与「档案柜」的关系。

**Q5：Workflow、Agent 和 Harness 三者之间是什么包含或配合关系？**
Workflow 是代码固定编排流程，Agent 是允许模型按观察结果动态选择下一步工具的有界循环；而 Harness 是包裹在模型与循环之外的完整确定性运行时软件（含上下文裁剪、沙箱、权限审批、断点恢复与自动校验）。没有 Harness 的 Agent 很难稳定上线。

**Q6：2025 至 2026 年面试里，哪几个新术语最容易暴露知识是否过时？**
重点关注五个词：**RLVR**（可验证奖励强化学习，理解 DeepSeek-R1/o 系列的核心）、**Context Engineering / Context Rot**（从静态写提示升级为动态上下文治理）、**MCP / A2A**（工具集成与跨智能体协作标准）、**Harness**（决定 Agent 可控性的运行时底座）以及 **Lethal Trifecta**（Agent 最高危安全组合模型）。
