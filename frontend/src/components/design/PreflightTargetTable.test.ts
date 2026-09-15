import { enableAutoUnmount, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { NDataTable, NInput, NPagination, NRadioGroup, NTag, NTooltip } from 'naive-ui'
import { createI18n } from 'vue-i18n'
import zh from '@/i18n/locales/zh-CN'
import en from '@/i18n/locales/en-US'
import type { DesignPreflightResponse } from '@/types/design'
import PreflightTargetTable from './PreflightTargetTable.vue'
import EvidenceSourceTag from '@/components/common/EvidenceSourceTag.vue'

enableAutoUnmount(afterEach)
afterEach(() => vi.useRealTimers())
const targets = (count: number): DesignPreflightResponse['targets'] => Array.from({ length: count }, (_, i) => ({
  gene_id: `ENSG${i}`, gene_symbol: `GENE_${i}`, readiness: i % 3 === 0 ? 'blocked' : 'ready',
  evidence_kind: 'tss', evidence_count: 2, selected_count: i % 3 === 0 ? 0 : 1,
  source: i % 3 === 2 ? 'mane_select' : 'fantom5',
  fallback_reason: i % 3 === 2 ? 'FANTOM_ACTIVITY_INSUFFICIENT' : null,
  issue_code: i % 3 === 0 ? 'NO_ACTIVE_TSS' : null,
}))

describe.each(['zh-CN', 'en-US'])('Preflight gene table (%s)', locale => {
  function setup(count: number) {
    return mount(PreflightTargetTable, { props: { targets: targets(count) }, global: {
      plugins: [createI18n({ legacy: false, locale, messages: { 'zh-CN': zh, 'en-US': en } })],
    } })
  }
  it('renders a bounded table for 10000 genes and preserves pagination', async () => {
    const wrapper = setup(10_000)
    expect(wrapper.find('table').exists()).toBe(true)
    expect(wrapper.findAll('tbody tr')).toHaveLength(20)
    expect(wrapper.getComponent(NPagination).props('itemCount')).toBe(10_000)
    wrapper.getComponent(NPagination).vm.$emit('update:page', 2)
    await wrapper.vm.$nextTick()
    expect(wrapper.get('tbody').text()).toContain('GENE_20')
    expect(wrapper.get('tbody').text()).not.toContain('GENE_0')
    wrapper.getComponent(NPagination).vm.$emit('update:page-size', 50)
    await wrapper.vm.$nextTick()
    expect(wrapper.findAll('tbody tr')).toHaveLength(50)
    expect(wrapper.getComponent(NPagination).props('page')).toBe(1)
  })
  it('filters blocked and fallback genes, searches case-insensitively, and resets pages', async () => {
    vi.useFakeTimers()
    const wrapper = setup(120)
    wrapper.getComponent(NRadioGroup).vm.$emit('update:value', 'blocked')
    await wrapper.vm.$nextTick()
    expect(wrapper.getComponent(NPagination).props('itemCount')).toBe(40)
    expect(wrapper.getComponent(NDataTable).props('data').every(row => row.issue_code === 'NO_ACTIVE_TSS')).toBe(true)
    wrapper.getComponent(NPagination).vm.$emit('update:page', 2)
    wrapper.getComponent(NRadioGroup).vm.$emit('update:value', 'fallback')
    await wrapper.vm.$nextTick()
    expect(wrapper.getComponent(NPagination).props('page')).toBe(1)
    expect(wrapper.getComponent(NPagination).props('itemCount')).toBe(40)
    wrapper.getComponent(NInput).vm.$emit('update:value', 'ensg119')
    await wrapper.vm.$nextTick()
    await vi.advanceTimersByTimeAsync(250)
    expect(wrapper.findAll('tbody tr')).toHaveLength(1)
    expect(wrapper.get('tbody').text()).toContain('GENE_119')
    wrapper.getComponent(NInput).vm.$emit('update:value', 'missing')
    await wrapper.vm.$nextTick()
    await vi.advanceTimersByTimeAsync(250)
    expect(wrapper.getComponent(NDataTable).props('data')).toHaveLength(0)
  })

  it('shows the blocking reason beside status and exposes details on keyboard focus', async () => {
    const wrapper = setup(1)
    const messages = locale === 'zh-CN' ? zh : en
    const row = wrapper.get('tbody tr')
    expect(row.findAll('td')[2]!.text()).toContain(messages.design.strategy.findings.NO_ACTIVE_TSS.title)
    const trigger = wrapper.get('.evidence-status-help')
    expect(trigger.attributes('aria-label')).toContain(messages.design.strategy.findings.NO_ACTIVE_TSS.description)
    await trigger.trigger('focus')
    expect(wrapper.findAllComponents(NTooltip).some(tooltip => tooltip.props('show') === true)).toBe(true)
    await trigger.trigger('keydown', { key: 'Escape' })
    expect(wrapper.findAllComponents(NTooltip).some(tooltip => tooltip.props('show') === true)).toBe(false)
  })

  it('explicitly marks missing blocking reasons instead of showing a dash or guessing from fallback', async () => {
    const wrapper = setup(1)
    const messages = locale === 'zh-CN' ? zh : en
    for (const issue of [undefined, null, '']) {
      await wrapper.setProps({ targets: [{ ...targets(1)[0]!, source: null, issue_code: issue,
        fallback_reason: 'FANTOM_ANNOTATION_MISSING' }] })
      const cells = wrapper.get('tbody tr').findAll('td')
      expect(cells[2]!.text()).toBe(messages.design.strategy.blockedReasonMissing)
      expect(cells[3]!.text()).toBe(messages.design.strategy.evidenceNotSelected)
      expect(wrapper.get('.evidence-status-help').attributes('aria-label')).toContain(messages.design.strategy.blockedReasonMissingHelp)
    }
  })

  it('shows specific grouped conflicts with bounded evidence in a focusable reason tooltip', async () => {
    const wrapper = setup(1)
    const messages = locale === 'zh-CN' ? zh : en
    await wrapper.setProps({ targets: [{ ...targets(1)[0]!, issue_code: 'FANTOM_IDENTITY_AMBIGUOUS',
      identity_conflicts: [{ reason: 'strand_mismatch', peak_count: 5, examples: [{
        peak_id: 'chr2:100..110,+', assembly: 'hg38', chrom: 'chr2', position_0based: 99, strand: '+',
        genes: [{ gene_id: 'ENSG0', gene_symbol: 'GENE_0', chrom: 'chr2', strand: '-', matched_by: ['symbol', 'transcript'] }],
        total_genes: 2,
      }] }],
    }] })
    const reason = wrapper.get('.evidence-reason-help')
    expect(reason.text()).toBe(messages.design.strategy.identityConflict.reasons.strand_mismatch)
    const detail = reason.attributes('aria-label')
    expect(detail).toContain('hg38 chr2:100 (+)')
    expect(detail).toContain('chr2 (-)')
    expect(detail).toContain('GENE_0')
    expect(detail).toContain(messages.design.strategy.identityConflict.methods.transcript)
    expect(detail).toContain(messages.design.strategy.identityConflict.morePeaks.replace('{count}', '4'))
    expect(detail).toContain(messages.design.strategy.identityConflict.moreGenes.replace('{count}', '1'))
    await reason.trigger('focus')
    expect(wrapper.findAllComponents(NTooltip).filter(tooltip => tooltip.props('show') === true)).toHaveLength(1)
    await reason.trigger('click')
    expect(wrapper.findAllComponents(NTooltip).filter(tooltip => tooltip.props('show') === true)).toHaveLength(1)
    await reason.trigger('keydown', { key: 'Escape' })
    expect(wrapper.findAllComponents(NTooltip).some(tooltip => tooltip.props('show') === true)).toBe(false)
  })

  it('preserves original conflict details after fallback and distinguishes unsuccessful fallback', async () => {
    const wrapper = setup(1)
    const messages = locale === 'zh-CN' ? zh : en
    const target = { ...targets(1)[0]!, readiness: 'ready' as const, source: 'mane_select', issue_code: null,
      fallback_reason: 'FANTOM_IDENTITY_AMBIGUOUS',
      identity_conflicts: [{ reason: 'strand_mismatch' as const, peak_count: 2, examples: [] }],
    }
    await wrapper.setProps({ targets: [target] })
    const reason = messages.design.strategy.identityConflict.reasons.strand_mismatch
    expect(wrapper.get('.evidence-reason-help').text()).toBe(messages.tss.fallbackUsed.replace('{reason}', reason))
    expect(wrapper.get('.evidence-reason-help').attributes('aria-label')).toContain(messages.tss.genericWarning)
    expect(wrapper.get('.evidence-reason-help').attributes('aria-label')).not.toContain(messages.design.strategy.identityConflict.help)
    wrapper.getComponent(NRadioGroup).vm.$emit('update:value', 'fallback')
    await wrapper.vm.$nextTick()
    expect(wrapper.getComponent(NPagination).props('itemCount')).toBe(1)
    wrapper.getComponent(NRadioGroup).vm.$emit('update:value', 'all')
    await wrapper.setProps({ targets: [{ ...target, readiness: 'blocked', source: null, issue_code: 'NO_USABLE_TSS_ANNOTATION' }] })
    expect(wrapper.get('.evidence-reason-help').text()).toBe(messages.design.strategy.findings.NO_USABLE_TSS_ANNOTATION.title)
    expect(wrapper.get('.evidence-reason-help').attributes('aria-label')).toContain(messages.tss.fallbackFailed.replace('{reason}', reason))
    expect(wrapper.findComponent(EvidenceSourceTag).exists()).toBe(false)
  })

  it('uses distinct labeled source colors without tagging unavailable evidence', async () => {
    const wrapper = setup(1)
    const sources = ['fantom5', 'mane_select', 'refseq_select', 'gencode_canonical', 'ensembl_canonical', 'user_defined'] as const
    await wrapper.setProps({ targets: sources.map((source, i) => ({ ...targets(6)[i]!, source, readiness: 'ready', issue_code: null })) })
    const tags = wrapper.findAllComponents(EvidenceSourceTag)
    expect(tags).toHaveLength(6)
    expect(new Set(tags.map(tag => tag.getComponent(NTag).props('color')!.textColor)).size).toBe(6)
    const messages = locale === 'zh-CN' ? zh : en
    for (const source of sources) expect(wrapper.text()).toContain(messages.tss.sources[source])
  })

  it('marks excluded genes as skipped without hiding their original reason', async () => {
    const wrapper = setup(1)
    const messages = locale === 'zh-CN' ? zh : en
    await wrapper.setProps({ skippedGeneIds: ['ENSG0'] })
    const status = wrapper.get('.evidence-status-help')
    expect(status.text()).toBe(messages.design.strategy.readiness.skipped)
    expect(status.getComponent(NTag).props('type')).toBe('warning')
    expect(status.attributes('aria-label')).toContain(messages.design.strategy.readiness.skipped)
    expect(wrapper.get('.evidence-reason-help').text()).toContain(messages.design.strategy.findings.NO_ACTIVE_TSS.title)
  })

  it('lays out fallback details as compact paragraphs instead of blank text lines', () => {
    const messages = locale === 'zh-CN' ? zh : en
    const wrapper = mount(PreflightTargetTable, {
      props: { targets: [targets(3)[2]!] },
      global: {
        plugins: [createI18n({ legacy: false, locale, messages: { 'zh-CN': zh, 'en-US': en } })],
        stubs: { Tooltip: { template: '<div><slot name="trigger" /><slot /></div>' } },
      },
    })
    const content = wrapper.get('.evidence-tooltip-content')
    const paragraphs = content.findAll('p')
    expect(paragraphs).toHaveLength(2)
    expect(paragraphs[0]!.text()).toBe(wrapper.get('.evidence-reason-help').text())
    expect(paragraphs[1]!.text()).toBe(messages.tss.genericWarning)
    expect(content.attributes('style')).toContain('gap: 0.5rem')
    for (const paragraph of paragraphs) {
      expect(paragraph.attributes('style')).toContain('white-space: pre-line')
      expect(paragraph.attributes('style')).toContain('text-wrap: pretty')
      expect(paragraph.text()).not.toContain('\n\n')
    }
  })
})
