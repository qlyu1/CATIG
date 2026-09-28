/** Product labels only; preserve persisted identifiers and exported provenance. */
export function algorithmLabel(id: string | null | undefined): string {
  if (!id) return '—'
  return ['contexttss-crispr-v2', 'vivo-sgrna-v2', 'catig-v2'].includes(id) ? 'CATIG v2' : id
}

export function referenceLabel(id: string | null | undefined): string {
  if (!id) return '—'
  const match = /^(?:contexttss-crispr|vivo-sgrna|catig)-reference-(.+)$/.exec(id)
  return match ? `CATIG Reference · ${match[1]}` : id
}
