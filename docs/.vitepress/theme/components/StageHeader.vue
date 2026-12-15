<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useData, useRoute, withBase } from 'vitepress'
import { data as curriculum } from '../../data/curriculum.data'

interface PrereqItem {
  text?: string
  title?: string
  link: string
}

const { frontmatter } = useData()
const route = useRoute()

const autoReadMin = ref<number>(0)
const autoChars = ref<number>(0)

const SECTION_LABELS: Record<string, string> = {
  beginner: '新手入门',
  basics: '大模型基础原理',
  pretraining: '预训练工程',
  finetuning: '微调与对齐',
  prompt: 'Prompt 工程',
  rag: 'RAG 检索增强',
  agent: 'Agent 智能体',
  'claude-code': 'Claude Code 拆解',
  inference: '推理优化与部署',
  engineering: '工程应用与架构',
  evaluation: '模型评估',
  models: '经典与前沿模型',
  multimodal: '多模态专题',
  advanced: '前沿与深入原理',
  interview: '面试与生产手册',
  paths: '职业学习路径',
  adr: '架构决策记录',
  meta: '站点元信息',
  labs: '动手实验',
  learn: '系统学习主线'
}

const sectionLabel = computed(() => {
  const clean = route.path.replace(/^\/llm-interview-guide/, '').replace(/^\/+/, '')
  const top = clean.split('/')[0] || ''
  return SECTION_LABELS[top] || ''
})

const stageFromConfig = computed(() => {
  const sid = String(frontmatter.value?.stageId || '')
  return sid && curriculum.stageById[sid] ? curriculum.stageById[sid] : null
})

const hasFullHeader = computed(() => Boolean(frontmatter.value?.stage || stageFromConfig.value))
const isDocPage = computed(() => frontmatter.value?.layout !== 'home')

const stageMeta = computed(() => {
  if (stageFromConfig.value) {
    return {
      label: `${stageFromConfig.value.code} ${stageFromConfig.value.name}`,
      accent: stageFromConfig.value.accent,
      soft: stageFromConfig.value.accentSoft
    }
  }
  const s = String(frontmatter.value?.stage || '')
  if (s.startsWith('L1')) return { label: s, accent: '#3a5a7a', soft: 'rgba(58, 90, 122, 0.16)' }
  if (s.startsWith('L2')) return { label: s, accent: '#026c9e', soft: 'rgba(53, 208, 255, 0.14)' }
  if (s.startsWith('L3')) return { label: s, accent: '#a16207', soft: 'rgba(255, 210, 58, 0.16)' }
  if (s.startsWith('L4')) return { label: s, accent: '#dc2626', soft: 'rgba(255, 77, 77, 0.15)' }
  return { label: s || '动手实验', accent: '#3a5a7a', soft: 'rgba(58, 90, 122, 0.14)' }
})

const roleLabel = computed(() => {
  const r = String(frontmatter.value?.trackRole || '')
  if (r === 'core') return '核心主线'
  if (r === 'deep-dive') return '专题深挖'
  if (r === 'playbook') return '生产手册'
  if (r === 'reference') return '参考资料'
  return ''
})

const prereqs = computed<PrereqItem[]>(() => {
  const raw = frontmatter.value?.prerequisites
  return Array.isArray(raw) ? raw : []
})

const outcomes = computed<string[]>(() => {
  const raw = frontmatter.value?.outcomes
  return Array.isArray(raw) ? raw : []
})

const labLink = computed<{ text: string; link: string } | null>(() => {
  const raw = frontmatter.value?.lab
  if (raw && typeof raw === 'object' && raw.link) return raw
  return null
})

const displayReadingTime = computed(() => {
  if (frontmatter.value?.readingTime) return String(frontmatter.value.readingTime)
  if (autoReadMin.value > 0) return `约 ${autoReadMin.value} 分钟`
  return ''
})

const displayWordCount = computed(() => {
  if (autoChars.value < 200) return ''
  if (autoChars.value >= 1000) return `${(autoChars.value / 1000).toFixed(1)}k 字`
  return `${autoChars.value} 字`
})

function measureDocText() {
  if (typeof document === 'undefined') return
  nextTick(() => {
    const el = document.querySelector('.vp-doc')
    if (!el) return
    const text = (el.textContent || '').replace(/\s+/g, ' ').trim()
    const cjk = (text.match(/[\u4e00-\u9fff]/g) || []).length
    const latinWords = (text.replace(/[\u4e00-\u9fff]/g, ' ').match(/[A-Za-z0-9_]+/g) || []).length
    const total = cjk + latinWords
    autoChars.value = total
    autoReadMin.value = Math.max(2, Math.round(total / 420))
  })
}

onMounted(measureDocText)
watch(() => route.path, measureDocText)
</script>

<template>
  <div
    v-if="hasFullHeader"
    class="lg-stage-header"
    :style="{ '--sh-accent': stageMeta.accent, '--sh-soft': stageMeta.soft }"
  >
    <div class="lg-stage-top">
      <span class="lg-pill" :style="{ background: stageMeta.accent }">{{ stageMeta.label }}</span>
      <span v-if="roleLabel" class="lg-role-tag">{{ roleLabel }}</span>
      <span v-if="frontmatter.difficulty" class="lg-meta-chip">难度：{{ frontmatter.difficulty }}</span>
      <span v-if="displayReadingTime" class="lg-meta-chip">阅读：{{ displayReadingTime }}</span>
      <span v-if="displayWordCount" class="lg-meta-chip">{{ displayWordCount }}</span>
      <span v-if="frontmatter.updated" class="lg-meta-chip">校对：{{ frontmatter.updated }}</span>
      <a v-if="labLink" class="lg-lab-chip" :href="withBase(labLink.link)">
        实验：{{ labLink.text }} ->
      </a>
    </div>

    <div v-if="prereqs.length" class="lg-stage-row">
      <span class="lg-row-label">前置依赖</span>
      <div class="lg-row-links">
        <a
          v-for="p in prereqs"
          :key="p.link"
          class="lg-prereq-link"
          :href="withBase(p.link)"
        >{{ p.text || p.title || p.link }}</a>
      </div>
    </div>

    <div v-if="outcomes.length" class="lg-stage-outcomes">
      <div class="lg-row-label">本节学完可验证产出</div>
      <ul>
        <li v-for="o in outcomes" :key="o">{{ o }}</li>
      </ul>
    </div>
  </div>

  <div v-else-if="isDocPage && (sectionLabel || displayReadingTime)" class="lg-doc-strip">
    <span v-if="sectionLabel" class="lg-doc-strip-sec">{{ sectionLabel }}</span>
    <span v-if="displayWordCount" class="lg-meta-chip">{{ displayWordCount }}</span>
    <span v-if="displayReadingTime" class="lg-meta-chip">预计阅读 {{ displayReadingTime }}</span>
    <a class="lg-doc-strip-link" :href="withBase('/learn/')">系统主线目录 -></a>
  </div>
</template>
