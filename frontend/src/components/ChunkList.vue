<script setup lang="ts">
import { nextTick, ref, watch } from 'vue'
import type { SessionStatus, TranscriptionChunk } from '../types/transcription'

const props = withDefaults(
  defineProps<{
    chunks: TranscriptionChunk[]
    status: SessionStatus
    autoScroll: boolean
    filterQuery: string
    compact?: boolean
    emptyHint?: string
  }>(),
  {
    compact: false,
    emptyHint: 'Add an HLS .m3u8 URL or local audio path and click Start to stream live chunks.',
  },
)

const containerRef = ref<HTMLElement | null>(null)
const copiedKey = ref<string | null>(null)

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

async function copyChunk(chunk: TranscriptionChunk) {
  const key = chunk.id || `${chunk.index}-${chunk.timestamp}`
  try {
    await navigator.clipboard.writeText(chunk.text)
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
    if (el) {
      el.scrollTo({ top: el.scrollHeight, behavior: 'smooth' })
    }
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
      <h3 v-else-if="status === 'STREAMING'">Listening for radio traffic…</h3>
      <h3 v-else-if="status === 'LOADING_MODEL'">Preparing transcription model…</h3>
      <h3 v-else>No transcript chunks yet</h3>
      <p v-if="!filterQuery">{{ emptyHint }}</p>
    </div>

    <TransitionGroup v-else name="chunk" tag="div" class="chunks-stack">
      <article
        v-for="chunk in chunks"
        :key="chunk.id || `${chunk.index}-${chunk.timestamp}`"
        class="chunk-card"
      >
        <header class="chunk-meta">
          <div class="meta-left">
            <span class="chunk-index">#{{ String(chunk.index).padStart(3, '0') }}</span>
            <span class="meta-item">{{ formatTimestamp(chunk.timestamp) }}</span>
            <span v-if="chunk.language" class="lang-pill">{{ chunk.language }}</span>
            <span class="meta-item duration">{{ chunk.durationSec.toFixed(2) }}s</span>
          </div>
          <button
            type="button"
            class="copy-btn"
            @click="copyChunk(chunk)"
            :title="`Copy chunk #${chunk.index}`"
          >
            {{ copiedKey === (chunk.id || `${chunk.index}-${chunk.timestamp}`) ? 'Copied' : 'Copy' }}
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
  padding: 1rem 1.25rem 1.25rem;
  min-height: 360px;
  max-height: 62vh;
}

.chunk-list.compact {
  padding: 0.75rem 0.85rem 0.9rem;
  min-height: 220px;
  max-height: 360px;
}

.chunks-stack {
  display: flex;
  flex-direction: column;
  gap: 0.55rem;
}

.chunk-card {
  padding: 0.7rem 0.85rem;
  border-radius: var(--radius-sm);
  background: var(--bg-panel);
  border: 1px solid var(--border);
  transition: border-color 0.15s ease, background 0.15s ease;
}

.chunk-card:hover {
  border-color: var(--border-strong);
  background: #141a24;
}

.chunk-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  margin-bottom: 0.35rem;
}

.meta-left {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.42rem;
}

.chunk-index {
  font-family: var(--font-mono);
  font-size: 0.7rem;
  font-weight: 600;
  color: var(--accent);
}

.meta-item {
  font-family: var(--font-mono);
  font-size: 0.7rem;
  color: var(--text-muted);
}

.duration {
  color: var(--text-secondary);
}

.lang-pill {
  font-size: 0.64rem;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  padding: 0.08rem 0.38rem;
  border-radius: 999px;
  background: rgba(34, 197, 94, 0.12);
  color: #4ade80;
  border: 1px solid rgba(34, 197, 94, 0.25);
}

.copy-btn {
  padding: 0.16rem 0.48rem;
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
  font-size: 0.9rem;
  line-height: 1.5;
  color: var(--text);
  white-space: pre-wrap;
  word-break: break-word;
}

.empty-state {
  height: 100%;
  min-height: 185px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  text-align: center;
  padding: 1.2rem;
  color: var(--text-muted);
}

.empty-icon {
  display: flex;
  align-items: center;
  gap: 4px;
  margin-bottom: 0.7rem;
}

.empty-icon span {
  width: 4px;
  border-radius: 999px;
  background: var(--border-strong);
}

.empty-icon span:nth-child(1) { height: 12px; }
.empty-icon span:nth-child(2) { height: 22px; background: rgba(56, 189, 248, 0.45); }
.empty-icon span:nth-child(3) { height: 15px; }

.empty-state h3 {
  margin: 0 0 0.35rem;
  font-size: 0.9rem;
  font-weight: 600;
  color: var(--text-secondary);
}

.empty-state p {
  margin: 0;
  max-width: 340px;
  font-size: 0.79rem;
  line-height: 1.48;
}

.chunk-enter-active {
  transition: opacity 0.25s ease, transform 0.25s ease;
}

.chunk-enter-from {
  opacity: 0;
  transform: translateY(6px);
}
</style>
