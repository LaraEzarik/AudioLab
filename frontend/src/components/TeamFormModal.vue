<script setup lang="ts">
import { reactive, ref, watch } from 'vue'
import type {
  CreateTeamInput,
  DriverStream,
  GlobalSettings,
  Team,
  UpdateTeamInput,
} from '../types/transcription'

const PRESET_COLORS = [
  '#38bdf8',
  '#ef4444',
  '#f97316',
  '#eab308',
  '#22c55e',
  '#14b8a6',
  '#3b82f6',
  '#a855f7',
  '#ec4899',
]

type LanguageMode = 'inherit' | 'auto' | 'custom'

interface DriverFormState {
  name: string
  carNumber: string
  hlsUrl: string
  showOverrides: boolean
  modelId: string
  languageMode: LanguageMode
  languageCustom: string
  chunkSizeSec: string
  overlapSec: string
  stepMs: string
}

const props = defineProps<{
  open: boolean
  team: Team | null
  globalSettings: GlobalSettings
  saving: boolean
}>()

const emit = defineEmits<{
  close: []
  create: [input: CreateTeamInput]
  update: [id: string, input: UpdateTeamInput]
}>()

const teamName = ref('')
const teamColor = ref('#38bdf8')
const driver1 = reactive<DriverFormState>(emptyDriver())
const driver2 = reactive<DriverFormState>(emptyDriver())

function emptyDriver(): DriverFormState {
  return {
    name: '',
    carNumber: '',
    hlsUrl: '',
    showOverrides: false,
    modelId: '',
    languageMode: 'inherit',
    languageCustom: '',
    chunkSizeSec: '',
    overlapSec: '',
    stepMs: '',
  }
}

function hydrateDriver(target: DriverFormState, driver: DriverStream | undefined) {
  if (!driver) {
    Object.assign(target, emptyDriver())
    return
  }
  let languageMode: LanguageMode = 'inherit'
  let languageCustom = ''
  if (driver.language === '') {
    languageMode = 'auto'
  } else if (driver.language !== null) {
    languageMode = 'custom'
    languageCustom = driver.language
  }

  Object.assign(target, {
    name: driver.name,
    carNumber: driver.carNumber ?? '',
    hlsUrl: driver.hlsUrl ?? '',
    showOverrides: driver.hasOverrides,
    modelId: driver.modelId ?? '',
    languageMode,
    languageCustom,
    chunkSizeSec: driver.chunkSizeSec !== null ? String(driver.chunkSizeSec) : '',
    overlapSec: driver.overlapSec !== null ? String(driver.overlapSec) : '',
    stepMs: driver.stepMs !== null ? String(driver.stepMs) : '',
  })
}

watch(
  () => [props.open, props.team] as const,
  ([isOpen, editingTeam]) => {
    if (!isOpen) return
    if (editingTeam) {
      teamName.value = editingTeam.name
      teamColor.value = editingTeam.color
      const sorted = [...editingTeam.drivers].sort((a, b) => a.slot - b.slot)
      hydrateDriver(driver1, sorted[0])
      hydrateDriver(driver2, sorted[1])
    } else {
      teamName.value = ''
      teamColor.value = PRESET_COLORS[Math.floor(Math.random() * PRESET_COLORS.length)]
      Object.assign(driver1, emptyDriver())
      Object.assign(driver2, emptyDriver())
    }
  },
  { immediate: true },
)

function resetDriverOverrides(target: DriverFormState) {
  target.modelId = ''
  target.languageMode = 'inherit'
  target.languageCustom = ''
  target.chunkSizeSec = ''
  target.overlapSec = ''
  target.stepMs = ''
}

function serializeLanguageOverride(state: DriverFormState): string | null {
  if (state.languageMode === 'inherit') return null
  if (state.languageMode === 'auto') return ''
  const trimmed = state.languageCustom.trim()
  return trimmed ? trimmed : ''
}

function parseOptionalNumber(raw: string): number | null {
  const trimmed = raw.trim()
  if (!trimmed) return null
  const num = Number(trimmed)
  return Number.isFinite(num) ? num : null
}

function serializeDriver(state: DriverFormState) {
  return {
    name: state.name.trim(),
    carNumber: state.carNumber.trim() || null,
    hlsUrl: state.hlsUrl.trim() || null,
    modelId: state.modelId.trim() || null,
    language: serializeLanguageOverride(state),
    chunkSizeSec: parseOptionalNumber(state.chunkSizeSec),
    overlapSec: parseOptionalNumber(state.overlapSec),
    stepMs: parseOptionalNumber(state.stepMs),
  }
}

function handleSubmit() {
  if (!teamName.value.trim() || !driver1.name.trim() || !driver2.name.trim()) return

  const d1 = serializeDriver(driver1)
  const d2 = serializeDriver(driver2)

  if (props.team) {
    emit('update', props.team.id, {
      name: teamName.value.trim(),
      color: teamColor.value,
      driver1: d1,
      driver2: d2,
    })
  } else {
    emit('create', {
      name: teamName.value.trim(),
      color: teamColor.value,
      driver1: d1,
      driver2: d2,
    })
  }
}
</script>

<template>
  <Teleport to="body">
    <div v-if="open" class="modal-backdrop" @click.self="emit('close')">
      <div class="modal-card" role="dialog" aria-modal="true" aria-labelledby="team-modal-title">
        <header class="modal-header">
          <div>
            <h2 id="team-modal-title">{{ team ? `Edit ${team.name}` : 'Add Team' }}</h2>
            <p class="modal-sub">
              Each team tracks two driver radio streams. Leave override fields blank to inherit global defaults.
            </p>
          </div>
          <button type="button" class="close-btn" @click="emit('close')" aria-label="Close">
            &times;
          </button>
        </header>

        <form class="modal-body" @submit.prevent="handleSubmit">
          <div class="team-row">
            <label class="field team-name-field">
              <span>Team name</span>
              <input
                v-model="teamName"
                type="text"
                placeholder="e.g. Scuderia Ferrari"
                required
              />
            </label>

            <div class="field color-field">
              <span>Team accent color</span>
              <div class="color-picker">
                <button
                  v-for="color in PRESET_COLORS"
                  :key="color"
                  type="button"
                  class="swatch"
                  :class="{ active: teamColor.toLowerCase() === color }"
                  :style="{ backgroundColor: color }"
                  :aria-label="`Select color ${color}`"
                  @click="teamColor = color"
                />
                <input
                  v-model="teamColor"
                  type="color"
                  class="color-input"
                  aria-label="Custom team color"
                />
              </div>
            </div>
          </div>

          <div class="drivers-grid">
            <section
              v-for="(entry, idx) in [
                { state: driver1, label: 'Driver 1' },
                { state: driver2, label: 'Driver 2' },
              ]"
              :key="entry.label"
              class="driver-section"
              :style="{ borderTopColor: teamColor }"
            >
              <header class="driver-section-header">
                <span class="slot-tag">Slot {{ idx + 1 }}</span>
                <h3>{{ entry.label }}</h3>
              </header>

              <div class="driver-fields">
                <div class="name-num-row">
                  <label class="field flex-1">
                    <span>Driver name</span>
                    <input
                      v-model="entry.state.name"
                      type="text"
                      :placeholder="idx === 0 ? 'e.g. Charles Leclerc' : 'e.g. Lewis Hamilton'"
                      required
                    />
                  </label>

                  <label class="field num-field">
                    <span>Car #</span>
                    <input
                      v-model="entry.state.carNumber"
                      type="text"
                      :placeholder="idx === 0 ? '16' : '44'"
                    />
                  </label>
                </div>

                <label class="field">
                  <span>HLS stream URL or local audio path</span>
                  <input
                    v-model="entry.state.hlsUrl"
                    type="text"
                    placeholder="https://example.com/driver.m3u8"
                    spellcheck="false"
                  />
                </label>

                <div class="overrides-bar">
                  <button
                    type="button"
                    class="link-btn"
                    @click="entry.state.showOverrides = !entry.state.showOverrides"
                  >
                    {{ entry.state.showOverrides ? 'Hide overrides' : 'Per-driver overrides (optional)' }}
                  </button>
                  <button
                    v-if="entry.state.showOverrides"
                    type="button"
                    class="link-btn muted"
                    @click="resetDriverOverrides(entry.state)"
                  >
                    Reset to defaults
                  </button>
                </div>

                <div v-if="entry.state.showOverrides" class="overrides-grid">
                  <label class="field span-2">
                    <span>Model ID override</span>
                    <input
                      v-model="entry.state.modelId"
                      type="text"
                      :placeholder="`Default: ${globalSettings.modelId}`"
                    />
                  </label>

                  <label class="field span-2">
                    <span>Language override</span>
                    <select v-model="entry.state.languageMode">
                      <option value="inherit">
                        Inherit default ({{ globalSettings.language || 'Auto-detect' }})
                      </option>
                      <option value="auto">Override: Auto-detect</option>
                      <option value="custom">Override: Specific language</option>
                    </select>
                  </label>

                  <label v-if="entry.state.languageMode === 'custom'" class="field span-2">
                    <span>Language name</span>
                    <input
                      v-model="entry.state.languageCustom"
                      type="text"
                      placeholder="e.g. Spanish, Italian, Japanese"
                    />
                  </label>

                  <label class="field">
                    <span>Chunk (sec)</span>
                    <input
                      v-model="entry.state.chunkSizeSec"
                      type="number"
                      min="0.5"
                      max="30"
                      step="0.5"
                      :placeholder="`${globalSettings.chunkSizeSec}`"
                    />
                  </label>

                  <label class="field">
                    <span>Overlap (sec)</span>
                    <input
                      v-model="entry.state.overlapSec"
                      type="number"
                      min="0"
                      max="10"
                      step="0.1"
                      :placeholder="`${globalSettings.overlapSec}`"
                    />
                  </label>

                  <label class="field span-2">
                    <span>Step (ms)</span>
                    <input
                      v-model="entry.state.stepMs"
                      type="number"
                      min="50"
                      max="2000"
                      step="50"
                      :placeholder="`${globalSettings.stepMs}`"
                    />
                  </label>
                </div>
              </div>
            </section>
          </div>

          <footer class="modal-footer">
            <button type="button" class="btn btn-ghost" @click="emit('close')">
              Cancel
            </button>
            <button type="submit" class="btn btn-primary" :disabled="saving">
              {{ saving ? 'Saving…' : team ? 'Save team' : 'Create team' }}
            </button>
          </footer>
        </form>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.modal-backdrop {
  position: fixed;
  inset: 0;
  z-index: 100;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 1rem;
  background: rgba(5, 7, 11, 0.78);
  backdrop-filter: blur(6px);
  overflow-y: auto;
}

.modal-card {
  width: 100%;
  max-width: 860px;
  max-height: 92vh;
  display: flex;
  flex-direction: column;
  background: var(--bg-elevated);
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-lg);
  overflow: hidden;
  box-shadow: 0 24px 64px rgba(0, 0, 0, 0.55);
}

.modal-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 1rem;
  padding: 1.15rem 1.35rem;
  border-bottom: 1px solid var(--border);
}

.modal-header h2 {
  margin: 0;
  font-size: 1.08rem;
  font-weight: 650;
}

.modal-sub {
  margin: 0.25rem 0 0;
  font-size: 0.8rem;
  color: var(--text-muted);
}

.close-btn {
  width: 30px;
  height: 30px;
  border-radius: 8px;
  border: 1px solid var(--border);
  background: var(--bg-panel);
  color: var(--text-secondary);
  font-size: 1.25rem;
  line-height: 1;
}

.close-btn:hover {
  color: var(--text);
  background: var(--bg-hover);
}

.modal-body {
  padding: 1.2rem 1.35rem;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 1.15rem;
}

.team-row {
  display: flex;
  flex-wrap: wrap;
  gap: 1rem;
  align-items: flex-end;
}

.team-name-field {
  flex: 1 1 260px;
}

.color-picker {
  display: flex;
  align-items: center;
  gap: 0.42rem;
  height: 38px;
}

.swatch {
  width: 22px;
  height: 22px;
  border-radius: 50%;
  border: 2px solid transparent;
  padding: 0;
}

.swatch.active {
  border-color: #fff;
  transform: scale(1.1);
}

.color-input {
  width: 30px;
  height: 26px;
  border: 1px solid var(--border);
  border-radius: 6px;
  background: transparent;
  padding: 0;
  cursor: pointer;
}

.drivers-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 1rem;
}

.driver-section {
  padding: 0.95rem 1rem;
  background: var(--bg-panel);
  border: 1px solid var(--border);
  border-top: 3px solid var(--accent);
  border-radius: var(--radius-md);
  display: flex;
  flex-direction: column;
  gap: 0.85rem;
}

.driver-section-header {
  display: flex;
  align-items: center;
  gap: 0.55rem;
}

.driver-section-header h3 {
  margin: 0;
  font-size: 0.95rem;
  font-weight: 650;
}

.slot-tag {
  font-family: var(--font-mono);
  font-size: 0.68rem;
  font-weight: 600;
  padding: 0.14rem 0.42rem;
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.06);
  color: var(--text-secondary);
}

.driver-fields {
  display: flex;
  flex-direction: column;
  gap: 0.72rem;
}

.name-num-row {
  display: flex;
  gap: 0.6rem;
}

.flex-1 {
  flex: 1;
}

.num-field {
  width: 82px;
}

.field {
  display: flex;
  flex-direction: column;
  gap: 0.3rem;
}

.field span {
  font-size: 0.73rem;
  font-weight: 550;
  color: var(--text-secondary);
}

.field input,
.field select {
  height: 36px;
  padding: 0 0.68rem;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border);
  background: var(--bg-input);
  color: var(--text);
  font-family: var(--font-mono);
  font-size: 0.8rem;
  outline: none;
}

.field select {
  font-family: var(--font-sans);
}

.field input:focus,
.field select:focus {
  border-color: var(--accent);
}

.overrides-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding-top: 0.2rem;
}

.link-btn {
  border: none;
  background: transparent;
  padding: 0;
  color: var(--accent);
  font-size: 0.75rem;
  font-weight: 550;
}

.link-btn.muted {
  color: var(--text-muted);
}

.link-btn:hover {
  text-decoration: underline;
}

.overrides-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0.65rem;
  padding: 0.75rem;
  border-radius: var(--radius-sm);
  background: rgba(10, 13, 18, 0.55);
  border: 1px dashed var(--border-strong);
}

.span-2 {
  grid-column: span 2;
}

.modal-footer {
  display: flex;
  justify-content: flex-end;
  gap: 0.6rem;
  padding-top: 0.9rem;
  border-top: 1px solid var(--border);
}

.btn {
  height: 38px;
  padding: 0 1rem;
  border-radius: var(--radius-sm);
  font-size: 0.83rem;
  font-weight: 600;
  border: 1px solid transparent;
}

.btn-primary {
  background: var(--accent);
  color: #061018;
}

.btn-primary:hover:not(:disabled) {
  background: #67d0ff;
}

.btn-ghost {
  background: var(--bg-panel);
  color: var(--text-secondary);
  border-color: var(--border);
}

.btn-ghost:hover {
  color: var(--text);
  background: var(--bg-hover);
}

@media (max-width: 760px) {
  .drivers-grid {
    grid-template-columns: 1fr;
  }
}
</style>
