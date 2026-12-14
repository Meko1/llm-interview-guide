<script setup lang="ts">
import { computed } from 'vue'
import { useData, withBase } from 'vitepress'
import { data as curriculum } from '../../data/curriculum.data'

interface PrereqItem {
  text: string
  link: string
}

const { frontmatter } = useData()

const stageFromConfig = computed(() => {
  const sid = String(frontmatter.value?.stageId || '')
  return sid && curriculum.stageById[sid] ? curriculum.stageById[sid] : null
})

const hasHeader = computed(() => Boolean(frontmatter.value?.stage || stageFromConfig.value))

const stageMeta = computed(() => {
  if (stageFromConfig.value) {
    return {
      label: `${stageFromConfig.value.code} ${stageFromConfig.value.name}`,
      accent: stageFromConfig.value.accent,
      soft: stageFromConfig.value.accentSoft
    }
  }
  const s = String(frontmatter.value?.stage || '')
  if (s.startsWith('L1')) return { label: s, accent: '#0f766e', soft: 'rgba(15, 118, 110, 0.10)' }
  if (s.startsWith('L2')) return { label: s, accent: '#0369a1', soft: 'rgba(3, 105, 161, 0.10)' }
  if (s.startsWith('L3')) return { label: s, accent: '#4338ca', soft: 'rgba(67, 56, 202, 0.10)' }
  if (s.startsWith('L4')) return { label: s, accent: '#b45309', soft: 'rgba(180, 83, 9, 0.10)' }
  return { label: s || '动手实验', accent: '#334155', soft: 'rgba(51, 65, 85, 0.10)' }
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
</script>

<template>
  <div v-if="hasHeader" class="lg-stage-header" :style="{ '--sh-accent': stageMeta.accent, '--sh-soft': stageMeta.soft }">
    <div class="lg-stage-top">
      <span class="lg-pill" :style="{ background: stageMeta.accent }">{{ stageMeta.label }}</span>
      <span v-if="roleLabel" class="lg-role-tag">{{ roleLabel }}</span>
      <span v-if="frontmatter.difficulty" class="lg-meta-chip">难度：{{ frontmatter.difficulty }}</span>
      <span v-if="frontmatter.readingTime" class="lg-meta-chip">阅读：{{ frontmatter.readingTime }}</span>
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
        >{{ p.text }}</a>
      </div>
    </div>

    <div v-if="outcomes.length" class="lg-stage-outcomes">
      <div class="lg-row-label">本节学完可验证产出</div>
      <ul>
        <li v-for="o in outcomes" :key="o">{{ o }}</li>
      </ul>
    </div>
  </div>
</template>
