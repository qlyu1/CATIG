import { afterEach, describe, expect, it, vi } from 'vitest'

import { loginAdmin, retryAdminTask, updateRuntimeSettings } from '@/services/admin'

function jsonResponse(body: object): Response {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { 'Content-Type': 'application/json' },
  })
}

describe('admin services', () => {
  afterEach(() => {
    document.cookie = 'vivo_sgrna_admin_session_csrf=; Max-Age=0; path=/'
    vi.unstubAllGlobals()
  })

  it('uses browser credentials for administrator sign-in', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse({
        user: { id: 'adm_test', username: 'operator', is_active: true, last_login_at: null },
        expires_at: '2026-09-04T00:00:00Z',
      }),
    )
    vi.stubGlobal('fetch', fetchMock)

    await loginAdmin('operator', 'example-password')

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(url).toBe('/api/v1/admin/session')
    expect(init.credentials).toBe('include')
    expect(init.method).toBe('POST')
    expect(init.body).toBe(JSON.stringify({ username: 'operator', password: 'example-password' }))
  })

  it('adds the double-submit CSRF token to administration writes', async () => {
    document.cookie = 'vivo_sgrna_admin_session_csrf=csrf_example; path=/'
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ items: [] }))
    vi.stubGlobal('fetch', fetchMock)

    await updateRuntimeSettings({ max_concurrent_tasks: 2 })

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    const headers = new Headers(init.headers)
    expect(url).toBe('/api/v1/admin/settings')
    expect(init.credentials).toBe('include')
    expect(init.method).toBe('PATCH')
    expect(headers.get('X-CSRF-Token')).toBe('csrf_example')
  })

  it('retries a task through the authenticated administration endpoint', async () => {
    document.cookie = 'vivo_sgrna_admin_session_csrf=csrf_example; path=/'
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ id: 'tsk_failed', status: 'queued' }))
    vi.stubGlobal('fetch', fetchMock)

    await retryAdminTask('tsk/failed')

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    const headers = new Headers(init.headers)
    expect(url).toBe('/api/v1/admin/tasks/tsk%2Ffailed/retry')
    expect(init.credentials).toBe('include')
    expect(init.method).toBe('POST')
    expect(headers.get('X-CSRF-Token')).toBe('csrf_example')
  })
})
