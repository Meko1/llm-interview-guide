---
title: "反向传播、自动微分与优化器工程"
stageId: l4-mastery
trackRole: deep-dive
order: 103
difficulty: 进阶
readingTime: 26 分钟
updated: "2026-12"
prerequisites:
  - text: "自回归训练：Teacher Forcing 与标签构造"
    link: /basics/autoregressive-training
  - text: "从 Logits 到损失"
    link: /basics/logits-loss
outcomes:
  - 掌握反向模式自动微分（VJP）穿过 Pre-Norm Transformer 块的梯度传播路径与数值稳定性机制
  - 能够核算混合精度 AdamW 优化器状态显存并区分 Decoupled Weight Decay 与 L2 正则的数学差异
  - 掌握梯度累积 Token 级归一化陷阱、全局梯度裁剪、WSD 学习率调度与反传内融合更新（Optimizer-in-Backward）
---

# 反向传播、自动微分与优化器工程

> **定位与姊妹页分工**：本页是反向传播计算图、优化器数学与更新闭环的 **Concept Home**，聚焦链式法则、AdamW 解耦权重衰减与状态显存、梯度累积 Token 归一化陷阱、梯度裁剪、Cosine/WSD 调度与反向内更新机制。大规模训练稳定性与 loss spike 排障见 [训练深入：优化器、混合精度与稳定性](/advanced/training-internals)，多卡分片显存账本见 [分布式训练与显存账本](/basics/distributed-training-memory)。

## 一、2025-2026 现状与核心问题

从前向算出标量交叉熵 loss 到安全更新数百亿参数，决定训练能否收敛、显存是否爆掉、断点续训是否平滑的核心都在反向传播与优化器工程层。2025-2026 年生产训练（Megatron-Core、PyTorch FSDP2、Torchtitan）重点围绕四个实战痛点演进：

1. **优化器状态成为显存大户**：标准混合精度 AdamW 需要为每个参数保留 12 字节以上的 FP32 状态（主权重、一阶矩、二阶矩），往往达到权重本体的 6 倍。
2. **梯度累积的静默数学 Bug**：2024 年底曝光并影响大批微调框架的「Micro-Batch 平均损失偏差」提醒工程团队：变长或带 Loss Mask 的场景下，跨 Micro-Batch 简单求均值不等价于真实大 Batch 梯度。
3. **调度器转向 WSD（Warmup-Stable-Decay）**：相比必须在开训前锁死总步数的 Cosine 衰减，WSD 允许模型在恒定学习率平台期持续喂入新数据，按需随时切出分支做退火发布（如 MiniCPM、DeepSeek、Qwen 持续预训练实践）。
4. **融合与低显存优化器兴起**：Optimizer-step-in-backward 消除独立梯度缓冲，8-bit AdamW 与面向二维矩阵的 Muon 等二阶近似优化器逐步进入大规模预训练实验与生产。

## 二、链式法则与 Transformer 反向传播直觉

### 2.1 反向模式自动微分（VJP）

设模型参数为 $\theta \in \mathbb{R}^{N}$，标量损失为 $\mathcal{L}(f_\theta(x), y)$。反向传播不显式构造巨大的 $N \times N$ 雅可比矩阵，而是沿计算图拓扑逆序反复执行**向量-雅可比积（Vector-Jacobian Product, VJP）**：

$$\frac{\partial \mathcal{L}}{\partial \theta} = \frac{\partial \mathcal{L}}{\partial z} \cdot \frac{\partial z}{\partial h_L} \cdot \left(\prod_{l=1}^{L} \frac{\partial h_l}{\partial h_{l-1}}\right) \cdot \frac{\partial h_0}{\partial \theta}$$

反向模式自动微分仅需一次反向遍历即可拿到全部 $N$ 个参数的精确梯度，算力约为前向的 2 倍（每次线性层矩阵乘反向需要算对输入的梯度 `dX` 和对权重的梯度 `dW` 各一次 GEMM），因此每 token 的训练总 FLOPs 约为 $2N(\text{前向}) + 4N(\text{反向}) = 6N$。

### 2.2 为什么 Pre-Norm 残差让深层网络可训

对于 Pre-Norm Transformer 层 $h_{l+1} = h_l + F_l(\text{RMSNorm}(h_l))$，层间传导雅可比满足：

$$\frac{\partial h_{l+1}}{\partial h_l} = I + \frac{\partial F_l}{\partial \hat{h}_l} \frac{\partial \hat{h}_l}{\partial h_l}$$

展开跨层连乘后始终保留恒等项 $I$，梯度可以通过残差高速公路无衰减直达浅层。同时 RMSNorm 的反向包含除以均方根范数 $\text{RMS}(h_l)$ 的项，自动对大范数激活施加强尺度压缩，但也会在残差主干范数失控时影响子层有效学习率，因此最后一层必须加 Final Norm 收束尺度。

## 三、AdamW 数学机制与状态显存账本

### 3.1 解耦权重衰减（Decoupled Weight Decay）

传统 Adam 若直接在梯度上加 L2 正则项 $g_t \leftarrow g_t + \lambda \theta_{t-1}$，权重衰减项会被自适应分母 $\sqrt{\hat{v}_t} + \epsilon$ 扭曲（梯度历史大的参数衰减反而更弱）。**AdamW** 将权重衰减与自适应步长彻底解耦：

$$m_t = \beta_1 m_{t-1} + (1 - \beta_1) g_t, \qquad v_t = \beta_2 v_{t-1} + (1 - \beta_2) g_t^2$$

$$\hat{m}_t = \frac{m_t}{1 - \beta_1^t}, \qquad \hat{v}_t = \frac{v_t}{1 - \beta_2^t}$$

$$\theta_t = \theta_{t-1} - \eta_t \left(\frac{\hat{m}_t}{\sqrt{\hat{v}_t} + \epsilon} + \lambda \theta_{t-1}\right)$$

> **实践细节**：工程上通常对 `RMSNorm/LayerNorm` 增益参数与 `bias` 关闭权重衰减（`weight_decay = 0.0`），仅对 2D 线性投影与嵌入矩阵施加 $\lambda \in [0.01, 0.1]$。现代 LLM 常用 $\beta_1 = 0.9, \beta_2 = 0.95, \epsilon = 10^{-8}$（较低的 $\beta_2$ 让二阶矩更快响应分布变化与梯度尖刺）。

### 3.2 优化器状态显存与主流变体对比

在混合精度（BF16 前/反向 + FP32 优化器状态）训练下，设参数量为 $\Phi$，不同优化方案的单参数静态显存（不含激活）对比如下：

| 优化器方案 | 前向权重 | 梯度缓冲 | FP32 主权重 | 一/二阶矩状态 | 合计字节 / 参数 | 7B 模型静态显存 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| **FP32 全精度 AdamW** | 4 B | 4 B | 0 B | 8 B | 16 B | 104.3 GiB |
| **BF16 混合精度 AdamW** | 2 B | 2 B | 4 B | 8 B | 16 B | 104.3 GiB |
| **BF16 + FP32 梯度累积 AdamW** | 2 B | 4 B | 4 B | 8 B | 18 B | 117.3 GiB |
| **8-bit AdamW（分块量化）** | 2 B | 2 B | 4 B | 2 B | 10 B | 65.2 GiB |
| **Adafactor / 低秩投影（GaLore）** | 2 B | 2 B | 4 B | 约 1-2 B | 约 9-10 B | 约 58.7-65.2 GiB |

## 四、梯度累积陷阱、裁剪、调度与反传融合

### 4.1 梯度累积的 Token 级归一化陷阱

当单卡装不下大 Batch 时，常将全局 Batch 拆为 $K$ 个 Micro-Batch 累加梯度再执行一次 `optimizer.step()`。传统教材写法是：

```text
错误默认（Micro-Batch 均值平均）：(loss_1 / K + loss_2 / K + ... + loss_K / K)
```

如果每个 Micro-Batch 中有效监督 token 数（`labels != -100`）完全相同，这种写法在数学上成立。但在 **SFT（单条回答长短不一）或变长 Packing** 场景下，各 Micro-Batch 的有效 token 数 $n_1, n_2, \dots, n_K$ 相差可达数十倍。对每个 Micro-Batch 单独求均值后再除以 $K$，等价于给短回答样本里的每个 token 赋予了远高于长回答 token 的隐式权重，且与真实大 Batch（全局按总有效 token 归一化）的梯度方向系统性偏离：

$$\frac{1}{K}\sum_{k=1}^{K}\left(\frac{1}{n_k}\sum_{i=1}^{n_k} \ell_{k,i}\right) \neq \frac{1}{\sum_{k=1}^{K} n_k}\sum_{k=1}^{K}\sum_{i=1}^{n_k} \ell_{k,i}$$

**2025-2026 生产正确范式**：在整个梯度累积窗口（以及数据并行所有卡之间）提前统计全局有效监督 token 总数 $N_{\text{valid}} = \sum_{k=1}^{K} n_k$，每个 Micro-Batch 改用 `reduction="sum"` 计算未归一化损失并除以 $N_{\text{valid}}$ 后再反传（Hugging Face `transformers` 与 Accelerate 已在 2024 年底起通过 `num_items_in_batch` 参数修复该问题）。

### 4.2 全局梯度裁剪（Global Norm Clipping）

大模型在偶发脏样本或边界路由切换时可能产生极端梯度。执行 `optimizer.step()` 前，必须先计算所有可训练参数拼接向量的全局 L2 范数 $g_{\text{norm}} = \sqrt{\sum_p \|g_p\|_2^2}$。若 $g_{\text{norm}} > c$（常见阈值 $c = 1.0$），则统一乘以缩放系数 $c / (g_{\text{norm}} + 10^{-6})$，**只缩短步长而不改变梯度方向**。监控日志中 `grad_norm` 持续抖动通常是即将发生 loss spike 的先兆信号。

### 4.3 学习率调度：Cosine 与 WSD

| 调度策略 | 曲线形态 | 核心优势 | 局限与适用场景 |
| :--- | :--- | :--- | :--- |
| **Warmup + Cosine Decay** | 线性升温至 $\eta_{\max}$，余弦降至 $0.1 \eta_{\max}$ | 经典稳健，单次固定预算训练效果扎实 | 必须提前锁死总 Token 预算，中途加数据续训需重升温 |
| **WSD（Warmup-Stable-Decay）** | 线性升温 -> 长平台稳态 $\eta_{\max}$ -> 短程退火（线性/平方根下降） | 平台期 checkpoint 可随时分叉退火发版，天然支持持续预训练 | 退火阶段需匹配高质量数据配比，退火长度常占总步数 10%-20% |

### 4.4 Optimizer-Step-in-Backward（反传内融合更新）

标准训练循环必须等所有层的 `loss.backward()` 全部跑完，才统一调用 `optimizer.step()`。这意味着在反传结束瞬间，全部参数的梯度缓冲 `.grad` 必须同时驻留在显存中（7B 模型即占 14-28 GiB）。

**Optimizer-in-Backward** 的直觉极其简洁：在反向传播沿层逆序逐层算出某参数梯度后，**当场通过 `post_accumulate_grad_hook` 立刻执行该参数的单步更新，并随即释放其 `.grad` 显存**。它把峰值梯度显存从 $O(\Phi)$ 压降到 $O(\text{单层最大参数})$。注意它不兼容需要「全模型全局梯度范数裁剪」或「多 Micro-Batch 梯度累积」的标准路径，常用于全参 SFT 的极低显存微调或与特定局部裁剪方案配合。

## 五、纯 Python 可运行算例：梯度累积偏差量化与 AdamW 单步更新

以下代码用纯 Python 定量验证「Micro-Batch 均值平均」与「Token 级精确归一化」在 SFT 变长样本下的梯度相对误差，并完整手写一步解耦权重衰减的 AdamW 更新。

```python
import math


def compare_grad_accum_normalization():
    """
    模拟 2 个 Micro-Batch 的梯度累积：
    Micro-Batch 1: 只有 2 个有效监督 token，单 token 梯度均为 4.0
    Micro-Batch 2: 有 18 个有效监督 token，单 token 梯度均为 1.0
    真实大 Batch 共 20 个有效 token，精确平均梯度应为 (2*4.0 + 18*1.0) / 20 = 1.30
    """
    mb1_token_grads = [4.0] * 2
    mb2_token_grads = [1.0] * 18

    # 错误做法：各 micro-batch 先求 mean，再除以 K=2
    wrong_mb1 = sum(mb1_token_grads) / len(mb1_token_grads)
    wrong_mb2 = sum(mb2_token_grads) / len(mb2_token_grads)
    wrong_grad = (wrong_mb1 + wrong_mb2) / 2.0

    # 正确做法：按窗口内全部有效监督 token 总数归一化
    total_valid_tokens = len(mb1_token_grads) + len(mb2_token_grads)
    exact_grad = (sum(mb1_token_grads) + sum(mb2_token_grads)) / total_valid_tokens

    rel_err = abs(wrong_grad - exact_grad) / exact_grad
    print(f"Exact token-normalized grad = {exact_grad:.4f}")
    print(f"Wrong micro-batch mean grad = {wrong_grad:.4f} (relative error = {rel_err * 100:.1f}%)")


def adamw_step_with_clip(params, grads, m, v, step, lr=3e-4, beta1=0.9, beta2=0.95, eps=1e-8, wd=0.1, max_norm=1.0):
    """手写全局 L2 梯度裁剪 + 解耦权重衰减 AdamW 单步更新。"""
    global_norm = math.sqrt(sum(g * g for g in grads))
    clip_coef = min(1.0, max_norm / (global_norm + 1e-6))
    clipped = [g * clip_coef for g in grads]

    new_params, new_m, new_v = [], [], []
    for p, g, m_prev, v_prev in zip(params, clipped, m, v):
        m_t = beta1 * m_prev + (1.0 - beta1) * g
        v_t = beta2 * v_prev + (1.0 - beta2) * (g * g)
        m_hat = m_t / (1.0 - beta1 ** step)
        v_hat = v_t / (1.0 - beta2 ** step)
        # 解耦权重衰减：wd * p 直接乘以 lr，不经过 sqrt(v_hat) 分母
        p_new = p - lr * (m_hat / (math.sqrt(v_hat) + eps) + wd * p)
        new_params.append(p_new)
        new_m.append(m_t)
        new_v.append(v_t)
    return new_params, new_m, new_v, global_norm, clip_coef


if __name__ == "__main__":
    compare_grad_accum_normalization()
    p = [1.0, -0.5, 0.25]
    g = [3.0, -4.0, 0.0]  # 原始 L2 范数 = 5.0，将触发裁剪至 1.0
    m, v = [0.0] * 3, [0.0] * 3
    p1, m1, v1, gnorm, ccoef = adamw_step_with_clip(p, g, m, v, step=1)
    print(f"Grad norm={gnorm:.2f}, clip_coef={ccoef:.4f}, updated params={[round(x, 6) for x in p1]}")
```

## 六、踩坑与排障清单

| 异常现象 | 常见根因 | 验证手段 | 修复动作 |
| :--- | :--- | :--- | :--- |
| Loss 完全不动或权重前后差为 0 | 参数未注册到 `optimizer.param_groups`、先建 optimizer 后才解冻参数、或梯度被 `zero_grad` 误清 | 断言 `any(p.grad is not None)` 并打印更新前后 `norm(p_after - p_before)` | 完成 `requires_grad` 切换与 LoRA 注入后再构造优化器 |
| 断点续训后第一轮 loss 突然尖刺 | 只恢复了模型权重，丢失 AdamW 的 $m, v$ 状态、LR scheduler 步数或数据游标 | 检查 checkpoint 目录是否包含 `optimizer.pt`、`scheduler.pt` 与 RNG 状态 | 完整持久化并恢复权重、优化器状态、调度器、随机种子与数据偏移 |
| BF16 全程无 FP32 主权重训练后期停滞 | BF16 尾数仅 7 位（相对精度约 $2^{-7} \approx 0.0078$），小学习率更新量被舍入吞没 | 对比每步 $|\Delta \theta| / |\theta|$ 与 $2^{-8}$ | 保持 FP32 主权重更新，或在纯 BF16 权重上启用随机舍入（Stochastic Rounding） |
| 梯度累积步数调大后 SFT 指标反而退化 | 按 Micro-Batch 均值平均而非全局有效 token 归一化，或各卡有效 token 分布极度不均 | 用小样本对比单大 Batch 与累积 $K$ 步后的梯度余弦相似度 | 启用 `reduction="sum"` + 全局有效 token 除法（或升级已修复版本的框架） |
| `eval()` 模式下误以为冻结了模型 | `model.eval()` 只影响 Dropout/BatchNorm 行为，完全不关闭 `requires_grad` | 打印各层 `p.requires_grad` | 显式设置 `requires_grad_(False)` 并配合 `torch.no_grad()` |

::: details 深度解析：为什么 BF16 混合精度通常需要 FP32 主权重（Master Weights）
BF16 拥有与 FP32 相同的 8 位指数（动态范围一致，因此不需要 FP16 时代的 GradScaler 动态防下溢），但尾数只有 **7 位**（最小相邻间隔 ULP 约为数值本身的 $2^{-7} \approx 0.78$%）。

在预训练中后期，设某权重 $\theta = 1.0$，当前学习率 $\eta = 10^{-4}$，AdamW 归一化更新方向约 $1.0$，则单步期望更新量 $|\Delta \theta| = 10^{-4}$。而 BF16 在 `1.0` 附近的最小可表示步长是 $2^{-7} = 0.0078125$，半步舍入阈值为 $0.0039$。由于 $10^{-4} \ll 0.0039$，直接写回 BF16 会把更新完全舍入为 0，参数彻底「冻死」。

保留 FP32 Master Weights（23 位尾数，ULP 约 $1.2 \times 10^{-7}$）可以精确累积每一步微小增量，待前向计算时再将主权重向下转为 BF16；2025-2026 部分追求极低显存的系统也会采用 **Stochastic Rounding（随机舍入）** 替代 FP32 主权重，以无偏期望保留微小更新，但方差略高于主权重方案。
:::

## 七、延伸阅读

- [训练深入：优化器、混合精度与稳定性](/advanced/training-internals)：Loss Spike 排障、FP8 训练、Muon 与数值稳定性深入。
- [分布式训练与显存账本](/basics/distributed-training-memory)：ZeRO-1/2/3 与 FSDP2 如何切分 AdamW 优化器状态。
- [LoRA 与参数高效微调](/finetuning/lora)：冻结主干仅训练低秩旁路时，优化器状态如何骤降两个数量级。
- [从 Logits 到损失](/basics/logits-loss)：Softmax + Cross-Entropy 反向梯度 $p - \text{onehot}(y)$ 的简洁推导。

## 八、高频追问

### Q1：调用 `loss.backward()` 之后，模型权重已经发生变化了吗？
没有。`loss.backward()` 只通过反向模式自动微分计算梯度并**累加**到每个可训练张量的 `.grad` 属性中；真正结合学习率、动量、二阶矩和权重衰减修改参数的是 `optimizer.step()`。因此忘记 `optimizer.zero_grad()` 会把历史步的梯度混入当前步。

### Q2：AdamW 的解耦权重衰减和传统 Adam + L2 正则本质区别在哪？
在 SGD 下两者等价，但在自适应优化器 Adam 下不等价。L2 正则把 $\lambda \theta$ 加在梯度 $g_t$ 里，后续会进入动量和二阶矩分母 $\sqrt{\hat{v}_t}$，导致历史梯度大的权重反而衰减不足；AdamW 把 $\eta \lambda \theta$ 直接作用于参数更新项之外，让所有参数按统一比例衰减，泛化更稳且超参更好调。

### Q3：为什么 BF16 混合精度训练不需要 FP16 必备的 GradScaler（Loss Scaling）？
FP16 只有 5 位指数，最小正规正数约为 $6 \times 10^{-5}$，反向传播的微小梯度极易下溢成 0，必须先放大 loss 避开下溢再在更新前缩回。BF16 保留了完整的 8 位指数（范围可达 $10^{-38}$ 到 $10^{38}$），与 FP32 几乎一致，基本不会发生梯度下溢；但 BF16 仍需要 FP32 主权重来防止小更新量被 7 位尾数吞没。

### Q4：梯度累积时「Micro-Batch 求均值再除以步数」为什么会在 SFT 中出大问题？
SFT 样本中有效监督 token 数（去掉 prompt 和 padding 后）差异极大。先对每个 Micro-Batch 求均值，会让只有 5 个回复 token 的样本和有 500 个回复 token 的样本对总梯度贡献同等权重，等价于把短样本中每个 token 的权重放大了 100 倍。正确做法是对窗口内所有有效 token 的损失求和，再除以窗口总有效 token 数。

### Q5：为什么现代预训练越来越偏爱 WSD 学习率调度而不是传统 Cosine？
Cosine 曲线强绑定总训练步数：一旦提前衰减到底，如果中途决定追加高质量数据继续训练，学习率已过低难以吸收新知识，重新升温又容易引发 loss 震荡。WSD 在长达 80%-90% 的平台期保持恒定学习率，任意节点都可拉出分支做 10%-20% 步数的退火发布，极大降低了多阶段持续预训练的试错成本。

### Q6：如何判断某个模块梯度为 0 是「被冻结」还是「数学/数据故障」？
按四项逐一排除：1）检查 `param.requires_grad` 及是否在 `optimizer.param_groups` 中；2）检查计算图是否被 `.detach()`、`.item()` 或 `torch.no_grad()` 意外截断；3）检查当前 batch 中对应分支（如 MoE 某专家或 SFT Loss Mask）是否恰好没有有效监督 token；4）检查是否触发了激进截断、门控饱和或低精度下溢。
