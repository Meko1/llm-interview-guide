---
title: "多模态大模型总览：对比学习、VLM 演进、原生全模态与幻觉治理"
stageId: l3-advanced
trackRole: deep-dive
order: 231
difficulty: 基础
readingTime: 23 分钟
updated: "2026-12"
prerequisites:
  - text: 经典模型盘点与架构谱系
    link: /models/classic-models
  - text: Attention 与变体
    link: /basics/attention
  - text: 2025-2026 前沿模型盘点
    link: /models/frontier-models-2025
outcomes:
  - 能够厘清判别/检索式多模态（CLIP/SigLIP）、理解式 VLM 与原生全模态（Omni Any-to-Any）的谱系边界
  - 能够写出 CLIP 对称 InfoNCE 与 SigLIP Sigmoid 对比损失的核心差异与工程优势
  - 能够对比“适配器拼接路线”与“原生早期融合路线”的训练成本、融合深度与统一生图演进
  - 能够归因多模态物体幻觉与 OCR/图表错读，并给出数据、高分辨率与解码/评测治理方案
---

# 多模态大模型总览

::: tip 对应主线章节
从企业应用视角把多模态能力接入文档解析、检索与 Agent 工具链，请见 **[L3-01 进阶 RAG 与混合检索](/learn/l3-advanced/01-advanced-rag)** 与 **[多模态输入管线工程](/engineering/multimodal-input-pipeline)**。
:::

> **定位与姊妹页分工**：本页是 **多模态板块总纲（Concept Home）**，涵盖对比学习基石（CLIP / SigLIP）、多模态路线分化、原生全模态与物体幻觉治理。VLM 底层编码器、连接器（MLP / Q-Former / Pixel Shuffle）、动态分辨率与 M-RoPE 数学深挖见 [VLM 架构深挖](/multimodal/vlm-architecture)；图像生成见 [扩散模型](/multimodal/diffusion)；语音见 [语音大模型](/multimodal/speech)；视频见 [视频生成与世界模型](/multimodal/video-generation)；文档视觉检索见 [多模态 RAG](/rag/multimodal-rag)。

## 本板块专题导航

| 专题页面 | 聚焦内容 |
| --- | --- |
| [VLM 架构深挖](/multimodal/vlm-architecture) | ViT/SigLIP、连接器对比、AnyRes / 动态分辨率、M-RoPE 与三阶段训练 |
| [扩散模型与图像生成](/multimodal/diffusion) | Latent Diffusion、Flow Matching / Rectified Flow、DiT/MMDiT、CFG |
| [语音大模型](/multimodal/speech) | Mel / 语义 token / 声学 RVQ token、Whisper、CosyVoice、级联 vs 端到端 |
| [视频生成与世界模型](/multimodal/video-generation) | 3D 视频 VAE、时空 Patch、Sora/Veo/Wan/HunyuanVideo 与 V-JEPA 争议 |

## 一、2025-2026 现状校准：从“看图说话”迈向“原生全模态与视觉思考”

多模态模型经历了三代跃迁：
1. **2021–2022 检索对齐期（CLIP / BLIP）**：把图像和文本映射到共享向量空间，擅长零样本分类与图文检索，不能自由对话推理。
2. **2023–2024 外挂眼睛期（LLaVA / Qwen-VL / InternVL）**：在冻结/微调的纯文本 LLM 前面拼接 `ViT + Projector`，以极低成本解锁 VQA、OCR、图表与 GUI 理解。
3. **2025–2026 原生全模态与“用图像思考”期**：
   - **Omni 统一理解与生成**：GPT-4o/5、Gemini 2.5、Qwen2.5-Omni、Llama 4 在预训练期即混合图文音视频（部分实现 **Unified Understanding + Native Image/Audio Output**，既能看图推理也能直接多轮改图）。
   - **Visual Reasoning（视觉慢思考）**：结合 RLVR 与工具调用（缩放裁剪局部图像、画辅助线、写 Python 分析图表），大幅提升复杂几何、工程图纸与密集票据准确率。
   - **GUI / Computer Use 落地**：高分辨率定位（Grounding，直接输出点击坐标或 bbox）让 VLM 成为操作手机与桌面软件的 [Computer Use Agent](/agent/computer-use) 底座。

## 二、对比学习基石：CLIP vs SigLIP

几乎所有现代 VLM 与文生图模型，都直接或间接站在 **图文对比学习** 的肩膀上。在一个含 $N$ 个匹配图文对 $(I_i, T_i)$ 的 Batch 中，分别经图像编码器与文本编码器得到 L2 归一化向量 $u_i, v_i \in \mathbb{R}^d$，相似度矩阵为 $S_{ij} = \tau \cdot u_i^{\top} v_j$（$\tau$ 为可学习温度倒数）：

- **CLIP（对称 InfoNCE / Softmax 损失）**：把每行（图搜文）和每列（文搜图）都当成 $N$ 分类问题，拉近对角线 $N$ 个正例、推远 $N^2 - N$ 个负例：

$$\mathcal{L}_{\text{CLIP}} = \frac{1}{2N} \sum_{i=1}^{N} \left[ -\log \frac{e^{S_{ii}}}{\sum_{j=1}^N e^{S_{ij}}} - \log \frac{e^{S_{ii}}}{\sum_{j=1}^N e^{S_{ji}}} \right]$$

- **SigLIP / SigLIP 2（Google，逐对 Sigmoid 损失）**：CLIP 的 Softmax 必须在全集群做昂贵的 `AllGather` 才能算分母，且极度依赖超大 Batch（如 `32,768`）。SigLIP 把每对 $(i, j)$ 视为**独立二分类**（正例 $z_{ij}=+1$，负例 $z_{ij}=-1$，加可学习偏置 $b$）：

$$\mathcal{L}_{\text{SigLIP}} = -\frac{1}{N} \sum_{i=1}^{N} \sum_{j=1}^{N} \log \sigma\!\big(z_{ij} (S_{ij} + b)\big)$$

| 对比维度 | CLIP (OpenAI) | SigLIP / SigLIP 2 (Google) |
| --- | --- | --- |
| **损失函数** | 对称 Softmax（行/列全局归一） | 独立逐对 Sigmoid（二分类） |
| **对超大 Batch 依赖** | 高（常需 32K） | **低（中小 Batch 同样稳定，易分块通信）** |
| **多语言与细粒度 OCR** | 早期偏英文 | **SigLIP 2 融合 Captioning + 自蒸馏，OCR/定位更强** |
| **代表采用方** | 早期 LLaVA / SD 1.5 | **PaliGemma / Gemma 3 / LLaVA-OneVision / 众多 2025 VLM** |

### 最小可运行对照：CLIP vs SigLIP 损失（纯 Python）

```python
import math

def clip_vs_siglip_loss(sim_matrix: list[list[float]], temp: float = 10.0, bias: float = -5.0) -> dict[str, float]:
    """给定 N x N 归一化余弦相似度矩阵，对比 CLIP InfoNCE 与 SigLIP Sigmoid 损失。"""
    n = len(sim_matrix)
    # 1. CLIP: 行方向 + 列方向 Softmax 交叉熵
    row_loss = 0.0
    col_loss = 0.0
    for i in range(n):
        logits_r = [temp * sim_matrix[i][j] for j in range(n)]
        mr = max(logits_r)
        row_loss += -(logits_r[i] - (mr + math.log(sum(math.exp(x - mr) for x in logits_r))))

        logits_c = [temp * sim_matrix[j][i] for j in range(n)]
        mc = max(logits_c)
        col_loss += -(logits_c[i] - (mc + math.log(sum(math.exp(x - mc) for x in logits_c))))
    clip_l = 0.5 * (row_loss + col_loss) / n

    # 2. SigLIP: 逐对 Sigmoid 二分类损失（无需全局 Softmax 分母）
    sig_sum = 0.0
    for i in range(n):
        for j in range(n):
            z = 1.0 if i == j else -1.0
            x = z * (temp * sim_matrix[i][j] + bias)
            # 数值稳定 -log(sigmoid(x)) = log(1 + exp(-x))
            sig_sum += math.log1p(math.exp(-x)) if x >= 0 else (-x + math.log1p(math.exp(x)))
    return {"clip_loss": round(clip_l, 4), "siglip_loss": round(sig_sum / n, 4)}

# 理想对角线高相似矩阵
S = [[0.85, 0.10, -0.05], [0.08, 0.82, 0.12], [-0.03, 0.09, 0.88]]
print(clip_vs_siglip_loss(S))
```

## 三、四类多模态系统架构全景对比

| 路线 | 结构特征 | 支持模态输出 | 训练成本 | 代表模型 | 典型场景 |
| --- | --- | --- | ---: | --- | --- |
| **双塔对比检索** | 独立 Image/Text Encoder | 无（输出向量） | 中 | CLIP、SigLIP 2、BGE-VL | 以图搜图、零样本分类、视觉骨干 |
| **适配器式 VLM** | 预训练 ViT + Projector + LLM | 文本 | **低（性价比高）** | LLaVA、InternVL、Qwen2.5-VL | OCR、文档理解、私有化微调 |
| **交叉注意力 VLM** | 冻结 LLM 层间插 Cross-Attention | 文本 | 中 | Flamingo、Llama 3.2-Vision | 保持纯文本权重完全不掉点 |
| **原生多模态 / Unified** | 预训练早期融合 / 统一多模态解码 | **文本 + 图像 + 语音** | **极高** | Gemini 2.5、GPT-4o/5、Qwen-Omni | 实时音视频对话、交错图文创作与编辑 |

> **关键权衡 —— 统一生图（Unified Understanding & Generation）的两大实现**：1）**离散视觉 Tokenizer（VQ-VAE）全自回归**（如 Chameleon/Emu3）统一简洁但细节重建受限于码本量化；2）**自回归主干 + 扩散/Flow Matching 解码头（如 Transfusion / BAGEL / 混合 MoT）**，理解走连续 ViT 特征、生图走连续潜空间去噪，成为 2025–2026 兼顾理解与高画质的主流思路。

## 四、多模态幻觉（Object / Attribute / OCR Hallucination）

VLM 的幻觉比纯文本模型更隐蔽：典型表现是**“看都不看，直接靠语言先验脑补”**（例如看到餐桌和叉子，就自信回答图里有“勺子”；看到著名 Logo 的改图，直接按记忆念出原品牌字样）。

| 幻觉类型 | 典型症状 | 核心根因 | 针对性治理手段 |
| --- | --- | --- | --- |
| **物体幻觉（存在性）** | 编造图中根本没有的物体 | 语言共现先验压过弱视觉信号 | 负面/缺席样本微调、**视觉偏好对齐（RLHF-V / DPO）**、对比解码（VCD） |
| **属性/计数错误** | 把 5 个苹果数成 4 个、颜色张冠李戴 | ViT patch 下采样丢失局部空间位置 | 提高动态分辨率、先输出每个目标的 **`bbox` 坐标再计数** |
| **密集 OCR / 表格串行** | 财报数字小数点错位、跨列对齐错误 | 图片被缩得太小（< 512px）或长宽比拉伸 | 保持原宽高比切片 / 专用文档解析器（MinerU / PaddleOCR / VLM 路由） |
| **视觉提示注入** | 图片里藏白色小字诱导 Agent 执行恶意操作 | 视觉 token 同样进入统一自注意力 | 见 [提示注入攻防](/prompt/prompt-injection) 与 [多模态输入管线](/engineering/multimodal-input-pipeline) |

常用评测基准：**POPE / HallusionBench**（专测物体与视觉错觉幻觉）、**MMMU / MMStar**（学科多模态推理，防纯文本猜对）、**DocVQA / ChartQA / OCRBench**（文档图表与 OCR）、**MathVista**（视觉数学）。

## 五、常见落地踩坑与排障表

| 现象 | 常见根因 | 修复方案 |
| --- | --- | --- |
| **把 PDF 扫描件直接丢给低分辨率接口，数字全错** | 默认 `detail: low` 把整页 A4 压成 512×512（仅 ~85 tokens），小字糊成马赛克 | 对票据/财报强制高分辨率或按栏裁切；对比“OCR+文本模型”与“高分 VLM”成本精度 |
| **多图对话 Token 账单比预期贵 10 倍** | 未统计单张高清图消耗 **1,000–2,500 visual tokens**，20 张图每轮历史重复计费 | 按任务设 `max_pixels` 上限；历史轮次过期图片替换为文字摘要或走 Prefix Caching |
| **用多模态模型后，原本的纯文本代码/数学能力下降** | 后期微调全量解冻 LLM 且纯文本回放数据占比过低 | 微调阶段混入纯文本高质量指令回放，或采用 MoT（Mixture-of-Transformers）解耦参数 |
| **评测 VLM 分数很高，遮住图片居然还能答对 60%** | 早期基准存在严重**纯文本先验捷径**（无需看图就能猜出选项） | 评测时必跑 **Blind Baseline（纯文本不给图）**，只信任像 MMStar 那样剔除捷径的题目 |

## 六、延伸阅读

- [VLM 架构深挖](/multimodal/vlm-architecture)：ViT、MLP/Q-Former/Pixel Shuffle、AnyRes 与 M-RoPE
- [扩散模型与图像生成](/multimodal/diffusion)：Latent Diffusion、DiT/MMDiT 与 Flow Matching
- [语音大模型](/multimodal/speech) 与 [视频生成与世界模型](/multimodal/video-generation)
- [多模态 RAG](/rag/multimodal-rag)：ColPali / ColQwen2 视觉文档检索架构
- [多模态输入管线工程](/engineering/multimodal-input-pipeline)：生产解析、路由与成本控制

## 七、高频面试追问

**Q1：SigLIP 相比经典 CLIP 改了什么？为什么 2025 年的新 VLM 越来越爱用 SigLIP？**
核心是把 CLIP 的**行/列全局 Softmax 对比损失**改成了**逐对独立 Sigmoid 二分类损失**。CLIP 必须在全卡间收集超大 Batch（如 32K）才能稳定估计 Softmax 分母，通信与显存开销大；SigLIP 解耦了正负样本归一化，不仅中小 Batch 效果更稳、易做分块异步计算，而且在大规模图文预训练中配合细粒度描述（SigLIP 2）在 OCR、小目标定位与多语言对齐上全面优于原版 OpenAI CLIP。

**Q2：为什么 VLM 看图时经常“睁眼说瞎话”（物体幻觉）？为什么“先画框再回答”有效？**
VLM 主干是在数十万亿纯文本上预训练的，**语言共现先验极强**；当视觉特征分辨率不足或经过有损压缩时，注意力权重很容易倒向文本前文（例如写完“厨房的桌子上放着……”后，靠统计顺嘴补出“水杯和盘子”）。强制模型先输出目标的精确 **`[x1, y1, x2, y2]` 边界框或逐字摘录**，相当于给视觉推理加了类似 CoT 的**空间锚定草稿纸**，迫使注意力回查图像 patch，大幅降低计数与属性幻觉。

**Q3：为什么工业界做企业合同/财报解析时，不直接“全量 PDF 截图喂 VLM”，而是做分层路由？**
算清成本与精度账：一份 100 页 PDF 若每页高分渲染消耗 `~1,800` visual tokens，整份即 `180K tokens`（单次 Prefill 延迟与费用高昂），且纯文字密集排版用轻量 **版面解析 + OCR（如 MinerU / PaddleOCR）** 提取每页仅 ~500 text tokens、速度快 10×。最优架构是**混合路由**：纯文页走廉价文本解析，**仅对含复杂合并单元格、流程图、印章手写、双栏公式的页面路由给高分 VLM**。

**Q4：怎么评测一个多模态 Benchmark 或你自建的 VLM 测试集是不是“真在考看图”？**
跑一遍 **Blind Evaluation（把图片换成全黑/直接去掉图片，只给问题文本）**。如果一个号称考视觉理解的测试集不给图也能拿到 60% 准确率，说明题目泄露了语言捷径或靠常识就能蒙对；合格测试集应加入**反常识改图（Counterfactual Images，如 5 条腿的狗、改了数字的经典图表）**，专门惩罚不看图瞎背先验的模型。

**Q5：为什么同时做“视觉理解”和“图像生成”的统一模型，过去常常互相拖后腿？**
两者的表示需求存在**天然矛盾**：**视觉理解**需要高层次、抽象、丢弃像素噪声的**语义特征**（如 CLIP/SigLIP，两只不同角度的猫向量应几乎一致）；**图像生成**需要保留纹理、光照、精确像素坐标的**低层重建特征**（如 VAE 潜变量）。2025–2026 的破局方向是**双编码器 / 语义-像素解耦**或 **自回归理解 + Flow Matching 扩散生成头**的混合架构。
