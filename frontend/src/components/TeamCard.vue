<script setup lang="ts">
import { computed } from 'vue'
import type { DriverStream, Team } from '../types/transcription'
import DriverPane from './DriverPane.vue'

const props = defineProps<{
  team: Team
  pendingTeam: boolean
  pendingDrivers: Set<string>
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
</script>

<template>
  <section class="team-card" :style="{ '--team-color': team.color }">
    <header class="team-header">
      <div class="team-title-wrap">
        <span class="color-bar" aria-hidden="true"></span>
        <h2 class="team-name">{{ team.name }}</h2>
        <span class="team-pill" :class="{ live: busyCount > 0 }">
          {{ busyCount }}/2 live
        </span>
        <span class="team-meta">{{ totalChunks }} chunks</span>
      </div>

      <div class="team-controls">
        <button
          type="button"
          class="btn btn-live"
          :disabled="pendingTeam || startableCount === 0"
          title="Start both driver streams that have URLs configured"
          @click="emit('startTeam', team.id)"
        >
          Start both
        </button>
        <button
          type="button"
          class="btn btn-danger"
          :disabled="pendingTeam || busyCount === 0"
          title="Stop both driver streams"
          @click="emit('stopTeam', team.id)"
        >
          Stop both
        </button>
        <button
          type="button"
          class="btn btn-ghost"
          :disabled="pendingTeam || totalChunks === 0"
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

    <div class="drivers-grid">
      <DriverPane
        v-for="driver in sortedDrivers"
        :key="driver.id"
        :driver="driver"
        :team-name="team.name"
        :team-color="team.color"
        :is-busy="isDriverBusy(driver)"
        :is-pending="pendingTeam || pendingDrivers.has(driver.id)"
        @start="emit('startDriver', $event)"
        @stop="emit('stopDriver', $event)"
        @clear="emit('clearDriver', $event)"
        @edit-team="emit('editTeam', team)"
      />
    </div>
  </section>
</template>

<style scoped>
.team-card {
  display: flex;
  flex-direction: column;
  gap: 0.9rem;
  padding: 1rem 1.05rem 1.1rem;
  background: var(--bg-elevated);
  border: 1px solid var(--border);
  border-top: 3px solid var(--team-color, var(--accent));
  border-radius: var(--radius-lg);
}

.team-header {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0.8rem;
}

.team-title-wrap {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.65rem;
}

.color-bar {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  background: var(--team-color, var(--accent));
  box-shadow: 0 0 10px color-mix(in srgb, var(--team-color, var(--accent)) 55%, transparent);
}

.team-name {
  margin: 0;
  font-size: 1.08rem;
  font-weight: 700;
  letter-spacing: -0.015em;
}

.team-pill {
  font-family: var(--font-mono);
  font-size: 0.7rem;
  font-weight: 600;
  padding: 0.16rem 0.5rem;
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
  font-family: var(--font-mono);
  font-size: 0.72rem;
  color: var(--text-muted);
}

.team-controls {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.42rem;
}

.btn {
  height: 31px;
  padding: 0 0.72rem;
  border-radius: 7px;
  font-size: 0.75rem;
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
  background: transparent;
  color: var(--text-muted);
  border-color: var(--border);
}

.btn-icon-danger:hover:not(:disabled) {
  color: #fda4af;
  border-color: rgba(244, 63, 94, 0.35);
  background: var(--danger-soft);
}

.drivers-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0.9rem;
}

@media (max-width: 860px) {
  .drivers-grid {
    grid-template-columns: 1fr;
  }
}
</style>
