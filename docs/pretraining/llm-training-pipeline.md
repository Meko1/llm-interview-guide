---
title: "大模型训练全流程（从 0 到 1）"
stageId: l4-mastery
trackRole: deep-dive
order: 123
difficulty: 进阶
readingTime: 18 分钟
updated: "2026-12"
prerequisites:
  - text: 大模型全生命周期数据流
    link: /basics/llm-lifecycle-dataflow
  - text: 预训练目标、调度与监控指标
    link: /pretraining/pretrain
  - text: L4 微调与领域适配
    link: /learn/l4-mastery/04-finetuning-and-adaptation
outcomes:
  - 建立 2026 端到端 9 阶段训练与交付地图，明确每阶段的输入产物、目标与边界
  - 掌握各阶段的算力占比、数据量级、成本估算账本与可验证准出门禁（Eval Gate）
  - 准确界定不同工程角色的主战场，避免把知识注入、格式学习与推理强化混为一谈
---

# 大模型训练全流程（从 0 到 1）

> 「从零训练并上线一个大模型要经历哪些环节」考察的是端到端系统边界与资源分配能力。本文给出 2026 年标准的 9 阶段全链路地图、算力/数据/成本估算账本与阶段评估门禁（Eval Gate）；单环节底层原理按超链接分流至本站对应深挖页。

## 一、问题定义与 2025-2026 现状校准

一条可交付的生产级大模型生命周期包含 9 个串联环节，其中 **评估（EDD / Eval Gate）** 并非单点步骤，而是贯穿所有阶段切换的阻断式门禁：

```text
① 数据工程 ──▶ ② Base 预训练 ──▶ ③ 中期训练 / 退火 ──▶ ④ SFT 指令微调
                                                              │
⑨ 运营与数据飞轮 ◀── ⑧ 推理部署 ◀── ⑦ 压缩与量化 ◀── ⑥ RLVR / GRPO ◀── ⑤ DPO / RLHF
        │                                                                      ▲
        └──────────── 线上 Badcase 脱敏、重标与去污染回灌 ──────────────────────┘
```

一句话概括分工：**数据决定上限，Base 预训练学世界知识，中期训练扩长文与退火提纯，SFT 学指令遵循与 Output Contract，DPO/RLHF 对齐偏好与安全，RLVR/GRPO 拉高可验证推理上限，量化部署压低单 token 成本，运营闭环驱动数据飞轮。**

对比 2023 年经典的「预训练 -> SFT -> RLHF」三段式，2025-2026 年全流程出现三项实质变化：

1. **中期训练（Mid-training / Annealing）独立成阶段**：借助 WSD 学习率调度（见 [预训练目标、调度与监控指标](/pretraining/pretrain)），团队在预训练稳态末期专门切出 5%-15% 的 token 预算，集中喂入高质量数学/代码/合成推理语料并做分阶段长上下文扩展（4K -> 32K -> 128K）。
2. **后训练裂变为「偏好对齐」与「可验证奖励强化（RLVR）」**：通用对话与安全仍以 DPO / 在线 RLHF 为主；数学、代码、Tool Calling 与 Agentic 多步任务则由 **RLVR / GRPO**（使用编译器、单测、符号验证器提供确定性 0/1 奖励）主导，后训练算力占比因海量 rollout 生成从不足 1% 上升至 **5%-15%**。
3. **合成数据与去污染成为硬门槛**：高质量公开网页触及数据墙，强模型蒸馏、拒绝采样（Rejection Sampling）与执行反馈合成数据贯穿中期训练与 SFT；与此同时，每阶段上线前必须对 Golden Dataset 与公开基准执行 N-gram / 语义去污染校验。

## 二、核心机制、架构与选型对比

### 2.1 九阶段全生命周期账本（以 70B 稠密模型从零训练估算）

下表按 **70B 稠密模型、15T 预训练 tokens、H100 有效 MFU 约 42%、云租均价 USD 2.00 / GPU-hour** 给出参考量级（属工程估算口径，实际价格随集群规模、FP8 加速与采购模式浮动）。

| 阶段 | 核心产物 | 典型数据形态与规模 | 估算算力占比 | 估算 GPU-Hour | 估算成本（USD） | 准出门禁（Eval Gate） |
| --- | --- | --- | ---: | ---: | ---: | --- |
| **1. 数据工程** | 分片去重 Token 流 | 原始 100+ TB -> 15T tokens | 约 1.5%（CPU/小卡） | 120,000（折算） | 240K | 重复率、PII 漏出率、基准污染率 < 0.1% |
| **2. Base 预训练** | 基座模型（续写能力） | 通用网页/代码/书籍/论文 13.5T | 约 78.0% | 3,850,000 | 7.70M | 留出集 PPL 达标、MMLU/GSM8K/HumanEval 基线 |
| **3. 中期训练/退火** | 长文与推理强化 Base | 高质代码/数学/长文 1.5T | 约 11.0% | 540,000 | 1.08M | RULER / NIAH 长文召回 >= 95%、代码数学增益 |
| **4. SFT 微调** | Instruct 初始模型 | 高质量指令对 50K - 2M 条 | 约 0.5% | 25,000 | 50K | 格式/JSON 合规率 >= 98%、知识无明显退化 |
| **5. DPO / RLHF** | 偏好与安全对齐模型 | 偏好对 100K - 1M 对 | 约 1.5% | 75,000 | 150K | 人类/Judge 胜率提升、安全拒答误杀率达标 |
| **6. RLVR / GRPO** | 推理强化模型 | 可验证题库 50K - 500K + Rollout | 约 6.5% | 320,000 | 640K | 数学/代码 Pass@1 净增、平均思考长度受控 |
| **7. 压缩与量化** | FP8 / W4A16 部署权重 | 校准集 512 - 4096 条 | 约 0.2% | 10,000 | 20K | 量化后核心基准掉点 <= 1.0%、PPL 增量可控 |
| **8. 推理部署** | 高吞吐在线服务 | 真实流量回放压测集 | 约 0.3%（压测） | 15,000 | 30K | TTFT / TPOT / Goodput 满足 SLA 预算 |
| **9. 运营与飞轮** | 持续迭代版本流 | 脱敏线上日志与 Badcase | 持续 OpEx | 按月计费 | 按流量计 | 线上幻觉率、客诉率、灰度回滚演练通过 |

*对比参考（公开实测口径）：DeepSeek-V3（671B 总参 / 37B 激活 MoE，14.8T tokens，FP8 训练）技术报告公布的完整训练开销为约 **2.788M H800 GPU-hours**（预训练 2.664M + 长文扩展 0.119M + 后训练 0.005M），按 USD 2.00 / GPU-hour 折算约 **USD 5.58M**（不含前期架构消融与数据研发成本）。稀疏激活与 FP8 可把同能力级模型的训练成本压缩至稠密模型的约三分之一至二分之一。*

### 2.2 知识、格式、偏好与推理的边界分工

面试中常见误区是“什么问题都想靠 SFT 解决”。四类能力的正确归属如下：

| 目标能力 | 首选归属阶段 | 典型反模式 | 正确替代方案 |
| --- | --- | --- | --- |
| 静态世界知识与语言规律 | Base 预训练 / 继续预训练 | 用 1 万条 SFT 强灌十万条新事实 | 领域 CPT 或检索增强（RAG） |
| 实时 / 私有 / 需权限隔离事实 | 推理期 RAG 与工具调用 | 频繁重训模型同步每日业务变更 | [RAG vs 长上下文 vs 微调](/rag/rag-vs-long-context) |
| 对话风格、JSON / Output Contract | SFT（全量或 LoRA） | 仅靠超长 Prompt 硬凑稳定格式 | SFT + 结构化约束解码 |
| 有用性、安全边界、减少废话 | DPO / RLHF（PPO） | 仅做 SFT 试图压制有害回答 | 偏好对齐 + 独立安全护栏 |
| 多步数学、代码、工具规划 | RLVR / GRPO + Test-Time Scaling | 仅模仿静态长 CoT 模板 | 带执行验证器的在线强化学习 |

### 2.3 不同工程角色的参与深度

多数业务团队不会从零预训练，而是基于开源基座（Qwen / Llama / DeepSeek 系列）切入第 4-9 环：

| 岗位方向 | 核心主战场 | 日常高频交付物 | 面试核心区分度 |
| --- | --- | --- | --- |
| 预训练算法 / 数据 | ① ② ③ | 数据配比实验、WSD 退火策略、Scaling Law 拟合 | 去重去污染收益、loss spike 归因 |
| 训练 Infra | ② ③ ⑥ | 5D 并行编排、FP8 内核、万卡容错、RL Rollout 引擎 | MFU 拆解、NCCL 通信重叠 |
| 后训练 / 对齐 | ④ ⑤ ⑥ | 合成数据管道、DPO/GRPO 配方、Reward Verifier | 防止 Reward Hacking 与灾难性遗忘 |
| 推理与量化工程 | ⑦ ⑧ | FP8/INT4 量化验证、vLLM/SGLang 调优、PD 分离 | SLA 内最大 Goodput 与单 token 成本 |
| LLM 应用 / Agent | ⑧ ⑨ + 上层编排 | RAG 管线、Tool Gateway、Harness、EDD 评测闭环 | 业务指标提升与可靠性治理 |

## 三、可运行代码 / 配置样例与量化算例

以下 Python 脚本根据模型激活参数、训练 token 数、硬件峰值算力与 MFU 自动生成全流程算力与成本账本，并对阶段切换执行 **Eval Gate 阻断检查**。

```python
from dataclasses import dataclass


@dataclass
class StageGate:
    name: str
    gpu_hours: float
    metrics: dict[str, float]
    thresholds: dict[str, tuple[str, float]]  # ("ge" | "le", target)

    def evaluate(self) -> tuple[bool, list[str]]:
        failures = []
        for k, (op, target) in self.thresholds.items():
            val = self.metrics.get(k)
            if val is None:
                failures.append(f"missing:{k}")
                continue
            if op == "ge" and val < target:
                failures.append(f"{k}={val:.3f} < {target:.3f}")
            elif op == "le" and val > target:
                failures.append(f"{k}={val:.3f} > {target:.3f}")
        return len(failures) == 0, failures


def estimate_pretrain_gpu_hours(
    active_params_b: float,
    tokens_t: float,
    peak_tflops: float = 989.0,  # H100 SXM BF16 dense peak
    mfu: float = 0.42,
) -> float:
    """基于 C ≈ 6 * N_active * D 估算预训练 GPU-hours."""
    total_flops = 6.0 * (active_params_b * 1e9) * (tokens_t * 1e12)
    effective_flops_per_sec = peak_tflops * 1e12 * mfu
    return total_flops / effective_flops_per_sec / 3600.0


def estimate_rlvr_gpu_hours(
    active_params_b: float,
    num_prompts: int,
    group_size: int = 8,
    avg_resp_tokens: int = 2048,
    rollout_tok_per_s_gpu: float = 900.0,
    peak_tflops: float = 989.0,
    train_mfu: float = 0.35,
) -> dict[str, float]:
    """拆分 GRPO/RLVR 的 Rollout 生成耗时与策略更新耗时."""
    total_gen_tokens = num_prompts * group_size * avg_resp_tokens
    rollout_h = total_gen_tokens / rollout_tok_per_s_gpu / 3600.0
    # 策略更新含 ref + actor 前向与 actor 反向, 近似按 8 * N_active * D 估算
    train_flops = 8.0 * (active_params_b * 1e9) * total_gen_tokens
    train_h = train_flops / (peak_tflops * 1e12 * train_mfu) / 3600.0
    return {"rollout_h": rollout_h, "train_h": train_h, "total_h": rollout_h + train_h}


if __name__ == "__main__":
    usd_per_gpu_h = 2.00
    base_h = estimate_pretrain_gpu_hours(active_params_b=70, tokens_t=13.5, mfu=0.42)
    mid_h = estimate_pretrain_gpu_hours(active_params_b=70, tokens_t=1.5, mfu=0.38)
    rlvr = estimate_rlvr_gpu_hours(active_params_b=70, num_prompts=200_000, group_size=8)

    print(f"Base 预训练: {base_h:,.0f} GPU-h | USD {base_h * usd_per_gpu_h / 1e6:.2f}M")
    print(f"中期退火:    {mid_h:,.0f} GPU-h | USD {mid_h * usd_per_gpu_h / 1e6:.2f}M")
    print(
        f"RLVR 阶段:   {rlvr['total_h']:,.0f} GPU-h "
        f"(Rollout {rlvr['rollout_h']:,.0f} + Train {rlvr['train_h']:,.0f})"
    )

    gates = [
        StageGate(
            name="data_curation",
            gpu_hours=120_000,
            metrics={"benchmark_overlap_pct": 0.04, "pii_leak_pct": 0.01},
            thresholds={"benchmark_overlap_pct": ("le", 0.10), "pii_leak_pct": ("le", 0.05)},
        ),
        StageGate(
            name="mid_training",
            gpu_hours=mid_h,
            metrics={"ruler_128k_acc": 0.942, "math_500_acc": 0.61},
            thresholds={"ruler_128k_acc": ("ge", 0.95), "math_500_acc": ("ge", 0.58)},
        ),
        StageGate(
            name="quantization_w4a16",
            gpu_hours=10_000,
            metrics={"mmlu_drop_pct": 0.7, "json_schema_pass": 0.985},
            thresholds={"mmlu_drop_pct": ("le", 1.0), "json_schema_pass": ("ge", 0.98)},
        ),
    ]
    for g in gates:
        ok, reasons = g.evaluate()
        status = "PASS" if ok else f"BLOCK ({', '.join(reasons)})"
        print(f"[Gate] {g.name:20s} -> {status}")
```

运行结果可直接揭示一个关键事实：在 RLVR 阶段（20 万题 x 8 采样 x 2048 tokens = 约 3.28B rollout tokens），**推理生成耗时往往占 RL 总算力的 60%-80%**。这也是 2026 年 RL 训练框架（如 veRL / OpenRLHF）普遍把 vLLM/SGLang 推理引擎与 FSDP/Megatron 训练引擎异步耦合的原因。

## 四、生产踩坑与线上排障清单

| 线上现象（Symptom） | 常见根因（Root Cause） | 关键观测指标（Telemetry） | 最小修复方案（Minimal Fix） |
| --- | --- | --- | --- |
| 离线 MMLU/HumanEval 高分，但上线真实用户任务表现大幅落后 | 预训练或合成 SFT 数据混入公开测试集（数据污染） | N-gram 精确重叠率、MinHash 相似度、私有 Golden Dataset 得分差 | 数据入口增加 13-gram 与语义去污染扫描；改用定期轮换的私有评测集 |
| SFT 后模型格式极规整，但通用知识问答与多轮推理退化 | SFT 学习率过高、epoch 过多或数据分布过窄引发灾难性遗忘 | 通用能力回归集掉点、输出词分布熵骤降 | 降低 LR（常见 `1e-5` 量级）、控制在 1-3 epochs、混入 10%-20% 通用高质量回放数据 |
| 中期训练扩长文到 128K 后，短文本（4K 内）困惑度劣化 | RoPE `theta` 基频一次性拉得过大，且长文语料占比 100% 挤占短文分布 | 分长度桶（4K/16K/64K/128K）PPL 与 RULER 召回率 | 分阶段渐进扩展（8K -> 32K -> 128K），保持 40%-50% 短序列高质量语料混合 |
| RLVR/GRPO 训到中后期准确率停滞，但输出长度暴涨 3 倍 | 奖励设计未惩罚冗余思考，或验证器存在可利用漏洞（Reward Hacking） | `mean_response_len`、截断率、验证器误判抽检率 | 加入长度预算惩罚/余弦长度奖励、增加防作弊单测并抽样人工审计 |
| W4A16 量化后普通聊天无感，但数学推理与代码 Pass@1 暴跌 5%+ | 长 CoT 误差逐 token 累积；校准集只含短对话未覆盖代码/数学分布 | 推理链长度分层 Pass@1、KL 散度 `KL(FP16 \|\| Quant)` | 用覆盖代码/数学/长 CoT 的混合校准集重做 AWQ/GPTQ，敏感层回退 FP8/BF16 |
| 本地评测正常，上线推理服务后频繁复读或无法停机 | 训练与推理的 `chat_template`、special token 或 `eos_token_id` 不一致 | `stop_reason=length` 占比飙升、首 token 分布异常 | 将 tokenizer 与 `chat_template` 哈希绑定进模型发布清单，CI 校验 token ID 一致性 |
| 数据飞轮迭代 3 个版本后，模型输出趋于同质化且幻觉抬头 | 未经筛选直接将模型自产日志回灌训练（Model Collapse 效应） | 词汇多样性 Distinct-N、人工盲评胜率、事实核查通过率 | 回灌数据必须经执行验证器/强模型过滤/人工抽检，并保留一定比例真实人类语料 |

::: details 进阶深挖：阶段交付产物（Artifact）与可追溯发布契约
工业级训练流水线应将每一阶段的产出封装为**不可变 Artifact Bundle**，避免“训完不知道用了哪份数据、哪个 tokenizer”的线上事故：
- **数据清单（Data Manifest）**：记录语料快照版本号、来源配比权重、去重阈值、去污染基准版本哈希及分词器 SHA-256。
- **训练配方（Training Spec）**：固定并行拓扑、精度策略（BF16/FP8）、LR 曲线类型（WSD 切分点）、随机种子与全局 batch size。
- **门禁报告（Eval Card）**：同时存档公开基准、内部私有 Golden Dataset、安全红队通过率、量化前后 KL 散度与延迟压测报告。
- **回滚基线**：推理服务灰度发布时，至少保留上一个通过全量门禁的权重与 `chat_template` 快照，支持分钟级切回。
:::

## 五、延伸阅读与关联实验

- **数据与预训练底座**：[数据工程与合成数据](/pretraining/data-engineering) | [预训练目标、调度与监控指标](/pretraining/pretrain) | [缩放定律与可预测扩展](/pretraining/scaling-law)
- **分布式与集群工程**：[分布式训练与 5D 并行编排](/pretraining/distributed-training) | [AI 训练集群与网络通信](/pretraining/ai-infra-networking) | [MoE 训练与专家并行](/pretraining/moe-training)
- **微调与对齐**：[微调范式（SFT / PEFT）](/finetuning/finetuning) | [LoRA / QLoRA 详解](/finetuning/lora) | [RLHF / DPO 对齐](/finetuning/rlhf) | [偏好优化方法全景](/finetuning/preference-optimization) | [推理模型与慢思考](/advanced/reasoning-models)
- **评估与门禁**：[模型评估与幻觉](/evaluation/evaluation) | [评测基准深入](/evaluation/benchmarks) | [Agent 评估与可靠性工程](/agent/agent-evaluation) | [RAG 评估](/rag/rag-evaluation)
- **量化与推理部署**：[量化实战深入](/inference/quantization) | [知识蒸馏与模型压缩](/inference/model-compression) | [推理优化与部署](/inference/inference-optimization) | [推理框架对比](/inference/serving-frameworks) | [国产算力与国产化适配](/inference/domestic-ai-stack)
- **线上运营与安全**：[LLMOps 生产运营](/engineering/llmops) | [大模型安全与对齐](/advanced/safety) | [AI 安全合规与治理](/advanced/governance)
- **关联实验与手册**：[Lab 02 结构化评估](/labs/lab02-structured-eval) | [模型量化生产验证手册](/interview/model-quantization-production-validation-playbook) | [合成数据质量治理手册](/interview/synthetic-data-quality-governance-playbook)

## 六、高频面试追问

**Q1：如何用 60 秒清晰讲完 2026 年从零训练一个大模型的完整流程？**
按「上游数据 -> 预训练双阶段 -> 后训练三阶段 -> 交付运营」四段收束：先做数据清洗/去重/去污染；再做 Base 预训练（学知识）与中期训练退火（扩长文+代码数学提纯）；后训练依次做 SFT（学指令格式）、DPO/RLHF（对齐偏好与安全）、RLVR/GRPO（用可验证奖励拉高推理上限）；最后经量化压缩、推理引擎部署（vLLM/SGLang）与线上数据飞轮持续迭代，并用评估门禁贯穿每一环切换。

**Q2：中期训练（Mid-training）为什么在 2025-2026 年变得必不可少？它和 Base 预训练、SFT 有何区别？**
Base 预训练追求大规模通用语料覆盖，受成本限制通常在较短序列（如 4K/8K）和高学习率稳态下运行。若直接跳到 SFT，长上下文外推不稳且推理能力挖掘不足。中期训练仍使用**自监督 CLM 损失**（区别于 SFT 的监督指令掩码），但在学习率退火期集中喂入高质量数学/代码/合成推理数据并渐进拉长 RoPE 上下文窗口，用约 10% 的算力换取显著的下游跃升。

**Q3：世界知识、私有实时知识、输出格式、推理能力分别该在哪一步解决？**
世界知识靠预训练（或领域继续预训练）；私有与实时知识靠 RAG 与工具调用，避免频繁重训；输出格式与 Output Contract 靠 SFT + 约束解码；复杂多步推理靠中期高质量数据打底 + RLVR/GRPO 强化 + 推理期 Test-Time Scaling。把 SFT 当作“知识库”灌入大量新事实是最常见的工程误区，反而容易诱发幻觉。

**Q4：RLHF（PPO）、DPO 和 GRPO/RLVR 三者是什么关系，怎么选型？**
三者同属后训练优化：PPO 需同时维护 Actor / Critic / Reward / Ref 四个模型，显存重、调参复杂但适合在线探索；DPO 直接在静态偏好对上优化闭式目标，省去奖励模型，稳定省算力，是通用聊天与风格对齐主流；GRPO 取消 Critic、用组内采样相对奖励估优势，结合代码单测/数学判题等**可验证奖励（RLVR）**，大幅降低 Reward Hacking 风险，是推理模型标配。

**Q5：为什么 RLVR 阶段明明样本只有几十万条，算力消耗却远大于 SFT？**
因为 RLVR 是**在线采样（on-policy）**过程：每道题要并行生成 `G` 条（常见 8-64 条）长达数千甚至上万 token 的思维链 rollout，经过沙箱/验证器打分后再更新策略。实际处理的 token 总量是题库大小的数百倍，且自回归解码受显存带宽瓶颈限制，rollout 生成往往吃掉 60%-80% 的 RL 阶段 GPU-hours。

**Q6：企业落地时，什么时候该直接调 API / 做 RAG，什么时候才值得微调甚至继续预训练？**
优先遵循“Prompt Contract + RAG -> 评测暴露瓶颈 -> PEFT/SFT -> 领域 CPT”的递增路径。只有当任务在强 Prompt 与高质量检索下仍无法满足**格式稳定性、垂直领域术语/私有代码理解、低延迟小模型蒸馏降本、或严格私有化合规**四者之一时，才启动 SFT/LoRA；仅当垂直语料拥有数十亿以上独特高质量 token 且通用基座明显欠缺该领域表达时，才考虑继续预训练。

**Q7：评估为什么要做成“阻断式门禁”？如何防止离线刷榜与线上体验割裂？**
训练流水线每一步都存在静默退化风险（如 SFT 忘掉知识、扩长文伤短文、量化伤长 CoT、RLVR 引发长度膨胀）。把评估做成阶段准出门禁，能在低成本阶段及时阻断缺陷流入下游。防止刷榜的核心是三点：严格执行去污染校验、维护独立且定期轮换的业务 **Golden Dataset**、在量化与发布前增加真实流量回放与灰度 A/B 监测。
