<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

interface ChecklistItem {
  id: string
  text: string
  hint?: string
}

const props = defineProps<{
  storageKey: string
  title?: string
  subtitle?: string
  items: ChecklistItem[]
}>()

const checked = ref<Record<string, boolean>>({})

const fullKey = computed(() => `llmguide_checklist_${props.storageKey}`)

onMounted(() => {
  try {
    const raw = window.localStorage.getItem(fullKey.value)
    if (raw) {
      const parsed = JSON.parse(raw)
      if (parsed && typeof parsed === 'object') {
        checked.value = parsed
      }
    }
  } catch {
    // ignore storage errors in restricted browsing modes
  }
})

function persist() {
  try {
    window.localStorage.setItem(fullKey.value, JSON.stringify(checked.value))
  } catch {
    // ignore storage errors
  }
}

function toggle(id: string) {
  checked.value = {
    ...checked.value,
    [id]: !checked.value[id]
  }
  persist()
}

function resetAll() {
  checked.value = {}
  persist()
}

const doneCount = computed(() => props.items.filter((i) => Boolean(checked.value[i.id])).length)
const pct = computed(() => (props.items.length ? Math.round((doneCount.value / props.items.length) * 100) : 0))
</script>

<template>
  <div class="lg-checklist">
    <div class="lg-cl-head">
      <div>
        <div class="lg-cl-title">{{ title || '阶段关卡自测清单' }}</div>
        <div v-if="subtitle" class="lg-cl-sub">{{ subtitle }}</div>
      </div>
      <div class="lg-cl-stat">
        <span class="lg-cl-count">{{ doneCount }} / {{ items.length }} 已完成 ({{ pct }}%)</span>
        <button v-if="doneCount > 0" type="button" class="lg-cl-reset" @click="resetAll">重置</button>
      </div>
    </div>

    <div class="lg-cl-bar" role="progressbar" :aria-valuenow="pct" aria-valuemin="0" aria-valuemax="100">
      <div class="lg-cl-fill" :style="{ transform: `scaleX(${pct / 100})` }" />
    </div>

    <ul class="lg-cl-list">
      <li
        v-for="item in items"
        :key="item.id"
        class="lg-cl-item"
        :class="{ 'is-done': Boolean(checked[item.id]) }"
      >
        <label>
          <input
            type="checkbox"
            :checked="Boolean(checked[item.id])"
            @change="toggle(item.id)"
          />
          <span class="lg-cl-body">
            <span class="lg-cl-text">{{ item.text }}</span>
            <span v-if="item.hint" class="lg-cl-hint">{{ item.hint }}</span>
          </span>
        </label>
      </li>
    </ul>

    <div v-if="doneCount === items.length && items.length > 0" class="lg-cl-pass">
      本阶段全部验收项已勾选，建议进入对应实验代码修改至少一个参数并观察指标变化后再推进下一阶段。
    </div>
  </div>
</template>
