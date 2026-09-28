import { onUnmounted, ref, shallowRef, watch } from 'vue'
import { useTimeoutFn } from '@vueuse/core'
import { getApiErrorCode } from '@/api/http'
import { exportResultCsv, getResultGene, getResultGenes } from '@/services/tasks'
import type { GeneDesignResult, GeneResultPage, GeneResultRow, ResultGeneStatus } from '@/services/tasks'
import { poolGuides } from '@/utils/guideEvidence'
import { exportExampleCsv, getExampleGene, getExampleGenes } from '@/services/examples'

export function useResultBrowser(identity: () => { taskId: string; token: string; publicExample?: boolean }) {
  const query = ref('')
  const search = ref('')
  const searchTimer = useTimeoutFn(() => { search.value = query.value }, 250, { immediate: false })
  watch(query, () => searchTimer.start(), { flush: 'sync' })
  const status = ref<ResultGeneStatus>('all')
  const page = ref(1)
  const pageSize = ref(20)
  const data = shallowRef<GeneResultPage | null>(null)
  const loading = ref(false)
  const error = ref<string | null>(null)
  const activeGene = shallowRef<GeneResultRow | null>(null)
  const emptyGene = shallowRef<GeneResultRow | null>(null)
  const detail = shallowRef<GeneDesignResult | null>(null)
  const detailLoading = ref(false)
  const detailError = ref<string | null>(null)
  const exporting = ref(false)
  const exportError = ref<string | null>(null)
  let listController: AbortController | undefined
  let detailController: AbortController | undefined
  let exportController: AbortController | undefined
  let disposed = false

  function valid(controller: AbortController, taskId: string, token: string) {
    return !disposed && !controller.signal.aborted && identity().taskId === taskId && identity().token === token
  }

  async function load() {
    listController?.abort()
    const controller = new AbortController()
    listController = controller
    const { taskId, token } = identity()
    if (!taskId || (!token && !identity().publicExample)) return
    loading.value = true
    error.value = null
    try {
      const parameters = { q: search.value, status: status.value, page: page.value, pageSize: pageSize.value }
      const result = identity().publicExample
        ? await getExampleGenes(taskId, parameters, controller.signal)
        : await getResultGenes(taskId, token, parameters, controller.signal)
      if (!valid(controller, taskId, token)) return
      data.value = result
    } catch (cause) {
      if (valid(controller, taskId, token)) { error.value = getApiErrorCode(cause); data.value = null }
    } finally {
      if (valid(controller, taskId, token)) loading.value = false
    }
  }

  function closeDetail() {
    detailController?.abort()
    activeGene.value = null
    emptyGene.value = null
    detail.value = null
    detailError.value = null
    detailLoading.value = false
  }

  async function openGene(row: GeneResultRow) {
    closeDetail()
    if (row.status === 'skipped') {
      emptyGene.value = row
      return
    }
    activeGene.value = row
    const controller = new AbortController()
    detailController = controller
    const { taskId, token } = identity()
    detailLoading.value = true
    try {
      const result = identity().publicExample
        ? await getExampleGene(taskId, row.gene_id, controller.signal)
        : await getResultGene(taskId, token, row.gene_id, controller.signal)
      if (!valid(controller, taskId, token)) return
      if (poolGuides(result).length === 0) {
        emptyGene.value = { ...row, reason: result.failure_code || row.reason || null }
        activeGene.value = null
      } else {
        detail.value = result
      }
    } catch (cause) {
      if (valid(controller, taskId, token)) detailError.value = getApiErrorCode(cause)
    } finally {
      if (valid(controller, taskId, token)) detailLoading.value = false
    }
  }

  async function download(kind: 'genes' | 'guides', includeBackups = false) {
    if (exporting.value) return
    const { taskId, token } = identity()
    const controller = new AbortController()
    exportController = controller
    exporting.value = true
    exportError.value = null
    try {
      const blob = identity().publicExample
        ? await exportExampleCsv(taskId, kind, includeBackups, controller.signal)
        : await exportResultCsv(taskId, token, kind, includeBackups, controller.signal)
      if (!valid(controller, taskId, token)) return
      const url = URL.createObjectURL(blob)
      try {
        const anchor = document.createElement('a')
        anchor.href = url
        anchor.download = `${taskId}-${kind === 'genes' ? 'gene_summary' : includeBackups ? 'guide_details_with_backups' : 'guide_details'}.csv`
        anchor.click()
      } finally { URL.revokeObjectURL(url) }
    } catch (cause) {
      if (valid(controller, taskId, token)) exportError.value = getApiErrorCode(cause)
    } finally {
      if (valid(controller, taskId, token)) exporting.value = false
    }
  }

  function showGenes(nextStatus: ResultGeneStatus) {
    query.value = ''
    searchTimer.stop()
    search.value = ''
    status.value = nextStatus
    page.value = 1
  }
  function resetFilters() { showGenes('all') }
  watch([search, status, pageSize], () => { page.value = 1 }, { flush: 'sync' })
  watch([search, status, pageSize, page], () => { void load() })
  watch([() => identity().taskId, () => identity().token, () => identity().publicExample], () => {
    listController?.abort(); exportController?.abort(); closeDetail()
    data.value = null; exporting.value = false; exportError.value = null
    resetFilters()
    void load()
  }, { immediate: true })
  onUnmounted(() => {
    disposed = true
    listController?.abort(); detailController?.abort(); exportController?.abort()
  })
  return { query, status, page, pageSize, data, loading, error, activeGene, emptyGene, detail, detailLoading, detailError,
    exporting, exportError, load, openGene, closeDetail, download, resetFilters, showGenes }
}
