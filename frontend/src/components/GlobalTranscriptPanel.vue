<script setup lang="ts">
import { computed, ref } from 'vue'
import type { GlobalTranscriptionChunk, Team } from '../types/transcription'
import ChunkList from './ChunkList.vue'
import TranscriptView from './TranscriptView.vue'

const props = defineProps<{
  teams: Team[]
  chunks: GlobalTranscriptionChunk[]
  activeStreamCount: number
  loadingStreamCount: number
  selectedTeamId: string | null
  selectedStreamId: string | null
  pendingGlobal: boolean
}>()

const emit = defineEmits<{
  selectTeam: [teamId: string | null]
  selectStream: [streamId: string | null]
  clearAll: []
}>()

const activeTab = ref<'chunks' | 'transcript'>('chunks')
const searchQuery = ref('')
const autoScroll = ref(true)
const sortOrder = ref<'asc' | 'desc'>('asc')

const streamSelectValue = computed({
  get(): string {
    if (props.selectedStreamId) return `stream:${props.selectedStreamId}`
    if (props.selectedTeamId) return `team:${props.selectedTeamId}`
    return ''
  },
  set(value: string) {
    if (value.startsWith('stream:')) {
      emit('selectStream', value.slice('stream:'.length))
    } else if (value.startsWith('team:')) {
      emit('selectTeam', value.slice('team:'.length))
    } else {
      emit('selectTeam', null)
    }
  },
})

const activeFilterLabel = computed<string | null>(() => {
  if (props.selectedStreamId) {
    for (const team of props.teams) {
      const driver = team.drivers.find((d) => d.id === props.selectedStreamId)
      if (driver) {
        const badge = driver.carNumber ? `#${driver.carNumber}` : `D${driver.slot}`
        return `${team.name} · ${badge} ${driver.name}`
      }
    }
  }
  if (props.selectedTeamId) {
    const team = props.teams.find((t) => t.id === props.selectedTeamId)
    if (team) return `${team.name} (all drivers)`
  }
  return null
})

const hasStreamFilter = computed(() => Boolean(props.selectedTeamId || props.selectedStreamId))

const filteredChunks = computed(() => {
  const q = searchQuery.value.trim().toLowerCase()
  const matched = props.chunks.filter((chunk) => {
    if (props.selectedStreamId && chunk.streamId !== props.selectedStreamId) return false
    if (props.selectedTeamId && chunk.teamId !== props.selectedTeamId) return false
    if (!q) return true
    return (
      chunk.text.toLowerCase().includes(q) ||
      chunk.teamName.toLowerCase().includes(q) ||
      chunk.driverName.toLowerCase().includes(q) ||
      (chunk.carNumber?.toLowerCase().includes(q) ?? false) ||
      (chunk.language?.toLowerCase().includes(q) ?? false) ||
      String(chunk.index).includes(q)
    )
  })
  return sortOrder.value === 'desc' ? [...matched].reverse() : matched
})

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

const transcriptText = computed(() =>
  filteredChunks.value
    .map((chunk) => {
      const badge = chunk.carNumber ? `#${chunk.carNumber}` : `D${chunk.driverSlot}`
      return `[${formatTimestamp(chunk.timestamp)}] ${chunk.teamName} · ${badge} ${chunk.driverName}: ${chunk.text}`
    })
    .join('\n'),
)

const downloadPrefix = computed(() => {
  if (activeFilterLabel.value) {
    return `audiolab-${activeFilterLabel.value}`
  }
  return 'audiolab-all-streams'
})

function sortedDrivers(team: Team) {
  return [...team.drivers].sort((a, b) => a.slot - b.slot)
}

function toggleSortOrder() {
  sortOrder.value = sortOrder.value === 'asc' ? 'desc' : 'asc'
}

function clearStreamFilter() {
  emit('selectTeam', null)
}
</script>

<template>
  <section class="global-panel" aria-label="Global transcription list">
    <header class="panel-header">
      <div class="title-row">
        <div class="title-group">
          <span
            class="live-dot"
            :class="{ active: activeStreamCount > 0 }"
            aria-hidden="true"
          ></span>
          <h2 class="panel-title">Global Transcription Feed</h2>
          <span class="count-pill">
            <template v-if="hasStreamFilter || searchQuery.trim()">
              {{ filteredChunks.length }} / {{ chunks.length }}
            </template>
            <template v-else>
              {{ chunks.length }} chunks
            </template>
          </span>
        </div>

        <div class="header-right">
          <div class="tabs" role="tablist" aria-label="Global transcript view">
            <button
              type="button"
              role="tab"
              :aria-selected="activeTab === 'chunks'"
              class="tab"
              :class="{ active: activeTab === 'chunks' }"
              @click="activeTab = 'chunks'"
            >
              Chunks
              <span class="tab-count">{{ filteredChunks.length }}</span>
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

          <button
            type="button"
            class="btn btn-ghost danger-hover"
            :disabled="chunks.length === 0 || pendingGlobal"
            title="Clear transcripts for all teams and drivers"
            @click="emit('clearAll')"
          >
            Clear all
          </button>
        </div>
      </div>

      <div class="toolbar">
        <input
          v-model="searchQuery"
          type="search"
          class="search-input"
          placeholder="Search transcripts, teams, drivers, or language…"
          aria-label="Search global transcription list"
        />

        <select
          v-model="streamSelectValue"
          class="stream-select"
          aria-label="Filter by team or driver stream"
        >
          <option value="">All teams &amp; drivers</option>
          <optgroup v-for="team in teams" :key="team.id" :label="team.name">
            <option :value="`team:${team.id}`">{{ team.name }} — all drivers</option>
            <option
              v-for="driver in sortedDrivers(team)"
              :key="driver.id"
              :value="`stream:${driver.id}`"
            >
              {{ driver.carNumber ? `#${driver.carNumber}` : `D${driver.slot}` }} {{ driver.name }}
            </option>
          </optgroup>
        </select>

        <button
          type="button"
          class="btn btn-ghost sort-btn"
          :title="sortOrder === 'asc' ? 'Showing oldest first — click for newest first' : 'Showing newest first — click for oldest first'"
          @click="toggleSortOrder"
        >
          {{ sortOrder === 'asc' ? 'Oldest first ↑' : 'Newest first ↓' }}
        </button>

        <label
          v-if="activeTab === 'chunks'"
          class="toggle"
          title="Auto-scroll when new transcription chunks arrive"
        >
          <input v-model="autoScroll" type="checkbox" />
          <span>Auto-scroll</span>
        </label>
      </div>

      <div v-if="activeFilterLabel" class="filter-chip-row">
        <span class="filter-chip">
          Filtered: <strong>{{ activeFilterLabel }}</strong>
          <button
            type="button"
            class="chip-close"
            aria-label="Clear stream filter"
            @click="clearStreamFilter"
          >
            &times;
          </button>
        </span>
      </div>
    </header>

    <div class="panel-body">
      <ChunkList
        v-if="activeTab === 'chunks'"
        :chunks="filteredChunks"
        :active-stream-count="activeStreamCount"
        :loading-stream-count="loadingStreamCount"
        :auto-scroll="autoScroll"
        :sort-order="sortOrder"
        :filter-query="searchQuery.trim()"
        :has-active-filter="hasStreamFilter"
      />
      <TranscriptView
        v-else
        :full-text="transcriptText"
        :download-prefix="downloadPrefix"
      />
    </div>
  </section>
</template>

<style scoped>
.global-panel {
  display: flex;
  flex-direction: column;
  min-width: 0;
  background: var(--bg-elevated);
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  overflow: hidden;
  min-height: 560px;
  max-height: calc(100vh - 150px);
}

.panel-header {
  display: flex;
  flex-direction: column;
  gap: 0.65rem;
  padding: 0.9rem 1.15rem;
  background: rgba(20, 24, 33, 0.9);
  border-bottom: 1px solid var(--border);
}

.title-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0.65rem;
}

.title-group {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.55rem;
}

.live-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--text-muted);
}

.live-dot.active {
  background: var(--live);
  box-shadow: 0 0 8px rgba(34, 197, 94, 0.6);
  animation: pulse 1.6s ease-in-out infinite;
}

@keyframes pulse {
  0%, 100% { opacity: 1; transform: scale(1); }
  50% { opacity: 0.45; transform: scale(0.82); }
}

.panel-title {
  margin: 0;
  font-size: 1.02rem;
  font-weight: 700;
  letter-spacing: -0.015em;
}

.count-pill {
  font-family: var(--font-mono);
  font-size: 0.7rem;
  font-weight: 600;
  padding: 0.14rem 0.5rem;
  border-radius: 999px;
  background: var(--accent-soft);
  color: var(--accent);
  border: 1px solid rgba(56, 189, 248, 0.25);
}

.header-right {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.5rem;
}

.tabs {
  display: inline-flex;
  align-items: center;
  gap: 0.2rem;
  padding: 0.2rem;
  border-radius: 8px;
  background: var(--bg-input);
  border: 1px solid var(--border);
}

.tab {
  display: inline-flex;
  align-items: center;
  gap: 0.36rem;
  padding: 0.28rem 0.65rem;
  border-radius: 6px;
  border: none;
  background: transparent;
  color: var(--text-secondary);
  font-size: 0.76rem;
  font-weight: 550;
}

.tab.active {
  background: var(--bg-hover);
  color: var(--text);
}

.tab-count {
  font-family: var(--font-mono);
  font-size: 0.66rem;
  padding: 0.04rem 0.34rem;
  border-radius: 999px;
  background: var(--accent-soft);
  color: var(--accent);
}

.toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.55rem;
}

.search-input {
  height: 34px;
  flex: 1 1 220px;
  padding: 0 0.75rem;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border);
  background: var(--bg-input);
  color: var(--text);
  font-size: 0.81rem;
  outline: none;
}

.search-input:focus,
.stream-select:focus {
  border-color: var(--accent);
}

.stream-select {
  height: 34px;
  max-width: 240px;
  padding: 0 0.6rem;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border);
  background: var(--bg-input);
  color: var(--text);
  font-size: 0.79rem;
  outline: none;
}

.btn {
  height: 32px;
  padding: 0 0.72rem;
  border-radius: 7px;
  font-size: 0.75rem;
  font-weight: 600;
  border: 1px solid var(--border);
  white-space: nowrap;
}

.btn-ghost {
  background: var(--bg-panel);
  color: var(--text-secondary);
}

.btn-ghost:hover:not(:disabled) {
  color: var(--text);
  border-color: var(--border-strong);
  background: var(--bg-hover);
}

.sort-btn {
  height: 34px;
  font-family: var(--font-mono);
  font-size: 0.72rem;
}

.danger-hover:hover:not(:disabled) {
  color: #fda4af;
  border-color: rgba(244, 63, 94, 0.35);
  background: var(--danger-soft);
}

.toggle {
  display: inline-flex;
  align-items: center;
  gap: 0.34rem;
  font-size: 0.76rem;
  color: var(--text-secondary);
  cursor: pointer;
  user-select: none;
  margin-left: auto;
}

.toggle input {
  accent-color: var(--accent);
  margin: 0;
}

.filter-chip-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.45rem;
}

.filter-chip {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  padding: 0.18rem 0.5rem 0.18rem 0.65rem;
  border-radius: 999px;
  font-size: 0.74rem;
  color: var(--accent);
  background: var(--accent-soft);
  border: 1px solid rgba(56, 189, 248, 0.3);
}

.chip-close {
  border: none;
  background: transparent;
  color: inherit;
  font-size: 0.95rem;
  line-height: 1;
  padding: 0 0.15rem;
  opacity: 0.8;
}

.chip-close:hover {
  opacity: 1;
}

.panel-body {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
}

@media (max-width: 1024px) {
  .global-panel {
    min-height: 460px;
    max-height: 75vh;
  }

  .toggle {
    margin-left: 0;
  }
}
</style>
