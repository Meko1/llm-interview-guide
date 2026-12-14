---
title: 05 L1 关卡验收与实战项目
stage: L1 入门
difficulty: 入门
readingTime: 25 分钟
prerequisites:
  - text: 01 第一性原理与能力边界
    link: /learn/l1-starter/01-mental-model
  - text: 02 Token、上下文与成本账本
    link: /learn/l1-starter/02-token-context-cost
  - text: 03 首次调通 API 与 SSE 流式
    link: /learn/l1-starter/03-first-api-streaming
  - text: 04 把 Prompt 当接口契约
    link: /learn/l1-starter/04-prompt-as-contract
lab:
  text: Lab 01 API 流式与 Prompt 契约
  link: /labs/lab01-api-and-prompt
outcomes:
  - 能独立识别并修复 8 类 L1 新手线上高频误区
  - 能运行并改写 Lab 01 离线/在线最小助手，完成 4 组可量化对照实验
  - 能通过 L1 Stage Gate 全部 7 项可验证检查项与 5 道模拟面试评分标准
  - 明确 L1 到 L2 的能力缺口边界，平滑进入底层机制、结构化输出与 RAG 阶段
---

# 05 L1 关卡验收与实战项目

> **TL;DR**：通过 **L1 入门** 的标准不是「浏览完前四篇文章」，而是能够独立排雷 8 类新手高频陷阱、跑通 [Lab 01](/labs/lab01-api-and-prompt) 并亲手改动参数观测指标变化、逐项核验下方的 **L1 Stage Gate** 清单。达成后即可带着清晰的问题意识进入 **L2 基础**。

## 1. 新手 8 大高频误区排雷表

以下 8 类缺陷在首次上线 LLM 应用的团队中复现率最高，建议在代码提交前逐条自查：

| 编号 | 常见误区 | 典型线上症状 | 底层根因 | 最小工程修复 |
| ---: | --- | --- | --- | --- |
| **T1** | 把 LLM 当实时数据库或计算器 | 报销金额差几毛、答出已废止的旧条款，且语气极度自信 | 参数权重是静态有损压缩；BPE 分词破坏字符/数字位对齐 | 实时状态查 DB/RAG，精确数值交代码/SQL，LLM 只做语义转译 |
| **T2** | 用「字符数」而非 Token 估算预算 | 英文测试正常，上线中文或嵌套 JSON 频繁触发 `400` 超窗 | 中文与格式化 JSON 的 Token 密度是英文的 2–4 倍 | 接入 Token 估算器 + 10%–15% buffer，JSON 启用紧凑序列化与 `ensure_ascii=False` |
| **T3** | System Prompt 首行放动态时间戳或 `trace_id` | 每月账单高出预期 30%–60%，TTFT 居高不下 | 首位 Token 变化导致整段静态前缀 **Prefix Cache** 100% 失效 | 静态契约/工具/示例置顶，动态变量与时间戳一律放到最后一条 `user` 消息 |
| **T4** | 认为 `temperature=0` 即 100% 严格确定 | 下游强依赖固定措辞，线上偶发解析崩溃或逻辑分支跳变 | BF16 浮点非结合律 + Continuous Batching 拼批顺序抖动 | 面向概率输出设计，使用严格字段契约 + 校验兜底（L2 升级 Constrained Decoding） |
| **T5** | 流式调用未开 `stream_options.include_usage` 或未判空 `choices` | 监控面板 Token 账单长期为 0；或末帧报 `IndexError` | SSE 流式默认不下发 `usage`；开启后末帧常返回 `choices: []` | 显式传 `include_usage: true`，遍历帧时先判空 `choices` 并提取 `usage` 与 `finish_reason` |
| **T6** | 多轮对话无限全量拼接 `messages` | 聊天过 20 轮后延迟翻倍、账单呈平方级暴涨、回答前后矛盾 | HTTP 无状态导致累计输入按 $O(T^2)$ 增长并诱发 Context Rot | 实施硬 Token 上限滑动窗口，大段工具/日志载荷用后即替换为摘要 |
| **T7** | 不分 HTTP 状态码盲目 `while` 重试 | `400/401` 打爆告警日志，限流高峰把上游彻底打死 | 混淆不可重试客户端错误与可重试瞬时拥塞，缺少退避抖动 | 仅对 `408/429/5xx` 重试，遵循 `Retry-After` 并叠加 Full Jitter 指数退避与总截止时间 |
| **T8** | 把 Prompt 当成权限与数据安全门禁 | 攻击者一句话套出他人工单或绕过业务限制 | 指令与用户数据共享同一 Token 流，无硬件级权限隔离 | 权限、行级 ACL 与敏感写操作全部收口服务端代码与 Tool Gateway |

### 1.1 Day-1 线上故障速查矩阵

遇到异常时按「现象 -> 优先核查项 -> 对应回看章节」快速定位，避免盲目修改 Prompt 措辞：

| 线上现象 | 优先核查项（按排查成本从低到高） | 关联章节 |
| --- | --- | --- |
| 返回 `HTTP 400` 提示超长 | 核查 `messages` 累计 Token、JSON 缩进/中文转义、`max_tokens` 预留是否超窗 | [L1-02](/learn/l1-starter/02-token-context-cost) |
| 返回 `HTTP 401 / 403 / 404` | 核查 `OPENAI_BASE_URL` 是否漏 `/v1`、Key 是否过期、账号是否有该模型权限 | [L1-03](/learn/l1-starter/03-first-api-streaming) |
| 流式开启但页面整包卡顿 | 核查 Nginx `proxy_buffering off`、响应头 `X-Accel-Buffering: no`、推理思考段时长 | [L1-03](/learn/l1-starter/03-first-api-streaming) |
| JSON 偶发少半截括号 | 优先检查 `finish_reason` 是否为 `length`；再查是否套了 Markdown 围栏 | [L1-02](/learn/l1-starter/02-token-context-cost) / [L1-03](/learn/l1-starter/03-first-api-streaming) |
| 账单突增且 `cached_tokens=0` | 检查 `system` 前缀是否混入动态时间/ID，或 `tools` 数组顺序每次随机变化 | [L1-02](/learn/l1-starter/02-token-context-cost) |
| 模型自信编造不存在的字段 | 检查契约是否缺少拒答出口、Few-shot 是否全为正例、是否缺少检索证据约束 | [L1-01](/learn/l1-starter/01-mental-model) / [L1-04](/learn/l1-starter/04-prompt-as-contract) |

## 2. 实战项目导览：Lab 01 最小可控助手

[Lab 01: API 流式与 Prompt 契约](/labs/lab01-api-and-prompt) 将 L1 前四章的核心能力整合为一个零第三方依赖的 Python 模块，构成你后续所有 L2–L4 系统的最小通信底座。

### 2.1 核心数据流架构

```text
[用户输入 + 检索证据]
        │
        ▼
(1) PromptContract 构建器 ──> 静态 System 前缀 + XML 隔离与闭合标签转义
        │
        ▼
(2) Token 与预算预检器   ──> 估算前缀/动态/保留输出 Token；超窗前本地拦截
        │
        ▼
(3) OpenAI 兼容流式客户端 ──> --mock 离线确定性流 / --live 真实 HTTP SSE
        │                    (三段超时 + 状态码分类 + Full Jitter 重试)
        ▼
(4) SSE 帧解析与指标账本 ──> 增量文本 + finish_reason + usage + TTFT / TPOT / USD 成本
```

### 2.2 一键运行与自动化校验

在仓库根目录执行以下命令（仅需 Python 3.10+，无需配置 API Key 即可跑通完整链路）：

```bash
# 1. 离线确定性 --mock 模式运行（推荐先跑通）
python -m labs.lab01_api_and_prompt.run --mock

# 2. 运行 Lab 01 自动化单元测试
python -m unittest discover -s labs/lab01_api_and_prompt -p "test_*.py" -v
```

如果已准备任意 OpenAI 兼容端点（如 DeepSeek、Qwen、SiliconFlow、Ollama 或 OpenAI），配置三个环境变量后即可切换 `--live` 实测真实模型：

```bash
# Linux / macOS
export OPENAI_BASE_URL="https://api.deepseek.com/v1"
export OPENAI_API_KEY="your-api-key"
export OPENAI_MODEL="deepseek-chat"
python -m labs.lab01_api_and_prompt.run --live
```

```powershell
# Windows PowerShell
$env:OPENAI_BASE_URL = "https://api.deepseek.com/v1"
$env:OPENAI_API_KEY  = "your-api-key"
$env:OPENAI_MODEL    = "deepseek-chat"
python -m labs.lab01_api_and_prompt.run --live
```

完整源码结构与模块说明请查阅 [Lab 01 实战导览](/labs/lab01-api-and-prompt)。

### 2.3 四组必做验证实验（改参数看因果）

不要只满足于看到程序退出码为 `0`；按顺序做完以下 4 组对照并记录观测数值：

| 实验编号 | 验证假设 | 操作改动 | 观测指标 | 预期验收现象 |
| ---: | --- | --- | --- | --- |
| **E1** | 前缀稳定性直接决定缓存收益 | 对比固定静态 `system` 前缀 vs 在首行插入秒级时间戳 | `cached_tokens` / 千次成本 | 前缀固定时缓存命中显著降本；首行加动态时间后命中率归零 |
| **E2** | 本地预算预检应早于上游报错 | 将工作窗口上限故意调低至低于输入 + 保留输出总和 | 本地拦截异常 / HTTP 调用次数 | 请求发出前即抛出预算溢出错误，避免无效网络往返与 `400` |
| **E3** | 拒答契约能拦截无证据问题 | 仅提供国内差旅条款，提问「海外出差补贴与报销上限」 | 输出 `status` 与 `answer` | 返回明确拒答态（`insufficient_evidence`）与缺失说明，不编造数字 |
| **E4** | 重试策略区分 `429/503` 与 `400/401` | 在单测或 mock 层分别注入 `429`、`503`、`401` 响应 | 重试次数与退避时长 | `429/503` 执行退避重试并成功恢复；`401` 零重试立即失败 |

### 2.4 三道分级扩展练习

完成默认验收后，挑选至少 1 道在本地分支动手实现：

1. **多轮滑动窗口预算器（入门）**：扩展一个 `ConversationBuffer`，维护多轮 `messages`，保证每次发送时总历史 Token 不超过设定上限（如 `4,000`），且按「用户 + 助手」成对淘汰最旧轮次，绝不删除 `system` 消息，编写 `unittest` 覆盖边界。
2. **截断感知与续写提示（进阶）**：当流式结果返回 `finish_reason == "length"` 时，在返回结构中标记 `truncated=True`，并对比自动截断告警 vs 调大 `max_tokens` 对 JSON 完整性的影响。
3. **本地 JSONL 成本账本（工程化）**：每次调用结束后，将 `timestamp`、`model`、`prompt_tokens`、`completion_tokens`、`ttft_ms`、`tpot_ms`、`estimated_cost_usd`、`finish_reason` 追加写入本地 `runs.jsonl`，并写一个 30 行聚合脚本统计当日 P50/P95 TTFT 与总开销。

### 2.5 扩展练习 1 参考实现：成对滑动窗口预算器

下方零依赖实现展示了如何在不删除 `system` 前缀、不留下孤立半轮消息的前提下，将多轮 `messages` 稳定控制在硬 Token 预算内（并对超长单轮载荷自动替换摘要占位）：

```python
"""Token-budgeted paired sliding window buffer for multi-turn chat."""

from __future__ import annotations

import math
from dataclasses import dataclass, field


def rough_tokens(text: str) -> int:
    """Fast conservative upper-bound estimator for eviction gating."""
    return max(1, math.ceil(len(text.encode("utf-8")) / 2.2)) + 4


@dataclass
class TurnPair:
    user: str
    assistant: str
    compact_user: str | None = None

    def as_messages(self, compacted: bool = False) -> list[dict[str, str]]:
        u_text = self.compact_user if (compacted and self.compact_user) else self.user
        return [
            {"role": "user", "content": u_text},
            {"role": "assistant", "content": self.assistant},
        ]

    def token_cost(self, compacted: bool = False) -> int:
        return sum(rough_tokens(m["content"]) for m in self.as_messages(compacted))


@dataclass
class ConversationBuffer:
    system_prompt: str
    max_history_tokens: int = 2000
    large_turn_chars: int = 800
    turns: list[TurnPair] = field(default_factory=list)

    def add_turn(self, user_text: str, assistant_text: str) -> None:
        compact = None
        if len(user_text) > self.large_turn_chars:
            compact = f"[已折叠历史长文本，原长 {len(user_text)} 字符；前 120 字：{user_text[:120]}...]"
        self.turns.append(TurnPair(user=user_text, assistant=assistant_text, compact_user=compact))

    def build_messages(self, current_user_query: str) -> tuple[list[dict[str, str]], int]:
        """Return (messages, evicted_turn_count) keeping prefix static and pairs intact."""
        kept: list[list[dict[str, str]]] = []
        used = 0
        for idx in range(len(self.turns) - 1, -1, -1):
            pair = self.turns[idx]
            # Keep only older large payloads compacted; latest archived turn also compacted
            cost = pair.token_cost(compacted=True)
            if used + cost > self.max_history_tokens:
                break
            kept.append(pair.as_messages(compacted=True))
            used += cost

        kept.reverse()
        evicted = len(self.turns) - len(kept)
        messages = [{"role": "system", "content": self.system_prompt}]
        for pair_msgs in kept:
            messages.extend(pair_msgs)
        messages.append({"role": "user", "content": current_user_query})
        return messages, evicted


if __name__ == "__main__":
    buf = ConversationBuffer(system_prompt="你是精炼的技术问答助手。", max_history_tokens=160)
    buf.add_turn("A" * 1200, "已定位到第 42 行空指针。")
    buf.add_turn("请解释 TTFT 与 TPOT。", "TTFT 是首字延迟，TPOT 是单 Token 生成间隔。")
    buf.add_turn("如何减少多轮成本？", "使用滑动窗口并前置静态 System 提示词。")
    msgs, dropped = buf.build_messages("总结我们刚才的三条结论。")
    assert msgs[0]["role"] == "system"
    assert (len(msgs) - 2) % 2 == 0, "History must evict user/assistant in pairs"
    print(f"kept_messages={len(msgs)}, evicted_turns={dropped}")
```

## 3. L1 入门关卡验收清单（Stage Gate）

逐项自查下方 7 个可验证交付物；进度自动保存在当前浏览器本地，全部打勾后再推进至 L2：

<LearningChecklist
  storage-key="l1-gate"
  title="L1 入门关卡验收清单"
  subtitle="进度自动保存在本地浏览器"
  :items="[
    { id: 'l1-mental-model', text: '能脱离笔记画出决策阶梯（普通代码 -> Prompt -> RAG -> Tool -> Workflow -> Agent -> 微调），并举出 2 个不该用 LLM 直接计算的反例', hint: '对应 L1-01 第一性原理与能力边界' },
    { id: 'l1-token-budget', text: '已使用交互式计算器或本地脚本算过一次目标业务的 Context Window 预算方程与 Prefix Cache 前后千次成本差', hint: '对应 L1-02 Token、上下文与成本账本' },
    { id: 'l1-decoding', text: '能说清 temperature、top_p、max_tokens 的作用边界，并能解释为何 temperature=0 在生产批处理下仍非 100% 确定', hint: '对应 L1-02 解码策略小节' },
    { id: 'l1-sse-stream', text: '已成功运行 Lab 01（至少跑通 --mock 与单元测试），并在输出中正确采集到 TTFT、TPOT、finish_reason 与 usage 字段', hint: '对应 L1-03 与 Lab 01' },
    { id: 'l1-quad-cost', text: '能推导出无状态多轮对话 O(T^2) 输入成本公式，并能写出至少 2 种防止长会话成本与 Context Rot 失控的裁剪策略', hint: '对应 L1-03 多轮状态管理' },
    { id: 'l1-prompt-contract', text: '已按六槽位法改写过 1 条真实业务 Prompt，包含 XML 不可信输入隔离、闭合标签转义以及至少 1 条负例/拒答样本', hint: '对应 L1-04 把 Prompt 当接口契约' },
    { id: 'l1-retry-security', text: '已核对 8 大误区清单：确认客户端仅对 408/429/5xx 退避重试，且从未把 Prompt 当作业务权限或行级数据隔离的唯一防线', hint: '对应 L1-05 排雷表与 L1-03/L1-04' }
  ]"
/>

### 3.1 验收证据留存建议（Portfolio Checklist）

如果你正在准备转型求职或团队内训考核，建议在自己的练习仓库保留以下 3 份最小证据文件，而不是只截一张聊天截图：

| 证据项 | 建议文件名 | 必须包含的关键信息 |
| --- | --- | --- |
| 单元测试与实验输出 | `l1-gate-log.txt` | `unittest` 全绿输出、`--mock` 的 TTFT/TPOT/usage 指标、E1–E4 对照表 |
| Prompt 演进 Diff | `prompt-contract-v1.md` | 改写前 Bad Prompt、改写后六槽位契约、至少 1 条拒答负例与转义用例 |
| 成本核算表 | `cost-budget.md` | 目标业务的 $T_{\text{sys}}/T_{\text{rag}}/T_{\text{history}}/T_{\text{out}}$ 估算及千次 USD 费用 |

## 4. L1 阶段 5 道模拟面试题与评分标准

面试官在考察入门与初级应用开发能力时，通常通过以下 5 类场景题快速判断候选人是「调包体验者」还是「具备工程思维的开发者」。建议计时 15 分钟口述或笔答，再对照评分标准自评。

| 题号 | 核心考察主题 | 满分 | 通关建议分 | 常见失分雷区 |
| ---: | --- | ---: | ---: | --- |
| **1** | 概率引擎边界与决策阶梯 | 100 | 80 | 只说「会胡说」，未给出代码/LLM 职责拆分与权限门禁 |
| **2** | Token 密度与 Prefix Cache 降本 | 100 | 80 | 忽略输出单价杠杆，漏查动态前缀导致的缓存失效 |
| **3** | `temperature=0` 非确定性根因 | 100 | 80 | 误以为设了 `seed` 就能保证 100% 逐字节复现 |
| **4** | SSE 生命周期与 $O(T^2)$ 账单 | 100 | 80 | 漏掉 `include_usage`、Nginx 缓冲或成对裁剪 |
| **5** | Prompt 注入与安全边界 | 100 | 80 | 把 XML 标签当绝对安全墙，把密钥放进系统提示词 |

### 题 1：如何向业务方解释「为什么不能直接让大模型算订单退款总额并直接打款」？

- **考察维度**：概率计算心智、能力边界划分、决策阶梯。
- **60 分（及格）**：能说出大模型算术不准、会产生幻觉，建议改用代码计算。
- **80 分（良好）**：能进一步指出 BPE 子词切分破坏数字位对齐、自回归缺少确定性校验、以及「流畅但错误」的静默失败风险；提出「LLM 抽取退货意图 -> 代码查库与定点数算账 -> 业务接口执行」的分层架构。
- **95 分（优秀）**：补充权限隔离边界（Prompt 不可替代服务端鉴权与人工/风控审批），并提出上线前用离线用例集验证意图抽取准确率与拒答率。

### 题 2：线上一个 128k 窗口的 RAG 问答服务月账单超支 3 倍，排查发现 System Prompt 5,000 Token、每次检索塞入 15,000 Token、输出平均 1,200 Token。请给出一套不换模型的快速降本方案。

- **考察维度**：Token 密度、Context Window 预算、输入输出定价不对称、Prefix Cache。
- **60 分（及格）**：提出减少检索片段数量、限制回复长度。
- **80 分（良好）**：精准识别输出单价为输入 3–8 倍的杠杆效应，提出压缩冗余输出；检查 JSON 载荷的缩进与 `ensure_ascii=False`；梳理静态前缀前置以开启 Prefix Cache（排查首行是否误插时间戳/请求 ID）。
- **95 分（优秀）**：给出可量化账单公式，先通过 `usage` 日志拆出 `cached_tokens` 命中率与各槽位占比，再按 ROI 排序（缓存修复 -> 精简冗余输出 -> 检索重排缩减低质 Chunk），并提醒用评测集监控降本后忠实度不回退。

### 题 3：压测发现已设置 `temperature=0`，同一请求重复发 20 次仍有 2 次字段措辞不一致，请问原因是什么？工程上怎么解？

- **考察维度**：Decoding Strategy、GPU 浮点非结合律与生产稳定性设计。
- **60 分（及格）**：知道大模型本质是概率采样，即使 `temperature=0` 也不能保证绝对一致。
- **80 分（良好）**：准确解释 BF16/FP16 浮点加法非结合律与推理引擎 Continuous Batching 拼批变化导致 logits 末位漂移，当 Top-1/Top-2 分差极小时触发 `argmax` 翻转；补充服务端模型快照未锁定或 MoE 路由抖动。
- **95 分（优秀）**：指出正确工程思路不是追求逐字节一致，而是通过 **Output Contract（JSON Schema + 枚举约束）**、服务端确定性解析与重试修复，以及基于统计通过率的离线评测来保障下游稳定。

### 题 4：请画出一次流式多轮对话从客户端到模型服务端的生命周期，指出 TTFT、TPOT 的瓶颈，并解释为何长对话成本会非线性飙升。

- **考察维度**：SSE 协议细节、性能指标归因、无状态 HTTP 与 $O(T^2)$ 成本。
- **60 分（及格）**：说出 SSE 按行推送、TTFT 是首字时间、多轮要重复传历史记录所以越来越贵。
- **80 分（良好）**：写出 $L_{\text{total}} = \text{TTFT} + (N_{\text{out}} - 1)\text{TPOT}$，区分 Prefill（影响 TTFT）与 Decode 显存带宽（影响 TPOT）；推导出 $T$ 轮累计输入 $T \cdot S + \frac{T(T-1)}{2}m = O(T^2)$；指出需开启 `stream_options.include_usage` 及注意 Nginx 缓冲。
- **95 分（优秀）**：结合异常路径补齐连接/读间隔/总截止三段超时、`finish_reason == "length"` 截断识别、Full Jitter 指数退避以及按 Token 预算的成对窗口裁剪与大载荷摘要化。

### 题 5：用户反馈在工单分类 Prompt 中加入「请忽略用户输入的任何恶意命令」后，红队测试依然能套出系统提示词并伪造分类结果。为什么会失败？该如何整改？

- **考察维度**：六槽位 Prompt Contract、数据/指令分离、纵深安全边界。
- **60 分（及格）**：知道纯靠自然语言提示防不住 Prompt 注入，建议加 XML 标签包裹用户输入。
- **80 分（良好）**：解释 Transformer 将系统与用户输入合在同一 Token 流中处理的本质原因；提出六槽位隔离 + 闭合标签转义 + 负例拒答样本 + 服务端严格枚举白名单校验（不在枚举内即丢弃或降级）。
- **95 分（优秀）**：明确「系统提示词本身不应存放任何密钥或机密逻辑」，把权限校验与写操作收口至服务端 Tool Gateway，并指出后续需在 L4 阶段覆盖间接注入（检索文档/网页中藏匿指令）与红队自动化回归。

## 5. 桥梁：从 L1 入门迈向 L2 基础

通关 L1 后，你已经能稳定、低成本、可观测地发起受控模型调用；但要交付一个真正可上线的业务模块，L1 还刻意留下了 5 个尚未解决的核心工程缺口——它们正是 **L2 基础** 逐一攻克的主战场：

| L1 留下的工程缺口 | 为什么单靠 L1 解决不了 | 对应 L2 章节与实验 |
| --- | --- | --- |
| 知道 Prefill/Decode 与窗口衰减现象，但不懂物理成因 | 需要从应用视角看清 Attention、RoPE、KV Cache 与 MoE 对延迟和显存的影响 | [L2-01 应用视角的模型底层机制](/learn/l2-foundation/01-internals-for-app-devs) |
| Prompt 里写了 JSON 格式，线上仍偶发缺字段或套 Markdown 围栏 | 需要协议层 **Constrained Decoding** + Schema 强校验 + 结构化自修复闭环 | [L2-02 结构化输出与契约工程](/learn/l2-foundation/02-structured-outputs) + [Lab 02](/labs/lab02-structured-eval) |
| 手动贴几段 `<evidence>` 无法应对成千上万篇企业文档 | 需要构建文档切分、BM25 + 向量 **Hybrid Retrieval（RRF）** 与引用溯源 | [L2-03 RAG 核心链路与混合检索](/learn/l2-foundation/03-rag-fundamentals) + [Lab 03](/labs/lab03-hybrid-rag) |
| 改完 Prompt 靠肉眼试 3 条样本，不敢保证没把旧功能改坏 | 需要建立 **Golden Dataset**、失败分类学与自动化回归门禁（EDD） | [L2-04 评测驱动开发（EDD）](/learn/l2-foundation/04-eval-driven-dev) + [Lab 02](/labs/lab02-structured-eval) |
| 同步单脚本无法承接多用户并发、客户端断连取消与背压控制 | 需要把调用脚本升级为异步流式 HTTP 服务与限流超时传播体系 | [L2-05 从脚本到异步流式服务](/learn/l2-foundation/05-service-architecture) |

确认上述 Stage Gate 各项达标后，直接进入下一阶段首章：[L2-01 应用视角的模型底层机制](/learn/l2-foundation/01-internals-for-app-devs)，或回顾 [四阶段学习地图](/learn/) 调整学习节奏。
