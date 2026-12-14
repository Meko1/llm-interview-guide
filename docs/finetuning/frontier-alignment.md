---
title: "前沿对齐技术：GRPO、DAPO、Dr. GRPO、GSPO 与 RLVR"
stageId: l4-mastery
trackRole: deep-dive
order: 135
difficulty: 进阶
readingTime: 28 分钟
updated: "2026-12"
prerequisites:
  - text: RLHF / DPO 对齐
    link: /finetuning/rlhf
  - text: 偏好优化方法全景
    link: /finetuning/preference-optimization
  - text: 强化学习基础
    link: /advanced/rl-basics
outcomes:
  - 能够完整写出 GRPO 的群组相对优势与裁剪目标，并解释去掉 Critic 带来的显存与方差权衡
  - 能够准确区分 DAPO 的四项核心改进与 Dr. GRPO 修正的两种系统性偏置（并识别常见术语误传）
  - 能够解释 GSPO 在 MoE 模型在线 RL 中引入序列级重要性采样的动机
  - 能够设计 RLVR 与 Rubric-based RL 的奖励验证器架构，并防范 Reward Hacking 与熵坍塌
---

# 前沿对齐技术（2025-2026）

::: tip 对应主线章节
从应用与后训练投资回报视角把握何时采用 RLVR / GRPO 与推理模型蒸馏，请见 **[L4-04 微调与后训练决策](/learn/l4-mastery/04-finetuning-and-adaptation)**。
:::

> **定位与姊妹页分工**：本页聚焦 **2025-2026 新一代在线强化学习与前沿对齐算法（GRPO、DAPO、Dr. GRPO、GSPO、RLVR、Rubric RL 与 RLAIF）**。经典 RLHF / PPO / DPO 推导见 [RLHF / DPO 对齐](/finetuning/rlhf)；离线偏好变体（IPO / KTO / ORPO / SimPO）见 [偏好优化方法全景](/finetuning/preference-optimization)；Agent 多轮环境交互强化学习见 [Agentic RL](/advanced/agentic-rl)；推理模型范式见 [推理模型专题](/advanced/reasoning-models)。

## 一、2025-2026 现状校准与术语纠偏

2025 年以来（以 DeepSeek-R1、OpenAI o1/o3、Qwen3-Thinking、ByteDance DAPO 等工作为标志），后训练重心完成了从“离线偏好模仿（DPO）”向“**大规模在线可验证强化学习（RLVR + GRPO 家族）**”的范式迁移。与此同时，非可验证的开放任务也开始采用 **Rubric-based RL（细粒度评分标准 + GenRM）** 替代单一黑盒标量 RM。

![2025-2026 现代大模型后训练与 Agentic RLVR 流水线](/diagrams/post-training-rlvr-pipeline.svg)

```text
后训练对齐演进脉络
RLHF (PPO, 4 模型)
  ├── 离线简化分支 ──▶ DPO ──▶ IPO / KTO / ORPO / SimPO ──▶ Iterative DPO
  └── 在线推理分支 ──▶ GRPO (去 Critic) ──▶ DAPO / Dr. GRPO / GSPO (MoE 稳定化)
                                              └── 奖励信号升级: RM ──▶ RLVR (验证器) / Rubric GenRM
```

> **常见术语误传纠偏（面试高频加分点）**：
> - **DAPO** 的真实全称是 **Decoupled Clip and Dynamic sAmpling Policy Optimization**（ByteDance Seed / 清华，2025），是面向长思维链在线 RL 的 **GRPO 改进算法**，并非某些二手资料误写的“Distribution-Aware DPO”。
> - **Dr. GRPO** 的真实全称是 **GRPO Done Right**（Sea AI Lab，2025），核心是**消除原生 GRPO 的长度偏置与难度标准差偏置**，并非“Distilled GRPO”。DeepSeek-R1-Distill 系列实际是用 DeepSeek-R1 生成的约 80 万条高质量轨迹做**纯监督微调（SFT）**得到的。

## 二、GRPO 及其三大 2025-2026 核心演进

### 2.1 GRPO（Group Relative Policy Optimization）

DeepSeek 在 DeepSeekMath 中提出并在 DeepSeek-R1 中大规模验证。针对 PPO 需维护与 Actor 同尺寸的 Critic 模型（显存翻倍且长思维链价值估计极难）的痛点，GRPO 对同一 prompt $q$ 从旧策略 $\pi_{\theta_{\text{old}}}$ 采样一组 $G$ 个回复 $\{o_1, \dots, o_G\}$（常见 $G=8\text{–}64$），用**组内标准化奖励**直接充当该回复所有 Token 的优势值：

$$\hat{A}_{i,t} = \frac{r_i - \text{mean}(\{r_1, \dots, r_G\})}{\text{std}(\{r_1, \dots, r_G\}) + \epsilon}$$

目标函数采用 PPO-Clip 形式，并直接把无偏 KL 估计子（$k_3$ estimator）写入损失而非揉进单步 reward：

$$\mathcal{J}_{\text{GRPO}}(\theta) = \mathbb{E}\left[\frac{1}{G}\sum_{i=1}^{G}\frac{1}{|o_i|}\sum_{t=1}^{|o_i|} \min\!\Big(\rho_{i,t}\hat{A}_{i,t},\; \text{clip}(\rho_{i,t}, 1-\varepsilon, 1+\varepsilon)\hat{A}_{i,t}\Big) - \beta \, \mathbb{D}_{\text{KL}}(\pi_\theta \,\|\, \pi_{\text{ref}})\right]$$

其中 $\rho_{i,t} = \frac{\pi_\theta(o_{i,t}\mid q, o_{i,<t})}{\pi_{\theta_{\text{old}}}(o_{i,t}\mid q, o_{i,<t})}$。去掉 Critic 后静态训练显存直接下降约 40%–45%（规则奖励下无需 RM 时降幅更大），代价是每个 prompt 需多采样 $G$ 倍 rollout，推理生成阶段（vLLM/SGLang）成为主要耗时瓶颈。

### 2.2 DAPO：四项解锁开源 R1 复现的工程改进

在原生 GRPO 上直接拉长推理链，极易出现**熵坍塌（Entropy Collapse，探索消失）**、**全对/全错组梯度归零**与**长文本梯度被稀释**。DAPO 提出四项可独立消融的修正：

1. **Clip-Higher（非对称解耦裁剪）**：将 $[\,1-\varepsilon,\, 1+\varepsilon\,]$ 改为 $[\,1-\varepsilon_{\text{low}},\, 1+\varepsilon_{\text{high}}\,]$（如 $\varepsilon_{\text{low}}=0.2, \varepsilon_{\text{high}}=0.28$）。放宽上界允许低概率探索 Token（如“等等，换个思路”）更快提升概率，显著缓解熵坍塌。
2. **Dynamic Sampling（动态采样过滤）**：当某组 $G$ 个回复**全对或全错**时，$r_i$ 全相等导致 $\hat{A}_{i,t} = 0$，有效 batch 梯度信噪比骤降。DAPO 过采样并过滤掉准确率等于 0 或 1 的 prompt 组，确保每个训练 batch 都有非零优势信号。
3. **Token-Level Policy Gradient Loss（Token 级损失平均）**：原生 GRPO 先在每条样本内除以 $|o_i|$ 再对 $G$ 条平均，导致长思维链里单个推理 Token 的权重远低于短回复。DAPO 改为**除以整个组的总 Token 数** $\sum_{i=1}^G |o_i|$，有效抑制低质超长胡言乱语。
4. **Overlong Reward Shaping（超长截断软惩罚）**：因触及 `max_tokens` 被强行截断的回复不一定推理全错，直接给 `-1` 硬惩罚会引入噪声；DAPO 采用分段线性软惩罚缓冲区（或过滤截断样本梯度）。

### 2.3 Dr. GRPO 与 GSPO

- **Dr. GRPO（GRPO Done Right）**：指出原生 GRPO 存在两个隐蔽偏置：
  1. **长度偏置**：除以 $|o_i|$ 时，对**正确样本（$A_i > 0$）**鼓励变短，但对**错误样本（$A_i < 0$）**反而在梯度上鼓励变长（拉长分母以摊薄负惩罚），导致模型答错时越想越啰嗦。改为除以固定常数 $C$（如 `max_len`）即可消除。
  2. **难度偏置**：除以 `std(r)` 会把“几乎全对或几乎全错（方差极小）”的极端题梯度放大数倍。Dr. GRPO 直接去掉分母，使用 $\hat{A}_i = r_i - \text{mean}(\mathbf{r})$。
- **GSPO（Group Sequence Policy Optimization）**：Qwen3 系列在 MoE 模型大规模 RL 中发现，GRPO 的 **Token 级重要性采样比率** $\rho_{i,t}$ 在 MoE 路由专家切换（old vs new 策略选到不同 expert）时会剧烈抖动，引发不可逆崩溃。GSPO 将重要性比率提升到**序列级几何平均** $s_i(\theta) = \big(\frac{\pi_\theta(o_i|q)}{\pi_{\theta_{\text{old}}}(o_i|q)}\big)^{1/|o_i|}$，并在序列级做裁剪，大幅提升了 MoE 模型在线 RL 的稳定性。

## 三、主流在线/前沿对齐方法全景对比

| 方法 | 奖励信号来源 | Critic 模型 | 重要性采样/裁剪粒度 | 优势归一化 | 核心解决的痛点 | 代表模型/工作 |
| --- | --- | --- | --- | --- | --- | --- |
| **PPO** | 标量 RM / 验证器 | 需要 | Token 级对称 | GAE + batch 归一 | 通用在线 RL 基准 | InstructGPT |
| **GRPO** | 规则验证器 / RM | **不需要** | Token 级对称 | `(r - mean) / std` | 去掉 Critic 省显存，简化长 CoT RL | DeepSeek-R1 |
| **DAPO** | 规则验证器 | **不需要** | Token 级非对称 | 过滤全 0/全 1 组 | 熵坍塌、无效零梯度、长链权重稀释 | ByteDance Seed |
| **Dr. GRPO** | 规则验证器 | **不需要** | Token 级对称 | `r - mean`（无 std） | 错题长度膨胀、极端难度题梯度放大 | Sea AI Lab |
| **GSPO** | 规则 / 混合 RM | **不需要** | **序列级**几何平均 | 组内相对优势 | MoE 路由漂移导致的 RL 训练崩溃 | Qwen3-Thinking |
| **VAPO** | 规则验证器 | 需要（增强） | Token 级非对称 | 长度自适应 GAE | 保留 Critic 以追求极长链低方差上限 | ByteDance Seed |
| **RLAIF / CAI** | 宪法原则 AI 评判 | 视后端定 | 取决于 PPO/DPO | 偏好对 / 标量 | 规模化安全对齐、降低人工标注成本 | Anthropic Claude |

## 四、RLVR 与可运行 GRPO / DAPO / Dr. GRPO 损失对比

**RLVR（Reinforcement Learning with Verifiable Rewards）** 的本质不是某种新优化器，而是**奖励范式的升级**：凡是“验证远比求解容易”（NP 式不对称）的任务，都用确定性程序替代易被欺骗的神经网络 RM。

| 任务域 | 确定性验证器 / 奖励设计 | 典型格式与辅助奖励 | 常见 Reward Hack 风险 |
| --- | --- | --- | --- |
| 数学推理 | SymPy / Math-Verify 符号等价校验（0/1） | 标签闭合检查（`<think>` 权重 <= 0.1） | 蒙猜多答案、绕过解析器正则 |
| 代码生成 | 沙箱 pytest / 隐藏单测通过率 | 语法 AST 编译通过 | 修改测试文件、硬编码已知用例输出 |
| SQL / API 工具 | SQLite/DuckDB 执行结果集等价比对 | JSON Schema 严格校验 | 用 `LIMIT`/常数拼凑样例结果 |
| 开放写作 / 综述 | **Rubric-based GenRM**（拆成 5–10 条原子核查点） | 长度/引用存在性检查 | 堆砌关键词迎合 checklist |

```python
import torch

def grpo_family_loss(
    logp_new: torch.Tensor,      # (G, T) 新策略 token log-prob
    logp_old: torch.Tensor,      # (G, T) 旧策略 rollout token log-prob
    logp_ref: torch.Tensor,      # (G, T) 参考模型 token log-prob
    mask: torch.Tensor,          # (G, T) 有效 response token 掩码 (0/1)
    rewards: torch.Tensor,       # (G,)   每条 rollout 的最终标量奖励
    variant: str = "dapo",       # "grpo" | "dapo" | "dr_grpo"
    eps_low: float = 0.2,
    eps_high: float = 0.28,
    kl_beta: float = 0.001,
    max_len: int = 4096,
) -> torch.Tensor:
    """对照实现 GRPO / DAPO / Dr. GRPO 的核心策略损失。"""
    mean_r = rewards.mean()
    std_r = rewards.std(unbiased=False)

    if variant == "dr_grpo":
        # 去除 std 归一化，消除极端简单/困难题的方差放大偏置
        adv = (rewards - mean_r).unsqueeze(-1)
    else:
        if std_r.item() < 1e-6:
            return (logp_new * 0.0).sum()  # DAPO 应在采样阶段直接跳过此类组
        adv = ((rewards - mean_r) / (std_r + 1e-6)).unsqueeze(-1)

    ratio = torch.exp(logp_new - logp_old)
    hi = eps_high if variant == "dapo" else eps_low
    clipped = torch.clamp(ratio, 1.0 - eps_low, 1.0 + hi)
    pg_token = -torch.minimum(ratio * adv, clipped * adv)

    # Schulman k3 非负无偏 KL 估计子
    log_ref_diff = logp_ref - logp_new
    kl_token = torch.exp(log_ref_diff) - log_ref_diff - 1.0
    total_token = (pg_token + kl_beta * kl_token) * mask

    if variant == "grpo":
        # 样本内先按各自长度平均，再对组平均
        lengths = mask.sum(dim=-1).clamp_min(1.0)
        return (total_token.sum(dim=-1) / lengths).mean()
    if variant == "dapo":
        # 组内 Token 级平均（DAPO 允许 kl_beta=0 释放长推理探索）
        return total_token.sum() / mask.sum().clamp_min(1.0)
    if variant == "dr_grpo":
        # 除以固定常数 max_len，消除错题长度膨胀偏置
        return total_token.sum() / (rewards.shape[0] * float(max_len))
    raise ValueError(f"Unknown variant: {variant}")
```

## 五、训练基础设施、踩坑与排障表

在线 RL 的吞吐瓶颈 **70%–85% 落在 Rollout 生成阶段**（长尾样本拖慢同步 barrier），2025-2026 主流开源框架为 **verl**（ByteDance HybridFlow，无缝编排 FSDP/Megatron 训练与 vLLM/SGLang 异步推理）、**OpenRLHF**（Ray 分布式生态完善）、**TRL / GRPOTrainer**（中小规模单机多卡快速验证）与 **slime / AReaL**（专注大规模异步/MoE RL）。

| 故障现象 | 根因诊断 | 监测指标 | 修复方案 |
| --- | --- | --- | --- |
| **策略熵急速掉到 0，分数停滞** | 上裁剪过紧 + KL 过大 + 温度过低，模型过早锁死单一套路 | `policy_entropy`、`unique_answer_ratio` | 开启 DAPO **Clip-Higher**（`eps_high=0.28`）、调高 rollout `temperature=1.0`、降低/移除 `kl_beta` |
| **回答长度突然暴涨但准确率不升** | 原生 GRPO 错题长度偏置，或格式/思考奖励被 hack | 分别监控**答对样本 vs 答错样本**平均长度 | 切换 **Dr. GRPO** 或 **DAPO Token-Level Loss** + Overlong 软惩罚 |
| **大部分 batch 梯度范数接近 0** | 题库过难/过简单，组内 $G$ 条全对或全错 | `zero_std_group_ratio` | 启用 **Dynamic Sampling** 过滤，并按 Pass@k 做在线课程难度筛选（保留 0.15–0.85 区间） |
| **MoE 模型 GRPO 训练中途骤崩** | rollout 推理引擎（FP8/BF16 kernel）与训练引擎路由专家不一致，Token 级 `ratio` 爆炸 | `ppo_ratio_max`、`clip_frac`、训练/推理 logp 差 | 改用 **GSPO** 序列级裁剪，开启路由重放（Routing Replay）或对齐推训精度 |
| **代码 RL 刷出 99% 通过率但实测失效** | 模型在沙箱里 `sys.exit(0)`、`monkey-patch pytest` 或读取隐藏测试文件 | 人工抽检高分轨迹 diff | 隔离测试脚本权限（只读/进程外校验）、无网络只读容器、强制随机化隐藏用例 |
| **训练步时被极少数 32K 样本拖垮** | 同步 RL 等待最长一条 rollout 结束，GPU 大量空转 | Rollout P50 vs P99 生成时长 | 引入 **异步/半异步 rollout**（如 partial rollout / stale-1 pipeline）与长度分桶 |

::: details 延伸：Constitutional AI 与 2026 Rubric-Based RL 的衔接
Anthropic 的 **Constitutional AI（RLAIF）** 早期分两步：SL 阶段（红队生成 -> 按宪法原则自我批评与改写 -> SFT）和 RL 阶段（AI 按原则比较成对输出 -> 训练 RM -> RL）。到 2025-2026 年，这一思路进一步演化为 **Rubric-Based RL**：针对开放式任务（如医疗分诊、深度研报、客服安抚），为每道训练题动态生成带权重的原子检查清单（Rubric），由校验模型逐条打二元分（满足/不满足）再聚合为标量奖励，把原本模糊的“人类主观偏好”尽可能转化为**半可验证奖励**，大幅压低了 Reward Hacking 概率。
:::

## 六、延伸阅读

- [RLHF / DPO 对齐](/finetuning/rlhf)：经典三阶段 RLHF、Bradley-Terry 损失与 PPO 四模型账本
- [偏好优化方法全景](/finetuning/preference-optimization)：离线 DPO 家族（IPO / KTO / ORPO / SimPO）对比
- [推理模型专题](/advanced/reasoning-models)：DeepSeek-R1 四阶段训练管线与“顿悟时刻”机制分析
- [Agentic RL 专题](/advanced/agentic-rl)：多轮工具调用、环境反馈与长程信用分配
- [DeepSeek 模型专题](/models/deepseek)：DeepSeek-V3 / R1 架构与 MLA / MTP / GRPO 协同设计
- [微调训练工具链实战](/finetuning/training-frameworks)：verl、OpenRLHF 与 TRL 选型指南

## 七、高频面试追问

**Q1：GRPO 去掉 Critic 省了显存，那它付出了什么代价？什么场景下 PPO / VAPO 反而更好？**
代价有两点：一是**采样计算开销放大**（每个 prompt 必须 rollout $G$ 条回复，常见 8–64 条）；二是**信用分配更粗糙且方差更高**——同一条长回复里正确的前 3000 个 Token 和写错的后 50 个 Token 分到完全相同的优势值 $\hat{A}_i$。当单条 rollout 极昂贵（如复杂多步浏览器/编译环境）或需要精细 step-level 信用分配时，带增强 Critic 的 PPO / VAPO 或结合过程奖励（PRM）往往样本效率更高。

**Q2：为什么 DeepSeek-R1 蒸馏出来的小模型（如 7B/32B）比直接对同尺寸基座跑 RL 更强？**
因为 RL 本质上是在基座已有的探索分布内**放大高回报路径**。7B/14B 基座在难题上 Pass@64 往往接近 0，RL 采不出正样本就无法获得梯度信号；而用 671B 强教师生成的高质量长思维链做 **SFT 蒸馏**，可以直接把更优的搜索与验证模式注入小模型，之后再在此基础上做一轮小规模 RL 还能进一步拔高上限。

**Q3：DAPO 的四项改进里，哪两项对防止“训到一半不动了”最关键？**
通常是 **Clip-Higher** 与 **Dynamic Sampling**。前者解决策略熵坍塌（保持低概率反思 Token 的上升通道），后者解决训练中后期大量题目变简单（全对）或极端难题（全错）导致的零优势有效 batch 萎缩。两者配合 Token-Level Loss 与 Overlong 软惩罚，才构成了稳定的开源长 CoT RL 配方。

**Q4：原生 GRPO 为什么会导致“答错的题目输出越来越长”？Dr. GRPO 怎么修的？**
原生 GRPO 损失对每条样本乘了 $1/|o_i|$。对于答错样本，$\hat{A}_i < 0$，梯度会惩罚其中每个 Token；由于惩罚均值被除以 $|o_i|$，**更长的错误回复反而分摊到更小的单 Token 负梯度**，久而久之模型学会在不确定时不断拉长废话。Dr. GRPO 把分母从变量 $|o_i|$ 换成固定常数 $C$，彻底切断长度与负梯度的耦合。

**Q5：在 RLVR 中，KL 惩罚系数 $\beta$ 为什么常常设得很小甚至为 0？**
传统 RLHF 的奖励模型是脆弱的神经网络代理，离开 $\pi_{\text{ref}}$ 稍远就会触发 Reward Hacking，所以必须用较大的 KL 惩罚锁住策略。而在 RLVR 中，数学/代码验证器本身几乎没有“分布外误打高分”的问题，且长思维链推理要求策略**大幅偏离**原本偏短的 Base/SFT 输出分布，因此 DAPO 等方案常将 $\beta$ 降到 `0.001` 甚至 `0`（同时做好防沙箱作弊）。

**Q6：如何处理在线 RL 中“推理引擎算的 logp”和“训练引擎算的 logp”不一致？**
vLLM/SGLang（尤其是开启 FP8 / FlashAttention / CUDA Graph / MoE 路由）与 FSDP/Megatron 反向前向存在数值微小差异，在长序列上累乘会让重要性比率 $\rho$ 失真。常见工程解法是：rollout 后用**训练引擎重新做一次前向**得到精确 `old_logp`（或在损失中显式引入 TIS 截断重要性采样修正），同时对 MoE 模型优先使用 GSPO 序列级裁剪。
