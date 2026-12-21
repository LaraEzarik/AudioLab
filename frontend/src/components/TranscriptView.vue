<script setup lang="ts">
import { ref } from 'vue'

const props = withDefaults(
  defineProps<{
    fullText: string
    compact?: boolean
    downloadPrefix?: string
  }>(),
  {
    compact: false,
    downloadPrefix: 'audiolab-transcript',
  },
)

const copied = ref(false)

function sanitizePrefix(raw: string): string {
  return (
    raw
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, '-')
      .replace(/^-+|-+$/g, '') || 'audiolab-transcript'
  )
}

async function copyAll() {
  if (!props.fullText.trim()) return
  try {
    await navigator.clipboard.writeText(props.fullText)
    copied.value = true
    window.setTimeout(() => {
      copied.value = false
    }, 1500)
  } catch {
    copied.value = false
  }
}

function downloadTxt() {
  if (!props.fullText.trim()) return
  const blob = new Blob([props.fullText + '\n'], { type: 'text/plain;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  const stamp = new Date().toISOString().replace(/[:.]/g, '-')
  link.href = url
  link.download = `${sanitizePrefix(props.downloadPrefix)}-${stamp}.txt`
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  URL.revokeObjectURL(url)
}
</script>

<template>
  <div class="transcript-view" :class="{ compact }">
    <div v-if="!fullText.trim()" class="empty">
      Full transcript will assemble here automatically as chunks arrive.
    </div>
    <template v-else>
      <div class="transcript-actions">
        <button type="button" class="action-btn" @click="copyAll">
          {{ copied ? 'Copied!' : 'Copy all' }}
        </button>
        <button type="button" class="action-btn" @click="downloadTxt">
          Download .txt
        </button>
      </div>
      <div class="transcript-body">
        {{ fullText }}
      </div>
    </template>
  </div>
</template>

<style scoped>
.transcript-view {
  padding: 1.15rem 1.25rem 1.4rem;
  min-height: 360px;
  max-height: 62vh;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
}

.transcript-view.compact {
  padding: 0.75rem 0.85rem 0.9rem;
  min-height: 220px;
  max-height: 360px;
}

.transcript-actions {
  display: flex;
  align-items: center;
  gap: 0.5rem;
}

.action-btn {
  padding: 0.34rem 0.72rem;
  border-radius: var(--radius-sm);
  font-size: 0.75rem;
  font-weight: 550;
  color: var(--text-secondary);
  background: var(--bg-panel);
  border: 1px solid var(--border);
  transition: color 0.15s ease, border-color 0.15s ease, background 0.15s ease;
}

.action-btn:hover {
  color: var(--text);
  border-color: var(--border-strong);
  background: var(--bg-hover);
}

.transcript-body {
  padding: 0.9rem 1rem;
  border-radius: var(--radius-sm);
  background: var(--bg-panel);
  border: 1px solid var(--border);
  font-size: 0.93rem;
  line-height: 1.65;
  color: var(--text);
  white-space: pre-wrap;
  word-break: break-word;
}

.empty {
  flex: 1;
  min-height: 185px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--text-muted);
  font-size: 0.82rem;
  text-align: center;
  padding: 1rem;
}
</style>
