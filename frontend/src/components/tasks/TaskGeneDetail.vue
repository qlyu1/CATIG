<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { NPagination, NRadioButton, NRadioGroup, NSelect, useThemeVars } from 'naive-ui'
import { useI18n } from 'vue-i18n'
import type { GeneDesignResult } from '@/services/tasks'
import { guideState, poolGuides, positionOrder, type EvidenceGuide, type GuideState } from '@/utils/guideEvidence'
import TaskGuidePositionPlot from './TaskGuidePositionPlot.vue'
import TaskGuideResultsTable from './TaskGuideResultsTable.vue'

const props = defineProps<{ gene: GeneDesignResult; quota: number }>()
const { t } = useI18n()
const themeVars = useThemeVars()
const filter = ref<'all' | GuideState>('all')
const peakId = ref<string | null>(null)
const focusedId = ref<string | null>(null)
const page = ref(1)
const pageSize = 20
const pool = computed(() => poolGuides(props.gene).sort(positionOrder))
const peakOptions = computed(() => props.gene.target_evidence.kind === 'tss'
  ? props.gene.target_evidence.selected_peaks.map(peak => ({
    value: peak.peak_id, label: `${peak.contig}:${peak.position_0based + 1} · ${peak.strand} · ${peak.transcript_id || peak.peak_id}`,
  })) : [])
watch(() => props.gene, () => {
  filter.value = 'all'
  peakId.value = peakOptions.value.find(peak => pool.value.some(guide =>
    guide.targeting_context.kind === 'tss' && guide.targeting_context.tss_peak_id === peak.value))?.value
    ?? peakOptions.value[0]?.value ?? null
  focusedId.value = null
  page.value = 1
}, { immediate: true })
const peakGuides = computed(() => pool.value.filter(g => !peakId.value || g.targeting_context.kind !== 'tss' || g.targeting_context.tss_peak_id === peakId.value))
const filtered = computed(() => peakGuides.value.filter(g => filter.value === 'all' || guideState(g) === filter.value))
const visible = computed(() => filtered.value.slice((page.value - 1) * pageSize, page.value * pageSize))
const filters = computed(() => ['all', 'selected', 'passed', 'failed', 'unassessed'].flatMap(value => {
  const count = peakGuides.value.filter(g => value === 'all' || guideState(g) === value).length
  return value === 'unassessed' && count === 0 ? [] : [{ value, count }]
}))
const passedCount = computed(() => pool.value.filter(g => ['selected', 'passed'].includes(guideState(g))).length)
watch([filter, peakId], () => { page.value = 1; focusedId.value = null }, { flush: 'sync' })
function focusGuide(guide: EvidenceGuide) {
  if (filter.value !== 'all' && guideState(guide) !== filter.value) filter.value = 'all'
  const index = filtered.value.findIndex(g => g.id === guide.id)
  page.value = Math.max(1, Math.floor(index / pageSize) + 1)
  focusedId.value = guide.id
}
</script>

<template>
  <div
    class="gene-detail-evidence"
    :style="{ '--evidence-passed': themeVars.infoColorPressed, '--evidence-exact': themeVars.errorColorPressed }"
  >
    <TaskGuideResultsTable
      :gene="gene"
      :visible-guides="visible"
      :focused-id="focusedId"
      :peak-id="peakId"
      audit
      @focus="focusGuide"
    >
      <template #summary>
        <div class="gene-audit-summary">
          <div class="selection-summary">
            <span>{{ t('guideEvidence.states.selected') }}</span>
            <strong>{{ gene.selected_guide_count }}<small> / {{ quota }}</small></strong>
          </div>
          <dl class="secondary-summary">
            <div><dt>{{ t('guideEvidence.pool') }}</dt><dd>{{ pool.length }}</dd></div>
            <div><dt>{{ t('guideEvidence.qcPassed') }}</dt><dd>{{ passedCount }}</dd></div>
            <div v-if="gene.selection_audit?.bin_coverage_fraction != null">
              <dt>{{ t('guideEvidence.bins') }}</dt><dd>{{ gene.selection_audit.selected_unique_bin_count }} / {{ gene.selection_audit.qc_passing_bin_count }}</dd>
            </div>
          </dl>
        </div>
        <NSelect
          v-if="peakOptions.length > 1"
          v-model:value="peakId"
          :options="peakOptions"
          :aria-label="t('guideEvidence.tssFilter')"
          class="gene-tss-selector"
        />
      </template>
      <template #visualization>
        <TaskGuidePositionPlot
          v-if="gene.target_evidence.kind === 'tss' && peakGuides.some(g => g.targeting_context.kind === 'tss' && Number.isFinite(g.targeting_context.relative_to_tss_bp))"
          :guides="peakGuides"
          :windows="gene.position_windows ?? {}"
          :focused-id="focusedId"
          :filter="filter"
          @select="focusGuide"
        />
      </template>
      <template #toolbar>
        <NRadioGroup
          v-model:value="filter"
          name="guide-evidence-filter"
          size="small"
          class="guide-selection"
          :theme-overrides="{
            buttonColorActive: 'var(--surface-raised)', buttonTextColorActive: 'var(--text-strong)',
            buttonBorderColorActive: 'var(--border-strong)', buttonBoxShadowFocus: '0 0 0 2px var(--accent-soft)',
          }"
          :aria-label="t('guideEvidence.filter')"
        >
          <NRadioButton
            v-for="item in filters"
            :key="item.value"
            :value="item.value"
            :class="`filter-${item.value}`"
          >
            <span
              v-if="item.value !== 'all'"
              :class="['status-symbol', `status-symbol--${item.value}`]"
              aria-hidden="true"
            />
            {{ t(`guideEvidence.filters.${item.value}`) }} <span class="guide-selection-count">{{ item.count }}</span>
          </NRadioButton>
        </NRadioGroup>
      </template>
    </TaskGuideResultsTable>
    <NPagination
      v-if="filtered.length > pageSize"
      v-model:page="page"
      :page-size="pageSize"
      :item-count="filtered.length"
      :page-slot="5"
      class="guide-pagination"
    />
  </div>
</template>

<style scoped>
.gene-detail-evidence { display: grid; gap: 0.85rem; min-width: 0; container-type: inline-size; }
.gene-audit-summary { display: flex; align-items: center; flex-wrap: wrap; gap: 0.6rem 1.25rem; color: var(--text-muted); font-size: 0.75rem; font-variant-numeric: tabular-nums; }
.selection-summary { display: flex; align-items: baseline; gap: 0.65rem; }
.selection-summary strong { color: var(--text-strong); font-size: 1.1rem; font-weight: 650; line-height: 1.3; }
.selection-summary small { color: var(--text-muted); font-size: 0.85rem; font-weight: 400; }
.secondary-summary { display: flex; align-items: baseline; flex-wrap: wrap; gap: 0.4rem 1.25rem; margin: 0; padding-inline-start: 1.25rem; border-inline-start: 1px solid var(--border-subtle); }
.secondary-summary > div { display: flex; align-items: baseline; gap: 0.45rem; }
.secondary-summary dd { margin: 0; color: var(--text-strong); font-weight: 600; }
.gene-tss-selector { width: min(32rem, 100%); }
.guide-selection.n-radio-group { display: flex; flex-wrap: wrap; height: auto; gap: 0.35rem; padding: 0.25rem; border-radius: var(--radius-card); background: var(--surface-canvas); }
.guide-selection :deep(.n-radio-group__splitor) { display: none; }
.guide-selection :deep(.n-radio-button) { display: inline-flex; align-items: center; gap: 0.45rem; min-height: 2rem; border: 1px solid transparent; border-radius: var(--radius-control); background: transparent; color: var(--text-muted); }
.guide-selection :deep(.n-radio-button__state-border) { border-radius: inherit; }
.guide-selection :deep(.n-radio-button--checked) { background: var(--surface-raised); color: var(--text-strong); font-weight: 600; }
.guide-selection-count { min-width: 1.25rem; padding: 0.05rem 0.3rem; border-radius: var(--radius-control-small); background: var(--surface-raised); color: var(--text-muted); text-align: center; font-size: 0.7rem; font-variant-numeric: tabular-nums; }
.status-symbol { box-sizing: border-box; display: inline-block; flex-shrink: 0; width: 8px; height: 8px; border-radius: 50%; background: var(--text-soft); }
.status-symbol--selected { border-radius: 1px; background: var(--accent); transform: rotate(45deg); }
.status-symbol--passed { width: 10px; height: 10px; border: 2px solid var(--evidence-passed); background: var(--surface-raised); }
.status-symbol--unassessed { border: 1px dashed var(--text-muted); background: transparent; }
.guide-pagination { justify-content: end; }
@container (max-width: 640px) {
  .secondary-summary { flex-basis: 100%; padding-inline-start: 0; border-inline-start: 0; gap: 0.4rem 1rem; }
}
@media (max-width: 640px) {
  .guide-selection { width: 100%; }
  .guide-selection :deep(.n-radio-button) { flex: 1 1 auto; justify-content: center; min-height: 2.25rem; }
}
</style>
