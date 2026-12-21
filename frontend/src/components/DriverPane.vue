<script setup lang="ts">
import { computed } from 'vue'
import type { DriverStream } from '../types/transcription'

const props = defineProps<{
  driver: DriverStream
  teamColor: string
  isBusy: boolean
  isPending: boolean
  isSelected: boolean
}>()

const emit = defineEmits<{
  start: [streamId: string]
  stop: [streamId: string]
  clear: [streamId: string]
  editTeam: []
  select: [streamId: string]
}>()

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

const configSummary = computed(() => {
  const cfg = props.driver.effectiveConfig
  const lang = cfg.language || 'Auto'
  return `${cfg.modelId} · ${lang} · ${cfg.chunkSizeSec}s/${cfg.overlapSec}s`
})
</script>

<template>
  <article class="driver-row" :class="{ selected: isSelected }">
    <div class="row-main">
      <button
        type="button"
        class="identity-btn"
        :title="isSelected ? 'Click to show all streams' : `Filter global feed to ${driver.name}`"
        @click="emit('select', driver.id)"
      >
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
        <span class="name-wrap">
          <span class="name-row">
            <span class="driver-name">{{ driver.name }}</span>
            <span
              v-if="driver.hasOverrides"
              class="override-chip"
              :title="`Effective: ${configSummary}`"
            >
              Custom
            </span>
          </span>
          <span class="meta-line" :title="driver.hlsUrl || 'No HLS URL configured'">
            <span class="chunk-count">{{ driver.chunks.length }} chunks</span>
            <span class="sep">&middot;</span>
            <span class="url-text">{{ driver.hlsUrl || 'No stream URL' }}</span>
          </span>
        </span>
      </button>

      <div class="row-actions">
        <span class="badge" :class="statusClass">
          <span
            class="dot"
            :class="{ pulse: driver.status === 'STREAMING' || driver.status === 'LOADING_MODEL' }"
          ></span>
          {{ statusLabel }}
        </span>

        <button
          v-if="!hasUrl"
          type="button"
          class="mini-btn"
          @click="emit('editTeam')"
        >
          Set URL
        </button>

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

        <button
          type="button"
          class="mini-btn danger-hover"
          :disabled="driver.chunks.length === 0 || isPending"
          :title="`Clear ${driver.name} transcript chunks`"
          @click="emit('clear', driver.id)"
        >
          Clear
        </button>
      </div>
    </div>

    <div v-if="driver.status === 'LOADING_MODEL'" class="banner info-banner">
      <span class="spinner" aria-hidden="true"></span>
      Loading <code>{{ driver.effectiveConfig.modelId }}</code>…
    </div>

    <div v-if="driver.error" class="banner error-banner" role="alert">
      <strong>Error:</strong> {{ driver.error }}
    </div>
  </article>
</template>

<style scoped>
.driver-row {
  display: flex;
  flex-direction: column;
  background: rgba(11, 14, 20, 0.72);
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  overflow: hidden;
  min-width: 0;
  transition: border-color 0.15s ease, background 0.15s ease;
}

.driver-row.selected {
  border-color: var(--accent);
  background: rgba(56, 189, 248, 0.08);
}

.row-main {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0.45rem;
  padding: 0.52rem 0.62rem;
}

.identity-btn {
  display: flex;
  align-items: center;
  gap: 0.52rem;
  min-width: 0;
  flex: 1 1 160px;
  padding: 0;
  border: none;
  background: transparent;
  text-align: left;
  color: inherit;
}

.identity-btn:hover .driver-name {
  color: var(--accent);
}

.car-badge {
  flex-shrink: 0;
  min-width: 34px;
  height: 30px;
  padding: 0 0.36rem;
  border-radius: 7px;
  border: 1px solid var(--border-strong);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-family: var(--font-mono);
  font-size: 0.71rem;
  font-weight: 700;
}

.name-wrap {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 0.12rem;
}

.name-row {
  display: flex;
  align-items: center;
  gap: 0.36rem;
  min-width: 0;
}

.driver-name {
  font-size: 0.84rem;
  font-weight: 650;
  color: var(--text);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  transition: color 0.15s ease;
}

.override-chip {
  flex-shrink: 0;
  font-size: 0.58rem;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  padding: 0.06rem 0.32rem;
  border-radius: 999px;
  background: var(--accent-soft);
  color: var(--accent);
  border: 1px solid rgba(56, 189, 248, 0.28);
}

.meta-line {
  display: flex;
  align-items: center;
  gap: 0.3rem;
  font-family: var(--font-mono);
  font-size: 0.65rem;
  color: var(--text-muted);
  min-width: 0;
}

.chunk-count {
  flex-shrink: 0;
  color: var(--text-secondary);
}

.sep {
  color: var(--border-strong);
  flex-shrink: 0;
}

.url-text {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.row-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.32rem;
  flex-shrink: 0;
}

.badge {
  display: inline-flex;
  align-items: center;
  gap: 0.3rem;
  padding: 0.18rem 0.46rem;
  border-radius: 999px;
  font-size: 0.65rem;
  font-weight: 600;
  border: 1px solid transparent;
}

.dot {
  width: 5.5px;
  height: 5.5px;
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
  height: 25px;
  padding: 0 0.56rem;
  border-radius: 6px;
  font-size: 0.69rem;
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

.mini-btn {
  height: 25px;
  padding: 0 0.46rem;
  border-radius: 6px;
  border: 1px solid var(--border);
  background: var(--bg-panel);
  color: var(--text-secondary);
  font-size: 0.68rem;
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

.banner {
  display: flex;
  align-items: center;
  gap: 0.45rem;
  padding: 0.38rem 0.62rem;
  font-size: 0.71rem;
  line-height: 1.35;
  border-top: 1px solid var(--border);
  word-break: break-word;
}

.info-banner {
  background: var(--warn-soft);
  color: #fcd34d;
}

.info-banner code {
  font-family: var(--font-mono);
  font-size: 0.67rem;
}

.error-banner {
  background: var(--danger-soft);
  color: #fda4af;
}

.spinner {
  width: 11px;
  height: 11px;
  border-radius: 50%;
  border: 2px solid rgba(252, 211, 77, 0.3);
  border-top-color: #fcd34d;
  animation: spin 0.75s linear infinite;
  flex-shrink: 0;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}
</style>
