export type SessionStatus =
  | 'IDLE'
  | 'LOADING_MODEL'
  | 'STREAMING'
  | 'STOPPING'
  | 'STOPPED'
  | 'ERROR'

export type ConnectionState = 'connecting' | 'connected' | 'disconnected'

export interface GlobalSettings {
  modelId: string
  language: string | null
  chunkSizeSec: number
  overlapSec: number
  stepMs: number
  updatedAt: string
}

export interface EffectiveStreamConfig {
  modelId: string
  language: string | null
  chunkSizeSec: number
  overlapSec: number
  stepMs: number
}

export interface TranscriptionChunk {
  id: string
  streamId: string
  teamId: string
  index: number
  text: string
  language: string | null
  timestamp: string
  durationSec: number
}

export interface GlobalTranscriptionChunk extends TranscriptionChunk {
  teamName: string
  teamColor: string
  driverName: string
  carNumber: string | null
  driverSlot: number
  driverStatus: SessionStatus
  isDriverBusy: boolean
}

export interface DriverStream {
  id: string
  teamId: string
  slot: number
  name: string
  carNumber: string | null
  hlsUrl: string | null
  modelId: string | null
  language: string | null
  chunkSizeSec: number | null
  overlapSec: number | null
  stepMs: number | null
  hasOverrides: boolean
  effectiveConfig: EffectiveStreamConfig
  isRunning: boolean
  status: SessionStatus
  error: string | null
  chunks: TranscriptionChunk[]
  fullText: string
}

export interface Team {
  id: string
  name: string
  color: string
  sortOrder: number
  createdAt: string
  drivers: DriverStream[]
  activeCount: number
  chunkCount: number
}

export interface StreamStatusEvent {
  streamId: string
  teamId: string
  isRunning: boolean
  status: SessionStatus
  error: string | null
  activeStreamCount: number
  inferenceQueueDepth: number
}

export interface GlobalSettingsInput {
  modelId?: string
  language?: string | null
  chunkSizeSec?: number
  overlapSec?: number
  stepMs?: number
}

export interface DriverConfigInput {
  name: string
  carNumber?: string | null
  hlsUrl?: string | null
  modelId?: string | null
  language?: string | null
  chunkSizeSec?: number | null
  overlapSec?: number | null
  stepMs?: number | null
}

export interface DriverUpdateInput {
  name?: string
  carNumber?: string | null
  hlsUrl?: string | null
  modelId?: string | null
  language?: string | null
  chunkSizeSec?: number | null
  overlapSec?: number | null
  stepMs?: number | null
  clearOverrides?: boolean
}

export interface CreateTeamInput {
  name: string
  color?: string
  driver1: DriverConfigInput
  driver2: DriverConfigInput
}

export interface UpdateTeamInput {
  name?: string
  color?: string
  driver1?: DriverUpdateInput
  driver2?: DriverUpdateInput
}
