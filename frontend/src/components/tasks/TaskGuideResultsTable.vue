<script setup lang="ts">
import { ChevronRight } from '@vicons/tabler'
import { NIcon, NTag } from 'naive-ui'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

import type { GeneDesignResult } from '@/services/tasks'
import TaskOffTargetEvidence from './TaskOffTargetEvidence.vue'
import EvidenceSourceTag from '@/components/common/EvidenceSourceTag.vue'
import TaskGeneNotices from './TaskGeneNotices.vue'

const props = defineProps<{
  gene: GeneDesignResult
  decision?: 'selected' | 'backup'
}>()

const { t } = useI18n()
const selectedGuides = computed(() =>
  props.gene.guides
    .filter((guide) => guide.decision === (props.decision ?? 'selected'))
    .sort((left, right) => (left.selection_rank ?? left.backup_rank ?? 0) - (right.selection_rank ?? right.backup_rank ?? 0)),
)

function percent(value: number): string {
  return `${Math.round(value * 100)}%`
}

function targetPosition(guide: GeneDesignResult['guides'][number]): string {
  const context = guide.targeting_context
  if (context.kind === 'tss') {
    const sign = context.relative_to_tss_bp > 0 ? '+' : ''
    return `${sign}${context.relative_to_tss_bp} bp`
  }
  return `${t(`task.results.cdsRegion.${context.cds_region}`)} · ${percent(context.relative_cds_position)}`
}

</script>

<template>
  <TaskGeneNotices :gene="gene" />

  <div
    v-if="$slots.toolbar || (gene.target_evidence.kind === 'tss' && gene.target_evidence.selected_peaks.length)"
    class="guide-table-context"
  >
    <section
      v-if="gene.target_evidence.kind === 'tss' && gene.target_evidence.selected_peaks.length"
      class="tss-evidence"
      :aria-label="t('tss.evidence')"
    >
      <dl
        v-for="site in gene.target_evidence.selected_peaks"
        :key="site.peak_id"
      >
        <div><dt>{{ t('tss.source') }}</dt><dd><EvidenceSourceTag :source="site.source" /> · {{ site.annotation_release }}</dd></div>
        <div><dt>{{ t('tss.position') }}</dt><dd><code>{{ site.contig }}:{{ site.position_0based + 1 }} · {{ site.strand }}</code></dd></div>
        <div v-if="site.transcript_id">
          <dt>{{ t('tss.transcript') }}</dt><dd><code>{{ site.transcript_id }}<template v-if="site.refseq_transcript_id && site.refseq_transcript_id !== site.transcript_id"> · {{ site.refseq_transcript_id }}</template></code></dd>
        </div>
        <div v-if="site.median_tpm !== null">
          <dt>{{ t('tss.activity') }}</dt><dd>{{ site.median_tpm }} TPM</dd>
        </div>
      </dl>
    </section>

    <div
      v-if="$slots.toolbar"
      class="guide-table-toolbar"
    >
      <slot name="toolbar" />
    </div>
  </div>

  <div
    v-if="selectedGuides.length > 0"
    class="guide-table-wrap"
  >
    <table>
      <thead>
        <tr>
          <th>{{ t('task.results.rank') }}</th>
          <th>{{ t('task.results.guideSequence') }}</th>
          <th>{{ t('task.results.locus') }}</th>
          <th>{{ t('task.results.targetPosition') }}</th>
          <th>{{ t('task.results.gc') }}</th>
          <th>{{ t('task.results.finalScore') }}</th>
          <th>{{ t('task.results.cfdSpecificity') }}</th>
        </tr>
      </thead>
      <tbody>
        <template
          v-for="guide in selectedGuides"
          :key="guide.id"
        >
          <tr>
            <td><b>{{ guide.selection_rank ?? guide.backup_rank }}</b></td>
            <td>
              <code>{{ guide.sequence }}</code>
              <small>PAM {{ guide.pam }}</small>
            </td>
            <td><code>{{ guide.contig }}:{{ guide.protospacer_start_0based + 1 }} · {{ guide.strand }}</code></td>
            <td>{{ targetPosition(guide) }}</td>
            <td>{{ percent(guide.gc_fraction) }}</td>
            <td>{{ guide.final_rank_score?.toFixed(3) ?? '—' }}</td>
            <td>
              <strong class="specificity-score">{{ guide.specificity?.cfd_specificity_score ?? '—' }}</strong>
            </td>
          </tr>
          <tr
            v-if="guide.specificity"
            class="off-target-row"
          >
            <td colspan="7">
              <details>
                <summary>
                  <NIcon
                    class="evidence-chevron"
                    aria-hidden="true"
                    :size="16"
                  >
                    <ChevronRight />
                  </NIcon>
                  <span class="evidence-label">{{ t('task.results.offTargetDetails') }}</span>
                  <span class="evidence-count">{{ t('task.results.hitSiteCount', { count: guide.specificity.site_count }) }}</span>
                  <NTag
                    v-if="guide.regulatory_context?.overlapping_tss.length || guide.regulatory_context?.status === 'unavailable'"
                    type="warning"
                    :bordered="false"
                    size="small"
                  >
                    {{ t('task.results.regulatoryContextReview') }}
                  </NTag>
                  <NTag
                    :type="guide.specificity.passed ? 'success' : 'warning'"
                    :bordered="false"
                    size="small"
                  >
                    {{ guide.specificity.passed ? t('task.results.specificityPassed') : t('task.results.specificityReview') }}
                  </NTag>
                </summary>
                <TaskOffTargetEvidence
                  :specificity="guide.specificity"
                  :regulatory-context="guide.regulatory_context"
                />
              </details>
            </td>
          </tr>
        </template>
      </tbody>
    </table>
  </div>
  <p
    v-else
    class="no-selected-guides"
  >
    {{ t(props.decision === 'backup' ? 'resultBrowser.noBackups' : 'task.results.noSelectedGuides') }}
  </p>
</template>

<style scoped>
.guide-table-context { display: flex; align-items: center; flex-wrap: wrap; gap: 0.85rem 1.5rem; min-width: 0; }
.tss-evidence { display: grid; gap: 0.6rem; flex: 1 1 32rem; min-width: 0; }
.guide-table-toolbar { display: flex; align-items: center; flex-shrink: 0; margin-inline-start: auto; max-width: 100%; }
@media (max-width: 760px) {
  .guide-table-context { flex-direction: column; align-items: stretch; }
  .tss-evidence { flex: auto; }
  .guide-table-toolbar { margin-inline-start: 0; align-self: flex-start; }
}
.tss-evidence dl { display: flex; flex-wrap: wrap; gap: 0.65rem 1.5rem; margin: 0; font-size: 0.72rem; }
.tss-evidence dt { color: var(--text-soft); }
.tss-evidence dd { margin: 0.2rem 0 0; color: var(--text-strong); overflow-wrap: anywhere; }
.guide-table-wrap { container-type: inline-size; max-width: 100%; overflow-x: auto; border-radius: var(--radius-card); background: var(--surface-canvas); }
table { width: 100%; min-width: 52rem; border-collapse: collapse; text-align: start; }
th, td { padding: 0.8rem 0.85rem; border-block-end: 1px solid var(--border-subtle); vertical-align: middle; }
th { color: var(--text-soft); font-size: 0.62rem; font-weight: 650; letter-spacing: 0.04em; text-align: start; text-transform: uppercase; }
td { color: var(--text-strong); font-size: 0.72rem; }
tbody tr:last-child td { border-block-end: 0; }
td:nth-child(2) { display: grid; gap: 0.2rem; }
td code { font-size: 0.68rem; white-space: nowrap; }
td small { color: var(--text-soft); font-size: 0.62rem; }
.specificity-score { color: var(--accent); font-family: var(--font-mono); font-size: 0.9rem; }
.off-target-row > td { padding: 0; background: color-mix(in srgb, var(--accent-soft) 18%, transparent); }
.off-target-row details { width: min(100%, 100cqi); }
.off-target-row details > summary { display: flex; flex-wrap: wrap; align-items: center; gap: 0.5rem; padding: 0.6rem 0.85rem; color: var(--text-muted); font-size: 0.72rem; cursor: pointer; list-style: none; }
.off-target-row summary::-webkit-details-marker { display: none; }
.off-target-row summary:hover { background: var(--accent-soft); }
.off-target-row summary:focus-visible { outline: 2px solid var(--accent); outline-offset: -2px; border-radius: 6px; }
.evidence-chevron { flex-shrink: 0; }
.off-target-row details[open] .evidence-chevron { transform: rotate(90deg); }
.evidence-label { font-weight: 600; color: var(--text-strong); }
.evidence-count { margin-inline-end: auto; color: var(--text-soft); font-variant-numeric: tabular-nums; }
.no-selected-guides { margin: 0; padding: 1rem; color: var(--text-muted); font-size: 0.72rem; border-radius: var(--radius-card); background: var(--surface-canvas); }
</style>
