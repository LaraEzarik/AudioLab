<script setup lang="ts">
import { computed } from 'vue'
import type { DriverStream, Team } from '../types/transcription'
import DriverPane from './DriverPane.vue'

const props = defineProps<{
  team: Team
  pendingTeam: boolean
  pendingDrivers: Set<string>
  selectedTeamId: string | null
  selectedStreamId: string | null
  isDriverBusy: (driver: DriverStream) => boolean
}>()

const emit = defineEmits<{
  editTeam: [team: Team]
  deleteTeam: [team: Team]
  startTeam: [teamId: string]
  stopTeam: [teamId: string]
  clearTeam: [teamId: string]
  startDriver: [streamId: string]
  stopDriver: [streamId: string]
  clearDriver: [streamId: string]
  selectTeam: [teamId: string]
  selectDriver: [streamId: string]
}>()

const sortedDrivers = computed(() =>
  [...props.team.drivers].sort((a, b) => a.slot - b.slot),
)

const busyCount = computed(() =>
  props.team.drivers.filter((driver) => props.isDriverBusy(driver)).length,
)

const startableCount = computed(() =>
  props.team.drivers.filter(
    (driver) => Boolean(driver.hlsUrl?.trim()) && !props.isDriverBusy(driver),
  ).length,
)

const totalChunks = computed(() =>
  props.team.drivers.reduce((sum, driver) => sum + driver.chunks.length, 0),
)

const isTeamSelected = computed(
  () => props.selectedTeamId === props.team.id && !props.selectedStreamId,
)
</script>

<template>
  <section
    class="team-card"
    :class="{ selected: isTeamSelected }"
    :style="{ '--team-color': team.color }"
  >
    <header class="team-header">
      <button
        type="button"
        class="team-title-btn"
        :title="isTeamSelected ? 'Click to show all streams' : `Filter global feed to ${team.name}`"
        @click="emit('selectTeam', team.id)"
      >
        <span class="color-bar" aria-hidden="true"></span>
        <span class="team-name">{{ team.name }}</span>
        <span class="team-pill" :class="{ live: busyCount > 0 }">
          {{ busyCount }}/2 live
        </span>
        <span class="team-meta">{{ totalChunks }}</span>
      </button>

      <div class="team-controls">
        <button
          type="button"
          class="btn btn-live"
          :disabled="pendingTeam || startableCount === 0"
          title="Start both driver streams that have URLs configured"
          @click="emit('startTeam', team.id)"
        >
          Start
        </button>
        <button
          type="button"
          class="btn btn-danger"
          :disabled="pendingTeam || busyCount === 0"
          title="Stop both driver streams"
          @click="emit('stopTeam', team.id)"
        >
          Stop
        </button>
        <button
          type="button"
          class="btn btn-ghost"
          :disabled="pendingTeam || totalChunks === 0"
          title="Clear chunks for both drivers in this team"
          @click="emit('clearTeam', team.id)"
        >
          Clear
        </button>
        <button
          type="button"
          class="btn btn-ghost"
          :disabled="pendingTeam"
          @click="emit('editTeam', team)"
        >
          Edit
        </button>
        <button
          type="button"
          class="btn btn-icon-danger"
          :disabled="pendingTeam"
          title="Delete team"
          @click="emit('deleteTeam', team)"
        >
          Delete
        </button>
      </div>
    </header>

    <div class="drivers-stack">
      <DriverPane
        v-for="driver in sortedDrivers"
        :key="driver.id"
        :driver="driver"
        :team-color="team.color"
        :is-busy="isDriverBusy(driver)"
        :is-pending="pendingTeam || pendingDrivers.has(driver.id)"
        :is-selected="selectedStreamId === driver.id"
        @start="emit('startDriver', $event)"
        @stop="emit('stopDriver', $event)"
        @clear="emit('clearDriver', $event)"
        @edit-team="emit('editTeam', team)"
        @select="emit('selectDriver', $event)"
      />
    </div>
  </section>
</template>

<style scoped>
.team-card {
  display: flex;
  flex-direction: column;
  gap: 0.55rem;
  padding: 0.72rem 0.78rem 0.78rem;
  background: var(--bg-elevated);
  border: 1px solid var(--border);
  border-left: 3px solid var(--team-color, var(--accent));
  border-radius: var(--radius-md);
  transition: border-color 0.15s ease, background 0.15s ease;
}

.team-card.selected {
  border-color: var(--accent);
  border-left-color: var(--team-color, var(--accent));
  background: rgba(56, 189, 248, 0.05);
}

.team-header {
  display: flex;
  flex-direction: column;
  gap: 0.45rem;
}

.team-title-btn {
  display: flex;
  align-items: center;
  gap: 0.48rem;
  width: 100%;
  padding: 0;
  border: none;
  background: transparent;
  color: inherit;
  text-align: left;
  min-width: 0;
}

.team-title-btn:hover .team-name {
  color: var(--accent);
}

.color-bar {
  width: 8.5px;
  height: 8.5px;
  border-radius: 50%;
  flex-shrink: 0;
  background: var(--team-color, var(--accent));
  box-shadow: 0 0 8px color-mix(in srgb, var(--team-color, var(--accent)) 55%, transparent);
}

.team-name {
  font-size: 0.92rem;
  font-weight: 700;
  letter-spacing: -0.015em;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  transition: color 0.15s ease;
}

.team-pill {
  flex-shrink: 0;
  font-family: var(--font-mono);
  font-size: 0.64rem;
  font-weight: 600;
  padding: 0.1rem 0.42rem;
  border-radius: 999px;
  background: rgba(154, 165, 182, 0.1);
  color: var(--text-secondary);
  border: 1px solid var(--border);
}

.team-pill.live {
  background: var(--live-soft);
  color: var(--live);
  border-color: rgba(34, 197, 94, 0.3);
}

.team-meta {
  margin-left: auto;
  flex-shrink: 0;
  font-family: var(--font-mono);
  font-size: 0.66rem;
  color: var(--text-muted);
}

.team-controls {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.3rem;
}

.btn {
  height: 25px;
  padding: 0 0.52rem;
  border-radius: 6px;
  font-size: 0.68rem;
  font-weight: 600;
  border: 1px solid transparent;
  white-space: nowrap;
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

.btn-icon-danger {
  margin-left: auto;
  background: transparent;
  color: var(--text-muted);
  border-color: var(--border);
}

.btn-icon-danger:hover:not(:disabled) {
  color: #fda4af;
  border-color: rgba(244, 63, 94, 0.35);
  background: var(--danger-soft);
}

.drivers-stack {
  display: flex;
  flex-direction: column;
  gap: 0.42rem;
}
</style>
