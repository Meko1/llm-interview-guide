<script setup lang="ts">
import { computed, ref } from 'vue'
import type { ResolvedStage } from '../../data/curriculum.shared'

export type FocusMode = 'stage' | 'interview' | 'labs'

const props = defineProps<{
  stages: ResolvedStage[]
  activeIndex: number
  focusMode: FocusMode
  totalDocs: number
  labCount: number
  totalPlaybooks: number
}>()

const emit = defineEmits<{
  (e: 'select-stage', index: number): void
  (e: 'select-mode', mode: FocusMode): void
}>()

const hoveredIndex = ref<number | null>(null)
const tiltX = ref(0)
const tiltY = ref(0)

const cx = 304
const cy = 296

function polarArc(r1: number, r2: number, a1Deg: number, a2Deg: number): string {
  const a1 = (a1Deg * Math.PI) / 180
  const a2 = (a2Deg * Math.PI) / 180
  const large = Math.abs(a2Deg - a1Deg) > 180 ? 1 : 0
  const p1x = cx + r1 * Math.cos(a1)
  const p1y = cy + r1 * Math.sin(a1)
  const p2x = cx + r2 * Math.cos(a1)
  const p2y = cy + r2 * Math.sin(a1)
  const p3x = cx + r2 * Math.cos(a2)
  const p3y = cy + r2 * Math.sin(a2)
  const p4x = cx + r1 * Math.cos(a2)
  const p4y = cy + r1 * Math.sin(a2)
  return `M ${p1x.toFixed(1)} ${p1y.toFixed(1)} L ${p2x.toFixed(1)} ${p2y.toFixed(1)} A ${r2} ${r2} 0 ${large} 1 ${p3x.toFixed(1)} ${p3y.toFixed(1)} L ${p4x.toFixed(1)} ${p4y.toFixed(1)} A ${r1} ${r1} 0 ${large} 0 ${p1x.toFixed(1)} ${p1y.toFixed(1)} Z`
}

// Layered translucent steel detector structural bands (CERN silicon tracker / ECAL / HCAL shells)
const detectorBands = computed(() => [
  { d: polarArc(54, 72, -165, -25), cls: 'cd-steel-band-soft' },
  { d: polarArc(54, 72, 18, 160), cls: 'cd-steel-band-soft' },
  { d: polarArc(92, 114, -142, 48), cls: 'cd-steel-band-mid' },
  { d: polarArc(92, 114, 72, 198), cls: 'cd-steel-band-soft' },
  { d: polarArc(134, 158, -110, 66), cls: 'cd-steel-band-soft' },
  { d: polarArc(134, 158, 92, 226), cls: 'cd-steel-band-mid' },
  { d: polarArc(176, 202, -58, 72), cls: 'cd-steel-band-strong' },
  { d: polarArc(176, 202, 110, 265), cls: 'cd-steel-band-soft' }
])

// Fine magnetic-field shower particle curls emerging from the central token vertex
const showerTracks = computed(() => {
  const specs = [
    { a: -168, r: 108, bend: 36, kind: 'yellow' },
    { a: -134, r: 94, bend: -32, kind: 'yellow' },
    { a: -86, r: 122, bend: 44, kind: 'cyan' },
    { a: -38, r: 132, bend: -38, kind: 'yellow' },
    { a: 14, r: 118, bend: 42, kind: 'yellow' },
    { a: 62, r: 128, bend: -46, kind: 'cyan' },
    { a: 122, r: 114, bend: 38, kind: 'yellow' },
    { a: 176, r: 96, bend: -34, kind: 'yellow' },
    { a: 212, r: 134, bend: 48, kind: 'cyan' },
    { a: -16, r: 88, bend: 30, kind: 'yellow' }
  ]
  return specs.map((s, idx) => {
    const endRad = (s.a * Math.PI) / 180
    const ctrlRad = ((s.a + s.bend) * Math.PI) / 180
    const ex = cx + s.r * Math.cos(endRad)
    const ey = cy + s.r * Math.sin(endRad)
    const qx = cx + s.r * 0.66 * Math.cos(ctrlRad)
    const qy = cy + s.r * 0.66 * Math.sin(ctrlRad)
    return {
      id: idx,
      kind: s.kind,
      d: `M ${cx} ${cy} Q ${qx.toFixed(1)} ${qy.toFixed(1)} ${ex.toFixed(1)} ${ey.toFixed(1)}`
    }
  })
})

// Dynamic concentric stage rings derived from curriculum.stages (never hardcoded to 4)
const rings = computed(() => {
  const n = Math.max(1, props.stages.length)
  const minR = 82
  const maxR = 208
  const step = n > 1 ? (maxR - minR) / (n - 1) : 0
  const baseAngles = [-148, -108, 152, 108]
  return props.stages.map((st, i) => {
    const r = Math.round(minR + i * step)
    const totalCount = st.coreChapters.length + st.deepDives.length + st.playbooks.length
    const endAngleDeg = i < baseAngles.length ? baseAngles[i] : -160 + ((i * 53) % 140)
    const endRad = (endAngleDeg * Math.PI) / 180
    const ctrlRad = ((endAngleDeg - 34) * Math.PI) / 180
    const ex = cx + r * Math.cos(endRad)
    const ey = cy + r * Math.sin(endRad)
    const qx = cx + r * 0.64 * Math.cos(ctrlRad)
    const qy = cy + r * 0.64 * Math.sin(ctrlRad)
    const echoRad = ((endAngleDeg + 152) * Math.PI) / 180
    const echoCtrlRad = ((endAngleDeg + 116) * Math.PI) / 180
    const e2x = cx + r * 0.85 * Math.cos(echoRad)
    const e2y = cy + r * 0.85 * Math.sin(echoRad)
    const q2x = cx + r * 0.56 * Math.cos(echoCtrlRad)
    const q2y = cy + r * 0.56 * Math.sin(echoCtrlRad)
    return {
      index: i,
      stage: st,
      r,
      totalCount,
      ex: Number(ex.toFixed(1)),
      ey: Number(ey.toFixed(1)),
      trackPath: `M ${cx} ${cy} Q ${qx.toFixed(1)} ${qy.toFixed(1)} ${ex.toFixed(1)} ${ey.toFixed(1)}`,
      echoPath: `M ${cx} ${cy} Q ${q2x.toFixed(1)} ${q2y.toFixed(1)} ${e2x.toFixed(1)} ${e2y.toFixed(1)}`
    }
  })
})

// Radial degree ticks around outer detector frame
const ticks = computed(() => {
  const out: Array<{ x1: number; y1: number; x2: number; y2: number; major: boolean }> = []
  for (let deg = 0; deg < 360; deg += 5) {
    const rad = (deg * Math.PI) / 180
    const major = deg % 30 === 0
    const r1 = major ? 211 : 216
    const r2 = 222
    out.push({
      x1: Number((cx + r1 * Math.cos(rad)).toFixed(1)),
      y1: Number((cy + r1 * Math.sin(rad)).toFixed(1)),
      x2: Number((cx + r2 * Math.cos(rad)).toFixed(1)),
      y2: Number((cy + r2 * Math.sin(rad)).toFixed(1)),
      major
    })
  }
  return out
})

const spokes = computed(() =>
  [0, 30, 60, 90, 120, 150, 180, 210, 240, 270, 300, 330].map((deg) => {
    const rad = (deg * Math.PI) / 180
    return {
      x1: Number((cx + 30 * Math.cos(rad)).toFixed(1)),
      y1: Number((cy + 30 * Math.sin(rad)).toFixed(1)),
      x2: Number((cx + 220 * Math.cos(rad)).toFixed(1)),
      y2: Number((cy + 220 * Math.sin(rad)).toFixed(1))
    }
  })
)

// Segmented multi-cell red calorimeter energy stacks along right arc (-44 deg to +46 deg)
// Max outer radius capped at r = 274 (x_max = 304 + 274 = 578 -> 20px+ clear gap before leader dot at x=600)
const calorimeterCells = computed(() => {
  const stages = props.stages
  if (!stages.length) return []
  const maxCount = Math.max(
    1,
    ...stages.map((s) => s.coreChapters.length + s.deepDives.length + s.playbooks.length)
  )
  const slices = [
    { deg: -44, stageIdx: Math.min(3, stages.length - 1), boost: 1.0 },
    { deg: -31, stageIdx: Math.min(3, stages.length - 1), boost: 0.72 },
    { deg: -17, stageIdx: Math.min(2, stages.length - 1), boost: 0.94 },
    { deg: -4, stageIdx: Math.min(2, stages.length - 1), boost: 0.68 },
    { deg: 10, stageIdx: Math.min(1, stages.length - 1), boost: 0.86 },
    { deg: 22, stageIdx: Math.min(1, stages.length - 1), boost: 0.56 },
    { deg: 35, stageIdx: 0, boost: 0.78 },
    { deg: 47, stageIdx: 0, boost: 0.48 }
  ]

  const cells: Array<{ id: string; stageIdx: number; d: string; tier: number }> = []
  const halfSpan = 4.2
  const segH = 9.5
  const segGap = 2.8

  slices.forEach((sl, sIdx) => {
    const st = stages[sl.stageIdx]
    const count = st.coreChapters.length + st.deepDives.length + st.playbooks.length
    const norm = Math.max(0.32, (count / maxCount) * sl.boost)
    const segCount = Math.max(2, Math.min(4, Math.round(norm * 4)))
    for (let t = 0; t < segCount; t++) {
      const r1 = 228 + t * (segH + segGap)
      const r2 = r1 + segH
      cells.push({
        id: `${sIdx}-${t}`,
        stageIdx: sl.stageIdx,
        tier: t,
        d: polarArc(r1, r2, sl.deg - halfSpan, sl.deg + halfSpan)
      })
    }
  })
  return cells
})

const highlightIndex = computed(() => {
  if (hoveredIndex.value !== null) return hoveredIndex.value
  return props.focusMode === 'stage' ? props.activeIndex : -1
})

function isRingHighlighted(idx: number) {
  return highlightIndex.value === idx
}

function onPointerMove(e: MouseEvent) {
  const el = e.currentTarget as HTMLElement | null
  if (!el) return
  const rect = el.getBoundingClientRect()
  const nx = (e.clientX - rect.left) / rect.width - 0.5
  const ny = (e.clientY - rect.top) / rect.height - 0.5
  tiltX.value = Number((nx * 5).toFixed(2))
  tiltY.value = Number((ny * 5).toFixed(2))
}

function onPointerLeave() {
  tiltX.value = 0
  tiltY.value = 0
  hoveredIndex.value = null
}

const outerStage = computed(() => props.stages[props.stages.length - 1] || props.stages[0])
const midStage = computed(() => props.stages[Math.min(2, props.stages.length - 1)] || props.stages[0])
const outerCount = computed(() => {
  const s = outerStage.value
  return s ? s.coreChapters.length + s.deepDives.length + s.playbooks.length : 0
})
const midCount = computed(() => {
  const s = midStage.value
  return s ? s.coreChapters.length + s.deepDives.length + s.playbooks.length : 0
})

const outerKeywords = computed(() => outerStage.value?.keywords?.slice(0, 3).join(' / ') || '生产架构')
const midKeywords = computed(() => midStage.value?.keywords?.slice(0, 3).join(' / ') || '进阶体系')

const telemetryEntries = computed(() => [
  {
    id: 'interview',
    y: 52,
    xStart: 434,
    dotClass: 'is-cyan',
    title: '面试与系统设计',
    meta: `${props.totalPlaybooks} 篇手册 / 岗位地图`,
    active: props.focusMode === 'interview',
    onSelect: () => emit('select-mode', 'interview')
  },
  {
    id: 'outer',
    y: 158,
    xStart: 548,
    dotClass: 'is-red',
    title: outerStage.value ? outerStage.value.code : 'L4 精通',
    meta: `${outerCount.value} 篇 / ${outerKeywords.value}`,
    active: isRingHighlighted(props.stages.length - 1),
    onSelect: () => emit('select-stage', props.stages.length - 1)
  },
  {
    id: 'mid',
    y: 266,
    xStart: 576,
    dotClass: 'is-yellow',
    title: midStage.value ? midStage.value.code : 'L3 进阶',
    meta: `${midCount.value} 篇 / ${midKeywords.value}`,
    active: isRingHighlighted(Math.min(2, props.stages.length - 1)),
    onSelect: () => emit('select-stage', Math.min(2, props.stages.length - 1))
  },
  {
    id: 'labs',
    y: 382,
    xStart: 486,
    dotClass: 'is-cyan',
    title: 'Python 动手实验',
    meta: `${props.labCount} 套零依赖 / 50 单测`,
    active: props.focusMode === 'labs',
    onSelect: () => emit('select-mode', 'labs')
  },
  {
    id: 'base',
    y: 476,
    xStart: 470,
    dotClass: 'is-steel',
    title: '全站基座',
    meta: `${props.totalDocs} 路由 / 零死链构建`,
    active: isRingHighlighted(0),
    onSelect: () => emit('select-stage', 0)
  }
])
</script>

<template>
  <div
    class="cd-stage-wrap"
    role="region"
    aria-label="交互式同心知识探测器"
    @mousemove="onPointerMove"
    @mouseleave="onPointerLeave"
  >
    <svg
      class="cd-stage-svg"
      viewBox="0 0 792 584"
      preserveAspectRatio="xMidYMid meet"
      role="img"
      aria-label="LLMGuide 同心探测器学习图谱：点击任意探测环或轨迹切换对应阶段"
    >
      <defs>
        <radialGradient id="cd-core-glow" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stop-color="#ffd23a" stop-opacity="0.34" />
          <stop offset="45%" stop-color="#35d0ff" stop-opacity="0.12" />
          <stop offset="100%" stop-color="#050b12" stop-opacity="0" />
        </radialGradient>
      </defs>

      <!-- Structural concentric steel detector bands & vernier frame -->
      <g :style="{ transform: `translate(${tiltX * 0.35}px, ${tiltY * 0.35}px)` }" class="cd-parallax-layer">
        <circle :cx="cx" :cy="cy" r="276" class="cd-outer-halo" />
        <circle :cx="cx" :cy="cy" r="222" class="cd-frame-ring" />
        <circle :cx="cx" :cy="cy" r="228" class="cd-frame-ring-thin" />

        <!-- Layered translucent concentric detector shell bands -->
        <path
          v-for="(b, idx) in detectorBands"
          :key="`band-${idx}`"
          :d="b.d"
          :class="b.cls"
        />

        <!-- Sector spokes -->
        <line
          v-for="(sp, i) in spokes"
          :key="`sp-${i}`"
          :x1="sp.x1"
          :y1="sp.y1"
          :x2="sp.x2"
          :y2="sp.y2"
          class="cd-spoke"
        />

        <!-- Degree vernier ticks -->
        <line
          v-for="(tk, i) in ticks"
          :key="`tk-${i}`"
          :x1="tk.x1"
          :y1="tk.y1"
          :x2="tk.x2"
          :y2="tk.y2"
          :class="tk.major ? 'cd-tick-major' : 'cd-tick'"
        />
      </g>

      <!-- Main interactive concentric rings, dense shower & calorimeter -->
      <g :style="{ transform: `translate(${tiltX * 0.75}px, ${tiltY * 0.75}px)` }" class="cd-parallax-layer">
        <circle :cx="cx" :cy="cy" r="76" fill="url(#cd-core-glow)" />

        <!-- Dense inner magnetic-field collision shower -->
        <path
          v-for="sh in showerTracks"
          :key="`sh-${sh.id}`"
          :d="sh.d"
          :class="sh.kind === 'cyan' ? 'cd-shower-cyan' : 'cd-shower-yellow'"
        />

        <!-- Dynamic concentric stage rings -->
        <g
          v-for="rg in rings"
          :key="rg.stage.id"
          class="cd-ring-group"
          :class="{
            'is-active': isRingHighlighted(rg.index),
            'is-dimmed': highlightIndex !== -1 && !isRingHighlighted(rg.index)
          }"
          tabindex="0"
          role="button"
          :aria-label="`${rg.stage.code} ${rg.stage.name}，共 ${rg.totalCount} 篇文档`"
          @mouseenter="hoveredIndex = rg.index"
          @mouseleave="hoveredIndex = null"
          @click="emit('select-stage', rg.index)"
          @keydown.enter.prevent="emit('select-stage', rg.index)"
          @keydown.space.prevent="emit('select-stage', rg.index)"
        >
          <circle :cx="cx" :cy="cy" :r="rg.r" class="cd-ring-hit" />
          <circle :cx="cx" :cy="cy" :r="rg.r" class="cd-ring-line" />
          <circle
            v-if="isRingHighlighted(rg.index)"
            :cx="cx"
            :cy="cy"
            :r="rg.r + 5"
            class="cd-ring-orbit"
          />
          <path :d="rg.echoPath" class="cd-track-ghost" />
          <path :d="rg.trackPath" class="cd-track-yellow" />
          <circle :cx="rg.ex" :cy="rg.ey" :r="isRingHighlighted(rg.index) ? 5.5 : 3.6" class="cd-hit-dot" />
          <circle v-if="isRingHighlighted(rg.index)" :cx="rg.ex" :cy="rg.ey" r="11" class="cd-hit-halo" />

          <text
            :x="rg.ex + (rg.ex >= cx ? 12 : -12)"
            :y="rg.ey + 4"
            :text-anchor="rg.ex >= cx ? 'start' : 'end'"
            class="cd-ring-tag"
          >
            {{ rg.stage.code }}
          </text>
        </g>

        <!-- Stiff high-momentum cyan Muon rays -->
        <g
          class="cd-muon-group"
          :class="{ 'is-active': focusMode === 'interview', 'is-dimmed': focusMode === 'stage' && hoveredIndex !== null }"
          tabindex="0"
          role="button"
          aria-label="面试冲刺与系统设计双轨"
          @click="emit('select-mode', 'interview')"
          @keydown.enter.prevent="emit('select-mode', 'interview')"
        >
          <line :x1="cx" :y1="cy" x2="430" y2="52" class="cd-track-cyan" />
          <line :x1="cx" :y1="cy" x2="452" y2="70" class="cd-track-cyan cd-track-cyan-sub" />
          <circle cx="430" cy="52" r="4.2" class="cd-cyan-dot" />
          <circle cx="452" cy="70" r="3.4" class="cd-cyan-dot" />
        </g>

        <!-- Secondary cyan ray to Labs tracker -->
        <g
          class="cd-muon-group"
          :class="{ 'is-active': focusMode === 'labs' }"
          tabindex="0"
          role="button"
          aria-label="5 套零依赖 Python 动手实验"
          @click="emit('select-mode', 'labs')"
          @keydown.enter.prevent="emit('select-mode', 'labs')"
        >
          <path :d="`M ${cx} ${cy} Q 402 332 482 382`" class="cd-track-cyan-soft" />
          <circle cx="482" cy="382" r="4" class="cd-cyan-dot" />
        </g>

        <!-- Segmented multi-cell red calorimeter energy wedges -->
        <g aria-label="知识能量分布量能器">
          <path
            v-for="cell in calorimeterCells"
            :key="`cal-${cell.id}`"
            :d="cell.d"
            class="cd-cal-wedge"
            :class="{ 'is-hot': isRingHighlighted(cell.stageIdx) }"
            @mouseenter="hoveredIndex = cell.stageIdx"
            @mouseleave="hoveredIndex = null"
            @click="emit('select-stage', cell.stageIdx)"
          />
        </g>

        <!-- Central Beam Pipe Vertex -->
        <circle :cx="cx" :cy="cy" r="24" class="cd-beam-ring" />
        <circle :cx="cx" :cy="cy" r="5" class="cd-beam-core" />
        <text :x="cx" :y="cy + 40" text-anchor="middle" class="cd-beam-label">TOKEN VERTEX</text>
      </g>

      <!-- Desktop horizontal telemetry leaders (22px+ clearance past calorimeter x_max=578 -> dot at x=602) -->
      <g class="cd-callouts cd-callouts-desktop">
        <g
          v-for="entry in telemetryEntries"
          :key="entry.id"
          class="cd-callout"
          :class="{ 'is-active': entry.active }"
          tabindex="0"
          role="button"
          @click="entry.onSelect()"
          @keydown.enter.prevent="entry.onSelect()"
          @keydown.space.prevent="entry.onSelect()"
        >
          <rect x="596" :y="entry.y - 20" width="194" height="46" fill="transparent" />
          <line :x1="entry.xStart" :y1="entry.y" x2="602" :y2="entry.y" class="cd-leader" />
          <circle cx="602" :cy="entry.y" r="2.6" class="cd-leader-dot" :class="entry.dotClass" />
          <text x="612" :y="entry.y - 4" class="cd-co-title">{{ entry.title }}</text>
          <text x="612" :y="entry.y + 14" class="cd-co-meta">{{ entry.meta }}</text>
        </g>
      </g>
    </svg>

    <!-- Mobile (<768px) crisp HTML telemetry rows so labels stay readable instead of shrinking to 4.7px -->
    <div class="cd-mobile-telemetry" role="list" aria-label="探测器轨道快捷切换">
      <button
        v-for="entry in telemetryEntries"
        :key="`mob-${entry.id}`"
        type="button"
        class="cd-mob-row"
        :class="{ 'is-active': entry.active }"
        @click="entry.onSelect()"
      >
        <span class="cd-mob-dot" :class="entry.dotClass" />
        <span class="cd-mob-title">{{ entry.title }}</span>
        <span class="cd-mob-meta">{{ entry.meta }}</span>
      </button>
    </div>
  </div>
</template>
