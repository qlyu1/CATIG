/** Deterministic UI test data, never loaded by application routes. */
import type { GeneDesignResult } from '@/services/tasks'

export function evidenceGene(count = 30): GeneDesignResult {
  return {
    gene_id: 'TEST_GENE', gene_symbol: 'TEST', status: 'designed', failure_code: null,
    candidate_count: count, eligible_candidate_count: count - 1, shortlist_count: count, selected_guide_count: 2,
    position_windows: { ideal: [50, 100], standard: [-50, 300], rescue: [-100, 350] },
    target_evidence: { kind: 'tss', context_id: 'test-context', context_name: 'UI test only', evaluated_peak_count: 1,
      identity_conflicts: [], selection_attempts: [],
      selected_peaks: [{ peak_id: 'p1', source: 'fantom5', annotation_release: 'test-release', context_specific: true,
        build: 'hg38', contig: 'chr1', position_0based: 1000, strand: '-', median_tpm: 10, detection_fraction: 1,
        promoter_usage_fraction: 1, selected: true }] },
    guides: Array.from({ length: count }, (_, index) => ({
      id: `guide-${index}`, sequence: `ACGTACGTACGT${index.toString(4).padStart(8, '0').replace(/[0-3]/g, n => 'ACGT'[Number(n)]!)}`,
      pam: 'AGG', strand: '+', contig: 'chr1', protospacer_start_0based: 1070 - index * 12,
      protospacer_end_0based: 1090 - index * 12, cut_position_0based: 1087 - index * 12,
      gc_fraction: 0.5, hard_filter_pass: true, sequence_activity_score: 0.8, local_rank_score: 0.8,
      local_rank: index + 1, shortlist_rank: index + 1, final_rank_score: 0.85,
      decision: index < 2 ? 'selected' : index === 2 ? 'rejected' : 'eligible',
      selection_rank: index < 2 ? index + 1 : null,
      qc_passed: index !== 2, final_selection_phase: index < 2 ? 'DIVERSE_BIN' : null,
      reason_codes: index === 2 ? ['ADDITIONAL_EXACT_LOCUS'] : index < 2 ? [] : ['QUOTA_FILLED'],
      targeting_context: { kind: 'tss', tss_peak_id: 'p1', tss_position_0based: 1000, tss_strand: '-',
        relative_to_tss_bp: -80 + index * 12, window_class: index < 3 ? 'rescue' : 'standard',
        position_score: 0.8, evidence_score: 0.9 },
      specificity: { site_count: index === 2 ? 1 : 0, exact_site_count: index === 2 ? 2 : 1,
        exact_additional_loci: index === 2 ? 1 : 0, mismatch_site_counts: [index === 2 ? 2 : 1, 0, 0, 0],
        cfd_risk_sum: index === 2 ? 1 : 0, cfd_specificity_score: index === 2 ? 50 : 100,
        mit_risk_sum: index === 2 ? 1 : 0, mit_specificity_score: index === 2 ? 50 : 100,
        maximum_off_target_cfd: 0, maximum_off_target_mit: 0, top_off_targets: [], passed: index !== 2 },
    })),
  }
}
