<script setup lang="ts">
import { computed, h, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { Download, Search } from '@vicons/tabler'
import { NAlert, NButton, NDataTable, NDrawer, NDrawerContent, NDropdown, NIcon, NInput, NModal, NPagination, NSelect, NTabPane, NTabs, NTag } from 'naive-ui'
import type { DataTableColumns } from 'naive-ui'
import type { DesignTaskSnapshot, GeneResultRow, QcDocument, ResultGeneStatus, ResultOverview } from '@/services/tasks'
import { useResultBrowser } from '@/composables/useResultBrowser'
import EvidenceSourceTag from '@/components/common/EvidenceSourceTag.vue'
import TaskQcPanel from './TaskQcPanel.vue'
import TaskResultOverview from './TaskResultOverview.vue'
import TaskGeneDetail from './TaskGeneDetail.vue'
import TaskResultConfiguration from './TaskResultConfiguration.vue'

const props = defineProps<{
  task: DesignTaskSnapshot; result: ResultOverview; qc: QcDocument; accessToken: string
  downloadingArchive: boolean; archiveErrorCode: string | null
  publicExample?: boolean
}>()
const emit = defineEmits<{ downloadArchive: [] }>()
const { t, te } = useI18n()
const browser = useResultBrowser(() => ({ taskId: props.result.task_id, token: props.accessToken, publicExample: props.publicExample }))
const activeTab = ref('results')
function showGenes(status: ResultGeneStatus) {
  browser.showGenes(status)
  activeTab.value = 'results'
}
const statusOptions = computed(() => ['all', 'designed', 'partial', 'failed', 'skipped'].map(value => ({ value, label: t(`resultBrowser.statuses.${value}`) })))
const exportOptions = computed(() => [
  { key: 'genes', label: t('resultBrowser.exportGenes') },
  { key: 'guides', label: t('resultBrowser.exportGuides') },
  { key: 'backups', label: t('resultBrowser.exportBackups') },
  { key: 'divider', type: 'divider' },
  { key: 'archive', label: t(props.publicExample ? 'examples.archive' : 'resultBrowser.archive') },
])
function exportSelection(key: string) {
  if (key === 'archive') emit('downloadArchive')
  else void browser.download(key === 'genes' ? 'genes' : 'guides', key === 'backups')
}
function reason(row: GeneResultRow) {
  if (row.reason) {
    const keys = [`design.strategy.findings.${row.reason}.title`, `resultBrowser.reasons.${row.reason}`]
    const key = keys.find(key => te(key))
    return key ? t(key) : row.reason
  }
  if (row.fallback_reason) {
    const key = `design.strategy.fallbackReasons.${row.fallback_reason}`
    return t('tss.fallbackUsed', { reason: te(key) ? t(key) : row.fallback_reason })
  }
  return '—'
}
const columns = computed<DataTableColumns<GeneResultRow>>(() => [
  { key: 'gene', title: t('resultBrowser.gene'), width: 170, fixed: 'left', render: row => h('div', { class: 'result-gene' }, [
    h(NButton, { text: true, type: 'primary', loading: browser.detailLoading.value && browser.activeGene.value?.gene_id === row.gene_id,
      onClick: () => browser.openGene(row), 'aria-label': `${t('resultBrowser.detail')}: ${row.gene_symbol}` }, { default: () => row.gene_symbol }),
    h('code', row.gene_id),
  ]) },
  { key: 'status', title: t('resultBrowser.status'), width: 116, render: row => h(NTag, {
    size: 'small', bordered: false, type: row.status === 'designed' ? 'success' : row.status === 'failed' ? 'error' : 'warning',
  }, { default: () => t(`resultBrowser.statuses.${row.status}`) }) },
  { key: 'selected_guide_count', title: t('resultBrowser.guideCount'), width: 110, render: row => h('span', { class: 'result-number' }, `${row.selected_guide_count} / ${props.result.guides_per_gene}`) },
  { key: 'spacer_20nt', title: t('resultBrowser.firstGuide'), width: 224, render: row => h('code', { class: 'result-sequence' }, row.spacer_20nt ?? '—') },
  { key: 'pam', title: 'PAM', width: 68, render: row => h('code', row.pam ?? '—') },
  { key: 'cfd_specificity_score', title: t('resultBrowser.specificity'), width: 120, render: row => h('span', { class: 'result-number' }, row.cfd_specificity_score?.toFixed(2) ?? '—') },
  { key: 'source', title: t('resultBrowser.source'), width: 160, render: row => row.source ? h(EvidenceSourceTag, { source: row.source }) : '—' },
  { key: 'reason', title: t('resultBrowser.reason'), minWidth: 230,
    ellipsis: { tooltip: { contentStyle: { maxWidth: 'min(28rem, calc(100vw - 2rem))', whiteSpace: 'normal', overflowWrap: 'anywhere', textWrap: 'pretty' } } }, render: reason },
])
</script>

<template>
  <section
    id="task-results"
    class="results-panel"
  >
    <NAlert
      v-if="browser.exportError.value || archiveErrorCode"
      type="error"
      :bordered="false"
      class="export-error"
    >
      {{ t('resultBrowser.exportError', { code: browser.exportError.value || archiveErrorCode }) }}
    </NAlert>
    <NTabs
      v-model:value="activeTab"
      type="line"
      size="medium"
      class="result-tabs"
    >
      <template #suffix>
        <NDropdown
          :options="exportOptions"
          trigger="click"
          @select="exportSelection"
        >
          <NButton
            type="primary"
            size="small"
            :title="t('resultBrowser.exportScope')"
            :loading="browser.exporting.value || downloadingArchive"
            :disabled="browser.exporting.value || downloadingArchive"
          >
            <template #icon>
              <NIcon :component="Download" />
            </template>
            {{ t('resultBrowser.export') }}
          </NButton>
        </NDropdown>
      </template>
      <NTabPane
        name="results"
        :tab="t('resultBrowser.genes')"
        display-directive="show"
      >
        <TaskResultOverview :result="result" />
        <div class="result-toolbar">
          <NInput
            v-model:value="browser.query.value"
            clearable
            :placeholder="t('resultBrowser.search')"
            :aria-label="t('resultBrowser.search')"
            class="result-search"
          >
            <template #prefix>
              <NIcon :component="Search" />
            </template>
          </NInput>
          <NSelect
            v-model:value="browser.status.value"
            :options="statusOptions"
            :aria-label="t('resultBrowser.filter')"
            class="result-filter"
          />
          <span
            class="result-total"
            aria-live="polite"
          >{{ t('resultBrowser.total', { count: browser.data.value?.total ?? 0 }) }}</span>
        </div>
        <NAlert
          v-if="browser.error.value"
          type="error"
          :bordered="false"
          class="list-error"
        >
          {{ t('resultBrowser.loadError', { code: browser.error.value }) }}
          <div class="error-action">
            <NButton
              size="small"
              @click="browser.load"
            >
              {{ t('resultBrowser.retry') }}
            </NButton>
          </div>
        </NAlert>
        <NDataTable
          :columns="columns"
          :data="browser.data.value?.items ?? []"
          :loading="browser.loading.value"
          :row-key="(row: GeneResultRow) => row.gene_id"
          :scroll-x="1198"
          :bordered="false"
          size="small"
          class="gene-results-table"
        >
          <template #empty>
            <div class="result-empty">
              <span>{{ t('resultBrowser.empty') }}</span><NButton
                text
                type="primary"
                @click="browser.resetFilters"
              >
                {{ t('resultBrowser.reset') }}
              </NButton>
            </div>
          </template>
        </NDataTable>
        <footer class="result-pagination">
          <span>{{ t('resultBrowser.firstGuideHelp') }}</span>
          <NPagination
            v-model:page="browser.page.value"
            v-model:page-size="browser.pageSize.value"
            :item-count="browser.data.value?.total ?? 0"
            :page-sizes="[20, 50, 100]"
            :page-slot="5"
            show-size-picker
            size="small"
            :disabled="browser.loading.value"
          />
        </footer>
      </NTabPane>
      <NTabPane
        name="qc"
        :tab="t('resultBrowser.qc')"
        display-directive="show:lazy"
      >
        <TaskQcPanel
          :qc="qc"
          :result="result"
          @show-genes="showGenes"
        />
      </NTabPane>
      <NTabPane
        name="configuration"
        :tab="t('task.configurationTab')"
        display-directive="show:lazy"
      >
        <TaskResultConfiguration
          :task="task"
          :result="result"
        />
      </NTabPane>
    </NTabs>
    <NModal
      :show="!!browser.emptyGene.value"
      preset="dialog"
      type="warning"
      :title="browser.emptyGene.value?.gene_symbol ?? ''"
      :positive-text="t('common.close')"
      :style="{ width: 'min(28rem, calc(100vw - 2rem))' }"
      @positive-click="browser.closeDetail"
      @update:show="show => { if (!show) browser.closeDetail() }"
    >
      <div
        v-if="browser.emptyGene.value"
        class="gene-empty-notice"
      >
        <code>{{ browser.emptyGene.value.gene_id }}</code>
        <p>{{ browser.emptyGene.value.reason ? reason(browser.emptyGene.value) : t('resultBrowser.noCandidateDetails') }}</p>
      </div>
    </NModal>
    <NDrawer
      :show="!!browser.activeGene.value && !browser.detailLoading.value"
      :width="'min(1200px, 100vw)'"
      placement="right"
      @update:show="show => { if (!show) browser.closeDetail() }"
    >
      <NDrawerContent
        closable
        :native-scrollbar="false"
      >
        <template #header>
          <div class="gene-detail-title">
            <strong>{{ browser.activeGene.value?.gene_symbol }}</strong>
            <div class="gene-detail-identifiers">
              <code>{{ browser.activeGene.value?.gene_id }}</code>
              <span
                v-if="browser.activeGene.value?.input_id"
                class="gene-input"
              >
                {{ t('resultBrowser.input') }}: {{ browser.activeGene.value.input_id }}
              </span>
            </div>
          </div>
        </template>
        <div
          v-if="browser.activeGene.value"
          class="gene-detail-body"
        >
          <NAlert
            v-if="browser.detailError.value"
            type="error"
            :bordered="false"
          >
            {{ t('resultBrowser.loadError', { code: browser.detailError.value }) }}
            <div class="error-action">
              <NButton @click="browser.openGene(browser.activeGene.value!)">
                {{ t('resultBrowser.retry') }}
              </NButton>
            </div>
          </NAlert>
          <template v-else-if="browser.detail.value">
            <TaskGeneDetail
              :gene="browser.detail.value"
              :quota="result.guides_per_gene"
            />
          </template>
        </div>
      </NDrawerContent>
    </NDrawer>
  </section>
</template>

<style scoped>
.results-panel { min-width: 0; padding: 0.75rem 1.5rem 1.5rem; border: 1px solid var(--border-subtle); border-radius: var(--radius-panel); background: var(--surface-raised); }
.export-error { margin-bottom: 1rem; }
.result-tabs :deep(.n-tabs-nav) { min-height: 2.8rem; }
.result-tabs :deep(.n-tabs-nav__suffix) { padding-left: 0.75rem; }
.result-toolbar { display: flex; align-items: center; flex-wrap: wrap; gap: var(--gap-controls); padding-block: 0.75rem 1rem; }
.result-search { width: min(26rem, 100%); }
.result-filter { width: 10rem; }
.result-total { margin-inline-start: auto; color: var(--text-soft); font-size: 0.75rem; font-variant-numeric: tabular-nums; }
.list-error { margin-bottom: 0.75rem; }
.error-action { margin-top: 0.6rem; }
.gene-results-table { border: 1px solid var(--border-subtle); border-radius: var(--radius-card); overflow: hidden; }
:deep(.result-gene) { display: grid; gap: 0.1rem; justify-items: start; }
:deep(.result-gene .n-button) { font-size: 0.8rem; font-weight: 600; max-width: 100%; }
:deep(.result-gene code) { font-size: var(--font-size-caption); color: var(--text-muted); }
:deep(.result-sequence) { font-size: var(--font-size-caption); white-space: nowrap; }
:deep(.result-number) { font-variant-numeric: tabular-nums; }
:deep(.n-data-table-th) { font-size: var(--font-size-caption); }
:deep(.n-data-table-td) { font-size: var(--font-size-dense); }
.result-empty { display: grid; gap: 0.65rem; justify-items: center; padding: 1.5rem; }
.result-pagination { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: var(--gap-controls); margin-top: 1rem; }
.result-pagination > span { color: var(--text-muted); font-size: var(--font-size-caption); max-width: 35rem; text-wrap: pretty; }
.result-pagination :deep(.n-pagination) { flex-wrap: wrap; gap: 0.3rem; }
.gene-detail-title { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0.25rem 1rem; padding-inline-end: 1.5rem; }
.gene-detail-identifiers { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0.25rem 1rem; }
.gene-detail-title strong { font-size: 1rem; text-wrap: balance; }
.gene-detail-title code, .gene-input { color: var(--text-muted); font-size: 0.74rem; overflow-wrap: anywhere; }
.gene-detail-body { display: grid; gap: 1rem; min-width: 0; }
.gene-input { margin: 0; }
.gene-empty-notice { display: grid; gap: 0.65rem; }
.gene-empty-notice code { color: var(--text-muted); font-size: 0.75rem; overflow-wrap: anywhere; }
.gene-empty-notice p { margin: 0; line-height: 1.6; overflow-wrap: anywhere; text-wrap: pretty; }
@media (max-width: 640px) {
  .results-panel { padding: 0.5rem 0.75rem 1rem; border-radius: var(--radius-card); }
  .result-tabs :deep(.n-tabs-nav) { flex-wrap: wrap; gap: 0.35rem; }
  .result-tabs :deep(.n-tabs-nav-scroll-wrapper) { flex-basis: 100%; }
  .result-tabs :deep(.n-tabs-nav__suffix) { margin-left: auto; padding-block: 0.3rem; }
  .result-search { width: 100%; }
  .result-filter { width: min(60%, 12rem); }
  .result-pagination { align-items: flex-start; }
}
</style>
