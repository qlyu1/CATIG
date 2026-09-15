import { mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'

import type { GeneDesignResult } from '@/services/tasks'
import TaskGuideResultsTable from './TaskGuideResultsTable.vue'

vi.mock('vue-i18n', () => ({
  useI18n: () => ({ t: (key: string, params?: Record<string, unknown>) => params ? `${key} ${JSON.stringify(params)}` : key, te: () => true }),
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
        window_class: 'core',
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
    expect(wrapper.get('.guide-table-context .tss-evidence').exists()).toBe(true)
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

  it('renders selected guides and their expandable off-target evidence', () => {
    const wrapper = mount(TaskGuideResultsTable, { props: { gene } })

    expect(wrapper.text()).toContain('ACGTACGTACGTACGTACGT')
    expect(wrapper.text()).toContain('task.results.offTargetDetails')
    expect(wrapper.text()).toContain('ACGTACGTACGTACGTTCGTAGG')
    expect(wrapper.text()).toContain('chr2:201')
  })
})
