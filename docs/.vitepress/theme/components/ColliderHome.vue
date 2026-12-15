<script setup lang="ts">
import { computed, ref } from 'vue'
import { withBase } from 'vitepress'
import { data as siteStats } from '../../data/siteStats.data'
import { data as curriculum } from '../../data/curriculum.data'
import ColliderStage, { type FocusMode } from './ColliderStage.vue'
import LlmCalculators from './LlmCalculators.vue'

// Default focus on L3 Advanced (or middle stage) to showcase rich track depth immediately
const activeStageIdx = ref(Math.min(2, Math.max(0, curriculum.stages.length - 1)))
const focusMode = ref<FocusMode>('stage')
const activeRoleIdx = ref(0)
const shelfRoleFilter = ref<'all' | 'deep-dive' | 'playbook'>('all')

const currentStage = computed(() => curriculum.stages[activeStageIdx.value] || curriculum.stages[0])
const currentRole = computed(() => curriculum.roles[activeRoleIdx.value] || curriculum.roles[0])

const totalMounted = computed(() =>
  curriculum.stages.reduce((acc, s) => acc + s.deepDives.length + s.playbooks.length, 0)
)
const totalPlaybooks = computed(() =>
  curriculum.stages.reduce((acc, s) => acc + s.playbooks.length, 0)
)

const filteredMountedDocs = computed(() => {
  const st = currentStage.value
  if (!st) return []
  if (shelfRoleFilter.value === 'deep-dive') return st.deepDives
  if (shelfRoleFilter.value === 'playbook') return st.playbooks
  return [...st.deepDives, ...st.playbooks]
})

function onSelectStage(idx: number) {
  activeStageIdx.value = idx
  focusMode.value = 'stage'
}

function onSelectMode(mode: FocusMode) {
  focusMode.value = mode
}

// Active Event Inspector payload (adapts dynamically to selected ring or cyan muon track)
const inspectorMeta = computed(() => {
  if (focusMode.value === 'interview') {
    return {
      code: 'MUON-INTERVIEW',
      badge: '面试与生产设计双轨',
      statRight: `${totalPlaybooks.value} 篇生产手册`,
      summary: '聚焦 2026 五大求职赛道的高频追问、手撕代码与行业 Copilot 系统设计，所有方案附可审计权衡边界。',
      rows: [
        { code: 'MAP', label: '2026 岗位能力地图（5 大求职赛道）', link: '/interview/job-market-2026', metric: '5 赛道' },
        { code: 'QNA', label: '高频面试题速记与核心追问链', link: '/interview/high-frequency', metric: '高频冲刺' },
        { code: 'COD', label: '手撕代码题解集（10 道可运行实现）', link: '/interview/coding-problems', metric: '10 题' },
        { code: 'OPS', label: '大模型应用线上排障手册', link: '/interview/application-troubleshooting-playbook', metric: '生产排障' }
      ],
      primaryLink: '/interview/job-market-2026',
      primaryText: '进入岗位能力地图',
      secondaryLink: '/catalog',
      secondaryText: '全站筛选目录'
    }
  }
  if (focusMode.value === 'labs') {
    return {
      code: 'TRACKER-LABS',
      badge: '零依赖 Python 3.11+ 实验栈',
      statRight: '50 / 50 单测 PASS',
      summary: '纯 Python 标准库实现，支持离线 --mock 模式一键跑通全部单测，亦可直连任意 OpenAI 兼容模型实测。',
      rows: [
        { code: 'L01', label: 'Lab 01: 流式 API、SSE 与六槽位 Prompt 契约', link: '/labs/lab01-api-and-prompt', metric: 'L1' },
        { code: 'L02', label: 'Lab 02: Schema 严格校验与 EDD 回归门禁', link: '/labs/lab02-structured-eval', metric: 'L2' },
        { code: 'L03', label: 'Lab 03: 从零手写 Hybrid RAG（BM25 + RRF + ACL）', link: '/labs/lab03-hybrid-rag', metric: 'L2-L3' },
        { code: 'L04', label: 'Lab 04: Agent 安全循环与 MCP Stdio Server', link: '/labs/lab04-agent-mcp-loop', metric: 'L3' }
      ],
      primaryLink: '/labs/',
      primaryText: '查看全部 5 套实验',
      secondaryLink: '/labs/lab05-production-gateway-eval',
      secondaryText: 'Lab 05 网关与校准'
    }
  }
  const st = currentStage.value
  const mounted = st.deepDives.length + st.playbooks.length
  return {
    code: `STAGE-${st.code}`,
    badge: `${st.name} / ${st.cycle}`,
    statRight: `${st.coreChapters.length} 主线 + ${mounted} 挂载`,
    summary: st.goal,
    rows: st.coreChapters.slice(0, 4).map((ch, idx) => ({
      code: `0${idx + 1}`,
      label: ch.shortTitle,
      link: ch.link,
      metric: ch.readingTime || st.code
    })),
    primaryLink: st.coreChapters[0]?.link || '/learn/',
    primaryText: `进入 ${st.code} 第 1 课`,
    secondaryLink: st.gateLink || '/learn/',
    secondaryText: '本阶段关卡自测'
  }
})

// Mini concentric radar ring radius for inspector preview
const miniActiveRadius = computed(() => {
  if (focusMode.value !== 'stage') return 42
  const n = Math.max(1, curriculum.stages.length)
  return 16 + Math.round((activeStageIdx.value / Math.max(1, n - 1)) * 26)
})

const indexColumns = [
  {
    head: '学习与实验',
    items: [
      { text: '动态阶段主线总纲', link: '/learn/', meta: `${curriculum.stages.length} 阶段` },
      { text: '5 套零依赖 Python 实验', link: '/labs/', meta: '50 单测' },
      { text: '6 条职业学习路径', link: '/paths/', meta: '按岗分流' },
      { text: '能力坐标定位图', link: '/capability-map', meta: '情境自查' }
    ]
  },
  {
    head: '面试与求职',
    items: [
      { text: '2026 岗位能力地图', link: '/interview/job-market-2026', meta: '5 赛道' },
      { text: '高频面试题速记', link: '/interview/high-frequency', meta: '速查' },
      { text: '手撕代码题解集', link: '/interview/coding-problems', meta: '10 题' },
      { text: '应用系统设计面试题', link: '/interview/application-system-design', meta: '架构' }
    ]
  },
  {
    head: '2026 前沿深挖',
    items: [
      { text: 'MCP 协议深入与 OAuth 2.1', link: '/agent/mcp', meta: 'L3' },
      { text: 'vLLM V1 / PD 分离 / Mooncake', link: '/inference/serving-frameworks', meta: 'L4' },
      { text: '一手资料阅读地图', link: '/advanced/primary-source-reading', meta: '一手源' },
      { text: '评测基准饱和与防污染', link: '/evaluation/benchmarks', meta: 'L4' }
    ]
  },
  {
    head: '全站检索与规范',
    items: [
      { text: '全站知识地图与筛选', link: '/catalog', meta: `${siteStats.totalDocs} 篇` },
      { text: '领域统一术语表', link: '/meta/glossary', meta: 'GLOSSARY' },
      { text: '架构决策记录（ADR）', link: '/adr/', meta: '6 份' },
      { text: '阅读与分级说明', link: '/reading-guide', meta: '口径' }
    ]
  }
]
</script>

<template>
  <div class="cd-home">
    <!-- VIEWPORT 1: Monumental Asymmetric Collider Split -->
    <section class="cd-hero-band" aria-label="LLMGuide 核心定位与交互探测器">
      <div class="cd-container cd-hero-grid">
        <!-- Left column: Headline, Actions, Live Active Event Inspector -->
        <div class="cd-hero-left">
          <h1 class="cd-display-title">
            <span class="cd-dt-primary">大模型应用开发</span>
            <span class="cd-dt-steel">全栈工程图谱</span>
          </h1>

          <p class="cd-hero-lead">
            从第一性原理到 2026 生产架构与面试通关：融合动态阶段主线、5 套零依赖 Python 实验与 {{ siteStats.totalDocs }} 篇生产专题手册。点选右侧探测环或粒子轨迹，即时切换知识切面。
          </p>

          <div class="cd-cta-row">
            <a class="cd-btn-primary" :href="withBase('/learn/')">
              <svg class="cd-btn-icon" viewBox="0 0 18 18" aria-hidden="true">
                <circle cx="9" cy="9" r="7" fill="none" stroke="currentColor" stroke-width="1.4" />
                <circle cx="9" cy="9" r="2.4" fill="currentColor" />
              </svg>
              <span>开始系统学习主线</span>
            </a>
            <a class="cd-btn-secondary" :href="withBase('/labs/')">
              <svg class="cd-btn-icon" viewBox="0 0 18 18" aria-hidden="true">
                <circle cx="9" cy="9" r="6.5" fill="none" stroke="currentColor" stroke-width="1.3" stroke-dasharray="3 2.5" />
                <circle cx="9" cy="9" r="1.8" fill="currentColor" />
              </svg>
              <span>运行 5 套 Python 实验</span>
            </a>
          </div>

          <!-- Active Event Inspector Panel (mirrors EVT-000742 telemetry structure) -->
          <div class="cd-inspector" aria-live="polite">
            <div class="cd-insp-bar">
              <span class="cd-insp-id">{{ inspectorMeta.code }}</span>
              <span class="cd-insp-sep">{{ inspectorMeta.badge }}</span>
              <span class="cd-insp-right">{{ inspectorMeta.statRight }}</span>
            </div>

            <div class="cd-insp-body">
              <div class="cd-insp-mini" aria-hidden="true">
                <svg viewBox="0 0 100 100" class="cd-mini-svg">
                  <circle cx="50" cy="50" r="42" class="cd-mini-ring" />
                  <circle cx="50" cy="50" r="32" class="cd-mini-ring" />
                  <circle cx="50" cy="50" r="22" class="cd-mini-ring" />
                  <circle cx="50" cy="50" r="12" class="cd-mini-ring" />
                  <circle
                    cx="50"
                    cy="50"
                    :r="miniActiveRadius"
                    :class="focusMode === 'stage' ? 'cd-mini-active-yellow' : 'cd-mini-active-cyan'"
                  />
                  <path
                    d="M 50 50 Q 68 34 78 20"
                    :class="focusMode === 'stage' ? 'cd-mini-arc-yellow' : 'cd-mini-arc-cyan'"
                  />
                  <circle cx="50" cy="50" r="2.5" fill="#ffd23a" />
                </svg>
                <div class="cd-mini-caption">
                  <span class="cd-status-dot" />
                  <span>{{ siteStats.totalDocs }} DOCS</span>
                </div>
              </div>

              <div class="cd-insp-table">
                <p class="cd-insp-summary">{{ inspectorMeta.summary }}</p>
                <ul class="cd-insp-rows">
                  <li v-for="row in inspectorMeta.rows" :key="row.link">
                    <a :href="withBase(row.link)" class="cd-insp-row-link">
                      <span class="cd-row-code">{{ row.code }}</span>
                      <span class="cd-row-label">{{ row.label }}</span>
                      <span class="cd-row-metric">{{ row.metric }}</span>
                    </a>
                  </li>
                </ul>
                <div class="cd-insp-foot">
                  <a :href="withBase(inspectorMeta.primaryLink)" class="cd-link-signal">
                    {{ inspectorMeta.primaryText }} ->
                  </a>
                  <a :href="withBase(inspectorMeta.secondaryLink)" class="cd-link-muted">
                    {{ inspectorMeta.secondaryText }} ->
                  </a>
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- Right column: Live Interactive Concentric Collider Display -->
        <div class="cd-hero-right">
          <ColliderStage
            :stages="curriculum.stages"
            :active-index="activeStageIdx"
            :focus-mode="focusMode"
            :total-docs="siteStats.totalDocs"
            :lab-count="siteStats.labCount"
            :total-playbooks="totalPlaybooks"
            @select-stage="onSelectStage"
            @select-mode="onSelectMode"
          />
        </div>
      </div>
    </section>

    <!-- FOLD 2: Dynamic Declarative Stage Curriculum & Mounted Vault Console -->
    <section class="cd-section-band">
      <div class="cd-container">
        <div class="cd-sec-head">
          <div>
            <h2 class="cd-sec-title">{{ curriculum.title }}</h2>
            <p class="cd-sec-desc">{{ curriculum.subtitle }}（当前聚合 {{ curriculum.stages.length }} 个动态阶段与 {{ totalMounted }} 篇挂载深挖/手册）</p>
          </div>
          <div class="cd-sec-telemetry">
            <span>{{ siteStats.totalCharsWan }}万+ 字工程正文</span>
            <span>{{ siteStats.labCount }} 套实验 / 50 单测</span>
          </div>
        </div>

        <!-- Stage Selector Rail -->
        <div class="cd-stage-rail" role="tablist" aria-label="动态学习阶段切换">
          <button
            v-for="(st, idx) in curriculum.stages"
            :key="st.id"
            type="button"
            role="tab"
            class="cd-rail-tab"
            :class="{ 'is-active': activeStageIdx === idx }"
            :aria-selected="activeStageIdx === idx"
            @click="onSelectStage(idx)"
          >
            <span class="cd-rt-code">{{ st.code }}</span>
            <span class="cd-rt-name">{{ st.name }}</span>
            <span class="cd-rt-meta">{{ st.coreChapters.length + st.deepDives.length + st.playbooks.length }} 篇</span>
          </button>
        </div>

        <!-- Split Curriculum Console -->
        <div v-if="currentStage" class="cd-console-grid">
          <!-- Left pane: Core track + Lab command -->
          <div class="cd-console-pane">
            <div class="cd-pane-head">
              <div>
                <h3 class="cd-pane-title">{{ currentStage.title }}</h3>
                <p class="cd-pane-sub">{{ currentStage.cycle }} / 交付物：{{ currentStage.deliverable }}</p>
              </div>
              <a v-if="currentStage.gateLink" :href="withBase(currentStage.gateLink)" class="cd-link-signal">
                关卡自测 ->
              </a>
            </div>

            <p class="cd-pane-goal">{{ currentStage.goal }}</p>

            <ul class="cd-ledger-list">
              <li v-for="(ch, i) in currentStage.coreChapters" :key="ch.link">
                <a :href="withBase(ch.link)" class="cd-ledger-link">
                  <span class="cd-ll-idx">0{{ i + 1 }}</span>
                  <span class="cd-ll-title">{{ ch.shortTitle }}</span>
                  <span class="cd-ll-meta">{{ ch.readingTime || '核心主线' }}</span>
                </a>
              </li>
            </ul>

            <div class="cd-pane-actions">
              <a
                v-if="currentStage.coreChapters.length"
                :href="withBase(currentStage.coreChapters[0].link)"
                class="cd-btn-primary cd-btn-sm"
              >
                进入本阶段第 1 课 ->
              </a>
              <a
                v-for="lb in currentStage.labs"
                :key="lb.link"
                :href="withBase(lb.link)"
                class="cd-btn-secondary cd-btn-sm"
              >
                {{ lb.text }}
              </a>
            </div>
          </div>

          <!-- Right pane: Dynamically mounted Deep-dives & Playbooks -->
          <div class="cd-console-pane cd-console-pane-right">
            <div class="cd-pane-head">
              <div>
                <h3 class="cd-pane-title">自动挂载的深挖专题与生产手册</h3>
                <p class="cd-pane-sub">由 Frontmatter `stageId` 构建期实时汇聚，支持按角色过滤</p>
              </div>
              <div class="cd-filter-bar" role="group" aria-label="按文档类型筛选">
                <button
                  type="button"
                  class="cd-filter-btn"
                  :class="{ 'is-active': shelfRoleFilter === 'all' }"
                  @click="shelfRoleFilter = 'all'"
                >
                  全部 ({{ currentStage.deepDives.length + currentStage.playbooks.length }})
                </button>
                <button
                  type="button"
                  class="cd-filter-btn"
                  :class="{ 'is-active': shelfRoleFilter === 'deep-dive' }"
                  @click="shelfRoleFilter = 'deep-dive'"
                >
                  专题深挖 ({{ currentStage.deepDives.length }})
                </button>
                <button
                  type="button"
                  class="cd-filter-btn"
                  :class="{ 'is-active': shelfRoleFilter === 'playbook' }"
                  @click="shelfRoleFilter = 'playbook'"
                >
                  生产手册 ({{ currentStage.playbooks.length }})
                </button>
              </div>
            </div>

            <div class="cd-mounted-list">
              <a
                v-for="doc in filteredMountedDocs.slice(0, 14)"
                :key="doc.link"
                :href="withBase(doc.link)"
                class="cd-mounted-row"
              >
                <span class="cd-mr-sec">{{ doc.section }}</span>
                <span class="cd-mr-title">{{ doc.title }}</span>
              </a>
            </div>

            <div class="cd-pane-foot">
              <span class="cd-pane-sub">
                显示 {{ Math.min(14, filteredMountedDocs.length) }} / {{ filteredMountedDocs.length }} 篇
              </span>
              <a :href="withBase('/learn/')" class="cd-link-signal">查看全量动态目录 -></a>
            </div>
          </div>
        </div>
      </div>
    </section>

    <!-- FOLD 3: Adaptive Engineer Role Trajectories -->
    <section class="cd-section-band">
      <div class="cd-container">
        <div class="cd-sec-head">
          <div>
            <h2 class="cd-sec-title">按工程背景切入最优轨道</h2>
            <p class="cd-sec-desc">不同背景共用同一套 {{ siteStats.totalDocs }} 篇底层知识图谱，差异仅在于入口位置与实验权重</p>
          </div>
          <a :href="withBase('/paths/')" class="cd-link-signal">查看全部 6 条职业路径 -></a>
        </div>

        <div class="cd-role-rail" role="tablist" aria-label="按背景选择学习起点">
          <button
            v-for="(r, idx) in curriculum.roles"
            :key="r.id"
            type="button"
            role="tab"
            class="cd-role-btn"
            :class="{ 'is-active': activeRoleIdx === idx }"
            :aria-selected="activeRoleIdx === idx"
            @click="activeRoleIdx = idx"
          >
            <span class="cd-role-dot" />
            <span>{{ r.label }}</span>
          </button>
        </div>

        <div v-if="currentRole" class="cd-role-console">
          <div class="cd-rc-left">
            <h3 class="cd-rc-title">{{ currentRole.label }}</h3>
            <p class="cd-rc-meta">建议周期 / {{ currentRole.cycle }}</p>
            <p class="cd-rc-summary">{{ currentRole.summary }}</p>
            <a :href="withBase(currentRole.start)" class="cd-btn-primary cd-btn-sm">
              {{ currentRole.startText }} ->
            </a>
          </div>
          <div class="cd-rc-right">
            <div v-for="(item, idx) in currentRole.focus" :key="item" class="cd-rc-step">
              <span class="cd-rc-num">0{{ idx + 1 }}</span>
              <span class="cd-rc-text">{{ item }}</span>
            </div>
          </div>
        </div>
      </div>
    </section>

    <!-- FOLD 4: Live Interactive Engineering Calculator Console -->
    <section class="cd-section-band">
      <div class="cd-container">
        <div class="cd-sec-head">
          <div>
            <h2 class="cd-sec-title">在线工程量化估算台</h2>
            <p class="cd-sec-desc">直接拖动参数，实时验算上下文窗口占用、前缀缓存省钱比例、Agent 复合成功率（p^n）与 KV Cache 显存账本</p>
          </div>
          <a :href="withBase('/inference/kv-cache')" class="cd-link-signal">深入 KV Cache 推导 -></a>
        </div>
        <LlmCalculators default-tab="compound" />
      </div>
    </section>

    <!-- FOLD 5: Borderless Horizontal-Hairline Full-Site Index Ledger -->
    <section class="cd-section-band cd-index-band">
      <div class="cd-container">
        <div class="cd-sec-head">
          <div>
            <h2 class="cd-sec-title">全站索引总账</h2>
            <p class="cd-sec-desc">{{ siteStats.totalDocs }} 篇站内路由零死链直达，覆盖入门原理、工程实验、2026 前沿深挖与面试系统设计</p>
          </div>
          <a href="https://github.com/Meko1/llm-interview-guide" target="_blank" rel="noreferrer" class="cd-link-muted">
            MIT 开源仓库（GitHub）->
          </a>
        </div>

        <div class="cd-index-grid">
          <div v-for="col in indexColumns" :key="col.head" class="cd-index-col">
            <h3 class="cd-ic-head">{{ col.head }}</h3>
            <ul class="cd-ic-list">
              <li v-for="item in col.items" :key="item.link">
                <a :href="withBase(item.link)" class="cd-ic-link">
                  <span>{{ item.text }}</span>
                  <span class="cd-ic-meta">{{ item.meta }}</span>
                </a>
              </li>
            </ul>
          </div>
        </div>
      </div>
    </section>
  </div>
</template>
