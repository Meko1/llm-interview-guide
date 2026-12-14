---
title: "多模态输入接入、安全筛查与混合解析流水线"
stageId: l3-advanced
trackRole: deep-dive
order: 206
difficulty: 进阶
readingTime: 18 分钟
updated: "2026-12"
prerequisites:
  - text: RAG 基础管道与切分索引
    link: /learn/l2-foundation/03-rag-fundamentals
  - text: 服务架构、流式输出与网关设计
    link: /learn/l2-foundation/05-service-architecture
  - text: 安全治理与 OWASP 防护
    link: /learn/l4-mastery/03-security-owasp-governance
outcomes:
  - 用四层资产血缘模型（asset / version / derivative / evidence）统一 PDF、图片、音频与视频定位
  - 精确核算视觉与视频 Token 成本爆炸账本，设计“低成本基线 + 按置信度升级 VLM”的混合路由
  - 落地魔数 sniff、解压/像素炸弹防护、SSRF/视觉间接注入筛查及删除/撤权全链路传播
---

# 多模态输入接入、安全筛查与混合解析流水线

> **定位与姊妹页分工**：本页聚焦用户与系统上传的**图片、音频、视频、PDF/Office 输入资产处理控制面**（安全接入与筛查、Token 成本爆炸核算、混合 VLM vs OCR+文本路由、去重缓存与异步状态机）。富文档解析后的检索与 RAG 回答评测见 [富文档与多模态 RAG 系统设计](/interview/multimodal-rag-document-intelligence-playbook)；低延迟实时语音对话见 [实时语音 Agent 生产化](/engineering/voice-agent-production)；通用离线批处理编排见 [LLM 离线批处理与异步作业编排](/interview/llm-offline-batch-job-orchestration-playbook)。

## 一、问题定义与 2025-2026 现状校准

用户上传一份 80 页扫描合同 PDF、一张现场照片或一段 1 小时会议录像后，生产系统面对的远不止“调一次 VLM 或 OCR API”。它必须验证文件真实魔数、阻断恶意宏与解压炸弹、在首写入阶段绑定租户 ACL、防止无节制的视觉 Token 账单爆炸、产出可精确回指原件的证据坐标，并在用户取消或删除时将状态传播到所有派生产物、向量索引、缓存与供应商暂存。

2025-2026 年多模态接入管道的四个工程现状校准：

1. **全量直传 VLM 在规模化下依然过贵**：原生多模态模型大幅降低了复杂图表与跨栏表格的解析门槛，但对清晰电子 PDF 或长视频无脑按高分辨率整页/逐帧送入 VLM，单资产成本仍是混合路由的 **5 倍至 20 倍**。
2. **四层不可变资产血缘成为标配**：把上传文件当作“临时目录路径”会导致重跑丢失、引用漂移与删不干净；必须建模为 `asset -> asset_version -> derivative -> evidence`。
3. **攻击面扩展到视觉与容器层**：除传统病毒/恶意宏/解压炸弹外，**图片白底白字微缩文本、PDF 隐藏图层、EXIF 注释与 SVG 嵌入脚本**成为向 VLM/Agent 投递间接 Prompt 注入的高发载体。
4. **URL 拉取与多租户去重暗藏安全陷阱**：支持“粘贴文件 URL 导入”必须做代理级 **SSRF** 校验；跨租户按全局 `sha256` 去重会制造“探测他方是否上传过某机密文件”的侧信道泄露，生产去重必须按 `tenant_id` 隔离。

## 二、核心机制、架构与选型对比

### 2.1 四层资产血缘模型与统一 Evidence 契约

```text
asset          逻辑对象（如“客户 A 2026 年度框架合同”）
  -> asset_version   不可变原件版本（tenant_id + sha256 锚定）
       -> derivative 可重建派生产物（缩略图、OCR 文本、转写、VLM JSON，带 transform_version）
            -> evidence 可定位证据（页码+bbox / 图像区域 / 音频 [start_ms, end_ms]）
```

前端高亮、RAG 引用与人工复核共用同一种 `evidence` 契约：

```json
{
  "asset_version_id": "av_42",
  "kind": "pdf_region",
  "locator": {"page": 7, "bbox": [0.12, 0.38, 0.88, 0.61]},
  "derivative_id": "layout_91",
  "transform_version": "layout-2026-07"
}
```

### 2.2 零信任安全接入与异步状态机

**浏览器的 `Content-Type` 与文件扩展名完全不可信**。正确接入顺序为：

```text
create upload intent (绑定 tenant / ACL / retention) -> pre-signed upload
  -> quarantine bucket (隔离区) -> server-side magic sniff / bomb & AV scan
  -> accepted asset_version -> async chunked workers -> quality gate
  -> atomic manifest publish -> indexed
     \-> failed (DLQ) / cancelled / deleting / deleted (tombstone)
```

- **首写绑定 ACL**：租户、密级、数据驻留区域与保留期在写入隔离区时立即绑定，防止缩略图、日志或外部 OCR 在索引前发生未授权扩散。
- **五层安全筛查**：（1）魔数校验真实 MIME（如 PDF `%PDF-`、PNG `\x89PNG`）；（2）容器配额限制（大小、页数、像素上限如 `50 MP`、解压膨胀比 `<= 20x`、嵌套层数 `<= 3`）；（3）AV/YARA 与 PDF JS/Office 宏剥离；（4）远端 URL 导入经出口代理阻断私网 CIDR 防 SSRF；（5）对提取文本与元数据做间接注入标记（一律作不可信数据传入模型）。

### 2.3 模态分级路由与 1,000 页 PDF 混合解析对比

原则：**先走便宜且确定性的路径，仅在低置信度、复杂版面或高风险字段上按页/按片段升级**。

| 模态 | 首选低成本路径 | 升级 VLM / 重模型条件 | 常见派生产物 |
| --- | --- | --- | --- |
| 图片 | EXIF 清洗、缩放、轻量 OCR、缩略图 | OCR 低置信、含图表/手写/复杂公式 | 文本、区域 bbox、标签、缩略图 |
| PDF / Office | 原生文本层提取 + 规则版面分析 | 扫描页、无线/合并单元格表格、乱码率高 | 页面块、Markdown 表格、页码+bbox |
| 音频 | 统一转码、VAD 静音切分、轻量 ASR | 低置信、多人重叠、强噪声触发 Diarization | 转写文本、`[start_ms, end_ms]`、说话人 |
| 视频 | 音轨 ASR + 镜头变化检测 + `pHash` 关键帧去重 | 问题涉及画面事件、UI 操作或物体细节 | 关键帧、字幕、时段+区域 locator |

以 `1,000` 页混合企业 PDF（`65%` 电子纯文本、`20%` 常规扫描、`15%` 复杂图表/跨栏表格）为例，不同路由方案对比（按主流单价估算）：

| 解析路由方案 | 平均每页 Token (含视觉) | 吞吐 P95 (1k 页) | 预估成本 (USD / 1k 页) | 复杂表格准确率 |
| --- | ---: | ---: | ---: | ---: |
| 仅原生文本层提取 | 450 | 18 s | 0.12 | 48% |
| 全量 OCR + 版面分析 | 520 | 95 s | 1.80 | 78% |
| **混合路由（文本 + OCR + 15% 页升级 VLM）** | **685** | **130 s** | **2.95** | **93%** |
| 全量高分辨率渲染直传 VLM | 1,450 | 420 s | 11.40 | 95% |

### 2.4 视觉与视频 Token 成本爆炸算例

高分辨率图像在主流 VLM 中通常按固定 Tile（如 `512 x 512` 像素）切块或按 Patch（如 `28 x 28` 像素）计费。以 Tile 模型公式为例：

$$T_{\text{img} } = T_{\text{base} } + \left\lceil \frac{W}{512} \right\rceil \times \left\lceil \frac{H}{512} \right\rceil \times T_{\text{tile} }$$

取常见系数 $T_{\text{base} } = 85$、$T_{\text{tile} } = 170$：

- **A4 PDF 在 300 DPI 下渲染**：约 `2480 x 3508` 像素 -> 缩放前需 `5 x 7 = 35` 个 Tile（若未限制长边高达 `6,035` tokens/页）；工程上降采样至 **150 DPI（`1240 x 1754`）或长边 `1568 px`**，约 `6-8` Tile（`1,105-1,445` tokens/页），可读性几乎无损但 Token 降 **`75%` 以上**。
- **60 分钟 1080p 视频按 `1 fps` 朴素抽帧**：`3,600` 帧 x `1,105` tokens/帧 = **`3,978,000` 视觉 tokens**（单次输入即可超 `USD 10`）；改为 **VAD + ASR 字幕先行 + 镜头切换检测 + `pHash` 去重**（仅保留约 `180` 张低清关键帧），视觉 Token 降至 **`~140,000`**，下降 **`96.5%`**。

## 三、可运行代码 / 配置样例或量化算例

以下零依赖 Python 样例实现：**魔数类型校验 + 像素炸弹拦截**、**租户隔离幂等缓存键**、以及 **混合 PDF/图片路由与 Token 成本对比器**。

```python
import hashlib
import math
from dataclasses import dataclass

MAGIC_SIGNATURES = {
    b"%PDF-": "application/pdf",
    b"\x89PNG\r\n\x1a\n": "image/png",
    b"\xff\xd8\xff": "image/jpeg",
}


def sniff_magic_mime(header: bytes) -> str | None:
    for sig, mime in MAGIC_SIGNATURES.items():
        if header.startswith(sig):
            return mime
    return None


def check_image_safety(width: int, height: int, compressed_bytes: int, max_mp: float = 50.0, max_ratio: float = 25.0) -> tuple[bool, str]:
    pixels = width * height
    if width <= 0 or height <= 0:
        return False, "INVALID_DIMENSIONS"
    if pixels > max_mp * 1_000_000:
        return False, f"PIXEL_BOMB({pixels / 1e6:.1f}MP > {max_mp}MP)"
    raw_rgb_bytes = pixels * 3
    ratio = raw_rgb_bytes / max(1, compressed_bytes)
    if ratio > max_ratio:
        return False, f"DECOMPRESSION_BOMB(ratio={ratio:.1f}x > {max_ratio}x)"
    return True, "OK"


def estimate_tile_tokens(width: int, height: int, max_side: int = 1568, base: int = 85, per_tile: int = 170) -> int:
    scale = min(1.0, max_side / max(width, height))
    w, h = int(width * scale), int(height * scale)
    return base + math.ceil(w / 512) * math.ceil(h / 512) * per_tile


def tenant_idempotency_key(tenant_id: str, payload_bytes: bytes, transform_version: str, policy_version: str) -> str:
    content_hash = hashlib.sha256(payload_bytes).hexdigest()[:16]
    raw = f"{tenant_id}:{content_hash}:{transform_version}:{policy_version}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


@dataclass
class PageProfile:
    page_no: int
    text_chars: int
    ocr_conf: float
    has_complex_table_or_chart: bool
    high_risk_field: bool = False


def route_pdf_page(p: PageProfile) -> tuple[str, int]:
    """返回 (处理路径, 预估输入 tokens)。"""
    if p.has_complex_table_or_chart or (p.high_risk_field and p.ocr_conf < 0.92):
        return "vlm_upgrade", estimate_tile_tokens(1240, 1754)
    if p.text_chars >= 200 and p.ocr_conf >= 0.90:
        return "native_text", max(120, p.text_chars // 3)
    if p.ocr_conf < 0.75:
        return "vlm_upgrade", estimate_tile_tokens(1240, 1754)
    return "ocr_layout", 520


if __name__ == "__main__":
    print("MIME 伪造检查 (声明 pdf 实为 png):", sniff_magic_mime(b"\x89PNG\r\n\x1a\nxxxx"))
    print("正常图检查:", check_image_safety(1920, 1080, 450_000))
    print("像素炸弹检查:", check_image_safety(12000, 12000, 200_000))
    print("300DPI 未缩放 tokens:", estimate_tile_tokens(2480, 3508, max_side=4096))
    print("300DPI 限边 1568 tokens:", estimate_tile_tokens(2480, 3508, max_side=1568))

    sample_pages = (
        [PageProfile(i, 1200, 0.99, False) for i in range(1, 66)]
        + [PageProfile(i, 20, 0.86, False) for i in range(66, 86)]
        + [PageProfile(i, 300, 0.88, True, high_risk_field=True) for i in range(86, 101)]
    )
    hybrid_tokens = 0
    counts: dict[str, int] = {}
    for pg in sample_pages:
        route, toks = route_pdf_page(pg)
        hybrid_tokens += toks
        counts[route] = counts.get(route, 0) + 1
    full_vlm_tokens = len(sample_pages) * estimate_tile_tokens(1240, 1754)
    print(f"100 页路由分布: {counts}")
    print(f"混合路由总 tokens: {hybrid_tokens:,} vs 全量 VLM: {full_vlm_tokens:,} (节省 {(1 - hybrid_tokens / full_vlm_tokens) * 100:.1f}%)")
    print("租户幂等键:", tenant_idempotency_key("t_acme", b"%PDF-demo", "layout-2026-07", "pol-v3"))
```

## 四、生产踩坑与线上排障清单

| 线上现象 | 常见根因 | 关键观测指标 | 最小可行修复 |
| --- | --- | --- | --- |
| 上传一份 2 MB 压缩图/PDF 打挂解析 Worker | 未检查解压膨胀比与像素上限，遭遇解压/像素炸弹 | `worker_oom_kills`、`decompression_ratio_max` | 隔离区解码前先读文件头尺寸与膨胀比，设 `max_mp`、`max_pages` 与容器 cgroup 内存上限 |
| 单月 VLM 账单骤增 8 倍但文档数未涨 | 电子 PDF 默认按 300 DPI 转图直传 VLM，且队列重试无幂等缓存 | `vision_tokens_per_asset`、`duplicate_retry_reuse_rate` | 启用混合路由、长边限 `1568 px`、以 `(tenant, sha256, transform_ver, policy_ver)` 复用派生物 |
| 合同金额/税率识别错误且系统毫无提示 | OCR 低置信度结果静默发布，未按字段风险等级分流 | `ocr_confidence_p10`、`critical_field_error_rate` | 金额/日期/证件等高风险字段置信度 `< 0.92` 自动升级 VLM 交叉核验或转人工复核 |
| 60 分钟录音第 58 分钟超时导致整段重算 | 未做分片并行处理，重试从头提交整份音频 | `asr_retry_waste_seconds`、`dlq_chunk_count` | 按 VAD 切成 30-120 s 片段独立幂等处理，失败片段进 DLQ 局部重跑，最后原子发 manifest |
| 用户取消或删除后，RAG 仍引用已删 PDF | 仅删原件表记录，未向派生物、向量库、缓存和供应商暂存传播 | `delete_propagation_lag_p95`、`orphan_derivative_count` | 在线鉴权先按 Tombstone 实时失效，后台按删除任务清单逐项清理并保留审计回执 |
| 扫描件含白底白字诱导指令被 Agent 执行 | PDF 隐藏文本层或图片微缩字触发视觉间接 Prompt 注入 | `injection_classifier_hits`、`blocked_tool_calls` | OCR/VLM 输出一律打不可信数据标签并隔离系统指令；禁用外部内容直接修改工具参数 |
| A 租户上传文件瞬间完成且暴露“已存在”状态 | 采用跨租户全局 `sha256` 去重缓存，引发存在性侧信道泄露 | `cross_tenant_cache_hits` | 去重与派生物缓存键强制纳入 `tenant_id` 与 `policy_version`，严禁跨租户共享 |

::: details 进阶深挖：系统设计 7 步答题骨架与 60 秒收束模板

**典型题目**：“设计一个企业知识助手，支持员工上传合同 PDF、现场照片和电话录音，并在回答中精确引用来源。”

1. **澄清边界**：各模态日上传量与峰值、同步/异步体验要求、数据密级与驻留区域、保留期、外发脱敏政策及引用精度。
2. **安全上传与隔离区**：预签名直传进入隔离区对象存储；首写即绑定 `tenant_id`、ACL 与保留策略；服务端复核魔数、像素/页数/解压比、AV/宏扫描与 SSRF 校验。
3. **四层资产建模**：建立 `asset / asset_version / derivative / evidence`；原件不可变，派生物带 `transform_version` 可并存重建。
4. **混合路由与异步状态机**：按模态路由便宜基线（原生文本/OCR/VAD+ASR），低置信或复杂图表升级 VLM；按页/时间片分片并行，版本化幂等键防重算，失败进 DLQ 局部重跑，通过质量门禁后原子发布 manifest。
5. **权限继承与外发治理**：派生物、Chunk、缓存与引用卡片继承同一 ACL；调用外部模型前执行区域路由与 PII 脱敏（身份证、银行卡、手机号、人脸）。
6. **取消/撤权/删除传播**：区分取消处理、即时撤权与法定删除；维护原件、派生物、索引、缓存、评测集与供应商暂存的删除清单与 Tombstone。
7. **全生命周期 FinOps**：归因存储、扫描 CPU、页数/像素/音频秒/视频帧、OCR/ASR/VLM token 与重试成本；隔离交互上传与批量回灌队列。

**60 秒收束模板**：
> 我会把图片、音频、视频和 PDF 抽象为带四层血缘（`asset / version / derivative / evidence`）的受管资产，而不是临时上传文件。上传走预签名直传隔离区，首写即绑定租户 ACL，服务端复核魔数、限制解压/像素炸弹并防 SSRF 与恶意宏。解析采用分片异步状态机和版本化幂等键，按“原生文本/OCR/ASR 先行、复杂版面或低置信高风险字段升级 VLM”的混合路由控成本，并限制图像长边与视频关键帧密度。所有派生物与统一 `evidence`（页码+bbox/时间戳）继承源 ACL 且展示前复查权限；取消、撤权和删除则通过 Tombstone 先在线失效，再向索引、缓存与供应商暂存可审计传播。

:::

## 五、延伸阅读与关联实验

- [富文档与多模态 RAG 系统设计](/interview/multimodal-rag-document-intelligence-playbook)：深入多模态解析后的检索、重排与引用评测。
- [实时语音 Agent 生产化](/engineering/voice-agent-production)：了解全双工低延迟语音会话链路与 VAD 打断控制。
- [LLM 离线批处理与异步作业编排](/interview/llm-offline-batch-job-orchestration-playbook)：对比交互式上传与大规模历史文档回灌的批处理调度。
- [企业 Connector 增量同步与数据面](/engineering/connector-sync-data-plane)：衔接外部 SaaS 拉取到的文档资产如何进入本流水线。
- [可靠性、可观测性与 FinOps](/learn/l4-mastery/06-reliability-observability-finops)：完善单位资产全生命周期成本归因与告警。

## 六、高频面试追问

**Q1：为什么不能相信浏览器上传请求里的 `Content-Type` 和文件扩展名？**
HTTP 头中的 `Content-Type` 与文件名均由客户端自由构造，极易被伪造（例如把恶意可执行文件、SVG 脚本或 Zip 炸弹改名为 `.pdf` / `.jpg`）。服务端必须在隔离区内读取文件头魔数并做容器结构解析以确认真实类型，同时限制大小、页数、像素、音频时长、嵌套层级与解压膨胀比。

**Q2：为什么说多模态去重不能简单按全局 `sha256` 跨租户复用？**
如果租户 B 上传一份机密并购草案时，系统因为租户 A 曾上传过相同 `sha256` 文件而秒级返回已解析结果（或复用同一底层存储/派生物），攻击者就能通过耗时差异或重复探测确认“另一家公司持有完全相同的文件”，构成隐私侧信道泄露；此外两家租户的脱敏规则、保留期和删除策略往往不同。生产幂等键必须包含 `tenant_id` 与 `policy_version`。

**Q3：电子 PDF 为什么要做“混合路由”，而不是全部渲染成图片送给 VLM？**
虽然旗舰 VLM 在复杂表格与图表上准确率很高，但清晰电子纯文本页直接抽文本层只需几毫秒、`~450` tokens 且几乎零费用；转图送 VLM 会放大到 `1,100-1,500+` 视觉 tokens，延迟与成本高出 4-10 倍。按页粒度评估文本密度、OCR 置信度、图表复杂度与字段风险等级，只把 `10%-20%` 的疑难页升级给 VLM，通常能在保留 `93%+` 准确率的同时节省 `60%-75%` 成本。

**Q4：1 小时视频接入多模态系统，怎么避免视觉 Token 直接爆表？**
绝对禁止按固定高帧率（如 `1 fps` = 3,600 帧）直接喂给 VLM。标准管道是：先抽音轨做 VAD + ASR 拿到带时间戳的字幕（通常足以覆盖 70% 以上会议/课程信息）；再对画面执行镜头切换检测与 `pHash` 感知哈希去重，剔除静止 PPT 与重复帧；仅将关键帧降采样后建索引，只有当用户提问命中特定时间段且需要画面细节时，才按需对该时段补抽高清帧调 VLM。

**Q5：如何把图片区域、PDF 表格和音频时间段统一成一套引用模型？**
使用统一的 `evidence` 结构，公共字段绑定不可变 `asset_version_id`、`kind`、`derivative_id` 与 `transform_version`，仅在 `locator` 内按模态差异化表达（PDF 用 `page + normalized bbox`、图片用 `bbox`、音频用 `[start_ms, end_ms]`、视频用时段加 `bbox`）。这样权限校验、Tombstone 失效、审计追溯与前端点击跳转逻辑可以完全复用。

**Q6：用户发起“撤回授权”或“删除文件”时，正在跑的 OCR/VLM 任务怎么处理？**
第一步先写状态标记/Tombstone，**立即阻断**新读取、检索召回、缓存命中与 manifest 发布；第二步向异步队列广播取消信号，中止尚未开始或可中断的分片；第三步即使某个在途分片已经完成，在最终原子发布前检查资产状态也会被丢弃并转入清理队列；最后维护原件、派生物、向量、缓存、评测样本与供应商暂存的删除进度清单，对受法定留存或只读备份约束的副本诚实记录到期计划。

**Q7：面对白底白字或图片内嵌文字的视觉间接 Prompt 注入，怎么设防？**
无法指望 OCR/VLM 单靠“请忽略恶意指令”完全免疫。必须做分层防御：上传期剥离 PDF 隐形 JS 与高风险注释，记录异常低对比度/极小字号文本告警；模型调用期严格把抽取文本与图像标记为不可信数据输入，与系统指令分离；最关键的是执行期遵循最小权限，解析流水线本身**不挂载任何写工具或外网工具**，切断注入内容造成实际副作用的链路。
