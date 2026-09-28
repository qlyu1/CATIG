import { onScopeDispose, ref, shallowRef, watch } from 'vue'
import { getApiErrorCode } from '@/api/http'
import { downloadExampleArchive, getExample, type PublicExampleDetail } from '@/services/examples'

export function usePublicExample(taskId: () => string) {
  const data = shallowRef<PublicExampleDetail | null>(null)
  const loading = ref(false)
  const error = ref<string | null>(null)
  const downloading = ref(false)
  const downloadError = ref<string | null>(null)
  let controller: AbortController | undefined
  let downloadController: AbortController | undefined

  async function load() {
    controller?.abort()
    downloadController?.abort()
    const request = controller = new AbortController()
    const id = taskId()
    data.value = null
    error.value = null
    downloadError.value = null
    downloading.value = false
    loading.value = true
    try {
      const result = await getExample(id, request.signal)
      if (!request.signal.aborted && id === taskId()) data.value = result
    } catch (cause) {
      if (!request.signal.aborted) error.value = getApiErrorCode(cause)
    } finally {
      if (!request.signal.aborted) loading.value = false
    }
  }

  async function downloadArchive() {
    if (downloading.value || !data.value) return
    const id = taskId()
    const request = downloadController = new AbortController()
    downloading.value = true
    downloadError.value = null
    try {
      const blob = await downloadExampleArchive(id, request.signal)
      if (request.signal.aborted || id !== taskId()) return
      const url = URL.createObjectURL(blob)
      try {
        const anchor = document.createElement('a')
        anchor.href = url
        anchor.download = `${id}-example-results.zip`
        anchor.click()
      } finally { URL.revokeObjectURL(url) }
    } catch (cause) {
      if (!request.signal.aborted) downloadError.value = getApiErrorCode(cause)
    } finally {
      if (!request.signal.aborted) downloading.value = false
    }
  }

  watch(taskId, load, { immediate: true })
  onScopeDispose(() => { controller?.abort(); downloadController?.abort() })
  return { data, loading, error, downloading, downloadError, load, downloadArchive }
}
