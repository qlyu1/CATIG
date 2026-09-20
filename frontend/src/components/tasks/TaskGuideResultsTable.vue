<script setup lang="ts">
import { ChevronRight } from '@vicons/tabler'
import { NButton, NIcon, NTag, useThemeVars } from 'naive-ui'
import { computed, ref, useId, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import type { GeneDesignResult } from '@/services/tasks'
import TaskOffTargetEvidence from './TaskOffTargetEvidence.vue'
import EvidenceSourceTag from '@/components/common/EvidenceSourceTag.vue'
import TaskGeneNotices from './TaskGeneNotices.vue'
import { guideState, type EvidenceGuide } from '@/utils/guideEvidence'

const props = defineProps<{
  gene: GeneDesignResult
  decision?: 'selected' | 'backup'
  visibleGuides?: EvidenceGuide[]
  focusedId?: string | null
  audit?: boolean
  peakId?: string | null
}>()
const emit = defineEmits<{ focus: [guide: EvidenceGuide] }>()

const { t, te, locale } = useI18n()
const themeVars = useThemeVars()
const tableId = useId()
const expandedId = ref<string | null>(null)
const isTss = computed(() => props.gene.target_evidence.kind === 'tss')
const evidencePeaks = computed(() => props.gene.target_evidence.kind === 'tss'
  ? props.gene.target_evidence.selected_peaks.filter(p => !props.peakId || p.peak_id === props.peakId) : [])
const selectedGuides = computed(() =>
  props.visibleGuides ?? props.gene.guides
    .filter((guide) => guide.decision === (props.decision ?? 'selected'))
    .sort((left, right) => (left.selection_rank ?? left.backup_rank ?? 0) - (right.selection_rank ?? right.backup_rank ?? 0)),
)
watch(() => props.gene.gene_id, () => { expandedId.value = null })
watch(selectedGuides, guides => {
  if (!guides.some(guide => guide.id === expandedId.value)) expandedId.value = null
})
function toggleDetails(guide: EvidenceGuide) {
  expandedId.value = expandedId.value === guide.id ? null : guide.id
}
function decisionReasons(guide: EvidenceGuide): string[] {
  // Window membership is shown in its own column, not as a rejection reason.
  return guide.reason_codes.filter(code => code !== 'RESCUE_WINDOW')
}
function reason(code: string) {
  const key = `guideEvidence.reasons.${code}`
  return te(key) ? t(key) : code
}

function percent(value: number): string {
  return `${Math.round(value * 100)}%`
}

function activity(value: number): string {
  return value > 0 && value < 0.01
    ? value.toPrecision(2)
    : new Intl.NumberFormat(locale.value, { maximumFractionDigits: 2 }).format(value)
}

function targetPosition(guide: GeneDesignResult['guides'][number]): string {
  const context = guide.targeting_context
  if (context.kind === 'tss') {
    const sign = context.relative_to_tss_bp > 0 ? '+' : ''
    return `${sign}${context.relative_to_tss_bp}`
  }
  return `${t(`task.results.cdsRegion.${context.cds_region}`)} · ${percent(context.relative_cds_position)}`
}

</script>

<template>
  <div
    v-if="$slots.summary || evidencePeaks.length"
    class="gene-overview"
  >
    <slot name="summary" />
    <section
      v-if="gene.target_evidence.kind === 'tss' && gene.target_evidence.selected_peaks.length"
      class="tss-evidence"
      :aria-label="t('tss.evidence')"
    >
      <dl
        v-for="site in evidencePeaks"
        :key="site.peak_id"
      >
        <div>
          <dt>{{ t('tss.source') }}</dt><dd class="annotation-source">
            <EvidenceSourceTag :source="site.source" /><span class="annotation-release">{{ site.annotation_release }}</span>
          </dd>
        </div>
        <div><dt>{{ t('tss.position') }}</dt><dd><code>{{ site.contig }}:{{ site.position_0based + 1 }} · {{ site.strand }}</code></dd></div>
        <div v-if="site.transcript_id">
          <dt>{{ t('tss.transcript') }}</dt><dd><code>{{ site.transcript_id }}<template v-if="site.refseq_transcript_id && site.refseq_transcript_id !== site.transcript_id"> · {{ site.refseq_transcript_id }}</template></code></dd>
        </div>
        <div v-if="site.median_tpm !== null">
          <dt>{{ t('tss.activity') }}</dt><dd :title="`${site.median_tpm} TPM`">
            {{ activity(site.median_tpm) }} <span class="evidence-unit">TPM</span>
          </dd>
        </div>
      </dl>
    </section>
  </div>

  <TaskGeneNotices :gene="gene" />

  <div
    v-if="$slots.toolbar || $slots.visualization"
    class="guide-table-context"
  >
    <div
      v-if="$slots.toolbar"
      class="guide-table-toolbar"
    >
      <slot name="toolbar" />
    </div>

    <slot name="visualization" />
  </div>

  <div
    v-if="selectedGuides.length > 0"
    class="guide-table-wrap"
    :style="{ '--guide-warning-color': themeVars.warningColorPressed }"
  >
    <table :class="{ 'is-cds': !isTss }">
      <thead>
        <tr>
          <th class="expand-cell">
            <span class="sr-only">{{ t('guideEvidence.details') }}</span>
          </th>
          <th>{{ t('guideEvidence.selectionQc') }}</th>
          <th>{{ t('guideEvidence.spacer') }}</th>
          <th class="numeric">
            {{ t(isTss ? 'guideEvidence.relativeTss' : 'guideEvidence.cdsPosition') }}
          </th>
          <th v-if="isTss">
            {{ t('guideEvidence.window') }}
          </th>
          <th class="numeric">
            CFD
          </th>
          <th class="numeric">
            MIT
          </th>
          <th class="numeric">
            {{ t('guideEvidence.extraExactLoci') }}
          </th>
          <th v-if="isTss">
            {{ t('guideEvidence.positionBin') }}
          </th>
          <th class="reason-column">
            {{ t('guideEvidence.decisionReason') }}
          </th>
        </tr>
      </thead>
      <tbody>
        <template
          v-for="guide in selectedGuides"
          :key="guide.id"
        >
          <tr
            :class="{ 'is-focused': focusedId === guide.id }"
            :data-guide-id="guide.id"
            @click="emit('focus', guide)"
          >
            <td class="expand-cell">
              <NButton
                quaternary
                circle
                size="small"
                class="guide-expand"
                :aria-label="`${t(expandedId === guide.id ? 'guideEvidence.collapseDetails' : 'guideEvidence.expandDetails')}: ${guide.sequence}`"
                :aria-expanded="expandedId === guide.id"
                :aria-controls="expandedId === guide.id ? `${tableId}-${guide.id}` : undefined"
                @click.stop="toggleDetails(guide)"
              >
                <NIcon
                  :size="16"
                  :class="{ 'is-expanded': expandedId === guide.id }"
                >
                  <ChevronRight />
                </NIcon>
              </NButton>
            </td>
            <td class="guide-status">
              <NTag
                :type="guideState(guide) === 'selected' ? 'success' : guideState(guide) === 'failed' ? 'warning' : 'default'"
                :bordered="false"
                size="small"
              >
                {{ t(`guideEvidence.states.${guideState(guide)}`) }}
              </NTag>
            </td>
            <td class="guide-sequence">
              <NButton
                text
                class="sequence-focus"
                :aria-label="`${t('guideEvidence.focus')}: ${guide.sequence}`"
                @click.stop="emit('focus', guide)"
              >
                <code>{{ guide.sequence }}</code>
              </NButton>
              <small>PAM {{ guide.pam }}</small>
            </td>
            <td class="numeric position-value">
              {{ targetPosition(guide) }}
            </td>
            <td v-if="isTss">
              <NTag
                v-if="guide.targeting_context.kind === 'tss'"
                size="small"
                :bordered="false"
                :type="guide.targeting_context.window_class === 'rescue' ? 'warning' : guide.targeting_context.window_class === 'ideal' ? 'success' : 'default'"
              >
                {{ t(`guideEvidence.windows.${guide.targeting_context.window_class}`) }}
              </NTag>
            </td>
            <td class="numeric">
              <strong
                class="specificity-score"
                :class="{ 'is-risk': guide.specificity != null && guide.specificity.cfd_specificity_score < 50 }"
              >{{ guide.specificity?.cfd_specificity_score.toFixed(2) ?? '—' }}</strong>
            </td>
            <td class="numeric">
              <strong
                class="specificity-score"
                :class="{ 'is-risk': guide.specificity?.mit_specificity_score != null && guide.specificity.mit_specificity_score < 50 }"
              >{{ guide.specificity?.mit_specificity_score?.toFixed(2) ?? '—' }}</strong>
            </td>
            <td
              class="numeric exact-loci"
              :class="{ 'is-risk': (guide.specificity?.exact_additional_loci ?? 0) > 0 }"
            >
              {{ guide.specificity?.exact_additional_loci ?? '—' }}
            </td>
            <td
              v-if="isTss"
              class="bin-range"
            >
              <template v-if="guide.position_bin_start_bp != null && guide.position_bin_end_bp != null">
                {{ guide.position_bin_start_bp }} … {{ guide.position_bin_end_bp }}
              </template>
              <template v-else>
                —
              </template>
            </td>
            <td class="guide-reasons">
              <span v-if="guide.final_selection_phase">{{ t(`guideEvidence.phases.${guide.final_selection_phase}`) }}</span>
              <span
                v-for="code in decisionReasons(guide)"
                :key="code"
              >{{ reason(code) }}</span>
              <span v-if="!guide.final_selection_phase && !decisionReasons(guide).length">—</span>
              <small v-if="guide.decision === 'backup'">{{ t('guideEvidence.backup') }}</small>
              <small
                v-if="guide.regulatory_context?.overlapping_tss.length || guide.regulatory_context?.status === 'unavailable'"
                class="is-risk"
              >{{ t('task.results.regulatoryContextReview') }}</small>
            </td>
          </tr>
          <tr
            v-if="expandedId === guide.id"
            :id="`${tableId}-${guide.id}`"
            class="guide-detail-row"
          >
            <td :colspan="isTss ? 10 : 8">
              <div class="guide-detail">
                <section class="candidate-detail">
                  <h4>{{ t('guideEvidence.details') }}</h4>
                  <dl>
                    <div><dt>{{ t('task.results.locus') }} (1-based)</dt><dd><code>{{ guide.contig }}:{{ guide.protospacer_start_0based + 1 }}–{{ guide.protospacer_end_0based }} · {{ guide.strand }}</code></dd></div>
                    <div><dt>{{ t('guideEvidence.cutPosition') }} (1-based)</dt><dd><code>{{ guide.contig }}:{{ guide.cut_position_0based + 1 }}</code></dd></div>
                    <div><dt>{{ t('task.results.gc') }}</dt><dd>{{ percent(guide.gc_fraction) }}</dd></div>
                    <div><dt>{{ t('task.results.finalScore') }}</dt><dd>{{ guide.final_rank_score?.toFixed(3) ?? '—' }}</dd></div>
                    <div><dt>{{ t('guideEvidence.poolRank') }}</dt><dd>{{ guide.shortlist_rank ?? '—' }}</dd></div>
                    <div><dt>{{ t('guideEvidence.selectionRank') }}</dt><dd>{{ guide.selection_rank ?? '—' }}</dd></div>
                    <div
                      v-if="isTss"
                      class="wide bin-detail"
                    >
                      <dt>{{ t('guideEvidence.positionBin') }} ID</dt><dd><code>{{ guide.stage_b_bin_id ?? guide.position_bin_id ?? '—' }}</code></dd>
                    </div>
                    <div class="wide">
                      <dt>{{ t('guideEvidence.decisionCode') }}</dt><dd><code>{{ [guide.decision, guide.final_selection_phase, ...guide.reason_codes].filter(Boolean).join(' · ') }}</code></dd>
                    </div>
                  </dl>
                </section>
                <section
                  v-if="guide.specificity"
                  class="off-target-section"
                >
                  <h4>{{ t('task.results.offTargetDetails') }}</h4>
                  <TaskOffTargetEvidence
                    :specificity="guide.specificity"
                    :regulatory-context="guide.regulatory_context"
                  />
                </section>
              </div>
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
    {{ t(audit ? 'guideEvidence.empty' : props.decision === 'backup' ? 'resultBrowser.noBackups' : 'task.results.noSelectedGuides') }}
  </p>
</template>

<style scoped>
.guide-table-context { display: grid; gap: 1rem; min-width: 0; }
.gene-overview { display: grid; gap: 0.65rem; min-width: 0; }
.tss-evidence { display: grid; gap: 0.65rem; min-width: 0; padding: 0.7rem 0.85rem; background: var(--surface-canvas); border-radius: var(--radius-control); }
.guide-table-toolbar { display: flex; align-items: center; max-width: 100%; }
.tss-evidence dl { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0.6rem 1.5rem; margin: 0; font-size: 0.75rem; }
.tss-evidence dl > div { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0.25rem 0.6rem; min-width: 0; max-width: 100%; }
.tss-evidence dt { color: var(--text-muted); font-size: 0.7rem; flex-shrink: 0; }
.tss-evidence dd { min-width: 0; max-width: 100%; margin: 0; color: var(--text-strong); overflow-wrap: anywhere; font-variant-numeric: tabular-nums; }
.annotation-source { display: flex; align-items: center; flex-wrap: wrap; gap: 0.3rem 0.5rem; }
.annotation-release, .evidence-unit { color: var(--text-muted); font-size: 0.7rem; }
.guide-table-wrap { container-type: inline-size; max-width: 100%; overflow-x: auto; border-radius: var(--radius-card); background: transparent; }
table { width: 100%; min-width: 68rem; border-collapse: collapse; text-align: start; font-variant-numeric: tabular-nums; }
table.is-cds { min-width: 56rem; }
th, td { padding: 0.75rem 0.6rem; border-block-end: 1px solid var(--border-subtle); vertical-align: middle; }
th { color: var(--text-muted); font-size: 0.72rem; font-weight: 600; text-align: start; }
td { color: var(--text-strong); font-size: 0.75rem; }
tbody tr:last-child td { border-block-end: 0; }
td code { font-size: 0.75rem; }
td small { color: var(--text-muted); font-size: 0.7rem; }
.numeric { text-align: end; }
.position-value, .bin-range { white-space: nowrap; font-family: var(--font-mono); }
.specificity-score { font-family: var(--font-mono); font-size: 0.78rem; font-weight: 600; }
.is-risk, .guide-reasons small.is-risk { color: var(--guide-warning-color); font-weight: 600; }
.is-focused { background: var(--accent-soft); }
.guide-table-wrap > table > tbody > tr[data-guide-id]:focus-within:not(.is-focused) { background: var(--surface-canvas); }
@media (hover: hover) {
  .guide-table-wrap > table > tbody > tr[data-guide-id]:hover:not(.is-focused) { background: var(--surface-canvas); }
}
.expand-cell { width: 2.25rem; padding-inline: 0.25rem; }
.is-expanded { transform: rotate(90deg); }
.guide-status { min-width: 8rem; }
.guide-status :deep(.n-tag) { max-width: 10rem; height: auto; min-height: 1.5rem; padding-block: 0.2rem; white-space: normal; }
.guide-sequence { white-space: nowrap; }
.guide-sequence small { display: block; margin-top: 0.25rem; }
.sequence-focus { font-size: inherit; }
.reason-column, .guide-reasons { min-width: 11rem; max-width: 17rem; }
.guide-reasons span, .guide-reasons small { display: block; line-height: 1.5; }
.guide-reasons > * + * { margin-top: 0.2rem; }
.guide-detail-row > td { padding: 0; background: color-mix(in srgb, var(--surface-canvas) 60%, var(--surface-raised)); }
.guide-detail { width: min(100%, 100cqi); }
.candidate-detail { padding: 1rem; }
h4 { margin: 0 0 0.75rem; font-size: 0.78rem; font-weight: 600; text-wrap: balance; }
.candidate-detail dl { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 0.85rem 1.25rem; margin: 0; }
.candidate-detail dl > div { min-width: 0; }
.candidate-detail dt { color: var(--text-muted); font-size: 0.7rem; }
.candidate-detail dd { margin: 0.3rem 0 0; overflow-wrap: anywhere; }
.candidate-detail .wide { grid-column: span 2; }
.candidate-detail .bin-detail { grid-column: 1 / span 2; }
.off-target-section > h4 { margin: 0; padding: 0.75rem 1rem; border-top: 1px solid var(--border-subtle); }
.sr-only { position: absolute; width: 1px; height: 1px; padding: 0; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }
@container (max-width: 760px) {
  .candidate-detail dl { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .candidate-detail .wide { grid-column: 1 / -1; }
}
@container (max-width: 400px) {
  .candidate-detail dl { grid-template-columns: minmax(0, 1fr); }
}
.no-selected-guides { margin: 0; padding: 1rem; color: var(--text-muted); font-size: 0.72rem; border-radius: var(--radius-card); background: var(--surface-canvas); }
</style>
