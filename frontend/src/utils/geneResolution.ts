import type { DeepReadonly } from 'vue'
import type { GeneResolveResponse } from '@/types/design'

type Row = DeepReadonly<GeneResolveResponse['results'][number]>

export const isIdentifiedGene = (row: Row) => row.status === 'resolved' && row.candidates.length === 1
export const isLookupFailure = (row: Row) => row.status === 'error' && !isUnfinishedGene(row)
export const isUnfinishedGene = (row: Row) => row.status === 'pending'
  || ['IDENTIFICATION_CANCELLED', 'IDENTIFICATION_INCOMPLETE', 'ORGANISM_CHANGED'].includes(row.lookup_error_code ?? '')

export function geneSelectionSummary(rows: readonly Row[]) {
  const usable = rows.filter(isIdentifiedGene)
  return {
    genes: new Set(usable.flatMap(row => row.candidates.map(target => target.gene_id))).size,
    excluded: rows.length - usable.length,
    unfinished: rows.filter(isUnfinishedGene).length,
  }
}
