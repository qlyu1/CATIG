export interface ProblemDetails {
  type: string
  title: string
  status: number
  code: string
  request_id: string
  diagnostic_id: string | null
  errors: Array<{ path: string; code: string; meta: Record<string, unknown> }>
}

export class ApiError extends Error {
  constructor(
    readonly problem: ProblemDetails,
    readonly response: Response,
  ) {
    super(problem.title)
  }
}

export class ApiNetworkError extends Error {
  readonly code = 'API_UNAVAILABLE'

  constructor(readonly originalError: unknown) {
    super('The API service is unavailable')
    this.name = 'ApiNetworkError'
  }
}

const apiBaseUrl = import.meta.env.VITE_API_BASE_URL ?? ''

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await apiRequest(path, init, 'application/json')
  return (await response.json()) as T
}

export async function apiFetchBlob(path: string, init?: RequestInit): Promise<Blob> {
  const response = await apiRequest(path, init, 'application/octet-stream')
  return response.blob()
}

export async function apiFetchEmpty(path: string, init?: RequestInit): Promise<void> {
  await apiRequest(path, init, 'application/json')
}

export async function apiRequest(
  path: string,
  init: RequestInit | undefined,
  accept: string,
): Promise<Response> {
  const headers = new Headers(init?.headers)
  headers.set('Accept', accept)
  if (init?.body && !headers.has('Content-Type')) headers.set('Content-Type', 'application/json')

  let response: Response
  try {
    response = await fetch(`${apiBaseUrl}${path}`, { ...init, headers })
  } catch (error) {
    if (init?.signal?.aborted) throw error
    throw new ApiNetworkError(error)
  }

  if (!response.ok) {
    const problem = await readProblemDetails(response)
    throw new ApiError(problem, response)
  }
  return response
}

export function getApiErrorCode(error: unknown): string {
  if (error instanceof ApiError) return error.problem.code
  if (error instanceof ApiNetworkError) return error.code
  return 'UNEXPECTED_ERROR'
}

async function readProblemDetails(response: Response): Promise<ProblemDetails> {
  try {
    const value = (await response.json()) as Partial<ProblemDetails>
    if (typeof value.code === 'string' && typeof value.title === 'string') {
      return value as ProblemDetails
    }
  } catch {
    // Development proxies can return an empty 5xx response when the API is offline.
  }

  const unavailable = response.status >= 500
  return {
    type: 'about:blank',
    title: unavailable ? 'The API service is unavailable' : 'The API request failed',
    status: response.status,
    code: unavailable ? 'API_UNAVAILABLE' : 'HTTP_ERROR',
    request_id: response.headers.get('X-Request-ID') ?? '',
    diagnostic_id: null,
    errors: [],
  }
}
