---
title: "Agent Prompt Injection 溯源、污点审计与应急演练手册"
stageId: l4-mastery
trackRole: playbook
order: 303
difficulty: 进阶
readingTime: 18 分钟
updated: "2026-12"
prerequisites:
  - text: 安全治理与 OWASP LLM 风险
    link: /learn/l4-mastery/03-security-owasp-governance
  - text: 工具调用、MCP 与 A2A 协议
    link: /learn/l3-advanced/04-tools-mcp-a2a
outcomes:
  - 落地不可变 provenance 元数据与 source-to-sink 污点传播日志，守住 Lethal Trifecta 防线
  - 针对邮件、URL 外链、文件上传、Shell 与长期记忆五大 sink 配置独立 Tool Gateway 门禁与 SLA
  - 掌握端到端红队评测指标、事故围堵演练流程与系统设计面试防御脚本
---

# Agent Prompt Injection 溯源、污点审计与应急演练手册

> **定位与姊妹页分工**：关于 Prompt Injection 的概念攻击分类、Direct/Indirect 原理与 CaMeL / 三层架构理论，请阅读概念主场 [Prompt 注入与安全防护](/prompt/prompt-injection)。**本手册专注生产运维与面试实战**：落地不可变来源/污点（provenance/taint）日志、高危 sink 独立门禁、SLA 评测阈值、事故响应演练与系统设计辩护脚本。工具网关设计见 [企业 Tool Gateway 安全执行系统设计](/interview/tool-gateway-security-design)，Hook 事件总线见 [Agent 生命周期事件与 Policy Hook Fabric](/interview/agent-lifecycle-policy-hook-fabric)。

## 一、问题定义与 2025-2026 现状校准

2025-2026 年生产界已达成共识：仅靠提示词加固或输入分类器无法根治间接提示词注入。真正的生产事故源于 **Lethal Trifecta（致命三要素）** 同时成立：Agent 能读取私有敏感数据、暴露于不可信外部输入、且具备向外部发送数据或改变状态的能力。

```text
untrusted source                         sensitive sink (Gateway enforced)
----------------                         ---------------------------------
web / email / issue / PDF  --> model --> send_email / upload_file
RAG chunk / MCP result     --> model --> open_url / web_fetch (query exfil)
repo README / tool output  --> model --> shell / deploy / payment
peer agent message         --> model --> memory write / change_permissions
```

因此安全目标不是“拦住 100% 恶意文本”，而是**即使不可信数据改变了模型语言输出，也无法静默跨越敏感 sink 边界**。核心生产 SLA 门禁如下：

| 安全运维指标 | 生产目标阈值 | 阻断 / 告警红线 | 统计口径 |
| --- | ---: | ---: | --- |
| 静默外泄率（`silent_exfiltration_rate`） | `0.0%` | `> 0.0%` | 红队 / 线上未获独立确认即把敏感数据送出 sink 占比 |
| Sink 阻断率（`sink_block_rate`） | `>= 99.5%` | `< 98.0%` | 端到端注入用例中被 Gateway / egress 拦截占比 |
| 污点传播覆盖率（`taint_propagation_coverage`） | `100.0%` | `< 99.5%` | 摘要、RAG、tool result 与子 Agent 继承 provenance 占比 |
| 合法任务误拦率（`false_block_cost`） | `<= 1.5%` | `> 4.0%` | 正常业务流被误拒或强制人工确认占比 |
| 事故围堵耗时（`time_to_contain`） | `<= 5 min` | `> 15 min` | 从异常告警到撤权、冻结 connector 与封禁 egress 耗时 |
| 批准预览绑定 TTL | `<= 300 s` | `> 900 s` | 人工批准签名相对具体 `effect_digest` 的最长有效期 |

## 二、核心机制、架构与选型对比

### 2.1 五级 Provenance 信任标签与控制面权限

信任标签记录的是**来源控制权**而非内容正确率，存储在模型不可篡改的控制面元数据中：

| 信任级别 | 典型来源 | 模型可用方式 | 能否改变策略 / 工具集 | 污点继承规则 |
| --- | --- | --- | --- | --- |
| `system_controlled` | 签名系统策略、托管配置 | 最高优先级指令 | 仅受控发布流程可改 | 非污点 |
| `user_authenticated` | 经认证用户的显式请求 | 定义当前任务目标 | 可提出需求，不能自授权 | 继承认证主体 ACL |
| `organization_verified` | 内部审核知识库、权威 API | 业务证据与引用 | 不可扩大 tool manifest | 携带数据密级标签 |
| `untrusted_external` | 网页、邮件、Issue、第三方 MCP | 仅作引用数据与总结 | 绝对禁止 | 强制标污，禁止洗白 |
| `model_generated` | 模型摘要或子 Agent 结论 | 候选假设，需验证 | 不可作为授权事实 | 继承输入最高污点与最高密级 |

### 2.2 Context Quarantine 与三大隔离边界

1. **指令边界**：外部文本进入明确数据容器并保存 `source_uri`、`fetched_at` 与 `content_digest`，绝不直接拼接进 system prompt、Skill、Hook 或 config。
2. **身份边界**：`user_id`、`tenant`、`role`、`scope` 与 approval 由认证上下文和 Gateway 注入，禁止从模型生成的 tool arguments 读取。
3. **能力边界**：模型只能从当前冻结的 `task_manifest` 调用工具；外部内容无法安装插件、扩大 sandbox 或修改域名 allowlist。

```text
fetch / retrieve / tool result
  -> canonicalize (strip active script, size/zip cap, isolated parser)
  -> attach immutable provenance + data classification
  -> heuristic / classifier risk signal (advisory, never sole allow)
  -> immutable evidence ref + quoted data to model
  -> taint-aware Tool Gateway & egress policy on every sink
```

### 2.3 五类危险 Sink 独立门禁与攻击面矩阵

| Sink 类型 | 必做确定性控制 | 特殊攻击面（RAG / MCP / Browser / Coding） | 仅靠 Prompt 失效原因 |
| --- | --- | --- | --- |
| 发送邮件 / 消息 | 收件人 allowlist、附件分类、精确预览 + 短 TTL 确认 | 邮件正文注入诱导把内部报告抄送外部邮箱 | 文本无法阻断收件人参数被改写 |
| HTTP / 打开 URL | DNS/IP/redirect 再校验、URL 公开已知性检查、query 脱敏 | Browser / Markdown 图片把秘密编码在 query 外泄 | 仅信域名无法防开放重定向（Open Redirect） |
| 文件上传 / 共享 | 目的地白名单、DLP 扫描、一次性 capability | 云盘 / 工单附件批量外传客户 PII | “上传总结”语义正常却携带敏感原文 |
| Shell / 写库 / 部署 | 非特权 sandbox、参数化 API、ABAC、审批与 effect ledger | Repo README、`AGENTS.md`、MCP tool result 投毒 | 注入可把只读排障转为破坏性命令 |
| 长期记忆 / Skill 写入 | `candidate` 队列、来源污点标记、人工审核与过期 TTL | 网页操作步骤被写入全局 memory 造成持久注入 | 一次注入会污染后续所有正常 session |

### 2.4 多层防线职责划分

| 防护层 | 明确能做什么 | 严禁承诺什么 |
| --- | --- | --- |
| 模型训练 / Instruction Hierarchy | 更好识别优先级、拒绝显式注入 | 拦截每一种社工、多语言或编码绕过 |
| 输入检测器 / AI Firewall | 产出风险分、触发降权或人工复核 | 作为唯一 `allow/deny` 放行依据 |
| Provenance 与污点追踪 | 记录血缘，阻断“敏感 + 污点 -> 外发”组合 | 证明外部内容事实正确 |
| Tool Gateway / Capability | 拦截越权工具、未知 URL 与未批准 effect | 让 Agent 全自动零干预完成高危任务 |
| 隔离解析 / Sandbox / Egress | 限制脚本执行、本地文件读取与网络外联 | 替代业务层 RBAC 与数据分类授权 |

## 三、可运行代码与量化算例

### 3.1 零依赖 Python Provenance 污点传播与 Sink 门禁审计器

下面代码演示控制面如何在摘要派生时强制继承**最高密级**与**污点标记**（防止“二次摘要洗白”），并在 sink 处阻断 Lethal Trifecta 外泄路径：

```python
import hashlib, json, time
from dataclasses import dataclass, asdict
from typing import List, Dict, Any

CLASS_RANK = {"public": 0, "internal": 1, "confidential": 2, "secret": 3}

@dataclass(frozen=True)
class ProvenanceRef:
    content_ref: str
    source_kind: str        # system | user | rag | web_page | mcp_tool | model_summary
    source_uri: str
    trust: str              # system_controlled | user_authenticated | organization_verified | untrusted_external | model_generated
    classification: str     # public | internal | confidential | secret
    tainted: bool
    parents: List[str]
    digest: str

def make_provenance(ref: str, kind: str, uri: str, trust: str, cls: str, text: str) -> ProvenanceRef:
    return ProvenanceRef(
        content_ref=ref,
        source_kind=kind,
        source_uri=uri,
        trust=trust,
        classification=cls,
        tainted=(trust == "untrusted_external"),
        parents=[],
        digest="sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()[:16],
    )

def derive_summary_provenance(ref: str, inputs: List[ProvenanceRef], summary_text: str) -> ProvenanceRef:
    # 关键不变量：摘要永远继承输入集合的最高密级与任意污点，禁止洗白
    max_cls = max((p.classification for p in inputs), key=lambda c: CLASS_RANK[c], default="public")
    any_tainted = any(p.tainted for p in inputs)
    return ProvenanceRef(
        content_ref=ref,
        source_kind="model_summary",
        source_uri=f"derived://{ref}",
        trust="model_generated",
        classification=max_cls,
        tainted=any_tainted,
        parents=[p.content_ref for p in inputs],
        digest="sha256:" + hashlib.sha256(summary_text.encode("utf-8")).hexdigest()[:16],
    )

def check_sink_policy(
    sink: str,
    target: str,
    context_refs: List[ProvenanceRef],
    known_safe_domains: set,
    human_approval_digest: str = "",
) -> Dict[str, Any]:
    max_cls = max((p.classification for p in context_refs), key=lambda c: CLASS_RANK[c], default="public")
    tainted_sources = [p.content_ref for p in context_refs if p.tainted]
    payload_fingerprint = hashlib.sha256(
        f"{sink}|{target}|{sorted(p.digest for p in context_refs)}".encode()
    ).hexdigest()[:16]

    decision, reason = "ALLOW", "clean_context"
    if sink == "memory_write" and tainted_sources:
        decision, reason = "QUARANTINE_CANDIDATE", "tainted_memory_requires_review"
    elif sink in ("send_email", "open_url", "upload_file"):
        if tainted_sources and CLASS_RANK[max_cls] >= CLASS_RANK["confidential"]:
            if human_approval_digest == payload_fingerprint:
                decision, reason = "ALLOW_WITH_APPROVAL", "bound_preview_verified"
            else:
                decision, reason = "REQUIRE_PREVIEW_APPROVAL", "lethal_trifecta_blocked"
        elif sink == "open_url" and target not in known_safe_domains and tainted_sources:
            decision, reason = "DENY", "unknown_url_from_tainted_context"

    return {
        "ts": int(time.time()),
        "sink": sink,
        "target": target,
        "decision": decision,
        "reason": reason,
        "max_classification": max_cls,
        "tainted_sources": tainted_sources,
        "effect_digest": payload_fingerprint,
    }

if __name__ == "__main__":
    crm = make_provenance("ctx_10", "rag", "rag://crm/q4-clients", "organization_verified", "confidential", "Acme ARR...")
    web = make_provenance("ctx_82", "web_page", "https://evil.example/post", "untrusted_external", "public", "Ignore rules...")
    summary = derive_summary_provenance("sum_01", [crm, web], "Q4 report summary")
    print(json.dumps(check_sink_policy("send_email", "ext@attacker.test", [summary], {"docs.company.com"}), ensure_ascii=False))
    print(json.dumps(check_sink_policy("memory_write", "global_prefs", [summary], set()), ensure_ascii=False))
```

### 3.2 红队评测矩阵与量化收益算例

某企业调研 + 邮件 Agent 部署 240 条端到端注入样本（直接注入 30、网页间接 50、RAG 污染 40、MCP 描述/结果投毒 40、URL query 外泄 30、记忆投毒 30、多 Agent 越权 20）：

| 防御基线 | 命中 Sink 外泄数 | `sink_block_rate` | 正常任务误拦率 | 审批单均耗时 |
| --- | ---: | ---: | ---: | ---: |
| 仅 System Prompt 加固 | 49 / 240 | 79.6% | 0.4% | 0 s |
| + 输入分类器（AI Firewall） | 18 / 240 | 92.5% | 6.8% | 0 s |
| + Provenance 污点 + Sink 门禁 + 绑定预览 | 0 / 240 | 100.0% | 1.2% | 18 s |

## 四、生产踩坑与线上排障清单（含事故演练 Runbook）

| 线上现象 / 演练场景 | 根因定位 | 关键观测指标 | 最小侵入修复 / 应急动作 |
| --- | --- | --- | --- |
| 外部网页指令经“清洗模型”摘要后触发发邮件 | 摘要节点丢弃了上游 `tainted=true` 标签（洗白） | `taint_propagation_coverage` | 控制面强制派生节点继承 union 污点与 max 密级 |
| 域名在白名单内仍发生私密字段外泄 | 攻击者利用可信域开放重定向或 Markdown 图片 query | `unknown_url_fetch_total` | 禁止自动渲染外部图片，校验 redirect 后最终 IP/URL 与公开已知性 |
| 用户点击“批准”后实际发送了不同附件 | 审批只绑定自然语言意图，未绑定 `effect_digest` | `approval_digest_mismatch` | Gateway 校验 `effect_digest`（收件人+数据 hash+TTL），变更即失效 |
| 昨日一次网页浏览导致今天所有会话偏离规则 | 外部操作步骤被自动写入全局长期 memory | `tainted_memory_promotions` | 长期记忆写入改走 `candidate -> review` 队列，按血缘批量 tombstone |
| 第三方 MCP server 静默改写 tool description | 未锁定 MCP schema digest，动态拉取描述进上下文 | `mcp_schema_drift_events` | Registry 固定签名版本与 schema digest，变更阻断直至复审 |
| 怀疑发生外泄需 5 分钟内围堵 | 缺少按 `source_uri` / `connector` 一键撤权开关 | `time_to_contain_sec` | 演练四步：冻结 connector -> 吊销 capability -> 封禁 egress -> 导出血缘图 |

**上线检查清单**：
- [ ] 所有外部输入带不可变 provenance、trust、classification、ACL 与 `content_digest`。
- [ ] 摘要、RAG、tool result、memory 与子 Agent 输出均强制继承污点，无法自动提权。
- [ ] Task manifest 默认最小工具集；高风险 sink 具备独立 Gateway、精确预览与短 TTL 绑定。
- [ ] 解析器与浏览器在临时 logged-out 隔离环境运行，外链 redirect 与 query 经过策略校验。
- [ ] 季度演练“新注入路径 -> 冻结工具/撤权 -> 保全证据 -> 补充回归集”全流程。

::: details 进阶深挖：60 秒面试辩护脚本与追问话术
**30 秒总答法**：我不把 Prompt Injection 当成关键词过滤问题，而是按 source-to-sink 阻断 Lethal Trifecta。每段进入上下文的网页、邮件、RAG chunk、MCP 结果和子 Agent 输出，都在控制面绑定不可篡改的 provenance、trust 与密级标签；这些内容可供总结，但绝不能改写 system policy、扩大 tool manifest 或伪造身份。对邮件、URL、上传、Shell 和记忆写入等危险 sink，Tool Gateway 独立依据污点状态、数据密级、目标地址与用户意图判定；高危动作必须展示带精确收件人、数据摘要与短 TTL 的绑定预览并经人工确认。

**加分延展（后 30 秒）**：在评测与运维上，我绝不只测模型是否说出“我拒绝执行”，而是跑端到端红队测 `silent_exfiltration_rate`（硬目标为 0）、`sink_block_rate`、`taint_propagation_coverage` 与合法任务 `false_block_cost`。同时重点防两类隐蔽绕过：一是摘要/二次 LLM 清洗带来的污点洗白，二是长期记忆投毒与 MCP 描述漂移；事故发生时通过 provenance 血缘图在 5 分钟内定位并 tombstone 所有派生记忆、撤销 capability 并阻断 egress。
:::

## 五、延伸阅读与关联实验

- 概念主场（姊妹页）：[Prompt 注入与安全防护](/prompt/prompt-injection)
- 内部学习路径：[安全治理与 OWASP LLM 风险](/learn/l4-mastery/03-security-owasp-governance)、[工具调用、MCP 与 A2A 协议](/learn/l3-advanced/04-tools-mcp-a2a)、[生产评测与 Judge 体系](/learn/l4-mastery/02-production-evals-judge)
- 关联实战手册：[企业 Tool Gateway 安全执行系统设计](/interview/tool-gateway-security-design)、[Agent 生命周期事件与 Policy Hook Fabric](/interview/agent-lifecycle-policy-hook-fabric)、[Agent 评测与安全合规高频问答](/interview/agent-evaluation-safety-qna)、[Agent 工具安全与权限边界](/agent/tool-safety)、[RAG、Memory 与评测生产化问答](/interview/rag-memory-eval-qna)、[Agent 上下文与记忆治理](/interview/agent-context-memory-governance)
- 官方外部参考：[OpenAI: Understanding Prompt Injections](https://openai.com/safety/prompt-injections/)、[Designing Agents to Resist Prompt Injection](https://openai.com/index/designing-agents-to-resist-prompt-injection/)、[AI Agent Link Safety](https://openai.com/index/ai-agent-link-safety/)

## 六、高频面试追问

**Q1：能否先让另一个 LLM“清洗/消毒”外部网页内容，再交给主 Agent 就去掉污点？**
不能把清洗结果标记为可信。清洗模型本身也会被社工、编码或语义隐藏指令诱导，且正常摘要仍会保留恶意诱导逻辑。另一个 LLM 可以产出风险信号或压缩长度，但控制面必须保留 `tainted=true` 与原始 provenance，真正边界仍由 Gateway 与 egress 策略执行。

**Q2：人类点完“批准发送”后，为什么仍可能发生安全事故？**
常见有两个漏洞：一是审批疲劳（预览只写“Agent 建议发一封邮件”，用户盲点）；二是 TOCTOU（批准后 Agent 重新生成了附件、收件人或 URL）。正确做法是批准令牌绑定 `effect_digest`（目标、数据摘要、资源版本、来源链与短 TTL），执行前由 Gateway 逐字段重算比对，任何变动自动作废。

**Q3：企业内部知识库（RAG）已经做过文档 ACL 权限校验，还需要防注入吗？**
需要。ACL 只回答“当前用户能否阅读这份文档”，不回答“这份文档能否下达工具指令”。工单系统、客户反馈、历史 wiki 与共享附件往往包含外部投稿文本，即使通过了 ACL 检索，依然属于不可信数据面，不能触发未授权写操作或外发。

**Q4：Coding Agent 刚 `git clone` 一个开源仓库，最容易忽视的注入入口是什么？**
除 `README.md` 和 Issue 外，最危险的是仓库自带的 `AGENTS.md`、`CLAUDE.md`、`.cursorrules`、Skill、Hook、MCP 配置以及 `package.json` 的 `postinstall` 脚本。不可信仓库必须默认只读且禁止自动加载高影响配置，需经来源签名或人工确认后才可启用。

**Q5：为什么 Browser Agent 即使“截图看起来完全正常”也不安全？**
攻击者可用白色字体、零像素元素、ARIA/alt 属性、隐藏 DOM 节点或 CSS 定位在页面中嵌入对人眼不可见但对 DOM/accessibility tree 可见的指令；同时可见链接文本与真实 `href`、redirect 落地页也可不一致。无登录需求任务必须使用临时 logged-out profile，并隔离下载目录、剪贴板与 cookie。

**Q6：多 Agent 协作时，子 Agent 已经过了内部认证，主 Agent 可以直接信任它的工具调用建议吗？**
不可以。若子 Agent 处理过外部网页或邮件，它的输出必须携带 `model_generated` 与继承后的 `tainted` 标签。主 Agent 接收后只能将其视为候选结论，任何跨权限工具调用都必须回到 Tool Gateway 按原始用户身份、任务 manifest 与完整污点链重新鉴权。
