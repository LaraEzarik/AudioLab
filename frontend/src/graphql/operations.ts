export const GLOBAL_SETTINGS_FIELDS = `
  modelId
  language
  chunkSizeSec
  overlapSec
  stepMs
  updatedAt
`

export const CHUNK_FIELDS = `
  id
  streamId
  teamId
  index
  text
  language
  timestamp
  durationSec
`

export const DRIVER_STREAM_FIELDS = `
  id
  teamId
  slot
  name
  carNumber
  hlsUrl
  modelId
  language
  chunkSizeSec
  overlapSec
  stepMs
  hasOverrides
  effectiveConfig {
    modelId
    language
    chunkSizeSec
    overlapSec
    stepMs
  }
  isRunning
  status
  error
  fullText
  chunks {
    ${CHUNK_FIELDS}
  }
`

export const TEAM_FIELDS = `
  id
  name
  color
  sortOrder
  createdAt
  activeCount
  chunkCount
  drivers {
    ${DRIVER_STREAM_FIELDS}
  }
`

export const GET_WORKSPACE_QUERY = `
  query GetWorkspace {
    settings {
      ${GLOBAL_SETTINGS_FIELDS}
    }
    inferenceQueueDepth
    teams {
      ${TEAM_FIELDS}
    }
  }
`

export const UPDATE_SETTINGS_MUTATION = `
  mutation UpdateSettings($input: GlobalSettingsInput!) {
    updateSettings(input: $input) {
      ${GLOBAL_SETTINGS_FIELDS}
    }
  }
`

export const CREATE_TEAM_MUTATION = `
  mutation CreateTeam($input: CreateTeamInput!) {
    createTeam(input: $input) {
      ${TEAM_FIELDS}
    }
  }
`

export const UPDATE_TEAM_MUTATION = `
  mutation UpdateTeam($id: ID!, $input: UpdateTeamInput!) {
    updateTeam(id: $id, input: $input) {
      ${TEAM_FIELDS}
    }
  }
`

export const DELETE_TEAM_MUTATION = `
  mutation DeleteTeam($id: ID!) {
    deleteTeam(id: $id)
  }
`

export const UPDATE_DRIVER_STREAM_MUTATION = `
  mutation UpdateDriverStream($id: ID!, $input: DriverUpdateInput!) {
    updateDriverStream(id: $id, input: $input) {
      ${DRIVER_STREAM_FIELDS}
    }
  }
`

export const START_DRIVER_STREAM_MUTATION = `
  mutation StartDriverStream($id: ID!) {
    startDriverStream(id: $id) {
      ${DRIVER_STREAM_FIELDS}
    }
  }
`

export const STOP_DRIVER_STREAM_MUTATION = `
  mutation StopDriverStream($id: ID!) {
    stopDriverStream(id: $id) {
      ${DRIVER_STREAM_FIELDS}
    }
  }
`

export const START_TEAM_MUTATION = `
  mutation StartTeam($id: ID!) {
    startTeam(id: $id) {
      ${TEAM_FIELDS}
    }
  }
`

export const STOP_TEAM_MUTATION = `
  mutation StopTeam($id: ID!) {
    stopTeam(id: $id) {
      ${TEAM_FIELDS}
    }
  }
`

export const START_ALL_MUTATION = `
  mutation StartAll {
    startAll {
      ${TEAM_FIELDS}
    }
  }
`

export const STOP_ALL_MUTATION = `
  mutation StopAll {
    stopAll {
      ${TEAM_FIELDS}
    }
  }
`

export const CLEAR_DRIVER_CHUNKS_MUTATION = `
  mutation ClearDriverChunks($id: ID!) {
    clearDriverChunks(id: $id) {
      ${DRIVER_STREAM_FIELDS}
    }
  }
`

export const CLEAR_TEAM_CHUNKS_MUTATION = `
  mutation ClearTeamChunks($id: ID!) {
    clearTeamChunks(id: $id) {
      ${TEAM_FIELDS}
    }
  }
`

export const CHUNK_ADDED_SUBSCRIPTION = `
  subscription OnChunkAdded($teamId: ID, $streamId: ID) {
    chunkAdded(teamId: $teamId, streamId: $streamId) {
      ${CHUNK_FIELDS}
    }
  }
`

export const STREAM_STATUS_UPDATED_SUBSCRIPTION = `
  subscription OnStreamStatusUpdated($teamId: ID, $streamId: ID) {
    streamStatusUpdated(teamId: $teamId, streamId: $streamId) {
      streamId
      teamId
      isRunning
      status
      error
      activeStreamCount
      inferenceQueueDepth
    }
  }
`

export const TEAMS_CHANGED_SUBSCRIPTION = `
  subscription OnTeamsChanged {
    teamsChanged {
      ${TEAM_FIELDS}
    }
  }
`

export const SETTINGS_UPDATED_SUBSCRIPTION = `
  subscription OnSettingsUpdated {
    settingsUpdated {
      ${GLOBAL_SETTINGS_FIELDS}
    }
  }
`
