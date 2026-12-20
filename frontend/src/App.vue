<script setup lang="ts">
import { computed, ref } from 'vue'
import ChunkList from './components/ChunkList.vue'
import StatusHeader from './components/StatusHeader.vue'
import StreamControls from './components/StreamControls.vue'
import TranscriptView from './components/TranscriptView.vue'
import { useTranscription } from './composables/useTranscription'

const {
  session,
  chunks,
  fullText,
  chunkCount,
  wordCount,
  avgInferenceSec,
  connectionState,
  actionError,
  isSubmitting,
  isBusy,
  startTranscription,
  stopTranscription,
  clearChunks,
} = useTranscription()

const activeTab = ref<'chunks' | 'transcript'>('chunks')
const filterQuery = ref('')
const autoScroll = ref(true)

const combinedError = computed(() => actionError.value || session.value.error)

const filteredChunks = computed(() => {
  const q = filterQuery.value.trim().toLowerCase()
  if (!q) return chunks.value
  return chunks.value.filter(
    (chunk) =>
      chunk.text.toLowerCase().includes(q) ||
      (chunk.language?.toLowerCase().includes(q) ?? false) ||
      String(chunk.index).includes(q),
  )
})
</script>

<template>
  <main class="shell">
    <StatusHeader
      :status="session.status"
      :connection-state="connectionState"
      :chunk-count="chunkCount"
      :word-count="wordCount"
      :avg-inference-sec="avgInferenceSec"
    />

    <StreamControls
      :session="session"
      :status="session.status"
      :is-busy="isBusy"
      :is-submitting="isSubmitting"
      :error-message="combinedError"
      @start="startTranscription"
      @stop="stopTranscription"
    />

    <section class="feed-card">
      <div class="feed-toolbar">
        <div class="tabs" role="tablist" aria-label="Transcript view">
          <button
            type="button"
            role="tab"
            :aria-selected="activeTab === 'chunks'"
            class="tab"
            :class="{ active: activeTab === 'chunks' }"
            @click="activeTab = 'chunks'"
          >
            Live Chunks
            <span class="tab-count">{{ chunkCount }}</span>
          </button>
          <button
            type="button"
            role="tab"
            :aria-selected="activeTab === 'transcript'"
            class="tab"
            :class="{ active: activeTab === 'transcript' }"
            @click="activeTab = 'transcript'"
          >
            Full Transcript
          </button>
        </div>

        <div class="toolbar-right">
          <input
            v-if="activeTab === 'chunks'"
            v-model="filterQuery"
            type="search"
            class="filter-input"
            placeholder="Filter chunks…"
            aria-label="Filter chunks"
          />

          <label v-if="activeTab === 'chunks'" class="toggle">
            <input v-model="autoScroll" type="checkbox" />
            <span>Auto-scroll</span>
          </label>

          <button
            type="button"
            class="clear-btn"
            :disabled="chunkCount === 0 || isSubmitting"
            @click="clearChunks"
          >
            Clear
          </button>
        </div>
      </div>

      <ChunkList
        v-if="activeTab === 'chunks'"
        :chunks="filteredChunks"
        :status="session.status"
        :auto-scroll="autoScroll"
        :filter-query="filterQuery"
      />
      <TranscriptView v-else :full-text="fullText" />
    </section>
  </main>
</template>

<style scoped>
.shell {
  max-width: 1080px;
  margin: 0 auto;
  padding: 1.5rem 1.25rem 2.5rem;
  display: flex;
  flex-direction: column;
  gap: 1.1rem;
}

.feed-card {
  display: flex;
  flex-direction: column;
  background: var(--bg-elevated);
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  overflow: hidden;
}

.feed-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0.85rem;
  padding: 0.75rem 1.15rem;
  border-bottom: 1px solid var(--border);
  background: rgba(17, 21, 29, 0.7);
}

.tabs {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  padding: 0.25rem;
  border-radius: var(--radius-md);
  background: var(--bg-input);
  border: 1px solid var(--border);
}

.tab {
  display: inline-flex;
  align-items: center;
  gap: 0.45rem;
  padding: 0.38rem 0.8rem;
  border-radius: var(--radius-sm);
  border: none;
  background: transparent;
  color: var(--text-secondary);
  font-size: 0.82rem;
  font-weight: 550;
  transition: background 0.15s ease, color 0.15s ease;
}

.tab:hover {
  color: var(--text);
}

.tab.active {
  background: var(--bg-hover);
  color: var(--text);
  box-shadow: inset 0 0 0 1px var(--border-strong);
}

.tab-count {
  font-family: var(--font-mono);
  font-size: 0.7rem;
  padding: 0.08rem 0.38rem;
  border-radius: 999px;
  background: var(--accent-soft);
  color: var(--accent);
}

.toolbar-right {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.7rem;
}

.filter-input {
  height: 32px;
  width: 190px;
  padding: 0 0.7rem;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border);
  background: var(--bg-input);
  color: var(--text);
  font-size: 0.82rem;
  outline: none;
}

.filter-input:focus {
  border-color: var(--accent);
}

.filter-input::placeholder {
  color: var(--text-muted);
}

.toggle {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  font-size: 0.8rem;
  color: var(--text-secondary);
  cursor: pointer;
  user-select: none;
}

.toggle input {
  accent-color: var(--accent);
}

.clear-btn {
  height: 32px;
  padding: 0 0.8rem;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border);
  background: var(--bg-panel);
  color: var(--text-secondary);
  font-size: 0.8rem;
  font-weight: 550;
  transition: color 0.15s ease, border-color 0.15s ease, background 0.15s ease;
}

.clear-btn:hover:not(:disabled) {
  color: #fda4af;
  border-color: rgba(244, 63, 94, 0.35);
  background: var(--danger-soft);
}

@media (max-width: 640px) {
  .shell {
    padding: 0.9rem 0.75rem 1.75rem;
  }

  .filter-input {
    width: 140px;
  }
}
</style>
