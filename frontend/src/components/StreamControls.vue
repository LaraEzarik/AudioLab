<script setup lang="ts">
import { ref, watch } from 'vue'
import type {
  SessionStatus,
  StartTranscriptionInput,
  TranscriptionSession,
} from '../types/transcription'

const props = defineProps<{
  session: TranscriptionSession
  status: SessionStatus
  isBusy: boolean
  isSubmitting: boolean
  errorMessage: string | null
}>()

const emit = defineEmits<{
  start: [input: StartTranscriptionInput]
  stop: []
}>()

const hlsUrl = ref('')
const modelId = ref('Qwen/Qwen3-ASR-0.6B')
const language = ref('English')
const chunkSizeSec = ref(4.0)
const overlapSec = ref(0.5)
const stepMs = ref(200)
const showAdvanced = ref(false)
const syncedOnce = ref(false)

watch(
  () => props.session,
  (next) => {
    if (!syncedOnce.value && (next.hlsUrl || next.modelId)) {
      if (next.hlsUrl && !hlsUrl.value) {
        hlsUrl.value = next.hlsUrl
      }
      modelId.value = next.modelId
      language.value = next.language ?? ''
      chunkSizeSec.value = next.chunkSizeSec
      overlapSec.value = next.overlapSec
      stepMs.value = next.stepMs
      syncedOnce.value = true
    }
  },
  { immediate: true },
)

function handleSubmit() {
  if (props.isBusy) {
    emit('stop')
    return
  }

  const trimmedUrl = hlsUrl.value.trim()
  if (!trimmedUrl) return

  emit('start', {
    hlsUrl: trimmedUrl,
    modelId: modelId.value.trim() || 'Qwen/Qwen3-ASR-0.6B',
    chunkSizeSec: Number(chunkSizeSec.value),
    overlapSec: Number(overlapSec.value),
    stepMs: Number(stepMs.value),
    language: language.value.trim() || null,
  })
}
</script>

<template>
  <section class="controls-card">
    <form class="controls-form" @submit.prevent="handleSubmit">
      <div class="main-row">
        <div class="url-field">
          <label for="hls-url" class="sr-only">HLS stream URL</label>
          <span class="field-prefix">HLS</span>
          <input
            id="hls-url"
            v-model="hlsUrl"
            type="text"
            placeholder="https://example.com/media.m3u8 (or local audio path)"
            :disabled="isBusy || isSubmitting"
            autocomplete="off"
            spellcheck="false"
            required
          />
        </div>

        <button
          type="button"
          class="btn btn-ghost"
          :class="{ active: showAdvanced }"
          @click="showAdvanced = !showAdvanced"
        >
          {{ showAdvanced ? 'Hide settings' : 'Settings' }}
        </button>

        <button
          v-if="!isBusy"
          type="submit"
          class="btn btn-primary"
          :disabled="isSubmitting || !hlsUrl.trim()"
        >
          <span class="btn-dot"></span>
          {{ isSubmitting ? 'Starting…' : 'Start stream' }}
        </button>
        <button
          v-else
          type="submit"
          class="btn btn-danger"
          :disabled="isSubmitting || status === 'STOPPING'"
        >
          {{ status === 'STOPPING' ? 'Stopping…' : 'Stop stream' }}
        </button>
      </div>

      <Transition name="expand">
        <div v-if="showAdvanced" class="advanced-grid">
          <label class="field">
            <span>Model ID</span>
            <input
              v-model="modelId"
              type="text"
              :disabled="isBusy || isSubmitting"
              placeholder="Qwen/Qwen3-ASR-0.6B"
            />
          </label>
          <label class="field">
            <span>Language (blank = auto)</span>
            <input
              v-model="language"
              type="text"
              :disabled="isBusy || isSubmitting"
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
              :disabled="isBusy || isSubmitting"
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
              :disabled="isBusy || isSubmitting"
            />
          </label>
          <label class="field">
            <span>Step (ms)</span>
            <input
              v-model.number="stepMs"
              type="number"
              min="50"
              max="2000"
              step="50"
              :disabled="isBusy || isSubmitting"
            />
          </label>
        </div>
      </Transition>
    </form>

    <div v-if="status === 'LOADING_MODEL'" class="info-banner">
      <span class="spinner" aria-hidden="true"></span>
      Loading <code>{{ session.modelId }}</code> into MLX memory… First run may download model weights.
    </div>

    <div v-if="errorMessage" class="error-banner" role="alert">
      <strong>Error:</strong> {{ errorMessage }}
    </div>
  </section>
</template>

<style scoped>
.controls-card {
  display: flex;
  flex-direction: column;
  gap: 0.9rem;
  padding: 1.15rem 1.25rem;
  background: var(--bg-elevated);
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
}

.controls-form {
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

.main-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.7rem;
}

.url-field {
  flex: 1 1 320px;
  display: flex;
  align-items: center;
  background: var(--bg-input);
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
  overflow: hidden;
  transition: border-color 0.15s ease, box-shadow 0.15s ease;
}

.url-field:focus-within {
  border-color: var(--accent);
  box-shadow: 0 0 0 3px rgba(56, 189, 248, 0.12);
}

.field-prefix {
  padding: 0 0.75rem;
  height: 42px;
  display: inline-flex;
  align-items: center;
  font-family: var(--font-mono);
  font-size: 0.72rem;
  font-weight: 600;
  color: var(--accent);
  letter-spacing: 0.05em;
  background: rgba(56, 189, 248, 0.07);
  border-right: 1px solid var(--border);
}

.url-field input {
  flex: 1;
  height: 42px;
  padding: 0 0.9rem;
  border: none;
  outline: none;
  background: transparent;
  color: var(--text);
  font-family: var(--font-mono);
  font-size: 0.85rem;
}

.url-field input::placeholder {
  color: var(--text-muted);
}

.btn {
  height: 42px;
  padding: 0 1.1rem;
  border-radius: var(--radius-md);
  font-weight: 600;
  font-size: 0.87rem;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 0.5rem;
  border: 1px solid transparent;
  transition: background 0.15s ease, border-color 0.15s ease, transform 0.1s ease;
  white-space: nowrap;
}

.btn:active:not(:disabled) {
  transform: translateY(1px);
}

.btn-primary {
  background: var(--accent);
  color: #061018;
}

.btn-primary:hover:not(:disabled) {
  background: #67d0ff;
}

.btn-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #061018;
}

.btn-danger {
  background: var(--danger-soft);
  color: #fb7185;
  border-color: rgba(244, 63, 94, 0.35);
}

.btn-danger:hover:not(:disabled) {
  background: rgba(244, 63, 94, 0.24);
}

.btn-ghost {
  background: var(--bg-panel);
  color: var(--text-secondary);
  border-color: var(--border);
}

.btn-ghost:hover:not(:disabled),
.btn-ghost.active {
  color: var(--text);
  border-color: var(--border-strong);
  background: var(--bg-hover);
}

.advanced-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(165px, 1fr));
  gap: 0.8rem;
  padding-top: 0.85rem;
  border-top: 1px solid var(--border);
}

.field {
  display: flex;
  flex-direction: column;
  gap: 0.35rem;
}

.field span {
  font-size: 0.74rem;
  font-weight: 500;
  color: var(--text-secondary);
}

.field input {
  height: 36px;
  padding: 0 0.7rem;
  background: var(--bg-input);
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  color: var(--text);
  font-family: var(--font-mono);
  font-size: 0.82rem;
  outline: none;
}

.field input:focus {
  border-color: var(--accent);
}

.info-banner,
.error-banner {
  display: flex;
  align-items: center;
  gap: 0.65rem;
  padding: 0.7rem 0.95rem;
  border-radius: var(--radius-md);
  font-size: 0.84rem;
  line-height: 1.4;
}

.info-banner {
  background: var(--warn-soft);
  border: 1px solid rgba(245, 158, 11, 0.28);
  color: #fcd34d;
}

.info-banner code {
  font-family: var(--font-mono);
  font-size: 0.8rem;
  background: rgba(0, 0, 0, 0.25);
  padding: 0.1rem 0.35rem;
  border-radius: 5px;
}

.error-banner {
  background: var(--danger-soft);
  border: 1px solid rgba(244, 63, 94, 0.3);
  color: #fda4af;
}

.spinner {
  width: 14px;
  height: 14px;
  border-radius: 50%;
  border: 2px solid rgba(252, 211, 77, 0.3);
  border-top-color: #fcd34d;
  animation: spin 0.75s linear infinite;
  flex-shrink: 0;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

.expand-enter-active,
.expand-leave-active {
  transition: opacity 0.18s ease, transform 0.18s ease;
}

.expand-enter-from,
.expand-leave-to {
  opacity: 0;
  transform: translateY(-4px);
}

.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}
</style>
