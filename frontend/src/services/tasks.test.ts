import { afterEach, describe, expect, it, vi } from 'vitest'

import {
  cancelDesignTask,
  deleteDesignTask,
  getDesignTaskDiagnostic,
  getDesignTask,
  retryDesignTask,
  submitDesignTask,
  type DesignSpecification,
} from '@/services/tasks'

function jsonResponse(body: object): Response {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { 'Content-Type': 'application/json' },
  })
}

describe('task services', () => {
  it('deletes with task authorization and accepts an empty 204 response', async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 204 }))
    vi.stubGlobal('fetch', fetchMock)
    await expect(deleteDesignTask('tsk_test/extra', 'tat_private')).resolves.toBeUndefined()
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(url).toBe('/api/v1/design-tasks/tsk_test%2Fextra')
    expect(init.method).toBe('DELETE')
    expect(new Headers(init.headers).get('Authorization')).toBe('Task tat_private')
    expect(url).not.toContain('tat_private')
  })
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('keeps the idempotency key in a request header', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse({
        task: { id: 'tsk_test' },
        task_access_token: 'tat_test',
        reused: false,
      }),
    )
    vi.stubGlobal('fetch', fetchMock)

    const specification = { schema_version: '1.0' } as DesignSpecification
    await submitDesignTask(specification, 'submission_0123456789abcdef0123456789abcdef')

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    const headers = new Headers(init.headers)
    expect(url).toBe('/api/v1/design-tasks')
    expect(headers.get('Idempotency-Key')).toBe('submission_0123456789abcdef0123456789abcdef')
    expect(init.body).toBe(JSON.stringify(specification))
  })

  it('uses task authorization and safely encodes the task ID', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ id: 'tsk_test' }))
    vi.stubGlobal('fetch', fetchMock)

    await getDesignTask('tsk_test/extra', 'tat_secret')

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    const headers = new Headers(init.headers)
    expect(url).toBe('/api/v1/design-tasks/tsk_test%2Fextra')
    expect(headers.get('Authorization')).toBe('Task tat_secret')
  })

  it('cancels a task with task authorization and no request body', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse({
        id: 'tsk_test',
        status: 'cancelling',
      }),
    )
    vi.stubGlobal('fetch', fetchMock)

    await cancelDesignTask('tsk_test/extra', 'tat_secret')

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    const headers = new Headers(init.headers)
    expect(url).toBe('/api/v1/design-tasks/tsk_test%2Fextra/cancel')
    expect(init.method).toBe('POST')
    expect(init.body).toBeUndefined()
    expect(headers.get('Authorization')).toBe('Task tat_secret')
  })

  it('requeues a failed task with task authorization and no request body', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse({
        id: 'tsk_test',
        status: 'queued',
      }),
    )
    vi.stubGlobal('fetch', fetchMock)

    await retryDesignTask('tsk_test/extra', 'tat_secret')

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    const headers = new Headers(init.headers)
    expect(url).toBe('/api/v1/design-tasks/tsk_test%2Fextra/retry')
    expect(init.method).toBe('POST')
    expect(init.body).toBeUndefined()
    expect(headers.get('Authorization')).toBe('Task tat_secret')
  })

  it('reads a task diagnostic through the same task authorization boundary', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse({
        task_id: 'tsk_test',
        status: 'failed',
        stage: 'candidate_generation',
        error_code: 'DESIGN_PIPELINE_FAILED',
        error_message: 'pipeline failed',
        diagnostic_id: 'diag_test',
        log: 'runner exited with code 1',
        log_truncated: false,
      }),
    )
    vi.stubGlobal('fetch', fetchMock)

    await getDesignTaskDiagnostic('tsk_test/extra', 'tat_secret')

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    const headers = new Headers(init.headers)
    expect(url).toBe('/api/v1/design-tasks/tsk_test%2Fextra/diagnostic')
    expect(headers.get('Authorization')).toBe('Task tat_secret')
  })
})
