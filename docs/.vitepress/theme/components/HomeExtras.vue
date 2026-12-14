<script setup lang="ts">
import { computed, nextTick, onMounted, onBeforeUnmount, ref, watch } from 'vue'
import { withBase } from 'vitepress'
import { data as siteStats } from '../../data/siteStats.data'
import { data as curriculum } from '../../data/curriculum.data'
import AnimatedStageFlow from './AnimatedStageFlow.vue'

const stats = computed(() => [
  { num: `${siteStats.totalDocs}`, label: '全站技术文档', sub: '含零破坏历史路由' },
  { num: `${curriculum.stages.length}`, label: '动态配置阶段', sub: '支持自由增删扩展' },
  { num: `${siteStats.labCount}`, label: '零依赖 Python 实验', sub: '50 项自动化单测' },
  { num: `${siteStats.totalCharsWan}万+`, label: '工程实践字数', sub: '构建期实时统计' }
])

const activeStageIdx = ref(0)
const activeRoleIdx = ref(0)
const showMountedShelf = ref(true)

const currentStage = computed(() => curriculum.stages[activeStageIdx.value] || curriculum.stages[0])
const currentRole = computed(() => curriculum.roles[activeRoleIdx.value] || curriculum.roles[0])

// Sliding indicator for stage tabs
const tabListEl = ref<HTMLElement | null>(null)
const tabEls = ref<HTMLElement[]>([])
const indicatorStyle = ref<{ transform: string; width: string; opacity: string }>({
  transform: 'translateX(0px)',
  width: '0px',
  opacity: '0'
})

function syncIndicator() {
  const el = tabEls.value[activeStageIdx.value]
  if (!el || !tabListEl.value) return
  const listRect = tabListEl.value.getBoundingClientRect()
  const rect = el.getBoundingClientRect()
  const left = rect.left - listRect.left + tabListEl.value.scrollLeft
  indicatorStyle.value = {
    transform: `translateX(${left}px)`,
    width: `${rect.width}px`,
    opacity: '1'
  }
}

// LocalStorage progress read per stage gate
const stageProgress = ref<Record<string, number>>({})
function readLocalProgress() {
  if (typeof window === 'undefined') return
  const map: Record<string, number> = {}
  const keyMap: Record<string, { key: string; total: number }> = {
    'l1-starter': { key: 'llmguide_checklist_l1-gate', total: 7 },
    'l2-foundation': { key: 'llmguide_checklist_l2-gate', total: 8 },
    'l3-advanced': { key: 'llmguide_checklist_l3-gate', total: 8 },
    'l4-mastery': { key: 'llmguide_checklist_l4-gate', total: 9 }
  }
  for (const [sid, cfg] of Object.entries(keyMap)) {
    try {
      const raw = window.localStorage.getItem(cfg.key)
      if (!raw) {
        map[sid] = 0
        continue
      }
      const parsed = JSON.parse(raw) as Record<string, boolean>
      const done = Object.values(parsed).filter(Boolean).length
      map[sid] = Math.min(100, Math.round((done / cfg.total) * 100))
    } catch {
      map[sid] = 0
    }
  }
  stageProgress.value = map
}

// Linear-style spotlight mouse tracking
function onCardPointerMove(e: MouseEvent) {
  const target = e.currentTarget as HTMLElement | null
  if (!target) return
  const rect = target.getBoundingClientRect()
  target.style.setProperty('--mx', `${e.clientX - rect.left}px`)
  target.style.setProperty('--my', `${e.clientY - rect.top}px`)
}

function selectStage(idx: number) {
  activeStageIdx.value = idx
}

watch(activeStageIdx, () => {
  nextTick(syncIndicator)
})

let resizeTimer = 0
function onResize() {
  window.clearTimeout(resizeTimer)
  resizeTimer = window.setTimeout(syncIndicator, 80)
}

onMounted(() => {
  readLocalProgress()
  nextTick(syncIndicator)
  window.addEventListener('resize', onResize, { passive: true })
})

onBeforeUnmount(() => {
  if (typeof window !== 'undefined') {
    window.removeEventListener('resize', onResize)
    window.clearTimeout(resizeTimer)
  }
})

const mountedDocs = computed(() => {
  const st = currentStage.value
  if (!st) return []
  return [...st.deepDives, ...st.playbooks]
})
</script>

<template>
  <div class="home-extras">
    <!-- 构建期实时统计 Bento 带 -->
    <section class="he-stats lg-reveal" aria-label="站点实时统计">
      <div
        v-for="(s, idx) in stats"
        :key="s.label"
        class="he-stat lg-spotlight"
        :style="{ '--stagger': `${idx * 65}ms` }"
        @mousemove="onCardPointerMove"
      >
        <div class="he-stat-num">{{ s.num }}</div>
        <div class="he-stat-label">{{ s.label }}</div>
        <div class="he-stat-sub">{{ s.sub }}</div>
      </div>
    </section>

    <!-- 动态声明式阶段学习图 -->
    <section class="he-block lg-reveal">
      <h2 class="he-section-title">{{ curriculum.title }}</h2>
      <p class="he-section-sub">{{ curriculum.subtitle }}</p>

      <AnimatedStageFlow
        :stages="curriculum.stages"
        :active-index="activeStageIdx"
        @select="selectStage"
      />

      <!-- 带滑动指示条的动态阶段 Tab -->
      <div ref="tabListEl" class="he-stage-tabs" role="tablist">
        <div class="he-tab-indicator" :style="indicatorStyle" aria-hidden="true" />
        <button
          v-for="(st, idx) in curriculum.stages"
          :key="st.id"
          :ref="(el) => { if (el) tabEls[idx] = el as HTMLElement }"
          type="button"
          role="tab"
          class="he-stage-tab"
          :class="{ active: activeStageIdx === idx }"
          :aria-selected="activeStageIdx === idx"
          @click="selectStage(idx)"
        >
          <span class="he-st-top">
            <span class="he-st-dot" :style="{ background: st.accent }" />
            <span class="he-st-code">{{ st.code }}</span>
            <span v-if="stageProgress[st.id]" class="he-st-pct">{{ stageProgress[st.id] }}%</span>
          </span>
          <span class="he-st-cycle">{{ st.name }} | {{ st.cycle }}</span>
        </button>
      </div>

      <!-- 阶段详情 Bento 面板 -->
      <Transition name="lg-panel-fade" mode="out-in">
        <div
          v-if="currentStage"
          :key="currentStage.id"
          class="he-stage-panel lg-spotlight"
          :style="{ '--stage-accent': currentStage.accent, '--stage-soft': currentStage.accentSoft }"
          @mousemove="onCardPointerMove"
        >
          <div class="he-sp-left">
            <div class="he-sp-kicker">
              <span class="he-sp-badge" :style="{ background: currentStage.accent }">{{ currentStage.code }}</span>
              <span>{{ currentStage.cycle }}</span>
              <span>{{ currentStage.deliverable }}</span>
            </div>
            <h3 class="he-sp-title">{{ currentStage.title }}</h3>
            <p class="he-sp-goal">{{ currentStage.goal }}</p>

            <div class="he-sp-tags">
              <span v-for="kw in currentStage.keywords" :key="kw" class="he-sp-tag">{{ kw }}</span>
            </div>

            <div class="he-sp-actions">
              <a
                v-if="currentStage.coreChapters.length"
                class="he-btn-primary"
                :href="withBase(currentStage.coreChapters[0].link)"
              >进入本阶段第 1 课 -></a>
              <a
                v-for="lb in currentStage.labs"
                :key="lb.link"
                class="he-btn-ghost"
                :href="withBase(lb.link)"
              >{{ lb.text }}</a>
            </div>
          </div>

          <div class="he-sp-right">
            <div class="he-sp-list-head">
              <span class="he-sp-list-title">核心主线章节（{{ currentStage.coreChapters.length }} 篇）</span>
              <a v-if="currentStage.gateLink" class="he-sp-gate" :href="withBase(currentStage.gateLink)">
                关卡自测 ->
              </a>
            </div>
            <ul class="he-sp-list">
              <li v-for="ch in currentStage.coreChapters" :key="ch.link">
                <a :href="withBase(ch.link)">
                  <span class="he-ch-title">{{ ch.shortTitle }}</span>
                  <span v-if="ch.readingTime" class="he-ch-meta">{{ ch.readingTime }}</span>
                </a>
              </li>
            </ul>
          </div>

          <!-- 动态挂载的历史深入专题与生产手册 -->
          <div v-if="mountedDocs.length" class="he-sp-mounted">
            <div class="he-sp-list-head">
              <span class="he-sp-list-title">
                本阶段自动挂载的专题深挖与手册（{{ mountedDocs.length }} 篇，由 Frontmatter 动态汇聚）
              </span>
              <button type="button" class="he-sp-toggle" @click="showMountedShelf = !showMountedShelf">
                {{ showMountedShelf ? '收起' : '展开全部' }}
              </button>
            </div>
            <div v-if="showMountedShelf" class="he-mounted-grid">
              <a
                v-for="doc in mountedDocs.slice(0, 12)"
                :key="doc.link"
                class="he-mounted-pill"
                :href="withBase(doc.link)"
              >
                <span class="he-mp-sec">{{ doc.section }}</span>
                <span class="he-mp-name">{{ doc.title }}</span>
              </a>
              <a
                v-if="mountedDocs.length > 12"
                class="he-mounted-pill he-mounted-more"
                :href="withBase('/learn/')"
              >
                + 查看其余 {{ mountedDocs.length - 12 }} 篇挂载专题 ->
              </a>
            </div>
          </div>
        </div>
      </Transition>
    </section>

    <!-- 按背景选起点 -->
    <section class="he-block lg-reveal">
      <h2 class="he-section-title">按你的工程背景选择最优起点</h2>
      <p class="he-section-sub">不同背景共享同一套动态知识图谱，差异仅在于入口位置与投入权重</p>

      <div class="he-role-pills" role="tablist">
        <button
          v-for="(r, idx) in curriculum.roles"
          :key="r.id"
          type="button"
          role="tab"
          class="he-role-pill"
          :class="{ active: activeRoleIdx === idx }"
          :aria-selected="activeRoleIdx === idx"
          @click="activeRoleIdx = idx"
        >
          {{ r.label }}
        </button>
      </div>

      <Transition name="lg-panel-fade" mode="out-in">
        <div
          v-if="currentRole"
          :key="currentRole.id"
          class="he-role-card lg-spotlight"
          @mousemove="onCardPointerMove"
        >
          <div class="he-role-top">
            <div>
              <h3>{{ currentRole.label }}</h3>
              <span class="he-role-cycle">建议周期：{{ currentRole.cycle }}</span>
            </div>
            <a class="he-btn-primary" :href="withBase(currentRole.start)">{{ currentRole.startText }} -></a>
          </div>
          <p class="he-role-summary">{{ currentRole.summary }}</p>
          <div class="he-role-focus">
            <div v-for="f in currentRole.focus" :key="f" class="he-focus-item">{{ f }}</div>
          </div>
        </div>
      </Transition>
    </section>

    <!-- 非对称 Bento 工程工具与必读枢纽 -->
    <section class="he-block lg-reveal">
      <h2 class="he-section-title">核心工程工具与必读枢纽</h2>
      <p class="he-section-sub">覆盖系统学习图、可运行实验、2026 求职赛道、统一术语表与一手论文入口</p>

      <div class="he-hub-grid">
        <div class="he-hub-card is-anchor lg-spotlight" @mousemove="onCardPointerMove">
          <div>
            <div class="he-hub-idx">01 / SYSTEMATIC GRAPH</div>
            <h3 class="he-hub-title">动态阶段学习总纲与全站知识地图</h3>
            <p class="he-hub-desc">按依赖顺序查看全部核心主线、阶段关卡自测、6 条职业学习路径与自动汇聚的深挖专题和生产手册，支持按阶段与角色一键筛选。</p>
          </div>
          <div class="he-hub-links">
            <a :href="withBase('/learn/')">阶段主线总纲 -></a>
            <a :href="withBase('/catalog')">全站知识地图 -></a>
            <a :href="withBase('/paths/')">6 条职业路径 -></a>
          </div>
        </div>

        <div class="he-hub-card is-labs lg-spotlight" @mousemove="onCardPointerMove">
          <div>
            <div class="he-hub-idx">02 / HANDS-ON LABS</div>
            <h3 class="he-hub-title">5 套零依赖 Python 动手实验</h3>
            <p class="he-hub-desc">从流式 API 计量、结构化评测门禁、手写 Hybrid RAG、Agent + MCP Server 到高可用容灾网关与 Judge 校准，全部附 50 项自动化单测。</p>
          </div>
          <div class="he-hub-links">
            <a :href="withBase('/labs/')">进入实验总览 -></a>
            <a :href="withBase('/labs/lab04-agent-mcp-loop')">Lab 04 Agent &amp; MCP -></a>
          </div>
        </div>

        <div class="he-hub-card is-third lg-spotlight" @mousemove="onCardPointerMove">
          <div>
            <div class="he-hub-idx">03 / INTERVIEW SPRINT</div>
            <h3 class="he-hub-title">2026 岗位能力地图与面试冲刺</h3>
            <p class="he-hub-desc">面向应用开发、Agent 工程、RAG &amp; Memory、Java AI 与 AI Infra 五条求职赛道的高频追问、手撕代码与线上排障手册。</p>
          </div>
          <div class="he-hub-links">
            <a :href="withBase('/interview/job-market-2026')">岗位地图 -></a>
            <a :href="withBase('/interview/high-frequency')">高频速记 -></a>
            <a :href="withBase('/interview/coding-problems')">手撕题解 -></a>
          </div>
        </div>

        <div class="he-hub-card is-third lg-spotlight" @mousemove="onCardPointerMove">
          <div>
            <div class="he-hub-idx">04 / ARCHITECTURE &amp; GLOSSARY</div>
            <h3 class="he-hub-title">统一术语表与架构决策记录</h3>
            <p class="he-hub-desc">厘清 Workflow vs Agent、Context vs Memory、Prefix Cache vs KV Cache 等高频混淆词，透明记录全站 6 份 ADR。</p>
          </div>
          <div class="he-hub-links">
            <a :href="withBase('/meta/glossary')">领域术语表 -></a>
            <a :href="withBase('/adr/')">ADR 决策录 -></a>
            <a :href="withBase('/reading-guide')">阅读分级 -></a>
          </div>
        </div>

        <div class="he-hub-card is-third lg-spotlight" @mousemove="onCardPointerMove">
          <div>
            <div class="he-hub-idx">05 / PRIMARY SOURCES</div>
            <h3 class="he-hub-title">一手论文阅读地图与精选资源</h3>
            <p class="he-hub-desc">从原始论文、官方实现与源码验证技术结论，联动 B 站高信噪比课程与 Anthropic / OpenAI / vLLM 一手工程指南。</p>
          </div>
          <div class="he-hub-links">
            <a :href="withBase('/advanced/primary-source-reading')">一手阅读图 -></a>
            <a :href="withBase('/interview/resources')">精选资源库 -></a>
          </div>
        </div>
      </div>
    </section>
  </div>
</template>
