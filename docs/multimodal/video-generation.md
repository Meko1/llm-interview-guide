---
title: "视频生成与世界模型：3D VAE、时空 DiT、音画联合与 V-JEPA 争议"
stageId: l3-advanced
trackRole: deep-dive
order: 235
difficulty: 进阶
readingTime: 24 分钟
updated: "2026-12"
prerequisites:
  - text: 扩散模型与图像生成
    link: /multimodal/diffusion
  - text: VLM 架构深挖
    link: /multimodal/vlm-architecture
  - text: 多模态大模型总览
    link: /multimodal/multimodal
outcomes:
  - 能够核算像素空间 vs 3D 因果视频 VAE + 时空 Patch 后的 token 压缩比与注意力算力开销
  - 能够对比时空分离注意力、3D Full Attention（MMDiT）与自回归+扩散混合（Streaming）三条路线
  - 能够梳理 2025-2026 闭源与开源视频生成格局及“原生音画联合生成”演进
  - 能够客观辩析“视频生成 = 世界模型”两派观点（像素生成派 vs V-JEPA 表征预测派 vs 交互环境派）
---

# 视频生成（Sora 与世界模型）

::: tip 对应主线章节
理解视频生成如何为机器人策略学习提供仿真环境与数据引擎，可联动阅读 **[具身智能与 VLA](/advanced/embodied-ai)**；底层 Flow Matching 与 MMDiT 数学推导见 **[扩散模型与图像生成](/multimodal/diffusion)**。
:::

> **定位与姊妹页分工**：本页聚焦 **视频生成架构（3D Causal VAE、Spacetime Patches、DiT / Flow Matching、AR+Diffusion 混合）、代表模型格局、VBench 评测与世界模型路线之争**。单帧图像扩散原理见 [扩散模型与图像生成](/multimodal/diffusion)；视频理解抽帧 token 计算见 [VLM 架构深挖](/multimodal/vlm-architecture)。

## 一、2025-2026 现状校准：从“默片炫技”走向“开源可用 + 音画同步 + 可控交互”

2024 年 Sora 展示了 `3D VAE + Spacetime Patches + DiT` 的 Scaling 潜力；到 2025–2026 年，视频生成完成了三项关键跨越：

1. **开源模型达到高可用商用门槛**：**Wan 2.1 / 2.2（阿里通义万相）**、**HunyuanVideo（腾讯混元）**、**LTX-Video**、**CogVideoX** 等开放权重模型已能稳定生成 720p/1080p 流畅视频，配合 FP8/SageAttention/TeaCache 甚至可在单张消费级 GPU 上运行中小尺寸版本。
2. **从“默片”迈向“原生音画联合生成”**：以 **Google Veo 3** 及新一代旗舰为代表，模型在一次联合生成中同时产出画面、环境音效、物理碰撞声与**口型精确对齐的人物对白**，不再依赖后期生硬配音。
3. **可控性与交互式实时生成突破**：商业工作流的核心早已不是“随机抽卡文生视频（T2V）”，而是 **首尾帧控制（I2V / FLF2V）、多主体角色一致性、相机运镜轨迹控制**，以及面向世界模拟的 **自回归+扩散流式实时生成**（如 Genie、CausVid 等方向）。

## 二、为什么视频生成比文生图难一个量级？（3D VAE 算力账本）

视频 = 图像 × 时间，除了空间画质，还必须同时解决**时序闪烁、遮挡与物体恒存（Object Permanence）、真实物理动力学（重力/刚体碰撞/流体/布料）与三维空间算力爆炸**。

### 3D 因果视频 VAE（Causal 3D VAE）压缩公式

早期做法用 2D 图像 VAE 逐帧独立压缩，既浪费相邻帧高度冗余的时间相关性，又容易造成帧间高频闪烁。现代视频模型统一采用 **3D 因果视频 VAE**（因果卷积确保第 1 帧只看自己，从而把 **单张静态图片视为 $T=1$ 的视频实现图文联合训练**）：

- 典型时空压缩率：**时间 `4×` × 高度 `8×` × 宽度 `8×` = `256×` 体积压缩**（首帧保留为 $1 + (F-1)/4$，潜空间通道常 $C=16$）。
- DiT 再施加 `1×2×2`（或 `2×2×2`）**Spacetime Patchify**，将潜张量展平为 1D token 序列并配 **3D RoPE（T, H, W）** 送入 Transformer。

### 可运行算例：一段 5 秒 720p@24fps 视频的 Token 数与 Attention 复杂度

```python
def video_dit_token_budget(
    width: int,
    height: int,
    fps: int,
    seconds: float,
    vae_t: int = 4,
    vae_s: int = 8,
    patch_t: int = 1,
    patch_s: int = 2,
    hidden_dim: int = 3072,
) -> dict[str, float | int]:
    """估算 3D Causal VAE + Spacetime Patch 后送入 DiT 的 token 序列长度与单层自注意力规模。"""
    raw_frames = int(fps * seconds) + 1  # 如 121 帧 (满足 4k+1)
    raw_pixels = raw_frames * height * width * 3

    lat_t = 1 + (raw_frames - 1) // vae_t
    lat_h = height // vae_s
    lat_w = width // vae_s

    tok_t = max(1, (lat_t + patch_t - 1) // patch_t)
    tok_h = lat_h // patch_s
    tok_w = lat_w // patch_s
    seq_len = tok_t * tok_h * tok_w

    # 3D Full Attention 单层单步 QK^T 元素数 (B=1, 单头示意) 与近似 FLOPs (4 * S^2 * d)
    attn_tflops = (4.0 * seq_len * seq_len * hidden_dim) / 1e12
    return {
        "raw_frames": raw_frames,
        "raw_scalars_m": round(raw_pixels / 1e6, 1),
        "latent_shape": f"{lat_t}x{lat_h}x{lat_w}",
        "dit_seq_len": seq_len,
        "attn_only_tflops_per_layer": round(attn_tflops, 2),
    }

print("480p 5s @16fps:", video_dit_token_budget(832, 480, 16, 5.0))
print("720p 5s @24fps:", video_dit_token_budget(1280, 720, 24, 5.0))
print("1080p 10s@24fps:", video_dit_token_budget(1920, 1080, 24, 10.0))
```

> **惊人算力账本**：仅 **5 秒 `720p@24fps`（121 帧）** 经 `4×8×8` VAE + `1×2×2` patch 后，DiT 序列长度仍高达 **`111,600` tokens**（`31 × 45 × 80`）。如果跑 `40 层 × 30 去噪步 × 2 (CFG)`，全量 3D 注意力计算量立刻冲上 **PetaFLOPs 级**——这正是视频生成必须依赖 **稀疏/滑动窗口 3D 注意力、Ulysses/Ring 序列并行、高压缩 VAE（如 `8×16×16`）与步数蒸馏** 的根本原因。

## 三、三条主流建模路线对比

| 建模路线 | 注意力 / 生成方式 | 运动幅度与物理连贯性 | 长视频续写能力 | 算力开销 | 代表工作 |
| --- | --- | --- | --- | ---: | --- |
| **时空分离注意力 (Factorized)** | 空间 Attn 与时间 Attn 交替（2D+1D） | 弱–中（大幅度跨像素运动易撕裂） | 固定窗 | 较低 | 早期 SVD / AnimateDiff / Open-Sora 1.0 |
| **3D Full Attention DiT + Flow** | 所有时空 Token 双向全交互（MMDiT / DiT） | **极强（大幅运镜与长程一致性好）** | 固定片段（5–20s） | **极高 ($O(S^2)$)** | **Sora、HunyuanVideo、Wan 2.1/2.2、Veo、CogVideoX** |
| **AR + Diffusion 混合 (Streaming)** | 按时间块（Chunk）自回归因果推进，块内用少步扩散/流匹配去噪 | 强（需防误差漂移） | **极强（可无限/分钟级实时流式）** | 中（支持 KV Cache 复用） | CausVid、Self-Forcing、SkyReels-V2、交互式世界模型 |

> **关键趋势 —— Self-Forcing / Diffusion Forcing**：传统按块自回归视频生成最大的痛点是 **曝光偏差（Exposure Bias）**——训练时喂给模型的是“完美真实历史帧”，推理时喂的是“自己刚生成的略带模糊的上一块”，生成 15 秒后画面迅速崩糊。**Diffusion Forcing** 在训练期对不同帧施加独立随机噪声水平，**Self-Forcing** 则在训练期直接展开自回归 rollout 用自己生成的帧做分布匹配蒸馏，显著缓解了长视频漂移。

## 四、代表模型格局与多维评估

| 阵营 | 代表模型（2025-2026） | 核心特点与定位 |
| --- | --- | --- |
| **海外闭源旗舰** | **Sora**（OpenAI）、**Veo 2 / 3**（Google） | 物理与运镜标杆；Veo 3 引领原生音画+对白联合生成 |
| **国内商业主力** | **可灵 Kling**（快手）、**即梦 Seedance**（字节）、**海螺**（MiniMax）、**Vidu**（生数） | 商业化极快、首尾帧/运镜/多主体一致性与性价比突出 |
| **创意工作流工具** | **Runway**（Gen-3/Gen-4）、**Luma**、**Pika** | 面向影视/广告创作者的角色绑定与局部笔刷编辑 |
| **开放权重标杆** | **Wan 2.1 / 2.2**（阿里，含 MoE 架构探索）、**HunyuanVideo**（腾讯）、**CogVideoX**、**LTX-Video** | 支持私有化微调 LoRA、ControlNet 社区生态活跃 |

### 评估体系：警惕“精选 Demo 幸存者偏差”

- **自动化综合基准（VBench / VBench-2.0）**：拆分为 **画质与美学、主体/背景一致性、运动平滑度、动态幅度（防“生成静止 PPT 骗高一致性分”）、文本跟随、以及物理常识/人体解剖专项**。
- **盲评对战（Video Arena / 专家人评）**：FVD（类似图像 FID）与人类观感相关性已弱；人类对“六根手指、脚不沾地、液体穿模”的恐怖谷效应极度敏感，**随机抽样盲评（禁 cherry-pick）仍是金标准**。

## 五、开放高频题：视频生成 = 世界模型（World Model）吗？

这是多模态与具身智能面试最经典的开放辩论题，高分答法是**客观呈现三派立场 + 给出实证边界**：

| 立场阵营 | 代表人物 / 工作 | 核心主张 | 优势与局限 |
| --- | --- | --- | --- |
| **1. 像素级视频生成派** | OpenAI Sora 技术报告 | 只要数据与 DiT 规模足够大，预测未来像素就会自发涌现 3D 几何与物理因果 | 直观可视化、可直接给人类/策略做数据；但**算力大量浪费在树叶纹理等不可预测高频细节上**，仍频繁穿模 |
| **2. 抽象表征预测派** | Yann LeCun / **V-JEPA / V-JEPA 2** | **不要重建像素**；在冻结/EMA 编码的抽象潜空间里预测被掩码的未来表征，忽略无关细节 | 更契合物理规律抽象与规划控制、算力效率高；缺点是**无法直接渲染直观画面**，依赖表征质量 |
| **3. 动作条件交互环境派** | Google **Genie 2 / 3**、Cosmos、Oasis | 真正的世界模型必须是 **$s_{t+1} = f(s_t, a_t)$（受动作 $a_t$ 驱动的反事实模拟器）** | 可直接作为 RL / 机器人 / 游戏智能体的可交互训练场；长程记忆与精确物理碰撞仍是难题 |

> **克制结论**：纯文本条件的被动视频生成距离“严谨物理因果引擎”仍有差距（外观统计逼真 ≠ 理解牛顿力学）；但加入**动作条件 + 3D 空间记忆 + 物理/强化学习后训练**后，它在**影视内容生产、自动驾驶长尾场景仿真与机器人策略合成**中的工程价值已经成立。

## 六、常见推理踩坑与排障表

| 现象 | 常见根因 | 修复方案 |
| --- | --- | --- |
| **生成视频“极其稳定”，但画面几乎一动不动** | 评测/训练过度偏向帧间一致性，或运动幅度条件/Flow 时间步 shift 过低 | 引入动态幅度过滤（光流得分筛选训练集）、增大 Flow `shift` 参数与运动描述词 |
| **单卡跑 720p 视频直接 OOM 或耗时 10 分钟** | 10 万+ token 3D Full Attention 激活与 KV 极大 | 启用 **FP8 量化 + SageAttention / FlashAttn-3 + VAE Tiling/Slicing + TeaCache**，多卡开 **Ulysses 序列并行** |
| **长视频（> 10s）后半段人脸崩坏、色调发灰** | 滑动窗口自回归曝光偏差（误差逐块累积） | 使用 **I2V 关键帧锚定 + 角色参考特征注入** 或采用 Diffusion/Self-Forcing 架构 |
| **物体被遮挡 1 秒后再出现就变了样** | 模型无显式 3D 场景记忆，超出滑动窗的帧信息丢失 | 缩短无条件生成长度；结合 3D-GS/场景图锚点或全局历史关键帧缓存 |

## 七、延伸阅读

- [扩散模型与图像生成](/multimodal/diffusion)：Flow Matching、CFG 与 MMDiT 数学基础
- [具身智能与 VLA](/advanced/embodied-ai)：世界模型与机器人动作策略结合
- [VLM 架构深挖](/multimodal/vlm-architecture)：视频理解与 3D M-RoPE
- [AI 编译器与图优化](/inference/ai-compiler)：视频 DiT 推理加速与 Kernel 融合

## 八、高频面试追问

**Q1：为什么视频 VAE 必须强调“因果（Causal）”3D 卷积？**
如果使用非因果 3D 卷积，第 1 帧编码时会偷看第 2、3 帧，导致单张静态图片（只有 1 帧）和视频首帧的潜分布不一致，且无法做流式分块生成。**因果 3D VAE** 保证第 $t$ 帧只依赖 $\le t$ 的历史帧，把首帧独立压缩（`1 + (F-1)/4`），**从而用同一套 VAE 无缝统一图像和视频联合训练**（高质量图文数据量比高质量视频大 1–2 个数量级，联合训练至关重要）。

**Q2：为什么 3D Full Attention 比早期“空间 Attn + 时间 Attn 分离”画质和运动好那么多？**
在分离注意力里，时间 Attn 只让**同一像素坐标 `(h, w)`** 跨帧交互；当镜头剧烈平移或物体快速跑过半个屏幕时，第 1 帧 `(10, 20)` 的人脸到第 5 帧已经跑到了 `(10, 80)`，时间 Attn 根本“看不到”它自己，导致拖影、闪烁和形变。**3D Full Attention** 允许任意帧的任意位置直接交互，天然追踪大幅运动与视角切换。

**Q3：为什么开源视频训练里常把视频帧数设成 `49`、`81`、`121` 这种奇怪的奇数？**
因为因果 3D VAE 时间下采样率为 `4×` 且**保留第 1 帧独立编码**，潜帧数为 $1 + (F - 1)/4$。要让 $(F - 1)$ 被 4 整除不留 padding 浪费，总帧数必须满足 **`F = 4k + 1`**（如 $4\times 12 + 1 = 49$、$4\times 20 + 1 = 81$、$4\times 30 + 1 = 121$）。

**Q4：同样做 3D 视频生成，LeCun 的 V-JEPA 为什么反对“预测每一个像素”？**
LeCun 的核心论点是**真实世界存在海量不可预测且与决策无关的随机细节**（如风吹过草坪每根草的精确纹理、汽车尾气烟雾形状）。强迫模型用像素级 MSE/扩散去精确重建它们，会耗费绝大多数容量在表象而非因果上；而在**抽象表征空间**预测（JEPA）可以自动丢弃无关随机性，聚焦物体位置、速度、遮挡与动作后果——更适合机器人规划（当然，若目标本身就是给人类看电影，像素生成仍不可替代）。

**Q5：为什么实际影视/电商生产中，图生视频（I2V）与首尾帧控制的使用率远高于纯文生视频（T2V）？**
纯文本是极度低带宽的模糊描述，很难把商品精确 Logo、模特五官、构图比例和光线全部说死，T2V 抽卡成本极高；工业管线普遍采用 **“先用文生图 / 实拍 + 精修锁定完美首帧（甚至首尾帧） -> 再用 I2V 驱动运动”**，把“美学构图/主体一致”与“动态物理生成”两个难题解耦，一次可用率大幅提升。
