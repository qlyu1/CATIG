import { ref } from 'vue'
import { describe, expect, it } from 'vitest'
import type { DesignTaskSnapshot } from '@/services/tasks'
import { useTaskProgress } from './useTaskProgress'

const details: NonNullable<DesignTaskSnapshot['progress_details']> = {
  phase: 'searching', genes_total: 32, genes_processed: 32, skipped_genes: 2,
  candidate_count: 1000, round_number: 1, round_sequences: 400, assessed_sequences: 0,
  selected_guides: 0, genes_candidates_done: 32, genes_for_assessment: 30, genes_with_scores: 0,
  genes_finalized: 0, round_genes: 30,
}
const task: DesignTaskSnapshot = {
  id: 'tsk_progress_test', status: 'running', stage: 'off_target', progress: .45,
  project_name: 'Library', species: 'human', assembly: 'GRCh38', mode: 'CRISPRi',
  target_count: 32, skipped_target_count: 2, algorithm_profile_id: 'contexttss-crispr-v2',
  algorithm_profile_version: '0.2.0', reference_release_id: 'test',
  created_at: '2026-09-14T00:00:00Z', updated_at: '2026-09-14T00:01:00Z', progress_details: details,
}

describe('stage-specific gene counters', () => {
  it.each([
    ['candidates', 'candidateGenes'],
    ['searching', 'scoredGenes'],
    ['scoring', 'scoredGenes'],
    ['selecting', 'scoredGenes'],
    ['finalizing', 'finalizedGenes'],
    ['writing', null],
    ['indexing', null],
    ['publishing', null],
    ['validating', null],
    ['resources', null],
  ] as const)('highlights the actual %s phase, independently of counts', (phase, key) => {
    const progress = useTaskProgress(() => ({ ...task, progress_details: {
      ...details, phase, genes_with_scores: 30,
    } }))
    expect(progress.activeMetricKey.value).toBe(key)
  })
  it.each(['queued', 'cancelling', 'cancelled', 'failed', 'interrupted', 'completed'] as const)(
    'does not mark retained counters as active when %s', (status) => {
      const progress = useTaskProgress(() => ({ ...task, status }))
      expect(progress.activeMetricKey.value).toBeNull()
    },
  )
  it('does not highlight unavailable work or missing details', () => {
    expect(useTaskProgress(() => ({ ...task, progress_details: {
      ...details, genes_for_assessment: 0,
    } })).activeMetricKey.value).toBeNull()
    expect(useTaskProgress(() => ({ ...task, progress_details: null })).activeMetricKey.value).toBeNull()
  })
  it('separates candidate processing, genes with scores and prepared results', () => {
    const progress = useTaskProgress(() => task)
    expect(progress.metrics.value.map(({ key, value, total }) => ({ key, value, total }))).toEqual([
      { key: 'candidateGenes', value: 32, total: 32 },
      { key: 'scoredGenes', value: 0, total: 30 },
      { key: 'finalizedGenes', value: null, total: 32 },
    ])
  })
  it('keeps earlier counts when the per-stage processing counter resets', () => {
    const current = ref(task)
    const progress = useTaskProgress(() => current.value)
    current.value = { ...task, stage: 'final_selection', progress_details: { ...details,
      phase: 'finalizing', genes_processed: 2, genes_finalized: 2, genes_with_scores: 30 } }
    expect(progress.metrics.value.map(row => row.value)).toEqual([32, 30, 2])
  })
  it('does not invent zero scored genes for a runner without gene-level counters', () => {
    const progress = useTaskProgress(() => ({ ...task, progress_details: { ...details,
      genes_for_assessment: null, genes_with_scores: null } }))
    expect(progress.metrics.value[1]?.value).toBeNull()
    expect(progress.metrics.value[1]?.pendingKey).toBe('assessmentRunning')
  })
  it('distinguishes no eligible candidates from waiting for scores', () => {
    const progress = useTaskProgress(() => ({ ...task, progress_details: { ...details,
      genes_for_assessment: 0, genes_with_scores: 0 } }))
    expect(progress.metrics.value[1]?.unavailable).toBe(true)
  })
})
