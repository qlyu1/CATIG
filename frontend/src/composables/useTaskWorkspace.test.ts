import { mount, flushPromises, type VueWrapper } from '@vue/test-utils'
import { defineComponent, reactive } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { DesignTaskSnapshot, TaskArtifact } from '@/services/tasks'
import { useTaskWorkspace } from './useTaskWorkspace'

const mocks = vi.hoisted(() => ({
  readTaskCredential: vi.fn(),
  saveTaskAccess: vi.fn(),
  saveTaskHistory: vi.fn(),
  getDesignTask: vi.fn(),
  getDesignTaskDiagnostic: vi.fn(),
  retryDesignTask: vi.fn(),
  downloadDesignArtifact: vi.fn(),
  downloadDesignArchive: vi.fn(),
  getDesignResult: vi.fn(),
  getDesignQc: vi.fn(),
  getDesignArtifacts: vi.fn(),
  cancelDesignTask: vi.fn(),
  route: { params: { taskId: 'tsk_target' } },
  pause: vi.fn(),
  resume: vi.fn(),
}))

vi.mock('vue-router', () => ({
  useRoute: () => mocks.route,
}))

vi.mock('@vueuse/core', async () => {
  const { ref } = await vi.importActual<typeof import('vue')>('vue')
  return {
    useDocumentVisibility: () => ref('visible'),
    useIntervalFn: () => ({ pause: mocks.pause, resume: mocks.resume }),
  }
})

vi.mock('@/services/browserStorage', () => ({
  readTaskCredential: mocks.readTaskCredential,
  saveTaskAccess: mocks.saveTaskAccess,
  saveTaskHistory: mocks.saveTaskHistory,
}))

vi.mock('@/services/tasks', () => ({
  cancelDesignTask: mocks.cancelDesignTask,
  downloadDesignArtifact: mocks.downloadDesignArtifact,
  downloadDesignArchive: mocks.downloadDesignArchive,
  getDesignArtifacts: mocks.getDesignArtifacts,
  getDesignQc: mocks.getDesignQc,
  getDesignResult: mocks.getDesignResult,
  getDesignTask: mocks.getDesignTask,
  getDesignTaskDiagnostic: mocks.getDesignTaskDiagnostic,
  retryDesignTask: mocks.retryDesignTask,
}))

const ACCESS_TOKEN = `tat_${'a'.repeat(43)}`
const STORED_TOKEN = `tat_${'b'.repeat(43)}`
const wrappers: VueWrapper[] = []

function createWorkspace() {
  let workspace!: ReturnType<typeof useTaskWorkspace>
  wrappers.push(mount(defineComponent({
    setup() { workspace = useTaskWorkspace(); return () => null },
  })))
  return workspace
}

function deferred<T>() {
  let resolve!: (value: T) => void
  let reject!: (reason: unknown) => void
  const promise = new Promise<T>((accept, fail) => { resolve = accept; reject = fail })
  return { promise, resolve, reject }
}

function task(): DesignTaskSnapshot {
  return {
    id: 'tsk_target',
    status: 'running',
    stage: 'candidate_generation',
    progress: 0.35,
    project_name: 'Imported task',
    species: 'human',
    assembly: 'GRCh38',
    mode: 'CRISPR-KO',
    target_count: 1,
    algorithm_profile_id: 'contexttss-crispr-v2',
    algorithm_profile_version: '0.2.0',
    reference_release_id: 'human-grch38-v1',
    created_at: '2026-09-03T00:00:00Z',
    updated_at: '2026-09-03T00:01:00Z',
  }
}

describe('useTaskWorkspace task access import', () => {
  beforeEach(() => {
    vi.resetAllMocks()
    mocks.route = reactive({ params: { taskId: 'tsk_target' } })
    mocks.saveTaskHistory.mockResolvedValue(undefined)
    window.history.replaceState({}, '', '/tasks/tsk_target')
  })

  afterEach(() => {
    wrappers.splice(0).forEach(wrapper => wrapper.unmount())
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  async function downloadableWorkspace() {
    mocks.readTaskCredential.mockResolvedValue({ taskId: 'tsk_target', accessToken: STORED_TOKEN, savedAt: '' })
    mocks.getDesignTask.mockResolvedValue(task())
    const workspace = createWorkspace()
    await workspace.initialize()
    workspace.artifacts.value = [{ id: 'art_result' } as TaskArtifact]
    const OriginalURL = URL
    vi.stubGlobal('URL', class extends OriginalURL {
      static createObjectURL = vi.fn(() => 'blob:test-archive')
      static revokeObjectURL = vi.fn()
    })
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => undefined)
    return workspace
  }

  it('downloads one ZIP with task authorization and blocks duplicate clicks', async () => {
    const workspace = await downloadableWorkspace()
    const pending = deferred<Blob>()
    mocks.downloadDesignArchive.mockReturnValue(pending.promise)
    let filename = ''
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
      filename = this.download
    })
    const download = workspace.downloadArchive()
    expect(workspace.downloadingArchive.value).toBe(true)
    await workspace.downloadArchive()
    expect(mocks.downloadDesignArchive).toHaveBeenCalledTimes(1)
    expect(mocks.downloadDesignArchive).toHaveBeenCalledWith('tsk_target', STORED_TOKEN, expect.any(AbortSignal))
    pending.resolve(new Blob(['zip'], { type: 'application/zip' }))
    await download
    expect(filename).toBe('tsk_target-results.zip')
    expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:test-archive')
    expect(workspace.downloadingArchive.value).toBe(false)
    expect(workspace.archiveErrorCode.value).toBeNull()
  })

  it('reports archive failures separately from result loading and allows retry', async () => {
    const workspace = await downloadableWorkspace()
    mocks.downloadDesignArchive.mockRejectedValueOnce(new Error('download failed'))
    await workspace.downloadArchive()
    expect(workspace.downloadingArchive.value).toBe(false)
    expect(workspace.archiveErrorCode.value).toBe('UNEXPECTED_ERROR')
    expect(workspace.resultsErrorCode.value).toBeNull()
    mocks.downloadDesignArchive.mockResolvedValue(new Blob(['zip']))
    await workspace.downloadArchive()
    expect(workspace.archiveErrorCode.value).toBeNull()
  })

  it('aborts archive downloads on unmount and ignores late responses', async () => {
    const workspace = await downloadableWorkspace()
    const pending = deferred<Blob>()
    mocks.downloadDesignArchive.mockReturnValue(pending.promise)
    const download = workspace.downloadArchive()
    const signal = mocks.downloadDesignArchive.mock.calls[0]![2] as AbortSignal
    wrappers.splice(0).forEach(wrapper => wrapper.unmount())
    expect(signal.aborted).toBe(true)
    pending.resolve(new Blob(['zip']))
    await download
    expect(URL.createObjectURL).not.toHaveBeenCalled()
  })

  it('downloads the archive without preloading the artifact list', async () => {
    const workspace = await downloadableWorkspace()
    workspace.artifacts.value = []
    mocks.downloadDesignArchive.mockResolvedValue(new Blob(['zip']))
    await workspace.downloadArchive()
    expect(mocks.downloadDesignArchive).toHaveBeenCalledTimes(1)
    expect(mocks.getDesignArtifacts).not.toHaveBeenCalled()
  })

  it('verifies a fragment credential, persists access, and clears the URL', async () => {
    const snapshot = task()
    mocks.readTaskCredential.mockResolvedValue(undefined)
    mocks.getDesignTask.mockResolvedValue(snapshot)
    mocks.saveTaskAccess.mockResolvedValue(undefined)
    window.history.replaceState(
      {},
      '',
      `/tasks/tsk_target#access_token=${ACCESS_TOKEN}`,
    )

    const workspace = createWorkspace()
    await workspace.initialize()

    expect(mocks.getDesignTask).toHaveBeenCalledWith('tsk_target', ACCESS_TOKEN, expect.any(AbortSignal))
    expect(mocks.saveTaskAccess).toHaveBeenCalledWith(
      expect.objectContaining({ taskId: 'tsk_target', accessToken: ACCESS_TOKEN }),
      snapshot,
    )
    expect(workspace.snapshot.value).toEqual(snapshot)
    expect(workspace.accessLinkImported.value).toBe(true)
    expect(window.location.hash).toBe('')
  })

  it('does not overwrite a local credential when the fragment is invalid', async () => {
    const snapshot = task()
    mocks.readTaskCredential.mockResolvedValue({
      taskId: 'tsk_target',
      accessToken: STORED_TOKEN,
      savedAt: '2026-09-03T00:00:00Z',
    })
    mocks.getDesignTask.mockResolvedValue(snapshot)
    mocks.saveTaskHistory.mockResolvedValue(undefined)
    window.history.replaceState({}, '', '/tasks/tsk_target#access_token=tat_short')

    const workspace = createWorkspace()
    await workspace.initialize()

    expect(mocks.getDesignTask).toHaveBeenCalledWith('tsk_target', STORED_TOKEN, expect.any(AbortSignal))
    expect(mocks.saveTaskAccess).not.toHaveBeenCalled()
    expect(workspace.snapshot.value).toEqual(snapshot)
    expect(workspace.accessLinkImportErrorCode.value).toBe('TASK_ACCESS_LINK_INVALID')
    expect(window.location.hash).toBe('')
  })

  it('loads and formats a preview through the authenticated artifact endpoint', async () => {
    const snapshot = task()
    const resultArtifact: TaskArtifact = {
      id: 'art_result',
      key: 'result',
      category: 'result',
      filename: 'result.json',
      media_type: 'application/json',
      size_bytes: 14,
      sha256: 'a'.repeat(64),
      created_at: '2026-09-03T00:02:00Z',
    }
    mocks.readTaskCredential.mockResolvedValue({
      taskId: 'tsk_target',
      accessToken: STORED_TOKEN,
      savedAt: '2026-09-03T00:00:00Z',
    })
    mocks.getDesignTask.mockResolvedValue(snapshot)
    mocks.saveTaskHistory.mockResolvedValue(undefined)
    mocks.downloadDesignArtifact.mockResolvedValue(
      new Blob(['{"ready":true}'], { type: 'application/json' }),
    )
    window.history.replaceState({}, '', '/tasks/tsk_target')

    const workspace = createWorkspace()
    await workspace.initialize()
    await workspace.previewArtifactFile(resultArtifact)

    expect(mocks.downloadDesignArtifact).toHaveBeenCalledWith(
      'tsk_target',
      'art_result',
      STORED_TOKEN,
      expect.any(AbortSignal),
    )
    expect(workspace.previewContent.value).toBe('{\n  "ready": true\n}')
    expect(workspace.previewErrorCode.value).toBeNull()
  })

  it('clears stale result and preview state when retrying a terminal task', async () => {
    const failedSnapshot = { ...task(), status: 'failed' as const, stage: 'off_target' as const }
    const queuedSnapshot = { ...failedSnapshot, status: 'queued' as const, stage: null, progress: 0 }
    mocks.readTaskCredential.mockResolvedValue({
      taskId: 'tsk_target',
      accessToken: STORED_TOKEN,
      savedAt: '2026-09-03T00:00:00Z',
    })
    mocks.getDesignTask.mockResolvedValue(failedSnapshot)
    mocks.getDesignTaskDiagnostic.mockResolvedValue({
      task_id: 'tsk_target',
      status: 'failed',
      stage: 'off_target',
      error_code: 'DESIGN_PIPELINE_FAILED',
      error_message: 'pipeline failed',
      diagnostic_id: 'diag_test',
      log: 'runner exited with code 1',
      log_truncated: false,
    })
    mocks.saveTaskHistory.mockResolvedValue(undefined)
    mocks.retryDesignTask.mockResolvedValue(queuedSnapshot)
    window.history.replaceState({}, '', '/tasks/tsk_target')

    const workspace = createWorkspace()
    await workspace.initialize()
    workspace.result.value = { task_id: 'tsk_target' } as never
    workspace.qc.value = { task_id: 'tsk_target' } as never
    workspace.artifacts.value = [{ id: 'art_result' } as never]
    workspace.resultsErrorCode.value = 'ARTIFACT_UNAVAILABLE'
    workspace.previewArtifact.value = { id: 'art_result' } as never
    workspace.previewContent.value = 'stale'
    workspace.previewErrorCode.value = 'PREVIEW_FAILED'

    await workspace.requestRetry()

    expect(mocks.retryDesignTask).toHaveBeenCalledWith('tsk_target', STORED_TOKEN, expect.any(AbortSignal))
    expect(mocks.getDesignTaskDiagnostic).toHaveBeenCalledWith('tsk_target', STORED_TOKEN, expect.any(AbortSignal))
    expect(workspace.snapshot.value).toEqual(queuedSnapshot)
    expect(workspace.result.value).toBeNull()
    expect(workspace.qc.value).toBeNull()
    expect(workspace.artifacts.value).toEqual([])
    expect(workspace.resultsErrorCode.value).toBeNull()
    expect(workspace.previewArtifact.value).toBeNull()
    expect(workspace.previewContent.value).toBe('')
    expect(workspace.previewErrorCode.value).toBeNull()
  })

  it.each(['success', 'failure'] as const)('ignores an old task request after switching routes: %s', async outcome => {
    const oldRequest = deferred<DesignTaskSnapshot>()
    mocks.readTaskCredential.mockImplementation(async (id: string) => ({
      taskId: id, accessToken: id === 'tsk_target' ? STORED_TOKEN : ACCESS_TOKEN, savedAt: '',
    }))
    mocks.getDesignTask.mockImplementation((id: string) => id === 'tsk_target'
      ? oldRequest.promise : Promise.resolve({ ...task(), id: 'tsk_other', project_name: 'Other task' }))
    const workspace = createWorkspace()
    const loadingOld = workspace.initialize()
    await flushPromises()
    const oldSignal = mocks.getDesignTask.mock.calls[0]![2] as AbortSignal
    mocks.route.params.taskId = 'tsk_other'
    expect(workspace.snapshot.value).toBeNull()
    expect(oldSignal.aborted).toBe(true)
    await flushPromises()
    expect(mocks.getDesignTask).toHaveBeenCalledWith('tsk_other', ACCESS_TOKEN, expect.any(AbortSignal))
    if (outcome === 'success') oldRequest.resolve(task())
    else oldRequest.reject(new Error('old request failed'))
    await loadingOld
    expect(workspace.snapshot.value?.id).toBe('tsk_other')
    expect(workspace.errorCode.value).toBeNull()
    expect(workspace.loading.value).toBe(false)
  })

  it('does not use a previous credential or consume a new route fragment after a slow storage read', async () => {
    const storage = deferred<undefined>()
    mocks.readTaskCredential.mockImplementation((id: string) => id === 'tsk_target'
      ? storage.promise : Promise.resolve(undefined))
    mocks.getDesignTask.mockResolvedValue({ ...task(), id: 'tsk_other' })
    mocks.saveTaskAccess.mockResolvedValue(undefined)
    const workspace = createWorkspace()
    const oldLoad = workspace.initialize()
    window.history.replaceState({}, '', `/tasks/tsk_other#access_token=${ACCESS_TOKEN}`)
    mocks.route.params.taskId = 'tsk_other'
    await flushPromises()
    storage.resolve(undefined)
    await oldLoad
    expect(mocks.getDesignTask).toHaveBeenCalledTimes(1)
    expect(mocks.getDesignTask).toHaveBeenCalledWith('tsk_other', ACCESS_TOKEN, expect.any(AbortSignal))
    expect(workspace.snapshot.value?.id).toBe('tsk_other')
    expect(workspace.accessLinkImported.value).toBe(true)
  })

  it('clears the previous task when the next task has no browser credential', async () => {
    mocks.readTaskCredential.mockResolvedValueOnce({ taskId: 'tsk_target', accessToken: STORED_TOKEN, savedAt: '' })
    mocks.getDesignTask.mockResolvedValue(task())
    const workspace = createWorkspace()
    await workspace.initialize()
    workspace.result.value = { task_id: 'tsk_target' } as never
    workspace.manualAccessLink.value = 'old-sensitive-link'
    mocks.route.params.taskId = 'tsk_missing'
    await flushPromises()
    expect(workspace.snapshot.value).toBeNull()
    expect(workspace.result.value).toBeNull()
    expect(workspace.manualAccessLink.value).toBe('')
    expect(workspace.errorCode.value).toBe('TASK_CREDENTIAL_NOT_FOUND')
    expect(mocks.getDesignTask).toHaveBeenCalledTimes(1)
  })

  it('ignores an old diagnostic after retrying the same task', async () => {
    const diagnostic = deferred<never>()
    mocks.readTaskCredential.mockResolvedValue({ taskId: 'tsk_target', accessToken: STORED_TOKEN, savedAt: '' })
    mocks.getDesignTask.mockResolvedValue(task())
    const workspace = createWorkspace()
    await workspace.initialize()
    workspace.snapshot.value = { ...task(), status: 'failed' }
    mocks.getDesignTaskDiagnostic.mockReturnValue(diagnostic.promise)
    const oldLoad = workspace.loadDiagnostic()
    mocks.retryDesignTask.mockResolvedValue({ ...task(), status: 'queued', stage: null })
    await workspace.requestRetry()
    diagnostic.resolve({ task_id: 'tsk_target', log: 'stale failure' } as never)
    await oldLoad
    expect(workspace.snapshot.value?.status).toBe('queued')
    expect(workspace.diagnostic.value).toBeNull()
    expect(workspace.diagnosticLoading.value).toBe(false)
  })

  it('ignores old results and aborts requests when the component unmounts', async () => {
    const result = deferred<never>()
    mocks.readTaskCredential.mockResolvedValue({ taskId: 'tsk_target', accessToken: STORED_TOKEN, savedAt: '' })
    mocks.getDesignTask.mockResolvedValue(task())
    mocks.getDesignResult.mockReturnValue(result.promise)
    mocks.getDesignQc.mockResolvedValue({})
    mocks.getDesignArtifacts.mockResolvedValue([])
    const workspace = createWorkspace()
    await workspace.initialize()
    const loading = workspace.loadResults()
    const signal = mocks.getDesignResult.mock.calls[0]![2] as AbortSignal
    wrappers.pop()!.unmount()
    expect(signal.aborted).toBe(true)
    result.resolve({ task_id: 'tsk_target' } as never)
    await loading
    expect(workspace.result.value).toBeNull()
    expect(workspace.resultsLoading.value).toBe(false)
  })
})
