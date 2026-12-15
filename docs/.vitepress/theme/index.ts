import DefaultTheme from 'vitepress/theme'
import type { Theme } from 'vitepress'
import Layout from './Layout.vue'
import LlmCalculators from './components/LlmCalculators.vue'
import LearningChecklist from './components/LearningChecklist.vue'
import StageMountedDirectory from './components/StageMountedDirectory.vue'
import ColliderHome from './components/ColliderHome.vue'
import './custom.css'

export default {
  extends: DefaultTheme,
  Layout,
  enhanceApp({ app }) {
    app.component('LlmCalculators', LlmCalculators)
    app.component('LearningChecklist', LearningChecklist)
    app.component('StageMountedDirectory', StageMountedDirectory)
    app.component('ColliderHome', ColliderHome)
  }
} satisfies Theme
