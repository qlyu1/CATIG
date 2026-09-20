<script setup lang="ts">
import { LayoutGrid, Plus, Search, Table, Trash } from '@vicons/tabler'
import { useMediaQuery, useStorage } from '@vueuse/core'
import { NAlert, NButton, NEmpty, NIcon, NInput, NModal, NPagination, NRadioButton, NRadioGroup, NSelect, NSkeleton, NTooltip } from 'naive-ui'
import { computed, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import TaskHistoryCollection from '@/components/tasks/TaskHistoryCollection.vue'
import { useLocalTaskHistory } from '@/composables/useLocalTaskHistory'
import type { DesignTaskSnapshot } from '@/services/tasks'

const { t } = useI18n()
const history = useLocalTaskHistory()
const compact = useMediaQuery('(max-width: 680px)')
const viewPreference = useStorage<string>('vivo-sgrna:history-view', '')
const view = computed<'table' | 'cards'>({
  get: () => viewPreference.value === 'table' || viewPreference.value === 'cards'
    ? viewPreference.value : compact.value ? 'cards' : 'table',
  set: value => { viewPreference.value = value },
})
const search = ref('')
const status = ref<DesignTaskSnapshot['status'] | null>(null)
const page = ref(1)
const pageSize = ref(12)
const statusOptions = computed(() => [
  { label: t('history.allStatuses'), value: 'all' },
  ...(['queued', 'running', 'cancelling', 'completed', 'failed', 'cancelled', 'interrupted'] as const)
    .map(value => ({ label: t(`task.status.${value}`), value })),
])
const filteredTasks = computed(() => {
  const query = search.value.trim().toLocaleLowerCase()
  return history.items.value.map(item => item.snapshot).filter(task =>
    (!status.value || task.status === status.value)
    && (!query || `${task.project_name} ${task.id}`.toLocaleLowerCase().includes(query)),
  )
})
const pageCount = computed(() => Math.max(1, Math.ceil(filteredTasks.value.length / pageSize.value)))
const visibleTasks = computed(() => filteredTasks.value.slice((page.value - 1) * pageSize.value, page.value * pageSize.value))
watch([search, status, pageSize], () => { page.value = 1 })
watch(pageCount, count => { page.value = Math.min(page.value, count) })

function resetFilters() {
  search.value = ''
  status.value = null
}

const deletionTarget = ref<DesignTaskSnapshot | null>(null)
const localRemovalOnly = computed(() => ['TASK_NOT_FOUND', 'TASK_ACCESS_REQUIRED'].includes(history.deletionErrorCode.value ?? ''))
const deletionError = computed(() => {
  const code = history.deletionErrorCode.value
  const known = ['TASK_NOT_FOUND', 'TASK_ACCESS_REQUIRED', 'TASK_NOT_DELETABLE', 'LOCAL_TASK_REMOVE_FAILED']
  return code ? t(known.includes(code) ? `history.deleteErrors.${code}` : 'history.deleteFailed') : ''
})

function requestDeletion(task: DesignTaskSnapshot) {
  history.deletionErrorCode.value = null
  deletionTarget.value = task
}

async function confirmDeletion() {
  if (!deletionTarget.value) return false
  const removed = await history.remove(deletionTarget.value.id, localRemovalOnly.value)
  if (removed) deletionTarget.value = null
  return removed
}

onMounted(() => history.load())
</script>

<template>
  <div class="history-page page-width">
    <header class="history-heading">
      <h1>{{ t('history.title') }}</h1>
      <RouterLink :to="{ name: 'design' }">
        <NButton type="primary">
          <template #icon>
            <NIcon :component="Plus" />
          </template>
          {{ t('history.newDesign') }}
        </NButton>
      </RouterLink>
      <p>{{ t('history.description') }}</p>
    </header>

    <NAlert
      v-if="history.errorCode.value"
      type="error"
      class="history-error"
    >
      <p>{{ t('history.loadError') }}</p>
      <NButton
        size="small"
        @click="history.load"
      >
        {{ t('history.retry') }}
      </NButton>
    </NAlert>

    <div
      v-else-if="history.loading.value"
      class="history-loading"
      role="status"
      :aria-label="t('history.loading')"
      aria-busy="true"
    >
      <NSkeleton
        v-for="index in 3"
        :key="index"
        height="96px"
        :sharp="false"
      />
    </div>

    <NEmpty
      v-else-if="history.items.value.length === 0"
      class="history-empty"
      :description="t('history.emptyDescription')"
    >
      <template #extra>
        <div class="empty-actions">
          <RouterLink :to="{ name: 'design' }">
            <NButton type="primary">
              {{ t('history.newDesign') }}
            </NButton>
          </RouterLink>
        </div>
      </template>
    </NEmpty>

    <section
      v-else
      class="history-results"
      :aria-label="t('history.title')"
    >
      <div class="history-toolbar">
        <div class="history-filters">
          <NInput
            v-model:value="search"
            clearable
            :placeholder="t('history.searchPlaceholder')"
            :aria-label="t('history.searchPlaceholder')"
          >
            <template #prefix>
              <NIcon :component="Search" />
            </template>
          </NInput>
          <NSelect
            class="history-status-filter"
            :value="status ?? 'all'"
            :options="statusOptions"
            :aria-label="t('history.columns.status')"
            @update:value="value => { status = value === 'all' ? null : value }"
          />
        </div>
        <NRadioGroup
          v-model:value="view"
          size="small"
          :aria-label="t('history.viewLabel')"
        >
          <NRadioButton
            value="table"
            data-view="table"
          >
            <span class="view-option"><NIcon :component="Table" />{{ t('history.tableView') }}</span>
          </NRadioButton>
          <NRadioButton
            value="cards"
            data-view="cards"
          >
            <span class="view-option"><NIcon :component="LayoutGrid" />{{ t('history.cardView') }}</span>
          </NRadioButton>
        </NRadioGroup>
      </div>

      <NEmpty
        v-if="!filteredTasks.length"
        class="history-empty"
        :description="t('history.noMatches')"
      >
        <template #extra>
          <NButton @click="resetFilters">
            {{ t('history.clearFilters') }}
          </NButton>
        </template>
      </NEmpty>
      <TaskHistoryCollection
        v-else
        :tasks="visibleTasks"
        :view="view"
      >
        <template #actions="{ task }">
          <div class="task-actions">
            <RouterLink :to="{ name: 'task-workspace', params: { taskId: task.id } }">
              <NButton
                size="small"
                secondary
                type="primary"
                :aria-label="t('history.viewTaskNamed', { name: task.project_name })"
              >
                {{ t('history.openTask') }}
              </NButton>
            </RouterLink>
            <NTooltip>
              <template #trigger>
                <NButton
                  class="task-delete"
                  quaternary
                  circle
                  size="small"
                  type="error"
                  :disabled="history.deletingTaskId.value !== null"
                  :aria-label="t('history.deleteTaskNamed', { name: task.project_name })"
                  @click="requestDeletion(task)"
                >
                  <template #icon>
                    <NIcon :component="Trash" />
                  </template>
                </NButton>
              </template>
              {{ t('history.deleteTask') }}
            </NTooltip>
          </div>
        </template>
      </TaskHistoryCollection>
      <div
        v-if="filteredTasks.length"
        class="history-pagination"
      >
        <NPagination
          v-model:page="page"
          v-model:page-size="pageSize"
          :page-count="pageCount"
          :page-sizes="[12, 24, 48]"
          show-size-picker
          :simple="compact"
          :page-slot="compact ? 5 : 7"
        >
          <template #prefix>
            <span
              class="history-result-count"
              role="status"
              aria-live="polite"
            >
              {{ t('history.resultCount', { count: filteredTasks.length, total: history.items.value.length }) }}
            </span>
          </template>
        </NPagination>
      </div>
    </section>

    <NModal
      :show="deletionTarget !== null"
      preset="dialog"
      role="alertdialog"
      type="warning"
      :title="t('history.deleteTask')"
      :positive-text="t(localRemovalOnly ? 'history.removeLocal' : 'history.confirmDelete')"
      :negative-text="t('history.keepTask')"
      :positive-button-props="{ type: 'error', loading: history.deletingTaskId.value !== null }"
      :negative-button-props="{ disabled: history.deletingTaskId.value !== null }"
      :closable="history.deletingTaskId.value === null"
      :mask-closable="history.deletingTaskId.value === null"
      :close-on-esc="history.deletingTaskId.value === null"
      @positive-click="confirmDeletion"
      @update:show="shown => { if (!shown && !history.deletingTaskId.value) deletionTarget = null }"
    >
      <p class="delete-task-name">
        {{ deletionTarget?.project_name }}
      </p>
      <p>{{ t(localRemovalOnly ? 'history.localRemovalNotice' : 'history.deleteWarning') }}</p>
      <NAlert
        v-if="deletionError"
        type="error"
        :bordered="false"
      >
        {{ deletionError }}
      </NAlert>
    </NModal>
  </div>
</template>

<style scoped>
.history-page { padding-block: 2.5rem 3rem; }
.history-heading { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: center; gap: 0.65rem 1rem; margin-bottom: 1.75rem; }
.history-heading h1 { margin: 0; color: var(--text-strong); font-size: clamp(1.5rem, 2.1vw, 1.9rem); font-weight: 650; line-height: 1.4; }
.history-heading p { grid-column: 1 / -1; margin: 0; color: var(--text-muted); font-size: 0.875rem; line-height: 1.75; }
.history-heading > a { justify-self: end; }
.history-heading a, .empty-actions a, .task-actions a { text-decoration: none; }
.task-actions { display: flex; align-items: center; justify-content: flex-end; gap: 0.5rem; }
.history-toolbar { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 1rem; margin-bottom: 1rem; }
.history-filters { display: flex; align-items: center; gap: 0.75rem; flex: 1; max-width: 36rem; min-width: 0; }
.history-status-filter { flex: 0 0 10rem; }
.view-option { display: inline-flex; align-items: center; gap: 0.4rem; }
.history-result-count { color: var(--text-muted); font-size: 0.75rem; font-variant-numeric: tabular-nums; }
.history-pagination { display: flex; justify-content: flex-end; margin-top: 1.25rem; }
.history-pagination :deep(.n-pagination) { flex-wrap: wrap; justify-content: flex-end; row-gap: 0.75rem; }
.delete-task-name { color: var(--text-strong); font-weight: 600; overflow-wrap: anywhere; }
.history-error { margin-bottom: 1.25rem; }
.history-error p { margin: 0 0 0.75rem; }
.history-loading { display: grid; gap: 0.75rem; }
.history-empty { min-height: 22rem; padding: 4rem 1rem; border: 1px solid var(--border-subtle); border-radius: var(--radius-panel); background: var(--surface-raised); }
.empty-actions { display: flex; gap: 0.6rem; }

@media (max-width: 680px) {
  .history-page { padding-block: 1.75rem 2rem; }
  .history-filters { flex-basis: 100%; max-width: none; }
  .history-status-filter { flex-basis: 8rem; }
  .history-toolbar { gap: 0.75rem; }
  .history-pagination { justify-content: center; }
  .history-pagination :deep(.n-pagination) { justify-content: center; }
  .history-empty { min-height: 16rem; }
  .history-filters :deep(input) { font-size: 1rem; }
}
</style>
