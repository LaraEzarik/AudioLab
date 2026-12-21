import { computed, onMounted, onUnmounted, ref } from 'vue'
import type { Client } from 'graphql-ws'
import { createGraphQLWsClient, graphqlRequest } from '../graphql/client'
import {
  CHUNK_ADDED_SUBSCRIPTION,
  CLEAR_DRIVER_CHUNKS_MUTATION,
  CLEAR_TEAM_CHUNKS_MUTATION,
  CREATE_TEAM_MUTATION,
  DELETE_TEAM_MUTATION,
  GET_WORKSPACE_QUERY,
  SETTINGS_UPDATED_SUBSCRIPTION,
  START_ALL_MUTATION,
  START_DRIVER_STREAM_MUTATION,
  START_TEAM_MUTATION,
  STOP_ALL_MUTATION,
  STOP_DRIVER_STREAM_MUTATION,
  STOP_TEAM_MUTATION,
  STREAM_STATUS_UPDATED_SUBSCRIPTION,
  TEAMS_CHANGED_SUBSCRIPTION,
  UPDATE_DRIVER_STREAM_MUTATION,
  UPDATE_SETTINGS_MUTATION,
  UPDATE_TEAM_MUTATION,
} from '../graphql/operations'
import type {
  ConnectionState,
  CreateTeamInput,
  DriverStream,
  DriverUpdateInput,
  GlobalSettings,
  GlobalSettingsInput,
  GlobalTranscriptionChunk,
  StreamStatusEvent,
  Team,
  TranscriptionChunk,
  UpdateTeamInput,
} from '../types/transcription'

function createDefaultSettings(): GlobalSettings {
  return {
    modelId: 'Qwen/Qwen3-ASR-0.6B',
    language: 'English',
    chunkSizeSec: 4.0,
    overlapSec: 0.5,
    stepMs: 200,
    updatedAt: '',
  }
}

export function useTeams() {
  const teams = ref<Team[]>([])
  const settings = ref<GlobalSettings>(createDefaultSettings())
  const inferenceQueueDepth = ref(0)
  const connectionState = ref<ConnectionState>('connecting')
  const actionError = ref<string | null>(null)
  const hasLoadedInitial = ref(false)

  const pendingDrivers = ref<Set<string>>(new Set())
  const pendingTeams = ref<Set<string>>(new Set())
  const pendingGlobal = ref(false)

  let wsClient: Client | null = null
  const unsubscribers: Array<() => void> = []

  const teamCount = computed(() => teams.value.length)

  const streamCount = computed(() =>
    teams.value.reduce((sum, team) => sum + team.drivers.length, 0),
  )

  const activeStreamCount = computed(() =>
    teams.value.reduce(
      (sum, team) => sum + team.drivers.filter((driver) => isDriverBusy(driver)).length,
      0,
    ),
  )

  const startableStreamCount = computed(() =>
    teams.value.reduce(
      (sum, team) =>
        sum +
        team.drivers.filter((driver) => Boolean(driver.hlsUrl?.trim()) && !isDriverBusy(driver))
          .length,
      0,
    ),
  )

  const totalChunkCount = computed(() =>
    teams.value.reduce(
      (sum, team) => sum + team.drivers.reduce((dSum, driver) => dSum + driver.chunks.length, 0),
      0,
    ),
  )

  const totalWordCount = computed(() =>
    teams.value.reduce(
      (sum, team) =>
        sum +
        team.drivers.reduce((dSum, driver) => {
          const trimmed = driver.fullText.trim()
          return dSum + (trimmed ? trimmed.split(/\s+/).length : 0)
        }, 0),
      0,
    ),
  )

  const allChunks = computed<GlobalTranscriptionChunk[]>(() => {
    const items: GlobalTranscriptionChunk[] = []
    for (const team of teams.value) {
      for (const driver of team.drivers) {
        const busy = isDriverBusy(driver)
        for (const chunk of driver.chunks) {
          items.push({
            ...chunk,
            teamName: team.name,
            teamColor: team.color,
            driverName: driver.name,
            carNumber: driver.carNumber,
            driverSlot: driver.slot,
            driverStatus: driver.status,
            isDriverBusy: busy,
          })
        }
      }
    }
    return items.sort((a, b) => {
      const ta = Date.parse(a.timestamp)
      const tb = Date.parse(b.timestamp)
      if (!Number.isNaN(ta) && !Number.isNaN(tb) && ta !== tb) {
        return ta - tb
      }
      const cmp = a.timestamp.localeCompare(b.timestamp)
      if (cmp !== 0) return cmp
      if (a.index !== b.index) return a.index - b.index
      return a.id.localeCompare(b.id)
    })
  })

  const loadingStreamCount = computed(() =>
    teams.value.reduce(
      (sum, team) =>
        sum + team.drivers.filter((driver) => driver.status === 'LOADING_MODEL').length,
      0,
    ),
  )

  const avgInferenceSec = computed(() => {
    let total = 0
    let count = 0
    for (const team of teams.value) {
      for (const driver of team.drivers) {
        for (const chunk of driver.chunks) {
          total += chunk.durationSec
          count += 1
        }
      }
    }
    return count === 0 ? 0 : total / count
  })

  function isDriverBusy(driver: DriverStream): boolean {
    return (
      driver.status === 'LOADING_MODEL' ||
      driver.status === 'STREAMING' ||
      driver.status === 'STOPPING'
    )
  }

  function setDriverPending(streamId: string, pending: boolean) {
    const next = new Set(pendingDrivers.value)
    if (pending) next.add(streamId)
    else next.delete(streamId)
    pendingDrivers.value = next
  }

  function setTeamPending(teamId: string, pending: boolean) {
    const next = new Set(pendingTeams.value)
    if (pending) next.add(teamId)
    else next.delete(teamId)
    pendingTeams.value = next
  }

  function replaceDriver(updated: DriverStream) {
    teams.value = teams.value.map((team) => {
      if (team.id !== updated.teamId) return team
      const drivers = team.drivers.map((driver) => (driver.id === updated.id ? updated : driver))
      return {
        ...team,
        drivers,
        activeCount: drivers.filter((d) => d.isRunning).length,
        chunkCount: drivers.reduce((sum, d) => sum + d.chunks.length, 0),
      }
    })
  }

  function replaceTeam(updated: Team) {
    const exists = teams.value.some((team) => team.id === updated.id)
    if (!exists) {
      teams.value = [...teams.value, updated]
      return
    }
    teams.value = teams.value.map((team) => (team.id === updated.id ? updated : team))
  }

  function applyChunk(chunk: TranscriptionChunk) {
    teams.value = teams.value.map((team) => {
      if (team.id !== chunk.teamId) return team
      let changed = false
      const drivers = team.drivers.map((driver) => {
        if (driver.id !== chunk.streamId) return driver
        if (driver.chunks.some((c) => c.id === chunk.id)) return driver
        changed = true
        const nextChunks = [...driver.chunks, chunk]
        return {
          ...driver,
          chunks: nextChunks,
          fullText: nextChunks.map((c) => c.text).join(' '),
        }
      })
      if (!changed) return team
      return {
        ...team,
        drivers,
        chunkCount: drivers.reduce((sum, d) => sum + d.chunks.length, 0),
      }
    })
  }

  function applyStatusEvent(event: StreamStatusEvent) {
    inferenceQueueDepth.value = event.inferenceQueueDepth
    teams.value = teams.value.map((team) => {
      if (team.id !== event.teamId) return team
      let changed = false
      const drivers = team.drivers.map((driver) => {
        if (driver.id !== event.streamId) return driver
        changed = true
        return {
          ...driver,
          isRunning: event.isRunning,
          status: event.status,
          error: event.error,
        }
      })
      if (!changed) return team
      return {
        ...team,
        drivers,
        activeCount: drivers.filter((d) => d.isRunning).length,
      }
    })
  }

  async function fetchWorkspace() {
    try {
      const data = await graphqlRequest<{
        settings: GlobalSettings
        inferenceQueueDepth: number
        teams: Team[]
      }>(GET_WORKSPACE_QUERY)
      settings.value = data.settings
      inferenceQueueDepth.value = data.inferenceQueueDepth
      teams.value = data.teams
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
        void fetchWorkspace()
      }
    })

    unsubscribers.push(
      wsClient.subscribe<{ chunkAdded: TranscriptionChunk }>(
        { query: CHUNK_ADDED_SUBSCRIPTION },
        {
          next: (result) => {
            if (result.data?.chunkAdded) {
              applyChunk(result.data.chunkAdded)
            }
          },
          error: () => {
            connectionState.value = 'disconnected'
          },
          complete: () => {},
        },
      ),
      wsClient.subscribe<{ streamStatusUpdated: StreamStatusEvent }>(
        { query: STREAM_STATUS_UPDATED_SUBSCRIPTION },
        {
          next: (result) => {
            if (result.data?.streamStatusUpdated) {
              applyStatusEvent(result.data.streamStatusUpdated)
            }
          },
          error: () => {
            connectionState.value = 'disconnected'
          },
          complete: () => {},
        },
      ),
      wsClient.subscribe<{ teamsChanged: Team[] }>(
        { query: TEAMS_CHANGED_SUBSCRIPTION },
        {
          next: (result) => {
            if (result.data?.teamsChanged) {
              teams.value = result.data.teamsChanged
            }
          },
          error: () => {
            connectionState.value = 'disconnected'
          },
          complete: () => {},
        },
      ),
      wsClient.subscribe<{ settingsUpdated: GlobalSettings }>(
        { query: SETTINGS_UPDATED_SUBSCRIPTION },
        {
          next: (result) => {
            if (result.data?.settingsUpdated) {
              settings.value = result.data.settingsUpdated
            }
          },
          error: () => {
            connectionState.value = 'disconnected'
          },
          complete: () => {},
        },
      ),
    )
  }

  async function updateSettings(input: GlobalSettingsInput) {
    pendingGlobal.value = true
    actionError.value = null
    try {
      const data = await graphqlRequest<{ updateSettings: GlobalSettings }>(
        UPDATE_SETTINGS_MUTATION,
        { input },
      )
      settings.value = data.updateSettings
      return true
    } catch (err) {
      actionError.value = err instanceof Error ? err.message : String(err)
      return false
    } finally {
      pendingGlobal.value = false
    }
  }

  async function createTeam(input: CreateTeamInput) {
    pendingGlobal.value = true
    actionError.value = null
    try {
      const data = await graphqlRequest<{ createTeam: Team }>(CREATE_TEAM_MUTATION, { input })
      replaceTeam(data.createTeam)
      return true
    } catch (err) {
      actionError.value = err instanceof Error ? err.message : String(err)
      return false
    } finally {
      pendingGlobal.value = false
    }
  }

  async function updateTeam(id: string, input: UpdateTeamInput) {
    setTeamPending(id, true)
    actionError.value = null
    try {
      const data = await graphqlRequest<{ updateTeam: Team }>(UPDATE_TEAM_MUTATION, { id, input })
      replaceTeam(data.updateTeam)
      return true
    } catch (err) {
      actionError.value = err instanceof Error ? err.message : String(err)
      return false
    } finally {
      setTeamPending(id, false)
    }
  }

  async function deleteTeam(id: string) {
    setTeamPending(id, true)
    actionError.value = null
    try {
      await graphqlRequest<{ deleteTeam: boolean }>(DELETE_TEAM_MUTATION, { id })
      teams.value = teams.value.filter((team) => team.id !== id)
      return true
    } catch (err) {
      actionError.value = err instanceof Error ? err.message : String(err)
      return false
    } finally {
      setTeamPending(id, false)
    }
  }

  async function updateDriverStream(id: string, input: DriverUpdateInput) {
    setDriverPending(id, true)
    actionError.value = null
    try {
      const data = await graphqlRequest<{ updateDriverStream: DriverStream }>(
        UPDATE_DRIVER_STREAM_MUTATION,
        { id, input },
      )
      replaceDriver(data.updateDriverStream)
      return true
    } catch (err) {
      actionError.value = err instanceof Error ? err.message : String(err)
      return false
    } finally {
      setDriverPending(id, false)
    }
  }

  async function startDriver(id: string) {
    setDriverPending(id, true)
    actionError.value = null
    try {
      const data = await graphqlRequest<{ startDriverStream: DriverStream }>(
        START_DRIVER_STREAM_MUTATION,
        { id },
      )
      replaceDriver(data.startDriverStream)
    } catch (err) {
      actionError.value = err instanceof Error ? err.message : String(err)
    } finally {
      setDriverPending(id, false)
    }
  }

  async function stopDriver(id: string) {
    setDriverPending(id, true)
    actionError.value = null
    try {
      const data = await graphqlRequest<{ stopDriverStream: DriverStream }>(
        STOP_DRIVER_STREAM_MUTATION,
        { id },
      )
      replaceDriver(data.stopDriverStream)
    } catch (err) {
      actionError.value = err instanceof Error ? err.message : String(err)
    } finally {
      setDriverPending(id, false)
    }
  }

  async function startTeam(id: string) {
    setTeamPending(id, true)
    actionError.value = null
    try {
      const data = await graphqlRequest<{ startTeam: Team }>(START_TEAM_MUTATION, { id })
      replaceTeam(data.startTeam)
    } catch (err) {
      actionError.value = err instanceof Error ? err.message : String(err)
    } finally {
      setTeamPending(id, false)
    }
  }

  async function stopTeam(id: string) {
    setTeamPending(id, true)
    actionError.value = null
    try {
      const data = await graphqlRequest<{ stopTeam: Team }>(STOP_TEAM_MUTATION, { id })
      replaceTeam(data.stopTeam)
    } catch (err) {
      actionError.value = err instanceof Error ? err.message : String(err)
    } finally {
      setTeamPending(id, false)
    }
  }

  async function startAll() {
    pendingGlobal.value = true
    actionError.value = null
    try {
      const data = await graphqlRequest<{ startAll: Team[] }>(START_ALL_MUTATION)
      teams.value = data.startAll
    } catch (err) {
      actionError.value = err instanceof Error ? err.message : String(err)
    } finally {
      pendingGlobal.value = false
    }
  }

  async function stopAll() {
    pendingGlobal.value = true
    actionError.value = null
    try {
      const data = await graphqlRequest<{ stopAll: Team[] }>(STOP_ALL_MUTATION)
      teams.value = data.stopAll
    } catch (err) {
      actionError.value = err instanceof Error ? err.message : String(err)
    } finally {
      pendingGlobal.value = false
    }
  }

  async function clearDriverChunks(id: string) {
    setDriverPending(id, true)
    actionError.value = null
    try {
      const data = await graphqlRequest<{ clearDriverChunks: DriverStream }>(
        CLEAR_DRIVER_CHUNKS_MUTATION,
        { id },
      )
      replaceDriver(data.clearDriverChunks)
    } catch (err) {
      actionError.value = err instanceof Error ? err.message : String(err)
    } finally {
      setDriverPending(id, false)
    }
  }

  async function clearTeamChunks(id: string) {
    setTeamPending(id, true)
    actionError.value = null
    try {
      const data = await graphqlRequest<{ clearTeamChunks: Team }>(
        CLEAR_TEAM_CHUNKS_MUTATION,
        { id },
      )
      replaceTeam(data.clearTeamChunks)
    } catch (err) {
      actionError.value = err instanceof Error ? err.message : String(err)
    } finally {
      setTeamPending(id, false)
    }
  }

  async function clearAllChunks() {
    const teamIds = teams.value
      .filter((team) => team.drivers.some((driver) => driver.chunks.length > 0))
      .map((team) => team.id)
    if (teamIds.length === 0) return
    pendingGlobal.value = true
    actionError.value = null
    try {
      const results = await Promise.allSettled(
        teamIds.map((id) =>
          graphqlRequest<{ clearTeamChunks: Team }>(CLEAR_TEAM_CHUNKS_MUTATION, { id }),
        ),
      )
      const errors: string[] = []
      for (const result of results) {
        if (result.status === 'fulfilled') {
          replaceTeam(result.value.clearTeamChunks)
        } else {
          errors.push(
            result.reason instanceof Error ? result.reason.message : String(result.reason),
          )
        }
      }
      if (errors.length > 0) {
        actionError.value = errors.join('; ')
      }
    } finally {
      pendingGlobal.value = false
    }
  }

  function clearActionError() {
    actionError.value = null
  }

  onMounted(() => {
    void fetchWorkspace()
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
    teams,
    settings,
    inferenceQueueDepth,
    connectionState,
    actionError,
    hasLoadedInitial,
    pendingDrivers,
    pendingTeams,
    pendingGlobal,
    teamCount,
    streamCount,
    activeStreamCount,
    loadingStreamCount,
    startableStreamCount,
    totalChunkCount,
    totalWordCount,
    avgInferenceSec,
    allChunks,
    isDriverBusy,
    updateSettings,
    createTeam,
    updateTeam,
    deleteTeam,
    updateDriverStream,
    startDriver,
    stopDriver,
    startTeam,
    stopTeam,
    startAll,
    stopAll,
    clearDriverChunks,
    clearTeamChunks,
    clearAllChunks,
    clearActionError,
    refreshWorkspace: fetchWorkspace,
  }
}
