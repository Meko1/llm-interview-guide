---
title: "RLHF / DPO 对齐：三阶段流程、PPO 架构与 Reward Hacking 治理"
stageId: l4-mastery
trackRole: deep-dive
order: 133
difficulty: 进阶
readingTime: 26 分钟
updated: "2026-12"
prerequisites:
  - text: 微调范式（SFT / PEFT）
    link: /finetuning/finetuning
  - text: 强化学习基础
    link: /advanced/rl-basics
  - text: L4-04 微调与后训练决策
    link: /learn/l4-mastery/04-finetuning-and-adaptation
outcomes:
  - 能够讲清 SFT 的能力上限以及 RLHF 通过相对偏好信号压制不良输出的本质原因
  - 能够拆解经典 RLHF 三阶段流程、Bradley-Terry 奖励模型损失与 PPO 四模型显存账本
  - 能够从 KL 约束最优策略出发完成 DPO 闭式损失的核心推导，并辨析离线 DPO 的分布偏移风险
  - 能够识别 Reward Hacking、Goodhart 过度优化、对齐税与谄媚现象，并给出可落地的评估门禁
---

# RLHF / DPO 对齐

::: tip 对应主线章节
从端到端后训练决策视角把握 SFT、DPO、GRPO 与 RLVR 的投入产出比与上线门禁，请见 **[L4-04 微调与后训练决策](/learn/l4-mastery/04-finetuning-and-adaptation)**。
:::

> **定位与姊妹页分工**：本页聚焦 **对齐基础范式（经典 RLHF 三阶段、RM 建模、PPO 四模型架构、DPO 闭式推导与 Reward Hacking 治理）**。DPO 衍生家族（IPO / KTO / ORPO / SimPO / 迭代 DPO）横向选型见 [偏好优化方法全景](/finetuning/preference-optimization)；2025-2026 在线推理 RL（GRPO / DAPO / Dr. GRPO / GSPO / RLVR）见 [前沿对齐技术](/finetuning/frontier-alignment)；MDP 与策略梯度基础见 [强化学习基础](/advanced/rl-basics)。

## 一、2025-2026 现状校准

对齐（Alignment）经历了三代工程演进：2022 年 InstructGPT 确立 **SFT + RM + PPO** 经典三阶段；2023–2024 年 **DPO** 凭借无显式奖励模型和训练稳定成为开源通用对齐主力；2025–2026 年生产后训练已形成**双轨分工**：

- **主观偏好轨道（对话质量 / 风格 / 安全拒答 / 简洁度）**：以 **迭代式 DPO / SimPO / KTO** 与 **Rubric-based RLAIF** 为主，部分头部实验室结合生成式奖励模型（GenRM）做在线 RL。
- **可验证能力轨道（数学 / 代码 / 工具调用 / 检索推理）**：以 **GRPO / DAPO / RLVR** 替代传统标量 RM + PPO，直接用单元测试、编译器与形式化验证器产生低噪声奖励信号。

无论采用哪条轨道，经典 RLHF 中的 **Bradley-Terry 偏好建模、KL 散度锚定、DPO 闭式变换与 Reward Hacking 防护** 仍是所有现代对齐算法的共同地基。

## 二、为什么 SFT 不够，必须引入偏好对齐

[预训练](/pretraining/pretrain) 赋予模型知识与语言建模能力，[SFT](/finetuning/finetuning) 让模型学会指令遵循与输出格式，但 SFT 仅做正样本的最大似然模仿（MLE），存在三个结构性短板：

1. **只有正信号、缺少负对比**：SFT 告诉模型“应该像示范这样说”，但无法显式压制“只差一点却很危险/很啰嗦/编造引用”的近邻错误分布。
2. **暴露偏差与天花板受限**：SFT 损失对示范中每个 Token 权重近似均等，关键事实错一个词与虚词换一个说法惩罚接近；且能力上限被示范者质量锁死。
3. **难以精细权衡 3H 目标**：**Helpful（有用）**、**Honest（诚实）** 与 **Harmless（无害）** 在边界问题上天然冲突（例如安全问题过度拒答会伤害有用性），必须靠相对比较信号刻画偏好边界。

## 三、经典 RLHF 三阶段与 PPO 四模型账本

```text
① Base 模型 ──(SFT 示范数据)──▶ ② π_SFT（初始策略 & 冻结参考 π_ref）
                                   │
   同一 prompt 采样多个回答 ────────┼──▶ 人类/Rubric 两两排序 (y_w > y_l)
                                   │            │
                                   │            ▼
                                   │    ③ 奖励模型 RM: r_φ(x, y)
                                   │            │ (标量打分)
                                   ▼            ▼
                          ④ PPO 在线优化: r_total = r_φ(x,y) - β KL(π_θ || π_ref)
```

### 3.1 奖励模型（Reward Model）与 Bradley-Terry 损失

对同一提示词 $x$，人类对绝对打分（如 1–10 分）存在严重主观漂移，而对“$y_w$ 是否优于 $y_l$”的**两两相对排序**一致性高得多。RM 通常在 $\pi_{\text{SFT}}$ 去掉 LM Head 后接一个线性标量头初始化，用 **Bradley-Terry** 模型拟合偏好概率：

$$\mathcal{L}_{\text{RM}}(\phi) = -\mathbb{E}_{(x, y_w, y_l) \sim \mathcal{D}} \Big[\log \sigma\big(r_\phi(x, y_w) - r_\phi(x, y_l)\big)\Big]$$

工程上若一次标注给出 $K$ 个候选回答的完整排序，可拆出 $\binom{K}{2}$ 个偏好对并在**同一 batch 内**计算损失，防止相同 prompt 跨步过拟合；同时常加入中心化正则或 margin 项 $m(x, y_w, y_l)$ 以区分“大幅胜出”与“微弱胜出”。

### 3.2 PPO 四模型角色与 7B 规模静态显存估算

PPO（Proximal Policy Optimization）优化带 KL 惩罚的期望回报：

$$\max_{\pi_\theta} \; \mathbb{E}_{x \sim \mathcal{D}, \, y \sim \pi_\theta(\cdot|x)} \big[r_\phi(x, y)\big] - \beta \, \mathbb{D}_{\text{KL}}\big(\pi_\theta(\cdot|x) \,\|\, \pi_{\text{ref}}(\cdot|x)\big)$$

| 模型组件 | 角色定位 | 是否更新参数 | 7B BF16 权重 | 梯度 + FP32 优化器 | 静态显存合计 |
| --- | --- | --- | ---: | ---: | ---: |
| **Actor（策略模型 $\pi_\theta$）** | 生成 rollout 回答并被策略梯度更新 | 是 | 14 GiB | 98 GiB | ~112 GiB |
| **Critic（价值模型 $V_\psi$）** | 预测每 token 预期回报，配合 GAE 算优势 $A_t$ | 是 | 14 GiB | 98 GiB | ~112 GiB |
| **Reference（参考模型 $\pi_{\text{ref}}$）** | 冻结的 $\pi_{\text{SFT}}$，提供 KL 惩罚锚点 | 否 | 14 GiB | 0 GiB | ~14 GiB |
| **Reward（奖励模型 $r_\phi$）** | 冻结，对完整回复末尾 token 打标量分 | 否 | 14 GiB | 0 GiB | ~14 GiB |

> **关键数字**：全参 PPO 训练一个 7B 模型仅静态模型与优化器显存就超过 **250 GiB**（不含 vLLM rollout KV Cache 与激活），且 Critic 初始化不稳极易带偏早期策略梯度。若 Actor/Critic 使用 LoRA 共享冻结基座，可大幅压降显存，但仍需复杂的在线采样与训练调度（如 `verl` / `OpenRLHF`）。

## 四、DPO 闭式推导与代码实现

DPO（Direct Preference Optimization）证明：上述带 KL 惩罚的 RL 目标存在解析最优策略：

$$\pi^*(y|x) = \frac{1}{Z(x)} \pi_{\text{ref}}(y|x) \exp\!\left(\frac{1}{\beta} r(x, y)\right)$$

两边取对数解出奖励函数（重参数化）：

$$r(x, y) = \beta \log \frac{\pi^*(y|x)}{\pi_{\text{ref}}(y|x)} + \beta \log Z(x)$$

将其代入 Bradley-Terry 损失时，**难计算的配分函数 $\log Z(x)$ 在 $r(x, y_w) - r(x, y_l)$ 中精确抵消**，直接得到只含 $\pi_\theta$ 与 $\pi_{\text{ref}}$ 的监督式损失：

$$\mathcal{L}_{\text{DPO}}(\theta) = -\mathbb{E}_{(x, y_w, y_l)} \left[\log \sigma\!\left(\beta \log \frac{\pi_\theta(y_w|x)}{\pi_{\text{ref}}(y_w|x)} - \beta \log \frac{\pi_\theta(y_l|x)}{\pi_{\text{ref}}(y_l|x)}\right)\right]$$

```python
import torch
import torch.nn.functional as F

def dpo_loss(
    policy_chosen_logps: torch.Tensor,
    policy_rejected_logps: torch.Tensor,
    ref_chosen_logps: torch.Tensor,
    ref_rejected_logps: torch.Tensor,
    beta: float = 0.1,
    label_smoothing: float = 0.0,
) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
    """计算标准 DPO 损失（可选 cDPO 标签平滑以抗标注噪声）。"""
    chosen_rewards = beta * (policy_chosen_logps - ref_chosen_logps)
    rejected_rewards = beta * (policy_rejected_logps - ref_rejected_logps)
    logits = chosen_rewards - rejected_rewards

    if label_smoothing > 0.0:
        loss = (
            -F.logsigmoid(logits) * (1.0 - label_smoothing)
            - F.logsigmoid(-logits) * label_smoothing
        ).mean()
    else:
        loss = -F.logsigmoid(logits).mean()

    return loss, chosen_rewards.detach().mean(), rejected_rewards.detach().mean()
```

### PPO vs DPO vs GRPO 工程对比

| 维度 | PPO (RLHF) | DPO (离线) | GRPO (在线无 Critic) |
| --- | --- | --- | --- |
| 显式奖励模型 | 需要 | 不需要（隐式奖励） | 可用 RM 或规则验证器 |
| Critic 价值模型 | 需要 | 不需要 | 不需要（组内均值/方差） |
| 训练模型数 | 4（2 训 2 冻） | 2（1 训 1 冻） | 2–3（1 训 1–2 冻） |
| 采样方式 | 在线（On-policy） | 离线固定数据集 | 在线群组采样 |
| 探索超越示范 | 强 | 弱（易分布偏移） | 强（适合可验证任务） |
| 工程复杂度 | 高 | 低 | 中 |

> **工程细节**：DPO 训练监控时不能只看 `loss` 下降，还要同时观察 `chosen_logp` 与 `rejected_logp`。经典 DPO 退化模式是 **二者同步下降**（只是 `rejected` 掉得更快），导致 margin 变大但模型把概率质量挤到了未见过的 OOD 乱码/重复文本上；常用缓解手段是在 DPO 损失上加一个极小权重的 SFT NLL 正则项（如 `RPO` / `DPO + 0.1 * NLL(y_w)`）。

## 五、Reward Hacking、踩坑与排障表

RLHF 最本质的风险来自 **Goodhart 定律**：奖励模型只是人类真实偏好的代理指标，当策略优化压力过大时，代理分数继续上升但真实质量掉头下降（Over-optimization）。

| 故障现象 | 根因诊断 | 监测指标 | 缓解与修复动作 |
| --- | --- | --- | --- |
| **长度膨胀（Verbosity Bias）** | 标注员与 RM 潜意识偏爱更长、条目更多的回复；DPO 序列求和存在隐性长度偏置 | 平均输出 Token 数随 step 攀升，但人工简洁性评分下降 | 偏好对做长度去偏采样；改用 **SimPO** 或在 RM 中引入长度惩罚项 |
| **谄媚（Sycophancy）** | 标注员更喜欢顺着自己观点说的回答，模型学会附和错误前提 | 反向诱导测试集（用户给错结论时模型是否改口） | 在偏好数据中加入“温和纠正用户错误前提”的正例并设独立 rubric |
| **过度拒答（False Refusal）** | 安全红队负例占比过高，缺乏“含敏感词但无害”的边界正例 | 正常业务误拒率（FRR）飙升 | 补齐成对的 Benign-Adversarial 样本，上线门禁同时卡死 ASR 与 FRR |
| **DPO `chosen` 概率持续崩塌** | $\beta$ 过小、lr 过高，或偏好对 `(y_w, y_l)` 编辑距离过近 | `logp(y_w)` 与 `logp(y_l)` 双双大幅下降 | 降低 lr（常用 `5e-7`–`5e-6`），增大 $\beta$，叠加 `0.05–0.1` 的 NLL 正则 |
| **Reward Hacking（钻空子）** | 策略利用 RM 盲区（重复礼貌套话、堆砌格式符、特殊后缀）骗高分 | RM 分持续走高但 KL 散度爆发、人工抽检崩盘 | 调大 KL 系数 $\beta$，启用早停，定期用新策略采样重训 RM（Iterative RM） |
| **对齐税（Alignment Tax）** | 强约束对齐压损了代码/数学/创意多样性 | MMLU/GSM8K/代码基准回归超 2 分 | 混入通用高质量指令偏好对，控制总训练步数与 KL 预算 |

::: details 面试项目复述模板：端到端偏好对齐上线闭环
1. **问题界定**：SFT 后模型已能完成任务，但线上暴露三类具体缺陷（例如回答冗余、RAG 无依据脑补、拒答边界过紧）。
2. **数据流水线**：从线上 bad case 与专家题库采样多候选回答，按 6 维 rubric（帮助性、事实忠实度、简洁性、格式、安全拒答、引用准确）做 pairwise 标注，剔除标注员分歧样本并严格隔离 held-out 测试集。
3. **训练与约束**：优先用 DPO（LoRA + `beta=0.1` + `0.1*NLL` 正则，lr `1e-6` 量级）；若存在明显分布偏移，再跑 1–2 轮在线采样迭代 DPO。
4. **门禁与监控**：上线前同时校验 pairwise win rate（消除位置/长度偏置的 judge + 人工盲评）、安全攻防集与误拒率、通用基准回归；上线后跟踪人工转接率、点踩率与回复长度分布。
:::

## 六、延伸阅读

- [偏好优化方法全景（DPO 及其变体）](/finetuning/preference-optimization)：IPO / KTO / ORPO / SimPO / 迭代 DPO 对比
- [前沿对齐技术（2025-2026）](/finetuning/frontier-alignment)：GRPO / DAPO / Dr. GRPO / GSPO / RLVR 详解
- [强化学习基础](/advanced/rl-basics)：策略梯度、GAE 与 PPO Clip 原理
- [微调训练工具链实战](/finetuning/training-frameworks)：TRL / LLaMA-Factory / OpenRLHF / verl 实战选型
- [推理模型专题](/advanced/reasoning-models)：RLVR 如何催生自我反思与长思维链
- [模型评估体系](/evaluation/evaluation)：Pairwise Judge 偏置校准与离线门禁设计

## 七、高频面试追问

**Q1：为什么 DPO 能消掉显式奖励模型？配分函数 $Z(x)$ 去哪了？**
在 KL 约束 RL 目标下，最优策略 $\pi^*$ 与奖励函数 $r(x,y)$ 有一一对应的解析关系 $r(x,y) = \beta \log(\pi^*/\pi_{\text{ref}}) + \beta \log Z(x)$。配分函数 $Z(x)$ 只依赖输入提示词 $x$ 而与具体回复 $y$ 无关，因此代入 Bradley-Terry 模型的差值项 $r(x, y_w) - r(x, y_l)$ 时恰好完全抵消。

**Q2：KL 散度惩罚项中的 $\beta$ 调大和调小分别有什么影响？**
$\beta$ 越大，策略被锚定在 $\pi_{\text{ref}}$ 附近越紧，Reward Hacking 与对齐税风险低，但偏好改进幅度小、可能欠拟合；$\beta$ 越小，策略更新越激进，更容易拿到高 RM 分，但更容易语言退化、出现重复或过拟合噪声偏好。DPO 常用 $\beta \in [0.05, 0.2]$，PPO 常配合自适应 KL 控制器动态调整。

**Q3：为什么训练奖励模型必须用两两排序而不是直接预测 1–5 绝对分？**
不同标注员对“3 分和 4 分的界限”理解差异极大，同一标注员在不同批次也会漂移；而给定同一问题的两个回复比较谁更好，人类一致性通常高出 15–25 个百分点。Bradley-Terry 损失只依赖得分差值，天然屏蔽了绝对标尺偏移。

**Q4：DPO 出现 `chosen` 和 `rejected` 的 logp 同时下降，为什么损失还在降？怎么修？**
DPO 损失只看差值 $\log(\pi/\pi_{\text{ref}})(y_w) - \log(\pi/\pi_{\text{ref}})(y_l)$。只要 `rejected` 概率掉得比 `chosen` 更快，差值就会增大、loss 就会下降；但被压出的概率质量会泄漏到未出现在偏好对中的低质量 OOD 序列。修复方式是加上小权重 `NLL(y_w)` 锚定 `chosen` 概率，同时使用 **on-policy 采样** 让 `y_w/y_l` 贴近当前模型分布。

**Q5：离线 DPO 相比在线 PPO / GRPO 的核心劣势是什么？**
离线 DPO 只能在固定静态数据集 `(y_w, y_l)` 上计算梯度，随着 $\pi_\theta$ 偏离数据生成分布，策略自己产生的新错误永远得不到负反馈，也没机会通过探索发现比 `y_w` 更好的解法。尤其是当偏好数据来自另一个更强模型（off-policy）时，退化更明显；因此高质量对齐常先用 `y_w` 做一轮轻量 SFT 或升级为迭代 DPO / 在线 RL。

**Q6：如何区分模型是“真正对齐变安全了”还是“过度拒答变傻了”？**
绝不能只看有害请求拒答率（Attack Defense Rate）。必须配对构建**对抗无害集**（包含敏感词但意图合法的请求，如“如何 kill 掉一个 Linux 僵尸进程”），同时汇报拒答率、误拒率（FRR）和正常任务帮助性胜率，并在 PR 曲面上选取平衡点。

**Q7：如果偏好数据里有 15% 的标注噪声（chosen/rejected 标反），DPO 怎么抗噪？**
标准 DPO 使用硬交叉熵标签，会被错误偏好对拉出极大梯度。工程上有三招：数据侧用多评委交叉过滤掉分歧/微弱 margin 样本；损失侧开启 `label_smoothing`（即 **cDPO**，如 `0.1`）或改用带二次正则的 **IPO**；训练侧限制为 1 个 epoch 防死记噪声。
