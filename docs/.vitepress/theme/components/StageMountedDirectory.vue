<script setup lang="ts">
import { computed, ref } from 'vue'
import { withBase } from 'vitepress'
import { data as curriculum } from '../../data/curriculum.data'

const filterRole = ref<'all' | 'core' | 'deep-dive' | 'playbook'>('all')

const filteredStages = computed(() =>
  curriculum.stages.map((st) => {
    const items = [
      ...(filterRole.value === 'all' || filterRole.value === 'core' ? st.coreChapters : []),
      ...(filterRole.value === 'all' || filterRole.value === 'deep-dive' ? st.deepDives : []),
      ...(filterRole.value === 'all' || filterRole.value === 'playbook' ? st.playbooks : [])
    ]
    return { ...st, items }
  })
)

function roleBadge(r: string) {
  if (r === 'core') return '核心主线'
  if (r === 'playbook') return '生产手册'
  return '专题深挖'
}
</script>

<template>
  <div class="lg-dir-wrap">
    <div class="lg-dir-bar">
      <span class="lg-row-label">动态阶段挂载总览（自动扫描 curriculum.json 与 Frontmatter）</span>
      <div class="lg-dir-filters" role="tablist">
        <button type="button" :class="{ active: filterRole === 'all' }" @click="filterRole = 'all'">全部</button>
        <button type="button" :class="{ active: filterRole === 'core' }" @click="filterRole = 'core'">核心主线</button>
        <button type="button" :class="{ active: filterRole === 'deep-dive' }" @click="filterRole = 'deep-dive'">专题深挖</button>
        <button type="button" :class="{ active: filterRole === 'playbook' }" @click="filterRole = 'playbook'">生产手册</button>
      </div>
    </div>

    <div v-for="st in filteredStages" :key="st.id" class="lg-dir-stage">
      <div class="lg-dir-head">
        <span class="lg-pill" :style="{ background: st.accent }">{{ st.code }}</span>
        <strong>{{ st.name }}</strong>
        <span class="lg-dir-count">{{ st.items.length }} 篇</span>
      </div>
      <div class="lg-dir-grid">
        <a v-for="it in st.items" :key="it.link" class="lg-dir-item" :href="withBase(it.link)">
          <span class="lg-dir-tag">{{ roleBadge(it.trackRole) }}</span>
          <span class="lg-dir-title">{{ it.title }}</span>
        </a>
      </div>
    </div>
  </div>
</template>

<style scoped>
.lg-dir-wrap {
  margin: 1.5rem 0;
  padding: 18px 20px;
  border-radius: 14px;
  border: 1px solid var(--lg-border-hairline);
  background: var(--lg-surface-card);
  box-shadow: var(--lg-shadow-card);
}
.lg-dir-bar {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  padding-bottom: 14px;
  border-bottom: 1px solid var(--lg-border-hairline);
}
.lg-dir-filters {
  display: flex;
  gap: 6px;
}
.lg-dir-filters button {
  padding: 4px 10px;
  border-radius: 7px;
  border: 1px solid var(--lg-border-hairline);
  background: var(--vp-c-bg-soft);
  color: var(--vp-c-text-2);
  font-size: 0.78rem;
  font-weight: 600;
  cursor: pointer;
}
.lg-dir-filters button.active {
  background: var(--vp-c-brand-1);
  border-color: var(--vp-c-brand-1);
  color: #ffffff;
}
.dark .lg-dir-filters button.active {
  color: #042f2e;
}
.lg-dir-stage {
  margin-top: 16px;
}
.lg-dir-head {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 10px;
  font-size: 0.92rem;
}
.lg-dir-count {
  margin-left: auto;
  font-family: var(--vp-font-family-mono);
  font-size: 0.76rem;
  color: var(--vp-c-text-3);
}
.lg-dir-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(235px, 1fr));
  gap: 8px;
}
.lg-dir-item {
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 7px 10px;
  border-radius: 8px;
  border: 1px solid var(--lg-border-hairline);
  background: var(--vp-c-bg-soft);
  text-decoration: none !important;
  color: var(--vp-c-text-1);
  font-size: 0.8rem;
}
.lg-dir-item:hover {
  border-color: var(--lg-border-hover);
  color: var(--vp-c-brand-1);
}
.lg-dir-tag {
  font-size: 0.68rem;
  font-weight: 700;
  padding: 1px 6px;
  border-radius: 4px;
  background: var(--vp-c-brand-soft);
  color: var(--vp-c-brand-1);
  flex-shrink: 0;
}
.lg-dir-title {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
