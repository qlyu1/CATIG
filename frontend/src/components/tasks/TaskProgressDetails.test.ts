import { mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import { nextTick, ref } from 'vue'
import { useDocumentVisibility, useElementVisibility, usePreferredReducedMotion } from '@vueuse/core'
import { createI18n } from 'vue-i18n'

import zhCN from '@/i18n/locales/zh-CN'
import enUS from '@/i18n/locales/en-US'
import type { DesignTaskSnapshot } from '@/services/tasks'

import TaskProgressDetails from './TaskProgressDetails.vue'

vi.mock('@vueuse/core', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@vueuse/core')>()
  const { ref } = await import('vue')
  return {
    ...actual,
    useDocumentVisibility: vi.fn(() => ref('visible')),
    useElementVisibility: vi.fn(() => ref(true)),
    usePreferredReducedMotion: vi.fn(() => ref('no-preference')),
  }
})

const task: DesignTaskSnapshot = {
  id: 'tsk_progress_test', status: 'running', stage: 'candidate_generation', progress: 0.2,
  project_name: 'Library', species: 'human', assembly: 'GRCh38', mode: 'CRISPRi',
  target_count: 10000, skipped_target_count: 12, algorithm_profile_id: 'contexttss-crispr-v2',
  algorithm_profile_version: '0.2.0', reference_release_id: 'reference-test',
  created_at: '2026-09-14T00:00:00Z', updated_at: '2026-09-14T00:01:00Z',
}
const details: NonNullable<DesignTaskSnapshot['progress_details']> = {
  phase: 'candidates', genes_total: 10000, genes_processed: 2400, skipped_genes: 12,
  candidate_count: 54000, round_number: 0, round_sequences: 0, assessed_sequences: 0,
  selected_guides: 0, last_gene_id: 'ENSG00000092054', last_gene_symbol: 'MYH7', gene_step: 'complete',
}

function render(snapshot: DesignTaskSnapshot, locale = 'zh-CN') {
  return mount(TaskProgressDetails, {
    props: { task: snapshot, locale },
    global: {
      stubs: { transition: true },
      plugins: [createI18n({ legacy: false, locale, messages: { 'zh-CN': zhCN, 'en-US': enUS } })],
    },
  })
}

describe('task work counters', () => {
  it.each(['zh-CN', 'en-US'])('shows frozen batch totals and separates global selection in %s', async locale => {
    const snapshot: DesignTaskSnapshot = { ...task, stage: 'off_target', progress_details: {
      ...details, phase: 'searching', round_number: 2, total_rounds: 3,
      round_sequences: 4096, assessed_sequences: 4096, total_sequences: 10000,
    } }
    const wrapper = render(snapshot, locale)
    expect(wrapper.get('h2').text()).toContain('2 / 3')
    expect(wrapper.text()).toContain('4,096 / 10,000')
    expect(wrapper.find('[data-step="selecting"]').exists()).toBe(false)
    await wrapper.setProps({ task: { ...snapshot, progress_details: {
      ...snapshot.progress_details!, phase: 'selecting', round_number: 3, assessed_sequences: 10000,
    } } })
    expect(wrapper.get('h2').text()).toContain(locale === 'zh-CN' ? '全局文库选择' : 'Selecting the global library')
    expect(wrapper.find('.batch-counts').exists()).toBe(false)
    wrapper.unmount()
  })
  it('animates only the current step and stops on refresh failure or termination', async () => {
    const snapshot: DesignTaskSnapshot = { ...task, progress_details: {
      ...details, current_gene_symbol: 'MYH7', gene_step: 'evidence',
    } }
    const wrapper = render(snapshot)
    expect(wrapper.findAll('.work-step-spinner')).toHaveLength(1)
    expect(wrapper.get('[data-step="evidence"] .work-step-spinner').exists()).toBe(true)
    await wrapper.setProps({ task: { ...snapshot, progress_details: { ...snapshot.progress_details!, gene_step: 'candidates' } } })
    expect(wrapper.findAll('.work-step-spinner')).toHaveLength(1)
    expect(wrapper.get('[data-step="candidates"] .work-step-spinner').exists()).toBe(true)
    await wrapper.setProps({ refreshFailed: true })
    expect(wrapper.find('.work-step-spinner').exists()).toBe(false)
    expect(wrapper.find('.work-step--active').exists()).toBe(true)
    await wrapper.setProps({ refreshFailed: false })
    expect(wrapper.findAll('.work-step-spinner')).toHaveLength(1)
    for (const status of ['cancelling', 'failed', 'interrupted', 'cancelled', 'completed'] as const) {
      await wrapper.setProps({ task: { ...snapshot, status } })
      expect(wrapper.find('.work-step-spinner').exists()).toBe(false)
      expect(wrapper.classes()).not.toContain('work-progress--motion')
    }
    wrapper.unmount()
  })

  it('disables motion off screen, in background tabs and with reduced motion enabled', async () => {
    const visible = ref(true)
    const documentVisibility = ref<DocumentVisibilityState>('visible')
    const reducedMotion = ref<'reduce' | 'no-preference'>('no-preference')
    vi.mocked(useElementVisibility).mockReturnValueOnce(visible)
    vi.mocked(useDocumentVisibility).mockReturnValueOnce(documentVisibility)
    vi.mocked(usePreferredReducedMotion).mockReturnValueOnce(reducedMotion)
    const wrapper = render({ ...task, progress_details: { ...details, current_gene_symbol: 'MYH7', gene_step: 'evidence' } })
    expect(wrapper.find('.work-step-spinner').exists()).toBe(true)
    visible.value = false
    await nextTick()
    expect(wrapper.find('.work-step-spinner').exists()).toBe(false)
    visible.value = true
    documentVisibility.value = 'hidden'
    await nextTick()
    expect(wrapper.find('.work-step-spinner').exists()).toBe(false)
    documentVisibility.value = 'visible'
    reducedMotion.value = 'reduce'
    await nextTick()
    expect(wrapper.find('.work-step-spinner').exists()).toBe(false)
    reducedMotion.value = 'no-preference'
    await nextTick()
    expect(wrapper.find('.work-step-spinner').exists()).toBe(true)
    wrapper.unmount()
  })

  it('does not recreate gene or reference text for ordinary polling updates', async () => {
    const snapshot: DesignTaskSnapshot = { ...task, progress_details: {
      ...details, current_gene_symbol: 'MYH7', gene_step: 'candidates',
    } }
    const wrapper = render(snapshot)
    const gene = wrapper.get('h2 .work-value span').element
    await wrapper.setProps({ task: { ...snapshot, updated_at: '2026-09-14T00:01:10Z' } })
    expect(wrapper.get('h2 .work-value span').element).toBe(gene)
    await wrapper.setProps({ task: { ...snapshot, progress_details: { ...snapshot.progress_details!, current_gene_symbol: 'MYH6' } } })
    expect(wrapper.get('h2 .work-value span').element).not.toBe(gene)
    const searching: DesignTaskSnapshot = { ...snapshot, stage: 'off_target', progress_details: {
      ...details, phase: 'searching', round_number: 1, search_reference: 'chr1',
    } }
    await wrapper.setProps({ task: searching })
    const reference = wrapper.get('.search-detail .work-value span').element
    await wrapper.setProps({ task: { ...searching, updated_at: '2026-09-14T00:01:20Z' } })
    expect(wrapper.get('.search-detail .work-value span').element).toBe(reference)
    await wrapper.setProps({ task: { ...searching, progress_details: { ...searching.progress_details!, search_reference: 'chr2' } } })
    expect(wrapper.get('.search-detail .work-value span').element).not.toBe(reference)
    wrapper.unmount()
  })

  it('shows stage-specific counts for a large gene list in a bounded layout', () => {
    const wrapper = render({ ...task, progress_details: details })
    expect(wrapper.get('h2').text()).toBe('MYH7')
    expect(wrapper.text()).toContain('最近处理')
    expect(wrapper.findAll('.work-step--done')).toHaveLength(2)
    expect(wrapper.findAll('li')).toHaveLength(2)
    wrapper.unmount()
  })

  it('shows the current gene and its stage as text, without another progress bar', () => {
    const wrapper = render({ ...task, progress_details: { ...details,
      current_gene_id: 'ENSG00000092054', current_gene_symbol: 'MYH7',
      gene_step: 'evidence',
    } })
    expect(wrapper.text()).toContain('当前基因')
    expect(wrapper.get('h2').text()).toBe('MYH7')
    expect(wrapper.text()).toContain('第 2,401 / 10,000 个')
    expect(wrapper.get('[data-step="evidence"]').attributes('aria-current')).toBe('step')
    expect(wrapper.get('[data-step="candidates"]').classes()).toContain('work-step--pending')
    expect(wrapper.find('[role="progressbar"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it('updates real rounds at the same percentage without calling genes complete', async () => {
    const snapshot = { ...task, stage: 'off_target' as const, progress: .45,
      progress_details: { ...details, phase: 'searching' as const, round_number: 1, round_sequences: 20000 } }
    const wrapper = render(snapshot)
    expect(wrapper.text()).toContain('20,000 条序列')
    expect(wrapper.get('[data-step="searching"]').classes()).toContain('work-step--active')
    expect(wrapper.text()).not.toContain('MYH7')
    expect(wrapper.find('[data-metric="genesProcessed"]').exists()).toBe(false)
    await wrapper.setProps({ task: { ...snapshot,
      progress_details: { ...snapshot.progress_details, round_number: 2, round_sequences: 400, assessed_sequences: 20000 } } })
    expect(wrapper.get('h2').text()).toContain('第 2 轮评估')
    expect(wrapper.text()).toContain('400 条序列')
    expect(wrapper.text()).not.toContain('100%')
    wrapper.unmount()
  })

  it.each(['zh-CN', 'en-US'])('renders result preparation and export phases in %s', async (locale) => {
    const snapshot = { ...task, stage: 'final_selection' as const,
      progress_details: { ...details, phase: 'finalizing' as const, genes_processed: 5, selected_guides: 30,
        gene_step: 'finalizing' as const, current_gene_symbol: 'MYH7', current_gene_id: 'ENSG00000092054' } }
    const wrapper = render(snapshot, locale)
    expect(wrapper.get('[data-step="finalizing"]').classes()).toContain('work-step--active')
    await wrapper.setProps({ task: { ...snapshot, stage: 'artifacts', progress: .99,
      progress_details: { ...snapshot.progress_details, phase: 'publishing', genes_processed: 10000 } } })
    expect(wrapper.get('[data-step="publishing"]').classes()).toContain('work-step--active')
    expect(wrapper.get('[data-step="writing"]').classes()).toContain('work-step--done')
    expect(wrapper.text()).not.toContain('MYH7')
    expect(wrapper.text()).not.toContain('task.work.')
    wrapper.unmount()
  })

  it('does not show a placeholder or duplicate target count before counters arrive', () => {
    const wrapper = render(task)
    expect(wrapper.text()).toBe('')
    expect(wrapper.find('.work-progress').exists()).toBe(false)
    wrapper.unmount()
  })

  it('advances a gene step without changing overall progress and stops on failure', async () => {
    const snapshot = { ...task, progress_details: { ...details, current_gene_symbol: 'MYH7',
      current_gene_id: 'ENSG00000092054', gene_step: 'evidence' as const } }
    const wrapper = render(snapshot)
    await wrapper.setProps({ task: { ...snapshot, progress_details: { ...snapshot.progress_details, gene_step: 'candidates' } } })
    expect(wrapper.get('[data-step="evidence"]').classes()).toContain('work-step--done')
    expect(wrapper.get('[data-step="candidates"]').classes()).toContain('work-step--active')
    await wrapper.setProps({ task: { ...snapshot, status: 'failed' } })
    expect(wrapper.find('.work-step--active').exists()).toBe(false)
    expect(wrapper.get('[data-step="evidence"]').text()).toContain('已停止')
    wrapper.unmount()
  })

  it('clears counters after a task is requeued', async () => {
    const wrapper = render({ ...task, progress_details: details })
    await wrapper.setProps({ task: { ...task, status: 'queued', stage: null, progress: 0, progress_details: null } })
    expect(wrapper.find('[data-metric="candidates"]').exists()).toBe(false)
    expect(wrapper.text()).not.toContain('最近处理')
    expect(wrapper.text()).not.toContain('等待计算进度更新')
    wrapper.unmount()
  })

  it.each(['failed', 'interrupted', 'cancelled'] as const)('labels retained work as stopped when %s', async (status) => {
    const wrapper = render({ ...task, status, progress_details: {
      ...details, current_gene_symbol: 'MYH7', gene_step: 'candidates',
    } })
    expect(wrapper.get('.work-eyebrow').text()).toBe('停止时处理的基因')
    expect(wrapper.find('.work-step--active').exists()).toBe(false)
    await wrapper.setProps({ task: { ...task, status, progress_details: {
      ...details, phase: 'searching', round_number: 2,
    } } })
    expect(wrapper.get('.work-eyebrow').text()).toBe('停止时的评估轮次')
    expect(wrapper.text()).not.toContain('本轮返回评分后')
    await wrapper.setProps({ task: { ...task, status, progress_details: {
      ...details, phase: 'writing',
    } } })
    expect(wrapper.get('.work-eyebrow').text()).toBe('停止时的处理步骤')
    wrapper.unmount()
  })

  it('keeps the last processed gene distinct from a stopped in-flight gene', () => {
    const wrapper = render({ ...task, status: 'failed', progress_details: details })
    expect(wrapper.get('.work-eyebrow').text()).toContain('最近处理')
    wrapper.unmount()
  })

  it.each(['zh-CN', 'en-US'])('shows actual search context without an inferred percentage in %s', async (locale) => {
    const snapshot: DesignTaskSnapshot = { ...task, stage: 'off_target', progress_details: {
      ...details, phase: 'searching', round_number: 1, search_reference: 'chr1',
      search_started_at_ms: Date.parse('2026-09-14T00:00:00Z'),
    } }
    const wrapper = render(snapshot, locale)
    expect(wrapper.get('.search-detail').text()).toContain('chr1')
    expect(wrapper.get('.search-detail').text()).toContain(locale === 'zh-CN' ? '1 分 0 秒' : '1m 0s')
    expect(wrapper.text()).not.toContain('%')
    await wrapper.setProps({ task: { ...snapshot, updated_at: '2026-09-14T00:01:10Z' } })
    expect(wrapper.get('.search-detail').text()).toContain(locale === 'zh-CN' ? '1 分 10 秒' : '1m 10s')
    await wrapper.setProps({ task: { ...snapshot, status: 'failed' } })
    expect(wrapper.get('.search-detail').text()).toContain(locale === 'zh-CN' ? '停止时分析 chr1' : 'Reference at stop: chr1')
    await wrapper.setProps({ task: { ...snapshot, progress_details: { ...snapshot.progress_details!, phase: 'scoring' } } })
    expect(wrapper.find('.search-detail').exists()).toBe(false)
    await wrapper.setProps({ task: { ...snapshot, progress_details: {
      ...snapshot.progress_details!, search_reference: null, search_started_at_ms: null,
    } } })
    expect(wrapper.find('.search-detail').exists()).toBe(false)
    wrapper.unmount()
  })
})
