---
title: "扩散模型与图像生成：Latent Diffusion、DiT/MMDiT 与 Flow Matching"
stageId: l3-advanced
trackRole: deep-dive
order: 233
difficulty: 进阶
readingTime: 26 分钟
updated: "2026-12"
prerequisites:
  - text: 多模态大模型总览
    link: /multimodal/multimodal
  - text: Transformer 架构详解
    link: /basics/transformer
  - text: LoRA / QLoRA 详解
    link: /finetuning/lora
outcomes:
  - 能够写出 DDPM 前向加噪闭式公式与去噪训练目标，并对比 GAN / VAE / Diffusion 三代生成模型
  - 能够解释 Latent Diffusion（VAE 潜空间）将计算量压降数十倍的精确像素-潜空间算例
  - 能够推导 Flow Matching / Rectified Flow 直线速度场目标，并阐明其相对弯曲 SDE 路径的优势
  - 能够拆解 U-Net -> DiT / MMDiT 架构演进、CFG 公式、采样加速与 ControlNet / LoRA 可控生成
---

# 扩散模型与图像生成

::: tip 对应主线章节
若想进一步了解“扩散思想如何反向应用到纯文本语言生成（dLLM）”，请见 **[扩散语言模型（Diffusion LLM）](/advanced/diffusion-llm)**；扩展到时间维度请见 **[视频生成与世界模型](/multimodal/video-generation)**。
:::

> **定位与姊妹页分工**：本页聚焦 **图像生成与扩散/流匹配核心原理（DDPM、LDM、CFG、DiT/MMDiT、Flow Matching / Rectified Flow、采样加速与可控微调）**。视觉理解模型见 [VLM 架构深挖](/multimodal/vlm-architecture)；时空扩散视频生成见 [视频生成](/multimodal/video-generation)；文本扩散见 [扩散语言模型](/advanced/diffusion-llm)。

## 一、2025-2026 现状校准：Flow Matching + MMDiT 全面取代传统 U-Net DDPM

2022 年 Stable Diffusion 1.5 确立了 `CLIP + U-Net + 8× VAE + DDPM` 经典配方；到 2025–2026 年，主流高画质开源与商用文生图模型（**FLUX、SD 3.5、Qwen-Image、HunyuanImage、HiDream** 等）已全面完成代际切换：

1. **训练目标：DDPM (SDE $\epsilon$-pred) -> Flow Matching / Rectified Flow (ODE $v$-pred)**：用从纯噪声指向真实数据的**直线传输路径**替代弯曲加噪曲线，显著减少采样步数并提升高分辨率稳定性。
2. **去噪骨干：卷积 U-Net -> DiT / MMDiT**：把潜变量切成 Patch 交给 Transformer，具备平滑的 Scaling Law；双流/单流融合的 **MMDiT** 使复杂长提示词跟随与**图像内精准中英文文字渲染**实现质变。
3. **文本编码器升级**：从单一 77-token CLIP 升级为 **强 LLM / VLM 文本编码器**（如 T5-XXL / Qwen / Llama）+ CLIP 联合条件，突破短词限制与复杂空间关系理解。
4. **两条生成范式竞争合流**：一边是专业级可控 **DiT + Flow Matching**（影视/电商/设计工作流主力，配合 LoRA / ControlNet）；另一边是 **Omni 原生多模态生图**（如 GPT Image / Gemini 原生图像输出，强在世界知识、指令编辑与多轮对话一致性）。

## 二、核心数学：DDPM vs Flow Matching / Rectified Flow

### 2.1 三代图像生成范式对比

| 生成范式 | 核心机制 | 训练稳定性 | 生成质量 / 多样性 | 推理步数 | 核心短板 |
| --- | --- | --- | --- | ---: | --- |
| **VAE** | 编码器压到高斯先验 + 解码器重构 | 高 | 偏模糊 / 好 | 1 | 逐像素 MSE 损失导致高频细节平滑 |
| **GAN** | 生成器与判别器极大极小博弈 | **差（易模式崩溃）** | 高 / **多样性受限** | 1 | 难扩展到开放域亿级图文 |
| **DDPM 扩散** | 马尔可夫加噪 + 预测噪声 $\epsilon_\theta$ | **高** | **极高 / 极好** | 20–1000 | 路径弯曲，原始步数多 |
| **Flow Matching** | 确定性 ODE 学习直线速度场 $v_\theta$ | **极高** | **极高 / 极好** | **4–28** | 需较高显存（配合 VAE + 量化缓解） |

### 2.2 DDPM 经典前向闭式解与目标

给定真实潜变量 $x_0$ 与噪声调度 $\alpha_t = 1 - \beta_t, \; \bar{\alpha}_t = \prod_{s=1}^t \alpha_s$，无需逐步迭代，**一步即可采出任意时刻 $t$ 的加噪样本**：

$$x_t = \sqrt{\bar{\alpha}_t}\, x_0 + \sqrt{1 - \bar{\alpha}_t}\, \epsilon, \qquad \epsilon \sim \mathcal{N}(0, I)$$

网络学习最小化噪声预测均方误差：$\mathcal{L}_{\text{DDPM}} = \mathbb{E}_{t, x_0, \epsilon}\!\big[\|\epsilon - \epsilon_\theta(x_t, t, c)\|_2^2\big]$。

### 2.3 Flow Matching / Rectified Flow（2025-2026 主流）

在真实样本 $x_0$ 与高斯噪声 $x_1 \sim \mathcal{N}(0, I)$ 之间直接做**线性插值**（$t \in [0, 1]$）：

$$x_t = (1 - t)\, x_0 + t\, x_1, \qquad \frac{\mathrm{d}x_t}{\mathrm{d}t} = x_1 - x_0$$

网络 $v_\theta(x_t, t, c)$ 直接拟合这条直线的**目标速度场（Velocity）**：

$$\mathcal{L}_{\text{RF}} = \mathbb{E}_{t, x_0, x_1}\!\Big[\big\| (x_1 - x_0) - v_\theta(x_t, t, c) \big\|_2^2\Big]$$

（注：不同论文有时约定 $t=0$ 为噪声、$t=1$ 为数据，速度符号相应相反为 $x_0 - x_1$，几何本质完全一致。）**Logit-Normal 时间步采样**（SD3/FLUX）会给信息最关键的**中间时刻 $t \approx 0.5$** 分配更高训练权重，而不是均匀采样。

### 2.4 Classifier-Free Guidance（CFG）公式

训练时以约 `10%` 概率随机把文本条件 $c$ 置空（$\varnothing$），使同一网络同时学会有条件与无条件预测；推理时用引导系数 $w > 1$（常见 `3.5–7.5`）沿条件方向外推：

$$\tilde{v}(x_t, t, c) = v_\theta(x_t, t, \varnothing) + w \cdot \Big(v_\theta(x_t, t, c) - v_\theta(x_t, t, \varnothing)\Big)$$

> **CFG 代价与 Guidance Distillation**：标准 CFG 每步必须做 **2 次前向**（有条件 + 无条件，算力翻倍）。**FLUX.1-dev** 等现代模型采用 **CFG 蒸馏**：把目标引导强度 `w` 作为标量嵌入直接喂给模型，**单次前向即可输出等效 CFG 结果**，推理速度直接快 2×。

## 三、Latent Diffusion、U-Net vs DiT / MMDiT 与显存算例

直接在 `1024 × 1024 × 3` 像素空间跑自注意力有超过 **100 万像素**，计算量完全不可承受。**Latent Diffusion** 先用 VAE 编码器做 **`f=8` 倍空间下采样**（通道扩至 `C=4` 如 SD1.5/SDXL，或 **`C=16`** 如 SD3/FLUX 以大幅改善小字与人脸重建），压缩后潜空间仅为 `128 × 128 × 16`（总标量数相比 `1024×1024×3` 缩减 **`12×`**；若 `C=4` 则缩减 **`48×`**；若 DiT 再打 `2×2` patch，注意力序列仅 **`64×64 = 4,096` tokens**）。

```text
U-Net (SD1.5/SDXL):   仅图像走卷积主干，文本通过单向 Cross-Attention 被动注入 (文本特征自身不更新)
MMDiT (SD3 / FLUX):   [图像 Patch Token]  <==== 联合双向 Self-Attention ====>  [文本 Token]
                       (独立 QKV/MLP 权重)                                      (独立 QKV/MLP 权重)
                       ──▶ 图文在每一层深度双向交互，空间方位与文字拼写能力飞跃
```

### 最小可运行示例：Rectified Flow Euler 采样与 CFG 引导

```python
import random

def rectified_flow_euler_demo(
    target_mean: list[float], steps: int = 8, cfg_scale: float = 4.0, seed: int = 7
) -> list[float]:
    """用一维/二维玩具分布演示 Rectified Flow ODE 欧拉逆向积分 (t: 1 -> 0) 与 CFG。"""
    rng = random.Random(seed)
    # 从 t=1 标准高斯噪声出发
    x = [rng.gauss(0.0, 1.0) for _ in target_mean]
    dt = 1.0 / steps

    def v_cond(xt: list[float], t: float) -> list[float]:
        # 解析理想速度场示意: 指向条件目标 target_mean (v = x_1 - x_0 => 沿 -v 走向 x_0)
        return [(xi - mu) / max(t, 1e-3) * t for xi, mu in zip(xt, target_mean)]

    def v_uncond(xt: list[float], t: float) -> list[float]:
        # 无条件速度场指向原点先验 0
        return [xi * t for xi in xt]

    for i in range(steps):
        t = 1.0 - i * dt
        vc = v_cond(x, t)
        vu = v_uncond(x, t)
        # Classifier-Free Guidance 组合
        v_guided = [u + cfg_scale * (c - u) for c, u in zip(vc, vu)]
        # 从 t 走到 t - dt: x_{t-dt} = x_t - dt * v
        x = [xi - dt * vi for xi, vi in zip(x, v_guided)]
    return [round(v, 3) for v in x]

print("Target=[2.0, -1.5] | w=1.0 (no CFG):", rectified_flow_euler_demo([2.0, -1.5], steps=20, cfg_scale=1.0))
print("Target=[2.0, -1.5] | w=3.5 (CFG)   :", rectified_flow_euler_demo([2.0, -1.5], steps=20, cfg_scale=3.5))
```

## 四、采样加速与可控生成生态

| 类别 | 代表技术 | 核心机制 | 典型步数 / 效果 |
| --- | --- | --- | --- |
| **免训练 ODE 求解器** | DDIM、DPM-Solver++、UniPC、Euler | 高阶数值积分求解概率流 ODE | 15–30 步（无损/近无损） |
| **步数蒸馏** | LCM、ADD / LADD（对抗扩散蒸馏）、DMD2、Consistency Models | 教师多步轨迹蒸馏到学生 1–4 步 | **1–4 步**（如 FLUX.1-schnell） |
| **结构条件控制** | **ControlNet**、T2I-Adapter | 复制编码分支 + **零卷积（Zero-Conv）** 注入边缘/深度/姿态/线稿 | 精确构图与姿态锁死 |
| **风格 / IP / 角色定制** | **LoRA**、IP-Adapter、FLUX Kontext / 图像参考 | 注入低秩旁路或参考图交叉注意力 | 几 MB 权重定制品牌画风/人物脸 |
| **局部与语义编辑** | Inpainting、SDEdit、Mask 混合去噪 | 仅对掩码区域重加噪去噪，保持背景潜变量 | 电商换背景、局部修图 |

## 五、常见踩坑与排障表

| 现象 | 常见根因 | 修复方案 |
| --- | --- | --- |
| **画面过饱和、色块炸裂、边缘伪影严重** | **CFG `guidance_scale` 调得过高**（外推超出真实数据流形） | 降低 `w`（SDXL 常 5–7.5，SD3/FLUX 常 2.5–4.5），或启用 Dynamic Thresholding / CFG-Zero |
| **生成图片中英文文字乱码、笔画扭曲** | 沿用 SD1.5/SDXL 4 通道 VAE + 弱 CLIP 文本塔，高频细节与拼写丢失 | 升级 **16 通道 VAE + MMDiT + 强 LLM 编码器**（FLUX / SD3.5 / Qwen-Image）或原生 Omni 生图 |
| **换了蒸馏版 4 步模型却仍设 `steps=30, cfg=7.5`，画面糊掉** | 蒸馏模型（schnell / Turbo / LCM）已内置步数与引导映射 | 严格遵循蒸馏版配方（如 `steps=4, cfg=0–1.0`） |
| **多卡/单卡推理 `12B DiT` 显存不足 24G OOM** | FP16 权重 `24 GB` + T5-XXL `9 GB` 超出单卡容量 | 开启 **FP8 / NF4 权重量化** + 文本编码器 CPU Offload + **TeaCache**（缓存相邻步残差提速 1.5–2×） |
| **人物/角色跨多张图“换脸”不一致** | 纯文生图随机种子独立采样，缺乏身份锚定 | 结合 **参考图 IP-Adapter / 角色 LoRA（15–30 张精标图） / 原生编辑模型** |

## 六、延伸阅读

- [视频生成与世界模型](/multimodal/video-generation)：把 DiT + Flow Matching 扩展到 3D 时空
- [扩散语言模型（Diffusion LLM）](/advanced/diffusion-llm)：离散掩码扩散用于并行文本生成
- [LoRA / QLoRA 详解](/finetuning/lora)：画风/人物 LoRA 与 LLM LoRA 共享同一低秩原理
- [多模态大模型总览](/multimodal/multimodal)：Unified 理解+生成融合趋势

## 七、高频面试追问

**Q1：Flow Matching / Rectified Flow 相比传统 DDPM 为什么采样步数少得多？**
传统 DDPM 的加噪-去噪轨迹受噪声调度 $\bar{\alpha}_t$ 影响在数据空间中**高度弯曲**，欧拉等数值求解器必须用极小步长（几十到上百步）才不会偏离流形；Rectified Flow 直接沿两点间最短**直线** $x_t = (1-t)x_0 + t x_1$ 训练速度场（经 Reflow 重排后进一步消除路径交叉），曲率极低，因此大步长离散积分（10–20 步甚至蒸馏后 4 步）依然精确。

**Q2：SD3 / FLUX 为什么把 VAE 潜空间通道数从 4 通道（SD1.5/SDXL）扩到 16 通道？**
VAE 的压缩质量决定了**任何 Latent Diffusion 模型画质的硬上限**（去噪再准，VAE 解码还原不出来也白搭）。4 通道 VAE（48× 总压缩）对小号文字、远景人脸五官和精细纹理信息损失严重；扩到 **16 通道**（12× 总压缩）大幅提升重构 PSNR/rFID，让高分辨率文字渲染成为可能（代价是潜变量分布变复杂，需要更大容量的 DiT 骨干去拟合）。

**Q3：ControlNet 里的“Zero-Convolution（零卷积）”初始化起什么作用？和 LoRA 有什么相似之处？**
Zero-Conv 是把权重与偏置都**初始化为 0** 的 `1×1` 卷积层。训练第 0 步时，控制分支输出恒为 0，主干去噪网络完全不受随机噪声干扰、100% 保留预训练画质；随后随着梯度反传平滑引入边缘/姿态条件。这与 **LoRA 将矩阵 $B$ 初始化为 0（初始 $\Delta W = BA = 0$）** 背后的“恒等映射安全启动”思想完全同源。

**Q4：为什么 DALL-E 3 / FLUX 等模型的提示词遵循能力比早期 SD1.5 强了一个时代？**
不仅是骨干换成了 MMDiT，同等重要的是**数据侧的密集重描述（Dense Re-captioning）**。早期互联网爬取的 `alt-text` 极短且含噪（如 `"IMG_2041 beach"`），导致模型学会忽略长提示里的细节；用强 VLM 给数亿训练图重新生成包含主体、方位、光照、文字、构图的精准长描述，配合强文本编码器（T5/LLM），才彻底打通了精细指令跟随。

**Q5：为什么不能直接把扩散模型的 `CFG scale` 设成 20 让它“绝对听话”？**
从公式 $\tilde{v} = v_\varnothing + w(v_c - v_\varnothing)$ 可见，$w$ 本质上是**锐化隐式分类器后验 $p(c|x_t)^w$**。当 $w$ 过大时，每一步去噪更新都被推向条件概率极端的局部角落，潜变量方差迅速越界（超出 VAE 训练见过的分布范围），解码后就会出现**颜色过饱和、对比度爆表、高频纹理烧焦和构图单一（多样性归零）**。
