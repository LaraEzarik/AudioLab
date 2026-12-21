<script setup lang="ts">
import { ref, watch } from 'vue'
import type { GlobalSettings, GlobalSettingsInput } from '../types/transcription'

const props = defineProps<{
  open: boolean
  settings: GlobalSettings
  saving: boolean
}>()

const emit = defineEmits<{
  close: []
  save: [input: GlobalSettingsInput]
}>()

const modelId = ref('')
const language = ref('')
const chunkSizeSec = ref(4.0)
const overlapSec = ref(0.5)
const stepMs = ref(200)

watch(
  () => [props.open, props.settings] as const,
  ([isOpen]) => {
    if (!isOpen) return
    modelId.value = props.settings.modelId
    language.value = props.settings.language ?? ''
    chunkSizeSec.value = props.settings.chunkSizeSec
    overlapSec.value = props.settings.overlapSec
    stepMs.value = props.settings.stepMs
  },
  { immediate: true },
)

function handleSubmit() {
  emit('save', {
    modelId: modelId.value.trim() || 'Qwen/Qwen3-ASR-0.6B',
    language: language.value.trim() || null,
    chunkSizeSec: Number(chunkSizeSec.value),
    overlapSec: Number(overlapSec.value),
    stepMs: Number(stepMs.value),
  })
}
</script>

<template>
  <Teleport to="body">
    <div v-if="open" class="modal-backdrop" @click.self="emit('close')">
      <div class="modal-card" role="dialog" aria-modal="true" aria-labelledby="settings-title">
        <header class="modal-header">
          <div>
            <h2 id="settings-title">Global Transcription Defaults</h2>
            <p class="modal-sub">
              Applied to all driver streams unless overridden individually. Takes effect on next stream start.
            </p>
          </div>
          <button type="button" class="close-btn" @click="emit('close')" aria-label="Close">
            &times;
          </button>
        </header>

        <form class="modal-body" @submit.prevent="handleSubmit">
          <div class="grid">
            <label class="field span-2">
              <span>Model ID</span>
              <input
                v-model="modelId"
                type="text"
                placeholder="Qwen/Qwen3-ASR-0.6B"
                required
              />
            </label>

            <label class="field span-2">
              <span>Default Language (blank = auto-detect)</span>
              <input
                v-model="language"
                type="text"
                placeholder="English"
              />
            </label>

            <label class="field">
              <span>Chunk size (sec)</span>
              <input
                v-model.number="chunkSizeSec"
                type="number"
                min="0.5"
                max="30"
                step="0.5"
                required
              />
            </label>

            <label class="field">
              <span>Overlap (sec)</span>
              <input
                v-model.number="overlapSec"
                type="number"
                min="0"
                max="10"
                step="0.1"
                required
              />
            </label>

            <label class="field span-2">
              <span>Capture step (ms)</span>
              <input
                v-model.number="stepMs"
                type="number"
                min="50"
                max="2000"
                step="50"
                required
              />
            </label>
          </div>

          <footer class="modal-footer">
            <button type="button" class="btn btn-ghost" @click="emit('close')">
              Cancel
            </button>
            <button type="submit" class="btn btn-primary" :disabled="saving">
              {{ saving ? 'Saving…' : 'Save defaults' }}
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
  background: rgba(5, 7, 11, 0.76);
  backdrop-filter: blur(6px);
}

.modal-card {
  width: 100%;
  max-width: 520px;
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
  padding: 1.15rem 1.3rem;
  border-bottom: 1px solid var(--border);
}

.modal-header h2 {
  margin: 0;
  font-size: 1.05rem;
  font-weight: 650;
}

.modal-sub {
  margin: 0.28rem 0 0;
  font-size: 0.8rem;
  color: var(--text-muted);
  line-height: 1.4;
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
  padding: 1.2rem 1.3rem;
  display: flex;
  flex-direction: column;
  gap: 1.2rem;
}

.grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0.85rem;
}

.span-2 {
  grid-column: span 2;
}

.field {
  display: flex;
  flex-direction: column;
  gap: 0.35rem;
}

.field span {
  font-size: 0.76rem;
  font-weight: 550;
  color: var(--text-secondary);
}

.field input {
  height: 38px;
  padding: 0 0.75rem;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border);
  background: var(--bg-input);
  color: var(--text);
  font-family: var(--font-mono);
  font-size: 0.83rem;
  outline: none;
}

.field input:focus {
  border-color: var(--accent);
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
</style>
