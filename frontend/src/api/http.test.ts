import { afterEach, describe, expect, it, vi } from 'vitest'

import { apiFetch, getApiErrorCode } from '@/api/http'

describe('apiFetch', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('classifies a network failure as API_UNAVAILABLE', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))

    const request = apiFetch('/api/v1/capabilities')

    await expect(request).rejects.toMatchObject({ code: 'API_UNAVAILABLE' })
    await request.catch((error: unknown) => {
      expect(getApiErrorCode(error)).toBe('API_UNAVAILABLE')
    })
  })

  it('classifies a proxy 5xx without problem details as API_UNAVAILABLE', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(new Response('', { status: 500, statusText: 'Proxy error' })),
    )

    await expect(apiFetch('/api/v1/capabilities')).rejects.toMatchObject({
      problem: { code: 'API_UNAVAILABLE' },
    })
  })
})
