import type { ExperimentDraft, Species, StrategyDraft } from '@/types/design'

// Gene-only examples: no experiment or strategy configuration is applied.
// Symbol, UniProt, Ensembl gene, HGNC/MGI, RefSeq; each maps to a distinct gene.
// Verified against the local identifiers-2026.09.18 index for both species.
export const EXAMPLE_GENES: Readonly<Record<Species, readonly string[]>> = {
  human: ['TP53', 'P12883', 'ENSG00000012048', 'HGNC:3236', 'NM_001101'],
  mouse: ['Trp53', 'Q91Z83', 'ENSMUSG00000017146', 'MGI:95294', 'NM_007393'],
}

export interface DesignExample {
  id: string
  group: 'workflow' | 'boundary'
  experiment: ExperimentDraft
  targetText: string
  strategy: Partial<StrategyDraft>
}

const humanContext = {
  contextId: 'human:skeletal-muscle-soleus-muscle-1abcfa40',
  contextLabel: 'skeletal muscle - soleus muscle',
}
const mouseContext = {
  contextId: 'mouse:mouse-aortic-smooth-muscle-cells-7000e479',
  contextLabel: 'Mouse Aortic Smooth Muscle cells',
}
const humanExperiment: ExperimentDraft = {
  projectName: 'MYH7 · FANTOM', species: 'human', assembly: 'hg38', mode: 'CRISPRi', guidesPerGene: 6,
}
const mouseExperiment: ExperimentDraft = {
  ...humanExperiment, species: 'mouse', assembly: 'mm10',
}

// Inputs checked against contexttss-crispr-reference-2026.09-tss3. These are parameter
// examples, not completed results; preflight is always run against live resources.
export const DESIGN_EXAMPLES: readonly DesignExample[] = [
  {
    id: 'renamedGene', group: 'workflow',
    experiment: { ...humanExperiment, projectName: 'FIRRM · Stable gene identity' },
    targetText: 'ENSG00000000460', strategy: humanContext,
  },
  {
    id: 'fantom', group: 'workflow', experiment: humanExperiment,
    targetText: 'ENSG00000092054', strategy: humanContext,
  },
  {
    id: 'activation', group: 'workflow',
    experiment: { ...humanExperiment, projectName: 'MYH7 · CRISPRa', mode: 'CRISPRa' },
    targetText: 'ENSG00000092054', strategy: { ...humanContext, tssPolicy: 'all_active_tss' },
  },
  {
    id: 'mane', group: 'workflow',
    experiment: { ...humanExperiment, projectName: 'UPP2 · MANE Select' },
    targetText: 'ENSG00000007001', strategy: humanContext,
  },
  {
    id: 'refseq', group: 'workflow',
    experiment: { ...mouseExperiment, projectName: 'Fgf6 · RefSeq Select' },
    targetText: 'ENSMUSG00000000183', strategy: mouseContext,
  },
  {
    id: 'humanCanonical', group: 'workflow',
    experiment: { ...humanExperiment, projectName: 'ZNF285CP · GENCODE canonical' },
    targetText: 'ENSG00000018607', strategy: humanContext,
  },
  {
    id: 'mouseCanonical', group: 'workflow',
    experiment: { ...mouseExperiment, projectName: 'Gm38393 · Ensembl canonical' },
    targetText: 'ENSMUSG00000000948', strategy: mouseContext,
  },
  {
    id: 'mixed', group: 'workflow',
    experiment: { ...humanExperiment, projectName: 'FANTOM + MANE + canonical' },
    targetText: 'ENSG00000092054\nENSG00000007001\nENSG00000018607', strategy: humanContext,
  },
  {
    id: 'custom', group: 'workflow',
    experiment: { ...humanExperiment, projectName: 'MYH7 · Custom TSS' },
    targetText: 'ENSG00000092054',
    strategy: {
      ...humanContext, tssPolicy: 'user_defined_tss', allowTssFallback: false,
      // Same hg38 site selected by the FANTOM example; BED6, 0-based half-open.
      customTssBed: 'chr14\t23435659\t23435660\tMYH7\t0\t-',
    },
  },
  {
    id: 'knockout', group: 'workflow',
    experiment: { ...humanExperiment, projectName: 'MYH7 · CRISPR-KO', mode: 'CRISPR-KO' },
    targetText: 'ENSG00000092054', strategy: {},
  },
  {
    id: 'lowActivity', group: 'boundary',
    experiment: { ...humanExperiment, projectName: 'MYH7 · Low activity' },
    targetText: 'ENSG00000092054',
    strategy: { contextId: 'human:liver-adult-70df6b5a', contextLabel: 'liver, adult', allowTssFallback: true },
  },
  {
    id: 'fallbackDisabled', group: 'boundary',
    experiment: { ...humanExperiment, projectName: 'UPP2 · Fallback disabled' },
    targetText: 'ENSG00000007001', strategy: { ...humanContext, allowTssFallback: false },
  },
]
