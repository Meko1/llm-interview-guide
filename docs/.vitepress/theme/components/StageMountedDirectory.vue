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
  border-radius: var(--cd-radius);
  border: 1px solid var(--cd-steel);
  background: var(--cd-panel);
}
.lg-dir-bar {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  padding-bottom: 14px;
  border-bottom: 1px solid var(--cd-steel);
}
.lg-dir-filters {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.lg-dir-filters button {
  padding: 5px 12px;
  border-radius: var(--cd-radius);
  border: 1px solid var(--cd-steel);
  background: var(--cd-vacuum);
  color: var(--cd-text-2);
  font-family: var(--vp-font-family-base);
  font-size: 0.79rem;
  font-weight: 600;
  cursor: pointer;
  transition: border-color 0.15s ease, color 0.15s ease, background-color 0.15s ease;
}
.lg-dir-filters button:hover {
  border-color: var(--cd-steel-strong);
  color: var(--cd-text-1);
}
.lg-dir-filters button.active {
  background: var(--cd-yellow-soft);
  border-color: var(--cd-yellow);
  color: var(--cd-yellow);
}
.lg-dir-stage {
  margin-top: 20px;
}
.lg-dir-head {
  display: flex;
  align-items: center;
  gap: 10px;
  padding-bottom: 8px;
  border-bottom: 1px solid var(--cd-steel-strong);
  font-size: 0.94rem;
}
.lg-dir-count {
  margin-left: auto;
  font-family: var(--vp-font-family-mono);
  font-size: 0.76rem;
  font-variant-numeric: tabular-nums;
  color: var(--cd-text-3);
}
.lg-dir-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  column-gap: 24px;
}
@media (max-width: 720px) {
  .lg-dir-grid {
    grid-template-columns: 1fr;
  }
}
.lg-dir-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 9px 4px;
  border-bottom: 1px solid var(--cd-steel);
  text-decoration: none !important;
  color: var(--cd-text-1);
  font-size: 0.83rem;
  transition: color 0.15s ease, background-color 0.15s ease;
}
.lg-dir-item:hover {
  background: var(--cd-panel-alt);
  color: var(--cd-yellow);
}
.lg-dir-tag {
  font-family: var(--vp-font-family-base);
  font-size: 0.7rem;
  font-weight: 700;
  padding: 2px 6px;
  border-radius: 3px;
  background: var(--cd-cyan-soft);
  color: var(--cd-cyan);
  flex-shrink: 0;
}
.lg-dir-title {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
