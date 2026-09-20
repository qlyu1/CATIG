import { enableAutoUnmount, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import { createI18n } from 'vue-i18n'
import { NPagination, NRadioGroup, NSelect } from 'naive-ui'
import zh from '@/i18n/locales/zh-CN'
import en from '@/i18n/locales/en-US'
import { evidenceGene } from '@/test/guideEvidence'
import TaskGeneDetail from './TaskGeneDetail.vue'
import TaskGuidePositionPlot from './TaskGuidePositionPlot.vue'
import TaskGuideResultsTable from './TaskGuideResultsTable.vue'

enableAutoUnmount(afterEach)
describe.each(['zh-CN', 'en-US'])('Candidate evidence (%s)', locale => {
  function setup(gene = evidenceGene()) {
    return mount(TaskGeneDetail, { props: { gene, quota: 2 }, global: { plugins: [createI18n({ legacy: false, locale, messages: { 'zh-CN': zh, 'en-US': en } })] } })
  }
  it('paginates the frozen pool and synchronizes chart selection through filters', async () => {
    const gene = evidenceGene()
    const wrapper = setup(gene)
    expect(wrapper.findAll('tr[data-guide-id]')).toHaveLength(20)
    expect(wrapper.findAll('.mark-hit')).toHaveLength(30)
    const failedPosition = wrapper.get('.guide-mark[data-guide-id="guide-2"]').attributes('transform')
    const viewBox = wrapper.get('.position-plot svg').attributes('viewBox')
    wrapper.getComponent(NRadioGroup).vm.$emit('update:value', 'failed')
    await wrapper.vm.$nextTick()
    expect(wrapper.findAll('tr[data-guide-id]')).toHaveLength(1)
    expect(wrapper.findAll('.mark-hit')).toHaveLength(1)
    expect(wrapper.get('.guide-mark').attributes('transform')).toBe(failedPosition)
    expect(wrapper.get('.position-plot svg').attributes('viewBox')).toBe(viewBox)
    expect(wrapper.text()).toContain(locale === 'zh-CN' ? '存在额外完全匹配位点' : 'Additional exact genomic match')
    wrapper.getComponent(TaskGuidePositionPlot).vm.$emit('select', gene.guides[25])
    await wrapper.vm.$nextTick()
    expect(wrapper.getComponent(NRadioGroup).props('value')).toBe('all')
    expect(wrapper.getComponent(NPagination).props('page')).toBe(2)
    expect(wrapper.get('tr.is-focused').attributes('data-guide-id')).toBe('guide-25')
    wrapper.getComponent(TaskGuideResultsTable).vm.$emit('focus', gene.guides[26])
    await wrapper.vm.$nextTick()
    expect(wrapper.getComponent(TaskGuidePositionPlot).props('focusedId')).toBe('guide-26')
    await wrapper.setProps({ gene: { ...evidenceGene(5), gene_id: 'ANOTHER' } })
    expect(wrapper.findAll('tr[data-guide-id]')).toHaveLength(5)
    expect(wrapper.find('.is-focused').exists()).toBe(false)
  })
  it('separates multiple TSS coordinate frames and resets selection when switching TSS', async () => {
    const gene = evidenceGene(5)
    if (gene.target_evidence.kind !== 'tss') throw new Error('fixture')
    gene.target_evidence.selected_peaks.push({ ...gene.target_evidence.selected_peaks[0]!, peak_id: 'p2', position_0based: 2000 })
    if (gene.guides[4]!.targeting_context.kind === 'tss') gene.guides[4]!.targeting_context.tss_peak_id = 'p2'
    const wrapper = setup(gene)
    expect(wrapper.findAll('.mark-hit')).toHaveLength(4)
    wrapper.getComponent(NSelect).vm.$emit('update:value', 'p2')
    await wrapper.vm.$nextTick()
    expect(wrapper.findAll('.mark-hit')).toHaveLength(1)
    expect(wrapper.findAll('tr[data-guide-id]')).toHaveLength(1)
  })
  it('keeps missing MIT scores empty and uses CDS columns and details for KO', async () => {
    const gene = evidenceGene(3)
    gene.target_evidence = { kind: 'cds', transcript_policy: 'all_coding_transcripts', selection_method: 'all_coding_transcripts', annotated_transcript_count: 1, coding_transcript_count: 1, selected_transcripts: [] }
    gene.guides.forEach(g => {
      g.targeting_context = { kind: 'cds', transcript_ids: ['TX'], transcript_coverage_fraction: 1, relative_cds_position: 0.3, cds_region: 'early', last_exon_fraction: 0, position_score: 0.8 }
      delete g.specificity!.mit_specificity_score
    })
    const wrapper = setup(gene)
    expect(wrapper.findComponent(TaskGuidePositionPlot).exists()).toBe(false)
    expect(wrapper.findAll('tr[data-guide-id]')).toHaveLength(3)
    expect(wrapper.findAll('.specificity-score')[1]!.text()).toBe('—')
    expect(wrapper.findAll('thead th')).toHaveLength(8)
    const headings = wrapper.get('thead').text()
    expect(headings).toContain(locale === 'zh-CN' ? 'CDS 位置' : 'CDS position')
    expect(headings).not.toContain(locale === 'zh-CN' ? '窗口' : 'Window')
    expect(wrapper.find('.bin-range').exists()).toBe(false)
    expect(wrapper.get('.position-value').text()).toContain('30%')
    await wrapper.findAll('.guide-expand')[0]!.trigger('click')
    expect(wrapper.get('.guide-detail-row > td').attributes('colspan')).toBe('8')
  })
  it('places one shared filter and legend before the coordinated plot and table', () => {
    const wrapper = setup(evidenceGene(3))
    const context = wrapper.get('.guide-table-context').element
    expect(Array.from(context.children).map(child => child.className)).toEqual([
      'guide-table-toolbar', 'position-plot',
    ])
    expect(wrapper.get('.plot-key > .plot-legend .window-legend').exists()).toBe(true)
    expect(wrapper.get('.plot-key > .axis-note').text()).toBe(locale === 'zh-CN' ? zh.guideEvidence.axisNote : en.guideEvidence.axisNote)
  })
  it('groups selection statistics and TSS evidence before the compact result notices', () => {
    const gene = evidenceGene(3)
    gene.failure_code = 'GUIDE_QUOTA_NOT_MET'
    const wrapper = setup(gene)
    const overview = wrapper.get('.gene-overview')
    expect(overview.get('.selection-summary').text()).toContain('2 / 2')
    expect(overview.get('.secondary-summary').text()).toContain('3')
    expect(overview.find('.tss-evidence').exists()).toBe(true)
    expect(overview.element.nextElementSibling?.classList.contains('gene-notices')).toBe(true)
    expect(wrapper.get('.gene-notices').element.nextElementSibling?.classList.contains('guide-table-context')).toBe(true)
    expect(wrapper.get('.gene-notices').find('.n-alert__title').exists()).toBe(false)
    expect(wrapper.get('.notice-code').text()).toBe('GUIDE_QUOTA_NOT_MET')
  })
  it('filters both views, preserves the chart frame for empty selections and restores all candidates', async () => {
    const gene = evidenceGene(3)
    const wrapper = setup(gene)
    const viewBox = wrapper.get('.position-plot svg').attributes('viewBox')
    wrapper.getComponent(NRadioGroup).vm.$emit('update:value', 'selected')
    await wrapper.vm.$nextTick()
    expect(wrapper.findAll('.mark-hit')).toHaveLength(2)
    expect(wrapper.findAll('tr[data-guide-id]')).toHaveLength(2)
    wrapper.getComponent(NRadioGroup).vm.$emit('update:value', 'passed')
    await wrapper.vm.$nextTick()
    expect(wrapper.findAll('.mark-hit')).toHaveLength(0)
    expect(wrapper.findAll('tr[data-guide-id]')).toHaveLength(0)
    expect(wrapper.find('.plot-empty').exists()).toBe(true)
    expect(wrapper.get('.position-plot svg').attributes('viewBox')).toBe(viewBox)
    wrapper.getComponent(NRadioGroup).vm.$emit('update:value', 'all')
    await wrapper.vm.$nextTick()
    expect(wrapper.findAll('.mark-hit')).toHaveLength(3)
    expect(wrapper.findAll('tr[data-guide-id]')).toHaveLength(3)
  })
  it('opens a TSS with admitted candidates when another selected TSS has none', () => {
    const gene = evidenceGene(3)
    if (gene.target_evidence.kind !== 'tss') throw new Error('fixture')
    gene.target_evidence.selected_peaks.unshift({ ...gene.target_evidence.selected_peaks[0]!, peak_id: 'empty-tss' })
    const wrapper = setup(gene)
    expect(wrapper.getComponent(NSelect).props('value')).toBe('p1')
    expect(wrapper.findAll('tr[data-guide-id]')).toHaveLength(3)
  })
})
