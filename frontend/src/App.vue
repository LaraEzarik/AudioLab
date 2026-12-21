<script setup lang="ts">
import { computed, ref } from 'vue'
import GlobalSettingsModal from './components/GlobalSettingsModal.vue'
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
  startableStreamCount,
  totalChunkCount,
  totalWordCount,
  avgInferenceSec,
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
  clearActionError,
} = useTeams()

const showSettingsModal = ref(false)
const showTeamModal = ref(false)
const editingTeam = ref<Team | null>(null)
const teamSearch = ref('')
const liveOnly = ref(false)

const filteredTeams = computed(() => {
  const q = teamSearch.value.trim().toLowerCase()
  return teams.value.filter((team) => {
    if (liveOnly.value && !team.drivers.some((driver) => isDriverBusy(driver))) {
      return false
    }
    if (!q) return true
    if (team.name.toLowerCase().includes(q)) return true
    return team.drivers.some(
      (driver) =>
        driver.name.toLowerCase().includes(q) ||
        (driver.carNumber?.toLowerCase().includes(q) ?? false) ||
        driver.fullText.toLowerCase().includes(q),
    )
  })
})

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

    <section v-if="teams.length > 0" class="workspace-bar">
      <input
        v-model="teamSearch"
        type="search"
        class="search-input"
        placeholder="Search teams, drivers, or transcripts…"
        aria-label="Search teams, drivers, or transcripts"
      />
      <label class="toggle">
        <input v-model="liveOnly" type="checkbox" />
        <span>Live teams only</span>
      </label>
      <span class="defaults-hint">
        Defaults: <code>{{ settings.modelId }}</code> &middot;
        {{ settings.language || 'Auto-detect' }} &middot;
        {{ settings.chunkSizeSec }}s / {{ settings.overlapSec }}s
      </span>
    </section>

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

    <section v-else-if="filteredTeams.length === 0" class="empty-card compact">
      <p>No teams match your current filter.</p>
    </section>

    <section v-else class="teams-grid">
      <TeamCard
        v-for="team in filteredTeams"
        :key="team.id"
        :team="team"
        :pending-team="pendingTeams.has(team.id)"
        :pending-drivers="pendingDrivers"
        :is-driver-busy="isDriverBusy"
        @edit-team="openEditTeam"
        @delete-team="handleDeleteTeam"
        @start-team="startTeam"
        @stop-team="stopTeam"
        @clear-team="handleClearTeam"
        @start-driver="startDriver"
        @stop-driver="stopDriver"
        @clear-driver="clearDriverChunks"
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
  max-width: 1520px;
  margin: 0 auto;
  padding: 1.25rem 1.25rem 2.75rem;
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

.workspace-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.85rem;
  padding: 0.65rem 1rem;
  background: rgba(20, 24, 33, 0.65);
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
}

.search-input {
  height: 34px;
  flex: 1 1 240px;
  max-width: 360px;
  padding: 0 0.75rem;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border);
  background: var(--bg-input);
  color: var(--text);
  font-size: 0.82rem;
  outline: none;
}

.search-input:focus {
  border-color: var(--accent);
}

.toggle {
  display: inline-flex;
  align-items: center;
  gap: 0.42rem;
  font-size: 0.8rem;
  color: var(--text-secondary);
  cursor: pointer;
  user-select: none;
}

.toggle input {
  accent-color: var(--accent);
}

.defaults-hint {
  margin-left: auto;
  font-size: 0.76rem;
  color: var(--text-muted);
}

.defaults-hint code {
  font-family: var(--font-mono);
  font-size: 0.73rem;
  color: var(--text-secondary);
  background: rgba(255, 255, 255, 0.04);
  padding: 0.08rem 0.32rem;
  border-radius: 5px;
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

.empty-card.compact {
  min-height: 180px;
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

.teams-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(660px, 1fr));
  gap: 1.15rem;
}

@media (max-width: 720px) {
  .shell {
    padding: 0.85rem 0.75rem 1.75rem;
  }

  .teams-grid {
    grid-template-columns: 1fr;
  }

  .defaults-hint {
    margin-left: 0;
  }
}
</style>
