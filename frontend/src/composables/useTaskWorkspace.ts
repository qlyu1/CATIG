import { useDocumentVisibility, useIntervalFn } from '@vueuse/core'
import { computed, onUnmounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'

import { getApiErrorCode } from '@/api/http'
import {
  readTaskCredential,
  saveTaskAccess,
  saveTaskHistory,
  type StoredTaskCredential,
} from '@/services/browserStorage'
import {
  cancelDesignTask,
  downloadDesignArtifact,
  downloadDesignArchive,
  getDesignQc,
  getDesignResult,
  getDesignTask,
  getDesignTaskDiagnostic,
  retryDesignTask,
  type ResultOverview,
  type TaskDiagnostic,
  type DesignTaskSnapshot,
  type QcDocument,
  type TaskArtifact,
} from '@/services/tasks'
import { formatArtifactPreview, isArtifactPreviewable } from '@/utils/artifactPreview'
import { copyText } from '@/utils/clipboard'
import {
  buildTaskAccessLink,
  clearLocationFragment,
  parseTaskAccessFragment,
} from '@/utils/taskAccessLink'

const TERMINAL_STATUSES = new Set<DesignTaskSnapshot['status']>([
  'completed',
  'failed',
  'cancelled',
  'interrupted',
])

export function useTaskWorkspace() {
  const route = useRoute()
  const visibility = useDocumentVisibility()
  const credential = ref<StoredTaskCredential | null>(null)
  const snapshot = ref<DesignTaskSnapshot | null>(null)
  const loading = ref(true)
  const refreshing = ref(false)
  const errorCode = ref<string | null>(null)
  const result = ref<ResultOverview | null>(null)
  const qc = ref<QcDocument | null>(null)
  const artifacts = ref<TaskArtifact[]>([])
  const resultsLoading = ref(false)
  const resultsErrorCode = ref<string | null>(null)
  const cancellationRequesting = ref(false)
  const cancellationErrorCode = ref<string | null>(null)
  const retryRequesting = ref(false)
  const retryErrorCode = ref<string | null>(null)
  const diagnostic = ref<TaskDiagnostic | null>(null)
  const diagnosticLoading = ref(false)
  const diagnosticErrorCode = ref<string | null>(null)
  const downloadingArtifactId = ref<string | null>(null)
  const downloadingArchive = ref(false)
  const archiveErrorCode = ref<string | null>(null)
  const previewArtifact = ref<TaskArtifact | null>(null)
  const previewContent = ref('')
  const previewLoading = ref(false)
  const previewErrorCode = ref<string | null>(null)
  const accessLinkImportErrorCode = ref<string | null>(null)
  const accessLinkImported = ref(false)
  const accessLinkCopyState = ref<'idle' | 'copying' | 'copied' | 'manual'>('idle')
  const manualAccessLink = ref('')
  let copyStateTimer: ReturnType<typeof setTimeout> | undefined
  let previewRequestController: AbortController | undefined
  let requestController = new AbortController()
  let disposed = false

  const taskId = computed(() =>
    typeof route.params.taskId === 'string' ? route.params.taskId : '',
  )
  const isTerminal = computed(() =>
    snapshot.value ? TERMINAL_STATUSES.has(snapshot.value.status) : false,
  )
  const { pause, resume } = useIntervalFn(
    () => {
      void refresh()
    },
    10_000,
    { immediate: false },
  )

  watch([visibility, isTerminal], ([currentVisibility, terminal]) => {
    if (!disposed && currentVisibility === 'visible' && !terminal && credential.value &&
        !loading.value && !retryRequesting.value && !cancellationRequesting.value) resume()
    else pause()
  })

  onUnmounted(() => {
    disposed = true
    invalidateRequests()
    if (copyStateTimer) clearTimeout(copyStateTimer)
  })

  watch(taskId, () => { void initialize() }, { flush: 'sync' })

  function requestContext() {
    const controller = requestController
    const id = taskId.value
    return {
      id,
      signal: controller.signal,
      isCurrent: () => !disposed && !controller.signal.aborted && controller === requestController && id === taskId.value,
    }
  }

  function invalidateRequests(): void {
    requestController.abort()
    requestController = new AbortController()
    pause()
    refreshing.value = false
    resultsLoading.value = false
    diagnosticLoading.value = false
    downloadingArtifactId.value = null
    downloadingArchive.value = false
    archiveErrorCode.value = null
    closeArtifactPreview()
    if (copyStateTimer) clearTimeout(copyStateTimer)
    closeManualAccessLink()
  }

  async function initialize(): Promise<void> {
    if (disposed) return
    invalidateRequests()
    const request = requestContext()
    credential.value = null
    snapshot.value = null
    result.value = null
    qc.value = null
    artifacts.value = []
    diagnostic.value = null
    diagnosticErrorCode.value = null
    resultsErrorCode.value = null
    cancellationRequesting.value = false
    cancellationErrorCode.value = null
    retryRequesting.value = false
    loading.value = true
    errorCode.value = null
    accessLinkImportErrorCode.value = null
    accessLinkImported.value = false
    retryErrorCode.value = null
    try {
      // Capture and clear this route's fragment before any asynchronous work.
      const accessFragment = parseTaskAccessFragment(window.location.hash)
      if (accessFragment.status !== 'absent') clearLocationFragment()
      const storedCredential = await readTaskCredential(request.id)
      if (!request.isCurrent()) return

      if (accessFragment.status === 'valid') {
        try {
          const importedCredential: StoredTaskCredential = {
            taskId: request.id,
            accessToken: accessFragment.accessToken,
            savedAt: new Date().toISOString(),
          }
          const importedSnapshot = await getDesignTask(
            request.id,
            importedCredential.accessToken,
            request.signal,
          )
          if (!request.isCurrent()) return
          await saveTaskAccess(importedCredential, importedSnapshot)
          if (!request.isCurrent()) return
          credential.value = importedCredential
          snapshot.value = importedSnapshot
          accessLinkImported.value = true
          await continueFromSnapshot()
          return
        } catch (error) {
          if (!request.isCurrent()) return
          accessLinkImportErrorCode.value = getApiErrorCode(error)
        }
      } else if (accessFragment.status === 'invalid') {
        accessLinkImportErrorCode.value = 'TASK_ACCESS_LINK_INVALID'
      }

      if (!isCredential(storedCredential, request.id)) {
        errorCode.value = accessLinkImportErrorCode.value ?? 'TASK_CREDENTIAL_NOT_FOUND'
        return
      }
      credential.value = storedCredential
      await refresh()
      if (!request.isCurrent()) return
      if (!isTerminal.value && visibility.value === 'visible') resume()
    } catch (error) {
      if (!request.isCurrent()) return
      errorCode.value = getApiErrorCode(error)
    } finally {
      if (request.isCurrent()) loading.value = false
    }
  }

  async function continueFromSnapshot(): Promise<void> {
    if (!snapshot.value) return
    if (isTerminal.value) {
      pause()
      if (snapshot.value.status === 'completed') await loadResults()
      else if (['failed', 'interrupted'].includes(snapshot.value.status)) await loadDiagnostic()
    } else if (visibility.value === 'visible') {
      resume()
    }
  }

  async function refresh(): Promise<void> {
    if (disposed || !credential.value || refreshing.value || retryRequesting.value || cancellationRequesting.value) return
    const request = requestContext()
    refreshing.value = true
    try {
      const latestSnapshot = await getDesignTask(request.id, credential.value.accessToken, request.signal)
      if (!request.isCurrent()) return
      snapshot.value = latestSnapshot
      await saveTaskHistory(latestSnapshot).catch(() => undefined)
      if (!request.isCurrent()) return
      errorCode.value = null
      cancellationErrorCode.value = null
      retryErrorCode.value = null
      if (isTerminal.value) {
        pause()
        if (latestSnapshot.status === 'completed' && !result.value) await loadResults()
        else if (['failed', 'interrupted'].includes(latestSnapshot.status)) await loadDiagnostic()
      }
    } catch (error) {
      if (!request.isCurrent()) return
      errorCode.value = getApiErrorCode(error)
      pause()
    } finally {
      if (request.isCurrent()) refreshing.value = false
    }
  }

  async function requestCancellation(): Promise<void> {
    if (
      disposed || !credential.value ||
      !snapshot.value ||
      cancellationRequesting.value ||
      !['queued', 'running'].includes(snapshot.value.status)
    ) {
      return
    }

    invalidateRequests()
    const request = requestContext()
    cancellationRequesting.value = true
    cancellationErrorCode.value = null
    pause()
    try {
      const latestSnapshot = await cancelDesignTask(request.id, credential.value.accessToken, request.signal)
      if (!request.isCurrent()) return
      snapshot.value = latestSnapshot
      await saveTaskHistory(latestSnapshot).catch(() => undefined)
      if (!request.isCurrent()) return
      errorCode.value = null
    } catch (error) {
      if (!request.isCurrent()) return
      cancellationErrorCode.value = getApiErrorCode(error)
    } finally {
      if (request.isCurrent()) {
        cancellationRequesting.value = false
        if (!isTerminal.value && visibility.value === 'visible') resume()
      }
    }
  }

  async function requestRetry(): Promise<void> {
    if (
      disposed || !credential.value ||
      !snapshot.value ||
      retryRequesting.value ||
      !['failed', 'interrupted'].includes(snapshot.value.status)
    ) {
      return
    }

    invalidateRequests()
    const request = requestContext()
    retryRequesting.value = true
    retryErrorCode.value = null
    try {
      const queuedSnapshot = await retryDesignTask(
        request.id,
        credential.value.accessToken,
        request.signal,
      )
      if (!request.isCurrent()) return
      snapshot.value = queuedSnapshot
      diagnostic.value = null
      diagnosticErrorCode.value = null
      result.value = null
      qc.value = null
      artifacts.value = []
      // A retry starts a new execution attempt for the same task. Clear all
      // result/preview state so a stale artifact or previous load error cannot
      // remain visible while the task is queued again.
      resultsErrorCode.value = null
      closeArtifactPreview()
      await saveTaskHistory(queuedSnapshot).catch(() => undefined)
      if (!request.isCurrent()) return
      errorCode.value = null
      if (visibility.value === 'visible') resume()
    } catch (error) {
      if (!request.isCurrent()) return
      retryErrorCode.value = getApiErrorCode(error)
    } finally {
      if (request.isCurrent()) retryRequesting.value = false
    }
  }

  async function loadDiagnostic(): Promise<void> {
    if (
      disposed || !credential.value || retryRequesting.value ||
      !snapshot.value ||
      !['failed', 'interrupted'].includes(snapshot.value.status) ||
      diagnosticLoading.value
    ) {
      return
    }
    const task = snapshot.value
    const request = requestContext()
    // Keep the structured snapshot fields visible even if the optional log
    // endpoint is temporarily unavailable.
    diagnostic.value = {
      task_id: task.id,
      status: task.status,
      stage: task.stage,
      error_code: task.error_code ?? null,
      error_message: task.error_message ?? null,
      diagnostic_id: task.diagnostic_id ?? null,
      log: null,
      log_truncated: false,
    }
    diagnosticLoading.value = true
    diagnosticErrorCode.value = null
    try {
      const loadedDiagnostic = await getDesignTaskDiagnostic(
        request.id,
        credential.value.accessToken,
        request.signal,
      )
      if (request.isCurrent()) diagnostic.value = loadedDiagnostic
    } catch (error) {
      if (!request.isCurrent()) return
      diagnosticErrorCode.value = getApiErrorCode(error)
    } finally {
      if (request.isCurrent()) diagnosticLoading.value = false
    }
  }

  async function loadResults(): Promise<void> {
    if (disposed || !credential.value || resultsLoading.value || retryRequesting.value) return
    const request = requestContext()
    resultsLoading.value = true
    resultsErrorCode.value = null
    try {
      const [loadedResult, loadedQc] = await Promise.all([
        getDesignResult(request.id, credential.value.accessToken, request.signal),
        getDesignQc(request.id, credential.value.accessToken, request.signal),
      ])
      if (!request.isCurrent()) return
      result.value = loadedResult
      qc.value = loadedQc
    } catch (error) {
      if (!request.isCurrent()) return
      resultsErrorCode.value = getApiErrorCode(error)
    } finally {
      if (request.isCurrent()) resultsLoading.value = false
    }
  }

  async function downloadArchive(): Promise<void> {
    if (disposed || !credential.value || downloadingArchive.value || retryRequesting.value) return
    const request = requestContext()
    downloadingArchive.value = true
    archiveErrorCode.value = null
    try {
      const blob = await downloadDesignArchive(request.id, credential.value.accessToken, request.signal)
      if (!request.isCurrent()) return
      const url = URL.createObjectURL(blob)
      try {
        const anchor = document.createElement('a')
        anchor.href = url
        anchor.download = `${request.id}-results.zip`
        anchor.click()
      } finally {
        URL.revokeObjectURL(url)
      }
    } catch (error) {
      if (request.isCurrent()) archiveErrorCode.value = getApiErrorCode(error)
    } finally {
      if (request.isCurrent()) downloadingArchive.value = false
    }
  }

  async function downloadArtifact(artifact: TaskArtifact): Promise<void> {
    if (disposed || !credential.value || downloadingArtifactId.value || retryRequesting.value) return
    const request = requestContext()
    downloadingArtifactId.value = artifact.id
    resultsErrorCode.value = null
    try {
      const blob = await downloadDesignArtifact(
        request.id,
        artifact.id,
        credential.value.accessToken,
        request.signal,
      )
      if (!request.isCurrent()) return
      const url = URL.createObjectURL(blob)
      const anchor = document.createElement('a')
      anchor.href = url
      anchor.download = artifact.filename
      anchor.click()
      URL.revokeObjectURL(url)
    } catch (error) {
      if (!request.isCurrent()) return
      resultsErrorCode.value = getApiErrorCode(error)
    } finally {
      if (request.isCurrent()) downloadingArtifactId.value = null
    }
  }

  async function previewArtifactFile(artifact: TaskArtifact): Promise<void> {
    if (disposed || !credential.value || !isArtifactPreviewable(artifact) || retryRequesting.value) return

    previewRequestController?.abort()
    const controller = new AbortController()
    previewRequestController = controller
    previewArtifact.value = artifact
    previewContent.value = ''
    previewErrorCode.value = null
    previewLoading.value = true

    try {
      const blob = await downloadDesignArtifact(
        taskId.value,
        artifact.id,
        credential.value.accessToken,
        controller.signal,
      )
      const content = await blob.text()
      if (previewRequestController !== controller) return
      previewContent.value = formatArtifactPreview(content, artifact.media_type)
    } catch (error) {
      if (previewRequestController !== controller || controller.signal.aborted) return
      previewErrorCode.value = getApiErrorCode(error)
    } finally {
      if (previewRequestController === controller) {
        previewLoading.value = false
        previewRequestController = undefined
      }
    }
  }

  function closeArtifactPreview(): void {
    const controller = previewRequestController
    previewRequestController = undefined
    controller?.abort()
    previewArtifact.value = null
    previewContent.value = ''
    previewErrorCode.value = null
    previewLoading.value = false
  }

  async function copyTaskAccessLink(): Promise<void> {
    if (disposed || !credential.value || accessLinkCopyState.value === 'copying') return
    const request = requestContext()
    accessLinkCopyState.value = 'copying'
    if (copyStateTimer) clearTimeout(copyStateTimer)

    const accessLink = buildTaskAccessLink(taskId.value, credential.value.accessToken)
    const copied = await copyText(accessLink)
    if (!request.isCurrent()) return
    if (copied) {
      manualAccessLink.value = ''
      accessLinkCopyState.value = 'copied'
      copyStateTimer = setTimeout(() => {
        accessLinkCopyState.value = 'idle'
      }, 2_500)
      return
    }

    manualAccessLink.value = accessLink
    accessLinkCopyState.value = 'manual'
  }

  function closeManualAccessLink(): void {
    manualAccessLink.value = ''
    accessLinkCopyState.value = 'idle'
  }

  return {
    accessToken: computed(() => credential.value?.accessToken ?? ''),
    taskId,
    snapshot,
    loading,
    refreshing,
    errorCode,
    result,
    qc,
    artifacts,
    resultsLoading,
    resultsErrorCode,
    cancellationRequesting,
    cancellationErrorCode,
    retryRequesting,
    retryErrorCode,
    diagnostic,
    diagnosticLoading,
    diagnosticErrorCode,
    downloadingArtifactId,
    downloadingArchive,
    archiveErrorCode,
    previewArtifact,
    previewContent,
    previewLoading,
    previewErrorCode,
    accessLinkImportErrorCode,
    accessLinkImported,
    accessLinkCopyState,
    manualAccessLink,
    isTerminal,
    initialize,
    refresh,
    requestCancellation,
    requestRetry,
    loadDiagnostic,
    loadResults,
    downloadArtifact,
    downloadArchive,
    previewArtifactFile,
    closeArtifactPreview,
    copyTaskAccessLink,
    closeManualAccessLink,
  }
}

function isCredential(
  value: StoredTaskCredential | undefined,
  taskId: string,
): value is StoredTaskCredential {
  return Boolean(
    value &&
      value.taskId === taskId &&
      value.accessToken.length > 0,
  )
}
