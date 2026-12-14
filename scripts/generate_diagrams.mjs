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

// 7. MCP + A2A Dual-Protocol Architecture (2025-2026)
function buildMcpA2aArch() {
  let body = ''
  // Left zone: Host & Client
  body += box(34, 102, 260, 292, { fill: '#f0fdfa', stroke: '#5eead4', sw: 1.6, rx: 14 })
  body += pill(50, 118, 128, 22, 'HOST / AGENT', '#0f766e', '#ffffff')
  body += txt(50, 162, '宿主 AI 应用 / 编排器', { size: 14.5, weight: 700, fill: '#0f172a' })
  body += txt(50, 182, 'Claude Code / IDE / 企业 Agent', { size: 11.5, fill: '#475569' })

  const hostParts = [
    { y: 204, t: 'MCP Client（无状态 / 会话）', d: '工具发现 / 能力协商 / OAuth 2.1' },
    { y: 266, t: 'A2A Client（跨 Agent 委派）', d: '发现 Agent Card / 任务流状态机' },
    { y: 328, t: '本地策略与 Elicitation UI', d: '人工审批 / Form 表单 / URL 授权' }
  ]
  hostParts.forEach((p) => {
    body += `<rect x="48" y="${p.y}" width="232" height="50" rx="9" fill="#ffffff" stroke="#99f6e4"/>`
    body += txt(60, p.y + 21, p.t, { size: 12, weight: 700, fill: '#0f172a' })
    body += txt(60, p.y + 39, p.d, { size: 10.6, fill: '#475569' })
  })

  // Middle-Top: MCP Streamable HTTP + OAuth 2.1 Gateway
  body += box(352, 102, 368, 164, { fill: '#ffffff', stroke: '#0f766e', sw: 1.8, rx: 14 })
  body += pill(368, 116, 178, 22, 'MCP: AGENT <-> TOOLS', '#0f766e', '#ffffff')
  body += txt(560, 131, 'JSON-RPC 2.0', { size: 11, weight: 700, fill: '#0f766e', mono: true })
  body += txt(368, 160, 'Streamable HTTP + OAuth 2.1 安全网关', { size: 13.5, weight: 700, fill: '#0f172a' })
  body += txt(368, 180, '401 WWW-Authenticate -> RFC 9728 / 8707 校验 aud', { size: 11.2, fill: '#334155', mono: true })
  body += `<rect x="368" y="194" width="104" height="56" rx="8" fill="#e6f4f1" stroke="#5eead4"/>`
  body += txt(420, 217, 'Tools', { size: 12, weight: 700, fill: '#0f766e', anchor: 'middle', mono: true })
  body += txt(420, 236, '模型驱动执行', { size: 10.5, fill: '#334155', anchor: 'middle' })
  body += `<rect x="484" y="194" width="104" height="56" rx="8" fill="#e0f2fe" stroke="#7dd3fc"/>`
  body += txt(536, 217, 'Resources', { size: 12, weight: 700, fill: '#0369a1', anchor: 'middle', mono: true })
  body += txt(536, 236, '应用驱动上下文', { size: 10.5, fill: '#334155', anchor: 'middle' })
  body += `<rect x="600" y="194" width="104" height="56" rx="8" fill="#fef3c7" stroke="#fcd34d"/>`
  body += txt(652, 217, 'Elicitation', { size: 12, weight: 700, fill: '#b45309', anchor: 'middle', mono: true })
  body += txt(652, 236, 'Form / URL 澄清', { size: 10.5, fill: '#334155', anchor: 'middle' })

  // Middle-Bottom: A2A Protocol
  body += box(352, 286, 368, 108, { fill: '#ffffff', stroke: '#4338ca', sw: 1.8, rx: 14 })
  body += pill(368, 300, 192, 22, 'A2A: AGENT <-> AGENT', '#4338ca', '#ffffff')
  body += txt(368, 344, 'Agent Card (/.well-known/agent.json) + Task 生命周期', { size: 12.2, weight: 700, fill: '#0f172a' })
  body += txt(368, 366, 'submitted -> working -> input-required -> completed / failed', { size: 11, fill: '#4338ca', mono: true })
  body += txt(368, 383, '不暴露内部 Prompt 与记忆，只通过 Artifact 与事件流协作', { size: 10.8, fill: '#475569' })

  // Right zone: External Servers & Peer Agents
  body += box(778, 102, 328, 164, { fill: '#f8fafc', stroke: '#94a3b8', sw: 1.5, rx: 14 })
  body += pill(794, 116, 152, 22, 'MCP SERVERS', '#334155', '#ffffff')
  const servers = [
    { y: 152, t: '本地 stdio Server', d: 'Git / 文件系统 / 本地测试沙箱' },
    { y: 204, t: '远程无状态 Server', d: 'CRM / SQL / 工单（严禁 Token 盲透传）' }
  ]
  servers.forEach((s) => {
    body += `<rect x="794" y="${s.y}" width="296" height="44" rx="8" fill="#ffffff" stroke="#cbd5e1"/>`
    body += txt(806, s.y + 19, s.t, { size: 12, weight: 700, fill: '#0f172a' })
    body += txt(806, s.y + 36, s.d, { size: 10.6, fill: '#475569' })
  })

  body += box(778, 286, 328, 108, { fill: '#eef2ff', stroke: '#a5b4fc', sw: 1.5, rx: 14 })
  body += pill(794, 300, 158, 22, 'REMOTE PEER AGENTS', '#4338ca', '#ffffff')
  body += txt(794, 344, '跨团队 / 跨框架专业 Agent（LangGraph / ADK）', { size: 12, weight: 700, fill: '#0f172a' })
  body += txt(794, 368, '以独立租户与鉴权边界交付结构化 Artifact', { size: 11.2, fill: '#475569' })

  // Arrows
  body += arrow(294, 184, 350, 184, { color: '#0f766e', sw: 2.2 })
  body += arrow(720, 184, 776, 184, { color: '#0f766e', sw: 2.2 })
  body += arrow(294, 340, 350, 340, { color: '#4338ca', marker: 'arr-blue', sw: 2.2 })
  body += arrow(720, 340, 776, 340, { color: '#4338ca', marker: 'arr-blue', sw: 2.2 })

  // Bottom security guardrail strip
  body += box(34, 414, 1072, 50, { fill: '#fffbeb', stroke: '#fcd34d', rx: 11 })
  body += pill(50, 428, 130, 22, '安全边界铁律', '#b45309', '#ffffff')
  body += txt(196, 444, 'MCP 负责垂直接入工具与数据，A2A 负责水平委派智能体；两者均须配合企业 Tool Gateway 完成 aud 验签、幂等键与人工审批。', { size: 12, weight: 600, fill: '#78350f' })

  return wrapSvg(
    1140,
    484,
    'MCP + A2A 双协议协同架构（2025-2026 生产蓝图）',
    '垂直工具标准化（MCP Streamable HTTP / OAuth 2.1 / Elicitation）与水平多 Agent 协作（A2A Agent Card / Task）分层解耦',
    body
  )
}

// 8. Inference PD Disaggregation + Distributed KV Cache (vLLM V1 / SGLang / Mooncake / LMCache)
function buildInferencePdDisagg() {
  let body = ''
  // Incoming router
  body += box(34, 104, 218, 250, { fill: '#f0fdfa', stroke: '#5eead4', sw: 1.6, rx: 14 })
  body += pill(50, 120, 140, 22, 'GLOBAL ROUTER', '#0f766e', '#ffffff')
  body += txt(50, 164, '缓存感知路由层', { size: 14.5, weight: 700, fill: '#0f172a' })
  body += txt(50, 186, 'Radix Tree / 前缀哈希', { size: 11.5, fill: '#0f766e', mono: true })
  const rItems = [
    '1. 命中热前缀 -> 直达节点',
    '2. 核算 TTFT / TPOT SLO',
    '3. 长输入剥离至 Prefill 池',
    '4. 过载准入与优先级排队'
  ]
  rItems.forEach((it, i) => {
    body += txt(50, 218 + i * 28, it, { size: 11.6, fill: '#334155', weight: 500 })
  })

  // Prefill Pool
  body += box(298, 104, 266, 174, { fill: '#fffbeb', stroke: '#fcd34d', sw: 1.8, rx: 14 })
  body += pill(314, 118, 146, 22, 'PREFILL GPU POOL', '#b45309', '#ffffff')
  body += txt(314, 160, '计算密集（Compute-Bound）', { size: 13.5, weight: 700, fill: '#0f172a' })
  body += txt(314, 184, 'Chunked Prefill 并行编码 Prompt', { size: 11.6, fill: '#334155' })
  body += txt(314, 206, '高 Tensor Core 利用率（MFU）', { size: 11.6, fill: '#334155' })
  body += txt(314, 228, '隔离长上下文，不阻塞在线 Decode', { size: 11.6, fill: '#334155' })
  body += txt(314, 258, '决定指标：TTFT (Time-to-First-Token)', { size: 11, weight: 700, fill: '#b45309', mono: true })

  // RDMA KV Transfer Plane
  body += box(610, 104, 208, 174, { fill: '#eef2ff', stroke: '#a5b4fc', sw: 1.8, rx: 14 })
  body += pill(626, 118, 152, 22, 'ZERO-COPY KV', '#4338ca', '#ffffff')
  body += txt(626, 160, '高速 KV 搬运平面', { size: 13.5, weight: 700, fill: '#0f172a' })
  body += txt(626, 184, 'Mooncake Transfer Engine', { size: 11.2, weight: 700, fill: '#4338ca', mono: true })
  body += txt(626, 204, 'LMCache / NIXL Connector', { size: 11.2, weight: 700, fill: '#4338ca', mono: true })
  body += txt(626, 228, 'NVLink / InfiniBand RDMA', { size: 11.2, fill: '#334155' })
  body += txt(626, 250, '按层流水线发送，掩盖传输延迟', { size: 11, fill: '#475569' })

  // Decode Pool
  body += box(864, 104, 242, 174, { fill: '#e0f2fe', stroke: '#7dd3fc', sw: 1.8, rx: 14 })
  body += pill(880, 118, 146, 22, 'DECODE GPU POOL', '#0369a1', '#ffffff')
  body += txt(880, 160, '带宽密集（BW-Bound）', { size: 13.5, weight: 700, fill: '#0f172a' })
  body += txt(880, 184, 'Continuous Batching 逐 Token 生成', { size: 11.5, fill: '#334155' })
  body += txt(880, 206, '高并发大 Batch 摊薄权重读取', { size: 11.5, fill: '#334155' })
  body += txt(880, 228, 'FP8/FP4 量化 + 投机解码（MTP）', { size: 11.5, fill: '#334155' })
  body += txt(880, 258, '决定指标：TPOT / ITL / Goodput', { size: 11, weight: 700, fill: '#0369a1', mono: true })

  // Arrows top flow
  body += arrow(252, 190, 296, 190, { color: '#b45309', marker: 'arr-amber', sw: 2.2 })
  body += arrow(564, 190, 608, 190, { color: '#4338ca', marker: 'arr-blue', sw: 2.2 })
  body += arrow(818, 190, 862, 190, { color: '#0369a1', marker: 'arr-blue', sw: 2.2 })

  // Bottom: Hierarchical Distributed KV Store (Mooncake Store / LMCache)
  body += box(298, 306, 808, 142, { fill: '#f8fafc', stroke: '#94a3b8', sw: 1.5, rx: 14 })
  body += pill(316, 320, 220, 22, 'HIERARCHICAL KV STORAGE', '#334155', '#ffffff')
  body += txt(552, 336, '跨节点分级 KV 缓存池（vLLM V1 + SGLang RadixAttention + Mooncake / LMCache）', { size: 11.8, weight: 700, fill: '#0f172a' })

  const tiers = [
    { x: 316, w: 184, t: 'L1: GPU HBM', s: 'TB/s 级带宽 | 热前缀', bg: '#e6f4f1', bd: '#5eead4' },
    { x: 514, w: 184, t: 'L2: Host DRAM', s: '跨请求前缀卸载与复用', bg: '#e0f2fe', bd: '#7dd3fc' },
    { x: 712, w: 184, t: 'L3: Local NVMe', s: '超长文档 / 多轮历史冷存', bg: '#eef2ff', bd: '#a5b4fc' },
    { x: 910, w: 180, t: 'L4: Remote RDMA', s: '集群级共享 Mooncake Store', bg: '#fef3c7', bd: '#fcd34d' }
  ]
  tiers.forEach((tr) => {
    body += `<rect x="${tr.x}" y="356" width="${tr.w}" height="74" rx="10" fill="${tr.bg}" stroke="${tr.bd}" stroke-width="1.3"/>`
    body += txt(tr.x + tr.w / 2, 384, tr.t, { size: 12.2, weight: 700, fill: '#0f172a', anchor: 'middle', mono: true })
    body += txt(tr.x + tr.w / 2, 408, tr.s, { size: 10.8, fill: '#334155', anchor: 'middle' })
  })

  // Vertical dashed link from KV transfer to storage
  body += arrow(714, 278, 714, 304, { color: '#475569', marker: 'arr-slate', sw: 1.8, dash: '4 3' })

  // Bottom-left EPD note
  body += box(34, 372, 218, 76, { fill: '#f1f5f9', stroke: '#cbd5e1', rx: 12 })
  body += txt(50, 396, '多模态扩展：EPD 分离', { size: 12, weight: 700, fill: '#0f172a' })
  body += txt(50, 416, '独立 Encode 池跑 ViT 编码', { size: 11, fill: '#475569' })
  body += txt(50, 434, '进一步消除图文混排抖动', { size: 11, fill: '#475569' })

  return wrapSvg(
    1140,
    472,
    '现代 LLM 推理服务：PD 分离与分层分布式 KV 缓存架构',
    '基于 vLLM V1 / SGLang RadixAttention + Mooncake / LMCache 的高 Goodput 生产部署范式',
    body
  )
}

// 9. Modern Post-Training & Agentic RLVR Pipeline
function buildPostTrainingRlvr() {
  let body = ''
  const stages = [
    {
      x: 34, w: 196, badge: 'STAGE 1', title: 'Base 预训练基座',
      accent: '#475569', soft: '#f1f5f9', bd: '#cbd5e1',
      pts: ['万亿级高质量语料', 'Mid-training 长窗扩充', '具备世界知识与代码底座']
    },
    {
      x: 254, w: 196, badge: 'STAGE 2', title: 'SFT 冷启动',
      accent: '#0369a1', soft: '#e0f2fe', bd: '#7dd3fc',
      pts: ['少量高信噪比推理轨迹', '规范工具调用与输出格式', '建立基本指令遵循能力']
    },
    {
      x: 474, w: 196, badge: 'STAGE 3', title: '离线偏好 (DPO)',
      accent: '#0f766e', soft: '#e6f4f1', bd: '#5eead4',
      pts: ['Chosen / Rejected 偏好对', '无需独立 Reward Model', '快速收敛风格与安全底线']
    },
    {
      x: 694, w: 196, badge: 'STAGE 4', title: '在线 RLVR (GRPO)',
      accent: '#4338ca', soft: '#eef2ff', bd: '#a5b4fc',
      pts: ['组内相对优势（去 Critic）', 'DAPO 解耦裁剪 + 动态采样', '单测 / 数学确定性验证器']
    },
    {
      x: 914, w: 192, badge: 'STAGE 5', title: 'Agentic RL',
      accent: '#b45309', soft: '#fef3c7', bd: '#fcd34d',
      pts: ['多轮真实环境交互轨迹', '环境返回掩码屏蔽损失', '沙箱单测 + 过程 Rubric']
    }
  ]

  stages.forEach((s, i) => {
    body += box(s.x, 102, s.w, 224, { fill: '#ffffff', stroke: s.bd, sw: 1.7, rx: 14 })
    body += `<rect x="${s.x}" y="102" width="${s.w}" height="62" rx="14" fill="${s.soft}"/>`
    body += `<rect x="${s.x}" y="148" width="${s.w}" height="16" fill="${s.soft}"/>`
    body += pill(s.x + 12, 114, 72, 20, s.badge, s.accent, '#ffffff')
    body += txt(s.x + 14, 154, s.title, { size: 13.8, weight: 700, fill: '#0f172a' })
    s.pts.forEach((pt, j) => {
      const py = 194 + j * 40
      body += `<circle cx="${s.x + 18}" cy="${py - 4}" r="3" fill="${s.accent}"/>`
      body += txt(s.x + 28, py, pt, { size: 11.6, fill: '#334155', weight: 500 })
    })
    if (i < stages.length - 1) {
      body += arrow(s.x + s.w + 2, 214, stages[i + 1].x - 3, 214, { color: s.accent, sw: 2 })
    }
  })

  // Bottom verifier feedback loop
  body += box(34, 352, 1072, 92, { fill: '#f8fafc', stroke: '#94a3b8', sw: 1.4, rx: 14 })
  body += pill(50, 368, 198, 22, 'VERIFIER & ANTI-HACKING', '#4338ca', '#ffffff')
  body += txt(262, 384, '2025-2026 后训练稳定关键：用可验证环境信号替代脆弱打分，同时防范策略熵坍缩与长度失控', { size: 12.2, weight: 700, fill: '#0f172a' })
  const rules = [
    { x: 50, w: 332, t: 'Clip-Higher + Dynamic Sampling (DAPO)', d: '过滤全对/全错零梯度组，维持探索熵' },
    { x: 400, w: 332, t: 'Dr. GRPO 去长度偏差归一化', d: '消除错误答案越写越长的隐性奖励偏置' },
    { x: 750, w: 340, t: '隔离验证沙箱（Code / Math / Tool）', d: '只对模型生成 token 回传梯度，阻断 reward hacking' }
  ]
  rules.forEach((r) => {
    body += `<rect x="${r.x}" y="398" width="${r.w}" height="36" rx="8" fill="#ffffff" stroke="#cbd5e1"/>`
    body += txt(r.x + 12, 414, r.t, { size: 11, weight: 700, fill: '#0f172a', mono: true })
    body += txt(r.x + 12, 429, r.d, { size: 10.4, fill: '#475569' })
  })

  return wrapSvg(
    1140,
    468,
    '2025-2026 现代大模型后训练与 Agentic RLVR 流水线',
    '从静态模仿（SFT / DPO）走向可验证奖励强化学习（GRPO / DAPO / Dr. GRPO）与多轮环境交互训练',
    body
  )
}

// 10. Attention Architecture & KV Cache Comparison (MHA / GQA / MLA / NSA)
function buildAttentionMlaCompare() {
  let body = ''
  const cols = [
    {
      x: 34, w: 254, tag: 'MHA', name: '多头注意力（基准）',
      kvRatio: 'KV 占比：100%（1.0x）', accent: '#64748b', soft: '#f1f5f9', bd: '#cbd5e1',
      desc1: '每个 Q 头独立配 1 组 K/V 头',
      desc2: '结构直观但长上下文显存爆炸',
      desc3: '代表：GPT-3 / LLaMA-2 7B',
      bars: [1.0, 1.0, 1.0, 1.0]
    },
    {
      x: 306, w: 254, tag: 'GQA', name: '分组查询注意力（主流）',
      kvRatio: 'KV 占比：12.5%–25%', accent: '#0369a1', soft: '#e0f2fe', bd: '#7dd3fc',
      desc1: '每 4–8 个 Q 头共享 1 组 K/V',
      desc2: '显著降 KV 访存，质量近乎 MHA',
      desc3: '代表：Llama 3/4 / Qwen3',
      bars: [0.25, 0.25]
    },
    {
      x: 578, w: 254, tag: 'MLA', name: '多头潜注意力（低秩压缩）',
      kvRatio: 'KV 占比：约 5%–10%', accent: '#0f766e', soft: '#e6f4f1', bd: '#5eead4',
      desc1: '仅缓存压缩潜向量 c_KV + 解耦 RoPE',
      desc2: '推理时矩阵吸收，免显式解压 K/V',
      desc3: '代表：DeepSeek-V2 / V3 / R1',
      bars: [0.12]
    },
    {
      x: 850, w: 256, tag: 'NSA / 混合', name: '原生稀疏与线性混合',
      kvRatio: '计算量：亚二次 O(L)', accent: '#4338ca', soft: '#eef2ff', bd: '#a5b4fc',
      desc1: '压缩块 + 精选块 + 滑窗三路融合',
      desc2: '百万级长上下文端到端硬件加速',
      desc3: '代表：DeepSeek NSA / 混合线性架构',
      bars: [0.18, 0.08]
    }
  ]

  cols.forEach((c) => {
    body += box(c.x, 102, c.w, 336, { fill: '#ffffff', stroke: c.bd, sw: 1.7, rx: 14 })
    body += `<rect x="${c.x}" y="102" width="${c.w}" height="68" rx="14" fill="${c.soft}"/>`
    body += `<rect x="${c.x}" y="152" width="${c.w}" height="18" fill="${c.soft}"/>`
    body += pill(c.x + 14, 114, 86, 22, c.tag, c.accent, '#ffffff')
    body += txt(c.x + 14, 158, c.name, { size: 13.8, weight: 700, fill: '#0f172a' })

    // Visual KV cache footprint bars
    body += `<rect x="${c.x + 14}" y="184" width="${c.w - 28}" height="82" rx="10" fill="#f8fafc" stroke="#e2e8f0"/>`
    body += txt(c.x + 24, 204, c.kvRatio, { size: 11.4, weight: 700, fill: c.accent, mono: true })
    const maxW = c.w - 48
    c.bars.forEach((ratio, idx) => {
      const bw = Math.max(24, Math.round(maxW * ratio))
      body += `<rect x="${c.x + 24}" y="${216 + idx * 11}" width="${bw}" height="7" rx="3.5" fill="${c.accent}" opacity="${0.92 - idx * 0.14}"/>`
    })

    // Description lines
    body += txt(c.x + 16, 296, c.desc1, { size: 12, weight: 600, fill: '#0f172a' })
    body += txt(c.x + 16, 326, c.desc2, { size: 11.5, fill: '#334155' })
    body += `<rect x="${c.x + 14}" y="352" width="${c.w - 28}" height="68" rx="9" fill="${c.soft}" stroke="${c.bd}"/>`
    body += txt(c.x + 24, 378, '典型采用', { size: 10.6, weight: 700, fill: c.accent, mono: true })
    body += txt(c.x + 24, 402, c.desc3, { size: 11.5, weight: 600, fill: '#0f172a' })
  })

  return wrapSvg(
    1140,
    464,
    '注意力架构演进：MHA -> GQA -> MLA -> 原生稀疏（NSA）',
    '核心工程目标：在不牺牲长程推理精度的前提下，大幅压缩 Decode 阶段 KV Cache 显存占用与 HBM 带宽压力',
    body
  )
}

// 11. Context Engineering 4-Layer Architecture
function buildContextEngineering() {
  let body = ''
  // Top strip: Stable Prefix Cache Boundary
  body += box(34, 100, 1072, 92, { fill: '#f0fdfa', stroke: '#5eead4', sw: 1.7, rx: 14 })
  body += pill(50, 114, 214, 22, 'IMMUTABLE PREFIX ZONE', '#0f766e', '#ffffff')
  body += txt(278, 130, '稳定不可变前缀（最大化 Prompt / Prefix Cache 命中率，降低 50%–90% 输入成本与 TTFT）', { size: 12.2, weight: 700, fill: '#0f172a' })
  const prefixBlocks = [
    { x: 50, w: 320, t: '1. System Prompt 静态契约', d: '固定角色、安全红线、输出 Schema（严禁塞时间戳）' },
    { x: 386, w: 320, t: '2. 静态工具声明（Sorted Tools）', d: '稳定字典序工具定义，避免每轮抖动导致缓存失效' },
    { x: 722, w: 368, t: '3. 冻结领域知识 / Few-Shot 样例', d: '跨请求共享的高频规章、代码库总览与标准示例' }
  ]
  prefixBlocks.forEach((b) => {
    body += `<rect x="${b.x}" y="144" width="${b.w}" height="38" rx="8" fill="#ffffff" stroke="#99f6e4"/>`
    body += txt(b.x + 10, 160, b.t, { size: 11.2, weight: 700, fill: '#0f766e' })
    body += txt(b.x + 10, 175, b.d, { size: 10.2, fill: '#475569' })
  })

  // Middle 4 pillars: Write / Select / Compress / Isolate
  const pillars = [
    {
      x: 34, w: 254, code: 'WRITE 写入外存', accent: '#0f766e', soft: '#e6f4f1', bd: '#5eead4',
      items: ['超长工具输出落盘对象存储', '窗口内仅保留指针与摘要', '跨会话长期记忆写入外部库']
    },
    {
      x: 306, w: 254, code: 'SELECT 按需召回', accent: '#0369a1', soft: '#e0f2fe', bd: '#7dd3fc',
      items: ['Hybrid RAG + Rerank 精准注入', '动态筛选本步最小工具子集', '按租户 ACL 前置权限过滤']
    },
    {
      x: 578, w: 254, code: 'COMPRESS 滚动压缩', accent: '#4338ca', soft: '#eef2ff', bd: '#a5b4fc',
      items: ['结构化工作记忆替代原始对话', '保留关键决定、错误与文件路径', '触及预算水位自动触发 Compaction']
    },
    {
      x: 850, w: 256, code: 'ISOLATE 上下文隔离', accent: '#b45309', soft: '#fef3c7', bd: '#fcd34d',
      items: ['子 Agent 独立窗口探索，只回结论', '工具返回包裹不可信数据隔离栅栏', '多租户会话与缓存键严格隔离']
    }
  ]

  pillars.forEach((p) => {
    body += box(p.x, 222, p.w, 164, { fill: '#ffffff', stroke: p.bd, sw: 1.6, rx: 14 })
    body += pill(p.x + 14, 236, 146, 22, p.code, p.accent, '#ffffff')
    p.items.forEach((it, j) => {
      const iy = 286 + j * 34
      body += `<circle cx="${p.x + 20}" cy="${iy - 4}" r="3" fill="${p.accent}"/>`
      body += txt(p.x + 30, iy, it, { size: 11.6, fill: '#1e293b', weight: 500 })
    })
  })

  // Arrows from Prefix to 4 pillars
  body += arrow(570, 192, 570, 220, { color: '#0f766e', sw: 2 })

  // Bottom bar: Dynamic Runtime Budget
  body += box(34, 408, 1072, 54, { fill: '#f8fafc', stroke: '#cbd5e1', rx: 12 })
  body += pill(50, 424, 152, 22, 'TOKEN BUDGET GUARD', '#334155', '#ffffff')
  body += txt(216, 440, '经验红线：动态输入持续控制在模型有效上下文 40%–60% 以内，避免 Context Rot（注意力稀释与迷失中间）拖垮指令遵循率。', { size: 11.8, weight: 600, fill: '#0f172a' })

  return wrapSvg(
    1140,
    484,
    'Context Engineering 四大核心动作与前缀缓存边界',
    '从单轮提示词技巧升级为全生命周期上下文操作系统：Write / Select / Compress / Isolate',
    body
  )
}

const outputs = [
  ['mastery-roadmap-l1-l4.svg', buildMasteryRoadmap()],
  ['llm-app-stack.svg', buildAppStack()],
  ['hybrid-rag-pipeline.svg', buildHybridRag()],
  ['agent-harness-loop.svg', buildAgentHarness()],
  ['eval-release-gate.svg', buildEvalGate()],
  ['gateway-reliability-flow.svg', buildGatewayFlow()],
  ['mcp-a2a-architecture.svg', buildMcpA2aArch()],
  ['inference-pd-disaggregation.svg', buildInferencePdDisagg()],
  ['post-training-rlvr-pipeline.svg', buildPostTrainingRlvr()],
  ['attention-mla-gqa-compare.svg', buildAttentionMlaCompare()],
  ['context-engineering-layers.svg', buildContextEngineering()]
]

for (const [name, svg] of outputs) {
  const dest = path.join(outDir, name)
  fs.writeFileSync(dest, svg, 'utf-8')
  console.log(`Generated ${name} (${Buffer.byteLength(svg, 'utf-8')} bytes)`)
}
