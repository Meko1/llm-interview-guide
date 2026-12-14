import type { Theme } from 'vitepress'
import DefaultTheme from 'vitepress/theme'
import Layout from './Layout.vue'
import LearningChecklist from './components/LearningChecklist.vue'
import LlmCalculators from './components/LlmCalculators.vue'
import StageMountedDirectory from './components/StageMountedDirectory.vue'
import './custom.css'

export default {
  extends: DefaultTheme,
  Layout,
  enhanceApp({ app }) {
    app.component('LearningChecklist', LearningChecklist)
    app.component('LlmCalculators', LlmCalculators)
    app.component('StageMountedDirectory', StageMountedDirectory)
  }
} satisfies Theme
