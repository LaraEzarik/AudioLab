<script setup lang="ts">
import { ref } from 'vue'

const props = defineProps<{
  fullText: string
}>()

const copied = ref(false)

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
  link.href = url
  link.download = `audiolab-transcript-${new Date().toISOString().replace(/[:.]/g, '-')}.txt`
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  URL.revokeObjectURL(url)
}
</script>

<template>
  <div class="transcript-view">
    <div v-if="!fullText.trim()" class="empty">
      Full transcript will assemble here automatically as chunks arrive.
    </div>
    <template v-else>
      <div class="transcript-actions">
        <button type="button" class="action-btn" @click="copyAll">
          {{ copied ? 'Copied!' : 'Copy full transcript' }}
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
  gap: 1rem;
}

.transcript-actions {
  display: flex;
  align-items: center;
  gap: 0.6rem;
}

.action-btn {
  padding: 0.42rem 0.85rem;
  border-radius: var(--radius-sm);
  font-size: 0.8rem;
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
  padding: 1.25rem 1.35rem;
  border-radius: var(--radius-md);
  background: var(--bg-panel);
  border: 1px solid var(--border);
  font-size: 1.03rem;
  line-height: 1.8;
  color: var(--text);
  white-space: pre-wrap;
  word-break: break-word;
}

.empty {
  flex: 1;
  min-height: 280px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--text-muted);
  font-size: 0.9rem;
  text-align: center;
}
</style>
