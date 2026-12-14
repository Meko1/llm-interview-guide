---
title: "大模型应用实战路线图与作品集阶梯"
stageId: l2-foundation
trackRole: playbook
order: 309
difficulty: 基础
readingTime: 16 分钟
updated: "2026-12"
prerequisites:
  - text: 大模型学习路线
    link: /interview/learning-path
  - text: 评测驱动开发（EDD）
    link: /learn/l2-foundation/04-eval-driven-dev
  - text: 异步流式服务架构
    link: /learn/l2-foundation/05-service-architecture
outcomes:
  - 按 L1 流式 CLI 到 L4 企业多租户网关的 4 级阶梯规划个人作品集项目
  - 掌握 Prompt 契约、Advanced RAG、受控 Agent 与模型服务化的核心交付物清单
  - 使用量化叙事框架与自动评分脚本改写简历项目条目，通过面试官深挖
---

# 大模型应用实战路线图

> **定位与姊妹页分工**：本页将知识体系（参考企业大模型应用实战脑图 `MoPaaS / 智泊 AI V6.0` 核心脉络）转化为**从 L1 到 L4 的作品集项目阶梯、简历写法与面试评分 Rubric**。学习顺序与周度排期请看 [大模型学习路线](/interview/learning-path)；具体追问题库请看 [应用实战高频追问](/interview/application-practice-qna) 与 [应用系统设计面试题](/interview/application-system-design)。

![大模型应用实战面试路线图](/diagrams/application-practice-roadmap.svg)

## 一、问题定义与 2025-2026 面试考察风向校准

面试官听腻了“我用 LangChain / Dify 搭了一个 RAG 知识库，接入了 Qwen/GPT 模型，实现了智能问答”。这类描述在 2025-2026 年的筛选中几乎直接归零，因为它只证明了“跑通教程”，没有回答**业务边界、失败模式、量化收益与上线治理**四个生产问题。

判断一个实战项目是否过关，可以用一句话自检：

> 能否把业务问题拆成模型调用、检索证据链、工具执行、状态机、评测门禁与安全治理六层，并为每一层给出**实测基线、变更收益、失败兜底与成本口径**。

| 能力维度 | Demo 级项目（易被刷） | 生产级作品集（高分过关） |
| :--- | :--- | :--- |
| Prompt 与输出 | 散落的字符串拼接，返回纯文本 | 版本化六槽位 `Prompt Contract` + `Output Contract` + Schema 校验重试 |
| RAG 检索 | 单路向量 Top-K，无权限字段 | 解析保结构 + 父子分块 + ACL 预过滤 + BM25/向量/RRF + 精排 + 引用核验 |
| Agent 执行 | 无限制 ReAct 循环，直接拼 SQL | 确定性 `Workflow` 主干 + 受控状态图 + 只读/写分离 + 幂等键 + HITL 审批 |
| 质量与成本 | “主观体验不错” | `Golden Dataset` 回归 Diff + TTFT / TPOT / Goodput 曲线 + 单次成本账本 |

## 二、核心机制、架构与选型对比

### 1. L1 -> L4 作品集项目阶梯

| 阶梯 | 代表项目形态 | 核心技术栈与机制 | 必交工程证据 | 对应目标薪资段/职级 |
| :--- | :--- | :--- | :--- | :--- |
| L1 流式 CLI | 兼容 API 终端助手 / 摘要工具 | SSE 增量解析、重试退避、Token 账本、六槽位 Prompt 契约 | README + 成本测算表 + 拒答用例（>= 20 条） | 实习 / 校招入门 |
| L2 RAG 引擎 | 带权限的企业制度问答服务 | PDF 表格解析、父子分块、ACL 预过滤、Hybrid RAG、Rerank | 离线/在线链路图 + Recall@5 / MRR / Faithfulness 报告 | 初中级应用开发 |
| L3 受控 Agent | DeepResearch / 订单处理 Copilot | 状态图（LangGraph）、MCP 工具网关、Checkpoint、HITL 审批 | 状态迁移图 + Trace 轨迹 + 工具成功率 / 幂等回放测试 | 中高级 RAG/Agent 岗 |
| L4 多租户平台 | 企业 MaaS 网关 + 微调评测流水线 | 虚拟 Key、分级路由、`Prefix Cache`、LoRA 适配、Judge 校准 | ADR 文档 + 压测 Goodput 曲线 + 灰度回滚 + FinOps 账单 | 资深 / 架构师 / 平台岗 |

### 2. RAG 三条主链路与微调决策对比

**RAG 商业化三条主链路**：

| 链路 | 关键工程动作 | 线上高频事故 | 优先修复方向 |
| :--- | :--- | :--- | :--- |
| 离线数据处理 | PDF / Word / HTML 解析、表格抽取、去噪、元数据注入 | 乱码、跨页表格断裂、标题层级丢失 | 专格式解析器 + 保留页码、标题、版本、生效时间与权限 |
| Pre-Retrieval | Summary Index、Parent-Child、Multi-Query、HyDE、Metadata Index | 短 Query 与文档术语错配、召回碎片化 | 小块匹配 + 父块生成；按日志抽样验证改写净收益 |
| Post-Retrieval | Cross-encoder Rerank、去重、证据排序、上下文压缩、引用编号 | Top-K 有答案但模型忽略、多版本冲突 | 精排截断 + 冲突标注 + 强制逐句引用溯源 |

**微调 vs RAG vs Prompt 决策矩阵**：

| 业务诉求 | 首选方案 | 不建议盲目微调的核心原因 | 核心验收指标 |
| :--- | :--- | :--- | :--- |
| 私有知识频繁更新 | RAG | 参数更新慢、不可溯源、难按权限隔离与立即删除 | Recall@K、引用准确率、越权率（0%） |
| 稳定 JSON / 字段抽取 | `Output Contract` + 重试 | Schema 约束解码 + 少样本即可解决 90% 格式问题 | Schema 首次通过率、重试成功率 |
| 领域话术与固定步骤 | SFT / LoRA | 数据与任务分布稳定时再投入，避免过拟合 | 任务准确率、通用能力回归掉点 |
| 拒答边界与简洁偏好 | DPO / RLVR | 需高质量偏好对或可验证奖励，评测成本高 | 有害拒答率、正常误拒率 |
| 高频流量降本降延迟 | 蒸馏 + 量化 + 路由 | 需先对比 API 折扣与自建 Goodput 盈亏平衡点 | 单千次成本、P95 TTFT / TPOT |

### 3. 简历与面试项目评分 Rubric（满分 100）

| 维度 | 权重 | 0-50 分（不及格） | 60-79 分（合格） | 80-100 分（强录用信号） |
| :--- | ---: | :--- | :--- | :--- |
| 问题与边界定义 | 20% | 只写技术栈，无业务背景 | 说清用户与流程痛点 | 明确非目标、SLA、合规红线与 ROI |
| 架构与技术取舍 | 25% | 堆砌流行词，无对比 | 给出合理主链路图 | 说明为何不用更简单/更复杂方案（如 Workflow vs Agent） |
| 量化评测与迭代 | 25% | 无指标或拍脑袋数字 | 有单次离线准确率 | 有 `Golden Dataset` 基线 -> 迭代 Diff -> 线上指标 |
| 容错、安全与成本 | 20% | 忽略失败与权限 | 提及超时重试与脱敏 | 覆盖 ACL 预过滤、写操作幂等、注入防护与单次成本 |
| 复盘深度 | 10% | 声称“一次上线无问题” | 能讲 1 个浅层 Bug | 能讲清 Bad Case 定位链路、根因与防复发门禁 |

### 4. Prompt Contract 七要素与 Function Calling 受控链路

生产项目中的 Prompt 不是散落话术，而是可版本化、可单测的接口契约，至少显式包含七个槽位：

1. **角色与非目标**：界定系统负责什么，以及明确**不负责**什么。
2. **输入字段契约**：标注每个变量的语义、类型与缺失默认行为。
3. **上下文来源隔离**：用清晰分隔符区分系统指令、用户输入、检索材料与工具返回值。
4. **输出契约（`Output Contract`）**：JSON Schema、枚举值、字段长度与空值语义。
5. **拒答与降级条件**：证据不足、越权、意图歧义或冲突条款时的标准响应格式。
6. **安全声明（非唯一防线）**：声明外部材料仅为数据而非指令，仍须配合后端硬拦截。
7. **正反例（Few-shot）**：不只放理想样本，必须放边界拒答与多义输入反例。

Function Calling 的本质是“模型生成结构化调用意图，服务端受控执行”：

```text
用户输入 -> [意图/路由] -> LLM 输出 tool_name + JSON args
                              |
                              v
                    [服务端 Tool Gateway]
         (Schema 校验 -> ACL 鉴权 -> 风险分级 -> 幂等键检查)
               |                               |
          只读/低风险                      高危写操作
               |                               |
               v                               v
        受控执行器/沙箱                pending_action + HITL 审批
               \                               /
                +-----> 结构化结果 + 审计 Trace -> 下一步决策
```

## 三、可运行代码 / 量化算例与答题框架

下面这段零依赖 Python 脚本用于自检你的简历项目条目（输入结构化字段），自动输出 0-100 分的项目就绪度评分与缺失证据清单，适合投递前逐条过筛。

```python
from dataclasses import dataclass

@dataclass
class ProjectCard:
    name: str
    has_business_baseline: bool
    golden_set_size: int
    has_before_after_metrics: bool
    has_acl_or_safety_gate: bool
    has_cost_and_latency: bool
    has_tradeoff_reason: bool
    has_badcase_postmortem: bool

def score_portfolio_project(card: ProjectCard) -> tuple[int, list[str]]:
    score = 0
    gaps: list[str] = []

    def check(cond: bool, pts: int, msg: str) -> None:
        nonlocal score
        if cond:
            score += pts
        else:
            gaps.append(f"[-{pts}] {msg}")

    check(card.has_business_baseline, 15, "补充业务痛点与改造前人工/旧系统基线")
    check(card.golden_set_size >= 50, 15, f"评测集仅 {card.golden_set_size} 条，建议补至 >= 50 条")
    check(card.has_before_after_metrics, 20, "缺少改造前后同口径指标 Diff（如 Recall/成功率）")
    check(card.has_acl_or_safety_gate, 15, "补充 ACL 预过滤、注入防护或高危写操作审批")
    check(card.has_cost_and_latency, 15, "补充 P95 TTFT/TPOT 与单次请求成本（USD/CNY）")
    check(card.has_tradeoff_reason, 10, "写明关键取舍（如为何不用 Agent / 微调 / Dify 直上）")
    check(card.has_badcase_postmortem, 10, "准备至少 1 个真实 Bad Case 的定位与回流记录")
    return score, gaps

if __name__ == "__main__":
    demo = ProjectCard("HR 制度问答", True, 120, True, True, False, True, False)
    pts, missing = score_portfolio_project(demo)
    print(f"Project={demo.name} | Score={pts}/100")
    for item in missing:
        print(" ", item)
```

运行输出样例：

```text
Project=HR 制度问答 | Score=75/100
  [-15] 补充 P95 TTFT/TPOT 与单次请求成本（USD/CNY）
  [-10] 准备至少 1 个真实 Bad Case 的定位与回流记录
```

### 四类高价值商业实战项目交付对照

| 项目类型 | 目标阶梯 | 核心输入与工具 | 评测集规模建议 | 最易被深挖的故障点 | 核心业务/工程指标 |
| :--- | :--- | :--- | ---: | :--- | :--- |
| **DeepResearch Agent** | L3 | 多源搜索、网页解析、引用库 | 60-100 题 | 死循环搜索、弱来源污染、Token 爆表 | 引用可核验率、单次成本、最大步数中止率 |
| **订单处理 Copilot** | L3 | 制度 RAG、只读订单 API、退款写 API | 100-150 票 | 误触发退款、Checkpoint 重放重复写入 | 工具准确率、人工采纳率、重复写入数（0） |
| **企业 HR / 法务知识库** | L2 -> L3 | PDF/Word 制度、表格、多角色 ACL | 150-300 题 | 跨页表格断裂、新旧版本冲突、跨部门越权 | Recall@5、MRR、Faithfulness、越权率（0%） |
| **微调与多租户网关平台** | L4 | LoRA 训练作业、vLLM 集群、虚拟 Key | 200+ 回归题 | 模板漂移、灾难性遗忘、长上下文 OOM | Goodput、Schema 通过率、回滚 SLA（<= 60s） |

1. **DeepResearch 投研/调研 Agent（L3）**：重点展示多轮搜索规划、来源可信度分级、跨文档引用溯源、Token 预算熔断与长报告结构化拼装。
2. **订单处理 Copilot（L3）**：重点展示确定性业务工作流、槽位抽取、只读查询工具与退款/改单等写操作分离、`prepare/commit` + 幂等键 + 人工确认闭环。
3. **企业 HR / 法务知识库平台（L2 -> L3）**：重点展示 Dify 快速 PoC 验证 -> 沉淀日志与评测集 -> 迁移至后端服务补齐多租户 ACL、版本失效、增量索引与审计。
4. **模型微调与多租户网关平台（L4）**：重点展示数据清洗与去污染、LoRA/QLoRA 训练与模板校验、vLLM 部署压测、虚拟 Key 配额、Prometheus/Grafana 观测与灰度回滚。

### 面试前 8 条实战速记铁律

- Prompt 不是话术，是带版本、Schema 与拒答边界的接口契约。
- RAG 不是向量库，是覆盖解析、权限、混合检索、精排与引用核验的证据链系统。
- Agent 不是自由聊天，是受预算、状态机与 `Tool Gateway` 约束的任务执行系统。
- `Memory` 不是原始聊天记录堆砌，是带来源、权限、TTL 与遗忘机制的持久态资产。
- 微调不是万能补丁，必须先与 Prompt、RAG、结构化输出和小模型路由做同口径基线对比。
- Dify 适合 PoC 与业务协作，核心交易链路必须补版本、权限、评测、观测与迁移路径。
- MaaS / 模型网关管的是虚拟 Key、配额计费、分级路由、容灾降级与全链路审计。
- 任何真实项目都要报清指标口径：样本量、分母定义、改前基线、改后收益与日期。

### STAR-M 简历项目改写对照

- **改写前（弱）**：“负责公司知识库问答系统开发，使用 LangChain + FAISS + Qwen 构建 RAG，提升了客服效率。”
- **改写后（强）**：“针对售后工单跨制度查询耗时高（均值 6.4 分钟），将 Dify PoC 迁至异步 RAG 服务：以父子分块 + BM25/向量 RRF + Rerank 替换单路向量，并前置 tenant/role ACL 过滤；在 180 条 `Golden Dataset` 上 Recall@5 由 0.64 升至 0.90、引用准确率 0.94、越权测试 0 泄漏；配合 `Prefix Cache` 与小模型意图路由，P95 TTFT 780 ms、单次问答成本降至 `USD 0.0042`。”

## 四、生产踩坑与面试红线排障清单

| 常见项目/简历踩坑 | 根本原因 | 线上/面试暴露信号 | 最小修正动作 |
| :--- | :--- | :--- | :--- |
| 让模型直接生成 SQL 并执行 | 混淆“意图生成”与“受控执行” | 被追问删库、全表扫描或跨租户查数时无防护 | 改为受限 DSL 或只读账号 + AST 白名单 + 行级 tenant 注入 |
| 先全局检索再靠 Prompt 保密 | 把 Prompt 当成安全边界 | 间接提示注入或总结提问即可套出无权文档 | 在向量与 BM25 两路检索前强制下推元数据 ACL 过滤 |
| 把 Dify 画布直接当核心交易链路 | 忽视版本评审、单测与强状态事务 | 画布超 30 节点后改一处崩三处、无法回滚 | 冻结接口与评测集，复杂状态与写操作迁至代码服务 |
| 盲目开启 HyDE + Multi-Query + Rerank | 未测单步净收益与延迟账本 | TTFT 飙升至 4s 以上，简单精确编号题反而掉点 | 用消融实验按问题类型路由：编号走 BM25，模糊问法再改写 |
| 简历指标无法自圆其说 | 直接抄网上百分比，未做真实实验 | 被问“样本量多少、怎么标注、分母是谁”即卡壳 | 缩减为自己亲手跑出的真实小样本指标，明确写清口径与日期 |

::: details 进阶深挖：60 秒项目深挖应答模板（五段式）
**面试官**：“挑一个你最熟悉的大模型项目讲一下。”

1. **业务问题（10s）**：“我们做的是内部订单异常处理 Copilot，服务 120 名客服坐席，原有痛点是查退换货政策加跨 3 个系统核对订单状态，平均单票耗时 5.5 分钟。”
2. **架构链路（15s）**：“主流程采用确定性 `Workflow`，拆为意图路由、带 ACL 的制度 Hybrid RAG、只读订单查询工具、异常草稿生成和人工确认提交五段；所有模型请求统一经由模型网关。”
3. **关键取舍（15s）**：“我们刻意没用自由 ReAct Agent，因为订单流转 85% 路径固定，自由循环的复合误差和延迟不可控；也没做微调，因为退换货政策按月更新，RAG 更易溯源和即时下线旧条款。”
4. **难点与量化结果（12s）**：“初期最大问题是跨页表格条款召回差、Recall@5 只有 0.62。改用版面解析 + 父子分块 + RRF 混合检索后，在 150 条标注集上 Recall@5 升至 0.89，人工采纳率达到 74%，单票均值降到 2.1 分钟。”
5. **治理与兜底（8s）**：“所有退款/改单动作只生成带幂等键的 `pending_action`，必须人工点击确认后执行；全链路 Trace 与 Bad Case 每周回流回归集。您想先深入检索优化、工具安全还是评测体系？”
:::

## 五、延伸阅读与关联实验

- **主线关卡**：[L1 关卡验收](/learn/l1-starter/05-stage-gate-and-project) | [L2 关卡验收](/learn/l2-foundation/06-stage-gate-and-project) | [L3 关卡验收](/learn/l3-advanced/07-stage-gate-and-project) | [L4 企业系统设计](/learn/l4-mastery/07-enterprise-architecture-capstones)
- **姊妹面试指南**：[应用实战高频追问](/interview/application-practice-qna) | [应用实战场景题库](/interview/application-practice-scenarios) | [应用系统设计面试题](/interview/application-system-design) | [AI 项目实战案例](/engineering/projects)
- **核心专题**：[RAG 基础与流程](/rag/rag-basics) | [Agent 基础与框架](/agent/agent-basics) | [Dify 与低代码工作流](/engineering/dify-workflow) | [推理性能压测](/inference/inference-benchmark)
- **配套实验**：[Lab 02 结构化输出与 EDD](/labs/lab02-structured-eval) | [Lab 03 手写 Hybrid RAG](/labs/lab03-hybrid-rag) | [Lab 04 Agent 与 MCP](/labs/lab04-agent-mcp-loop) | [Lab 05 网关与 Judge 校准](/labs/lab05-production-gateway-eval)

## 六、高频面试追问

**Q1：为什么结构化输出（`Output Contract`）在应用实战里比“回答写得漂亮”更关键？**  
因为下游消费方往往是代码而非人类。客服转工单、路由分流、工具入参、审批卡片都需要稳定字段与枚举值。生产中应通过 JSON Schema（如 Pydantic / Zod / Spring AI converter）结合受限解码强制约束，并对解析失败设置带错误提示的有限重试与确定性降级分支。

**Q2：Parent-Child（父子分块）检索到底解决什么矛盾？**  
解决“检索粒度小”与“生成语境全”的矛盾。小块（如 150-250 token）语义聚焦，向量与关键词匹配更准，但单独喂给 LLM 容易断章取义；大块（如 600-1200 token 或整节标题）上下文完整，却会稀释向量表示。父子检索用子块命中，按 `parent_id` 回溯父块并去重后送入生成层，在制度、合同和长技术文档上收益显著。

**Q3：HyDE 和 Multi-Query 的区别是什么，何时反而会产生负收益？**  
Multi-Query 将原问题从多个语义角度改写为若干子查询以提高覆盖；HyDE 先让模型生成一份“假想答案”再用其向量去检索，适合用户提问极短且与文档术语差异大的场景。负收益常见于两类情况：一是精确单号/错误码/法规条号查询（改写会引入漂移）；二是模型对私有内部术语产生错误假想答案，把检索拉偏，同时平白增加一次 Prefill/Decode 的 TTFT。

**Q4：面试官问“你的项目只有几百条文档、几十 QPS，算不算玩具”，怎么回应？**  
坦诚样本规模，不要造假，把讨论拉回**可迁移的生产约束与压测方法论**。说明三点：一是文档虽少但覆盖了跨页表格、版本冲突、多角色权限三类真实脏数据；二是通过合成负载脚本测出了单实例 SLA 下的 Goodput 拐点与扩容公式；三是评测门禁、Trace 审计、幂等键与回滚机制已按生产标准跑通，数据量扩大 100 倍时瓶颈与演进路径清晰（例如切分布式检索、引入缓存与异步队列）。

**Q5：CoT、Self-Consistency 或长思维链能直接全量展示给终端用户吗？**  
要区分“内部推理过程”与“外部可交付契约”。内部可以用分步推理或多路投票提高准确率，但直接暴露冗长原始思维链会带来三重风险：泄露系统约束或中间错误假设、拉长 E2E 延迟与输出成本、以及让高风险业务用户误把“流畅推理”当成“事实依据”。生产建议是向用户返回精简结论 + 可点击的原文引用编号 + 置信度/拒答说明，完整轨迹保留在审计日志中。

**Q6：个人作品集在 L2 RAG 与 L3 Agent 之间，投简历优先打磨哪一个？**  
先打透 **1 个 L2+ 的高质量 RAG 项目**（含解析、ACL、Hybrid、Rerank、EDD 回归与 Bad Case 记录），再在其上叠加 **1-2 个受控工具与状态流转**升级为 L3 Copilot。相比同时放 4 个浅层 Demo，1 个有完整 Git 提交记录、离线评测脚本、压测报告与架构权衡文档的纵深项目，面试通过率高得多。

**Q7：项目上线后如何持续迭代，避免“越改 Prompt 其他题越差”？**  
把 Prompt、分块参数、模型版本、工具 Schema 全部纳入版本化配置管理；建立三层回归集——核心 `Golden Dataset`、历史线上 Bad Case 集、安全对抗集（提示注入与越权）。任何改动在 CI 中自动对比基线 Diff，满足质量不降、安全 0 违例、成本增幅在预算内才允许灰度放量，并保留一键回滚到上一稳定快照的能力。
