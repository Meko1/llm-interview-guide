---
title: "微调、后训练对齐与模型平台高频问答"
stageId: l4-mastery
trackRole: playbook
order: 313
difficulty: 进阶
readingTime: 18 分钟
updated: "2026-12"
prerequisites:
  - text: 微调与后训练决策
    link: /learn/l4-mastery/04-finetuning-and-adaptation
  - text: 生产评测与 Judge 校准
    link: /learn/l4-mastery/02-production-evals-judge
  - text: 高可用网关与 FinOps
    link: /learn/l4-mastery/06-reliability-observability-finops
outcomes:
  - 准确对比 SFT、LoRA、QLoRA、DPO、KTO、ORPO、SimPO、PPO 与 GRPO / RLVR 的适用边界与资源账本
  - 设计具备数据血缘、Chat Template 漂移检测、五道 CI/CD 评测门禁与一键回滚的多租户微调/MaaS 平台
  - 在面试中清晰区分模型网关与 MaaS 平台，并用量化项目叙事回答微调 vs RAG 的连环追问
---

# 微调与模型平台高频问答

> **定位与姊妹页分工**：本页面向后训练算法、LLM 应用工程与 AI / MaaS 平台岗位，系统覆盖 **SFT / LoRA / QLoRA / DPO / GRPO(RLVR) 方法选型、数据血缘、模板漂移、多租户训练与评测门禁回滚**。基础概念详述见 [微调范式](/finetuning/finetuning)、[LoRA / QLoRA](/finetuning/lora) 与 [偏好优化全景](/finetuning/preference-optimization)；推理压测与 TCO 成本问答见 [推理与成本问答](/interview/inference-cost-qna)。

## 一、问题定义与 2025-2026 面试考察风向校准

2025-2026 年，企业对“要不要微调”变得更加克制。随着通用基座与结构化输出能力增强，面试官不再因为“跑过 LLaMA-Factory LoRA”给高分，而是连续追问四个生产难题：

1. **决策合理性**：为什么 Prompt + RAG + 路由不够，非要微调？ROI 怎么算？
2. **后训练范式升级**：除 SFT/DPO 外，何时引入 **GRPO / RLVR**（可验证奖励强化学习）？
3. **静默事故防控**：如何发现 **Chat Template 漂移**、数据污染、灾难性遗忘与 Reward Hacking？
4. **平台化治理**：多租户下如何管理数据集血缘、LoRA Adapter 版本、评测门禁、灰度与秒级回滚？

固定五步答题骨架：**业务目标与基线 -> 数据与训练范式 -> 关键超参与取舍 -> 多维评测门禁 -> 灰度与回滚兜底**。

## 二、核心机制、架构与选型对比

### 1. 微调 vs RAG vs Prompt vs 长上下文决策矩阵

| 核心业务诉求 | 首选方案 | 典型反例 / 禁用理由 | 核心验收指标 |
| :--- | :--- | :--- | :--- |
| 私有知识、频繁更新、强权限隔离 | **RAG** | 参数更新慢、不可溯源、难按租户隔离与即时删除 | Recall@K、引用准确率、越权率（0%） |
| 固定格式、领域话术、分类/抽取 | **Prompt / Schema -> SFT / LoRA** | 先跑 Prompt 基线；稳定高流量后再用 SFT 提效降本 | 格式首次通过率、F1、通用回归掉点 |
| 一次性临时阅读单份长报告 | **长上下文** | 不替代全库索引与权限治理，高并发下 KV 成本高 | 关键信息抽取率、TTFT、单次成本 |
| 拒答边界、简洁度、多轮语气偏好 | **DPO / SimPO / KTO** | 纯 SFT 难抑制“啰嗦/讨好/误拒”等负向行为 | 有害拒答率、正常误拒率、Win-rate |
| 数学、代码、SQL、工具多步验证 | **GRPO / RLVR** | 需要确定性 Verifier，开放写作类任务不适用 | Pass@1 / Pass@k、验证器通过率、Token 效率 |

### 2. SFT / PEFT 与 2026 主流对齐算法对比

| 算法 | 所需常驻模型数 | 显存开销 | 数据形态 | 在线探索 | 核心优势与典型风险 |
| :--- | ---: | ---: | :--- | :--- | :--- |
| 全参 SFT | 1（+ Adam 状态） | 极高（~16x 参数字节） | `(prompt, response)` | 否 | 上限高；最易过拟合与灾难性遗忘 |
| **LoRA** | 1 冻结 + 低秩旁路 | 中（省约 60%-70%） | `(prompt, response)` | 否 | 旁路可合并零推理开销；秩过小限制复杂推理 |
| **QLoRA** | 1（4-bit NF4）+ BF16 旁路 | 低（省约 80%+） | `(prompt, response)` | 否 | 单卡可微调大模型；反量化略慢于 BF16 LoRA |
| **DPO** | 2（Policy + Ref） | 中高 | `(x, y_w, y_l)` 成对 | 否 | 无显式 RM、稳定好训；易出现长度偏置与离线分布偏移 |
| **KTO** | 2（Policy + Ref） | 中高 | `(x, y, good/bad)` 单条 | 否 | 适配线上点赞/点踩不配对反馈；需调正负权重 |
| **ORPO / SimPO** | 1（无 Ref） | 中 | 成对偏好（ORPO 合 SFT） | 否 | 省去参考模型显存；SimPO 长度归一化缓解变长倾向 |
| **PPO（RLHF）** | 4（Policy/Ref/RM/Critic） | 极高 | Prompt + RM 打分 | 是 | 在线探索强；工程最重、超参敏感、易 Reward Hacking |
| **GRPO（RLVR）** | 2（Policy + Ref）+ Verifier | 中高 | Prompt + 组采样 $G$ 条 | 是 | 去掉 Critic 省显存；组内标准化优势，专配可验证奖励 |

### 3. 企业多租户微调与 MaaS 平台五道上线门禁

```text
数据接入(血缘/去重/PII脱敏/去污染)
  -> 模板锁定(chat_template hash + EOS 校验)
  -> 隔离训练(租户配额/Spot容错/Checkpoint快照)
  -> 五道评测门禁(Golden Set / 通用回归 / 安全红队 / 延迟成本 / 人工抽检)
  -> Adapter Registry(base_hash + adapter_sha256 + 灰度路由 + 秒级回滚)
```

| 门禁编号 | 检查项 | 量化准入示例 | 拦截后果 |
| :--- | :--- | ---: | :--- |
| Gate 1 | 资产与血缘完整性 | `dataset_hash`、`template_hash`、PII 扫描 0 高危 | 阻断注册 |
| Gate 2 | 业务 `Golden Dataset` 收益 | 核心任务准确率相对基线 >= +2.0% | 阻断发布 |
| Gate 3 | 通用能力与格式回归 | 通用子集掉点 <= 1.0%，Schema 通过率 >= 99.0% | 阻断发布 |
| Gate 4 | 安全与拒答边界 | 越权/注入泄露 0，正常误拒率 <= 2.0% | 阻断发布 |
| Gate 5 | 性能、成本与回滚演练 | P95 TTFT / TPOT 达标，回滚 SLA <= 60s | 阻断放量 |

### 4. 主流规模微调显存与默认超参起点速查（seq_len = 4K，Gradient Checkpointing）

| 模型规模 | QLoRA 4-bit 显存（约 GB） | BF16 LoRA 显存（约 GB） | 全参 SFT 静态状态（GB） | LoRA 推荐起步 `r / alpha` | 推荐起步学习率 |
| :--- | ---: | ---: | ---: | :--- | ---: |
| 7B-8B | 10-14（单 24G 可跑） | 22-28（单 40/48G） | 112 | `16 / 32` | `2e-4` |
| 14B | 16-20（单 24G 紧） | 38-46（单 80G） | 224 | `16 / 32` | `1.5e-4` |
| 32B | 28-36（单 48G） | 78-92（2x 80G） | 512 | `16 / 32` 或 `32 / 64` | `1e-4` |
| 70B-72B | 48-60（单 80G） | 165-190（4x 80G） | 1,120 | `16 / 32` 或 `32 / 64` | `5e-5` |

> 说明：上表 LoRA/QLoRA 显存为**小 micro-batch + 梯度累积 + 梯度检查点**下的工程经验区间；若序列扩至 16K-32K，激活值与 FlashAttention 中间缓冲会显著上浮。DPO 阶段学习率通常需再下调一个量级（如 `5e-6` 到 `2e-5`），$\beta$ 常从 `0.1` 起步。

### 5. 偏好数据标注 Rubric 与防污染核查要点

- **同 Prompt 可比性**：`chosen` 与 `rejected` 尽量由同代模型/不同温度采样生成，避免“GPT 风格 vs 开源弱模型风格”让模型只学表面腔调。
- **六维打分 Rubric**：事实忠实度 > 安全与拒答边界 > 指令与 Schema 遵循 > 帮助性 > 简洁度（主动惩罚注水废话）> 语气一致性。
- **长度平衡**：统计训练集 `len(chosen) - len(rejected)` 分布，均值应接近 0，防止 DPO 退化为“越长分越高”。
- **去污染门禁**：训练入库前对公开与私有 `Golden Dataset` 执行 13-gram 重叠与向量近邻去重，命中即踢出并记血缘告警。

## 三、可运行代码 / 量化算例与答题框架

下面这段零依赖 Python 脚本演示 **LoRA 可训练参数量估算** 与 **训练/推理 Chat Template 漂移检测器**（线上 SFT 翻车率最高的隐蔽 Bug 之一）。

```python
import hashlib
import json

def lora_param_budget(
    layers: int,
    d_model: int,
    d_ff: int,
    r: int,
    n_heads: int,
    n_kv_heads: int,
    include_ffn: bool = True,
) -> dict[str, float]:
    d_head = d_model // n_heads
    kv_dim = n_kv_heads * d_head
    # Attention: q(d->d), k(d->kv), v(d->kv), o(d->d)
    attn_lora = (
        2 * (d_model + d_model) * r + 2 * (d_model + kv_dim) * r
    )
    # SwiGLU FFN: gate(d->ff), up(d->ff), down(ff->d)
    ffn_lora = 3 * (d_model + d_ff) * r if include_ffn else 0
    trainable = layers * (attn_lora + ffn_lora)
    # BF16 参数(2B) + 梯度(2B) + FP32 AdamW(master 4B + m 4B + v 4B = 12B) = 16B/param
    optim_mib = trainable * 16 / (1024 ** 2)
    adapter_mib = trainable * 2 / (1024 ** 2)
    return {
        "trainable_M": round(trainable / 1e6, 2),
        "train_state_MiB": round(optim_mib, 1),
        "adapter_disk_MiB": round(adapter_mib, 1),
    }

def render_chat_fingerprint(messages: list[dict[str, str]], bos: str, role_sep: str, eos: str) -> str:
    rendered = bos + "".join(f"{m['role']}{role_sep}{m['content']}{eos}" for m in messages)
    return hashlib.sha256(rendered.encode("utf-8")).hexdigest()[:16]

def verify_template_parity(train_fp: str, serve_cfg: dict[str, str], probe: list[dict[str, str]]) -> bool:
    serve_fp = render_chat_fingerprint(probe, **serve_cfg)
    return train_fp == serve_fp

if __name__ == "__main__":
    print("8B Attn-only r=16:", lora_param_budget(32, 4096, 14336, 16, 32, 8, include_ffn=False))
    print("8B Attn+FFN  r=16:", lora_param_budget(32, 4096, 14336, 16, 32, 8, include_ffn=True))

    probe_msgs = [{"role": "system", "content": "Be concise."}, {"role": "user", "content": "Hi"}]
    train_hash = render_chat_fingerprint(probe_msgs, bos="[BOS]", role_sep=":\n", eos="[EOS]")
    bad_serve = {"bos": "[BOS]", "role_sep": ": ", "eos": "[EOS]"}  # 少一个换行符导致静默漂移
    print("Template parity:", verify_template_parity(train_hash, bad_serve, probe_msgs), "| cfg:", json.dumps(bad_serve))
```

运行输出样例（Attention+FFN 全覆盖 r=16 仅 `41.94M` 可训练参数，约占 8B 基座 `0.52%`，单个 BF16 Adapter 磁盘体积仅 **80 MiB**；推理端 `role_sep` 少了一个换行符即被指纹校验当场拦截）：

```text
8B Attn-only r=16: {'trainable_M': 13.63, 'train_state_MiB': 208.0, 'adapter_disk_MiB': 26.0}
8B Attn+FFN  r=16: {'trainable_M': 41.94, 'train_state_MiB': 640.0, 'adapter_disk_MiB': 80.0}
Template parity: False | cfg: {"bos": "[BOS]", "role_sep": ": ", "eos": "[EOS]"}
```

### 三类项目 45 秒标准讲法

- **领域 SFT / LoRA 项目**：明确不用微调“灌动态知识”，先用 RAG 解决事实与 ACL 权限，再用 LoRA 做话术与 JSON 格式适配；数据源自脱敏客服日志、专家改写与 Bad Case 回流，锁定 `chat_template` 哈希且仅对 assistant 回复与 EOS 算 Loss；超参从 `r=16, alpha=32` 覆盖 Attention + FFN 起步，混入 $15$% 通用数据防遗忘；过五道评测门禁后经网关灰度。
- **DPO / 偏好优化项目**：SFT 后答案虽可用但偏冗长且偶发误拒，从线上 Bad Case 构造 `(prompt, chosen, rejected)` 偏好对并明确标注 Rubric（帮助性、事实性、简洁性、拒答边界）；选 DPO 避开 PPO 的 RM/Critic 成本，并用 Pairwise Judge（交换位置去偏）+ 人工抽检双验证，重点对比正常误拒率与危险拒答率。
- **MaaS / 模型平台项目**：业务通过 Portal 申请模型目录与虚拟 Key，网关统一 OpenAI 兼容协议、RPM/TPM 限流、路由、Fallback、Token 计费与审计；平台层补齐数据集血缘、微调作业隔离、CI 评测门禁与多租户 LoRA 热加载，支持按租户灰度与一键回滚到旧权重和旧 Prompt 快照。

### 面试前 30 分钟速背清单

1. **SFT vs PEFT**：SFT 是训练目标，PEFT（LoRA / QLoRA）是低成本更新方式，两者正交。
2. **LoRA 调参顺序**：先扩 `target_modules`（Attention + FFN）与修数据质量，再小步调 `lr`、`r`、`alpha`。
3. **QLoRA 三件套**：4-bit NF4 + 双重量化 + 分页优化器；量化冻结基座，不量化 LoRA 旁路。
4. **模板漂移**：`chat_template` 差一个空格或 EOS token 都会导致线上静默复读，必须锁哈希做探针单测。
5. **对齐选型**：离线成对用 DPO / SimPO，单条好坏用 KTO，可验证奖励（代码/数学/SQL）用 GRPO / RLVR。
6. **回滚三元组**：灰度与 Fallback 必须同时绑定 `(model_version, prompt_version, parser_profile)`。

## 四、生产踩坑与面试红线排障清单

| 线上故障 / 训练症状 | 根本原因 | 关键观测指标 | 最小修正动作 |
| :--- | :--- | :--- | :--- |
| 离线 Loss 很低，上线复读不停止 | **Chat Template 或 EOS Token 漂移**（训练与 vLLM stop token 不一致） | `finish_reason=length` 占比飙升 | 注册模型时固化 `template_hash` + 探针样本单测比对 |
| 领域题涨 5%，通用/多轮/代码暴跌 | 过拟合 + 缺少通用数据回放，epoch 或 lr 过大 | 通用回归集掉点、重复率 | 降低 lr / 减至 1-2 epoch，混入 10%-30% 通用回放样本 |
| DPO 后回答越写越长却没答到点 | 偏好对存在长度偏置，模型发生 **Reward Hacking** | 平均 `output_tokens` 异常翻倍 | 构造“短优 vs 长劣”平衡样本，或切换 SimPO / 长度惩罚 |
| 正常业务提问被频繁拒答 | 安全正负样本失衡，缺少“看似敏感但合规”的边界负例 | `false_refusal_rate`（误拒率） | 补齐合规边界样本，同时监控有害拒答与正常误拒双指标 |
| 合并 QLoRA 权重后精度异常下降 | 直接在 4-bit 量化权重上反量化合并引入累积舍入误差 | 合并前后 `Golden Set` Diff | 将 LoRA 合并回原始 BF16 基座权重，再统一做 AWQ/FP8 推理量化 |
| 多租户共享基座跑微调发生数据串味 | 训练缓存/评测样本/LoRA 路由 Key 未按 `tenant_id` 强隔离 | 审计血缘告警、跨租户关键词命中 | 训练作业命名空间隔离，Adapter 强绑定 `tenant_id` 与 KMS 密钥 |

::: details 进阶深挖：60 秒模拟面试高分作答模板
**面试官**：“上线一个业务自训的 LoRA 模型，你怎么设计评测与回滚方案？”

- **先定基线对照（12s）**：“任何 LoRA 必须和‘原基座 + 优化 Prompt + RAG’做同口径对比，避免拿弱 Prompt 当稻草人。”
- **离线五门禁（18s）**：“在 CI/CD 中绑定 `base_hash + adapter_sha256 + dataset_hash + template_hash` 后自动跑五关：业务 `Golden Dataset` 至少净提升 2%、通用与 Schema 回归掉点不超过 1%、安全对抗集越权和泄露为 0、单卡压测 P95 TTFT/TPOT 达标、以及模板探针一致。”
- **灰度发布（15s）**：“生产先做 Shadow 旁路流量验证稳定性，再按内部账号 -> 5% 低风险租户 -> 25% -> 100% 阶梯放量；若同基座支持多 LoRA 热加载（如 vLLM LoRA serving），可共用显存池免额外起整套副本。”
- **回滚 SLA（15s）**：“一旦线上出现 `finish_reason=length` 突增、人工转接率升高或 Schema 报错超阈值，模型网关在 60 秒内把路由权重切回上一稳定版本及对应 Prompt 版本，不依赖重新打包镜像。”
:::

## 五、延伸阅读与关联实验

- **主线与实验**：[L4-04 微调与后训练决策](/learn/l4-mastery/04-finetuning-and-adaptation) | [L4-02 生产评测与 Judge 校准](/learn/l4-mastery/02-production-evals-judge) | [Lab 02 结构化输出与 EDD](/labs/lab02-structured-eval) | [Lab 05 网关与 Judge 校准](/labs/lab05-production-gateway-eval)
- **微调与对齐专题**：[微调范式](/finetuning/finetuning) | [LoRA / QLoRA](/finetuning/lora) | [RLHF / DPO](/finetuning/rlhf) | [偏好优化方法全景](/finetuning/preference-optimization) | [合成数据](/finetuning/synthetic-data) | [训练框架](/finetuning/training-frameworks)
- **平台与治理**：[MaaS 平台](/engineering/maas-platform) | [MaaS 生产问答](/interview/maas-production-qna) | [LoRA 多租户 Serving 治理](/interview/lora-adapter-serving-governance-playbook) | [模型网关](/engineering/llm-gateway) | [强化学习基础](/advanced/rl-basics)

## 六、高频面试追问

**Q1：SFT 和 PEFT 是同一层概念吗？**  
不是。SFT 是**训练目标与数据范式**（回答“学什么行为”），PEFT 是**参数更新方式**（回答“动哪些权重、花多少显存”）。SFT 既可以全参训练，也可以用 LoRA / QLoRA 等 PEFT 完成；同理 DPO 也可以叠在 LoRA 上跑。

**Q2：为什么 SFT 通常只对 assistant 回复算 Loss，且必须保留 EOS token？**  
对 system/user 设 `ignore_index=-100` 是为了让梯度集中优化“如何回答”而非“拟合用户提问”，防止模型学会复述问题。必须保留 assistant 末尾的 EOS token 参与 Loss，否则模型学不会在合适位置停止，推理时一直生成到 `max_tokens` 截断。

**Q3：LoRA 的 `r`、`alpha`、`target_modules` 调整优先级是什么？**  
**优先级：`target_modules` > 学习率与数据质量 > `r` 与 `alpha`。** 实践表明把覆盖层从仅 `q_proj/v_proj` 扩到全 Attention + FFN（`q/k/v/o/gate/up/down`）的收益，远大于只在 `q/v` 上把 `r` 从 16 拉到 128。常规起步为 `r=8/16/32`、`alpha = 2 * r`（缩放系数 $\alpha / r$）。

**Q4：LoRA 合并回基座零延迟，那多租户场景为什么不每个租户合并一套权重？**  
如果 50 个企业租户各有专属 LoRA，合并后需要加载 50 份 14B/70B 完整权重，显存和 GPU 成本线性放大 50 倍。多租户场景应使用 **S-LoRA / vLLM 动态多 LoRA Serving**：共享 1 份冻结基座权重，按请求动态路由对应低秩旁路（单 Adapter 仅数十至数百 MB），牺牲少量额外 Matmul 延迟换取数量级显存节省。

**Q5：QLoRA 的“三件套”分别解决什么问题？**  
QLoRA 量化的是**冻结基座**（LoRA 旁路仍为 BF16 训练）。三件套为：**4-bit NF4**（匹配预训练权重近似正态分布的信息论最优分位量化）、**双重量化（Double Quantization）**（对量化常数本身再做 8-bit 量化，每参数再省约 0.37 bit）、**分页优化器（Paged Optimizers）**（借助统一内存防止长序列梯度检查点峰值 OOM）。

**Q6：DPO 的核心直觉是什么，它为什么可能出现 `chosen` 和 `rejected` 概率同时下降？**  
DPO 消去显式 Reward Model，直接最大化相对参考模型的对数概率差：$\beta \log \frac{\pi_\theta(y_w|x)}{\pi_{\text{ref}}(y_w|x)} - \beta \log \frac{\pi_\theta(y_l|x)}{\pi_{\text{ref}}(y_l|x)}$。由于损失只约束两者的**相对差值**，当 `rejected` 下降极快时，`chosen` 的绝对似然也可能跟着下滑，导致生成质量退化或胡言乱语。缓解方法包括控制学习率与 $\beta$、加入小权重 SFT NLL 正则项（如 DPO + NLL / CPO），或先做同分布 SFT 暖启动。

**Q7：GRPO 相比 PPO 省了什么，在什么业务里最值得上？**  
GRPO 对同一 prompt 采样一组 $G$ 个回答，用组内奖励的均值和标准差标准化 $\hat{A}_i = \frac{r_i - \text{mean}(r)}{\text{std}(r) + \epsilon}$ 直接充当优势估计，从而**彻底去掉 Critic（价值）模型**，大幅降低显存与训练复杂度。它最适合有**确定性自动验证器（RLVR）**的领域：单元测试代码、可执行 SQL、格式与规则约束严格的结构化任务、数学/逻辑计算。

**Q8：如何设计微调平台的数据血缘（Data Lineage）与合规删除？**  
每条训练样本记录 `source_uri / tenant_id / license / pii_scan_ver / ingest_ts / consent_scope`，每个数据集快照生成不可变内容哈希 `dataset_hash`，并与训练 Run ID、Adapter SHA256 双向索引。当某客户发起 GDPR/合规删数或撤回授权时，通过血缘图可立即定位受影响的全部 Adapter，触发剔除重训或下线替换。

**Q9：合成数据蒸馏强模型（如用大模型造小模型 SFT 数据）最大的风险是什么？**  
三大风险：一是**法律与协议合规**（部分闭源 API 服务条款限制用于训练竞品模型）；二是**错误放大与模式坍缩**（强模型偶发幻觉和固定套话被小模型死记）；三是**评测集间接污染**。必须配合去重、自动 Verifier / 拒绝采样（只保留通过验证的轨迹）、多样性采样和人工抽检。

**Q10：MaaS 平台和模型网关（LLM Gateway）的区别怎么一句话讲清？**  
**模型网关管“单次请求的执行”**（协议统一、鉴权、限流、路由、Fallback、缓存、计费打点）；**MaaS 平台管“模型资产的全生命周期治理”**（模型目录、租户申请审批、配额预算、微调流水线、评测门禁、合规审计、Adapter 版本与事故复盘）。

**Q11：微调模型升级降级时，路由 Fallback 链最容易踩什么坑？**  
跨模型/跨版本直接切换却**沿用同一套 Prompt 和 Parser**。不同模型（甚至同一模型 SFT 前后）对系统指令权重、Tool Call 语法、JSON 包裹标记（是否带 markdown 代码块）和拒答语气差异明显。因此 Fallback 路由必须绑定 **`(model_version, prompt_version, parser_profile)` 三元组**，并预先跑通降级分支回归测试。

**Q12：企业什么时候该做继续预训练（CPT），而不是直接 SFT/LoRA？**  
仅当目标领域存在大量**基座几乎没见过的符号体系、专有语言/代码方言或全新大规模语料**（通常十亿至百亿级高质量 Token），且 RAG 无法覆盖基础推理语义时才考虑 CPT；一般企业文档问答、客服话术和工单抽取只需 RAG + 轻量 SFT/LoRA，贸然做 CPT 成本高且极易损伤通用指令遵循能力。
