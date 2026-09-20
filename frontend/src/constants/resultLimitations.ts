// Shared by result overview and QC so both surfaces explain the same scope.
export const resultLimitationKeys: Record<string, string> = {
  'CFD and MIT >=50 are operational QC gates, not validated experimental safety thresholds; unique exact matching is not a complete risk assessment.': 'task.results.limitations.dualSpecificity',
  'CFD scores describe sequence-based risk, not a validated safety threshold; unique exact matching is not a complete risk assessment.': 'task.results.limitations.riskAssessment',
  "Outputs contain candidate spacers; controls and vector-specific synthesis oligos are outside this task's scope.": 'task.results.limitations.libraryFinishing',
  'Activity ranking uses a transparent sequence and target-position evidence model and requires experimental validation.': 'task.results.limitations.activityModel',
  'Off-target analysis covers reference-genome mismatches through three bases; bulges and population variants are not included.': 'task.results.limitations.offTargetScope',
  'CRISPR-KO canonical-preferred selection uses the longest protein-coding CDS; regulatory TSS annotations are not used for CDS selection.': 'task.results.limitations.canonicalFallback',
  "Neighboring TSS overlap uses frozen GENCODE transcript annotations and the mode's standard window; it does not measure tissue activity or the extent of regulatory effects.": 'task.results.limitations.regulatoryContext',
}
