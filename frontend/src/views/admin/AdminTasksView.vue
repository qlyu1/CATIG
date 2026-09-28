<script setup lang="ts">
import { useDebounceFn, useMediaQuery } from '@vueuse/core'
import { NButton, NEmpty, NInput, NModal, NPagination, NSelect, useMessage } from 'naive-ui'
import { computed, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import AdminPageHeader from '@/components/admin/AdminPageHeader.vue'
import AdminStatePanel from '@/components/admin/AdminStatePanel.vue'
import AdminTaskTable from '@/components/admin/AdminTaskTable.vue'
import { useAdminApiError } from '@/composables/useAdminApiError'
import {
  cancelAdminTask,
  getAdminTasks,
  retryAdminTask,
  setAdminTaskExample,
  type AdminTask,
  type AdminTaskList,
} from '@/services/admin'

const { t } = useI18n()
const message = useMessage()
const { capture } = useAdminApiError()
const result = ref<AdminTaskList | null>(null)
const loading = ref(true)
const errorCode = ref<string | null>(null)
const page = ref(1)
const pageSize = ref(25)
const status = ref<string | null>(null)
const exampleFilter = ref<'all' | 'example' | 'normal'>('all')
const exampleTask = ref<AdminTask | null>(null)
const savingExample = ref(false)
const exampleError = ref('')
const exampleOptions = computed(() => (['all', 'example', 'normal'] as const).map(value => ({
  value, label: t(`admin.tasks.exampleFilters.${value}`),
})))
const query = ref('')
const cancellingTaskId = ref<string | null>(null)
const retryingTaskId = ref<string | null>(null)
const compactPagination = useMediaQuery('(max-width: 600px)')

const pageSizeOptions = computed(() => [25, 50, 100].map(value => ({
  value,
  label: t('admin.tasks.perPage', { count: value }),
})))
const paginationSummary = computed(() => {
  const data = result.value
  if (!data || data.items.length === 0) return t('admin.tasks.totalCount', { total: data?.total ?? 0 })
  const start = (data.page - 1) * data.page_size + 1
  return t('admin.tasks.paginationSummary', {
    start,
    end: Math.min(start + data.items.length - 1, data.total),
    total: data.total,
  })
})

const statusOptions = computed(() => [
  { label: t('admin.tasks.allStatuses'), value: '' },
  ...(['queued', 'running', 'cancelling', 'completed', 'failed', 'cancelled', 'interrupted'] as const).map(
    (value) => ({ label: t(`task.status.${value}`), value }),
  ),
])

async function load(): Promise<void> {
  loading.value = true
  errorCode.value = null
  try {
    const parameters: Parameters<typeof getAdminTasks>[0] = {
      page: page.value,
      pageSize: pageSize.value,
    }
    if (status.value) parameters.status = status.value
    if (query.value.trim()) parameters.query = query.value.trim()
    if (exampleFilter.value !== 'all') parameters.isExample = exampleFilter.value === 'example'
    result.value = await getAdminTasks(parameters)
    const lastPage = Math.max(1, Math.ceil(result.value.total / pageSize.value))
    if (page.value > lastPage) page.value = lastPage
  } catch (error) {
    errorCode.value = await capture(error)
  } finally {
    loading.value = false
  }
}

const runSearch = useDebounceFn(() => {
  page.value = 1
  void load()
}, 350)

async function cancelTask(task: AdminTask): Promise<void> {
  cancellingTaskId.value = task.id
  try {
    const updated = await cancelAdminTask(task.id)
    if (result.value) {
      result.value.items = result.value.items.map((item) => (item.id === updated.id ? updated : item))
    }
    message.success(t('admin.tasks.cancelledMessage'))
  } catch (error) {
    message.error(t('admin.common.actionError', { code: await capture(error) }))
  } finally {
    cancellingTaskId.value = null
  }
}

async function retryTask(task: AdminTask): Promise<void> {
  retryingTaskId.value = task.id
  try {
    const updated = await retryAdminTask(task.id)
    if (result.value) {
      result.value.items = result.value.items.map((item) => (item.id === updated.id ? updated : item))
    }
    message.success(t('admin.tasks.retriedMessage'))
  } catch (error) {
    message.error(t('admin.common.actionError', { code: await capture(error) }))
  } finally {
    retryingTaskId.value = null
  }
}

watch([page, pageSize], load)
watch([status, exampleFilter], () => {
  if (page.value === 1) void load()
  else page.value = 1
})
watch(query, runSearch)
onMounted(load)

function confirmExample(task: AdminTask) {
  exampleError.value = ''
  exampleTask.value = task
}
async function saveExample() {
  if (!exampleTask.value || savingExample.value) return false
  savingExample.value = true
  exampleError.value = ''
  try {
    await setAdminTaskExample(exampleTask.value.id, !exampleTask.value.is_example)
    exampleTask.value = null
    message.success(t('admin.tasks.exampleSaved'))
    await load()
  } catch (error) {
    const code = await capture(error)
    exampleError.value = code === 'EXAMPLE_NOT_READY' ? t('admin.tasks.exampleNotReady') : t('admin.common.actionError', { code })
  } finally {
    savingExample.value = false
  }
  return false
}
</script>

<template>
  <section class="admin-page admin-page--tasks">
    <AdminPageHeader
      :title="t('admin.tasks.title')"
      :description="t('admin.tasks.description')"
    >
      <template #actions>
        <NButton
          size="small"
          :loading="loading"
          @click="load"
        >
          {{ t('admin.common.refresh') }}
        </NButton>
      </template>
    </AdminPageHeader>

    <div class="admin-panel task-panel">
      <div class="task-filters">
        <NInput
          v-model:value="query"
          clearable
          :placeholder="t('admin.tasks.searchPlaceholder')"
          :aria-label="t('admin.tasks.searchLabel')"
        />
        <NSelect
          v-model:value="status"
          clearable
          :options="statusOptions"
          :placeholder="t('admin.tasks.allStatuses')"
          :aria-label="t('admin.tasks.statusFilter')"
        />
        <NSelect
          v-model:value="exampleFilter"
          :options="exampleOptions"
          :aria-label="t('admin.tasks.exampleFilter')"
        />
      </div>

      <div class="task-results">
        <AdminStatePanel
          :loading="loading"
          :error-code="errorCode"
          @retry="load"
        >
          <template v-if="result">
            <NEmpty
              v-if="result.items.length === 0"
              class="admin-empty"
              :description="t('admin.tasks.empty')"
            />
            <AdminTaskTable
              v-else
              manage-examples
              :tasks="result.items"
              :cancelling-task-id="cancellingTaskId"
              :retrying-task-id="retryingTaskId"
              @cancel="cancelTask"
              @retry="retryTask"
              @example="confirmExample"
            />
          </template>
        </AdminStatePanel>
      </div>
      <div
        v-if="!loading && !errorCode && result"
        class="admin-pagination"
      >
        <span
          class="task-pagination-summary"
          role="status"
        >{{ paginationSummary }}</span>
        <NPagination
          v-if="result.total > 0"
          v-model:page="page"
          v-model:page-size="pageSize"
          show-size-picker
          :show-quick-jumper="!compactPagination"
          :page-slot="compactPagination ? 3 : 5"
          :page-sizes="pageSizeOptions"
          :item-count="result.total"
          @update:page-size="page = 1"
        >
          <template #goto>
            {{ t('admin.tasks.goToPage') }}
          </template>
        </NPagination>
      </div>
    </div>
    <NModal
      :show="!!exampleTask"
      preset="dialog"
      type="warning"
      :title="t(exampleTask?.is_example ? 'admin.tasks.unpublishExample' : 'admin.tasks.publishExample')"
      :positive-text="t(exampleTask?.is_example ? 'admin.tasks.unpublishExample' : 'admin.tasks.publishExample')"
      :negative-text="t('admin.tasks.cancelAction')"
      :loading="savingExample"
      :mask-closable="!savingExample"
      :close-on-esc="!savingExample"
      :closable="!savingExample"
      :negative-button-props="{ disabled: savingExample }"
      @positive-click="saveExample"
      @negative-click="exampleTask = null"
      @update:show="show => { if (!show && !savingExample) exampleTask = null }"
    >
      <p>{{ exampleTask?.project_name }}</p>
      <p>{{ t(exampleTask?.is_example ? 'admin.tasks.unpublishPrompt' : 'admin.tasks.publishPrompt') }}</p>
      <p
        v-if="exampleError"
        class="example-error"
        role="alert"
      >
        {{ exampleError }}
      </p>
    </NModal>
  </section>
</template>

<style scoped>
.admin-page--tasks { min-height: 0; grid-template-rows: auto minmax(0, 1fr); }
.task-panel { display: flex; flex-direction: column; min-height: 0; overflow: hidden; }
.task-filters, .admin-pagination { flex-shrink: 0; }
.admin-pagination { align-items: center; }
.task-pagination-summary { margin-right: auto; color: var(--text-muted); font-size: var(--font-size-caption); font-variant-numeric: tabular-nums; }
.task-results { display: flex; flex: 1; flex-direction: column; min-height: 0; overflow: auto; }
.task-results :deep(.admin-table-wrap) { flex: 1; min-height: 0; overflow: auto; }
.task-results :deep(.admin-table th) { position: sticky; top: 0; z-index: 1; box-shadow: inset 0 -1px var(--border-subtle); }
.task-results :deep(.admin-state), .task-results :deep(.admin-empty) { flex: 1; }
.task-filters { display: grid; grid-template-columns: minmax(0, 1fr) minmax(8rem, 12rem) minmax(8rem, 11rem); gap: var(--gap-controls); padding: 1rem; border-bottom: 1px solid var(--border-subtle); }
.example-error { color: #b42318; }

@media (max-width: 820px) {
  .admin-page--tasks { grid-template-rows: auto auto; align-content: start; }
  .task-panel { min-height: auto; }
  .task-results { flex: none; height: 50dvh; min-height: 22rem; }
}

@media (max-width: 600px) {
  .task-filters { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .task-filters > :first-child { grid-column: 1 / -1; }
}

@media (min-width: 1680px) {
  .task-filters { grid-template-columns: minmax(20rem, 32rem) 13rem 12rem; }
}
</style>
