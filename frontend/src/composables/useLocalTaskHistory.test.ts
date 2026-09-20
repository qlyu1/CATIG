import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError, type ProblemDetails } from '@/api/http'
import type { DesignTaskSnapshot } from '@/services/tasks'
import { useLocalTaskHistory } from './useLocalTaskHistory'

const storage = vi.hoisted(() => ({
  listTaskHistory: vi.fn(), listTaskCredentials: vi.fn(), saveTaskHistory: vi.fn(),
  readTaskCredential: vi.fn(), removeLocalTask: vi.fn(),
}))
const api = vi.hoisted(() => ({ deleteDesignTask: vi.fn(), getDesignTask: vi.fn() }))
vi.mock('@/services/browserStorage', () => storage)
vi.mock('@/services/tasks', () => api)
const record = { snapshot: { id: 'tsk_one', status: 'completed', updated_at: '2026-09-20T00:00:00Z' } as DesignTaskSnapshot, savedAt: '' }

beforeEach(() => {
  vi.resetAllMocks()
  storage.listTaskHistory.mockResolvedValue([record])
  storage.listTaskCredentials.mockResolvedValue([])
  storage.readTaskCredential.mockResolvedValue({ taskId: 'tsk_one', accessToken: 'tat_private' })
  storage.removeLocalTask.mockResolvedValue(undefined)
  api.deleteDesignTask.mockResolvedValue(undefined)
})

describe('local task deletion', () => {
  it('deletes from the server before removing credentials and history', async () => {
    const history = useLocalTaskHistory()
    await history.load()
    expect(await history.remove('tsk_one')).toBe(true)
    expect(api.deleteDesignTask).toHaveBeenCalledExactlyOnceWith('tsk_one', 'tat_private')
    expect(storage.removeLocalTask).toHaveBeenCalledExactlyOnceWith('tsk_one')
    expect(api.deleteDesignTask.mock.invocationCallOrder[0]).toBeLessThan(storage.removeLocalTask.mock.invocationCallOrder[0]!)
    expect(history.items.value).toEqual([])
  })

  it('retains the local record when the server rejects deletion', async () => {
    api.deleteDesignTask.mockRejectedValue(new ApiError({ code: 'TASK_NOT_DELETABLE' } as ProblemDetails, new Response(null, { status: 409 })))
    const history = useLocalTaskHistory()
    await history.load()
    expect(await history.remove('tsk_one')).toBe(false)
    expect(history.deletionErrorCode.value).toBe('TASK_NOT_DELETABLE')
    expect(history.items.value).toEqual([record])
    expect(storage.removeLocalTask).not.toHaveBeenCalled()
  })

  it('requires an explicit local-only removal when credentials are missing', async () => {
    storage.readTaskCredential.mockResolvedValue(undefined)
    const history = useLocalTaskHistory()
    await history.load()
    expect(await history.remove('tsk_one')).toBe(false)
    expect(history.deletionErrorCode.value).toBe('TASK_ACCESS_REQUIRED')
    expect(api.deleteDesignTask).not.toHaveBeenCalled()
    expect(storage.removeLocalTask).not.toHaveBeenCalled()
    expect(await history.remove('tsk_one', true)).toBe(true)
    expect(history.items.value).toEqual([])
  })

  it('keeps inaccessible or expired records until local-only removal is confirmed', async () => {
    api.deleteDesignTask.mockRejectedValue(new ApiError({ code: 'TASK_NOT_FOUND' } as ProblemDetails, new Response(null, { status: 404 })))
    const history = useLocalTaskHistory()
    await history.load()
    expect(await history.remove('tsk_one')).toBe(false)
    expect(history.deletionErrorCode.value).toBe('TASK_NOT_FOUND')
    expect(storage.removeLocalTask).not.toHaveBeenCalled()
    expect(await history.remove('tsk_one', true)).toBe(true)
    expect(api.deleteDesignTask).toHaveBeenCalledTimes(1)
  })

  it('retries failed local cleanup without deleting the server task twice', async () => {
    storage.removeLocalTask.mockRejectedValueOnce(new Error('storage blocked'))
    const history = useLocalTaskHistory()
    await history.load()
    expect(await history.remove('tsk_one')).toBe(false)
    expect(history.deletionErrorCode.value).toBe('LOCAL_TASK_REMOVE_FAILED')
    expect(history.items.value).toEqual([record])
    expect(await history.remove('tsk_one')).toBe(true)
    expect(api.deleteDesignTask).toHaveBeenCalledTimes(1)
    expect(history.items.value).toEqual([])
  })

  it('prevents duplicate deletions and history reloads while deletion is pending', async () => {
    let finish!: () => void
    api.deleteDesignTask.mockImplementation(() => new Promise<void>(resolve => { finish = resolve }))
    const history = useLocalTaskHistory()
    await history.load()
    const reads = storage.listTaskHistory.mock.calls.length
    const removal = history.remove('tsk_one')
    await vi.waitFor(() => expect(api.deleteDesignTask).toHaveBeenCalledTimes(1))
    expect(history.deletingTaskId.value).toBe('tsk_one')
    expect(await history.remove('tsk_one')).toBe(false)
    await history.load()
    expect(storage.listTaskHistory).toHaveBeenCalledTimes(reads)
    finish()
    expect(await removal).toBe(true)
    expect(history.deletingTaskId.value).toBeNull()
  })
})
