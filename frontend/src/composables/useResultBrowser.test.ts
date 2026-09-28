import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { defineComponent, reactive } from 'vue'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { useResultBrowser } from './useResultBrowser'
import type { GeneResultRow } from '@/services/tasks'
import { evidenceGene } from '@/test/guideEvidence'
const api = vi.hoisted(() => ({ getResultGenes: vi.fn(), getResultGene: vi.fn(), exportResultCsv: vi.fn() }))
const examples = vi.hoisted(() => ({ getExampleGenes: vi.fn(), getExampleGene: vi.fn(), exportExampleCsv: vi.fn() }))
vi.mock('@/services/tasks', () => api)
vi.mock('@/services/examples', () => examples)
enableAutoUnmount(afterEach)
beforeEach(() => { vi.resetAllMocks(); api.getResultGenes.mockResolvedValue({ items: [], total: 0, page: 1, page_size: 20 }) })
afterEach(() => { vi.useRealTimers(); vi.restoreAllMocks(); vi.unstubAllGlobals() })
function setup(publicExample = false) {
  const identity = reactive({ taskId: 'tsk_a', token: publicExample ? '' : 'tat_a', publicExample })
  let browser!: ReturnType<typeof useResultBrowser>
  const wrapper = mount(defineComponent({ setup() { browser = useResultBrowser(() => identity); return () => null } }))
  return { browser, identity, wrapper }
}
function deferred<T>() {
  let resolve!: (value: T) => void
  const promise = new Promise<T>(done => { resolve = done })
  return { promise, resolve }
}
const row = { gene_id: 'GENE_A', gene_symbol: 'A', status: 'designed' } as GeneResultRow
it('browses public examples without private task API calls or tokens', async () => {
  examples.getExampleGenes.mockResolvedValue({ items: [row], total: 1, page: 1, page_size: 20 })
  examples.getExampleGene.mockResolvedValue(evidenceGene())
  const { browser } = setup(true)
  await flushPromises()
  expect(examples.getExampleGenes).toHaveBeenCalledWith('tsk_a', expect.objectContaining({ page: 1 }), expect.any(AbortSignal))
  expect(api.getResultGenes).not.toHaveBeenCalled()
  await browser.openGene(row)
  expect(examples.getExampleGene).toHaveBeenCalledWith('tsk_a', 'GENE_A', expect.any(AbortSignal))
  expect(api.getResultGene).not.toHaveBeenCalled()
})
it('debounces searches and discards late pages after filter or task changes', async () => {
  vi.useFakeTimers()
  const { browser, identity } = setup()
  await flushPromises()
  browser.query.value = 'M'; browser.query.value = 'MYH7'
  await vi.advanceTimersByTimeAsync(300)
  expect(api.getResultGenes).toHaveBeenCalledTimes(2)
  expect(api.getResultGenes.mock.calls[1]![2].q).toBe('MYH7')
  const pending = deferred<unknown>()
  api.getResultGenes.mockReturnValueOnce(pending.promise)
  browser.page.value = 2
  await flushPromises()
  const oldSignal = api.getResultGenes.mock.calls.at(-1)![3] as AbortSignal
  identity.taskId = 'tsk_b'
  await flushPromises()
  expect(oldSignal.aborted).toBe(true)
  pending.resolve({ items: [row], total: 9, page: 2, page_size: 20 })
  await flushPromises()
  expect(browser.data.value?.items).toEqual([])
})
it.each(['partial', 'failed', 'all'] as const)('opens %s genes on page one with no stale or pending search requests', async status => {
  vi.useFakeTimers()
  const { browser } = setup()
  await flushPromises()
  browser.query.value = 'MYH7'
  await vi.advanceTimersByTimeAsync(300)
  browser.page.value = 3
  await flushPromises()
  browser.query.value = 'PENDING'
  await vi.advanceTimersByTimeAsync(100)
  const before = api.getResultGenes.mock.calls.length
  browser.showGenes(status)
  await flushPromises()
  expect(browser.query.value).toBe('')
  expect(browser.status.value).toBe(status)
  expect(browser.page.value).toBe(1)
  expect(api.getResultGenes).toHaveBeenCalledTimes(before + 1)
  expect(api.getResultGenes).toHaveBeenLastCalledWith('tsk_a', 'tat_a', { q: '', status, page: 1, pageSize: 20 }, expect.any(AbortSignal))
  await vi.advanceTimersByTimeAsync(500)
  expect(api.getResultGenes).toHaveBeenCalledTimes(before + 1)
  expect(api.getResultGene).not.toHaveBeenCalled()
  expect(api.exportResultCsv).not.toHaveBeenCalled()
})
it('cancels gene details on close and skips detail queries for excluded genes', async () => {
  const { browser } = setup()
  const pending = deferred<unknown>()
  api.getResultGene.mockReturnValueOnce(pending.promise)
  const request = browser.openGene(row)
  const signal = api.getResultGene.mock.calls[0]![3] as AbortSignal
  browser.closeDetail()
  pending.resolve({ gene_id: 'GENE_A' })
  await request
  expect(signal.aborted).toBe(true)
  expect(browser.detail.value).toBeNull()
  await browser.openGene({ ...row, status: 'skipped' })
  expect(api.getResultGene).toHaveBeenCalledTimes(1)
  expect(browser.activeGene.value).toBeNull()
  expect(browser.emptyGene.value?.gene_id).toBe(row.gene_id)
})
it('does not replace a newer skipped-gene notice with a late empty result', async () => {
  const { browser, identity } = setup()
  const pending = deferred<unknown>()
  api.getResultGene.mockReturnValueOnce(pending.promise)
  const request = browser.openGene(row)
  await browser.openGene({ ...row, gene_id: 'GENE_B', status: 'skipped', reason: 'NO_ACTIVE_TSS' })
  pending.resolve({ ...evidenceGene(0), failure_code: 'NO_CODING_CDS' })
  await request
  expect(browser.emptyGene.value?.gene_id).toBe('GENE_B')
  expect(browser.emptyGene.value?.reason).toBe('NO_ACTIVE_TSS')
  expect(browser.activeGene.value).toBeNull()
  identity.taskId = 'tsk_b'
  await flushPromises()
  expect(browser.emptyGene.value).toBeNull()
})
it('exports the full task, handles errors and prevents duplicate requests', async () => {
  const { browser, wrapper } = setup()
  const original = URL
  vi.stubGlobal('URL', class extends original { static createObjectURL = vi.fn(() => 'blob:csv'); static revokeObjectURL = vi.fn() })
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => undefined)
  const pending = deferred<Blob>()
  api.exportResultCsv.mockReturnValueOnce(pending.promise)
  browser.query.value = 'MYH7'; browser.status.value = 'partial'
  const request = browser.download('guides', true)
  await browser.download('genes')
  expect(api.exportResultCsv).toHaveBeenCalledTimes(1)
  expect(api.exportResultCsv).toHaveBeenCalledWith('tsk_a', 'tat_a', 'guides', true, expect.any(AbortSignal))
  pending.resolve(new Blob(['a,b']))
  await request
  expect(URL.revokeObjectURL).toHaveBeenCalled()
  api.exportResultCsv.mockRejectedValueOnce(new Error('network'))
  await browser.download('genes')
  expect(browser.exportError.value).toBe('UNEXPECTED_ERROR')
  const later = deferred<Blob>()
  api.exportResultCsv.mockReturnValueOnce(later.promise)
  const download = browser.download('genes')
  wrapper.unmount()
  later.resolve(new Blob(['late']))
  await download
  expect(URL.createObjectURL).toHaveBeenCalledTimes(1)
})
