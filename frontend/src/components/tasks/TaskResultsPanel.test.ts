import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { NButton, NDrawer, NDropdown, NInput, NModal, NPagination, NSelect } from 'naive-ui'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createI18n } from 'vue-i18n'
import en from '@/i18n/locales/en-US'
import zh from '@/i18n/locales/zh-CN'
import type { DesignTaskSnapshot, GeneDesignResult, GeneResultRow, QcDocument, ResultOverview } from '@/services/tasks'
import TaskResultsPanel from './TaskResultsPanel.vue'
import TaskQcPanel from './TaskQcPanel.vue'
import { evidenceGene } from '@/test/guideEvidence'

const api = vi.hoisted(() => ({ getResultGenes: vi.fn(), getResultGene: vi.fn(), exportResultCsv: vi.fn() }))
vi.mock('@/services/tasks', () => api)
enableAutoUnmount(afterEach)
afterEach(() => { vi.useRealTimers() })
beforeEach(() => {
  vi.resetAllMocks()
  api.getResultGenes.mockResolvedValue({ items: [row], total: 10000, page: 1, page_size: 20 })
})
const row: GeneResultRow = { gene_id: 'ENSG001', gene_symbol: 'MYH7', input_id: 'P12883',
  status: 'partial', selected_guide_count: 2, spacer_20nt: 'ACGTACGTACGTACGTACGT', pam: 'AGG',
  cfd_specificity_score: 0, reason: 'GUIDE_QUOTA_NOT_MET', source: 'mane_select' }

describe.each(['zh-CN', 'en-US'] as const)('Result browser (%s)', locale => {
  function setup() {
    const i18n = createI18n({ legacy: false, locale, messages: { 'zh-CN': zh, 'en-US': en } })
    return mount(TaskResultsPanel, {
      attachTo: document.body,
      props: { task: { id: 'tsk_test', created_at: '2026-09-15T00:00:00Z', species: 'human', assembly: 'hg38', mode: 'CRISPRi', target_count: 6, algorithm_profile_id: 'test-profile', algorithm_profile_version: '1.0', reference_release_id: 'reference-test' } as DesignTaskSnapshot,
        result: { task_id: 'tsk_test', guides_per_gene: 6,
          summary: { partial_target_count: 2, failed_target_count: 1, designed_target_count: 3, selected_guide_count: 20 },
          off_target: { engine: 'CRISPRitz', engine_version: '2.6.6', score_model: 'CFD', maximum_mismatches: 4, searched_guide_count: 120 } } as ResultOverview,
        qc: { overall_status: 'review', checks: [
          { category: 'library', code: 'FINAL_SELECTION_COMPLETE', status: 'warning', title: 'Selection' },
          { category: 'target', code: 'REGULATORY_WINDOW_OVERLAP', status: 'warning', title: 'TSS overlap' },
        ], limitations: [] } as unknown as QcDocument,
        accessToken: 'tat_test', downloadingArchive: false, archiveErrorCode: null },
      global: { plugins: [i18n], stubs: { TaskResultOverview: true } },
    })
  }
  it('renders only server page rows and replaces file lists with export actions', async () => {
    const wrapper = setup()
    await flushPromises()
    expect(wrapper.findAll('tbody tr')).toHaveLength(1)
    expect(wrapper.text()).toContain('MYH7')
    expect(wrapper.text()).toContain('ACGTACGTACGTACGTACGT')
    expect(wrapper.text()).toContain(locale === 'zh-CN' ? '通过筛选的 Guide 数量不足' : 'Fewer eligible guides than requested')
    expect(wrapper.findAll('.n-tabs-tab')).toHaveLength(3)
    expect(wrapper.get('.n-tabs-nav__suffix button').text()).toBe(locale === 'zh-CN' ? '导出结果' : 'Export results')
    expect(wrapper.getComponent(NDropdown).props('options').filter(option => option.type !== 'divider').map(option => option.key))
      .toEqual(['genes', 'guides', 'backups', 'archive'])
    expect(wrapper.find('.files-panel').exists()).toBe(false)
    expect(api.getResultGene).not.toHaveBeenCalled()
    wrapper.getComponent(NPagination).vm.$emit('update:page', 2)
    await flushPromises()
    expect(api.getResultGenes).toHaveBeenLastCalledWith('tsk_test', 'tat_test', expect.objectContaining({ page: 2 }), expect.any(AbortSignal))
    wrapper.getComponent(NSelect).vm.$emit('update:value', 'skipped')
    await flushPromises()
    expect(api.getResultGenes).toHaveBeenLastCalledWith('tsk_test', 'tat_test', expect.objectContaining({ page: 1, status: 'skipped' }), expect.any(AbortSignal))
    wrapper.getComponent(NDropdown).vm.$emit('select', 'archive')
    expect(wrapper.emitted('downloadArchive')).toHaveLength(1)
  })
  it('keeps configuration secondary and preserves the result page when changing tabs', async () => {
    vi.useFakeTimers()
    const wrapper = setup()
    await flushPromises()
    wrapper.getComponent(NInput).vm.$emit('update:value', 'MYH7')
    await vi.advanceTimersByTimeAsync(300)
    wrapper.getComponent(NSelect).vm.$emit('update:value', 'partial')
    await flushPromises()
    expect(wrapper.find('.result-configuration').exists()).toBe(false)
    wrapper.getComponent(NPagination).vm.$emit('update:page', 2)
    await flushPromises()
    const calls = api.getResultGenes.mock.calls.length
    await wrapper.findAll('.n-tabs-tab')[2]!.trigger('click')
    await flushPromises()
    expect(wrapper.get('.result-configuration').text()).toContain('reference-test')
    expect(wrapper.get('.result-configuration').text()).toContain('CRISPRitz')
    expect(wrapper.get('.gene-results-table').isVisible()).toBe(false)
    await wrapper.findAll('.n-tabs-tab')[0]!.trigger('click')
    await flushPromises()
    expect(wrapper.get('.gene-results-table').isVisible()).toBe(true)
    expect(wrapper.getComponent(NPagination).props('page')).toBe(2)
    expect(wrapper.getComponent(NInput).props('value')).toBe('MYH7')
    expect(wrapper.getComponent(NSelect).props('value')).toBe('partial')
    expect(api.getResultGenes).toHaveBeenCalledTimes(calls)
  })
  it.each(['partial', 'failed', 'all'] as const)('opens %s genes from QC with a clean first page and no full-result requests', async status => {
    vi.useFakeTimers()
    const wrapper = setup()
    await flushPromises()
    wrapper.getComponent(NInput).vm.$emit('update:value', 'MYH7')
    await vi.advanceTimersByTimeAsync(300)
    wrapper.getComponent(NPagination).vm.$emit('update:page', 3)
    await flushPromises()
    wrapper.getComponent(NInput).vm.$emit('update:value', 'PENDING')
    await vi.advanceTimersByTimeAsync(100)
    await wrapper.findAll('.n-tabs-tab')[1]!.trigger('click')
    await flushPromises()
    expect(wrapper.get('.gene-results-table').isVisible()).toBe(false)
    const before = api.getResultGenes.mock.calls.length
    const qc = wrapper.getComponent(TaskQcPanel)
    expect(qc.props('result')).toBe(wrapper.props('result'))
    const label = (locale === 'zh-CN' ? zh : en).task.results.qc.actions[status === 'all' ? 'genes' : status]
    const action = qc.findAll('button').find(button => button.text() === label)!
    await action.trigger('click')
    await flushPromises()
    expect(wrapper.get('.gene-results-table').isVisible()).toBe(true)
    expect(wrapper.getComponent(NInput).props('value')).toBe('')
    expect(wrapper.getComponent(NSelect).props('value')).toBe(status)
    expect(wrapper.getComponent(NPagination).props('page')).toBe(1)
    expect(api.getResultGenes).toHaveBeenCalledTimes(before + 1)
    expect(api.getResultGenes).toHaveBeenLastCalledWith('tsk_test', 'tat_test', { q: '', status, page: 1, pageSize: 20 }, expect.any(AbortSignal))
    await vi.advanceTimersByTimeAsync(500)
    expect(api.getResultGenes).toHaveBeenCalledTimes(before + 1)
    expect(api.getResultGene).not.toHaveBeenCalled()
    expect(api.exportResultCsv).not.toHaveBeenCalled()
  })
  it('shows skipped reasons in a dialog without opening a drawer or querying candidate data', async () => {
    api.getResultGenes.mockResolvedValue({ items: [{ ...row, status: 'skipped', reason: 'NO_ACTIVE_TSS', spacer_20nt: null }], total: 1, page: 1, page_size: 20 })
    const wrapper = setup()
    await flushPromises()
    await wrapper.get('.result-gene button').trigger('click')
    await flushPromises()
    expect(api.getResultGene).not.toHaveBeenCalled()
    expect(wrapper.getComponent(NDrawer).props('show')).toBe(false)
    expect(wrapper.getComponent(NModal).props('show')).toBe(true)
    expect(document.querySelector('.gene-empty-notice')!.textContent).toContain((locale === 'zh-CN' ? zh : en).design.strategy.findings.NO_ACTIVE_TSS.title)
    wrapper.getComponent(NModal).vm.$emit('positive-click')
    await flushPromises()
    expect(wrapper.getComponent(NModal).props('show')).toBe(false)
  })
  it('waits for candidate data before opening either surface and shows empty results in a dialog', async () => {
    let resolve!: (value: GeneDesignResult) => void
    api.getResultGene.mockReturnValueOnce(new Promise<GeneDesignResult>(done => { resolve = done }))
    const wrapper = setup()
    await flushPromises()
    await wrapper.get('.result-gene button').trigger('click')
    expect(wrapper.getComponent(NDrawer).props('show')).toBe(false)
    expect(wrapper.getComponent(NModal).props('show')).toBe(false)
    expect(wrapper.findAllComponents(NButton).some(button => button.props('loading'))).toBe(true)
    resolve({ ...evidenceGene(0), status: 'failed', failure_code: 'NO_ACTIVE_TSS' })
    await flushPromises()
    expect(wrapper.getComponent(NDrawer).props('show')).toBe(false)
    expect(wrapper.getComponent(NModal).props('show')).toBe(true)
    expect(document.querySelector('.gene-empty-notice')!.textContent).toContain((locale === 'zh-CN' ? zh : en).design.strategy.findings.NO_ACTIVE_TSS.title)
  })
  it('keeps failed candidates available in the drawer when no guide was selected', async () => {
    const detail = evidenceGene(3)
    detail.status = 'failed'
    detail.selected_guide_count = 0
    detail.guides.forEach(guide => { guide.decision = 'rejected'; guide.qc_passed = false; guide.final_selection_phase = null })
    api.getResultGenes.mockResolvedValue({ items: [{ ...row, status: 'failed', selected_guide_count: 0 }], total: 1, page: 1, page_size: 20 })
    api.getResultGene.mockResolvedValue(detail)
    const wrapper = setup()
    await flushPromises()
    await wrapper.get('.result-gene button').trigger('click')
    await flushPromises()
    expect(wrapper.getComponent(NDrawer).props('show')).toBe(true)
    expect(wrapper.getComponent(NModal).props('show')).toBe(false)
    expect(document.querySelectorAll('tr[data-guide-id]')).toHaveLength(3)
  })
  it('keeps request errors distinct from empty scientific results and allows retry', async () => {
    api.getResultGene.mockRejectedValueOnce(new Error('network'))
    const wrapper = setup()
    await flushPromises()
    await wrapper.get('.result-gene button').trigger('click')
    await flushPromises()
    expect(wrapper.getComponent(NDrawer).props('show')).toBe(true)
    expect(wrapper.getComponent(NModal).props('show')).toBe(false)
    expect(document.querySelector('.gene-detail-body')!.textContent).toContain('UNEXPECTED_ERROR')
    api.getResultGene.mockResolvedValueOnce(evidenceGene(3))
    ;(document.querySelector('.gene-detail-body .error-action button') as HTMLButtonElement).click()
    await flushPromises()
    expect(document.querySelectorAll('tr[data-guide-id]')).toHaveLength(3)
  })
  it('shows labelled guide controls in the drawer and switches the visible sequences without refetching', async () => {
    const guide = { id: 'g1', sequence: 'ACGTACGTACGTACGTACGT', pam: 'AGG', contig: 'chr1',
      strand: '+', protospacer_start_0based: 10, gc_fraction: 0.5, decision: 'selected', selection_rank: 1,
      shortlist_rank: 1, qc_passed: true, reason_codes: [],
      targeting_context: { kind: 'tss', tss_peak_id: 'p1', relative_to_tss_bp: -20, window_class: 'standard' } }
    api.getResultGene.mockResolvedValue({ gene_id: row.gene_id, gene_symbol: row.gene_symbol,
      target_evidence: { kind: 'tss', selected_peaks: [] },
      guides: [guide, { ...guide, id: 'g2', sequence: 'TTTTACGTACGTACGTACGT', decision: 'backup', selection_rank: null, backup_rank: 1 }],
    } as GeneDesignResult)
    const wrapper = setup()
    await flushPromises()
    await wrapper.get('.result-gene button').trigger('click')
    await flushPromises()
    const group = document.querySelector('.guide-selection')!
    const toolbar = group.closest('.guide-table-toolbar')!
    expect(toolbar).not.toBeNull()
    expect(toolbar.parentElement?.classList.contains('guide-table-context')).toBe(true)
    expect(toolbar.parentElement?.nextElementSibling?.classList.contains('guide-table-wrap')).toBe(true)
    expect(document.querySelector('.gene-detail-identifiers')!.textContent).toContain('P12883')
    expect(document.querySelector('.gene-detail-body > .gene-input')).toBeNull()
    expect(group.textContent).toContain(locale === 'zh-CN' ? '全部' : 'All')
    expect(group.textContent).toContain(locale === 'zh-CN' ? '通过未入选' : 'Passed, not selected')
    expect([...group.querySelectorAll('.guide-selection-count')].map(el => el.textContent)).toEqual(['2', '1', '1', '0'])
    expect(document.querySelector('.guide-table-wrap')!.textContent).toContain(guide.sequence)
    const radios = group.querySelectorAll<HTMLInputElement>('input[type="radio"]')
    radios[2]!.click()
    await flushPromises()
    expect(document.querySelector('.guide-table-wrap')!.textContent).toContain('TTTTACGTACGTACGTACGT')
    expect(document.querySelector('.guide-table-wrap')!.textContent).not.toContain(guide.sequence)
    expect(document.querySelector('.guide-order-hint')).toBeNull()
    expect(api.getResultGene).toHaveBeenCalledTimes(1)
  })
})
