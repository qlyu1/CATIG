<script setup lang="ts">
import { computed, h, ref, watch } from 'vue'
import type { DeepReadonly } from 'vue'
import { NButton, NDataTable, NRadioButton, NRadioGroup, NTag, NTooltip } from 'naive-ui'
import type { DataTableColumns } from 'naive-ui'
import { useI18n } from 'vue-i18n'
import type { GeneResolveResponse } from '@/types/design'
import { isIdentifiedGene, isProteinQueryFailure, isUnfinishedGene } from '@/utils/geneResolution'

type Row = DeepReadonly<GeneResolveResponse['results'][number]>
const props = defineProps<{ results: readonly Row[]; busy?: boolean }>()
const emit = defineEmits<{ retry: [] }>()
const { t } = useI18n()
const page = ref(1)
const pageSize = ref(20)
const filter = ref<'all' | 'resolved' | 'unidentified' | 'query_failed'>('all')
const focusedStatus = ref<string | null>(null)
const hoveredStatus = ref<string | null>(null)
watch(filter, () => { page.value = 1 })
const category = (row: Row) => isIdentifiedGene(row) ? 'resolved' : isProteinQueryFailure(row) ? 'query_failed' : 'unidentified'
const data = computed(() => props.results.filter(row => filter.value === 'all' || category(row) === filter.value))
const counts = computed(() => {
  const result = { all: props.results.length, resolved: 0, unidentified: 0, query_failed: 0 }
  for (const row of props.results) result[category(row)]++
  return result
})
const retryCount = computed(() => counts.value.query_failed)
watch(() => data.value.length, length => { page.value = Math.min(page.value, Math.max(1, Math.ceil(length / pageSize.value))) })
const pagination = computed(() => ({
  page: page.value, pageSize: pageSize.value, showSizePicker: true, pageSizes: [10, 20, 50],
  prefix: () => t('design.targets.tableTotal', { count: data.value.length }),
}))
const matched = (row: Row) => row.status === 'resolved' && row.candidates.length === 1 ? row.candidates[0] : undefined
const columns = computed<DataTableColumns<Row>>(() => [
  { title: t('design.targets.tableInput'), key: 'input_value', width: 190, ellipsis: { tooltip: true } },
  { title: t('design.targets.tableGene'), key: 'gene', width: 140, render: row => matched(row)?.gene_symbol ?? '—' },
  { title: 'Ensembl gene ID', key: 'gene_id', width: 220,
    render: row => matched(row) ? h('code', { class: 'matched-gene-id' }, matched(row)!.gene_id) : '—' },
  { title: t('design.targets.tableStatus'), key: 'status', minWidth: 140, render: row => {
    const issue = row.protein_lookup_issue
    const waiting = row.status === 'pending' || row.status === 'protein'
    const type = waiting ? 'info' : issue || row.status === 'ambiguous' ? 'warning' : row.status === 'resolved' ? 'success' : 'error'
    const unfinished = !waiting && isUnfinishedGene(row)
    const label = isProteinQueryFailure(row) ? 'design.targets.lookupFailed'
      : unfinished ? 'design.targets.unfinished'
      : issue === 'deleted' || issue === 'inactive' ? 'design.targets.inactive'
      : row.status === 'error' && !issue ? 'design.targets.referenceError' : `design.targets.status.${row.status}`
    const explanation = waiting ? null : unfinished ? 'design.targets.unfinishedHelp' : issue ? `design.targets.proteinIssues.${issue}`
      : row.status === 'error' ? 'design.targets.localLookupFailed'
      : row.status === 'ambiguous' ? 'design.targets.ambiguousHelp'
        : row.status !== 'resolved' ? 'design.targets.editToResolve' : null
    const tag = () => h(NTag, { type, size: 'small', bordered: false }, { default: () => t(label) })
    const help = explanation ? t(explanation, { code: row.lookup_error_code ?? 'GENE_REFERENCE_INVALID' }) : ''
    return h('div', { class: 'resolution-status' }, help ? [
      h(NTooltip, {
        show: focusedStatus.value === row.input_value || hoveredStatus.value === row.input_value,
        'onUpdate:show': (show: boolean) => { hoveredStatus.value = show ? row.input_value : null },
        style: { maxWidth: 'min(20rem, calc(100vw - 2rem))' },
      }, {
        trigger: () => h(NButton, {
          text: true, class: 'resolution-status__trigger', 'aria-label': `${t(label)}: ${help}`,
          onFocus: () => { focusedStatus.value = row.input_value },
          onBlur: () => { focusedStatus.value = null },
          onKeydown: (event: KeyboardEvent) => {
            if (event.key === 'Escape') { focusedStatus.value = null; hoveredStatus.value = null }
          },
        }, { default: tag }),
        default: () => help,
      }),
    ] : [tag()])
  } },
])
</script>

<template>
  <section
    class="target-resolution-table"
    :aria-label="t('design.targets.tableTitle')"
  >
    <header class="resolution-heading">
      <h2>{{ t('design.targets.tableTitle') }}</h2>
      <div class="resolution-toolbar">
        <NRadioGroup
          v-model:value="filter"
          size="small"
          :aria-label="t('design.targets.filterLabel')"
        >
          <NRadioButton
            v-for="key in (['all', 'resolved', 'unidentified', 'query_failed'] as const)"
            :key="key"
            :value="key"
          >
            {{ t(`design.targets.filters.${key}`) }} {{ counts[key] }}
          </NRadioButton>
        </NRadioGroup>
        <NButton
          v-if="retryCount"
          size="small"
          :disabled="props.busy"
          @click="emit('retry')"
        >
          {{ t('design.targets.retry') }} ({{ retryCount }})
        </NButton>
        <slot name="actions" />
      </div>
    </header>
    <slot name="progress" />
    <NDataTable
      size="small"
      :columns="columns"
      :data="data"
      :row-key="(row: Row) => row.input_value"
      :pagination="pagination"
      :scroll-x="820"
      :bordered="false"
      @update:page="page = $event"
      @update:page-size="pageSize = $event; page = 1"
    />
  </section>
</template>

<style scoped>
.target-resolution-table { margin-top: 1.4rem; min-width: 0; }
.resolution-heading { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 0.5rem 1rem; margin-bottom: 0.75rem; }
.resolution-heading h2 { margin: 0; }
.resolution-toolbar { display: flex; align-items: center; justify-content: flex-end; flex-wrap: wrap; min-width: 0; gap: 0.75rem; margin-left: auto; font-variant-numeric: tabular-nums; }
.resolution-toolbar :deep(.n-radio-group) { display: flex; flex-wrap: wrap; max-width: 100%; }
h2 { margin: 0 0 0.75rem; color: var(--text-strong); font-size: 0.9rem; font-weight: 650; }
:deep(.matched-gene-id) { font-size: 0.76rem; overflow-wrap: anywhere; }
:deep(.resolution-status__trigger) { vertical-align: middle; cursor: help; border-radius: var(--radius-control-small); }
:deep(.resolution-status__trigger:focus-visible) { outline: 2px solid var(--accent); outline-offset: 3px; }
:deep(.n-data-table__pagination) { flex-wrap: wrap; gap: 0.5rem; }
@media (max-width: 680px) {
  .resolution-toolbar { flex-basis: 100%; justify-content: flex-start; margin-left: 0; }
}
</style>
