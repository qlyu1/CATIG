<script setup lang="ts">
import { useI18n } from 'vue-i18n'

import type { GeneDesignResult } from '@/services/tasks'

type Guide = GeneDesignResult['guides'][number]

defineProps<{
  specificity: NonNullable<Guide['specificity']>
  regulatoryContext?: Guide['regulatory_context']
}>()

const { t } = useI18n()

function cfd(value: number): string {
  return value > 0 && value < 0.0001 ? value.toExponential(2) : value.toFixed(4)
}

function signedPosition(value: number): string {
  return `${value > 0 ? '+' : ''}${value} bp`
}
</script>

<template>
  <div class="off-target-detail">
    <dl class="evidence-metrics">
      <div><dt>{{ t('task.results.totalSites') }}</dt><dd>{{ specificity.site_count }}</dd></div>
      <div><dt>{{ t('task.results.additionalExact') }}</dt><dd>{{ specificity.exact_additional_loci }}</dd></div>
      <div><dt>{{ t('task.results.maximumCfd') }}</dt><dd>{{ cfd(specificity.maximum_off_target_cfd) }}</dd></div>
      <div><dt>{{ t('task.results.cfdRiskSum') }}</dt><dd>{{ cfd(specificity.cfd_risk_sum) }}</dd></div>
      <div v-if="specificity.maximum_off_target_mit != null">
        <dt>{{ t('guideEvidence.maximumMit') }}</dt><dd>{{ cfd(specificity.maximum_off_target_mit) }}</dd>
      </div>
      <div v-if="specificity.mit_risk_sum != null">
        <dt>{{ t('guideEvidence.mitRisk') }}</dt><dd>{{ cfd(specificity.mit_risk_sum) }}</dd>
      </div>
    </dl>

    <section class="mismatch-distribution">
      <h4>{{ t('task.results.mismatchDistribution') }}</h4>
      <dl class="mismatch-bins">
        <div
          v-for="(count, mismatches) in specificity.mismatch_site_counts"
          :key="mismatches"
          :class="{ 'has-sites': count > 0 }"
        >
          <dt>{{ t('task.results.mismatchBin', { count: mismatches }) }}</dt>
          <dd>{{ count }}</dd>
        </div>
      </dl>
      <p class="evidence-note">
        {{ t('task.results.exactMatchNote') }}
      </p>
    </section>

    <section class="off-target-sites">
      <header class="evidence-heading">
        <h4>{{ t('task.results.topOffTargets') }}</h4>
        <span>{{ t('task.results.recordedSites', { count: specificity.top_off_targets.length }) }}</span>
      </header>
      <div
        v-if="specificity.top_off_targets.length"
        class="evidence-table-scroll"
        tabindex="0"
        role="region"
        :aria-label="t('task.results.topOffTargets')"
      >
        <table>
          <thead>
            <tr>
              <th scope="col">
                {{ t('task.results.targetSequence') }}
              </th>
              <th scope="col">
                {{ t('task.results.locus') }}
              </th>
              <th
                scope="col"
                class="numeric"
              >
                {{ t('task.results.mismatches') }}
              </th>
              <th
                scope="col"
                class="numeric"
              >
                {{ t('task.results.siteCfd') }}
              </th>
              <th
                v-if="specificity.mit_specificity_score != null"
                scope="col"
                class="numeric"
              >
                {{ t('guideEvidence.siteMit') }}
              </th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="site in specificity.top_off_targets"
              :key="`${site.contig}:${site.position_0based}:${site.direction}:${site.target_sequence}`"
            >
              <td><code>{{ site.target_sequence }}</code></td>
              <td><code>{{ site.contig }}:{{ site.position_0based + 1 }} · {{ site.direction }}</code></td>
              <td class="numeric">
                {{ site.mismatches }}
              </td>
              <td class="numeric">
                <code>{{ cfd(site.cfd_site_score) }}</code>
              </td>
              <td
                v-if="specificity.mit_specificity_score != null"
                class="numeric"
              >
                <code>{{ site.mit_site_score == null ? '—' : cfd(site.mit_site_score) }}</code>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p
        v-else
        class="evidence-empty"
      >
        {{ t('task.results.noTopOffTargets') }}
      </p>
    </section>

    <section
      v-if="regulatoryContext"
      class="regulatory-context"
    >
      <header class="evidence-heading">
        <h4>{{ t('task.results.regulatoryContextTitle') }}</h4>
        <span v-if="regulatoryContext.status === 'assessed'">
          {{ t('task.results.recordedSites', { count: regulatoryContext.overlapping_tss.length }) }}
        </span>
      </header>
      <p
        v-if="regulatoryContext.status === 'unavailable'"
        class="evidence-empty"
      >
        {{ t('task.results.regulatoryContextUnavailable') }}
      </p>
      <template v-else>
        <p class="evidence-note">
          {{ t('task.results.regulatoryContextScope', { start: regulatoryContext.standard_window_bp[0], end: regulatoryContext.standard_window_bp[1] }) }}
        </p>
        <p
          v-if="!regulatoryContext.overlapping_tss.length"
          class="evidence-empty"
        >
          {{ t('task.results.regulatoryContextClear') }}
        </p>
        <ul
          v-else
          class="tss-overlaps"
        >
          <li
            v-for="site in regulatoryContext.overlapping_tss"
            :key="`${site.gene_id}:${site.contig}:${site.position_0based}:${site.strand}`"
          >
            <div class="overlap-gene">
              <strong>{{ site.gene_symbol }}</strong>
              <code>{{ site.gene_id }}</code>
            </div>
            <dl class="overlap-metadata">
              <div><dt>{{ t('tss.position') }}</dt><dd><code>{{ site.contig }}:{{ site.position_0based + 1 }} · {{ site.strand }}</code></dd></div>
              <div><dt>{{ t('task.results.relativeToOtherTss') }}</dt><dd>{{ signedPosition(site.relative_to_tss_bp) }}</dd></div>
              <div><dt>{{ t('tss.transcript') }}</dt><dd><code>{{ site.transcript_ids.join(', ') }}</code></dd></div>
              <div><dt>{{ t('tss.source') }}</dt><dd>{{ site.annotation_release }}</dd></div>
            </dl>
          </li>
        </ul>
      </template>
    </section>
  </div>
</template>

<style scoped>
.off-target-detail { display: grid; grid-template-columns: minmax(0, 1fr); gap: 1.25rem; min-width: 0; padding: 1rem; color: var(--text-strong); font-size: 0.75rem; font-variant-numeric: tabular-nums; }
h4 { margin: 0; font-size: 0.78rem; font-weight: 650; text-wrap: balance; }
p { margin: 0; text-wrap: pretty; }
dl { margin: 0; }
dt { color: var(--text-muted); font-size: 0.7rem; }
dd { margin: 0; }
code { font-family: var(--font-mono); font-size: 0.72rem; }
.evidence-metrics { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 0.75rem; }
.evidence-metrics > div { display: grid; align-content: start; min-width: 0; overflow-wrap: anywhere; gap: 0.4rem; padding: 0.75rem; border: 1px solid var(--border-subtle); border-radius: var(--radius-card); }
.evidence-metrics dd { font-family: var(--font-mono); font-size: 1rem; }
.evidence-heading { display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 0.35rem 1rem; margin-block-end: 0.65rem; }
.evidence-heading > span { color: var(--text-soft); font-size: 0.7rem; }
.mismatch-bins { display: flex; flex-wrap: wrap; gap: 0.5rem; margin-block: 0.65rem 0.5rem; }
.mismatch-bins > div { display: flex; align-items: baseline; gap: 0.85rem; padding: 0.35rem 0.65rem; border-radius: 6px; background: var(--surface-canvas); }
.mismatch-bins dd { color: var(--text-soft); font-family: var(--font-mono); font-weight: 600; }
.mismatch-bins .has-sites dd { color: var(--text-strong); }
.evidence-note { color: var(--text-muted); font-size: 0.7rem; line-height: 1.65; }
.evidence-empty { padding: 0.75rem; border-radius: var(--radius-card); background: var(--surface-canvas); color: var(--text-muted); line-height: 1.65; }
.evidence-table-scroll { max-width: 100%; overflow-x: auto; border: 1px solid var(--border-subtle); border-radius: var(--radius-card); }
.evidence-table-scroll:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
table { width: 100%; border-collapse: collapse; text-align: start; }
th, td { padding: 0.55rem 0.75rem; text-align: start; white-space: nowrap; }
th { color: var(--text-muted); font-size: 0.7rem; font-weight: 600; }
td { border-block-start: 1px solid var(--border-subtle); }
.numeric { text-align: end; }
.regulatory-context { display: grid; gap: 0.65rem; padding-block-start: 1rem; border-block-start: 1px solid var(--border-subtle); }
.regulatory-context .evidence-heading { margin: 0; }
.tss-overlaps { display: grid; gap: 0.65rem; margin: 0; padding: 0; list-style: none; }
.tss-overlaps li { padding: 0.75rem; border: 1px solid var(--border-subtle); border-radius: var(--radius-card); overflow-wrap: anywhere; }
.overlap-gene { display: flex; align-items: baseline; flex-wrap: wrap; gap: 0.35rem 0.65rem; margin-block-end: 0.65rem; }
.overlap-gene > code { color: var(--text-muted); }
.overlap-metadata { display: grid; grid-template-columns: 1fr 1fr 2fr 1fr; gap: 0.65rem 1rem; }
.overlap-metadata > div { min-width: 0; }
.overlap-metadata dd { margin-block-start: 0.25rem; }
@container (max-width: 1000px) {
  .evidence-metrics { grid-template-columns: repeat(3, minmax(0, 1fr)); }
}
@container (max-width: 700px) {
  .evidence-metrics, .overlap-metadata { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@container (max-width: 400px) {
  .off-target-detail { padding: 0.75rem; }
  .evidence-metrics, .overlap-metadata { grid-template-columns: minmax(0, 1fr); }
}
</style>
