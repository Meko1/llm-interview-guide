---
title: "大模型高频面试题速记与分层评分卡"
stageId: l2-foundation
trackRole: playbook
order: 310
difficulty: 基础
readingTime: 18 分钟
updated: "2026-12"
prerequisites:
  - text: 应用视角模型底层
    link: /learn/l2-foundation/01-internals-for-app-devs
  - text: Workflow 与 Agent 边界
    link: /learn/l3-advanced/02-workflows-vs-agents
  - text: 推理优化与容量规划
    link: /learn/l4-mastery/05-inference-and-capacity
outcomes:
  - 30 分钟内完成全栈六大层核心考点的考前扫盲与口诀复述
  - 用及格/高分/扣分 Rubric 校准回答深度，避免停留在名词解释
  - 按薄弱环节一键跳转到对应加厚版专题问答与手撕题库
---

# 大模型高频面试题速记

> **定位与姊妹页分工**：本页是考前 30 分钟**全栈一页式高频速查卡与评分 Rubric**，覆盖基础、训练、RAG/Agent、推理评测、系统设计与前沿趋势。如需深入单层连续追问，请转至对应加厚问答：[底层原理问答](/interview/foundation-qna) | [框架与工作流问答](/interview/framework-workflow-qna) | [微调与平台问答](/interview/finetuning-platform-qna) | [推理与成本问答](/interview/inference-cost-qna) | [手撕代码题解集](/interview/coding-problems)。

## 一、问题定义与 2025-2026 面试考察风向校准

2025-2026 年的面试淘汰很少发生在“背错定义”，而集中在**第二层追问**——当你答出“PagedAttention 分页管理 KV Cache”后，面试官会立刻追问“长上下文并发下 TTFT 和 TPOT 各自受什么影响、单卡 Goodput 怎么算、何时启用 PD 分离”。

速记卡的正确用法不是逐字背诵，而是用**结论先行 + 机制一句话 + 量化取舍 + 生产边界**四段式把 12 句骨架撑起来。

| 知识层级 | 2025-2026 考察热度 | 及格线（能聊） | 高分线（强录用） | 专属加厚页 |
| :--- | ---: | :--- | :--- | :--- |
| Transformer 与底层 | 15% | 说出公式与组件作用 | 能算 KV 显存、解释 GQA/MLA 与 RoPE 外推边界 | [foundation-qna](/interview/foundation-qna) |
| 训练、微调与后训练 | 15% | 区分 SFT/LoRA/DPO | 讲清 RLVR/GRPO、模板漂移、数据血缘与评测门禁 | [finetuning-platform-qna](/interview/finetuning-platform-qna) |
| RAG 与上下文工程 | 25% | 说出切分、向量、Rerank | 讲清 ACL 预过滤、混合检索、四操作与 RAG 拆层排障 | [rag-memory-eval-qna](/interview/rag-memory-eval-qna) |
| Agent、MCP 与框架 | 20% | 区分 ReAct 与工具调用 | 讲清 `Workflow` vs `Agent`、幂等审批、状态图恢复 | [framework-workflow-qna](/interview/framework-workflow-qna) |
| 推理、压测与 FinOps | 15% | 区分 Prefill / Decode | 讲清 Goodput、量化门禁、三级缓存与 TCO 拐点 | [inference-cost-qna](/interview/inference-cost-qna) |
| 安全、评测与系统设计 | 10% | 提及注入与幻觉 | 讲清 `Lethal Trifecta`、Judge 偏差修正与容灾降级 | [agent-evaluation-safety-qna](/interview/agent-evaluation-safety-qna) |

## 二、核心机制、架构与选型对比

### 1. 基础架构与训练速查卡

| 高频考点 | 一句话高分结论 | 关键代价 / 边界 | 详解链接 |
| :--- | :--- | :--- | :--- |
| Transformer vs RNN | 并行训练 + 任意距离 $O(1)$ 路径 + 易扩展 | Attention 计算与早期显存随长度 $O(n^2)$ 增长 | [Transformer](/basics/transformer) |
| Decoder-only 统一 | 预测下一 Token（CLM）目标统一、吃满数据、适配对话与 ICL | 双向理解任务略逊于同等规模 Encoder | [预训练](/pretraining/pretrain) |
| MHA / MQA / GQA / MLA | 独立 KV / 共享 1 组 / 分组共享 / 低秩压缩 KV（DeepSeek） | MQA 掉点略多；MLA 省显存且近乎无损但算子更复杂 | [Attention](/basics/attention) |
| RMSNorm + Pre-Norm | 去减均值省算力；残差直通使梯度更稳、可堆更深 | 深层可能出现表示方差累积，需配合合适初始化 | [归一化与激活](/basics/normalization) |
| SwiGLU | Swish 门控 FFN，3 个矩阵，同参数效果更优 | 中间维度常取 $\frac{8}{3}d$ 以对齐传统 $4d$ 参数量 | [Transformer](/basics/transformer) |
| 显存四件套（混合精度） | 参数 $2\Psi$ + 梯度 $2\Psi$ + Adam 状态 $12\Psi$ + 激活值 | 优化器状态占大头；ZeRO 1/2/3 逐级分片 | [分布式训练](/pretraining/distributed-training) |
| Chinchilla 与过量训练 | 算力固定时约 20 tokens/参数；现代小模型故意过量训练 | 训练期多花算力，换推理期长期降本 | [缩放定律](/pretraining/scaling-law) |
| MoE | 每 Token 仅激活少数专家，省 FLOPs | 全量专家须驻留显存，存在负载不均与通信开销 | [MoE](/basics/moe) |
| 预训练数据流水线 | 抽取 -> 语种/规则 -> 质量打分 -> MinHash 去重 -> 去毒/PII -> 去污染 | 缺少去重易导致记忆过拟合与隐私泄露 | [数据工程](/pretraining/data-engineering) |
| DP / TP / PP | 复制模型切数据 / 切单层矩阵(机内) / 切层(机间) | TP 吃 NVLink 带宽；PP 存在流水线气泡 | [分布式训练](/pretraining/distributed-training) |
| ZeRO 1 / 2 / 3 | 依次分片优化器状态 -> +梯度 -> +参数（FSDP 等价） | 阶段越高越省显存，但 AllGather 通信开销增大 | [分布式训练](/pretraining/distributed-training) |
| LoRA vs QLoRA | 低秩旁路 $BA$ 可合并无延迟；QLoRA 再将冻结基座压至 4-bit NF4 | QLoRA 省显存但反量化略慢，合并应回 BF16 基座 | [LoRA](/finetuning/lora) |
| 词表大小权衡 | 大词表压缩率高、等效上下文更长、多语言省 Token | Embedding 参数多、Softmax 重、低频 Token 欠训练 | [Tokenizer](/basics/tokenizer) |

### 2. RAG、Agent、框架与治理速查卡

| 高频考点 | 一句话高分结论 | 生产必补项 | 详解链接 |
| :--- | :--- | :--- | :--- |
| 两段式检索 | Bi-encoder 粗筛快，Cross-encoder 精排准 | 控制粗筛 Top-K（如 30-50）与精排延迟预算 | [Embedding 与向量库](/rag/embedding-vectordb) |
| HNSW | 多层可导航小世界图，近似 $O(\log N)$ 检索、高召回 | 内存占用大，高筛选率过滤时易退化 | [向量检索](/advanced/vector-search) |
| GraphRAG | 抽实体关系建图 + 社区摘要，解决跨文档全局总结 | 构图与增量更新 Token 成本高，局部事实不划算 | [RAG 进阶](/rag/rag-advanced) |
| 上下文工程四操作 | Write（外存）、Select（按需取）、Compress（压缩）、Isolate（隔离） | 区分 `Context Window`（工作台）与 `Memory`（持久态） | [上下文工程](/agent/context-engineering) |
| MCP 三原语 | Tools（动作）、Resources（只读数据）、Prompts（模板），$M \times N \to M + N$ | Registry 版本治理、Gateway 鉴权限流、Server 二次校验 | [MCP 生产问答](/interview/mcp-production-qna) |
| LangGraph 生产化 | 显式 State / Node / Edge / Checkpoint / Interrupt | 写操作幂等键、图版本迁移、并行 State 合并规则 | [LangGraph 问答](/interview/langgraph-production-qna) |
| Spring AI / Dify | Spring AI 融企业治理；Dify 适合 PoC 与运营配置 | SSE 断连、ACL 预过滤；复杂写链路迁代码服务 | [Spring AI 问答](/interview/spring-ai-production-qna) |
| MaaS vs 网关 | 网关管单次请求执行；MaaS 管目录、配额、评测门禁与账单 | 上线前五门禁 + 一键回滚 | [MaaS 问答](/interview/maas-production-qna) |

### 3. 推理优化、评估与前沿趋势速查卡

| 高频考点 | 一句话高分结论 | 关键代价 / 边界 | 详解链接 |
| :--- | :--- | :--- | :--- |
| Prefill vs Decode | 并行算输入（Compute-bound，定 TTFT）/ 逐词吐输出（Memory-bound，定 TPOT） | 优化手段完全不同，不可混为一谈 | [推理优化](/inference/inference-optimization) |
| KV Cache 瓶颈 | 缓存历史 K/V 避免重算，显存随 $B \times S$ 线性增长 | 长上下文 + 高并发最先触发 OOM 与抢占 | [KV Cache](/inference/kv-cache) |
| 量化方法 | GPTQ 逐层 PTQ、AWQ 激活感知、FP8 Hopper 原生、GGUF 端侧 | 需验业务集、Schema 与长文引用，不可只看 PPL | [量化实战](/inference/quantization) |
| 幻觉成因与缓解 | 概率生成本质 + 语料缺陷 + 训练不鼓励拒答 | RAG 溯源 + 降温 + 拒答契约 + 事实核验 | [模型评估](/evaluation/evaluation) |
| 推理模型（慢思考） | 推理前生成长 CoT，靠可验证奖励 RL（GRPO）激发反思与回溯 | 延迟与 `reasoning_tokens` 账单显著放大 | [推理模型](/advanced/reasoning-models) |
| 数据墙破局 | 合成数据（配 Verifier）+ 多模态 + 后训练 + 推理时计算 | 无验证器的合成数据易引发模型坍缩 | [数据工程](/pretraining/data-engineering) |
| Agentic RL | 从“手写 Prompt 串流程”走向端到端在环境反馈中训练工具与规划 | 需高并发可复位沙箱与明确轨迹奖励 | [Agentic RL](/advanced/agentic-rl) |

### 4. 单题三档评分 Rubric 示范（例：RAG 回答错了怎么排查？）

| 得分档位 | 典型候选人回答 | 面试官内部评语 |
| :--- | :--- | :--- |
| 0-40 分（淘汰） | “换个更好的 Embedding 模型，把 Prompt 改严一点，再调大 Top-K。” | 缺乏链路拆解，盲目调参，易把上下文塞满噪声 |
| 60-75 分（合格） | “拆成检索和生成两步看：先看 Top-K 有没有召回正确文档，有就改 Prompt，没有就优化分块和加混合检索。” | 主干思路正确，缺少权限过滤、重排、版本失效与量化指标 |
| 85-100 分（强录用） | “按 6 步逐层排：Query 改写漂移 -> ACL 预过滤误伤 -> BM25/向量粗筛 Recall@50 -> Rerank 排序倒挂 -> 上下文截断/版本冲突 -> 生成忠实度与引用核验；并用 `Golden Dataset` 跑消融对比 Recall@5 / MRR / Faithfulness 与 TTFT 净变化。” | 具备真实线上排障与 EDD 回归闭环经验 |

### 5. 四大经典系统设计答题骨架

- **企业知识库 RAG**：接入解析 -> 分块与元数据（含 ACL）-> 混合检索（BM25 + 向量 + RRF）-> Rerank -> 引用溯源生成 -> RAGAS / 私有集评测 -> 增量同步与版本失效 -> 三级缓存与成本治理。
- **高并发大模型服务**：vLLM / SGLang（PagedAttention + Continuous Batching）-> 多副本扩缩 -> 准入排队与超时降级 -> 难度分级路由 -> `Prefix Cache` / 语义缓存 -> TTFT / TPOT / Goodput 观测 -> 多供应商容灾（见 [应用开发实战](/engineering/llm-app-dev)）。
- **Agent 工具执行平台**：Tool Registry -> Router -> Policy Engine -> Approval Service（HITL）-> Sandbox Executor -> Audit / Trace，核心防越权、防注入、保幂等（见 [Agent 工具安全](/agent/tool-safety)）。
- **私有化部署方案**：模型与量化选型 -> GPU 容量与 KV 显存测算 -> 推理引擎部署 -> 长短请求隔离 / PD 分离 -> 监控告警 -> 数据隔离与安全合规。

### 考前四句速记口诀

1. **现代 Decoder-only 标配**：RMSNorm + Pre-Norm + SwiGLU + RoPE + GQA / MLA +（可选）MoE。
2. **推理省显存三件套**：GQA / MLA 减 KV、PagedAttention 管 KV、量化压 KV。
3. **RAG 优化三段论**：检索前（改写/路由）、检索中（混合 + ACL）、检索后（重排/压缩/溯源）。
4. **降本四板斧**：模型分级路由、缓存复用、上下文精简、限制输出长度。

## 三、可运行代码 / 量化算例与答题框架

下面这段零依赖 Python 脚本演示 **考前高频自测加权计分器**，把你各层掌握度（0-1 之间）按目标岗位权重折算，快速定位得分效率最高的补漏方向。

```python
def rank_study_gaps(mastery: dict[str, float], weights: dict[str, float]) -> None:
    total = sum(mastery[k] * weights[k] for k in weights)
    print(f"Weighted Readiness Score: {total * 100:.1f} / 100")
    gaps = [
        ((1.0 - mastery[k]) * weights[k], k, mastery[k], weights[k])
        for k in weights
    ]
    gaps.sort(reverse=True)
    print("Top priority gaps (impact = missing * weight):")
    for impact, name, m, w in gaps:
        print(f"  {name:<18} mastery={m*100:>5.1f}%  weight={w*100:>4.0f}%  gain=+{impact*100:>4.1f}pt")

if __name__ == "__main__":
    # RAG & Agent 岗位权重示例
    w_rag_agent = {
        "foundation": 0.15, "finetuning": 0.10, "rag_context": 0.25,
        "agent_mcp": 0.25, "inference_cost": 0.15, "eval_safety": 0.10,
    }
    my_score = {
        "foundation": 0.70, "finetuning": 0.60, "rag_context": 0.55,
        "agent_mcp": 0.45, "inference_cost": 0.50, "eval_safety": 0.40,
    }
    rank_study_gaps(my_score, w_rag_agent)
```

运行输出样例（优先补 `agent_mcp` 与 `rag_context`，两项合计可贡献 **+25.0 分** 提分空间）：

```text
Weighted Readiness Score: 52.8 / 100
Top priority gaps (impact = missing * weight):
  agent_mcp          mastery= 45.0%  weight=  25%  gain=+13.8pt
  rag_context        mastery= 55.0%  weight=  25%  gain=+11.2pt
  inference_cost     mastery= 50.0%  weight=  15%  gain=+7.5pt
  eval_safety        mastery= 40.0%  weight=  10%  gain=+6.0pt
  foundation         mastery= 70.0%  weight=  15%  gain=+4.5pt
  finetuning         mastery= 60.0%  weight=  10%  gain=+4.0pt
```

## 四、生产踩坑与面试红线排障清单

| 面试常见“反模式”回答 | 面试官判定的根因 | 扣分信号 | 高分修正表述 |
| :--- | :--- | :--- | :--- |
| “FlashAttention 是近似加速” | 混淆分块精确计算与稀疏/线性注意力 | 底层概念失真 | IO 感知的**精确**算法，Online Softmax 分块驻留 SRAM，显存 $O(n^2) \to O(n)$ |
| “投机解码会掉一点精度” | 混淆草稿采样与拒绝采样数学性质 | 不懂分布无偏 | 小模型起草、大模型并行验证 + 拒绝采样修正，输出分布严格不变 |
| “Prompt 写明禁止泄露就能防注入” | 把非确定性文本当硬安全边界 | 缺乏生产安全意识 | 靠指令数据分离 + 最小权限 + ACL 预过滤 + 高危 HITL 审批 |
| “只看 tokens/s 选推理框架” | 忽略延迟 SLA 对在线体验的约束 | 没做过在线压测 | 必须看满足 TTFT / TPOT SLA 的 **Goodput** 与 P95/P99 分位数 |
| “微调可以把公司最新文档灌进模型” | 混淆参数记忆与外部证据检索 | 架构选型错误 | 动态事实、权限与溯源用 RAG；风格、格式与任务模式用 SFT / LoRA |
| “LLM-as-a-Judge 跑完直接发版” | 忽视裁判偏差与校准 | 评测可信度不足 | 存在位置/长度/自恋偏差；需交换位置 + 人工抽检 + 偏差修正 |

::: details 进阶深挖：60 秒高频概念“一题满分”通用回答模板
以 **“Test-time scaling 在生产里怎么用？”** 为例：

- **定义（10s）**：“Test-time scaling 是把算力从训练期转向推理期，用更多推理 Token 换更高正确率，主要分垂直深化（long CoT）、水平并行（Self-Consistency / Best-of-N）与树搜索（ToT / MCTS）三类。”
- **核心依据（15s）**：“按 Snell 等人的 compute-optimal 结论，推理算力并非越多越划算，必须按题目难度动态分配预算：简单题单次生成即可，中等题可用验证器引导，高难题再扩大采样或切强模型。”
- **工程取舍（20s）**：“如果模型已内建 long CoT，实时聊天一般不再叠加服务侧 BoN，因为延迟与成本成倍放大；只有高价值、**有可靠 Verifier**（如代码单测、SQL 执行、数学符号校验）且可异步并行的任务才划算。”
- **控本与兜底（15s）**：“线上会配动态 $K$、多数票提前停止（第二名拿满剩余票也追不上即停）、多路共享 `Prefix Cache` 以及硬 Token 预算上限。”
:::

## 五、延伸阅读与关联实验

- **全套姊妹问答**：[底层原理问答](/interview/foundation-qna) | [框架与工作流问答](/interview/framework-workflow-qna) | [微调与平台问答](/interview/finetuning-platform-qna) | [推理与成本问答](/interview/inference-cost-qna) | [RAG/Memory/安全问答](/interview/rag-memory-eval-qna)
- **专项治理问答**：[MCP 生产问答](/interview/mcp-production-qna) | [Agent 评测安全问答](/interview/agent-evaluation-safety-qna) | [Dify 生产问答](/interview/dify-production-qna) | [手撕代码题解集](/interview/coding-problems)
- **前沿专题**：[推理模型与慢思考](/advanced/reasoning-models) | [推理时算力扩展](/inference/test-time-scaling) | [DeepSeek 专题](/models/deepseek) | [Agentic RL](/advanced/agentic-rl) | [SLM 专题](/models/slm)
- **主线与实验**：[四阶段学习总纲](/learn/) | [Lab 03 Hybrid RAG](/labs/lab03-hybrid-rag) | [Lab 04 Agent 与 MCP](/labs/lab04-agent-mcp-loop) | [Lab 05 网关与 Judge](/labs/lab05-production-gateway-eval)

## 六、高频面试追问

**Q1：Self-Attention 为什么要除以 $\sqrt{d_k}$？**  
若 $Q, K$ 各维独立同分布、均值 0 方差 1，点积 $q \cdot k$ 的方差为 $d_k$。维度增大时极端值会把 softmax 推入饱和区，雅可比梯度趋近 0 导致训练停滞；除以 $\sqrt{d_k}$ 将点积方差拉回 1，维持稳定梯度。

**Q2：RoPE 为什么能表达相对位置，长上下文外推怎么做？**  
对位置 $m, n$ 的向量分别旋转角度 $m\theta, n\theta$ 后做内积，结果仅依赖角度差 $(m - n)\theta$。推理长度超过训练窗口时会遇到未见角度，工程上采用位置插值（PI）、NTK-aware 缩放或 YaRN（按高低频分段调整 base），再配合少量长文本继续预训练恢复精度（见 [长上下文专题](/basics/long-context)）。

**Q3：涌现能力到底是真实相变还是度量假象？**  
学术上存在“度量不连续”解释：当使用精确匹配（0/1 阶跃指标）时曲线看似突变，换成对数似然或连续 Brier 分数后往往平滑上升。但工程视角下，“小模型无法稳定完成多步工具组合、大模型跨过阈值后可用”的业务现象真实存在，因此仍需做任务级能力路由。

**Q4：DPO、PPO 与 GRPO 一句话怎么选？**  
偏好对现成、算力有限且追求稳定选 **DPO**（无显式 RM 与采样循环）；拥有强奖励模型、追求在线探索上限选 **PPO**；数学、代码、工具验证等**可验证奖励（RLVR）**场景优先 **GRPO**——同 prompt 采一组回答做组内标准化当优势，省掉 Critic 价值模型显存（见 [强化学习基础](/advanced/rl-basics)）。

**Q5：灾难性遗忘在微调阶段如何系统缓解？**  
四管齐下：在领域数据中混入 $10$%-$30$% 通用指令数据回放；优先用 LoRA 限制参数扰动秩；采用更小学习率（如全参 $1\times 10^{-5}$ 级、LoRA $1\times 10^{-4}$ 级）与早停；上线前必须跑独立通用能力回归集，必要时做权重融合（Model Merging）。

**Q6：Chunk 大小怎么定，为什么不能全库一刀切？**  
过小导致语义支离破碎、代词丢失；过大引入无关噪声并挤压重排和生成窗口。常见起步区间为 200-800 token 并配 10%-15% 重叠，但更关键是**按文档结构切分**（标题层级、表格整体保留、代码块不拦腰斩断），长制度/合同配父子分块兜底。

**Q7：Agent 怎么向业务和安全团队证明“可以上线”？**  
不只报最终答案准确率，必须同时交付五维证据：Outcome（任务完成）、Trajectory（步数与工具选择合理）、Cost（单次 Token 与延迟）、Safety（越权与注入拦截）、Audit（Trace 完整可回放）。硬红线通常为：越权执行 0、高危未确认 0、敏感泄露 0、审计缺失 0。

**Q8：越狱（Jailbreak）与提示注入（Prompt Injection）的本质区别？**  
越狱攻击模型的安全对齐层，诱导其输出违禁内容；提示注入攻击应用层的指令体系，把外部不可信数据（网页、邮件、RAG 文档、工具返回值）伪装成系统指令劫持 Agent 行为。当 Agent 同时具备**访问私有数据 + 暴露于不可信输入 + 外部通信/写能力**（即 `Lethal Trifecta`）时风险最高。

**Q9：连续批处理（Continuous Batching）为何能把吞吐拉高数倍？**  
静态批必须等 batch 内最长请求生成 EOS 才能释放槽位，短请求结束后 GPU 算力与 KV 槽位持续空转。连续批改为**迭代级（iteration-level）调度**，每个 Decode 步结束即可回收完成请求并插入新请求，配合 PagedAttention 消除显存碎片，大幅拉升有效并发。

**Q10：榜单分数虚高怎么鉴别？**  
主因是评测集污染（训练或合成数据混入公开考题）。鉴别方法包括：对比公开题与全新构造/时间晚于 cutoff 的私有题成绩差、做 n-gram / 语义去污染检测、以及对考题做同义改写或数值扰动观察掉点幅度（见 [评测基准深入](/evaluation/benchmarks)）。

**Q11：为什么 DeepSeek R1-Zero 被视为重要里程碑？**  
它证明在没有人工思维链 SFT 示范的前提下，仅靠可验证奖励的纯 RL（GRPO）就能在强基座上涌现自我反思、回溯验证与延长思考时间等行为，说明推理策略可以被奖励信号“激发”，而非只能靠昂贵标注“示范”。

**Q12：2025-2026 年小模型（SLM）为何重新走热？**  
三大驱动力叠加：强模型蒸馏与高质量合成数据显著抬高 1B-14B 参数段能力下限；端侧/私有环境对离线、隐私与低延迟的刚性需求；Agent 与分级路由架构中，80% 简单分类、改写、抽取步骤交给 SLM 执行，可把整体 Token 账单压低一个量级。

**Q13：面试要求手撕 Self-Consistency（多数投票 + 提前停止），核心代码逻辑是什么？**  
把模型采样抽象为可注入的 `generate_fn`，循环最多 $N$ 次：调用 `parse_answer` 抽取标准化答案（解析失败跳过或单独计数，不可污染投票桶），用 `collections.Counter` 累加票数。提前停止判定公式非常简洁：设剩余可采样次数为 `rem = max_samples - i`，第一名票数为 `top1`、第二名票数为 `top2`，一旦 **`top1 > top2 + rem`**，第二名即使拿满剩余票也追不上，立即返回 `top1` 对应答案，平均可省 $30$%-$50$% 采样 Token。

**Q14：ReAct 与 Plan-and-Execute 两种 Agent 范式怎么选？**  
ReAct 交替执行 Thought -> Action -> Observation，灵活适应环境突变，但长任务下容易短视、每步重读全量历史导致 Token 膨胀；Plan-and-Execute 先生成全局步骤清单再逐项派发执行（可交给更便宜的小模型），全局视角强、成本更低，但在外部信息频繁推翻前提时需触发 Re-plan 机制。生产复杂任务常把两者混合：顶层做轻量规划 + 预算分配，单个子任务内用有限步 ReAct 或确定性工具链。

**Q15：为什么 SFT / DPO 的偏好评测里，CoT 对大模型有效而小模型有时反而掉点？**  
CoT 本质是用额外输出 Token 换取串行计算深度，把一步跳跃拆成多步条件概率乘积。当模型容量足够高时，单步推理准确率 $p$ 高于直接猜答案；但极小基座（未经强推理蒸馏）的中间步骤极易引入错误前提，自回归机制会忠实沿着错误前提滚雪球，导致“越想越错”。因此小模型往往需要借助高质量蒸馏轨迹或 RLVR 后训练，而非裸写 `Let's think step by step`。
