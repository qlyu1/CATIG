import type { DeepReadonly } from 'vue'
import type { GeneResolveResponse } from '@/types/design'

type Row = DeepReadonly<GeneResolveResponse['results'][number]>

export const isIdentifiedGene = (row: Row) => row.status === 'resolved' && row.candidates.length === 1
export const isProteinQueryFailure = (row: Row) => row.status === 'error'
  && (row.protein_lookup_issue === 'unavailable' || row.lookup_error_code === 'UNIPROT_UNAVAILABLE')
export const isUnfinishedGene = (row: Row) => ['pending', 'protein'].includes(row.status)
  || ['IDENTIFICATION_CANCELLED', 'IDENTIFICATION_INCOMPLETE', 'ORGANISM_CHANGED'].includes(row.lookup_error_code ?? '')

export function geneSelectionSummary(rows: readonly Row[]) {
  const usable = rows.filter(isIdentifiedGene)
  return {
    genes: new Set(usable.flatMap(row => row.candidates.map(target => target.gene_id))).size,
    excluded: rows.length - usable.length,
    unfinished: rows.filter(isUnfinishedGene).length,
  }
}
