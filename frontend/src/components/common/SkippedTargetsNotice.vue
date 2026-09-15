<script setup lang="ts">
import type { DeepReadonly } from 'vue'
import { computed } from 'vue'
import { NAlert, NCollapse, NCollapseItem, NDataTable } from 'naive-ui'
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
  <NAlert
    v-if="props.targets.length"
    type="warning"
    :bordered="false"
    :title="t(props.planned ? 'design.skipped.planned' : 'design.skipped.completed', { count: props.targets.length })"
  >
    <p>{{ t('design.skipped.description') }}</p>
    <NCollapse>
      <NCollapseItem :title="t('design.skipped.details')">
        <NDataTable
          size="small"
          :bordered="false"
          :columns="columns"
          :data="[...props.targets]"
          :pagination="{ pageSize: 10 }"
          :row-key="(target: Target) => target.gene_id"
          :scroll-x="560"
        />
      </NCollapseItem>
    </NCollapse>
  </NAlert>
</template>
