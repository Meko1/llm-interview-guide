<script setup lang="ts">
import { computed } from 'vue'
import type { ResolvedStage } from '../../data/curriculum.shared'

const props = defineProps<{
  stages: ResolvedStage[]
  activeIndex: number
}>()

const emit = defineEmits<{
  (e: 'select', index: number): void
}>()

const nodeW = 224
const gap = 52
const padX = 28
const viewH = 158

const viewW = computed(() => {
  const n = Math.max(1, props.stages.length)
  return padX * 2 + n * nodeW + (n - 1) * gap
})

function nodeX(idx: number) {
  return padX + idx * (nodeW + gap)
}
</script>

<template>
  <div class="lg-flow-shell" role="region" aria-label="动态阶段学习流">
    <div class="lg-flow-head">
      <div class="lg-flow-kicker">DECLARATIVE LEARNING GRAPH</div>
      <div class="lg-flow-hint">点击任意阶段节点切换下方详情（由 curriculum.json 与 Frontmatter 自动生成）</div>
    </div>
    <svg
      class="lg-flow-svg"
      :viewBox="`0 0 ${viewW} ${viewH}`"
      preserveAspectRatio="xMidYMid meet"
      role="img"
      aria-label="动态学习阶段交互流程图"
    >
      <defs>
        <marker
          id="lg-flow-arrow"
          viewBox="0 0 10 10"
          refX="8.5"
          refY="5"
          markerWidth="6.5"
          markerHeight="6.5"
          orient="auto"
        >
          <path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="currentColor" />
        </marker>
      </defs>

      <!-- Animated connectors between dynamic stages -->
      <g v-for="(st, idx) in stages" :key="`edge-${st.id}`">
        <template v-if="idx < stages.length - 1">
          <line
            class="lg-edge-base"
            :x1="nodeX(idx) + nodeW + 4"
            :y1="78"
            :x2="nodeX(idx + 1) - 8"
            :y2="78"
            marker-end="url(#lg-flow-arrow)"
          />
          <line
            class="lg-edge-pulse"
            :x1="nodeX(idx) + nodeW + 4"
            :y1="78"
            :x2="nodeX(idx + 1) - 8"
            :y2="78"
            :style="{ stroke: st.accent }"
          />
        </template>
      </g>

      <!-- Dynamic Stage Nodes -->
      <g
        v-for="(st, idx) in stages"
        :key="st.id"
        class="lg-flow-node"
        :class="{ 'is-active': idx === activeIndex }"
        role="button"
        tabindex="0"
        @click="emit('select', idx)"
        @keydown.enter.prevent="emit('select', idx)"
        @keydown.space.prevent="emit('select', idx)"
      >
        <rect
          class="lg-node-card"
          :x="nodeX(idx)"
          y="18"
          :width="nodeW"
          height="120"
          rx="14"
          :style="idx === activeIndex ? { stroke: st.accent } : undefined"
        />
        <rect
          :x="nodeX(idx)"
          y="18"
          :width="nodeW"
          height="4"
          rx="2"
          :fill="st.accent"
          :opacity="idx === activeIndex ? 1 : 0.45"
        />

        <!-- Code badge -->
        <rect
          :x="nodeX(idx) + 14"
          y="34"
          width="74"
          height="22"
          rx="11"
          :fill="st.accent"
        />
        <text
          :x="nodeX(idx) + 51"
          y="49"
          text-anchor="middle"
          class="lg-node-code"
        >{{ st.code }}</text>

        <text
          :x="nodeX(idx) + nodeW - 14"
          y="49"
          text-anchor="end"
          class="lg-node-count"
        >{{ st.coreChapters.length }} 精讲 + {{ st.deepDives.length + st.playbooks.length }} 扩展</text>

        <text
          :x="nodeX(idx) + 14"
          y="82"
          class="lg-node-title"
        >{{ st.name }}</text>

        <text
          :x="nodeX(idx) + 14"
          y="104"
          class="lg-node-sub"
        >{{ st.deliverable }}</text>

        <text
          :x="nodeX(idx) + 14"
          y="124"
          class="lg-node-cycle"
        >{{ st.cycle }}</text>
      </g>
    </svg>
  </div>
</template>
