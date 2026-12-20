<script setup lang="ts">
import { computed } from 'vue'
import type { ConnectionState, SessionStatus } from '../types/transcription'

const props = defineProps<{
  status: SessionStatus
  connectionState: ConnectionState
  chunkCount: number
  wordCount: number
  avgInferenceSec: number
}>()

const statusLabel = computed(() => {
  switch (props.status) {
    case 'LOADING_MODEL':
      return 'Loading model'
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
  switch (props.status) {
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
        <p class="subtitle">Live HLS chunk transcription &middot; Ariadne GraphQL</p>
      </div>
    </div>

    <div class="header-right">
      <div class="stats">
        <div class="stat">
          <span class="stat-value">{{ chunkCount }}</span>
          <span class="stat-label">chunks</span>
        </div>
        <div class="stat-divider"></div>
        <div class="stat">
          <span class="stat-value">{{ wordCount }}</span>
          <span class="stat-label">words</span>
        </div>
        <template v-if="chunkCount > 0">
          <div class="stat-divider"></div>
          <div class="stat">
            <span class="stat-value">{{ avgInferenceSec.toFixed(2) }}s</span>
            <span class="stat-label">avg infer</span>
          </div>
        </template>
      </div>

      <div class="badges">
        <span class="badge" :class="statusClass">
          <span class="dot" :class="{ pulse: status === 'STREAMING' || status === 'LOADING_MODEL' }"></span>
          {{ statusLabel }}
        </span>
        <span class="badge ws-badge" :class="`ws-${connectionState}`">
          <span class="dot"></span>
          {{ connectionLabel }}
        </span>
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
  padding: 1.25rem 1.5rem;
  background: rgba(20, 24, 33, 0.85);
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  backdrop-filter: blur(12px);
}

.brand {
  display: flex;
  align-items: center;
  gap: 0.9rem;
}

.logo-mark {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 3px;
  width: 40px;
  height: 40px;
  border-radius: 11px;
  background: linear-gradient(135deg, rgba(56, 189, 248, 0.22), rgba(34, 197, 94, 0.16));
  border: 1px solid rgba(56, 189, 248, 0.35);
}

.bar {
  width: 3px;
  border-radius: 999px;
  background: var(--accent);
}

.b1 { height: 10px; }
.b2 { height: 20px; }
.b3 { height: 14px; }
.b4 { height: 22px; }

.title {
  margin: 0;
  font-size: 1.15rem;
  font-weight: 650;
  letter-spacing: -0.02em;
}

.subtitle {
  margin: 0.15rem 0 0;
  font-size: 0.8rem;
  color: var(--text-muted);
}

.header-right {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 1rem;
}

.stats {
  display: flex;
  align-items: center;
  gap: 0.85rem;
  padding: 0.45rem 0.9rem;
  border-radius: var(--radius-md);
  background: var(--bg-input);
  border: 1px solid var(--border);
}

.stat {
  display: flex;
  align-items: baseline;
  gap: 0.35rem;
}

.stat-value {
  font-family: var(--font-mono);
  font-size: 0.9rem;
  font-weight: 600;
  color: var(--text);
}

.stat-label {
  font-size: 0.72rem;
  color: var(--text-muted);
  text-transform: uppercase;
  letter-spacing: 0.04em;
}

.stat-divider {
  width: 1px;
  height: 14px;
  background: var(--border);
}

.badges {
  display: flex;
  align-items: center;
  gap: 0.55rem;
}

.badge {
  display: inline-flex;
  align-items: center;
  gap: 0.45rem;
  padding: 0.38rem 0.75rem;
  border-radius: 999px;
  font-size: 0.75rem;
  font-weight: 600;
  letter-spacing: 0.02em;
  border: 1px solid transparent;
}

.dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: currentColor;
}

.pulse {
  animation: pulse 1.6s ease-in-out infinite;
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
