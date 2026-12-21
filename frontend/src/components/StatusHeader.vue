<script setup lang="ts">
import { computed } from 'vue'
import type { ConnectionState } from '../types/transcription'

const props = defineProps<{
  connectionState: ConnectionState
  teamCount: number
  streamCount: number
  activeStreamCount: number
  startableStreamCount: number
  totalChunkCount: number
  totalWordCount: number
  avgInferenceSec: number
  inferenceQueueDepth: number
  pendingGlobal: boolean
}>()

const emit = defineEmits<{
  addTeam: []
  openSettings: []
  startAll: []
  stopAll: []
}>()

const connectionLabel = computed(() => {
  switch (props.connectionState) {
    case 'connected':
      return 'WS connected'
    case 'connecting':
      return 'WS connecting'
    default:
      return 'WS disconnected'
  }
})
</script>

<template>
  <header class="header">
    <div class="brand">
      <div class="logo-mark" aria-hidden="true">
        <span class="bar b1"></span>
        <span class="bar b2"></span>
        <span class="bar b3"></span>
        <span class="bar b4"></span>
      </div>
      <div>
        <h1 class="title">AudioLab</h1>
        <p class="subtitle">Multi-team HLS radio transcription &middot; Ariadne GraphQL</p>
      </div>
    </div>

    <div class="stats">
      <div class="stat">
        <span class="stat-value">{{ teamCount }}</span>
        <span class="stat-label">teams</span>
      </div>
      <div class="stat-divider"></div>
      <div class="stat">
        <span class="stat-value" :class="{ 'live-text': activeStreamCount > 0 }">
          {{ activeStreamCount }}/{{ streamCount }}
        </span>
        <span class="stat-label">live</span>
      </div>
      <div class="stat-divider"></div>
      <div class="stat">
        <span class="stat-value">{{ totalChunkCount }}</span>
        <span class="stat-label">chunks</span>
      </div>
      <div class="stat-divider"></div>
      <div class="stat">
        <span class="stat-value">{{ totalWordCount }}</span>
        <span class="stat-label">words</span>
      </div>
      <template v-if="totalChunkCount > 0">
        <div class="stat-divider"></div>
        <div class="stat">
          <span class="stat-value">{{ avgInferenceSec.toFixed(2) }}s</span>
          <span class="stat-label">avg infer</span>
        </div>
      </template>
    </div>

    <div class="header-actions">
      <span
        v-if="inferenceQueueDepth > 1"
        class="badge badge-warn"
        title="Chunks waiting for the shared MLX inference thread"
      >
        <span class="dot pulse"></span>
        Queue {{ inferenceQueueDepth }}
      </span>

      <span class="badge ws-badge" :class="`ws-${connectionState}`">
        <span class="dot"></span>
        {{ connectionLabel }}
      </span>

      <div class="btn-group">
        <button
          type="button"
          class="btn btn-ghost"
          @click="emit('openSettings')"
        >
          Settings
        </button>

        <button
          type="button"
          class="btn btn-live"
          :disabled="pendingGlobal || startableStreamCount === 0"
          @click="emit('startAll')"
          title="Start all idle driver streams that have an HLS URL"
        >
          Start all
        </button>

        <button
          type="button"
          class="btn btn-danger"
          :disabled="pendingGlobal || activeStreamCount === 0"
          @click="emit('stopAll')"
          title="Stop all running driver streams"
        >
          Stop all
        </button>

        <button
          type="button"
          class="btn btn-primary"
          @click="emit('addTeam')"
        >
          + Add team
        </button>
      </div>
    </div>
  </header>
</template>

<style scoped>
.header {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  padding: 1.05rem 1.35rem;
  background: rgba(20, 24, 33, 0.88);
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  backdrop-filter: blur(12px);
}

.brand {
  display: flex;
  align-items: center;
  gap: 0.85rem;
}

.logo-mark {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 3px;
  width: 38px;
  height: 38px;
  border-radius: 10px;
  background: linear-gradient(135deg, rgba(56, 189, 248, 0.22), rgba(34, 197, 94, 0.16));
  border: 1px solid rgba(56, 189, 248, 0.35);
}

.bar {
  width: 3px;
  border-radius: 999px;
  background: var(--accent);
}

.b1 { height: 10px; }
.b2 { height: 19px; }
.b3 { height: 13px; }
.b4 { height: 21px; }

.title {
  margin: 0;
  font-size: 1.12rem;
  font-weight: 650;
  letter-spacing: -0.02em;
}

.subtitle {
  margin: 0.12rem 0 0;
  font-size: 0.78rem;
  color: var(--text-muted);
}

.stats {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.75rem;
  padding: 0.42rem 0.85rem;
  border-radius: var(--radius-md);
  background: var(--bg-input);
  border: 1px solid var(--border);
}

.stat {
  display: flex;
  align-items: baseline;
  gap: 0.32rem;
}

.stat-value {
  font-family: var(--font-mono);
  font-size: 0.86rem;
  font-weight: 600;
  color: var(--text);
}

.live-text {
  color: var(--live);
}

.stat-label {
  font-size: 0.7rem;
  color: var(--text-muted);
  text-transform: uppercase;
  letter-spacing: 0.04em;
}

.stat-divider {
  width: 1px;
  height: 14px;
  background: var(--border);
}

.header-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.65rem;
}

.btn-group {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.45rem;
}

.btn {
  height: 36px;
  padding: 0 0.88rem;
  border-radius: var(--radius-sm);
  font-size: 0.8rem;
  font-weight: 600;
  border: 1px solid transparent;
  transition: background 0.15s ease, border-color 0.15s ease, transform 0.1s ease;
  white-space: nowrap;
}

.btn:active:not(:disabled) {
  transform: translateY(1px);
}

.btn-primary {
  background: var(--accent);
  color: #061018;
}

.btn-primary:hover:not(:disabled) {
  background: #67d0ff;
}

.btn-live {
  background: var(--live-soft);
  color: #4ade80;
  border-color: rgba(34, 197, 94, 0.3);
}

.btn-live:hover:not(:disabled) {
  background: rgba(34, 197, 94, 0.24);
}

.btn-danger {
  background: var(--danger-soft);
  color: #fb7185;
  border-color: rgba(244, 63, 94, 0.32);
}

.btn-danger:hover:not(:disabled) {
  background: rgba(244, 63, 94, 0.24);
}

.btn-ghost {
  background: var(--bg-panel);
  color: var(--text-secondary);
  border-color: var(--border);
}

.btn-ghost:hover:not(:disabled) {
  color: var(--text);
  border-color: var(--border-strong);
  background: var(--bg-hover);
}

.badge {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  padding: 0.33rem 0.68rem;
  border-radius: 999px;
  font-size: 0.72rem;
  font-weight: 600;
  border: 1px solid transparent;
  white-space: nowrap;
}

.dot {
  width: 6.5px;
  height: 6.5px;
  border-radius: 50%;
  background: currentColor;
}

.pulse {
  animation: pulse 1.5s ease-in-out infinite;
}

@keyframes pulse {
  0%, 100% {
    opacity: 1;
    transform: scale(1);
  }
  50% {
    opacity: 0.4;
    transform: scale(0.8);
  }
}

.badge-warn {
  color: var(--warn);
  background: var(--warn-soft);
  border-color: rgba(245, 158, 11, 0.3);
}

.ws-connected {
  color: var(--accent);
  background: var(--accent-soft);
  border-color: rgba(56, 189, 248, 0.25);
}

.ws-connecting {
  color: var(--warn);
  background: var(--warn-soft);
  border-color: rgba(245, 158, 11, 0.25);
}

.ws-disconnected {
  color: var(--danger);
  background: var(--danger-soft);
  border-color: rgba(244, 63, 94, 0.25);
}
</style>
