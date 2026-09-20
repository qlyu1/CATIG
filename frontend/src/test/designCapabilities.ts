import type { Capabilities } from '@/services/capabilities'

export const designCapabilities: Capabilities = {
  api_version: '1', specification_schema_version: '1.0',
  reference_release_id: 'test-reference', design_modes: [],
  limits: { max_targets: null, max_guides_per_gene: 20 },
  algorithm_profiles: [{
    id: 'contexttss-crispr-v2', version: '0.6.1', is_default: true,
    modes: ['CRISPRi', 'CRISPRa', 'CRISPR-KO'],
  }],
  organisms: [
    { species: 'human', assemblies: ['hg38'], tax_id: 9606, nucleases: ['SpCas9'], modes: ['CRISPRi', 'CRISPRa', 'CRISPR-KO'] },
    { species: 'mouse', assemblies: ['mm10'], tax_id: 10090, nucleases: ['SpCas9'], modes: ['CRISPRi', 'CRISPRa', 'CRISPR-KO'] },
  ],
}
