---
title: "VLM 架构深挖：视觉编码器、连接器、动态分辨率与 M-RoPE"
stageId: l3-advanced
trackRole: deep-dive
order: 232
difficulty: 进阶
readingTime: 25 分钟
updated: "2026-12"
prerequisites:
  - text: 多模态大模型总览
    link: /multimodal/multimodal
  - text: 位置编码与 RoPE
    link: /basics/position-encoding
  - text: 多模态 RAG
    link: /rag/multimodal-rag
outcomes:
  - 能够精确拆解 VLM 三大核心模块（ViT / Connector / LLM）以及视觉 token 数量计算公式
  - 能够对比 MLP、Q-Former、Pixel Shuffle 与 Cross-Attention 四类连接器的压缩比与 OCR 保真度
  - 能够区分固定缩放、AnyRes 切片与 Native Dynamic Resolution（NaViT）三种高分辨率方案的取舍
  - 能够解释 3D M-RoPE（时间/高度/宽度）在图文视频统一位置建模中的作用及三阶段训练解冻策略
---

# 多模态大模型架构深挖（VLM）

::: tip 对应主线章节
理解视觉模型如何与文档检索和生产输入管线衔接，请见 **[多模态 RAG](/rag/multimodal-rag)** 与 **[多模态输入管线工程](/engineering/multimodal-input-pipeline)**。
:::

> **定位与姊妹页分工**：本页专注 **VLM 内部模块工程实现（编码器 / 连接器 / 高分辨率切片与动态 token 算例 / M-RoPE / 三阶段训练解冻）**。多模态宏观谱系、CLIP vs SigLIP 损失推导与幻觉治理见姊妹页 [多模态大模型总览](/multimodal/multimodal)；ColPali 视觉 late-interaction 检索见 [多模态 RAG](/rag/multimodal-rag)。

## 一、2025-2026 现状校准：从固定 336×336 迈向原生动态分辨率

早期 VLM（如初代 LLaVA-1.5）强制把所有图片 resize / 裁切成 **`336 × 336`** 正方形——把一张 `1920 × 1080` 的 IDE 截图或 `2480 × 3508` 的 A4 合同硬压扁成小方块，导致**所有小字模糊、长宽比畸变、表格错行**。

2025–2026 年主流开源与闭源 VLM（Qwen2.5-VL / Qwen3-VL、InternVL 2.5/3、Gemma 3、Pixtral、Llama 4）在架构上已形成三大明确收敛：
1. **原生动态分辨率（NaViT / Native Dynamic ViT）替代粗暴缩放**：直接按图像原始长宽比切 Patch，配合 **2D RoPE + 局部窗口注意力（Window Attention）** 避免 ViT 自身在超大图上出现 $O(P^2)$ 算力爆炸。
2. **2×2 空间合并（Pixel Shuffle / Patch Merger）+ 2 层 MLP 成为默认连接器**：把视觉 Token 数直接压成 **1/4**，同时完整保留 2D 空间拓扑（远胜于容易丢空间细节的 Q-Former）。
3. **3D 多模态旋转位置编码（M-RoPE）**：把 RoPE 频率维度拆分给 **时间（T）/ 高度（H）/ 宽度（W）**，让纯文本、任意比例图片与变帧率视频在同一套 LLM 主干中无缝共处。

## 二、VLM 三大核心组件深度拆解

```text
图像 (H x W x 3)
  │
  ▼ [1. Patchify + Vision Encoder (ViT + 2D-RoPE + Window/Full Attn)]
  │    例: patch_size = 14 -> (H/14) x (W/14) 个原始 patch 特征
  ▼ [2. Connector / Spatial Compression (2x2 Pixel Shuffle / Merger + 2-layer MLP)]
  │    把相邻 2x2 patch 拼接后投影到 LLM d_model -> token 数降至 1/4
  ▼
视觉 Token 序列 [ <|vision_start|> v_1, v_2, ..., v_M <|vision_end|> ]
  └─ 与文本 Token 拼接 ──▶ [3. LLM Backbone (3D M-RoPE + GQA + SwiGLU)] ──▶ 文本/坐标输出
```

### 四类连接器（Connector / Projector）横向对比

| 连接器类型 | 压缩方式 | 空间/OCR 保真度 | 视觉 Token 预算 | 代表模型 | 2026 现状 |
| --- | --- | --- | --- | --- | --- |
| **裸 MLP（2 层 Linear + GELU）** | 无压缩 (`1×`) | 极高 | 偏大 | LLaVA-1.5 / 1.6 | 简单基线，高分图易爆窗 |
| **Pixel Shuffle / Patch Merger + MLP** | 相邻 $k \times k$（常 `2×2`）通道重排压缩 **`4×`** | **极高（保留完整 2D 网格）** | **适中可控** | **Qwen2.5-VL、InternVL 2.5/3** | **2026 开源绝对主流** |
| **Q-Former / Perceiver Resampler** | $Q$ 个固定可学习 Query 做交叉注意力（如压到 64/128 个） | **中–弱（密集 OCR 易丢字）** | 固定极小 | BLIP-2、Flamingo、早期 Qwen-VL | 仅适用于摘要/超长视频极端压缩 |
| **Cross-Attention 层间注入** | 不占 LLM 自回归序列长度，每隔几层插 CA 读视觉 KV | 中–高 | **不占主序列** | Flamingo、Llama 3.2-Vision | 冻结文本权重零掉点，但融合灵活性略逊 |

> **为什么 Q-Former 在文档 OCR 场景打不过 Pixel Shuffle + MLP？**
> 把一张包含 800 个汉字的密集发票强行压缩进 **64 个固定 Query 向量**，相当于每个向量要塞进十几个无冗余的数字与标点，信息瓶颈过窄必然丢失精确字符和空间坐标；而 `2×2 Pixel Shuffle` 的 Token 数**随图像有效像素自适应增长**，每个 token 只覆盖 `28×28` 像素的局部邻域，既降了 4× 序列长度又无损保留 2D 排列顺序。

## 三、高分辨率与视频 Token 爆炸：三种方案与精确算例

| 高分辨率策略 | 核心做法 | 优点 | 缺点 | 代表 |
| --- | --- | --- | --- | --- |
| **1. 固定 Resize** | 全图缩放到 `336×336` 或 `448×448` | 实现最简、显存恒定 | 破坏长宽比、密集小字全糊 | LLaVA-1.5 |
| **2. AnyRes / 动态子图切片** | 把大图切成 `m × n` 块标准 tile（如 `448×448`）+ 1 张全局缩略图 | 复用固定尺寸预训练 ViT（如 CLIP/InternViT） | **切缝割裂跨块文字/物体**、padding 浪费 token | LLaVA-NeXT、InternVL、Llama 4 |
| **3. 原生动态分辨率 (NaViT)** | ViT 支持变长 2D Patch 打包（varlen FlashAttn）+ 2D RoPE，约束 `[min_pixels, max_pixels]` | **零长宽比畸变、零切缝割裂、任意分辨率通吃** | 需改写 ViT 位置编码与变长打包 | **Qwen2.5-VL / Pixtral / NaViT** |

### 可运行 Python 算例：对比图片与视频的真实 Visual Token 消耗

```python
import math

def qwen_vl_dynamic_tokens(
    width: int,
    height: int,
    patch: int = 14,
    merge: int = 2,
    min_pixels: int = 256 * 28 * 28,
    max_pixels: int = 1280 * 28 * 28,
) -> dict[str, int]:
    """估算类似 Qwen2.5-VL (patch=14, 2x2 merge => factor=28) 的动态视觉 Token 数。"""
    factor = patch * merge  # 28 px per final visual token side
    h_bar = max(factor, round(height / factor) * factor)
    w_bar = max(factor, round(width / factor) * factor)
    if h_bar * w_bar > max_pixels:
        beta = math.sqrt((height * width) / max_pixels)
        h_bar = max(factor, math.floor(height / beta / factor) * factor)
        w_bar = max(factor, math.floor(width / beta / factor) * factor)
    elif h_bar * w_bar < min_pixels:
        beta = math.sqrt(min_pixels / (height * width))
        h_bar = math.ceil(height * beta / factor) * factor
        w_bar = math.ceil(width * beta / factor) * factor
    grid_h, grid_w = h_bar // factor, w_bar // factor
    return {"resized_w": w_bar, "resized_h": h_bar, "grid_w": grid_w, "grid_h": grid_h, "visual_tokens": grid_h * grid_w + 2}

def video_tokens_estimate(duration_sec: float, fps: float, tok_per_frame: int, temporal_merge: int = 2) -> int:
    """估算视频抽帧 + 3D 时空合并 (如每 2 帧合并) 后的总视觉 Token 数。"""
    frames = max(1, int(duration_sec * fps))
    merged_groups = math.ceil(frames / temporal_merge)
    return merged_groups * tok_per_frame

print("1080p 截图 (max=1280 tok):", qwen_vl_dynamic_tokens(1920, 1080))
print("A4 扫描页 (2480x3508)     :", qwen_vl_dynamic_tokens(2480, 3508, max_pixels=2048 * 28 * 28))
print("10 分钟视频 @ 1fps (256 tok/frame, t_merge=2):", video_tokens_estimate(600, 1.0, 256, 2))
```

> **视频算力直观感受**：1 段仅 **10 分钟**的视频，哪怕按 `1 fps` 抽帧（600 帧）、每帧压缩到 `256` tokens 并做 `2` 帧时间池化，仍高达 **`76,800` visual tokens**。因此长视频理解必须依赖 **动态帧率抽样 + 3D 卷积时空 Patch 合并 + SlowFast 双路径（高帧率低分看动作 + 低帧率高分看细节）+ Token 剪枝/合并**。

## 四、3D M-RoPE（多模态旋转位置编码）与三阶段训练配方

### 4.1 为什么 1D RoPE 不够用？

把一张 `H × W` 网格图像按行拉平成 1D 序列后，**视觉上紧挨着上下两行的两个像素块 `(r, c)` 与 `(r+1, c)`，在 1D 位置索引里却隔了整整 `W` 个位置**。**M-RoPE（Multimodal RoPE）** 将每个注意力头的 `d_head` 维拆成三组子空间：
- **纯文本 token**：`(T, H, W)` 三个位置 ID 取**完全相同的递增整数 `(p, p, p)`**，**严格退化为标准 1D RoPE**，完美兼容纯文本预训练知识；
- **静态图像 token**：`T` 固定，`H` 按行号递增，`W` 按列号递增，显式编码 2D 空间邻接关系；
- **视频 token**：`T` 按绝对时间戳/帧组递增（如支持真实秒级时间感知），`H/W` 编码帧内 2D 空间位置。

### 4.2 现代 VLM 标准三阶段训练与解冻策略

| 阶段 | 解冻模块 | 典型数据规模与形态 | 核心目标 |
| --- | --- | --- | --- |
| **Stage 1: 跨模态对齐预热** | **仅训 Connector**（冻结 ViT 与 LLM） | 1M–10M 图文 Caption 对 | 避免随机初始化的 Connector 产生巨型噪声梯度摧毁 ViT 与 LLM 预训练权重 |
| **Stage 2: 多模态全量继续预训练** | **全量解冻（ViT 低 lr + Connector + LLM）** | 数百 B – 数 T tokens（交错图文、OCR、图表、GUI、纯文本回放） | 真正打通跨模态细粒度感知（OCR/坐标定位/数学图），**纯文本混比防退化** |
| **Stage 3: 多模态 SFT + 偏好/RLVR** | 全量或 LoRA（LLM + 可选 ViT） | 高质量多轮指令 + 推理/定位 RLVR + DPO | 对齐指令遵循、抑制物体幻觉、激发视觉慢思考 |

## 五、推理优化与常见踩坑排障表

| 现象 | 常见根因 | 修复方案 |
| --- | --- | --- |
| **ViT 处理一张 4K 长截图时直接 OOM 或耗时 4 秒** | 原生动态 ViT 全层用全局自注意力，$4096/14 \approx 292 \to 85\text{K}$ patch，注意力矩阵平方爆炸 | 设置合理的 **`max_pixels`** 上限；选用含 **Window Attention** 的 ViT（如 Qwen2.5-VL 仅少数层全局 Attn） |
| **微调 VLM 时直接一步全解冻，Loss 飙升或英文崩盘** | 跳过 Stage 1 预热，未对齐的随机投影层把破坏性梯度反传进主干 | 严格先冻结主干预热 Connector，Stage 2 对 ViT 施加 **0.1×–0.2× 的更小学习率** |
| **多轮追问同一张图，vLLM 每轮都重算 ViT 特征** | 未开启 **Multi-Modal Prefix Caching / ViT Embedding Cache** | 开启推理引擎多模态前缀缓存，确保图片放在稳定前缀位置且字节哈希一致 |
| **微调 OCR 任务时模型把图片里的坐标全算偏** | 训练前图片 resize 改变了宽高比，但标注 `bbox` 仍按原图绝对像素未同步变换 | 统一使用 **归一化 `[0, 1000]` 相对坐标** 或随动态 `resized_w/h` 同步重映射标注 |
| **vLLM/SGLang 批量推理混入“纯文本 + 多图请求”延迟抖动** | 单个多图请求的 ViT 编码阻塞整个 Decode 批次 | 限制 `--limit-mm-per-prompt`，开启 **Chunked Prefill**，超大集群可考虑 **Encode-Prefill-Decode（EPD）分离** |

## 六、延伸阅读

- [多模态大模型总览](/multimodal/multimodal)：CLIP / SigLIP 对比损失与幻觉治理
- [位置编码与 RoPE](/basics/position-encoding)：1D RoPE 推导与 3D M-RoPE 数值验证
- [多模态 RAG](/rag/multimodal-rag)：ColPali / ColQwen2 跳 OCR 的视觉文档检索
- [Computer Use Agent](/agent/computer-use)：VLM 坐标 Grounding 与 GUI 交互循环

## 七、高频面试追问

**Q1：为什么 Qwen2.5-VL 等新一代 VLM 要在 ViT 里大部分层用局部 Window Attention，只在少数层保留 Full Attention？**
在原生动态分辨率下，如果一张超高分海报或长截图包含 `10,000+` 个原始 patch，24–32 层 ViT 全部跑全局 $O(P^2)$ 注意力会成为严重的 Prefill 算力与显存瓶颈。改用**局部窗口注意力（线性复杂度 $O(P)$）**提取细粒度笔画与纹理，仅在均匀分布的 **4 层左右保留全局注意力**交换跨图语义，能在几乎不掉 OCR 精度的前提下大幅加速视觉编码。

**Q2：LLaVA 的“Stage 1 必须冻结 ViT 和 LLM，只训 MLP Connector”背后是什么梯度直觉？**
刚拼接时，ViT 和 LLM 都是训练得很好的高质量表征网络，但中间的 MLP 权重是**随机噪声**。第一步前向输出的“视觉 token”对 LLM 来说是彻底乱码，会产生**极大且方向混乱的反向梯度**；如果不冻结，这股噪声梯度会瞬间把 ViT 和 LLM 精心学出的预训练特征冲坏（灾难性遗忘）。先冻结主干把“翻译器”对齐，再联合微调才能稳步增益。

**Q3：AnyRes 切子图方案为什么要额外加 1 张“全局低清缩略图”？**
如果不加全局缩略图，模型只能分别看到 `2×3 = 6` 张孤立的局部切片，容易丢失整体版面布局、跨块物体的全局位置关系以及“一共几个人”的整体感；附加 1 张全局缩略图负责**提供低频全局骨架（What & Where）**，高清子图切片负责**提供高频局部细节（小字 OCR 与纹理）**，二者互补。

**Q4：为什么早期 BLIP-2/LLaVA 习惯冻结 ViT，而 2025 旗舰 VLM 在 Stage 2 普遍选择解冻 ViT？**
开源 CLIP ViT 是在互联网 `alt-text` 粗粒度图注上预训练的——它很擅长分辨“猫 vs 狗”，但**对密集中文 OCR、数学公式符号、UI 按钮细小图标和精确空间坐标严重欠拟合**。只有在大规模高质 OCR/文档/图表数据上以较小学习率解冻 ViT，视觉编码器本身才能学出细粒度字符与几何表征。

**Q5：在推理服务侧，EPD（Encode-Prefill-Decode）分离相对 PD 分离多解决了什么问题？**
在纯文本服务里只有 Prefill 与 Decode；多模态服务中 **Vision Encoder（ViT）** 的计算模式和内存特征与 LLM 完全不同（例如批量 4K 图片/长视频帧编码耗时波动极大且无需 KV Cache）。**EPD 分离**将 ViT 编码剥离到独立弹性节点，产出压缩后的视觉 embedding 直接缓存并传给 Prefill 节点，避免视频/高清图编码拖垮纯文本与 Decode 尾延迟。
