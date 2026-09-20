import { describe, expect, it } from 'vitest'
import { evidenceGene } from '@/test/guideEvidence'
import { guideState, positionLayout } from './guideEvidence'

describe('Position evidence geometry', () => {
  it.each([320, 768, 1100])('preserves coordinates and separates hit targets at width %i', width => {
    const gene = evidenceGene(40)
    const layout = positionLayout(gene.guides, width, [-100, 500])
    for (const point of layout.points) {
      expect(point.x).toBeGreaterThanOrEqual(28)
      expect(point.x).toBeLessThanOrEqual(width - 28)
      const context = point.guide.targeting_context
      if (context.kind === 'tss') expect(point.x).toBe(layout.x(context.relative_to_tss_bp))
      for (const other of layout.points) {
        if (other !== point && other.y === point.y) expect(Math.abs(other.x - point.x)).toBeGreaterThanOrEqual(26)
      }
    }
  })
  it('does not misclassify unselected QC-passing candidates as failures', () => {
    const gene = evidenceGene(4)
    expect(gene.guides.map(guideState)).toEqual(['selected', 'selected', 'failed', 'passed'])
  })
})
