# Using ContextTSS-CRISPR

Run three small gene lists to learn configuration checks, guide selection and result exports.

## Inputs and examples

Enter one **gene name, alias or ID** per line. Supported identifiers include Ensembl gene, UniProt, RefSeq, NCBI Gene, human HGNC / UCSC and mouse MGI IDs. Matches depend on the local mappings and annotation for the selected species. PubMed IDs are not gene identifiers.

**CSV, TSV and TXT** files are accepted, up to **2 MiB** per file. The **first column** is read; an initial cell named `gene`, `geneName` or `gene_name` is treated as a header. There is no fixed gene-count limit, but uploaded files remain subject to the size limit.

**Load example genes** in step two adds a species-specific list without changing experiment or strategy settings. Human and mouse examples on this page can be downloaded as single-column CSV files or copied without a header for pasting into the gene input.

## Worked examples

The lists at the top demonstrate identifier recognition without configuring an experiment. These three examples include complete settings. Upload a CSV or paste the genes from its code block.

> **Shared settings**: SpCas9 / NGG; a target of **6 guides per gene**; no notification email.

### Example 1: human CRISPRi, FANTOM evidence and annotation fallback

[Download human CRISPRi genes (CSV)](/help/examples/human-crispri.csv)

```text
MYH7
UPP2
ACTB
```

- **Organism and assembly**: Human / hg38; **mode**: CRISPRi.
- **Expression context**: `skeletal muscle - soleus muscle`, n=1. Search for `soleus` and choose that exact context.
- **TSS policy**: dominant active TSS; **minimum CAGE activity**: 1 TPM; **minimum detection fraction**: 0.5.
- **Annotation fallback**: enable generic TSS fallback when FANTOM annotation is missing. Keep advanced defaults: alternative TSSs off and all context samples included.

**Check results**: FANTOM5 for MYH7 and ACTB. UPP2 lacks FANTOM annotation and uses MANE Select. A generic TSS provides an annotated position, not evidence of activity in the selected tissue.

**Selected guides**: ACTB **6**, MYH7 **1**, UPP2 **0**. MYH7 did not meet its quota; UPP2 had no eligible guide after off-target evaluation.

> **Passing checks ≠ meeting the quota.** A gene with no selected guides does not mean task execution failed.

[![Human CRISPRi results: ACTB meets its quota, MYH7 is below quota and UPP2 has no eligible guide](/help/en-US/human-crispri-results.png)](/help/en-US/human-crispri-results.png)

*Figure 1 · Read Status, Selected / target and Evidence source together. Select an image to view it at full size.*

### Example 2: mouse CRISPRi, missing annotation versus low activity

[Download mouse CRISPRi genes (CSV)](/help/examples/mouse-crispri.csv)

```text
Fgf6
Actb
Myh7
```

- **Organism and assembly**: Mouse / mm10; **mode**: CRISPRi.
- **Expression context**: `Mouse Aortic Smooth Muscle cells`, n=1. Choose the entry without the `- differentiated` suffix.
- **TSS policy**: dominant active TSS; **minimum CAGE activity**: 1 TPM; **minimum detection fraction**: 0.5.
- **Annotation fallback**: enable generic TSS fallback when FANTOM annotation is missing; retain the other advanced defaults.

**Check results**: RefSeq Select for Fgf6 because FANTOM annotation is missing, and FANTOM5 for Actb. Myh7 has no TSS meeting the activity thresholds in this context and is skipped. After acknowledging the warnings, the other two genes proceed to computation.

**Selected guides**: Actb **6**, Fgf6 **5**. Myh7 remains in the results as skipped, with reason `NO_ACTIVE_TSS`.

> **Missing annotation triggers fallback; low activity does not.** These conditions require different interpretation.

[![Mouse CRISPRi results: Fgf6 uses RefSeq Select and Myh7 is skipped for low activity](/help/en-US/mouse-crispri-results.png)](/help/en-US/mouse-crispri-results.png)

*Figure 2 · Skipped genes count toward genes checked, but not toward coverage of executed genes.*

### Example 3: human CRISPR-KO, coding-sequence targets

[Download human CRISPR-KO genes (CSV)](/help/examples/human-knockout.csv)

```text
TP53
BRCA1
EGFR
```

- **Organism and assembly**: Human / hg38; **mode**: CRISPR-KO.
- **Transcript policy**: canonical preferred; **target region**: coding sequence (CDS).
- **Avoid the last exon**: enabled.
- This mode does not require an expression context, CAGE thresholds or TSS fallback settings.

**Check results**: all three genes pass CDS evidence checks. The check also reports `CANONICAL_TRANSCRIPT_FALLBACK`: canonical-preferred selection falls back to the longest protein-coding CDS. Read and acknowledge this warning.

**Selected guides**: TP53 **2**, BRCA1 **2**, EGFR **3**. None met the requested quota of 6. Review the candidate table and selection reasons; do not fill the library with unselected candidates without review.

[![Human CRISPR-KO results: all three genes have selected guides but remain below quota](/help/en-US/human-knockout-results.png)](/help/en-US/human-knockout-results.png)

*Figure 3 · Coverage of 100% means every executed gene has at least one selected guide, not that every gene meets its quota.*

All three examples completed on this site on 2026-09-20, using algorithm `contexttss-crispr-v2 · 0.9.0` and reference release `contexttss-crispr-reference-2026.09-tss4`. These demonstrate the computational workflow, not experimentally validated libraries. Interpret each result using that task's saved parameters and versions.

## Submit a task

1. **Choose experiment settings**: species, design mode and target guides per gene.

2. **Enter targets**: paste a list and select “Identify genes”, or upload a file. Review matches and species. Correct unresolved or ambiguous entries and retry, or skip them and continue with resolved genes.

3. **Configure strategy**: select expression context, TSS policy and thresholds for CRISPRi/a, or transcript and CDS options for CRISPR-KO. Run configuration checks and review per-gene evidence and reasons.

4. **Review and submit**: confirm settings, skipped genes and warnings. An optional email can receive task-completion notifications. At least one gene must be eligible; task-level errors must be resolved before submission.

5. **Review results**: follow overall progress and the current stage, then inspect gene results, candidate evidence and quality checks, and export the data.

[Start a design](/design)

## Key parameters

- **Minimum CAGE activity (TPM)**: the activity threshold in matched samples; default 1. A lower value may suit weakly expressed genes when supported by the experimental context.

- **Minimum detection fraction**: the fraction of matched samples reaching the activity threshold; default 0.5, meaning at least 50%. Adjust it with experimental justification. Both example contexts have one sample: a fraction of 0.5 still requires that sample to pass.

- **TSS policy**: dominant active TSS focuses on the main initiation site; all active TSSs includes sites meeting the thresholds; custom TSS uses the supplied BED coordinates.

- **Annotation fallback**: generic TSSs are used only when FANTOM annotation is missing. Lowering activity thresholds and enabling fallback address different issues; low activity does not trigger fallback.

- **Guides per gene**: a selection target, not a guaranteed yield. Off-target, spacing and library-uniqueness rules are not relaxed to fill a quota.

See [Methods](/methods) for the algorithm and its limitations.

## Results and downloads

The gene table shows selected counts, evidence sources and reasons. Open a gene with candidate data to inspect the position plot and candidate table. Filters apply to both; expand a candidate to inspect off-target evidence. Genes without candidates show their reason.

[![ACTB gene details: the Selected filter shows six candidate positions and six candidate rows](/help/en-US/gene-detail.png)](/help/en-US/gene-detail.png)

*Figure 4 · Open ACTB in example 1 and choose Selected: both the position plot and table show the six selected guides. Choose All to review other candidates and their selection reasons; expand a row using its leading arrow to inspect evidence.*

### Candidate fields

- **Selection / QC**: selected, passed but not selected, QC failed or not assessed. Backup candidates are replacements, not additions to the final library.
- **Spacer (20 nt)**: written 5′→3′ without PAM.
- **Relative TSS (bp)**: the spacer-center position relative to the TSS along transcription.
- **Window / Position bin / Decision / reason**: explain the candidate window, positional grouping and selection decision.
- **CFD / MIT**: higher specificity and lower per-site risk are preferable.
- **Extra exact loci**: perfect matches outside the expected target locus.

### Quality checks and configuration

**Quality checks** lists computational checks and limitations separately. In example 1, specificity, spacing and library uniqueness pass, but library quotas require review, so overall QC is “Review required”. Computational QC is not experimental validation.

**Configuration** preserves submitted parameters and versions for checking reproducibility conditions.

### Export files

- `gene_summary.csv`: **one row per gene**, for coverage and skipped reasons.
- `guide_details.csv`: **one row per selected guide**, for sequences and detailed metrics.
- **Complete archive**: results, audit data, QC, parameters and a README explaining its files.

Page filters and pagination **do not restrict exports**.

## Common questions

- **Delete a task**: choose “Delete task” in the task list and confirm. All access links stop working afterward. Cancel queued or running tasks first. For expired tasks or invalid credentials, you can choose to remove only the local record. See [Privacy](/privacy) for automatic retention rules.

- **Unrecognized gene**: check the species and identifier, or use its Ensembl gene ID. Local mappings may not cover the latest aliases; ambiguous matches are not automatically assigned.

- **No active TSS**: check the context and matched samples, and adjust TPM or detection fraction based on experimental evidence. Enabling fallback will not change a low-activity result with existing annotation.

- **Skipped genes or incomplete quotas**: review the reason and QC. Continue if eligible genes remain; revise the input or settings if none are eligible.

- **Long-running multi-gene task**: candidate generation and genome-wide off-target searches can take time, particularly for large candidate pools. You can leave the page and return through the task list in the same browser.

- **Using another browser**: local task history does not sync automatically. Copy and safeguard the task access link from the original browser; the task ID alone does not grant access.

- **Failed task**: retain the task ID, time and displayed error, and use [Contact](/contact) for support. Do not send links containing access tokens.
