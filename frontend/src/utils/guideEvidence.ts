import type { GeneDesignResult } from '@/services/tasks'

export type EvidenceGuide = GeneDesignResult['guides'][number]
export type GuideState = 'selected' | 'passed' | 'failed' | 'unassessed'

export function guideState(guide: EvidenceGuide): GuideState {
  if (guide.decision === 'selected') return 'selected'
  if (guide.qc_passed === true || (guide.qc_passed == null && guide.specificity?.passed)) return 'passed'
  if (guide.qc_passed === false || guide.specificity?.passed === false) return 'failed'
  return 'unassessed'
}

export function poolGuides(gene: GeneDesignResult): EvidenceGuide[] {
  return gene.guides.filter(g => g.shortlist_rank != null || ['selected', 'backup'].includes(g.decision))
}

export function positionOrder(a: EvidenceGuide, b: EvidenceGuide): number {
  const left = a.targeting_context
  const right = b.targeting_context
  const position = left.kind === 'tss' && right.kind === 'tss'
    ? left.tss_peak_id.localeCompare(right.tss_peak_id) || left.relative_to_tss_bp - right.relative_to_tss_bp
    : a.contig.localeCompare(b.contig) || a.protospacer_start_0based - b.protospacer_start_0based
  return position || (a.shortlist_rank ?? 0) - (b.shortlist_rank ?? 0) || a.id.localeCompare(b.id)
}

/** Preserve the scientific x coordinate; lanes only prevent overlapping hit areas. */
export function positionLayout(guides: EvidenceGuide[], width: number, domain: [number, number]) {
  const x = (position: number) => 28 + (position - domain[0]) / (domain[1] - domain[0]) * (width - 56)
  const laneEnds: number[] = []
  const points = [...guides].sort(positionOrder).flatMap(guide => {
    if (guide.targeting_context.kind !== 'tss') return []
    const px = x(guide.targeting_context.relative_to_tss_bp)
    let lane = laneEnds.findIndex(end => px - end >= 26)
    if (lane < 0) lane = laneEnds.length
    laneEnds[lane] = px
    return [{ guide, x: px, y: 66 + lane * 28 }]
  })
  return { x, points, axisY: 88 + Math.max(0, laneEnds.length - 1) * 28 }
}
