<script setup lang="ts">
import { NButton, NDropdown, NIcon, NPopconfirm, NTag } from 'naive-ui'
import { DotsVertical } from '@vicons/tabler'
import { useI18n } from 'vue-i18n'

import AdminStatusTag from '@/components/admin/AdminStatusTag.vue'
import { useAdminFormatters } from '@/composables/useAdminFormatters'
import type { AdminTask } from '@/services/admin'

defineProps<{
  tasks: AdminTask[]
  cancellingTaskId?: string | null
  retryingTaskId?: string | null
  manageExamples?: boolean
}>()

const emit = defineEmits<{
  cancel: [task: AdminTask]
  retry: [task: AdminTask]
  example: [task: AdminTask]
}>()

const { t } = useI18n()
const { formatDate } = useAdminFormatters()

function cancellable(task: AdminTask): boolean {
  return task.status === 'queued' || task.status === 'running'
}

function retryable(task: AdminTask): boolean {
  return task.status === 'failed' || task.status === 'interrupted'
}
</script>

<template>
  <div class="admin-table-wrap">
    <table class="admin-table task-table">
      <thead>
        <tr>
          <th>{{ t('admin.tasks.project') }}</th>
          <th>{{ t('admin.tasks.status') }}</th>
          <th>{{ t('admin.tasks.scope') }}</th>
          <th>{{ t('task.currentStage') }}</th>
          <th>{{ t('admin.tasks.updated') }}</th>
          <th><span class="sr-only">{{ t('admin.tasks.actions') }}</span></th>
        </tr>
      </thead>
      <tbody>
        <tr
          v-for="task in tasks"
          :key="task.id"
        >
          <td>
            <RouterLink
              :to="{ name: 'admin-task-detail', params: { taskId: task.id } }"
              class="task-link"
            >
              <span class="task-name"><strong>{{ task.project_name }}</strong><NTag
                v-if="task.is_example"
                size="small"
                type="success"
                :bordered="false"
              >{{ t('admin.tasks.example') }}</NTag></span>
              <code>{{ task.id }}</code>
            </RouterLink>
          </td>
          <td><AdminStatusTag :status="task.status" /></td>
          <td class="task-scope">
            <span>{{ task.species }} · {{ task.assembly }}</span>
            <small>{{ task.mode }} · {{ t('admin.tasks.targetCount', { count: task.target_count }) }}</small>
          </td>
          <td>
            <span>{{ task.stage ? t(`task.stage.${task.stage}`) : t(`task.status.${task.status}`) }}</span>
          </td>
          <td class="date-cell">
            {{ formatDate(task.updated_at) }}
          </td>
          <td>
            <div class="task-actions">
              <NDropdown
                v-if="manageExamples && (task.status === 'completed' || task.is_example)"
                trigger="click"
                :options="[{ key: 'example', label: t(task.is_example ? 'admin.tasks.unpublishExample' : 'admin.tasks.publishExample') }]"
                @select="emit('example', task)"
              >
                <NButton
                  quaternary
                  circle
                  size="small"
                  :aria-label="t('admin.tasks.more')"
                >
                  <template #icon>
                    <NIcon :component="DotsVertical" />
                  </template>
                </NButton>
              </NDropdown>
              <RouterLink :to="{ name: 'admin-task-detail', params: { taskId: task.id } }">
                <NButton
                  text
                  type="primary"
                  size="small"
                >
                  {{ t('admin.tasks.open') }}
                </NButton>
              </RouterLink>
              <NPopconfirm
                v-if="cancellable(task)"
                :positive-text="t('admin.tasks.confirmCancel')"
                :negative-text="t('admin.common.keep')"
                @positive-click="emit('cancel', task)"
              >
                <template #trigger>
                  <NButton
                    text
                    type="error"
                    size="small"
                    :loading="cancellingTaskId === task.id"
                  >
                    {{ t('admin.tasks.cancel') }}
                  </NButton>
                </template>
                {{ t('admin.tasks.cancelPrompt', { name: task.project_name }) }}
              </NPopconfirm>
              <NPopconfirm
                v-if="retryable(task)"
                :positive-text="t('admin.tasks.confirmRetry')"
                :negative-text="t('admin.common.keep')"
                @positive-click="emit('retry', task)"
              >
                <template #trigger>
                  <NButton
                    text
                    type="warning"
                    size="small"
                    :loading="retryingTaskId === task.id"
                  >
                    {{ t('admin.tasks.retry') }}
                  </NButton>
                </template>
                {{ t('admin.tasks.retryPrompt') }}
              </NPopconfirm>
            </div>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
.task-link { display: grid; gap: 0.18rem; min-width: 12rem; color: var(--text-strong); text-decoration: none; }
.task-link:hover strong { color: var(--accent); }
.task-link strong { font-size: var(--font-size-dense); font-weight: 650; }
.task-name { display: flex; align-items: center; gap: 0.5rem; min-width: 0; }
.task-name :deep(.n-tag) { flex-shrink: 0; }
.task-link code { color: var(--text-muted); font-family: var(--font-mono); font-size: var(--font-size-caption); }
.task-scope { white-space: nowrap; }
.task-scope span, .task-scope small { display: block; }
.task-scope small { margin-top: 0.2rem; color: var(--text-muted); font-size: var(--font-size-caption); }
.date-cell { min-width: 9rem; white-space: nowrap; }
.task-actions { display: flex; align-items: center; justify-content: flex-end; gap: var(--gap-controls); min-width: 6.5rem; }
.task-actions a { text-decoration: none; }

@media (min-width: 1680px) {
  .task-table { table-layout: fixed; }
  .task-table th:nth-child(1) { width: auto; }
  .task-table th:nth-child(2) { width: 8rem; }
  .task-table th:nth-child(3) { width: 13rem; }
  .task-table th:nth-child(4) { width: 11rem; }
  .task-table th:nth-child(5) { width: 10.5rem; }
  .task-table th:nth-child(6) { width: 8.5rem; }
  .task-link { min-width: 0; }
  .task-link strong, .task-link code { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
}
</style>
