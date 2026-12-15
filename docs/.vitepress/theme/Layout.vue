<script setup lang="ts">
import { nextTick, onMounted, watch } from 'vue'
import { useRoute } from 'vitepress'
import DefaultTheme from 'vitepress/theme'
import StageHeader from './components/StageHeader.vue'
import ReadingProgress from './components/ReadingProgress.vue'
import DiagramLightbox from './components/DiagramLightbox.vue'

const { Layout } = DefaultTheme
const route = useRoute()

function renderMath(retries = 12) {
  if (typeof window === 'undefined') return
  const fn = (window as unknown as { renderMathInElement?: (el: Element, opts: Record<string, unknown>) => void })
    .renderMathInElement
  if (!fn) {
    if (retries > 0) {
      window.setTimeout(() => renderMath(retries - 1), 150)
    }
    return
  }
  const target = document.querySelector('.vp-doc')
  if (!target) return
  try {
    fn(target, {
      delimiters: [
        { left: '$$', right: '$$', display: true },
        { left: '\\[', right: '\\]', display: true },
        { left: '\\(', right: '\\)', display: false },
        { left: '$', right: '$', display: false }
      ],
      ignoredTags: ['script', 'noscript', 'style', 'textarea', 'pre', 'code', 'option'],
      ignoredClasses: ['lg-calc', 'no-math', 'lg-checklist', 'cd-home'],
      throwOnError: false,
      strict: false
    })
  } catch {
    // Graceful fallback if malformed syntax appears
  }
}

function hydratePageEffects() {
  nextTick(() => {
    renderMath()
  })
}

onMounted(hydratePageEffects)
watch(() => route.path, hydratePageEffects)
</script>

<template>
  <ReadingProgress />
  <DiagramLightbox />
  <Layout>
    <template #doc-before>
      <StageHeader />
    </template>
  </Layout>
</template>
