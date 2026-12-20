<script setup lang="ts">
import { nextTick, ref, watch } from 'vue'
import type { SessionStatus, TranscriptionChunk } from '../types/transcription'

const props = defineProps<{
  chunks: TranscriptionChunk[]
  status: SessionStatus
  autoScroll: boolean
  filterQuery: string
}>()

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
  const key = `${chunk.index}-${chunk.timestamp}`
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
  <div ref="containerRef" class="chunk-list">
    <div v-if="chunks.length === 0" class="empty-state">
      <div class="empty-icon" aria-hidden="true">
        <span></span><span></span><span></span>
      </div>
      <h3 v-if="filterQuery">No chunks match "{{ filterQuery }}"</h3>
      <h3 v-else-if="status === 'STREAMING'">Listening for speech chunks…</h3>
      <h3 v-else-if="status === 'LOADING_MODEL'">Preparing transcription model…</h3>
      <h3 v-else>No transcription chunks yet</h3>
      <p v-if="!filterQuery">
        Enter an HLS <code>.m3u8</code> URL or local audio path above and click
        <strong>Start stream</strong> to see live chunks streamed via Ariadne GraphQL subscriptions.
      </p>
    </div>

    <TransitionGroup v-else name="chunk" tag="div" class="chunks-stack">
      <article
        v-for="chunk in chunks"
        :key="`${chunk.index}-${chunk.timestamp}`"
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
            {{ copiedKey === `${chunk.index}-${chunk.timestamp}` ? 'Copied' : 'Copy' }}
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

.chunks-stack {
  display: flex;
  flex-direction: column;
  gap: 0.7rem;
}

.chunk-card {
  padding: 0.9rem 1.05rem;
  border-radius: var(--radius-md);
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
  gap: 0.75rem;
  margin-bottom: 0.5rem;
}

.meta-left {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.55rem;
}

.chunk-index {
  font-family: var(--font-mono);
  font-size: 0.74rem;
  font-weight: 600;
  color: var(--accent);
}

.meta-item {
  font-family: var(--font-mono);
  font-size: 0.74rem;
  color: var(--text-muted);
}

.duration {
  color: var(--text-secondary);
}

.lang-pill {
  font-size: 0.69rem;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  padding: 0.14rem 0.45rem;
  border-radius: 999px;
  background: rgba(34, 197, 94, 0.12);
  color: #4ade80;
  border: 1px solid rgba(34, 197, 94, 0.25);
}

.copy-btn {
  padding: 0.22rem 0.55rem;
  border-radius: 6px;
  font-size: 0.72rem;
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
  font-size: 0.98rem;
  line-height: 1.6;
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
  padding: 2rem;
  color: var(--text-muted);
}

.empty-icon {
  display: flex;
  align-items: center;
  gap: 5px;
  margin-bottom: 1rem;
}

.empty-icon span {
  width: 5px;
  border-radius: 999px;
  background: var(--border-strong);
}

.empty-icon span:nth-child(1) { height: 14px; }
.empty-icon span:nth-child(2) { height: 26px; background: rgba(56, 189, 248, 0.45); }
.empty-icon span:nth-child(3) { height: 18px; }

.empty-state h3 {
  margin: 0 0 0.45rem;
  font-size: 1rem;
  font-weight: 600;
  color: var(--text-secondary);
}

.empty-state p {
  margin: 0;
  max-width: 440px;
  font-size: 0.87rem;
  line-height: 1.55;
}

.empty-state code {
  font-family: var(--font-mono);
  font-size: 0.8rem;
  color: var(--accent);
  background: var(--accent-soft);
  padding: 0.08rem 0.35rem;
  border-radius: 5px;
}

.chunk-enter-active {
  transition: opacity 0.28s ease, transform 0.28s ease;
}

.chunk-enter-from {
  opacity: 0;
  transform: translateY(8px);
}
</style>
