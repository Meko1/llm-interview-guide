<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, watch } from 'vue'
import { useRoute } from 'vitepress'
import DefaultTheme from 'vitepress/theme'
import HomeExtras from './components/HomeExtras.vue'
import StageHeader from './components/StageHeader.vue'
import ReadingProgress from './components/ReadingProgress.vue'
import DiagramLightbox from './components/DiagramLightbox.vue'

const { Layout } = DefaultTheme
const route = useRoute()

let revealObserver: IntersectionObserver | null = null
let featureCleanups: Array<() => void> = []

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
      ignoredClasses: ['lg-calc', 'no-math', 'lg-checklist'],
      throwOnError: false,
      strict: false
    })
  } catch {
    // Graceful fallback if malformed syntax appears
  }
}

function setupScrollReveals() {
  if (typeof window === 'undefined') return
  if (revealObserver) {
    revealObserver.disconnect()
    revealObserver = null
  }
  const nodes = Array.from(document.querySelectorAll('.lg-reveal, .VPFeatures .item'))
  if (!nodes.length) return

  const reduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches
  if (reduced || typeof IntersectionObserver === 'undefined') {
    nodes.forEach((n) => n.classList.add('is-visible'))
    return
  }

  revealObserver = new IntersectionObserver(
    (entries) => {
      for (const entry of entries) {
        if (entry.isIntersecting) {
          entry.target.classList.add('is-visible')
          revealObserver?.unobserve(entry.target)
        }
      }
    },
    { threshold: 0.08, rootMargin: '0px 0px -36px 0px' }
  )

  nodes.forEach((n, idx) => {
    if (n.classList.contains('item')) {
      ;(n as HTMLElement).style.setProperty('--stagger', `${(idx % 6) * 55}ms`)
    }
    revealObserver?.observe(n)
  })
}

function bindFeatureSpotlights() {
  if (typeof window === 'undefined') return
  featureCleanups.forEach((fn) => fn())
  featureCleanups = []

  const cards = Array.from(document.querySelectorAll<HTMLElement>('.VPFeature'))
  for (const card of cards) {
    const handler = (e: MouseEvent) => {
      const rect = card.getBoundingClientRect()
      card.style.setProperty('--mx', `${e.clientX - rect.left}px`)
      card.style.setProperty('--my', `${e.clientY - rect.top}px`)
    }
    card.addEventListener('mousemove', handler, { passive: true })
    featureCleanups.push(() => card.removeEventListener('mousemove', handler))
  }
}

function hydratePageEffects() {
  nextTick(() => {
    renderMath()
    setupScrollReveals()
    bindFeatureSpotlights()
  })
}

onMounted(hydratePageEffects)

onBeforeUnmount(() => {
  if (revealObserver) revealObserver.disconnect()
  featureCleanups.forEach((fn) => fn())
})

watch(() => route.path, hydratePageEffects)
</script>

<template>
  <ReadingProgress />
  <DiagramLightbox />
  <Layout>
    <template #home-features-after>
      <HomeExtras />
    </template>
    <template #doc-before>
      <StageHeader />
    </template>
  </Layout>
</template>
