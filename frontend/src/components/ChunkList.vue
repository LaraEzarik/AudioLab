<script setup lang="ts">
import { nextTick, ref, watch } from 'vue'
import type { GlobalTranscriptionChunk } from '../types/transcription'

const props = withDefaults(
  defineProps<{
    chunks: GlobalTranscriptionChunk[]
    activeStreamCount: number
    loadingStreamCount: number
    autoScroll: boolean
    sortOrder?: 'asc' | 'desc'
    filterQuery: string
    hasActiveFilter?: boolean
    compact?: boolean
    emptyHint?: string
  }>(),
  {
    sortOrder: 'asc',
    hasActiveFilter: false,
    compact: false,
    emptyHint: 'Start any team or driver stream from the sidebar to see live chunks here.',
  },
)

const containerRef = ref<HTMLElement | null>(null)
const copiedKey = ref<string | null>(null)

function chunkKey(chunk: GlobalTranscriptionChunk): string {
  return chunk.id || `${chunk.streamId}-${chunk.index}-${chunk.timestamp}`
}

function formatTimestamp(iso: string): string {
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return iso
  return date.toLocaleTimeString([], {
    hour12: false,
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  })
}

async function copyChunk(chunk: GlobalTranscriptionChunk) {
  const key = chunkKey(chunk)
  const label = chunk.carNumber ? `#${chunk.carNumber} ${chunk.driverName}` : chunk.driverName
  const formatted = `[${formatTimestamp(chunk.timestamp)}] ${chunk.teamName} · ${label}: ${chunk.text}`
  try {
    await navigator.clipboard.writeText(formatted)
    copiedKey.value = key
    window.setTimeout(() => {
      if (copiedKey.value === key) copiedKey.value = null
    }, 1400)
  } catch {
    copiedKey.value = null
  }
}

watch(
  () => props.chunks.length,
  async () => {
    if (!props.autoScroll) return
    await nextTick()
    const el = containerRef.value
    if (!el) return
    const targetTop = props.sortOrder === 'desc' ? 0 : el.scrollHeight
    el.scrollTo({ top: targetTop, behavior: 'smooth' })
  },
)
</script>

<template>
  <div ref="containerRef" class="chunk-list" :class="{ compact }">
    <div v-if="chunks.length === 0" class="empty-state">
      <div class="empty-icon" aria-hidden="true">
        <span></span><span></span><span></span>
      </div>
      <h3 v-if="filterQuery">No chunks match "{{ filterQuery }}"</h3>
      <h3 v-else-if="hasActiveFilter">No chunks for the selected stream filter</h3>
      <h3 v-else-if="activeStreamCount > 0">Listening for radio traffic…</h3>
      <h3 v-else-if="loadingStreamCount > 0">Preparing transcription model…</h3>
      <h3 v-else>No transcript chunks yet</h3>
      <p v-if="!filterQuery && !hasActiveFilter">{{ emptyHint }}</p>
      <p v-else-if="!filterQuery && hasActiveFilter">
        Clear the stream filter or wait for new radio traffic on this stream.
      </p>
    </div>

    <TransitionGroup v-else name="chunk" tag="div" class="chunks-stack">
      <article
        v-for="chunk in chunks"
        :key="chunkKey(chunk)"
        class="chunk-card"
        :style="{ '--chunk-team-color': chunk.teamColor }"
      >
        <header class="chunk-meta">
          <div class="meta-left">
            <span class="team-tag" :title="`Team: ${chunk.teamName}`">
              <span class="team-dot" aria-hidden="true"></span>
              {{ chunk.teamName }}
            </span>
            <span class="driver-tag">
              <span class="car-pill">
                {{ chunk.carNumber ? `#${chunk.carNumber}` : `D${chunk.driverSlot}` }}
              </span>
              <span class="driver-name">{{ chunk.driverName }}</span>
            </span>
            <span class="meta-sep" aria-hidden="true">&middot;</span>
            <span class="chunk-index">#{{ String(chunk.index).padStart(3, '0') }}</span>
            <span class="meta-item">{{ formatTimestamp(chunk.timestamp) }}</span>
            <span v-if="chunk.language" class="lang-pill">{{ chunk.language }}</span>
            <span class="meta-item duration">{{ chunk.durationSec.toFixed(2) }}s</span>
          </div>
          <button
            type="button"
            class="copy-btn"
            @click="copyChunk(chunk)"
            :title="`Copy ${chunk.driverName} chunk #${chunk.index}`"
          >
            {{ copiedKey === chunkKey(chunk) ? 'Copied' : 'Copy' }}
          </button>
        </header>
        <p class="chunk-text">{{ chunk.text }}</p>
      </article>
    </TransitionGroup>
  </div>
</template>

<style scoped>
.chunk-list {
  flex: 1;
  overflow-y: auto;
  padding: 1rem 1.2rem 1.35rem;
  min-height: 0;
}

.chunk-list.compact {
  padding: 0.75rem 0.85rem 0.9rem;
  min-height: 220px;
  max-height: 360px;
}

.chunks-stack {
  display: flex;
  flex-direction: column;
  gap: 0.58rem;
}

.chunk-card {
  padding: 0.74rem 0.92rem;
  border-radius: var(--radius-sm);
  background: var(--bg-panel);
  border: 1px solid var(--border);
  border-left: 3px solid var(--chunk-team-color, var(--accent));
  transition: border-color 0.15s ease, background 0.15s ease;
}

.chunk-card:hover {
  border-color: var(--border-strong);
  border-left-color: var(--chunk-team-color, var(--accent));
  background: #141a24;
}

.chunk-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.6rem;
  margin-bottom: 0.4rem;
}

.meta-left {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.42rem;
  min-width: 0;
}

.team-tag {
  display: inline-flex;
  align-items: center;
  gap: 0.34rem;
  font-size: 0.71rem;
  font-weight: 650;
  color: var(--text);
  padding: 0.1rem 0.46rem;
  border-radius: 6px;
  background: color-mix(in srgb, var(--chunk-team-color, var(--accent)) 14%, transparent);
  border: 1px solid color-mix(in srgb, var(--chunk-team-color, var(--accent)) 35%, transparent);
}

.team-dot {
  width: 6.5px;
  height: 6.5px;
  border-radius: 50%;
  background: var(--chunk-team-color, var(--accent));
  flex-shrink: 0;
}

.driver-tag {
  display: inline-flex;
  align-items: center;
  gap: 0.3rem;
  font-size: 0.74rem;
  color: var(--text-secondary);
}

.car-pill {
  font-family: var(--font-mono);
  font-size: 0.67rem;
  font-weight: 700;
  color: var(--chunk-team-color, var(--accent));
}

.driver-name {
  font-weight: 600;
  color: var(--text);
}

.meta-sep {
  color: var(--border-strong);
  font-size: 0.75rem;
}

.chunk-index {
  font-family: var(--font-mono);
  font-size: 0.69rem;
  font-weight: 600;
  color: var(--accent);
}

.meta-item {
  font-family: var(--font-mono);
  font-size: 0.69rem;
  color: var(--text-muted);
}

.duration {
  color: var(--text-secondary);
}

.lang-pill {
  font-size: 0.62rem;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  padding: 0.08rem 0.36rem;
  border-radius: 999px;
  background: rgba(34, 197, 94, 0.12);
  color: #4ade80;
  border: 1px solid rgba(34, 197, 94, 0.25);
}

.copy-btn {
  flex-shrink: 0;
  padding: 0.18rem 0.5rem;
  border-radius: 6px;
  font-size: 0.68rem;
  font-weight: 500;
  color: var(--text-muted);
  background: transparent;
  border: 1px solid var(--border);
  transition: color 0.15s ease, border-color 0.15s ease, background 0.15s ease;
}

.copy-btn:hover {
  color: var(--text);
  border-color: var(--border-strong);
  background: var(--bg-hover);
}

.chunk-text {
  margin: 0;
  font-size: 0.92rem;
  line-height: 1.54;
  color: var(--text);
  white-space: pre-wrap;
  word-break: break-word;
}

.empty-state {
  height: 100%;
  min-height: 300px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  text-align: center;
  padding: 1.5rem;
  color: var(--text-muted);
}

.empty-icon {
  display: flex;
  align-items: center;
  gap: 4px;
  margin-bottom: 0.75rem;
}

.empty-icon span {
  width: 4px;
  border-radius: 999px;
  background: var(--border-strong);
}

.empty-icon span:nth-child(1) { height: 12px; }
.empty-icon span:nth-child(2) { height: 24px; background: rgba(56, 189, 248, 0.45); }
.empty-icon span:nth-child(3) { height: 15px; }

.empty-state h3 {
  margin: 0 0 0.35rem;
  font-size: 0.94rem;
  font-weight: 600;
  color: var(--text-secondary);
}

.empty-state p {
  margin: 0;
  max-width: 380px;
  font-size: 0.81rem;
  line-height: 1.5;
}

.chunk-enter-active {
  transition: opacity 0.25s ease, transform 0.25s ease;
}

.chunk-enter-from {
  opacity: 0;
  transform: translateY(6px);
}
</style>
