<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'

const activeSrc = ref('')
const activeAlt = ref('')

function openLightbox(src: string, alt: string) {
  activeSrc.value = src
  activeAlt.value = alt
  if (typeof document !== 'undefined') {
    document.body.style.overflow = 'hidden'
  }
}

function closeLightbox() {
  activeSrc.value = ''
  activeAlt.value = ''
  if (typeof document !== 'undefined') {
    document.body.style.overflow = ''
  }
}

function onDocClick(e: MouseEvent) {
  const target = e.target as HTMLElement | null
  if (!target || target.tagName !== 'IMG') return
  const img = target as HTMLImageElement
  if (!img.closest('.vp-doc')) return
  const src = img.getAttribute('src') || ''
  if (!src.includes('/diagrams/')) return
  e.preventDefault()
  openLightbox(img.currentSrc || src, img.getAttribute('alt') || '架构示意图')
}

function onKeydown(e: KeyboardEvent) {
  if (e.key === 'Escape' && activeSrc.value) {
    closeLightbox()
  }
}

onMounted(() => {
  if (typeof document === 'undefined') return
  document.addEventListener('click', onDocClick)
  document.addEventListener('keydown', onKeydown)
})

onBeforeUnmount(() => {
  if (typeof document === 'undefined') return
  document.removeEventListener('click', onDocClick)
  document.removeEventListener('keydown', onKeydown)
  document.body.style.overflow = ''
})
</script>

<template>
  <Teleport to="body">
    <Transition name="lg-lightbox-fade">
      <div
        v-if="activeSrc"
        class="lg-lightbox-backdrop"
        role="dialog"
        aria-modal="true"
        :aria-label="activeAlt"
        @click.self="closeLightbox"
      >
        <div class="lg-lightbox-card">
          <div class="lg-lightbox-bar">
            <span class="lg-lightbox-caption">{{ activeAlt }}</span>
            <button
              type="button"
              class="lg-lightbox-close"
              aria-label="关闭大图预览"
              @click="closeLightbox"
            >
              关闭 (Esc)
            </button>
          </div>
          <div class="lg-lightbox-stage">
            <img :src="activeSrc" :alt="activeAlt" class="lg-lightbox-img" />
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>
