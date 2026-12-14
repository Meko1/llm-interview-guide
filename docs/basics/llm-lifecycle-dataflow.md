---
title: "从数据到回答：LLM 全链路与张量数据流"
stageId: l2-foundation
trackRole: deep-dive
order: 106
difficulty: 基础
readingTime: 18 分钟
updated: "2026-12"
prerequisites:
  - text: L2 应用开发者视角的模型内部机制
    link: /learn/l2-foundation/01-internals-for-app-devs
  - text: L1 心智模型：LLM 如何工作
    link: /learn/l1-starter/01-mental-model
  - text: Tokenizer 与分词原理
    link: /basics/tokenizer
outcomes:
  - 能够追踪 LLM 从原始语料到在线回答的完整双闭环与关键张量形状 `(B, S, d)` 演进
  - 区分 Pretrain、Mid-train、SFT 与 RLVR/DPO 各阶段的数据契约、损失掩码与能力边界
  - 掌握线上错误归因表与可复现 Trace 规范，避免把所有链路故障都笼统归罪于“模型幻觉”
---

# 从数据到回答：LLM 全链路与张量数据流

> 一个生产级 LLM 系统不是“调一次 API”，而是由离线能力闭环与在线产品闭环咬合而成的版本化流水线。本页用一条端到端数据流与张量形状账本，把语料、Tokenizer、预训练、中训练、后训练、推理 Prefill/Decode 与 RAG/Agent Harness 串成可归因的全景图；训练管线工程细节见 [LLM 训练全流程](/pretraining/llm-training-pipeline)，应用架构见 [LLM 系统设计](/engineering/system-design)。

## 一、问题定义与 2025-2026 现状校准

面试系统设计题最常见的失分点，是把模型当成无版本、无成本、无状态边界的黑盒。完整生命周期应拆成**两个相互反馈的闭环**：

```text
离线能力闭环: 原始语料 -> 清洗/去重/配比 -> Tokenizer -> Pretrain -> Mid-train -> SFT -> RLVR/DPO -> 离线评测门禁 -> 发布
在线产品闭环: 用户请求 -> 鉴权/限流 -> 意图路由 -> RAG/Memory -> Prompt/Output Contract -> Prefill/Decode -> 校验/降级 -> Trace回流
```

2025-2026 年的三个关键链路校准：

1. **Mid-training（中训练 / 退火阶段）正式成为独立环节**：在海量通用预训练与 SFT 之间，普遍插入 $5$% ~ $15$% 预算的高质量退火阶段，集中完成长上下文外推（4K -> 128K+）、高质量代码/数学/合成推理语料上采样，以及学习率余弦/线性衰减。
2. **RLVR 成为后训练核心增长极**：除传统偏好对齐（DPO / RLHF）外，基于可验证奖励的强化学习（RLVR，如 GRPO/PPO 搭配代码单测与数学验证器）直接驱动长 CoT 推理与 Agent 工具使用能力。
3. **评测驱动开发（EDD）绑定版本谱系**：任何一次线上回答质量的变化，都可能源于模型权重、Tokenizer/Chat Template、检索索引、`Prompt Contract`、`Tool Gateway` 或采样参数中的任意一环；不锁定版本谱系的 A/B 对比没有因果解释力。

## 二、核心机制、架构与选型对比

### 2.1 全链路阶段与张量形状演进（以典型 `d=4096, V=128K` 为例）

| 阶段 | 核心输入 / 数据形态 | 关键张量形状演进 | 损失 / 计算目标 | 典型瓶颈 |
| --- | --- | --- | --- | --- |
| 语料治理 | 网页、代码、文档、合成轨迹 | 文本流 -> Parquet 分片 | 清洗、三级去重、PII 脱敏、配比 $p_i$ | 污染泄漏、低质模板放大 |
| Tokenizer | UTF-8 字符串 + Chat Template | `str` -> `int32 (B, S)` | 词表映射、特殊标记、packing | 压缩率失衡、模板错位 |
| Pretrain | 万亿级打包定长 token 序列 | `(B,S)->(B,S,d)->(B,S,V)` | 全 token 自回归 NLL 损失 | 算力 FLOPs、集群通信、稳态 |
| Mid-train | 长文档 + 高质数学/代码/合成 | `(B, S_long, d)`（如 `S=128K`） | RoPE 扩频退火 + 领域上采样 | 长序列激活与 CP 通信 |
| SFT | 多轮对话、JSON、工具调用轨迹 | `(B, S, d)` + `mask (B, S)` | 仅 assistant token 算 NLL（其余 `-100`） | 格式过拟合、EOS 掩码错误 |
| RLVR / DPO | Prompt + 采样 rollout / 偏好对 | Rollout `(B*G, S_out)` -> `(B*G, S, d)` | 可验证奖励 $r$（GRPO）或对比对数比（DPO） | Rollout 吞吐、train-infer 漂移 |
| Serving Prefill | 单请求/批组装后完整输入 | `(sum_S_in, d)` -> 写入 `KV (L, 2, H_kv, S, d_h)` | 一次性并行算首 token（**Compute-bound**） | TTFT 延迟、Prefix Cache 命中 |
| Serving Decode | 仅上一步生成的 1 个 token | `(B_act, 1, d)` 读全量历史 KV | 逐 token 自回归采样（**Memory-BW-bound**） | TPOT / ITL、KV Cache 容量 |
| RAG / Agent Harness | Query + 检索 chunk + 工具循环 | 文本/JSON 契约受控预算 | 策略路由、ACL 过滤、工具幂等、校验 | 延迟放大、注入与越权风险 |

### 2.2 数据治理中的“三级去重”与 Tokenizer 契约

- **训练去重（Deduplication）**：精确哈希 + MinHash/LSH 语义近重复去除，防止模型死记高频模板、浪费 token 预算。
- **评测去污染（Decontamination）**：从训练集剔除与 `Golden Dataset` / 公开 benchmark 重叠的 n-gram 或语义近似样本，保证离线分数真实反映泛化能力。
- **在线知识库去重**：剔除 RAG 库中重复版本文档，防止 Top-K 召回被同一文档多个副本挤占有效 `Context Window`。

Tokenizer 是数据与权重的**硬契约**：
- 必须与 checkpoint 严格绑定版本；替换 Tokenizer 会导致 `embed_tokens` 与 `lm_head` 的行语义错位。
- 新增 `` `<tool_call>` ``、`` `<think>` ``、`` `<image>` `` 等特殊标记时，须同步扩充词表、均值初始化嵌入行，并在入参层转义用户文本防止伪造控制标记。
- 训练、离线评测与在线推理必须共用**完全一致的 Chat Template**。

### 2.3 在线请求 9 步编排与上下文预算公式

一次企业级在线请求不应从“用户提问”直接跳到“模型输出”，标准 `Workflow` / `Agent` 编排为：

1. 身份认证、租户隔离与配额校验。
2. 输入安全检测（Prompt Injection / PII）、限流与字节上限检查。
3. 意图路由：普通问答 / RAG / 受控工具任务 / 人工转接（同时做大小模型分级路由）。
4. 检索或读取可信 `Memory` / 业务库，**先按 ACL 权限过滤**再进入模型。
5. 组装 `system` 指令、历史摘要、证据 chunk、工具 schema 与 `Output Contract`。
6. 选定模型版本、区域、超时 deadline 与解码配置。
7. 流式 Prefill / Decode；若触发工具调用，通过 `Tool Gateway` 执行权限检查、幂等键与沙箱隔离。
8. 后置校验 JSON Schema、敏感输出、引用溯源覆盖率与业务不变量。
9. 返回结果与可解释证据，异步落盘脱敏 Trace 与计量账单。

有限 `Context Window` 下的硬预算不等式：

$$T_{\text{system}} + T_{\text{tools}} + T_{\text{history}} + T_{\text{evidence}} + T_{\text{query}} + T_{\text{reserved\_out}} \le T_{\text{window}}$$

超预算时严禁盲目截断末尾（会删掉安全指令或最新用户意图）；应固定 `system` 与 `reserved_out` 硬配额，对旧历史做摘要压缩，对检索证据按 Rerank 分值贪心填充。

### 2.4 失败分类与降级策略

| 失败类型 | 典型触发 | 正确处理策略 | 禁止行为 |
| --- | --- | --- | --- |
| 瞬时基础设施故障 | 网络超时、上游 429/5xx | 指数退避重试 + 总 deadline 熔断（仅限幂等读） | 无退避死循环重试写操作 |
| 单模型/单区不可用 | 供应商故障、配额耗尽 | 切换经评测验证的兼容备选模型/区域 | 静默切到未过合规/安全门禁的模型 |
| 信息或参数不足 | 检索零命中、必填槽位缺失 | 向用户发出最小必要澄清问题 | 编造默认值或凭空补全事实 |
| 高风险 / 越权 | 命中安全策略、不可逆资金/删除操作 | 拒答、人工审批挂起或转人工 | 以模型自然语言“已执行”代替真实工具回执 |

### 2.5 “模型回答错了”全链路归因表

| 归因层级 | 占比直觉（经验） | 核查证据 | 典型根因 | 对应修复 |
| --- | ---: | --- | --- | --- |
| 数据 / 知识库层 | 30% ~ 40% | 原始文档版本、chunk 切片 | 文档过期、表格解析错乱、缺核心事实 | 更新同步管线与版面解析 |
| 检索 / 权限层 | 20% ~ 30% | 召回 Top-K、ACL 过滤日志 | 关键词未命中、Rerank 截断、权限配置错 | 混合检索（BM25+Dense）+ 调优 K |
| 上下文 / 模板层 | 15% ~ 20% | 实际送入模型的 raw prompt | 历史截断丢目标、Chat Template 少角色符 | 修复预算分配器与模板单测 |
| 工具 / Harness 层 | 10% ~ 15% | `tool_call` 入参与 raw return | 参数 Schema 歧义、工具返回超长截断/报错 | 收紧 Tool Contract 与错误提示 |
| 模型 / 解码层 | 10% ~ 15% | `model@rev`、logprobs、采样参数 | 温度过高、能力不足、微调遗忘 | 调采样参数、升级路由或增量微调 |

## 三、可运行代码 / 配置样例或量化算例

### 3.1 全链路张量形状追踪与上下文预算校验（Python）

```python
from dataclasses import dataclass
from typing import Dict


@dataclass
class ModelDims:
    vocab: int = 128_256
    layers: int = 32
    hidden: int = 4096
    n_heads: int = 32
    n_kv_heads: int = 8
    ffn: int = 14_336

    @property
    def head_dim(self) -> int:
        return self.hidden // self.n_heads


def trace_shapes(dims: ModelDims, batch: int, seq_in: int, decode_batch: int) -> Dict[str, str]:
    d, h, h_kv, dh = dims.hidden, dims.n_heads, dims.n_kv_heads, dims.head_dim
    return {
        "1_token_ids_train": f"({batch}, {seq_in}) int32",
        "2_embed_output": f"({batch}, {seq_in}, {d}) bf16",
        "3_q_proj_train": f"({batch}, {h}, {seq_in}, {dh}) bf16",
        "4_kv_proj_train": f"({batch}, {h_kv}, {seq_in}, {dh}) bf16",
        "5_mlp_swiglu_inter": f"({batch}, {seq_in}, {dims.ffn}) bf16",
        "6_lm_head_logits": f"({batch}, {seq_in}, {dims.vocab}) fp32 (or chunked)",
        "7_sft_loss_mask": f"({batch}, {seq_in}) bool/int (-100 ignores prompt/pad)",
        "8_prefill_kv_write": f"({dims.layers}, 2, {h_kv}, {seq_in}, {dh}) bf16/req",
        "9_decode_step_hidden": f"({decode_batch}, 1, {d}) bf16 -> reads full KV cache",
    }


def allocate_context_budget(
    window: int, system_tok: int, tool_tok: int, query_tok: int, reserved_out: int,
    history_tok: int, evidence_tok: int
) -> Dict[str, int]:
    fixed = system_tok + tool_tok + query_tok + reserved_out
    if fixed > window:
        raise ValueError(f"Fixed tokens ({fixed}) exceed context window ({window}).")
    remaining = window - fixed
    # Prioritize grounded evidence up to 70% of remaining budget, then recent history
    ev_cap = min(evidence_tok, int(remaining * 0.7))
    hist_cap = min(history_tok, remaining - ev_cap)
    # Give unused history slack back to evidence if any
    ev_final = min(evidence_tok, remaining - hist_cap)
    return {"fixed": fixed, "evidence_used": ev_final, "history_used": hist_cap, "slack": remaining - ev_final - hist_cap}


if __name__ == "__main__":
    for step, shape in trace_shapes(ModelDims(), batch=4, seq_in=4096, decode_batch=64).items():
        print(f"{step:24s}: {shape}")
    print("Budget allocation:", allocate_context_budget(32768, 800, 1200, 250, 2048, 12000, 25000))
```

### 3.2 可复现的脱敏线上 Trace 契约（JSON）

```json
{
  "request_id": "req_01JFK8X29M",
  "tenant_id_hash": "sha256:9a4e...1f",
  "versions": {
    "policy": "policy-2026-11-01",
    "prompt": "support-rag-v24",
    "model": "qwen/qwen3-32b@rev-202610",
    "tokenizer_sha": "8c21b9d",
    "retrieval_index": "kb-prod-2026-12-03"
  },
  "decoding": {"temperature": 0.2, "top_p": 0.95, "max_tokens": 1024},
  "tokens": {"input": 3840, "prefix_cached": 2560, "output": 312},
  "tool_calls": [{"name": "get_ticket", "idempotency_key": "idk_881", "status": "ok", "ms": 84}],
  "latency_ms": {"ttft": 240, "total": 1820},
  "validation": {"schema": "pass", "citation_coverage": 0.95, "pii_redacted": true}
}
```

## 四、生产踩坑与线上排障清单

| 线上现象 | 根因定位 | 关键观测指标 | 最小侵入修复 |
| --- | --- | --- | --- |
| 离线 benchmark 分数虚高，上线真实问答大幅不及预期 | 训练集与评测集存在数据污染，或离线温度/模板与线上不一致 | n-gram 重叠率、离线/线上分布切片分差 | 做严格去污染；离线评测 Harness 复用线上同一 Prompt/模板/采样配置 |
| 微调模型输出停不下来，反复自问自答模拟用户下一轮 | SFT 阶段把 `user` 轮次算进了 loss，或把 `EOS` token 误标为 `-100` 屏蔽 | `finish_reason=length` 占比、EOS token 概率 | 核查 loss mask 单元测试：确保 `assistant` 内容 + 终止 `EOS` 参与损失 |
| 切换推理引擎后同权重模型准确率骤降 5+ 分 | 推理引擎默认加载了不同的 Chat Template 或重复添加 `<bos>` token | raw token ID diff（对比 HF 与 vLLM） | 在 CI 中加 token ID 逐位对齐校验，显式锁定 `tokenizer_config.json` |
| 长对话第 10 轮后突然无视系统安全规范 | 上下文超长后触发“FIFO 头部截断”，把 `system` 指令挤出窗口 | `input_tokens` 分布、策略违规率 | 改用分桶预算分配器：锁定 `system` 与 `reserved_out`，只压缩中段历史 |
| Trace 日志引发安全合规告警 | 为方便调试将用户原文、API Key 与敏感内部文档明文写入永久日志 | PII 扫描命中数、日志 TTL | 入库前做 PII 脱敏/哈希、分级权限隔离并配置自动 TTL 与删除链路 |
| 平均指标上升但核心 VIP 客户投诉激增 | 仅看全局平均分，掩盖了特定语言、长文档或复杂工具子切片的退化 | 分切片（任务/租户/长度/语言）成功率 | 建立分层 `Golden Dataset` 切片门禁，任一关键切片退化即阻断发布 |

::: details 进阶深挖：企业 LLM 助手 6 步白板设计模板与反馈飞轮
面对“设计一个企业 LLM 助手”类开放面试题，建议按以下 6 步在 5 分钟内画出闭环骨架：
1. **目标与红线**：定义可量化业务指标（解决率、转人工率、P95 TTFT、单次成本）与禁止自动执行的高风险写操作。
2. **身份与可信边界**：画清租户隔离、文档 ACL 继承链路，避免 `Lethal Trifecta`（私密数据 + 不可信外部输入 + 外发/写权限三者同时暴露无隔离）。
3. **请求编排**：路由（`Workflow` 优先，仅开放子任务用 `Agent`）-> 混合 RAG + Rerank -> `Tool Gateway` -> `Output Contract` 校验。
4. **预算与降级**：写明 Token 预算公式、延迟 deadline、分级模型路由，以及重试/切区/澄清/人工接管四类降级路径。
5. **版本与观测**：以 Trace JSON 绑定 `model` / `prompt` / `index` / `policy` / `tool` 五元组版本，支撑灰度发布与秒级回滚。
6. **数据飞轮**：线上 bad case（点踩、人工改写、校验失败、工具报错）经脱敏聚类标注 -> 优先补充 `Golden Dataset` 回归集 -> 按 ROI 依次驱动知识库修复、Prompt/检索调优、最后才考虑 SFT/RLVR 重训。
:::

## 五、延伸阅读与关联实验

- [LLM 训练全流程](/pretraining/llm-training-pipeline)：深入离线端 Pretrain / Mid-train / Post-train 工程编排。
- [预训练数据工程](/pretraining/data-engineering)：清洗、MinHash 去重、去污染与数据配比。
- [Mask 与 Padding](/basics/masks-padding) 与 [Tokenizer 与分词](/basics/tokenizer)：理解 SFT `-100` 掩码与 packing 边界。
- [模型评估与幻觉](/evaluation/evaluation) 与 [评测与发布门禁](/interview/evaluation-release-gates)：四层评测体系与 EDD 实践。
- [LLM 应用系统设计](/engineering/system-design) 与 [LLMOps 运维体系](/engineering/llmops)。
- 关联实验：[Lab 05 生产级网关与全链路评测](/labs/lab05-production-gateway-eval)。

## 六、高频面试追问

**Q1：一个 LLM 产品怎样才算真正形成“双闭环”？**
离线闭环负责把合法可追溯的语料经清洗、预训练、中训练、SFT/RLVR 与离线门禁评测产出版本化模型；在线闭环负责鉴权、路由、上下文组装、推理、工具校验与观测。二者通过脱敏 Trace 与 bad case 标注回流连接——线上失败样本进入 `Golden Dataset` 回归集，驱动下一轮知识库、Prompt、检索或权重迭代。

**Q2：为什么现在普遍在 Pretrain 和 SFT 之间增加 Mid-training 阶段？**
通用预训练数据量大但质量参差、序列较短；直接做 SFT 数据量太小，不足以注入长上下文外推能力或重塑数学/代码底层表示。Mid-training 在学习率退火期集中喂入高质量长文档、代码、数学与合成推理语料，以远低于重头训练的成本显著抬高底座上限。

**Q3：SFT 阶段 `labels` 为什么要把 prompt 部分设为 `-100`？**
因为 SFT 的目标是教模型“给定指令后如何产出高质量回答”，而非去拟合用户提问的统计分布。若对 prompt 算 loss，模型会浪费容量记忆提问句式，甚至在长 RAG 上下文中被文档 token 稀释梯度。PyTorch `cross_entropy` 默认 `ignore_index=-100` 会直接跳过这些位置（但必须保留 assistant 末尾的 `EOS`）。

**Q4：Prefill 和 Decode 在张量形状与硬件瓶颈上有什么本质区别？**
Prefill 一次接收整段输入 `(sum_S_in, d)`，做大矩阵乘（GEMM），算术强度高，属于 **Compute-bound**，主导 **TTFT**；Decode 每步每请求仅输入 1 个 token `(B_act, 1, d)`，却要从 HBM 读取全部历史 KV Cache，算术强度低，属于 **Memory-Bandwidth-bound**，主导 **TPOT / ITL**。这也是 PD 分离部署的物理根因。

**Q5：业务反馈“模型老是胡说八道”，你会按什么顺序排查？**
按成本与命中率从外到内排查：① 核查知识库里是否存在正确且最新的事实；② 查 ACL 与检索 Top-K 是否把证据召回并排进前位；③ 查送入模型的 raw prompt 是否因窗口超限截断了证据或 Chat Template 错位；④ 查工具返回是否报错/截断；⑤ 最后才查模型版本、采样温度与能力边界。

**Q6：如何系统性控制 LLM 线上推理成本，而不是简单把所有请求切到小模型？**
先通过 Trace 拆清输入/输出 token、重试、工具多轮放大与缓存命中账本。高 ROI 组合拳包括：稳定前缀布局提升 `Prefix Cache` 命中率、检索精排与上下文压缩减少无效输入、`Output Contract` 限制冗余输出、热点 FAQ 走 `Semantic Cache`、以及按复杂度/风险做大小模型分级路由，同时监控转人工率防止“省了 token 赔了业务”。

**Q7：为什么离线评测不能替代线上监控，反之亦然？**
离线评测可控、可复现，适合做版本对照与 CI 发布门禁，但无法覆盖真实用户分布漂移、上游工具抖动与长尾攻击；线上监控反映真实业务体验与系统 SLO，但属于事后发现，单靠线上会让故障直接冲击用户。生产发布必须“离线门禁 + 灰度观测 + 自动回滚”并用。
