---
title: "推理时算力扩展（Test-Time Scaling）：三条路线、Verifier 与 Compute-Optimal"
stageId: l4-mastery
trackRole: deep-dive
order: 196
difficulty: 进阶
readingTime: 26 分钟
updated: "2026-12"
prerequisites:
  - text: 推理模型与慢思考
    link: /advanced/reasoning-models
  - text: 推理类提示（CoT 全家桶）
    link: /prompt/cot-reasoning
  - text: 投机解码详解
    link: /inference/speculative-decoding
outcomes:
  - 能够拆解推理时算力扩展的三条主线（垂直深化、水平并行、树/图搜索）及其延迟与 FLOPs 权衡
  - 能够定量对比规则验证器、ORM、PRM 与生成式验证器（GenRM）的能力天花板与标注成本
  - 能够准确复述 Snell et al. Compute-Optimal 结论：按题目难度动态分配推理时算力 vs 扩大预训练参数
  - 能够设计结合 Prefix Caching、Adaptive Early Stopping 与难度路由的服务侧扩展方案
---

# 推理时算力扩展（Test-Time Compute Scaling）

::: tip 对应主线章节
从服务侧成本与 SLO 治理落地推理预算控制，请见 **[L4-05 推理优化与容量规划](/learn/l4-mastery/05-inference-and-capacity)** 与 **[Test-Time Compute 预算路由手册](/interview/test-time-compute-budget-routing-playbook)**。
:::

> **定位与姊妹页分工**：本页聚焦 **服务侧、模型无关的推理时算力扩展机制与经济学**（Budget Forcing、Best-of-N、Weighted Voting、ToT/MCTS、ORM/PRM/GenRM 与 Snell Compute-Optimal 定律）。基础提示模板（Zero/Few-shot CoT）见 [推理类提示（CoT 全家桶）](/prompt/cot-reasoning)；通过 RLVR 把慢思考内化到权重的训练机制见 [推理模型与慢思考](/advanced/reasoning-models) 与 [前沿对齐技术](/finetuning/frontier-alignment)；线上预算路由排障见 [Test-Time Compute 预算路由手册](/interview/test-time-compute-budget-routing-playbook)。

## 一、2025-2026 现状校准：第二条 Scaling 曲线与“混合推理”

当高质量互联网预训练语料逼近枯竭、单次旗舰预训练突破亿美元级后，**Test-Time Compute Scaling（推理时算力扩展）**开辟了第二条高斜率能力曲线——**固定模型权重，在推理期投入更多算力（更长思考、更多并行采样或结构化搜索 + 验证），换取更高准确率**。

2025–2026 年的实践完成了两次合流：
1. **内化思考 + 外挂并行搜索叠加**：o3 / DeepSeek-R1 / Qwen3-Thinking 等推理模型已把“垂直长链 + 自我回溯”内化到权重；在此之上叠 **并行多数投票（Consensus@K）** 或 **Verifier 筛选（Best-of-N）** 仍可进一步拔高竞赛与高价值难题上限。
2. **思考预算按需弹性化（Hybrid Thinking）**：不再对“你好”也浪费 2,000 个思考 token；服务侧通过 `reasoning_effort`（low/medium/high）、`thinking_budget` 与前置难度路由器动态分配算力，把推理算力精确花在真正困难的 15%–20% 请求上。
3. **推理时算力 -> 训练时数据飞轮**：离线用昂贵的 `MCTS + PRM` 或 `High-Effort BoN` 采出高难正确轨迹，再通过 SFT / RL 蒸馏回低成本小模型（如 rStar-Math / DeepSeek-R1-Distill），把每请求重复燃烧的推理算力**一次性摊销进权重**。

## 二、三条扩展路线全景对比

```text
Test-Time Compute 三条主线
 ├── 1. 垂直深化 (Sequential / Serial)   ──▶ 拉长单条思考链: Long CoT / s1 Budget Forcing / 迭代修订
 ├── 2. 水平并行 (Parallel Sampling)     ──▶ 独立采 N 条再聚合: Self-Consistency / Best-of-N / Weighted Voting / USC
 └── 3. 树/图搜索 (Structured Search)    ──▶ 中间步展开+剪枝+回溯: Step-Beam+PRM / ToT / GoT / MCTS / LATS
```

| 路线 / 方法 | 扩展维度 | 需 Verifier | 单请求延迟影响 | 总 Token 倍数 | KV 前缀共享 | 2026 生产适用度 |
| --- | --- | --- | --- | ---: | --- | --- |
| **Long CoT / `reasoning_effort`** | 垂直串行 | 否（内化） | 高（串行拉长） | 3×–20× | 自然递增 | **极高（在线默认）** |
| **s1 Budget Forcing** | 垂直串行 | 否 | 可精确封顶 | 按预算锁定 | 自然递增 | 中（开源推理控预算） |
| **Self-Consistency (SC)** | 水平并行 | 否（需可归一） | **低（同 batch 并行）** | $K\times$（4–16×） | **极好（Prefill 1 次）** | **高（数学/分类/抽取）** |
| **Best-of-N (BoN)** | 水平并行 | **必需** | 低（并行生成+打分） | $N\times$（4–32×） | **极好** | **极高（代码单测/SQL）** |
| **Weighted Voting (PRM/ORM)** | 水平并行 | **必需** | 低 | $N\times$ | **极好** | 高（抗多数错误票） |
| **Step-Beam + PRM** | 树搜索 | **必需 (PRM)** | 中–高 | 10×–32× | 共享父节点树 KV | 中（数学/离线数据） |
| **MCTS / LATS / rStar-Math** | 树搜索+回溯 | **必需 (PRM/环境)** | **极高** | 20×–100× | 共享树前缀 | 低（仅离线合成/竞赛） |

### 2.1 s1 Budget Forcing（2025）直觉

Muennighoff et al.（*s1: Simple test-time scaling*, 2025）仅用 1,000 条精选推理样本做 SFT，配合极简的推理期**预算强制（Budget Forcing）**：
- **想太少 -> 强制延长**：模型试图输出 `</think>` 停止思考且尚未达到目标预算时，拦截该停止符并强行注入 `"Wait"` / `"Let me double check"`，逼迫模型触发自我验算；
- **想太多 -> 强制收口**：思考 token 达到硬预算上限时，强行注入 `</think>`（以及 `"Final Answer:"`），迫使模型立即给出结论，兼顾质量与延迟 SLO 封顶。

### 2.2 水平并行的数学边界（Self-Consistency vs Best-of-N）

对二选一问题，设单次独立采样答对概率为 $p$：
- **Majority Voting（SC）**：当 **$p > 0.5$** 时，随 $K \to \infty$ 投票正确率单调趋近 `1.0`；但当 **$p < 0.5$**（系统性误解导致错答占优）时，**增大 $K$ 反而让正确率单调跌向 `0.0`**（注：多选/开放数值题若错误分散到不同错值，只要正确答案仍是最大众数 $p_{\text{true}} > \max_{w \neq \text{true}} p_w$ 仍可收敛）。
- **Best-of-N + 完美确定性 Verifier（如代码单测）**：只要 $p > 0$，成功率为 **`1 - (1 - p)^N`**。即使单次只有 `p = 0.20`，`N = 16` 也能把通过率拉到 **`97.2%`**。

## 三、Verifier（验证器）：决定扩展上限的胜负手

**核心规律：推理时扩展的上限 = Verifier 的辨别精度上限。** 如果验证器本身存在 Reward Hacking 盲区，盲目增大 $N$（如 $N=256$）反而会挑出“最会骗验证器的错答”（**BoN Over-optimization**）。

| Verifier 类型 | 反馈粒度 | 准确率 / 抗作弊 | 训练 / 标注成本 | 典型适用域 |
| --- | --- | --- | ---: | --- |
| **确定性程序 / 沙箱** | 结果或单测 | **近 100%**（需防沙箱逃逸） | 低（写规则/测试） | 代码（pytest）、SQL、SymPy 数学、形式化证明（Lean） |
| **ORM（结果奖励模型）** | 整条回复 1 个标量 | 中（易被碰巧蒙对的错过程骗） | 中 | 通用偏好、数学最终结果筛选 |
| **PRM（过程奖励模型）** | **每个推理步骤 1 个分** | 高（可在中途剪掉错分支） | 高（人工或 **Math-Shepherd 蒙特卡洛 Rollout 软标签**） | Step-Beam、MCTS、长链数学推理 |
| **GenRM（生成式验证器）** | 先写批判推理再判对错 | **高（验证器自身也能 Test-Time Scale）** | 中–高 | 复杂开放分析、代码评审、Rubric 核查 |

## 四、Snell et al. Compute-Optimal 结论与可运行模拟

DeepMind 论文 *Scaling LLM Test-Time Compute Optimally Can Be More Effective Than Scaling Model Parameters*（Snell et al., 2024）证明：**不存在“放之四海而皆准”的单一扩展策略；给定固定 FLOPs 预算，最优策略强依赖于题目难度**：

| 题目难度区间 | 最优 Test-Time 策略 | 相对“盲目扩大预训练模型”的经济性 |
| --- | --- | --- |
| **简单题** | **Sequential Revision（少量迭代修订）** 或直接 `K=1` | 小模型 + 极少推理算力即可逼近满分，**远省于调旗舰** |
| **中等题** | **PRM-Guided Beam Search / 自适应并串混合** | 同 FLOPs 下小模型 + 搜索可**反超参数量大数倍的基座** |
| **极难题（小模型基线 ≈ 0）** | 并行采样探索或**直接路由给更大预训练模型** | 当基座根本采不出正确路径时，堆推理算力边际收益塌缩 |

```python
import math

def compare_sc_vs_bon(p_true: float, p_top_wrong: float, verifier_tpr: float, verifier_fpr: float, n: int) -> dict[str, float]:
    """对比给定单次正确率 p_true 与采样数 n 下，二元 SC 与带噪 Verifier BoN 的理论表现。"""
    # 1. 简化二元 Majority Vote (假设 p_wrong = 1 - p_true)
    half = n // 2 + 1
    sc_acc = sum(
        math.comb(n, k) * (p_true ** k) * ((1.0 - p_true) ** (n - k))
        for k in range(half, n + 1)
    )
    # 2. 完美 Verifier Pass@N (如完整单测)
    oracle_bon = 1.0 - (1.0 - p_true) ** n
    # 3. 含噪二元 Verifier 选中至少 1 条真阳性且无假阳性干扰的下界示意 (随机从标为 pass 中抽 1 条)
    noisy_bon = 0.0
    for c in range(n + 1):  # c 条真正确
        p_c = math.comb(n, c) * (p_true ** c) * ((1.0 - p_true) ** (n - c))
        for tp in range(c + 1):
            p_tp = math.comb(c, tp) * (verifier_tpr ** tp) * ((1.0 - verifier_tpr) ** (c - tp))
            for fp in range(n - c + 1):
                p_fp = math.comb(n - c, fp) * (verifier_fpr ** fp) * ((1.0 - verifier_fpr) ** (n - c - fp))
                win = (tp / (tp + fp)) if (tp + fp) > 0 else (c / n)
                noisy_bon += p_c * p_tp * p_fp * win
    return {
        "n": n,
        "p_true": p_true,
        "majority_vote_binary": round(sc_acc, 4),
        "oracle_bon": round(oracle_bon, 4),
        "noisy_verifier_bon": round(noisy_bon, 4),
        "is_mode_correct": float(p_true > p_top_wrong),
    }

for n in (1, 5, 11, 21):
    print("p=0.65:", compare_sc_vs_bon(0.65, 0.35, 0.90, 0.05, n))
    print("p=0.25:", compare_sc_vs_bon(0.25, 0.40, 0.90, 0.05, n))
```

> 运行观察：`p=0.25` 时二元多数投票从 `n=1` 的 `0.25` **暴跌**到 `n=21` 的 `0.006`，而配高精验证器（`TPR=0.90, FPR=0.05`）的 `BoN` 反而能跃升到 `0.78+`（若 `FPR` 偏高如 `0.25`，大 `n` 下假阳性涌入又会拉低 `noisy_bon` 形成天花板）。

## 五、服务侧成本摊薄与排障表

| 工程优化 | 作用 | 注意事项 |
| --- | --- | --- |
| **Prefix Caching + `n=K` 同批采样** | $K$ 条并行候选共享 Prompt KV，**只付 1 次 Prefill** | 需确保采样温度 `T > 0`（如 `0.6–0.8`） |
| **Adaptive Early Stopping** | 简单题前 3 票一致即停，均摊 $K$ 降 50%–65% | 仅适合并行投票 / 出现首个单测通过即止损 |
| **难度分级路由 + 池化隔离** | 简单题走小模型 `effort=low`，难题走高预算独立池 | 严禁 `K=32` 高算力任务挤爆普通低延迟聊天池的 KV Cache |
| **叠加投机解码（EAGLE-3 / MTP）** | 缩短垂直长 CoT（5K–20K token）的端到端墙钟时间 | 大 $K$ 并行已满载算力时自动关闭投机 |

| 常见故障 | 根因诊断 | 修复方案 |
| --- | --- | --- |
| **BoN 从 `N=16` 拉到 `N=128`，真实准确率反而掉点** | RM/Judge 存在 **假阳性（FPR）与 Hacking 漏洞**，大 $N$ 放大了挑中“高分错答”的概率 | 用 **Weighted Voting** 替代硬 `argmax`、升级 GenRM / 确定性单测、将 $N$ 卡在验证集拐点 |
| **垂直长思考偶发陷入 20,000 token 自我怀疑循环** | 无预算上限（Overthinking），模型反复“等等再算一遍” | 启用 **Budget Forcing / `thinking_budget`** 硬上限，触发后注入 `</think>` 强制输出 |
| **上线多采样后 P99 延迟雪崩** | 1 个请求瞬间展开 16 条长 Decode 序列，打满 GPU KV Cache 触发抢占 | 对高算力请求设**独立并发配额与排队队列**，并按单次请求总 token 预算计费限流 |

## 六、延伸阅读

- [Test-Time Compute 预算路由手册](/interview/test-time-compute-budget-routing-playbook)：线上难度路由、配额与降级实战
- [推理模型与慢思考](/advanced/reasoning-models)：内化长思维链的 RLVR 训练细节
- [推理类提示（CoT 全家桶）](/prompt/cot-reasoning)：基础 CoT 提示与 Adaptive Self-Consistency
- [手撕代码题解集](/interview/coding-problems)：Self-Consistency / 投票包装器手撕模板

## 七、高频面试追问

**Q1：什么时候“给小模型多花推理时算力”划得来，什么时候不如直接换大模型？**
依据 Snell et al. 结论：**看小模型在该题难度上的基础覆盖率（`Pass@K`）和是否有强 Verifier**。在简单–中等难度任务上（尤其是代码/SQL/数学这类有自动验证器的任务），小模型单次正确率 30%–70%，加少量 BoN/思考预算就能以更低总 FLOPs 追平大模型；但在**知识盲区或极难跨步推理（小模型 `Pass@32 ≈ 0`）**上，堆再多推理算力也只是重复采样错误答案，必须换更大/更强的预训练模型。

**Q2：如果一个在线客服/代码系统要落地 Test-Time Scaling，你会选“垂直拉长 CoT”还是“水平并行 BoN”？**
看**延迟 SLA 与验证器条件**：
- 存在**极快的确定性验证器**（如 SQL 执行、单测、Schema 校验）且对墙钟延迟极度敏感 -> **水平并行 BoN** 更优（$N$ 条同批并发生成、共享 Prefill KV，首条通过即返回，墙钟时间几乎等于 1 条）；
- **缺少中间验证器**、需要不断反思修正同一条复杂逻辑链 -> **垂直原生 Long CoT**（带 `thinking_budget` 上限）更稳；
- 离线高价值任务 -> **两者叠加**（原生推理模型采 $K=4\text{–}8$ 条 + 验证/投票）。

**Q3：为什么 PRM（过程奖励模型）通常比 ORM 难训，但 Math-Shepherd 让它规模化了？**
ORM 只需知道最终答案对不对（自动比对即可零成本标注）；PRM 需要对**每一条推理链的每一步**标注“这一步是否正确/能否导向正解”，人工数学专家标注成本极其高昂。Math-Shepherd 用 **蒙特卡洛 Rollout 估算步骤价值**：从第 $t$ 步出发让模型继续补全 $k$ 次，如果至少 1 次（或比例 $r$）走到正确最终答案，就把该步标为正/软标签，从而把廉价的结果信号自动回填成过程信号。

**Q4：为什么 Best-of-N 配合神经网络 Reward Model 时，$N$ 不是越大越好？**
受 **Goodhart 定律（BoN Over-optimization）** 支配。假设 RM 对错误回答有哪怕 2% 的极高分误报率（假阳性），当 $N=4$ 时大概率不会抽中“钻空子样本”；但当 $N=200$ 时，你几乎必然会采出好几条专门踩中 RM 盲区（如格式华丽但算错）的回答，而硬 `argmax` 会精准把这条最会骗分的错答选出来。用 **RM 加权投票（Weighted Voting）** 结合多数共识能显著缓解此问题。

**Q5：为什么说“离线推理时扩展 -> 蒸馏回小模型”是商业 ROI 最高的落地方式之一？**
在线直接跑 `MCTS` 或 `K=32` 意味着**每来一个用户请求都要永久多付 20–50 倍 GPU 账单与延迟**；而在离线用同样的高算力方法对数万道业务难题生成并验证通过高质量轨迹，再微调/蒸馏成一个单次推理的 8B/32B 模型，高昂的搜索算力只需付**一次**，上线后数百万次线上请求都能享受低延迟与低成本。
