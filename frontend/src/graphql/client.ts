import { createClient, type Client } from 'graphql-ws'

interface GraphQLResponse<T> {
  data?: T
  errors?: Array<{ message: string }>
}

const HTTP_ENDPOINT = import.meta.env.VITE_GRAPHQL_URL || '/graphql'

function resolveWsEndpoint(): string {
  if (import.meta.env.VITE_GRAPHQL_WS_URL) {
    return import.meta.env.VITE_GRAPHQL_WS_URL
  }
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  return `${protocol}//${window.location.host}/graphql`
}

export async function graphqlRequest<T>(
  query: string,
  variables?: Record<string, unknown>,
): Promise<T> {
  const response = await fetch(HTTP_ENDPOINT, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ query, variables }),
  })

  const contentType = response.headers.get('content-type') ?? ''
  let payload: GraphQLResponse<T> | null = null
  if (contentType.includes('json')) {
    payload = (await response.json()) as GraphQLResponse<T>
  }

  if (payload?.errors && payload.errors.length > 0) {
    throw new Error(payload.errors.map((err) => err.message).join('; '))
  }
  if (!response.ok) {
    throw new Error(`GraphQL HTTP error: ${response.status} ${response.statusText}`)
  }
  if (!payload?.data) {
    throw new Error('GraphQL response returned no data.')
  }
  return payload.data
}

export function createGraphQLWsClient(onStateChange?: (connected: boolean) => void): Client {
  return createClient({
    url: resolveWsEndpoint(),
    retryAttempts: Infinity,
    retryWait: async (retries) => {
      const delayMs = Math.min(1000 * 2 ** Math.min(retries, 4), 10000)
      await new Promise((resolve) => setTimeout(resolve, delayMs))
    },
    on: {
      connected: () => onStateChange?.(true),
      closed: () => onStateChange?.(false),
      error: () => onStateChange?.(false),
    },
  })
}
