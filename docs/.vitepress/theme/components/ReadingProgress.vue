<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useData, useRoute } from 'vitepress'

const { frontmatter } = useData()
const route = useRoute()
const progress = ref(0)
let rafId = 0

function updateProgress() {
  rafId = 0
  if (typeof window === 'undefined') return
  const doc = document.documentElement
  const scrollTop = window.scrollY || doc.scrollTop || 0
  const maxScroll = Math.max(1, doc.scrollHeight - window.innerHeight)
  progress.value = Math.min(1, Math.max(0, scrollTop / maxScroll))
}

function onScroll() {
  if (rafId) return
  rafId = window.requestAnimationFrame(updateProgress)
}

onMounted(() => {
  updateProgress()
  window.addEventListener('scroll', onScroll, { passive: true })
  window.addEventListener('resize', onScroll, { passive: true })
})

onBeforeUnmount(() => {
  if (typeof window !== 'undefined') {
    window.removeEventListener('scroll', onScroll)
    window.removeEventListener('resize', onScroll)
    if (rafId) window.cancelAnimationFrame(rafId)
  }
})

watch(
  () => route.path,
  () => {
    progress.value = 0
    if (typeof window !== 'undefined') {
      window.setTimeout(updateProgress, 120)
    }
  }
)
</script>

<template>
  <div
    v-if="frontmatter.layout !== 'home' && frontmatter.layout !== 'page'"
    class="lg-reading-bar"
    aria-hidden="true"
  >
    <div class="lg-reading-fill" :style="{ transform: `scaleX(${progress})` }" />
  </div>
</template>
