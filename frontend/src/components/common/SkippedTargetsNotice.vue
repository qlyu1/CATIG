<script setup lang="ts">
import type { DeepReadonly } from 'vue'
import { computed } from 'vue'
import { NDataTable, NTag } from 'naive-ui'
import type { DataTableColumns } from 'naive-ui'
import { useI18n } from 'vue-i18n'
import type { SkippedTarget } from '@/types/design'

type Target = DeepReadonly<SkippedTarget>
const props = defineProps<{ targets: readonly Target[]; planned?: boolean }>()
const { t, te } = useI18n()
const columns = computed<DataTableColumns<Target>>(() => [
  { key: 'gene_symbol', title: t('design.strategy.evidenceColumns.gene'), width: 130 },
  { key: 'gene_id', title: 'Ensembl ID', width: 180 },
  { key: 'issue_code', title: t('design.strategy.evidenceColumns.reason'), render: target => {
    const key = `design.strategy.findings.${target.issue_code}.title`
    return te(key) ? t(key) : target.issue_code
  } },
])
</script>

<template>
  <section
    v-if="props.targets.length"
    class="skipped-targets"
  >
    <header class="skipped-targets__header">
      <NTag
        type="warning"
        size="small"
        :bordered="false"
      >
        {{ t(props.planned ? 'design.skipped.planned' : 'design.skipped.completed', { count: props.targets.length }) }}
      </NTag>
      <p>{{ t('design.skipped.reviewHelp') }}</p>
    </header>
    <NDataTable
      size="small"
      :bordered="false"
      :columns="columns"
      :data="[...props.targets]"
      :pagination="props.targets.length > 10 ? { pageSize: 10 } : false"
      :row-key="(target: Target) => target.gene_id"
      :scroll-x="560"
    />
  </section>
</template>

<style scoped>
.skipped-targets { margin-top: 1rem; padding-top: 1rem; border-top: 1px solid var(--border-subtle); }
.skipped-targets__header { display: flex; align-items: center; flex-wrap: wrap; gap: 0.5rem 0.75rem; margin-bottom: 0.75rem; }
.skipped-targets__header p { margin: 0; color: var(--text-muted); font-size: 0.75rem; line-height: 1.5; }
.skipped-targets :deep(.n-data-table) { font-size: 0.78rem; }
</style>
