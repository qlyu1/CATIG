<script setup lang="ts">
import { computed, h, ref, watch } from 'vue'
import type { DeepReadonly } from 'vue'
import { refDebounced } from '@vueuse/core'
import { NButton, NDataTable, NInput, NPagination, NRadioButton, NRadioGroup, NTag, NTooltip } from 'naive-ui'
import type { DataTableColumns } from 'naive-ui'
import { useI18n } from 'vue-i18n'
import type { DesignPreflightResponse } from '@/types/design'
import { usePreflightReasons } from '@/composables/usePreflightReasons'
import EvidenceSourceTag from '@/components/common/EvidenceSourceTag.vue'

type Target = DeepReadonly<DesignPreflightResponse['targets'][number]>
const props = defineProps<{ targets: readonly Target[]; skippedGeneIds?: readonly string[] }>()
const { t } = useI18n()
const { targetReason, targetDetail } = usePreflightReasons()
const skippedIds = computed(() => new Set(props.skippedGeneIds ?? []))
const query = ref('')
const search = refDebounced(query, 200)
const filter = ref<'all' | 'blocked' | 'fallback' | 'ready'>('all')
const page = ref(1)
const pageSize = ref(20)
const indexed = computed(() => props.targets.map(target => ({ target, search: `${target.gene_symbol} ${target.gene_id}`.toLowerCase() })))
const counts = computed(() => {
  const result = { all: props.targets.length, blocked: 0, fallback: 0, ready: 0 }
  for (const target of props.targets) {
    result[target.readiness]++
    if (target.readiness === 'ready' && target.fallback_reason) result.fallback++
  }
  return result
})
const filtered = computed(() => {
  const text = search.value.trim().toLowerCase()
  return indexed.value.filter(({ target, search }) => (!text || search.includes(text)) && (
    filter.value === 'all' || (filter.value === 'fallback'
      ? target.readiness === 'ready' && !!target.fallback_reason : target.readiness === filter.value)
  ))
})
const visible = computed(() => filtered.value.slice((page.value - 1) * pageSize.value, page.value * pageSize.value).map(row => row.target))
watch([search, filter, pageSize, () => props.targets], () => { page.value = 1 })
const focusedStatus = ref<string | null>(null)
const hoveredStatus = ref<string | null>(null)
function reasonTooltip(target: Target, kind: 'status' | 'reason', content: () => ReturnType<typeof h> | string) {
  const key = `${target.gene_id}:${kind}`
  return h(NTooltip, {
    show: focusedStatus.value === key || hoveredStatus.value === key,
    'onUpdate:show': (show: boolean) => { hoveredStatus.value = show ? key : null },
    style: { maxWidth: 'min(28rem, calc(100vw - 2rem))' },
  }, {
    trigger: () => h(NButton, {
      text: true, class: `evidence-${kind}-help`,
      'aria-label': `${kind === 'status' ? t(`design.strategy.readiness.${skippedIds.value.has(target.gene_id) ? 'skipped' : target.readiness}`) : targetReason(target)}: ${targetDetail(target)}`,
      onFocus: () => { focusedStatus.value = key },
      onBlur: () => { focusedStatus.value = null },
      onClick: () => { focusedStatus.value = key },
      onKeydown: (event: KeyboardEvent) => {
        if (event.key === 'Escape') { focusedStatus.value = null; hoveredStatus.value = null }
      },
    }, { default: content }),
    default: () => h('div', {
      tabindex: 0,
      class: 'evidence-tooltip-content',
      style: {
        display: 'grid', gap: '0.5rem', fontSize: '0.8125rem', lineHeight: '1.65',
        maxHeight: 'min(28rem, 60vh)', overflowY: 'auto',
      },
      onFocus: () => { focusedStatus.value = key },
      onBlur: () => { focusedStatus.value = null },
      onKeydown: (event: KeyboardEvent) => {
        if (event.key === 'Escape') { focusedStatus.value = null; hoveredStatus.value = null }
      },
    }, targetDetail(target).split('\n\n').map((paragraph, index) => h('p', {
      style: {
        margin: 0, minWidth: 0, whiteSpace: 'pre-line', wordBreak: 'normal',
        overflowWrap: 'anywhere', textWrap: 'pretty', fontWeight: index === 0 ? 500 : 400,
      },
    }, paragraph))),
  })
}
function statusTag(target: Target) {
  const skipped = skippedIds.value.has(target.gene_id)
  const tag = () => h(NTag, { type: skipped ? 'warning' : target.readiness === 'ready' ? 'success' : 'error', bordered: false, size: 'small' },
    { default: () => t(`design.strategy.readiness.${skipped ? 'skipped' : target.readiness}`) })
  return target.readiness === 'blocked' ? reasonTooltip(target, 'status', tag) : tag()
}
watch([page, filter, search], () => { focusedStatus.value = null; hoveredStatus.value = null })
const columns = computed<DataTableColumns<Target>>(() => [
  { title: t('design.strategy.evidenceColumns.gene'), key: 'gene', width: 160,
    render: target => h('div', { class: 'evidence-gene' }, [
      h('strong', target.gene_symbol), h('code', target.gene_id),
    ]),
  },
  { title: t('design.strategy.evidenceColumns.status'), key: 'readiness', width: 80, render: statusTag },
  { title: t('design.strategy.evidenceColumns.reason'), key: 'reason', minWidth: 260,
    render: target => target.readiness === 'blocked' || target.fallback_reason
      ? reasonTooltip(target, 'reason', () => targetReason(target)) : targetReason(target),
  },
  { title: t('design.strategy.evidenceColumns.source'), key: 'source', width: 180,
    render: target => target.source ? h(EvidenceSourceTag, { source: target.source })
      : target.readiness === 'blocked' ? t('design.strategy.evidenceNotSelected')
        : target.evidence_kind === 'cds' ? h(EvidenceSourceTag, { source: 'gencode' }) : '—',
  },
  { title: t('design.strategy.evidenceColumns.counts'), key: 'counts', width: 145,
    render: target => h('span', { class: 'evidence-values' }, `${target.evidence_kind.toUpperCase()} ${target.selected_count} / ${target.evidence_count}`),
  },
])
</script>

<template>
  <section
    class="target-evidence"
    :aria-label="t('design.strategy.targetEvidence')"
  >
    <header>
      <h3>{{ t('design.strategy.targetEvidence') }}</h3>
      <span>{{ t('design.strategy.evidenceTotal', { count: props.targets.length }) }}</span>
    </header>
    <div class="evidence-toolbar">
      <NInput
        v-model:value="query"
        size="small"
        clearable
        :placeholder="t('design.strategy.searchGenes')"
        :aria-label="t('design.strategy.searchGenes')"
      />
      <NRadioGroup
        v-model:value="filter"
        size="small"
        :aria-label="t('design.strategy.filterEvidence')"
      >
        <NRadioButton
          v-for="key in (['all', 'blocked', 'fallback', 'ready'] as const)"
          :key="key"
          :value="key"
        >
          {{ t(`design.strategy.evidenceFilters.${key}`) }} {{ counts[key] }}
        </NRadioButton>
      </NRadioGroup>
    </div>
    <NDataTable
      size="small"
      :columns="columns"
      :data="visible"
      :row-key="(target: Target) => target.gene_id"
      :bordered="false"
      :scroll-x="825"
    >
      <template #empty>
        {{ t('design.strategy.noMatchingGenes') }}
      </template>
    </NDataTable>
    <div class="evidence-pagination">
      <span>{{ t('design.strategy.evidenceTotal', { count: filtered.length }) }}</span>
      <NPagination
        v-model:page="page"
        v-model:page-size="pageSize"
        :item-count="filtered.length"
        :page-sizes="[20, 50, 100]"
        :page-slot="5"
        show-size-picker
        size="small"
      />
    </div>
  </section>
</template>

<style scoped>
.target-evidence { min-width: 0; padding: 1rem; border: 1px solid var(--border-subtle); border-radius: var(--radius-card); background: var(--surface-raised); }
header { display: flex; align-items: center; justify-content: space-between; gap: 1rem; margin-bottom: 0.8rem; }
h3 { margin: 0; color: var(--text-strong); font-size: 0.86rem; }
header > span, .evidence-pagination > span { color: var(--text-soft); font-size: 0.72rem; font-variant-numeric: tabular-nums; }
.evidence-toolbar { display: flex; align-items: center; flex-wrap: wrap; gap: 0.7rem; margin-bottom: 0.5rem; }
.evidence-toolbar > .n-input { width: min(100%, 18rem); margin-right: auto; }
.evidence-toolbar :deep(.n-radio-group) { display: flex; flex-wrap: wrap; height: auto; row-gap: 0.35rem; font-variant-numeric: tabular-nums; }
:deep(.evidence-gene) { display: grid; gap: 0.15rem; overflow-wrap: anywhere; }
:deep(.evidence-gene strong) { color: var(--text-strong); font-size: 0.8rem; }
:deep(.evidence-gene code) { color: var(--text-soft); font-size: 0.68rem; }
:deep(.evidence-values) { font-variant-numeric: tabular-nums; }
:deep(.evidence-status-help), :deep(.evidence-reason-help) { vertical-align: middle; cursor: help; border-radius: var(--radius-control-small); }
:deep(.evidence-reason-help) { font-size: inherit; text-align: left; white-space: normal; height: auto; }
:deep(.evidence-reason-help .n-button__content) { white-space: normal; border-bottom: 1px dotted var(--text-soft); }
:deep(.evidence-status-help:focus-visible), :deep(.evidence-reason-help:focus-visible) { outline: 2px solid var(--accent); outline-offset: 3px; }
.evidence-pagination { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 0.7rem; margin-top: 0.8rem; }
.evidence-pagination :deep(.n-pagination) { flex-wrap: wrap; gap: 0.35rem; }
@media (max-width: 680px) {
  .evidence-toolbar > .n-input { width: 100%; }
}
</style>
