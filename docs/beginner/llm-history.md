---
title: "大模型发展简史（从 Word2Vec 到推理模型与 Agent 工程）"
stageId: l1-starter
trackRole: deep-dive
order: 105
difficulty: 入门
readingTime: 15 分钟
updated: "2026-12"
prerequisites:
  - text: L1-01 第一性原理与能力边界
    link: /learn/l1-starter/01-mental-model
  - text: 大模型零基础入门
    link: /beginner/getting-started
outcomes:
  - 用「规模、对齐、推理、工程化」四条主线复述 2013–2026 大模型技术演进
  - 理解每个关键里程碑具体解决了前一代的哪项架构或产品瓶颈
  - 从技术史提炼出指导 2026 年应用选型与职业投入的 4 条不变规律
---

# 大模型发展简史

> 理解「技术从哪来」，才能看懂「今天为什么长这样」。本文按时间线与四条演化主线串起从 Word2Vec 到 2026 年 Agent Harness 的关键转折，每个节点只回答一个核心问题：**它解决了前一代的什么工程瓶颈**。模型架构谱系对比见 [经典模型盘点](/models/classic-models) 与 [2025-2026 前沿模型盘点](/models/frontier-models-2025)。

## 一、问题定义与 2025-2026 现状校准

背诵一堆发布日期和模型名字在工程与面试中价值极低。真正有价值的历史视角是看清**瓶颈如何迁移**：

- **2013–2017**：瓶颈在「语义表示」与「序列并行训练」 -> Word2Vec 与 Transformer 破局。
- **2018–2022**：瓶颈在「通用泛化」与「指令可用性」 -> GPT-3 Scaling Laws 与 RLHF 破局。
- **2023–2024**：瓶颈在「推理成本」「开源可得性」与「上下文长度」 -> LLaMA / Qwen / MoE / GQA / MLA / PagedAttention 破局。
- **2024 末–2025**：瓶颈在「预训练语料增速见顶后的深度推理」 -> o1 与 DeepSeek-R1（RLVR / GRPO + Test-Time Compute）破局。
- **2025–2026**：瓶颈从「裸模型智商」迁移到「**上下文工程、Harness 编排、协议互操作与评测安全**」 -> MCP、A2A、Coding Agent 与持续进化双循环成为工程主战场。

## 二、2013–2026 关键里程碑全景表

| 时间 | 里程碑 / 代表工作 | 解决的前代痛点 | 对 2026 应用开发的直接遗产 |
| :--- | :--- | :--- | :--- |
| 2013 | **Word2Vec** | 离散 one-hot 无法度量语义距离 | 现代 RAG 向量检索的直系起点 |
| 2014–2016 | **Seq2Seq + Attention** | 固定长度隐向量难以压缩长句 | 跨位置加权对齐思想 |
| 2017 | **Transformer** | RNN 串行难并行、长程梯度衰减 | 几乎全部主流基座与编码器底座 |
| 2018 | **GPT-1 / BERT** | 监督任务每题从零训练、缺标注 | 确立「预训练 + 微调」范式；Encoder 至今统治检索重排 |
| 2020 | **GPT-3 + Scaling Laws** | 每换任务都要单独微调部署 | 涌现 In-Context Learning，Prompt 取代大量专用小模型 |
| 2022 | **Chinchilla Scaling** | 过度堆参数、训练数据严重不足 | 确立算力最优配比与后续推理最优「过训练」 |
| 2022.11 | **InstructGPT / ChatGPT** | 基座只会续写、不听指令且有毒性 | RLHF 对齐让大模型进入大众可用阶段 |
| 2023 | **LLaMA / vLLM / LoRA 普及** | 闭源垄断、微调与推理显存昂贵 | 开源权重生态、QLoRA 低门槛微调、PagedAttention 成为 Serving 标配 |
| 2024 | **GPT-4o / MoE / 128K+ 长窗** | 纯文本交互割裂、稠密模型推理贵 | 原生多模态实时交互、DeepSeekMoE / Mixtral 稀疏激活普及 |
| 2024.09 | **OpenAI o1** | 单次前向快答在复杂数理/代码见顶 | 开辟 Test-Time Scaling（慢思考）第二增长轴 |
| 2024.12–2025 | **DeepSeek-V3 / R1** | 推理模型闭源黑盒、训练与 KV 成本高 | MLA 低秩 KV、无辅助损失 MoE 均衡、开源 GRPO/RLVR 配方 |
| 2025–2026 | **MCP / A2A / Harness 工程** | 工具胶水代码碎片化、长任务 Agent 脆弱 | 标准化工具与跨 Agent 协议、Context Engineering、Coding Agent 规模落地 |

## 三、六个关键转折点深度拆解

### 1. Word2Vec（2013）：语义进入可计算的几何空间

在 one-hot 时代，「猫」与「狗」的正交距离和「猫」与「冰箱」完全相同。Word2Vec 通过预测上下文词学出稠密低维向量，证明语义关系可以用向量夹角与加减近似表达。今天 RAG 中的 [Embedding 与向量数据库](/rag/embedding-vectordb) 本质上仍是把文本段落映射到同一语义空间。

### 2. Transformer（2017）：扫清规模化的并行障碍

RNN/LSTM 必须等 $t-1$ 步算完才能算 $t$ 步，GPU 并行度严重受限，且长距离信息需经过几十上百次矩阵连乘。Transformer 用 Self-Attention 让任意两个位置以 $O(1)$ 路径长度直接交互，训练阶段全序列并行矩阵乘——代价是注意力矩阵呈 $O(n^2)$ 复杂度。详见 [Transformer 架构详解](/basics/transformer)。

### 3. GPT-3 与缩放定律（2020）：规模收益被定量化

Scaling Laws 表明预训练交叉熵损失随参数量 $N$、数据量 $D$、算力 $C$ 呈平滑幂律下降，大幅降低了超大投入的盲目性。当参数推至 175B，模型展现出上下文学习能力：无需更新权重，仅靠 Prompt 中的任务说明和少量示例就能完成多种任务。详见 [缩放定律](/pretraining/scaling-law)。

### 4. InstructGPT / ChatGPT（2022）：对齐比盲目堆参数更便宜

GPT-3 能力强但默认执行「网页续写」，而非回答问题。InstructGPT 证明通过 SFT + 奖励模型 + PPO（RLHF），1.3B 对齐模型的人类偏好胜率即可超过 175B 未对齐基座。ChatGPT 则用对话产品形态引爆了全球应用生态。详见 [RLHF / DPO 对齐](/finetuning/rlhf)。

### 5. o1 与 DeepSeek-R1（2024–2025）：从「快答」到「慢想」

当高质量公开互联网文本逐渐逼近存量上限，研究重心拓展到**推理时算力扩展（Test-Time Compute Scaling）**。DeepSeek-R1 开源并系统披露了基于可验证奖励的强化学习（RLVR + GRPO）路径：只要答案可被程序/测试客观判分（数学、代码、逻辑），纯 RL 就能激发出自检、回溯与分步验证行为。

### 6. 协议化与 Harness 工程（2025–2026）：模型不再是唯一瓶颈

随着 Claude Code、Codex 等编码 Agent 与企业 Copilot 进入真实生产，业界形成新共识：**裸模型负责单步决策，决定系统上线成败的是包裹在模型之外的 Harness**——包括上下文窗口管理、MCP 纵向工具协议（已移交 Linux Foundation 旗下 Agentic AI Foundation 并向无状态演进）、A2A 横向协作协议、Tool Gateway 权限沙箱、检查点恢复与评测发布门禁。

## 四、用量化算例理解「算力范式迁移」

下面通过一段简短的 Python 脚本，直观对比「预训练算力公式 $C \approx 6ND$」与「长思维链推理时算力放大」的量级差异：

```python
def pretrain_flops(params_b: float, tokens_t: float) -> float:
    """Approximation C ~= 6 * N * D (FLOPs)."""
    n = params_b * 1e9
    d = tokens_t * 1e12
    return 6.0 * n * d

def inference_flops_per_req(active_params_b: float, input_tok: int, output_tok: int) -> float:
    """Rough dense/active FLOPs ~= 2 * N_active * (input + output)."""
    return 2.0 * (active_params_b * 1e9) * (input_tok + output_tok)

if __name__ == "__main__":
    # 对比 Chinchilla 风格 70B (1.4T tok) 与推理最优过训练 8B (15T tok)
    c_70b = pretrain_flops(70, 1.4)
    c_8b_over = pretrain_flops(8, 15.0)
    print(f"70B x 1.4T FLOPs : {c_70b:.2e}")
    print(f" 8B x 15T  FLOPs : {c_8b_over:.2e}  (比值 {c_8b_over / c_70b:.2f}x)")

    # 对比快答 (500 out) vs 慢思考 (8000 out) 对单请求推理算力的放大
    fast = inference_flops_per_req(37, 2000, 500)
    slow = inference_flops_per_req(37, 2000, 8000)
    print(f"MoE 37B active 快答 FLOPs: {fast:.2e}")
    print(f"MoE 37B active 慢想 FLOPs: {slow:.2e}  (放大 {slow / fast:.1f}x)")
```

这组算例解释了两个 2025–2026 的核心趋势：
1. **小模型大量「过训练」**：多花训练算力把 8B/14B/32B 喂饱到 10T–36T Token，换取线上亿级调用的极低推理成本。
2. **MoE + 动态路由成为刚需**：慢思考把输出 Token 拉长数倍到十倍，只有激活参数更小的 MoE 与按难度分级的模型路由，才能扛住成本与延迟。

## 五、四条记忆主线与常见认知误区

面试被问「谈谈大模型发展历程」，按以下四条主线组织远胜背年份：

1. **规模主线（怎么变大且省）**：Word2Vec -> Transformer（并行化）-> Scaling Laws -> MoE 稀疏激活 + 过训练小模型。
2. **对齐主线（怎么变得听话）**：基座续写 -> SFT -> RLHF/PPO -> DPO 家族 -> Constitutional AI / 护栏系统。
3. **推理主线（怎么变聪明）**：CoT 提示 -> Self-Consistency -> o1 / R1（RLVR 慢思考）-> Agentic RL。
4. **系统主线（怎么可靠上线）**：单次 Prompt -> RAG -> Workflow -> MCP / A2A + Harness 工程 + 评测门禁。

| 历史认知误区 | 真实情况 | 工程启发 |
| :--- | :--- | :--- |
| BERT 已经被彻底淘汰 | Encoder 模型仍是 Embedding、Reranker 与分类护栏主力 | 按任务选架构，别用 70B Decoder 做简单向量编码 |
| 模型越新，Prompt/评测就越不重要 | 模型越自主，工具副作用与复合误差风险越高 | 能力越强，越需要 Harness、评测与权限边界 |
| 开源永远落后闭源很多年 | LLaMA / Qwen / DeepSeek 已将差距压缩到月份级 | 架构设计保留 OpenAI 兼容网关，随时可切换 |
| 预训练规模已失去意义 | 预训练决定知识广度与 RL 的探索上限 | 预训练、Mid-training 与 RLVR 是互补而非互斥 |

::: details 进阶深挖：中国大模型生态的平行演进（2023–2026）
- **2023「百模大战」**：多家大厂与创业公司快速补齐从 0 到 1 的预训练与中文词表工程能力。
- **2024 格局收敛与开源崛起**：Qwen 系列凭借全尺寸高质量权重成为全球开源事实基线之一；DeepSeek 率先在 V2 中将 MLA 与 DeepSeekMoE 推向开源生产；长上下文产品（如 Kimi）带动中文长文档场景普及。
- **2025–2026 技术输出与工程深水区**：DeepSeek-V3/R1、Qwen3、GLM、Kimi、Seed/Doubao 等在 MoE、RLVR、多模态、端侧小模型与 Go/Java 工程生态（如 Eino、Spring AI 中文实践）全面发力。详见 [中文大模型生态全景](/models/chinese-llm-landscape)。
:::

## 六、延伸阅读与关联实验

- **主线入口**：[L1-01 第一性原理与能力边界](/learn/l1-starter/01-mental-model) | [四阶段学习总纲](/learn/)
- **模型与原理**：[经典模型盘点](/models/classic-models) | [2025-2026 前沿模型盘点](/models/frontier-models-2025) | [LLaMA 与 Qwen 架构演进](/models/llama-qwen) | [DeepSeek 专题](/models/deepseek)
- **前沿专题**：[推理模型与慢思考](/advanced/reasoning-models) | [Agentic RL](/advanced/agentic-rl) | [扩散语言模型](/advanced/diffusion-llm)

## 七、高频面试追问

**Q1：为什么说 2017 年的 Transformer 是大模型时代的真正分水岭？**
核心不是单次精度高了几个点，而是**解除了 RNN 的时间步串行依赖**。训练可大规模并行后，才能充分利用 GPU 集群吃下万亿级 Token，Scaling Laws 的幂律红利才得以兑现。

**Q2：2018 年 BERT 明显比 GPT-1 更火，为什么最后是 Decoder-only 的 GPT 路线统一了通用任务？**
BERT 擅长固定任务的判别理解，但每个下游任务需要单独微调与维护一个模型副本；GPT 的自回归生成接口天然统一了问答、摘要、翻译、代码等所有任务，且在足够大参数规模下涌现出上下文学习能力，用「单一通用底座 + 提示/工具」胜过了「一任务一模型」。

**Q3：ChatGPT 在算法上几乎没有全新论文级发明，为什么它能引爆行业？**
Transformer、GPT-3.5 与 RLHF 在此前均已发表，它的突破在于**工程整合、对齐质量与产品交互形态**：把强大的基座能力封装成零门槛多轮对话助手，大幅降低了普通人的使用摩擦。工程规律是：技术拐点往往由「可用性跨越阈值」触发。

**Q4：DeepSeek-R1 对行业最大的技术意义是什么？**
一方面以开放权重和技术报告验证了「高性价比 RLVR（GRPO + 可验证奖励）」能激发慢思考、反思与回溯，打破推理模型的闭源黑盒；另一方面展示了将强推理模型轨迹蒸馏到 7B/14B/32B 稠密小模型的高效路径，极大降低了企业私有化推理门槛。

**Q5：为什么 2025–2026 年大家从谈「Prompt 工程」转向谈「Context Engineering」与「Harness 工程」？**
当应用从单轮问答演进为几十轮工具调用的长任务 Agent，静态 System Prompt 只占上下文极小比例；决定成败的变成每一步如何筛选、压缩、隔离上下文（对抗 Context Rot），以及外部运行时如何提供确定性校验、沙箱权限、断点续跑与评测门禁。

**Q6：面向未来 1–2 年，作为应用开发工程师应该押注哪些「不会随单个模型过时」的能力？**
优先投入四类底层常青能力：问题拆解与最小复杂度选型、高质量数据与检索/记忆治理、评测驱动开发（EDD）与错误分析、以及安全权限/可观测/成本治理控制面。模型越强，这些工程基础设施的放大效应越明显。
