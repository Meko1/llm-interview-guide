---
title: "中文大模型生态全景：厂商矩阵、开源系谱、数据集与中文基准"
stageId: l2-foundation
trackRole: deep-dive
order: 223
difficulty: 基础
readingTime: 24 分钟
updated: "2026-12"
prerequisites:
  - text: 经典模型盘点与架构谱系
    link: /models/classic-models
  - text: LLaMA 与 Qwen 架构演进
    link: /models/llama-qwen
  - text: 模型评估与幻觉治理
    link: /evaluation/evaluation
outcomes:
  - 能够按开源生态、推理性价比、ToB 私有化、ToC 流量、多模态与端侧六个维度清晰分类国产厂商
  - 能够解释中文开源生态从“LLaMA 扩词表”演进为“Qwen / DeepSeek 原生底座”的结构原因
  - 能够设计“开源底座 + 可选 CPT + SFT/对齐 + RAG”的垂直行业（医疗/法律/金融）落地配方
  - 能够准确区分 C-Eval、CMMLU、AGIEval、SuperCLUE、OpenCompass 与 EvalScope，并规避刷榜与污染陷阱
---

# 中文大模型生态全景

::: tip 对应主线章节
把模型选型与成本路由、评测门禁落到真实中文业务系统，请见 **[L2-04 评测驱动开发](/learn/l2-foundation/04-eval-driven-dev)** 与 **[L2-05 服务架构与路由](/learn/l2-foundation/05-service-architecture)**。
:::

> **定位与姊妹页分工**：本页聚焦 **国内中文大模型产业格局、开源底座系谱、垂直行业落地范式、中文数据集与评测工具链**。逐代架构拆解见 [LLaMA 与 Qwen 架构演进](/models/llama-qwen) 与 [DeepSeek 专题](/models/deepseek)；全球旗舰对比见 [2025-2026 前沿模型盘点](/models/frontier-models-2025)；国产硬件适配见 [国产算力与国产化适配](/inference/domestic-ai-stack)。

## 一、2025-2026 现状校准：从“百模大战”到“全面开源与极卷性价比”

2023 年国内经历“百模大战”后，到 2025–2026 年市场已高度收敛为**开源旗舰引领 + 云厂 API 价格战 + 垂直场景深耕**三大特征：

1. **中国开源权重站上全球第一梯队**：**DeepSeek（V3/R1）**、**Qwen（2.5/3 全家桶）**、**GLM（4.5+）**、**Kimi（K2 开源 1T MoE）**、**MiniMax（M1/01 线性混合注意力）** 与 **ERNIE（转向开源）** 彻底改写了“开源看海外”的旧格局。
2. **选型关键从“通用聊天”转向“Agent 工具调用 + 编码 + 合规落地”**：纯中文百科问答已严重同质化，企业面试与真实采购最看重的是 **长上下文忠实度、复杂多轮 Function Calling 稳定性、代码能力、国产算力适配（昇腾/海光）与单位 Token TCO**。
3. **垂直行业抛弃“从零重训”，收敛到“底座 + 轻微调 + RAG”**：医疗、法律、金融普遍不再盲目从零预训练，而是用最新强底座（Qwen3 / DeepSeek 蒸馏版）配合外部知识库、规则校验与领域精标 SFT。

## 二、国内主流模型厂商矩阵（按定位维度分类）

| 厂商 | 代表模型系列 | 开源策略 | 核心技术标签与生态优势 | 典型适用场景 |
| --- | --- | --- | --- | --- |
| **DeepSeek（深度求索）** | DeepSeek-V3 / R1 系列 | 开放权重（MIT） | MLA 极致 KV 压缩、细粒度 MoE、FP8 训练、GRPO 推理 | 高性价比推理 API、私有化旗舰、蒸馏教师 |
| **阿里（通义）** | Qwen 2.5 / Qwen 3 全家桶 | **全面开源（主力 Apache 2.0）** | 0.6B–235B 全尺寸 + VL/Audio/Coder/Emb/Rerank，152K 词表 | **国内外微调与私有化默认首选底座** |
| **智谱 AI** | GLM-4 / GLM-4.5+ | 开源 + 商用 API | Agent / 编码与工具调用强、ToB 政企私有化经验深 | 企业 Agent、政企私有化部署 |
| **月之暗面** | Kimi / Kimi K2 | K 系列开放权重 + API | 长上下文先驱；K2 探索超大规模 MoE + MuonClip 优化器与 Agentic 能力 | 长文档分析、复杂 Agent 工具链 |
| **字节跳动** | 豆包（Doubao）/ Seed 系列 | 主力闭源 API + 部分研究开源 | C 端日活体量领先、火山引擎高并发低价 API、verl/DAPO 开源贡献大 | 高并发低成本云端 API、多模态交互 |
| **MiniMax** | MiniMax-01 / M1 系列 | 开放权重 + API | **Lightning 线性注意力 + MoE 混合架构**、百万级长上下文、语音强 | 超长上下文推理、实时语音/娱乐 |
| **腾讯** | 混元（Hunyuan） | 部分开源 + 闭源 | 微信/游戏生态融合，3D 生成与视频/多模态模型开源活跃 | 社交/内容生态、3D 与视觉生成 |
| **百度** | 文心（ERNIE 4.5+） | 2025 起开放部分权重 + 云 API | 中文知识图谱积累、千帆平台与昆仑芯软硬协同 | 百度云生态、搜索增强与政企 |
| **阶跃星辰** | Step 系列 | 部分开源 + API | 强多模态（视觉理解、语音、视频生成与推理） | 多模态交互、智能座舱/终端 |
| **上海 AI Lab** | InternLM（书生）/ InternVL | 全面开源 | **OpenCompass + LMDeploy + XTuner** 科研/工程全工具链 | 科研基准、多模态开源（InternVL） |
| **面壁智能** | MiniCPM / MiniCPM-V | 全面开源 | 极致端侧压缩、手机/PC 离线多模态标杆 | 端侧手机、车机、边缘盒子 |
| **华为 / 讯飞** | 盘古（PanGu）/ 星火（Spark） | 政企交付为主 | 全栈昇腾国产算力训练、强信创行业合规 | 党政、能源、运营商、教育医疗 |

> **证据边界**：各厂商模型版本迭代极快（季度级更新），具体参数规模、许可协议条款与最新基准排名请在采购/上线前以官方发布仓库 `LICENSE` 与自有业务集实测为准。

## 三、中文开源系谱与垂直行业标准配方

### 3.1 从“LLaMA 扩词表”到“原生中文底座”

- **2023 第一代（补丁期）**：基于 LLaMA-1/2（32K 英文词表，1 个汉字常切 2–3 个 UTF-8 字节 token）手工扩充 2 万中文词表 + 中文继续预训练（如 Chinese-LLaMA-Alpaca）。缺陷是扩词表需额外海量语料“热身”，且受 Llama 商用许可约束。
- **2024–2026 第二代（原生期）**：Qwen（~152K）、DeepSeek（~129K）、GLM 等原生中英双语/多语言词表将中文压缩率提升至 **~1.4–1.8 汉字 / token**，同等文本直接省下 **30%–55%** 的输入输出 Token 与 KV Cache。

### 3.2 垂直领域（医疗 / 法律 / 金融）知识分工与技术路线

```text
                       业务领域知识切分
              ┌───────────────┴───────────────┐
              ▼                               ▼
     稳定规律 / 语感 / 范式              高频变化 / 强溯源事实
  (病历书写结构、法律三段论、          (最新司法解释、药品说明书、
   财报勾稽口径、专有术语风格)          昨日公告、客户实时订单)
              │                               │
              ▼                               ▼
   可选 CPT + 领域 SFT / DPO           RAG 混合检索 + 工具 API
     (内化进模型权重)                  (零幻觉溯源、秒级更新)
```

| 行业 | 代表痛点 | 落地关键防线 |
| --- | --- | --- |
| **医疗** | 误诊/禁忌症遗漏、患者口语描述模糊 | 严禁直接替代执业诊断；强免责声明 + 权威指南 RAG + 拒答边界对齐 |
| **法律** | 编造不存在的法条号/判例（“引用幻觉”） | 法条精确 ID 检索 + 逐字 `quote` 子串校验 + 失效法规时间过滤 |
| **金融** | 财报跨期数字算错、单位（万元/亿元）混淆 | 禁止纯靠 LLM 心算——**数值计算全部外包 Python/SQL 工具** + 双重勾稽 |

## 四、中文数据集与评测基准速查

### 4.1 经典开源中文数据集分类

| 阶段 | 代表数据集 | 核心定位与使用注意 |
| --- | --- | --- |
| **预训练语料** | `FineWeb-Edu`（多语言扩展）、`SkyPile-150B`、`WanJuan`、`CCI`、`IndustryCorpus` | 必须叠加 MinHash 去重、教育质量打分与 PPL 过滤（勿直接裸喂） |
| **SFT 指令集** | `COIG / COIG-CQIA`（人工精筛）、`BELLE`、`Firefly`、`Magpie-zh` | 早期 2023 翻译集（Alpaca-zh）存在严重“翻译腔”，仅作补充 |
| **偏好与安全** | `CValues`、`HH-RLHF-cn`、`UltraFeedback-zh`、`Safety-Prompts` | 中文合规需结合国内法规红线自建对抗测试集与正常误拒集 |

### 4.2 中文评测基准与工具链

| 基准 / 工具 | 考察内容 / 定位 | 题型 / 特点 | 局限性提醒 |
| --- | --- | --- | --- |
| **C-Eval** | 52 学科中文考试知识（中学到注册会计师） | 四选一选择题 | 2023 老榜，**已高度饱和且存在污染风险** |
| **CMMLU** | 67 主题中文综合知识（含本土文化/法规） | 选择题 | 同上，仅作“是否训傻”的下限回归探针 |
| **AGIEval / GAOKAO-Bench** | 高考、法考、公务员等人类标准化考试 | 选择 + 主观 | 偏应试知识，难测真实 Agent 工具调用 |
| **SuperCLUE** | 中文综合与行业分级评测榜（含 Hard/Agent 子榜） | 多维 + 对战 | 第三方商业/社区榜，需结合私有集交叉验证 |
| **HalluQA / Chinese-SimpleQA** | 中文事实性幻觉与知识边界 | 短答 / 对抗 | 擅长测参数记忆幻觉，不替代 RAG 忠实度 |
| **OpenCompass（司南）** | 上海 AI Lab 开源一站式评测框架 | 支持 100+ 基准 | 国内最主流科研与发布评测底座 |
| **EvalScope（魔搭）** | ModelScope 开源模型评测 + **压测**框架 | 集成 RAG/Agent/Perf | 轻量易接入 vLLM / OpenAI 兼容 API |

### 中文 Token 压缩率与 API 费用对比小脚本

```python
def compare_chinese_api_cost(
    chars_per_req: int,
    reqs_per_day: int,
    chars_per_tok: float,
    price_per_1m_tok_rmb: float,
) -> dict[str, float]:
    """量化 Tokenizer 中文压缩率对月度账单的真实影响（同等单价下压缩率越高越省）。"""
    toks_per_req = chars_per_req / chars_per_tok
    monthly_m_toks = (toks_per_req * reqs_per_day * 30) / 1e6
    return {
        "toks_per_req": round(toks_per_req, 1),
        "monthly_m_toks": round(monthly_m_toks, 2),
        "monthly_cost_rmb": round(monthly_m_toks * price_per_1m_tok_rmb, 1),
    }

# 同样每天 50 万次、每次 1,200 汉字输入、标价均为 2.0 元 / 1M tokens
print("旧英文词表 (0.55 字/tok):", compare_chinese_api_cost(1200, 500_000, 0.55, 2.0))
print("原生中文词表 (1.65 字/tok):", compare_chinese_api_cost(1200, 500_000, 1.65, 2.0))
```

> 同样的“标价 `2 元 / 1M tokens`”，`1.65 字/token` 的原生中文词表比 `0.55 字/token` 的旧词表**单月账单直接低 3 倍**（`21,818` vs `65,455` 元）且等效上下文窗口宽 3 倍。因此**比价必须换算成 `元 / 百万汉字`**（而非裸 `元 / 百万 tokens`）。

## 五、国产开源工程工具链与合规注意

- **微调与 RL**：`LLaMA-Factory`、`ms-swift`、`XTuner`、`verl`（字节开源 RL 框架）。
- **推理与部署**：`vLLM`、`SGLang`、`LMDeploy`、`MindIE`（昇腾）。
- **模型分发托管**：`ModelScope（魔搭）`、Hugging Face 国内镜像，解决内网与下载带宽问题。
- **国内上线合规**：面向中国境内公众提供生成式 AI 服务需关注**算法备案与大模型上线备案**、内容安全审核（前置+流式后置敏感词/分类器拦截）、数据分类分级与出境合规要求（详见 [AI 安全合规与治理](/advanced/governance)）。

## 六、延伸阅读

- [LLaMA 与 Qwen 架构演进](/models/llama-qwen)：Qwen 152K 词表与 Qwen3 架构详解
- [DeepSeek 专题](/models/deepseek)：DeepSeek-V3 / R1 技术全景
- [2025-2026 前沿模型盘点](/models/frontier-models-2025)：国内外旗舰能力横评
- [国产算力与国产化适配](/inference/domestic-ai-stack)：昇腾 / 海光私有化部署指南
- [小语言模型与端侧部署（SLM）](/models/slm)：MiniCPM / Qwen 小尺寸端侧实战

## 七、高频面试追问

**Q1：两家国产 API 标价都是“输入 1 元 / 1M tokens”，是不是一样便宜？**
不一定。必须用**真实业务中文样本实测 Tokenizer 压缩率**，折算为 **`元 / 百万有效汉字`**；同时还要叠加**前缀缓存折扣（Prompt Caching 命中率与单价）、思考模型的隐式 `reasoning_tokens` 倍数（按输出高价计费）以及重试率**，综合算 **每成功解决 1 个业务请求的成本（Cost per Successful Task）**。

**Q2：既然 Qwen3 / DeepSeek-R1 已经很强了，国内早期基于 LLaMA 扩词表的经验还有价值吗？**
在中文场景下已不再需要从 LLaMA 扩词表，但**扩词表（Vocabulary Extension）+ Embedding 均值初始化 + 分阶段 CPT** 的方法论在**小语种（东南亚/中东/少数民族语言）、专有工业符号（生物序列/化学 SMILES/特定二进制协议）以及新增特殊 Agent 控制 Token** 上依然直接适用。

**Q3：为什么现在面试提到 C-Eval / CMMLU 90 分，面试官往往不买账？**
两原因：1）它们是 **2023 年发布的静态四选一选择题**，极易在多轮互联网爬取中被数据污染，顶尖模型已扎堆 85–92 分失去区分度；2）**选择题考的是参数化应试记忆，测不出 JSON 遵循率、RAG 抗干扰忠实度、多轮工具调用与安全拒答边界**。正确做法是将其仅作微调防遗忘的底线探针，决策一律靠脱敏私有业务集。

**Q4：给你一个国内金融/政务私有化项目，如何快速定出模型选型方案？**
先卡硬约束（**是否要求国产算力/信创、可用显存总预算、数据是否可出网、开源协议商用合规**），再按任务分级：高并发路由/分类/抽取选 **Qwen3 4B/8B/30B-A3B**；主力问答/RAG/代码选 **Qwen 32B / GLM 开源中杯**（FP8 或 W8A8）；极复杂分析推理选 **DeepSeek-R1 / Qwen3-235B-A22B**（或合规 VPC 专有云 API）；最后在 **200 条内部真实工单集** 上测 `质量 + P95 延迟 + 单请求 TCO` 拍板。

**Q5：在中文法律/医疗场景下，为什么“纯靠微调把法条/药品说明书背进权重”是反模式？**
1）**幻觉不可消除**：参数记忆是有损压缩，模型极易把第 128 条和第 138 条串台；2）**更新滞后成本高**：法规修订或新药上市都要重跑训练与全套回归；3）**无法溯源审计**：高风险行业必须向医生/律师展示原文出处与生效日期。正确姿势是 **RAG 负责精确可溯源事实，微调只负责专业问诊/法律推理范式与输出格式**。
