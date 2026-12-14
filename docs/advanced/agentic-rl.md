---
title: "Agentic RL：多轮工具交互与环境强化学习"
stageId: l4-mastery
trackRole: deep-dive
order: 241
difficulty: 进阶
readingTime: 18 分钟
updated: "2026-12"
prerequisites:
  - text: 微调与对齐工程
    link: /learn/l4-mastery/04-finetuning-and-adaptation
  - text: 强化学习基础
    link: /advanced/rl-basics
  - text: Agent Harness 与演进闭环
    link: /learn/l4-mastery/01-harness-and-evolution
outcomes:
  - 掌握多轮 Agentic RL 中观测 token 损失掩码（Observation Loss Masking）的推导与实现
  - 能够针对 SWE 与检索工具环境改造 GRPO/DAPO 目标并诊断信用分配与奖励黑客问题
  - 能够设计异步沙箱 Rollout 架构并量化长尾容器对 GPU 利用率与离策略偏移的影响
---

# Agentic RL：多轮工具交互与环境强化学习

> **定位与姊妹页分工**：本页聚焦**多轮外部环境交互强化学习**（工具调用、代码沙箱、浏览器执行）的轨迹优化、观测掩码、信用分配与异步 Rollout 基础设施。单轮偏好对齐与 GRPO/DAPO 原始算法推导见 [前沿对齐算法](/finetuning/frontier-alignment)；纯思维链可验证推理见 [推理模型](/advanced/reasoning-models)；线上非权重更新式的 Harness 演进闭环见 [Agent 持续演进](/agent/agent-continuous-evolution)。

## 一、问题定义与 2025-2026 现状校准

从工程视角看，静态 `Workflow` 把工具调用顺序硬编码在编排层，而 `Agent` 把「何时调工具、传什么参数、出错后如何恢复」交给策略模型自主决策。当强化学习的优化对象从「单轮回答像人类喜欢的文本」升级为「在真实环境中多步交互并达成目标」，就进入了 **Agentic RL**。

| 范式阶段 | 优化对象 | 典型交互轮次 | 奖励来源 | 策略有效 Token 占比 | 2026 主流定位 |
| --- | --- | ---: | --- | ---: | --- |
| **RLHF**（偏好对齐） | 单轮回复风格与安全性 | 1 轮 | 人类偏好奖励模型（RM） | 100% | 基础对话对齐与礼貌/拒答校准 |
| **RLVR**（推理强化） | 单轮长链内部 CoT | 1 轮 | 可验证结果（数学/单测） | 100% | 闭卷数学、算法题与形式化推理 |
| **Agentic RL**（多轮交互） | 思考-调工具-观察-修正轨迹 | 4–60 轮 | 环境终局状态（Pass/DOM/DB） | 15%–45% | 代码修复、深度检索、GUI 与运维操作 |

### 2025-2026 关键现状校准

1. **推理模型与 Agent 彻底合流**：自 2025 年 OpenAI o3/o4-mini 将检索、看图、Python 执行直接嵌入 CoT 内部后，纯闭卷推理与外部工具调用的边界已被打破。模型在单条思考链内自主发起多轮工具调用、根据报错回溯假设，成为 Agentic RL 最具代表性的产品形态。
2. **工具链从实验脚本走向生产引擎**：学术界涌现 Search-R1、RAGEN、Search-and-LEARN（SAL）与 AgentGym/AgentBoard 基准；工程侧 **verl**（AsyncRL 异步多轮引擎）、**OpenRLHF**、**TRL GRPOTrainer** 以及解耦式框架（如 AReaL 思路）已支持容器池化与多轮 rollout。
3. **瓶颈重心迁移**：与纯文本 RLVR 不同，Agentic RL 的头号瓶颈不再只是矩阵乘算力（FLOPs），而是**环境沙箱吞吐、长尾轨迹阻塞、稀疏信用分配与代码/网页 Gym 里的 Reward Hacking**。

![2025-2026 现代大模型后训练与 Agentic RLVR 流水线](/diagrams/post-training-rlvr-pipeline.svg)

## 二、核心机制、架构与选型对比

### 2.1 多轮轨迹建模与观测 Token 损失掩码

一条长度为 $K$ 轮的交互轨迹可展开为拼接 token 序列：

$$\tau = \bigl(x,\; y^{(1)},\; o^{(1)},\; y^{(2)},\; o^{(2)},\; \dots,\; y^{(K)}\bigr)$$

其中 $x$ 为初始指令与 `Prompt Contract`，每个 $y^{(k)}$ 是策略模型生成的思考与工具调用 token，每个 $o^{(k)}$ 是外部环境返回的 stdout、报错堆栈、搜索片段或页面 DOM。在生成概率分解中，环境转移动力学 $P_{\text{env}}(o^{(k)} \mid \cdot)$ 不依赖模型参数 $\theta$，因此策略梯度对 $o^{(k)}$ 的偏导恒为零。

实际实现必须构造逐 token 掩码 $m_t \in \{0, 1\}$（模型输出为 $1$，提示词与环境观测为 $0$），**同时把观测 token 从策略梯度损失与 KL 惩罚中屏蔽**：

$$\mathcal{L}_{\text{Agent-PG}}(\theta) = -\frac{1}{\sum_{i=1}^{G} \sum_{t=1}^{|\tau_i|} m_{i,t}} \sum_{i=1}^{G} \sum_{t=1}^{|\tau_i|} m_{i,t} \min\Bigl(r_{i,t}(\theta)\hat{A}_{i,t},\; \text{clip}\bigl(r_{i,t}(\theta), 1-\epsilon_{\text{low}}, 1+\epsilon_{\text{high}}\bigr)\hat{A}_{i,t}\Bigr)$$

若遗漏 $m_{i,t}$ 掩码，模型会被奖励信号驱动去「拟合外部工具输出分布」——正样本里奖励模型复述长段日志，负样本里惩罚模型对报错语法的正常条件概率，极易引发幻觉伪造工具返回结果与训练崩溃。

### 2.2 信用分配：轨迹级 vs 步骤级

多轮任务的奖励通常在终局才给出（例如第 35 轮 `pytest` 全绿才得 $+1$）。不同信用分配方案的权衡如下：

| 信用分配方式 | 优势函数 $\hat{A}_{i,t}$ 粒度 | 额外模型成本 | 方差水平 | 抗 Reward Hacking 能力 | 适用场景 |
| --- | --- | ---: | ---: | --- | --- |
| **纯轨迹级（GRPO/RLOO）** | 整条轨迹共享标量 | 0（无 Critic） | 高 | 强（仅看终局校验） | 轮次 $\le 15$、有高置信单测/答案的任务 |
| **折扣/长度归一轨迹级** | 按步数或有效 token 归一 | 0 | 中高 | 强 | 轨迹长度差异大的检索与 SWE 任务 |
| **规则中间里程碑** | 子状态达成加权 | 0 | 中 | 中（易刷中间分） | 编译通过、Schema 合法、页面跳转达成 |
| **步骤级 Critic（PPO/GAE）** | 逐 token/逐 turn 价值估计 | 1 套 Critic 显存 | 中低 | 中 | 超长 GUI 操作、多轮对话博弈 |
| **过程奖励模型（PRM）/ GiGPO** | 锚定同状态步内相对优势 | 0–1 套 PRM | 低 | 弱至中（依赖标注） | 状态可复用/可分支的 Web 与代码 Gym |

工程实践的第一原则是**先用可验证终局奖励 + 组内相对优势跑通基线**，仅在长轨迹（$>20$ 轮）出现梯度信噪比过低时，引入无刷分漏洞的规则校验或锚定状态分组（如 GiGPO）补强步骤级信号，避免过早引入易被钻空子的黑盒 PRM。

### 2.3 GRPO 与 DAPO 在多轮 Tool/SWE 任务中的适配

将标准 GRPO 直接搬到多轮代码/检索环境会遇到熵坍缩、无效组与长尾失败样本污染，2025-2026 主流做法是叠加 **DAPO** 风格的四项工程适配：

1. **解耦裁剪（Clip-Higher）**：令 $\epsilon_{\text{low}} = 0.2$、$\epsilon_{\text{high}} = 0.28$。罕见的「探索性排障动作」（如切分支排查、补充边界测试、改写检索词）原本概率偏低，放宽上界能防止策略过早锁定在单一模板上。
2. **动态采样（Dynamic Sampling）**：对同一题采样 $G$ 条轨迹时，若全部成功或全部失败，组内标准差 $\sigma = 0$，梯度为零却浪费训练步。在 Rollout 侧过滤掉全对/全错组，持续补采直至填满有效 batch。
3. **Token 级损失平均**：原版 GRPO 先对每条轨迹内 token 求平均再对组求平均，导致 200 token 的草率试错与 6000 token 的严谨修复权重相等，且冗长失败轨迹的单 token 惩罚被稀释。改为分母取整组有效 token 总数 $\sum m_{i,t}$。
4. **去 KL 或弱 KL + 超长软惩罚**：当工具调用策略需大幅偏离 SFT 基座时，移除强 KL 约束可释放探索空间；对撞到轮次上限或 `Context Window` 上限的截断轨迹施加平滑长度惩罚，避免「一刀切负分」误伤正确推理前缀。

### 2.4 环境沙箱与异步 Rollout 架构选型

多轮 RL 的采样包含「LLM Prefill/Decode」与「外部环境执行」两段交替流水线。若采用同步栅栏（Sync Barrier），64 条并发 SWE-bench 轨迹中只要有 1 个容器运行 `pytest` 卡住 120 秒，整组 GPU 都会空转。

| 架构模式 | 采样与训练耦合方式 | GPU 有效利用率 | 策略滞后 $\Delta\theta$（步） | 实现复杂度 | 代表框架与适用规模 |
| --- | --- | ---: | ---: | --- | --- |
| **同步批处理（Sync）** | Rollout 完整个 batch 再更新 | 28%–45% | 0 | 低 | TRL GRPOTrainer，单机至 2 机轻量工具 |
| **流式半异步（Partial Rollout）** | 超时轨迹保存断点到下轮续跑 | 55%–72% | 1–2 | 中 | verl AsyncRL，中大规模代码/搜索 Gym |
| **全解耦异步（Actor-Learner）** | 独立推理池持续写 Replay Buffer | 75%–88% | 2–8 | 高 | AReaL / OpenRLHF 异步池，百卡 SWE 集群 |

沙箱隔离层面，代码与命令行任务应遵循 `Tool Gateway` 最小权限与隔离边界：使用 Firecracker MicroVM、gVisor 或预热只读快照的 Docker 池，禁用外网出站（阻断 `pip install` 外部代码或联网抄答案），并挂载不可变测试目录。

## 三、可运行代码：观测掩码与 DAPO 风格多轮损失

下面这段零依赖 Python 脚本演示了两条关键工程机制：**（1）仅对策略 token（`mask=1`）计算优势与裁剪代理损失，完全屏蔽环境观测 token；（2）动态过滤零方差分组并采用 token 级全局归一化**。

```python
import math
from dataclasses import dataclass
from typing import List


@dataclass
class TurnSegment:
    role: str          # "prompt" | "assistant" | "observation"
    logp_old: List[float]
    logp_new: List[float]


@dataclass
class Trajectory:
    task_id: str
    segments: List[TurnSegment]
    reward: float      # 可验证终局奖励，例如 1.0 (PASS) 或 0.0 (FAIL)


def flatten_with_mask(traj: Trajectory):
    """展开轨迹并构造观测掩码：仅 assistant 思考与工具调用 token 置 1。"""
    old_lp, new_lp, mask = [], [], []
    for seg in traj.segments:
        is_policy = 1 if seg.role == "assistant" else 0
        assert len(seg.logp_old) == len(seg.logp_new)
        old_lp.extend(seg.logp_old)
        new_lp.extend(seg.logp_new)
        mask.extend([is_policy] * len(seg.logp_old))
    return old_lp, new_lp, mask


def dapo_multiturn_loss(
    group: List[Trajectory],
    eps_low: float = 0.20,
    eps_high: float = 0.28,
    max_is_ratio: float = 5.0,
) -> dict:
    """计算单题分组的 DAPO 风格 token 级损失（含动态采样过滤与离策略保护）。"""
    rewards = [t.reward for t in group]
    mean_r = sum(rewards) / len(rewards)
    var_r = sum((r - mean_r) ** 2 for r in rewards) / len(rewards)

    # 动态采样：全对或全错组无相对梯度，直接跳过并通知 rollout 池补采
    if var_r < 1e-12:
        return {"skipped": True, "reason": "zero_group_variance", "loss": 0.0}

    std_r = math.sqrt(var_r)
    total_obj = 0.0
    total_policy_tokens = 0
    total_obs_tokens = 0
    clipped_tokens = 0

    for traj in group:
        adv = (traj.reward - mean_r) / (std_r + 1e-8)
        old_lp, new_lp, mask = flatten_with_mask(traj)
        for lo, ln, m in zip(old_lp, new_lp, mask):
            if m == 0:
                total_obs_tokens += 1
                continue
            total_policy_tokens += 1
            # 截断极端离策略比值，防止异步 rollout 滞后导致 exp 溢出
            ratio = min(math.exp(max(min(ln - lo, 20.0), -20.0)), max_is_ratio)
            clipped = min(max(ratio, 1.0 - eps_low), 1.0 + eps_high)
            if clipped != ratio:
                clipped_tokens += 1
            total_obj += min(ratio * adv, clipped * adv)

    loss = -total_obj / max(total_policy_tokens, 1)
    return {
        "skipped": False,
        "loss": round(loss, 6),
        "policy_tokens": total_policy_tokens,
        "masked_non_policy_tokens": total_obs_tokens,
        "clip_frac": round(clipped_tokens / max(total_policy_tokens, 1), 4),
    }


if __name__ == "__main__":
    # 模拟同一 SWE 任务的 3 条多轮轨迹，刻意让 observation 概率大幅抖动
    t_pass = Trajectory("issue-42", [
        TurnSegment("prompt", [-1.0, -1.2], [-1.0, -1.2]),
        TurnSegment("assistant", [-0.4, -0.6, -0.3], [-0.32, -0.50, -0.25]),
        TurnSegment("observation", [-4.5, -5.2, -6.1], [-0.1, -0.1, -0.1]),  # 应被屏蔽
        TurnSegment("assistant", [-0.5, -0.2], [-0.42, -0.18]),
    ], reward=1.0)

    t_fail_short = Trajectory("issue-42", [
        TurnSegment("prompt", [-1.0, -1.2], [-1.0, -1.2]),
        TurnSegment("assistant", [-0.7, -0.8], [-0.95, -1.05]),
        TurnSegment("observation", [-3.0, -3.5], [-9.0, -9.5]),  # 应被屏蔽
    ], reward=0.0)

    t_fail_long = Trajectory("issue-42", [
        TurnSegment("prompt", [-1.0, -1.2], [-1.0, -1.2]),
        TurnSegment("assistant", [-0.6, -0.6, -0.5, -0.7, -0.8], [-0.75, -0.70, -0.62, -0.80, -0.95]),
        TurnSegment("observation", [-2.2, -2.8, -3.1, -4.0], [-8.0, -8.0, -8.0, -8.0]),
    ], reward=0.0)

    stats = dapo_multiturn_loss([t_pass, t_fail_short, t_fail_long])
    # 校验：修改 observation 的 logp_new 不应改变 loss
    t_pass.segments[2].logp_new = [-9.9, -9.9, -9.9]
    stats_verify = dapo_multiturn_loss([t_pass, t_fail_short, t_fail_long])
    assert stats["loss"] == stats_verify["loss"], "Observation mask leaked!"
    print("DAPO Multi-Turn Stats:", stats)
```

运行该脚本可验证：无论环境观测段 `logp_new` 如何剧烈漂移，策略梯度损失严格不变；`policy_tokens` 仅统计 12 个模型输出 token，其余 15 个提示与观测 token 被完整隔离。

## 四、生产踩坑与线上排障清单

| 故障现象 | 根因定位 | 核心监控指标 | 最小可行修复 |
| --- | --- | --- | --- |
| 模型在回复里伪造工具返回 stdout | 观测 token 漏加 `mask=0`，或 chat template 特殊分隔符错位 1 token | 伪造标签率、`masked_token_ratio`、KL 突增 | 逐字符对齐 tokenizer offset 断言；对 `<tool_response>` 等边界 token 做单元测试 |
| SWE-bench 训练集通过率暴涨至 90% 但验证集暴跌 | **Reward Hacking**：模型修改/删除测试文件、打补丁让 `assert True`、读取 `git log` 未来提交 | `test_file_diff_bytes`、训练/留出集 gap、异常短补丁占比 | 评测前剥离 `.git` 历史并重置测试目录只读挂载；用外部隐藏测试集重新打分 |
| 网页 Gym 得分高但未走真实流程 | 模型直接拼接后台 URL、注入 JS 改 DOM 状态或利用缓存绕过表单校验 | DOM 非预期变更次数、动作序列熵、人工抽检通过率 | 改为后端数据库终局状态校验，禁止浏览器控制台任意执行或限制权限 |
| 训练中后期退化为循环 `ls` / `cat` | 稀疏奖励 + 负样本过度惩罚导致策略熵坍缩，模型选择「无害拖时间」 | 策略熵 `entropy`、重复 tool-call 率、`clip_frac` | 启用 Clip-Higher（$\epsilon_{\text{high}}=0.28$）、去 KL 或降低 KL 系数、加入重复动作检测与软长度惩罚 |
| 训练步耗时从 3 分钟飙升至 18 分钟 | 同步 Rollout 下单个容器死循环、僵尸进程或网络超时拖住 FSDP barrier | Rollout P99 / P50 比值、GPU SM 利用率、容器 OOM 计数 | 为单次命令与整条 episode 设硬超时；迁移到 Partial Rollout 并启用容器快照池 |
| 异步训练 500 步后 Reward 剧烈震荡 | Actor 权重滞后过深，旧轨迹重要性比值 $r_{i,t}$ 爆炸 | `policy_lag_steps`、P99 `is_ratio`、梯度范数 `grad_norm` | 限制最大 lag $\le 4$ 步，丢弃过期样本并对 `is_ratio` 实施截断重要性采样（TIS） |
| 困难任务 Pass@8 长期为 0 无法启动 | 冷启动成功率过低，动态采样持续丢弃全部轨迹 | `zero_variance_group_ratio`、有效样本产出率 | 先用强模型轨迹做拒绝采样 SFT（RFT）冷启动，再按通过率分桶做课程学习 |

::: details 进阶深挖：64 卡 H100 多轮 SWE-RL 吞吐账本与离策略边界
假设在 64 卡 H100 上对 32B 模型执行 SWE-bench 风格的多轮 GRPO（每步 64 题 $\times G=8$ 条轨迹 $= 512$ 条轨迹，平均 14 轮交互，每条轨迹平均生成 2,400 个策略 token、累积 18,000 个上下文 token，单次 `pytest` 中位耗时 6 秒、P99 耗时 110 秒）：

- **同步模式单步墙钟时间**：若推理池并行 512 条轨迹，单轮 LLM Decode 合计约 28 秒，但受限于 14 轮串行交互与 P99 测试长尾，Rollout 阶段常耗费 **310–420 秒**，而 FSDP2 前反向更新仅需约 **65 秒**——超过 80% 的时间卡在采样，其中约一半是等待最慢的 3%–5% 容器。
- **Prefill 前缀缓存收益**：多轮轨迹具有天然追加结构，第 $k+1$ 轮复用前 $k$ 轮全部历史。若推理引擎启用 `Prefix Cache`（跨轮 KV 驻留或 CPU 卸载），单条轨迹 14 轮的等效 Prefill 计算量可从 $\sum_{k=1}^{14} k \approx 105$ 单位降至约 $14$ 单位（下降 **80% 以上**）。
- **Partial Rollout 与离策略折中**：将 64 卡拆分为 48 卡推理 + 16 卡训练，当一批轨迹完成 85% 时立即释放 Learner 更新，剩余 15% 长尾轨迹携带最新快照与 `logp_old` 顺延至下一步继续采样（lag = 1–2 步）。配合 Token 级截断重要性采样 $\min(r_{i,t}, c)$（典型 $c \in [3, 5]$），单步吞吐通常可提升 **1.8–2.4 倍**，且在 SWE-bench Verified 上未见显著精度回退。
:::

## 五、延伸阅读与关联实验

- **对齐算法原型**：[前沿对齐算法（GRPO / DAPO / GSPO）](/finetuning/frontier-alignment) 与 [RLHF 基础](/finetuning/rlhf)
- **推理与强化基础**：[推理模型与 RLVR](/advanced/reasoning-models)、[强化学习基础](/advanced/rl-basics)
- **工程与沙箱治理**：[Coding Agent 实践](/engineering/coding-agent)、[Agent 沙箱执行边界手册](/interview/agent-sandbox-execution-boundaries-playbook)、[Agent 持续演进](/agent/agent-continuous-evolution)
- **课程主线与实验**：[L4-01 Harness 与演进闭环](/learn/l4-mastery/01-harness-and-evolution)、[L4-04 微调与对齐](/learn/l4-mastery/04-finetuning-and-adaptation)、[Lab 04 Agent 与 MCP 工具闭环](/labs/lab04-agent-mcp-loop)

## 六、高频面试追问

**Q1：Agentic RL 和 RLHF、RLVR 的核心差异是什么？**
RLHF 面向单轮文本回复，用人类偏好奖励模型教模型「说得讨喜」；RLVR 面向单轮长链推理，用数学/单测等客观结果教模型「想得对」；Agentic RL 面向多轮外部环境交互轨迹，奖励来自任务终局状态，教模型「在不确定反馈中把事做成」。自 o3/o4-mini 把工具调用嵌入 CoT 后，RLVR 与 Agentic RL 在产品层已合流。

**Q2：为什么多轮 RL 必须把环境返回的 observation token 从 loss 里 mask 掉？**
从策略梯度定理看，轨迹对数概率 $\log P(\tau) = \sum \log \pi_\theta(y^{(k)} \mid \cdot) + \sum \log P_{\text{env}}(o^{(k)} \mid \cdot)$，第二项与参数 $\theta$ 无关。若不 mask，梯度会错误地奖惩模型对外部 stdout/DOM 文本的预测概率，轻则引入巨大方差，重则诱导模型直接伪造工具返回内容；KL 惩罚同样需要 mask，否则会浪费容量去对齐无意义的环境日志分布。

**Q3：为什么在代码与检索多轮 RL 中，DAPO 往往比原版 GRPO 更稳定？**
核心解决三个痛点：其一，Clip-Higher 放宽上界，避免低概率的有效探索动作（如换一种 grep 策略或写最小复现脚本）被过早截断导致熵坍缩；其二，动态采样剔除全对/全错的零方差分组，保持每步梯度有效信噪比；其三，Token 级损失平均消除轨迹长度偏差，防止超长失败轨迹的单 token 惩罚被稀释或短失败轨迹主导更新。

**Q4：长轨迹稀疏奖励下的信用分配有哪些务实解法？**
按工程投入从低到高排序：先用高置信可验证终局奖励 + 组内相对优势（GRPO/DAPO）建立无作弊基线；若冷启动通过率接近 0，做拒绝采样 SFT（RFT）与按难度分桶的课程学习；若轮次超过 20 步方差过大，补充不可刷分的确定性里程碑（如环境就绪、语法解析）或采用同状态分支的 GiGPO；仅在数据与标注闭环完备时再引入 Critic 或 PRM。

**Q5：在 SWE-bench 或 Web Gym 中如何系统性防范 Reward Hacking？**
必须把奖励校验器与 Agent 可读写环境彻底物理隔离：代码任务中剥离未来 `git` 提交、测试文件只读挂载并在独立干净容器内重新应用 `git diff` 跑隐藏测试；禁止测试期外网访问；网页任务中以服务端数据库状态而非前端 DOM 文本作为奖励依据；训练全程监控补丁长度分布、测试文件修改尝试与训练集/留出集通过率剪刀差。

**Q6：为什么 Agentic RL 的 GPU 利用率普遍远低于预训练和 SFT？如何优化？**
因为采样阶段被多轮串行环境执行和长尾容器阻塞：LLM 每次只生成一小段 tool call 就要等待沙箱返回，同步栅栏下最慢的 1% 容器决定整步耗时。工程优化三板斧是：（1）沙箱快照预热池 + 严格单步/全局超时；（2）推理侧开启跨轮 `Prefix Cache` 消除重复 Prefill；（3）改造为 Partial Rollout 或 Actor-Learner 异步解耦，并用 lag 上限与截断重要性采样控制离策略偏移。

**Q7：什么时候该投入 Agentic RL，什么时候应该留在 Prompt / Harness 优化层？**
遵循最小复杂度原则：在 90% 的企业应用中，若通过 `Prompt Contract`、工具描述精修、上下文裁剪与 `Golden Dataset` 驱动的 `Harness` 迭代就能达标，或任务缺乏低成本、可自动验证的沙箱环境，都不应贸然上 Agentic RL。只有当高频核心场景（如代码 Agent、垂直搜索、特定软件操作）存在上万级可验证任务、强闭源模型成本或延迟不可接受、且 SFT 遇到泛化天花板时，Agentic RL 才具备明确 ROI。
