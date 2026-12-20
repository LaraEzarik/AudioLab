export type SessionStatus =
  | 'IDLE'
  | 'LOADING_MODEL'
  | 'STREAMING'
  | 'STOPPING'
  | 'STOPPED'
  | 'ERROR'

export type ConnectionState = 'connecting' | 'connected' | 'disconnected'

export interface TranscriptionChunk {
  index: number
  text: string
  language: string | null
  timestamp: string
  durationSec: number
}

export interface TranscriptionSession {
  isRunning: boolean
  status: SessionStatus
  hlsUrl: string | null
  modelId: string
  language: string | null
  chunkSizeSec: number
  overlapSec: number
  stepMs: number
  error: string | null
  chunks: TranscriptionChunk[]
  fullText: string
}

export interface StartTranscriptionInput {
  hlsUrl: string
  modelId: string
  chunkSizeSec: number
  overlapSec: number
  stepMs: number
  language: string | null
}
