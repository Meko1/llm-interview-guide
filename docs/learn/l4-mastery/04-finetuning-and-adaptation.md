---
title: 微调与后训练决策：SFT、LoRA、DPO 与 RLVR
stage: L4 精通
difficulty: 精通
readingTime: 40 分钟
prerequisites:
  - text: L3-01 进阶 RAG 与 RAGAS 评估
    link: /learn/l3-advanced/01-advanced-rag
  - text: L4-01 Harness 与 Agent 持续进化
    link: /learn/l4-mastery/01-harness-and-evolution
  - text: L4-02 生产评测与 Judge 校准
    link: /learn/l4-mastery/02-production-evals-judge
lab:
  text: Lab 05 模型网关与 Judge 校准
  link: /labs/lab05-production-gateway-eval
outcomes:
  - 能够基于 Golden Dataset 基线与 TCO 算账判断何时选择 Prompt、RAG、微调或模型蒸馏
  - 能够准确区分 CPT、SFT、LoRA/QLoRA/DoRA/aLoRA、PPO/DPO 家族与 GRPO/DAPO/RLVR 的适用场景
  - 能够解释 GRPO/RLVR 训练中的训练-推理 logp 失配修正与 DeepSeek-R1 四阶段配方
  - 能够设计防污染、防模型坍塌、防灾难性遗忘的数据治理流程与多租户 LoRA 热加载发布方案
---

# 04 微调与后训练决策：SFT、LoRA、DPO 与 RLVR

> 生产级微调的第一条铁律：**在建立稳定的 Golden Dataset 评测基线并验证产品市场契合度（PMF）之前，不要碰一块 GPU**。绝大多数团队过早启动微调，最终只是花了几周算力与人力，训练出一个在基座模型下次小版本升级后立刻过时的脆弱权重。

在 [01 Harness 与持续进化](/learn/l4-mastery/01-harness-and-evolution) 中，修改 **Model Weights** 位于更新载体阶梯的最顶层——它的上限与推理性价比高，但爆炸半径、数据门槛与长期维护税也最高。本章系统回答四个 L4 核心问题：**何时该微调、经济账怎么算、选哪条后训练路线、以及如何治理数据与线上 Adapter 发布**。

## 1. 战略对比：Prompt vs RAG vs 微调 vs 模型蒸馏

选型前先判断当前短板属于**缺外部动态事实**、**缺确定性约束**，还是**缺稳定内化行为与单位成本效率**：

| 维度 | Prompt / Context Engineering | RAG（外部检索增强） | 任务微调（SFT / LoRA / RL） | 模型蒸馏（Teacher -> Student） |
| --- | --- | --- | --- | --- |
| **核心解决的问题** | 任务定义、角色边界、少量示例 | 动态事实、私有知识、可追溯引用 | 稳定风格/格式、专有语法、领域推理 | 把前沿大模型能力压缩到小模型降本提速 |
| **知识更新速度** | 秒级（改配置） | 秒级至分钟级（更新索引） | 天级至周级（重训 + 评测 + 灰度） | 天级至周级 |
| **事实可审计性** | 中（依赖上下文） | **高（强制 Chunk 级引用）** | 低（知识隐式编码在权重中） | 低（通常需与 RAG 组合使用） |
| **首期数据门槛** | 5–30 条示例 | 结构化/非结构化文档库 | SFT 需数百至数万条；RLVR 需可验证题库 | 数千至数万条高质量教师轨迹 |
| **推理延迟与成本** | 高（长 Few-Shot 拖慢 TTFT） | 中（增加检索耗时与证据 Token） | **低（显著缩短 Prompt 长度）** | **极低（推理成本常降 5x–15x）** |
| **基座升级迁移成本** | 低（回归评测后微调文案） | 极低（与模型解耦） | **高（换基座必须重训 LoRA/权重）** | 中高（需复用教师数据重训学生） |

## 2. 微调真正胜出的五大场景与启动门禁

### 2.1 五大高 ROI 场景

1. **格式与风格压缩（Prompt Compression）**：线上为了维持严格企业话术、复杂 JSON 嵌套或审校风格，被迫在每次请求塞入 4,000–8,000 Token 的 Few-Shot 示例。微调后将指令压至 400 Token，同时降低 TTFT 与输入账单。
2. **教师-学生蒸馏降本（Distillation）**：用前沿大模型（Teacher）离线生成高质量推理与工具调用轨迹，经确定性验证器与拒绝采样筛选后微调 7B/14B/32B 开源模型（Student）。在分类、抽取、路由、常规客服等窄域任务上，常能以 **1/10 推理成本**与 **1/3 延迟**追平 Teacher。
3. **专有语法与高频工具调用**：企业内部 DSL、复杂方言 SQL、冷门编程语言、高严格度的多步 Function Calling 参数分布，基座预训练语料覆盖极少。
4. **隐私与端侧 / 本地化小模型（On-Prem SLM）**：金融、政务、医疗或弱网终端禁止数据出网，且单机显存有限，必须把专有能力压缩进 3B–14B 本地权重。
5. **可验证领域的深度推理（RLVR）**：代码修复、数学证明、形式化校验、复杂 SQL 优化、金融口径核对等**拥有客观自动判分器**的任务，直接用强化学习优化终态正确率，往往能突破纯 SFT 模仿学习的上限。

> **典型误区（不应微调）**：试图用 SFT 让模型"记住"每天变动的价目表、员工手册、实时库存或最新法规。易变事实塞进权重会导致**幻觉难追溯、更新滞后且无法按租户做 ACL 权限隔离**。

### 2.2 "碰 GPU 前"的 5 条准入门禁与 TCO 算账

启动微调立项前，必须全部满足：
1. 已有 **>= 200 条**覆盖正常/边界/拒答/对抗的 **Golden Dataset** 与独立 Holdout 集。
2. 已用前沿商业模型 + RAG + Harness 跑通基线，确认失败原因不是"检索漏召回"或"缺工具校验"。
3. 已确认业务需求未来 3–6 个月足够稳定（若 Prompt 定义每周大改，微调只会沦为沉没成本）。
4. 已储备至少 **500–2,000 条**经清洗核验的高信噪比轨迹（或可运行的自动化验证环境）。
5. **TCO（总拥有成本）算得平**——必须把 GPU 独占闲置、MLOps 人力与每半年基座重训税算进去。

**简易回本算例（日均 20 万次结构化抽取，单次 3,000 输入 / 300 输出 Token）**：

| 方案 | 月输入/输出规模 | 月推理直接费用 (USD) | 训练+运维摊销 (USD/月) | 月总成本 (USD) | 适用判断 |
| --- | --- | ---: | ---: | ---: | --- |
| 前沿商业 API（无蒸馏） | 18B in / 1.8B out | ~50,400 | ~500 | **50,900** | 验证期快，放量后过贵 |
| 前沿 API + 80% 前缀缓存 | 同上 | ~23,000 | ~800 | **23,800** | 中等流量最优过渡方案 |
| 蒸馏 14B LoRA（自建 4x 80G） | Prompt 压至 1K in | ~8,800（卡租） | ~4,500（人力+重训） | **13,300** | 稳态高流量月省 >10,000 USD |

> 若日均只有 3,000 次请求，前沿 API 月费不足 800 USD，自建微调与运维摊销反而贵 **6 倍以上**。

## 3. 后训练技术全景图

现代大模型的后训练（Post-Training）是一条递进流水线，不同阶段重塑的是截然不同的能力侧面：

```text
[Base Model]
     |
     v  (1) CPT: 注入冷门领域语料分布 (Next-Token Prediction)
[Domain Base]
     |
     v  (2) SFT: 指令遵循、格式、工具调用与冷启动推理 (Full / LoRA / QLoRA / DoRA / aLoRA)
[SFT Model]
     |
     +---> (3a) Preference Alignment: 人类/AI 偏好对齐 (PPO / DPO / IPO / KTO / ORPO / SimPO)
     |
     +---> (3b) Verifiable-Reward RL: 客观验证器驱动推理 (GRPO / DAPO / RLVR)
```

### 3.1 持续预训练（CPT, Continued Pre-Training）

使用海量无标注领域纯文本（如生物医学文献、企业全量代码库、小语种语料）继续做自回归 Next-Token 预测。通常需要十亿级（B）以上 Token、混合 **15%–30% 通用高质量语料**做 Replay 防止通用推理退化，并精细调度 Cosine 学习率与数据配比。**95% 以上的应用团队不需要从 CPT 起步**。

### 3.2 监督微调（SFT）与参数高效微调家族

| 方法 | 核心机制 | 训练显存开销 | 推理特性 | 典型选型 |
| --- | --- | ---: | --- | --- |
| **Full SFT** | 更新全部权重参数 | 最高（~16–18 B/param 含 AdamW） | 无适配器开销；遗忘风险较高 | 数据量大（数万+）、追求极致上限 |
| **LoRA** | 冻结主权重 $W$，学习低秩旁路 $\Delta W = \frac{\alpha}{r} B A$ | 低 | 可无损合并进 $W$，或**多租户动态挂接** | **90% 企业任务默认起点** |
| **QLoRA** | 主权重 4-bit NF4 + 双重量化 + 分页优化器，仅训 BF16 LoRA | 极低 | 单卡 24–48 GiB 可训 14B–70B；吞吐略慢 | 预算受限、快速 PoC 验证 |
| **DoRA** | 将权重分解为幅值与方向，仅对方向矩阵施加 LoRA | 略高于 LoRA | 表达力更接近 Full SFT，低秩下收益明显 | LoRA 欠拟合但不想上 Full SFT |
| **`aLoRA`（Activated LoRA）** | 仅在特定调用 Token 之后激活低秩旁路，**前缀保持纯基座计算** | 低 | **复用基座 KV Cache**，无需重算长对话 Prefill | 同一对话内高频切换安全护栏/摘要/审核专家 |

```text
标准 LoRA 切换专家: [Base+LoRA_A 算完整 16K 前缀] -> 切 LoRA_B 必须 [重算完整 16K 前缀]
aLoRA 激活模式:     [纯 Base 算 16K 前缀 (共享 KV Cache)] --(<invoke_guard>)--> [仅新 Token 激活 LoRA_B]
```

**SFT 训练的四个高频实操细节**：
1. **Assistant-Only Loss Masking**：必须把 `system`、`user` 与 `tool` 观察返回的 Token 标签设为 `-100`，**只对模型应当生成的 `assistant` 回复与工具调用 Token 计算交叉熵损失**，避免模型浪费容量去拟合用户输入和噪声日志。
2. **目标模块选择（`target_modules`）**：相比仅挂 `q_proj / v_proj`，在全部线性层（`q, k, v, o, gate, up, down`）挂载 LoRA 通常能以极小额外显存换取明显更高的复杂任务上限。
3. **秩 `r` 与学习率起点**：常规格式/风格微调从 `r = 16, alpha = 32, lr = 1e-4 ~ 2e-4` 起步；复杂推理或大样本任务可增至 `r = 32 ~ 64`；Full SFT 学习率需低一个数量级（`5e-6 ~ 2e-5`）。
4. **Epoch 控制**：高质量指令 SFT 通常 **1–3 Epoch** 即达最优；看到验证集 Loss 回升（哪怕训练集 Loss 仍在降）立刻 Early Stop，防止死记硬背与遗忘。

生产级 LoRA SFT 典型配置基线（以 14B/32B 开源基座为例）：

```yaml
# lora-sft-recipe.yaml
model:
  base_digest: "qwen-32b-instruct@sha256:9f3a81..."
  attn_impl: "flash_attention_2"
  dtype: "bfloat16"
lora:
  r: 32
  lora_alpha: 64
  lora_dropout: 0.05
  target_modules: ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]
training:
  assistant_only_loss: true          # 严禁在 user 与 tool 观察日志上算交叉熵损失
  packing: true                      # 序列打包提升短样本吞吐（需启用 block-diagonal attention mask）
  learning_rate: 1.5e-4
  lr_scheduler: "cosine"
  warmup_ratio: 0.05
  epochs: 2
  global_batch_tokens: 131072
  max_grad_norm: 1.0
  eval_every_steps: 50               # 同步监控验证 Loss + 通用能力 Retention 子集
```

> **序列打包（Packing）易踩坑**：把多条短对话拼进一条长序列时，必须启用**文档级块对角注意力掩码（Block-Diagonal Mask）**并重置位置编码（Position IDs），防止对话 B 跨边界偷看到对话 A 的内容造成上下文污染。

### 3.3 偏好对齐（Preference Alignment）

SFT 只能教模型"模仿好答案"，无法直接拉低"看似流畅但略差/越界答案"的概率。偏好优化利用成对 `(prompt, y_w, y_l)` 或单边赞踩反馈做排序对齐：

| 算法 | 独立 RM | 参考模型 $\pi_{\text{ref}}$ | 数据形态 | 核心特点与工程权衡 |
| --- | :---: | :---: | --- | --- |
| **RLHF / PPO** | 需要 | 需要（+ Critic） | Prompt + 奖励分 | 在线 On-Policy 探索上限高，但 4 模型占显存大、超参极其敏感 |
| **DPO** | 不需要 | 需要 | 成对 `(y_w, y_l)` | 闭式隐式奖励，工程最稳定；但纯 Off-Policy，易出现 `y_w` 与 `y_l` 概率**双降** |
| **IPO** | 不需要 | 需要 | 成对 `(y_w, y_l)` | 用平方正则替换对数损失，缓解确定性偏好标签下的过拟合 |
| **KTO** | 不需要 | 需要 | **单边**好/坏标签 | 无需配对，直接消费线上大量不平衡的点赞/点踩或人工改写日志 |
| **ORPO** | 不需要 | **不需要** | 成对 `(y_w, y_l)` | 单阶段融合 SFT 损失与 Odds Ratio 惩罚，省去参考模型显存 |
| **SimPO** | 不需要 | **不需要** | 成对 `(y_w, y_l)` | 长度归一化平均 logp 作为隐式奖励 + 目标边际 $\gamma$，有效抑制冗长偏差 |

DPO 训练监控四项必看异常：
- `logp(y_w)` 与 `logp(y_l)` **同时大幅下跌**（虽然 margin 变大）：立即加小权重 SFT NLL 正则项（`DPO + λ * NLL(y_w)`）或降低学习率。
- **生成长度暴涨**：检查训练集中 `y_w` 是否平均比 `y_l` 长很多；清洗长度偏差或改用 **SimPO**。
- **KL 散度飙升**：调大正则系数 $\beta$（常见 0.1–0.5）或早停。

### 3.4 可验证奖励强化学习（GRPO / DAPO / RLVR）

以 **DeepSeek-R1** 为代表的后训练范式证明：在拥有客观确定性验证器的领域（代码单测、数学答案、SQL 终态、严格 Schema），**无需训练容易被 Reward Hacking 的神经奖励模型**，直接用 **RLVR（RL with Verifiable Rewards）** 即可涌现反思、回溯与长思维链能力。

**GRPO（Group Relative Policy Optimization）** 去掉 PPO 中与策略同体量的 Critic 网络。对每个问题 $q$ 采样一组 $G$ 条输出 $\{o_1, \dots, o_G\}$，由客观验证器打出奖励 $\{r_1, \dots, r_G\}$，在**组内标准化**得到相对优势：

$$A_i = \frac{r_i - \text{mean}(r_1, \dots, r_G)}{\text{std}(r_1, \dots, r_G) + \epsilon}$$

**DAPO 等 2025–2026 核心工程改进**：
- **Clip-Higher（非对称裁剪）**：放宽正优势上界（例如 $\epsilon_{\text{low}}=0.2, \epsilon_{\text{high}}=0.28$），避免低概率探索 Token 被过早压死引发熵坍塌（Entropy Collapse）。
- **Dynamic Sampling（动态过滤）**：丢弃组内全对或全错的零方差样本组（$A_i \equiv 0$ 无梯度贡献），显著提升有效训练吞吐。
- **Token-Level 损失与超长软惩罚**：避免长思维链中单个 Token 梯度被序列长度稀释，同时对临近截断上限的输出施加平滑惩罚。

**DeepSeek-R1 四阶段生产配方**：
1. **少量高质量冷启动 SFT**：解决纯 RL（R1-Zero）早期输出可读性差、语言混杂的问题。
2. **面向推理的 RLVR**：在数学、代码、逻辑等可验证题库上大规模跑 GRPO 强化长链推理。
3. **拒绝采样 + 混合 SFT**：用第 2 阶段模型生成海量候选，经验证器过滤保留优质推理轨迹，混合通用写作、问答与安全语料做全能 SFT。
4. **全场景对齐 RL**：结合规则奖励与偏好奖励统一优化有用性、可读性与安全性。

**实战暗坑：训练-推理 `logp` 失配（Training-Inference Mismatch）**：

```text
[Rollout 引擎: vLLM / SGLang (FP8, 动态 Batch)] ---> 采样轨迹 & 记录 pi_infer(a_t | s_t)
                       |
                       v (客观验证器打分 r_i)
[训练引擎: FSDP / Megatron (BF16, 静态形状)]     ---> 前向计算 pi_train(a_t | s_t) & 反向更新
```

由于两套引擎在算子融合、量化精度、浮点归约顺序（非结合律）以及 MoE Top-K 路由边界上存在微小差异，长思维链下 $\Delta_t = \log \pi_{\text{train}}(a_t|s_t) - \log \pi_{\text{infer}}(a_t|s_t)$ 会不断累积，把原本 On-Policy 的更新变成失真的 Off-Policy 梯度，导致训练震荡甚至崩溃。工程修正手段：
- **截断重要性采样修正（Truncated IS / Rollout Correction）**：将采样比率 $\rho_t = \min\!\left(\exp(\log \pi_{\text{train}} - \log \pi_{\text{infer}}),\, C\right)$ 显式乘回策略梯度权重，或丢弃偏移过大的极端轨迹。
- **监控 `abs(logp_train - logp_infer)` 与 `max_kl`**：作为 RLVR 看板一级告警指标。
- **精度与确定性对齐**：对齐关键层精度、在 MoE 模型中回放/锁定 Rollout 时的专家路由掩码，或在排查阶段启用 Batch-Invariant 算子。

```python
# GRPO + Truncated Importance Sampling 修正核心步骤示意
def compute_grpo_step(group_rewards: list[float], logp_train: list[float], logp_infer: list[float], is_cap: float = 2.0):
    mean_r = sum(group_rewards) / len(group_rewards)
    std_r = (sum((r - mean_r) ** 2 for r in group_rewards) / len(group_rewards)) ** 0.5
    if std_r < 1e-6:
        return None  # Dynamic Sampling: 全对或全错组无梯度贡献，直接跳过

    advantages = [(r - mean_r) / (std_r + 1e-6) for r in group_rewards]
    # 截断重要性采样权重，抑制训练-推理 logp 失配引发的梯度尖峰
    import math
    is_weights = [min(math.exp(lt - li), is_cap) for lt, li in zip(logp_train, logp_infer)]
    return advantages, is_weights
```

### 3.5 后训练常见故障诊断速查表

| 训练异常现象 | 优先检查曲线 | 常见根因 | 工程修复动作 |
| --- | --- | --- | --- |
| **Loss 突然 NaN / 梯度爆炸** | `grad_norm`、单步样本长度 | 学习率过高、未开 `bf16`（误用 `fp16` 溢出）或脏超长样本 | 切 `bf16`、学习率降半、`max_grad_norm = 1.0`、过滤异常超长样本 |
| **DPO Margin 上升但生成崩坏** | `logp(y_w)` 与 `logp(y_l)` 绝对值 | 两者概率同步下跌，分布漂移到乱码区 | 加 SFT NLL 正则项、先跑轻量 SFT、或改用 IPO/SimPO |
| **RLVR 探索坍塌（输出千篇一律）** | 策略熵 `entropy`、组内方差 | Clip 上界过严或 KL 惩罚过大，扼杀低概率推理分支 | 启用 DAPO Clip-Higher、动态过滤零方差组、调小 KL 系数 |
| **RLVR 出现胡言乱语 / 无限复读** | `abs(logp_train - logp_infer)`、响应长度 | 训练-推理 `logp` 失配或缺少超长软惩罚 | 引入 Truncated IS 修正、对齐量化精度、加长度软惩罚 |
| **业务指标升但通用/安全跌落** | Retention Eval 与红队通过率 | 缺少通用/安全 Replay 语料、Rank 过大或过拟合 | 混入 15%–30% Replay、降低 Rank 与 Epoch、严格 Early Stop |

## 4. 数据工程与合成数据治理

在后训练阶段，**1,000 条高信噪比、覆盖真实失败边界的样本，效果远胜 100,000 条嘈杂语料**。

| 治理环节 | 核心工程动作 | 防御风险 | 验收门槛参考 |
| --- | --- | --- | --- |
| **多级去重清洗** | 精确哈希 + MinHash/LSH 模糊去重（参考 `FineWeb2` 多语种管线）、剔除截断/乱码/模板复读 | 过拟合记忆、输出复读、Loss 虚降 | 重复率 < 1% |
| **污染排查（Contamination）** | 与 **Golden Dataset** / Holdout 做 13-gram 重叠与 Embedding 语义近邻扫描，严禁泄露样本入训 | 离线跑分虚高但线上零提升 | Holdout 重叠 == 0 |
| **拒绝采样（Rejection Sampling）** | 教师模型每题采样 $N$ 条轨迹，仅保留**通过确定性验证器且步骤简洁**的轨迹 | 模仿错误推导与冗余废话 | 100% 过验证器 |
| **防模型坍塌（Model Collapse）** | 禁止多代纯"模型吃自己输出"自循环；每代必须锚定真实人类数据与外部客观环境反馈 | 尾部多样性丧失、输出高度同质 | 真实+环境锚定占比 >= 30% |
| **防灾难性遗忘** | 混入 **10%–30% 通用指令与安全拒答 Replay 语料**；控制 LoRA Rank/LR；必跑 Retention Eval | 专有任务涨了，通用对话或安全拒答崩了 | 通用/安全降幅 <= 1% |

完整合成数据配比与质量门禁见 [合成数据质量治理手册](/interview/synthetic-data-quality-governance-playbook)。

## 5. Multi-LoRA 生产 Serving 与回滚治理

若每个业务线或大客户都合并出一份独立 32B/70B 全量权重单独占卡，GPU 账单会呈线性爆炸。主流引擎（vLLM / SGLang）支持 **Multi-LoRA 动态热加载**：显存常驻一份共享基座，单个 Batch 内不同请求通过融合算子（Punica / SGMV）并发调用各自 LoRA。

```yaml
# Multi-LoRA 版本与显存治理配置示例
serving_pool: "qwen-32b-fp8-prod"
base_model_digest: "sha256:9f3a81c402b7..."   # 强绑定基座不可变哈希
lora_budget:
  max_loras: 8                                # GPU 显存同时活跃 Adapter 上限
  max_lora_rank: 32                           # 统一最大秩，避免碎片
  max_cpu_loras: 64                           # CPU RAM LRU 热缓存槽位
adapters:
  - id: "sql-analytics@v2.4.0"
    tenant_scope: ["tenant-a", "tenant-b"]
    weight_sha256: "sha256:1b8c..."
    traffic_pct: 90
  - id: "sql-analytics@v2.4.1"
    tenant_scope: ["tenant-a", "tenant-b"]
    weight_sha256: "sha256:4e9d..."
    traffic_pct: 10                           # 金丝雀灰度，异常秒级回切 v2.4.0
```

四条生产治理红线：
1. **显存预算预留**：提前核算 `max_loras` 占用显存（单个 32B 全线性层 `r=32` BF16 LoRA 约 0.5–0.9 GiB），避免热点抖动频繁从 CPU 换入换出拉爆 TPOT。
2. **基座血缘硬绑定**：基座小版本升级后严禁复用旧 Adapter，必须校验 `base_model_digest` 一致才允许加载，否则会出现静默乱码。
3. **金丝雀与秒级回滚**：通过模型网关按权重切流；异常时秒级切回旧 Adapter 或纯基座 + Prompt 兜底路由。
4. **租户隔离鉴权**：私有微调权重可能记忆客户专有数据，网关必须校验 `request.tenant_id in adapter.tenant_scope`，杜绝跨租户越权调用。详见 [LoRA Adapter 服务化治理手册](/interview/lora-adapter-serving-governance-playbook)。

## 6. 深入阅读与关联手册

- [微调全景指南](/finetuning/finetuning) 与 [LoRA / QLoRA 原理](/finetuning/lora)
- [RLHF 与 PPO 原理](/finetuning/rlhf) 与 [偏好优化家族（DPO / KTO / ORPO / SimPO）](/finetuning/preference-optimization)
- [前沿对齐与 RLVR / GRPO](/finetuning/frontier-alignment)
- [合成数据工程](/finetuning/synthetic-data) 与 [领域专家模型构建](/finetuning/domain-expert-model)
- [训练框架选型](/finetuning/training-frameworks)
- [LoRA Adapter 服务化治理手册](/interview/lora-adapter-serving-governance-playbook)
- [合成数据质量治理手册](/interview/synthetic-data-quality-governance-playbook)
- 下一章：[05 推理优化、KV Cache 显存账本与 GPU 容量规划](/learn/l4-mastery/05-inference-and-capacity)

## 7. 面试高频追问（5 题）

**Q1：老板要求"用公司全部历史文档微调一个专属大模型"，你会怎么评估和拆解？**
- **核心结论**：先区分**知识问题**与**行为问题**，拒绝在没有评测基线前直接开训。
- **展开要点**：企业历史文档大多是动态事实且存在严格的部门 ACL 权限边界，直接微调会带来三重硬伤——幻觉无法溯源引用、文档更新就要重训、无法按用户身份隔离权重里记住的内容。正确路线：先建 **Golden Dataset**，用前沿模型 + **Hybrid Retrieval RAG**（含权限预过滤）+ **Prompt Contract** 跑出基线；随后做错误归因，只有当残余瓶颈集中在专有语法、长 Prompt 延迟、稳定风格或高流量降本时，再收集高质量轨迹做 LoRA/蒸馏微调并与 RAG 互补共存。

**Q2：DPO 训练时 `chosen` 和 `rejected` 的对数概率一起下降，Reward Margin 变大但线上生成质量崩了。为什么？怎么修？**
- **核心结论**：DPO 损失只约束相对差值，未直接锚定 `chosen` 的绝对似然。
- **展开要点**：优化目标只看 $\log \frac{\pi(y_w)}{\pi_{\text{ref}}(y_w)} - \log \frac{\pi(y_l)}{\pi_{\text{ref}}(y_l)}$。当 $y_w$ 分布偏离当前策略较大、或学习率/$\beta$ 失当时，梯度会把 $y_l$ 压得很低并顺带把 $y_w$ 也拉低，把概率质量挤向未见过的乱码或异常分布。修复方法：先用 $y_w$ 做轻量 SFT 缩窄分布距离；在 DPO 损失中加入小权重 SFT NLL 正则项；调小学习率并监控 `logp(y_w)` 绝对曲线；或切换至 IPO / SimPO。

**Q3：GRPO 相比传统 PPO 省掉了什么？它能替代所有场景的 RLHF 吗？**
- **核心结论**：GRPO 省掉了与策略同等体量的 **Critic（Value）网络**，但**不能**替代缺乏客观验证器的主观对齐场景。
- **展开要点**：GRPO 对同一问题采样 $G$ 条轨迹，直接用组内标准化奖励估算相对优势，显著节省显存并降低训练不稳定度。在代码、数学、SQL 等可验证领域（RLVR），GRPO 无需神经奖励模型即可高效提升推理深度；但在创意写作、共情客服、审美偏好等无客观规则的任务上，打分仍依赖奖励模型或裁判模型，依然会面临 Reward Hacking 与偏差校准问题。

**Q4：大规模 RLVR 训练为什么会出现推理采样与训练前向 `logp` 不一致？怎么定位和修正？**
- **核心结论**：源于异构引擎的**量化精度、算子融合、浮点非结合律与 MoE 路由翻转**差异在长序列上的累积。
- **展开要点**：Rollout 侧为提速常用 vLLM/SGLang（FP8 + 动态 Batch），训练侧常用 FSDP/Megatron（BF16 + 静态形状），两者算出的 $\log \pi(a_t|s_t)$ 在长思维链中逐渐偏离，导致梯度方差暴涨或训崩。监控上追踪每步 `abs(logp_train - logp_infer)` 与 KL；修正上使用截断重要性采样（Truncated IS）重加权策略梯度、对齐关键精度或回放锁定 MoE 路由掩码，排查期可启用 Batch-Invariant 算子。

**Q5：微调了一个专属客服 LoRA，话术达标了但安全拒答率下降（更容易被越狱），怎么解释与防范？**
- **核心结论**：这是典型的**灾难性遗忘 / 安全对齐退化**——少量纯业务 SFT 数据即可扰动基座的安全拒绝子空间。
- **展开要点**：防范四件套：(1) 训练集中混入 10%–30% 通用指令与安全拒答 Replay 样本；(2) 控制保守的 LoRA Rank、学习率与 Epoch（1–3 轮早停）；(3) **Evaluation Gate** 强制纳入通用能力保留集与安全红队集，绝不只看业务单项指标；(4) 高危安全与权限红线继续由外置 **Tool Gateway** 与独立护栏强制执行，不把安全寄托在微调权重上。
