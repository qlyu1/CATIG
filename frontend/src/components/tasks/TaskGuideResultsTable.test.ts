import { enableAutoUnmount, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'

import type { GeneDesignResult } from '@/services/tasks'
import TaskGuideResultsTable from './TaskGuideResultsTable.vue'
import TaskOffTargetEvidence from './TaskOffTargetEvidence.vue'
import { evidenceGene } from '@/test/guideEvidence'

enableAutoUnmount(afterEach)

vi.mock('vue-i18n', () => ({
  useI18n: () => ({ t: (key: string, params?: Record<string, unknown>) => params ? `${key} ${JSON.stringify(params)}` : key, te: () => true, locale: { value: 'en-US' } }),
}))

const gene = {
  gene_id: 'ENSG000001',
  gene_symbol: 'TP53',
  status: 'designed',
  candidate_count: 20,
  eligible_candidate_count: 8,
  shortlist_count: 4,
  selected_guide_count: 1,
  failure_code: null,
  target_evidence: {
    kind: 'tss',
    context_id: 'ctx',
    context_name: 'Example',
    evaluated_peak_count: 1,
    selected_peaks: [],
  },
  guides: [
    {
      id: 'guide-1',
      sequence: 'ACGTACGTACGTACGTACGT',
      pam: 'AGG',
      contig: 'chr17',
      protospacer_start_0based: 100,
      protospacer_end_0based: 120,
      cut_position_0based: 117,
      strand: '+',
      gc_fraction: 0.5,
      hard_filter_pass: true,
      local_rank: 1,
      local_rank_score: 0.8,
      sequence_activity_score: 0.75,
      shortlist_rank: 1,
      selection_rank: 1,
      final_rank_score: 0.91,
      decision: 'selected',
      reason_codes: [],
      targeting_context: {
        kind: 'tss',
        evidence_score: 0.8,
        position_score: 0.9,
        relative_to_tss_bp: -40,
        tss_peak_id: 'peak-1',
        tss_position_0based: 140,
        tss_strand: '+',
        window_class: 'standard',
      },
      specificity: {
        passed: true,
        site_count: 2,
        exact_site_count: 1,
        exact_additional_loci: 0,
        mismatch_site_counts: [1, 1, 0, 0],
        cfd_risk_sum: 0.12,
        cfd_specificity_score: 88.2,
        maximum_off_target_cfd: 0.12,
        top_off_targets: [
          {
            target_sequence: 'ACGTACGTACGTACGTTCGTAGG',
            contig: 'chr2',
            position_0based: 200,
            direction: '+',
            mismatches: 1,
            cfd_site_score: 0.12,
          },
        ],
      },
    },
  ],
} as GeneDesignResult

describe('TaskGuideResultsTable', () => {
  it('shows computed neighboring TSS evidence separately from sequence off-target scores', async () => {
    const withContext = structuredClone(gene)
    withContext.guides[0]!.regulatory_context = {
      status: 'assessed', source: 'frozen_gencode_transcripts', standard_window_bp: [-50, 300],
      overlapping_tss: [{ gene_id: 'G_OTHER', gene_symbol: 'OTHER', transcript_ids: ['TX1', 'TX2'],
        contig: 'chr17', position_0based: 120, strand: '-', annotation_release: 'fixture-release', relative_to_tss_bp: 10 }],
    }
    const wrapper = mount(TaskGuideResultsTable, { props: { gene: withContext } })
    expect(wrapper.find('.regulatory-context').exists()).toBe(false)
    expect(wrapper.get('.guide-reasons').text()).toContain('regulatoryContextReview')
    await wrapper.get('.guide-expand').trigger('click')
    expect(wrapper.get('.regulatory-context').text()).toContain('G_OTHER')
    expect(wrapper.get('.regulatory-context').text()).toContain('TX1, TX2')
    expect(wrapper.get('.regulatory-context').text()).toContain('chr17:121')
    withContext.guides[0]!.regulatory_context = {
      status: 'unavailable', source: 'frozen_gencode_transcripts', standard_window_bp: [-50, 300], overlapping_tss: [],
    }
    await wrapper.setProps({ gene: structuredClone(withContext) })
    expect(wrapper.get('.regulatory-context').text()).toContain('regulatoryContextUnavailable')
    expect(wrapper.get('.regulatory-context').text()).not.toContain('regulatoryContextClear')
    wrapper.unmount()
  })
  it.each(['FANTOM_ANNOTATION_MISSING', 'FANTOM_ACTIVITY_INSUFFICIENT', 'FANTOM_IDENTITY_AMBIGUOUS', 'FANTOM_TSS_MAPPING_INVALID'])(
    'shows generic provenance and original reason without inventing activity: %s', reason => {
    const generic: GeneDesignResult = {
      ...gene,
      target_evidence: {
        kind: 'tss', context_id: 'ctx', context_name: 'Example', evaluated_peak_count: 1,
        fallback_reason: reason,
        selected_peaks: [{
          peak_id: 'mane_select:TX1.2', source: 'mane_select', annotation_release: '1.5',
          context_specific: false, transcript_id: 'TX1.2', refseq_transcript_id: 'NM1.3',
          build: 'hg38', contig: 'chr17', position_0based: 140, strand: '+',
          median_tpm: null, detection_fraction: null, promoter_usage_fraction: null, selected: true,
        }],
      },
    }
    const wrapper = mount(TaskGuideResultsTable, { props: { gene: generic }, slots: { toolbar: '<button>Selected / backup</button>' } })
    expect(wrapper.get('.gene-overview .tss-evidence').exists()).toBe(true)
    expect(wrapper.get('.guide-table-context .guide-table-toolbar').text()).toBe('Selected / backup')
    const evidence = wrapper.get('.tss-evidence').text()
    const notices = wrapper.get('.gene-notices').text()
    expect(notices).toContain('tss.genericWarning')
    expect(notices).toContain('tss.fallbackUsed')
    expect(notices).toContain(reason)
    expect(evidence).toContain('tss.sources.mane_select')
    expect(evidence).toContain('TX1.2')
    expect(evidence).toContain('NM1.3')
    expect(evidence).toContain('chr17:141')
    expect(evidence).not.toContain('TPM')
    wrapper.unmount()
  })

  it.each([[44.460033, '44.46'], [0, '0'], [0.00001234, '0.000012']])('formats CAGE activity %s for display while retaining the original value', (value, displayed) => {
    const detail = evidenceGene(3)
    if (detail.target_evidence.kind !== 'tss') throw new Error('fixture')
    detail.target_evidence.selected_peaks[0]!.median_tpm = value as number
    const wrapper = mount(TaskGuideResultsTable, { props: { gene: detail } })
    const cell = wrapper.get('.tss-evidence dd[title]')
    expect(cell.text()).toBe(`${displayed} TPM`)
    expect(cell.attributes('title')).toBe(`${value} TPM`)
    expect(wrapper.get('.annotation-release').text()).toBe('test-release')
  })

  it('mounts off-target evidence only when expanded and removes it when collapsed', async () => {
    const wrapper = mount(TaskGuideResultsTable, { props: { gene } })

    expect(wrapper.text()).toContain('ACGTACGTACGTACGTACGT')
    expect(wrapper.findComponent(TaskOffTargetEvidence).exists()).toBe(false)
    expect(wrapper.findAll('tbody tr')).toHaveLength(1)
    expect(wrapper.get('.guide-expand').attributes('aria-expanded')).toBe('false')
    await wrapper.get('.guide-expand').trigger('click')
    expect(wrapper.get('.guide-expand').attributes('aria-expanded')).toBe('true')
    expect(wrapper.get('.guide-expand').attributes('aria-controls')).toBe(wrapper.get('.guide-detail-row').attributes('id'))
    expect(wrapper.get('.guide-detail-row > td').attributes('colspan')).toBe('10')
    expect(wrapper.text()).toContain('task.results.offTargetDetails')
    expect(wrapper.text()).toContain('ACGTACGTACGTACGTTCGTAGG')
    expect(wrapper.text()).toContain('chr2:201')
    expect(wrapper.get('.candidate-detail').text()).toContain('chr17:101–120')
    expect(wrapper.get('.candidate-detail').text()).toContain('chr17:118')
    expect(wrapper.get('.candidate-detail').text()).toContain('0.910')
    expect(wrapper.emitted('focus')).toBeUndefined()
    await wrapper.get('.guide-expand').trigger('click')
    expect(wrapper.findComponent(TaskOffTargetEvidence).exists()).toBe(false)
    expect(wrapper.findAll('tbody tr')).toHaveLength(1)
  })

  it('shows the reference audit columns and preserves backend bin and decision values', async () => {
    const detail = structuredClone(gene)
    const guide = detail.guides[0]!
    Object.assign(guide, { position_bin_start_bp: -50, position_bin_end_bp: -31,
      position_bin_id: 'peak-1:-50:-31', stage_b_bin_id: 'peak-1:-50:-31',
      final_selection_phase: 'DIVERSE_BIN', reason_codes: ['RESCUE_WINDOW'] })
    const wrapper = mount(TaskGuideResultsTable, { props: { gene: detail, audit: true } })
    expect(wrapper.findAll('thead th').map(cell => cell.text())).toEqual([
      'guideEvidence.details', 'guideEvidence.selectionQc', 'guideEvidence.spacer',
      'guideEvidence.relativeTss', 'guideEvidence.window', 'CFD', 'MIT',
      'guideEvidence.extraExactLoci', 'guideEvidence.positionBin', 'guideEvidence.decisionReason',
    ])
    expect(wrapper.get('.position-value').text()).toBe('-40')
    expect(wrapper.get('.bin-range').text()).toBe('-50 … -31')
    expect(wrapper.get('.exact-loci').text()).toBe('0')
    expect(wrapper.get('.exact-loci').classes()).not.toContain('is-risk')
    expect(wrapper.get('.guide-status').text()).toBe('guideEvidence.states.selected')
    expect(wrapper.get('.guide-reasons').text()).toBe('guideEvidence.phases.DIVERSE_BIN')
    expect(wrapper.find('.candidate-detail').exists()).toBe(false)
    await wrapper.get('.guide-expand').trigger('click')
    expect(wrapper.get('.candidate-detail').text()).toContain('peak-1:-50:-31')
    expect(wrapper.get('.candidate-detail').text()).toContain('RESCUE_WINDOW')
  })

  it('distinguishes extra exact matches, failed QC and unassessed values without inventing zeros', async () => {
    const detail = structuredClone(gene)
    const guide = detail.guides[0]!
    guide.decision = 'rejected'
    guide.qc_passed = false
    guide.specificity!.exact_additional_loci = 2
    guide.specificity!.cfd_specificity_score = 49
    guide.specificity!.mit_specificity_score = 50
    guide.reason_codes = ['ADDITIONAL_EXACT_LOCUS', 'CFD_BELOW_THRESHOLD']
    const wrapper = mount(TaskGuideResultsTable, { props: { gene: detail, visibleGuides: detail.guides, audit: true } })
    expect(wrapper.get('.guide-status').text()).toBe('guideEvidence.states.failed')
    expect(wrapper.get('.exact-loci').text()).toBe('2')
    expect(wrapper.get('.exact-loci').classes()).toContain('is-risk')
    expect(wrapper.findAll('.specificity-score')[0]!.classes()).toContain('is-risk')
    expect(wrapper.findAll('.specificity-score')[1]!.classes()).not.toContain('is-risk')
    expect(wrapper.get('.guide-reasons').text()).toContain('CFD_BELOW_THRESHOLD')
    const unassessed = { ...guide, id: 'unassessed', decision: 'not_assessed' as const, qc_passed: null, specificity: null, reason_codes: [] }
    await wrapper.setProps({ visibleGuides: [unassessed] })
    expect(wrapper.get('.guide-status').text()).toBe('guideEvidence.states.unassessed')
    expect(wrapper.get('.exact-loci').text()).toBe('—')
    expect(wrapper.findAll('.specificity-score').map(cell => cell.text())).toEqual(['—', '—'])
    await wrapper.get('.guide-expand').trigger('click')
    expect(wrapper.find('.candidate-detail').exists()).toBe(true)
    expect(wrapper.findComponent(TaskOffTargetEvidence).exists()).toBe(false)
  })

  it('keeps only one detail open and resets it when switching genes or visible candidates', async () => {
    const guides = [gene.guides[0]!, { ...gene.guides[0]!, id: 'guide-2' }]
    const wrapper = mount(TaskGuideResultsTable, { props: { gene, visibleGuides: guides } })
    await wrapper.findAll('.guide-expand')[0]!.trigger('click')
    await wrapper.findAll('.guide-expand')[1]!.trigger('click')
    expect(wrapper.findAll('.guide-detail-row')).toHaveLength(1)
    expect(wrapper.findAll('.guide-expand').map(button => button.attributes('aria-expanded'))).toEqual(['false', 'true'])
    await wrapper.setProps({ visibleGuides: [guides[0]!] })
    expect(wrapper.find('.guide-detail-row').exists()).toBe(false)
    await wrapper.get('.guide-expand').trigger('click')
    await wrapper.setProps({ gene: { ...gene, gene_id: 'OTHER_GENE' } })
    expect(wrapper.find('.guide-detail-row').exists()).toBe(false)
  })
})
