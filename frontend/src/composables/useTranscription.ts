import { computed, onMounted, onUnmounted, ref } from 'vue'
import type { Client } from 'graphql-ws'
import { createGraphQLWsClient, graphqlRequest } from '../graphql/client'
import {
  CHUNK_ADDED_SUBSCRIPTION,
  CLEAR_CHUNKS_MUTATION,
  GET_SESSION_QUERY,
  SESSION_UPDATED_SUBSCRIPTION,
  START_TRANSCRIPTION_MUTATION,
  STOP_TRANSCRIPTION_MUTATION,
} from '../graphql/operations'
import type {
  ConnectionState,
  StartTranscriptionInput,
  TranscriptionChunk,
  TranscriptionSession,
} from '../types/transcription'

function createInitialSession(): TranscriptionSession {
  return {
    isRunning: false,
    status: 'IDLE',
    hlsUrl: null,
    modelId: 'Qwen/Qwen3-ASR-0.6B',
    language: 'English',
    chunkSizeSec: 4.0,
    overlapSec: 0.5,
    stepMs: 200,
    error: null,
    chunks: [],
    fullText: '',
  }
}

export function useTranscription() {
  const session = ref<TranscriptionSession>(createInitialSession())
  const connectionState = ref<ConnectionState>('connecting')
  const actionError = ref<string | null>(null)
  const isSubmitting = ref(false)
  const hasLoadedInitial = ref(false)

  let wsClient: Client | null = null
  const unsubscribers: Array<() => void> = []

  const chunks = computed(() => session.value.chunks)
  const fullText = computed(() => session.value.fullText)
  const chunkCount = computed(() => session.value.chunks.length)
  const wordCount = computed(() => {
    const trimmed = session.value.fullText.trim()
    return trimmed ? trimmed.split(/\s+/).length : 0
  })

  const avgInferenceSec = computed(() => {
    if (session.value.chunks.length === 0) return 0
    const total = session.value.chunks.reduce((sum, chunk) => sum + chunk.durationSec, 0)
    return total / session.value.chunks.length
  })

  const isBusy = computed(
    () =>
      session.value.status === 'LOADING_MODEL' ||
      session.value.status === 'STREAMING' ||
      session.value.status === 'STOPPING',
  )

  function upsertChunk(chunk: TranscriptionChunk) {
    const exists = session.value.chunks.some(
      (item) => item.index === chunk.index && item.timestamp === chunk.timestamp,
    )
    if (exists) return
    const nextChunks = [...session.value.chunks, chunk]
    session.value = {
      ...session.value,
      chunks: nextChunks,
      fullText: nextChunks.map((item) => item.text).join(' '),
    }
  }

  async function fetchSession() {
    try {
      const data = await graphqlRequest<{ session: TranscriptionSession }>(GET_SESSION_QUERY)
      session.value = data.session
      actionError.value = null
    } catch (err) {
      actionError.value = err instanceof Error ? err.message : String(err)
    } finally {
      hasLoadedInitial.value = true
    }
  }

  function setupSubscriptions() {
    wsClient = createGraphQLWsClient((connected) => {
      connectionState.value = connected ? 'connected' : 'disconnected'
      if (connected) {
        void fetchSession()
      }
    })

    const unsubSession = wsClient.subscribe<{ sessionUpdated: TranscriptionSession }>(
      { query: SESSION_UPDATED_SUBSCRIPTION },
      {
        next: (result) => {
          if (result.data?.sessionUpdated) {
            session.value = result.data.sessionUpdated
          }
        },
        error: () => {
          connectionState.value = 'disconnected'
        },
        complete: () => {},
      },
    )

    const unsubChunk = wsClient.subscribe<{ chunkAdded: TranscriptionChunk }>(
      { query: CHUNK_ADDED_SUBSCRIPTION },
      {
        next: (result) => {
          if (result.data?.chunkAdded) {
            upsertChunk(result.data.chunkAdded)
          }
        },
        error: () => {
          connectionState.value = 'disconnected'
        },
        complete: () => {},
      },
    )

    unsubscribers.push(unsubSession, unsubChunk)
  }

  async function startTranscription(input: StartTranscriptionInput) {
    isSubmitting.value = true
    actionError.value = null
    try {
      const data = await graphqlRequest<{ startTranscription: TranscriptionSession }>(
        START_TRANSCRIPTION_MUTATION,
        {
          hlsUrl: input.hlsUrl,
          modelId: input.modelId,
          chunkSizeSec: input.chunkSizeSec,
          overlapSec: input.overlapSec,
          stepMs: input.stepMs,
          language: input.language,
        },
      )
      session.value = data.startTranscription
    } catch (err) {
      actionError.value = err instanceof Error ? err.message : String(err)
    } finally {
      isSubmitting.value = false
    }
  }

  async function stopTranscription() {
    isSubmitting.value = true
    actionError.value = null
    try {
      const data = await graphqlRequest<{ stopTranscription: TranscriptionSession }>(
        STOP_TRANSCRIPTION_MUTATION,
      )
      session.value = data.stopTranscription
    } catch (err) {
      actionError.value = err instanceof Error ? err.message : String(err)
    } finally {
      isSubmitting.value = false
    }
  }

  async function clearChunks() {
    isSubmitting.value = true
    actionError.value = null
    try {
      const data = await graphqlRequest<{ clearChunks: TranscriptionSession }>(
        CLEAR_CHUNKS_MUTATION,
      )
      session.value = data.clearChunks
    } catch (err) {
      actionError.value = err instanceof Error ? err.message : String(err)
    } finally {
      isSubmitting.value = false
    }
  }

  onMounted(() => {
    void fetchSession()
    setupSubscriptions()
  })

  onUnmounted(() => {
    for (const unsub of unsubscribers) {
      unsub()
    }
    wsClient?.dispose()
    wsClient = null
  })

  return {
    session,
    chunks,
    fullText,
    chunkCount,
    wordCount,
    avgInferenceSec,
    connectionState,
    actionError,
    isSubmitting,
    isBusy,
    hasLoadedInitial,
    startTranscription,
    stopTranscription,
    clearChunks,
    refreshSession: fetchSession,
  }
}
