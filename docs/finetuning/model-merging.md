---
title: "模型融合与合并（Model Merging）：任务向量、TIES/DARE 与安全边界"
stageId: l4-mastery
trackRole: deep-dive
order: 136
difficulty: 进阶
readingTime: 22 分钟
updated: "2026-12"
prerequisites:
  - text: 微调范式（SFT / PEFT）
    link: /finetuning/finetuning
  - text: LoRA / QLoRA 详解
    link: /finetuning/lora
  - text: MoE 混合专家架构
    link: /basics/moe
outcomes:
  - 能够用线性模式连通性（LMC）与任务向量（Task Vector）解释同源模型免训练合并为何有效
  - 能够准确区分 Model Soup、SLERP、Task Arithmetic、TIES、DARE 与 DELLA 的数学步骤与适用场景
  - 能够编写可复现的 MergeKit YAML 配置，并完成多 checkpoint 平均与多 LoRA 合并
  - 能够识别模型合并带来的安全对齐稀释、基准过拟合与 MoE Upcycling 路由校准风险
---

# 模型融合与合并（Model Merging）

::: tip 对应主线章节
从全链路成本与迭代节奏评估“多分支合并 vs 混数重训”的工程取舍，请见 **[L4-04 微调与后训练决策](/learn/l4-mastery/04-finetuning-and-adaptation)**。
:::

> **定位与姊妹页分工**：本页聚焦 **免反向传播的权重空间合并（Model Merging）原理、算法谱系、MergeKit 工程实践与安全边界**。单模型 LoRA 训练与在线 Multi-LoRA 服务见 [LoRA / QLoRA 详解](/finetuning/lora)；MoE 路由训练细节见 [MoE 混合专家架构](/basics/moe) 与 [MoE 训练专题](/pretraining/moe-training)；合并后的离线回归评测见 [模型评估体系](/evaluation/evaluation)。

## 一、2025-2026 现状校准

模型合并已从早期“开源社区刷榜黑魔法”演变为大模型研发的标准后处理工序。2025–2026 年两大主流工业用法已非常明确：

1. **生产级默认动作 —— Model Soup / Checkpoint EMA / 阶段平滑**：Llama 3、Qwen、DeepSeek 等前沿模型的公开技术报告与工业后训练流水线普遍采用**同源多 checkpoint / 多超参分支权重平均**，几乎零算力成本即可降低方差、缓解 RL/SFT 后的对齐税，并在能力与安全之间做连续插值调节（例如调权重 $t \in [0, 1]$ 平滑控制模型思考长度或拒答严格度）。
2. **多专长整合与持续学习 —— TIES / DARE / LoRA 合并**：把并行团队各自训练的“代码分支 + 领域问答分支 + 多语言分支”合并为一个统一权重，或将领域 LoRA 与安全 LoRA 组合，显著缩短多团队协作等待混数重训的周期。

同时必须清醒认识到：**异构基座不能直接合并**（除非做复杂的神经元置换对齐 Git Re-Basin 或蒸馏），且盲目堆砌公开模型 merge 的“榜单怪兽”往往存在严重的数据污染与泛化衰减。

## 二、理论基石：线性模式连通性与任务向量

### 2.1 为什么“权重取平均”不会输出乱码

从随机初始化独立训练的两个模型，由于隐藏层神经元存在大量排列对称性（Permutation Symmetry），直接平均权重通常会落到高损失山脊上彻底崩溃。但**从同一个预训练基座 $\theta_{\text{base}}$ 出发微调出的多个模型**，经验上满足**线性模式连通性（Linear Mode Connectivity, LMC）**——它们停留在损失曲面的**同一个宽阔低损失盆地**里，因此权重空间的线性或球面插值仍大概率维持低损失。

```text
                  ┌──(代码 SFT)──▶ θ_code  (τ_code = θ_code - θ_base)
θ_base (同一盆地) ┼──(数学 RL)───▶ θ_math  (τ_math = θ_math - θ_base)  ──▶ θ_merged = θ_base + λ * Merge({τ_i})
                  └──(中文对话)──▶ θ_chat  (τ_chat = θ_chat - θ_base)
```

### 2.2 任务向量（Task Vector）的三种代数运算

定义任务向量 $\tau_k = \theta_k - \theta_{\text{base}}$，它刻画了第 $k$ 次微调相对基座引入的参数增量：

- **能力叠加（Addition）**：$\theta_{\text{new}} = \theta_{\text{base}} + \sum_k \lambda_k \tau_k$，组合多项独立技能。
- **能力遗忘（Negation）**：$\theta_{\text{new}} = \theta_{\text{base}} - \lambda \tau_{\text{toxic}}$，用“在有害/隐私数据上刻意微调出的增量”反向相减，用于轻量去毒或机器遗忘（需严格防误伤通用能力）。
- **风格/强度插值（Scaling）**：调节 $\lambda \in [0, 1]$ 在“原基座”与“强对齐/长推理模型”之间无级滑杆切换（例如合并 Thinking 与 Non-Thinking 分支调节默认推理深度）。

## 三、主流合并算法全景对比

| 算法 | 支持模型数 | 需要 $\theta_{\text{base}}$ | 核心数学操作 | 解决的问题 | 典型适用场景 |
| --- | --- | --- | --- | --- | --- |
| **Linear / Model Soup** | >= 2 | 否 | $\sum w_i \theta_i$（$\sum w_i = 1$） | 降低单次训练方差、平滑收敛 | 同任务多 checkpoint / 多种子平均 |
| **SLERP** | **仅 2 个** | 否 | 逐张量球面角插值（保持范数） | 线性插值导致权重模长收缩、特征衰减 | 双模型高质量融合（如 SFT + RL 平滑） |
| **Task Arithmetic** | >= 2 | 是 | $\theta_{\text{base}} + \lambda \sum w_i \tau_i$ | 显式操控能力增减与强弱 | 多任务基线合并、反向遗忘 |
| **TIES-Merging** | >= 2 | 是 | **Trim**（裁剪小幅值）-> **Elect**（选多数符号）-> **Disjoint Merge** | 消除冗余噪声与正负符号相互抵消 | 3 个及以上异质能力模型合并 |
| **DARE** | >= 2 | 是 | 以概率 $p$ 随机置零 $\tau_i$ 并乘 $1/(1-p)$ 重缩放 | 稀疏化极高冗余的微调增量，减少碰撞 | 作为 **TIES / Linear** 的前置预处理 |
| **DELLA-Merging** | >= 2 | 是 | **MAGRUNE**：幅值越小的增量丢弃概率越高 | 避免 DARE 均匀随机丢弃误删关键大增量 | 高密度微调分支（`p` 较大）合并 |
| **Model Breadcrumbs** | >= 2 | 是 | 同时截断极小噪声与极大离群增量 | 防止个别离群参数主导合并权重 | 存在梯度尖刺的微调分支 |
| **Frankenmerge / MoE** | >= 2 | 视情况 | 跨层拼接（Passthrough）或专家路由组装（BTX） | 突破单模型层数或把多专长打包成 MoE | **MoE Upcycling**（强烈建议后续继续训练路由） |

### SLERP 与 TIES 关键细节

- **SLERP 球面插值**：设两模型某层权重拉平后的夹角为 $\Omega = \arccos(\hat{\theta}_1 \cdot \hat{\theta}_2)$，插值权重 $t \in [0, 1]$：

$$\text{SLERP}(\theta_1, \theta_2; t) = \frac{\sin((1-t)\Omega)}{\sin\Omega}\theta_1 + \frac{\sin(t\Omega)}{\sin\Omega}\theta_2$$

相比线性平均会压低向量模长（高维空间近正交时模长缩为 $1/\sqrt{2}$），SLERP 沿超球面大圆过渡，能更好地保持层间激活方差；且支持按层设置梯度曲线（如浅层偏模型 A、深层偏模型 B）。

- **DARE 为什么能随机丢弃 70%–90% 的增量还不崩**：因为微调后的 SFT 增量 $\tau$ 数值极小（常见量级 $10^{-3}$）且高度冗余；按期望无偏重缩放 $\tilde{\tau} = (m \odot \tau) / (1 - p)$ 后，经高维矩阵乘 $W x$ 累加的激活分布几乎不变。注意：**当微调步数极大、增量很大（如深度 CPT 或重度 RL）时，过高丢弃率（$p=0.9$）反而会剧烈掉点**，此时应降到 $p=0.2\text{–}0.5$。

## 四、可运行算例与 MergeKit 工程配置

### 4.1 最小纯 PyTorch 实现 TIES + DARE 合并

```python
import torch

def dare_ties_merge(
    base: torch.Tensor,
    models: list[torch.Tensor],
    weights: list[float],
    drop_rate: float = 0.5,
    top_k_density: float = 0.2,
    scaling: float = 1.0,
    seed: int = 42,
) -> torch.Tensor:
    """对同一权重张量执行 DARE 稀疏化 + TIES（Trim/Elect/Disjoint Merge）。"""
    gen = torch.Generator(device=base.device).manual_seed(seed)
    deltas = []
    for m, w in zip(models, weights):
        tau = m - base
        # 1) DARE: 随机丢弃并无偏重缩放
        if drop_rate > 0.0:
            keep = (torch.rand(tau.shape, generator=gen, device=tau.device) >= drop_rate).to(tau.dtype)
            tau = tau * keep / (1.0 - drop_rate)
        # 2) TIES-Trim: 仅保留幅值最大的 top_k_density 比例元素
        flat_abs = tau.abs().view(-1)
        k = max(1, int(flat_abs.numel() * top_k_density))
        thresh = torch.topk(flat_abs, k, sorted=False).values.min()
        tau = torch.where(tau.abs() >= thresh, tau * w, torch.zeros_like(tau))
        deltas.append(tau)

    stacked = torch.stack(deltas, dim=0)  # (N, ...)
    # 3) TIES-Elect: 按加权总和符号确定主导方向
    elected_sign = torch.sign(stacked.sum(dim=0))
    # 4) TIES-Disjoint Merge: 仅对与主导符号一致的非零项求平均
    aligned_mask = (torch.sign(stacked) == elected_sign) & (stacked != 0)
    denom = aligned_mask.sum(dim=0).clamp_min(1)
    merged_delta = (stacked * aligned_mask).sum(dim=0) / denom
    return base + scaling * merged_delta
```

### 4.2 生产级 MergeKit YAML 配置（DARE-TIES）

```yaml
# 运行命令: mergekit-yaml merge_dare_ties.yaml ./out-merged --cuda --lazy-unpickle
merge_method: dare_ties
base_model: Qwen/Qwen2.5-7B
dtype: bfloat16
parameters:
  normalize: true        # 自动归一化参与合并的有效权重
  int8_mask: true        # 用 int8 存符号/裁剪掩码降低内存峰值
models:
  - model: /models/qwen25-7b-code-v3
    parameters:
      weight: 0.45
      density: 0.55      # 保留比例 (= 1 - drop_rate)
  - model: /models/qwen25-7b-domain-qa-v2
    parameters:
      weight: 0.35
      density: 0.50
  - model: /models/qwen25-7b-safety-dpo-v4
    parameters:
      weight: 0.20
      density: 0.70      # 安全对齐增量通常保留更高密度，防稀释
```

> **PEFT 多 LoRA 直接合并**：若各分支是同基座的 LoRA 适配器，可在 Hugging Face PEFT 中调用 `model.add_weighted_adapter(adapters, weights, adapter_name="combo", combination_type="dare_ties", density=0.5)`，无需展开完整基座权重，数秒内完成实验。

## 五、常见踩坑与排障表

| 现象 | 常见根因 | 排查方式 | 修复方案 |
| --- | --- | --- | --- |
| **合并后直接输出乱码或死循环** | 误合了不同基座/不同词表大小模型，或其中一个模型改动了 `embed_tokens` / `lm_head` 特殊 Token | 比对各分支 `config.json`、`vocab_size` 及 `tokenizer_config.json` SHA | 确保严格同源基座与词表；扩词表场景需先对齐 `tokenizer_source` 并剔除错位 Token |
| **安全拒答能力突然崩塌（越狱率飙升）** | 领域/代码分支未做安全对齐，平均后把安全分支的任务向量稀释或符号抵消 | 在合并前后对比红队攻击成功率（ASR）与误拒率（FRR） | 提高安全分支 `density` 与 `weight`；**或在合并后补跑一轮轻量安全 DPO（几百步）** |
| **DARE 设置 `density=0.1` 后严重掉点** | 参与合并的分支经过了大规模 CPT 或强 RL，权重增量范数远大于轻量 SFT | 计算 $\|\theta_k - \theta_{\text{base}}\|_F / \|\theta_{\text{base}}\|_F$（相对漂移 > 5% 即属重度微调） | 将 `density` 提高到 `0.5–0.8`，或改用 **DELLA / TIES / SLERP** |
| **某一个分支完全盖过其他分支** | 该分支学习率高/epoch 多，任务向量 L2 范数比其他分支大 3–10 倍 | 逐层打印各 $\tau_k$ 的 Frobenius 范数与余弦相似度 | 先对任务向量做范数归一化或按比例调低高范数分支 `weight` |
| **公开榜涨分但业务实测变差** | 合并过程把多个分支各自的 benchmark 风格/泄漏记忆叠加在一起 | 用**严格未公开的内部业务 held-out 集**做 A/B 评测 | 建立业务回归 + 安全 + 通用 + 延迟四维门禁，严禁仅凭公开榜决定上线 |
| **Frankenmerge / MoE 化后输出断层** | 重复拼接层或直接用隐藏态相似度初始化 MoE 路由，特征尺度未校准 | 检查各层输出激活方差与困惑度（PPL） | **切勿免训练直接上线**；至少补跑 1B–5B tokens 的轻量继续训练（Healing）校准路由 |

::: details 进阶方法：Model Merging + 轻量 Post-Merge Healing
在生产环境中，把“模型合并”视为**替代训练的终点**往往上限有限；更稳妥的高 ROI 用法是把它当作**高质量初始化（Warm Start）**：先用 TIES / Linear 将 3 个业务分支合为一个综合权重（耗时 5 分钟、纯 CPU/单卡），再用少量混合精标数据（例如 2,000 条覆盖所有任务 + 安全边界的平衡集）做低学习率（`2e-6`）的 0.5–1 epoch 退火微调或轻量 DPO。实测通常既能消除合并引发的轻微格式/安全冲突，成本又不到全量混数重训的 10%。
:::

## 六、延伸阅读

- [微调范式（SFT / PEFT）](/finetuning/finetuning)：全参微调与 PEFT 选型总纲
- [LoRA / QLoRA 详解](/finetuning/lora)：多适配器热插拔与权重合并注意事项
- [MoE 混合专家架构](/basics/moe)：Branch-Train-MiX（BTX）与稀疏路由原理
- [MoE 训练专题](/pretraining/moe-training)：MoE Upcycling 后的负载均衡与路由训练
- [模型评估体系](/evaluation/evaluation)：避免合并模型过拟合公开榜的评测门禁

## 七、高频面试追问

**Q1：为什么不能把 Llama-3-8B 和 Qwen2.5-7B 直接做权重合并？如果一定要融合它们的能力怎么办？**
两者不仅层数、隐藏维度、词表大小不同，即使维度完全相同，独立预训练形成的神经元坐标系也完全没有对齐（不在同一低损失盆地），逐元素平均会彻底摧毁语义表征。跨架构融合的正确路径是**知识蒸馏（Logits 融合或合成轨迹 SFT）**、**推理期路由/集成（Router / MoA）**，或在极少数研究场景下使用最优传输做词表与特征对齐。

**Q2：TIES-Merging 的三个步骤分别叫什么？缺一步会怎样？**
依次为 **Trim（裁剪）**、**Elect（选符号）** 与 **Disjoint Merge（不相交合并）**。去掉 Trim 会让大量微小噪声增量参与投票带偏符号；去掉 Elect 会让正负冲突的增量直接相加抵消（均值趋近 0）；去掉 Disjoint Merge（对全部 $N$ 个模型取平均而非只对同号非零项平均）会把幸存的正确增量再稀释 $N$ 倍。

**Q3：SLERP 相比普通 Linear 平均有什么优势？有什么局限？**
高维空间中两个微调向量通常存在明显夹角，线性平均 $\frac{1}{2}(\theta_1 + \theta_2)$ 会让合成向量模长缩短，导致前向激活方差萎缩；SLERP 沿超球面插值，能够保持权重范数平滑过渡。局限是标准 SLERP **一次只能合并 2 个模型**，3 个以上模型需逐层树状合并（结果依赖顺序）或改用 Multi-SLERP / Karcher Mean / TIES。

**Q4：同样是降方差，Model Soup 和推理期 Ensemble（多模型投票）有什么区别？**
Ensemble 在**输出概率空间**组合，推理成本和显存随模型数 $K$ 线性放大（$K\times$ 延迟/成本），但允许异构模型；Model Soup 在**参数权重空间**平均，前提是同源同构且在同一损失盆地，但推理期只有 **1 个模型**，零额外延迟与显存开销。

**Q5：业务上线了一个合并模型，最容易被忽略的生产风险是什么？**
**安全对齐稀释与指令格式漂移**。即便安全分支只占很小变动，合并进未对齐的垂直领域模型后，拒答边界相关的稀疏参数极易被符号覆盖或压低幅值；同时两个分支的 Chat Template / EOS 偏置或工具调用标签若不完全一致，合并后会出现 JSON 截断或拒绝停止生成。上线前必须重跑完整安全红队集与工具调用格式回归。

**Q6：什么时候应该放弃 Model Merging，老老实实混数据重训？**
出现以下任意一种情况即应切回混数重训：1）需要跨基座或跨代升级架构；2）参与合并的分支彼此任务目标强冲突（如“极简结构化输出”与“发散长文创作”合并后双双掉点超 5%）；3）某分支经过重度持续预训练（相对权重漂移过大，已离开共享低损失盆地）；4）合并 + 轻量 Healing 后仍无法满足核心业务 SLA 门禁。
