# Methods and design rationale

Understand the evidence, candidate generation and library selection behind a design.

## Supported scope

ContextTSS-CRISPR designs CRISPR libraries for **human hg38** and **mouse mm10**. The current nuclease is **SpCas9** with an **NGG** PAM.

- **CRISPRi/a**: design using active TSSs in a cell or tissue context.
- **CRISPR-KO**: design using coding sequences (CDS).

Only **nuclear genome targets** are supported. Mitochondrial genome genes are excluded by annotated contig in the selected species and assembly; nuclear-encoded genes with mitochondrial functions remain eligible. Excluded genes and reasons remain in task records and result summaries.

## Context-specific TSSs and annotation fallback

CRISPRi/a uses **FANTOM5 Phase 1/2 CAGE** data to select context-relevant TSSs.

- **Minimum CAGE activity (TPM)**: sets the signal threshold.
- **Minimum detection fraction**: requires that a specified fraction of matched samples reach that threshold.

Increasing either threshold makes selection more stringent.

### Fallback order for missing annotation

**When fallback is enabled and FANTOM annotation is missing**, sources are selected by species:

| Species | Preferred source | If the preferred source is unavailable |
| --- | --- | --- |
| Human | MANE Select | Canonical transcript from a fixed GENCODE release |
| Mouse | RefSeq Select | Canonical transcript from a fixed Ensembl release |

Fallback uses the selected transcript’s **5′ TSS**, with coordinates matching the task assembly.

> **Fallback boundary**: low activity, candidate shortfalls, ambiguous associations and unavailable coordinates do not trigger missing-annotation fallback.

Genes without a valid TSS are skipped with a recorded reason. Custom TSSs do not use fallback. CRISPR-KO uses CDS independently of FANTOM.

## Candidates, off-target assessment and selection

### 1. Candidate generation

Candidates are generated using sequence quality, target position and design windows. CRISPRi/a candidates are grouped into **20 bp bins** relative to the selected TSS, with at most two per bin. Distinct bins are prioritized; rescue windows are used only when candidates are insufficient. CRISPR-KO retains its separate CDS rules.

### 2. Off-target assessment and global selection

After **CRISPRitz** searches and **CFD / MIT specificity scoring**, global selection first covers distinct TSS-relative bins and then backfills covered bins if needed. Allocation of shared spacers considers the number of available alternatives for each gene.

### 3. Final selection requirements

- **Specificity**: both CFD and MIT scores of at least 50.
- **Exact matches**: no additional exact genomic match.
- **Cut-site spacing**: at least 20 bp between selected guides within a gene.
- **Library uniqueness**: unique spacers across the final library.

Candidate pools, selection phases and decision reasons are retained for review.

## Interpretation and limitations

FANTOM samples may not represent the experimental model. **Annotation fallback does not establish activity in the target cells**, and an active TSS does not directly imply lower off-target risk.

Scores and quality checks describe computational rules and evidence within the search scope, **not experimental success probabilities or safety guarantees**. Key targets require experimental validation. Missing or inapplicable scores must not be interpreted as zero.

## Versions and resource sources

See [Help](/help) for instructions, parameter adjustments and result interpretation.

Gene identification uses local species annotations and HGNC / MGI identifier mappings. Generic TSSs use MANE, RefSeq Select and fixed GENCODE / Ensembl releases. The off-target engine is CRISPRitz 2.6.6.

- [FANTOM5 · CAGE](https://fantom.gsc.riken.jp/5/)
- [GENCODE](https://www.gencodegenes.org/)
- [Ensembl](https://www.ensembl.org/)
- [MANE Select](https://www.ncbi.nlm.nih.gov/refseq/MANE/)
- [RefSeq Select](https://www.ncbi.nlm.nih.gov/refseq/refseq_select/)
- [HGNC](https://www.genenames.org/)
- [MGI](https://www.informatics.jax.org/)
- [CRISPRitz · code & license](https://github.com/pinellolab/CRISPRitz)
