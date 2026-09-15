import { enableAutoUnmount, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import { createI18n } from 'vue-i18n'

import en from '@/i18n/locales/en-US'
import zh from '@/i18n/locales/zh-CN'
import type { GeneDesignResult } from '@/services/tasks'
import TaskOffTargetEvidence from './TaskOffTargetEvidence.vue'

enableAutoUnmount(afterEach)

type Guide = GeneDesignResult['guides'][number]
const specificity: NonNullable<Guide['specificity']> = {
  passed: true, site_count: 1, exact_site_count: 1, exact_additional_loci: 0,
  mismatch_site_counts: [1, 1, 0, 0], cfd_risk_sum: 0.000002,
  cfd_specificity_score: 99.99, maximum_off_target_cfd: 0.000002,
  top_off_targets: [{
    target_sequence: 'ACGTACGTACGTACGTTCGTAGG', contig: 'chr2',
    position_0based: 200, direction: '-', mismatches: 1, cfd_site_score: 0.000002,
  }],
}

describe.each(['zh-CN', 'en-US'] as const)('Off-target evidence in %s', locale => {
  function render(regulatoryContext?: Guide['regulatory_context'], result = specificity) {
    const i18n = createI18n({ legacy: false, locale, messages: { 'zh-CN': zh, 'en-US': en } })
    const wrapper = mount(TaskOffTargetEvidence, {
      props: { specificity: result, regulatoryContext }, global: { plugins: [i18n] },
    })
    return { wrapper, t: i18n.global.t }
  }

  it('shows all mismatch bins, including zero counts, and preserves small nonzero CFD scores', () => {
    const { wrapper, t } = render(null)
    expect(wrapper.findAll('.mismatch-bins dd').map(bin => bin.text())).toEqual(['1', '1', '0', '0'])
    expect(wrapper.findAll('.mismatch-bins dt').map(bin => bin.text()))
      .toEqual([0, 1, 2, 3].map(count => t('task.results.mismatchBin', { count })))
    expect(wrapper.get('.evidence-metrics').text()).toContain('2.00e-6')
    expect(wrapper.findAll('.evidence-metrics dd')[1]!.text()).toBe('0')
    expect(wrapper.get('tbody').text()).toContain('2.00e-6')
    expect(wrapper.get('tbody').text()).toContain('chr2:201 · -')
    expect(wrapper.get('.mismatch-distribution').text()).toContain(t('task.results.exactMatchNote'))
    expect(wrapper.find('.regulatory-context').exists()).toBe(false)
    expect(wrapper.get('.evidence-table-scroll').attributes('tabindex')).toBe('0')
  })

  it('keeps empty site evidence distinct from a safety conclusion', () => {
    const { wrapper, t } = render(undefined, {
      ...specificity, maximum_off_target_cfd: 0, cfd_risk_sum: 0, top_off_targets: [],
    })
    expect(wrapper.find('table').exists()).toBe(false)
    expect(wrapper.get('.off-target-sites').text()).toContain(t('task.results.noTopOffTargets'))
    expect(wrapper.get('.evidence-metrics').text()).toContain('0.0000')
  })

  it('distinguishes an unavailable annotation assessment from an assessed empty result', async () => {
    const context: NonNullable<Guide['regulatory_context']> = {
      status: 'unavailable', source: 'frozen_gencode_transcripts', standard_window_bp: [-50, 300], overlapping_tss: [],
    }
    const { wrapper, t } = render(context)
    expect(wrapper.get('.regulatory-context').text()).toContain(t('task.results.regulatoryContextUnavailable'))
    expect(wrapper.get('.regulatory-context').text()).not.toContain(t('task.results.recordedSites', { count: 0 }))
    await wrapper.setProps({ regulatoryContext: { ...context, status: 'assessed' } })
    expect(wrapper.get('.regulatory-context').text()).toContain(t('task.results.regulatoryContextClear'))
    expect(wrapper.get('.regulatory-context').text()).not.toContain(t('task.results.regulatoryContextUnavailable'))
  })

  it('labels neighboring TSS coordinates, signed offsets and full transcript provenance', () => {
    const { wrapper, t } = render({
      status: 'assessed', source: 'frozen_gencode_transcripts', standard_window_bp: [-50, 300],
      overlapping_tss: [{ gene_id: 'G_OTHER', gene_symbol: 'OTHER', transcript_ids: ['TX1', 'TX2'],
        contig: 'chr17', position_0based: 120, strand: '-', annotation_release: 'fixture-release', relative_to_tss_bp: 10 }],
    })
    const evidence = wrapper.get('.tss-overlaps').text()
    for (const value of ['G_OTHER', 'OTHER', 'TX1, TX2', 'fixture-release', 'chr17:121 · -', '+10 bp']) {
      expect(evidence).toContain(value)
    }
    expect(evidence).toContain(t('task.results.relativeToOtherTss'))
  })
})
