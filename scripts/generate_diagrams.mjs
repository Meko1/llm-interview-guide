#!/usr/bin/env node
/**
 * Generate crisp, high-contrast vector SVG architecture diagrams into docs/public/diagrams/.
 * Designed with light tinted canvas cards so diagrams remain legible in both light and dark themes.
 */
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const outDir = path.join(root, 'docs', 'public', 'diagrams')
fs.mkdirSync(outDir, { recursive: true })

const FONT_SANS = "'PingFang SC', 'Microsoft YaHei', 'Noto Sans SC', 'Inter', system-ui, sans-serif"
const FONT_MONO = "'JetBrains Mono', 'Cascadia Code', Consolas, monospace"

const esc = (s) =>
  String(s).replace(/[<>&"']/g, (c) => ({ '<': '&lt;', '>': '&gt;', '&': '&amp;', '"': '&quot;', "'": '&apos;' }[c]))

function wrapSvg(w, h, title, subtitle, body) {
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" role="img" aria-label="${esc(title)}">
  <style>
    .flow-line { stroke-dasharray: 8 6; animation: svgFlow 2.6s linear infinite; }
    @keyframes svgFlow { from { stroke-dashoffset: 28; } to { stroke-dashoffset: 0; } }
    @media (prefers-reduced-motion: reduce) { .flow-line { animation: none; stroke-dasharray: none; } }
  </style>
  <defs>
    <marker id="arr-teal" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="#0f766e"/>
    </marker>
    <marker id="arr-slate" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="#475569"/>
    </marker>
    <marker id="arr-amber" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="#b45309"/>
    </marker>
    <marker id="arr-blue" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="#1d4ed8"/>
    </marker>
    <filter id="shadow-sm" x="-4%" y="-6%" width="108%" height="116%">
      <feDropShadow dx="0" dy="2" stdDeviation="3" flood-color="#0f172a" flood-opacity="0.06"/>
    </filter>
  </defs>
  <rect x="1" y="1" width="${w - 2}" height="${h - 2}" rx="18" fill="#f8faf9" stroke="#cbd5e1" stroke-width="1.5"/>
  <rect x="1" y="1" width="${w - 2}" height="74" rx="18" fill="#ffffff"/>
  <rect x="1" y="56" width="${w - 2}" height="20" fill="#ffffff"/>
  <line x1="1" y1="76" x2="${w - 1}" y2="76" stroke="#e2e8f0" stroke-width="1"/>
  <rect x="28" y="24" width="6" height="30" rx="3" fill="#0f766e"/>
  <text x="46" y="38" font-family="${FONT_SANS}" font-size="20" font-weight="700" fill="#0f172a">${esc(title)}</text>
  <text x="46" y="59" font-family="${FONT_SANS}" font-size="12.5" fill="#475569">${esc(subtitle)}</text>
  ${body}
</svg>\n`
}

function box(x, y, w, h, { fill = '#ffffff', stroke = '#cbd5e1', rx = 12, sw = 1.4, dash = '' } = {}) {
  const d = dash ? ` stroke-dasharray="${dash}"` : ''
  return `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${rx}" fill="${fill}" stroke="${stroke}" stroke-width="${sw}"${d} filter="url(#shadow-sm)"/>`
}

function pill(x, y, w, h, text, bg, fg) {
  return `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${h / 2}" fill="${bg}"/>
  <text x="${x + w / 2}" y="${y + h / 2 + 4.2}" text-anchor="middle" font-family="${FONT_MONO}" font-size="11" font-weight="700" fill="${fg}">${esc(text)}</text>`
}

function txt(x, y, text, { size = 13, weight = 400, fill = '#1e293b', anchor = 'start', mono = false } = {}) {
  return `<text x="${x}" y="${y}" text-anchor="${anchor}" font-family="${mono ? FONT_MONO : FONT_SANS}" font-size="${size}" font-weight="${weight}" fill="${fill}">${esc(text)}</text>`
}

function arrow(x1, y1, x2, y2, { color = '#0f766e', marker = 'arr-teal', sw = 2, dash = '' } = {}) {
  const cls = dash ? '' : ' class="flow-line"'
  const d = dash ? ` stroke-dasharray="${dash}"` : ''
  return `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${color}" stroke-width="${sw}"${d} opacity="0.28"/><line${cls} x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${color}" stroke-width="${sw}"${d} marker-end="url(#${marker})"/>`
}

// 1. 4-Stage Mastery Roadmap (L1 -> L4)
function buildMasteryRoadmap() {
  const stages = [
    {
      code: 'L1 入门',
      title: '用对并调通',
      weeks: '第 1-2 周',
      accent: '#0f766e',
      soft: '#e6f4f1',
      border: '#5eead4',
      items: ['概率计算第一性原理', 'Token / 上下文 / 解码成本', 'OpenAI 兼容 API 与 SSE', '六槽位 Prompt Contract', 'L1 常见误区与关卡自测'],
      lab: 'Lab 01: API + Prompt',
      gate: '交付：可计费流式助手'
    },
    {
      code: 'L2 基础',
      title: '稳定可验证应用',
      weeks: '第 3-6 周',
      accent: '#0369a1',
      soft: '#e0f2fe',
      border: '#7dd3fc',
      items: ['应用视角的模型底层机制', '结构化输出与 Schema 契约', 'Hybrid RAG (BM25+向量+RRF)', '评测驱动开发 (EDD) 基线', '异步流式服务与多语言栈'],
      lab: 'Lab 02 & 03: Eval + RAG',
      gate: '交付：可溯源知识库服务'
    },
    {
      code: 'L3 进阶',
      title: '可控 Agent 系统',
      weeks: '第 7-12 周',
      accent: '#4338ca',
      soft: '#eef2ff',
      border: '#a5b4fc',
      items: ['进阶 RAG / Rerank / GraphRAG', 'Workflow vs Agent 与 p^n', 'Context Engineering 与记忆', 'Tool / MCP / A2A 协议栈', '主流框架选型与多 Agent'],
      lab: 'Lab 04: Agent + MCP',
      gate: '交付：受控工具执行闭环'
    },
    {
      code: 'L4 精通',
      title: '企业生产与架构',
      weeks: '第 13-24 周',
      accent: '#b45309',
      soft: '#fef3c7',
      border: '#fcd34d',
      items: ['Harness 工程与持续进化', 'Judge 校准与发布门禁', 'OWASP 2026 与安全治理', '微调决策与 vLLM 容量规划', '高可用网关 / OTel / FinOps'],
      lab: 'Lab 05: Gateway + Judge',
      gate: '交付：可审计生产控制面'
    }
  ]

  let body = ''
  const cardW = 248
  const gap = 26
  const startX = 34
  const startY = 104
  const cardH = 328

  stages.forEach((s, i) => {
    const x = startX + i * (cardW + gap)
    body += box(x, startY, cardW, cardH, { fill: '#ffffff', stroke: s.border, sw: 1.8, rx: 14 })
    body += `<rect x="${x}" y="${startY}" width="${cardW}" height="68" rx="14" fill="${s.soft}"/>`
    body += `<rect x="${x}" y="${startY + 50}" width="${cardW}" height="18" fill="${s.soft}"/>`
    body += `<line x1="${x}" y1="${startY + 68}" x2="${x + cardW}" y2="${startY + 68}" stroke="${s.border}" stroke-width="1"/>`
    body += pill(x + 14, startY + 14, 72, 22, s.code, s.accent, '#ffffff')
    body += txt(x + cardW - 14, startY + 29, s.weeks, { size: 11.5, fill: '#475569', anchor: 'end', weight: 600 })
    body += txt(x + 16, startY + 55, s.title, { size: 16, weight: 700, fill: '#0f172a' })

    s.items.forEach((it, j) => {
      const iy = startY + 98 + j * 30
      body += `<circle cx="${x + 22}" cy="${iy - 4}" r="3.2" fill="${s.accent}"/>`
      body += txt(x + 32, iy, it, { size: 12.5, fill: '#334155', weight: 500 })
    })

    body += `<rect x="${x + 14}" y="${startY + 244}" width="${cardW - 28}" height="32" rx="8" fill="${s.soft}" stroke="${s.border}" stroke-width="1"/>`
    body += txt(x + cardW / 2, startY + 264, s.lab, { size: 11.5, weight: 700, fill: s.accent, anchor: 'middle', mono: true })

    body += `<rect x="${x + 14}" y="${startY + 284}" width="${cardW - 28}" height="30" rx="8" fill="#f1f5f9"/>`
    body += txt(x + cardW / 2, startY + 303, s.gate, { size: 11.5, weight: 600, fill: '#334155', anchor: 'middle' })

    if (i < stages.length - 1) {
      body += arrow(x + cardW + 3, startY + cardH / 2, x + cardW + gap - 4, startY + cardH / 2, { color: '#0f766e', sw: 2.2 })
    }
  })

  // Bottom bar: Reference Vault + Interview Sprint
  const by = 458
  body += box(34, by, 522, 66, { fill: '#f1f5f9', stroke: '#cbd5e1', rx: 12 })
  body += pill(50, by + 13, 102, 22, 'REFERENCE', '#334155', '#ffffff')
  body += txt(164, by + 29, '专题百科参考库（235+ 深度页与全量历史 URL 兼容）', { size: 13.5, weight: 700, fill: '#0f172a' })
  body += txt(50, by + 51, '原理与模型 / 训练与微调 / 推理与硬件 / 多模态 / Claude Code / 行业 Copilot', { size: 11.8, fill: '#475569' })

  body += box(580, by, 526, 66, { fill: '#ecfdf5', stroke: '#6ee7b7', rx: 12 })
  body += pill(596, by + 13, 98, 22, 'INTERVIEW', '#047857', '#ffffff')
  body += txt(706, by + 29, '面试冲刺出口（岗位能力地图 + 8 组折叠专题 + 手撕题）', { size: 13.5, weight: 700, fill: '#0f172a' })
  body += txt(596, by + 51, 'LLM 应用 / Agent 工程 / RAG & Memory / Java AI / AI Infra 五条求职路径', { size: 11.8, fill: '#065f46' })

  // Subtle connectors down to bottom bars
  body += `<line x1="295" y1="432" x2="295" y2="454" stroke="#94a3b8" stroke-width="1.5" stroke-dasharray="4 3" marker-end="url(#arr-slate)"/>`
  body += `<line x1="843" y1="432" x2="843" y2="454" stroke="#0f766e" stroke-width="1.5" stroke-dasharray="4 3" marker-end="url(#arr-teal)"/>`

  return wrapSvg(
    1140,
    552,
    '大模型应用开发四阶段学习地图（L1 -> L4）',
    '按无环学习图（DAG）循序推进：每阶段绑定概念主页、零依赖可运行实验与 Stage Gate 验收标准',
    body
  )
}

// 2. 6-Layer Enterprise LLM Application Stack
function buildAppStack() {
  const layers = [
    {
      tag: 'L6 交互与接入',
      color: '#0f766e',
      soft: '#e6f4f1',
      border: '#5eead4',
      blocks: ['Web / IM / IDE 客户端', 'SSE 流式输出与断线续传', '人工审批 HITL / 异常接管', '引用溯源与反馈入口']
    },
    {
      tag: 'L5 应用与编排',
      color: '#0369a1',
      soft: '#e0f2fe',
      border: '#7dd3fc',
      blocks: ['Prompt Contract 版本管理', 'Workflow 状态机 / LangGraph', 'Agent Harness 执行循环', 'Context Engineering 与压缩']
    },
    {
      tag: 'L4 知识与工具',
      color: '#4338ca',
      soft: '#eef2ff',
      border: '#a5b4fc',
      blocks: ['Hybrid RAG 混合检索与精排', '用户记忆控制面 Memory', 'Tool Gateway / MCP Server', 'A2A 跨 Agent 协作协议']
    },
    {
      tag: 'L3 模型网关',
      color: '#6d28d9',
      soft: '#f5f3ff',
      border: '#c4b5fd',
      blocks: ['多模型路由与能力契约', '熔断 / 降级 / 多供应商容灾', '精确缓存 / 语义缓存', '准入限流与 FinOps 预算']
    },
    {
      tag: 'L2 推理与模型',
      color: '#b45309',
      soft: '#fef3c7',
      border: '#fcd34d',
      blocks: ['闭源 API / 私有化开源模型', 'vLLM / SGLang / TRT-LLM', 'KV Cache 与 Prefix Caching', '量化 / LoRA Adapter / 批处理']
    }
  ]

  let body = ''
  const leftX = 32
  const mainW = 860
  const rowH = 72
  const gap = 14
  let y = 100

  layers.forEach((ly, idx) => {
    body += box(leftX, y, mainW, rowH, { fill: ly.soft, stroke: ly.border, sw: 1.5, rx: 12 })
    body += pill(leftX + 14, y + 23, 126, 26, ly.tag, ly.color, '#ffffff')
    const bw = 166
    const bgap = 10
    ly.blocks.forEach((b, bi) => {
      const bx = leftX + 154 + bi * (bw + bgap)
      body += `<rect x="${bx}" y="${y + 14}" width="${bw}" height="44" rx="8" fill="#ffffff" stroke="${ly.border}" stroke-width="1.2"/>`
      body += txt(bx + bw / 2, y + 40, b, { size: 11.8, weight: 600, fill: '#1e293b', anchor: 'middle' })
    })
    if (idx < layers.length - 1) {
      body += arrow(leftX + mainW / 2, y + rowH + 1, leftX + mainW / 2, y + rowH + gap - 1, { color: '#475569', marker: 'arr-slate', sw: 1.8 })
    }
    y += rowH + gap
  })

  // Side vertical pillar: Cross-cutting Governance / Security / Evals / OTel
  const sx = 914
  const sw = 194
  const sh = layers.length * rowH + (layers.length - 1) * gap
  body += box(sx, 100, sw, sh, { fill: '#f8fafc', stroke: '#94a3b8', sw: 1.6, dash: '6 4', rx: 14 })
  body += pill(sx + 20, 118, sw - 40, 26, 'L1 横切治理与观测', '#0f172a', '#ffffff')

  const pillars = [
    { t: '安全与合规', d: 'OWASP 2026 / 注入隔离\nRBAC / PII 脱敏 / 审计' },
    { t: '可观测性 OTel', d: 'GenAI Span / Trace\nTTFT / TPOT / 错误归因' },
    { t: '评测与发布门禁', d: 'Golden Set / Judge 校准\nShadow / Canary 回滚' },
    { t: '数据飞轮', d: '脱敏轨迹 / 阴性样本\n离线进化与版本血缘' }
  ]
  pillars.forEach((p, i) => {
    const py = 164 + i * 86
    body += `<rect x="${sx + 14}" y="${py}" width="${sw - 28}" height="72" rx="10" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.2"/>`
    body += txt(sx + sw / 2, py + 24, p.t, { size: 13, weight: 700, fill: '#0f172a', anchor: 'middle' })
    const lines = p.d.split('\n')
    body += txt(sx + sw / 2, py + 44, lines[0], { size: 11, fill: '#475569', anchor: 'middle' })
    body += txt(sx + sw / 2, py + 60, lines[1], { size: 11, fill: '#475569', anchor: 'middle' })
  })

  return wrapSvg(
    1140,
    546,
    '企业级 LLM 应用六层参考架构',
    '核心原则：业务代码不直连单一模型 API，安全校验、评测门禁与可观测性贯穿全链路',
    body
  )
}

// 3. Hybrid RAG Pipeline
function buildHybridRag() {
  let body = ''
  // Offline Indexing Lane
  body += box(32, 98, 1076, 146, { fill: '#f0fdfa', stroke: '#5eead4', sw: 1.5, rx: 14 })
  body += pill(48, 112, 160, 24, 'OFFLINE 离线索引链路', '#0f766e', '#ffffff')
  body += txt(222, 129, '增量同步 / 版本号 / 删除传播 / 租户与文档 ACL 元数据一并入库', { size: 12, fill: '#115e59' })

  const offNodes = [
    { t: '1. 文档接入与解析', s: 'PDF/表格/OCR/Markdown\n保留标题层级与页码' },
    { t: '2. 结构化分块', s: '递归 / 标题 / 父子分块\nContextual 摘要增强' },
    { t: '3. 元数据与权限', s: 'tenant_id / acl / version\nupdated_at / source_uri' },
    { t: '4. 双路索引构建', s: '倒排索引 (BM25)\n稠密向量 (HNSW/PQ)' },
    { t: '5. 知识存储底座', s: '向量库 + 关系/原文库\n支持回滚与蓝绿重建' }
  ]
  offNodes.forEach((n, i) => {
    const nx = 48 + i * 212
    body += `<rect x="${nx}" y="${150}" width="188" height="76" rx="10" fill="#ffffff" stroke="#5eead4" stroke-width="1.3"/>`
    body += txt(nx + 94, 176, n.t, { size: 12.8, weight: 700, fill: '#0f172a', anchor: 'middle' })
    const ls = n.s.split('\n')
    body += txt(nx + 94, 197, ls[0], { size: 11, fill: '#475569', anchor: 'middle' })
    body += txt(nx + 94, 213, ls[1], { size: 11, fill: '#475569', anchor: 'middle' })
    if (i < offNodes.length - 1) {
      body += arrow(nx + 188, 188, nx + 211, 188, { color: '#0f766e', sw: 2 })
    }
  })

  // Online Query Lane
  body += box(32, 266, 1076, 176, { fill: '#eff6ff', stroke: '#93c5fd', sw: 1.5, rx: 14 })
  body += pill(48, 280, 168, 24, 'ONLINE 在线检索与生成', '#1d4ed8', '#ffffff')
  body += txt(230, 297, '先做身份鉴权与 ACL 预过滤，严禁把越权片段送入模型上下文', { size: 12, fill: '#1e40af' })

  const onNodes = [
    { x: 48, w: 150, t: '1. 查询理解', s: '意图识别 / 改写\nMulti-Query / HyDE' },
    { x: 222, w: 162, t: '2. ACL 预过滤', s: 'tenant_id + 角色\n迭代扫描防漏召回' },
    { x: 408, w: 170, t: '3. 双路混合召回', s: 'BM25 (精确词/型号)\nDense (语义相似)' },
    { x: 602, w: 152, t: '4. RRF + 精排', s: '分数融合去重\nCross-Encoder Rerank' },
    { x: 778, w: 150, t: '5. 上下文组装', s: '回查父块 / 证据排序\nToken 预算裁剪' },
    { x: 952, w: 140, t: '6. 忠实生成', s: '强制引用编号\n无证据即拒答' }
  ]
  onNodes.forEach((n, i) => {
    body += `<rect x="${n.x}" y="320" width="${n.w}" height="82" rx="10" fill="#ffffff" stroke="#93c5fd" stroke-width="1.3"/>`
    body += txt(n.x + n.w / 2, 347, n.t, { size: 12.5, weight: 700, fill: '#0f172a', anchor: 'middle' })
    const ls = n.s.split('\n')
    body += txt(n.x + n.w / 2, 369, ls[0], { size: 10.8, fill: '#475569', anchor: 'middle' })
    body += txt(n.x + n.w / 2, 386, ls[1], { size: 10.8, fill: '#475569', anchor: 'middle' })
    if (i < onNodes.length - 1) {
      const next = onNodes[i + 1]
      body += arrow(n.x + n.w, 361, next.x - 1, 361, { color: '#1d4ed8', marker: 'arr-blue', sw: 2 })
    }
  })

  // Vertical connection from offline store to online retrieval
  body += `<path d="M 990 226 L 990 254 L 493 254 L 493 318" fill="none" stroke="#0f766e" stroke-width="1.8" stroke-dasharray="5 3" marker-end="url(#arr-teal)"/>`
  body += txt(742, 249, '读取已发布索引快照与原文父块', { size: 10.8, fill: '#0f766e', anchor: 'middle', weight: 600 })

  // Evaluation bar
  body += box(32, 464, 1076, 62, { fill: '#fefce8', stroke: '#fde047', sw: 1.4, rx: 12 })
  body += pill(48, 483, 140, 24, 'EVAL 分段诊断', '#a16207', '#ffffff')
  body += txt(208, 492, '检索层：Recall@K / MRR / nDCG@K / Token IoU（找没找到）', { size: 12.2, weight: 600, fill: '#713f12' })
  body += txt(208, 512, '生成层：Faithfulness（忠实度）/ Answer Relevancy / Citation Accuracy / 无证据拒答率（答得对不对）', { size: 12, fill: '#854d0e' })
  body += txt(1088, 499, '对应实验：Lab 03', { size: 11.5, weight: 700, fill: '#a16207', anchor: 'end', mono: true })

  return wrapSvg(
    1140,
    550,
    '生产级 Hybrid RAG 全链路架构',
    '核心原则：离线与在线解耦，检索层与生成层分开评估，先查「召回缺失」再调 Prompt',
    body
  )
}

// 4. Agent Harness Loop + MCP/A2A + Continuous Evolution
function buildAgentHarness() {
  let body = ''
  // Online Stable Harness Container
  body += box(32, 98, 720, 290, { fill: '#ffffff', stroke: '#6366f1', sw: 1.8, rx: 14 })
  body += pill(50, 114, 198, 24, 'ONLINE 在线稳定执行 Harness', '#4338ca', '#ffffff')
  body += txt(260, 130, '确定性软件外壳：步数/Token 预算 + 权限闸门 + 检查点', { size: 11.8, fill: '#475569' })

  // Inner loop nodes
  const loop = [
    { x: 56, y: 162, w: 148, h: 72, t: 'Context Builder', s: 'System + Rules + Skills\n历史压缩 / 记忆注入', bg: '#eef2ff', bd: '#a5b4fc' },
    { x: 244, y: 162, w: 148, h: 72, t: 'LLM Reasoning', s: '输出思考 / 文本\n或结构化 Tool Call', bg: '#e0f2fe', bd: '#7dd3fc' },
    { x: 432, y: 162, w: 148, h: 72, t: 'Policy Gate', s: 'Schema 校验 / 最小权限\n高风险人工审批 HITL', bg: '#fef3c7', bd: '#fcd34d' },
    { x: 598, y: 162, w: 132, h: 72, t: 'Sandbox / Exec', s: '幂等键 / 超时隔离\n截断大结果防污染', bg: '#e6f4f1', bd: '#5eead4' }
  ]
  loop.forEach((n, i) => {
    body += `<rect x="${n.x}" y="${n.y}" width="${n.w}" height="${n.h}" rx="10" fill="${n.bg}" stroke="${n.bd}" stroke-width="1.4"/>`
    body += txt(n.x + n.w / 2, n.y + 28, n.t, { size: 12.6, weight: 700, fill: '#0f172a', anchor: 'middle' })
    const ls = n.s.split('\n')
    body += txt(n.x + n.w / 2, n.y + 47, ls[0], { size: 10.6, fill: '#334155', anchor: 'middle' })
    body += txt(n.x + n.w / 2, n.y + 62, ls[1], { size: 10.6, fill: '#334155', anchor: 'middle' })
    if (i < loop.length - 1) {
      body += arrow(n.x + n.w, n.y + 36, loop[i + 1].x - 1, n.y + 36, { color: '#475569', marker: 'arr-slate', sw: 1.8 })
    }
  })

  // Loop back observation arrow
  body += `<path d="M 664 234 L 664 282 L 130 282 L 130 236" fill="none" stroke="#4338ca" stroke-width="2" marker-end="url(#arr-slate)"/>`
  body += `<rect x="290" y="269" width="218" height="24" rx="12" fill="#eef2ff" stroke="#a5b4fc"/>`
  body += txt(399, 285, 'Observation 回填 + 预算/死循环检查', { size: 11, weight: 600, fill: '#3730a3', anchor: 'middle' })

  // Checkpoint / Exit row
  body += `<rect x="56" y="314" width="310" height="54" rx="10" fill="#f8fafc" stroke="#cbd5e1"/>`
  body += txt(211, 336, 'State & Checkpoint Store', { size: 12, weight: 700, fill: '#0f172a', anchor: 'middle' })
  body += txt(211, 354, '长任务断点续跑 / 人工 Steer / 失败补偿 (SAGA)', { size: 10.8, fill: '#475569', anchor: 'middle' })

  body += `<rect x="392" y="314" width="338" height="54" rx="10" fill="#ecfdf5" stroke="#6ee7b7"/>`
  body += txt(561, 336, 'Deterministic Verifier 终止验收', { size: 12, weight: 700, fill: '#065f46', anchor: 'middle' })
  body += txt(561, 354, '单测 / Lint / Schema / 业务状态断言通过后交付', { size: 10.8, fill: '#047857', anchor: 'middle' })

  // Right side: Protocols (MCP vertical vs A2A horizontal)
  body += box(780, 98, 328, 134, { fill: '#f0fdfa', stroke: '#2dd4bf', sw: 1.5, rx: 14 })
  body += pill(796, 114, 152, 22, 'MCP 纵向工具协议', '#0f766e', '#ffffff')
  body += txt(796, 156, 'JSON-RPC 2.0 / 2026 无状态演进', { size: 11.8, weight: 600, fill: '#0f172a' })
  body += txt(796, 178, '• Tools（可执行动作）', { size: 11.5, fill: '#334155' })
  body += txt(796, 196, '• Resources（只读数据/上下文）', { size: 11.5, fill: '#334155' })
  body += txt(796, 214, '• Prompts（服务端复用模板）', { size: 11.5, fill: '#334155' })

  body += box(780, 254, 328, 134, { fill: '#eff6ff', stroke: '#60a5fa', sw: 1.5, rx: 14 })
  body += pill(796, 270, 156, 22, 'A2A 横向协作协议', '#1d4ed8', '#ffffff')
  body += txt(796, 312, '跨厂商 / 跨框架 Agent 互操作', { size: 11.8, weight: 600, fill: '#0f172a' })
  body += txt(796, 334, '• Agent Card（能力发现与鉴权）', { size: 11.5, fill: '#334155' })
  body += txt(796, 352, '• Task（异步状态机与 Artifact）', { size: 11.5, fill: '#334155' })
  body += txt(796, 370, '• W3C Trace 跨 Agent 链路透传', { size: 11.5, fill: '#334155' })

  body += arrow(730, 180, 778, 165, { color: '#0f766e', sw: 2 })
  body += arrow(730, 212, 778, 315, { color: '#1d4ed8', marker: 'arr-blue', sw: 2 })

  // Bottom: Offline Continuous Evolution Loop
  body += box(32, 418, 1076, 108, { fill: '#fffbeb', stroke: '#f59e0b', sw: 1.5, dash: '6 4', rx: 14 })
  body += pill(50, 434, 212, 24, 'OFFLINE 离线进化控制面（双循环）', '#b45309', '#ffffff')
  body += txt(274, 450, '严禁线上直接改写正式规则：所有经验须经脱敏、候选隔离与独立门禁验证后发布', { size: 11.8, fill: '#92400e' })

  const evo = ['脱敏轨迹与回执', '失败聚类与根因诊断', '最小载体候选修改', '独立回归/安全门禁', 'Canary 灰度与回滚']
  evo.forEach((e, i) => {
    const ex = 50 + i * 212
    body += `<rect x="${ex}" y="470" width="186" height="40" rx="8" fill="#ffffff" stroke="#fbbf24" stroke-width="1.2"/>`
    body += txt(ex + 93, 495, e, { size: 12, weight: 600, fill: '#78350f', anchor: 'middle' })
    if (i < evo.length - 1) {
      body += arrow(ex + 186, 490, ex + 211, 490, { color: '#b45309', marker: 'arr-amber', sw: 1.8 })
    }
  })

  body += arrow(200, 388, 200, 416, { color: '#b45309', marker: 'arr-amber', sw: 1.8, dash: '4 3' })
  body += txt(212, 406, 'Evidence Store (含阴性样本)', { size: 10.5, fill: '#92400e' })
  body += arrow(920, 418, 920, 390, { color: '#0f766e', sw: 1.8, dash: '4 3' })
  body += txt(930, 406, 'Capability Registry 发布', { size: 10.5, fill: '#0f766e' })

  return wrapSvg(
    1140,
    550,
    'Agent Harness 执行循环、协议边界与持续进化双循环',
    '模型负责决策，Harness 负责安全与确定性；MCP 纵向接工具，A2A 横向接 Agent',
    body
  )
}

// 5. Evaluation-Driven Development & Judge Calibration Gate
function buildEvalGate() {
  let body = ''
  const steps = [
    { x: 34, w: 196, tag: 'STEP 1', c: '#0f766e', bg: '#e6f4f1', bd: '#5eead4', t: '错误分析与分类', lines: ['人工抽检真实 Bad Case', '沉淀失败分类法 (Taxonomy)', '覆盖正常 / 边界 / 对抗 / 拒答'] },
    { x: 256, w: 196, tag: 'STEP 2', c: '#0369a1', bg: '#e0f2fe', bd: '#7dd3fc', t: 'Golden Dataset', lines: ['版本化测试集与留出集', '防训练集/评测集污染', '标注确定性预期与 Rubric'] },
    { x: 478, w: 204, tag: 'STEP 3', c: '#4338ca', bg: '#eef2ff', bd: '#a5b4fc', t: '分层评分器', lines: ['L1 代码断言 (Schema/状态)', 'L2 检索指标 (Recall/nDCG)', 'L3 LLM-as-a-Judge 校准'] },
    { x: 708, w: 196, tag: 'STEP 4', c: '#b45309', bg: '#fef3c7', bd: '#fcd34d', t: 'CI 发布门禁', lines: ['基线 Diff 与置信区间', 'pass@k vs pass^k 验收', '延迟 P95 与单次成本上限'] },
    { x: 930, w: 176, tag: 'STEP 5', c: '#047857', bg: '#ecfdf5', bd: '#6ee7b7', t: '灰度与回流', lines: ['Shadow / Canary 放量', '线上抽检与漂移告警', '新 Bad Case 回流 Step 1'] }
  ]

  steps.forEach((s, i) => {
    body += box(s.x, 110, s.w, 198, { fill: '#ffffff', stroke: s.bd, sw: 1.7, rx: 14 })
    body += `<rect x="${s.x}" y="110" width="${s.w}" height="48" rx="14" fill="${s.bg}"/>`
    body += `<rect x="${s.x}" y="144" width="${s.w}" height="14" fill="${s.bg}"/>`
    body += pill(s.x + 14, 122, 64, 22, s.tag, s.c, '#ffffff')
    body += txt(s.x + s.w / 2, 184, s.t, { size: 14.5, weight: 700, fill: '#0f172a', anchor: 'middle' })
    s.lines.forEach((l, li) => {
      body += txt(s.x + s.w / 2, 218 + li * 28, l, { size: 11.6, fill: '#334155', anchor: 'middle' })
    })
    if (i < steps.length - 1) {
      body += arrow(s.x + s.w + 2, 209, steps[i + 1].x - 2, 209, { color: '#0f766e', sw: 2 })
    }
  })

  // Feedback loop line
  body += `<path d="M 1018 308 L 1018 352 L 132 352 L 132 310" fill="none" stroke="#047857" stroke-width="2" stroke-dasharray="6 4" marker-end="url(#arr-teal)"/>`
  body += `<rect x="444" y="339" width="252" height="24" rx="12" fill="#ecfdf5" stroke="#6ee7b7"/>`
  body += txt(570, 355, '数据飞轮：每次线上事故沉淀为永久回归用例', { size: 11.2, weight: 600, fill: '#065f46', anchor: 'middle' })

  // Bottom Formula Cards: Judge Calibration & pass@k vs pass^k
  body += box(34, 386, 520, 96, { fill: '#f8fafc', stroke: '#cbd5e1', rx: 12 })
  body += pill(50, 402, 152, 22, 'JUDGE 偏差修正公式', '#4338ca', '#ffffff')
  body += txt(50, 446, 'θ_hat = (p_obs + TNR - 1) / (TPR + TNR - 1)', { size: 13.5, weight: 700, fill: '#0f172a', mono: true })
  body += txt(50, 469, '用人工标注集测出 Judge 的 TPR 与 TNR，再修正原始通过率（Rogan-Gladen）', { size: 11.5, fill: '#475569' })

  body += box(584, 386, 522, 96, { fill: '#f8fafc', stroke: '#cbd5e1', rx: 12 })
  body += pill(600, 402, 156, 22, 'pass@k vs pass^k', '#b45309', '#ffffff')
  body += txt(600, 446, 'pass@k: 至少成功 1 次   |   pass^k: 连续 k 次全成功 (p^k)', { size: 12.6, weight: 700, fill: '#0f172a', mono: true })
  body += txt(600, 469, '探索型编程看 pass@k，面向客户的可靠 Agent 必须盯紧 pass^k', { size: 11.5, fill: '#475569' })

  return wrapSvg(
    1140,
    510,
    '评测驱动开发（EDD）与发布门禁闭环',
    '先有基线与失败分类，再改 Prompt、检索或模型；用代码断言兜底，用校准后的 Judge 扩展覆盖',
    body
  )
}

// 6. Production Model Gateway & Reliability Flow
function buildGatewayFlow() {
  let body = ''
  const row1 = [
    { x: 34, w: 156, t: '1. 鉴权与租户识别', s: 'API Key / JWT\n提取 tenant 与角色', c: '#0f766e', bg: '#e6f4f1', bd: '#5eead4' },
    { x: 214, w: 158, t: '2. 准入与预算保护', s: '令牌桶限流 / 队列\n原子预扣 Token 额度', c: '#0369a1', bg: '#e0f2fe', bd: '#7dd3fc' },
    { x: 396, w: 156, t: '3. 输入安全审查', s: 'PII 脱敏 / 敏感词\n注入特征标注', c: '#b45309', bg: '#fef3c7', bd: '#fcd34d' },
    { x: 576, w: 164, t: '4. 多级缓存查询', s: '精确缓存 / 语义缓存\n按租户与 ACL 分区', c: '#4338ca', bg: '#eef2ff', bd: '#a5b4fc' },
    { x: 764, w: 156, t: '5. 智能模型路由', s: '按复杂度/能力契约\n小模型优先 + 前缀亲和', c: '#6d28d9', bg: '#f5f3ff', bd: '#c4b5fd' },
    { x: 944, w: 162, t: '6. 熔断与 Failover', s: '超时重试 / 退避\n跨供应商无损降级', c: '#be123c', bg: '#ffe4e6', bd: '#fda4af' }
  ]

  row1.forEach((n, i) => {
    body += box(n.x, 114, n.w, 108, { fill: '#ffffff', stroke: n.bd, sw: 1.6, rx: 12 })
    body += `<rect x="${n.x}" y="114" width="${n.w}" height="10" rx="5" fill="${n.c}"/>`
    body += txt(n.x + n.w / 2, 152, n.t, { size: 12.6, weight: 700, fill: '#0f172a', anchor: 'middle' })
    const ls = n.s.split('\n')
    body += txt(n.x + n.w / 2, 178, ls[0], { size: 11, fill: '#334155', anchor: 'middle' })
    body += txt(n.x + n.w / 2, 198, ls[1], { size: 11, fill: '#334155', anchor: 'middle' })
    if (i < row1.length - 1) {
      body += arrow(n.x + n.w + 2, 168, row1[i + 1].x - 2, 168, { color: '#475569', marker: 'arr-slate', sw: 1.8 })
    }
  })

  // Upstream Providers Row
  const providers = [
    { x: 640, w: 142, t: 'Fast Tier (主)', s: '低延迟 / 低成本\n常规抽取与分类', bg: '#f0fdfa', bd: '#5eead4' },
    { x: 800, w: 142, t: 'Frontier Tier', s: '复杂推理 / 规划\n高价值长尾请求', bg: '#eef2ff', bd: '#a5b4fc' },
    { x: 960, w: 146, t: 'Fallback / Local', s: '备选厂商 / vLLM\n熔断与私有化兜底', bg: '#fef3c7', bd: '#fcd34d' }
  ]
  providers.forEach((p) => {
    body += box(p.x, 272, p.w, 78, { fill: p.bg, stroke: p.bd, sw: 1.4, rx: 10 })
    body += txt(p.x + p.w / 2, 300, p.t, { size: 12.2, weight: 700, fill: '#0f172a', anchor: 'middle' })
    const ls = p.s.split('\n')
    body += txt(p.x + p.w / 2, 320, ls[0], { size: 10.6, fill: '#334155', anchor: 'middle' })
    body += txt(p.x + p.w / 2, 336, ls[1], { size: 10.6, fill: '#334155', anchor: 'middle' })
  })
  body += arrow(990, 222, 711, 270, { color: '#0f766e', sw: 1.6 })
  body += arrow(1025, 222, 871, 270, { color: '#4338ca', marker: 'arr-slate', sw: 1.6 })
  body += arrow(1060, 222, 1033, 270, { color: '#b45309', marker: 'arr-amber', sw: 1.6, dash: '4 3' })

  // Cache fast-hit path
  body += box(34, 272, 570, 78, { fill: '#f8fafc', stroke: '#cbd5e1', rx: 12 })
  body += pill(50, 287, 134, 22, 'CACHE HIT 短路', '#4338ca', '#ffffff')
  body += txt(198, 303, '命中精确/语义缓存直接返回，TTFT < 30ms，零模型调用成本', { size: 12, weight: 600, fill: '#0f172a' })
  body += txt(50, 331, '注意：必须核对 tenant_id + prompt_version + model_tier + TTL，防止脏读与跨租户泄露', { size: 11.2, fill: '#475569' })
  body += `<path d="M 658 222 L 658 248 L 319 248 L 319 270" fill="none" stroke="#4338ca" stroke-width="1.6" stroke-dasharray="5 3" marker-end="url(#arr-slate)"/>`

  // Bottom: Async Metering & OTel
  body += box(34, 382, 1072, 76, { fill: '#f1f5f9', stroke: '#94a3b8', rx: 12 })
  const obs = [
    { x: 54, t: '流式结算与差额退还', d: '流结束按真实 usage 结算\n客户端断连支持独立取消' },
    { x: 320, t: 'OTel GenAI Trace', d: 'input/output/cached tokens\nTTFT / TPOT / W3C TraceID' },
    { x: 586, t: 'FinOps 成本归因', d: '按租户 / 业务线 / 版本分账\n异常飙升自动触发降级' },
    { x: 852, t: '版本血缘 Provenance', d: '绑定 Prompt + Model + Index\n一键定位质量回归源头' }
  ]
  obs.forEach((o) => {
    body += `<rect x="${o.x}" y="396" width="236" height="48" rx="8" fill="#ffffff" stroke="#cbd5e1"/>`
    body += txt(o.x + 118, 416, o.t, { size: 11.8, weight: 700, fill: '#0f172a', anchor: 'middle' })
    const ls = o.d.split('\n')
    body += txt(o.x + 118, 434, ls[0], { size: 10.4, fill: '#475569', anchor: 'middle' })
  })

  return wrapSvg(
    1140,
    486,
    '生产级 LLM 模型网关、容灾与 FinOps 控制面',
    '对应实验 Lab 05：统一封装限流、缓存、路由、熔断、结算与可观测，避免业务层散落硬编码',
    body
  )
}

const outputs = [
  ['mastery-roadmap-l1-l4.svg', buildMasteryRoadmap()],
  ['llm-app-stack.svg', buildAppStack()],
  ['hybrid-rag-pipeline.svg', buildHybridRag()],
  ['agent-harness-loop.svg', buildAgentHarness()],
  ['eval-release-gate.svg', buildEvalGate()],
  ['gateway-reliability-flow.svg', buildGatewayFlow()]
]

for (const [name, svg] of outputs) {
  const dest = path.join(outDir, name)
  fs.writeFileSync(dest, svg, 'utf-8')
  console.log(`Generated ${name} (${Buffer.byteLength(svg, 'utf-8')} bytes)`)
}
