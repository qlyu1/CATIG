<script setup lang="ts">
import { useDebounceFn } from '@vueuse/core'
import { NButton, NEmpty, NInput, NPagination, NSelect, useMessage } from 'naive-ui'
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
const query = ref('')
const cancellingTaskId = ref<string | null>(null)
const retryingTaskId = ref<string | null>(null)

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
    result.value = await getAdminTasks(parameters)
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
watch(status, () => {
  if (page.value === 1) void load()
  else page.value = 1
})
watch(query, runSearch)
onMounted(load)
</script>

<template>
  <section class="admin-page">
    <AdminPageHeader
      :eyebrow="t('admin.tasks.eyebrow')"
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

    <div class="task-filters admin-panel">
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
    </div>

    <div class="admin-panel">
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
            :tasks="result.items"
            :cancelling-task-id="cancellingTaskId"
            :retrying-task-id="retryingTaskId"
            @cancel="cancelTask"
            @retry="retryTask"
          />
          <div
            v-if="result.total > 0"
            class="admin-pagination"
          >
            <NPagination
              v-model:page="page"
              v-model:page-size="pageSize"
              show-size-picker
              :page-sizes="[25, 50, 100]"
              :item-count="result.total"
            />
          </div>
        </template>
      </AdminStatePanel>
    </div>
  </section>
</template>

<style scoped>
.task-filters { display: grid; grid-template-columns: minmax(14rem, 1fr) 12rem; gap: var(--gap-controls); padding: 0.75rem; }

@media (max-width: 600px) {
  .task-filters { grid-template-columns: 1fr; }
}

@media (min-width: 1680px) {
  .task-filters { grid-template-columns: minmax(20rem, 36rem) 13rem; justify-content: start; padding: 0.85rem; }
}
</style>
