<script setup lang="ts">
import { computed, ref } from 'vue'

const props = withDefaults(
  defineProps<{
    defaultTab?: 'context' | 'compound' | 'kvcache'
  }>(),
  { defaultTab: 'context' }
)

const activeTab = ref<'context' | 'compound' | 'kvcache'>(props.defaultTab)

// Tab 1: Context Budget & Prompt Caching
const windowSize = ref(128000)
const systemTokens = ref(3500)
const toolTokens = ref(4500)
const ragTokens = ref(12000)
const historyTokens = ref(8000)
const outputTokens = ref(1500)
const inputPricePerM = ref(2.0)
const outputPricePerM = ref(8.0)
const cacheDiscount = ref(0.85) // 85% discount on cached prefix
const cacheHitRate = ref(0.8)

const prefixTokens = computed(() => systemTokens.value + toolTokens.value)
const totalInputTokens = computed(() => prefixTokens.value + ragTokens.value + historyTokens.value)
const totalUsedTokens = computed(() => totalInputTokens.value + outputTokens.value)
const usedPct = computed(() => Math.min(100, (totalUsedTokens.value / Math.max(1, windowSize.value)) * 100))
const overflow = computed(() => totalUsedTokens.value > windowSize.value)

const costNoCache1k = computed(() => {
  const inp = (totalInputTokens.value / 1_000_000) * inputPricePerM.value
  const out = (outputTokens.value / 1_000_000) * outputPricePerM.value
  return (inp + out) * 1000
})

const costWithCache1k = computed(() => {
  const cachedPart = prefixTokens.value * cacheHitRate.value
  const uncachedInput = totalInputTokens.value - cachedPart
  const inp =
    (uncachedInput / 1_000_000) * inputPricePerM.value +
    (cachedPart / 1_000_000) * inputPricePerM.value * (1 - cacheDiscount.value)
  const out = (outputTokens.value / 1_000_000) * outputPricePerM.value
  return (inp + out) * 1000
})

const cacheSavingsPct = computed(() => {
  if (costNoCache1k.value <= 0) return 0
  return ((costNoCache1k.value - costWithCache1k.value) / costNoCache1k.value) * 100
})

// Tab 2: Agent Compound Error & pass@k vs pass^k
const stepAcc = ref(0.92)
const stepCount = ref(10)
const trialsK = ref(5)

const e2eSuccess = computed(() => Math.pow(stepAcc.value, stepCount.value))
const passAtK = computed(() => 1 - Math.pow(1 - e2eSuccess.value, trialsK.value))
const passPowK = computed(() => Math.pow(e2eSuccess.value, trialsK.value))
const stepNeededFor90 = computed(() => Math.pow(0.9, 1 / Math.max(1, stepCount.value)))

// Tab 3: KV Cache GPU Memory Calculator
const presets = [
  { name: '8B (GQA 8)', layers: 32, kvHeads: 8, headDim: 128 },
  { name: '32B (GQA 8)', layers: 64, kvHeads: 8, headDim: 128 },
  { name: '70B (GQA 8)', layers: 80, kvHeads: 8, headDim: 128 },
  { name: '70B (MHA 64)', layers: 80, kvHeads: 64, headDim: 128 }
]
const layers = ref(64)
const kvHeads = ref(8)
const headDim = ref(128)
const bytesPerElem = ref(2) // BF16=2, FP8=1, INT4=0.5
const seqLen = ref(16384)
const batchSize = ref(16)

function applyPreset(p: (typeof presets)[number]) {
  layers.value = p.layers
  kvHeads.value = p.kvHeads
  headDim.value = p.headDim
}

// bytes = 2 (K and V) * layers * kvHeads * headDim * seqLen * bytesPerElem
const kvPerReqGB = computed(
  () => (2 * layers.value * kvHeads.value * headDim.value * seqLen.value * bytesPerElem.value) / 1024 ** 3
)
const kvBatchGB = computed(() => kvPerReqGB.value * batchSize.value)
const kvPerTokenKB = computed(
  () => (2 * layers.value * kvHeads.value * headDim.value * bytesPerElem.value) / 1024
)

function segPct(val: number) {
  return Math.min(100, (val / Math.max(1, windowSize.value)) * 100).toFixed(2) + '%'
}
</script>

<template>
  <div class="lg-calc">
    <div class="lg-calc-tabs" role="tablist">
      <button
        type="button"
        role="tab"
        :aria-selected="activeTab === 'context'"
        :class="{ active: activeTab === 'context' }"
        @click="activeTab = 'context'"
      >
        上下文预算与缓存成本
      </button>
      <button
        type="button"
        role="tab"
        :aria-selected="activeTab === 'compound'"
        :class="{ active: activeTab === 'compound' }"
        @click="activeTab = 'compound'"
      >
        Agent 复合成功率 (p^n)
      </button>
      <button
        type="button"
        role="tab"
        :aria-selected="activeTab === 'kvcache'"
        :class="{ active: activeTab === 'kvcache' }"
        @click="activeTab = 'kvcache'"
      >
        KV Cache 显存账本
      </button>
    </div>

    <!-- Tab 1 -->
    <div v-if="activeTab === 'context'" class="lg-calc-body">
      <div class="lg-calc-grid">
        <label>
          <span>模型窗口 (tokens)</span>
          <select v-model.number="windowSize">
            <option :value="8192">8,192 (8K)</option>
            <option :value="32768">32,768 (32K)</option>
            <option :value="65536">65,536 (64K)</option>
            <option :value="128000">128,000 (128K)</option>
            <option :value="200000">200,000 (200K)</option>
            <option :value="1000000">1,000,000 (1M)</option>
          </select>
        </label>
        <label>
          <span>System 指令：{{ systemTokens.toLocaleString() }}</span>
          <input v-model.number="systemTokens" type="range" min="200" max="20000" step="100" />
        </label>
        <label>
          <span>工具 Schema：{{ toolTokens.toLocaleString() }}</span>
          <input v-model.number="toolTokens" type="range" min="0" max="30000" step="200" />
        </label>
        <label>
          <span>RAG 证据片段：{{ ragTokens.toLocaleString() }}</span>
          <input v-model.number="ragTokens" type="range" min="0" max="80000" step="500" />
        </label>
        <label>
          <span>多轮历史：{{ historyTokens.toLocaleString() }}</span>
          <input v-model.number="historyTokens" type="range" min="0" max="80000" step="500" />
        </label>
        <label>
          <span>预留输出：{{ outputTokens.toLocaleString() }}</span>
          <input v-model.number="outputTokens" type="range" min="200" max="16000" step="100" />
        </label>
        <label>
          <span>输入单价 ($ / 1M tokens)</span>
          <input v-model.number="inputPricePerM" type="number" min="0.05" max="100" step="0.1" />
        </label>
        <label>
          <span>输出单价 ($ / 1M tokens)</span>
          <input v-model.number="outputPricePerM" type="number" min="0.1" max="200" step="0.5" />
        </label>
        <label>
          <span>前缀缓存命中率：{{ Math.round(cacheHitRate * 100) }}%</span>
          <input v-model.number="cacheHitRate" type="range" min="0" max="1" step="0.05" />
        </label>
      </div>

      <div class="lg-stack-bar" :class="{ 'is-overflow': overflow }">
        <div class="seg seg-sys" :style="{ width: segPct(systemTokens) }" title="System" />
        <div class="seg seg-tool" :style="{ width: segPct(toolTokens) }" title="Tools" />
        <div class="seg seg-rag" :style="{ width: segPct(ragTokens) }" title="RAG" />
        <div class="seg seg-hist" :style="{ width: segPct(historyTokens) }" title="History" />
        <div class="seg seg-out" :style="{ width: segPct(outputTokens) }" title="Output" />
      </div>
      <div class="lg-legend">
        <span><i class="seg-sys" />System</span>
        <span><i class="seg-tool" />Tools (可缓存前缀)</span>
        <span><i class="seg-rag" />RAG 证据</span>
        <span><i class="seg-hist" />多轮历史</span>
        <span><i class="seg-out" />预留输出</span>
      </div>

      <div class="lg-kpi-row">
        <div class="lg-kpi">
          <div class="lg-kpi-val" :class="{ 'is-warn': overflow }">
            {{ totalUsedTokens.toLocaleString() }} ({{ usedPct.toFixed(1) }}%)
          </div>
          <div class="lg-kpi-lbl">{{ overflow ? '已超出模型窗口' : '单次总 Token 占用' }}</div>
        </div>
        <div class="lg-kpi">
          <div class="lg-kpi-val">${{ costNoCache1k.toFixed(2) }}</div>
          <div class="lg-kpi-lbl">无缓存 / 千次请求</div>
        </div>
        <div class="lg-kpi">
          <div class="lg-kpi-val is-good">${{ costWithCache1k.toFixed(2) }}</div>
          <div class="lg-kpi-lbl">启用前缀缓存 / 千次请求 (省 {{ cacheSavingsPct.toFixed(1) }}%)</div>
        </div>
      </div>
      <p class="lg-calc-note">
        注：按静态前缀（System + Tools = {{ prefixTokens.toLocaleString() }} tokens）享受 {{ Math.round(cacheDiscount * 100) }}% 缓存折扣估算。实际工程中请勿在前缀中插入随请求变化的时间戳或随机 ID，否则会破坏缓存命中。
      </p>
    </div>

    <!-- Tab 2 -->
    <div v-else-if="activeTab === 'compound'" class="lg-calc-body">
      <div class="lg-calc-grid">
        <label>
          <span>单步成功率 p：{{ (stepAcc * 100).toFixed(1) }}%</span>
          <input v-model.number="stepAcc" type="range" min="0.6" max="0.999" step="0.005" />
        </label>
        <label>
          <span>串行步数 n：{{ stepCount }} 步</span>
          <input v-model.number="stepCount" type="range" min="1" max="30" step="1" />
        </label>
        <label>
          <span>重复评测次数 k：{{ trialsK }} 次</span>
          <input v-model.number="trialsK" type="range" min="1" max="10" step="1" />
        </label>
      </div>

      <div class="lg-kpi-row">
        <div class="lg-kpi">
          <div class="lg-kpi-val" :class="e2eSuccess < 0.6 ? 'is-warn' : 'is-good'">
            {{ (e2eSuccess * 100).toFixed(1) }}%
          </div>
          <div class="lg-kpi-lbl">单次端到端成功率 (p^n)</div>
        </div>
        <div class="lg-kpi">
          <div class="lg-kpi-val">{{ (passAtK * 100).toFixed(1) }}%</div>
          <div class="lg-kpi-lbl">pass@{{ trialsK }}（至少成功 1 次）</div>
        </div>
        <div class="lg-kpi">
          <div class="lg-kpi-val" :class="passPowK < 0.5 ? 'is-warn' : 'is-good'">
            {{ (passPowK * 100).toFixed(1) }}%
          </div>
          <div class="lg-kpi-lbl">pass^{{ trialsK }}（连续 {{ trialsK }} 次全成功）</div>
        </div>
      </div>

      <div class="lg-calc-callout">
        要让 <strong>{{ stepCount }} 步</strong>串行链路达到 <strong>90%</strong> 端到端成功率，每一步的平均成功率必须达到
        <strong>{{ (stepNeededFor90 * 100).toFixed(2) }}%</strong>。工程上应通过缩短串行步数、把确定性环节改回普通代码、在关键节点加入校验与重试来对抗指数衰减。
      </div>
    </div>

    <!-- Tab 3 -->
    <div v-else class="lg-calc-body">
      <div class="lg-preset-row">
        <span class="lg-row-label">快速预设：</span>
        <button v-for="p in presets" :key="p.name" type="button" class="lg-preset-btn" @click="applyPreset(p)">
          {{ p.name }}
        </button>
      </div>
      <div class="lg-calc-grid">
        <label>
          <span>Transformer 层数 L：{{ layers }}</span>
          <input v-model.number="layers" type="range" min="12" max="128" step="2" />
        </label>
        <label>
          <span>KV 头数 (GQA/MHA)：{{ kvHeads }}</span>
          <input v-model.number="kvHeads" type="range" min="1" max="64" step="1" />
        </label>
        <label>
          <span>单头维度 d_head：{{ headDim }}</span>
          <select v-model.number="headDim">
            <option :value="64">64</option>
            <option :value="128">128</option>
            <option :value="256">256</option>
          </select>
        </label>
        <label>
          <span>KV 精度</span>
          <select v-model.number="bytesPerElem">
            <option :value="2">FP16 / BF16 (2 bytes)</option>
            <option :value="1">FP8 / INT8 (1 byte)</option>
            <option :value="0.5">INT4 (0.5 byte)</option>
          </select>
        </label>
        <label>
          <span>单请求上下文长度：{{ seqLen.toLocaleString() }}</span>
          <input v-model.number="seqLen" type="range" min="1024" max="131072" step="1024" />
        </label>
        <label>
          <span>并发请求数 Batch：{{ batchSize }}</span>
          <input v-model.number="batchSize" type="range" min="1" max="128" step="1" />
        </label>
      </div>

      <div class="lg-kpi-row">
        <div class="lg-kpi">
          <div class="lg-kpi-val">{{ kvPerTokenKB.toFixed(0) }} KB</div>
          <div class="lg-kpi-lbl">每 Token KV 占用</div>
        </div>
        <div class="lg-kpi">
          <div class="lg-kpi-val">{{ kvPerReqGB.toFixed(2) }} GB</div>
          <div class="lg-kpi-lbl">单请求 KV Cache</div>
        </div>
        <div class="lg-kpi">
          <div class="lg-kpi-val" :class="kvBatchGB > 60 ? 'is-warn' : 'is-good'">
            {{ kvBatchGB.toFixed(2) }} GB
          </div>
          <div class="lg-kpi-lbl">{{ batchSize }} 并发总 KV 显存</div>
        </div>
      </div>
      <p class="lg-calc-note">
        公式：KV = 2 x L x n_kv x d_head x seq_len x bytes x batch（不含模型权重与激活显存；DeepSeek MLA 因低秩压缩潜向量，显存远低于同规模 GQA）。
      </p>
    </div>
  </div>
</template>
