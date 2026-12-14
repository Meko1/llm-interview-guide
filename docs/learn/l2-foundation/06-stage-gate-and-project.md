---
title: L2 关卡验收与知识库复盘
stage: L2 基础
order: 6
difficulty: 基础
readingTime: 25 分钟
prerequisites:
  - text: L2-01 应用视角的模型底层机制
    link: /learn/l2-foundation/01-internals-for-app-devs
  - text: L2-02 结构化输出与契约工程
    link: /learn/l2-foundation/02-structured-outputs
  - text: L2-03 RAG 核心链路与混合检索
    link: /learn/l2-foundation/03-rag-fundamentals
  - text: L2-04 评测驱动开发（EDD）
    link: /learn/l2-foundation/04-eval-driven-dev
  - text: L2-05 从脚本到异步流式服务
    link: /learn/l2-foundation/05-service-architecture
lab:
  text: Lab 03 从零手写 Hybrid RAG
  link: /labs/lab03-hybrid-rag
outcomes:
  - 独立运行并改造 Lab 02 与 Lab 03，贯通「混合检索 -> 契约校验 -> 引用核验 -> 评测门禁」完整闭环
  - 能依据实测指标快速二分定位检索故障、生成幻觉、越权泄露与流式服务异常
  - 完成 8 项可验证验收清单与 5 道模拟面试自测，确认具备进入 L3 进阶的工程准备度
---

# 06 L2 关卡验收与知识库复盘

> **TL;DR**：**Stage Gate（阶段关卡）**不是「把文章划到底部就算学会」，而是用可运行的代码、可复现的消融实验、可定位的故障排查能力与可量化的项目复盘证明你已经掌握 **L2 基础**。通关本节后，你将具备独立交付一个**多租户、可溯源、带 Schema 契约与 CI 评测门禁的企业级知识库服务**的能力。

## L2 知识闭环总览：五章如何拼成一个真实系统

```text
用户请求 (tenant_id, acl_roles, Idempotency-Key, trace_id)
   │
   ▼  [05 异步流式服务层] FastAPI / WebFlux / ReadableStream + 超时/退避/断连取消
   │
   ▼  [03 在线混合检索]   ACL 预过滤 -> BM25 + 向量召回 -> RRF 融合 (k=60) -> Top-K Chunks
   │
   ▼  [01 模型底层约束]   稳定 Prefix (命中 Prefix Cache) + 证据首尾布局 + Token/KV 预算控制
   │
   ▼  [02 输出契约层]     约束解码 -> JSON Schema 校验 -> @assert/@check -> 有界修复重试
   │
   ▼  [03 溯源与拒答核验] 核验 [chunk_id] ∈ retrieved_ids，无证据强制输出 abstention
   │
   ▼  [04 离线 EDD 闭环]  Open/Axial Coding -> Golden Dataset -> 三级评分器 -> CI Diff 门禁
```

| 对应章节 | 在系统中的职责 | 缺失该环的典型线上事故 |
| :--- | :--- | :--- |
| [01 模型底层机制](/learn/l2-foundation/01-internals-for-app-devs) | 控制 TTFT、TPOT、Prefix Cache 与有效上下文布局 | 整库直塞引发延迟飙升、中段规则失效、KV 显存 OOM |
| [02 结构化输出与契约](/learn/l2-foundation/02-structured-outputs) | 强类型 **Output Contract**、分层断言与版本兼容 | 下游 API 解析崩溃、枚举越界、Schema 升级引发全线报错 |
| [03 RAG 与混合检索](/learn/l2-foundation/03-rag-fundamentals) | 解析切分、ACL 预过滤、RRF 融合与引用溯源 | 报错码漏召回、过期文档污染、跨租户越权泄露、无证据编造 |
| [04 评测驱动开发](/learn/l2-foundation/04-eval-driven-dev) | 错误分析、**Golden Dataset** 与基线 Diff 门禁 | 改 Prompt 打地鼠、总分掩盖拒答暴跌、模型升级盲飞 |
| [05 异步流式服务](/learn/l2-foundation/05-service-architecture) | 异步 SSE、断连控制、三级超时与幂等键 | 同步阻塞拖垮吞吐、流中断脏数据入库、重试惊群与重复扣费 |

## 端到端 Capstone 实操：贯通 Lab 02 与 Lab 03

两套 **Capstone Lab** 均采用纯 Python 标准库实现，支持零费用确定性离线 `--mock` 模式与真实 OpenAI 兼容接口 `--live` 模式（详见 [ADR-0003](/adr/0003-zero-dependency-python-labs-with-offline-mock-mode)）。

### 核心模块地图

| 实验目录 | 关键源码文件 | 覆盖的 L2 核心能力 |
| :--- | :--- | :--- |
| `labs/lab02_structured_eval/` | `schema_validator.py`, `eval_runner.py`, `dataset.json`, `run.py` | 10 条工单抽取 **Golden Dataset**、硬断言与软检查、定向错误反馈修复循环、`v1` vs `v2` CI Diff 门禁 |
| `labs/lab03_hybrid_rag/` | `chunker.py`, `retriever.py`, `rag_pipeline.py`, `corpus.json`, `eval_queries.json`, `run.py` | 4 种切分策略（定长/递归/标题/父子）、BM25 + 向量 + RRF 融合、Pre-Filter vs Post-Filter ACL 对比、引用核验与拒答 |

### 第一步：离线基线一键跑通

```bash
# 1. 运行 Lab 02：结构化 Schema 校验、修复重试与 v1/v2 CI 门禁对比
python -m labs.lab02_structured_eval.run --mock --strict

# 2. 运行 Lab 03：多策略切分、BM25/向量/RRF 混合检索、ACL 预过滤对比与引用核验
python -m labs.lab03_hybrid_rag.run --mock

# 3. 执行自动化单元测试（如测试目录已就绪）
python -m unittest discover -s labs -p "test_*.py" -v
```

### 第二步：核对实测基线指标（`--mock` 模式）

**Lab 02 离线基线（`dataset.json`，10 条用例，`--max-retries 2`）**：

| 指标 | `v1` Baseline | `v2` Candidate | Delta | CI 门禁阈值 |
| :--- | ---: | ---: | ---: | :--- |
| Schema Pass Rate (`@assert`) | 90.0% | 100.0% | +10.0 pp | `>= 95%` |
| Field Exact Accuracy (`@assert`) | 68.0% | 100.0% | +32.0 pp | `>= 90%` |
| Full Case Exact Match (`@assert`) | 40.0% | 100.0% | +60.0 pp | 参考项 |
| Abstention Accuracy (`@assert`) | 33.3% | 100.0% | +66.7 pp | `>= 90%` |
| Soft Check Pass Rate (`@check`) | 70.0% | 100.0% | +30.0 pp | `>= 85%` |
| Repair Retries Triggered | 3 | 1 | -2 | 参考项 |
| Avg Cost per Case (USD) | 0.000158 | 0.000159 | +0.000001 | `<= 0.0020` |

重点观察 `v1` 在 `--mock` 下的典型失败模式：
- `TC-05`（缺失字段）：`order_id` 输出了字符串 `'UNKNOWN'` 而非 `None`，直观印证「Schema 通过率 90% 但字段准确率仅 68%」的语义偏差。
- `TC-07` / `TC-08`（对抗注入与标签逃逸）：语法全部 `OK`，但 `category` 被注入劫持为 `'refund'`。
- `TC-09`（多问题工单）：`v1` 枚举越界输出 `'damage_and_invoice'`，耗尽 2 次修复重试（`att=3`）仍失败；`v2` 经过 1 次定向错误反馈（`att=2`）成功修复通过。

**Lab 03 离线基线（`corpus.json` 8 篇文档，`eval_queries.json` 10 条查询，`--top-k 2 --rrf-k 60`）**：

| 检索模式 | Recall@2 | MRR | nDCG@2 | CiteValid | AbstainAcc | ACL Leaks |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `bm25` | 100.0% | 1.000 | 1.000 | 83.3% | 75.0% | 0 |
| `vector` | 100.0% | 1.000 | 1.000 | 100.0% | 75.0% | 0 |
| `hybrid`（RRF） | 100.0% | 1.000 | 1.000 | 100.0% | 75.0% | 0 |

同时留意 Lab 03 第 `[3]` 节的多租户过滤对照输出（调用方 `tenant_a`，角色 `support`，请求 `top_k=2`）：
- **Pre-Filter（预过滤）**：返回 `2/2` 条已授权块（`['DOC-A04#c2', 'DOC-A04#c1']`）。
- **Post-Filter（后过滤）**：返回 `0/2` 条空结果（`[]`），因为全局 Top-2 全被其他租户/高权限文档占满后被丢弃。

以及第 `[4]` 节的三类典型问答验证：
- 授权报错码查询（`ERR-4209 报错如何处理？`）-> `[GROUNDED]`，返回带 `[DOC-A01#p1]` 合法引用的答案。
- 越权财务查询（`查询 FIN-POOL-A88 准备金账户余额`）-> `[ABSTAIN]`，因无授权命中触发安全拒答。
- 域外无证据查询（`公司食堂每周三晚餐菜单是什么？`）-> `[ABSTAIN]`，拒绝编造答案。

### 第三步：切换真实模型与 4 项必做消融实验

```bash
# 可选：连接真实 OpenAI 兼容端点（支持 OpenAI / DeepSeek / Qwen / Ollama / vLLM）
export OPENAI_API_KEY="your-api-key"
export OPENAI_BASE_URL="https://api.openai.com/v1"
export OPENAI_MODEL="gpt-4o-mini"

python -m labs.lab02_structured_eval.run --live --max-retries 2
python -m labs.lab03_hybrid_rag.run --live --top-k 3 --rrf-k 60
```

| 实验编号 | 直接可执行的命令 / 改动 | 预期观察到的核心信号 | 关联文档 |
| :--- | :--- | :--- | :--- |
| Ablation-1 | `python -m labs.lab02_structured_eval.run --mock --max-retries 0 --strict` | 关闭定向错误反馈后，`TC-03`（v1）与 `TC-09`（v2）首次失败无法修复，触发 `--strict` 非零退出码拦截 | [Lab 02](/labs/lab02-structured-eval) |
| Ablation-2 | 在 `dataset.json` 中新增 2 条自定义边界/拒答用例并重跑 | 观察分桶指标（尤其是 `Abstention Accuracy`）如何随新坏例即时暴露短板 | [Lab 02](/labs/lab02-structured-eval) |
| Ablation-3 | `python -m labs.lab03_hybrid_rag.run --mock --top-k 1 --rrf-k 5` 对比 `--rrf-k 60` | 体会 `top_k` 收窄与 RRF 平滑系数 `k` 变小后，单路排序波动对 `Recall@K`、`nDCG@K` 与 `CiteValid` 的影响 | [Lab 03](/labs/lab03-hybrid-rag) |
| Ablation-4 | 在 `corpus.json` 加入一条无标点长表格或同义改写查询，对比 4 种切分器 | 观察 `fixed` 切分打断上下文 vs `parent_child` 小块召回大块回传的收益 | [Lab 03](/labs/lab03-hybrid-rag) |

### 第四步：把 Lab 02 与 Lab 03 串成单次端到端验收脚本

在真实服务中，检索溯源与 **Output Contract** 校验是串联在同一条请求链路上的。下面这段脚本直接复用仓库里的 `validate_json_schema`（Lab 02）与 `RAGPipeline`（Lab 03），验证「授权问答 -> 结构化响应契约校验 -> 越权安全拒答」三条硬不变量（在仓库根目录执行即可）：

```python
from labs.lab02_structured_eval.schema_validator import validate_json_schema
from labs.lab03_hybrid_rag.chunker import load_corpus, parent_child_chunk
from labs.lab03_hybrid_rag.rag_pipeline import RAGPipeline, create_rag_mock_client
from labs.lab03_hybrid_rag.retriever import AccessContext, HybridRetriever

RAG_RESPONSE_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["schema_version", "status", "answer", "citations", "citation_valid"],
    "properties": {
        "schema_version": {"type": "string", "enum": ["1.0"]},
        "status": {"type": "string", "enum": ["grounded", "insufficient_evidence"]},
        "answer": {"type": "string", "minLength": 1},
        "citations": {"type": "array", "items": {"type": "string"}},
        "citation_valid": {"type": "boolean"},
    },
}


def build_pipeline() -> RAGPipeline:
    docs = load_corpus()
    parents, children = [], []
    for doc in docs:
        p_list, c_list = parent_child_chunk(doc)
        parents.extend(p_list)
        children.extend(c_list)
    retriever = HybridRetriever(children, rrf_k=60)
    return RAGPipeline(
        retriever,
        parent_map={p.chunk_id: p for p in parents},
        client=create_rag_mock_client(),
    )


def serve_and_verify(pipe: RAGPipeline, query: str, access: AccessContext) -> dict:
    res = pipe.answer(query, access=access, mode="hybrid", top_k=2)
    payload = {
        "schema_version": "1.0",
        "status": "insufficient_evidence" if res.abstained else "grounded",
        "answer": res.answer,
        "citations": list(res.citation_check.cited_ids),
        "citation_valid": bool(res.citation_check.valid),
    }
    errors = validate_json_schema(payload, RAG_RESPONSE_SCHEMA)
    assert not errors, f"Output Contract violated: {[e.to_feedback_line() for e in errors]}"
    assert payload["citation_valid"], "Citation grounding verifier rejected response"
    if payload["status"] == "grounded":
        assert len(payload["citations"]) >= 1, "Grounded response must cite >= 1 chunk"
    return payload


if __name__ == "__main__":
    pipeline = build_pipeline()
    ctx = AccessContext(tenant_id="tenant_a", roles=("support",))

    ok_res = serve_and_verify(pipeline, "ERR-4209 报错如何处理？", ctx)
    deny_res = serve_and_verify(pipeline, "查询 FIN-POOL-A88 准备金账户余额", ctx)
    assert ok_res["status"] == "grounded"
    assert deny_res["status"] == "insufficient_evidence"
    print("L2 integration smoke check PASSED:", ok_res["citations"], deny_res["status"])
```

## 生产故障排查矩阵（Troubleshooting Playbook）

线上知识库出现异常时，**不要第一时间去改 Prompt**。先按「基础设施 -> 离线索引 -> 在线检索 -> 生成与契约」逐段二分隔离：

| 线上故障现象 | 优先隔离层级 | 最小诊断动作 / 查询 | 针对性修复手段 |
| :--- | :--- | :--- | :--- |
| `Recall@5` 突然从 0.88 跌至 0.61 | 离线索引 / 在线检索 | 抽 10 条失败 Query，脱离 LLM 直接查索引原文与未过滤 Top-50 排名 | 检查文档解析器变更、Embedding 模型版本是否混用（查询与索引向量空间不一致）或增量同步中断 |
| `Recall@5` 正常，但 `Faithfulness` / 引用核验失败率上升 | 生成 / 上下文布局 | 打印实际注入 **Context Window** 的 Prompt，检查目标 **Chunk** 位置与总 Token 数 | 裁剪无关块降低 **Context Rot**；高分证据置首尾；强化 `[chunk_id]` 约束与引用存在性硬断言 |
| 出现跨租户或跨角色敏感信息泄露 | 权限过滤 / 缓存层 | 检查检索日志 `retrieved_ids` 的 `tenant_id/acl_roles` 与 **Semantic Cache** 命中记录 | 强制索引层 ACL 预过滤（严禁仅靠 Prompt 防护）；缓存键补齐 `(tenant_id, role_hash, doc_version)` |
| JSON 解析失败或修复重试率突增 | Output Contract / 模型 | 按 `finish_reason` 与错误字段路径分组聚合近 1 小时失败日志 | `finish_reason == "length"` 调大输出预算并精简字段；模型快照漂移则锁定版本并升级约束解码 |
| 报错码、SKU、条款号查询命中率接近 0 | 在线检索 / 分词 | 单独检查该 Query 的 Tokenizer 切词结果与 BM25 倒排项 | 确认精确标识符未被分词器拆碎或当停用词过滤；补齐 BM25 路与 RRF 融合 |
| 高选择性权限用户大量触发「无证据拒答」 | 向量过滤策略 | 对比全局 Top-20 与过滤后剩余条数，检查是否误用后过滤 | 将后过滤切换为预过滤 + 迭代扫描（`pgvector` iterative scan / `Qdrant` ACORN）或租户独立分区 |
| TTFT 飙升至数秒，TPOT 几乎不变 | Prefill / 缓存 / 队列 | 对比输入 Token P95 分布与服务端 **Prefix Cache** 命中率 | 剥离 System Prompt 顶部的动态时间戳/随机 ID；压缩多轮历史；拆分长输入异步通道 |
| SSE 流在生产环境卡死 10 秒后一次性弹出 | 反向代理 / 异步循环 | 用 `curl -N` 直连后端与经网关访问对比；监控单核 CPU 与事件循环延迟 | 补齐 `X-Accel-Buffering: no` 与 `Cache-Control: no-cache`；将同步 CPU/IO 任务移出 `asyncio` 主线程 |

更多线上排障模式见 [应用故障排查 Playbook](/interview/application-troubleshooting-playbook)。

## 上线前架构评审门禁（Launch Readiness Review）

在把 L2 级别的知识库服务推向生产前，可直接使用下表做 PR / 架构评审：

| 评审维度 | 必检门禁项 | 不通过的风险后果 |
| :--- | :--- | :--- |
| 索引数据面 | 源文档更新时是否清理旧版本 **Chunk**；PDF 表格与页眉是否完成抽检 | 新旧制度同时召回导致回答自相矛盾；表格数值错位 |
| 检索安全面 | 权限过滤是否在存储/索引层预执行；**Semantic Cache** 是否按租户与角色分区 | 提示词注入即可套出跨租户或高权限机密文档 |
| 契约兼容面 | 输出是否携带 `schema_version`、可空 `null` 与 `unknown` 枚举；重试是否有界（`<= 2`） | 上游小改动击穿消费方反序列化；无限重试引发成本失控 |
| 评测门禁面 | CI 是否跑分桶 Diff 报告；`dev` 与 `holdout` 是否隔离；是否固定模型快照版本 | 均值掩盖拒答暴跌；厂商静默升级权重导致线上质量漂移 |
| 流式服务面 | 是否配置 `connect/read/total` 三级超时、Full Jitter 退避、类型化 `error/done` 帧与 `Idempotency-Key` | 僵尸连接打满槽位、半截输出误入库、弱网重试重复扣费 |

## 简历与面试项目讲述升级模板

初级写法堆砌框架名词，高阶工程写法聚焦**问题基线、架构权衡、可验证指标与兜底边界**。

| 表达维度 | 低信号写法（避免） | 高阶工程写法（推荐结构） |
| :--- | :--- | :--- |
| 项目定位 | 「基于 LangChain 和向量库搭建了智能问答助手，效果很好。」 | 「负责 B 端多租户客服知识库问答服务，服务 `N` 个租户与 `M` 万份制度/工单文档，支持句级引用溯源与无证据拒答。」 |
| 检索与切分 | 「把 PDF 切分后存进向量库，用相似度搜索找到相关内容。」 | 「通过 Error Analysis 定位多栏表格乱码与报错码漏召回占失败 `X%`，引入版面解析、标题+父子切分及 BM25+向量 RRF（`k=60`）与 ACL 预过滤，`Recall@5` 从 `A%` 提升至 `B%`，跨租户越权测试 `0` 泄露。」 |
| 契约与评测 | 「优化了 Prompt，手动测试了很多问题，准确率很高。」 | 「设计版本化 **Output Contract**（约束解码 + `@assert/@check` + 2 轮定向修复），构建 `K` 条分桶 **Golden Dataset**（含 `15%` 拒答与 `10%` 注入）接入 CI Diff 门禁，拦截多次拒答退化回归，Schema 最终合法率达 `C%`。」 |
| 服务与成本 | 「用 FastAPI 封装了流式接口，提升了用户体验。」 | 「将同步调用重构为异步 SSE 服务，补齐三级超时、Full Jitter 退避、断连取消与 `Idempotency-Key`；固化静态前缀提升 **Prefix Cache** 命中率，P95 TTFT 降至 `D` ms，千次请求成本控制在 `E` USD。」 |

**3 分钟口述骨架（可直接套用准备面试）**：
1. **业务背景与硬约束（20s）**：用户是谁、语料规模与更新频率、最怕出什么事故（如越权泄露或错误退款承诺）。
2. **错误分析基线（30s）**：第一版上线/内测后抽样看了多少条真实 Trace，Open/Axial Coding 归因出 Top-3 失败模式各占多少。
3. **关键架构取舍（60s）**：为什么选 Hybrid RAG 而非长上下文直塞或微调；为什么用预过滤替代后过滤；如何在约束解码中留出 `null`/`unknown` 避免语义编造。
4. **量化结果与门禁（40s）**：展示检索指标（`Recall@K`/`nDCG@K`）、生成与契约指标（Schema/字段准确率/拒答准确率）、延迟（TTFT/TPOT）与单千次请求成本（USD）的前后对比。
5. **已知边界与下一步（30s）**：诚实说明当前单跳检索与引用存在性校验的局限（例如尚未做 Cross-Encoder Rerank 与语义蕴含校准），自然引出向 L3 进阶的演进规划。

> **诚实底线**：面试官一定会追问每个数字的样本量、采样口径与前后对照条件。所有占位指标 `A/B/C/D/E` **必须填写你在真实项目或 Lab 消融实验中亲自测得的数据**，严禁编造未经验证的百分比。

## L2 基础关卡验收清单

每完成一项可验证动作后再勾选，进度会自动保存在当前浏览器 `localStorage` 中。

<LearningChecklist
  storage-key="l2-gate"
  title="L2 基础关卡验收清单"
  subtitle="进度自动保存在本地浏览器"
  :items="[
    { id: 'l2-kv-math', text: '能不查公式独立估算 70B GQA-8 模型在 32K 上下文下的单请求 KV Cache 显存（10.0 GiB）', hint: '验证能区分 MHA/GQA、Prefill 计算瓶颈与 Decode 带宽瓶颈' },
    { id: 'l2-cache-boundary', text: '能清晰区分 KV Cache、Prefix Cache 与 Semantic Cache 的作用域与失效/安全边界', hint: '对照 GLOSSARY.md 自查，不混淆三者' },
    { id: 'l2-lab02-pass', text: '本地成功运行 Lab 02（--mock --strict），并执行 --max-retries 0 对比关闭修复重试的门禁结果', hint: '命令：python -m labs.lab02_structured_eval.run --mock --strict' },
    { id: 'l2-contract-compat', text: '能说明硬断言 @assert 与软检查 @check 的区别，并给出零停机变更字段类型的三步迁移方案', hint: 'Expand -> Migrate -> Contract + schema_version + 枚举 unknown 兜底' },
    { id: 'l2-lab03-pass', text: '本地成功运行 Lab 03（--mock），并对比 bm25 / vector / hybrid 与 --rrf-k 参数变化后的指标', hint: '命令：python -m labs.lab03_hybrid_rag.run --mock' },
    { id: 'l2-acl-prefilter', text: '确认 ACL 多租户过滤发生在检索引擎预过滤层，且程序化验证所有回答中的 [chunk_id] 属于 retrieved_ids', hint: '对照 Lab 03 第 [3] 节 Pre-Filter (2/2) vs Post-Filter (0/2) 实测输出' },
    { id: 'l2-edd-taxonomy', text: '能复述 Open Coding -> Axial Coding -> Failure Taxonomy 流程，并手算一次 Recall@5、MRR 与 nDCG@5', hint: '理解为何 CI 必须做分桶 Diff 门禁而非只看总分均值' },
    { id: 'l2-async-sse', text: '能写出异步 SSE 的类型化错误帧（partial: true）、Nginx 防缓冲头、三级超时与 Idempotency-Key 状态机', hint: '能判断何时立即取消上游生成、何时使用 Redis Stream 断点续传' }
  ]"
/>

## L2 通关模拟面试（5 题 + 评分标准）

建议定时 20 分钟口述作答，按每题 0–3 分自评（**总分 15 分，达到 11 分及以上建议推进 L3 进阶**）：

| 题号 | 模拟面试题 | 0–1 分（未达标） | 2 分（达标） | 3 分（优秀） |
| :--- | :--- | :--- | :--- | :--- |
| Q1 | 线上客服知识库改用 64K 长上下文后，P95 TTFT 暴涨 4 倍且偶发忘记 System Prompt 中段规则，怎么定位与治理？ | 只答「换更快的模型」或「把规则写得更严厉」 | 指出 Attention $O(n^2)$ 与 Lost in the Middle，提出裁剪上下文与首尾布局 | 进一步量化输入分布、检查 **Prefix Cache** 前缀稳定性（剔除动态变量）、对比 **Hybrid Retrieval** 替代直塞的成本与延迟 ROI |
| Q2 | 你们开启了严格 JSON Schema 约束解码后，解析报错归零，但业务反馈抽取出的「开票日期」错误率反而上升了，为什么？ | 认为约束解码不会出错，归咎于模型幻觉 | 指出语法合规 $\ne$ 语义正确，必填非空日期迫使模型编造占位值 | 给出可空 `null` + `unknown` 枚举 + `evidence_quote` 前置字段，并结合 `@assert/@check` 与定向错误反馈闭环修复 |
| Q3 | 面向 50 家企业租户的混合检索知识库，如果某个大客户要求「绝不泄露其他租户文档，且某 1% 权限子角色不能搜出空结果」，如何设计？ | 把权限判断写在 Prompt 中，或用普通 Top-20 后过滤 | 提出索引层 `tenant_id + acl_roles` 预过滤，避免 Prompt 级防线 | 说明 HNSW 朴素预过滤的图断裂问题，给出 `pgvector` iterative scan / `Qdrant` ACORN 或大租户独立分区，并补充 **Semantic Cache** 租户隔离与引用 ID 核验 |
| Q4 | 改完一版 RAG Prompt 后，100 条离线评测集总通过率从 86% 升到 88%，可以直接全量上线吗？ | 答「涨了 2 个点可以直接上线」 | 指出需看分桶回归（如拒答/安全/历史坏例）与成本延迟变化 | 区分 `dev` 与 `holdout` 防过拟合、检查新增退化 Case ID、说明采样方差控制（固定 `temperature=0` 或多次运行 `pass^k`）与灰度放量策略 |
| Q5 | SSE 流式问答接口在用户弱网环境中频繁出现「吐到一半断掉」「重复点击扣两次费」，服务端如何改造？ | 只答「让前端自动重试」 | 提出类型化 `error/done` 事件、`partial: true` 标记与 `Idempotency-Key` | 完整阐述三级超时、Full Jitter + `Retry-After`、幂等键 `request_hash` 冲突返回 `409`，以及后台 Worker + Redis Stream + `Last-Event-ID` 断点续传权衡 |

::: details 自测参考要点展开（建议先口述作答再查看）
- **Q1 核对点**：先确认 TPOT 是否稳定以隔离 Prefill；排查输入 Token P95、**Prefix Cache** 命中率（去掉顶部动态时间戳/Request ID）；把非必要全文替换为 Hybrid Retrieval Top-K，并将核心约束放首尾对抗 RoPE 中间衰减。
- **Q2 核对点**：引用 `JSONSchemaBench` 的核心区分——FSM/CFG 掩码只保证合法语法，不提供缺失事实；必填 `string` 日期在原文缺省时会被掩码逼迫编造。补救方案是 `["string", "null"]`、`evidence_quote` 前置、应用层日期范围 `@assert` 与低置信度 `@check`。
- **Q3 核对点**：Prompt 级权限在提示词注入下等同虚设；后过滤在 1% 可见比例下大概率把 Top-20 滤成空集（对应 Lab 03 实测 `0/2`）。需使用索引层预过滤 + 迭代扫描/ACORN，并在高隔离大租户采用独立分区或独立 Collection，同时隔离精确/语义缓存键。
- **Q4 核对点**：总分 `+2%` 可能隐藏高危分桶（如 `abstention` 或 `adversarial`）`-10%` 以上的退化（均值掩盖效应）。必须核查分桶门禁、新增失败 Case ID、成本与 P95 延迟增量，在 `holdout` 集上复核并通过灰度发布观测线上真实指标。
- **Q5 核对点**：SSE 返回 `200 OK` 后无法再改状态码，客户端默认未收到 `event: done (partial: false)` 即为异常截断。写入/扣费路径强制 `(tenant_id, Idempotency-Key)` + `request_hash` 校验；短交互断连立即 cancel 止损，高价长任务改用后台 Worker 写 Redis Stream 并支持 `Last-Event-ID` 续传。
:::

## 通往 L3 进阶：能力边界如何跃迁

完成 **L2 基础** 后，你已经掌握了「单次请求、确定性管线」下的核心工程基本功。**L3 进阶**将把系统从静态单跳问答推进到动态多步推理与工具执行：

- **从基础 Hybrid RAG 到进阶 RAG**：当单跳检索遇到复杂多跳问题、隐式指代与海量候选排序时，需要 Query 改写、Cross-Encoder Rerank、Contextual Retrieval 与 RAGAS 语义评估 -> [L3-01 进阶 RAG 与 RAGAS 评估](/learn/l3-advanced/01-advanced-rag)
- **从固定流水线到动态执行**：如何用复合误差 $p^n$ 决定何时用确定性 **Workflow**、何时放权给 **Agent** -> [L3-02 Workflow vs Agent 与 p^n](/learn/l3-advanced/02-workflows-vs-agents)
- **从单轮上下文到跨轮记忆**：对抗多步循环中的 **Context Rot** 与构建可撤销 **Memory** -> [L3-03 上下文工程与记忆系统](/learn/l3-advanced/03-context-and-memory)
- **从手写函数到标准协议**：用 **MCP** 与 **A2A** 打通外部工具与跨 Agent 协作 -> [L3-04 工具工程、MCP 与 A2A](/learn/l3-advanced/04-tools-mcp-a2a)
- **面试专项题库复查**：[RAG、记忆与评测高频 Q&A](/interview/rag-memory-eval-qna)

---

**下一阶段入口**：[L3-01 进阶 RAG 与 RAGAS 评估](/learn/l3-advanced/01-advanced-rag)
