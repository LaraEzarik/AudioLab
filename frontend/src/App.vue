<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import GlobalSettingsModal from './components/GlobalSettingsModal.vue'
import GlobalTranscriptPanel from './components/GlobalTranscriptPanel.vue'
import StatusHeader from './components/StatusHeader.vue'
import TeamCard from './components/TeamCard.vue'
import TeamFormModal from './components/TeamFormModal.vue'
import { useTeams } from './composables/useTeams'
import type {
  CreateTeamInput,
  GlobalSettingsInput,
  Team,
  UpdateTeamInput,
} from './types/transcription'

const {
  teams,
  settings,
  inferenceQueueDepth,
  connectionState,
  actionError,
  hasLoadedInitial,
  pendingDrivers,
  pendingTeams,
  pendingGlobal,
  teamCount,
  streamCount,
  activeStreamCount,
  loadingStreamCount,
  startableStreamCount,
  totalChunkCount,
  totalWordCount,
  avgInferenceSec,
  allChunks,
  isDriverBusy,
  updateSettings,
  createTeam,
  updateTeam,
  deleteTeam,
  startDriver,
  stopDriver,
  startTeam,
  stopTeam,
  startAll,
  stopAll,
  clearDriverChunks,
  clearTeamChunks,
  clearAllChunks,
  clearActionError,
} = useTeams()

const showSettingsModal = ref(false)
const showTeamModal = ref(false)
const editingTeam = ref<Team | null>(null)
const liveOnly = ref(false)
const selectedTeamId = ref<string | null>(null)
const selectedStreamId = ref<string | null>(null)

const filteredTeams = computed(() => {
  if (!liveOnly.value) return teams.value
  return teams.value.filter((team) => team.drivers.some((driver) => isDriverBusy(driver)))
})

watch(teams, (nextTeams) => {
  if (selectedTeamId.value && !nextTeams.some((team) => team.id === selectedTeamId.value)) {
    selectedTeamId.value = null
  }
  if (
    selectedStreamId.value &&
    !nextTeams.some((team) => team.drivers.some((driver) => driver.id === selectedStreamId.value))
  ) {
    selectedStreamId.value = null
  }
})

function handleSelectTeam(teamId: string | null) {
  if (!teamId) {
    selectedTeamId.value = null
    selectedStreamId.value = null
    return
  }
  if (selectedTeamId.value === teamId && !selectedStreamId.value) {
    selectedTeamId.value = null
    return
  }
  selectedTeamId.value = teamId
  selectedStreamId.value = null
}

function handleSelectStream(streamId: string | null) {
  if (!streamId || selectedStreamId.value === streamId) {
    selectedStreamId.value = null
    selectedTeamId.value = null
    return
  }
  selectedTeamId.value = null
  selectedStreamId.value = streamId
}

function openAddTeam() {
  editingTeam.value = null
  showTeamModal.value = true
}

function openEditTeam(team: Team) {
  editingTeam.value = team
  showTeamModal.value = true
}

async function handleSaveSettings(input: GlobalSettingsInput) {
  const ok = await updateSettings(input)
  if (ok) showSettingsModal.value = false
}

async function handleCreateTeam(input: CreateTeamInput) {
  const ok = await createTeam(input)
  if (ok) showTeamModal.value = false
}

async function handleUpdateTeam(id: string, input: UpdateTeamInput) {
  const ok = await updateTeam(id, input)
  if (ok) {
    showTeamModal.value = false
    editingTeam.value = null
  }
}

async function handleDeleteTeam(team: Team) {
  const confirmed = window.confirm(
    `Delete "${team.name}" and both of its driver streams and transcripts?`,
  )
  if (!confirmed) return
  await deleteTeam(team.id)
}

function handleClearTeam(teamId: string) {
  void clearTeamChunks(teamId)
}

async function handleClearAll() {
  const confirmed = window.confirm(
    'Clear all transcript chunks across every team and driver stream?',
  )
  if (!confirmed) return
  await clearAllChunks()
}
</script>

<template>
  <main class="shell">
    <StatusHeader
      :connection-state="connectionState"
      :team-count="teamCount"
      :stream-count="streamCount"
      :active-stream-count="activeStreamCount"
      :startable-stream-count="startableStreamCount"
      :total-chunk-count="totalChunkCount"
      :total-word-count="totalWordCount"
      :avg-inference-sec="avgInferenceSec"
      :inference-queue-depth="inferenceQueueDepth"
      :pending-global="pendingGlobal"
      @add-team="openAddTeam"
      @open-settings="showSettingsModal = true"
      @start-all="startAll"
      @stop-all="stopAll"
    />

    <div v-if="actionError" class="error-banner" role="alert">
      <span><strong>Error:</strong> {{ actionError }}</span>
      <button type="button" class="dismiss-btn" @click="clearActionError">Dismiss</button>
    </div>

    <section v-if="!hasLoadedInitial" class="empty-card">
      <p>Loading workspace…</p>
    </section>

    <section v-else-if="teams.length === 0" class="empty-card">
      <div class="empty-bars" aria-hidden="true">
        <span></span><span></span><span></span><span></span>
      </div>
      <h2>No teams configured yet</h2>
      <p>
        Create your first team with two driver HLS streams. Teams, configurations, and transcripts
        are automatically persisted in SQLite.
      </p>
      <button type="button" class="cta-btn" @click="openAddTeam">
        + Add your first team
      </button>
    </section>

    <section v-else class="workspace-layout">
      <aside class="streams-sidebar" aria-label="Teams and driver streams">
        <header class="sidebar-header">
          <div class="sidebar-title-row">
            <h2 class="sidebar-title">Streams</h2>
            <button
              v-if="selectedTeamId || selectedStreamId"
              type="button"
              class="reset-filter-btn"
              @click="handleSelectTeam(null)"
            >
              Show all
            </button>
            <label class="toggle">
              <input v-model="liveOnly" type="checkbox" />
              <span>Live only</span>
            </label>
          </div>
          <p class="defaults-hint">
            Defaults: <code>{{ settings.modelId }}</code> &middot;
            {{ settings.language || 'Auto-detect' }} &middot;
            {{ settings.chunkSizeSec }}s / {{ settings.overlapSec }}s
          </p>
        </header>

        <div v-if="filteredTeams.length === 0" class="sidebar-empty">
          No live teams right now.
        </div>

        <div v-else class="teams-list">
          <TeamCard
            v-for="team in filteredTeams"
            :key="team.id"
            :team="team"
            :pending-team="pendingTeams.has(team.id)"
            :pending-drivers="pendingDrivers"
            :selected-team-id="selectedTeamId"
            :selected-stream-id="selectedStreamId"
            :is-driver-busy="isDriverBusy"
            @edit-team="openEditTeam"
            @delete-team="handleDeleteTeam"
            @start-team="startTeam"
            @stop-team="stopTeam"
            @clear-team="handleClearTeam"
            @start-driver="startDriver"
            @stop-driver="stopDriver"
            @clear-driver="clearDriverChunks"
            @select-team="handleSelectTeam"
            @select-driver="handleSelectStream"
          />
        </div>
      </aside>

      <GlobalTranscriptPanel
        :teams="teams"
        :chunks="allChunks"
        :active-stream-count="activeStreamCount"
        :loading-stream-count="loadingStreamCount"
        :selected-team-id="selectedTeamId"
        :selected-stream-id="selectedStreamId"
        :pending-global="pendingGlobal"
        @select-team="handleSelectTeam"
        @select-stream="handleSelectStream"
        @clear-all="handleClearAll"
      />
    </section>

    <GlobalSettingsModal
      :open="showSettingsModal"
      :settings="settings"
      :saving="pendingGlobal"
      @close="showSettingsModal = false"
      @save="handleSaveSettings"
    />

    <TeamFormModal
      :open="showTeamModal"
      :team="editingTeam"
      :global-settings="settings"
      :saving="pendingGlobal || (editingTeam ? pendingTeams.has(editingTeam.id) : false)"
      @close="showTeamModal = false"
      @create="handleCreateTeam"
      @update="handleUpdateTeam"
    />
  </main>
</template>

<style scoped>
.shell {
  max-width: 1600px;
  margin: 0 auto;
  padding: 1.25rem 1.25rem 2rem;
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

.error-banner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  padding: 0.72rem 1rem;
  border-radius: var(--radius-md);
  background: var(--danger-soft);
  border: 1px solid rgba(244, 63, 94, 0.35);
  color: #fda4af;
  font-size: 0.84rem;
}

.dismiss-btn {
  padding: 0.25rem 0.65rem;
  border-radius: 6px;
  border: 1px solid rgba(244, 63, 94, 0.35);
  background: transparent;
  color: #fecdd3;
  font-size: 0.75rem;
  font-weight: 550;
}

.workspace-layout {
  display: grid;
  grid-template-columns: 380px minmax(0, 1fr);
  gap: 1rem;
  align-items: start;
}

.streams-sidebar {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
  max-height: calc(100vh - 150px);
  overflow-y: auto;
  padding-right: 0.15rem;
}

.sidebar-header {
  display: flex;
  flex-direction: column;
  gap: 0.35rem;
  padding: 0.75rem 0.9rem;
  background: rgba(20, 24, 33, 0.78);
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
}

.sidebar-title-row {
  display: flex;
  align-items: center;
  gap: 0.5rem;
}

.sidebar-title {
  margin: 0;
  font-size: 0.88rem;
  font-weight: 700;
  letter-spacing: -0.01em;
}

.reset-filter-btn {
  padding: 0.14rem 0.48rem;
  border-radius: 999px;
  border: 1px solid rgba(56, 189, 248, 0.3);
  background: var(--accent-soft);
  color: var(--accent);
  font-size: 0.68rem;
  font-weight: 600;
}

.toggle {
  margin-left: auto;
  display: inline-flex;
  align-items: center;
  gap: 0.36rem;
  font-size: 0.74rem;
  color: var(--text-secondary);
  cursor: pointer;
  user-select: none;
}

.toggle input {
  accent-color: var(--accent);
  margin: 0;
}

.defaults-hint {
  margin: 0;
  font-size: 0.71rem;
  color: var(--text-muted);
  line-height: 1.4;
}

.defaults-hint code {
  font-family: var(--font-mono);
  font-size: 0.68rem;
  color: var(--text-secondary);
  background: rgba(255, 255, 255, 0.04);
  padding: 0.06rem 0.28rem;
  border-radius: 4px;
}

.sidebar-empty {
  padding: 1.25rem 1rem;
  text-align: center;
  font-size: 0.8rem;
  color: var(--text-muted);
  background: var(--bg-elevated);
  border: 1px dashed var(--border-strong);
  border-radius: var(--radius-md);
}

.teams-list {
  display: flex;
  flex-direction: column;
  gap: 0.72rem;
}

.empty-card {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  text-align: center;
  gap: 0.75rem;
  min-height: 320px;
  padding: 2.5rem 1.5rem;
  background: var(--bg-elevated);
  border: 1px dashed var(--border-strong);
  border-radius: var(--radius-lg);
  color: var(--text-secondary);
}

.empty-card h2 {
  margin: 0;
  font-size: 1.2rem;
  font-weight: 650;
  color: var(--text);
}

.empty-card p {
  margin: 0;
  max-width: 460px;
  font-size: 0.88rem;
  line-height: 1.55;
  color: var(--text-muted);
}

.empty-bars {
  display: flex;
  align-items: center;
  gap: 5px;
  margin-bottom: 0.25rem;
}

.empty-bars span {
  width: 5px;
  border-radius: 999px;
  background: var(--accent);
  opacity: 0.55;
}

.empty-bars span:nth-child(1) { height: 14px; }
.empty-bars span:nth-child(2) { height: 28px; opacity: 0.85; }
.empty-bars span:nth-child(3) { height: 18px; }
.empty-bars span:nth-child(4) { height: 24px; opacity: 0.7; }

.cta-btn {
  margin-top: 0.45rem;
  height: 40px;
  padding: 0 1.25rem;
  border-radius: var(--radius-sm);
  border: none;
  background: var(--accent);
  color: #061018;
  font-size: 0.86rem;
  font-weight: 650;
}

.cta-btn:hover {
  background: #67d0ff;
}

@media (max-width: 1024px) {
  .workspace-layout {
    grid-template-columns: 1fr;
  }

  .streams-sidebar {
    max-height: 360px;
    padding-right: 0;
  }
}

@media (max-width: 720px) {
  .shell {
    padding: 0.85rem 0.75rem 1.75rem;
  }
}
</style>
