<script setup lang="ts">
import { computed, ref } from 'vue'
import type { DriverStream } from '../types/transcription'
import ChunkList from './ChunkList.vue'
import TranscriptView from './TranscriptView.vue'

const props = defineProps<{
  driver: DriverStream
  teamName: string
  teamColor: string
  isBusy: boolean
  isPending: boolean
}>()

const emit = defineEmits<{
  start: [streamId: string]
  stop: [streamId: string]
  clear: [streamId: string]
  editTeam: []
}>()

const activeTab = ref<'chunks' | 'transcript'>('chunks')
const filterQuery = ref('')
const autoScroll = ref(true)

const hasUrl = computed(() => Boolean(props.driver.hlsUrl?.trim()))

const statusLabel = computed(() => {
  switch (props.driver.status) {
    case 'LOADING_MODEL':
      return 'Loading'
    case 'STREAMING':
      return 'Live'
    case 'STOPPING':
      return 'Stopping'
    case 'STOPPED':
      return 'Stopped'
    case 'ERROR':
      return 'Error'
    default:
      return 'Idle'
  }
})

const statusClass = computed(() => {
  switch (props.driver.status) {
    case 'STREAMING':
      return 'badge-live'
    case 'LOADING_MODEL':
    case 'STOPPING':
      return 'badge-warn'
    case 'ERROR':
      return 'badge-danger'
    default:
      return 'badge-idle'
  }
})

const filteredChunks = computed(() => {
  const q = filterQuery.value.trim().toLowerCase()
  if (!q) return props.driver.chunks
  return props.driver.chunks.filter(
    (chunk) =>
      chunk.text.toLowerCase().includes(q) ||
      (chunk.language?.toLowerCase().includes(q) ?? false) ||
      String(chunk.index).includes(q),
  )
})

const configSummary = computed(() => {
  const cfg = props.driver.effectiveConfig
  const lang = cfg.language || 'Auto'
  return `${cfg.modelId} · ${lang} · ${cfg.chunkSizeSec}s/${cfg.overlapSec}s`
})
</script>

<template>
  <article class="driver-pane">
    <header class="pane-header">
      <div class="identity">
        <span
          class="car-badge"
          :style="{
            borderColor: `${teamColor}66`,
            backgroundColor: `${teamColor}1f`,
            color: teamColor,
          }"
        >
          {{ driver.carNumber ? `#${driver.carNumber}` : `D${driver.slot}` }}
        </span>
        <div class="name-wrap">
          <div class="name-row">
            <h3 class="driver-name">{{ driver.name }}</h3>
            <span
              v-if="driver.hasOverrides"
              class="override-chip"
              :title="`Effective: ${configSummary}`"
            >
              Custom
            </span>
          </div>
          <span class="url-line" :title="driver.hlsUrl || 'No HLS URL configured'">
            {{ driver.hlsUrl || 'No stream URL set — click Edit to configure' }}
          </span>
        </div>
      </div>

      <div class="pane-actions">
        <span class="badge" :class="statusClass">
          <span
            class="dot"
            :class="{ pulse: driver.status === 'STREAMING' || driver.status === 'LOADING_MODEL' }"
          ></span>
          {{ statusLabel }}
        </span>

        <button
          v-if="!isBusy"
          type="button"
          class="btn btn-live"
          :disabled="isPending || !hasUrl"
          :title="hasUrl ? 'Start this driver stream' : 'Configure an HLS URL first'"
          @click="emit('start', driver.id)"
        >
          Start
        </button>
        <button
          v-else
          type="button"
          class="btn btn-danger"
          :disabled="isPending || driver.status === 'STOPPING'"
          @click="emit('stop', driver.id)"
        >
          Stop
        </button>
      </div>
    </header>

    <div v-if="driver.status === 'LOADING_MODEL'" class="banner info-banner">
      <span class="spinner" aria-hidden="true"></span>
      Loading <code>{{ driver.effectiveConfig.modelId }}</code>…
    </div>

    <div v-if="driver.error" class="banner error-banner" role="alert">
      <strong>Error:</strong> {{ driver.error }}
    </div>

    <div class="pane-toolbar">
      <div class="tabs" role="tablist" :aria-label="`${driver.name} transcript view`">
        <button
          type="button"
          role="tab"
          :aria-selected="activeTab === 'chunks'"
          class="tab"
          :class="{ active: activeTab === 'chunks' }"
          @click="activeTab = 'chunks'"
        >
          Chunks
          <span class="tab-count">{{ driver.chunks.length }}</span>
        </button>
        <button
          type="button"
          role="tab"
          :aria-selected="activeTab === 'transcript'"
          class="tab"
          :class="{ active: activeTab === 'transcript' }"
          @click="activeTab = 'transcript'"
        >
          Transcript
        </button>
      </div>

      <div class="toolbar-right">
        <input
          v-if="activeTab === 'chunks'"
          v-model="filterQuery"
          type="search"
          class="filter-input"
          placeholder="Filter…"
          :aria-label="`Filter ${driver.name} chunks`"
        />
        <label v-if="activeTab === 'chunks'" class="toggle" title="Auto-scroll on new chunks">
          <input v-model="autoScroll" type="checkbox" />
          <span>Auto</span>
        </label>
        <button
          v-if="!hasUrl"
          type="button"
          class="mini-btn"
          @click="emit('editTeam')"
        >
          Set URL
        </button>
        <button
          type="button"
          class="mini-btn danger-hover"
          :disabled="driver.chunks.length === 0 || isPending"
          @click="emit('clear', driver.id)"
        >
          Clear
        </button>
      </div>
    </div>

    <ChunkList
      v-if="activeTab === 'chunks'"
      :chunks="filteredChunks"
      :status="driver.status"
      :auto-scroll="autoScroll"
      :filter-query="filterQuery"
      compact
      :empty-hint="hasUrl ? 'Click Start above to begin transcribing this driver stream.' : 'Click Set URL (or Edit team) to configure an HLS stream URL.'"
    />
    <TranscriptView
      v-else
      :full-text="driver.fullText"
      compact
      :download-prefix="`${teamName}-${driver.name}`"
    />

    <footer class="pane-footer" :title="configSummary">
      <span class="meta-chip">{{ driver.effectiveConfig.language || 'Auto-detect' }}</span>
      <span class="meta-chip">{{ driver.effectiveConfig.chunkSizeSec }}s / {{ driver.effectiveConfig.overlapSec }}s</span>
      <span class="meta-chip model-chip">{{ driver.effectiveConfig.modelId }}</span>
    </footer>
  </article>
</template>

<style scoped>
.driver-pane {
  display: flex;
  flex-direction: column;
  background: rgba(11, 14, 20, 0.72);
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
  overflow: hidden;
  min-width: 0;
}

.pane-header {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0.65rem;
  padding: 0.78rem 0.9rem;
  background: rgba(20, 24, 33, 0.75);
  border-bottom: 1px solid var(--border);
}

.identity {
  display: flex;
  align-items: center;
  gap: 0.65rem;
  min-width: 0;
  flex: 1;
}

.car-badge {
  flex-shrink: 0;
  min-width: 38px;
  height: 34px;
  padding: 0 0.45rem;
  border-radius: 8px;
  border: 1px solid var(--border-strong);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-family: var(--font-mono);
  font-size: 0.76rem;
  font-weight: 700;
}

.name-wrap {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 0.14rem;
}

.name-row {
  display: flex;
  align-items: center;
  gap: 0.42rem;
  min-width: 0;
}

.driver-name {
  margin: 0;
  font-size: 0.93rem;
  font-weight: 650;
  color: var(--text);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.override-chip {
  flex-shrink: 0;
  font-size: 0.62rem;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  padding: 0.08rem 0.36rem;
  border-radius: 999px;
  background: var(--accent-soft);
  color: var(--accent);
  border: 1px solid rgba(56, 189, 248, 0.28);
}

.url-line {
  font-family: var(--font-mono);
  font-size: 0.69rem;
  color: var(--text-muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.pane-actions {
  display: flex;
  align-items: center;
  gap: 0.45rem;
  flex-shrink: 0;
}

.badge {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  padding: 0.24rem 0.56rem;
  border-radius: 999px;
  font-size: 0.69rem;
  font-weight: 600;
  border: 1px solid transparent;
}

.dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: currentColor;
}

.pulse {
  animation: pulse 1.5s ease-in-out infinite;
}

@keyframes pulse {
  0%, 100% { opacity: 1; transform: scale(1); }
  50% { opacity: 0.4; transform: scale(0.8); }
}

.badge-live {
  color: var(--live);
  background: var(--live-soft);
  border-color: rgba(34, 197, 94, 0.3);
}

.badge-warn {
  color: var(--warn);
  background: var(--warn-soft);
  border-color: rgba(245, 158, 11, 0.3);
}

.badge-danger {
  color: var(--danger);
  background: var(--danger-soft);
  border-color: rgba(244, 63, 94, 0.3);
}

.badge-idle {
  color: var(--text-secondary);
  background: rgba(154, 165, 182, 0.1);
  border-color: var(--border);
}

.btn {
  height: 29px;
  padding: 0 0.7rem;
  border-radius: 7px;
  font-size: 0.75rem;
  font-weight: 600;
  border: 1px solid transparent;
}

.btn-live {
  background: var(--accent);
  color: #061018;
}

.btn-live:hover:not(:disabled) {
  background: #67d0ff;
}

.btn-danger {
  background: var(--danger-soft);
  color: #fb7185;
  border-color: rgba(244, 63, 94, 0.35);
}

.btn-danger:hover:not(:disabled) {
  background: rgba(244, 63, 94, 0.24);
}

.banner {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  padding: 0.48rem 0.85rem;
  font-size: 0.76rem;
  line-height: 1.35;
  border-bottom: 1px solid var(--border);
}

.info-banner {
  background: var(--warn-soft);
  color: #fcd34d;
}

.info-banner code {
  font-family: var(--font-mono);
  font-size: 0.72rem;
}

.error-banner {
  background: var(--danger-soft);
  color: #fda4af;
}

.spinner {
  width: 12px;
  height: 12px;
  border-radius: 50%;
  border: 2px solid rgba(252, 211, 77, 0.3);
  border-top-color: #fcd34d;
  animation: spin 0.75s linear infinite;
  flex-shrink: 0;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}

.pane-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0.45rem;
  padding: 0.5rem 0.8rem;
  border-bottom: 1px solid var(--border);
  background: rgba(17, 21, 29, 0.65);
}

.tabs {
  display: inline-flex;
  align-items: center;
  gap: 0.2rem;
  padding: 0.18rem;
  border-radius: 7px;
  background: var(--bg-input);
  border: 1px solid var(--border);
}

.tab {
  display: inline-flex;
  align-items: center;
  gap: 0.34rem;
  padding: 0.26rem 0.56rem;
  border-radius: 5px;
  border: none;
  background: transparent;
  color: var(--text-secondary);
  font-size: 0.73rem;
  font-weight: 550;
}

.tab.active {
  background: var(--bg-hover);
  color: var(--text);
}

.tab-count {
  font-family: var(--font-mono);
  font-size: 0.65rem;
  padding: 0.04rem 0.32rem;
  border-radius: 999px;
  background: var(--accent-soft);
  color: var(--accent);
}

.toolbar-right {
  display: flex;
  align-items: center;
  gap: 0.42rem;
}

.filter-input {
  height: 27px;
  width: 112px;
  padding: 0 0.5rem;
  border-radius: 6px;
  border: 1px solid var(--border);
  background: var(--bg-input);
  color: var(--text);
  font-size: 0.73rem;
  outline: none;
}

.filter-input:focus {
  border-color: var(--accent);
}

.toggle {
  display: inline-flex;
  align-items: center;
  gap: 0.26rem;
  font-size: 0.72rem;
  color: var(--text-secondary);
  cursor: pointer;
  user-select: none;
}

.toggle input {
  accent-color: var(--accent);
  margin: 0;
}

.mini-btn {
  height: 27px;
  padding: 0 0.55rem;
  border-radius: 6px;
  border: 1px solid var(--border);
  background: var(--bg-panel);
  color: var(--text-secondary);
  font-size: 0.72rem;
  font-weight: 550;
}

.mini-btn:hover:not(:disabled) {
  color: var(--text);
  border-color: var(--border-strong);
  background: var(--bg-hover);
}

.danger-hover:hover:not(:disabled) {
  color: #fda4af;
  border-color: rgba(244, 63, 94, 0.35);
  background: var(--danger-soft);
}

.pane-footer {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.4rem;
  padding: 0.42rem 0.8rem;
  border-top: 1px solid var(--border);
  background: rgba(17, 21, 29, 0.5);
}

.meta-chip {
  font-family: var(--font-mono);
  font-size: 0.65rem;
  color: var(--text-muted);
  padding: 0.08rem 0.38rem;
  border-radius: 5px;
  background: rgba(255, 255, 255, 0.03);
  border: 1px solid var(--border);
}

.model-chip {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 190px;
}
</style>
