---
title: 精通篇收官：企业级系统设计、9 大行业 Copilot 与 L4 验收
stage: L4 精通
difficulty: 精通
readingTime: 40 分钟
prerequisites:
  - text: L4-01 Harness 与 Agent 持续进化
    link: /learn/l4-mastery/01-harness-and-evolution
  - text: L4-02 生产评测与 Judge 校准
    link: /learn/l4-mastery/02-production-evals-judge
  - text: L4-03 OWASP 2026 安全与治理
    link: /learn/l4-mastery/03-security-owasp-governance
  - text: L4-06 高可用网关、观测与 FinOps
    link: /learn/l4-mastery/06-reliability-observability-finops
lab:
  text: Lab 05 模型网关与 Judge 校准
  link: /labs/lab05-production-gateway-eval
outcomes:
  - 能够套用通用 7 步 Staff 级 LLM 系统设计框架完成企业级 ADR 评审与 45 分钟白板面试
  - 能够使用业务 ROI 矩阵与回本算例筛选高价值场景，主动规避高追责零容错陷阱
  - 能够结合 9 大垂直行业 Copilot 生产手册快速定位各领域权威真源、HITL 边界与核心度量指标
  - 能够独立运行 Lab 05 全部实验与单元测试，完成 L4 精通关卡 9 项实战验收
---

# 07 精通篇收官：企业级系统设计、9 大行业 Copilot 与 L4 验收

> 走到 **L4 精通** 收官页，你已把从 **Token**、**RAG**、**Workflow / Agent**、**Context Engineering**、**MCP / A2A** 到 **Harness**、**Judge 校准**、**OWASP 2026 安全治理**、**后训练微调**、**KV Cache 显存账本**与 **FinOps 网关**的完整工程拼图串联成网。本章将其收束为一套可复用、可答辩、可直接写入生产 **ADR（Architecture Decision Record）** 的企业级系统设计总框架，并给出全站 9 大行业 Copilot 生产手册索引与最终 L4 通关门禁。

## 1. Staff 级 LLM 系统设计与 ADR 通用 7 步法

无论是面向公司架构委员会评审立项，还是面对 45 分钟 Staff 级系统设计白板面试，任何"设计一个企业级 XX Copilot / Agent 系统"的命题都可以沿以下 7 步严密展开，做到**结论先行、边界清晰、有账可算**：

### 1.0 开局前 3 分钟必问的 8 个澄清问题（Clarifying Questions）

区分中级与 Staff 级候选人的第一个分水岭，是在画任何框图之前先用 3 分钟问清约束边界，绝不靠臆测开工：

| 澄清维度 | 高杠杆提问话术 | 决定下游哪项架构选型 |
| --- | --- | --- |
| **1. 风险与副作用** | 系统是只读建议、草稿复核，还是直接写生产库/动资金？ | 决定是否强制 Prepare/Commit、SAGA 补偿与 HITL |
| **2. 权威真源与新鲜度** | 业务真相在实时 API 还是静态文档？允许几分钟/几天延迟？ | 决定实时工具查询 vs RAG 增量索引 vs 缓存 TTL |
| **3. 权限与数据密级** | 是否多租户、行级 ACL？敏感数据能否出境或调用商业 API？ | 决定检索前 ACL 过滤、ZDR 协议或私有化部署 |
| **4. 流量与长度分布** | 峰值 QPS、平均输入/输出长度与每日调用量是多少？ | 决定 GPU 容量、Prefix Cache 价值与是否值得蒸馏 |
| **5. 延迟体验 SLO** | 交互式流式（TTFT < 1.5 s）还是异步后台任务（分钟级）？ | 决定是否拆在线/离线池或切 50% 折扣 Batch API |
| **6. 容错与人工兜底** | 模型不确定或失败时，能不能直接拒答或无缝转给人工？ | 决定拒答阈值（Abstention）与 `pass^k` 发布门槛 |
| **7. 现有基线与样本** | 团队是否已有历史工单/金标数据，还是完全冷启动？ | 决定首期验证路线与评测集构建周期 |
| **8. 单位经济红线** | 人工完成一次该任务成本是多少？AI 单次处理上限是多少？ | 决定分层模型路由预算与立项 ROI 是否成立 |

```text
Step 1 业务与风险定级  -->  Step 2 最小必要架构   -->  Step 3 数据与权限平面
                                                              |
Step 7 发布/治理/进化  <--  Step 6 推理/延迟/成本 <--  Step 4 契约与执行边界
                                    ^                         |
                                    +--- Step 5 评测与失败分类学
```

| 步骤 | 45 分钟面试配时 | 核心决策问题 | 必须落定的具体工程产出 | 常见初级失误 |
| --- | ---: | --- | --- | --- |
| **1. 业务与风险定级** | 5 min | 解决谁的痛点？出错的法律/资金/声誉后果是什么？ | 风险定级（只读建议 / 草稿复核 / 有限写 / 不可逆写）、人工兜底路径、业务北极星指标 | 不问业务与责任边界，上来就画向量库与多 Agent |
| **2. 最小必要架构** | 6 min | 单次调用、确定性 **Workflow** 还是自治 **Agent**？ | 架构选型与拒绝理由（用复合成功率 $p^n$ 与步数上限论证为何不过度 Agent 化） | 把 3 步固定流程强行做成 5 个互相聊天的多 Agent |
| **3. 数据与权限平面** | 7 min | 权威真源（System of Record）在哪里？如何做租户与行级 ACL？ | 数据密级表、增量索引管线、检索前 ACL 硬过滤、**Memory** 与主数据隔离 | 把动态主数据直接灌入非结构化记忆或全局向量池 |
| **4. 契约与执行边界** | 8 min | 模型看什么、能调什么、必须吐什么？如何防注入与越权？ | 六槽位 **Prompt Contract**、严格 **Output Contract**、**Tool Gateway**（双主体鉴权/白名单/幂等/HITL）、打破 **Lethal Trifecta** | 靠口头 Prompt 禁止越权；允许模型直连生产库 |
| **5. 评测与失败分类学** | 7 min | 如何量化好坏并阻断回归？ | Failure Taxonomy、分层 **Golden Dataset**、终态/轨迹验证器 + 经 Rogan-Gladen 校准的 **LLM-as-a-Judge**、`pass^k` 门槛 | 仅靠人工抽查 5 条 Demo 效果拍板上线 |
| **6. 推理、延迟与 FinOps** | 6 min | SLO、峰值并发与单件经济账算得平吗？ | 分层模型路由、TTFT/TPOT/Goodput 估算、三层缓存、原子预扣限流、**Cost per Resolved Unit** 核算 | 忽略长上下文费用与前缀缓存；无硬预算帽 |
| **7. 发布、治理与进化** | 6 min | 怎么安全上线、出事怎么秒切、上线后怎么变强？ | Shadow（写工具 Mock）-> Canary -> 自动回滚、OTel GenAI（Fail-Closed PII 脱敏）、离线 **Continuous Evolution** 与不可自修改信任根 | 全量一把推；允许线上 Agent 运行时自改全局规则 |

### 1.1 可复用生产 ADR 骨架模板

在真实企业评审中，建议每个新 AI 系统上线前强制提交一页结构化 ADR，避免架构债在生产爆发：

```yaml
adr_id: "ADR-2026-014"
system_name: "B2B 客户支持与售后退款 Copilot"
risk_tier: "L3_CONTROLLED_WRITE"          # 含资金写入，必须分级 HITL + SAGA
architecture_choice:
  pattern: "Deterministic Workflow + Bounded Tool Sub-Loop (max_steps=6)"
  rejected_alternative: "Unbounded Multi-Agent (复合误差 p^n 过高且难审计)"
data_and_acl:
  system_of_record: ["CRM API", "Order/Billing DB (Read-Only)", "Versioned Policy KB"]
  acl_enforcement: "pre_retrieval_tenant_filter + dual_principal_tool_gateway"
security_boundaries:
  lethal_trifecta_mitigation: "外部工单附件进 Quarantined Sub-Agent + 写操作强制 Prepare/Commit"
  pii_telemetry_mode: "fail_closed_mask_before_otel_export"
evaluation_gate:
  golden_dataset_size: 450
  holdout_size: 150
  judge_min_kappa: 0.75
  calibrated_theta_lower_bound: 0.88
  refund_flow_pass_pow_3: 0.90
slo_and_finops:
  ttft_p95_ms: 1200
  target_unit_cost_usd: 0.055             # 每张一次解决工单 AI 成本上限
  hard_run_budget_usd: 0.25
rollout_and_kill_switch:
  stages: ["shadow_48h_write_mocked", "canary_5pct", "canary_25pct", "ga_100pct"]
  kill_switch_levels: ["run", "tool:billing.commit_refund", "tenant", "global"]
```

### 1.2 45 分钟面试白板四区布局法

在现场或远程白板（Excalidraw / Miro）系统设计中，凌乱涂画会让面试官失去主线。建议开场先将画布划分为四个固定象限，按顺时针推进：

```text
+-----------------------------------+-----------------------------------+
| Q1: 约束、风险与算账 (前 5 分钟)    | Q2: 数据、网关与执行主架构 (15 分钟)|
| - 风险等级 & HITL 触发点           | - User -> Gateway -> Workflow     |
| - 权威真源 & ACL / 数据密级        | - RAG (ACL 预过滤) / Prefix Cache |
| - QPS / TTFT / 单件预算上限        | - Tool Gateway (鉴权/幂等/沙箱)   |
+-----------------------------------+-----------------------------------+
| Q4: 发布、观测与持续进化 (10 分钟)  | Q3: 评测门禁与安全纵深 (10 分钟)   |
| - Shadow(写Mock)->Canary->回滚     | - Golden/Holdout + 四层验证器     |
| - OTel(Fail-Closed脱敏) & FinOps   | - Judge 校准 (TPR/TNR/RG/kappa)   |
| - 双循环进化 & 不可自修改信任根     | - 打破 Lethal Trifecta 污点锁     |
+-----------------------------------+-----------------------------------+
```

> 最后留出 5 分钟主动发起**自省压测（Self-Critique）**：指着画布主动说出"如果明天流量涨 10 倍，第一个瓶颈会出现在哪里、怎么扩；如果主供应商挂了或遭遇间接注入，哪一层会拦住它"。主动暴露并封堵弱点，是区分高级工程师与 Staff 架构师的强信号。

## 2. 端到端实战示范：用 7 步法拆解一个企业 Copilot

以**月处理 10 万张工单的跨境电商售后 Copilot** 为例，演示如何将前六章的知识压缩为一份高信噪比答辩方案：

1. **业务与风险定级**：核心痛点是坐席平均每单耗时 9 分钟查订单、核对跨境退货政策与算退税；目标把一次解决率（FCR）做到 75%+，单均总成本从 `3.50 USD` 降到 `< 1.00 USD`。风险分层：查单/政策答疑为只读；`<= 50 USD` 符合政策标准退款为受控自动写；`> 50 USD`、跨期争议或 VIP 客诉为**强制 HITL 审批**。
2. **最小必要架构**：拒绝开放式多 Agent。采用**确定性状态机 Workflow**（意图路由 -> 身份与订单查证 -> 政策工具校验 -> 方案生成 / 退款 Prepare-Commit -> 终态核验），仅在"查证与政策匹配"环节嵌套有界工具循环（`max_steps = 5`），确保即使单步准确率 97%，5 步复合成功率仍稳定在 $0.97^5 = 85.9$% 以上并配验证器兜底。
3. **数据与权限平面**：政策知识库走 **Hybrid Retrieval**（BM25 + Dense + RRF），每个 **Chunk** 绑定 `(region, effective_date, policy_version)`；订单与支付流水严禁进向量库，只通过只读工具按当前登录用户 `user_id` 实时查询，杜绝幻觉与越权。
4. **契约与执行边界**：买家提交的申诉文本与上传凭证属于 `UNTRUSTED_EXTERNAL`，与内部订单数据共同出现时构成 **Lethal Trifecta** 风险。因此：(a) 凭证图片/文本先经零权限隔离节点抽取结构化字段；(b) 退款窗口与金额算术全部由确定性代码工具 `policy.calc_refund` 计算，严禁模型心算；(c) 退款必须走 `prepare_refund`（生成确定性 Diff）+ 确定性 `Idempotency-Key` + `commit_refund`，前端 CSP 封禁外部 Markdown 图片渲染。
5. **评测与失败分类学**：建立 600 条分层 **Golden Dataset**（含 60 条历史客诉负样本、60 条工单注入红队样本与 60 条超期拒赔样本）。终态断言用 `AppWorld` 风格双侧检查（目标单退款准确 + 同用户其余订单哈希未变）；话术合规项用跨家族二元 **LLM-as-a-Judge**（人机 $\kappa = 0.79$）配 **Rogan-Gladen** 校正；自动退款路径要求 `pass^3 >= 0.90`。
6. **推理、延迟与 FinOps**：意图分类与注入初筛走 Fast Tier；主流程走 Frontier Tier 并保持静态系统指令与工具 Schema 置顶（**Prefix Cache** 命中率 > 80%）；只读静态政策问答经硬分区与日期守卫后可命中 Exact/Semantic Cache；流式网关做 Redis Lua 原子预扣。折算 AI 单均成本 `0.042 USD`，综合人工升级后单均总成本降至 `0.64 USD`，月净省 > 25 万 USD。
7. **发布、治理与进化**：48 小时 Shadow（`billing.*` 写工具强制路由至 Mock 桩）验证零异常后灰度放量，任何退款错误率 > 0.2% 或 TTFT P95 > 2.0 s 自动回切；所有轨迹经 Fail-Closed PII 脱敏打入 OTel 与 `Evidence Store`（保留全部转人工与失败负样本），每周离线聚类按"知识 -> 按需 Skill -> Harness 代码 -> 权重"阶梯迭代，策略引擎与 Holdout 集作为不可自修改信任根物理隔离。

## 3. 业务 ROI 与场景筛选矩阵

并非所有流程都值得在一期接入大模型。立项筛选可围绕**频次价值**、**草稿容错度**与**结果可验证性**把候选场景分为四象限：

| 场景象限 | 核心特征 | 推荐交付形态 | 典型案例 | 避坑提示 |
| --- | --- | --- | --- | --- |
| **第一梯队：黄金落地区** | 高频重复 + 容忍草稿态 + 有快速客观验证器 | Copilot 草稿 / 确定性 Workflow + 自动验证器 | 研发代码评审与单测、客服工单草拟、ChatBI 语义层取数、ITSM 告警初诊 | 2–4 周见效，迅速积累真实 **Golden Dataset** 与正负样本 |
| **第二梯队：受控增效区** | 中高频 + 专业口径强 + 需领域专家终审 | 强溯源 RAG + 差异比对 + 强制 HITL 审批 | 法务合同红线批注、财务 FP&A 异动归因、采购尽调、风控研判 | 定位是"把专家 2 小时搜证压到 10 分钟"，**绝不承诺替代专家签字** |
| **第三梯队：自治演进区** | 长链路跨系统协作 + 副作用可逆或可补偿 | 沙箱化 **Harness** + Prepare/Commit + SAGA + 限额 | 小额标准售后退款、自动化 PR 修复、标准运维自愈剧本 | 先靠前两阶段积累高 `pass^k` 与负样本库，再渐进放开写权限 |
| **第四梯队：高追责零容错陷阱** | 单次错误即引发巨额资金损失/吊销牌照/人身安全 + 缺乏自动化验证器 | **禁止全自动 Agent**；仅做辅助检索或暂缓 | 无复核自动放款、无验证改核心计费逻辑、直接对外发布未经审校的医疗/法律终裁 | 永远不要为了"AI 渗透率 KPI"把高追责确定性代码换成概率模型 |

### 3.1 立项 12 个月回本测算表（示例：中型企业合同初审 Copilot）

评审立项时，切忌只算 API 账单，必须把**一次性研发投入、持续评测标注运维、HITL 专家复核耗时与风险溢价**纳入全口径回本周期：

| 成本 / 收益项 | 测算口径 | Q1（建设+试点） | Q2（放量） | Q3（稳态） | Q4（稳态） | 年度合计 (USD) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 一次性研发与安全接入 | 2 名工程师 x 2.5 月 | -55,000 | 0 | 0 | 0 | -55,000 |
| 模型网关 / 推理与存储 | 含评测与冗余 | -2,500 | -4,200 | -4,500 | -4,500 | -15,700 |
| 持续运营（标注/复标/维护） | 0.25 人月 + 法务抽检 | -4,000 | -4,500 | -4,500 | -4,500 | -17,500 |
| **法务工时节省收益** | 审校耗时降 60%，月均 1,500 份 | +12,000 | +48,000 | +65,000 | +65,000 | **+190,000** |
| **季度净现金流** | 收益减全口径成本 | -49,500 | +39,300 | +56,000 | +56,000 | **+101,800** |

> 即使计入完整研发与持续评测治理成本，该类"第二梯队受控增效"项目在 **第 5 个月左右即可打平回本**，且全年 ROI 超过 115%；同时法务仍保留 100% 最终签字权，完全避开高追责陷阱。

### 3.2 企业级 LLM 架构五大经典权衡（Trade-off Matrix）

在架构委员会答辩中，最能体现 L4 成熟度的不是"背出最佳组件"，而是清晰陈述每一个选型背后付出的代价与切换触发线：

| 权衡维度 | 选项 A（快启/稳健） | 选项 B（极致/定制） | 切换触发阈值（何时从 A 迁向 B） |
| --- | --- | --- | --- |
| **商业 API vs 自建 GPU** | 商业前沿 API（零运维、上限高） | 私有部署开源 32B/70B + Multi-LoRA | 月度 API 支出稳态超过 2–3 万 USD、或受 L3/L4 密级合规硬约束 |
| **确定性 Workflow vs 自治 Agent** | 显式代码编排 + 局部有界工具步 | 开放规划循环 + 多 Agent 协同 | 任务路径无法提前枚举且已建好沙箱、终态验证器与回滚补偿 |
| **ZDR 零留存 vs 持续进化飞轮** | 严格不落盘任何原始业务载荷 | 完整采集线上轨迹驱动离线迭代 | 采用**网关前 Fail-Closed 脱敏 + 结构化错误标签 + 授权内网证据库**折中 |
| **同步强阻断 vs 异步审计观测** | 全链路同步护栏与 Judge 拦截 | 关键写同步门禁 + 软质量异步抽检 | 同步 Judge 会把 TTFT 翻倍；只对安全/权限同步 Fail-Closed，质量放异步 |
| **单模型通吃 vs 多层路由 + 蒸馏** | 单一前沿模型降低路由维护复杂度 | Fast / Frontier / Reasoning 分层 + 蒸馏小模型 | 流量结构清晰分化（> 60% 属于简单分类/抽取）且已有回归评测基线 |

## 4. 9 大垂直行业 Enterprise Copilot 生产手册总索引

通用框架落进垂直行业时，真正决定成败的是**权威数据源、合规与权限红线、强制 HITL 触发点与业务北极星指标**。下表索引全站 **Reference Vault** 全部 9 篇行业生产手册：

| 垂直行业 Copilot | 权威真源（System of Record） | 独特风险边界 | 强制 HITL 触发条件 | 核心业务与质量指标 | 生产手册入口 |
| --- | --- | --- | --- | --- | --- |
| **Text2SQL / ChatBI** | 语义层（Metric Store）、表血缘元数据、只读分析数仓 | 同名指标口径幻觉、全表慢查询打爆主库、行级数据越权 | 扫描行数/费用超阈值查询、新增或修改指标口径 | 执行通过率（EX）、口径一致率、零越权、P95 延迟 | [Text2SQL / ChatBI 手册](/interview/text2sql-chatbi-production-playbook) |
| **客户支持（Customer Support）** | 工单系统、订单/物流 API、版本化政策知识库 | 恶意工单间接注入、超额赔付承诺、泄露他人订单隐私 | 超限额退款/补偿、VIP 升级投诉、账号解封与改密 | 一次解决率（FCR）、转人工率、单均成本、政策合规率 | [客服 Copilot 手册](/interview/customer-support-copilot-production-playbook) |
| **人力资源（HR）** | HRIS 主数据、薪酬/考勤制度、国家与属地劳动法库 | 极高 PII 与薪酬机密敏感度、属地政策张冠李戴、劳资法律风险 | 涉辞退/裁员/工伤/申诉建议、薪酬个税异议、非标特批 | 政策引用准确率、零跨人泄露、敏感诉求正确升级率 | [HR Copilot 手册](/interview/hr-copilot-production-playbook) |
| **销售与 CRM（Sales / CRM）** | CRM 商机/联系人库、定价折扣矩阵、历史邮件 | 擅自承诺非标折扣/交付期、外部邮件触发 **Lethal Trifecta** | 对外发送客户邮件/报价单、修改合同金额或特批折扣 | 商机推进效率、CRM 字段回填准确率、报价红线零违规 | [销售 CRM Copilot 手册](/interview/sales-crm-copilot-production-playbook) |
| **风控与反欺诈调查** | 交易流水、设备/图谱关系库、黑灰产规则与历史案件库 | 漏报团伙欺诈资金损失、误杀正常大客户、研判不可举证 | 冻结账户/资金止付、拉黑商户、向监管提交 SAR 报告 | 查全率/误杀率（Recall/FPR）、单案耗时、证据链复核率 | [风控反欺诈调查手册](/interview/fraud-risk-investigation-copilot-playbook) |
| **采购与供应商尽调** | ERP 采购库、工商/司法/制裁名单 API、标书库 | 供应商虚假材料间接注入投毒、漏报关联方或制裁命中 | 供应商准入定级、大额寻源授标、高风险制裁项放行 | 风险项检出召回率、尽调周期压缩比、原文逐字对齐率 | [采购尽调 Copilot 手册](/interview/procurement-vendor-due-diligence-copilot-playbook) |
| **法务合同审核** | 企业标准模板、法务红线 Playbook、历史批注与判例库 | 漏检责任上限/知识产权/管辖权致命条款、编造法条幻觉 | 一切最终签署意见、超出红线 Playbook 的让步条款谈判 | 高危条款漏检率（FN 趋近 0）、条款原文 Grounding 率 | [法务合同审核手册](/interview/legal-contract-review-copilot-playbook) |
| **财务分析（FP&A）** | ERP 总账/明细账、预算口径表、管理会计合并报表 | 算术幻觉（**严禁模型心算财报数字**）、会计期间/币种混用 | 对外披露口径确认、预算重分配审批、跨期调整分录 | 确定性计算 100% 校验通过、方差归因可溯源率、出表耗时 | [FP&A 财务分析手册](/interview/fpa-financial-planning-analysis-copilot-playbook) |
| **ITSM / SRE 故障响应** | Metrics/Logs/Traces、CMDB 拓扑、变更记录与 Runbook | 误判根因执行错误重启/切流、级联故障放大 | 一切生产写操作（重启集群、回滚、切流、扩容改配置） | MTTR 降幅、根因 Top-3 命中率、变更前 Dry-Run 零事故 | [ITSM / SRE 响应手册](/interview/itsm-sre-incident-response-copilot-playbook) |

### 跨行业高频共性反模式警示

梳理这 9 个行业后，可以提炼出 4 条跨领域绝对不要踩的共性红线：
1. **禁止模型做确定性财务/日期/聚合算术**：FP&A、Text2SQL、电商退款中所有加减乘除与时区换算必须由 SQL、Python 沙箱或业务计算服务输出，模型只负责生成调用参数与解读结果。
2. **禁止弱化法务/风控/安全的假阴性（FN）权重**：在合同审核与反欺诈场景，漏报 1 条致命风险的代价远高于多提醒 3 条低危提示；评测与阈值标定必须以高召回（低 FN）为硬约束。
3. **禁止用非结构化向量库替代强一致事务库**：工单状态、员工薪酬、账户余额、CMDB 拓扑均为实时变化真源，必须走带鉴权的只读 API，绝不靠定时切片向量化。
4. **禁止把模型总结当作审批人唯一依据（防 `ASI09` 审批疲劳）**：SRE 变更、大额退款与合同让步的 HITL 卡片必须直接渲染**后端确定性生成的结构化 Diff 与原文高亮**。

## 5. 跨行业专项生产蓝图索引

除 9 大垂直业务 Copilot 外，以下 5 类高复杂度工程形态在站内配有完整生产架构蓝图：

- **深度研究（Deep Research）**：多轮检索规划、冲突证据交叉核验与长报告引用编排，见 [Deep Research 生产架构](/engineering/deep-research-production)。
- **长文档生成与结构化排版**：大纲受控展开、全局一致性校验与图表/表格数据绑定，见 [LLM 长文档生成生产架构](/engineering/llm-document-generation-production)。
- **实时语音 Agent（Voice Agent）**：端到端音频流 vs 级联 ASR+LLM+TTS、抢话打断（Barge-In）与亚秒级语音延迟控制，见 [实时语音 Agent 生产架构](/engineering/voice-agent-production)。
- **研发编码代理（Coding Agent）**：仓库级代码定位、安全沙箱执行、测试驱动自愈循环与 PR 治理，见 [Coding Agent 生产手册](/interview/coding-agent-production-playbook)。
- **Java / Spring AI 企业工程栈**：面向 Java 后端团队的网关集成、异步流式编排与微服务治理，见 [Java AI 生产架构系统设计](/interview/java-ai-production-architecture-system-design)。

## 6. Capstone Lab 05 动手实操与验证实验

**Lab 05（`labs/lab05_production_gateway_eval/`）** 用零第三方依赖的纯 Python 3.11+ 标准库实现了 L4 最核心的两大生产基础设施：

1. **生产模型网关模拟器**：涵盖复杂度与能力契约路由、三态熔断器（`Closed -> Open -> Half-Open`）与自动 Failover、多租户分区精确/语义缓存、前缀缓存命中统计、令牌桶限流以及多维 FinOps 分摊账本。
2. **LLM-as-a-Judge 校准计算器**：根据人工金标混淆矩阵自动计算 `TPR`、`TNR`、Youden 指数、**Rogan-Gladen** 校正后真实通过率 $\hat{\theta}$、**Cohen's $\kappa$** 一致性系数，以及不同单次成功率下的 `pass@k` 与 `pass^k` 对照。

在仓库根目录执行以下命令完成 5 秒离线确定性验证：

```bash
# 1. 运行 Lab 05 离线模拟，观察模型路由、熔断切换、多租户缓存、FinOps 账本与 Judge 校准报告
python -m labs.lab05_production_gateway_eval.run --mock

# 2. 运行全部自动化回归单元测试
python -m unittest discover -s labs/lab05_production_gateway_eval -p "test_*.py" -v
```

### 6.1 Lab 05 核心验证点对照

| 实验子模块 | 验证的核心机制 | 离线 `--mock` 关键观察输出 |
| --- | --- | --- |
| **网关路由器与熔断器** | 复杂度分层、能力契约校验、`CLOSED -> OPEN -> HALF-OPEN` 自动容灾 | 主端点连续报错后自动切流至备端点，冷却期后探针恢复 |
| **三层缓存隔离器** | 精确缓存、硬分区语义缓存（租户/ACL/实体锁）、前缀缓存命中率统计 | 跨租户同问句 100% 未误命中；共享前缀显著压低折算输入费 |
| **准入与 FinOps 账本** | 令牌桶限流、超额拒绝与按租户/版本分摊的单位成本汇总 | 输出各租户实耗、前缀省费与单请求平均 USD 成本 |
| **Judge 校准与可靠度计算器** | 混淆矩阵 `TPR`/`TNR`、**Rogan-Gladen** 校正、**Cohen's $\kappa$** 与 `pass@k` vs `pass^k` | 直观打印原始观测分与校正后真实通过率的偏差，以及多步可靠性衰减 |

**推荐完成的 3 项动手改参对比实验**（完成后再勾选下方 L4 验收清单）：
- **实验 A（Judge 宽容陷阱复现）**：把校准样本里的假阳性（FP）翻倍，运行校准器观察 `TNR`、Cohen's $\kappa$ 以及 Rogan-Gladen 校正值 $\hat{\theta}$ 与原始观测分 $p_{\text{obs}}$ 的巨大落差。
- **实验 B（熔断与恢复观察）**：人为调高主供应商故障注入比例触发 `CLOSED -> OPEN` 快速熔断，随后恢复健康观察冷却期结束后进入 `HALF-OPEN` 试探并切回主路由的全过程。
- **实验 C（语义缓存租户隔离与阈值敏感度）**：构造跨租户同文本查询与同租户不同订单号查询，验证硬分区键与实体守卫是否 100% 阻断误命中。详细实验手册见 [Lab 05 模型网关与 Judge 校准](/labs/lab05-production-gateway-eval)。

## 7. L4 精通关卡验收清单（Stage Gate）

逐项自检并勾选以下 9 项 Staff 级可验证交付能力，进度自动保存在本地浏览器。建议每一项都结合真实项目、书面算例或 Lab 05 代码实测验证后再勾选：

<LearningChecklist
  storage-key="l4-gate"
  title="L4 精通关卡验收清单"
  subtitle="进度自动保存在本地浏览器"
  :items="[
    { id: 'l4-harness', text: '能够画出生产级 Agent Harness 五大支柱与在线/离线持续进化双循环架构', hint: '能清晰阐明三大版本化注册表、更新载体阶梯与不可自修改信任根' },
    { id: 'l4-eval-math', text: '能够手算 pass@k、pass^k、Rogan-Gladen 校准值与 Cohen kappa 并配置发布门禁', hint: '能在 Shadow / Canary / 自动回滚流程中正确隔离有写副作用的工具' },
    { id: 'l4-security', text: '能够对照 OWASP LLM 2026 与 Agentic Top 10 诊断 Lethal Trifecta 并设计 Tool Gateway 防线', hint: '涵盖双主体交集鉴权、沙箱 Egress 隔离、隐蔽 Markdown 外泄封堵与 Fail-Closed PII 脱敏' },
    { id: 'l4-finetune', text: '能够基于评测基线论证 Prompt / RAG / LoRA / 蒸馏 / RLVR 选型，并制定防污染与防遗忘门禁', hint: '清楚 GRPO/RLVR 的训练-推理 logp 失配修正与 Multi-LoRA 热加载回滚治理' },
    { id: 'l4-kvcache', text: '能够手算 32B/70B 模型的权重与 KV Cache 显存账本，并基于 Goodput 与 Little Law 做容量估算', hint: '能诊断显存墙排队、Prefix Cache 命中率骤降与投机解码的并发边界' },
    { id: 'l4-gateway', text: '能够设计防能力跌落的模型网关、三层缓存隔离策略与流式原子预扣准入控制', hint: '严禁混淆 Exact Cache、Semantic Cache 与 Prefix Cache 的层级与风险边界' },
    { id: 'l4-otel-finops', text: '能够基于 OTel GenAI 语义约定打通跨 MCP/A2A 链路追踪，并核算单位业务解决成本', hint: '具备多维分摊账本、三级硬预算帽与异常消耗告警机制' },
    { id: 'l4-system-design', text: '能够使用 7 步法在 45 分钟内独立完成至少 2 个垂直行业 Copilot 的完整系统设计与 ADR', hint: '明确权威真源、独特风险边界、强制 HITL 触发点与业务北极星指标' },
    { id: 'l4-lab05', text: '已在本地完整跑通 Lab 05 离线模拟与全部单元测试，并完成至少 1 项改参对比实验', hint: '执行 python -m labs.lab05_production_gateway_eval.run --mock 与 unittest 全部通过' }
  ]"
/>

## 8. 毕业通关与面试冲刺路线

完成 L1 到 L4 全部学习主线与 5 套 Capstone Lab 后，你已具备独立主导企业级 LLM 应用与平台架构的完整工程体系。若正处于求职、晋升答辩或架构评审冲刺期，建议按以下四步冲刺闭环：

1. **对齐 2026 岗位能力坐标系**：先读 [2026 大模型应用工程就业市场与岗位分层](/interview/job-market-2026)，按目标方向（应用工程 / Agent 平台 / 推理基础设施 / 后训练算法）分配复习权重，避免平均用力。
2. **系统设计白板限时演练**：套用本章 7 步法刷透 [大模型应用系统设计高频真题](/interview/application-system-design)，每题严格限时 35–45 分钟，强制自己写出量化容量算账、安全边界与校准评测方案。
3. **线上排障与事故复盘素材库**：精读 [LLM 应用线上排障手册](/interview/application-troubleshooting-playbook)，将亲历或 Lab 复现过的 2–3 个性能、成本、幻觉或安全故障，整理为"现象 + 指标证据链 + 根因定位 + 最小侵入修复 + 长效门禁"的工程案例。
4. **高频考点与手撕代码双收口**：用 [高频面试题库](/interview/high-frequency) 做全链路查漏补缺，并在 [手撕代码与算法题](/interview/coding-problems) 熟练写出 Attention、RoPE、KV Cache、Nucleus Sampling、BM25/RRF 与轻量化评测校准脚本。

### 8.1 按目标方向的 4 周冲刺分配表

| 目标岗位方向 | 第 1 周（原理与基线） | 第 2 周（核心架构深挖） | 第 3 周（实验与排障复盘） | 第 4 周（模拟白板与收口） |
| --- | --- | --- | --- | --- |
| **应用 / Agent 工程师** | L1–L2 契约、结构化与 RAG | L3 上下文/MCP/框架 + L4-01/02/03 | 跑透 Lab 03/04/05 + 精读 3 篇行业 Copilot | 限时演练 4 题系统设计 + 排障手册 |
| **推理 / AI 基础设施工程师** | L2 底层原理 + L4-05 显存与 Roofline | L4-06 网关/缓存/OTel/FinOps + PD 分离 | 手算 32B/70B 容量 + Lab 05 网关压测改造 | 聚焦容量规划、尾延迟排查与多供应商容灾 |
| **后训练 / 评测算法工程师** | L4-02 校准统计 + L4-04 SFT/DPO/RLVR | GRPO/DAPO、`logp` 失配、数据去重与遗忘 | Lab 05 校准计算器 + 手撕采样/Attention/BM25 | 聚焦微调 ROI 论证、数据飞轮与 Judge 偏差 |
| **Staff / AI 架构师** | 全局复习 L4 全部 7 章 + 术语表 | 精读 9 大行业 Copilot 对比风险与 HITL | 整理 2 份完整生产 ADR 与事故复盘案例 | 45 分钟全流程 7 步法白板 + 老板 ROI 问辩 |

## 9. Staff 级跨领域综合答辩追问（5 题）

以下 5 题横跨 Harness、评测、安全、微调、推理与 FinOps，适合作为 L4 通关前的最后一次口头模拟答辩：

**Q1：法务与合规部门要求严格执行 ZDR（零数据留存）且禁止任何客户敏感原文进入日志系统，但研发团队又需要线上轨迹做 Continuous Evolution 持续进化。这个根本冲突如何破局？**
- **核心结论**：用**脱敏分级、确定性信号优先与内网合成复现**三条路径解耦"进化能力"与"保留客户原文"。
- **展开要点**：(1) 商业模型端点签 ZDR 协议且仅处理 L1/L2 脱敏数据，L3/L4 走私有集群；(2) OTel 与 `Evidence Store` 在导出前走 Fail-Closed PII 脱敏（保留结构化的失败类别、工具错误码、延迟、步数、Schema 报错字段与脱敏后的模板骨架）；(3) 针对必须排查的疑难客诉，建立经客户显式工单授权的短 TTL（如 7 天）加密调试沙箱，提取共性根因后手工/合成脱敏等价样本写入回归评测集，原样本到期自动物理销毁。

**Q2：业务副总裁看完竞品演示后，要求两周内把现有的确定性客服 Workflow 重构成"五个角色互相辩论的多 Agent 架构"，你如何专业地评估与回应？**
- **核心结论**：不直接情绪化反对，而是用**复合成功率 $p^n$、尾延迟预算、单件经济账与可审计性**四组硬数据对比，把讨论拉回业务北极星指标。
- **展开要点**：量化演示当单步准确率 92% 时，5 个无确定性验证的自治环节串联后 `0.92^5` 仅剩 65.9%（还叠加多跳延迟与 3x–5x Token 费用），且客服属于强政策合规与低延迟场景。给出建设性折中方案：主干保留确定性 Workflow 保证 SLO 与合规，仅在真正需要开放查证的"疑难工单诊断"子环节试点有界 Sub-Agent，并在 **Golden Dataset** 上用 A/B 数据证明净收益再决定是否扩大范围。

**Q3：如果要为跨国银行设计一套同时满足多地区数据驻留（Data Residency）与高可用容灾的金融研报/FP&A Copilot，你会如何设计控制面与数据面？**
- **核心结论**：**数据面按合规域物理隔离（同区计算、同区存储、同区主备模型），控制面下发版本化不可变配置与脱敏元数据**。
- **展开要点**：欧盟/中国/北美等区域各自部署独立的模型网关、私有/合规模型池与只读业务数据源，网关硬校验 `tenant.residency == endpoint.region`，禁止容灾 Failover 跨合规区出境；财务数字计算一律由确定性 Python/SQL 引擎完成，严禁模型心算；对外披露与重分配建议强制 HITL 审批并展示来源报表行号；跨区域仅同步脱敏后的能力版本包（Prompt/Skill/策略哈希）与汇总级 FinOps 指标。

**Q4：接手一个已经上线半年、但口碑下滑（"越来越慢、越来越贵、偶尔胡说还不敢改 Prompt"）的存量 AI 系统，前 30 天你怎么治理？**
- **核心结论**：按 **"先立尺子（可观测 + 评测） -> 再止血（异常/成本/安全） -> 后重构（Harness + 载体拆分）"** 三步推进，绝不在没有回归网时盲改 Prompt。
- **展开要点**：第 1 周补齐 OTel GenAI 埋点、FinOps 账本与失败轨迹采样，把线上真实投诉整理成首版 150 条 **Golden Dataset** 与校准 Judge；第 2 周针对暴露出的最大异常止血（限步数、修复前缀缓存、截断冗长工具输出、补上 **Tool Gateway** 权限与幂等）；第 3–4 周拆解臃肿的全局 System Prompt——事实迁 RAG、局部流程迁按需 Skill、硬约束下沉 Harness 代码，挂上 CI 发布门禁与 Shadow/Canary 流水线恢复可持续迭代节奏。

**Q5：公司计划采购一套外部商业 Agent 平台或第三方 MCP 生态，作为技术负责人，你在安全、可移植性与退出机制上会提哪五项硬性验收条款？**
- **核心结论**：围绕**权限边界、供应链完整性、状态主权、评测透明度与防厂商锁定**提出可写入合同的验收条款。
- **展开要点**：(1) 安全与合规：支持 ZDR 协议、BYOK 加密、双主体交集鉴权、沙箱 Egress 默认拒绝以及 Fail-Closed 审计脱敏；(2) 供应链锁定：支持 MCP 工具元数据 SHA-256 Pinning 与变更阻断；(3) 状态主权：会话历史、**Memory** 与 Checkpoint 必须支持随时以标准格式导出，严禁锁死在厂商专有 Thread ID 中；(4) 模型中立与可观测：支持标准 OpenTelemetry GenAI 导出与多供应商能力契约切换；(5) 退出预案：保留核心 **Prompt Contract**、**Golden Dataset** 与工具业务逻辑在自有仓库中，确保 2 周内可平滑迁移至替代平台。


