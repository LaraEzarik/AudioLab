export const SESSION_FIELDS = `
  isRunning
  status
  hlsUrl
  modelId
  language
  chunkSizeSec
  overlapSec
  stepMs
  error
  fullText
  chunks {
    index
    text
    language
    timestamp
    durationSec
  }
`

export const GET_SESSION_QUERY = `
  query GetSession {
    session {
      ${SESSION_FIELDS}
    }
  }
`

export const START_TRANSCRIPTION_MUTATION = `
  mutation StartTranscription(
    $hlsUrl: String!
    $modelId: String
    $chunkSizeSec: Float
    $overlapSec: Float
    $stepMs: Int
    $language: String
  ) {
    startTranscription(
      hlsUrl: $hlsUrl
      modelId: $modelId
      chunkSizeSec: $chunkSizeSec
      overlapSec: $overlapSec
      stepMs: $stepMs
      language: $language
    ) {
      ${SESSION_FIELDS}
    }
  }
`

export const STOP_TRANSCRIPTION_MUTATION = `
  mutation StopTranscription {
    stopTranscription {
      ${SESSION_FIELDS}
    }
  }
`

export const CLEAR_CHUNKS_MUTATION = `
  mutation ClearChunks {
    clearChunks {
      ${SESSION_FIELDS}
    }
  }
`

export const CHUNK_ADDED_SUBSCRIPTION = `
  subscription OnChunkAdded {
    chunkAdded {
      index
      text
      language
      timestamp
      durationSec
    }
  }
`

export const SESSION_UPDATED_SUBSCRIPTION = `
  subscription OnSessionUpdated {
    sessionUpdated {
      ${SESSION_FIELDS}
    }
  }
`
