import { computed } from 'vue'

import type { DesignTaskSnapshot } from '@/services/tasks'

type Metric = { key: string; value: number | null; total: number; hint: string; unavailable?: boolean; pendingKey?: string }

export function useTaskProgress(task: () => DesignTaskSnapshot) {
  const details = computed(() => task().progress_details)
  const searchElapsedSeconds = computed(() => {
    const started = details.value?.search_started_at_ms
    if (details.value?.phase !== 'searching' || started == null) return null
    const updated = Date.parse(task().updated_at)
    return Number.isFinite(updated) ? Math.max(0, Math.floor((updated - started) / 1000)) : null
  })
  const activeMetricKey = computed(() => {
    if (task().status !== 'running') return null
    const current = details.value
    if (!current) return null
    if (current.phase === 'candidates') return 'candidateGenes'
    if (['searching', 'scoring', 'selecting'].includes(current.phase)
      && (current.genes_for_assessment ?? current.genes_total) > 0) return 'scoredGenes'
    if (current.phase === 'finalizing') return 'finalizedGenes'
    return null
  })
  const metrics = computed<Metric[]>(() => {
    const current = details.value
    if (!current || ['validating', 'resources'].includes(current.phase)) return []
    const preparing = current.phase === 'candidates'
    const finalizing = ['finalizing', 'writing', 'indexing', 'publishing'].includes(current.phase)
    const assessedTotal = current.genes_for_assessment ?? current.genes_total
    return [
      {
        key: 'candidateGenes', value: current.genes_candidates_done ?? (preparing ? current.genes_processed : current.genes_total),
        total: current.genes_total, hint: 'candidateGenesHint',
      },
      {
        key: 'scoredGenes', value: current.genes_with_scores ?? null,
        total: assessedTotal, hint: 'scoredGenesHint', unavailable: assessedTotal === 0,
        pendingKey: preparing ? 'awaitingAssessment' : finalizing ? 'assessmentEnded' : task().status === 'running' ? 'assessmentRunning' : 'assessmentStopped',
      },
      {
        key: 'finalizedGenes', value: finalizing ? current.genes_finalized ?? current.genes_processed : null,
        total: current.genes_total, hint: 'finalizedGenesHint', pendingKey: 'awaitingFinalization',
      },
    ]
  })
  const lastGene = computed(() => {
    const current = details.value
    if (!current || !['candidates', 'finalizing'].includes(current.phase)) return null
    return current.last_gene_symbol || current.last_gene_id || null
  })
  const currentGene = computed(() => {
    const current = details.value
    if (!current || !['candidates', 'finalizing'].includes(current.phase)) return null
    return current.current_gene_symbol || current.current_gene_id || null
  })
  const skippedGenes = computed(() => task().skipped_target_count ?? details.value?.skipped_genes ?? 0)
  const scope = computed(() => {
    if (currentGene.value || lastGene.value) return 'gene'
    if (details.value?.phase === 'selecting' && details.value.total_rounds != null) return 'work'
    if (details.value && ['searching', 'scoring', 'selecting'].includes(details.value.phase)) return 'batch'
    return 'work'
  })
  const scopeTitleKey = computed(() => {
    if (scope.value === 'gene' && !currentGene.value) return 'task.work.lastGene'
    const stopped = ['failed', 'interrupted', 'cancelled'].includes(task().status)
    return `task.work.${stopped ? 'stoppedScopeTitle' : 'scopeTitle'}.${scope.value}`
  })
  const steps = computed(() => {
    const current = details.value
    if (!current) return []
    let keys: string[] = []
    let active = -1
    if (scope.value === 'gene' && current.gene_step) {
      keys = current.phase === 'candidates' ? ['evidence', 'candidates'] : ['finalizing']
      active = current.gene_step === 'complete' ? keys.length : keys.indexOf(current.gene_step)
    } else if (scope.value === 'batch' && current.round_number > 0) {
      keys = current.total_rounds == null ? ['searching', 'scoring', 'selecting'] : ['searching', 'scoring']
      active = keys.indexOf(current.phase)
    } else if (['writing', 'indexing', 'publishing'].includes(current.phase)) {
      keys = ['writing', 'indexing', 'publishing']
      active = keys.indexOf(current.phase)
    }
    return keys.map((key, index) => ({
      key,
      state: index < active ? 'done' : index > active ? 'pending'
        : task().status === 'running' ? 'active'
          : task().status === 'cancelling' ? 'stopping' : 'stopped',
    }))
  })
  return { details, metrics, activeMetricKey, lastGene, currentGene, skippedGenes, scope, scopeTitleKey, steps, searchElapsedSeconds }
}
