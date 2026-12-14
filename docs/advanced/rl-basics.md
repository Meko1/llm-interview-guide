---
title: "强化学习基础（面向 LLM）：MDP、策略梯度、GAE、PPO 与 GRPO 推导"
stageId: l4-mastery
trackRole: deep-dive
order: 248
difficulty: 进阶
readingTime: 28 分钟
updated: "2026-12"
prerequisites:
  - text: 自回归训练与 Causal LM
    link: /basics/autoregressive-training
  - text: RLHF / DPO 对齐
    link: /finetuning/rlhf
  - text: 前沿对齐技术（GRPO / DAPO / RLVR）
    link: /finetuning/frontier-alignment
outcomes:
  - 能够将 LLM 自回归生成精确映射为 MDP 五元组，并解释稀疏末尾奖励与确定性转移带来的特殊性
  - 能够白板推导策略梯度定理（Log-Derivative Trick）以及“减去 Baseline 期望无偏”的数学证明
  - 能够写出 TD 误差与 GAE 广义优势估计公式，并说明 LLM 场景通常取 γ=1 的原因
  - 能够解释 PPO Importance Sampling、Clip 与 KL 惩罚的职责分工，以及向 GRPO/DAPO/Dr. GRPO 的演进
---

# 强化学习基础（面向 LLM）

::: tip 对应主线章节
从端到端工程决策视角把握何时需要进入 DPO / GRPO / RLVR 后训练，请见 **[L4-04 微调与后训练决策](/learn/l4-mastery/04-finetuning-and-adaptation)**。
:::

> **定位与姊妹页分工**：本页聚焦 **LLM 对齐与推理训练背后的 RL 数学基础与白板推导**（MDP、REINFORCE、Baseline 无偏性、GAE、PPO-Clip 边界分析、KL 无偏估计子）。RLHF 工程落地与 DPO 推导见 [RLHF / DPO 对齐](/finetuning/rlhf)；2025–2026 GRPO / DAPO / Dr. GRPO / GSPO 源码对比见 [前沿对齐技术](/finetuning/frontier-alignment)；多轮工具环境 RL 见 [Agentic RL](/advanced/agentic-rl)。

## 一、2025-2026 现状校准：为什么应用/算法岗都要会推策略梯度

过去候选人背一句“PPO 有 4 个模型，DPO 有 2 个模型”就能过关；2025–2026 年随着 **GRPO / DAPO / Dr. GRPO / GSPO / Agentic RL** 成为后训练与推理模型核心，面试官普遍会顺着公式追问：
- “为什么策略梯度是对 $\log \pi$ 求导而不是对 $\pi$ 求导？”
- “PPO 的 Clip 和 KL 惩罚是不是重复了？Schulman `k3` KL 估计子为什么非负？”
- “GRPO 去掉 Critic 到底省了什么、又把什么难题转移到了哪里？”

## 二、把 LLM 生成精确映射为 MDP

强化学习的标准框架是马尔可夫决策过程 $(S, A, P, R, \gamma)$：

| MDP 要素 | 经典控制/游戏（如 Atari） | 单轮 LLM 生成 (Bandit / Token-MDP) | 多轮 Agentic RL |
| --- | --- | --- | --- |
| **状态 $s_t$** | 游戏画面帧 | `prompt + y_{<t}` | `prompt + 历史对话 + 工具观察` |
| **动作 $a_t$** | 上/下/左/右（极小离散） | 选下一个 token（**$|V| \approx 150\text{K}$ 超大离散**） | 生成 token / 发出 tool call |
| **策略 $\pi_\theta(a_t \mid s_t)$** | 小型 CNN/MLP | **LLM 本身的 Softmax 输出分布** | 同左 |
| **状态转移 $P(s_{t+1}\mid s_t, a_t)$** | 可能含随机物理噪声 | **100% 确定性拼接** $s_{t+1} = [s_t, a_t]$ | **工具返回含外部随机性**（非模型 token 须 mask） |
| **奖励 $r_t$** | 密集（每步得分） | **极度稀疏**（仅末尾 EOS 有 1 个标量分） | 稀疏终局 + 可选阶段验证器 |
| **折扣因子 $\gamma$** | `0.99`（防无限期发散） | **通常 `1.0`**（有限长序列，防衰减开头关键思路） | `1.0` 或接近 `1.0` |

> **为什么 LLM 不用 Q-Learning / DQN（Value-Based）？** DQN 需要对所有动作求 $\max_a Q(s, a)$，在 15 万词表 + 数千步序列组合空间中极易发生自举高估发散；而 **LLM 自身天然就是可微参数化策略 $\pi_\theta$**，因此几乎全部采用 **Policy-Based / Actor-Critic** 路线。

## 三、核心白板推导（三大必考公式）

### 3.1 策略梯度定理（REINFORCE & Log-Derivative Trick）

目标为最大化轨迹期望回报 $J(\theta) = \mathbb{E}_{\tau \sim \pi_\theta}[R(\tau)] = \sum_\tau P(\tau;\theta) R(\tau)$。因为采样分布 $P(\tau;\theta)$ 依赖待优化参数 $\theta$，不能直接把梯度塞进期望，需用恒等式 **$\nabla_\theta P = P \nabla_\theta \log P$**：

$$\nabla_\theta J(\theta) = \sum_\tau \nabla_\theta P(\tau;\theta) R(\tau) = \sum_\tau P(\tau;\theta) \nabla_\theta \log P(\tau;\theta) R(\tau) = \mathbb{E}_{\tau \sim \pi_\theta}\!\left[\sum_{t=1}^{T} \nabla_\theta \log \pi_\theta(a_t \mid s_t) \cdot G_t\right]$$

其中初始状态与环境转移概率 $P(s_{t+1}|s_t, a_t)$ 与 $\theta$ 无关，取对数求导后自动消去。这让我们可以**完全不需要知道环境动态方程（Model-Free）**，直接靠采样轨迹做无偏蒙特卡洛梯度估计。

### 3.2 减去 Baseline 为何不改变梯度期望（降方差证明）

REINFORCE 直接乘绝对回报 $G_t$ 方差极大（例如若所有奖励都加 `+100`，坏轨迹也会被正向拉高）。给 $G_t$ 减去任意**仅依赖状态 $s_t$、不依赖当前动作 $a_t$** 的基准 $b(s_t)$：

$$\mathbb{E}_{a_t \sim \pi_\theta}\!\Big[\nabla_\theta \log \pi_\theta(a_t \mid s_t) \cdot b(s_t)\Big] = b(s_t) \sum_{a_t} \pi_\theta(a_t \mid s_t) \frac{\nabla_\theta \pi_\theta(a_t \mid s_t)}{\pi_\theta(a_t \mid s_t)} = b(s_t) \nabla_\theta \underbrace{\sum_{a_t} \pi_\theta(a_t \mid s_t)}_{= 1} = 0$$

令 $b(s_t) = V(s_t)$，权重即变为**优势函数（Advantage）** $A(s_t, a_t) = Q(s_t, a_t) - V(s_t)$：“这个 token 相比当前前缀的平均预期好多少”。
- **PPO** 用独立神经网络 **Critic $V_\psi(s_t)$** 估计 $b(s_t)$；
- **RLOO（Leave-One-Out）** 用同组其余 $G-1$ 条样本平均奖励当 $b(s)$；
- **GRPO / Dr. GRPO** 用同组 $G$ 条样本平均奖励当 $b(s)$。

### 3.3 GAE（广义优势估计）—— 偏差与方差的平滑旋钮

定义单步 TD 残差 $\delta_t = r_t + \gamma V(s_{t+1}) - V(s_t)$，**GAE($\gamma, \lambda$)** 对多步 TD 残差做指数加权平均：

$$\hat{A}_t^{\text{GAE}} = \sum_{l=0}^{T-t-1} (\gamma \lambda)^l \, \delta_{t+l}$$

- **$\lambda = 0$**：$\hat{A}_t = \delta_t$（纯 1 步 TD，**低方差、高偏差**，高度依赖 Critic 准度）；
- **$\lambda = 1$**：$\hat{A}_t = G_t - V(s_t)$（纯蒙特卡洛回报，**无偏、高方差**）；
- **LLM PPO 常用**：$\gamma = 1.0, \; \lambda = 0.95$（或长思维链 VAPO 场景自适应调高至 `0.99–1.0`）。

## 四、PPO-Clip 边界分析与 KL 估计子

为了对同一批 rollout 数据复用更新多个 mini-epoch，引入**重要性采样（Importance Sampling）**比率 $\rho_t(\theta) = \frac{\pi_\theta(a_t \mid s_t)}{\pi_{\theta_{\text{old}}}(a_t \mid s_t)}$，并用 **Clip** 构造悲观下界目标：

$$L^{\text{CLIP}}(\theta) = \mathbb{E}_t\!\Big[\min\!\big(\rho_t(\theta)\hat{A}_t,\; \text{clip}(\rho_t(\theta), 1-\varepsilon, 1+\varepsilon)\hat{A}_t\big)\Big]$$

| 优势 $\hat{A}_t$ 符号 | 比率 $\rho_t(\theta)$ 区间 | `min` 生效项 | 梯度 $\nabla_\theta L^{\text{CLIP}}$ | 直觉含义 |
| --- | --- | --- | --- | --- |
| **$\hat{A}_t > 0$（好动作）** | $\rho_t \le 1 + \varepsilon$ | $\rho_t \hat{A}_t$ | 非零（继续拉高概率） | 尚未超步幅，正常强化 |
| **$\hat{A}_t > 0$（好动作）** | $\rho_t > 1 + \varepsilon$ | $(1+\varepsilon)\hat{A}_t$ | **0（截断）** | 涨够了，防止单步过猛崩盘 |
| **$\hat{A}_t < 0$（坏动作）** | $\rho_t \ge 1 - \varepsilon$ | $\rho_t \hat{A}_t$ | 非零（继续压低概率） | 尚未超步幅，正常抑制 |
| **$\hat{A}_t < 0$（坏动作）** | $\rho_t < 1 - \varepsilon$ | $(1-\varepsilon)\hat{A}_t$ | **0（截断）** | 压够了，防止概率塌成 0 |

**注意**：当 $\hat{A}_t > 0$ 且 $\rho_t < 1 - \varepsilon$（好动作概率反被其他样本误伤压低了）时，**`min` 不会截断**，依然保留梯度把它拉回来。

### Schulman `k1` vs `k3` KL 散度估计子（高频加分题）

设 $r = \frac{\pi_{\text{ref}}(y|x)}{\pi_\theta(y|x)}$（注意分子是 ref，即 $\log r = \log \pi_{\text{ref}} - \log \pi_\theta$）：
- **`k1` 估计子**：$-\log r = \log \frac{\pi_\theta}{\pi_{\text{ref}}}$。期望无偏等于 $\mathbb{D}_{\text{KL}}(\pi_\theta \| \pi_{\text{ref}})$，但**单样本可正可负、方差大**。
- **`k3` 估计子（GRPO 采用）**：$(r - 1) - \log r$。由不等式 $e^u - 1 \ge u$ 保证**逐样本严格非负（$\ge 0$）**，且期望同样无偏等于 KL 散度、**方差远低于 `k1`**。

## 五、可运行 Python 验证：GAE 计算、Baseline 降方差与 `k3` KL 估计

```python
import math
import random

def compute_gae(
    rewards: list[float], values: list[float], gamma: float = 1.0, lam: float = 0.95
) -> list[float]:
    """标准反向递推计算 GAE 优势值（values 长度为 T+1，末尾 bootstrap 为 0）。"""
    T = len(rewards)
    adv = [0.0] * T
    gae = 0.0
    for t in reversed(range(T)):
        delta = rewards[t] + gamma * values[t + 1] - values[t]
        gae = delta + gamma * lam * gae
        adv[t] = round(gae, 5)
    return adv

def compare_kl_estimators(p: float, q: float, n: int = 50_000, seed: int = 42) -> dict[str, float]:
    """伯努利分布下对比 KL(p || q) 真值与 k1 / k3 蒙特卡洛估计的均值和方差。"""
    rng = random.Random(seed)
    true_kl = p * math.log(p / q) + (1 - p) * math.log((1 - p) / (1 - q))
    k1_vals, k3_vals = [], []
    for _ in range(n):
        x = 1 if rng.random() < p else 0
        px = p if x == 1 else (1 - p)
        qx = q if x == 1 else (1 - q)
        log_r = math.log(qx / px)
        r = qx / px
        k1_vals.append(-log_r)
        k3_vals.append((r - 1.0) - log_r)
    var = lambda xs: sum((v - sum(xs)/len(xs))**2 for v in xs) / len(xs)
    return {
        "true_kl": round(true_kl, 5),
        "k1_mean": round(sum(k1_vals)/n, 5), "k1_var": round(var(k1_vals), 5),
        "k3_mean": round(sum(k3_vals)/n, 5), "k3_var": round(var(k3_vals), 5),
    }

# 1. LLM 稀疏末尾奖励示例（5 个 token，仅末尾获得 r=1.0）
print("GAE (lam=0.95):", compute_gae([0, 0, 0, 0, 1.0], [0.2, 0.3, 0.5, 0.6, 0.8, 0.0]))
# 2. k1 vs k3 方差对比（p=0.65, q=0.50）
print("KL estimators :", compare_kl_estimators(0.65, 0.50))
```

## 六、从 PPO 到 2025–2026 GRPO 家族谱系速查

| 算法 | Baseline / 优势方式 | Critic 模型 | 关键改动与适用定位 |
| --- | --- | --- | --- |
| **REINFORCE++ / RLOO** | 留一均值 / batch 均值 | 无 | 极简无 Critic 强基线 |
| **PPO** | Critic + GAE | 有 | 通用 RLHF 与高单步成本环境 |
| **GRPO** | `(r_i - mean) / std` | 无 | 省 Critic 显存，DeepSeek-R1 核心 |
| **DAPO** | 过滤全 0/全 1 组 | 无 | Clip-Higher + 动态采样 + Token 级 Loss + 超长软惩罚 |
| **Dr. GRPO** | **`r_i - mean`（无 std）** | 无 | 除以固定常数消除**错题长度膨胀**与**难度方差放大**偏置 |
| **GSPO** | 组内相对优势 | 无 | **序列级**几何平均重要性采样，稳定 MoE 在线 RL |
| **VAPO** | 增强 Critic + 长度自适应 GAE | 有 | 极长思维链低方差高上限 |

## 七、延伸阅读

- [RLHF / DPO 对齐](/finetuning/rlhf)：PPO 四模型显存账本与 DPO 闭式推导
- [前沿对齐技术](/finetuning/frontier-alignment)：GRPO / DAPO / Dr. GRPO / GSPO 完整 PyTorch 损失实现
- [Agentic RL 专题](/advanced/agentic-rl)：把单轮 RL 扩展到多轮环境/工具交互
- [推理模型与慢思考](/advanced/reasoning-models)：RLVR 如何塑造长思维链

## 八、高频面试追问

**Q1：PPO 的 Clip 和 KL 惩罚看起来都在限制“别改太大”，它们重复吗？**
完全不重复，**锚点与时间尺度不同**：
- **Clip** 锚定的是**本轮采样时的旧策略 $\pi_{\theta_{\text{old}}}$**，限制单次迭代内 multi-epoch 更新的步长，保证重要性采样不失真（管“**每一步别迈太大**”）；
- **KL 惩罚** 锚定的是**训练开始前冻结的参考模型 $\pi_{\text{ref}}$**，约束几千步累计后的总分布偏移，防止语言退化与 Reward Hacking（管“**走再多步也别离家太远**”）。

**Q2：为什么说 DPO 严格来说不是在线强化学习？**
DPO 没有在线 `rollout 采样 -> 环境/RM 实时反馈 -> 策略更新` 的闭环探索过程；它利用最优策略的解析解消掉显式 RM，把问题转化为**在静态离线偏好数据集上的二分类监督学习**。虽然训练极稳，但无法主动探索数据集之外的新解法，也容易遭遇 off-policy 分布偏移。

**Q3：为什么在 LLM 的 PPO 里，即使训练 SFT 模型很稳，一开 RL 的前 50 步也经常震荡？**
常见元凶是 **Critic 冷启动不准**。Actor 继承了 SFT 权重已经很强，但 Critic 的标量价值头（Value Head）是随机初始化的（即便主干用 RM 初始化，RM 也只在末尾 token 训过，对中间 token 的预期回报一无所知）。前几十步乱估的 $V(s_t)$ 会算出噪声极大的优势 $\hat{A}_t$ 带偏 Actor。工程惯例是**先冻结 Actor，单独预热（Warmup）Critic 若干步**。

**Q4：RLOO（REINFORCE Leave-One-Out）和 GRPO 的组内均值 Baseline 有什么微小差别？**
GRPO 减的是包含自身 $r_i$ 在内的全组均值 $\frac{1}{G}\sum_{j=1}^G r_j$（再除以 std）；**RLOO** 减的是**排除自身后的其余 $G-1$ 条均值** $\frac{1}{G-1}\sum_{j \neq i} r_j$。因为排除自身后 baseline 与当前动作 $a_i$ 严格条件独立，RLOO 的梯度估计在数学上**严格无偏**（且当 $G$ 较小时差异更明显，实际上 $r_i - \bar{r}_{-i} = \frac{G}{G-1}(r_i - \bar{r})$）。

**Q5：为什么多轮 Agentic RL 中，必须把工具返回（`observation`）的 Token 掩码掉不算策略梯度？**
工具返回文本是由**外部环境**（数据库、编译器、网页）生成的，对应 MDP 中的**状态转移 $P(s_{t+1}|s_t, a_t)$** 而非模型策略 $\pi_\theta(a_t|s_t)$。如果误把它纳入 $\nabla \log \pi_\theta$，策略梯度会在成功轨迹里“强迫模型去模仿编译器输出格式”、在失败轨迹里“惩罚报错堆栈词汇”，彻底破坏梯度无偏性与语言分布。
