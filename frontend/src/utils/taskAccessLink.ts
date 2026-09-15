const ACCESS_TOKEN_KEY = 'access_token'
const TASK_ACCESS_TOKEN_PATTERN = /^tat_[A-Za-z0-9_-]{43}$/

export type TaskAccessFragment =
  | { status: 'absent' }
  | { status: 'invalid' }
  | { status: 'valid'; accessToken: string }

export function buildTaskAccessLink(
  taskId: string,
  accessToken: string,
  origin = window.location.origin,
): string {
  if (!taskId || !TASK_ACCESS_TOKEN_PATTERN.test(accessToken)) {
    throw new Error('Invalid task access link input')
  }

  const url = new URL(`/tasks/${encodeURIComponent(taskId)}`, origin)
  url.hash = new URLSearchParams({ [ACCESS_TOKEN_KEY]: accessToken }).toString()
  return url.toString()
}

export function parseTaskAccessFragment(hash: string): TaskAccessFragment {
  const value = hash.startsWith('#') ? hash.slice(1) : hash
  if (!value) return { status: 'absent' }

  const parameters = new URLSearchParams(value)
  if (!parameters.has(ACCESS_TOKEN_KEY)) return { status: 'absent' }

  const accessTokens = parameters.getAll(ACCESS_TOKEN_KEY)
  const hasUnexpectedParameter = [...parameters.keys()].some(
    (key) => key !== ACCESS_TOKEN_KEY,
  )
  const accessToken = accessTokens[0]
  if (
    accessTokens.length !== 1 ||
    hasUnexpectedParameter ||
    !accessToken ||
    !TASK_ACCESS_TOKEN_PATTERN.test(accessToken)
  ) {
    return { status: 'invalid' }
  }

  return { status: 'valid', accessToken }
}

export function clearLocationFragment(): void {
  window.history.replaceState(
    window.history.state,
    '',
    `${window.location.pathname}${window.location.search}`,
  )
}
