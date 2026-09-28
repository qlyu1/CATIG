import { describe, expect, it } from 'vitest'

import { algorithmLabel, referenceLabel } from './versionLabels'

describe('version display labels', () => {
  it.each(['contexttss-crispr', 'vivo-sgrna', 'catig'])('labels %s without changing version identity', prefix => {
    expect(algorithmLabel(`${prefix}-v2`)).toBe('CATIG v2')
    expect(referenceLabel(`${prefix}-reference-2026.09-tss4`)).toBe('CATIG Reference · 2026.09-tss4')
    expect(referenceLabel(`${prefix}-reference-local`)).toBe('CATIG Reference · local')
  })

  it('preserves unknown identifiers', () => {
    expect(algorithmLabel('other-profile-v2')).toBe('other-profile-v2')
    expect(referenceLabel('other-reference-2026.09')).toBe('other-reference-2026.09')
    expect(algorithmLabel('contexttss-crispr-v3')).toBe('contexttss-crispr-v3')
  })

  it('handles unavailable metadata', () => {
    expect(algorithmLabel(undefined)).toBe('—')
    expect(referenceLabel(null)).toBe('—')
  })
})
